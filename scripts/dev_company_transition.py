"""Read-only transition preview and controlled activation for the CRM-03.1 recovery point.

No startup, provider actions, retiming, account enrollment, or database restore here.
The installer is separate from the default inspection and requires the native Owner.
"""
from contextlib import closing
import base64
import json
import os
from pathlib import Path
import sqlite3
import sys
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
if __name__=='__main__':
    sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'src')]

import dev_company_records as company
from dev_company_records import CompanyRecords,org_fields,account_binding
from dev_local_owner import DevLocalOwner
from dev_myhijau import product_type,segments
from dev_cream import supplement
import windows_dev as windows

RECOVERY='crm031-recovery-20261226.dpapi'


def plan(vault):
    if vault['purpose']!='recovery_only' or vault['format']!=1:raise ValueError('invalid_snapshot')
    candidates={k:[] for k in company.PRODUCTS}
    my_rows=[]
    sites={}
    for cc,eid,part,until,data in vault['observations']:
        if cc!='my':continue
        if part=='cream_ref' and data.get('website'):
            sites[eid]={'website':data['website']}
        if part=='main':
            category=product_type(data.get('product',''))
            if category:
                my_rows.append(dict(data,company_type=category,segments=data.get('segments') or segments(data['product'])))
    permitted_my={r['enterprise_id']:r for r in supplement(my_rows,sites)[0]}
    fresh={cc:{r['enterprise_id']:r for r in items} for cc,items in vault['regional'].items()}
    fresh['sg']={r['enterprise_id']:r for r in vault['sg']}
    for entry in vault['admissions']:
        ref=entry['record']
        if ref.get('held'):continue
        cc='sg' if entry['kind']=='formal_lead_admission' else entry['kind'].rsplit('_',1)[1]
        eid=ref['enterprise_id']
        data=fresh[cc].get(eid)
        if not data:continue
        provider=ref.get('provider')
        revision=str(entry['revision'])+':'+company.sha256(company.encode(ref)).hexdigest()
        verified=entry['updated']
        if cc=='my':
            data=permitted_my.get(eid)
            if not data:continue
            provider='myhijau' if provider=='myhijau' else 'my_official'
        if cc=='sg':
            from verdantrock_leads.lead_collection.sg_bca import DATASET_ID
            if not ref.get('complete_profile_admission') or data.get('datasets')!=[DATASET_ID]:continue
            if data.get('id')!=ref.get('lead_id'):raise ValueError('wrong_lead')
            revision=data['source_revision']
            verified=max([entry['created'],*(f['observed_at'] for f in data['profile_fields'])],key=company.time_value)
            data=CompanyRecords.sg_fields(data,data.get('registration_id',''))
            provider='sg_bca'
        if cc=='vn':
            if ref.get('provincial_ref'):continue
            if not provider and ref.get('yellow_ref'):provider='vn_yellowpages'
        if provider not in company.PRODUCTS[cc]:continue
        fields=org_fields(cc,data)
        if not fields:continue
        record=dict(fields,enterprise_id=eid,country_code=cc.upper())
        if cc=='sg':record['id']=ref['lead_id']
        candidates[cc].append((record,dict(source=provider,first=entry['created'],verified=verified,revision=revision)))
    return candidates


def check(vault):
    with closing(sqlite3.connect(':memory:')) as db:
        db.deserialize(base64.b64decode(vault['crm_snapshot'],validate=True))
        db.execute('PRAGMA query_only=ON')
        if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('crm_integrity')
        active=db.execute('SELECT count(*) FROM crm_active_links').fetchone()[0]
    candidates=plan(vault)
    counts={cc:len(v) for cc,v in candidates.items()}
    for cc,v in candidates.items():
        if len({company.company_key(cc,r) for r,_ in v})!=len(v):raise ValueError('duplicate_identity')
    return dict(eligible=counts,admissions=len(vault['admissions']),observations=len(vault['observations']),
                map_files=len(vault['map_points']),original_active=active,as_of=vault['as_of'])


def stage(path,binding,candidates):
    store=CompanyRecords.create(path,binding)
    for cc,pairs in candidates.items():
        if store.observe(cc,pairs)!=len(pairs):raise ValueError('incomplete_archive')
    reopened=CompanyRecords(path,binding)
    for cc,pairs in candidates.items():
        restored=reopened.directory(cc)
        if len(restored)!=len(pairs):raise ValueError('count_mismatch')
        for row,meta in pairs:
            current=restored[company.company_key(cc,row)]
            if (not current or any(current.get(k)!=v for k,v in row.items() if k in company.BASIC)
                    or current['verified_at']!=meta['verified']):
                raise ValueError('field_mismatch')


def validate_baseline(db,vault):
    # Session refresh, task telemetry and unrelated module edits do not invalidate the snapshot.
    current={r[0]:(r[1],json.loads(r[2])) for r in db.execute(
        "SELECT id,revision,value FROM objects WHERE kind IN ('formal_lead_admission','formal_lead_admission_my','formal_lead_admission_cn','formal_lead_admission_vn')")}
    if current!={a['id']:(a['revision'],a['record']) for a in vault['admissions']}:
        raise ValueError('admissions_changed_reconcile_before_import')
    for stamp, in db.execute("""SELECT updated_at FROM objects WHERE kind IN (
        'dev_bca_lead_revision','dev_bca_scale_revision','dev_local_standing_revision',
        'sg_bca_formal_scope','formal_lead_destination_review','cn_gd_six_standing_v1',
        'cn_gd_six_history_v1','myhijau_standing_v1','my_cream_standing_v1',
        'vn_materials_standing_v1','vn_yellowpages_standing_v1')"""):
        if company.time_value(stamp)>company.time_value(vault['as_of']):
            raise ValueError('source_policy_changed_review_again')


def main(activate=False):
    directory=windows.local_workspace(create=False)
    cfg=windows.validate_local(directory)
    owner=DevLocalOwner(directory,read_only=True)
    employee=owner.require_existing(cfg)
    wsid=directory.name[5:]
    backup=windows.workspaces.safe_path(windows.workspaces.base_path()/'dev-local-owner-backups'/wsid/RECOVERY)
    vault=company.unseal(backup,'recovery:'+wsid)
    result=check(vault)
    with owner.service.connect() as db:
        validate_baseline(db,vault)
    result.update(source_baseline_matches=True,already_installed=(directory/company.DB_NAME).is_file())
    print(json.dumps(result,ensure_ascii=False),flush=True)
    if not activate:return
    # Single activation, never a per-company workflow. Do not import a stale backup over new admissions.
    from dev_sg_contact_access import review
    target=company.checked(directory/company.DB_NAME)
    with windows.workspaces.file_lock(directory/'dev-standing-review.lock'):
        if target.exists():raise FileExistsError('already_installed')
        msg=('安装本机企业长期档案，保留原库和原始时间。仅使用已核定的公开企业事实。'
             '不导入受限来源、不创建客户，不改变采集、外发及营销权限。\n'
             '本次各地企业数 '+str(result['eligible'])+'。是否按已验收方案正式启用？')
        verified,user,_=review(directory,cfg,msg,title='企业档案 · 正式启用')
        if user!=employee or verified.directory!=directory:raise ValueError('owner_changed')
        def unchanged():
            with owner.service.connect() as db:
                validate_baseline(db,vault)
            if owner.require_existing(cfg)!=employee:raise ValueError('owner_changed')
        unchanged()
        pending=company.checked(directory/('company-install-'+str(uuid4())+'.sqlite3'))
        stage(pending,account_binding(directory,employee),plan(vault))
        unchanged()
        if os.name!='nt' or target.exists():raise ValueError('unsafe_publish')
        pending.rename(target)  # Windows rename fails if another process has published first.
        print('Company records installed. Reopen via the approved launcher.')


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--activate',action='store_true',help='requires separate formal activation approval')
    main(parser.parse_args().activate)
