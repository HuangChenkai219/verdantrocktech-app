"""Bound DEV_LOCAL execution: a signed parent, directed children, independent local reads."""
from datetime import datetime, timedelta, timezone
import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

from ..b2b_sources.acra.network_environment import network_permission
from ..b2b_sources.models import RightsGrant
from ..lead_collection.contracts import fingerprint, stable_id
from .acra_standing import _latest
from .contracts import DailySchedule, DevPbfDelegation, SgPbfLimits, TaskSpec, WorkerError, task_hash
from .service import stamp
from .runtime import ResultEnvelope, Worker
from . import sg_pbf_contacts as pbf

POLICY = 'DEV_LOCAL_STANDING_V1'
KIND = 'dev_local_standing_revision'
ACTION = 'dev_local_standing_review'
PRODUCT = 'osm.bbbike.sg'
FIELDS = ('company_name', 'address', 'industry_category', 'phone', 'email')
ACTIONS = ('acquire', 'retain', 'read', 'analyze', 'derive', 'associate')
DAY_LIMIT = 6
SOURCE_LIMIT = 8
MAX_CALLS = DAY_LIMIT * 90
CACHE = 'source-cache'
SNAPSHOT = 'dev-bbbike-cache.v1'


def policy(binding, revision, now):
    if binding['profile'] != 'DEV_LOCAL':
        raise WorkerError('authorization_scope')
    end = now + timedelta(days=90)
    rights = RightsGrant(provider_id='osm',product_id='osm_objects',dataset_id=pbf.BB_FILE,
        contract_reference=POLICY+' | '+pbf.BB_ATTRIBUTION,
        license_url='https://www.openstreetmap.org/copyright',countries=['SG'],identity_kinds=['place'],
        fields=list(FIELDS),commercial_internal='permitted',b2b_prospecting='permitted',
        retention='permitted',retention_note='CN local, separate ODbL, max 30 days per verified file, no onward transfer',
        crm_storage='denied',csv_export='denied',reviewer=binding['owner'],reviewed_at=now,expires_at=end)
    return dict(policy=POLICY,revision=revision,issued_at=now.isoformat(),valid_until=end.isoformat(),
        revoked=False,binding=binding,automatic=False,concurrency=2,per_source=1,maximum_cost_microusd=0,
        products={PRODUCT:dict(grant=rights.model_dump(mode='json'),actions=list(ACTIONS),
            source_daily_requests=SOURCE_LIMIT,product_daily_requests=DAY_LIMIT,max_requests=MAX_CALLS,
            retention_days=30,raw=True,cache=CACHE,url=pbf.BB_ROOT+pbf.BB_FILE,checksum=pbf.BB_ROOT+'CHECKSUM.txt',
            fields=list(FIELDS),tags=sorted(pbf.SG_REVIEW_TAGS | set(pbf.CONTACT_KEYS) |
                {'addr:*','contact:private','phone:private','email:private','ref:UEN','ref:uen'}),
            association='only_if_both_permitted',region=json.loads(json.dumps(pbf.singapore_pbf_review_scope(pbf.ROOT/'config'))),
            limits=SgPbfLimits(profile='sg_bbbike_contact_v1',max_records=50,max_bytes=pbf.BB_CAP).model_dump(),
            local_limits=pbf.bb_limits().model_dump(),checksum_bytes=65536,retries=0)})


def allowed(value,binding,now,action,*,fields=(),product=PRODUCT,retained_until=None):
    if not value or value.get('revoked') is not False:
        raise WorkerError('authorization_revoked')
    if (binding['profile']!='DEV_LOCAL' or value['binding']!=binding or value['policy']!=POLICY
            or value['maximum_cost_microusd']!=0 or value['automatic'] or product!=PRODUCT):
        raise WorkerError('authorization_scope')
    scope=value['products'][product]
    grant=RightsGrant.model_validate(scope['grant'])
    if (action not in ACTIONS or action not in scope['actions'] or not set(fields)<=set(scope['fields'])
            or not set(fields)<=set(grant.fields) or grant.countries!=['SG'] or grant.reviewer!=binding['owner']
            or grant.provider_id!='osm' or grant.product_id!='osm_objects' or grant.dataset_id!=pbf.BB_FILE
            or grant.commercial_internal!='permitted' or grant.b2b_prospecting!='permitted'
            or grant.retention!='permitted' or grant.crm_storage!='denied' or grant.csv_export!='denied'):
        raise WorkerError('source_rights')
    if not grant.expires_at or not grant.reviewed_at<=now<grant.expires_at:
        raise WorkerError('authorization_expired')
    if action=='acquire':
        if not datetime.fromisoformat(value['issued_at'])<=now<datetime.fromisoformat(value['valid_until']):
            raise WorkerError('authorization_expired')
    elif not retained_until or now>=retained_until:
        raise WorkerError('source_rights')
    return scope


def retention_end(value,received):
    scope=value['products'][PRODUCT]
    return min(received+timedelta(days=scope['retention_days']),datetime.fromisoformat(scope['grant']['expires_at']))


def binding_for(owner,worker):
    """No session lookup. Recheck registered workspace, SID, role, SG and Worker identity."""
    try:
        from dev_local_owner import DevLocalOwner
        from windows_dev import local_workspace,validate_local
    except ImportError as exc:
        raise WorkerError('protected_database') from exc
    if (type(owner) is not DevLocalOwner or owner.directory!=local_workspace(create=False)
            or worker.path!=owner.directory/'worker.sqlite3' or worker.collection_only):
        raise WorkerError('protected_database')
    validate_local(owner.directory)
    with owner.service.connect() as con:
        current=owner._current(con)
        if not current or 'SG' not in current['value']['countries']:
            raise WorkerError('authorization_revoked')
    return dict(profile='DEV_LOCAL',workspace=owner.directory.name,worker=worker.authority_id,
                owner=current['id'],storage=str(owner.directory/CACHE))


def latest(owner,worker):
    binding=binding_for(owner,worker)
    with owner.service.connect() as con:
        value,actor=_latest(con,SimpleNamespace(management=owner.service),KIND,ACTION)
    if not value:
        raise WorkerError('authorization_missing')
    if value.get('revoked'):
        raise WorkerError('authorization_revoked')
    if (binding['owner']!=actor or value!=policy(binding,value['revision'],datetime.fromisoformat(value['issued_at']))):
        raise WorkerError('authorization_scope')
    return value,binding


def can_claim(con,row):
    spec=json.loads(row['spec_json'])
    if spec['handler']!='provider':
        return True
    running=con.execute("""SELECT json_extract(spec_json,'$.provider') FROM worker_runs
        WHERE status='running' AND json_extract(spec_json,'$.handler')='provider' AND id!=?""",(row['id'],)).fetchall()
    return len(running)<2 and all(r[0]!=spec['provider'] for r in running)


def budget(con,now,needed,*,issued=None):
    """Run under the same write lock as provider_usage.reserve, including UNKNOWN."""
    day=now.astimezone(timezone.utc).date().isoformat()
    total,product=con.execute("""SELECT count(*),coalesce(sum(operation IN ('sg_bbbike_checksum','sg_bbbike_pbf')),0)
        FROM provider_usage WHERE provider='osm' AND substr(created_at,1,10)=?""",(day,)).fetchone()
    if total+needed>SOURCE_LIMIT or product+needed>DAY_LIMIT:
        raise WorkerError('request_budget')
    if issued is not None and con.execute("""SELECT count(*) FROM provider_usage
            WHERE provider='osm' AND operation IN ('sg_bbbike_checksum','sg_bbbike_pbf')
            AND created_at>=?""",(issued,)).fetchone()[0]+needed>MAX_CALLS:
        raise WorkerError('request_budget')


def check_product_conflict(db):
    # Other OSM products share concurrency and daily cost, not the BBBike file identity.
    if db.execute("""SELECT 1 FROM worker_runs r WHERE
        json_extract(r.spec_json,'$.provider')='osm' AND
        (r.status='running' OR (json_extract(r.spec_json,'$.limits.profile')='sg_bbbike_contact_v1'
         AND (r.status IN ('queued','waiting','paused','needs_reconciliation') OR r.external_pending=1)))""").fetchone():
        raise WorkerError('unsafe_resume')


class StandingPbfRun(pbf.ContactRun):
    """The original PBF transport and accounting, with a real signed DEV_LOCAL delegate."""
    operations=('sg_bbbike_checksum','sg_bbbike_pbf')
    bbbike=True

    def __init__(self,owner,worker,operation):
        from d4_workspaces import safe_path
        self.owner,self.service=owner,worker
        self.op=UUID(str(operation))
        self.value,self.binding=latest(owner,worker)
        self.actor=self.binding['owner']
        now=worker.clock()
        self.payload=allowed(self.value,self.binding,now,'acquire',fields=FIELDS)
        self.permission_version=fingerprint(dict(parent=self.value,operation=str(self.op)))
        self.execution=stable_id(POLICY,worker.authority_id,str(self.op),'execution')
        self.plan=stable_id(POLICY,worker.authority_id,str(self.op),'plan')
        self.path=safe_path(owner.directory/CACHE/(self.execution+'.osm.pbf'))
        self.spec=TaskSpec(provider='osm',handler='provider',osm_pbf_scope_sha256=self.permission_version,
            scope=dict(country_code='SG',region='sg_osm_pbf_review',providers=['osm'],purposes=['contact_evidence'],
                       industries=['ready_mix_concrete','precast_concrete','cement','mineral_materials']),
            schedule=DailySchedule(anchor_date=now.date()),limits=SgPbfLimits.model_validate(self.payload['limits']),
            timeout_seconds=180)
        self.grant=DevPbfDelegation(authorization_id='dev_bb_'+str(self.op),authority_id=worker.authority_id,
            scope_hash=task_hash(self.spec),valid_from=now,
            valid_until=min(now+timedelta(seconds=180),datetime.fromisoformat(self.value['valid_until'])),
            minimum_interval_seconds=3,license_version=self.permission_version,actor=self.actor,
            reference=POLICY+':'+self.value['revision'])
        self.diagnostic={}
        self.summary=None

    def verify(self):
        value,binding=latest(self.owner,self.service)
        now=self.service.clock()
        if (value!=self.value or not self.grant.valid_from<=now<self.grant.valid_until
                or self.payload!=allowed(value,binding,now,'acquire',fields=FIELDS)
                or self.permission_version!=fingerprint(dict(parent=value,operation=str(self.op)))):
            raise WorkerError('authorization_scope')

    def stage(self):
        from windows_dev import get_local_api,validate_local
        s=self.service
        config=validate_local(self.owner.directory)
        if (network_permission(explicitly_authorized=True)!='explicitly_authorized' or
                get_local_api(config['port'],'/v1/health')['data'].get('startup_profile')!='DEV_LOCAL_NORMAL'):
            raise WorkerError('real_network_disabled')
        self.verify()
        with s.store.queue_write('collection') as db:
            s._emergency_gate(db,'osm')
            if s._governed(db) or self.path.exists() or db.execute(
                    'SELECT 1 FROM worker_runs WHERE id=?',(self.execution,)).fetchone():
                raise WorkerError('unsafe_resume')
            check_product_conflict(db)
            budget(db,s.clock(),2,issued=self.value['issued_at'])
            s._insert_plan(db,self.spec,False,identity=self.plan)
            db.execute('INSERT INTO worker_authorizations(id,grant_json) VALUES (?,?)',
                       (self.grant.authorization_id,self.grant.model_dump_json()))
            db.execute("""INSERT INTO worker_runs(id,plan_id,occurrence_key,trigger_kind,spec_json,scope_hash,
                authorization_id,status,created_at) VALUES(?,?,?,?,?,?,?,'queued',?)""",
                (self.execution,self.plan,'manual:'+str(self.op),'manual',self.spec.model_dump_json(),
                 self.grant.scope_hash,self.grant.authorization_id,stamp(s.clock())))
            s._event(db,self.execution,'queued')
        s.provider_registry=pbf.PbfRegistry(self)

    def execute(self,ctx):
        # The very same exclusive handle is tested before either HTTP reservation.
        ctx.check()
        with self.path.open('x+b') as output:
            output.write(b'probe')
            output.flush()
            os.fsync(output.fileno())
            output.seek(0)
            if output.read()!=b'probe':
                raise WorkerError('protected_database')
            output.seek(0)
            output.truncate()
            expected,*_=self.receive(ctx,0)
            _,digest,modified,size=self.receive(ctx,1,expected,output=output)
            os.fsync(output.fileno())
        ctx.check()
        now=self.service.clock()
        manifest=manifest_for(self.path,digest,size,modified,now)
        ctx.lock_version(digest)
        record=dict(execution=self.execution,revision=self.value['revision'],manifest=manifest,
                    permission=self.permission_version,retained_until=retention_end(self.value,now).isoformat())
        with self.service.store.queue_write('checkpoint') as db:
            run=self.service._checked(db,self.execution,ctx.token)
            if run['external_pending']:
                raise WorkerError('unsafe_resume')
            db.execute('INSERT INTO worker_steps VALUES(?,?,?,0)',(self.execution,SNAPSHOT,json.dumps(record)))
        self.summary=record
        return ResultEnvelope('completed',0,synthetic=False)


def cache_directory(directory,*,create=False):
    from ctypes import windll
    from d4_workspaces import safe_path
    from dev_acra_c_environment import SYNC_ENVIRONMENT,overlapping_roots,_paths_from_registry
    path=safe_path(directory/CACHE)
    roots=[(k,os.environ[k]) for k in SYNC_ENVIRONMENT if os.environ.get(k)]
    roots.extend(_paths_from_registry())
    roots.extend((k,Path.home()/k) for k in ('Dropbox','iCloudDrive','Google Drive'))
    if windll.kernel32.GetDriveTypeW(path.anchor)!=3 or overlapping_roots([path],roots):
        raise WorkerError('protected_database')
    if create:
        path.mkdir(exist_ok=True)
        if not safe_path(path).is_dir() or shutil.disk_usage(path).free<2*pbf.BB_CAP:
            raise WorkerError('protected_database')
    return path


def manifest_for(path,digest,size,modified,now):
    from ..multi_source.osm_local import ExtractManifest,preflight
    from d4_workspaces import safe_path
    if safe_path(path).stat().st_size!=size:
        raise WorkerError('source_version_changed')
    manifest=ExtractManifest(source_url=pbf.BB_ROOT+pbf.BB_FILE,license='ODbL-1.0',
        attribution=pbf.BB_ATTRIBUTION,data_version=modified,downloaded_at=now,sha256=digest,country_codes=['SG'])
    preflight(path,manifest,pbf.bb_limits())
    return manifest.model_dump(mode='json')


def retained(owner,worker,*,action='read'):
    """Trust the signed scope, completed receipt and original bytes, not the former lease."""
    from d4_workspaces import safe_path
    value,binding=latest(owner,worker)
    now=worker.clock()
    with worker.store.connect() as db:
        rows=db.execute("""SELECT r.*,s.checkpoint_json AS snapshot,a.grant_json,a.revoked
            FROM worker_runs r JOIN worker_steps s ON r.id=s.run_id
            JOIN worker_authorizations a ON r.authorization_id=a.id
            WHERE r.authorization_id GLOB 'dev_bb_*' AND s.step_key=?
            AND r.status='completed' AND r.external_pending=0 ORDER BY r.ended_at DESC""",(SNAPSHOT,))
        for row in rows:
            record=json.loads(row['snapshot'])
            if record['revision']!=value['revision']:
                continue
            if row['revoked']:
                raise WorkerError('authorization_revoked')
            raw=record['manifest']
            received=datetime.fromisoformat(raw['downloaded_at'])
            expires=retention_end(value,received)
            if datetime.fromisoformat(record['retained_until'])!=expires or now<received:
                raise WorkerError('source_rights')
            if expires<=now:
                continue
            allowed(value,binding,now,action,retained_until=expires,fields=FIELDS)
            ticket=DevPbfDelegation.model_validate_json(row['grant_json'])
            op=str(UUID(ticket.authorization_id.removeprefix('dev_bb_')))
            expected=fingerprint(dict(parent=value,operation=op))
            spec=TaskSpec.model_validate_json(row['spec_json'])
            calls=db.execute("""SELECT u.id,u.operation,u.status,u.cost_microusd,s.checkpoint_json
                FROM provider_usage u LEFT JOIN worker_steps s ON u.run_id=s.run_id
                AND s.step_key='geo-receive:'||u.id WHERE u.run_id=? ORDER BY u.id""",(row['id'],)).fetchall()
            if (ticket.authority_id!=binding['worker'] or ticket.actor!=binding['owner']
                    or ticket.authorization_id!=row['authorization_id'] or not ticket.valid_from<=received<ticket.valid_until
                    or ticket.license_version!=expected or spec.osm_pbf_scope_sha256!=expected
                    or task_hash(spec)!=ticket.scope_hash or row['scope_hash']!=ticket.scope_hash
                    or record['permission']!=expected or record['execution']!=row['id']
                    or row['id']!=stable_id(POLICY,worker.authority_id,op,'execution')
                    or row['source_version']!=raw['sha256'] or raw['country_codes']!=['SG']
                    or raw['synthetic'] or raw['source_url']!=pbf.BB_ROOT+pbf.BB_FILE
                    or tuple(x[1] for x in calls)!=StandingPbfRun.operations
                    or any(x[2]!='ok' or x[3]!=0 or not x[4] for x in calls)):
                raise WorkerError('authorization_scope')
            fp=json.loads(calls[-1][4])
            path=safe_path(owner.directory/CACHE/(row['id']+'.osm.pbf'))
            if (fp['execution_id']!=row['id'] or fp['usage_id']!=calls[-1][0]
                    or fp['body_sha256']!=raw['sha256'] or fp['body_state']!='complete'
                    or not path.is_file() or path.stat().st_size!=fp['body_bytes']):
                raise WorkerError('source_version_changed')
            return path,record,ticket.valid_until
    return None


def scan(path,manifest,keywords):
    from ..multi_source.osm_local import LocalOSMSource,SearchRequest
    if len(keywords)>20 or any(not isinstance(k,str) or not 2<=len(k.strip())<=64 or not k.isprintable()
                               for k in keywords):
        raise WorkerError('invalid_input')
    words=tuple(sorted({k.strip().casefold() for k in keywords}))
    scope=pbf.singapore_pbf_review_scope(pbf.ROOT/'config')
    source=LocalOSMSource(options=dict(path=path,manifest=manifest,tag_config=pbf.ROOT/'config/osm_tags.yaml'),
                          singapore_limits=pbf.bb_limits(),target_industries=True,bbbike_contacts=True)
    batch=source.search(SearchRequest(country_code='SG',region=scope['region'],bbox=scope['bbox'],
                                      queries=['configured tags'],max_records=50,max_pages=1),
                        coverage_keywords=words)
    metrics=source.statistics
    report=dict(levels=metrics['coverage'],scan_truncated=batch.truncated,exhaustive=batch.exhaustive,
                errors=batch.invalid,unresolved_geometry=metrics['unresolved_geometry'],
                keyword_digest=fingerprint(list(words)),sample_size=len(batch.candidates),
                target_candidates_only=True,network_requests=metrics['network_requests'])
    rows=[dict(osm_id=c.source_record_id,version=c.source_version,source=c.source_url,
               tags=c.metadata['tags'],latitude=c.latitude,longitude=c.longitude,
               levels=c.metadata['levels'],address=c.address,category=c.basic_category)
          for c in batch.candidates]
    return report,rows


def analyze(owner,worker,path,record,keywords):
    from d4_workspaces import safe_path
    report,rows=scan(path,record['manifest'],keywords)
    # Check the current rights again before returning counts or retaining any samples.
    current=retained(owner,worker,action='derive')
    if not current or current[1]!=record:
        raise WorkerError('source_rights')
    if report['scan_truncated']:
        raise WorkerError('resource_limit')
    projection=safe_path(path.with_suffix('.projection.json'))
    if not keywords and not projection.exists():
        with projection.open('x',encoding='utf8') as out:
            json.dump(dict(snapshot=record,summary=report,rows=rows),out,ensure_ascii=False)
    return dict(coverage=report)


def command(directory,action,*,execute=False,keywords=()):
    from dev_local_owner import DevLocalOwner
    from d4_workspaces import file_lock
    from .service import WorkerService
    owner=DevLocalOwner(directory,read_only=True)
    worker=WorkerService(directory/'worker.sqlite3')
    value,binding=latest(owner,worker)
    cache=cache_directory(directory)
    with file_lock(directory/'dev-bbbike-cache.lock'):
        saved=retained(owner,worker,action='analyze' if action=='dev-analyze' else 'read')
        if saved:
            path,record,expiry=saved
            out=dict(state='retained',execution=record['execution'],external_requests=0,
                     fetch_expired=worker.clock()>=expiry,retained_until=record['retained_until'],
                     sha256=record['manifest']['sha256'],file_bytes=path.stat().st_size)
            if action=='dev-analyze' and execute:
                out.update(analyze(owner,worker,path,record,keywords))
            else:
                from ..multi_source.osm_local import preflight
                preflight(path,record['manifest'],pbf.bb_limits())
            return out
        if action!='dev-fetch' or not execute:
            return dict(state='cache_missing',revision=value['revision'],external_requests=0)
        allowed(value,binding,worker.clock(),'acquire',fields=FIELDS)
        cache_directory(directory,create=True)
        adapter=StandingPbfRun(owner,worker,uuid4())
        adapter.stage()
        Worker(worker,lease_seconds=90).run_once(execution_id=adapter.execution)
        run=worker.run(adapter.execution)
        with worker.store.connect() as db:
            calls=[tuple(r) for r in db.execute('SELECT id,operation,status FROM provider_usage WHERE run_id=? ORDER BY id',
                                               (adapter.execution,))]
        return dict(state=run['status'],execution=adapter.execution,usage=calls,diagnostic=adapter.diagnostic,
                    snapshot=adapter.summary,error=None if run['status']=='completed' else run['error_code'])
