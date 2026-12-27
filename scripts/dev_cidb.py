"""CIDB domestic construction materials. Same Owner, Worker, usage and encrypted workspace as MY."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from uuid import UUID, uuid4
import json
import os
import sqlite3
import time

import requests
from fastapi import Request, Body

import d4_workspaces as workspaces
import dev_cidb_review
from dev_myhijau import Directory, KIND
from verdantrock_leads.api.auth import ApiError
from verdantrock_leads.lead_collection.cidb import BOOK, PREVIOUS_BOOK, combine, combine_editions, parse_pages, pages
from verdantrock_leads.lead_collection.target_markets import certificate_status, segments
from verdantrock_leads.b2b_sources.acra.pinned_csv_evidence import _protect, _unprotect
from verdantrock_leads.lead_collection.contracts import fingerprint, stable_id
from verdantrock_leads.lead_collection.router import CountrySourceRouter
from verdantrock_leads.multi_source.config import Limits
from verdantrock_leads.multi_source.types import ProviderError
from verdantrock_leads.multi_source.usage import UsageLedger
from verdantrock_leads.response_diagnostics import ResponseFingerprint, ResponseRejection
from verdantrock_leads.worker.contracts import WorkerError

SOURCE = 'cidb'
URLS = {
    'book': BOOK,
    'book2024': PREVIOUS_BOOK,
    'local': 'https://ccpm.cidb.gov.my/CIDB_SEARCH_Local.aspx',
    'online': 'https://convince.cidb.gov.my/SearchDirectory/CCPMResultandDetails',
    'check': 'https://ccpm.cidb.gov.my/SearchCompanyProduct.aspx',
}


def stored_evidence(row):
    """Clock-derived certificate labels must not cause writes or extend retention."""
    material=dict(row,cidb=dict(row['cidb']))
    material.pop('certificate_status',None)
    material['cidb'].pop('active',None)
    return json.dumps(material,sort_keys=True).encode()


def renewal_due(observed, now, deadline, days=3):
    """Use the true receipt time. Acquisition rights must cover a later observation."""
    stale=observed+timedelta(days=30)
    return stale-timedelta(days=days)<=now<deadline and deadline>stale


def endpoint(channel):
    if channel not in URLS:
        raise WorkerError('authorization_scope')
    return URLS[channel]


class Certification(Directory):
    policy_reader = staticmethod(dev_cidb_review.current)
    source = SOURCE
    endpoint = staticmethod(endpoint)

    def __init__(self, owner, connection, verify):
        super().__init__(owner, connection, verify)
        self.cache = owner.directory / 'cidb-projections'

    def check(self, scope):
        if self.authorize()[0] != scope:
            raise WorkerError('authorization_scope')
        with self.worker.store.connect() as db:
            self.worker._emergency_gate(db, self.source)

    def store_blob(self, scope, key, raw):
        self.cache.mkdir(exist_ok=True)
        entropy = fingerprint([scope, key]).encode()
        path = self.path(str(uuid4()))
        with path.open('xb') as out:
            out.write(_protect(raw, entropy))
            out.flush()
            os.fsync(out.fileno())
        if _unprotect(path.read_bytes(), entropy) != raw:
            raise WorkerError('protected_database')
        return path

    def load_blob(self, scope, key, file):
        return _unprotect(self.path(file).read_bytes(), fingerprint([scope, key]).encode())

    def checkpoint(self, scope, channel, raw):
        key = stable_id('cidb-cache-v1', scope['revision'], channel)
        now = self.worker.clock().isoformat()
        path = self.store_blob(scope, key, now.encode()+b'\n'+raw)
        os.replace(path, self.path(key))

    def cached(self, scope, channel, hours=24):
        key = stable_id('cidb-cache-v1', scope['revision'], channel)
        if not self.path(key).is_file():
            return None
        stamp, raw = self.load_blob(scope, key, key).split(b'\n', 1)
        received = datetime.fromisoformat(stamp.decode())
        if received <= self.worker.clock() < received + timedelta(hours=min(hours, 720)):
            return received, raw

    def response_cap(self,channel):
        return (128 if channel in ('book','book2024') else 12) * 1024 * 1024

    def fetcher(self, scope, actor, run, update, *, maintenance=None):
        limits = Limits(max_requests_per_run=100, max_requests_per_day=scope['daily'],
                        min_interval_seconds=scope['interval'], monthly_budget_usd=0)
        attempts = []

        def guard(db, provider, run_id, operation, cost):
            self.worker._emergency_gate(db, self.source)
            if maintenance:
                maintenance.reserve(db,provider,operation)
            if db.execute("SELECT 1 FROM provider_usage WHERE provider=? AND operation=? AND status IN ('reserved','UNKNOWN')",
                          (self.source, operation)).fetchone():
                raise WorkerError('unsafe_resume')

        ledger = UsageLedger(self.worker.path, initialize=False, reservation_guard=guard)
        session = requests.Session()
        session.trust_env = False

        def fetch(channel):
            url = self.endpoint(channel)
            self.check(scope)
            update('collecting', len(attempts))
            try:
                ticket = ledger.reserve(self.source, run, channel, 'public', 0, limits)
            except ProviderError as exc:
                raise WorkerError('request_budget') from exc
            attempts.append(ticket)
            # Journal only bounded phases. The reservation itself remains the send fence
            # even if Windows exits or a second database cannot record the receipt.
            trace = getattr(maintenance, 'transport', None)
            def mark(phase):
                if trace:
                    trace(ticket, phase)

            def finish(status):
                try:
                    ledger.finish(ticket, status, expected=(self.source,run,channel))
                except Exception:
                    mark('settlement_failed')
                    raise WorkerError('unsafe_resume') from None

            def reject_transport(reason, response=None, size=0):
                record = dict(run=run, usage=ticket, rejection=ResponseRejection(
                    stage='transport', code=reason).model_dump(mode='json'))
                if response is not None:
                    record['fingerprint'] = ResponseFingerprint.from_digest(
                        execution_id=run, usage_id=ticket, format='binary', parser_version=self.source+'.v1',
                        http_status=response.status_code, content_type=response.headers.get('Content-Type'),
                        body_state='incomplete', byte_count=size, sha256=None).model_dump(mode='json')
                self.audit(scope,actor,stable_id('transport-reject',self.source,run,str(ticket)),
                           self.source+'_reject',record)

            def transport_failure(reason, response=None, size=0):
                try:
                    mark(reason)
                    reject_transport(reason,response,size)
                except Exception:
                    mark('receipt_failed')
                    raise WorkerError('unsafe_resume') from None

            try:
                mark('reserved')
                time.sleep(ledger.wait_seconds(ticket))
                self.check(scope)
                if maintenance:
                    maintenance.fence()
                cap = self.response_cap(channel)
                mark('send_intent')
            except Exception:
                # No call into the HTTP transport has occurred.
                finish('network_error')
                transport_failure('before_send_failed')
                raise

            response = None
            buf = bytearray()
            capped = False
            try:
                response = session.get(url, timeout=(getattr(self,'connect_timeout',30), 60),
                                       stream=True, allow_redirects=False)
                with response:
                    mark('receiving')
                    for chunk in response.iter_content(65536):
                        buf.extend(chunk)
                        if len(buf) > cap:
                            capped = True
                            break
                    # iter_content may finish without an exception even when an adapter
                    # yields too little data. A compressed length describes the wire bytes.
                    length = response.headers.get('Content-Length')
                    if (not capped and length is not None and response.status_code == 200
                            and not response.headers.get('Transfer-Encoding')
                            and response.headers.get('Content-Encoding','identity').lower()=='identity'
                            and (not length.strip().isdecimal() or int(length)!=len(buf))):
                        raise requests.exceptions.ChunkedEncodingError('incomplete_body')
            except Exception as exc:
                if response is None:
                    response = getattr(exc,'response',None)
                # A returned Response (even a 4xx/5xx Response, which is falsey)
                # proves headers arrived. TLS may fail while reading the first byte.
                if response is not None:
                    transport_failure('response_interrupted',response,len(buf))
                elif isinstance(exc,requests.ConnectTimeout):
                    finish('network_error')
                    transport_failure('connect_failed')
                    raise WorkerError('task_timeout') from None
                else:
                    transport_failure('send_unknown')
                raise WorkerError('unsafe_resume') from None

            received_at = self.worker.clock()
            raw = bytes(buf)
            invalid = (not raw or channel in ('book','book2024') and not raw.startswith(b'%PDF-'))
            try:
                mark('saving_receipt')
                fp = ResponseFingerprint.from_body(execution_id=run, usage_id=ticket, format='binary',
                    parser_version=self.source+'.v1', http_status=response.status_code,
                    content_type=response.headers.get('Content-Type'), body=raw,
                    body_state='too_large' if capped else 'complete')
                self.audit(scope,actor,stable_id('transport-receive',self.source,run,str(ticket)),
                           self.source+'_receive',dict(fp.model_dump(mode='json'),channel=channel,
                               received_at=received_at.isoformat()))
                if not capped and response.status_code == 200 and invalid:
                    self.reject(scope,actor,run,ticket)
            except Exception:
                mark('receipt_failed')
                raise WorkerError('unsafe_resume') from None
            mark('settling')
            status = ('response_limit' if capped else 'http_error' if response.status_code != 200
                      else 'format_error' if invalid else 'ok')
            finish(status)
            mark('settled')
            if maintenance:
                maintenance.received(channel,ticket,response.status_code,fp.body_sha256,received_at=received_at)
                if hasattr(maintenance,'check_challenge'):
                    maintenance.check_challenge(channel,raw)
            if status != 'ok':
                raise WorkerError({'response_limit':'response_limit','http_error':'api_http_error',
                                   'format_error':'response_format'}[status])
            self.check(scope)
            if not maintenance:
                self.checkpoint(scope, channel, raw)
            return raw
        return fetch, attempts

    def reject(self, scope, actor, run, ticket):
        self.audit(scope, actor, str(uuid4()), self.source+'_reject', dict(run=run, usage=ticket,
            rejection=ResponseRejection(stage='projection', code='response_format').model_dump(mode='json')))

    def read(self,*,only_ids=None):
        scope, actor = self.authorize()
        now = self.worker.clock()
        day = now.astimezone(timezone(timedelta(hours=8))).date()
        with self.management.connect() as db:
            stored = [json.loads(r[0]) for r in db.execute(
                "SELECT value FROM objects WHERE kind=? AND owner=? ORDER BY rowid DESC",
                (KIND, actor.employee_id))]
        rows = []
        for value in stored:
            if only_ids is not None and value['enterprise_id'] not in only_ids:continue
            ref = value.get('cidb_ref')
            if not ref or ref['grant'] != scope['revision'] or datetime.fromisoformat(ref['until']) <= now:
                continue
            eid = value['enterprise_id']
            blob = self.path(ref['file']).read_bytes()
            if sha256(blob).hexdigest() != ref['sha256']:
                raise WorkerError('source_version_changed')
            row = json.loads(_unprotect(blob, fingerprint([scope, eid]).encode()))
            if row['enterprise_id'] != eid or row['country_code'] != 'MY' or not row['source'].startswith((BOOK+'#page=',PREVIOUS_BOOK+'#page=')):
                raise WorkerError('authorization_scope')
            row['certificate_status'] = certificate_status(row['expiry'],day)
            proof = row['cidb']
            evidence = proof.pop('evidence')
            valid = {v['pps'] for v in evidence}
            proof['active'] = len({v['pps'] for v in evidence if certificate_status(v['expiry'],day)=='in_date'})
            row.setdefault('segments',segments(*(v['product'] for v in evidence)))
            if proof['pps'] not in valid or not (row['name'] and row['address'] and row['company_type']
                                                  and (row['phone'] or row['email'])):
                continue
            proof['count'] = len(valid)
            rows.append(row)
        return rows

    def admit(self, scope, actor, rows, stats, observed, previous, attempts, update, *, book_hash=None, run=None):
        """One natural key per MY company. Add an independently expiring source reference."""
        run = run or str(uuid4())
        now = self.worker.clock()
        until = min(observed + timedelta(days=scope['retention_days']), datetime.fromisoformat(scope['valid_until']))
        if until <= now or observed > now:
            raise WorkerError('source_rights')
        prior, _ = combine(previous, self.read())
        _, changes = combine(prior, rows)
        with self.management.connect() as db:
            stored = {r[0]:json.loads(r[1]) for r in db.execute(
                'SELECT natural_key,value FROM objects WHERE kind=? AND owner=?', (KIND,actor.employee_id))}
        refs = {}
        for row in rows:
            key = row['enterprise_id']
            old = stored.get(key, {}).get('cidb_ref')
            if old and old.get('maintenance') and datetime.fromisoformat(old['until'])>=until:
                continue  # An older manual transport cache must not supersede a verified refresh.
            material=stored_evidence(row)
            if (old and old['grant'] == scope['revision'] and old['until'] == until.isoformat()
                    and old['book_hash'] == book_hash and stored_evidence(json.loads(self.load_blob(scope,key,old['file']))) == material):
                continue
            path = self.store_blob(scope, key, material)
            os.utime(path,(observed.timestamp(),observed.timestamp()))
            refs[key] = dict(grant=scope['revision'], until=until.isoformat(), file=path.stem, run=run,
                             sha256=sha256(path.read_bytes()).hexdigest(), book_hash=book_hash)
        update('admitting', len(rows))
        self.check(scope)
        result = dict(id=run, **changes, **stats, requests=len(attempts), visited=stats['entries'], partial=False,
                      remaining=0, cached=int(not attempts), evidence_writes=len(refs),
                      matched=sum(r['enterprise_id'] in {v['enterprise_id'] for v in previous} for r in rows))
        if not refs:
            return result

        def commit(db):
            with self.worker.store.connect() as con:
                self.worker._emergency_gate(con, SOURCE)
            if self.worker.clock() >= until:
                raise WorkerError('authorization_expired')
            for eid, ref in refs.items():
                old = db.execute('SELECT * FROM objects WHERE kind=? AND natural_key=?',(KIND,eid)).fetchone()
                if old:
                    if old['owner'] != actor.employee_id or json.loads(old['value']) != stored.get(eid):
                        raise WorkerError('authorization_scope')
                    record = self.management._row(old)
                    self.management._update(db, record, dict(record['value'], cidb_ref=ref))
                else:
                    value = dict(enterprise_id=eid, provider=SOURCE, country_code='MY',
                                 grant=scope['revision'], cidb_ref=ref)
                    self.management._insert(db, KIND, actor.employee_id, value, eid)
            return result

        return self.command(scope, actor, run, 'cidb_formal_admit', dict(refs=refs), commit)

    def run(self, update):
        with workspaces.file_lock(self.owner.directory/'dev-standing-review.lock'):
            scope, actor = self.authorize()
            self.cleanup()
            update('reading', 0)
            plan = CountrySourceRouter.plan_cidb(workspaces.ROOT/'config', country_code=scope['country'],
                                                 provider=scope['provider'])
            run = str(uuid4())
            fetch, attempts = self.fetcher(scope, actor, run, update)
            channel = plan[0]
            cached = self.cached(scope, channel, 720)
            def refresh_if_due(name, retained):
                if not retained or renewal_due(retained[0],self.worker.clock(),datetime.fromisoformat(scope['valid_until'])):
                    try:
                        fetch(name)
                        return self.cached(scope,name,720)
                    except WorkerError as exc:
                        if not retained or exc.code not in ('provider_error','task_timeout','api_http_error','unsafe_resume'):
                            raise
                return retained
            cached = refresh_if_due(channel,cached)
            if not cached:
                raise WorkerError('response_read')
            observed, body = cached
            digest = sha256(body).hexdigest()
            with self.management.connect() as db:
                ticket = db.execute("SELECT json_extract(value,'$.usage_id') FROM objects WHERE kind='cidb_receive' "
                    "AND owner=? AND json_extract(value,'$.channel')=? AND json_extract(value,'$.body_sha256')=? "
                    "AND json_extract(value,'$.http_status')=200 ORDER BY rowid DESC LIMIT 1",
                    (actor.employee_id, channel, digest)).fetchone()
            if not ticket:
                raise WorkerError('source_version_changed')
            day = self.worker.clock().astimezone(timezone(timedelta(hours=8))).date()
            try:
                rows, stats = parse_pages(pages(body, update), day)
                if not stats['entries'] or not stats['products']:
                    raise ValueError('no_records')
                history = self.cached(scope,'book2024',720)
                if history:
                    history = refresh_if_due('book2024',history)
                else:
                    with self.management.connect() as db:
                        seen = db.execute("SELECT 1 FROM objects WHERE kind='cidb_receive' AND owner=? "
                            "AND json_extract(value,'$.channel')='book2024' AND json_extract(value,'$.http_status')=200",
                            (actor.employee_id,)).fetchone()
                    if seen:
                        try:
                            history = refresh_if_due('book2024',None)
                        except WorkerError as exc:
                            if exc.code not in ('provider_error','task_timeout','api_http_error','unsafe_resume','request_budget'):
                                raise
                if history:
                    earlier, raw = history
                    earlier_hash = sha256(raw).hexdigest()
                    with self.management.connect() as db:
                        ticket = db.execute("SELECT json_extract(value,'$.usage_id') FROM objects WHERE kind='cidb_receive' "
                            "AND owner=? AND json_extract(value,'$.channel')='book2024' AND json_extract(value,'$.body_sha256')=? "
                            "AND json_extract(value,'$.http_status')=200 ORDER BY rowid DESC LIMIT 1",
                            (actor.employee_id, earlier_hash)).fetchone()
                    if not ticket:
                        raise WorkerError('source_version_changed')
                    past, prior_stats = parse_pages(pages(raw,update,edition=2024),day,edition=2024)
                    rows,stats=combine_editions(rows,stats,past,prior_stats,day)
                    digest = fingerprint([digest,earlier_hash])
                    observed = min(observed,earlier)
            except (ValueError, TypeError, KeyError, IndexError):
                self.reject(scope, actor, run, ticket[0])
                raise WorkerError('response_format') from None
            self.check(scope)
            update('matching',len(rows))
            prior = read_available(Directory(self.owner,self.connection,self.verify))
            if prior is None:
                prior = []
            if self.worker.clock().astimezone(timezone(timedelta(hours=8))).date() != day:
                raise WorkerError('source_version_changed')
            return self.admit(scope,actor,rows,stats,observed,prior,attempts,update,book_hash=digest,run=run)


def read_available(directory,*,only_ids=None):
    try:
        return directory.read() if only_ids is None else directory.read(only_ids=only_ids)
    except WorkerError as exc:
        if exc.code not in ('authorization_missing','authorization_expired','authorization_revoked'):
            raise
        return None


def malaysia_directory(my, cidb, cream, *, map_context=False, only_ids=None):
    """Share the authorized, merged projection between the list and workbench."""
    items = read_available(my)
    certificates = read_available(cidb,only_ids=only_ids)
    merged, _ = combine(items or [], certificates or [])
    extra = read_available(cream) if cream else None
    if extra:
        from dev_cream import supplement
        merged, _ = supplement(merged,extra)
    if only_ids is not None:
        merged=[r for r in merged if r['enterprise_id'] in only_ids]
    if map_context and certificates:
        # Only an independently readable CIDB address for the same identity.
        # Keep the registered address and ordinary directory response unchanged.
        secondary={r['enterprise_id']:r['address'] for r in certificates}
        merged=[dict(r,_address_context=secondary[r['enterprise_id']])
                if r['enterprise_id'] in secondary and secondary[r['enterprise_id']]!=r.get('address') else r
                for r in merged]
    if map_context and extra:
        for item in merged:
            key=item['enterprise_id']
            site=extra.get(key,{}).get('website')
            if (site and site.get('enterprise_id')==key and site.get('country_code')=='MY'
                    and site.get('address') and site['address']!=item['address']
                    and site.get('address_type') in ('企业联系地址','办公地址','工厂地址','生产地址')):
                item['_official_site']=(site['name'],site['address'],site['address_type'])
    return dict(items=merged, cream_authorized=extra is not None,
                authorized=items is not None or certificates is not None or extra is not None,
                myhijau_authorized=items is not None, cidb_authorized=certificates is not None)


def install(app, my, task, cidb, cidb_task, authorize, respond, *, cream=None, cream_task=None):
    @app.get('/v1/malaysia-leads')
    def status(request: Request):
        authorize(request)
        # Read the task before its rows so a completed receipt never accompanies an earlier snapshot.
        my_state, cidb_state = task.status(), cidb_task.status()
        extra_state = cream_task.status() if cream_task else None
        archive=getattr(app.state,'business_directory',None)
        if hasattr(app.state,'browse'):
            data=app.state.browse('my').copy()
            data['items']=[{k:v for k,v in row.items() if not k.startswith('_')} for row in data['items']]
            data['authorized']=bool(data['items']) or data['authorized']
        elif archive:
            try:data=malaysia_directory(my,cidb,cream)
            except (OSError,WorkerError,sqlite3.Error):
                data=dict(items=[],authorized=False,myhijau_authorized=False,cidb_authorized=False,cream_authorized=False)
            data['items']=archive.rows('my',live=data['items'])
            data['authorized']=data['authorized'] or bool(data['items'])
        else:data=malaysia_directory(my,cidb,cream)
        return respond(dict(task=my_state, cidb_task=cidb_state, cream_task=extra_state,**data))

    @app.post('/v1/cidb')
    def collect(request: Request, body: dict = Body(default={})):
        authorize(request)
        key = request.headers.get('idempotency-key','')
        try:
            if body or str(UUID(key)) != key:
                raise ValueError()
            cidb.authorize()
        except WorkerError as exc:
            raise ApiError(exc.code,403) from None
        except ValueError:
            raise ApiError('invalid_input',422) from None
        return respond(cidb_task.start(key))

    if cream and cream_task:
        @app.post('/v1/cream')
        def supplement_companies(request:Request, body:dict=Body(default={})):
            authorize(request)
            key=request.headers.get('idempotency-key','')
            try:
                if body or str(UUID(key))!=key:
                    raise ValueError()
                cream.authorize()
            except WorkerError as exc:
                raise ApiError(exc.code,403) from None
            except ValueError:
                raise ApiError('invalid_input',422) from None
            return respond(cream_task.start(key))
