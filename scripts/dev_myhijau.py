"""Manual, scoped MY directory collection inside the bound local Owner workspace."""
import json
import os
import re
import time
import sqlite3
from datetime import datetime, timezone, timedelta
from contextlib import closing
from hashlib import sha256
from uuid import UUID, uuid4
import requests
from fastapi import Request, Body
from verdantrock_leads.api.auth import ApiError, Principal
from verdantrock_leads.worker.service import WorkerService
from verdantrock_leads.worker.contracts import WorkerError
from verdantrock_leads.lead_collection.contracts import stable_id, fingerprint
from verdantrock_leads.lead_collection.myhijau import ORIGIN,product_type,certificate_status,segments
from verdantrock_leads.lead_collection.router import CountrySourceRouter
from verdantrock_leads.cleaning import normalize_name, normalize_match_text
from verdantrock_leads.multi_source.usage import UsageLedger
from verdantrock_leads.multi_source.config import Limits
from verdantrock_leads.multi_source.types import ProviderError
from verdantrock_leads.response_diagnostics import ResponseFingerprint,ResponseRejection
from verdantrock_leads.b2b_sources.acra.pinned_csv_evidence import _protect,_unprotect
from verdantrock_leads.lead_collection.myhijau_scan import scan
from verdantrock_leads.lead_collection.myhijau_list import list_coverage
from dev_myhijau_review import current, retry_busy, write_service, daily_limit
import d4_workspaces as workspaces

KIND='formal_lead_admission_my'
SOURCE='myhijau'
LIMITS=Limits(max_requests_per_run=100,max_requests_per_day=60,min_interval_seconds=3,monthly_budget_usd=0)


def check_pending(db, operation):
    # A directory listing can never dispatch a product detail. Older unkeyed
    # reservations still fence their entire operation, including the original URL.
    if operation not in ('directory','product_detail'):
        raise WorkerError('authorization_scope')
    if db.execute("""SELECT 1 FROM provider_usage WHERE provider=? AND status IN ('reserved','UNKNOWN')
                     AND (operation=? OR operation IS NULL OR operation NOT IN ('directory','product_detail'))""",
                  (SOURCE,operation)).fetchone():
        raise WorkerError('unsafe_resume')


class ScanCache:
    """DPAPI page checkpoints. Rereading never moves an observation's expiry."""
    def __init__(self,directory,scope,refresh,*,retained_only=False):
        self.directory=directory
        self.scope=scope
        self.now=directory.worker.clock()
        self.refresh=refresh
        directory.cache.mkdir(exist_ok=True)
        self.generation=None
        state=self.load('scan',listing=False)
        # Resume incomplete scans, including explicitly refreshed ones. Start a
        # new pass on request or after 6 hours, retaining unchanged detail evidence.
        if retained_only and not state:
            raise WorkerError('source_not_available')
        if state and (retained_only or not state['complete'] or not refresh and
                      self.now-datetime.fromisoformat(state['started'])<timedelta(hours=6)):
            self.generation=state['generation']
            self.started=state['started']
            self.refresh=state['refresh']
        else:
            self.generation=str(uuid4())
            self.started=self.now.isoformat()
            self.mark(False)

    def mark(self,complete):
        self.save('scan',dict(generation=self.generation,started=self.started,complete=complete,refresh=self.refresh))

    def location(self,key):
        return self.directory.path(stable_id('myhijau-scan-v1',self.scope['revision'],key))

    def load(self,key,*,listing):
        file=self.location(key)
        if not file.is_file():
            return None
        raw=_unprotect(file.read_bytes(),fingerprint([self.scope,key]).encode())
        stored=json.loads(raw)
        if datetime.fromisoformat(stored['until'])<=self.now:
            return None
        if listing and stored['generation']!=self.generation:
            return None
        return stored['value']

    def save(self,key,value):
        now=self.directory.worker.clock()
        until=min(now+timedelta(days=self.scope.get('retention_days',30)),
                  datetime.fromisoformat(self.scope['valid_until']))
        if key.startswith('product/') and ':' not in key and value.get('row'):
            value['row']['_received']=now.isoformat()
        material=dict(value=value,generation=self.generation,until=until.isoformat())
        raw=json.dumps(material,sort_keys=True).encode()
        entropy=fingerprint([self.scope,key]).encode()
        file=self.location(key)
        temp=self.directory.path(str(uuid4()))
        with temp.open('xb') as stream:
            stream.write(_protect(raw,entropy))
            stream.flush()
            os.fsync(stream.fileno())
        if _unprotect(temp.read_bytes(),entropy)!=raw:
            raise WorkerError('protected_database')
        os.replace(temp,file)


class Directory:
    @staticmethod
    def policy_reader(owner, worker):
        return current(owner, worker)

    def __init__(self,owner,connection,verify):
        self.owner,self.connection,self.verify=owner,connection,verify
        self.worker=WorkerService(owner.directory/'worker.sqlite3')
        self.management=owner.service
        self.writer=write_service(owner)
        self.cache=owner.directory/'myhijau-projections'

    def authorize(self):
        scope=self.policy_reader(self.owner,self.worker)
        with self.management.connect() as db:
            user=self.verify(db)
            if not user or user['id']!=scope['binding']['owner']:
                raise ApiError('owner_session_required',401)
        return scope,Principal(employee_id=user['id'],role='admin',countries=user['value']['countries'])

    def command(self,scope,actor,key,action,payload,fn):
        def save(db,_):
            user=self.verify(db)
            if not user or user['id']!=actor.employee_id:
                raise ApiError('owner_session_required',401)
            return fn(db)
        receipt=retry_busy(lambda:self.writer._command(actor,key,None,action,None,payload,save,admin=True))
        if action.endswith('_formal_admit') and getattr(self,'publish_companies',None):
            # Never replay a committed collection on an archive failure.
            self.publish_companies()
        return receipt

    def audit(self,scope,actor,key,kind,data):
        return self.command(scope,actor,key,kind,data,lambda db:
            {'id':self.management._insert(db,kind,actor.employee_id,data,key)['id']})

    def path(self,key):
        return workspaces.safe_path(self.cache/(str(UUID(key))+'.dpapi'))

    def cleanup(self):
        if self.cache.is_dir():
            for file in self.cache.glob('*.dpapi'):
                if file == self.path(file.stem) and file.stat().st_mtime+30*86400<=self.worker.clock().timestamp():
                    file.unlink()

    def read(self):
        scope,actor=self.authorize()
        now=self.worker.clock()
        with self.management.connect() as db:
            refs=[json.loads(r[0]) for r in db.execute('SELECT value FROM objects WHERE kind=? AND owner=? ORDER BY rowid DESC',
                                                    (KIND,actor.employee_id))]
        items=[]
        for v in refs:
            if v['grant']!=scope['revision'] or datetime.fromisoformat(v['until'])<=now:
                continue
            blob=self.path(v['file']).read_bytes()
            if sha256(blob).hexdigest()!=v['sha256']:
                raise WorkerError('source_version_changed')
            row=json.loads(_unprotect(blob,fingerprint([scope,v['enterprise_id']]).encode()))
            if row['enterprise_id']!=v['enterprise_id'] or row['country_code']!='MY':
                raise WorkerError('authorization_scope')
            # Derive the business label from the signed product evidence on every
            # projection, including observations from earlier classifier versions.
            category=product_type(row['product'])
            if category and row['name'] and row['address'] and (row['phone'] or row['email']):
                day=now.astimezone(timezone(timedelta(hours=8))).date()
                items.append(dict(row,company_type=category, segments=row.get('segments') or segments(row['product']),
                                  certificate_status=certificate_status(row['expiry'],day)))
        return items

    def fetcher(self,scope,actor,run,update):
        limits=LIMITS.model_copy(update={'max_requests_per_day':daily_limit(self.owner,scope)})
        def guard(db,provider,run_id,operation,cost):
            self.worker._emergency_gate(db,SOURCE)
            check_pending(db,operation)
        ledger=UsageLedger(self.worker.path,initialize=False,reservation_guard=guard)
        attempts=[]
        def fetch(path,listing,page=1):
            pattern=r'(?:category|subcategory/(?:69|62)|product-group/(?:375|374|368|367)|company/(?:208|209|79|211|218)|product/(?:208|209|79|211|218)/[1-9]\d{0,9})' if listing else r'(?:category|product-group/375|product/(?:208|209|79|211|218)/[1-9]\d{0,9}/[1-9]\d{0,9})'
            if type(page) is not int or page<1 or not listing and page!=1:
                raise WorkerError('invalid_input')
            if not re.fullmatch(pattern,path):
                raise WorkerError('authorization_scope')
            update('collecting',len(attempts))
            if self.authorize()[0]!=scope:
                raise WorkerError('authorization_scope')
            try:
                ticket=ledger.reserve(SOURCE,run,'directory' if listing else 'product_detail','public',0,limits)
            except ProviderError as exc:
                if exc.code in ('run_quota','daily_quota','monthly_budget'):
                    raise WorkerError('request_budget') from None
                raise
            attempts.append(ticket)
            time.sleep(ledger.wait_seconds(ticket))
            try:
                with self.worker.store.connect() as db:
                    self.worker._emergency_gate(db,SOURCE)
                if self.authorize()[0]!=scope:
                    raise WorkerError('authorization_scope')
            except Exception:
                ledger.finish(ticket,'network_error')
                raise
            headers={'Accept':'text/html'}
            params=None
            if listing:
                headers={'X-Requested-With':'XMLHttpRequest','Accept':'application/json, text/javascript, */*; q=0.01'}
                params=dict(page=page,limit=30,sort='asc',search_name='')
            with requests.Session() as session:
                session.trust_env=False
                try:
                    with session.get(ORIGIN+path,params=params,headers=headers,timeout=(8,18),stream=True,
                                     allow_redirects=False) as response:
                        buf=bytearray()
                        for chunk in response.iter_content(65536):
                            buf.extend(chunk)
                            if len(buf)>2097152:
                                ledger.finish(ticket,'response_limit')
                                raise WorkerError('response_limit')
                        raw=bytes(buf)
                except requests.RequestException:
                    # Preserve the original reservation on uncertain hand-off.
                    raise WorkerError('unsafe_resume') from None
            fp=ResponseFingerprint.from_body(execution_id=run,usage_id=ticket,format='json' if listing else 'binary',
                parser_version='myhijau.v1',http_status=response.status_code,
                content_type=response.headers.get('Content-Type'),body=raw)
            self.audit(scope,actor,str(uuid4()),'myhijau_receive',dict(fp.model_dump(mode='json'),path=path,page=page))
            if response.status_code!=200:
                ledger.finish(ticket,'http_error')
                raise WorkerError('api_http_error')
            try:
                value=json.loads(raw) if listing else raw
                if listing and (not isinstance(value,dict) or not isinstance(value.get('data'),list)):
                    raise ValueError()
            except ValueError:
                self.audit(scope,actor,str(uuid4()),'myhijau_reject',dict(usage=ticket,
                    rejection=ResponseRejection(stage='schema',code='response_format').model_dump(mode='json')))
                ledger.finish(ticket,'format_error')
                raise WorkerError('response_format') from None
            ledger.finish(ticket,'ok')
            return value
        return fetch,attempts

    def baseline(self):
        ids=set()
        root=workspaces.ROOT/'data'
        for file,query in [('leads.sqlite3',"SELECT company_name FROM companies WHERE country_code='MY'"),
                ('osm_leads.sqlite3',"SELECT json_extract(content_json,'$.company_name') FROM osm_records WHERE json_extract(content_json,'$.country_code')='MY'")]:
            with closing(sqlite3.connect((root/file).resolve().as_uri()+'?mode=ro',uri=True)) as db:
                ids.update(stable_id('MY','company',normalize_name(normalize_match_text(r[0]))) for r in db.execute(query) if r[0])
        return ids

    def run(self,update,*,refresh=False,retained_only=False):
        with workspaces.file_lock(self.owner.directory/'dev-standing-review.lock'):
            scope,actor=self.authorize()
            self.cleanup()
            update('reading',0)
            existing=self.read()
            previous={row["enterprise_id"]:row for row in existing}
            with self.management.connect() as db:
                deadlines={key:datetime.fromisoformat(end) for key,end in db.execute(
                    "SELECT natural_key,json_extract(value,'$.until') FROM objects WHERE kind=? AND owner=? "
                    "AND json_extract(value,'$.grant')=?",(KIND,actor.employee_id,scope['revision'])) if end}
            with self.worker.store.connect() as db:
                list_only=bool(db.execute("SELECT 1 FROM provider_usage WHERE provider=? AND operation='product_detail' "
                                          "AND status IN ('reserved','UNKNOWN')",(SOURCE,)).fetchone())
            cache=ScanCache(self,scope,refresh,retained_only=retained_only)
            run=str(uuid4())
            fetch,attempts=(None,[]) if retained_only else self.fetcher(scope,actor,run,update)
            with self.worker.store.connect() as db:
                spent=db.execute("SELECT count(*) FROM provider_usage WHERE provider=? AND substr(created_at,1,10)=?",
                                 (SOURCE,self.worker.clock().date().isoformat())).fetchone()[0]
            plan=CountrySourceRouter.plan_myhijau(workspaces.ROOT/'config',country_code=scope['country'],
                provider=scope['provider'],available_requests=daily_limit(self.owner,scope)-spent)
            allowance=plan['max_requests']
            rejected=[]
            def reject(path):
                rejected.append(path)
                self.audit(scope,actor,str(uuid4()),'myhijau_reject',dict(run=run,usage=attempts[-1],path=path,
                    rejection=ResponseRejection(stage='projection',code='response_format').model_dump(mode='json')))
            try:
                missing=set()
                rows,coverage=scan(fetch,self.worker.clock().astimezone(timezone(timedelta(hours=8))).date(),
                    plan['groups'],existing,cache,lambda:allowance-len(attempts),reject,retained_only=retained_only or list_only,
                    missing_parents=missing)
                if list_only and not retained_only:
                    from collections import Counter
                    pending=missing.copy()
                    rows,summary=list_coverage(cache,plan['groups'],rows,fetch,attempts,allowance,self.worker.clock(),refresh,
                                               missing if not refresh and coverage['entries'] and coverage['remaining'] is not None else None)
                    coverage.update(list_projection=summary,targets=len(rows),list_only=True,
                                    categories=dict(Counter(v['company_type'] for v in rows)))
                    for path in pending-missing:
                        coverage['by_group'][path.split('/')[1]]['visited']+=1
                        coverage['visited']+=1
                    if coverage['remaining'] is not None:
                        coverage['remaining']=coverage['entries']-coverage['visited']
                        coverage['partial']=bool(coverage['remaining'] or summary['pending_lists'])
            except (ValueError,KeyError,TypeError,AttributeError):
                self.audit(scope,actor,str(uuid4()),'myhijau_reject',dict(run=run,
                    rejection=ResponseRejection(stage='projection',code='response_format').model_dump(mode='json')))
                raise WorkerError('response_format') from None
            if not rows and rejected:
                raise WorkerError('response_format')
            if coverage['partial'] and allowance<=0 and not retained_only:
                raise WorkerError('request_budget')
            update('matching',len(rows))
            old=self.baseline()
            now=self.worker.clock()
            deadline=datetime.fromisoformat(scope['valid_until'])
            refs=[]
            self.cache.mkdir(exist_ok=True)
            for row in rows:
                eid=row['enterprise_id']
                observed=row.pop('_received',None)
                received=datetime.fromisoformat(observed or now.isoformat())
                until=min(received+timedelta(days=30),deadline)
                prior=previous.get(eid)
                refreshed=bool(observed and eid in deadlines and until>deadlines[eid])
                if prior and ((prior==row and not refreshed) or (prior['phone'] and not row['phone']) or
                              (prior['email'] and not row['email'])):
                    continue
                if prior and not observed:
                    until=min(until,deadlines[eid])
                if until<=now:
                    raise WorkerError('source_rights')
                raw=json.dumps(row).encode()
                entropy=fingerprint([scope,eid]).encode()
                blob=_protect(raw,entropy)
                file=str(uuid4())
                with self.path(file).open('xb') as f:
                    f.write(blob)
                    f.flush()
                    os.fsync(f.fileno())
                os.utime(self.path(file),(received.timestamp(),received.timestamp()))
                if _unprotect(self.path(file).read_bytes(),entropy)!=raw:
                    raise WorkerError('protected_database')
                refs.append(dict(enterprise_id=eid,file=file,sha256=sha256(blob).hexdigest(),until=until.isoformat(),
                                 grant=scope['revision'],country_code='MY',provider=SOURCE,run=run))
            update('admitting',len(rows))
            if self.authorize()[0]!=scope or self.worker.clock()>=deadline:
                raise WorkerError('authorization_scope')
            def commit(db):
                with self.worker.store.connect() as con:
                    self.worker._emergency_gate(con,SOURCE)
                added=enriched=0
                known=len(rows)-len(refs)
                for ref in refs:
                    eid=ref['enterprise_id']
                    prev=db.execute('SELECT * FROM objects WHERE kind=? AND natural_key=?',(KIND,eid)).fetchone()
                    if prev:
                        if prev['owner']!=actor.employee_id:
                            raise WorkerError('authorization_scope')
                        stored=self.management._row(prev)
                        if 'cidb_ref' in stored['value']:
                            ref=dict(ref,cidb_ref=stored['value']['cidb_ref'])
                        if 'cream_ref' in stored['value']:
                            ref=dict(ref,cream_ref=stored['value']['cream_ref'])
                        self.management._update(db,stored,ref)
                        if eid in previous and (not previous[eid]['phone'] or not previous[eid]['email']):
                            enriched+=1
                        else:
                            known+=1
                    else:
                        self.management._insert(db,KIND,actor.employee_id,ref,eid)
                        if eid in old: enriched+=1
                        else: added+=1
                return dict(id=run,added=added,enriched=enriched,existing=known,pending=len(rejected),
                            requests=len(attempts),cached=coverage['cache_hits'],**coverage)
            if refs:
                result=self.command(scope,actor,run,'myhijau_formal_admit',dict(refs=refs),commit)
            else:
                result=dict(id=run,added=0,enriched=0,existing=len(rows),pending=len(rejected),
                            requests=len(attempts),cached=coverage['cache_hits'],**coverage)
            if not retained_only:
                cache.mark(not coverage['partial'])
            return result


def install(app,directory,task,authorize,respond):
    @app.get('/v1/myhijau')
    def state(request:Request):
        authorize(request)
        try:
            return respond(dict(task=task.status(),items=directory.read(),authorized=True))
        except WorkerError as exc:
            return respond(dict(task=task.status(),items=[],authorized=False,reason=exc.code))

    @app.post('/v1/myhijau')
    def collect(request:Request,body:dict=Body(default={})):
        if set(body)-{'refresh'} or type(body.get('refresh',False)) is not bool:
            raise ApiError('invalid_input',422)
        authorize(request)
        key=request.headers.get('idempotency-key','')
        try:
            if str(UUID(key))!=key: raise ValueError()
            directory.authorize()
        except WorkerError as exc:
            raise ApiError(exc.code,403) from None
        except ValueError:
            raise ApiError('invalid_input',422) from None
        return respond(task.start(key,runner=lambda update:directory.run(update,refresh=True)) if body.get('refresh') else task.start(key))
