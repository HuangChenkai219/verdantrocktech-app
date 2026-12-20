from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from uuid import uuid4
import sys

import pytest

from test_sg_bca_bulk import row, page
from test_formal_leads import workflow
from verdantrock_leads.lead_collection import sg_multisource as multi
from verdantrock_leads.lead_collection import sg_bca_leads as leads
from verdantrock_leads.worker import sg_bca_leads as flow
from verdantrock_leads.worker.runtime import Worker
from verdantrock_leads.worker.service import WorkerService

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
NOW = datetime(2026,12,13,tzinfo=timezone.utc)


def test_age_includes_expiry_day_and_separates_unknown():
    assert [multi.age(d,NOW.date()) for d in (None,date(2026,12,12),NOW.date())]==['unknown','expired','current']


def test_tail_and_fixed_keywords_not_a_leak_of_cohort_values():
    assert multi.plan('tail')['parameters']['offset']==50
    assert multi.plan('tail')['parameters']['filters']=='{"workhead":"CR10B"}'
    assert not multi.parse(page(offset=50,limit=100,total=50),'tail').records
    assert multi.plan('precast')['parameters']['q']=='{"company_name":"precast"}'
    with pytest.raises(ValueError):
        multi.plan('203099999A')
    with pytest.raises(ValueError):
        multi.parse(page(row(workhead='CR08'),offset=50,limit=100),'tail')
    with pytest.raises(ValueError):
        multi.parse(page(row(company_name='Road Works'),limit=100),'precast')
    data = multi.parse(page(row(company_name='Fixture Precast',workhead='CW01'),limit=100),'precast')
    assert data.records[0].workhead=='CW01'


def test_directory_match_requires_unique_name_and_corroboration():
    rows = [row(company_name='Fixture Precast Pte Ltd',tel_no='61234567',street_name='Test Rd')]
    bca=leads.parse(page(*rows),0).records
    html='<h4>Fixture Precast Pte Ltd</h4><p>1 Test Rd<br>Singapore 111111<br>Tel: (65) 6123 4567<br>Website: https://example.invalid</p>'
    facts=multi.parse_directory('cncas',html)
    assert len(facts)==1 and facts[0].phones==('+6561234567',)
    assert len(multi.correlate(facts,bca))==1
    assert not multi.correlate(multi.parse_directory('cncas',html.replace('6123','6124')),bca)
    ambiguous=leads.parse(page(*rows,row(uen_no='203099999B',company_name='Fixture Precast Pte Ltd')),0).records
    assert not multi.correlate(facts,ambiguous)
    assert not multi.correlate(multi.parse_directory('cncas',html.replace('Tel:', 'Private:')),bca)


def test_science_table_is_not_a_pipe_pile_certificate():
    html='<table><tr><th>Company</th><th>Class</th><th>Issue</th><th>Expiry</th><th>Telephone</th></tr><tr><td>Example Pte Ltd</td><td>PC1</td><td>1-May-23</td><td>24-May-27</td><td>61234567</td></tr></table>'
    item=multi.parse_directory('sci',html)[0]
    assert item.expiry==date(2027,5,24) and item.kind=='sci' and item.phones==('+6561234567',)
    assert not multi.parse_directory('sci','<table><tr><td>PC1</td></tr></table>')


def test_multisource_page_reuses_original_worker_and_ciphertext(tmp_path):
    worker=WorkerService.create(tmp_path/'worker.sqlite3')
    now=worker.clock()
    binding=dict(profile='DEV_LOCAL',storage=str(tmp_path),owner=str(uuid4()),worker=worker.authority_id)
    original=flow.policy(binding,uuid4(),now,now+timedelta(days=89))
    scope=flow.multi_policy(flow.scale_policy(original,uuid4(),now),uuid4(),now)
    adapter=flow.Page(worker,scope,'tail',fixture_transport=lambda *_: (
        200,'application/json',page(offset=50,total=50,limit=100)))
    adapter.stage(worker)
    Worker(worker).run_once(execution_id=adapter.execution)
    assert worker.run(adapter.execution)['status']=='completed'
    assert not flow.read_page(worker,scope,'tail',synthetic=True).records


def test_tuning_does_not_change_approval_or_allow_company_identifiers():
    key=multi.query_key('keyword','precast',100,35)
    assert multi.plan(key)['parameters']['offset']==100
    assert multi.plan(key)['parameters']['limit']==35
    assert multi.plan(multi.query_key('workhead','CR10B',50,100))==multi.plan('tail')
    for field,value in [('keyword','203099999A'),('keyword','example pte ltd'),('uen','CR10B')]:
        with pytest.raises(ValueError):
            multi.query_key(field,value,0,20)
    with pytest.raises(ValueError):
        multi.query_key('keyword','cement',0,101)
    assert multi.query_key('keyword','cement',0,100)=='cement'
    assert multi.query_key('workhead','SB(PC)',0,85)=='workhead:SB(PC):0:85'
    with pytest.raises(ValueError):
        multi.query_key('workhead','SBPC',0,85)


def test_keyword_page_matches_561_shape_only_nine_fields_survive():
    fields=[{} for _ in range(9)]+[{'id':'rank','type':'float4'},{'id':'rank-extra','type':'float4'}]
    records=[row(company_name='Example Precast Pte Ltd',workhead='CR10A',
                 **{'rank':0.123,'rank-extra':'DO_NOT_RETAIN'}) for _ in range(22)]
    sample=multi.parse(page(*records,limit=99,total=22,fields=fields),'keyword:precast:0:99')
    assert len(sample.records)==22 and not sample.possibly_truncated
    assert 'DO_NOT_RETAIN' not in str(vars(sample.records[0]))
    for col in ('tel_no','company_name','workhead','uen_no'):
        incomplete=records[0].copy()
        del incomplete[col]
        with pytest.raises(ValueError):
            multi.parse(page(incomplete,limit=99,fields=fields),'keyword:precast:0:99')
    with pytest.raises(ValueError):
        multi.parse(page(records[0] | {'additional_info':'NO'},limit=99,fields=fields),'keyword:precast:0:99')
    with pytest.raises(ValueError):
        multi.parse(page(records[0],limit=99,fields=[{}]*11),'keyword:precast:0:99')


def test_same_uen_newer_registration_and_no_name_only_merge():
    older=leads.parse(page(row(expiry_date='01/01/2025')),0).records[0]
    fresh=multi.parse(page(row(company_name='Synthetic Precast',workhead='CR10A'),limit=100),'precast').records[0]
    assert multi.canonical('Acme Private Limited')==multi.canonical('ACME PTE. LTD.')
    assert multi.age(older.expiry,NOW.date())=='expired'
    assert multi.age(fresh.expiry,NOW.date())=='current'
    assert multi.osm_links([{'tags':{'name':older.name}}],[older])=={}
    assert multi.osm_links([{'tags':{'operator':older.name,'ref:UEN':older.uen}}],[older])
    assert not multi.osm_links([{'tags':{'operator':older.name,'ref:UEN':'203099999C'}}],[older])
    assert not multi.osm_links([{'tags':{'operator':older.name,'phone':older.phones[0],'phone:private':'yes'}}],[older])


def test_supplement_only_same_uen_no_duplicate_and_expiry(workflow):
    import dev_sg_bca_leads as host
    actor, _, clock, _, service, *_ = workflow
    now=clock[0]
    deadline=now+timedelta(days=3)
    base=leads.admission(leads.parse(page(row()),0).records[0],'old',now,deadline)
    base=base.model_copy(update={'synthetic':True})
    extra=leads.bulk.project(__import__('json').loads(page(row(workhead='CR10A')))['result'],workhead='CR10A').records[0]
    fresh=leads.admission(extra,'new',now,deadline).model_copy(update={'synthetic':True})
    service.require_complete_profile=True
    service.admission_cohort=lambda:{base.enterprise_id:base}
    service.source=lambda _:base
    receipt=host.grant_and_admit(service,actor,str(uuid4()),{base.enterprise_id:base},deadline)
    lead=receipt['items'][0]['id']
    before=service.get(actor,lead)
    updated=multi.add_registration(base,fresh)
    assert multi.add_registration(base,fresh.model_copy(update={'uen':'203099999C'})) is None
    assert multi.add_registration(updated,fresh) is None
    service.source=lambda _:updated
    assert len(service.get(actor,lead)['profile_fields'])==3
    host.review_extra_field(service,actor,updated,updated.qualification_fields[-1])
    host.review_extra_field(service,actor,updated,updated.qualification_fields[-1])
    after=service.get(actor,lead)
    assert after['id']==before['id'] and after['revision']!=before['revision']
    assert len(after['profile_fields'])==4 and service.list(actor)['total']==1
    clock[0]=deadline
    assert not service.get(actor,lead)['profile_fields']
