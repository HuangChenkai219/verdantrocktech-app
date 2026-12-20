"""Stage the single DEV_LOCAL C pilot, without reserving requests or dispatching."""
import argparse
from contextlib import closing, contextmanager, ExitStack
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from uuid import uuid4

from alembic import command
from alembic.config import Config
import d4_workspaces as workspaces
from dev_local_owner import DevLocalOwner
from dev_acra_c_pilot import confirm, preview, show_review, _authority
from windows_dev import LaunchError, check_artifact, get_local_api, local_workspace, safe_listener, validate_local
from verdantrock_leads.api.auth import ApiError
from verdantrock_leads.b2b_sources.acra.batch import BatchStore, load_batch_config
from verdantrock_leads.b2b_sources.acra.config import load_acra
from verdantrock_leads.lead_collection.contracts import fingerprint
from verdantrock_leads.storage import make_engine
from verdantrock_leads.worker.acra_pilot import (
    DATASET_ID, LIMITS, LIVE_ACRA_C_ENABLED, PILOT_CANDIDATE_DB, PILOT_DECISION_COMMAND,
    PILOT_PROTOCOL_DB, READINESS_PILOT, SUCCESSOR_PILOT, SUCCESSOR_METADATA_NOT_BEFORE, PilotAuthority,
    decision_parts, readiness_plan_id, readiness_spec,
)
from verdantrock_leads.worker.acra_provider import ProviderRegistry
from verdantrock_leads.worker.contracts import WorkerError
from verdantrock_leads.worker.service import WorkerService


ROOT = Path(__file__).resolve().parents[1]
OWNER_ID = '31d5cc98-770e-4e9d-ae15-114c393627d8'
INTENT_FILE = 'acra-c-pilot-readiness.json'
LOCK_FILE = 'acra-c-pilot-readiness.lock'


def store_paths(directory):
    paths=[workspaces.safe_path(directory/name) for name in (PILOT_CANDIDATE_DB,PILOT_PROTOCOL_DB)]
    historical=[p for p in directory.glob('*.sqlite3') if p not in paths]
    for path in paths:
        if (path.exists() and any(path.samefile(p) for p in historical)
                or any(Path(str(path)+suffix).exists() for suffix in ('-wal','-shm','-journal'))):
            raise ValueError('acra_readiness_store_path_conflict')
    return paths


def inspect_stores(directory, *, metadata_locked=False):
    candidate, protocol=store_paths(directory)
    results={}
    for path,tables in ((candidate,('acra_candidates','acra_observations','review_queue','companies')),
                        (protocol,('jobs','calls','version_batches','version_selections'))):
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True)) as con:
            con.execute('PRAGMA query_only=ON')
            integrity=[row[0] for row in con.execute('PRAGMA integrity_check')]
            foreign_keys=con.execute('PRAGMA foreign_key_check').fetchall()
            counts={table:con.execute(f'SELECT count(*) FROM {table}').fetchone()[0] for table in tables}
            expected=dict(jobs=0,calls=1,version_batches=1,version_selections=1) if metadata_locked and path==protocol else dict.fromkeys(tables,0)
            if integrity!=['ok'] or foreign_keys or counts!=expected:
                raise ValueError('acra_readiness_store_invalid')
            result=dict(path=str(path),revision=con.execute('SELECT version_num FROM alembic_version').fetchone()[0],
                        integrity=integrity,foreign_key_violations=0,row_counts=counts,
                        sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            if path==candidate:
                indexes=con.execute("SELECT name FROM pragma_index_list('acra_candidates') WHERE [unique]=1").fetchall()
                if not any(con.execute('SELECT name FROM pragma_index_info(?)',row).fetchall()==[('uen',)] for row in indexes):
                    raise ValueError('acra_readiness_uen_constraint')
                result['uen_unique']=True
            else:
                catalog=con.execute('SELECT dataset_id,shard,origin,enabled,source_version,schema_hash,synthetic FROM datasets').fetchall()
                if catalog!=[(DATASET_ID,'C','official_page',0,None,None,0)]:
                    raise ValueError('acra_readiness_catalog_drift')
                result['catalog_state']='OFFICIAL_PAGE_ONLY_PENDING_API_DISCOVERY'
            results[path.name]=result
    return results


def provision_stores(directory):
    candidate,protocol=store_paths(directory)
    with TemporaryDirectory(prefix='acra-c-pilot-build-',dir=directory) as temporary:
        staging=Path(temporary)
        if not candidate.exists():
            migration=Config(str(ROOT/'alembic.ini'))
            migration.set_main_option('script_location',str(ROOT/'migrations'))
            migration.set_main_option('sqlalchemy.url','sqlite:///'+(staging/candidate.name).as_posix())
            command.upgrade(migration,'head')
        if not protocol.exists():
            store=BatchStore(staging/protocol.name)
            store.initialize()
            store.import_catalog([dict(dataset_id=DATASET_ID,shard='C',
                name="ACRA Information on Corporate Entities ('C')",source_version=None)],source='official_page')
        # Windows rename refuses to replace existing paths. The pilot lock serializes preparation.
        for path in (candidate,protocol):
            source=staging/path.name
            if source.exists():source.rename(path)
    return inspect_stores(directory)


def assemble_registry(owner, draft):
    candidate,protocol=store_paths(owner.directory)
    if not candidate.is_file() or not protocol.is_file():raise ValueError('acra_readiness_stores_unavailable')
    engine=make_engine('sqlite:///'+candidate.as_posix())
    try:
        registry=ProviderRegistry.for_acra_c_pilot(BatchStore(protocol),engine,load_acra(ROOT/'config'),
            load_batch_config(ROOT/'config'),PilotAuthority(owner.service,draft['owner_employee_id'],draft['operation_id']))
    except BaseException:
        engine.dispose()
        raise
    return registry


def read_intent(owner):
    authority,_,_=_authority(owner,None)
    intent=workspaces.read_json(owner.directory/INTENT_FILE)
    if (intent.get('pilot')!=READINESS_PILOT or intent.get('plan_id')!=readiness_plan_id(authority)
            or intent.get('owner_id')!=OWNER_ID or intent.get('worker_authority')!=authority):
        raise ValueError('acra_readiness_intent_binding')
    return intent


def require_prepared(owner, draft):
    intent=read_intent(owner)
    if any(draft[key]!=intent[key] for key in ('plan_id','operation_id','issued_at')):
        raise ValueError('acra_readiness_intent_binding')
    if draft['owner_employee_id']!=OWNER_ID or fingerprint(draft)!=intent.get('scope_sha256'):
        raise ValueError('acra_readiness_scope_drift')
    current=inspect_stores(owner.directory)
    if {name:value['sha256'] for name,value in current.items()}!=intent.get('store_sha256'):
        raise ValueError('acra_readiness_store_drift')
    return current


def prepared_scope(owner, connection):
    intent=read_intent(owner)
    return preview(owner,connection,intent['operation_id'],issued_at=datetime.fromisoformat(intent['issued_at']),
                   plan_id=intent['plan_id'])


@contextmanager
def idle_or_safe_start(directory, connection, *, background=False):
    """The running read-only desktop may stay open while an inert plan is written."""
    with ExitStack() as stack:
        try:
            stack.enter_context(workspaces.file_lock(directory/'d4-run.lock'))
        except workspaces.WorkspaceError as error:
            if str(error)!='workspace_busy':raise
            run=workspaces.read_run(directory)
            if run and workspaces.process_owned(run,directory):
                raise ValueError('acra_readiness_worker_running') from None
            listener=safe_listener(connection['port'])
            health=get_local_api(connection['port'],'/v1/health')['data']
            if background:
                from dev_local_owner import DevLocalOwner

                owner=DevLocalOwner(directory,read_only=True)
                with owner.service.connect() as con:
                    session={'employee_id':(owner._current(con) or {}).get('id')}
            else:
                session=get_local_api(connection['port'],'/v1/session',token=connection['token'])['data']
            if (health.get('startup_profile')!=listener[2] or health.get('worker_state')!='WORKER_DISABLED'
                    or health.get('scheduler_enabled') is not False or health.get('real_network_enabled') is not False
                    or session.get('employee_id')!=OWNER_ID or listener!=safe_listener(connection['port'])):
                raise ValueError('acra_readiness_safe_start_required') from None
        yield


def prepare(owner, connection):
    if LIVE_ACRA_C_ENABLED or owner.require_existing(connection)['id']!=OWNER_ID:
        raise ValueError('acra_readiness_owner_or_network_boundary')
    directory=owner.directory
    marker=directory/INTENT_FILE
    authority,_,_=_authority(owner,None)
    with workspaces.file_lock(directory/LOCK_FILE):
        if marker.exists():
            intent=read_intent(owner)
            if intent.get('scope_sha256'):
                draft=prepared_scope(owner,connection)
                return draft,require_prepared(owner,draft)
        else:
            if any(path.exists() for path in store_paths(directory)):
                raise ValueError('acra_readiness_unowned_stores')
            issued=datetime.now(timezone.utc)
            intent=dict(pilot=READINESS_PILOT,plan_id=readiness_plan_id(authority),owner_id=OWNER_ID,
                        worker_authority=authority,operation_id=str(uuid4()),issued_at=issued.isoformat())
            workspaces.atomic_json(marker,intent)
        issued=datetime.fromisoformat(intent['issued_at'])
        stores=provision_stores(directory)
        with idle_or_safe_start(directory,connection):
            worker=WorkerService(directory/'worker.sqlite3')
            plan=worker.stage_acra_c_readiness(issued.date())
        draft=prepared_scope(owner,connection)
        if plan['plan_id']!=draft['plan_id'] or plan['scope_hash']!=draft['worker_scope_hash']:
            raise ValueError('acra_readiness_plan_binding')
        registry=assemble_registry(owner,draft)
        registry.adapter.engine.dispose()
        workspaces.atomic_json(marker,intent | dict(scope_sha256=fingerprint(draft),
            store_sha256={name:v['sha256'] for name,v in stores.items()}))
        return draft,require_prepared(owner,draft)


def audit_receipt(owner, draft):
    missing=dict(status='PENDING_OWNER',decisions=[],operation_id=draft['operation_id'],execution_id=draft['execution_id'])
    with owner.service.connect() as con:
        row=con.execute('SELECT digest,result FROM commands WHERE actor=? AND operation_id=?',
                        (draft['owner_employee_id'],draft['operation_id'])).fetchone()
        if not row:return missing
        result=json.loads(row['result'])
        scope_sha=fingerprint(draft)
        expected=fingerprint(dict(action=PILOT_DECISION_COMMAND,target=None,payload={'scope_sha256':scope_sha},revision=None))
        if row['digest']!=expected or result.get('scope_sha256')!=scope_sha or result.get('send_enabled') is not False:
            raise ValueError('acra_readiness_receipt_drift')
        actions=decision_parts(draft)
        decisions=[]
        for item in result['decisions']:
            actual=owner.service.get(item['id'],con=con)
            data=actual['value']
            if (actual['kind']!='acra_c_pilot_decision' or actual['revision']!='0'
                    or actual['owner']!=draft['owner_employee_id'] or data['action']!=item['action']
                    or data['operation_id']!=draft['operation_id'] or data['scope_sha256']!=scope_sha
                    or data['data']!=actions.pop(item['action'],None) or data['send_enabled'] is not False):
                raise ValueError('acra_readiness_decision_drift')
            audits=con.execute('SELECT id FROM audit WHERE actor=? AND target=? AND action=? AND result=?',
                (actual['owner'],actual['id'],'acra_c_pilot_decision_'+item['action'],'success')).fetchall()
            if len(audits)!=1:raise ValueError('acra_readiness_decision_audit')
            decisions.append(dict(item,approved_at=data['approved_at'],audit_id=audits[0][0]))
        if actions:raise ValueError('acra_readiness_decision_missing')
    return missing | dict(status='OWNER_SCOPE_APPROVED',decisions=decisions,scope_sha256=scope_sha)


def execution_gate(draft, receipt):
    return dict(pilot=READINESS_PILOT,plan_id=draft['plan_id'],execution_id=draft['execution_id'],
        scope_sha256=fingerprint(draft),worker_scope_hash=draft['worker_scope_hash'],
        owner_scope_review=receipt['status'],owner_decisions=len(receipt['decisions']),
        dataset_id=DATASET_ID,columns=draft['columns'],filters=draft['filters'],
        worker_authority=draft['worker_authority_id'],rights_grant_status='SCOPE_REVIEW_ONLY' if receipt['decisions'] else 'PENDING_OWNER',
        budget=LIMITS,budget_state='DRAFT_NO_RESERVATION',version_state='PENDING_FIRST_OFFICIAL_METADATA',
        api_version=None,schema_sha256=None,schema_state='PENDING_DISCOVERY',
        execution_authorization='NOT_ISSUED',live_confirmation='NOT_CONFIRMED',
        scheduler='DISABLED_FOR_PILOT',worker_state='WORKER_DISABLED',real_network_enabled=False,
        can_execute=False,final_execute_button_enabled=False)


def locked_metadata(owner, draft):
    from verdantrock_leads.b2b_sources.acra.batch import signature
    _,protocol=store_paths(owner.directory)
    with BatchStore(protocol).connect() as con:
        row=con.execute('''SELECT b.locked_hash,s.initial_schema_json FROM version_batches b
            JOIN version_selections s ON s.authorization_id=b.authorization_id
            WHERE b.execution_id=? AND b.phase='metadata_locked' AND s.selection_index=0''',
            (draft['execution_id'],)).fetchone()
    if row is None:return None
    snapshot=json.loads(row['initial_schema_json'])
    if (signature(snapshot)!=row['locked_hash'] or snapshot['pilot_plan_id']!=draft['plan_id']
            or snapshot['scope_sha256']!=fingerprint(draft) or snapshot['execution_enabled'] is not False
            or snapshot['dataset_id']!=draft['dataset_id']):
        raise ValueError('acra_readiness_metadata_lock_mismatch')
    return snapshot


def successor_reference(owner, connection):
    """Read the historical binding only as a schema and retention reference."""
    from verdantrock_leads.b2b_sources.acra.batch import signature

    previous = prepared_scope(owner, connection)
    snapshot = locked_metadata(owner, previous)
    if (not snapshot or snapshot['execution_id']!=previous['execution_id']
            or snapshot['source_columns']!=53
            or [field['source_field'] for field in snapshot['fields']]!=previous['columns']
            or signature(snapshot['fields'])!=snapshot['projected_schema_sha256']):
        raise ValueError('acra_successor_historical_schema_unverified')
    reference = {key:snapshot[key] for key in ('snapshot_id','execution_id','dataset_id','dataset_version',
        'source_columns','full_source_schema_sha256','projected_schema_sha256','raw_metadata_sha256')}
    return previous, dict(reference, binding_sha256=signature(snapshot),
                          official_last_updated_at=snapshot['timestamps']['lastUpdatedAt'])


def _successor_preview(owner, connection, operation_id, issued_at):
    authority, _, _ = _authority(owner, None)
    scope = preview(owner, connection, operation_id, issued_at=issued_at,
                    plan_id=readiness_plan_id(authority, SUCCESSOR_PILOT))
    spec = readiness_spec(datetime.fromisoformat(scope['issued_at']).date())
    return dict(status='PREVIEW_ONLY', scope=scope, scope_sha256=fingerprint(scope),
        task_spec=spec.model_dump(mode='json'), owner_review=decision_parts(scope),
        budget=dict(maximum=dict(metadata_discovery=1,initiate_download=1,poll_download=2,
            metadata_recheck=1,download_file=1), reserved={'api':0,'file':0},
            http_responses={'api':0,'file':0}, remaining={'api':5,'file':1},
            min_interval_seconds=LIMITS['interval_seconds'], retries=0,
            recover=False, prior_budget_carried_forward=False),
        official_discovery='PENDING', new_snapshot_id=None, dataset_version=None,
        owner_authorization='NOT_ISSUED', can_execute=False)


def successor_proposal(owner, connection, operation_id):
    proposal = _successor_preview(owner, connection, operation_id, datetime.now(timezone.utc))
    scope = proposal['scope']
    with closing(sqlite3.connect(Path(scope['worker_path']).as_uri()+'?mode=ro&immutable=1',uri=True)) as con:
        if (con.execute('SELECT 1 FROM worker_plans WHERE id=?',(scope['plan_id'],)).fetchone()
                or con.execute('SELECT 1 FROM provider_usage WHERE run_id=?',(scope['execution_id'],)).fetchone()
                or con.execute('SELECT 1 FROM worker_runs WHERE id=?',(scope['execution_id'],)).fetchone()):
            raise ValueError('acra_successor_preview_not_unused')
    return proposal


def validate_successor(owner, connection, proposal):
    scope = proposal['scope']
    expected = _successor_preview(owner, connection, scope['operation_id'],
                                  datetime.fromisoformat(scope['issued_at']))
    if expected != proposal or scope['owner_employee_id']!=OWNER_ID:
        raise ValueError('acra_successor_preview_drift')
    return expected['scope']


def require_successor_plan(owner, scope):
    authority, worker_hash, authorization = _authority(owner, scope['plan_id'])
    if (scope['pilot']!=SUCCESSOR_PILOT or scope['plan_id']!=readiness_plan_id(authority,SUCCESSOR_PILOT)
            or worker_hash!=scope['worker_scope_hash'] or authorization is not None):
        raise ValueError('acra_successor_plan_binding')
    if not all(path.is_file() for path in store_paths(owner.directory)):
        raise ValueError('acra_readiness_stores_unavailable')


def load_successor(owner, connection, path):
    return validate_successor(owner, connection, json.loads(Path(path).read_bytes()))


def successor_quota(scope, *, now=None):
    observed = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    receipt = dict(observed_at=observed.isoformat(), not_before=SUCCESSOR_METADATA_NOT_BEFORE,
                   status='DEFERRED_TIME_GATE', daily_reservations=None, daily_cap=LIMITS['api_requests'])
    if observed < datetime.fromisoformat(SUCCESSOR_METADATA_NOT_BEFORE):
        return receipt
    path=workspaces.safe_path(Path(scope['worker_path']))
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as con:
        count=con.execute("SELECT count(*) FROM provider_usage WHERE provider='sg_acra' AND substr(created_at,1,10)=?",
                          (observed.date().isoformat(),)).fetchone()[0]
    return receipt | dict(status='AVAILABLE' if count<LIMITS['api_requests'] else 'BLOCKED_DAILY_QUOTA',
                          daily_reservations=count)


def require_successor_quota(scope):
    if successor_quota(scope)['status']!='AVAILABLE':
        raise ValueError('acra_successor_metadata_time_or_quota')


def native_dialog(title, text, style):
    from ctypes import WinDLL, wintypes
    show=WinDLL('user32').MessageBoxW
    show.argtypes=(wintypes.HWND,wintypes.LPCWSTR,wintypes.LPCWSTR,wintypes.UINT)
    show.restype=wintypes.INT
    return show(None,text,title,style | 0x50000)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation',choices=('prepare','status','review','gate','preview-next'))
    parser.add_argument('--proposal')
    args=parser.parse_args()
    if args.proposal and args.operation not in {'review','gate','status'}:
        parser.error('--proposal is only used with review, gate or status')
    try:
        check_artifact()
        directory=local_workspace(create=False)
        connection=validate_local(directory)
        owner=DevLocalOwner(directory,read_only=args.operation!='review')
        if args.operation=='preview-next':
            print(json.dumps(successor_proposal(owner,connection,str(uuid4())),ensure_ascii=False,indent=2))
            return
        if args.proposal:
            draft=load_successor(owner,connection,args.proposal)
            receipt=audit_receipt(owner,draft)
            if args.operation=='review' and receipt['status']=='PENDING_OWNER':
                if not datetime.fromisoformat(draft['issued_at']) <= datetime.now(timezone.utc) < datetime.fromisoformat(draft['expires_at']):
                    raise ValueError('acra_pilot_scope_changed_or_expired')
                require_successor_quota(draft)
                with workspaces.file_lock(directory/LOCK_FILE), idle_or_safe_start(directory,connection):
                    if show_review(draft,record_review=True,dialog=lambda _,m,t,s:native_dialog(t,m,s)):
                        worker=WorkerService(directory/'worker.sqlite3')
                        worker.stage_acra_c_readiness(datetime.fromisoformat(draft['issued_at']).date(),pilot=SUCCESSOR_PILOT)
                        confirm(owner,connection,draft,fingerprint(draft))
                        receipt=audit_receipt(owner,draft)
                    else:
                        receipt['window_outcome']='CANCELLED_OR_CLOSED'
            print(json.dumps(dict(scope_sha256=fingerprint(draft),receipt=receipt,
                                  source_quota=successor_quota(draft)),ensure_ascii=False,indent=2))
            return
        draft,stores=prepare(owner,connection) if args.operation=='prepare' else (prepared_scope(owner,connection),None)
        locked=locked_metadata(owner,draft) if args.operation in {'status','gate'} else None
        stores=stores or (inspect_stores(directory,metadata_locked=True) if locked else require_prepared(owner,draft))
        receipt=audit_receipt(owner,draft)
        if args.operation=='review' and receipt['status']=='PENDING_OWNER':
            attended=show_review(draft,record_review=True,dialog=lambda _,m,t,s:native_dialog(t,m,s))
            if attended:
                confirm(owner,connection,draft,fingerprint(draft))
                receipt=audit_receipt(owner,draft)
            else:
                receipt['window_outcome']='CANCELLED_OR_CLOSED'
        gate=execution_gate(draft,receipt)
        if locked:
            gate.update(version_state='OFFICIAL_METADATA_LOCKED',api_version=locked['api_endpoint_version'],
                        schema_sha256=locked['projected_schema_sha256'],schema_state='LOCKED',
                        dataset_version=locked['dataset_version'],api_budget_remaining=locked['api_budget_remaining'])
        if args.operation in {'review','gate'}:
            native_dialog('ACRA C · 最终执行预览（发送关闭）',render_gate(gate),0x40)
        print(json.dumps(dict(scope=draft,stores=stores,receipt=receipt,execution_gate=gate),ensure_ascii=False,indent=2))
    except (ApiError,LaunchError,ValueError,OSError,sqlite3.Error,WorkerError,KeyError,TypeError) as err:
        parser.exit(2,f'ACRA C readiness stopped: {getattr(err,"code",None) or str(err)}\n')


def render_gate(gate):
    fields=[f"{field['columnName']} = {field['value']}" for field in gate['filters']]
    metadata='版本与 Schema Hash 待首次官方元数据核验；外部发送关闭。'
    if gate['schema_state']=='LOCKED':
        metadata=(f"官方 Schema 已绑定 {gate['schema_sha256']}\n"
                  f"Dataset 版本 {gate['dataset_version'] or '官方未提供'} · 剩余 API 额度 {gate['api_budget_remaining']}")
    return '\n'.join([
        '真实执行关闭，当前只有只读预览。',
        f"计划 {gate['plan_id']} · 执行 ID {gate['execution_id']}",
        f"范围 SHA256 {gate['scope_sha256']}",f"Worker Authority {gate['worker_authority']}",
        f"ACRA C {gate['dataset_id']}",f"范围审批 {gate['owner_scope_review']} · 权利 {gate['rights_grant_status']}",
        metadata,
        '执行授权未签发 · 真实执行未确认 · Worker 停用 · 本试点 Scheduler 关闭',
        '预算草案：API 5、Poll 2、文件 1、合计 6、2 MiB、20 行、至少 13 秒间隔、零重试、零费用。',
        '筛选：'+'；'.join(fields),'字段：'+'、'.join(gate['columns']),
    ])


if __name__=='__main__':
    main()
