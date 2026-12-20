"""Owner-attended Singapore Places ranges through the existing native host."""

from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
from math import ceil
import sqlite3

import psutil
from pydantic import Field, ValidationError

import d4_workspaces as workspaces
from dev_acra_c_readiness import safe_listener
from dev_acra_c_rights import require_local_target
from dev_local_owner import DevLocalOwner
from windows_dev import ROOT, get_local_api, validate_local
from verdantrock_leads.api.auth import Principal
from verdantrock_leads.b2b_sources.models import SafeModel
from verdantrock_leads.lead_collection.contracts import fingerprint, stable_id
from verdantrock_leads.lead_collection.map_sample import committed_region_groups
from verdantrock_leads.lead_collection.overture_bridge import OvertureMapPermission, REGIONAL_PROFILE, REGIONAL_RELEASE
from verdantrock_leads.lead_collection.service import LeadCollectionService
from verdantrock_leads.lead_collection.sg_overture import PlacesLimits, RegionalPlacesRangeScope, singapore_boundary
from verdantrock_leads.response_diagnostics import ResponseRejection
from verdantrock_leads.worker.collection_live import _verified_decision
from verdantrock_leads.worker.contracts import OvertureRangeLimits, WorkerError
from verdantrock_leads.worker.overture_range import (
    DECISION_ACTION, DECISION_KIND, PREFIX, NativeRangeApproval, OvertureSealedPlan, RangeDecision, stage_range_review,
    verified_range_history,
)
from verdantrock_leads.worker.runtime import Worker
from verdantrock_leads.worker.service import WorkerService


MAX_REQUESTS = 224
LEGACY_FOOTER_REQUEST_LIMIT = 24
SOURCE_DAILY_REQUESTS = 256
MIB = 1024**2
MAX_BYTES = 32*MIB
MAX_DECODED_BYTES = 256*MIB
MAX_RANGE = 8*MIB
MAX_PLACES = 100
RESUMED_RUN_SECONDS = 14*60
RESUMED_BODY_MARGIN_SECONDS = 65
CLOSURE_KIND = 'sg_overture_footer_unresolved_closure'
CLOSURE_ACTION = 'sg_overture_footer_close_unresolved'


class PublishedAsset(SafeModel):
    url: str
    release: str
    size: int = Field(ge=12,le=2**40)


# Official 2026-11-18.0 STAC `places` fragment 00012 intersects Singapore.
# The asset identifier is not its ETag. The approved metered HEAD below locks it.
SINGAPORE_ASSET = PublishedAsset(release=REGIONAL_RELEASE,size=732_082_173,
    url='https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/release/2026-11-18.0/'
        'theme=places/type=place/part-00012-70fa83f2-eb35-577f-aac3-b8fa98a46297-c000.zstd.parquet')


def _scope(asset, observed_at):
    return RegionalPlacesRangeScope(release=asset.release,official_url=asset.url,expected_size=asset.size,
        region_bbox=singapore_boundary(ROOT/'config').bounds,
        source_authorization_reference='overture-sg-local-'+asset.release.replace('.', '-'),
        received_at=observed_at,synthetic=False)


def _permission(scope, actor):
    approved = scope.received_at
    return OvertureMapPermission(source_version=scope.release,regional_profile=REGIONAL_PROFILE,
        map_api='permitted',map_display='permitted',geometry='permitted',association='permitted',
        grant=dict(provider_id='overture',product_id='places',dataset_id=scope.release,
            contract_reference=scope.source_authorization_reference,license_url='https://cdla.dev/permissive-2-0/',
            countries=['SG'],identity_kinds=['place'],fields=['company_name','address','industry_category'],
            commercial_internal='permitted',b2b_prospecting='permitted',retention='permitted',
            crm_storage='denied',csv_export='denied',reviewer=actor,reviewed_at=approved,
            retention_note='Internal isolated Places projection, CN local only, no remote backups',
            expires_at=approved+timedelta(days=30)))


def current_permission(owner, connection):
    """Read active map-display rights on every business projection and after restart."""
    now = datetime.now(timezone.utc)
    with owner.service.connect() as con:
        employee = owner._current(con)
        if not owner._reusable(con,employee,connection,now):
            return None
        row = con.execute('SELECT natural_key FROM objects WHERE kind=? ORDER BY rowid DESC LIMIT 1',
                          (DECISION_KIND,)).fetchone()
        if row is None:
            return None
        try:
            value,actor = _verified_decision(con,owner.service,DECISION_KIND,row[0],DECISION_ACTION)
            permission = OvertureMapPermission.model_validate(value['permission'])
            decision = RangeDecision.model_validate(value['execution'])
        except (WorkerError,KeyError,ValueError):
            return None
        if (actor!=employee['id'] or actor!=str(decision.owner_id) or actor!=permission.grant.reviewer
                or permission.regional_profile!=REGIONAL_PROFILE or decision.scope.synthetic or permission.synthetic
                or decision.target!=owner.directory/'leads.sqlite3'
                or fingerprint(value['permission'])!=decision.permission_sha256
                or permission.grant.expires_at is None or not permission.grant.reviewed_at<=now<permission.grant.expires_at):
            return None
        return permission


def _result(worker, execution):
    try:
        run = worker.run(execution)
    except WorkerError as error:
        if error.code!='not_found':raise
        return {'state':'authorized_not_started','requests':0}
    with worker.store.connect() as con:
        checkpoints = dict(con.execute('SELECT step_key,checkpoint_json FROM worker_steps WHERE run_id=? '
            'AND (step_key IN (?,?,?) OR step_key LIKE ?)',
            (execution,'places-transfer-metrics','places-run-rejection','places-group-plan','places-group-committed:%')))
        requests = con.execute('SELECT count(*) FROM provider_usage WHERE run_id=?',(execution,)).fetchone()[0]
        entity_bytes = sum(json.loads(value[0])['received'] for value in con.execute(
            'SELECT checkpoint_json FROM worker_steps WHERE run_id=? AND step_key LIKE ?',
            (execution,'places-receive:%')))
    result = json.loads(checkpoints.get('places-transfer-metrics','{}'))
    budget_stop = result.get('statistics', {}).get('budget_stop')
    group_counts = [json.loads(value) for key,value in checkpoints.items() if key.startswith('places-group-committed:')]
    plan = json.loads(checkpoints.get('places-group-plan','null'))
    # The plan consists only of calculated counts/sizes and approval bounds.
    rejection = None
    if 'places-run-rejection' in checkpoints:
        try:
            rejection = ResponseRejection.model_validate_json(checkpoints['places-run-rejection']).model_dump(mode='json')
        except ValidationError:
            pass  # Never return arbitrary checkpoint content to the native caller.
    return dict(state=run['status'],error=run.get('error_code') if run['status']!='completed' else None,
        requests=requests,records=result.get('processed_records'),new=result.get('outcomes',{}).get('new'),
        entity_bytes=entity_bytes,elapsed_seconds=result.get('elapsed_seconds'),rejection=rejection,
        budget_stop=budget_stop,
        committed_groups=len(group_counts), committed_group_records=sum(item['observed_count'] for item in group_counts),
        resource_plan=plan)


def _committed_closure_proof(decision, steps, request_count):
    """Match the closed prefix to committed business receipts and one interrupted later group."""
    scope = decision.scope
    if 'places-etag' in steps:
        scope = RegionalPlacesRangeScope.model_validate({**scope.model_dump(), **steps['places-etag']})
    if scope.etag is None:
        raise WorkerError('unsafe_resume')
    footer = steps['places-footer']['sha256']
    plan = steps['places-group-plan']
    groups = plan['row_groups']
    previous = [row['index'] for row in groups if row['committed']]
    planned = [row for row in groups if not row['committed']]
    group_steps = {int(key.rsplit(':',1)[1]): value['observed_count'] for key,value in steps.items()
                   if key.startswith('places-group-committed:')}
    current = planned[:len(group_steps)]
    following = planned[len(group_steps):]
    prefix_requests = plan['setup_requests']+sum(row['requests'] for row in current)
    if (not following or set(group_steps) != {row['index'] for row in current}
            or not prefix_requests < request_count <= prefix_requests+following[0]['requests']):
        raise WorkerError('unsafe_resume')
    with closing(sqlite3.connect(decision.target.as_uri()+'?mode=ro',uri=True,timeout=4)) as con:
        receipts = con.execute('''SELECT group_index,observed_records,projection_sha256,ranges_sha256
            FROM overture_group_receipts WHERE scope_sha256=? AND permission_sha256=? AND footer_sha256=?
            ORDER BY group_index''',(scope.scope_hash,decision.permission_sha256,footer)).fetchall()
    records = {item[0]:item[1] for item in receipts}
    if set(records) != set(previous)|set(group_steps) or any(records[index]!=count for index,count in group_steps.items()):
        raise WorkerError('unsafe_resume')
    return receipts,dict(committed_groups=len(group_steps),committed_records=sum(group_steps.values()))


def _footer_closure_facts(worker_con, execution, *, grouped_decision=None):
    """Prove an execution stopped with exactly one incomplete Range and no live lease."""
    run = worker_con.execute('SELECT * FROM worker_runs WHERE id=?', (execution,)).fetchone()
    if (not run or (run['status'], run['external_pending']) not in {
            ('needs_reconciliation', 1), ('closed_unresolved', 0)}
            or not run['receipt_json'] or not run['ended_at'] or run['lease_token'] or run['lease_until']):
        raise WorkerError('unsafe_resume')
    usage = [dict(row) for row in worker_con.execute(
        'SELECT * FROM provider_usage WHERE run_id=? ORDER BY id', (execution,))]
    steps = {row[0]: json.loads(row[1]) for row in worker_con.execute(
        'SELECT step_key,checkpoint_json FROM worker_steps WHERE run_id=?', (execution,))}
    calls = [steps.get(f"places-receive:{item['id']}") for item in usage]
    non_requests = set(steps) - {f"places-receive:{item['id']}" for item in usage}
    grouped = grouped_decision is not None and grouped_decision.commit_complete_groups and 'places-group-plan' in non_requests
    structural = {'places-footer','places-group-plan','places-structure','places-run-rejection'}
    expected=structural|({'places-etag'} if grouped and grouped_decision.scope.etag is None else set())
    if (not 1 <= len(usage) <= (grouped_decision.limits.max_requests if grouped else LEGACY_FOOTER_REQUEST_LIMIT)
            or any(call is None for call in calls)
            or (non_requests != {'places-etag','places-run-rejection'} if not grouped else
                {key for key in non_requests if not key.startswith('places-group-committed:')} != expected)
            or steps['places-run-rejection'].get('code') != 'unsafe_resume'
            or [item['status'] for item in usage] != ['ok'] * (len(usage) - 1) + ['UNKNOWN']
            or any(item['provider'] != 'overture' or item['cost_microusd'] != 0 or not item['scheduled_at']
                   or (item['id'], item['operation'], item['status']) !=
                      (call.get('usage_id'), call.get('operation'), call.get('status'))
                   for item, call in zip(usage, calls, strict=True))):
        raise WorkerError('unsafe_resume')
    last = calls[-1]
    received = last.get('response_fingerprint')
    category = last.get('network_diagnostic', {}).get('category')
    incomplete_body = (category == 'read_timeout' and last.get('http_status') == 206 and received is not None
        and received.get('body_state') == 'incomplete' and received.get('body_sha256') is None
        and (received.get('execution_id'), received.get('usage_id'), received.get('body_bytes')) ==
            (execution, last['usage_id'], last['received']))
    reset_before_response = (category == 'connection_reset' and last.get('http_status') is None
        and received is None and last['received'] == 0)
    if (last['operation'] != 'overture_places_range' or not 0 <= last['received'] < last['credit']
            or not (incomplete_body or reset_before_response)):
        raise WorkerError('unsafe_resume')
    evidence = dict(usage=usage, steps=steps, receipt=run['receipt_json'], ended_at=run['ended_at'])
    group_counts = {}
    if grouped_decision is not None and grouped_decision.contact_footer_etag is not None:
        from verdantrock_leads.worker.sg_contact_footer import verify_pending_range, TrialError
        try:
            group_counts = verify_pending_range(worker_con, grouped_decision, run, steps, usage, calls)
        except (KeyError, TypeError, ValueError, TrialError) as error:
            raise WorkerError('unsafe_resume') from error
    if grouped:
        try:
            evidence['group_receipts'],group_counts = _committed_closure_proof(grouped_decision,steps,len(usage))
        except (KeyError,TypeError,ValueError,sqlite3.Error) as error:
            raise WorkerError('unsafe_resume') from error
    revision = fingerprint(evidence)
    return dict(state=run['status'], revision=revision, requests=len(usage),
                entity_bytes=sum(call['received'] for call in calls),**group_counts)


def _close_footer_review(owner, connection, worker, operation, prior, dialog):
    management = owner.service
    execution = prior['id']
    original = prior['authorization_id'].removeprefix(PREFIX)
    employee = owner.require_existing(connection)
    principal = Principal(employee_id=employee['id'],role='admin',countries=employee['value']['countries'])

    def verify(con):
        decision = verified_range_history(con, management, prior['authorization_id'])
        actor = str(decision.owner_id)
        current = owner._current(con)
        if (not current or actor != current['id'] or actor != principal.employee_id or 'SG' not in principal.countries
                or not owner._reusable(con, current, connection, datetime.now(timezone.utc))
                or decision.scope.synthetic or decision.target != owner.directory / 'leads.sqlite3'
                or decision.worker_authority != worker.authority_id
                or str(decision.operation_id) != original
                or stable_id(PREFIX, worker.authority_id, original, 'execution') != execution):
            raise WorkerError('authorization_scope')
        return decision

    with management.connect() as con, worker.store.connect() as worker_con:
        decision = verify(con)
        preview = _footer_closure_facts(worker_con, execution, grouped_decision=decision)
        if decision.contact_footer_etag is not None:
            # History remains reviewable after expiry. No closure, release or resend on unknown transfer.
            if preview['state'] != 'needs_reconciliation' or 'unknown_usage_id' not in preview:
                raise WorkerError('unsafe_resume')
            return dict(preview, error='authorization_expired' if worker.clock() >= decision.valid_until
                        else 'unsafe_resume', settlement='pending')
        pending = con.execute("SELECT natural_key FROM objects WHERE kind=? AND json_extract(value,'$.execution')=?",
                              (CLOSURE_KIND,execution)).fetchall()
        if len(pending) > 1:
            raise WorkerError('operation_conflict')
    if preview['state'] != 'needs_reconciliation':
        raise WorkerError('unsafe_resume')
    payload = dict(execution=execution, revision=preview['revision'])

    def save(con, _):
        verify(con)
        for event in ('UPDATE', 'DELETE'):
            con.execute(f'''CREATE TRIGGER IF NOT EXISTS overture_closure_no_{event.lower()} BEFORE {event} ON objects
                WHEN OLD.kind='{CLOSURE_KIND}' BEGIN SELECT RAISE(ABORT,'immutable Overture closure'); END''')
        row = management._insert(con,CLOSURE_KIND,principal.employee_id,payload,str(operation))
        return {'id':row['id'], **payload}

    if pending:
        operation = pending[0][0]
    else:
        preserved = (f"保留已提交的 {preview['committed_groups']} 个行组及其中 {preview['committed_records']} 条地点观察。"
                     if 'committed_groups' in preview else '页脚未完整，未解析或入库。')
        details = (f"原执行占用 {preview['requests']} 次请求，接收 {preview['entity_bytes']:,} 字节。"
                   f'{preserved}保守结束原执行，最后一次请求仍为 UNKNOWN，保留原预留及历史证据。'
                   '本操作仅处理本机账本，不发送请求。')
        if dialog(None,details,'Overture · 结束原待对账执行',0x124)!=6:
            return dict(state='cancelled')
        management._command(principal,str(operation),None,CLOSURE_ACTION,None,payload,save,admin=True)
    with management.connect(True) as con, worker.store.queue_write('control') as worker_con:
        decision=verify(con)
        approved, actor = _verified_decision(con,management,CLOSURE_KIND,str(operation),CLOSURE_ACTION)
        if approved != payload or actor != principal.employee_id:
            raise WorkerError('authorization_scope')
        actual = _footer_closure_facts(worker_con, execution, grouped_decision=decision)
        if actual != preview:
            raise WorkerError('revision_conflict')
        now = worker.clock().isoformat()
        receipt = json.dumps(dict(state='closed_unresolved', outcome='UNKNOWN', **payload), sort_keys=True)
        worker_con.execute("UPDATE worker_runs SET status='closed_unresolved',external_pending=0 WHERE id=?", (execution,))
        worker_con.execute('INSERT INTO worker_events(run_id,code,created_at) VALUES(?,?,?)',
                           (execution,'closed_unresolved',now))
        worker_con.execute('INSERT INTO worker_commands VALUES(?,?,?,?,?,?,?)',
                           (str(operation),actor,CLOSURE_ACTION,execution,fingerprint(payload),receipt,now))
    return _result(worker,execution)


def _sealed_group_resume(worker, owner, connection, permission, asset):
    if permission is None:
        return None, None
    with worker.store.connect() as con:
        prior = con.execute('''SELECT r.id,r.authorization_id FROM worker_runs r
            WHERE substr(r.authorization_id,1,?)=? AND r.status IN ('partial','closed_unresolved','failed')
            AND r.external_pending=0 AND EXISTS(SELECT 1 FROM worker_steps s WHERE s.run_id=r.id AND s.step_key='places-group-plan')
            ORDER BY r.created_at DESC LIMIT 1''',(len(PREFIX),PREFIX)).fetchone()
        if prior is None:
            return None, None
        checkpoints = {row[0]:json.loads(row[1]) for row in con.execute('''SELECT step_key,checkpoint_json FROM worker_steps
            WHERE run_id=? AND (step_key IN ('places-group-plan','places-etag','places-footer','places-transfer-metrics')
            OR step_key LIKE 'places-receive:%')''',
            (prior['id'],))}
    signed=NativeRangeApproval(owner,connection).previous_decision(prior['authorization_id'])
    if signed.limits.profile!='sg_overture_range_v3' or not signed.commit_complete_groups:
        return None, None
    now=datetime.now(timezone.utc)
    actual_scope=_scope(asset,now)
    prior_scope=signed.scope.model_copy(update=checkpoints.get('places-etag',{}))
    if (prior_scope.etag is None or signed.target != owner.directory/'leads.sqlite3'
            or signed.worker_authority != worker.authority_id
            or signed.permission_sha256 != fingerprint(permission.model_dump(mode='json'))
            or prior_scope.model_copy(update={'etag':None}).scope_hash != actual_scope.scope_hash):
        raise WorkerError('authorization_scope')
    plan=checkpoints['places-group-plan']
    rows=plan['row_groups']
    footer=checkpoints['places-footer']['sha256']
    blocked=set(signed.sealed_plan.blocked_ranges if signed.sealed_plan else ())
    blocked.update(tuple(call['requested_range']) for key,call in checkpoints.items() if key.startswith('places-receive:')
        and call['status']=='UNKNOWN' and call.get('requested_range'))
    proof=OvertureSealedPlan(scope_sha256=prior_scope.scope_hash,footer_sha256=footer,
                            row_groups=tuple(row['index'] for row in rows),blocked_ranges=tuple(sorted(blocked)))
    app=LeadCollectionService(signed.target,owner.directory/'osm_leads.sqlite3',config_dir=ROOT/'config',
                              allow_writes=False,overture_permission=permission)
    committed=tuple(committed_region_groups(app,actual_scope.scope_hash,prior_scope.scope_hash,
                                           signed.permission_sha256,footer))
    remaining=[row for row in rows if row['index'] not in committed]
    before=len(signed.sealed_plan.blocked_ranges) if signed.sealed_plan else 0
    requests=plan['setup_requests']+sum(row['requests'] for row in remaining)+len(blocked)-before
    return proof,dict(committed=committed,remaining=tuple(row['index'] for row in remaining),requests=requests,
                      minimum_next=plan['setup_requests']+(remaining[0]['requests']+len(blocked)-before if remaining else 0),
                      setup_requests=plan['setup_requests'],setup_bytes=plan['setup_bytes'],pending_rows=remaining,
                      elapsed_seconds=checkpoints.get('places-transfer-metrics',{}).get('elapsed_seconds'),
                      measured_requests=sum(key.startswith('places-receive:') for key in checkpoints))


def _continuation_forecast(resume, *, now, used):
    """Project whole-group batches from receipts and the latest measured transfer."""
    now = now.astimezone(timezone.utc)
    day = now.date()
    reset_at = (now.replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=1)).isoformat()
    available = max(0,SOURCE_DAILY_REQUESTS-used)
    measured_timing = bool(resume['elapsed_seconds'] and resume['measured_requests'])
    estimate_seconds_per_request = max(5,resume['elapsed_seconds']/resume['measured_requests']) if measured_timing else 5
    suggested = []
    pending = resume['pending_rows']
    requests = resume['setup_requests']
    entity_bytes = resume.get('setup_bytes',0)
    for row in pending:
        group_requests = resume['minimum_next']-requests if not suggested else row['requests']
        group_bytes = row.get('bytes',0)
        duration = ceil((requests+group_requests)*estimate_seconds_per_request)+RESUMED_BODY_MARGIN_SECONDS
        if (requests+group_requests > min(available,MAX_REQUESTS) or entity_bytes+group_bytes > MAX_BYTES
                or duration > RESUMED_RUN_SECONDS):
            break
        requests += group_requests
        entity_bytes += group_bytes
        suggested.append(row['index'])
    return dict(committed_groups=list(resume['committed']),remaining_groups=list(resume['remaining']),
                estimated_remaining_requests=resume['requests'],minimum_next_requests=resume['minimum_next'],
                estimated_next_batch_groups=suggested,estimated_next_batch_requests=requests if suggested else 0,
                estimated_next_batch_bytes=entity_bytes if suggested else 0,utc_day=day.isoformat(),
                utc_used=used,utc_available=available,reset_at=reset_at,
                based_on_measured_timing=measured_timing,
                waiting_quota=bool(pending) and available<resume['minimum_next'],
                more_than_one_utc_budget_window=resume['requests']>available)


def _daily_use(worker, now):
    day = now.astimezone(timezone.utc).date().isoformat()
    with worker.store.connect() as con:
        return con.execute("SELECT count(*) FROM provider_usage WHERE provider='overture' AND substr(created_at,1,10)=?",
                           (day,)).fetchone()[0]


def native_review(directory, connection, action, operation, dialog, binding):
    require_local_target(binding)
    owner = DevLocalOwner(directory)
    employee = owner.require_existing(connection)
    worker = WorkerService(directory/'worker.sqlite3')
    asset = SINGAPORE_ASSET
    listener = safe_listener(connection['port'])
    if (listener[2]!='DEV_LOCAL_NORMAL' or
            get_local_api(connection['port'],'/v1/health')['data'].get('startup_profile')!=listener[2]):
        return dict(state='normal_mode_required')
    if action.startswith('batch-'):
        from dev_sg_overture_batch import review_batch

        return review_batch(directory,connection,operation,action,dialog,worker,owner,employee,listener)
    with worker.store.connect() as con:
        prior = con.execute('''SELECT id,status,external_pending,authorization_id FROM worker_runs
            WHERE substr(authorization_id,1,?)=? ORDER BY created_at DESC LIMIT 1''',(len(PREFIX),PREFIX)).fetchone()
        previous_partial = con.execute('''SELECT r.id FROM worker_runs r WHERE substr(r.authorization_id,1,?)=?
            AND r.status='partial' AND r.external_pending=0 AND EXISTS(SELECT 1 FROM worker_steps s
            WHERE s.run_id=r.id AND s.step_key='places-group-continuation') ORDER BY r.created_at DESC LIMIT 1''',
            (len(PREFIX),PREFIX)).fetchone()
    if action in {'receive','reconcile'} and prior and prior['status']=='needs_reconciliation':
        with workspaces.file_lock(directory/'sg-overture-review.lock'):
            return _close_footer_review(owner,connection,worker,operation,prior,dialog)
    if action=='reconcile':
        return _result(worker,prior['id']) if prior else dict(state='authorized_not_started',requests=0)
    if prior and (prior['external_pending'] or prior['status'] in {'queued','running','needs_reconciliation','completed'}):
        return _result(worker,prior['id'])
    if action=='status':
        _permission(_scope(asset, datetime.now(timezone.utc)), employee['id'])
        _, resume = _sealed_group_resume(worker,owner,connection,current_permission(owner,connection),asset)
        now = worker.clock()
        continuation = _continuation_forecast(resume,now=now,used=_daily_use(worker,now)) if resume else None
        return dict(state='ready',release=asset.release,published_bytes=asset.size,**{
            'last':_result(worker,prior['id']) if prior else None,'continuation':continuation})
    if psutil.virtual_memory().available < 4*MAX_DECODED_BYTES:
        return dict(state='resource_limit')
    operation_id = str(operation)
    execution = stable_id(PREFIX,worker.authority_id,operation_id,'execution')
    principal = Principal(employee_id=employee['id'],role='admin',countries=employee['value']['countries'])
    with workspaces.file_lock(directory/'sg-overture-review.lock'):
        from dev_sg_overture_batch import batch_is_active

        if batch_is_active(owner,connection,worker):
            return dict(state='batch_active')
        with owner.service.connect() as con:
            if con.execute('SELECT 1 FROM objects WHERE kind=? AND natural_key=?',(DECISION_KIND,operation_id)).fetchone():
                _verified_decision(con,owner.service,DECISION_KIND,operation_id,DECISION_ACTION)
                return _result(worker,execution)
        existing_permission = current_permission(owner,connection)
        sealed_plan, resume = _sealed_group_resume(worker,owner,connection,existing_permission,asset)
        now = worker.clock()
        day=now.astimezone(timezone.utc).date().isoformat()
        used=_daily_use(worker,now)
        available=max(0,SOURCE_DAILY_REQUESTS-used)
        continuation = _continuation_forecast(resume,now=now,used=used) if resume else None
        if resume and not resume['remaining']:
            return dict(state='groups_already_committed',requests=0,committed_groups=list(resume['committed']))
        if resume and available < resume['minimum_next']:
            return dict(state='waiting_quota',requests=0,utc_day=day,utc_used=used,utc_available=available,
                        next_group=resume['remaining'][0],minimum_next=resume['minimum_next'])
        rights = ('沿用有效的中国本机隔离展示及人工关联权利。' if existing_permission else
                  '本次建立中国本机隔离展示及人工关联权利，候选内容最多保留 30 日。')
        checkpoint = previous_partial
        if prior and prior['status']=='partial':
            signed = NativeRangeApproval(owner,connection).previous_decision(prior['authorization_id'])
            if not signed.commit_complete_groups:
                checkpoint = prior
        resume_id = checkpoint['id'] if checkpoint and existing_permission and not sealed_plan else None
        transport_policy='overture_resume_transport_v1' if sealed_plan else None
        suggested = ', '.join(map(str,continuation['estimated_next_batch_groups'])) if continuation else ''
        estimate_basis = '按上次实测耗时' if continuation and continuation['based_on_measured_timing'] else '按内部预留时限'
        planned = (f'已有回执的行组：{", ".join(map(str,resume["committed"])) or "无"}。'
            f'剩余行组：{", ".join(map(str,resume["remaining"]))}。'
            f'已占用 {used} 次、剩余 {available} 次，计划约 {resume["requests"]} 次。'
            f'{estimate_basis}估计，本次可处理行组：{suggested or "尚无可确认的估算"}。'
            '当日额度只覆盖完整行组，其余保留到下一 UTC 日后按同一资产计划审阅。'
            '原 UNKNOWN 区间改用较小分段，原账本不变。连接 5 秒、读取空闲 20 秒、单段响应体 65 秒。\n'
            if resume else '')
        details = (f'版本 {asset.release}，发布文件全长 {asset.size:,} 字节。先用 1 次 HEAD 核验长度、Range 和 ETag，'
            '再根据官方页脚记录所有相交行组的资源计划。资产、强 ETag、页脚摘要和权利一致时跳过已提交的分组。\n'
            '新加坡目标行业场所。Parquet 页脚可能含禁用列统计值，仅允许解析器在内存中短暂接收结构页。'
            '只记录禁用列块的数量，不查询、使用或保存其统计值，不读取禁用列数据页。'
            '允许忽略额外的文件级元数据，仅记录条目数量，名称和值均不会保存或用于业务。'
            '获准列采用 Arrow 紧凑分批解码，展开资源上限保持。'
            '交界行组在内存中按国界裁剪。'
            '保存的地点仅包含获准名称、经营地址、行业、坐标和署名。\n'
            f'仅允许已核验的 CDLA 来源。{rights}'
            '本次不批准正式线索字段复制、CRM 写入或导出。\n'
            f'本机 Overture UTC 日额度最多 {SOURCE_DAILY_REQUESTS} 次，保留当天所有已占用次数。'
            f'本次最多 {MAX_REQUESTS} 次请求、{MAX_BYTES//MIB} MiB，最多 {MAX_PLACES} 个场所。'
            f'单个分组解码资源上限 {MAX_DECODED_BYTES//MIB} MiB，按实际计划校验。'
            f'完整分组独立生成入库回执，后续分组未完成时已入库成果可续接。{planned}'
            '请求间隔至少 2 秒，最多 14 分钟，零费用，无自动重试。')
        if dialog(None,details,'Overture · 新加坡 Places 分段采集',0x124)!=6:
            return dict(state='cancelled')
        current = validate_local(directory)
        if (current!=connection or owner.require_existing(current)['id']!=employee['id']
                or safe_listener(current['port'])!=listener or current_permission(owner,current)!=existing_permission
                or worker.clock().astimezone(timezone.utc).date().isoformat()!=day
                or psutil.virtual_memory().available < 4*MAX_DECODED_BYTES):
            raise WorkerError('authorization_scope')
        now = datetime.now(timezone.utc)
        scope = _scope(asset,now)
        permission = existing_permission or _permission(scope,employee['id'])
        decision = RangeDecision(operation_id=operation,owner_id=employee['id'],worker_authority=worker.authority_id,
            target=directory/'leads.sqlite3',scope=scope,permission_sha256=fingerprint(permission.model_dump(mode='json')),
            limits=OvertureRangeLimits(profile='sg_overture_range_v3',max_requests=MAX_REQUESTS,
                                       max_bytes=MAX_BYTES,max_records=MAX_PLACES),
            places_limits=PlacesLimits(max_records=MAX_PLACES,max_decoded_bytes=MAX_DECODED_BYTES),
            source_daily_requests=SOURCE_DAILY_REQUESTS,
            max_range_bytes=MAX_RANGE,
            allow_structural_footer_receive=True,issued_at=now,
            valid_until=min(now+timedelta(seconds=RESUMED_RUN_SECONDS),permission.grant.expires_at),
            excluded_footer_statistics='transient_structure_only',unreviewed_footer_metadata='transient_ignore',
            compact_projection='arrow_dictionary',resume_execution_id=resume_id,commit_complete_groups=True,
            sealed_plan=sealed_plan,transport_policy=transport_policy)
        review = dict(execution=decision.review_payload(),permission=permission.model_dump(mode='json'))

        def save(con,_):
            active=owner._current(con)
            if active is None or active['id']!=employee['id'] or not owner._reusable(con,active,current,now):
                raise WorkerError('authorization_scope')
            for event in ('UPDATE','DELETE'):
                con.execute(f'''CREATE TRIGGER IF NOT EXISTS overture_range_no_{event.lower()} BEFORE {event} ON objects
                    WHEN OLD.kind='{DECISION_KIND}' BEGIN SELECT RAISE(ABORT,'immutable Overture decision'); END''')
            row=owner.service._insert(con,DECISION_KIND,employee['id'],review,operation_id)
            return {'id':row['id'],**review}

        owner.service._command(principal,operation_id,None,DECISION_ACTION,None,review,save,admin=True)
        app = LeadCollectionService(decision.target,directory/'osm_leads.sqlite3',config_dir=ROOT/'config',
                                    allow_writes=True,overture_permission=permission)
        if stage_range_review(worker,app,decision,NativeRangeApproval(owner,current))!=execution:
            raise WorkerError('authorization_scope')
        Worker(worker,lease_seconds=90).run_once(execution_id=execution)
        return _result(worker,execution)
