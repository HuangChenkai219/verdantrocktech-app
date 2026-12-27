"""Mainland China, manual only. Reuse the governed Worker/ledger and signed workspace."""
from datetime import datetime,timedelta
from hashlib import sha256
import json
import os
from uuid import UUID,uuid4

from fastapi import Body, Request

import d4_workspaces as workspaces
from dev_cidb import Certification
import dev_china_review as review
from verdantrock_leads.lead_collection.router import CountrySourceRouter
from verdantrock_leads.lead_collection.china import combine, extract, resolve
from verdantrock_leads.lead_collection.cn_identity import match
from verdantrock_leads.lead_collection.contracts import stable_id
from verdantrock_leads.api.auth import ApiError
from verdantrock_leads.worker.contracts import WorkerError

KIND='formal_lead_admission_cn'
CACHE_MARKER=b'cn-projection-v1\n'


def pending(statuses,key):
    return 'unsafe_resume' if statuses.get(key) in ('reserved','UNKNOWN') else None


def complete(row):
    return (row.get('country_code')=='CN' and all(row.get(k) for k in ('name','address','address_type',
            'company_type','segments','sources','evidence_type')) and bool(row.get('phone') or row.get('email')))


class China(Certification):
    source='cn_gd_readymix'
    policy_reader=staticmethod(review.current)
    connect_timeout=18

    def __init__(self,owner,connection,verify):
        super().__init__(owner,connection,verify)
        self.cache=owner.directory/'cn-gd-readymix-projections'

    def endpoint(self,channel):
        if channel not in review.ROUTES:
            raise WorkerError('authorization_scope')
        return review.ROUTES[channel]

    def plan(self,scope):
        ordered=CountrySourceRouter.plan_china(workspaces.ROOT/'config',country_code=scope['country'],
                                               provider=scope['provider'])
        if scope['products']!=review.ROUTES or not set(review.ROUTES)<=set(ordered):
            raise WorkerError('authorization_scope')
        return tuple(key for key in ordered if key in scope['products'])

    def response_cap(self,channel):
        return 8*1024*1024

    def active(self):
        try:
            self.authorize()
            return True
        except WorkerError as exc:
            if exc.code in ('authorization_missing','authorization_expired','authorization_revoked'):
                return False
            raise


    def _receipt(self,actor,key,digest):
        with self.management.connect() as db:
            ticket=db.execute("""SELECT json_extract(value,'$.usage_id') FROM objects
                WHERE kind=? AND owner=? AND json_extract(value,'$.channel')=?
                AND json_extract(value,'$.body_sha256')=? AND json_extract(value,'$.http_status')=200
                ORDER BY rowid DESC LIMIT 1""",(self.source+'_receive',actor.employee_id,key,digest)).fetchone()
        if not ticket:
            raise WorkerError('source_version_changed')
        return ticket[0]

    def _project(self,scope,actor,key,raw,run):
        digest=sha256(raw).hexdigest()
        receipt=self._receipt(actor,key,digest)
        try:
            rows=extract(key,raw)
        except ValueError as exc:
            if run is not None:
                self.reject(scope,actor,run,receipt)
            raise WorkerError('response_format') from exc
        projection=dict(channel=key,sha256=digest,usage=receipt,rows=rows)
        return CACHE_MARKER+json.dumps(projection,sort_keys=True).encode()

    def checkpoint(self,scope,channel,raw):
        # Use the same signed HTTP receipt, but do not persist contact names or unrelated page text.
        actual,actor=self.authorize()
        if actual!=scope:
            raise WorkerError('authorization_scope')
        body=self._project(scope,actor,channel,raw,str(uuid4()))
        super().checkpoint(scope,channel,body)

    def _read_source(self,scope,actor,key,hit,run,*,preview):
        stamp,raw=hit
        if not raw.startswith(CACHE_MARKER):
            # The initial approved inspection used encrypted native responses. Reduce them
            # to the same minimal projection without changing their observation or retention.
            raw=self._project(scope,actor,key,raw,None if preview else run)
            if not preview:
                cache_key=stable_id('cidb-cache-v1',scope['revision'],key)
                tmp=self.store_blob(scope,cache_key,stamp.isoformat().encode()+b'\n'+raw)
                os.utime(tmp,(stamp.timestamp(),stamp.timestamp()))
                os.replace(tmp,self.path(cache_key))
        data=json.loads(raw[len(CACHE_MARKER):])
        if data['channel']!=key or data['usage']!=self._receipt(actor,key,data['sha256']):
            raise WorkerError('source_version_changed')
        return data['rows']

    def stored(self,actor):
        with self.management.connect() as db:
            return {key:json.loads(value) for key,value in db.execute(
                'SELECT natural_key,value FROM objects WHERE kind=? AND owner=? ORDER BY rowid DESC',
                (KIND,actor.employee_id))}

    def source_ok(self,url,urls):
        return url in urls

    def region(self,row):
        return with_regions(row)

    def scoped_rows(self,actor):
        return self.stored(actor)

    def read(self,*,only_ids=None):
        scope,actor=self.authorize()
        visible=[]
        extension=None
        for key,ref in self.scoped_rows(actor).items():
            if only_ids is not None and key not in only_ids:continue
            if (ref.get('held') or ref['grant']!=scope['revision'] or
                    datetime.fromisoformat(ref['until'])<=self.worker.clock()):
                continue
            raw=self.load_blob(scope,key,ref['file'])
            if sha256(raw).hexdigest()!=ref['sha256']:
                raise WorkerError('source_version_changed')
            row=json.loads(raw)
            urls=set(scope['products'].values())
            if ref.get('additional_grant'):
                if extension is None:
                    try:
                        extension=review.additional(self.owner,self.worker)
                    except WorkerError as exc:
                        if exc.code not in ('authorization_missing','authorization_expired','authorization_revoked'):
                            raise
                        extension={}
                if extension.get('revision')!=ref['additional_grant']:
                    continue
                urls.update(extension['products'].values())
            if (row['enterprise_id']!=key or ref['enterprise_id']!=key or not complete(row) or
                    any(not self.source_ok(url,urls) for url in row['sources'])):
                raise WorkerError('authorization_scope')
            # Use the issuing jurisdiction, never a head-office address substring.
            # The region is a coverage filter, not a claim of current production.
            visible.append(self.region(row))
        return visible

    def run(self,update,*,preview=False):
        with workspaces.file_lock(self.owner.directory/'dev-standing-review.lock'):
            scope,actor=self.authorize()
            self.check(scope)
            plan=self.plan(scope)
            if not preview:
                self.cleanup()
            run=str(uuid4())
            fetch,attempts=self.fetcher(scope,actor,run,update)
            with self.worker.store.connect() as db:
                blocked={r[0]:r[1] for r in db.execute(
                    "SELECT operation,status FROM provider_usage WHERE provider=? AND status IN ('reserved','UNKNOWN')",
                    (self.source,))}
                recent={r[0] for r in db.execute("""SELECT operation FROM provider_usage
                    WHERE provider=? AND status!='ok' AND created_at>=?""",
                    (self.source,(self.worker.clock()-timedelta(hours=24)).isoformat()))}
            observations={}
            unavailable={}
            all_rows=[]
            cached=0
            for key in plan:
                update('reading',len(observations))
                hit=self.cached(scope,key,720)
                try:
                    if hit:
                        cached+=1
                    elif preview or pending(blocked,key) or key in recent:
                        unavailable[key]=pending(blocked,key) or ('recent_failure' if key in recent else 'not_cached')
                        continue
                    else:
                        fetch(key)
                        hit=self.cached(scope,key,720)
                        if not hit:
                            raise WorkerError('protected_database')
                    rows=self._read_source(scope,actor,key,hit,run,preview=preview)
                except WorkerError as exc:
                    if exc.code not in ('api_http_error','provider_error','task_timeout','unsafe_resume',
                                        'request_budget','response_limit','response_format'):
                        raise
                    unavailable[key]=exc.code
                    continue
                observations[key]=hit[0]
                all_rows.extend(rows)
            extra=PublicationCopies(self.owner,self.connection,self.verify)
            supplements=extra.retained(scope,actor,all_rows,observations,unavailable,run,preview=preview)
            cached+=supplements['cached']
            if not all_rows and unavailable and not preview:
                raise WorkerError('source_not_available')
            update('matching',len(all_rows))
            sources=dict(scope['products'])
            sources.update(supplements['sources'])
            rows,stats=resolve(all_rows,sources)
            stats['verified_copies']=supplements['verified']
            result=dict(stats,id=run,cached=cached,requests=len(attempts),failures=len(unavailable),
                        unavailable=unavailable,targets=len(rows))
            return self.admit(scope,actor,rows,observations,result,update,preview=preview)

    def admit(self,scope,actor,rows,observations,result,update,*,preview=False,supplement=None):
        self.check(scope)
        run=result['id']
        stored=self.stored(actor)
        known={r['enterprise_id']:r for r in self.read()}
        indexed=known.copy()
        changes={}
        for item in rows:
            if not complete(item):
                raise WorkerError('response_format')
            eid=match(item,indexed.values())
            if eid=='review':
                result['review']+=1
                continue
            eid=eid or item['enterprise_id']
            if eid in stored and eid not in known and (stored[eid].get('held') or not item['uscc']):
                result['review']+=1
                continue
            if eid in changes:
                changes[eid]=combine(changes[eid],item)
                result['duplicates']+=1
            else:
                changes[eid]=dict(item,enterprise_id=eid)
            indexed[eid]=changes[eid]

        added=enriched=existing=0
        refs={}
        for key,row in changes.items():
            old=known.get(key)
            if old and (any(old.get(field) and not row.get(field) for field in ('uscc','email','phone'))
                        or not set(old['channels'])<=set(row['channels'])):
                existing+=1
                continue
            outcome='existing'
            if key not in stored:
                outcome='added'
                added+=1
            elif old and (any(not old.get(k) and row.get(k) for k in ('uscc','email','phone','website'))
                          or (supplement and set(row['segments'])-set(old.get('segments',[])))
                          or set(row['sites'])-set(old['sites']) or set(row['phones'])-set(old['phones'])):
                outcome='enriched'
                enriched+=1
            else:
                existing+=1
            for city in row.get('cities',[]):
                if city in result.get('cities',{}):
                    result['cities'][city][outcome]+=1
            if supplement and old and row==old and datetime.fromisoformat(stored[key]['until'])>self.worker.clock():
                continue
            if supplement and old and not set(old['channels'])<=observations.keys():
                raise WorkerError('source_version_changed')
            observed=min(observations[k] for k in row['channels'])
            until=min(observed+timedelta(days=scope['retention_days']),datetime.fromisoformat(scope['valid_until']))
            depends=bool(supplement and set(supplement[1]).intersection(row['channels']))
            if depends:
                until=min(until,datetime.fromisoformat(supplement[0]['valid_until']))
            if not observed<=self.worker.clock()<until:
                raise WorkerError('source_rights')
            prior_ref=stored.get(key,{})
            if prior_ref.get('maintenance') and datetime.fromisoformat(prior_ref['until'])>=until:
                continue
            raw=json.dumps(row,sort_keys=True).encode()
            digest=sha256(raw).hexdigest()
            if old and stored[key]['sha256']==digest and stored[key]['until']==until.isoformat():
                continue
            if preview:
                refs[key]=None
                continue
            file=self.store_blob(scope,key,raw)
            os.utime(file,(observed.timestamp(),observed.timestamp()))
            refs[key]=dict(enterprise_id=key,country_code='CN',until=until.isoformat(),file=file.stem,
                           sha256=digest,provider=self.source,grant=scope['revision'],run=run)
            if depends:
                refs[key]['supplement']=supplement[0]['revision']
                if old:
                    prior=stored[key]
                    fallback=prior.get('original') if prior.get('supplement') else prior
                    if fallback:refs[key]['original']=fallback
            if set(row['sources']).intersection(review.EXTRA.values()):
                refs[key]['additional_grant']=review.additional(self.owner,self.worker)['revision']

        result.update(added=added,enriched=enriched,existing=existing,writes=len(refs),targets=len(changes))
        update('admitting',len(refs))
        if preview or not refs:
            return result
        self.check(scope)
        if supplement:self.supplement.check(supplement[0])

        def commit(db):
            if supplement:self.supplement.check_commit(db,scope,supplement[0],actor)
            with self.worker.store.connect() as con:
                self.worker._emergency_gate(con,self.source)
            for key,ref in refs.items():
                if datetime.fromisoformat(ref['until'])<=self.worker.clock():
                    raise WorkerError('source_rights')
                record=db.execute('SELECT * FROM objects WHERE kind=? AND natural_key=?',(KIND,key)).fetchone()
                if record:
                    if record['owner']!=actor.employee_id or json.loads(record['value'])!=stored.get(key):
                        raise WorkerError('authorization_scope')
                    self.management._update(db,self.management._row(record),ref)
                elif key not in stored:
                    self.management._insert(db,KIND,actor.employee_id,ref,key)
                else:
                    raise WorkerError('source_version_changed')
            return result
        return self.command(scope,actor,run,self.source+'_formal_admit',dict(refs=refs),commit)


def install(app,directory,task,authorize,respond):
    @app.get('/v1/china')
    def state(request:Request):
        authorize(request)
        active=directory.active()
        archive=getattr(app.state,'business_directory',None)
        items=app.state.browse('cn')['items'] if hasattr(app.state,'browse') else (archive.rows('cn') if archive else (directory.read() if active else []))
        return respond(dict(authorized=active or bool(items),can_collect=directory.can_collect() if active else False,
                            items=items,
                            task=task.status() if active else dict(state='idle',rows=0)))

    @app.post('/v1/china')
    def collect(request:Request,body:dict=Body(default={})):
        authorize(request)
        key=request.headers.get('idempotency-key','')
        try:
            if body or str(UUID(key))!=key:
                raise ValueError()
            directory.authorize()
        except WorkerError as exc:
            raise ApiError(exc.code,403) from None
        except ValueError:
            raise ApiError('invalid_input',422) from None
        return respond(task.start(key))


class PublicationCopies(Certification):
    """A bounded pair of official publication copies sharing the mainland ledger."""
    source=China.source
    policy_reader=staticmethod(review.additional)
    connect_timeout=22

    def __init__(self,owner,connection,verify):
        super().__init__(owner,connection,verify)
        self.cache=owner.directory/'cn-gd-readymix-projections'

    def endpoint(self,channel):
        if channel not in review.EXTRA:
            raise WorkerError('authorization_scope')
        return review.EXTRA[channel]

    def response_cap(self,key):
        return 8*1024*1024

    def fetcher(self,scope,actor,run,update):
        dispatch,attempts=super().fetcher(scope,actor,run,update)

        def once(key):
            if scope['products']!=review.EXTRA or key not in scope['products']:
                raise WorkerError('authorization_scope')
            # Review and all manual scans take the same workspace lock before dispatch.
            with self.worker.store.connect() as db:
                if db.execute('SELECT 1 FROM provider_usage WHERE provider=? AND operation=?',
                              (self.source,key)).fetchone():
                    raise WorkerError('unsafe_resume')
            return dispatch(key)
        return once,attempts


    def retained(self,parent,actor,all_rows,observations,unavailable,run,*,preview):
        """Only use verified supplemental responses under their own live approval."""
        result=dict(cached=0,sources={},verified=[])
        try:
            extra,person=self.authorize()
        except WorkerError as exc:
            if exc.code in ('authorization_missing','authorization_expired','authorization_revoked'):
                return result
            raise
        if extra['parent_revision']!=parent['revision'] or actor.employee_id!=person.employee_id:
            raise WorkerError('authorization_scope')
        for k,channel in [('yf_publication','yf_active'),('zj_published_xls','zj_xls')]:
            hit=self.cached(extra,k,720)
            if not hit:
                continue
            stamp,body=hit
            if body.startswith(CACHE_MARKER):
                item=json.loads(body[len(CACHE_MARKER):])
                if item['channel']!=k or item['usage']!=China._receipt(self,actor,k,item['sha256']):
                    raise WorkerError('source_version_changed')
                rows=item['rows']
            else:
                digest=sha256(body).hexdigest()
                ticket=China._receipt(self,actor,k,digest)
                try:
                    rows=extract(channel,body)
                except ValueError:
                    if not preview:
                        self.reject(extra,actor,run,ticket)
                    unavailable[k]='response_format'
                    continue
                if not preview:
                    ref=stable_id('cidb-cache-v1',extra['revision'],k)
                    item=dict(channel=k,sha256=digest,usage=ticket,rows=rows)
                    raw=CACHE_MARKER+json.dumps(item,sort_keys=True).encode()
                    path=self.store_blob(extra,ref,stamp.isoformat().encode()+b'\n'+raw)
                    os.utime(path,(stamp.timestamp(),stamp.timestamp()))
                    os.replace(path,self.path(ref))
            result['cached']+=1
            result['verified'].append(k)
            prev=[r for r in all_rows if r['channel']==channel]
            if prev==rows:
                continue
            # The main file supersedes the alternate download of the same edition.
            # Preserve original receipt, row number and TTL for byte-equivalent facts.
            def facts(row):
                return tuple(sorted((field,str(value)) for field,value in row.items() if field!='number'))
            original={facts(r):r for r in prev}
            selected=[original.get(facts(r),dict(r,publication=k)) for r in rows]
            all_rows[:]=[r for r in all_rows if r['channel']!=channel]+selected
            result['sources'][k]=self.endpoint(k)
            observations[k]=stamp
            unavailable.pop(channel,None)
        return result


def with_regions(row):
    cities={'yf_active':'云浮市','yf_publication':'云浮市','zj_xls':'湛江市',
            'zj_history':'湛江市','zj_published_xls':'湛江市'}
    covered=list(dict.fromkeys(cities[k] for k in row['channels'] if k in cities))
    return dict(row,province='广东省',city=covered[0] if covered else '',cities=covered)
