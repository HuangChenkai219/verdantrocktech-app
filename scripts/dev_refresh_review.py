"""One attended addendum for existing temporary admissions, independent of CRM grants."""
from datetime import datetime
from types import SimpleNamespace
from uuid import uuid4
import json
import sys

import d4_workspaces as workspaces
import dev_china_review
from dev_china import China
from dev_cidb import Certification, URLS
from dev_company_records import installed, complete
from dev_sg_contact_access import review, sign
from dev_vn_provincial_scan import Portal, SLUGS, TERMS
from verdantrock_leads.lead_collection.contracts import fingerprint
from verdantrock_leads.worker import dev_standing
from verdantrock_leads.worker.acra_standing import _latest
from verdantrock_leads.worker.contracts import WorkerError

KIND='lead_refresh_existing_v1'
ACTION='lead_refresh_review'
MARKETS=('my','vn','cn')
LIMITS={'my':2,'vn':80,'cn':3}
REFS={'my':'cidb_ref','vn':'provincial_ref','cn':None}
ROUTES={'my':{k:URLS[k] for k in ('book','book2024')},
        'cn':{k:v for k,v in (dev_china_review.ROUTES|dev_china_review.EXTRA).items()
              if k in ('zj_xls','zj_history','zj_published_xls')},
        'vn':dict(slugs={k:SLUGS[k] for k in ('registration','enterprises','conformity')},
                  terms=TERMS,origin='https://data.sonla.gov.vn/')}


def provider(cc,owner,connection):
    # A scheduled action uses the same active local employee and workspace, not a UI token.
    return {'my':Certification,'vn':Portal,'cn':China}[cc](owner,connection,owner._current)


def admissions(p,cc,actor):
    with p.management.connect() as db:
        return {k:json.loads(v) for k,v in db.execute(
            'SELECT natural_key,value FROM objects WHERE kind=? AND owner=?',
            ('formal_lead_admission_'+cc,actor.employee_id))}


def reference(cc,value):
    return value.get(REFS[cc],{}) if REFS[cc] else value


def anchor(row):
    # Keep the lookup key compatible with existing Owner decisions. An ID may be
    # name-derived, so only the separate evidence comparison may admit a renewal.
    return fingerprint([row['country_code'],row.get('tax_id') or row['enterprise_id']])


def targets(p,cc,store):
    scope,actor=p.authorize()
    rows=p.read()
    if isinstance(rows,dict):rows=rows.values()
    current=admissions(p,cc,actor)
    archive=store.directory(cc)
    result={}
    for row in rows:
        key=row['enterprise_id']
        if (cc+':'+key in archive or not complete(row) or not row.get('segments') or
                current[key].get('held') or any(row.get(k) for k in
                ('identity_conflict','private','restricted','private_fields','restricted_fields'))):
            continue
        ref=reference(cc,current[key])
        if ref.get('grant')!=scope['revision']:continue
        if cc=='cn' and not set(row['channels'])<=set(ROUTES['cn']):continue
        if cc=='vn' and not row.get('tax_id'):continue
        result[key]=dict(anchor=anchor(row),until=ref['until'])
    if len({r['anchor'] for r in result.values()})!=len(result):
        raise WorkerError('source_version_changed')
    return dict(parent=scope['revision'],end=scope['valid_until'],targets=result)


def snapshot(owner,connection,employee):
    store=installed(owner.directory,employee)
    if not store:raise WorkerError('protected_database')
    result={}
    for cc in MARKETS:
        p=provider(cc,owner,connection)
        result[cc]=targets(p,cc,store)
        if cc=='cn':
            result[cc]['attachment']=dev_china_review.additional(owner,p.worker)['revision']
    return result


def decision(owner,worker):
    with owner.service.connect() as db:
        value,actor=_latest(db,SimpleNamespace(management=owner.service),KIND,ACTION)
    if not value:raise WorkerError('authorization_missing')
    if (value.get('revoked') or value['binding']!=dev_standing.binding_for(owner,worker)
            or value['binding']['owner']!=actor or value['routes']!=fingerprint(ROUTES)
            or value['limits']!=LIMITS or value['cost']!=0 or not value['existing_only']):
        raise WorkerError('authorization_revoked')
    return value


def allowed(p,cc,decision_value,scope):
    sub=decision_value['sources'][cc]
    if not (scope['binding']==decision_value['binding'] and scope['revision']==sub['parent']
            and scope['valid_until']==sub['end'] and not scope['revoked'] and scope['cost']==0
            and scope['retention_days']==30 and scope['interval']>=3
            and datetime.fromisoformat(decision_value['issued_at'])<=p.worker.clock()<datetime.fromisoformat(sub['end'])):
        raise WorkerError('authorization_scope')
    if cc=='cn' and dev_china_review.additional(p.owner,p.worker)['revision']!=sub['attachment']:
        raise WorkerError('authorization_scope')
    return sub


def issue():
    import windows_dev as w
    from dev_local_owner import DevLocalOwner
    from verdantrock_leads.worker.service import WorkerService
    d=w.local_workspace(create=False)
    with workspaces.file_lock(d/'dev-standing-review.lock'):
        connection=w.validate_local(d)
        owner=DevLocalOwner(d)
        employee=owner.require_existing(connection)
        worker=WorkerService(d/'worker.sqlite3')
        try:
            old=decision(owner,worker)
        except WorkerError as exc:
            if exc.code not in ('authorization_missing','authorization_revoked'):raise
        else:
            if all(worker.clock()<datetime.fromisoformat(x['end']) for x in old['sources'].values()):
                return old
        frozen=snapshot(owner,connection,employee)
        n={cc:len(v['targets']) for cc,v in frozen.items()}
        prompt=(f"仅维护当前企业 · 零费用 · 每日检查，默认提前 3 天。允许首次联网核验、定时补跑和手动更新。\n"
                f"马来西亚 {n['my']} 家：CIDB 两版名录。越南 {n['vn']} 家：山罗公示、登记与公开信息。\n"
                f"湛江 {n['cn']} 家：原表、历史公告、主附件 284221（另授重复获取，不复用一次性票据）。不含云浮。\n"
                "请确认原使用依据允许上述自动重新获取及独立留存。原授权期间内每日分别至多 2、80、3 次，间隔至少 3 秒。\n"
                "仅更新已匹配线索，每次真实响应按原权限加密最多 30 天。旧内容不改原日期，无新增、CRM、导出或营销。\n"
                "本次确认不替代来源许可。是否批准并启用？")
        owner,employee,worker=review(d,connection,prompt,title='LEAD-REFRESH-01 · 线索自动维护')
        if snapshot(owner,connection,employee)!=frozen:raise WorkerError('source_version_changed')
        key=str(uuid4())
        value=dict(binding=dev_standing.binding_for(owner,worker),revision=key,issued_at=worker.clock().isoformat(),
                   sources=frozen,limits=LIMITS,cost=0,existing_only=True,routes=fingerprint(ROUTES),revoked=False)
        sign(owner,employee,connection,KIND,ACTION,key,value)
        if decision(owner,worker)!=value:raise WorkerError('authorization_scope')
        return value


if __name__=='__main__':
    grant=issue()
    print('Approved existing only', {k:len(v['targets']) for k,v in grant['sources'].items()})
