"""Global target coverage and independent certification lifecycle."""
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))


def test_supplement_limited_to_my_manual():
    from dev_my_coverage_review import policy
    now = datetime.now(timezone.utc)
    scope = policy({'owner':'a'}, 'b', now)
    assert scope['country'] == 'MY'
    assert scope['daily'] == 180 and scope['interval'] == 3 and scope['retention_days'] == 30
    assert scope['valid_until'] == (now+timedelta(days=90)).isoformat()
    assert not any(scope[k] for k in ('cost','automatic','export','crm','marketing'))
    assert 'cream' in scope['provider']

def test_cream_exact_entities_only_and_in_scope_origins():
    from dev_cream import endpoint, parse_clients
    from verdantrock_leads.worker.contracts import WorkerError
    assert endpoint('cream') == 'https://www.cream.my/cream-certification-services'
    for name in ('other','http://evil.invalid','book'):
        with pytest.raises(WorkerError):
            endpoint(name)
    html = '<table><tr><th>No</th><th>Name of Certificate Holder</th><th>Certification No.</th><th>Product Name</th><th>Product Standard</th><th>Country of Origin</th><th>Status</th></tr>'
    for n, product, country in [(1,'Ready-Mixed Concrete','Malaysia'),(2,'Aluminium Frames','Malaysia'),(3,'Cement','China')]:
        html += f'<tr><td>{n}</td><td>West Sdn Bhd</td><td>CCS PC 123{n}</td><td>{product}</td><td>MS</td><td>{country}</td><td>Expired</td></tr>'
    entries = parse_clients((html+'</table>').encode())
    assert len(entries)==1 and entries[0]['product']=='Ready-Mixed Concrete'

def test_target_sectors_historical_and_independent_of_equipment():
    from verdantrock_leads.lead_collection.target_markets import segments, product_type, certificate_status
    assert segments('CR10B · Precast Concrete Production (BCA registration)') == ['precast']
    assert set(segments('ready-mix concrete and PHC piles')) == {'mix','spun'}
    for name, expected in [('Drymix mortar','mortar'), ('soil stabilisation','project'),
                           ('concrete batching plant','mix'), ('fibre cement flat sheets','mortar'),
                           ('Autoclaved Aerated Concrete','mortar'),('precast concrete pipes','precast'),
                           ('GGBS Cement Grinding Plant','cement'), ('Precast Pretensioned Spun Concrete Piles','spun')]:
        assert expected in segments(name),name
    for name in ('Fly ash','GGBS','Steel slag grinding','Distributor of cement','Concrete pump equipment',
                 'Welded steel fabric for reinforcement of concrete products','construction contractor'):
        assert not product_type(name)
    assert certificate_status('2019-01-01',date(2026,12,16))=='expired'
    assert certificate_status('',date(2026,12,16))=='unknown'


def test_expired_undated_and_multisector_cidb_have_no_admission_penalty():
    from test_cidb import fixture_record
    from verdantrock_leads.lead_collection.cidb import parse_pages
    first=fixture_record(1,'West SDN BHD','1251226PK1001','Ready Mix Concrete','01/01/2021')
    second=fixture_record(2,'West SDN BHD','1251226PK1002','Precast Pretensioned Spun Concrete Piles','unknown')
    rows,stats=parse_pages([(376,first+second)],date(2026,12,16))
    assert len(rows)==1 and stats['expired']==1 and stats['unknown_dates']==1
    assert set(rows[0]['segments'])=={'mix','spun'}
    assert rows[0]['cidb']['active']==0 and rows[0]['cidb']['count']==2


def test_historical_myhijau_and_bca():
    from test_myhijau import detail
    from verdantrock_leads.lead_collection.myhijau import parse_detail
    from verdantrock_leads.lead_collection.sg_bca_scale import eligible
    from types import SimpleNamespace
    today=date(2026,12,16)
    for value in ('01-01-2024','-'):
        row=parse_detail(detail(expiry=value),'product/208/456/123',today)
        assert row['phone'] and row['certificate_status'] in ('expired','unknown')
    for value in (None,date(2021,1,1)):
        assert eligible(SimpleNamespace(workhead='CR10A',expiry=value),today)

def test_historical_directory_uses_its_own_layout_and_original_provenance():
    from test_cidb import fixture_record
    from verdantrock_leads.lead_collection.cidb import parse_pages, PREVIOUS_BOOK
    data=fixture_record(1,'West Sdn Bhd','1230209KN1234','Ready Mix Concrete','01/02/2024')
    lines=[(46 if x==36 else x,v) for x,v in data]
    rows,stats=parse_pages([(228,lines)],date(2026,12,16),edition=2024)
    assert len(rows)==1 and rows[0]['source']==PREVIOUS_BOOK+'#page=229'
    assert stats['expired']==1


def test_industry_filter_is_applied_before_pagination():
    from verdantrock_leads.lead_collection.daily_directory import SearchIndex
    index=SearchIndex()
    def sample(i):
        return dict(id=str(i),enterprise_id=str(i),name='test',state='prospect',follow_up_stage='new',
            follow_up_priority='normal',profile_fields=[dict(field='company_type',value='CR10B · Precast Concrete Production' if i%2 else 'SY01B · Ready-Mixed Concrete'),
                 dict(field='business_contact',value='test'),dict(field='address',value='test street')])
    index.append([sample(i) for i in range(120)],True)
    ids,count=index.select(industry='segment:precast',offset=50,limit=50)
    assert count==60 and ids==[str(i) for i in range(101,120,2)]
    index.db.close()

def test_plant_and_superscript_do_not_create_new_companies():
    from test_cidb import fixture_record
    from verdantrock_leads.lead_collection.cidb import parse_pages, combine_editions
    current=fixture_record(1,'West SDN BHD','1251226PK1001','Ready Mix Concrete')
    history=fixture_record(2,'West SDN BHD ( GEMENCHEH PLANT )','1221226PK1002','Portland Cement','20/12/2023')
    history+=fixture_record(3,'West SDN BHD st','1221226PK1003','Ready Mix Concrete','20/12/2023')
    today=date(2026,12,16)
    a,sa=parse_pages([(376,current)],today)
    b,sb=parse_pages([(229,history)],today,edition=2024)
    merged,stats=combine_editions(a,sa,b,sb,today)
    assert len(merged)==1 and merged[0]['cidb']['count']==3
    assert stats['entries']==3 and stats['targets']==1
    assert set(merged[0]['segments'])=={'mix','cement'}


def test_website_never_borrows_another_company_contact():
    from dev_cream import website_rows
    page = b'<div>HEAD Office</div><div>Suntiga Concrete Sdn Bhd</div><div>199412345678</div><p>Street Address</p><p>Kuala Lumpur</p><p>03-55113257</p><p>office@fixture.invalid</p>'
    assert not website_rows('suntiga',page.replace(b'Suntiga',b'Other'))
    item=website_rows('suntiga',page)[0]
    assert item['address']=='Street Address Kuala Lumpur' and item['phone']=='+60355113257'
    assert item['segments']==['mix']

def test_sg_business_identity_without_registration_number_stays_traceable():
    from test_sg_bca_bulk import row, page
    from verdantrock_leads.lead_collection import sg_bca_leads as leads
    from dev_sg_bca_oneclick import classify
    from verdantrock_leads.lead_collection.formal_leads import FormalLeadService
    now=datetime.now(timezone.utc)
    observation=leads.parse(page(row(uen_no='',company_name='NAME ONLY PRECAST PTE LTD',expiry_date='')),0).records[0]
    item=leads.admission(observation,'scope',now,now+timedelta(days=1))
    assert item and item.uen=='' and item.identity_confirmed
    assert classify([observation],set(),{},set()).new=={item.enterprise_id}
    assert FormalLeadService._current_evidence(type('Probe',(),{'synthetic':False})(),item.enterprise_id,lambda:item)==item
    assert not classify([observation],set(),{}, {'name only precast pte ltd'}).new


def test_six_markets_search_excludes_two_disallowed_channels():
    from verdantrock_leads.search_planning.catalog import load_catalog
    from verdantrock_leads.lead_collection.target_markets import NON_TARGETS
    catalog=load_catalog(Path(__file__).resolve().parents[1]/'config')
    assert not any(catalog.industry(i).enabled for i in NON_TARGETS)
    assert any(k.text=='jet grouting' for k in catalog.words('cementitious_ground_treatment','MY'))
    assert any(k.text=='fibre cement board' for k in catalog.words('building_materials_manufacturer','SG'))

def test_reanalyse_retained_without_fetching_any_missing_or_uncertain_detail():
    from verdantrock_leads.lead_collection.myhijau_scan import scan
    from verdantrock_leads.lead_collection.contracts import fingerprint
    from types import SimpleNamespace
    seen={'company/208:1':dict(total=2,pages=1,data=[dict(id='1',version='a'),dict(id='2',version='b')]),
          'product/208/1:1':dict(total=1,pages=1,data=[dict(id='1',name='Concrete',version='p')]),
          'product/208/2:1':dict(total=1,pages=1,data=[dict(id='2',name='Concrete',version='p')]),
          'product/208/2/2':dict(version=fingerprint(['b','p']),row=dict(enterprise_id='id',product='Concrete',expiry='2020-01-01'))}
    cache=SimpleNamespace(load=lambda key,listing:seen.get(key),refresh=False)
    result,stats=scan(pytest.fail,date(2026,12,16),('208',),[],cache,lambda:0,pytest.fail,retained_only=True)
    assert result[0]['certificate_status']=='expired'
    assert stats['partial'] and stats['remaining']==1 and stats['visited']==1

def test_scoring_terms_do_not_qualify_excluded_only_business():
    from verdantrock_leads.lead_collection.fusion_scoring import load_rules, supports_application
    rules=load_rules(Path(__file__).resolve().parents[1]/'config')
    assert not {'slag_and_admixtures','building_materials_supplier','construction_materials_supplier'} & rules.map_category_priority.keys()
    assert supports_application('We specialise in jet grouting',rules)
    assert supports_application('Dry mix mortar',rules)
    assert not supports_application('矿物掺合料',rules)
