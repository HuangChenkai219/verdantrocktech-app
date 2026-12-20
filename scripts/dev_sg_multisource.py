"""SG local cross-source operation. Only aggregate diagnostics go to stdout."""
import argparse
from collections import Counter
from datetime import datetime, timedelta
import json
import sqlite3
import time
from pathlib import Path
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'scripts'),str(ROOT/'src')]

import d4_workspaces as workspaces
from dev_acra_c_review import workspace_binding
from dev_acra_c_rights import require_local_target
from dev_local_owner import DevLocalOwner
from dev_sg_bca_leads import NOTICE, page_manifest
from dev_sg_bca_scale import SG
from dev_sg_contact_access import normal, review, sign
from windows_dev import local_workspace, validate_local
from verdantrock_leads.lead_collection import sg_multisource as multi
from verdantrock_leads.lead_collection.contracts import fingerprint
from verdantrock_leads.worker import sg_bca_leads as flow
from verdantrock_leads.worker.runtime import Worker
from verdantrock_leads.worker.contracts import WorkerError
from verdantrock_leads.worker.service import WorkerService

TITLE = 'SG-LEAD-MULTISOURCE-02'


def authorize(directory, connection, *, revoke=False):
    owner=DevLocalOwner(directory,read_only=True)
    worker=WorkerService(directory/'worker.sqlite3')
    original=flow.current_scale(owner,worker)
    try:
        current=flow.current_multi(owner,worker)
    except WorkerError as exc:
        if exc.code not in ('authorization_missing','authorization_expired','authorization_revoked'):
            raise
        current=None
    if current and not revoke:
        return dict(state='active',requests=0)
    if not current and revoke:
        return dict(state='inactive',requests=0)
    message = ('撤销本批多源许可并清理本批加密投影，保留原来源及账本。' if revoke else
        '原 Owner 审阅本机 BCA 新加坡补充范围，30 天内有效且不超过原许可。零费用，手动执行，不重试。\n'
        'BCA 同一开放数据集，按原九列查询 CR10B 第 51 条起最多 100 条，并按预制、混凝土、水泥、桩、粉磨、矿渣等'
        '八个固定英文行业词检索，每词最多 100 条，本轮最多 9 次。不得向外提交企业名单或 UEN。\n'
        '今后本授权有效期内，同一产品、原九列、原用途、原预算内可调整行业词、工作类别筛选、分页及数量，'
        '无需重新签发。每页不超过 100 条，每批不超过 1,000 条，BCA 每 UTC 日最多 200 次。\n'
        '复用双方获权的本机 ACRA、BCA 和 OSM 证据，按 UEN 或经交叉核对的主体进行去重、补证与变更预览。'
        '仅中国本机 DPAPI 加密投影，排除私人信息，不留原文，最迟 30 天清理。'
        '正式写入另审，禁止 CRM、导出、外传和触达。\n'+NOTICE)
    owner,employee,worker=review(directory,connection,message,title=TITLE)
    if flow.current_scale(owner,worker)!=original or employee['id']!=original['binding']['owner']:
        raise WorkerError('authorization_scope')
    key=uuid4()
    value=(dict(revision=str(key),previous=current['revision'],revoked=True) if revoke else
           flow.multi_policy(original,key,worker.clock()))
    # A local reader may hold a shared lock during a formal list refresh.
    # Reuse the same Owner command and payload after a rolled-back busy commit.
    for attempt in range(3):
        try:
            sign(owner,employee,connection,flow.MULTI_KIND,flow.MULTI_ACTION,key,value)
            break
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode!=sqlite3.SQLITE_BUSY or attempt==2:
                raise
            time.sleep(1.5)
            if flow.current_scale(owner,worker)!=original:
                raise WorkerError('authorization_scope')
    if revoke:
        removed=flow.cleanup(worker,flow.dev.cache_directory(directory),revoked_permission=fingerprint(current))
        return dict(state='revoked',removed=removed)
    if flow.current_multi(owner,worker)!=value:
        raise WorkerError('revision_conflict')
    return dict(state='active',product='sg_bca',valid_until=value['valid_until'],requests=0)


def supplemental(owner,worker,scope,*,progress=None,keys=None):
    slot,expiry=flow.cycle(scope,worker.clock())
    pages,records,manifests=[],[],[]
    requests=0
    for key in (multi.QUERIES if keys is None else keys):
        execution=flow.bca.lookup_execution_id(worker.authority_id,flow.operation(scope,slot,key))
        with worker.store.connect() as db:
            run=db.execute('SELECT status,error_code,external_pending FROM worker_runs WHERE id=?',(execution,)).fetchone()
        if not run and progress:
            adapter=flow.Page(worker,scope,key,owner=owner)
            adapter.stage(worker)
            Worker(worker,lease_seconds=90).run_once(execution_id=adapter.execution)
            with worker.store.connect() as db:
                run=db.execute('SELECT status,error_code,external_pending FROM worker_runs WHERE id=?',(execution,)).fetchone()
                requests+=db.execute('SELECT count(*) FROM provider_usage WHERE run_id=?',(execution,)).fetchone()[0]
        if not run:
            continue
        if run['status'] not in ('partial','completed'):
            if run['external_pending'] or run['status']!='failed':
                raise WorkerError('unsafe_resume')
            with worker.store.connect() as db:
                response=db.execute("""SELECT json_extract(checkpoint_json,'$.http_status') FROM worker_steps
                    WHERE run_id=? AND step_key LIKE 'bca-response:%'""",(execution,)).fetchone()
            if not response or response[0] in (401,403,429):
                raise WorkerError('rate_limit_busy')
            pages.append(dict(key=key,error=run['error_code'],http=response[0]))
            continue
        page=flow.read_page(worker,scope,key,owner=owner)
        _,meta=page_manifest(worker,scope,slot,key)
        pages.append(dict(key=key,usage=meta['usage'],rows=len(page.records),more=page.possibly_truncated))
        records.extend(page.records)
        manifests.extend([meta]*len(page.records))
        if progress:
            progress('collecting',len(records))
    if flow.current_multi(owner,worker)!=scope or worker.clock()>=expiry:
        raise WorkerError('source_rights')
    return records,manifests,dict(pages=pages,requests=requests)


def enrich(directory, connection, *, execute):
    from dev_sg_bca_leads import (LEAD, FormalLeadService, Principal, additional_registrations,
        read_formal, review_extra_field)
    owner=DevLocalOwner(directory,read_only=True)
    worker=WorkerService(directory/'worker.sqlite3')
    extension=flow.current_scale(owner,worker)
    def candidates(host):
        with host.service.connect() as db:
            keys={r[0] for r in db.execute("""SELECT json_extract(value,'$.enterprise_id')
                FROM objects WHERE kind=? AND owner=? AND json_extract(value,'$.synthetic')=0""",
                (LEAD,extension['binding']['owner']))}
        base=read_formal(host,keys)
        legacy={k:v for k,v in base.items() if any(f.field=='company_type' and
                f.fact.value.startswith('CR10B ') for f in v.qualification_fields)}
        return additional_registrations(host,worker,extension,legacy)
    items=candidates(owner)
    if not execute or not items:
        return dict(state='review_required' if items else 'unchanged',eligible=len(items),updated=0,requests=0)
    owner,employee,worker=review(directory,connection,
        f'确认将 {len(items)} 家现有预制企业的有效 CR10A 自动化预制登记补入正式线索？'
        '按相同 UEN 和规范名称关联，保留原 CR10B、地址、电话和跟进历史。仅增加业务类型及到期日证据，'
        '不新增企业，不开通 CRM、导出或触达。沿用原加密投影期限。\n'+NOTICE,title=TITLE)
    if (employee['id']!=extension['binding']['owner'] or flow.current_scale(owner,worker)!=extension
            or items!=candidates(owner)):
        raise WorkerError('revision_conflict')
    actor=Principal(employee_id=employee['id'],role='admin',countries=['SG'])
    def verify(db):
        current=owner._current(db)
        if current and owner._reusable(db,current,connection,worker.clock()):
            return current
    from verdantrock_leads.management.service import ManagementService
    writer=ManagementService(owner.service.path,isolated_root=directory,exclusive_writes=True)
    service=FormalLeadService(writer,items.get,verify_owner=verify,require_complete_profile=True)
    for updated in items.values():
        for attempt in range(3):
            try:
                review_extra_field(service,actor,updated,updated.qualification_fields[-1])
                break
            except sqlite3.OperationalError as error:
                if error.sqlite_errorcode!=sqlite3.SQLITE_BUSY or attempt==2:
                    raise
                time.sleep(1)
    saved=read_formal(owner,set(items))
    if saved!=items:
        raise WorkerError('revision_conflict')
    return dict(state='committed',updated=len(saved),requests=0,added=0)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['review','revoke','bca','status','enrich'])
    parser.add_argument('--government-only',action='store_true')
    parser.add_argument('--query',action='append',help='keyword:precast:100:50 or workhead:CR10B:50:100')
    parser.add_argument('--execute',action='store_true')
    args=parser.parse_args()
    directory=local_workspace(create=False)
    connection=validate_local(directory)
    with workspaces.file_lock(directory/'dev-standing-review.lock'):
        if args.action=='enrich':
            return enrich(directory,connection,execute=args.execute)
        if args.action in ('review','revoke') and args.execute:
            return authorize(directory,connection,revoke=args.action=='revoke')
        owner=DevLocalOwner(directory,read_only=True)
        worker=WorkerService(directory/'worker.sqlite3')
        scope=flow.current_multi(owner,worker)
        fetch=args.execute and args.action=='bca'
        if fetch:
            normal(connection)
            require_local_target(workspace_binding(directory,connection,background=True))
        flow.dev.cache_directory(directory,create=fetch)
        keys=list(dict.fromkeys(args.query or multi.QUERIES))
        if sum(multi.plan(k)['maximum_records'] for k in keys)>scope['max_rows']:
            raise WorkerError('request_budget')
        _,_,report=supplemental(owner,worker,scope,progress=(lambda *_:None) if fetch else None,keys=keys)
        return report


if __name__=='__main__':
    try:
        print(json.dumps(main()))
    except Exception as exc:
        import traceback
        print(json.dumps(dict(state='blocked', code=getattr(exc,'sqlite_errorname',getattr(exc,'code',type(exc).__name__)),
            location=[(t.name,t.lineno) for t in traceback.extract_tb(exc.__traceback__)[-6:]])))
        sys.exit(1)
