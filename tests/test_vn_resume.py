"""Offline replay and cross-category search regressions. No live provider or business DB."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))


def test_prioritize_actual_holes_and_follow_page_links_only():
    from dev_vietnam import pending_pages
    pages={'asem':['asem_216_1','asem_71_1','asem_105_1'],
           'asem_216_1':['asem_216_2','asem_216_3','asem_216_3','asem_12_2'],
           'asem_216_3':['asem_216_2','asem_216_1','asem_216_4'],
           'asem_105_1':['asem_105_1']}
    pending=pending_pages(pages.get,lambda k,body:body)
    assert set(pending)=={'asem_216_2','asem_216_4','asem_71_1'}
    assert len(pending)==3
    pages.update({k:[k] for k in pending})
    assert not pending_pages(pages.get,lambda k,body:body)


@pytest.mark.parametrize('country,description,expected',[
    ('SG','Manufacture of precast concrete pipes','precast_concrete'),
    ('MY','Pengeluaran konkrit pratuang','precast_concrete'),
])
def test_other_industries_survive_discovery_scope(country,description,expected):
    from verdantrock_leads.config import load_config
    from verdantrock_leads.models import PlaceRecord
    from verdantrock_leads.classifier import classify
    from verdantrock_leads.search_planning.catalog import load_catalog
    from verdantrock_leads.search_planning.executor import classifier_config
    base=load_config('config')
    catalog=load_catalog(Path('config'))
    area=next(a for a in catalog.areas if a.country_code==country)
    task=dict(geographic_scope=dict(country_id=catalog.country(country).id,area_id=area.id),
              industry_scope=['cement_manufacturer'],
              keywords={'cement_manufacturer':[{'language':'en','text':'cement works'}]})
    config=classifier_config(catalog,base,task)
    assert expected in {i.id for i in config.industries}
    assert 'slag_and_admixtures' not in {i.id for i in config.industries}
    assert task['industry_scope']==['cement_manufacturer']
    place=PlaceRecord(source_provider='fixture',source_record_id='1',source_version='1',company_name='Example',
                      country_code=country,latitude=1,longitude=103,basic_category='other',description=description)
    def result(r):
        return classify(r,config.industries,config.scoring,config.taxonomy_map,config.roles)
    actual=result(place)
    assert actual.industry_category==expected and actual.status in ('matched','review')
    assert any(e.startswith('description:') for e in actual.evidence)
    assert result(place.model_copy(update={'description':'office furniture'})).status=='unmatched'
    denied='We do not produce precast concrete pipes' if country=='SG' else 'Tiada pengeluaran konkrit pratuang'
    assert result(place.model_copy(update={'description':denied})).status=='unmatched'
    assert sum(len(words) for i in config.industries for words in i.keywords.values())==1
    assert actual.match_score<config.search_rules.review_candidate_min_score
    from verdantrock_leads.classifier import is_review_candidate
    assert is_review_candidate(actual,config.search_rules.review_candidate_min_score)


def test_provider_never_uses_industry_tag_as_admission():
    from dev_vietnam import directory_pages
    from test_vietnam import card
    from verdantrock_leads.lead_collection.vietnam import parse_asem
    url='https://asemconnectvietnam.gov.vn/Business.aspx?nhomnganh_id=256'
    body=(card('Công ty CP Miền Nam','Sản xuất xi măng','0912345678')+
          card('Công ty CP Đại lý','Buôn bán xi măng','0912345678')).encode()
    rows,stats=parse_asem(body,url)
    assert len(rows)==1 and rows[0]['segments']==['cement'] and stats['records']==2
    assert directory_pages('asem_256_1',['asem_256_2','asem_216_2'])==['asem_256_2']

@pytest.mark.parametrize('activity',[
    'Sản xuất, kinh doanh vỏ bao xi măng và các sản phẩm nhựa PP.',
    'Dịch vụ bảo trì, sửa chữa cho các nhà máy xi măng.',
    'Máy tạo bọt sản xuất gạch bê tông nhẹ.',
    'Cung cấp thiết bị cho nhà máy xi măng.',
    'Lắp đặt cấu kiện bê tông, kết cấu thép.',
])
def test_supporting_services_are_not_concrete_production(activity):
    from verdantrock_leads.lead_collection.vietnam import classify
    assert not classify(activity)[0]


@pytest.mark.parametrize('activity,expected',[
    ('Sản xuất, mua, bán gạch, ngói, xi măng, phụ gia xi măng','cement'),
    ('Sản xuất bê tông và các sản phẩm từ xi măng và thạch cao','precast'),
    ('Sản xuất, kinh doanh vật liệu xây dựng; cấu kiện bê tông.','precast'),
    ('Sản xuất và cung cấp các sản phẩm bê tông.','precast'),
    ('Sản xuất kinh doanh vật liệu xây dựng, bê tông thương phẩm, bê tông nhựa nóng.','mix'),
])
def test_products_survive_other_unrelated_business_lines(activity,expected):
    from verdantrock_leads.lead_collection.vietnam import classify
    assert expected in classify(activity)[0]
