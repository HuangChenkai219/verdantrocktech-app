"""One native review for the independent MY directory scope. No global country escalation."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4
import sqlite3
import time
import d4_workspaces as workspaces
from verdantrock_leads.management.service import ManagementService
from dev_sg_contact_access import review, sign
from verdantrock_leads.worker import dev_standing
from verdantrock_leads.worker.acra_standing import _latest
from verdantrock_leads.worker.contracts import WorkerError
from types import SimpleNamespace

KIND='myhijau_standing_v1'
ACTION='myhijau_review'
LIMIT_KIND='myhijau_daily_supplement_v1'
LIMIT_ACTION='myhijau_daily_review'
DAILY_LIMIT=180
TITLE='MY-LEAD-MYHIJAU-02'
PROMPT=('马来西亚 MyHIJAU · 仅本机手动采集\n'
        '确认持有适用使用依据，并同意在当前工作区新增仅限 MY 的目录发现、制造商及产品详情、公司地址、公开业务联系方式、内部去重及正式线索写入和查看。\n'
        '有效 90 天，每 UTC 日最多 60 次，间隔至少 3 秒，零采购。本机加密保留最多 30 天。'
        '不含 CRM、导出、营销、定时或其他国家权限。是否批准？')


def policy(binding,key,now):
    return dict(binding=binding,revision=key,issued_at=now.isoformat(),
        valid_until=(now+timedelta(days=90)).isoformat(),country='MY',provider='myhijau',
        origin='https://www.myhijau.my/directory/',daily=60,interval=3,retention_days=30,
        fields=['manufacturer','company_address','product','business_contact','listing','expiry'],
        actions=['discover','read','associate','formal_write','formal_read'],
        automatic=False,crm=False,export=False,marketing=False,cost=0,revoked=False)


def current(owner,worker):
    binding=dev_standing.binding_for(owner,worker)
    with owner.service.connect() as db:
        value,actor=_latest(db,SimpleNamespace(management=owner.service),KIND,ACTION)
    if not value:
        raise WorkerError('authorization_missing')
    issued=datetime.fromisoformat(value['issued_at'])
    if actor!=binding['owner'] or value!=policy(binding,value['revision'],issued):
        raise WorkerError('authorization_scope')
    if not issued<=worker.clock()<datetime.fromisoformat(value['valid_until']):
        raise WorkerError('authorization_expired')
    return value


def write_service(owner):
    return ManagementService(owner.service.path,isolated_root=owner.directory,exclusive_writes=True)


def _supplement(scope,key):
    return dict(revision=key,parent=scope['revision'],binding=scope['binding'],
                valid_until=scope['valid_until'],daily=DAILY_LIMIT,interval=scope['interval'],
                provider=scope['provider'],country=scope['country'],cost=0)


def daily_limit(owner,scope):
    # Keep the base decision intact: retained projections use it as DPAPI entropy.
    with owner.service.connect() as db:
        value,actor=_latest(db,SimpleNamespace(management=owner.service),LIMIT_KIND,LIMIT_ACTION)
    if not value or value.get('parent')!=scope['revision']:
        return scope['daily']
    if actor!=scope['binding']['owner'] or value!=_supplement(scope,value['revision']):
        raise WorkerError('authorization_scope')
    return value['daily']


def extend_daily():
    import windows_dev as w
    from dev_local_owner import DevLocalOwner
    from verdantrock_leads.worker.service import WorkerService
    directory=w.local_workspace(create=False)
    with workspaces.file_lock(directory/'dev-standing-review.lock'):
        connection=w.validate_local(directory)
        owner=DevLocalOwner(directory)
        worker=WorkerService(directory/'worker.sqlite3')
        scope=current(owner,worker)
        if daily_limit(owner,scope)==DAILY_LIMIT:
            return DAILY_LIMIT
        prompt=('MY · MyHIJAU 目录增量采集\n仅调整原手动采集日上限，从 60 次增至 180 次（UTC 日），'
                '已用次数和未决请求继续计入。每次间隔至少 3 秒，零费用。\n'
                '原产品、字段、制造商用途、30 天加密留存上限和到期日均不变。'
                '不含 CRM、导出、营销和定时。是否批准？')
        owner,employee,worker=review(directory,connection,prompt,title='MY-LEAD-MYHIJAU-03')
        writer=SimpleNamespace(service=write_service(owner),_current=owner._current,_reusable=owner._reusable)
        key=str(uuid4())
        def attempt():
            if current(owner,worker)!=scope or employee['id']!=scope['binding']['owner']:
                raise WorkerError('authorization_scope')
            sign(writer,employee,connection,LIMIT_KIND,LIMIT_ACTION,key,_supplement(scope,key))
        retry_busy(attempt)
        return daily_limit(owner,scope)


def retry_busy(operation):
    """Retry only a contention rollback, keeping authorization and command IDs fixed."""
    for attempt in range(3):
        try:
            return operation()
        except sqlite3.OperationalError as exc:
            if (getattr(exc,'sqlite_errorcode',0) & 255) not in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED) or attempt==2:
                raise
            time.sleep(1.5)


def commit_review(owner,employee,worker,connection):
    key=str(uuid4())
    value=policy(dev_standing.binding_for(owner,worker),key,worker.clock())
    writer=SimpleNamespace(service=write_service(owner),_current=owner._current,_reusable=owner._reusable)
    def attempt():
        if dev_standing.binding_for(owner,worker)!=value['binding'] or employee['id']!=value['binding']['owner']:
            raise WorkerError('authorization_scope')
        sign(writer,employee,connection,KIND,ACTION,key,value)
    retry_busy(attempt)
    if retry_busy(lambda:current(owner,worker))!=value:
        raise WorkerError('authorization_scope')
    return value


def issue():
    import windows_dev as w
    from dev_local_owner import DevLocalOwner
    from verdantrock_leads.worker.service import WorkerService
    directory=w.local_workspace(create=False)
    with workspaces.file_lock(directory/'dev-standing-review.lock'):
        connection=w.validate_local(directory)
        owner=DevLocalOwner(directory)
        owner.require_existing(connection)
        worker=WorkerService(directory/'worker.sqlite3')
        try:
            return current(owner,worker)
        except WorkerError as exc:
            if exc.code not in ('authorization_missing','authorization_expired'):
                raise
        # No SQLite transaction remains open while the Owner reads the prompt.
        owner,employee,worker=review(directory,connection,PROMPT,title=TITLE)
        return commit_review(owner,employee,worker,connection)


if __name__=='__main__':
    print('MYHIJAU_OWNER_APPROVED',issue()['valid_until'])
