"""Guangdong supplemental public evidence. Synthetic inputs only."""
from datetime import datetime,timezone,timedelta
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
from zipfile import ZipFile
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from verdantrock_leads.lead_collection import gd_six as gd,gd_history as h
from verdantrock_leads.worker.contracts import WorkerError


def directory(name,city='guangzhou',tel='020-85001234',addr='广州市花都区示例路88号'):
    return gd.directory_rows(gd.public_list(city,1),[f'{name} 电话：{tel} 地址：{addr}'],indexed=True)[0]


def proof(name,city='guangzhou',state=''):
    return h.approved_proof('gz_green',city,name,1,indexed=True,state=state)


def test_publication_and_city_do_not_default_to_registration_or_current_production():
    row=directory('广州测试新材料有限公司')
    assert not gd.resolve([row])[0] and not gd.resolve([proof(row['name'])])[0]
    assert not gd.resolve([row,proof(row['name'],'shenzhen')])[0]
    assert not gd.resolve([row,proof(row['name'],state='停产')])[0]
    approved=gd.resolve([row,proof(row['name'])])[0][0]
    assert '2018-05-01' in approved['evidence_type'] and '不代表当前在产' in approved['evidence_type']
    assert approved['field_sources']['phone']==row['source']
    assert approved['address']==row['address'] and len(approved['sources'])==2


def test_six_city_history_preserves_both_dates_and_rejects_unrelated_registrations():
    doc=[12,'佛山','佛山测试建材有限公司','三星级','2021年1月1日','2024年1月1日','过期']
    saved=h.indexed_pdf('gd_green',[doc])[0]
    assert saved['stamp']=='2021-01-01' and saved['certificate_end']=='2024-01-01'
    for bad in ([doc,doc],[doc[:1]+['东莞']+doc[2:]],[doc[:5]+['2020年1月1日','']]):
        with pytest.raises(ValueError):h.indexed_pdf('gd_green',bad)
    with pytest.raises(ValueError):h.extract_pages(dict(observed='2026-12-23',
        pages=[dict(url='https://unknown.invalid',release='gd_green',crawl='last month',rows=[doc])]))


def test_production_is_based_on_actual_scope_and_the_company_cannot_be_a_platform():
    for term in ('生产混凝土','预拌混凝土加工','生产混凝土预制件','水泥制品制造','生产经营混凝土预制品','混凝土砌块的制造及销售'):
        assert h.declared_products(term)
    for term in ('水泥贸易','加工石材；销售预拌混凝土','生产混凝土搅拌机','生产沥青混凝土','混凝土砌块销售',
                 '租赁混凝土输送泵','商品混凝土(仅限于以水泥为原料生产的水泥混凝土)'):
        assert not h.declared_products(term)
    assert h.declared_products('水泥混凝土装饰制品制造')==['precast']
    assert not gd.resolve([directory('广州示例混凝土输送泵有限公司')])[0]
    item=directory('广州示例建设集团有限公司')
    assert not gd.resolve([item])[0]
    item.update(declared=['precast'],segment='precast')
    assert gd.resolve([item])[0][0]['segments']==['precast']
    shared=[directory('广州甲混凝土有限公司'),directory('广州乙混凝土有限公司')]
    assert not gd.resolve(shared)[0]


def test_names_shared_numbers_and_new_conflicts_do_not_erase_previous_evidence():
    x=directory('广州示例预制构件有限公司')
    existing=gd.resolve([x])[0]
    other=directory('广州乙混凝土有限公司')
    kept,report,_=h.reconcile([x,other],existing)
    assert kept==existing and report['held']==1 and report['review']==1
    assert report['cities']['广州市']['complete']==1
    assert h.protect_previous(existing[0],dict(existing[0],phone='',phones=[],address='其他城市的无关地址')) is None
    assert h.protect_previous(existing[0],dict(existing[0],channels=['unrelated']))==existing[0]
    more=dict(x,address='广州市番禺区示例大道33号',source=gd.public_list('guangzhou',2))
    updated=h.reconcile([x,more],existing)[0][0]
    assert updated['address']==existing[0]['address'] and more['address'] in updated['sites']
    assert updated['enterprise_id']==existing[0]['enterprise_id']


def test_permitted_urls_only_and_posted_phone_attribution():
    for uri in ['https://www.hunningtu.com/shenzhen/baoan.html',
                'https://www.hunningtu.com/shenzhen/longgang.html?m958pageno=3']:
        assert gd.directory_city(uri)=='shenzhen'
        with pytest.raises(ValueError):gd.directory_city(uri+'&token=bad')
    assert h.detail_url('https://m.hunningtu.com/h-pd-22.html')
    for url in ('https://m.hunningtu.com.evil.invalid/h-pd-22.html','http://m.hunningtu.com/h-pd-22.html',
                'https://m.hunningtu.com/h-pd-22.html?account=test'):
        assert not h.detail_url(url)
    item=dict(name='中山市样例砼业有限公司',city='zhongshan',url='https://m.hunningtu.com/h-pd-22.html',
              address='中山市小榄镇示例路33号',site='',tel='0760-88889999(网站电话)',other='',code='invalid',
              business='生产、销售预拌混凝土')
    row=h.detail(item)
    assert not row['phones'] and not row['uscc'] and not gd.resolve([row])[0]
    row=h.detail(dict(item,address='中山市小榄镇示例路33号生产地址：中山市南区示例路11号'))
    assert row['address']=='中山市小榄镇示例路33号'
    assert row['other_sites']==[('中山市南区示例路11号','生产地址（行业目录）')]


def test_registered_market_is_not_the_production_address():
    values=[[1,[[0,'1'],[1,'中山样例建材有限公司'],[2,'中山市小榄镇示例路10号']]],
            [2,[[0,'2'],[1,'湛江样例建材有限公司'],[2,'湛江市工业区路22号']]]]
    rows=h.office_proofs('zh_mortar_list',values,{})
    assert len(rows)==1 and rows[0]['city']=='zhongshan' and rows[0]['segment']=='mortar'
    assert '生产' not in rows[0]['address_type']


def test_office_projection_does_not_keep_personal_columns_or_recompute_formulas():
    raw=BytesIO()
    with ZipFile(raw,'w') as z:
        z.writestr('xl/worksheets/sheet1.xml','''<worksheet><sheetData>
          <row><c r="A1"><v>序号</v></c><c r="B1"><v>企业名称</v></c><c r="C1"><v>企业地址</v></c></row>
          <row><c r="A2"><v>1</v></c><c r="B2"><v>珠海测试砂浆有限公司</v></c>
          <c r="C2"><v>珠海市金湾区测试路2号</v></c><c r="D2"><v>个人 13700000003</v></c></row>
          <row><c r="A3"><v>2</v></c><c r="B3"><f>ignored()</f><v>假企业有限公司</v></c></row>
        </sheetData></worksheet>''')
    cols=h.project_office('zh_mortar_list',raw.getvalue())
    assert len(cols)==1 and '13700000003' not in str(cols)
    with pytest.raises(ValueError):h.project_office('zh_mortar_list',b'not office')


def test_supplement_is_separate_and_does_not_raise_shared_daily_quota():
    import dev_gd_review as base, dev_gd_history_review as extra
    now=datetime.now(timezone.utc)
    assert base.KIND!=extra.KIND
    a=base.policy({},'base',now)
    b=extra.policy({},'supplement',now)
    for k in ('provider','cities','daily','interval','cost','retention_days','crm','export','marketing','automatic'):
        assert a[k]==b[k]
    assert not set(a['products'].values())&set(b['products'].values())
    assert not any(b[k] for k in ('crm','export','automatic','marketing'))


def test_old_line_survives_supplement_expiry_but_unapproved_additions_do_not():
    from dev_guangdong import Guangdong
    g=object.__new__(Guangdong)
    old=dict(grant='original',until='2027-01-01T00:00:00+00:00')
    active=dict(old,supplement='extra')
    g.stored=lambda _:{'a':dict(active,original=old),'b':active,'c':old}
    g.extension=lambda:None
    assert g.scoped_rows(None)=={'a':old,'c':old}


def test_attempts_use_correct_page_source_labels():
    from dev_collection_home import activity_key
    for operation,key in [('zh_mix_check','cn_zh'),('gd_green','cn_association'),('gz_green','cn_gz'),
                          ('sz_table_202502','cn_sz'),('zs_mix_list','cn_zs'),('fs_meitong','cn_sites')]:
        assert activity_key(gd.PROVIDER,operation)==key
