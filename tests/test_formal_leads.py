from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from verdantrock_crm.models import CustomerWrite, LeadLinkPreview, LeadLinkWrite, UnlinkWrite
from verdantrock_crm.repository import CrmRepository
from verdantrock_crm.service import CrmService
from verdantrock_leads.api.auth import ApiError, Principal
from verdantrock_leads.api.formal_lead_routes import install
from verdantrock_leads.lead_collection.contracts import stable_id
from verdantrock_leads.lead_collection.formal_leads import AdmissionField, DestinationReview, FormalLeadService, ProfileDestinationReview
from verdantrock_leads.management.contracts import EmployeeWrite
from verdantrock_leads.management.service import ManagementService


def key():
    return str(uuid4())


@pytest.fixture
def workflow(tmp_path):
    management = ManagementService.create(tmp_path / 'management.sqlite3', isolated_root=tmp_path)
    owner = management.bootstrap_employee(EmployeeWrite(issuer='https://formal.fixture.invalid', subject='test-owner',
        display_name='Isolated fixture owner', role='admin', countries=['SG']))
    employee = Principal(employee_id=owner['id'],role='admin',countries=['SG'])
    entity = stable_id('registered_entity','SG-ACRA','202600001A')
    now = [datetime(2026,11,29,tzinfo=timezone.utc)]
    datasets = ['d_c0650f23e94c42e7a20921f4c5b75c24']
    observations = dict(enterprise_id=entity,country_code='SG',uen='202600001A',name='Fixture Concrete Pte Ltd',
                        dataset_ids=datasets,source_revision='fixture-1',identity_confirmed=True,
                        commercial_relevance=True,identity_conflict=False,synthetic=True)
    def create_formal(management):
        return FormalLeadService(management, lambda id: observations if id==entity else None,
                                  verify_owner=lambda _: owner,clock=lambda: now[0],synthetic=True)
    formal = create_formal(management)
    def create_crm(formal, repository):
        crm = CrmService(repository,employee_directory=lambda _: [owner],lead_projection=formal.projection)
        formal.crm_status = crm.active_lead_customer
        return crm
    repository = CrmRepository.create(tmp_path / 'crm.sqlite3',isolated_root=tmp_path)
    crm = create_crm(formal,repository)
    review = DestinationReview(dataset_id=datasets[0],review_reference='test:fixture-external-rights',
        expires_at=now[0]+timedelta(days=7),lead_fields=['name','registration_id'])
    return employee,entity,now,observations,formal,review,crm,create_formal,create_crm


def admit(formal, employee, entity, operation=None):
    return formal.admit(employee,entity,operation or key(),formal.preview(employee,entity)['revision'],confirmed=True)


def test_linked_list_uses_single_evidence_snapshot_per_read(workflow):
    employee,entity,_,observations,formal,review,crm,*_=workflow
    formal.review_destination(employee,key(),review.model_copy(update={'crm_fields':['name','registration_id']}))
    lead=admit(formal,employee,entity)['id']
    crm.link(employee,key(),LeadLinkWrite(lead_id=lead,confirmed=True,reason='Isolated conversion'))
    calls=[]
    def source(identity):
        calls.append(identity)
        return observations
    formal.source=source
    assert formal.list(employee)['items'][0]['state']=='converted'
    assert calls==[entity]
    assert formal.workbench_counts(employee)['converted_leads']==1
    assert calls==[entity,entity]
    # A legacy CRM link remains available without contributing to the daily four-field list.
    assert formal.workbench_counts(employee, complete_only=True)==dict(
        formal_leads=0,converted_leads=0,formal_counts_partial=False)
    assert formal.business_page(employee)['total'] == 0
    assert formal.get(employee,lead)['state']=='converted'


def test_formal_conversion_and_restart_have_one_enterprise_and_one_customer(workflow,tmp_path):
    employee,entity,_,_,formal,review,crm,create_formal,create_crm=workflow
    assert formal.preview(employee,entity)['blocked_reason']=='lead_destination_rights_required'
    formal.review_destination(employee,key(),review)
    operation=key()
    receipt=admit(formal,employee,entity,operation)
    assert admit(formal,employee,entity,operation)==receipt
    lead=receipt['id']
    assert formal.list(employee)['items'][0]['id']==lead
    assert not formal.get(employee,lead)['crm_eligible']
    command=LeadLinkWrite(lead_id=lead,confirmed=True,reason='Isolated conversion')
    with pytest.raises(ValueError,match='source_ineligible'):
        crm.link(employee,key(),command)
    formal.review_destination(employee,key(),review.model_copy(update={'crm_fields':['name','registration_id']}))
    transfer=key()
    link=crm.link(employee,transfer,command)
    assert crm.link(employee,transfer,command)==link
    assert link['value']['enterprise_id']==entity
    customer=link['value']['customer_id']
    assert formal.get(employee,lead)['customer_id']==customer
    assert formal.get(employee,lead)['state']=='converted'
    assert formal.workbench_counts(employee)==dict(formal_leads=1,converted_leads=1,formal_counts_partial=False)
    with pytest.raises(ValueError,match='lead_already_linked'):
        crm.link(employee,key(),command)

    reopened=create_formal(ManagementService(formal.management.path,isolated_root=tmp_path))
    reopened_crm=create_crm(reopened,CrmRepository(crm.repository.path,isolated_root=tmp_path))
    assert reopened.operation(employee,operation)==receipt
    assert reopened_crm.operation(employee,transfer)['result']==link
    assert reopened_crm.customers(employee,country_code='SG')['total']==1
    assert reopened_crm.get_customer(employee,customer)['value']['provenance']['enterprise_id']==entity
    assert reopened_crm.links(employee,customer_id=customer)['items'][0]['value']['directory_visible'] is False
    with formal.management.connect() as con:
        data=con.execute("SELECT value FROM objects WHERE kind='formal_lead_admission'").fetchone()[0]
    assert 'Fixture Concrete' not in data and '202600001A' not in data


def test_revocation_expiry_and_material_change_remove_destination_access(workflow):
    employee,entity,now,observations,formal,review,crm,*_=workflow
    review=review.model_copy(update={'crm_fields':['name','registration_id']})
    formal.review_destination(employee,key(),review)
    lead=admit(formal,employee,entity)['id']
    link=crm.link(employee,key(),LeadLinkWrite(lead_id=lead,confirmed=True,reason='Isolated conversion'))
    customer=link['value']['customer_id']
    observations['name']='Fixture New Name Pte Ltd'
    observations['source_revision']='fixture-2'
    with crm.repository.connect() as db, pytest.raises(ValueError,match='source_fields_denied'):
        crm._get(db,employee,customer,'customer')
    masked = crm.get_customer(employee,customer)
    assert masked['value']['source_status'] == 'restricted'
    assert 'Fixture Concrete' not in str(masked) and 'Fixture New Name' not in str(masked)
    assert formal.get(employee,lead)['name']=='Fixture New Name Pte Ltd'
    now[0]=review.expires_at
    assert formal.get(employee,lead)['state']=='needs_recheck'
    assert formal.get(employee,lead)['name'] is None
    assert formal.workbench_counts(employee)==dict(formal_leads=0,converted_leads=0,formal_counts_partial=False)
    assert formal.list(employee,text='Fixture')['total']==0
    renewed=review.model_copy(update={'expires_at':now[0]+timedelta(days=1)})
    formal.review_destination(employee,key(),renewed)
    formal.review_destination(employee,key(),renewed,revoke=True)
    assert formal.projection(lead,employee)['prefills']=={}
    directory = crm.customers(employee,country_code='SG')
    assert directory['total']==1 and directory['items'][0]['id']==customer
    assert 'Fixture Concrete' not in str(directory) and observations['uen'] not in str(directory)


def test_crm_omits_optional_uen_when_one_current_destination_review_is_name_only(workflow):
    employee, entity, _, observations, formal, review, crm, *_ = workflow
    second_dataset = 'd_00000000000000000000000000000002'
    observations['dataset_ids'].append(second_dataset)
    formal.review_destination(employee, key(), review.model_copy(update={'crm_fields': ['name', 'registration_id']}))
    scoped = review.model_copy(update={'dataset_id': second_dataset, 'lead_fields': ['name'], 'crm_fields': ['name']})
    formal.review_destination(employee, key(), scoped)
    lead = admit(formal, employee, entity)['id']
    projection = formal.projection(lead, employee)
    assert projection['prefills'] == {'name': observations['name']}
    assert len(projection['provenance']['destination_reviews']) == 2
    operation = key()
    command = LeadLinkWrite(lead_id=lead, confirmed=True, reason='Isolated name-only conversion')
    link = crm.link(employee, operation, command)
    assert crm.link(employee, operation, command) == link
    customer = crm.get_customer(employee, link['value']['customer_id'])['value']
    assert customer['registration_id'] == '' and customer['provenance']['enterprise_id'] == entity
    customer_id = link['value']['customer_id']
    crm.unlink(employee, key(), link['id'], link['revision'], UnlinkWrite(reason='Isolated unlink'))
    with pytest.raises(ValueError, match='duplicate_customer'):
        crm.link(employee, key(), command)
    same_name = crm.write_customer(employee, key(), CustomerWrite(
        name=observations['name'], country_code='SG', owner_id=employee.employee_id))
    candidates = crm.preview_link(employee, LeadLinkPreview(lead_id=lead))['duplicate_candidates']
    assert [row['id'] for row in candidates['reliable_identifier']] == [customer_id]
    assert [row['id'] for row in candidates['name_only']] == [same_name['id']]
    body = command.model_dump()
    with pytest.raises(ValueError, match='identity_conflict'):
        crm.link(employee, key(), LeadLinkWrite.model_validate(body | {'customer_id':same_name['id']}))
    same_customer = LeadLinkWrite.model_validate(body | {'customer_id':customer_id})
    relink_operation = key()
    relinked = crm.link(employee, relink_operation, same_customer)
    assert relinked['value']['customer_id'] == customer_id
    assert crm.link(employee, relink_operation, same_customer) == relinked
    assert crm.customers(employee, country_code='SG')['total'] == 2
    formal.review_destination(employee, key(), scoped, revoke=True)
    assert formal.projection(lead, employee)['prefills'] == {}


def test_new_singapore_admission_requires_four_current_approved_fields(workflow):
    employee, entity, now, observations, formal, review, crm, *_ = workflow
    formal.review_destination(employee, key(), review.model_copy(update={'crm_fields':['name','registration_id']}))
    formal.require_complete_profile = True
    preview = formal.preview(employee, entity)
    assert preview['blocked_reason'] == 'required_company_fields_missing'
    assert preview['missing_required_fields'] == ['address', 'company_type', 'business_contact']
    assert preview['eligible'] is False
    assert formal.list(employee)['total'] == 0

    def observed(field, value, **kwargs):
        return dict(field=field, source_provider='official_website', evidence_id=key(),
                    permission_id=key(), expires_at=(now[0] + timedelta(days=2)),
                    fact=dict(value=value, source_url='https://concrete.fixture.invalid/contact',
                              observed_at=now[0], evidence_kind='official_company', **kwargs))

    address = observed('address', '1 Test Street, Singapore')
    company_type = observed('company_type', 'Ready-mixed concrete supplier')
    public_contact = observed('business_contact', 'sales@concrete.fixture.invalid')
    observations['qualification_fields'] = [address, company_type, public_contact]

    def decision(field, *, crm=False):
        return ProfileDestinationReview(enterprise_id=entity, evidence_id=field['evidence_id'],
            evidence_revision=AdmissionField.model_validate(field).revision,
            review_reference='Owner fixture evidence and destination rights', expires_at=now[0]+timedelta(days=1), crm=crm)

    with pytest.raises(ApiError, match='profile_evidence_unavailable'):
        formal.review_profile_destination(employee, key(), decision(address))
    address['address_type'] = 'operating_place'
    address['crm_source_permitted'] = True
    public_contact['fact']['public_business_contact'] = True
    assert formal.preview(employee, entity)['missing_required_fields'] == ['address', 'company_type', 'business_contact']
    with pytest.raises(ApiError, match='destination_field_scope'):
        formal.review_profile_destination(employee, key(), decision(public_contact,crm=True))
    with pytest.raises(ApiError, match='destination_field_scope'):
        formal.review_profile_destination(employee, key(), decision(company_type,crm=True))
    stale = decision(address).model_copy(update={'evidence_revision':'0'*64})
    with pytest.raises(ApiError, match='revision_conflict'):
        formal.review_profile_destination(employee, key(), stale)
    for field in observations['qualification_fields']:
        formal.review_profile_destination(employee, key(), decision(field,crm=field is address))
    eligibility = formal.preview(employee, entity)
    assert eligibility['eligible'] and eligibility['missing_required_fields'] == []
    assert eligibility['revision'] != preview['revision']
    observations['qualification_conflict'] = True
    assert formal.preview(employee, entity)['blocked_reason'] == 'company_field_evidence_conflict'
    with pytest.raises(ApiError, match='revision_conflict'):
        formal.admit(employee, entity, key(), eligibility['revision'], confirmed=True)
    observations['qualification_conflict'] = False
    receipt = formal.admit(employee, entity, key(), eligibility['revision'], confirmed=True)
    lead = receipt['id']
    formal_view = formal.get(employee, lead)
    assert formal_view['state'] == 'prospect'
    assert [field['field'] for field in formal_view['profile_fields']] == ['address','company_type','business_contact']
    assert formal_view['profile_fields'][0]['source_url'] == address['fact']['source_url']
    assert formal_view['profile_fields'][0]['address_type'] == 'operating_place'
    assert formal.workbench_counts(employee, complete_only=True)['formal_leads'] == 1
    assert formal.current_map_enterprises(employee) == {entity}
    formal.enable_directory(lambda:formal.management.path.stat().st_mtime_ns, lambda:True)
    page = formal.business_page(employee, limit=1)
    assert page == dict(items=[formal_view], total=1, partial=False, next_offset=None, all_count=1,converted_count=0)
    assert formal.business_page(employee, limit=1)['items']==[formal_view]
    assert formal.current_map_enterprises(employee,[entity])=={entity}
    assert formal.business_page(employee, text=address['fact']['value'])['total'] == 1
    assert formal.business_page(employee, text='no-match-here')['total'] == 0
    assert formal.business_page(employee, offset=1)['items'] == []
    crm_projection = formal.projection(lead, employee)
    assert crm_projection['prefills'] == dict(name=observations['name'],registration_id=observations['uen'],
                                              address=address['fact']['value'])
    assert crm_projection['provenance']['profile_reviews']['address']['address_type'] == 'operating_place'
    linked = crm.link(employee,key(),LeadLinkWrite(lead_id=lead,confirmed=True,reason='Isolated profile conversion'))
    customer = crm.get_customer(employee,linked['value']['customer_id'])['value']
    assert customer['address'] == address['fact']['value'] and customer['contacts'] == [] and customer['industry'] == ''
    assert crm.links(employee,customer_id=linked['value']['customer_id'])['items'][0]['value']['directory_visible'] is True

    company_type['fact']['value'] = 'Different company type'
    assert formal.preview(employee, entity)['missing_required_fields'] == ['company_type']
    company_type['fact']['value'] = 'Ready-mixed concrete supplier'
    formal.review_profile_destination(employee, key(), decision(public_contact), revoke=True)
    assert formal.get(employee,lead)['profile_fields'] == []
    assert not formal.current_map_enterprises(employee)
    assert not formal.business_page(employee)['items']
    assert formal.workbench_counts(employee, complete_only=True)['formal_leads'] == 0
    assert formal.projection(lead,employee)['prefills'] == {}
    formal.review_profile_destination(employee, key(), decision(public_contact))

    now[0] += timedelta(days=1)
    formal.require_complete_profile = False
    assert formal.get(employee, receipt['id'])['state'] == 'needs_recheck'
    assert formal.preview(employee, entity)['missing_required_fields'] == ['address', 'company_type', 'business_contact']


def test_formal_completion_preview_only_plans_current_missing_fields(workflow, tmp_path):
    employee, entity, now, observations, formal, review, *_ = workflow
    app = FastAPI()
    database = tmp_path / 'uncreated-source.sqlite3'
    app.state.settings = SimpleNamespace(config_dir=Path('config'), database=database)

    @app.exception_handler(ApiError)
    async def handled(_, error):
        return JSONResponse({'error': error.code}, status_code=error.status)

    install(app, require=lambda _:lambda:employee,
            ok=lambda _,data:dict(api_version='lead-http.v1',request_id=key(),data=data), service=formal)
    path = f'/v1/formal-leads/{entity}/admission'
    target = {'region':'sg_west_tile8','industry':'ready_mix_concrete_manufacturer'}
    with TestClient(app) as client:
        preview = client.get(path)
        assert preview.headers['ETag'] and preview.json()['data']['completion_regions'] == [
            {'key':'sg_west_tile8','industries':['ready_mix_concrete_manufacturer','concrete_products_manufacturer']}]
        pending = client.get(path, params=target).json()['data']
        assert {field:pending[field] for field in target} == target and pending['enterprise_id'] == entity
        assert pending['destination_review_required'] == ['name']
        assert pending['missing_required_fields'] == ['name', 'address', 'company_type', 'business_contact']
        assert pending['website_fields_for_review'] == ['industry_category', 'business_role', 'phone', 'email']
        assert [task['provider'] for task in pending['plan']['tasks']] == ['osm']
        assert 'batch_request_limit' in pending['plan']['tasks'][0]['blocked_reasons']
        assert not pending['plan']['tasks'][0]['execution_ready']
        assert not pending['authorization_created'] and not pending['worker_started'] and pending['actual_requests'] == 0
        assert client.get(path, params={'region':target['region']}).status_code == 422
        assert client.get(path, params=target | {'industry':'out_of_scope'}).status_code == 422

        observations['address_attribution_pending'] = True
        advisory = client.get(path, params=target).json()['data']
        assert advisory['attribution_review_required'] == ['address']
        assert advisory['destination_review_required'] == ['name']
        assert advisory['missing_required_fields'] == pending['missing_required_fields']
        assert advisory['plan'] is None and advisory['actual_requests'] == 0
        assert advisory['evidence_revision'] != pending['evidence_revision']

        observations['address_observed_for_review'] = True
        retained_address = client.get(path, params=target).json()['data']
        assert retained_address['missing_required_fields'] == pending['missing_required_fields']
        assert retained_address['destination_review_required'] == ['name', 'address']
        assert retained_address['attribution_review_required'] == []
        assert retained_address['plan'] is None
        assert retained_address['evidence_revision'] != pending['evidence_revision']

        formal.review_destination(employee, key(), review)
        observations['qualification_fields'] = [dict(field='address', source_provider='official_website',
            evidence_id=key(), permission_id=key(), expires_at=now[0]+timedelta(days=2), address_type='office_address',
            fact=dict(value='1 Test Street, Singapore', source_url='https://concrete.fixture.invalid/contact',
                      observed_at=now[0], evidence_kind='official_company'))]
        [pending_address] = client.get(path, params=target).json()['data']['destination_evidence']
        assert pending_address['evidence_id'] == observations['qualification_fields'][0]['evidence_id']
        assert pending_address['address_type'] == 'office_address' and not pending_address['approved']
        assert '1 Test Street' not in str(pending_address)
        formal.review_profile_destination(employee, key(), ProfileDestinationReview(enterprise_id=entity,
            evidence_id=observations['qualification_fields'][0]['evidence_id'],review_reference='Fixture destination rights',
            evidence_revision=AdmissionField.model_validate(observations['qualification_fields'][0]).revision,
            expires_at=now[0]+timedelta(days=1)))
        current = client.get(path, params=target).json()['data']
        assert current['missing_required_fields'] == ['company_type', 'business_contact']
        assert current['destination_review_required'] == [] and current['plan'] is None
        assert current['destination_evidence'][0]['approved']
        assert current['evidence_revision'] != pending['evidence_revision']

        observations['qualification_conflict'] = True
        conflicting = client.get(path, params=target).json()['data']
        assert conflicting['evidence_conflict'] and conflicting['plan'] is None
        assert conflicting['website_fields_for_review'] == []
        assert conflicting['destination_evidence'] == []

        formal.verify_owner = lambda _:None
        assert client.get(path, params=target).status_code == 401
    assert not database.exists() and formal.list(employee)['total'] == 0


def test_formal_pages_recheck_only_visible_rows_and_batch_name_search(workflow):
    employee,entity,now,first,formal,review,*_=workflow
    second_uen = '202600002B'
    second_entity = stable_id('registered_entity','SG-ACRA',second_uen)
    second = dict(first,enterprise_id=second_entity,uen=second_uen,name='Fixture Precast Pte Ltd')
    observations = {entity:first,second_entity:second}
    formal.source = observations.get
    formal.review_destination(employee,key(),review.model_copy(update={'crm_fields':['name','registration_id']}))
    first_lead = admit(formal,employee,entity)['id']
    second_lead = admit(formal,employee,second_entity)['id']

    source_reads, crm_reads = [], []

    def load(entities):
        source_reads.append(entities)
        return observations

    def linked(_, lead_id):
        crm_reads.append(lead_id)
        return None

    formal.source_many, formal.crm_status = load, linked
    first_page = formal.list(employee,limit=1)
    assert first_page['total'] == 2 and first_page['next_offset'] == 1
    assert first_page['items'][0]['id'] == second_lead
    assert source_reads == [(second_entity,)] and crm_reads == [second_lead]
    second_page = formal.list(employee,offset=1,limit=1)
    assert second_page['next_offset'] is None and second_page['items'][0]['id'] == first_lead

    results = formal.list(employee,text='CONCRETE')
    assert results['total'] == 1 and results['items'][0]['id'] == first_lead
    assert source_reads[-1] == (second_entity,entity)
    assert crm_reads == [second_lead,first_lead,first_lead]

    now[0] = review.expires_at
    assert formal.list(employee,text='CONCRETE')['items'] == []
    assert formal.list(employee,offset=1,limit=1)['items'][0]['name'] is None
    assert crm_reads == [second_lead,first_lead,first_lead]


def test_admission_and_conversion_rollback_before_commit(workflow):
    employee,entity,_,_,formal,review,crm,*_=workflow
    formal.review_destination(employee,key(),review.model_copy(update={'crm_fields':['name','registration_id']}))
    operation=key()
    with formal.management.connect(True) as con:
        con.execute("CREATE TRIGGER fail_admission BEFORE INSERT ON commands BEGIN SELECT RAISE(ABORT,'fixture'); END")
    with pytest.raises(sqlite3.IntegrityError):admit(formal,employee,entity,operation)
    assert formal.list(employee)['total']==0
    with pytest.raises(ApiError,match='not_found'):formal.operation(employee,operation)
    with formal.management.connect(True) as con:con.execute('DROP TRIGGER fail_admission')
    lead=admit(formal,employee,entity,operation)['id']
    command=LeadLinkWrite(lead_id=lead,confirmed=True,reason='Isolated conversion')
    transfer=key()
    with crm.repository.connect(True) as con:
        con.execute("CREATE TRIGGER fail_transfer BEFORE INSERT ON crm_receipts BEGIN SELECT RAISE(ABORT,'fixture'); END")
    with pytest.raises(sqlite3.IntegrityError):crm.link(employee,transfer,command)
    assert crm.customers(employee,country_code='SG')['total']==0
    assert crm.operation(employee,transfer) is None
    assert formal.get(employee,lead)['state']=='prospect'
    with crm.repository.connect(True) as con:con.execute('DROP TRIGGER fail_transfer')
    crm.link(employee,transfer,command)
    assert formal.get(employee,lead)['state']=='converted'


def test_link_existing_only_when_its_reliable_identifier_matches(workflow):
    employee,entity,_,_,formal,review,crm,*_=workflow
    formal.review_destination(employee,key(),review.model_copy(update={'crm_fields':['name','registration_id']}))
    lead=admit(formal,employee,entity)['id']
    plain=CustomerWrite(name='Fixture Concrete Pte Ltd',country_code='SG',owner_id=employee.employee_id)
    same_name=crm.write_customer(employee,key(),plain)
    with pytest.raises(ValueError,match='identity_conflict'):
        crm.link(employee,key(),LeadLinkWrite(lead_id=lead,customer_id=same_name['id'],confirmed=True,reason='Isolated'))
    verified=crm.write_customer(employee,key(),plain.model_copy(update={'registration_id':'202600001A'}))
    with pytest.raises(ValueError,match='duplicate_customer'):
        crm.link(employee,key(),LeadLinkWrite(lead_id=lead,confirmed=True,reason='Isolated'))
    row=crm.link(employee,key(),LeadLinkWrite(lead_id=lead,customer_id=verified['id'],confirmed=True,reason='Isolated'))
    assert row['value']['customer_id']==verified['id'] and row['value']['enterprise_id']==entity
    assert crm.customers(employee,country_code='SG')['total']==2


def test_conflicting_identity_unapproved_dataset_and_owner_mismatch_are_rejected(workflow):
    employee,entity,_,observations,formal,review,*_=workflow
    formal.review_destination(employee,key(),review)
    before=formal.preview(employee,entity)['revision']
    observations['identity_conflict']=True
    with pytest.raises(ApiError,match='revision_conflict'):
        formal.admit(employee,entity,key(),before,confirmed=True)
    assert formal.preview(employee,entity)['blocked_reason']=='identity_conflict'
    observations['identity_conflict']=False
    observations['dataset_ids'].append('d_'+'a'*32)
    assert formal.preview(employee,entity)['blocked_reason']=='lead_destination_rights_required'
    observations['dataset_ids'].pop()
    formal.verify_owner=lambda _:None
    with pytest.raises(ApiError,match='owner_session_required'):admit(formal,employee,entity)


def test_followup_history_is_idempotent_revision_checked_and_destination_filtered(workflow,tmp_path):
    employee,entity,now,_,formal,review,_,create_formal,_=workflow
    formal.review_destination(employee,key(),review)
    lead=admit(formal,employee,entity)['id']
    initial=formal.followups(employee,lead)
    assert initial['stage']=='new' and initial['priority']=='normal' and initial['items']==[]
    first=dict(stage='contacted',priority='high',outcome='contact_made',next_followup_on='2026-12-02')
    op=key()
    receipt=formal.follow_up(employee,lead,op,initial['revision'],first)
    assert formal.follow_up(employee,lead,op,initial['revision'],first)==receipt
    assert formal.followup_operation(employee,op)==receipt
    with pytest.raises(ApiError,match='operation_conflict'):
        formal.follow_up(employee,lead,op,initial['revision'],dict(first,priority='low'))
    with pytest.raises(ApiError,match='revision_conflict'):
        formal.follow_up(employee,lead,key(),initial['revision'],first)
    current=formal.followups(employee,lead)
    assert current['stage']=='contacted' and current['priority']=='high' and len(current['items'])==1
    second=dict(stage='waiting',priority='normal',outcome='no_reply',next_followup_on=None)
    formal.follow_up(employee,lead,key(),current['revision'],second)
    assert formal.list(employee,stage='waiting',priority='normal',sort='priority')['items'][0]['id']==lead
    assert formal.list(employee,stage='contacted')['items']==[]
    reopened=create_formal(ManagementService(formal.management.path,isolated_root=tmp_path))
    history=reopened.followups(employee,lead,limit=1)
    assert history['items'][0]['outcome']=='no_reply' and history['next_offset']==1
    assert reopened.followups(employee,lead,limit=1,offset=1)['items'][0]['outcome']=='contact_made'
    assert reopened.get(employee,lead)['state']=='prospect'
    now[0]=review.expires_at
    assert reopened.get(employee,lead)['follow_up_stage'] is None
    assert reopened.list(employee,stage='waiting')['items']==[]
    with pytest.raises(ApiError,match='lead_destination_rights_required'):
        reopened.followups(employee,lead)
    with pytest.raises(ApiError,match='lead_destination_rights_required'):
        reopened.follow_up(employee,lead,key(),history['revision'],second)


def test_batch_admission_checks_rights_identity_independent_evidence_and_replays_receipt(workflow):
    employee,entity,_,observations,formal,review,crm,*_=workflow
    second_uen='202600002A'
    second_id=stable_id('registered_entity','SG-ACRA',second_uen)
    second=dict(observations,enterprise_id=second_id,uen=second_uen,identity_conflict=True,
                automatic_commercial_relevance=True)
    formal.admission_cohort=lambda: {entity:observations,second_id:second}
    formal.review_destination(employee,key(),review)
    report=formal.batch_preview(employee)
    assert report['eligible']==0
    assert report['blocked']=={'identity_conflict':1,'independent_business_evidence_required':1}
    observations['automatic_commercial_relevance']=True
    report=formal.batch_preview(employee)
    assert report['eligible']==1
    formal.review_destination(employee,key(),review,revoke=True)
    with pytest.raises(ApiError,match='revision_conflict'):
        formal.admit_batch(employee,key(),report['revision'],confirmed=True)
    formal.review_destination(employee,key(),review)
    report=formal.batch_preview(employee)
    operation=key()
    result=formal.admit_batch(employee,operation,report['revision'],confirmed=True)
    assert result['admitted']==1 and result['blocked']=={'identity_conflict':1}
    assert formal.batch_operation(employee,operation)==result
    assert formal.admit_batch(employee,operation,report['revision'],confirmed=True)==result
    assert formal.batch_preview(employee)['existing']==1
    assert formal.list(employee)['total']==1 and crm.customers(employee,country_code='SG')['total']==0
    observations['automatic_commercial_relevance']=False
    lead_id=result['items'][0]['id']
    assert formal.get(employee,lead_id)['state']=='needs_recheck'
    assert formal.projection(lead_id,employee)['blocked_reason']=='independent_business_evidence_required'
    assert formal.list(employee,text='concrete')['total']==0
    with pytest.raises(ApiError,match='independent_business_evidence_required'):
        formal.followups(employee,lead_id)


def test_batch_admission_http_reconciles_original_operation(workflow):
    employee,entity,_,observations,formal,review,*_=workflow
    observations['automatic_commercial_relevance']=True
    formal.admission_cohort=lambda: {entity:observations}
    formal.review_destination(employee,key(),review)
    app=FastAPI()

    @app.exception_handler(ApiError)
    async def handled(_,error):
        return JSONResponse({'error':error.code},status_code=error.status)

    def require(permission):
        def principal(request:Request):
            if permission=='sales_review' and not request.headers.get('x-test-actor'):
                raise ApiError('forbidden',403)
            return employee
        return principal

    install(app,require=require,ok=lambda _,data:dict(api_version='lead-http.v1',request_id=key(),data=data),
            service=formal,allow_admission=True)
    operation=key()
    path='/v1/formal-leads/batch-admission'
    headers={'X-Test-Actor':'fixture-owner','Idempotency-Key':operation}
    with TestClient(app) as client:
        assert client.get(path).status_code==403
        assert client.post(path,headers=headers,json={'confirmed':True}).status_code==428
        preview=client.get(path,headers=headers)
        assert preview.json()['data']['eligible']==1
        headers['If-Match']=preview.headers['ETag']
        assert client.post(path,headers=headers,json={'confirmed':False}).status_code==422
        committed=client.post(path,headers=headers,json={'confirmed':True})
        assert committed.status_code==201 and committed.headers['X-Operation-Id']==operation
        receipt=committed.json()['data']
        assert receipt['admitted']==1 and receipt['items'][0]['id']==formal._lead_id(entity)
        assert client.get(path+'/operations/'+operation,headers=headers).json()['data']==receipt
        assert client.post(path,headers=headers,json={'confirmed':True}).json()['data']==receipt


@pytest.mark.parametrize('allow_admission',[True,False])
def test_formal_http_route_uses_etag_owner_and_exact_write_envelope(workflow,allow_admission):
    employee,entity,_,_,formal,review,*_=workflow
    formal.review_destination(employee,key(),review)
    app=FastAPI()
    @app.exception_handler(ApiError)
    async def handled(_,error):return JSONResponse({'error':error.code},status_code=error.status)
    def require(permission):
        def principal(request:Request):
            if permission=='sales_review' and request.headers.get('x-test-actor')!='fixture-owner':
                raise ApiError('forbidden',403)
            return employee
        return principal
    def ok(request,data):
        envelope = dict(api_version='lead-http.v1',request_id=key(),data=data)
        return JSONResponse(envelope,headers={'Cache-Control':'no-store'})
    install(app,require=require,ok=ok,service=formal,allow_admission=allow_admission)
    client=TestClient(app)
    path=f'/v1/formal-leads/{entity}'
    preview=client.get(path+'/admission')
    operation=key()
    headers={'If-Match':preview.headers['ETag'],'Idempotency-Key':operation}
    assert client.post(path+'/admit',headers=headers,json={'confirmed':True}).status_code==403
    headers['x-test-actor']='fixture-owner'
    assert client.post(path+'/admit',headers=headers,json={'confirmed':True,'name':'injected'}).status_code==422
    response=client.post(path+'/admit',headers=headers,json={'confirmed':True})
    assert response.status_code==(201 if allow_admission else 403)
    if allow_admission:
        assert response.headers['X-Operation-Id']==operation
        assert client.get('/v1/formal-leads/operations/'+operation,headers=headers).json()['data']==response.json()['data']
    else:
        response_id=admit(formal,employee,entity)['id']
    lead_id=response.json()['data']['id'] if allow_admission else response_id
    detail=client.get(f'/v1/formal-leads/{lead_id}',headers=headers)
    assert detail.headers['ETag']=='"'+detail.json()['data']['revision']+'"'
    assert detail.headers['Cache-Control']=='no-store'
    summary=client.get('/v1/formal-leads',headers=headers).json()['data']
    assert summary['export_blocked_reason']=='export_denied'
    assert formal.projection(lead_id,employee,purpose='csv')['prefills']=={}
    followups=f'/v1/formal-leads/{lead_id}/followups'
    page=client.get(followups,headers=headers)
    assert page.status_code==200
    payload=dict(stage='qualifying',priority='high',outcome='internal_review',next_followup_on='2026-12-02')
    follow_key=key()
    follow_headers={'If-Match':page.headers['ETag'],'Idempotency-Key':follow_key,'x-test-actor':'fixture-owner'}
    assert client.post(followups,headers={'x-test-actor':'fixture-owner'},json=payload).status_code==(428 if allow_admission else 403)
    assert client.post(followups,headers=follow_headers,json=dict(payload,note='private')).status_code==422
    result=client.post(followups,headers=follow_headers,json=payload)
    assert result.status_code==(201 if allow_admission else 403)
    if allow_admission:
        assert result.headers['X-Operation-Id']==follow_key
        receipt=result.json()['data']
        assert client.get('/v1/formal-leads/followup-operations/'+follow_key,headers=follow_headers).json()['data']==receipt
        assert client.post(followups,headers=follow_headers,json=payload).json()['data']==receipt
        assert client.post(followups,headers=follow_headers,json=dict(payload,priority='low')).json()['error']=='operation_conflict'
        next_headers=follow_headers | {'Idempotency-Key':key()}
        assert client.post(followups,headers=next_headers,json=payload).json()['error']=='revision_conflict'
        interim=client.get(followups,headers=headers)
        assert interim.headers['ETag']!=page.headers['ETag']
        assert len(interim.json()['data']['items'])==1
        next_headers['If-Match']=interim.headers['ETag']
        second=dict(payload,stage='new',priority='normal',next_followup_on=None)
        assert client.post(followups,headers=next_headers,json=second).status_code==201
        latest=client.get(followups,headers=headers,params={'limit':1}).json()['data']
        previous=client.get(followups,headers=headers,params={'limit':1,'offset':latest['next_offset']}).json()['data']
        assert latest['next_offset']==1 and latest['items'][0]['stage']=='new'
        assert previous['next_offset'] is None and previous['items'][0]['next_followup_on']=='2026-12-02'
        assert previous['items'][0]['priority']=='high' and previous['items'][0]['outcome']=='internal_review'


def test_crm01_expired_source_preserves_business_history_without_disclosing_fields(workflow, tmp_path):
    from verdantrock_crm.models import FollowupWrite, OpportunityWrite, ExportWrite
    actor, entity, now, obs, formal, review, crm, _, reopen = workflow
    review = review.model_copy(update={'crm_fields': ['name', 'registration_id']})
    formal.review_destination(actor, key(), review)
    lead = admit(formal, actor, entity)['id']
    link_key = key()
    link = crm.link(actor, link_key, LeadLinkWrite(lead_id=lead, confirmed=True, reason='isolated'))
    ident = link['value']['customer_id']
    manual = crm.write_customer(actor, key(), CustomerWrite(
        name='Independent fixture', country_code='SG', owner_id=actor.employee_id))
    follow_key = key()
    follow = crm.write_followup(actor, follow_key, FollowupWrite(
        customer_id=ident, content='Independent meeting', due_at=now[0]))
    opp = crm.write_opportunity(actor, key(), OpportunityWrite(
        customer_id=ident, title='Independent quotation', amount='21.30'))
    now[0] = review.expires_at
    crm = reopen(formal, CrmRepository(crm.repository.path, isolated_root=tmp_path))
    visible = crm.get_customer(actor, ident)
    assert visible['value']['source_status'] == 'restricted'
    assert obs['name'] not in str(visible) and obs['uen'] not in str(visible)
    assert 'evidence' not in visible['value']['provenance']
    assert crm.customers(actor, country_code='SG', text=obs['name'])['total'] == 0
    assert crm.customers(actor, country_code='SG', text=obs['uen'])['total'] == 0
    assert crm.customers(actor, country_code='SG')['total'] == 2
    assert crm.get_customer(actor, manual['id'])['value']['name'] == 'Independent fixture'
    assert crm.history(actor, ident)['total'] == 1
    assert crm.followups(actor, country_code='SG')['items'][0]['value'] == follow['value']
    assert crm.operation(actor, follow_key)['result'] == follow
    assert crm.opportunities(actor, country_code='SG')['items'][0]['id'] == opp['id']
    assert crm.get_opportunity(actor, opp['id'])['value'] == opp['value']
    assert crm.stats(actor, 'SG')['amounts_by_currency'] == {'SGD':'21.30'}
    assert crm.stats(actor, 'SG')['customers'] == 2
    assert crm.active_lead_customer(actor, lead) == ident
    assert not crm.links(actor, customer_id=ident)['items'][0]['value']['current_eligible']
    with pytest.raises(ValueError, match='source_ineligible'):
        crm.operation(actor, link_key)
    with pytest.raises(ValueError, match='source_ineligible'):
        crm.create_export(actor, key(), ExportWrite(kind='followups', country_code='SG'))
    crm.unlink(actor, key(), link['id'], link['revision'], UnlinkWrite(reason='isolated'))
    assert obs['name'] not in str(crm.get_customer(actor, ident))
    assert crm.active_lead_customer(actor, lead) is None
    formal.review_destination(actor, key(), review.model_copy(update={'expires_at':now[0]+timedelta(days=1)}))
    assert crm.get_customer(actor, ident)['value']['name'] == obs['name']
    assert crm.followups(actor, country_code='SG')['total'] == 1


def test_crm01_projection_narrows_fields_and_preserves_active_link(workflow):
    actor, entity, now, obs, formal, review, crm, *_ = workflow
    formal.review_destination(actor, key(), review.model_copy(update={'crm_fields':['name','registration_id']}))
    lead = admit(formal, actor, entity)['id']
    preview = crm.preview_link(actor, LeadLinkPreview(lead_id=lead))
    assert preview['country_code'] == 'SG'
    assert 'country_code' not in preview['permitted_prefills']
    link = crm.link(actor, key(), LeadLinkWrite(lead_id=lead, confirmed=True, reason='isolated'))
    ident = link['value']['customer_id']
    formal.review_destination(actor, key(), review.model_copy(update={'crm_fields':['name']}))
    value = crm.get_customer(actor, ident)['value']
    assert value['name'] == obs['name'] and value['registration_id'] == ''
    assert value['source_status'] == 'restricted'
    assert obs['uen'] not in str(crm.customers(actor, country_code='SG'))
    assert formal.get(actor, lead)['customer_id'] == ident
    with pytest.raises(ValueError, match='lead_already_linked'):
        crm.link(actor, key(), LeadLinkWrite(lead_id=lead, confirmed=True, reason='duplicate'))
    outsider = Principal(employee_id=key(), role='sales', countries=['SG'])
    assert crm.customers(outsider, country_code='SG')['total'] == 0
    with pytest.raises(ValueError, match='not_found'):
        crm.get_customer(outsider, ident)
    with pytest.raises(ValueError, match='scope_forbidden'):
        crm.get_customer(Principal(employee_id=key(),role='admin',countries=['CN']), ident)
