"""One-shot, attended SG contact trials. No launcher, login, fallback or automatic retries."""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import d4_workspaces as workspaces
from dev_acra_c_readiness import safe_listener
from dev_acra_c_review import workspace_binding
from dev_acra_c_rights import require_local_target
from dev_local_owner import DevLocalOwner
from dev_sg_bca_review import verify_parent_window
from windows_dev import MAIN_WINDOW, ROOT, check_artifact, get_local_api, local_workspace, validate_local
from verdantrock_leads.api.auth import Principal
from verdantrock_leads.lead_collection.contracts import fingerprint
from verdantrock_leads.worker.contracts import WorkerError
from verdantrock_leads.worker.runtime import Worker
from verdantrock_leads.worker.service import WorkerService


class NormalModeRequired(Exception):
    pass


def normal(connection):
    listener = safe_listener(connection['port'])
    if listener[2] != 'DEV_LOCAL_NORMAL' or get_local_api(connection['port'], '/v1/health')['data'].get(
            'startup_profile') != listener[2]:
        raise NormalModeRequired
    return listener


def review(directory, connection, prompt, *, title='SG-CONTACT-ACCESS-01'):
    from ctypes import windll, c_void_p
    listener = normal(connection)
    profile = check_artifact()
    user = windll.user32
    user.FindWindowW.restype = c_void_p
    hwnd = user.FindWindowW(None, MAIN_WINDOW)
    verify_parent_window(directory, profile, hwnd)
    binding = workspace_binding(directory, connection)
    require_local_target(binding)
    if user.MessageBoxW(c_void_p(hwnd), prompt, title, 0x124) != 6:
        raise WorkerError('authorization_missing')
    verify_parent_window(directory, profile, hwnd)
    if (validate_local(directory) != connection or normal(connection) != listener
            or workspace_binding(directory, connection) != binding):
        raise WorkerError('authorization_scope')
    require_local_target(binding)
    owner = DevLocalOwner(directory)
    worker = WorkerService(directory/'worker.sqlite3')
    if worker.authority_id != binding['worker_authority']:
        raise WorkerError('authorization_scope')
    return owner, owner.require_existing(connection), worker


def sign(owner, employee, connection, kind, action, operation, payload):
    key = str(operation)
    principal = Principal(employee_id=employee['id'], role='admin', countries=employee['value']['countries'])
    def save(con, _):
        current = owner._current(con)
        if (not current or current['id'] != employee['id']
                or not owner._reusable(con, current, connection, datetime.now(timezone.utc))):
            raise WorkerError('authorization_scope')
        row = owner.service._insert(con, kind, employee['id'], payload, key)
        return {'id': row['id'], **payload}
    owner.service._command(principal, key, None, action, None, payload, save, admin=True)


def footer(directory, connection):
    import dev_sg_overture_review as host
    from verdantrock_leads.worker import sg_contact_footer as trial
    owner, employee, worker = review(directory, connection,
        '仅核对 SG Places 2026-11-18.0 part-00012 的电话、邮箱和来源列块结构。'
        '1 HEAD + 9 Range，最多 1,636,000 B。禁止数据页、统计值查询、业务写入和重试。'
        '原页脚和结构结果仅内存，保留必要执行审计。零费用，是否继续？')
    verifier = host.NativeRangeApproval(owner, connection)
    permission = host.current_permission(owner, connection)
    if permission is None:
        raise WorkerError('source_rights')
    now = worker.clock()
    if host._daily_use(worker, now) + 10 > 24:
        raise WorkerError('request_budget')
    with worker.store.connect() as con:
        previous = con.execute("""SELECT r.authorization_id,e.checkpoint_json FROM worker_runs r
            JOIN worker_steps e ON e.run_id=r.id AND e.step_key='places-etag'
            JOIN worker_steps f ON f.run_id=r.id AND f.step_key='places-footer'
            WHERE json_extract(f.checkpoint_json,'$.sha256')=? AND r.external_pending=0
            AND substr(r.authorization_id,1,?)=? ORDER BY r.created_at DESC LIMIT 1""",
            (trial.FOOTER, len(host.PREFIX), host.PREFIX)).fetchone()
    if not previous:
        raise WorkerError('source_version_changed')
    original = verifier.previous_decision(previous[0])
    scope = host._scope(host.SINGAPORE_ASSET, now)
    if (original.scope.model_copy(update={'etag': None}).scope_hash != scope.scope_hash
            or original.permission_sha256 != fingerprint(permission.model_dump(mode='json'))):
        raise WorkerError('source_version_changed')
    decision = host.RangeDecision(operation_id=trial.OPERATION, owner_id=employee['id'],
        worker_authority=worker.authority_id, target=directory/'leads.sqlite3', scope=scope,
        permission_sha256=original.permission_sha256, contact_footer_etag=json.loads(previous[1])['etag'],
        limits=host.OvertureRangeLimits(max_requests=10, max_bytes=trial.BODY, max_records=1),
        places_limits=host.PlacesLimits(max_records=1), source_daily_requests=24, max_range_bytes=trial.STEP,
        allow_structural_footer_receive=True, issued_at=now,
        valid_until=min(now+timedelta(minutes=5), permission.grant.expires_at),
        excluded_footer_statistics='transient_structure_only', unreviewed_footer_metadata='transient_ignore')
    trial.validate_decision(decision)
    app = host.LeadCollectionService(decision.target, directory/'osm_leads.sqlite3',
        config_dir=ROOT/'config', allow_writes=False, overture_permission=permission)
    sign(owner, employee, connection, 'sg_contacts_footer_once', host.DECISION_ACTION, trial.OPERATION,
         dict(execution=decision.review_payload(), permission=permission.model_dump(mode='json')))
    execution = host.stage_range_review(worker, app, decision, verifier)
    Worker(worker, lease_seconds=90).run_once(execution_id=execution)
    result = host._result(worker, execution)
    if result['state'] == 'completed':
        result['groups'] = worker.provider_registry.adapter.contact_summary
    return result


def osm(directory, connection, *, remaining_only=False):
    from verdantrock_leads.worker import sg_contact_email as trial
    budget = ('仅续授未发送的 contact:email 一次，最多 10 条、64 KiB，不重试 email。'
              if remaining_only else '两次最多 20 条、128 KiB。')
    owner, employee, worker = review(directory, connection,
        'OpenStreetMap / Overpass，© OpenStreetMap contributors，ODbL 1.0。'
        'SG 西区限定企业行业及通用邮箱。仅类型、ID、名称、运营主体、行业和对应邮箱。'
        f'{budget}零费用，无重试。中国本机内存隔离核验，禁止营销、导出及 CRM。是否继续？')
    payload = trial.projection(worker.clock(), employee['id'],remaining_only=remaining_only)
    adapter = trial.MailTrial(worker,owner,connection,employee,payload)
    sign(owner, employee, connection, trial.KIND, trial.ACTION, adapter.operation, payload)
    adapter.stage()
    Worker(worker, lease_seconds=90).run_once(execution_id=adapter.execution)
    run = worker.run(adapter.execution)
    with worker.store.connect() as con:
        calls = con.execute('SELECT count(*) FROM provider_usage WHERE run_id=?',(adapter.execution,)).fetchone()[0]
    return dict(state=run['status'],error=run.get('error_code'),requests=calls,
                entity_bytes=adapter.counter[0],summary=adapter.summary)


def pbf(directory,connection,*,execute):
    from ctypes import windll
    import shutil
    import os
    from dev_acra_c_environment import overlapping_roots, SYNC_ENVIRONMENT, _paths_from_registry
    from verdantrock_leads.worker import sg_pbf_contacts as trial
    from verdantrock_leads.lead_collection.osm_package import SG_PBF_REVIEW_DIRECTORY
    cache=workspaces.safe_path(Path.home()/'.cache')
    target=workspaces.safe_path(directory/SG_PBF_REVIEW_DIRECTORY)
    roots=[(k,os.environ[k]) for k in SYNC_ENVIRONMENT if os.environ.get(k)]
    roots.extend(_paths_from_registry())
    roots.extend((k,Path.home()/k) for k in ('Dropbox','iCloudDrive','Google Drive'))
    if (overlapping_roots([cache,target],roots) or not cache.is_dir() or not target.is_dir()
            or windll.kernel32.GetDriveTypeW(cache.anchor)!=3 or cache.is_relative_to(ROOT)
            or any((p/'.git').exists() for p in (cache,*cache.parents))
            or shutil.disk_usage(cache).free<600000000 or (cache/trial.FILE).exists()):
        raise WorkerError('protected_database')
    owner=DevLocalOwner(directory,read_only=True)
    employee=owner.require_existing(connection)
    worker=WorkerService(directory/'worker.sqlite3')
    preview=trial.ContactRun(owner,connection,worker,employee,cache,worker.clock())
    with worker.store.connect() as con:
        worker._emergency_gate(con,'osm')
        if worker._governed(con) or con.execute('SELECT 1 FROM worker_runs WHERE id=?',(preview.execution,)).fetchone():
            raise WorkerError('unsafe_resume')
    if not execute:
        return dict(state='review_required',requests=0)
    owner, employee, worker = review(directory, connection,
        '本次单次授权：Geofabrik 2026-12-11 MY/SG/BN 区域 PBF（约243 MB），官方 MD5 一次、文件一次，'
        '文件最多260,000,000字节。零费用、不重试。6分钟执行。仅中国本机用户 .cache 和现有隔离 ODbL 区，'
        '原件和结果最多7天，按到期或撤权清理。仅保留新加坡目标行业对象的名称、运营主体、地址、分类、'
        '电话、邮箱、坐标、标识和证据。仅与现有获权 ACRA 身份只读核对。禁止外传、导出、CRM、正式线索及触达。'
        '© OpenStreetMap contributors，ODbL 1.0。是否批准？', title='SG-OSM-PBF-CONTACT-01')
    adapter=trial.ContactRun(owner,connection,worker,employee,cache,worker.clock())
    sign(owner,employee,connection,trial.KIND,trial.ACTION,trial.OP,adapter.payload)
    adapter.stage()
    Worker(worker,lease_seconds=90).run_once(execution_id=adapter.execution)
    run=worker.run(adapter.execution)
    with worker.store.connect() as con:
        history=[tuple(r) for r in con.execute('SELECT id,operation,status FROM provider_usage WHERE run_id=? ORDER BY id',
                                              (adapter.execution,))]
    return dict(state=run['status'],error=run.get('error_code'),usage=history,
                diagnostic=adapter.diagnostic,summary=adapter.summary)


def prior_geofabrik(owner, worker, employee, db):
    from verdantrock_leads.worker import sg_pbf_contacts as trial
    with owner.service.connect() as con:
        previous,actor=trial._verified_decision(con,owner.service,trial.KIND,str(trial.OP),trial.ACTION)
        if actor!=employee['id']:
            raise WorkerError('authorization_scope')
    return trial.prior_facts(db,worker,actor,previous)


def bbbike_review(directory,connection,*,approve):
    """Only the native desktop may authorize closure and a new single-country package."""
    from ctypes import windll
    import os
    from dev_acra_c_environment import overlapping_roots, SYNC_ENVIRONMENT, _paths_from_registry
    from verdantrock_leads.worker import sg_pbf_contacts as trial
    from verdantrock_leads.lead_collection.osm_package import SG_PBF_REVIEW_DIRECTORY
    owner=DevLocalOwner(directory,read_only=True)
    employee=owner.require_existing(connection)
    worker=WorkerService(directory/'worker.sqlite3')
    cache=workspaces.safe_path(trial.bb_cache_root())
    target=workspaces.safe_path(directory/SG_PBF_REVIEW_DIRECTORY)
    roots=[(k,os.environ[k]) for k in SYNC_ENVIRONMENT if os.environ.get(k)]
    roots.extend(_paths_from_registry())
    roots.extend((k,Path.home()/k) for k in ('Dropbox','iCloudDrive','Google Drive'))
    if (overlapping_roots([cache,target],roots) or not cache.is_dir() or not target.is_dir()
            or windll.kernel32.GetDriveTypeW(cache.anchor)!=3 or cache.is_relative_to(ROOT)
            or (target/('sg-contact-'+str(trial.BB_OP)+'.json')).exists()):
        raise WorkerError('protected_database')
    with worker.store.connect() as db:
        worker._emergency_gate(db,'osm')
        if worker._governed(db):
            raise WorkerError('real_network_disabled')
        facts=prior_geofabrik(owner,worker,employee,db)
    if not approve:
        return dict(state='ready_for_owner',previous=facts['outcome'],requests=0)
    owner,employee,worker=review(directory,connection,
        '① 仅异常终结原 Geofabrik 执行。请求 532 保留 UNKNOWN、历史预留和原始回执，不核销，不重发。\n'
        '② 单独批准 BBBike 新加坡 Singapore.osm.pbf，官方校验文件一次、PBF 一次，64 MiB，最多 50 个目标对象。'
        '执行至多 10 分钟且不超过本轮截止时间。零费用，无重试。仅中国本机 Windows 会话临时缓存，'
        'ODbL 隔离结果至多保留 7 天。只提取新加坡名称、运营主体、地址、行业、电话、邮箱、坐标及对象证据，'
        '允许与现有获权 ACRA 身份只读核对。禁止外传、导出、正式线索、CRM 或触达。'
        '© OpenStreetMap contributors，ODbL 1.0。是否同意以上两项？',title='SG-OSM-PBF-CONTACT-01')
    with worker.store.connect() as db:
        if prior_geofabrik(owner,worker,employee,db)!=facts:
            raise WorkerError('revision_conflict')
    now=worker.clock()
    if now>=trial.BB_UNTIL-timedelta(minutes=3):
        raise WorkerError('authorization_expired')
    payload=trial.bb_proposal(now,employee['id'],worker.authority_id,facts)
    sign(owner,employee,connection,trial.BB_KIND,trial.BB_ACTION,trial.BB_OP,payload)
    with owner.service.connect() as con:
        approved,actor=trial._verified_decision(con,owner.service,trial.BB_KIND,str(trial.BB_OP),trial.BB_ACTION)
        if approved!=payload or actor!=employee['id'] or not owner._reusable(con,employee,connection,worker.clock()):
            raise WorkerError('authorization_scope')
    with worker.store.queue_write('control') as db:
        if prior_geofabrik(owner,worker,employee,db)!=facts:
            raise WorkerError('revision_conflict')
        trial.close_prior(db,facts,employee['id'],worker.clock())
    return dict(state='reviewed',previous='closed_unresolved',outcome='UNKNOWN',expires=payload['expires'])


def bbbike_worker(directory,connection,*,execute):
    """A separate local Worker consumes the exact desktop-signed grant, never creates one."""
    import os,tempfile,shutil
    from verdantrock_leads.worker import sg_pbf_contacts as trial
    from verdantrock_leads.lead_collection.osm_package import SG_PBF_REVIEW_DIRECTORY
    owner=DevLocalOwner(directory,read_only=True)
    employee=owner.require_existing(connection)
    worker=WorkerService(directory/'worker.sqlite3')
    if (get_local_api(connection['port'],'/v1/health')['data'].get('startup_profile')!='DEV_LOCAL_NORMAL'
            or 'SG' not in employee['value']['countries']):
        raise NormalModeRequired
    cache=workspaces.safe_path(Path(tempfile.gettempdir()))
    target=workspaces.safe_path(directory/SG_PBF_REVIEW_DIRECTORY)
    with worker.store.connect() as db:
        facts=prior_geofabrik(owner,worker,employee,db)
    now=worker.clock()
    if execute:
        with owner.service.connect() as con:
            signed,actor=trial._verified_decision(con,owner.service,trial.BB_KIND,str(trial.BB_OP),trial.BB_ACTION)
            if actor!=employee['id'] or signed['previous']!=facts or signed['authority']!=worker.authority_id:
                raise WorkerError('authorization_scope')
            now=datetime.fromisoformat(signed['grant']['reviewed_at'])
    adapter=trial.ContactRun(owner,connection,worker,employee,cache,now,previous=facts)
    if (not target.is_dir() or adapter.path.exists() or shutil.disk_usage(cache).free<2*trial.BB_CAP
            or (target/('sg-contact-'+str(trial.BB_OP)+'.json')).exists()):
        raise WorkerError('protected_database')
    with tempfile.TemporaryFile(dir=cache,prefix='sg-pbf-probe-') as f:
        f.write(b'probe')
        f.flush()
        os.fsync(f.fileno())
        f.seek(0)
        if f.read()!=b'probe':
            raise WorkerError('protected_database')
    if not execute:
        return dict(state='worker_cache_ready',requests=0)
    if worker.clock()+timedelta(minutes=3)>=adapter.grant.valid_until:
        raise WorkerError('authorization_expired')
    adapter.stage()
    Worker(worker,lease_seconds=90).run_once(execution_id=adapter.execution)
    run=worker.run(adapter.execution)
    with worker.store.connect() as con:
        history=[tuple(r) for r in con.execute('SELECT id,operation,status FROM provider_usage WHERE run_id=? ORDER BY id',
                                              (adapter.execution,))]
    return dict(state=run['status'],error=run.get('error_code'),usage=history,
                diagnostic=adapter.diagnostic,summary=adapter.summary)


def dev_standing_review(directory,connection,*,revoke=False,execute=False):
    from uuid import uuid4
    from verdantrock_leads.worker import dev_standing as dev
    owner=DevLocalOwner(directory,read_only=True)
    worker=WorkerService(directory/'worker.sqlite3')
    bound=dev.binding_for(owner,worker)
    current=None
    try:
        current,_=dev.latest(owner,worker)
    except WorkerError as exc:
        if exc.code not in ('authorization_missing','authorization_revoked'):
            raise
    if not revoke and current and worker.clock()<datetime.fromisoformat(current['valid_until']):
        return dict(state='already_active',revision=current['revision'],valid_until=current['valid_until'])
    if revoke and current is None:
        return dict(state='inactive')
    if not execute:
        return dict(state='review_required',requests=0)
    message=('撤销 DEV_LOCAL_STANDING_V1，停止后续采集与本策略缓存使用，保留历史账本。确认？'
             if revoke else
             '批准本机开发常设策略 90 天，绑定现有 Windows Owner 和 Worker。新加坡仅 BBBike 单国 PBF，'
             '零费用，定时默认关闭。允许已委派 Worker 在正常模式下独立执行，无需保持登录。'
             '每天 UTC 最多 6 次 BBBike 请求，同源 OSM 总上限 8 次（含既有预留），真实并发全局 2、同源 1。'
             '每次至多校验文件和 PBF 各一次，无重试，64 MiB。中国本机隔离缓存原件及结果最多 30 天且不超过使用权期限。'
             '允许复读、调整本地行业与关键词、统计、解析及双方获准的身份关联。仅新加坡企业名称、运营主体、'
             '地址、行业及产品标签、电话、邮箱、位置与来源证据。全量计数，保存最多 50 个对象。'
             '禁止正式入库、CRM、导出、外传和触达。© OpenStreetMap contributors，ODbL 1.0。确认？')
    owner,employee,worker=review(directory,connection,message,title=dev.POLICY)
    if dev.binding_for(owner,worker)!=bound:
        raise WorkerError('authorization_scope')
    operation=uuid4()
    payload=dev.policy(bound,str(operation),worker.clock())
    if revoke:
        payload=dict(revision=str(operation),binding=bound,policy=dev.POLICY,revoked=True,
                     previous=current['revision'],issued_at=worker.clock().isoformat())
    sign(owner,employee,connection,dev.KIND,dev.ACTION,operation,payload)
    if revoke:
        return dict(state='revoked',revision=str(operation))
    verified,_=dev.latest(owner,worker)
    if verified!=payload:
        raise WorkerError('revision_conflict')
    return dict(state='active',revision=verified['revision'],valid_until=verified['valid_until'])


def bca_formal_baseline(connection):
    """Only compare permitted local SG identities. An incomplete view is not an empty baseline."""
    from uuid import UUID
    from verdantrock_leads.lead_collection.contracts import stable_id
    try:
        page = get_local_api(connection['port'], '/v1/formal-leads?limit=100', token=connection['token'])['data']
        if page['partial'] is not False or page['next_offset'] is not None or page['total'] != len(page['items']):
            return None
        ids = set()
        for item in page['items']:
            identity = str(UUID(item['enterprise_id']))
            if (item['country_code'] != 'SG' or item['state'] not in ('prospect', 'converted')
                    or item['id'] != stable_id('formal_sales_lead', identity)):
                return None
            ids.add(identity)
        return ids if len(ids) == page['total'] else None
    except (OSError, RuntimeError, KeyError, TypeError, ValueError, AttributeError):
        return None


def bca_receipt(db, execution):
    from verdantrock_leads.worker.sg_bca_bulk import BulkLookup
    run = db.execute('SELECT status,error_code,external_pending,receipt_json FROM worker_runs WHERE id=?',
                     (execution,)).fetchone()
    if not run:
        return None
    calls = [tuple(r) for r in db.execute(
        "SELECT id,operation,status FROM provider_usage WHERE run_id=? AND provider='sg_bca'", (execution,))]
    receipt = json.loads(run['receipt_json']) if run['receipt_json'] else {}
    if receipt and (receipt.get('synthetic') is not False or receipt.get('execution_id') != execution):
        raise WorkerError('authorization_scope')
    success = run['status'] in ('completed', 'partial')
    summary = None
    if success:
        if (run['external_pending'] or len(calls) != 1 or calls[0][1:] != (BulkLookup.operation, 'ok')
                or receipt.get('actual_requests') != 1 or receipt.get('status') != run['status']):
            raise WorkerError('unsafe_resume')
        saved = db.execute('SELECT checkpoint_json FROM worker_steps WHERE run_id=? AND step_key=?',
                           (execution, f'bca-summary:{calls[0][0]}')).fetchone()
        if not saved or (summary := json.loads(saved[0]))['rows'] != receipt.get('processed_records'):
            raise WorkerError('unsafe_resume')
    return dict(state=run['status'], error=None if success else run['error_code'], execution=execution,
                external_pending=bool(run['external_pending']), usage=calls,
                summary=summary)


def bca_bulk(directory, connection, action, execute):
    from uuid import uuid4
    from verdantrock_leads.worker import sg_bca_bulk as trial
    owner = DevLocalOwner(directory, read_only=True)
    worker = WorkerService(directory/'worker.sqlite3')
    parent, _ = trial.dev.latest(owner, worker)
    current = None
    try:
        current = trial.latest(owner, worker)
    except WorkerError as exc:
        if exc.code != 'authorization_missing':
            raise
    previous = ''
    if current:
        execution = trial.bca.lookup_execution_id(worker.authority_id, current['revision'])
        with worker.store.connect() as db:
            receipt = bca_receipt(db, execution)
        if receipt:
            if (action == 'bca-review' and current['parser'] != trial.PARSER
                    and receipt['state'] == 'failed' and receipt['error'] == 'response_format'
                    and not receipt['external_pending'] and len(receipt['usage']) == 1
                    and receipt['usage'][0][1:] == (trial.BulkLookup.operation, 'format_error')):
                previous = ('上次请求已结算，投影校验失败，未保留原文。已更新解析器。'
                            '本次将另外允许同一首页一次新请求，不增加样本范围。\n')
                current = None
            else:
                return dict(receipt, new_requests=0, source=trial.bca.SOURCE, licence=trial.bca.LICENCE,
                            accessed=current['issued_at'])
    with worker.store.connect() as db:
        trial.bca.require_lookup_available(worker, db)
    if action == 'bca-revoke':
        if not current or not execute:
            return dict(state='inactive' if not current else 'review_required')
        owner, employee, worker = review(directory, connection, '撤销尚未执行的 BCA CR10B 补充授权？',
                                         title='SG-BCA-BULK-CONTACT-01')
        key = uuid4()
        sign(owner, employee, connection, trial.KIND, trial.ACTION, key,
             dict(revision=str(key), previous=current['revision'], revoked=True))
        return dict(state='revoked')
    if current and worker.clock() >= datetime.fromisoformat(current['valid_until']):
        raise WorkerError('authorization_expired')
    if not execute:
        return dict(state='review_required' if not current else 'approved', external_requests=0)
    if not current:
        if action != 'bca-review':
            raise WorkerError('authorization_missing')
        message = ('仅补充 DEV_LOCAL_STANDING_V1，绑定当前 Owner、工作区和 Worker。\n'
                   '确认已核对来源许可和业务联系方式处理依据，批准新加坡 BCA Listing of Registered Contractors '
                   '（2026-01-12 目录）CR10B 一次查询？30 分钟内有效，最多 10 行、256 KiB，零费用，'
                   '不分页、不重试、不定时。\n仅公司名称、UEN、类别、到期日、门牌、街道、单元、楼名及 '
                   'tel_no 公开业务电话，排除私人信息。仅中国本机内存分析、与可用正式线索企业 ID 去重。'
                   '只留汇总和执行审计，不留原文，禁止业务写入、导出、外传及触达。'
                   '确认后允许委派 Worker 无需登录执行。\n' + trial.bca.SOURCE + '\n' + trial.bca.LICENCE)
        owner, employee, worker = review(directory, connection, previous + message, title='SG-BCA-BULK-CONTACT-01')
        if trial.dev.latest(owner, worker)[0] != parent or employee['id'] != parent['binding']['owner']:
            raise WorkerError('authorization_scope')
        key = uuid4()
        payload = trial.supplement(parent, key, worker.clock())
        sign(owner, employee, connection, trial.KIND, trial.ACTION, key, payload)
        current = trial.latest(owner, worker)
        if current != payload:
            raise WorkerError('revision_conflict')
    if action == 'bca-review':
        return dict(state='approved', valid_until=current['valid_until'], external_requests=0)
    normal(connection)
    adapter = trial.BulkLookup(worker, current['revision'], current['binding']['owner'],
        datetime.fromisoformat(current['issued_at']), datetime.fromisoformat(current['valid_until']),
        owner=owner, baseline=bca_formal_baseline(connection))
    adapter.stage(worker)
    Worker(worker, lease_seconds=90).run_once(execution_id=adapter.execution)
    with worker.store.connect() as db:
        receipt = bca_receipt(db, adapter.execution)
    return dict(receipt, new_requests=len(receipt['usage']), source=trial.bca.SOURCE, licence=trial.bca.LICENCE,
                accessed=current['issued_at'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial', choices=('footer', 'osm', 'osm-contact-only','sg-pbf','bbbike-review','bbbike-worker',
                                          'dev-review','dev-revoke','dev-fetch','dev-analyze','dev-status',
                                          'bca-review','bca-fetch','bca-revoke','bca-leads-review',
                                          'bca-leads-fetch','bca-leads-status','bca-leads-revoke','bca-leads-admit',
                                          'bca-scale-review','bca-scale-revoke','bca-scale-status'))
    parser.add_argument('--keyword',action='append',default=[])
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    directory = local_workspace(create=False)
    connection = validate_local(directory)
    if args.keyword and args.trial!='dev-analyze':
        raise WorkerError('invalid_input')
    if args.trial.startswith('bca-'):
        with workspaces.file_lock(directory/'dev-standing-review.lock'):
            if args.trial.startswith('bca-scale-'):
                from dev_sg_bca_scale import review_product, status
                if args.trial=='bca-scale-status' or not args.execute:
                    return status(directory)
                value = review_product(directory,connection,revoke=args.trial=='bca-scale-revoke')
                return dict(state='active' if value else 'inactive',external_requests=0)
            if args.trial.startswith('bca-leads-'):
                from dev_sg_bca_leads import command
                return command(directory, connection, args.trial, args.execute)
            return bca_bulk(directory, connection, args.trial, args.execute)
    if args.trial in ('dev-review','dev-revoke'):
        normal(connection)
        with workspaces.file_lock(directory/'dev-standing-review.lock'):
            return dev_standing_review(directory,connection,revoke=args.trial=='dev-revoke',execute=args.execute)
    if args.trial in ('dev-fetch','dev-analyze','dev-status'):
        from verdantrock_leads.worker import dev_standing as dev
        return dev.command(directory,args.trial,execute=args.execute,keywords=args.keyword)
    if args.trial=='bbbike-worker':
        if not args.execute:
            return bbbike_worker(directory,connection,execute=False)
        with workspaces.file_lock(directory/'sg-osm-review.lock'):
            return bbbike_worker(directory,connection,execute=True)
    normal(connection)
    if args.trial=='bbbike-review':
        if not args.execute:
            return bbbike_review(directory,connection,approve=False)
        with workspaces.file_lock(directory/'sg-osm-review.lock'):
            return bbbike_review(directory,connection,approve=True)
    if args.trial=='sg-pbf':
        if not args.execute:
            return pbf(directory,connection,execute=False)
        with workspaces.file_lock(directory/'sg-osm-review.lock'):
            return pbf(directory,connection,execute=True)
    if not args.execute:
        return dict(state='normal_host_only', execution=False)
    with workspaces.file_lock(directory/('sg-overture-review.lock' if args.trial=='footer' else 'sg-contact-email.lock')):
        if args.trial == 'footer':
            return footer(directory, connection)
        return osm(directory,connection,remaining_only=args.trial=='osm-contact-only')


if __name__ == '__main__':
    try:
        print(json.dumps(main(), ensure_ascii=True))
    except NormalModeRequired:
        print(json.dumps(dict(state='blocked', reason='normal_mode_required', requests=0, entity_bytes=0)))
        sys.exit(1)
    except Exception as exc:
        print(json.dumps(dict(state='blocked', reason=exc.code if isinstance(exc, WorkerError) else type(exc).__name__)))
        sys.exit(1)
