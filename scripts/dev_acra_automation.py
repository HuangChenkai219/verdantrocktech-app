"""Unified DEV_LOCAL host for scoped collection automation."""
from datetime import datetime, timedelta, timezone
import sqlite3
from threading import Event, Thread
from uuid import UUID

import d4_workspaces as workspaces
from dev_acra_c_readiness import idle_or_safe_start
from dev_acra_c_review import actual_stores, read_db
from dev_acra_collection import _dispatch
from dev_local_owner import DevLocalOwner
from verdantrock_leads.api.auth import ApiError, Principal
from verdantrock_leads.b2b_sources.acra.batch import BatchStore
from verdantrock_leads.b2b_sources.acra.collection_plan import IndustryQuery, exact_queries
from verdantrock_leads.b2b_sources.acra.isolated_candidates import CandidateStore
from verdantrock_leads.b2b_sources.acra.observed_stores import ObservedStoreSeal, describe
from verdantrock_leads.b2b_sources.acra.rights_revisions import RightsRegistry, RightsError
from verdantrock_leads.lead_collection.contracts import stable_id
from verdantrock_leads.worker.acra_automation_schedule import AcraAutomationSchedule, evaluate_schedule, occurrence_keys
from verdantrock_leads.worker import acra_wide_background, acra_wide_campaign
from verdantrock_leads.worker.acra_quota import AcraCQuota, require_source_available, source_cooldown
from verdantrock_leads.worker.acra_standing import (
    CONFIG_ACTION, CONFIG_KIND, StandingScope, configuration, configure, derive_batch, review, standing,
)
from verdantrock_leads.worker.collection_live import (
    PLAN_KIND, STANDING_QUEUE, _batch, _verified_decision, approve_collection_rights, collection_terms, last_batch,
    policy, standing_datasets, summary,
)
from verdantrock_leads.worker.contracts import WorkerError
from verdantrock_leads.worker.observed_live import unfinished_execution
from verdantrock_leads.worker.service import WorkerService
from windows_dev import artifact_path, check_artifact, existing_dev_window, validate_local


def _targets(directory, connection, *, background=False, check_region=True):
    from dev_acra_c_rights import require_local_target

    owner=DevLocalOwner(directory)
    stores=actual_stores(directory,connection,background=background)
    registry=RightsRegistry(owner.service,stores['rights_registry'].binding)
    if check_region:
        require_local_target(registry.binding)
    worker=WorkerService(directory/'worker.sqlite3')
    return owner,stores,registry,worker


def _dispatch_batch(worker,registry,stores,draft,employee,*,allow_dispatch=None):
    def next_child():
        if allow_dispatch is not None and not allow_dispatch():
            return False
        delegation=draft['delegation']
        if delegation['trigger']=='manual':
            return True
        config=configuration(registry)
        return bool(config and config['settings']['enabled'] and config['revision']==delegation['schedule_revision'])

    return _dispatch(worker,registry,stores,draft,employee,None,CandidateStore(stores['candidate']),allow_next=next_child)


def _start(directory,connection,operation,shards,records,*,mode,settings_revision=None,query=None,queries=None,
           resume_manual=False,allow_dispatch=None):
    background=mode=='schedule' or resume_manual
    with workspaces.file_lock(directory/'acra-c-pilot-readiness.lock'),idle_or_safe_start(directory,connection,background=background):
        _,stores,registry,worker=_targets(directory,connection,background=background)
        # Check before creating a durable draft as well as at Worker stage/claim.
        # A slot that elapsed during an emergency must not run on reopening.
        with worker.store.connect() as con:
            worker._emergency_gate(con,'sg_acra')
            gate=worker.emergency_state(connection=con)
        if mode=='schedule' and gate['updated_at']:
            config=configuration(registry)
            if not config or settings_revision!=config['revision']:
                raise WorkerError('plan_paused')
            configured=AcraAutomationSchedule.model_validate(config['settings'])
            reopened=datetime.fromisoformat(gate['updated_at'])
            due=evaluate_schedule(configured,now=registry.clock(),
                next_run_at=evaluate_schedule(configured,now=datetime.fromisoformat(config['activated_at']),
                                              next_run_at=None).next_run_at)
            if due.due_at and due.due_at<=reopened:
                return
        prior=last_batch(registry)
        progress=summary(registry,worker,CandidateStore(stores['candidate']))
        if allow_dispatch is not None and not allow_dispatch():
            return progress
        if prior and prior[0]['batch_id']==str(operation):
            if ((mode=='schedule' or (resume_manual and prior[0]['delegation'].get('queue')==STANDING_QUEUE))
                    and progress['state']=='running' and
                    all(row['status']!='running' for row in progress['children'])):
                with read_db(worker.path) as con:
                    require_source_available(con,registry.clock())
                return _dispatch_batch(worker,registry,stores,*prior,allow_dispatch=allow_dispatch)
            return progress
        if resume_manual:
            raise WorkerError('unsafe_resume')
        if progress and progress['state'] in {'running','waiting_budget','paused','pausing','stopping','needs_reconciliation'}:
            raise WorkerError('unsafe_resume')
        with read_db(worker.path) as con:
            require_source_available(con,registry.clock())
            if progress and progress['state']=='source_blocked':
                failures={row['execution_id'] for row in progress['children'] if row['error']}
                if not source_cooldown(con) or not failures or any(not con.execute(
                    "SELECT 1 FROM worker_provider_calls WHERE run_id=? AND http_status=429 AND acknowledged=1",
                    (execution,)).fetchone() for execution in failures):
                    raise WorkerError('unsafe_resume')
            if unfinished_execution(con):
                raise WorkerError('unsafe_resume')
            used=AcraCQuota(30).day_usage(con,registry.clock())[0]
        _,employee=standing(registry)
        seal=ObservedStoreSeal(registry.binding,describe(stores['candidate'],stores['protocol'],registry.binding['candidate_authority']))
        draft,excluded=derive_batch(registry,seal,operation,shards,records=records,used=used,mode=mode,
                                   schedule_revision=settings_revision,query=query,queries=queries)
        if draft is None:
            return dict(state='excluded',excluded=excluded)
        return _dispatch_batch(worker,registry,stores,draft,employee,allow_dispatch=allow_dispatch)


def native_action(directory,connection,args,dialog):
    owner,stores,registry,worker=_targets(directory,connection)
    employee=owner.require_existing(connection)
    actor=Principal(employee_id=employee['id'],role='admin',countries=employee['value']['countries'])

    def verify(con):
        current=owner._current(con)
        return current if owner._reusable(con,current,connection,registry.clock()) else None

    action=args.acra_automation
    operation=str(args.automation_operation)
    shards=args.collection_shard or []
    raw_queries=getattr(args,'collection_query',None)
    code=getattr(args,'collection_code',None)
    try:
        if raw_queries is not None:
            if code is not None or action not in {'manual','approve','approve-sources','configure'}:
                raise ValueError('invalid_batch_selection')
            queries=exact_queries(queries=[{'code':code,'side':side}
                                           for code,side in (value.split(':') for value in raw_queries)])
        else:
            queries=exact_queries(IndustryQuery(code=code or '23951',side=getattr(args,'collection_side','primary')))
    except ValueError:
        raise WorkerError('authorization_scope') from None
    query=queries[0]
    filter_label='、'.join(f'{"主" if item.side=="primary" else "次"}行业 SSIC {item.code}' for item in queries)
    if action=='manual':
        result=_start(directory,connection,args.automation_operation,shards,args.collection_records,mode='manual',queries=queries)
        # The batch status API owns the child list. Keep the native receipt bounded.
        return {key:result[key] for key in ('state','batch_id','error') if key in result} if len(queries)>1 else result
    if action=='approve-sources':
        datasets=tuple(row for row in standing_datasets() if row.shard in shards)
        if not datasets or len(datasets)!=len(shards):
            raise WorkerError('authorization_scope')
        content='\n'.join(f'{row.shard} · {row.dataset_id}' for row in datasets)
        if dialog(None,f'{content}\n批准这些数据集的中国本机隔离使用权？仅原九字段、{filter_label}、'
                  'Local Company、Live Company、原留存规则。主动扩展会生成新的权利修订，历史内容可能需重新核验，'
                  '执行新权利仍须常设授权。',
                  'ACRA · 数据集权利',0x124)!=6:
            return dict(state='cancelled')
        with workspaces.file_lock(directory/'acra-c-pilot-readiness.lock'),idle_or_safe_start(directory,connection):
            owner._backup()
            pending=[]
            queries_by_dataset={}
            for row in datasets:
                try:
                    previous=registry.for_dataset(row).require()
                except RightsError:
                    previous=None
                missing_queries=[item for item in queries if not previous or not previous.permits(item)]
                if not missing_queries:
                    continue
                if previous and previous.terms!=collection_terms():
                    raise WorkerError('source_rights')
                pending.append(row)
                queries_by_dataset[row.dataset_id]=[*previous.approved_queries,*missing_queries] if previous else missing_queries
            if pending:
                approve_collection_rights(registry,actor,operation,collection_terms(),pending,
                                          verify_owner=verify,standing_scope=True,queries_by_dataset=queries_by_dataset)
            protocol=BatchStore(stores['protocol'])
            installed={row['dataset_id'] for row in protocol.datasets()}
            missing=[row.model_dump() for row in datasets if row.dataset_id not in installed]
            if missing:
                protocol.import_catalog(missing,source='official_page')
        return dict(state='approved')
    if action=='configure':
        times=args.auto_time or ['08:00']
        if isinstance(times,str):
            times=[times]
        settings=AcraAutomationSchedule(enabled=args.auto_enabled,local_time=times[0],
                                       joint_overture=getattr(args,'joint_overture',False),
                                       local_times=times if len(times)>1 else None,timezone=args.auto_timezone,
                                       missed_policy=args.auto_missed,shards=shards,background=getattr(args,'auto_background',False),
                                       query=query if raw_queries is None and query!=IndustryQuery() else None,
                                       queries=queries if raw_queries is not None else None)
        if settings.enabled and dialog(None,
            ('联合计划：主窗口打开时，每个时段最多派发一组已独立批准的 Overture 数据。\n' if settings.joint_overture else '单源计划：Overture 保持原独立队列。\n')+
            f'允许在{"关闭窗口后继续后台运行" if settings.background else "主窗口运行期间"}，于 '
            f'{settings.timezone} 每日 {"、".join(settings.schedule_times)} 自动采集 {"、".join(shards)}，{filter_label}？'
            f'\n以当前常设授权、逐数据集权利、{policy(registry)} 次内部共享日额度和零费用为限。可随时关闭。',
            'ACRA · 自动采集启用',0x124)!=6:
            return dict(state='cancelled')
        configure(registry,actor,operation,settings,verify_owner=verify)
        return dict(state='configured')
    if action=='close-unresolved':
        from verdantrock_leads.worker.acra_reconciliation import close_unresolved, preview_closure

        batch=str(args.batch_id)
        execution=str(args.automation_execution)
        with workspaces.file_lock(directory/'acra-c-pilot-readiness.lock'),idle_or_safe_start(directory,connection):
            proof=preview_closure(registry,worker,batch,execution)
            if dialog(None,'终结这一条待对账执行？原结果保留为未知，原请求预算及诊断保留，原请求不会重发。',
                      'ACRA · 定向对账',0x124)!=6:
                return dict(state='cancelled')
            return close_unresolved(registry,worker,actor,operation,batch,execution,proof['revision'],verify_owner=verify)
    scope=StandingScope(shards=shards,max_daily_slots=getattr(args,'auto_slots',1),
                        validity_days=getattr(args,'auto_valid_days',30),daily_requests=policy(registry),
                        queries={shard:queries for shard in shards} if queries!=[IndustryQuery()] else {}) if action=='approve' else None
    if action=='approve':
        for shard in shards:
            if shard=='Others':
                with read_db(worker.path) as con:
                    if unfinished_execution(con):
                        raise WorkerError('unsafe_resume')
    notice=('撤销常设执行权威？系统暂停后续请求，原任务、预算、数据权利及历史保留。' if action=='revoke' else
            f'{"、".join(shards)}，{filter_label}、Local Company、Live Company、原九字段。\n'
            f'当前中国本机隔离库。此操作更新当前常设授权。允许手动操作、每日最多 {scope.max_daily_slots} 个自动时段，'
            f'{scope.daily_requests} 次内部共享日额度，'
            '每子任务最多 5 次 API 和 1 次文件 GET、20 条、2 MiB、并发 1、零费用。'
            '已收到 502、503 或 504 的前置 Metadata 最多重试一次，占用一个 Poll 名额。\n'
            f'批准自签发最多 {scope.validity_days} 日，遇权利到期提前结束，可随时撤销。授权与自动开关独立。')
    if dialog(None,notice,'ACRA · 常设执行授权',0x124)!=6:
        return dict(state='cancelled')
    owner._backup()
    result=review(registry,actor,operation,scope,verify_owner=verify,revoked=action=='revoke')
    return dict(state='revoked' if result['revoked'] else 'approved')


def _schedule_operation(registry, due_at):
    utc_slot = due_at.astimezone(timezone.utc)
    workspace = registry.binding['workspace_id']
    # An original schedule may have assigned this instant to a different local day.
    utc_day = utc_slot.date()
    legacy_keys = tuple(stable_id('acra-standing-daily', workspace,
                                  f'daily:{utc_day + timedelta(days=offset)}') for offset in (-1, 0, 1))
    with registry.management.connect() as con:
        rows = con.execute('SELECT natural_key FROM objects WHERE kind=? AND natural_key IN (?,?,?)',
                           (PLAN_KIND, *legacy_keys)).fetchall()
        for (legacy,) in rows:
            draft,_ = _batch(con,registry,legacy)
            previous, _ = _verified_decision(con,registry.management,CONFIG_KIND,
                draft['delegation']['schedule_revision'],CONFIG_ACTION)
            old = AcraAutomationSchedule.model_validate(previous['settings'])
            old_day, _ = occurrence_keys(old, utc_slot)
            if (legacy == stable_id('acra-standing-daily', workspace, old_day)
                    and evaluate_schedule(old, now=utc_slot, next_run_at=None).due_at == utc_slot):
                return UUID(legacy)
    return UUID(stable_id('acra-standing-daily', workspace, 'utc:' + utc_slot.isoformat()))


def scheduled_tick(directory,connection,*,resume_manual=False,allow_dispatch=None):
    if allow_dispatch is not None and not allow_dispatch():
        return
    _,stores,registry,worker=_targets(directory,connection,background=True,check_region=False)
    prior=last_batch(registry)
    if resume_manual and prior:
        draft=prior[0]
        delegation=draft.get('delegation') or {}
        if delegation.get('queue')==STANDING_QUEUE and delegation.get('trigger')=='manual':
            progress=summary(registry,worker,CandidateStore(stores['candidate']),latest=prior)
            if progress['state']=='running' and all(row['status']!='running' for row in progress['children']):
                return _start(directory,connection,UUID(draft['batch_id']),(),0,mode='manual',
                              resume_manual=True,allow_dispatch=allow_dispatch)
            if progress['state'] in {'waiting_budget','paused','pausing','stopping','needs_reconciliation'}:
                return
    config=configuration(registry)
    if not config or not config['settings']['enabled']:
        return
    settings=AcraAutomationSchedule.model_validate(config['settings'])
    opened=datetime.fromisoformat(config['activated_at'])
    cursor=evaluate_schedule(settings,now=opened,next_run_at=None).next_run_at
    now=registry.clock()
    due=evaluate_schedule(settings,now=now,next_run_at=cursor)
    grant,_=standing(registry)
    if (config['grant_revision']!=grant['revision'] or
            len(settings.schedule_times)>grant['scope']['max_daily_slots']):
        raise WorkerError('authorization_scope')
    operation=None
    if prior:
        draft=prior[0]
        delegation=draft.get('delegation') or {}
        if (delegation.get('trigger')=='schedule' and delegation.get('schedule_revision')==config['revision']
                and now<datetime.fromisoformat(draft['valid_until'])):
            progress=summary(registry,worker,CandidateStore(stores['candidate']),latest=prior)
            if progress['state']=='running' and all(row['status']!='running' for row in progress['children']):
                operation=UUID(draft['batch_id'])
            elif progress['state'] in {'waiting_budget','paused','pausing','stopping','needs_reconciliation'}:
                return
    if operation is None and due.due_at:
        operation=_schedule_operation(registry,due.due_at)
    if operation is not None:
        _start(directory,connection,operation,settings.shards,grant['scope']['max_records'],mode='schedule',
               settings_revision=config['revision'],queries=settings.industry_queries,allow_dispatch=allow_dispatch)


def joint_tick(directory, connection, window_open, dispatch):
    """Schedule the existing finite Overture lane, never grant it new work or quota."""
    if not window_open():
        return
    owner, _, registry, worker = _targets(directory,connection,background=True,check_region=False)
    config = configuration(registry)
    if not config or not config['settings'].get('joint_overture'):
        return dispatch(directory,connection,allow_dispatch=window_open)
    settings = AcraAutomationSchedule.model_validate(config['settings'])
    if not settings.enabled:
        return
    activated = datetime.fromisoformat(config['activated_at'])
    cursor = evaluate_schedule(settings,now=activated,next_run_at=None).next_run_at
    due = evaluate_schedule(settings,now=registry.clock(),next_run_at=cursor).due_at
    if not due:
        return
    grant, employee = standing(registry)
    if (grant['revision']!=config['grant_revision'] or not grant['scope']['automatic']
            or len(settings.schedule_times)>grant['scope']['max_daily_slots']):
        raise WorkerError('authorization_scope')
    current = owner.require_existing(connection)
    if current['id']!=employee or 'SG' not in current['value']['countries']:
        raise WorkerError('authorization_scope')
    actor=Principal(employee_id=employee,role='admin',countries=current['value']['countries'])
    key=stable_id('sg-overture-daily',registry.binding['workspace_id'],due.astimezone(timezone.utc).isoformat())
    def permitted():
        if not window_open() or configuration(registry)!=config:
            return False
        with worker.store.connect() as db:
            worker._emergency_gate(db,'overture')
            gate=worker.emergency_state(connection=db)
        return not gate['updated_at'] or due>datetime.fromisoformat(gate['updated_at'])
    if not permitted():
        return
    # Reserve one opportunity, not one network request. The original batch still
    # verifies its own signed plan, Worker binding, group, expiry and UsageLedger.
    fresh=False
    def claim(db,_):
        nonlocal fresh
        if configuration(registry,con=db)!=config:
            raise ApiError('revision_conflict',409)
        fresh=True
        return dict(id=key,schedule=config['revision'],due=due.isoformat())
    registry.management._command(actor,key,None,'sg_joint_overture_slot',None,
        dict(slot=due.isoformat()),claim,admin=True)
    if fresh and permitted():
        return dispatch(directory,connection,allow_dispatch=permitted)


def background_enabled(directory, connection):
    _,_,registry,_=_targets(directory,connection,background=True,check_region=False)
    config=configuration(registry)
    if not config or not config['settings']['enabled'] or not config['settings']['background']:
        return False
    grant,_=standing(registry)
    return grant['revision']==config['grant_revision'] and grant['scope']['automatic']


def wide_background_enabled(directory, connection):
    _, _, registry, worker = _targets(directory, connection, background=True, check_region=False)
    grant, _ = acra_wide_campaign.current(registry)
    if not grant or not acra_wide_background.enabled(registry, grant['campaign_id']):
        return False
    status = acra_wide_campaign.status(worker, registry)
    return status.get('campaign_id') == grant['campaign_id'] and status['state'] in acra_wide_background.CONTINUABLE_STATES


def native_wide_background(directory, connection, operation, enable, dialog):
    from dev_acra_c_readiness import safe_listener
    from windows_dev import get_local_api

    owner, _, registry, worker = _targets(directory, connection)
    employee = owner.require_existing(connection)
    actor = Principal(employee_id=employee['id'], role='admin', countries=employee['value']['countries'])
    listener = safe_listener(connection['port'])
    health = get_local_api(connection['port'], '/v1/health')['data']
    queue = acra_wide_campaign.status(worker, registry)
    if (listener[2] != 'DEV_LOCAL_NORMAL' or health.get('startup_profile') != listener[2]
            or health.get('acra_scheduler_host') is not True
            or queue['state'] not in acra_wide_background.CONTINUABLE_STATES):
        raise WorkerError('authorization_scope')
    message = ('允许关窗后继续当前已批准的 ACRA 分片队列？原分片、额度及有效期保持。'
               'Windows 登录启动和每日定时采集各自由现有设置控制。'
               if enable else '关闭当前队列的关窗续跑？主窗口关闭后停止领取新分片，正在运行的任务安全收尾。')
    if dialog(None, message, 'ACRA · 分片队列后台运行', 0x124) != 6:
        return dict(state='cancelled')
    if listener != safe_listener(connection['port']):
        raise WorkerError('authorization_scope')

    def verify(con):
        current = owner._current(con)
        return current if owner._reusable(con, current, connection, registry.clock()) else None

    acra_wide_background.configure(registry, actor, operation, queue['campaign_id'], enable, verify_owner=verify)
    return dict(state='background_enabled' if enable else 'background_disabled')


def window_scheduler(directory, connection, launch_window, *, ready=None, desktop_sha256=None):
    """Use the existing launcher lifetime and exact-ID Worker, leaving SAFE_START opt-out intact."""
    from dev_acra_wide_review import wide_campaign_tick
    from dev_sg_overture_batch import BATCH_LANE_LOCK, batch_tick

    stop=Event()
    executable=artifact_path(check_artifact())

    def window_open():
        return not stop.is_set() and bool(existing_dev_window(directory,executable))

    def can_dispatch():
        if stop.is_set():
            return False
        return bool(existing_dev_window(directory,executable)) or background_enabled(directory,validate_local(directory))

    def can_dispatch_wide():
        return window_open() or (not stop.is_set() and wide_background_enabled(directory, validate_local(directory)))

    def run():
        if ready is not None:
            ready.set()
        try:
            while not stop.wait(5):
                try:
                    active=validate_local(directory)
                    wide=wide_campaign_tick(directory,active,allow_dispatch=can_dispatch_wide,stop_event=stop)
                    if not wide or wide['state'] in {
                            'authorization_missing','authorization_expired','revoked','completed',
                            'completed_with_errors','blocked_by_pending_execution'}:
                        scheduled_tick(directory,active,resume_manual=True,allow_dispatch=can_dispatch)
                except (ApiError,WorkerError,workspaces.WorkspaceError,ValueError,OSError,sqlite3.Error):
                    # Durable execution and access status are displayed by the existing API.
                    continue
        finally:
            if ready is not None:
                ready.clear()

    def overture_lane():
        try:
            with workspaces.file_lock(directory/BATCH_LANE_LOCK):
                while not stop.wait(5):
                    try:
                        joint_tick(directory,validate_local(directory),window_open,batch_tick)
                    except (ApiError,WorkerError,workspaces.WorkspaceError,ValueError,OSError,sqlite3.Error):
                        continue
        except (workspaces.WorkspaceError,OSError):
            return

    scheduler=Thread(target=run,name='acra-standing-scheduler')
    overture=Thread(target=overture_lane,name='overture-source-work')
    scheduler.start()
    overture.start()
    try:
        result=launch_window()
        while not stop.wait(1):
            if existing_dev_window(directory,executable):
                continue
            try:
                # Retire the old host after the window closes on a verified package change.
                # The finally block drains the scheduler threads before the API releases its port.
                if desktop_sha256:
                    from windows_dev import PROFILE
                    if (workspaces.read_json(PROFILE).get('desktop_sha256') != desktop_sha256
                            and check_artifact()['desktop_sha256'] != desktop_sha256):
                        break
                active = validate_local(directory)
                from dev_lead_refresh import background
                if (not background(directory) and not wide_background_enabled(directory, active)
                        and not background_enabled(directory, active)):
                    break
            except (WorkerError,RightsError,workspaces.WorkspaceError,ValueError,OSError,sqlite3.Error):
                break
        return result
    finally:
        stop.set()
        scheduler.join()
        overture.join()
