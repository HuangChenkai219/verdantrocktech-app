"""One attended SG Overpass trial. No map, customer or contact persistence."""
from collections import defaultdict
from datetime import timedelta
import http.client
import re
from urllib.parse import urlencode, urlsplit
from uuid import UUID

from ..b2b_sources.acra.network_environment import network_permission
from ..b2b_sources.models import RightsGrant
from ..enrichment.contacts import BUSINESS_PREFIXES
from ..enrichment.evidence import EvidenceManager
from ..lead_collection.contracts import fingerprint, stable_id
from ..lead_collection.cross_source import _name_parts
from ..lead_collection.osm_package import trial_scope
from ..multi_source.osm import adapt_osm, load_tags
from ..multi_source.types import ProviderError
from ..response_diagnostics import ResponseFingerprint, ResponseRejection
from .collection_live import _verified_decision
from .contracts import DailySchedule, OsmEmailAuthorization, TaskSpec, WorkerError, task_hash
from .runtime import ResultEnvelope
from .service import stamp

OPERATION = UUID('141e11ca-5d09-4760-aaf4-e625cdfc281d')
CONTACT_ONLY = UUID('9a0a3bce-df13-4618-a0e8-c36497e0332a')
KIND = 'sg_contact_mail_once'
ACTION = 'sg_contact_mail_review'
URL = 'https://overpass-api.de/api/interpreter'
KEYS = ('email','contact:email')
CAP = 65536
FIELDS = ('name','operator','industrial','man_made','product')
ROLES = sorted(BUSINESS_PREFIXES & {'info','contact','office','sales','enquiries','enquiry','general','business'})
DOMAIN = r'([a-z0-9]([a-z0-9-]*[a-z0-9])?[.])+[a-z]{2,63}'
PATTERN = '^('+'|'.join(ROLES)+')@'+DOMAIN+'$'
SELECTORS = ({'man_made':'works','product':'concrete'}, {'industrial':'concrete_plant'},
             {'man_made':'works','product':'precast_concrete'}, {'man_made':'works','product':'cement'})


def query(key, bbox):
    if key not in KEYS:
        raise ValueError('invalid_projection')
    w,s,e,n = bbox
    if not (w<e and s<n and (e-w)*(n-s)<=0.10):
        raise ValueError('osm_area_limit')
    columns = ','.join(('::type','::id',*FIELDS,'"'+key+'"'))
    filters = ''.join('nwr'+''.join(f'["{k}"="{v}"]' for k,v in selector.items())
                      + f'["{key}"~"{PATTERN}",i]({s},{w},{n},{e});' for selector in SELECTORS)
    return f'[out:csv({columns})][timeout:25][maxsize:16777216];({filters});out 10;'


def parse(raw, key):
    if key not in KEYS or len(raw)>CAP:
        raise ValueError('invalid_projection')
    lines = raw.decode('utf-8-sig').splitlines()
    if not lines or lines[0].split('\t') != ['@type','@id',*FIELDS,key] or len(lines)>11:
        raise ValueError('unexpected_projection')
    result = []
    for line in lines[1:]:
        kind, number, *cells = line.split('\t')
        if kind not in ('node','way','relation') or not re.fullmatch('[1-9][0-9]{0,18}',number):
            raise ValueError('invalid_id')
        tags = dict(zip((*FIELDS,key),cells,strict=True))
        if not any(all(tags[k]==v for k,v in selector.items()) for selector in SELECTORS):
            raise ValueError('unexpected_sector')
        email = tags[key].lower()
        EvidenceManager.validate_email_value(email)
        if (not re.fullmatch(PATTERN,tags[key],re.ASCII|re.IGNORECASE)
                or any('@' in tags[k] or len(tags[k])>300 for k in FIELDS)):
            raise ValueError('unexpected_contact')
        result.append(adapt_osm(dict(type=kind,id=int(number),tags=tags),'SG','sg_west_tile8',load_tags()))
    return result


def summarize(records, lookup, baseline):
    """Only existing rights-filtered, reviewed entity/place links qualify."""
    claimed = defaultdict(set)
    existing, ambiguous = set(), set()
    matched = []
    cache = {}
    for record in records:
        tags = record.metadata['tags']
        operator = tags.get('operator') or tags.get('name')
        if not operator or len(operator)>200:
            ambiguous.add(record.email.lower())
            matched.append(None)
            continue
        if operator not in cache:
            cache[operator] = lookup(operator)
        page = cache[operator]
        rows = page['items']
        linked = []
        place_id = stable_id('map_place','osm',record.source_record_id)
        if not page['partial'] and page['next_offset'] is None:
            for row in rows:
                if (not row.get('synthetic',True) and row.get('enterprise_id')
                        and row.get('review_status')=='evidence_usable' and row['status']=='consistent'
                        and _name_parts(row['name'],'SG')[0] == _name_parts(operator,'SG')[0]
                        and any(p['provider']=='osm' and p['id']==place_id and p['relationship_reviewed']
                                for p in row['locations'])):
                    linked.append(row)
        if len(linked)!=1:
            ambiguous.add(record.email.lower())
            matched.append(None)
            continue
        row, email = linked[0], record.email.lower()
        entity = row['enterprise_id']
        claimed[email].add(entity)
        matched.append((entity,email))
        if any(o.get('field') in {'email','phone','business_contact'} for o in row['source_observations']):
            existing.add(entity)
    accepted = [m for m in matched if m and m[1] not in ambiguous and len(claimed[m[1]])==1]
    entities = {m[0] for m in accepted}
    existing.intersection_update(entities)
    new=set()
    for identity in entities-existing:
        state=baseline(identity)
        if state is True:
            existing.add(identity)
        elif state is False:
            new.add(identity)
    return dict(records=len(records), matched_entities=len(entities), unresolved=len(records)-len(accepted),
                known_contacts=len(existing), pending_baseline=len(entities-existing-new), new_email_entities=len(new),
                attribution='© OpenStreetMap contributors / ODbL-1.0')


def check_remaining(con, original, digest):
    """A fresh Owner decision may consume only the previously unsent second slot."""
    rows = con.execute("""SELECT u.operation,u.status,s.checkpoint_json,u.id FROM worker_runs r
        JOIN worker_authorizations a ON a.id=r.authorization_id
        JOIN provider_usage u ON u.run_id=r.id
        LEFT JOIN worker_steps s ON s.run_id=r.id AND s.step_key='mail-response:'||u.id
        WHERE r.id=? AND a.id='sg_osm_mail_01' AND a.revoked=0 AND r.external_pending=0
        AND r.status='failed' AND json_extract(a.grant_json,'$.license_version')=?""",
        (original,digest)).fetchall()
    if len(rows)!=1 or tuple(rows[0][:2])!=('sg_mail_email','http_error') or not rows[0][2]:
        raise WorkerError('unsafe_resume')
    import json
    fp = json.loads(rows[0][2])
    if (fp.get('execution_id'),fp.get('usage_id'),fp.get('http_status'),fp.get('body_state')) != (
            original,rows[0][3],502,'not_captured'):
        raise WorkerError('unsafe_resume')


def projection(now, actor, *, remaining_only=False):
    scope = trial_scope()
    queries = [query(key,scope['bbox']) for key in (KEYS[1:] if remaining_only else KEYS)]
    grant = RightsGrant(provider_id='osm', product_id='osm_objects', dataset_id=fingerprint(queries),
        contract_reference='SG-CONTACT-ACCESS-01 A; © OpenStreetMap contributors; ODbL-1.0',
        license_url='https://www.openstreetmap.org/copyright', countries=['SG'],identity_kinds=['place'],
        fields=['company_name','industry_category','email'],commercial_internal='permitted',
        b2b_prospecting='permitted',crm_storage='denied',csv_export='denied',retention='denied',
        retention_note='CN local isolated in-memory validation only',reviewer=actor,
        reviewed_at=now,expires_at=now+timedelta(minutes=4))
    return dict(queries=queries, endpoint=URL, rights=grant.model_dump(mode='json'),
                boundary=scope['boundary_sha256'], rows_per_call=10, bytes_per_call=CAP,
                requests=len(queries), retries=0, cost=0, destination='isolated_memory_CN')


def _receive(context, index, counter):
    registry = context.service.provider_registry
    if type(registry) is not MailRegistry or index not in (0,1) or counter[0] > index*CAP:
        raise WorkerError('authorization_scope')
    context.check()
    adapter = registry.adapter
    keys = KEYS[1:] if getattr(adapter,'operation',None)==CONTACT_ONLY else KEYS
    if index>=len(keys) or context.execution_id != adapter.execution or not adapter.payload['queries'][index] == query(
            keys[index],trial_scope()['bbox']):
        raise WorkerError('authorization_scope')
    endpoint=urlsplit(URL)
    conn=http.client.HTTPSConnection(endpoint.hostname,timeout=30)
    try:
        conn.request('POST',endpoint.path,body=urlencode({'data':adapter.payload['queries'][index]}),
                     headers={'Accept-Encoding':'identity','User-Agent':'VerdantRockResearch/SG-contact-01',
                              'Content-Type':'application/x-www-form-urlencoded'})
        with conn.getresponse() as response:
            media = response.headers.get('Content-Type','').split(';')[0].strip().lower()
            status = response.status
            if status!=200 or media not in {'text/csv','text/plain','application/csv'}:
                return status,media,None,'not_captured'
            if response.headers.get('Content-Encoding','identity').lower()!='identity':
                return status,media,None,'unsupported_encoding'
            length = response.headers.get('Content-Length')
            if length is not None and (not length.isdigit() or int(length)>CAP):
                return status,media,None,'too_large'
            body = bytearray()
            while len(body)<CAP:
                context.check()
                part = response.read1(min(CAP-len(body),8192))
                if not part:
                    break
                body.extend(part)
                counter[0] += len(part)
            if len(body)==CAP and length is None:
                return status,media,None,'too_large'
            if length is not None and len(body)!=int(length):
                raise WorkerError('unsafe_resume')
            return status,media,bytes(body),'complete'
    finally:
        conn.close()


class MailRegistry:
    def __init__(self, adapter):
        self.adapter = adapter

    def validate(self, spec, path):
        if type(self.adapter) is not MailTrial or spec!=self.adapter.spec or path!=self.adapter.service.path:
            raise WorkerError('authorization_scope')


class MailTrial:
    requires_directed_execution = True
    operations = ('sg_mail_email','sg_mail_contact_email')

    def __init__(self, service, owner, connection, employee, payload):
        from dev_local_owner import DevLocalOwner
        from windows_dev import local_workspace, validate_local
        if (type(owner) is not DevLocalOwner or owner.directory!=local_workspace(create=False)
                or service.path!=owner.directory/'worker.sqlite3' or connection!=validate_local(owner.directory)):
            raise WorkerError('protected_database')
        self.owner, self.connection, self.service = owner,connection,service
        self.actor = employee['id']
        self.payload = payload
        self.remaining_only = payload['requests']==1
        self.operation = CONTACT_ONLY if self.remaining_only else OPERATION
        self.original = stable_id(KIND, service.authority_id, 'execution')
        if self.remaining_only:
            self.operations = self.operations[1:]
        count = len(self.operations)
        rights = RightsGrant.model_validate(payload['rights'])
        self.permission_version = fingerprint(payload)
        self.spec = TaskSpec(provider='osm',handler='provider',osm_email_scope_sha256=self.permission_version,
            scope=dict(country_code='SG',region='sg_west_tile8',industries=['ready_mix_concrete','precast_concrete','cement'],
                       purposes=['contact_evidence'],providers=['osm']),
            schedule=DailySchedule(anchor_date=rights.reviewed_at.date()),timeout_seconds=100,
            limits=dict(max_requests=count,max_records=count*10,max_bytes=count*CAP,max_cost_usd=0))
        self.grant = OsmEmailAuthorization(authority_id=service.authority_id,
            authorization_id='sg_osm_contact_only_01' if self.remaining_only else 'sg_osm_mail_01',
            maximum_requests=count,maximum_requests_per_run=count,
            scope_hash=task_hash(self.spec),valid_from=rights.reviewed_at,valid_until=rights.expires_at,
            minimum_interval_seconds=5,license_version=self.permission_version,actor=self.actor,
            reference='SG-CONTACT-ACCESS-01 isolated OSM email')
        namespace = str(CONTACT_ONLY) if self.remaining_only else KIND
        self.plan = stable_id(namespace,service.authority_id,'plan')
        self.execution = stable_id(namespace,service.authority_id,'execution')
        self.counter = [0]
        self.summary = None

    def verify(self):
        from datetime import datetime,timezone
        now = datetime.now(timezone.utc)
        with self.owner.service.connect() as con:
            value, actor = _verified_decision(con,self.owner.service,KIND,str(self.operation),ACTION)
            if self.remaining_only:
                prior, reviewer = _verified_decision(con,self.owner.service,KIND,str(OPERATION),ACTION)
                if (reviewer!=actor or prior['queries'][1:]!=value['queries']
                        or prior['boundary']!=value['boundary'] or prior['endpoint']!=value['endpoint']):
                    raise WorkerError('authorization_scope')
                self.previous_digest = fingerprint(prior)
            current = self.owner._current(con)
            if (not current or current['id']!=self.actor or actor!=self.actor or value!=self.payload
                    or fingerprint(value)!=self.permission_version or not self.grant.valid_from<=now<self.grant.valid_until
                    or not self.owner._reusable(con,current,self.connection,now)):
                raise WorkerError('authorization_scope')

    def verify_run(self, service, run, grant):
        if (service is not self.service or run['id']!=self.execution or run['plan_id']!=self.plan
                or run['trigger_kind']!='manual' or self.grant!=grant):
            raise WorkerError('authorization_scope')
        self.verify()

    def stage(self):
        service = self.service
        if network_permission(explicitly_authorized=True)!='explicitly_authorized':
            raise WorkerError('real_network_disabled')
        if (self.payload!=projection(self.grant.valid_from,self.actor,remaining_only=self.remaining_only) or service.collection_only):
            raise WorkerError('authorization_scope')
        self.verify()
        with service.store.queue_write('collection') as con:
            service._emergency_gate(con,'osm')
            if self.remaining_only:
                check_remaining(con,self.original,self.previous_digest)
            if service._governed(con) or con.execute("""SELECT 1 FROM worker_runs WHERE
                json_extract(spec_json,'$.provider')='osm' AND
                (id=? OR external_pending=1 OR status IN ('queued','running','needs_reconciliation'))""",
                (self.execution,)).fetchone():
                raise WorkerError('unsafe_resume')
            service._insert_plan(con,self.spec,False,identity=self.plan)
            con.execute('INSERT INTO worker_authorizations(id,grant_json) VALUES (?,?)',
                        (self.grant.authorization_id,self.grant.model_dump_json()))
            con.execute("""INSERT INTO worker_runs(id,plan_id,occurrence_key,trigger_kind,spec_json,scope_hash,
                authorization_id,status,created_at) VALUES(?,?,?,?,?,?,?,'queued',?)""",
                (self.execution,self.plan,'manual:'+str(self.operation),'manual',self.spec.model_dump_json(),
                 self.grant.scope_hash,self.grant.authorization_id,stamp(service.clock())))
            service._event(con,self.execution,'queued')
        service.provider_registry = MailRegistry(self)

    def execute(self,context):
        records=[]
        service, run, token = context.service,context.execution_id,context.token
        for index,key in enumerate(KEYS[1:] if self.remaining_only else KEYS):
            context.check()
            with service.store.connect() as con:
                if con.execute('SELECT count(*) FROM provider_usage WHERE run_id=?',(run,)).fetchone()[0]!=index:
                    raise WorkerError('unsafe_resume')
            ledger=service.ledger(run,token)
            limits=service.request_limits(run).model_copy(update={'min_interval_seconds':5,'max_requests_per_day':2})
            try:
                usage=ledger.reserve('osm',run,self.operations[index],'overpass',0,limits)
            except ProviderError:
                raise WorkerError('request_budget') from None
            context.delay(ledger.wait_seconds(usage))
            with service.store.queue_write('request') as con:
                state=service._checked(con,run,token)
                if self.remaining_only:
                    check_remaining(con,self.original,self.previous_digest)
                if context.stop.is_set() or state['pause_requested'] or state['cancel_requested']:
                    raise WorkerError('unsafe_resume')
                con.execute("INSERT INTO worker_steps VALUES (?,?,'{}',0)",(run,f'mail-send:{usage}'))
            try:
                status,media,raw,state=_receive(context,index,self.counter)
            except Exception:
                with service.store.queue_write('request') as con:
                    con.execute("UPDATE provider_usage SET status='UNKNOWN' WHERE id=? AND run_id=?",(usage,run))
                raise WorkerError('unsafe_resume') from None
            fp=ResponseFingerprint.from_body(execution_id=run,usage_id=usage,format='csv',
                parser_version='sg_osm_mail.v1',http_status=status,content_type=media,body=raw,body_state=state)
            with service.store.queue_write('request') as con:
                service._leased_run(con,run,token)
                con.execute('INSERT INTO worker_steps VALUES(?,?,?,0)',(run,f'mail-response:{usage}',fp.model_dump_json()))
            rows=[]
            outcome='http_error' if status!=200 else 'format_error'
            if status==200 and state=='complete':
                try:
                    rows=parse(raw,key)
                    outcome='ok'
                except (ValueError,ProviderError):
                    pass
            with service.store.queue_write('request') as con:
                service._leased_run(con,run,token)
                if outcome!='ok':
                    rejection = (ResponseRejection(stage='transport', code='api_http_error')
                                 if outcome == 'http_error' else
                                 ResponseRejection(stage='projection', code='mail_projection_rejected'))
                    con.execute('INSERT INTO worker_steps VALUES(?,?,?,0)',(run,f'mail-error:{usage}',rejection.model_dump_json()))
                con.execute('UPDATE provider_usage SET status=? WHERE id=? AND run_id=?',(outcome,usage,run))
            service.acknowledge_request(run,token,usage,dict(observed_count=len(rows)),len(rows),settled_status=outcome)
            if outcome!='ok':
                raise WorkerError('api_http_error' if outcome == 'http_error' else 'response_format')
            records.extend(rows)
        context.check()
        from windows_dev import get_local_api
        def lookup(operator):
            return get_local_api(self.connection['port'],'/v1/lead-fusion?'+urlencode(
                dict(text=operator,limit=5,status='consistent')),token=self.connection['token'])['data']
        def baseline(identity):
            item=get_local_api(self.connection['port'],f'/v1/formal-leads/{UUID(identity)}/admission',
                               token=self.connection['token'])['data']
            missing=item.get('missing_required_fields')
            if isinstance(missing,list) and item.get('blocked_reason') in (None,'required_company_fields_missing'):
                return 'business_contact' not in missing
            return None
        self.summary=summarize(records,lookup,baseline)
        return ResultEnvelope('completed',len(records),synthetic=False)
