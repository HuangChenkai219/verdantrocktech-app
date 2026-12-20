"""Scale the existing DEV_LOCAL BCA pipeline without replacing the original CR10B grant."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from dev_acra_c_review import workspace_binding
from dev_acra_c_rights import require_local_target
from dev_local_owner import DevLocalOwner
from verdantrock_leads.lead_collection import sg_bca_leads as leads, sg_bca_scale as scale
from verdantrock_leads.lead_collection.contracts import fingerprint
from verdantrock_leads.lead_collection.formal_leads import LEAD
from verdantrock_leads.worker import sg_bca_leads as flow
from verdantrock_leads.worker.contracts import WorkerError
from verdantrock_leads.worker.runtime import Worker
from verdantrock_leads.worker.service import WorkerService

TITLE = 'SG-LEAD-SCALE-01'
SG = timezone(timedelta(hours=8))


def review_product(directory, connection, *, revoke=False):
    from dev_sg_contact_access import review, sign
    from dev_sg_bca_leads import NOTICE
    owner = DevLocalOwner(directory,read_only=True)
    worker = WorkerService(directory/'worker.sqlite3')
    original = flow.current(owner,worker)
    try:
        scope = flow.current_scale(owner,worker)
    except WorkerError as exc:
        if exc.code not in ('authorization_revoked','authorization_missing'):
            raise
        scope = None
    if scope and not revoke:
        return scope
    if revoke and not scope:
        return None
    until = datetime.fromisoformat(original['valid_until']).astimezone(SG)
    message = ('撤销 BCA 扩展产品并清理本修订的加密投影，保留原 CR10B 和执行审计。' if revoke else
        '在原 DEV_LOCAL_STANDING_V1 下，另行授权新加坡 BCA 定向采集？绑定当前 Owner、本机及 Worker，'
        f'有效至 {until:%Y-%m-%d %H:%M}（北京时间），仅手动发起，委派后无需保持登录。\n'
        'SY01B 商品混凝土、CR10A 自动化预制、SB(PC) 预制结构构件制作、SY01C 其他基础建材供应。'
        '综合建材仅明确匹配混凝土制品或胶凝材料的才评估。普通施工企业不纳入。原 CR10B 权限不变。\n'
        '每页最多 100 条、256 KiB，单任务最多 1,000 条，BCA 每 UTC 日 200 次以内，间隔至少 3 秒，'
        '不自动重试、零费用。仅公司名、UEN、工作类别、到期日、门牌、街道、单元、楼名、公开业务电话。\n'
        '确认数据使用和企业联系方式处理依据。排除私人信息，原响应不落盘。仅中国本机 DPAPI 加密投影，'
        '最多 30 天且不超过权限期。允许复读、筛选、双方获权的企业及候选匹配、补全和正式准入预览。'
        '正式写入另行审阅，禁止 CRM、导出、触达及外传。\n'+NOTICE)
    owner, employee, worker = review(directory,connection,message,title=TITLE)
    if flow.current(owner,worker)!=original or employee['id']!=original['binding']['owner']:
        raise WorkerError('authorization_scope')
    key = uuid4()
    value = (dict(revision=str(key),previous=scope['revision'],revoked=True) if revoke else
             flow.scale_policy(original,key,worker.clock()))
    sign(owner,employee,connection,flow.SCALE_KIND,flow.SCALE_ACTION,key,value)
    if revoke:
        flow.cleanup(worker,flow.dev.cache_directory(directory),revoked_permission=fingerprint(scope))
        return None
    if flow.current_scale(owner,worker)!=value:
        raise WorkerError('revision_conflict')
    return value


def pages(fetch, *, workheads=None):
    remaining = scale.MAX_ROWS
    for code in scale.CATEGORIES:
        if workheads is not None and code not in workheads:
            continue
        offset = 0
        while remaining:
            limit = min(scale.PAGE_SIZE,remaining)
            cursor = f'{code}:{offset}:{limit}'
            page = fetch(cursor)
            if page is None:
                break
            if len(page.records)>limit or page.possibly_truncated and len(page.records)!=limit:
                raise WorkerError('resource_limit')
            yield cursor, page
            remaining -= len(page.records)
            if not page.possibly_truncated:
                break
            offset += limit


def choose(rows, manifests, day):
    """Do not combine telephone and address from different observations."""
    priority = list(scale.CATEGORIES)
    best = {}
    for row, meta in zip(rows,manifests,strict=True):
        if not scale.eligible(row,day):
            continue
        identity = leads.observation_id(row)
        rank = (bool(row.phones and row.address), bool(row.expiry and row.expiry>=day),
                -priority.index(row.workhead), row.expiry or day.min)
        if identity not in best or best[identity][0] < rank:
            best[identity] = (rank,row,meta)
    return [x[1] for x in best.values()], [x[2] for x in best.values()]


def retained(owner, worker, scope, *, update=None, workheads=None):
    """An absent page may be fetched only from the explicit manual task."""
    from dev_sg_bca_leads import page_manifest
    slot, deadline = flow.cycle(scope,worker.clock())
    records, manifests, failures = [], [], []
    requests = cached = 0
    def fetch(cursor):
        nonlocal requests, cached
        if flow.cycle(scope,worker.clock())[0] != slot:
            raise WorkerError('authorization_expired')
        identity = flow.bca.lookup_execution_id(worker.authority_id,flow.operation(scope,slot,cursor))
        with worker.store.connect() as db:
            run = db.execute('SELECT status,error_code,external_pending FROM worker_runs WHERE id=?',(identity,)).fetchone()
        was_cached = run is not None
        if not run and update:
            update('collecting',len(records))
            adapter = flow.Page(worker,scope,cursor,owner=owner)
            adapter.stage(worker)
            Worker(worker,lease_seconds=90).run_once(execution_id=adapter.execution)
            with worker.store.connect() as db:
                run = db.execute('SELECT status,error_code,external_pending FROM worker_runs WHERE id=?',(identity,)).fetchone()
                requests += db.execute('SELECT count(*) FROM provider_usage WHERE run_id=?',(identity,)).fetchone()[0]
        if not run:
            return None
        if run['status']=='failed' and not run['external_pending'] and run['error_code'] in ('response_format','api_http_error','response_limit'):
            with worker.store.connect() as db:
                http = db.execute("""SELECT json_extract(checkpoint_json,'$.http_status') FROM worker_steps
                    WHERE run_id=? AND step_key LIKE 'bca-response:%'""",(identity,)).fetchone()
            if not http or http[0] == 429:
                raise WorkerError('rate_limit_busy')
            failures.append(cursor)
            return None
        page = flow.read_page(worker,scope,cursor,owner=owner)
        if was_cached:
            cached += len(page.records)
        return page
    for cursor,page in pages(fetch,workheads=workheads):
        _, meta = page_manifest(worker,scope,slot,cursor)
        records.extend(page.records)
        manifests.extend([meta]*len(page.records))
        if update:
            update('collecting',len(records))
    if flow.current_scale(owner,worker)!=scope or worker.clock()>=deadline:
        raise WorkerError('authorization_scope')
    return records, manifests, requests, cached, failures


def status(directory):
    owner = DevLocalOwner(directory,read_only=True)
    worker = WorkerService(directory/'worker.sqlite3')
    scope = flow.current_scale(owner,worker)
    flow.dev.cache_directory(directory)
    rows, _, _, cached, failures = retained(owner,worker,scope)
    day = worker.clock().astimezone(SG).date()
    groups = {}
    for code in scale.CATEGORIES:
        selected = [r for r in rows if r.workhead==code]
        groups[code] = dict(rows=len(selected),phones=sum(bool(r.phones) for r in selected),
            in_date=sum(bool(r.expiry and r.expiry>=day) for r in selected),
            target=sum(scale.eligible(r,day) for r in selected))
    return dict(groups=groups, cached=cached, failed_pages=len(failures), external_requests=0,
                valid_until=scope['valid_until'],retained_until=flow.cycle(scope,worker.clock())[1].isoformat())


def run(directory,connection,update,*,settings=None):
    from dev_sg_contact_access import normal
    from dev_sg_bca_leads import candidate_index, place_names, admit
    owner = DevLocalOwner(directory,read_only=True)
    cache_only = bool(settings and settings['cache_only'])
    selected = set(settings['workheads']) if settings else set(scale.CATEGORIES)
    worker = WorkerService(directory/'worker.sqlite3')
    normal(connection)
    require_local_target(workspace_binding(directory,connection,background=True))
    try:
        scope = flow.current_scale(owner,worker)
    except WorkerError as exc:
        if cache_only or exc.code!='authorization_missing':
            raise
        update('review',0)
        scope = review_product(directory,connection)
    cache = flow.dev.cache_directory(directory,create=True)
    flow.cleanup(worker,cache)
    if flow._unprotect(flow._protect(b'BCA',b'projection'),b'projection')!=b'BCA':
        raise WorkerError('protected_database')
    update('collecting',0)
    rows, manifests, requests, cached, failures = retained(owner,worker,scope,
        update=None if cache_only else update,workheads=selected)
    update('matching',len(rows))
    day = worker.clock().astimezone(SG).date()
    candidates = {}
    pool,names = candidate_index(directory,connection,coverage=candidates)
    places,partial = place_names(owner,connection)
    if pool is None or partial:
        raise WorkerError('source_rights')
    with owner.service.connect() as db:
        formal = {r[0] for r in db.execute("""SELECT json_extract(value,'$.enterprise_id') FROM objects
            WHERE kind=? AND json_extract(value,'$.synthetic')=0""",(LEAD,))}
    def commit(selection,records,refs):
        update('review',len(rows))
        return admit(owner,worker,connection,scope,records,refs,True,selection=selection,
                     on_approved=lambda:update('admitting',len(rows)))
    renewed=0
    if not cache_only:
        from dev_sg_bca_leads import renew_signed_profiles, command
        current,proofs=choose(rows,manifests,day)
        renewed=renew_signed_profiles(owner,worker,connection,scope,current,proofs,formal,update)
        legacy=flow.current(owner,worker)
        if flow.cycle(legacy,worker.clock())[0]>0:
            legacy_result=command(directory,connection,'bca-leads-fetch',True,progress=update)
            requests+=legacy_result['new_requests']
            observations,proofs=[],[]
            from dev_sg_bca_leads import page_manifest
            slot,_=flow.cycle(legacy,worker.clock())
            for offset in leads.OFFSETS:
                page=flow.read_page(worker,legacy,offset,owner=owner)
                if page is None:
                    break
                observations.extend(page.records)
                proofs.extend([page_manifest(worker,legacy,slot,offset)[1]]*len(page.records))
                if not page.possibly_truncated:
                    break
            renewed+=renew_signed_profiles(owner,worker,connection,legacy,observations,proofs,formal,update)
    return dict(assess(rows,manifests,day,selected,formal,candidates,names|places,update,commit,
                  cache_only=cache_only,requests=requests,cached=cached,failures=failures),renewed=renewed)


def assess(rows,manifests,day,selected,formal,candidates,names,update,commit,*,
           cache_only,requests,cached,failures):
    from dev_sg_bca_oneclick import classify, process
    pairs=[(r,m) for r,m in zip(rows,manifests,strict=True) if r.workhead in selected]
    rows,manifests=[r for r,_ in pairs],[m for _,m in pairs]
    records,refs=choose(rows,manifests,day)
    if cache_only:
        if requests:
            raise WorkerError('authorization_scope')
        candidate_set=classify(records,formal,candidates,names)
        result=dict(added=0,enriched=0,existing=len(candidate_set.existing),preview=True,
                    pending=len(candidate_set.eligible)+len(candidate_set.pending),requests=0)
        cached=len(rows)
    else:
        result = process(records,formal,candidates,names,lambda state,_:update(state,len(rows)),
                         lambda selection:commit(selection,records,refs),requests)
    expired = sum(not row.expiry or row.expiry<day for row in rows)
    return dict(result,companies=len(leads.grouped(rows)),cached=cached,expired=expired,
                outside=len(rows)-sum(scale.eligible(r,day) for r in rows),
                complete=sum(bool(r.phones and r.address) for r in records),
                failed_pages=len(failures),workheads=dict(Counter(r.workhead for r in rows)))
