"""Native, attended collection for one already authorized Singapore website."""

import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid5

import d4_workspaces as workspaces
from dev_acra_automation import _targets
from dev_acra_c_readiness import idle_or_safe_start, safe_listener
from windows_dev import LaunchError, get_local_api, validate_local
from verdantrock_leads.api.auth import ApiError, Principal
from verdantrock_leads.enrichment.fusion import WebsiteAdmissionProposal
from verdantrock_leads.enrichment.fusion_authority import WebsiteEvidenceAccess, current_formal_website_name
from verdantrock_leads.lead_collection.contracts import stable_id
from verdantrock_leads.worker.contracts import SG_WEBSITE_PROVIDER, WorkerError
from verdantrock_leads.worker.observed_live import unfinished_execution
from verdantrock_leads.worker.runtime import Worker
from verdantrock_leads.worker.sg_website import stage_website, website_execution_id


FIELD_LABELS = {'website':'企业官网', 'company_name':'企业名称', 'industry_category':'行业', 'products':'产品',
                'business_role':'经营角色', 'factory_evidence':'生产设施证据',
                'phone':'公开公司固定电话', 'email':'同域公司职能邮箱'}
MAX_COHORT_SITES = 8
MAX_ADMISSION_INPUT_BYTES = 64 * 1024


def _formal_name(connection, enterprise_id):
    lead_id = stable_id('formal_sales_lead', enterprise_id)
    try:
        row = get_local_api(connection['port'], '/v1/formal-leads/' + lead_id,
                            token=connection['token'])['data']
    except (LaunchError, KeyError, OSError, ValueError):
        return None
    return current_formal_website_name(row, enterprise_id)


def _retention_ready(connection):
    try:
        return get_local_api(connection['port'], '/v1/health')['data'].get('formal_website_retention') == 'ready'
    except (LaunchError, KeyError, OSError, ValueError):
        return False


def _candidate_name(connection, enterprise_id):
    path = '/v1/formal-leads/' + enterprise_id + '/admission?website_identity=true'
    try:
        row = get_local_api(connection['port'], path, token=connection['token'])['data']
        return row.get('name') if row.get('enterprise_id') == enterprise_id else None
    except (LaunchError, KeyError, OSError, ValueError, AttributeError):
        return None


def load_website_admission(path: Path):
    """Read only a bounded local proposal, without attempting any target URL."""
    with path.open('rb') as file:
        body = file.read(MAX_ADMISSION_INPUT_BYTES + 1)
    if len(body) > MAX_ADMISSION_INPUT_BYTES:
        raise WorkerError('authorization_scope')
    values = json.loads(body)
    if not isinstance(values, list) or not 1 <= len(values) <= MAX_COHORT_SITES:
        raise WorkerError('authorization_scope')
    proposals = tuple(WebsiteAdmissionProposal.model_validate(value) for value in values)
    if len({proposal.enterprise_id for proposal in proposals}) != len(proposals):
        raise WorkerError('authorization_scope')
    return proposals


def native_website_admission(directory, connection, action, proposals, dialog, *, operation=None):
    """Review up to eight exact local subjects once, without fetching any website."""
    if action not in {'status', 'review'} or (action == 'review' and not operation):
        raise WorkerError('authorization_scope')
    owner, _, _, worker = _targets(directory, connection, check_region=action == 'review')
    employee = owner.require_existing(connection)
    principal = Principal(employee_id=employee['id'], role='admin', countries=employee['value']['countries'])

    def verify(con):
        current = owner._current(con)
        return current if owner._reusable(con, current, connection, datetime.now(timezone.utc)) else None

    access = WebsiteEvidenceAccess(owner.service, directory / 'leads.sqlite3', verify_owner=verify,
                                   formal_subject=lambda identity: _formal_name(connection, identity),
                                   candidate_subject=lambda identity: _candidate_name(connection, identity))
    listener = _listener(connection)
    subjects = []
    outcomes = []
    for item in proposals:
        if item.public_company_name is not None and not _retention_ready(connection):
            outcomes.append('website_formal_retention_cleanup_required')
            continue
        try:
            subject = access.admission_subject(principal, item)
        except ApiError as error:
            if error.code != 'website_projection_scope':
                raise
            outcomes.append(error.code)
        else:
            subjects.append((item, ' '.join(subject.split())))
    if not subjects:
        return dict(state='blocked', eligible_subjects=0, rejected_sites=len(outcomes),
                    reasons=sorted(set(outcomes)), requests=0)
    if action == 'status':
        return dict(state='review_required', eligible_subjects=len(subjects), rejected_sites=len(outcomes),
                    reasons=sorted(set(outcomes)), requests=0)
    namespace = UUID(operation)
    def review_text(item, name):
        fields = '、'.join(FIELD_LABELS[field] for field in item.fields)
        return (f'{name}\n身份交叉证据：{item.identity_evidence_url}\n'
                f'明确访问及字段处理依据：{item.terms_url}\n{item.rights_summary}\n'
                f'页面：{"、".join(item.pages)}\n字段：{fields}\n'
                f'本机最多留存 {item.retain_days} 天，授权截止 {item.expires_at.isoformat()}。')

    details = '\n\n'.join(review_text(item, name) for item, name in subjects)
    if dialog(None, f'请确认以下主体、访问规则、字段用途及留存的适用依据。此次不发送请求。'
              f'后续 Worker 正式访问仍需执行审阅，字段进入复核，不开放 CRM 及导出。\n\n{details}',
              '第三方企业官网 · 集中权利审阅', 0x124) != 6:
        return dict(state='cancelled', requests=0)

    with workspaces.file_lock(directory / 'acra-c-pilot-readiness.lock'):
        if validate_local(directory) != connection or _listener(connection) != listener:
            raise WorkerError('authorization_scope')
        for item, _ in subjects:
            if item.public_company_name is not None and not _retention_ready(connection):
                outcomes.append('website_formal_retention_cleanup_required')
                continue
            child = str(uuid5(namespace, item.enterprise_id))
            try:
                access.admit_reviewed_site(principal, child, item, worker=worker)
            except ApiError as error:
                outcomes.append(error.code)
            else:
                outcomes.append('reviewed')
    reviewed = outcomes.count('reviewed')
    return dict(state='reviewed' if reviewed == len(proposals) else 'partial', reviewed_sites=reviewed,
                rejected_sites=len(outcomes)-reviewed, reasons=sorted(set(outcomes)-{'reviewed'}), requests=0)


def _listener(connection):
    listener = safe_listener(connection['port'])
    health = get_local_api(connection['port'], '/v1/health')['data']
    if listener[2] != 'DEV_LOCAL_NORMAL' or health.get('startup_profile') != listener[2]:
        raise WorkerError('normal_mode_required')
    return listener


def _available(worker, scope):
    with worker.store.connect() as con:
        worker._emergency_gate(con, SG_WEBSITE_PROVIDER)
        if worker._governed(con) or unfinished_execution(con) or con.execute('''SELECT 1 FROM worker_runs
            WHERE json_extract(spec_json,'$.provider')=? AND (status IN ('queued','running')
                OR (status='needs_reconciliation' AND json_extract(spec_json,'$.website_permission_id')=?))''',
            (SG_WEBSITE_PROVIDER, scope.permission.grant.dataset_id)).fetchone():
            raise WorkerError('unsafe_resume')


def _result(worker, operation):
    execution = website_execution_id(worker.authority_id, operation)
    try:
        run = worker.run(execution)
    except WorkerError as error:
        if error.code != 'not_found':
            raise
        return dict(state='authorized_not_started', requests=0)
    with worker.store.connect() as con:
        requests = con.execute('SELECT COUNT(*) FROM provider_usage WHERE run_id=?', (execution,)).fetchone()[0]
        step = con.execute('SELECT result_count FROM worker_steps WHERE run_id=? AND step_key=?',
                           (execution, 'website-enrichment-result')).fetchone()
    return dict(state=run['status'], execution_id=execution, error=run.get('error_code'),
                requests=requests, fields=step[0] if step else None)


def native_website(directory, connection, action, enterprise_id, dialog, *, operation=None):
    owner, _, _, worker = _targets(directory, connection, check_region=action == 'collect')
    employee = owner.require_existing(connection)
    principal = Principal(employee_id=employee['id'], role='admin', countries=employee['value']['countries'])

    def verify(con):
        current = owner._current(con)
        return current if owner._reusable(con, current, connection, datetime.now(timezone.utc)) else None

    access = WebsiteEvidenceAccess(owner.service, directory / 'leads.sqlite3', verify_owner=verify,
                                   formal_subject=lambda identity: _formal_name(connection, identity),
                                   candidate_subject=lambda identity: _candidate_name(connection, identity),
                                   retention_ready=lambda: _retention_ready(connection))
    if action == 'status':
        scope, _ = access.collection_preview(principal, enterprise_id, worker=worker)
        _listener(connection)
        _available(worker, scope)
        return dict(state='ready', requests=len(scope.request_urls))
    if action == 'receipt':
        return (_result(worker, operation) if access.collection_receipt(principal, enterprise_id, operation, worker=worker)
                else dict(state='approval_missing'))
    if action != 'collect' or not operation:
        raise WorkerError('authorization_scope')

    with workspaces.file_lock(directory / 'acra-c-pilot-readiness.lock'), idle_or_safe_start(directory, connection):
        listener = _listener(connection)
        if access.collection_receipt(principal, enterprise_id, operation, worker=worker):
            return _result(worker, operation)
        scope, revision = access.collection_preview(principal, enterprise_id, worker=worker)
        _available(worker, scope)
        grant = scope.permission.grant
        pages = '\n'.join(scope.pages)
        fields = '、'.join(FIELD_LABELS[field] for field in grant.fields)
        details = (f'按现有官网授权补全此新加坡企业。获准页面：\n{pages}\n\n'
                   f'获准字段：{fields}。保留期限最多 {scope.permission.retention_days} 天，受来源权利到期时间约束。\n'
                   f'本次先检查 robots.txt，最多 {len(scope.request_urls)} 次计量请求，费用为零。'
                   '提取结果进入字段复核，正式线索、CRM 与导出权限独立核验。')
        if dialog(None, details, '企业官网 · 单次核验补全', 0x124) != 6:
            return dict(state='cancelled')
        if validate_local(directory) != connection or _listener(connection) != listener:
            raise WorkerError('authorization_scope')
        if access.collection_preview(principal, enterprise_id, worker=worker) != (scope, revision):
            raise ApiError('website_collection_rights_required', 403)
        _available(worker, scope)
        approval = access.review_collection(principal, operation, scope, worker=worker)
        execution = stage_website(worker, access, approval)
        Worker(worker, lease_seconds=90).run_once(execution_id=execution)
        return _result(worker, operation)


def native_website_batch(directory, connection, action, dialog, *, operation=None):
    """Review eligible sites once, then dispatch each under its existing signed rights."""
    if action not in {'status','collect'} or (action == 'collect' and not operation):
        raise WorkerError('authorization_scope')
    namespace = UUID(operation) if operation else None
    owner, _, _, worker = _targets(directory, connection, check_region=action == 'collect')
    employee = owner.require_existing(connection)
    principal = Principal(employee_id=employee['id'], role='admin', countries=employee['value']['countries'])

    def verify(con):
        current = owner._current(con)
        return current if owner._reusable(con, current, connection, datetime.now(timezone.utc)) else None

    access = WebsiteEvidenceAccess(owner.service, directory / 'leads.sqlite3', verify_owner=verify,
                                   formal_subject=lambda identity: _formal_name(connection, identity),
                                   candidate_subject=lambda identity: _candidate_name(connection, identity),
                                   retention_ready=lambda: _retention_ready(connection))
    listener = _listener(connection)
    eligible = access.collection_cohort(principal, worker=worker)
    if not eligible:
        return dict(state='website_collection_rights_required', eligible_sites=0, requests=0)
    selected = eligible[:MAX_COHORT_SITES]
    requests = sum(len(scope.request_urls) for scope, _ in selected)
    if action == 'status':
        return dict(state='ready', eligible_sites=len(eligible), requests=requests)

    with workspaces.file_lock(directory / 'acra-c-pilot-readiness.lock'), idle_or_safe_start(directory, connection):
        pending = []
        outcomes = []
        for scope, revision in selected:
            child = str(uuid5(namespace, scope.enterprise_id))
            if access.collection_receipt(principal, scope.enterprise_id, child, worker=worker):
                outcomes.append(_result(worker, child))
            else:
                pending.append((scope, revision, child))
        if any(result['state'] in {'needs_reconciliation','authorized_not_started','queued','running'} for result in outcomes):
            pending.clear()
        if pending:
            _available(worker, pending[0][0])
            details = '\n\n'.join('\n'.join(scope.pages) + '\n获准字段：' + '、'.join(
                FIELD_LABELS[field] for field in scope.permission.grant.fields) + f'，最多 {scope.permission.retention_days} 天。'
                for scope, _, _ in pending)
            maximum = sum(len(scope.request_urls) for scope, _, _ in pending)
            if dialog(None, f'复用下列现行官网权利。按顺序访问，先检查 robots.txt，最多 {maximum} 次计量请求，零费用。'
                      f'结果进入字段复核。\n\n{details}', '企业官网 · 批量核验补全', 0x124) != 6:
                return dict(state='cancelled')
        end = datetime.now(timezone.utc).timestamp() + 15*60
        for scope, revision, child in pending:
            if (datetime.now(timezone.utc).timestamp() >= end or validate_local(directory) != connection
                    or _listener(connection) != listener):
                break
            try:
                if access.collection_preview(principal, scope.enterprise_id, worker=worker) != (scope, revision):
                    continue
            except ApiError as error:
                if error.code not in {'website_collection_rights_required','website_collection_multiple_sites'}:
                    raise
                continue
            _available(worker, scope)
            approval = access.review_collection(principal, child, scope, worker=worker)
            execution = stage_website(worker, access, approval)
            Worker(worker, lease_seconds=90).run_once(execution_id=execution)
            outcome = _result(worker, child)
            outcomes.append(outcome)
            if outcome['state'] in {'needs_reconciliation','authorized_not_started','queued','running'}:
                break
        completed = sum(result['state'] in {'completed','partial'} for result in outcomes)
        return dict(state='completed' if completed == len(selected) else 'partial', selected_sites=len(selected),
                    completed_sites=completed, requests=sum(result['requests'] for result in outcomes),
                    fields=sum(result.get('fields') or 0 for result in outcomes),
                    requires_reconciliation=any(result['state']=='needs_reconciliation' for result in outcomes))
