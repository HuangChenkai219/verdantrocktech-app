"""Targeted offline tests for the manual mainland directory and evidence gates."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))


def test_china_plan_never_borrows_other_country_routes():
    from verdantrock_leads.lead_collection.router import CountrySourceRouter
    from verdantrock_leads.lead_collection.errors import LeadError
    plan=CountrySourceRouter.plan_china
    for country,provider in [('VN','cn_gd_readymix'),('CN','vn_materials'),('SG','cn_gd_readymix')]:
        with pytest.raises(LeadError):
            plan(Path('config'),country_code=country,provider=provider)
    assert plan(Path('config'),country_code='CN',provider='cn_gd_readymix')==(
        'yf_active','zj_notice','zj_xls','zj_history')


def test_fixed_sources_independent_of_sg_and_vn_grants():
    import dev_china_review as review
    from dev_china import China
    from datetime import datetime,timezone
    from verdantrock_leads.worker.contracts import WorkerError
    provider=object.__new__(China)
    grant=review.policy({'owner':'local'},'cn-review',datetime.now(timezone.utc))
    assert grant['country']=='CN' and grant['daily']==30 and grant['interval']==3
    assert not any(grant[k] for k in ('automatic','export','marketing','crm'))
    assert provider.plan(grant)==tuple(review.ROUTES)
    for key in ('https://unapproved.test','zj_xls?url=foreign','asem','../zj_notice'):
        with pytest.raises(WorkerError):
            provider.endpoint(key)
    with pytest.raises(WorkerError):
        provider.plan(dict(grant,products={'third_party':'http://unapproved.test'}))


def _html(title,rows):
    return ('<h1>'+title+'</h1><p>住建局举报电话 0759-3588026</p><table>'+
            ''.join('<tr>'+''.join('<td>'+v+'</td>' for v in row)+'</tr>' for row in rows)+
            '</table><footer>主管部门电话 0759-3588088</footer>').encode()


YF='云浮市具有资质的在产预拌混凝土搅拌站名单'
ZJ='湛江市取得预拌混凝土专业承包资质企业名单（截至2026年7月3日）'
HEADER=['序号','行政区域','企业名称','详细地址','联系人及联系电话','资质类别及等级','发证机关','备注']


def _row(i,name,phone,address='湛江市霞山区测试大道二号',note=''):
    return [str(i),'霞山区',name,address,phone,'预拌混凝土专业承包不分等级','市住房和城乡建设局',note]


def test_table_scoped_contacts_and_evidence_types():
    from verdantrock_leads.lead_collection.china import extract,resolve
    old=_html(YF,[['序号','企 业 名 称','地 址','联系人','联系电话'],
        ['1','云浮示例有限公司','云浮市云城区测试路3号','示例甲','0766-8123456'],
        ['2','云浮示例有限公司','云浮市云城区另一段测试路1号','示例乙','0766-8123456'],
        ['3','云浮例二有限公司','云浮市云城区测试路4号','示例丙','私人电话13800138000']])
    obs=extract('yf_active',old)
    assert all('示例甲' not in repr(r) for r in obs)
    leads,stats=resolve(obs)
    assert stats['records']==3 and stats['review']==1 and stats['duplicates']==1
    assert len(leads)==1 and leads[0]['phone']=='+867668123456'
    assert len(leads[0]['sites'])==2 and '在产' in leads[0]['evidence_type']
    assert '3588026' not in str(leads) and '3588088' not in str(leads)
    with pytest.raises(ValueError):
        extract('yf_active',_html('建筑施工企业名单',[HEADER,_row(1,'某公司','13800138000')]))


def test_official_versions_aliases_and_contact_fallback():
    from verdantrock_leads.lead_collection.china import rows_for,resolve
    previous=rows_for('zj_history','2025-10-24',[HEADER,
               _row(1,'测试甲有限公司','示例甲：13800138000'),
               _row(2,'旧名有限公司','示例乙：0759-2234567'),
               _row(3,'只有旧版有限公司','0759-2334567')])
    current=rows_for('zj_xls','2026-07-03',[HEADER,
              _row(1,'测试甲有限公司','示例甲：138001380000'),
              _row(2,'新名有限公司','示例乙：0759-2123456',note='原旧名有限公司'),
              _row(3,'新名集团有限公司','0759-2123456')])
    items,stats=resolve(previous+current)
    assert len(items)==3 and stats['duplicates']==2 and stats['history_only']==1
    assert len({x['enterprise_id'] for x in items})==3
    item=next(x for x in items if x['name']=='测试甲有限公司')
    assert item['phone']=='+8613800138000' and '2025-10-24' in item['evidence_type']
    assert stats['supplemented']==1 and '在产' not in item['company_type']
    assert all('示例甲' not in str(x) for x in items)
    assert resolve(current+previous)==(items,stats)


def test_qualified_scope_and_recent_status_are_not_inferred_from_name():
    from verdantrock_leads.lead_collection.china import rows_for,resolve
    dealer=_row(1,'混凝土销售公司','13800138000')
    dealer[5]='建筑工程施工总承包'
    inactive=_row(2,'原站有限公司','0759-2234567',note='资质已被撤销')
    bad=_row(3,'第三有限公司','监管电话 0759-2234567')
    qualified=_row(4,'甲工程有限公司','0759-2234567')
    items,stats=resolve(rows_for('zj_xls','2026-07-03',[HEADER,dealer,inactive,bad,qualified]))
    assert [r['name'] for r in items]==['甲工程有限公司']
    assert stats['review']==1 and stats['excluded']==2
    assert '资质' in items[0]['evidence_type'] and '生产地址'!=items[0]['address_type']
    with pytest.raises(ValueError):
        rows_for('zj_xls','2026-07-03',[['序号','监管电话','监管单位'],['1','0759-2234567','甲']])


def test_receipt_gate_and_unknown_are_per_channel():
    from dev_china import pending
    assert pending({'yf_active':'reserved','zj_notice':'ok'},'yf_active')=='unsafe_resume'
    assert pending({'yf_active':'UNKNOWN'},'yf_active')=='unsafe_resume'
    assert not pending({'yf_active':'UNKNOWN'},'zj_xls')


def test_previous_edition_cannot_create_rows_alone():
    from verdantrock_leads.lead_collection.china import rows_for,resolve
    old=rows_for('zj_history','2025-10-24',[HEADER,_row(1,'过去单独登记有限公司','13800138000')])
    rows,stats=resolve(old)
    assert not rows and stats['history_only']==stats['review']==1


def test_missing_suffix_corrected_only_on_corroboration():
    from verdantrock_leads.lead_collection.china import rows_for,resolve
    old=rows_for('zj_history','2025-10-24',[HEADER,
        _row(1,'广东建材(霞山)有限公司','13800138000'),
        _row(2,'广东建材(城南)有限公司','13800138000')])
    data=rows_for('zj_xls','2026-07-03',[HEADER,
        _row(1,'广东建材（霞山）','0759-2223456'),
        _row(2,'广东建材（城南）','13800138000','广东省湛江市霞山区完全不同工业园')])
    leads,stats=resolve(old+data)
    assert stats['names_completed']==1 and len(leads)==1
    assert leads[0]['name']=='广东建材(霞山)有限公司'
    assert leads[0]['phone']=='+867592223456'


def test_ambiguous_shared_phone_is_not_a_cross_version_fill():
    from verdantrock_leads.lead_collection.china import rows_for,resolve
    old=rows_for('zj_history','2025-10-24',[HEADER,_row(1,'广东甲建材有限公司','13800138000')])
    latest=rows_for('zj_xls','2026-07-03',[HEADER,
        _row(1,'广东甲建材有限公司','','另一区的地址'),
        _row(2,'广东集团建材有限公司','13800138000')])
    rows,stats=resolve(latest+old)
    assert len(rows)==1 and not stats['supplemented']


def test_http_only_accepts_local_manual_request_with_uuid():
    from types import SimpleNamespace
    from uuid import uuid4
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from dev_china import install
    from verdantrock_leads.api.auth import ApiError

    app=FastAPI()
    calls=[]
    source=SimpleNamespace(active=lambda:False,authorize=lambda:None)
    task=SimpleNamespace(start=lambda key:calls.append(key) or {'operation_id':key})
    install(app,source,task,lambda request:None,lambda result:result)
    with TestClient(app) as client:
        assert client.get('/v1/china').json()['items']==[]
        with pytest.raises(ApiError):
            client.post('/v1/china',json={})
        key=str(uuid4())
        headers={'idempotency-key':key}
        with pytest.raises(ApiError):
            client.post('/v1/china',headers=headers,json={'url':'https://example.net/'})
        assert not calls
        assert client.post('/v1/china',headers=headers,json={}).json()['operation_id']==key


def test_contact_name_and_notice_footer_do_not_survive_projection():
    from verdantrock_leads.lead_collection.china import rows_for
    cell=_row(1,'示例甲建材有限公司','示例联系人：13800138000')
    assert not rows_for('zj_xls','2026-07-03',[HEADER,cell])[0]['phone']
    cell[4]='测试甲：0759-2234567'
    row,=rows_for('zj_xls','2026-07-03',[HEADER,cell])
    assert '测试甲' not in str(row)
    assert row['phone']=='+867592234567'


def test_scoped_replay_does_not_transfer_other_site_or_shared_phone():
    from verdantrock_leads.lead_collection.china import extract,resolve
    table=[['序号','企业名称','地址','联系电话','统一社会信用代码'],
           ['1','甲建材集团有限公司','示例市东区测试路101号','07668123456','91445300MA0000000F'],
           ['2','甲建材集团有限公司第二站','示例市西区施工大道1号','07668123457','91445300MA0000000F'],
           ['3','甲建材集团子公司','示例市东区测试路101号','07668123456','91440800MA0000000B']]
    leads,stats=resolve(extract('yf_active',_html(YF,table)))
    assert len(leads)==2 and stats['duplicates']==1
    assert len(leads[0]['sites'])==2 and len(leads[0]['phones'])==2
    assert leads[0]['enterprise_id']!=leads[1]['enterprise_id']


def test_edition_and_columns_are_required_even_when_the_phone_looks_valid():
    from verdantrock_leads.lead_collection.china import extract
    with pytest.raises(ValueError):
        extract('zj_xls',b'<html>fake.xls</html>')
    with pytest.raises(ValueError):
        extract('zj_history',_html(ZJ,[HEADER,_row(1,'甲有限公司','13800138000')]))
    with pytest.raises(ValueError):
        extract('yf_active',_html(YF,[['序号','企业名称','地址','监管电话'],['1','甲有限公司','工业大道1号','13800138000']]))


def test_additional_addresses_bound_to_parent_expiry_and_existing_quota():
    from datetime import datetime,timedelta,timezone
    from dev_china import PublicationCopies
    import dev_china_review as review
    from verdantrock_leads.worker.contracts import WorkerError
    now=datetime(2026,12,1,tzinfo=timezone.utc)
    base=review.policy({'owner':'demo'},'p1',now)
    proof=review.extra_rules(base).policy(base['binding'],'extra1',now+timedelta(days=20))
    assert proof['valid_until']==base['valid_until'] and proof['parent_revision']=='p1'
    assert proof['fields']==base['fields'] and proof['daily']==base['daily']
    assert proof['additional_requests']==2 and proof['once_per_endpoint']
    assert set(proof['products']).isdisjoint(base['products'])
    agency=object.__new__(PublicationCopies)
    with pytest.raises(WorkerError):
        agency.endpoint('yf_active')
    with pytest.raises(WorkerError):
        review.extra_rules(base).policy({'owner':'different'},'unbound',now)
