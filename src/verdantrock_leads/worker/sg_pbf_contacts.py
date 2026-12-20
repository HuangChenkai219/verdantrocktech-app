"""Owner-bound, single-use deliveries through the existing SG Worker and ODbL reader."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import hashlib
from pathlib import Path
import re
from uuid import UUID

import requests

from ..b2b_sources.acra.network_environment import network_permission
from ..b2b_sources.models import RightsGrant
from ..lead_collection.contracts import fingerprint,stable_id
from ..lead_collection.osm_package import SG_REVIEW_TAGS, CONTACT_KEYS, singapore_pbf_review_scope
from ..multi_source.osm_local import GEOFABRIK_SG, RegionalContactLimits
from ..multi_source.overture_controlled.http import NoAuth
from ..response_diagnostics import ResponseFingerprint, ResponseRejection
from .collection_live import _verified_decision
from .contracts import DailySchedule, SgPbfAuthorization, SgPbfLimits, TaskSpec, WorkerError, task_hash
from .runtime import ResultEnvelope
from .service import stamp

OP = UUID('a9f31a0a-605e-4ef4-96e3-1474491012ff')
KIND = 'sg_osm_geofabrik_once'
ACTION = 'sg_osm_geofabrik_review'
ROOT = Path(__file__).resolve().parents[3]
CAP = 260_000_000
ATTRIBUTION = '© OpenStreetMap contributors, ODbL 1.0; Geofabrik'
FILE = GEOFABRIK_SG.rsplit('/',1)[1]
DEADLINE = datetime(2026,12,12,12,27,9,tzinfo=timezone.utc)
BB_OP = UUID('9c50e472-10d2-4cac-93ea-3f7c9aede08e')
BB_KIND = 'sg_osm_bbbike_contacts_once'
BB_ACTION = 'sg_osm_bbbike_contact_review'
BB_ROOT = 'https://download.bbbike.org/osm/bbbike/Singapore/'
BB_FILE = 'Singapore.osm.pbf'
BB_UNTIL = datetime(2026,12,12,13,6,40,tzinfo=timezone.utc)
BB_ATTRIBUTION = '© OpenStreetMap contributors, ODbL 1.0; BBBike'
BB_CAP = 64 * 1024**2


def bb_cache_root():
    return Path.home()/'AppData/Local/Packages/openai.codex_2p2nqsd0c76g0/AC'


def bb_limits():
    from ..lead_collection.osm_pbf import singapore_pbf_limits
    limits=singapore_pbf_limits(ROOT/'config')
    if not limits or limits.max_file_mb!=64:
        raise WorkerError('scope_changed')
    return limits


def bb_proposal(now,actor,authority,previous):
    data=proposal(now,actor,bb_cache_root())
    data.update(url=BB_ROOT+BB_FILE,checksum=BB_ROOT+'CHECKSUM.txt',input_countries=['SG'],
                limits=SgPbfLimits(profile='sg_bbbike_contact_v1',max_bytes=BB_CAP,max_records=50).model_dump(mode='json'),
                local_limits=bb_limits().model_dump(),expires=min(now+timedelta(minutes=10),BB_UNTIL).isoformat(),
                cache_mode='isolated_session_temp',authority=authority,previous=previous,
                checksum_max_bytes=65536,source_daily_requests=6)
    data['grant'].update(dataset_id=BB_FILE,contract_reference='SG-OSM-PBF-CONTACT-01 | '+BB_ATTRIBUTION,
                         retention_note='CN local only. Temporary raw PBF, SG projection at most seven days.')
    return data


def checksum_entry(body):
    """Accept a single unambiguous digest for the exact BBBike file."""
    found=set()
    for line in body.decode('ascii').splitlines():
        match=re.fullmatch(r'([a-fA-F0-9]+)\s+\*?(?:\./)?Singapore\.osm\.pbf',line.strip())
        if not match:
            match=re.fullmatch(r'(?:MD5|SHA1|SHA256|SHA512) \(Singapore\.osm\.pbf\) = ([a-fA-F0-9]+)',line.strip())
        if match and len(match[1]) in (32,40,64,128):
            found.add(match[1].lower())
    if not found:
        return None
    strongest={v for v in found if len(v)==max(map(len,found))}
    return next(iter(strongest)) if len(strongest)==1 else None


def prior_facts(db,worker,actor,prior):
    """Seal the specific failed 532 attempt. Never release or settle its reservation."""
    run_id=stable_id(KIND,worker.authority_id,'execution')
    r=db.execute('SELECT * FROM worker_runs WHERE id=?',(run_id,)).fetchone()
    grant=db.execute("SELECT grant_json FROM worker_authorizations WHERE id='sg_geofabrik_contact_01'").fetchone()
    if not r or not grant:
        raise WorkerError('authorization_missing')
    g=SgPbfAuthorization.model_validate_json(grant[0])
    steps={k:json.loads(v) for k,v in db.execute('SELECT step_key,checkpoint_json FROM worker_steps WHERE run_id=?',(run_id,))}
    usage=[dict(x) for x in db.execute('SELECT * FROM provider_usage WHERE run_id=? ORDER BY id',(run_id,))]
    receipt=json.loads(r['receipt_json'])
    failed=steps.get('geo-receive:532',{})
    if (r['authorization_id']!=g.authorization_id or g.authorization_id!='sg_geofabrik_contact_01'
            or not r['ended_at'] or r['lease_token'] or r['lease_until']
            or (r['status'],r['external_pending']) not in {('needs_reconciliation',1),('closed_unresolved',0)}
            or g.actor!=actor or g.authority_id!=worker.authority_id or g.license_version!=fingerprint(prior)
            or g.scope_hash!=r['scope_hash'] or g.scope_hash!=task_hash(TaskSpec.model_validate_json(r['spec_json']))
            or prior.get('url')!=GEOFABRIK_SG or receipt['execution_id']!=run_id or receipt['synthetic']
            or receipt['actual_requests']!=2 or receipt['processed_records']!=0
            or [(u['id'],u['operation'],u['status']) for u in usage]!=[
                (531,'sg_geofabrik_checksum','ok'),(532,'sg_geofabrik_pbf','UNKNOWN')]
            or any(u['provider']!='osm' or u['cost_microusd']!=0 for u in usage)
            or 'geo-send:532' not in steps or failed.get('usage_id')!=532 or failed.get('execution_id')!=run_id
            or failed.get('body_state')!='not_captured' or failed.get('http_status')!=200
            or steps.get('geo-error:532',{}).get('code')!='unsafe_resume'):
        raise WorkerError('unsafe_resume')
    return dict(execution=run_id,usage=532,outcome='UNKNOWN',
                revision=fingerprint(dict(usage=usage,steps=steps,receipt=receipt,ended=r['ended_at'])))


def proposal(now, actor, cache):
    grant = RightsGrant(provider_id='osm',product_id='osm_objects',dataset_id=FILE,
        contract_reference='SG-OSM-PBF-CONTACT-01 | '+ATTRIBUTION,
        license_url='https://www.openstreetmap.org/copyright',countries=['SG'],identity_kinds=['place'],
        fields=['company_name','address','industry_category','phone','email'],commercial_internal='permitted',
        b2b_prospecting='permitted',retention='permitted',crm_storage='denied',csv_export='denied',
        reviewer=actor,reviewed_at=now,expires_at=now+timedelta(days=7),
        retention_note='CN local isolated only, restricted to this download and SG projection')
    return dict(grant=grant.model_dump(mode='json'),url=GEOFABRIK_SG,checksum=GEOFABRIK_SG+'.md5',
        cache=str(cache),region=json.loads(json.dumps(singapore_pbf_review_scope(ROOT/'config'))),input_countries=['MY','SG','BN'],
        tags=sorted(SG_REVIEW_TAGS | set(CONTACT_KEYS) | {'addr:*','contact:private','phone:private',
            'email:private','ref:UEN','ref:uen'}),retries=0,cost=0,limits=SgPbfLimits().model_dump(mode='json'),
        local_limits=RegionalContactLimits().model_dump(), expires=min(now+timedelta(minutes=6),DEADLINE).isoformat(),
        tag_policy=sha256((ROOT/'config/osm_tags.yaml').read_bytes()).hexdigest(),
        destination='isolated_odbl_CN',association='existing_approved_SG_identity_only')


def close_prior(db,facts,actor,now):
    """Called under the Worker's control transaction after exact native evidence verification."""
    rid=facts['execution']
    if (rid!='5e55cfb4-0de0-546c-b63a-2e26b7927698' or facts.get('usage')!=532
            or facts.get('outcome')!='UNKNOWN'):
        raise WorkerError('authorization_scope')
    key=str(BB_OP)
    receipt=json.dumps(dict(facts,state='closed_unresolved'),sort_keys=True)
    previous=db.execute('SELECT result_json,actor FROM worker_commands WHERE operation_id=?',(key,)).fetchone()
    if previous:
        if tuple(previous)!=(receipt,actor):
            raise WorkerError('operation_conflict')
        return
    closed=db.execute("""UPDATE worker_runs SET status='closed_unresolved',external_pending=0
        WHERE id=? AND status='needs_reconciliation' AND external_pending=1 AND lease_token IS NULL
        AND EXISTS (SELECT 1 FROM provider_usage WHERE run_id=? AND id=532 AND status='UNKNOWN')""",(rid,rid))
    if closed.rowcount!=1:
        raise WorkerError('unsafe_resume')
    db.execute('INSERT INTO worker_events(run_id,code,created_at) VALUES(?,?,?)',
               (rid,'closed_unresolved',now.isoformat()))
    db.execute('INSERT INTO worker_commands VALUES(?,?,?,?,?,?,?)',
               (key,actor,'sg_geofabrik_close_unresolved',rid,fingerprint(facts),receipt,now.isoformat()))


class PbfRegistry:
    def __init__(self, adapter):
        self.adapter=adapter

    def validate(self,spec,path):
        from .dev_standing import StandingPbfRun
        if type(self.adapter) not in (ContactRun, StandingPbfRun) or path!=self.adapter.service.path or spec!=self.adapter.spec:
            raise WorkerError('authorization_scope')


class ContactRun:
    requires_directed_execution=True
    operations=('sg_geofabrik_checksum','sg_geofabrik_pbf')

    def __init__(self, owner, connection, worker, employee, cache, now, *, previous=None):
        from dev_local_owner import DevLocalOwner
        from windows_dev import local_workspace, validate_local
        self.bbbike=previous is not None
        if self.bbbike:
            import tempfile
            from d4_workspaces import safe_path
            if (cache!=safe_path(Path(tempfile.gettempdir())) or cache.parent.parent!=bb_cache_root()
                    or cache.name.lower()!='temp' or not re.fullmatch(r'#!sandbox\.\{[a-f0-9-]{36}\}',cache.parent.name,re.I)
                    or cache.is_relative_to(ROOT) or any((d/'.git').exists() for d in (cache,*cache.parents))):
                raise WorkerError('protected_database')
        if (type(owner) is not DevLocalOwner or owner.directory!=local_workspace(create=False)
                or validate_local(owner.directory)!=connection or worker.path!=owner.directory/'worker.sqlite3'
                or (not self.bbbike and cache!=Path.home()/'.cache') or not cache.is_dir() or cache.resolve()!=cache):
            raise WorkerError('protected_database')
        self.service,self.owner,self.connection=worker,owner,connection
        self.actor=employee['id']
        self.previous=previous
        self.kind,self.op,self.action=(BB_KIND,BB_OP,BB_ACTION) if self.bbbike else (KIND,OP,ACTION)
        if self.bbbike:
            self.operations=('sg_bbbike_checksum','sg_bbbike_pbf')
        self.path=cache/(BB_FILE if self.bbbike else FILE)
        self.payload=bb_proposal(now,self.actor,worker.authority_id,previous) if self.bbbike else proposal(now,self.actor,cache)
        self.permission_version=fingerprint(self.payload)
        self.spec=TaskSpec(provider='osm',handler='provider',osm_pbf_scope_sha256=self.permission_version,
            scope=dict(country_code='SG',region='sg_osm_pbf_review',providers=['osm'],purposes=['contact_evidence'],
                       industries=['ready_mix_concrete','precast_concrete','cement','mineral_materials']),
            schedule=DailySchedule(anchor_date=now.date()),limits=SgPbfLimits.model_validate(self.payload['limits']),
            timeout_seconds=540 if self.bbbike else 330)
        self.grant=SgPbfAuthorization(authority_id=worker.authority_id,scope_hash=task_hash(self.spec),
            authorization_id='sg_bbbike_contact_01' if self.bbbike else 'sg_geofabrik_contact_01',
            valid_from=now,valid_until=datetime.fromisoformat(self.payload['expires']),minimum_interval_seconds=3,
            license_version=self.permission_version,actor=self.actor,reference=self.payload['grant']['contract_reference'])
        self.execution=stable_id(self.kind,worker.authority_id,'execution')
        self.plan=stable_id(self.kind,worker.authority_id,'plan')
        self.summary=None
        self.diagnostic={}

    def verify_run(self,service,run,grant):
        if (service is not self.service or grant!=self.grant or run['id']!=self.execution
                or run['plan_id']!=self.plan or run['trigger_kind']!='manual'):
            raise WorkerError('authorization_scope')
        self.verify()

    def verify(self):
        now=self.service.clock()
        with self.owner.service.connect() as con:
            value,actor=_verified_decision(con,self.owner.service,self.kind,str(self.op),self.action)
            current=self.owner._current(con)
            if (actor!=self.actor or not current or current['id']!=actor or value!=self.payload
                    or not self.owner._reusable(con,current,self.connection,now)
                    or fingerprint(value)!=self.permission_version or not self.grant.valid_from<=now<self.grant.valid_until):
                raise WorkerError('authorization_scope')

    def stage(self):
        s=self.service
        if network_permission(explicitly_authorized=True)!='explicitly_authorized' or s.collection_only:
            raise WorkerError('real_network_disabled')
        self.verify()
        expected=(bb_proposal(self.grant.valid_from,self.actor,s.authority_id,self.previous) if self.bbbike
                  else proposal(self.grant.valid_from,self.actor,self.path.parent))
        if self.path.exists() or self.payload!=expected:
            raise WorkerError('authorization_scope')
        with s.store.queue_write('collection') as db:
            s._emergency_gate(db,'osm')
            if self.bbbike:
                closed=db.execute("SELECT result_json FROM worker_commands WHERE operation_id=? AND target_id=?",
                                  (str(BB_OP),self.previous['execution'])).fetchone()
                if not closed or json.loads(closed[0])!=dict(self.previous,state='closed_unresolved'):
                    raise WorkerError('unsafe_resume')
            if s._governed(db) or db.execute("""SELECT 1 FROM worker_runs WHERE
               json_extract(spec_json,'$.provider')='osm' AND
               (id=? OR external_pending=1 OR status IN ('queued','running','needs_reconciliation'))""",
               (self.execution,)).fetchone():
                raise WorkerError('unsafe_resume')
            s._insert_plan(db,self.spec,False,identity=self.plan)
            db.execute('INSERT INTO worker_authorizations(id,grant_json) VALUES (?,?)',
                       (self.grant.authorization_id,self.grant.model_dump_json()))
            db.execute("""INSERT INTO worker_runs(id,plan_id,occurrence_key,trigger_kind,spec_json,scope_hash,
                authorization_id,status,created_at) VALUES(?,?,?,?,?,?,?,'queued',?)""",
                (self.execution,self.plan,'manual:'+str(self.op),'manual',self.spec.model_dump_json(),
                 self.grant.scope_hash,self.grant.authorization_id,stamp(s.clock())))
            s._event(db,self.execution,'queued')
        s.provider_registry=PbfRegistry(self)

    def receive(self,ctx,index,expected=None,*,output=None):
        s,r,t=ctx.service,ctx.execution_id,ctx.token
        ctx.check()
        if (r!=self.execution or s is not self.service or index not in (0,1)
                or (index==1 and (not re.fullmatch('[0-9a-f]{32}|[0-9a-f]{40}|[0-9a-f]{64}|[0-9a-f]{128}',expected or '')
                                  or output is None or Path(output.name)!=self.path or not output.writable()))):
            raise WorkerError('authorization_scope')
        with s.store.connect() as db:
            history=[tuple(u) for u in db.execute('SELECT operation,status FROM provider_usage WHERE run_id=?',(r,))]
            if history!=[(self.operations[i],'ok') for i in range(index)]:
                raise WorkerError('unsafe_resume')
        ledger=s.ledger(r,t)
        limits=s.request_limits(r).model_copy(update={'min_interval_seconds':3,'max_requests_per_day':
            self.payload.get('source_daily_requests',6 if self.bbbike else 4)})
        ticket=ledger.reserve('osm',r,self.operations[index],'bbbike' if self.bbbike else 'geofabrik',0,limits)
        ctx.delay(ledger.wait_seconds(ticket))
        with s.store.queue_write('request') as db:
            run=s._checked(db,r,t)
            if not run['external_pending'] or ctx.stop.is_set() or run['pause_requested'] or run['cancel_requested']:
                raise WorkerError('unsafe_resume')
            db.execute("INSERT INTO worker_steps VALUES (?,?,'{}',0)",(r,f'geo-send:{ticket}'))
        total=0
        status=None
        media=None
        limit=self.spec.limits.max_bytes if index else (65536 if self.bbbike else 512)
        body=bytearray()
        digest=sha256()
        checksum=hashlib.new({32:'md5',40:'sha1',64:'sha256',128:'sha512'}[len(expected)] if index else 'sha256',
                             usedforsecurity=False)
        modified=None
        outcome='UNKNOWN'
        failure='unsafe_resume'
        try:
            url=self.payload['url' if index else 'checksum']
            with requests.get(url,stream=True,allow_redirects=False,timeout=(15,25),auth=NoAuth(),
                              headers={'Accept-Encoding':'identity','User-Agent':'VerdantRockLeads/SG-PBF'}) as response:
                status=response.status_code
                media=response.headers.get('Content-Type','')
                modified=response.headers.get('Last-Modified')
                length=response.headers.get('Content-Length')
                if status!=200:
                    outcome,failure='http_error','api_http_error'
                elif (response.headers.get('Content-Encoding','identity')!='identity' or
                      (length is not None and (not length.isdecimal() or int(length)>limit)) or
                      (index and (not modified or (not self.bbbike and not length)))):
                    outcome,failure='response_limit','response_limit'
                else:
                    while total<limit:
                        ctx.check()
                        chunk=response.raw.read(min(limit-total,1048576),decode_content=False)
                        if not chunk:break
                        digest.update(chunk)
                        checksum.update(chunk)
                        total+=len(chunk)
                        if index:output.write(chunk)
                        else:body.extend(chunk)
                    if index:output.flush()
                    if (length is None and total==limit) or (length and total!=int(length)):
                        raise ValueError('incomplete_response')
                    outcome='ok'
        except Exception as exc:
            self.diagnostic['transport']=type(exc).__name__
        self.diagnostic.update(operation=self.operations[index],status=status,read_bytes=total)
        with s.store.queue_write('request') as db:
            s._leased_run(db,r,t)
            if status is not None:
                fp=ResponseFingerprint.from_digest(execution_id=r,usage_id=ticket,format='pbf' if index else 'binary',
                    parser_version='sg_pbf_contacts.v1',http_status=status,content_type=media,
                    byte_count=total,sha256=digest.hexdigest() if outcome=='ok' else None,
                    body_state='complete' if outcome=='ok' else 'not_captured')
                db.execute('INSERT INTO worker_steps VALUES(?,?,?,0)',(r,f'geo-receive:{ticket}',fp.model_dump_json()))
        if outcome=='ok':
            if index:
                if checksum.hexdigest()!=expected:
                    outcome,failure='format_error','source_version_changed'
            else:
                if self.bbbike:
                    try:expected=checksum_entry(body)
                    except UnicodeError:expected=None
                else:
                    match=re.fullmatch(rb'([a-fA-F0-9]{32})\s+\*?'+re.escape(FILE.encode())+rb'\s*',body)
                    expected=match[1].decode().lower() if match else None
                if not expected:outcome,failure='format_error','response_format'
        with s.store.queue_write('request') as db:
            s._leased_run(db,r,t)
            if outcome!='ok':
                rejection=ResponseRejection(stage='transport',code=failure)
                db.execute('INSERT INTO worker_steps VALUES(?,?,?,0)',(r,f'geo-error:{ticket}',rejection.model_dump_json()))
            db.execute("UPDATE provider_usage SET status=? WHERE id=? AND run_id=? AND status='reserved'",(outcome,ticket,r))
        if outcome=='UNKNOWN':raise WorkerError('unsafe_resume')
        s.acknowledge_request(r,t,ticket,dict(observed_count=0),0,settled_status=outcome)
        if outcome!='ok':raise WorkerError(failure)
        return expected,digest.hexdigest(),modified,total

    def execute(self,ctx):
        expected,*_=self.receive(ctx,0)
        ctx.check()
        # Acquire the exclusive cache handle before reserving or sending a PBF request.
        try:
            output=self.path.open('xb')
        except OSError as error:
            self.diagnostic.update(stage='cache_open',local_error=type(error).__name__)
            raise WorkerError('protected_database') from None
        with output:
            _,digest,modified,total=self.receive(ctx,1,expected,output=output)
        ctx.check()
        self.diagnostic.update(sha256=digest,checksum_verified=True,last_modified=modified)
        self.summary=process_file(self,ctx,digest,modified,total)
        return ResultEnvelope('completed',self.summary['objects'],synthetic=False)


def project_contacts(batch, lookup, baseline):
    """Default object attribution is separate from cross-source entity resolution."""
    from collections import defaultdict
    from ..lead_collection.cross_source import _name_parts, _identifier
    from ..lead_collection.osm_coverage import parsed_contacts
    from ..lead_collection.osm_package import contact_tags
    rows=[]
    counts=dict(objects=len(batch.candidates),with_phone=0,with_email=0,both_objects=0,
                parsed_phone=0,parsed_email=0,pending_contacts=0)
    groups=defaultdict(set)
    seen=defaultdict(set)
    matched=set()
    mapped={}
    checked={}
    for record in batch.candidates:
        tags=contact_tags(record.metadata['tags'])
        name=tags.get('operator') or record.company_name
        ref=record.source_record_id
        identifier=_identifier({'uen':tags.get('ref:UEN') or tags.get('ref:uen')},'SG')
        entity=None
        if name and len(name)<=200:
            if name not in checked:
                checked[name]=lookup(name)
            page=checked[name]
            hits=set()
            if page and not page['partial'] and page['next_offset'] is None:
                for item in page['items']:
                    key=item.get('enterprise_id')
                    if (not key or item.get('synthetic',True) or item['status']=='conflict'
                            or _name_parts(item['name'],'SG')[0]!=_name_parts(name,'SG')[0]):
                        continue
                    same_id=identifier and key==stable_id('registered_entity','SG-ACRA',identifier[-1])
                    reviewed=any(loc['provider']=='osm' and loc['id']==stable_id('map_place','osm',ref)
                                 and loc['relationship_reviewed'] for loc in item['locations'])
                    if same_id or (not identifier and reviewed):
                        hits.add(key)
            if len(hits)==1:
                entity=next(iter(hits))
                matched.add(entity)
        owner=entity or (stable_id('osm_sg_label',_name_parts(name,'SG')[0]) if name else None)
        contacts=list(parsed_contacts(tags))
        kinds={item['kind'] for item in contacts}
        for item in contacts:
            kind,value=item['kind'],item['normalized']
            if value:
                counts['parsed_'+kind]+=1
                if owner:seen[(kind,value)].add(owner)
        counts['with_phone']+=int('phone' in kinds)
        counts['with_email']+=int('email' in kinds)
        counts['both_objects']+=int(len(kinds)==2)
        rows.append(dict(osm_id=ref,source=record.source_url,version=record.source_version,
                         tags=tags,latitude=record.latitude,longitude=record.longitude,name=name,
                         address=record.address,category=record.basic_category,contacts=contacts,
                         registered_entity=entity,owner=owner))
    ready=set()
    for row in rows:
        entity=row['registered_entity']
        for contact in row['contacts']:
            key=(contact['kind'],contact['normalized'])
            unresolved=contact['private'] or not row['owner'] or len(seen[key])>1
            contact['attribution']='review' if unresolved else 'company_record'
            counts['pending_contacts']+=int(unresolved)
            if not unresolved and contact['normalized']:
                groups[row['owner']].add(contact['kind'])
                if entity:
                    mapped[entity]=True
                    if row['name'] and row['address'] and row['category']:ready.add(entity)
    states={key:baseline(key) for key in mapped}
    counts.update(acra_matched=len(matched),both_entity_labels=sum(len(k)==2 for k in groups.values()),
                  distinct_labels=len({r['owner'] for r in rows if r['owner']}),
                  contactable_labels=len(groups),matched_contactable=len(mapped),
                  new_four_candidates=sum(states[key] is False for key in ready),
                  unmatched_contactable=len(set(groups)-matched),
                  four_field_candidates=len(ready),known_contacts=sum(v is True for v in states.values()),
                  new_contactable=sum(v is False for v in states.values()),
                  unknown_baseline=sum(v is None for v in states.values()))
    return rows,counts


def process_file(adapter,ctx,digest,modified,size):
    from urllib.parse import urlencode
    from windows_dev import get_local_api
    from ..multi_source.osm_local import LocalOSMSource,ExtractManifest,SearchRequest
    from ..lead_collection.osm_package import SG_PBF_REVIEW_DIRECTORY
    from d4_workspaces import safe_path
    now=adapter.service.clock()
    declaration=ExtractManifest(source_url=adapter.payload['url'],license='ODbL-1.0',
        attribution=BB_ATTRIBUTION if adapter.bbbike else ATTRIBUTION,
        data_version=modified,sha256=digest,downloaded_at=now,country_codes=adapter.payload['input_countries'])
    scope=adapter.payload['region']
    if scope!=json.loads(json.dumps(singapore_pbf_review_scope(ROOT/'config'))):raise WorkerError('scope_changed')
    limits=bb_limits() if adapter.bbbike else RegionalContactLimits()
    available=(adapter.grant.valid_until-now).total_seconds()-5
    if available<limits.max_seconds:raise WorkerError('authorization_expired')
    source=LocalOSMSource(options=dict(path=adapter.path,manifest=declaration,tag_config=ROOT/'config/osm_tags.yaml'),
                          singapore_limits=limits,target_industries=True,bbbike_contacts=adapter.bbbike)
    batch=source.search(SearchRequest(country_code='SG',region=scope['region'],bbox=scope['bbox'],
                                     queries=['configured tags'],max_records=adapter.spec.limits.max_records,max_pages=1))
    def read(path):
        ctx.check()
        try:return get_local_api(adapter.connection['port'],path,token=adapter.connection['token'])['data']
        except (ValueError,KeyError,RuntimeError,OSError):return None
    def lookup(name):
        return read('/v1/lead-fusion?'+urlencode(dict(text=name,limit=10)))
    def baseline(identity):
        result=read(f'/v1/formal-leads/{UUID(identity)}/admission')
        if (result and isinstance(result.get('missing_required_fields'),list)
                and result.get('blocked_reason') in (None,'required_company_fields_missing')):
            return 'business_contact' not in result['missing_required_fields']
        return None
    rows,summary=project_contacts(batch,lookup,baseline)
    summary.update(exhaustive=batch.exhaustive,truncated=batch.truncated,invalid=batch.invalid,file_bytes=size)
    ctx.check()
    path=safe_path(adapter.owner.directory/SG_PBF_REVIEW_DIRECTORY/('sg-contact-'+str(adapter.op)+'.json'))
    with path.open('x',encoding='utf8') as out:
        json.dump(dict(manifest=declaration.model_dump(mode='json'),policy=adapter.payload,
                       execution=adapter.execution,rows=rows,summary=summary),out,ensure_ascii=False)
    for offset in range(0,len(rows),1000):
        count=min(1000,len(rows)-offset)
        ctx.service.commit_step(ctx.execution_id,ctx.token,f'geofabrik-projection:{offset}',
                                dict(observed_count=count,offset=offset),count)
    return summary
