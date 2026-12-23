"""Synthetic Guangdong scope and identity checks. Never contact external sites."""
from datetime import datetime, timezone
from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))


def test_six_city_grant_binds_only_named_public_sources():
    import dev_gd_review as review
    import dev_china_review as legacy
    from verdantrock_leads.lead_collection.router import CountrySourceRouter
    from verdantrock_leads.lead_collection.errors import LeadError
    scope = review.policy({'owner':'fixture'},'new',datetime.now(timezone.utc))
    assert scope['provider']!='cn_gd_readymix' and scope['country']=='CN'
    assert not any(scope[k] for k in ('crm','automatic','marketing','export','cost'))
    assert (scope['daily'],scope['interval'],scope['retention_days'])==(180,3,30)
    assert not set(scope['products'].values()) & set({**legacy.ROUTES,**legacy.EXTRA}.values())
    plan=CountrySourceRouter.plan_china
    channels=plan(Path('config'),country_code='CN',provider=scope['provider'])
    assert set(channels)==set(scope['products']) and len(channels)==11
    with pytest.raises(LeadError):
        plan(Path('config'),country_code='SG',provider=scope['provider'])


def test_scope_rejects_legacy_other_cities_and_member_queries():
    from verdantrock_leads.lead_collection.gd_six import public_list, SEEDS
    assert public_list('shenzhen',3)==SEEDS['shenzhen_3']
    assert public_list('guangzhou',6)==SEEDS['guangzhou_6']
    for city,n in [('jiangmen',1),('zhuhai/../login',1),('shenzhen',0),('shenzhen',True),('zhuhai',2.5)]:
        with pytest.raises(ValueError):
            public_list(city,n)


def listing(city,*lines):
    from verdantrock_leads.lead_collection.gd_six import directory_rows
    return directory_rows('https://www.hunningtu.com/'+city+'.html', list(lines), indexed=True)


def test_exclude_person_regulator_platform_and_repeat_assistant_but_keep_dispatch():
    from verdantrock_leads.lead_collection.gd_six import resolve
    entries=listing('zhuhai',*[
        f'珠海{label}混凝土有限公司 电话：{tel} 地址：珠海市香洲区示范路{i}号'
        for i,(label,tel) in enumerate([
            ('甲','0756-8888888(生产调度)'),('乙','13800138000（平台对接助理）'),
            ('丙','13800138001（监督投诉）'),('丁','13800138002（私人）'),
            ('戊','13800138003（网站电话）'),('己','13800138004'),('庚','13800138004'),
            ('辛','13800138005（联系人）'), ('壬','13800138006（深圳混凝土）')])])
    rows,report=resolve(entries)
    assert [x['name'] for x in rows]==['珠海甲混凝土有限公司']
    assert '生产调度' in rows[0]['evidence_type']
    assert rows[0]['address_type']!='生产地址'
    assert report['cities']['珠海市']['review']==8


def test_city_identity_business_role_and_branch_rules():
    from verdantrock_leads.lead_collection.gd_six import resolve, proof
    evidence=proof('zs_check','zhongshan','广东甲新材料有限公司','mix','2024-11-29',1)
    records=listing('zhongshan',
        '广东甲新材料有限公司 电话：0760-88888888 地址：中山市南区测试路8号(住所申报)',
        '中山市乙泵车租赁有限公司 电话：13800138002 地址：中山市南区示范路2号',
        '中山市丙管桩有限公司 电话：13800138003 地址：中山市南区示范路3号',
        '中山市丙管桩有限公司东区分公司 电话：13800138004 地址：中山市东区示范路4号',
        '中山市丁施工有限公司 电话：13800138005 地址：中山市南区示范路5号',
        '中山市戊混凝土有限公司 电话：13800138006 地址：广州市越秀区示范路6号')
    rows,report=resolve([evidence,*records,*records])
    assert len(rows)==3 and len({r['enterprise_id'] for r in rows})==3
    match=next(r for r in rows if '甲' in r['name'])
    assert len(match['sources'])==2 and '2024' in match['evidence_type'] and '在产' not in match['evidence_type']
    assert match['address_type']=='注册地址'
    assert report['cities']['中山市']['matched']==1
    assert not resolve([evidence,*listing('foshan',
        '广东甲新材料有限公司 电话：13800138007 地址：佛山市南海区工业路12号')])[0]


def test_keep_site_address_contact_pairs_and_reject_illegitimate_links():
    from verdantrock_leads.lead_collection.gd_six import resolve, directory_rows, SEEDS
    entries=listing('shenzhen',
        '深圳市甲混凝土有限公司 电话：0755-88888888 地址：深圳市龙岗区测试路28号',
        '深圳市甲混凝土有限公司 电话：0755-88888888 地址：深圳市龙岗区测试路31号')
    rows,_=resolve(entries)
    assert len(rows)==1 and len(rows[0]['sites'])==2
    for url in [SEEDS['shenzhen_3']+'&token=abc',SEEDS['shenzhen_3'].replace('.com','.com.evil'),
                'https://www.hunningtu.com/jiangmen.html','https://www.hunningtu.com/login.html']:
        with pytest.raises(ValueError):
            directory_rows(url,['深圳市甲混凝土有限公司 电话：0755-88888888 地址：深圳市测试路1号'],indexed=True)


def test_real_table_shape_no_inspection_findings_as_contacts():
    from verdantrock_leads.lead_collection.gd_six import parse_public, resolve
    heading='中山市2024年预拌混凝土生产企业质量检查情况表'
    data=(f'<p>发布日期：2024-11-29</p><table><tr><td>{heading}</td></tr>'
          '<tr><td>序号</td><td>受检单位名称</td><td>检查发现存在的安全隐患</td><td>备注</td></tr>'
          '<tr><td>1</td><td>中山市甲混凝土有限公司</td><td>监管电话 13800138000</td><td></td></tr></table>')
    findings=parse_public('zs_check',data.encode())
    assert len(findings)==1 and '13800138000' not in str(findings)
    assert resolve(findings)[0]==[]
    with pytest.raises(ValueError):
        parse_public('zs_check',data.replace('受检单位名称','责任人').encode())


def test_index_copies_are_dated_and_independent_from_worker_pages():
    from verdantrock_leads.lead_collection.gd_six import archived_rows, SEEDS
    data={'observed':'2026-12-21','pages':[{
        'url':SEEDS['shenzhen_3'],'crawl':'last month',
        'lines':['深圳市示例混凝土有限公司 电话：0755-88888888(生产调度) 地址：深圳市南山区工业路12号']}]}
    stamp,rows=archived_rows(data)
    assert stamp.date().isoformat()=='2026-12-21'
    assert rows[0]['channel']!='shenzhen_3' and rows[0]['indexed']
    assert rows[0]['observed']=='2026-12-21' and rows[0]['crawl']=='last month'
    for extra in [dict(observed=''),dict(pages=[dict(data['pages'][0],crawl='')]),
                  dict(pages=data['pages']*2),dict(pages=[dict(data['pages'][0],url=SEEDS['sz_directory'])])]:
        with pytest.raises(ValueError):
            archived_rows(data|extra)


def test_encrypted_cache_and_blocked_pages_prevent_network_reentry():
    from dev_guangdong import fetch_allowed
    assert not fetch_allowed('shenzhen_3',{'foshan_1':'http_error'},False)
    assert not fetch_allowed('sz_notice',{'sz_notice':'reserved'},False)
    assert not fetch_allowed('zs_check',{'zs_check':'ok'},True)
    assert not fetch_allowed('zs_check',{'zs_check':'UNKNOWN'},False)
    assert fetch_allowed('zs_check',{'shenzhen_3':'http_error'},False)


def test_first_party_company_proof_keeps_only_explicit_contacts(monkeypatch):
    from verdantrock_leads.lead_collection import gd_six as gd
    monkeypatch.setitem(gd.OFFICIAL,'demo',('https://gd.example.test/', 'shenzhen','深圳市示例建材有限公司','mortar'))
    html=('深圳市示例建材有限公司 是一家干混砂浆生产、研发企业。'
          '<div>公司电话：0755-88888888</div><div>手机号：13800138000</div>'
          '<div>公司邮箱：sales@fixture.com</div><span>地址：广东省深圳市宝安区示例路25号</span>')
    item=gd.parse_public('demo',html.encode())[0]
    assert '13800138000' not in str(item)
    leads,_=gd.resolve([item])
    assert len(leads)==1 and leads[0]['segments']==['mortar']
    assert leads[0]['email']=='sales@fixture.com'
    assert leads[0]['field_sources']['email']=='https://gd.example.test/'
    for unsafe in [html.replace('示例建材','其他建材'),html.replace('干混砂浆生产','设备租赁')]:
        with pytest.raises(ValueError):
            gd.parse_public('demo',unsafe.encode())


def test_six_city_read_is_grant_bound_and_preserves_legacy_coverage():
    from dev_guangdong import Guangdong, Mainland
    from dev_china import with_regions
    from verdantrock_leads.lead_collection import gd_six as gd
    from types import SimpleNamespace
    older={'enterprise_id':'1','channels':['zj_xls']}
    new={'enterprise_id':'2','channels':['zs_check'],'country_code':'CN','city':'中山市','cities':['中山市']}
    assert with_regions(older)['cities']==['湛江市']
    mainland=object.__new__(Mainland)
    mainland.legacy=SimpleNamespace(active=lambda:True,read=lambda:[older])
    mainland.six=SimpleNamespace(active=lambda:True,read=lambda:[new])
    assert {r['enterprise_id'] for r in mainland.read()}=={'1','2'}
    mainland.six.active=lambda:False
    assert mainland.read()==[older]
    assert not mainland.can_collect()
    provider=object.__new__(Guangdong)
    assert provider.source_ok(gd.SEEDS['zhuhai_1'],set(gd.SEEDS.values()))
    assert not provider.source_ok('https://www.yunfu.gov.cn/',set(gd.SEEDS.values()))


def test_same_observation_correction_replaces_one_page_without_merging_fields():
    from dev_guangdong import indexed_pages
    from verdantrock_leads.lead_collection.gd_six import archived_rows, SEEDS
    original='珠海市甲混凝土有限公司 电话：0756-8888888(地图电话) 地址：珠海市香洲区示范路1号'
    def excerpt(line):
        return archived_rows({'observed':'2026-12-21','pages':[dict(url=SEEDS['zhuhai_1'],crawl='last week',lines=[line])]})
    bad=excerpt(original.replace('0756-8888888',''))
    good=excerpt(original)
    assert list(indexed_pages([bad,good]).values())==[good]
    assert not excerpt(original.replace('珠海市甲','珠海（甲）'))[1][0]['name'].startswith('珠海(联系人)')
    with pytest.raises(ValueError):
        excerpt(original.replace('珠海市甲','珠海（联系人）甲'))


def test_only_construction_asphalt_and_equipment_are_not_production():
    from verdantrock_leads.lead_collection.gd_six import resolve, proof
    items=listing('zhongshan',*[f'中山市甲{tag}有限公司 电话：0760-8888888{i} 地址：中山市横栏镇示范路9号'
        for i,tag in enumerate(['混凝土工程','沥青混凝土','混凝土切割','混凝土供应链','水泥配送','混凝土防护工程','混凝土搅拌设备'])])
    assert not resolve(items)[0]
    assert len(resolve([*items, proof('zs_check','zhongshan',items[0]['name'],'mix','2024-11-29',1)])[0])==1


def test_official_index_supplements_verified_local_contact_on_same_phone(monkeypatch):
    from verdantrock_leads.lead_collection import gd_six as gd
    name='中山市示例管桩有限公司'
    monkeypatch.setitem(gd.OFFICIAL,'sanhe_profile',('https://www.sanhepile.com/','zhongshan',name,'spun'))
    page=dict(url='https://www.sanhepile.com/',crawl='last month',
              lines=[name,'混凝土管桩生产','电话：','0760-88888888','地址：','广东省中山市小榄镇示范路1号'],
              contact=dict(url='https://www.sanhepile.com/contact.html',crawl='last week',
                           lines=[name,'服务热线','0760-88888888','联系邮箱','sales@sanhepile.com','地址：','广东省中山市小榄镇示范路1号']))
    def parse(contact):
        return gd.archived_rows(dict(observed='2026-12-21',pages=[dict(page,contact=contact)]))[1]
    records=listing('zhongshan',name+' 电话：0760-88888888 地址：中山市小榄镇示范路1号')
    result,stats=gd.resolve([*records,*parse(page['contact'])])
    assert len(result)==1 and stats['cities']['中山市']['matched']==1
    assert result[0]['email']=='sales@sanhepile.com'
    assert result[0]['field_sources']['email']==page['contact']['url']
    assert len(result[0]['sources'])==3
    with pytest.raises(ValueError):
        parse(dict(page['contact'],url='https://www.sanhepile.com.other.test/'))
    with pytest.raises(ValueError):
        parse(dict(page['contact'],lines=['别家有限公司','联系邮箱','sales@sanhepile.com']))


def test_mobile_district_only_with_exact_city_and_address():
    from verdantrock_leads.lead_collection.gd_six import directory_rows,resolve
    line='阳江市示例混凝土有限公司 电话：0662-3888888 地址：阳江市江城区示例路1号'
    url='https://m.hunningtu.com/yangjiang-jiangcheng.html'
    records=directory_rows(url,[line],indexed=True)
    assert resolve(records)[0][0]['city']=='阳江市'
    assert not resolve(directory_rows(url,[line.replace('阳江市江城区','湛江市赤坎区')],indexed=True))[0]
    for other in [url.replace('jiangcheng','jiangmen'),url+'?token=abc',url.replace('m.','account.')]:
        with pytest.raises(ValueError):
            directory_rows(other,[line],indexed=True)


def test_pending_district_material_does_not_break_older_city_reader():
    from dev_guangdong import Guangdong
    from verdantrock_leads.lead_collection.gd_six import SEEDS
    assert Guangdong.receipt_kind([{'url':SEEDS['guangzhou_6']}])=='cn_gd_six_local'
    assert Guangdong.receipt_kind([{'url':'https://m.hunningtu.com/yangjiang-jiangcheng.html'}])=='cn_gd_six_linked_local'
    assert Guangdong.receipt_kind([{'url':'https://www.sanhepile.com/'}])=='cn_gd_six_linked_local'
