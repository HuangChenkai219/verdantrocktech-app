"""Single Owner approval for independent CRM activity, never general employee scope."""
import argparse
from pathlib import Path
import sqlite3
import sys
from types import SimpleNamespace
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
if __name__ == '__main__':
    sys.path[:0] = [str(ROOT/'scripts'), str(ROOT/'src')]

import d4_workspaces as workspaces
import windows_dev as windows
from dev_local_owner import DevLocalOwner
from dev_myhijau_review import retry_busy, write_service
from dev_sg_contact_access import review, sign
from verdantrock_leads.api.auth import Principal
from verdantrock_leads.lead_collection.contracts import fingerprint
from verdantrock_leads.worker.acra_standing import _latest
from verdantrock_leads.worker.contracts import WorkerError

MARKETS = ['CN','SG','MY','VN']
KIND = 'dev_local_crm_daily_scope_v1'
ACTION = 'crm_daily_region_review'
TITLE = '绿磐科技 · 客户管理地域授权'
PROMPT = (
    '请由当前绿磐科技负责人本人确认。\n\n'
    '仅本机当前工作区、本人客户管理：中国大陆、新加坡、马来西亚、越南。\n'
    '允许独立取得且有权保存的客户资料建档、修改、查询，管理联系人、生产基地、'
    '产品需求、沟通跟进、拜访和应用内提醒。\n\n'
    '不改变共享员工地域，不增加采集、来源转客、营销、导出、商机或其他模块权限。'
    '不导入任何线索，不写入测试客户。\n\n'
    '授权重启后有效，直至本人撤销或绑定失效。是否同意？')
DAILY_ROUTES = frozenset({
    'schema','employees','customers','customer_create','customer_update','customer_detail','customer_batch','recycle_bin',
    'customer_history','followups','followup_create','followup_change','agenda','stats','operation',
    'preview','link_create','links','active_links','unlink',
})


class DailyPrincipal(Principal):
    shared_countries: list[str]


def _intent(owner, employee, key, revoked):
    db = workspaces.safe_path(owner.directory/'crm.sqlite3')
    info = db.stat()
    if not db.is_file() or info.st_nlink != 1:
        raise ValueError('unsafe_crm_path')
    binding = fingerprint(dict(profile='DEV_LOCAL',workspace=owner.directory.name,
        subject=employee['value']['subject'],employee=employee['id'],revision=employee['revision'],
        database=str(db),file_id=[info.st_dev,info.st_ino]))
    return dict(revision=key,binding=binding,revoked=revoked,countries=MARKETS,
                uses=['independent_customer','site','contact','demand','followup','visit','reminder'],
                shared_employee=False,collection=False,source_transfer=False,export=False,
                marketing=False,opportunity=False)


def _active(owner, employee):
    with owner.service.connect() as db:
        current = owner._current(db)
        if current != employee:
            return False
        value, actor = _latest(db, SimpleNamespace(management=owner.service), KIND, ACTION)
        return bool(value and actor==employee['id'] and value==_intent(owner,employee,value['revision'],False))


def countries(owner, employee):
    shared=employee['value']['countries']
    try:
        if _active(owner,employee):
            return list(dict.fromkeys([*MARKETS,*shared]))
    except (WorkerError,ValueError,KeyError,TypeError,OSError,sqlite3.Error):
        # Separate CRM rights must not affect the ordinary account or its previous scope.
        pass
    return list(shared)


def decide(*, revoke=False):
    directory=windows.local_workspace(create=False)
    with workspaces.file_lock(directory/'dev-standing-review.lock'):
        config=windows.validate_local(directory)
        owner=DevLocalOwner(directory)
        employee=owner.require_existing(config)
        if _active(owner,employee) != revoke:
            return 'already_active' if not revoke else 'already_inactive'
        prompt=('撤销本工作区仅供客户管理的四地补充权限？共享员工地域及所有业务记录均不变。'
                if revoke else PROMPT)
        key=str(uuid4())
        intent=_intent(owner,employee,key,revoke)
        signed_owner,actor,_=review(directory,config,prompt,title=TITLE)
        if (signed_owner.directory!=directory or actor!=employee or
                intent!=_intent(signed_owner,actor,key,revoke)):
            raise WorkerError('authorization_scope')
        writer=SimpleNamespace(service=write_service(signed_owner),_current=signed_owner._current,
                               _reusable=signed_owner._reusable)
        retry_busy(lambda: sign(writer,actor,config,KIND,ACTION,key,intent))
        if retry_busy(lambda: _active(signed_owner,actor))==revoke:
            raise WorkerError('authorization_scope')
        return 'revoked' if revoke else 'approved'


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    action=parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--approve',action='store_true')
    action.add_argument('--revoke',action='store_true')
    opts=parser.parse_args()
    print('CRM scope:',decide(revoke=opts.revoke),flush=True)
