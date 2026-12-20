"""Independent Single Owner approval for MY domestic construction material certification."""
import sys
from datetime import datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import d4_workspaces as workspaces
from dev_myhijau_review import retry_busy, write_service
from dev_sg_contact_access import review, sign
from verdantrock_leads.worker import dev_standing
from verdantrock_leads.worker.acra_standing import _latest
from verdantrock_leads.worker.contracts import WorkerError

TITLE = 'MY-LEAD-CIDB-01'
KIND = 'cidb_my_standing_v1'
ACTION = 'cidb_my_review'
PROMPT = ('马来西亚 CIDB 建材认证 · 仅本机手动采集\n'
          '确认持有适用使用依据。仅限 CIDB 建材名录、CCPM 与 CONVINCE 公开认证查询，'
          '企业和工厂地址、企业名称、注册标识、产品、证书及公开业务联系方式。'
          '允许与 MyHIJAU 在本机内部去重、补全和正式线索读写。\n'
          '90 天，每 UTC 日三渠道合计最多 180 次、间隔至少 3 秒，零费用，本机加密留存最多 30 天。'
          '不含 CRM、导出、营销、定时或绕过访问限制。是否批准？')


def policy(binding, key, now):
    return dict(binding=binding, revision=key, issued_at=now.isoformat(),
        valid_until=(now + timedelta(days=90)).isoformat(), country='MY', provider='cidb',
        origins=['https://www.cidb.gov.my/', 'https://ccpm.cidb.gov.my/', 'https://convince.cidb.gov.my/'],
        daily=180, interval=3, retention_days=30, cost=0, automatic=False, revoked=False,
        fields=['manufacturer','registration','company_address','plant','product','certificate','business_contact'],
        actions=['discover','read','associate_myhijau','enrich','formal_write','formal_read'],
        crm=False, export=False, marketing=False)


def current(owner, worker, *, rules=None):
    rules = rules or sys.modules[__name__]
    binding = dev_standing.binding_for(owner, worker)
    with owner.service.connect() as db:
        value, actor = _latest(db, SimpleNamespace(management=owner.service), rules.KIND, rules.ACTION)
    if not value:
        raise WorkerError('authorization_missing')
    issued = datetime.fromisoformat(value['issued_at'])
    if actor != binding['owner'] or value != rules.policy(binding, value['revision'], issued):
        raise WorkerError('authorization_scope')
    if not issued <= worker.clock() < datetime.fromisoformat(value['valid_until']):
        raise WorkerError('authorization_expired')
    return value


def commit_review(owner, employee, worker, connection, *, rules=None):
    rules = rules or sys.modules[__name__]
    key = str(uuid4())
    value = rules.policy(dev_standing.binding_for(owner, worker), key, worker.clock())
    writer = SimpleNamespace(service=write_service(owner), _current=owner._current, _reusable=owner._reusable)

    def attempt():
        if dev_standing.binding_for(owner, worker) != value['binding'] or employee['id'] != value['binding']['owner']:
            raise WorkerError('authorization_scope')
        sign(writer, employee, connection, rules.KIND, rules.ACTION, key, value)

    retry_busy(attempt)
    if retry_busy(lambda: current(owner, worker, rules=rules)) != value:
        raise WorkerError('authorization_scope')
    return value


def issue(*, rules=None):
    rules = rules or sys.modules[__name__]
    import windows_dev as w
    from dev_local_owner import DevLocalOwner
    from verdantrock_leads.worker.service import WorkerService
    directory = w.local_workspace(create=False)
    with workspaces.file_lock(directory/'dev-standing-review.lock'):
        connection = w.validate_local(directory)
        owner = DevLocalOwner(directory)
        owner.require_existing(connection)
        worker = WorkerService(directory/'worker.sqlite3')
        try:
            return current(owner, worker, rules=rules)
        except WorkerError as exc:
            if exc.code not in ('authorization_missing','authorization_expired'):
                raise
        owner, employee, worker = review(directory, connection, rules.PROMPT, title=rules.TITLE)
        return commit_review(owner, employee, worker, connection, rules=rules)


if __name__ == '__main__':
    print('CIDB_OWNER_APPROVED', issue()['valid_until'])
