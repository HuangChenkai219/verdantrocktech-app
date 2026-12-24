from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
import sqlite3
import pytest
from pydantic import ValidationError


def actor(role='admin', countries=None):
    return SimpleNamespace(employee_id=str(uuid4()),role=role,countries=countries or ['SG'])


@pytest.fixture
def env(tmp_path):
    from verdantrock_crm.repository import CrmRepository
    from verdantrock_crm.service import CrmService
    user=actor(); sales=actor('sales'); readonly=actor('readonly'); other=actor('sales')
    employees=[dict(id=x.employee_id,value=dict(enabled=True,role=x.role,countries=x.countries,display_name=x.role)) for x in [user,sales,readonly,other]]
    permissions={'allowed':True}
    def projection(lead_id, principal, require_crm=True, purpose='crm'):
        if not permissions['allowed']: raise ValueError('source_rights_denied')
        return dict(eligible=True,country_code='SG',prefills=dict(name='Source company',registration_id='202600001A'),provenance=dict(source='isolated_fixture',rights_id='fixture-only'))
    repo=CrmRepository.create(tmp_path/'crm.sqlite',isolated_root=tmp_path)
    service=CrmService(repo,employee_directory=lambda principal:employees,lead_projection=projection)
    return service,repo,user,sales,readonly,other,permissions


def customer(env, **extra):
    from verdantrock_crm.models import CustomerWrite
    service,repo,user,*_=env
    return service.write_customer(user,str(uuid4()),CustomerWrite(name='Concrete customer',country_code='SG',owner_id=user.employee_id,**extra))


def test_customer_persists_atomic_receipt_history_and_optimistic_version(env):
    from verdantrock_crm.models import CustomerWrite
    service,repo,user,*_=env
    key=str(uuid4());body=CustomerWrite(name='A',country_code='SG',owner_id=user.employee_id)
    first=service.write_customer(user,key,body)
    assert service.write_customer(user,key,body)==first
    assert service.operation(user,key)['result']==first
    assert len(service.history(user,first['id'])['items'])==1
    with pytest.raises(ValueError,match='idempotency_conflict'):
        service.write_customer(user,key,body.model_copy(update={'name':'Other'}))
    with pytest.raises(ValueError,match='revision_conflict'):
        service.write_customer(user,str(uuid4()),body,first['id'],'stale')
    updated=service.write_customer(user,str(uuid4()),body.model_copy(update={'name':'Updated'}),first['id'],first['revision'])
    assert updated['revision']!=first['revision']
    assert service.get_customer(user,first['id'])['value']['name']=='Updated'
    assert service.operation(actor(),key) is None
    reopened=type(service)(type(repo)(repo.path,isolated_root=repo.path.parent),employee_directory=service.employee_directory)
    assert reopened.get_customer(user,first['id'])['value']['name']=='Updated'


def test_roles_scope_ownership_and_owner_directory_fail_closed(env):
    from verdantrock_crm.models import CustomerWrite
    service,repo,user,sales,readonly,other,_=env
    row=customer(env)
    with pytest.raises(ValueError,match='forbidden'): service.write_customer(readonly,str(uuid4()),CustomerWrite(name='No',country_code='SG',owner_id=user.employee_id))
    with pytest.raises(ValueError,match='forbidden'): service.get_customer(actor('researcher'),row['id'])
    with pytest.raises(ValueError,match='forbidden'): service.get_customer(actor(countries=['AU']),row['id'])
    with pytest.raises(ValueError,match='not_found'): service.get_customer(other,row['id'])
    with pytest.raises(ValueError,match='owner_invalid'): service.write_customer(user,str(uuid4()),CustomerWrite(name='No',country_code='SG',owner_id=str(uuid4())))
    assert service.customers(sales,country_code='SG')['total']==0


def test_contact_ids_and_manual_provenance_are_server_controlled(env):
    row=customer(env,contacts=[dict(name='A',email='a@example.com')])
    assert row['value']['contacts'][0]['id']
    assert row['value']['provenance']['kind']=='manual'
    from verdantrock_crm.models import CustomerWrite
    with pytest.raises(ValidationError): CustomerWrite(name='X',country_code='SG',owner_id=row['value']['owner_id'],provenance={'source':'bypass'})


def test_followup_and_opportunity_money_state_machine_and_stats(env):
    from verdantrock_crm.models import FollowupWrite,OpportunityWrite
    service,repo,user,*_=env;row=customer(env)
    followup=service.write_followup(user,str(uuid4()),FollowupWrite(customer_id=row['id'],content='Call buyer',due_at='2026-10-20T10:00:00+08:00'))
    assert service.followups(user,country_code='SG')['items'][0]['id']==followup['id']
    base=dict(customer_id=row['id'],title='Project',amount='123.45',currency='SGD',stage='qualified')
    opportunity=service.write_opportunity(user,str(uuid4()),OpportunityWrite(**base))
    with pytest.raises(ValueError,match='close_reason_required'):
        service.write_opportunity(user,str(uuid4()),OpportunityWrite(**dict(base,stage='won')),opportunity['id'],opportunity['revision'])
    won=service.write_opportunity(user,str(uuid4()),OpportunityWrite(**dict(base,stage='won',close_reason='Signed contract')),opportunity['id'],opportunity['revision'])
    with pytest.raises(ValueError,match='terminal_stage'):
        service.write_opportunity(user,str(uuid4()),OpportunityWrite(**base),won['id'],won['revision'])
    service.write_opportunity(user,str(uuid4()),OpportunityWrite(**dict(base,currency='USD')))
    assert service.stats(user,'SG')['amounts_by_currency']=={'SGD':'123.45','USD':'123.45'}
    assert service.get_opportunity(user,won['id'])['value']['stage']=='won'


@pytest.mark.parametrize('field,value',[('amount','-1'),('amount','NaN'),('amount','1.001'),('currency','xxx')])
def test_bounded_money_validation(field,value):
    from verdantrock_crm.models import OpportunityWrite
    with pytest.raises(ValidationError): OpportunityWrite(**dict(dict(customer_id=str(uuid4()),title='A',amount='1.00',currency='SGD'),**{field:value}))


def test_naive_followup_date_denied():
    from verdantrock_crm.models import FollowupWrite
    with pytest.raises(ValidationError): FollowupWrite(customer_id=str(uuid4()),content='Call',due_at='2026-10-20T10:00:00')


def test_link_preview_confirmation_uniqueness_unlink_and_stale_rights(env):
    from verdantrock_crm.models import LeadLinkWrite,LeadLinkPreview,UnlinkWrite
    service,repo,user,*rest=env;permissions=rest[-1]; lead=str(uuid4())
    preview=service.preview_link(user,LeadLinkPreview(lead_id=lead))
    assert preview['eligible'] and preview['permitted_prefills']['name']=='Source company'
    with pytest.raises(ValueError,match='confirmation_required'): service.link(user,str(uuid4()),LeadLinkWrite(lead_id=lead,confirmed=False,reason='review',owner_id=user.employee_id))
    row=service.link(user,str(uuid4()),LeadLinkWrite(lead_id=lead,confirmed=True,reason='Reviewed evidence',owner_id=user.employee_id))
    target=row['value']['customer_id']
    with pytest.raises(ValueError,match='lead_already_linked'): service.link(user,str(uuid4()),LeadLinkWrite(lead_id=lead,confirmed=True,reason='review',owner_id=user.employee_id))
    assert service.get_customer(user,target)['value']['provenance']['kind']=='lead_projection'
    permissions['allowed']=False
    with repo.connect() as db, pytest.raises(ValueError,match='source_rights_denied'):
        service._get(db,user,target,'customer')
    masked=service.get_customer(user,target)
    assert 'Source company' not in str(masked) and '202600001A' not in str(masked)
    permissions['allowed']=True
    unlinked=service.unlink(user,str(uuid4()),row['id'],row['revision'],UnlinkWrite(reason='Incorrect account'))
    assert unlinked['value']['active'] is False
    assert service.links(user,lead_id=lead)['items'][0]['value']['active'] is False
    permissions['allowed']=False
    with repo.connect() as db, pytest.raises(ValueError,match='source_rights_denied'):
        service._get(db,user,target,'customer')
    assert 'Source company' not in str(service.get_customer(user,target))


def test_default_source_port_denied_and_names_never_automerge(env):
    from verdantrock_crm.models import LeadLinkPreview
    service,repo,user,*_=env
    customer(env);service.lead_projection=None
    with pytest.raises(ValueError,match='source_projection_unavailable'): service.preview_link(user,LeadLinkPreview(lead_id=str(uuid4())))


def test_export_formula_safety_actor_receipts_and_download_rights(env):
    from verdantrock_crm.models import ExportWrite
    service,repo,user,sales,readonly,*_=env
    customer(env)
    from verdantrock_crm.models import CustomerWrite
    service.write_customer(user,str(uuid4()),CustomerWrite(name='=HYPERLINK("bad")',country_code='SG',owner_id=user.employee_id))
    export=service.create_export(user,str(uuid4()),ExportWrite(country_code='SG',kind='customers'))
    raw=service.download_export(user,export['id'])
    assert b"'=HYPERLINK" in raw
    assert service.get_export(user,export['id'])['value']['row_count']==2
    with pytest.raises(ValueError,match='forbidden'): service.create_export(readonly,str(uuid4()),ExportWrite(country_code='SG'))
    with pytest.raises(ValueError,match='not_found'): service.get_export(sales,export['id'])


def test_atomic_rollback_on_audit_failure(env):
    service,repo,user,*_=env
    with sqlite3.connect(repo.path) as con: con.execute("CREATE TRIGGER fail_audit BEFORE INSERT ON crm_audit BEGIN SELECT RAISE(ABORT, 'audit_failed'); END")
    with pytest.raises(sqlite3.IntegrityError): customer(env)
    assert service.customers(user,country_code='SG')['total']==0

def test_followup_ownership_and_communication_metadata(env):
    from verdantrock_crm.models import FollowupWrite,OpportunityWrite
    service,repo,user,sales,*_=env;row=customer(env)
    follow=service.write_followup(user,str(uuid4()),FollowupWrite(customer_id=row['id'],content='Meeting notes',due_at='2026-10-21T00:00:00Z',followed_at='2026-10-19T00:00:00Z',owner_id=user.employee_id,method='meeting',next_plan='Send quote',next_due_at='2026-10-22T00:00:00Z'))
    assert follow['value']['method']=='meeting' and follow['value']['next_plan']=='Send quote'
    opportunity=service.write_opportunity(user,str(uuid4()),OpportunityWrite(customer_id=row['id'],title='Deal',owner_id=user.employee_id))
    assert opportunity['value']['owner_id']==user.employee_id


def test_http_adapter_typed_bodies_etags_errors_and_receipts(env):
    from fastapi import FastAPI,Request
    from fastapi.responses import JSONResponse
    from fastapi.testclient import TestClient
    from verdantrock_leads.api.auth import ApiError
    from verdantrock_leads.api.crm_routes import install
    service,repo,user,*_=env; app=FastAPI();app.state.crm=service
    @app.exception_handler(ApiError)
    async def failed(request,error):return JSONResponse({'error':{'code':error.code}},status_code=error.status)
    def require(permission):return lambda:user
    def key_revision(request,needs_revision=True):
        if 'idempotency-key' not in request.headers:raise ApiError('idempotency_key_required',400)
        return request.headers['idempotency-key'],request.headers.get('if-match','').strip('"') or None
    install(app,require=require,ok=lambda request,data:{'api_version':'lead-http.v1','data':data,'request_id':'test'},key_revision=key_revision)
    with TestClient(app) as client:
        assert client.get('/v1/crm/schema').status_code==200
        assert client.post('/v1/crm/customers',json={'name':'X','owner_id':user.employee_id,'country_code':'SG','override_rights':True}).status_code==422
        key=str(uuid4());created=client.post('/v1/crm/customers',headers={'idempotency-key':key},json={'name':'X','owner_id':user.employee_id,'country_code':'SG'})
        assert created.status_code==201,created.text
        row=created.json()['data'];assert created.headers['etag']=='"'+row['revision']+'"'
        assert client.get('/v1/crm/operations/'+key).json()['data']['result']==row
        assert client.get('/v1/crm/customers/'+row['id']+'/history').json()['data']['total']==1
        assert client.put('/v1/crm/customers/'+row['id'],headers={'idempotency-key':str(uuid4()),'if-match':'wrong'},json={'name':'X','owner_id':user.employee_id,'country_code':'SG'}).status_code==409

def test_repository_rejects_hardlink_and_formal_data_descendant(env,tmp_path):
    from verdantrock_crm.repository import CrmRepository
    import os
    service,repo,*_=env;alias=tmp_path/'alias.sqlite';os.link(repo.path,alias)
    with pytest.raises(ValueError,match='unsafe_crm_path'): CrmRepository(repo.path,isolated_root=tmp_path)
    project=Path(__file__).resolve().parents[1]
    with pytest.raises(ValueError,match='isolated_crm_required'): CrmRepository.create(project/'data'/'d2-denied'/'crm.sqlite',isolated_root=project/'data'/'d2-denied')


def test_stats_distribution_and_stage_currency_amounts(env):
    from verdantrock_crm.models import OpportunityWrite
    service,repo,user,*_=env;row=customer(env,industry='Concrete')
    service.write_opportunity(user,str(uuid4()),OpportunityWrite(customer_id=row['id'],title='Deal',amount='10',currency='SGD',stage='qualified'))
    stats=service.stats(user,'SG')
    assert stats['classification_counts']=={'Concrete':1}
    assert stats['owner_counts']=={user.employee_id:1}
    assert stats['stage_amounts_by_currency']=={'qualified':{'SGD':'10.00'}}
    assert stats['stages']['won'] == 0


def test_source_permission_revocation_blocks_receipts_replay_and_csv(env):
    from verdantrock_crm.models import LeadLinkWrite,ExportWrite
    service,repo,user,*rest=env;permissions=rest[-1];key=str(uuid4());body=LeadLinkWrite(lead_id=str(uuid4()),owner_id=user.employee_id,confirmed=True,reason='Evidence checked')
    linked=service.link(user,key,body);export=service.create_export(user,str(uuid4()),ExportWrite(country_code='SG'))
    permissions['allowed']=False
    for operation in [lambda:service.operation(user,key),lambda:service.link(user,key,body),lambda:service.get_export(user,export['id']),lambda:service.download_export(user,export['id'])]:
        with pytest.raises(ValueError,match='source_rights_denied'):operation()


def test_manual_customer_survives_optional_source_link_revocation_and_owner_change(env):
    from verdantrock_crm.models import CustomerWrite,LeadLinkWrite
    service,repo,user,sales,readonly,other,permissions=env
    row=customer(env);linked=service.link(user,str(uuid4()),LeadLinkWrite(lead_id=str(uuid4()),customer_id=row['id'],confirmed=True,reason='Explicit link'))
    permissions['allowed']=False
    assert service.get_customer(user,row['id'])['value']['name']=='Concrete customer'
    permissions['allowed']=True
    service.write_customer(user,str(uuid4()),CustomerWrite(name='Concrete customer',country_code='SG',owner_id=sales.employee_id),row['id'],row['revision'])
    assert service.links(sales,customer_id=row['id'])['total']==1
    assert service.links(other,customer_id=row['id'])['total']==0


def test_blocked_preview_exposes_reason_only(env):
    from verdantrock_crm.models import LeadLinkPreview
    service,repo,user,*_=env
    service.lead_projection=lambda *args,**kwargs:dict(eligible=False,country_code='SG',blocked_reason='sales_not_approved',prefills={'name':'FORBIDDEN'})
    preview=service.preview_link(user,LeadLinkPreview(lead_id=str(uuid4())))
    assert preview['blocked_reasons']==['sales_not_approved'] and preview['permitted_prefills']=={}

def test_narrowed_source_field_rights_block_existing_snapshots(env):
    from verdantrock_crm.models import LeadLinkWrite,ExportWrite
    service,repo,user,*_=env
    linked=service.link(user,str(uuid4()),LeadLinkWrite(lead_id=str(uuid4()),confirmed=True,reason='Reviewed',owner_id=user.employee_id));target=linked['value']['customer_id']
    service.lead_projection=lambda *args,**kwargs:dict(eligible=True,country_code='SG',prefills={'name':'Source company'},provenance={})
    with repo.connect() as db, pytest.raises(ValueError,match='source_fields_denied'):
        service._get(db,user,target,'customer')
    projected=service.get_customer(user,target)
    assert '202600001A' not in str(projected) and projected['value']['name']=='Source company'


def test_download_receipt_is_idempotent_and_refuses_reused_key(env):
    from verdantrock_crm.models import ExportWrite
    service,repo,user,*_=env;customer(env);export=service.create_export(user,str(uuid4()),ExportWrite(country_code='SG'));key=str(uuid4())
    first=service.download_export(user,export['id'],key)
    assert service.download_export(user,export['id'],key)==first
    assert service.operation(user,key)['result']['id']==export['id']
    assert [row['action'] for row in service.history(user,export['id'])['items']].count('export.download')==1
    other=service.create_export(user,str(uuid4()),ExportWrite(country_code='SG'))
    with pytest.raises(ValueError,match='idempotency_conflict'):service.download_export(user,other['id'],key)


def test_link_http_requires_initial_if_match(env):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from fastapi.responses import JSONResponse
    from verdantrock_leads.api.auth import ApiError
    from verdantrock_leads.api.crm_routes import install
    service,repo,user,*_=env;app=FastAPI();app.state.crm=service
    @app.exception_handler(ApiError)
    async def failed(request,error):return JSONResponse({'error':{'code':error.code}},status_code=error.status)
    def keys(request,needs_revision=True):return request.headers['idempotency-key'],request.headers.get('if-match','').strip('"')
    install(app,require=lambda permission:lambda:user,ok=lambda request,data:{'api_version':'lead-http.v1','data':data,'request_id':'t'},key_revision=keys)
    body=dict(lead_id=str(uuid4()),confirmed=True,reason='Reviewed',owner_id=user.employee_id)
    with TestClient(app) as client:
        assert client.post('/v1/crm/lead-links',headers={'idempotency-key':str(uuid4())},json=body).status_code==428
        assert client.post('/v1/crm/lead-links',headers={'idempotency-key':str(uuid4()),'if-match':'"0"'},json=body).status_code==201

def test_customer_filters_are_applied_before_pagination(env):
    service,repo,user,*_=env
    customer(env,industry='Concrete',status='active');customer(env,industry='Cement',status='prospect')
    filtered=service.customers(user,country_code='SG',industry='Concrete',status='active',owner_id=user.employee_id,limit=1)
    assert filtered['total']==1 and filtered['next_offset'] is None
    assert filtered['items'][0]['value']['industry']=='Concrete'

def test_customer_reliable_identifier_is_global_country_scoped_and_name_is_not_identity(env):
    from verdantrock_crm.models import CustomerWrite
    service,repo,user,sales,*_=env
    first=customer(env,registration_id=' SG123 ')
    with pytest.raises(ValueError,match='duplicate_customer'):
        service.write_customer(sales,str(uuid4()),CustomerWrite(name='Other name',country_code='SG',owner_id=sales.employee_id,registration_id='sg123'))
    distinct=service.write_customer(user,str(uuid4()),CustomerWrite(name='Concrete customer',country_code='SG',owner_id=user.employee_id,registration_id='SG456'))
    assert distinct['id']!=first['id']
    unchanged=service.write_customer(user,str(uuid4()),CustomerWrite(name='Concrete customer',country_code='SG',owner_id=user.employee_id,registration_id='SG123'),first['id'],first['revision'])
    assert unchanged['id']==first['id']


def test_concurrent_customer_creates_cannot_duplicate_reliable_identifier(env):
    from concurrent.futures import ThreadPoolExecutor
    from verdantrock_crm.models import CustomerWrite
    service,repo,user,*_=env
    def create(index):
        try:return service.write_customer(user,str(uuid4()),CustomerWrite(name='A'+str(index),country_code='SG',owner_id=user.employee_id,registration_id='SAME-ID'))
        except ValueError as error:return str(error)
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(create,[1,2]))
    assert len([result for result in results if isinstance(result,dict)])==1
    assert results.count('duplicate_customer')==1
    assert service.customers(user,country_code='SG')['total']==1


def test_lead_conversion_intercepts_reliable_duplicate_and_can_explicitly_link_existing(env):
    from verdantrock_crm.models import LeadLinkWrite
    service,repo,user,*_=env
    existing=customer(env,registration_id='202600001A');lead=str(uuid4())
    with pytest.raises(ValueError,match='duplicate_customer'):
        service.link(user,str(uuid4()),LeadLinkWrite(lead_id=lead,confirmed=True,reason='Reviewed',owner_id=user.employee_id))
    assert service.customers(user,country_code='SG')['total']==1
    assert service.links(user,lead_id=lead)['total']==0
    linked=service.link(user,str(uuid4()),LeadLinkWrite(lead_id=lead,customer_id=existing['id'],confirmed=True,reason='Reliable identifier verified'))
    assert linked['value']['customer_id']==existing['id']

def test_child_owner_must_match_customer_and_transfer_cascades_atomically(env):
    from verdantrock_crm.models import CustomerWrite,FollowupWrite,OpportunityWrite,LeadLinkWrite
    service,repo,user,sales,*_=env;row=customer(env)
    for body,method in [(FollowupWrite(customer_id=row['id'],content='Call',due_at='2026-10-21T00:00:00Z',owner_id=sales.employee_id),service.write_followup),(OpportunityWrite(customer_id=row['id'],title='Deal',owner_id=sales.employee_id),service.write_opportunity)]:
        with pytest.raises(ValueError,match='owner_customer_mismatch'):method(user,str(uuid4()),body)
    follow=service.write_followup(user,str(uuid4()),FollowupWrite(customer_id=row['id'],content='Call',due_at='2026-10-21T00:00:00Z'))
    opportunity=service.write_opportunity(user,str(uuid4()),OpportunityWrite(customer_id=row['id'],title='Deal'))
    linked=service.link(user,str(uuid4()),LeadLinkWrite(lead_id=str(uuid4()),customer_id=row['id'],confirmed=True,reason='Reviewed'))
    transfer=service.write_customer(user,str(uuid4()),CustomerWrite(name='Concrete customer',country_code='SG',owner_id=sales.employee_id),row['id'],row['revision'])
    assert service.get_customer(sales,row['id'])['revision']==transfer['revision']
    owned_follow=service.followups(sales,country_code='SG')['items'][0]
    owned_opportunity=service.get_opportunity(sales,opportunity['id'])
    current_link=service.links(sales,customer_id=row['id'])['items'][0]
    for old,current in [(follow,owned_follow),(opportunity,owned_opportunity),(linked,current_link)]:
        assert current['revision']!=old['revision'] and current['value']['owner_id']==sales.employee_id
        assert service.history(user,current['id'])['items'][0]['action']=='owner.transfer'
    assert service.stats(sales,'SG')['followups']==1
    assert service.stats(sales,'SG')['opportunities']==1
    with pytest.raises(ValueError,match='not_found'):service.get_opportunity(actor('sales'),opportunity['id'])


def test_old_sales_owner_loses_customer_and_children_after_transfer(env):
    from verdantrock_crm.models import CustomerWrite,FollowupWrite,OpportunityWrite
    service,repo,admin,old,readonly,new,*_=env
    customer_row=service.write_customer(admin,str(uuid4()),CustomerWrite(name='A',country_code='SG',owner_id=old.employee_id))
    follow=service.write_followup(admin,str(uuid4()),FollowupWrite(customer_id=customer_row['id'],content='Call',due_at='2026-10-21T00:00:00Z'))
    opportunity=service.write_opportunity(admin,str(uuid4()),OpportunityWrite(customer_id=customer_row['id'],title='Deal'))
    service.write_customer(admin,str(uuid4()),CustomerWrite(name='A',country_code='SG',owner_id=new.employee_id),customer_row['id'],customer_row['revision'])
    assert service.stats(old,'SG')['customers']==0 and service.stats(old,'SG')['opportunities']==0
    assert service.stats(new,'SG')['customers']==1 and service.stats(new,'SG')['opportunities']==1
    assert service.followups(old,country_code='SG')['total']==0
    assert service.followups(new,country_code='SG')['items'][0]['value']['owner_id']==new.employee_id
    with pytest.raises(ValueError,match='not_found'):service.get_customer(old,customer_row['id'])
    with pytest.raises(ValueError,match='not_found'):service.get_opportunity(old,opportunity['id'])

def test_export_byte_budget_rejects_completed_artifact_native_cannot_save(env):
    from verdantrock_crm.models import FollowupWrite,ExportWrite
    service,repo,user,*_=env;row=customer(env)
    for index in range(36):service.write_followup(user,str(uuid4()),FollowupWrite(customer_id=row['id'],content='中'*5000,due_at='2026-10-21T00:00:00Z'))
    with pytest.raises(ValueError,match='export_scope_too_large'):service.create_export(user,str(uuid4()),ExportWrite(country_code='SG',kind='followups'))
    assert service.exports(user,country_code='SG')['total']==0

def test_crm_pages_fit_native_response_budget_and_resume_without_gaps(env):
    from verdantrock_crm.models import FollowupWrite
    from verdantrock_crm.service import encoded,page
    service,repo,user,*_=env;row=customer(env)
    for index in range(36):service.write_followup(user,str(uuid4()),FollowupWrite(customer_id=row['id'],content='中'*5000,due_at='2026-10-21T00:00:00Z'))
    first=service.followups(user,country_code='SG',limit=50)
    assert len(encoded(first).encode('utf8'))<524288
    assert first['next_offset']==len(first['items'])<first['total']==36
    second=service.followups(user,country_code='SG',limit=50,offset=first['next_offset'])
    assert len(first['items'])+len(second['items'])==36
    assert not {item['id'] for item in first['items']}&{item['id'] for item in second['items']}
    with pytest.raises(ValueError,match='response_scope_too_large'):page([{'huge':'A'*400000}])


def test_duplicate_preview_is_bounded_and_explicitly_partial(env):
    from verdantrock_crm.models import CustomerWrite,LeadLinkPreview
    service,repo,user,*_=env
    for index in range(51):service.write_customer(user,str(uuid4()),CustomerWrite(name='Source company',country_code='SG',owner_id=user.employee_id))
    preview=service.preview_link(user,LeadLinkPreview(lead_id=str(uuid4())))
    assert len(preview['duplicate_candidates']['name_only'])==50
    assert preview['duplicate_candidates']['partial'] is True

def test_customer_transfer_rolls_back_parent_children_and_receipt_on_cascade_audit_failure(env):
    from verdantrock_crm.models import CustomerWrite,OpportunityWrite
    service,repo,user,sales,*_=env;row=customer(env)
    opportunity=service.write_opportunity(user,str(uuid4()),OpportunityWrite(customer_id=row['id'],title='Deal'))
    with sqlite3.connect(repo.path) as con:
        con.execute("CREATE TRIGGER fail_transfer BEFORE INSERT ON crm_audit WHEN NEW.action='owner.transfer' BEGIN SELECT RAISE(ABORT,'cascade_audit_failed'); END")
    key=str(uuid4())
    with pytest.raises(sqlite3.IntegrityError,match='cascade_audit_failed'):
        service.write_customer(user,key,CustomerWrite(name='Concrete customer',country_code='SG',owner_id=sales.employee_id),row['id'],row['revision'])
    assert service.get_customer(user,row['id'])['revision']==row['revision']
    assert service.get_opportunity(user,opportunity['id'])['revision']==opportunity['revision']
    assert service.operation(user,key) is None

def test_existing_customer_link_rejects_conflicting_reliable_identifiers(env):
    from verdantrock_crm.models import LeadLinkWrite
    service,repo,user,*_=env
    target=customer(env,registration_id='DIFFERENT-ID');key=str(uuid4());lead=str(uuid4())
    with pytest.raises(ValueError,match='identity_conflict'):
        service.link(user,key,LeadLinkWrite(lead_id=lead,customer_id=target['id'],confirmed=True,reason='Confirmed despite mismatch'))
    assert service.get_customer(user,target['id'])['revision']==target['revision']
    assert service.links(user,lead_id=lead)['total']==0 and service.operation(user,key) is None
    assert service.customers(user,country_code='SG')['total']==1


def test_existing_customer_link_cannot_bypass_a_different_reliable_match(env):
    from verdantrock_crm.models import LeadLinkWrite
    service,repo,user,*_=env
    matched=customer(env,registration_id='202600001A');blank=customer(env);lead=str(uuid4());key=str(uuid4())
    with pytest.raises(ValueError,match='identity_conflict'):
        service.link(user,key,LeadLinkWrite(lead_id=lead,customer_id=blank['id'],confirmed=True,reason='Choose blank other customer'))
    assert service.links(user,lead_id=lead)['total']==0 and service.operation(user,key) is None
    assert service.get_customer(user,blank['id'])['revision']==blank['revision']
    linked=service.link(user,str(uuid4()),LeadLinkWrite(lead_id=lead,customer_id=matched['id'],confirmed=True,reason='Reliable match reviewed'))
    assert linked['value']['customer_id']==matched['id']


def test_crm01_unavailable_and_changed_fields_never_leak_through_filters_or_history(env):
    from verdantrock_crm.models import LeadLinkWrite, FollowupWrite, OpportunityWrite
    from datetime import datetime, timezone
    service, repo, user, _, readonly, other, _ = env
    lead = str(uuid4())
    origin = dict(name='Restricted fixture',registration_id='REG-FIXTURE',industry='Original mix',
                  address='Hidden fixture street',website='https://fixture.invalid')
    projection = dict(eligible=True,country_code='SG',enterprise_id=str(uuid4()),prefills=origin,
                      provenance={'reference':'fixture-metadata'})
    service.lead_projection = lambda *args, **kwargs: projection
    linked = service.link(user,str(uuid4()),LeadLinkWrite(lead_id=lead,confirmed=True,reason='Fixture review'))
    cid = linked['value']['customer_id']
    independent = customer(env,industry='Independent')
    service.write_followup(user,str(uuid4()),FollowupWrite(customer_id=cid,content='Independent call',
                                                              due_at=datetime.now(timezone.utc)))
    opp = service.write_opportunity(user,str(uuid4()),OpportunityWrite(customer_id=cid,title='Independent deal'))
    projection['prefills'] = dict(name=origin['name'],industry='New mix')
    restricted = service.get_customer(readonly,cid)['value']
    assert restricted['name']==origin['name'] and restricted['industry']==restricted['website']==restricted['address']==''
    assert service.customers(user,country_code='SG',industry='Original mix')['total']==0
    assert set(service.stats(user,'SG')['classification_counts'])=={'资料待核','Independent'}
    def outage(*args, **kwargs):
        raise TimeoutError('temporary')
    service.lead_projection = outage
    safe = service.get_customer(user,cid)['value']
    assert safe['source_status']=='unavailable'
    records = service.customers(user,country_code='SG')
    assert records['total']==2 and independent['value']['name'] in str(records)
    assert not any(field in str(records) for field in origin.values())
    assert service.stats(user,'SG')['followups']==1
    assert service.history(user,opp['id'])['total']==1
    assert service.followups(other,country_code='SG')['total']==0
    assert service.opportunities(other,country_code='SG')['total']==0
    with pytest.raises(ValueError,match='not_found'):
        service.history(other,cid)
    assert service.links(user,customer_id=cid)['items'][0]['value']['source_status']=='unavailable'
    with repo.connect() as con:
        assert repo.get(con,cid)['value']['name']==origin['name']


def test_crm01_dashboard_counts_full_authorized_population_and_first_creation(env):
    from datetime import datetime, timedelta
    from verdantrock_crm.models import CustomerWrite
    service, repo, user, sales, readonly, other, _ = env
    first = customer(env,status='active')
    customer(env,status='inactive')
    service.write_customer(user,str(uuid4()),CustomerWrite(
        name='Assigned fixture',country_code='SG',owner_id=sales.employee_id))
    with repo.connect(True) as db:
        db.execute('UPDATE crm_objects SET created_at=? WHERE id=?',
                   ((datetime.now().astimezone()-timedelta(days=31)).isoformat(),first['id']))
    total=service.stats(readonly,'SG')
    assert total['status_counts']=={'prospect':1,'active':1,'inactive':1}
    assert len(total['customer_days'])==30 and sum(day['count'] for day in total['customer_days'])==2
    assert total['customer_days'][-1]['date']==datetime.now().astimezone().date().isoformat()
    assert service.stats(sales,'SG')['status_counts']=={'prospect':1,'active':0,'inactive':0}
    assert sum(day['count'] for day in service.stats(other,'SG')['customer_days'])==0
    with repo.connect(True) as db:
        db.execute('UPDATE crm_objects SET created_at=? WHERE id=?',('unknown',first['id']))
    assert service.stats(user,'SG')['customer_days'] is None
    assert service.stats(user,'SG')['customers']==3
