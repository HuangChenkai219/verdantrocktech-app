"""M3 transport tests. Every mutation targets temporary databases, never providers."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import secrets

import pytest
from fastapi.testclient import TestClient

from test_m1_application import stores, permission, evidence
from verdantrock_leads.lead_collection.service import LeadCollectionService
from verdantrock_leads.lead_collection.contracts import LeadQuery
from verdantrock_leads.worker.service import WorkerService
from verdantrock_leads.worker.runtime import Worker


@pytest.fixture
def api(stores, tmp_path):
    from verdantrock_leads.api import create_app
    from verdantrock_leads.api.auth import DevelopmentIdentity, Principal
    from verdantrock_leads.api.contracts import ApiSettings
    lead = LeadCollectionService(stores['database'], stores['osm_database'], allow_writes=True)
    worker = WorkerService.create(tmp_path/'api-worker.sqlite3')
    tokens = {role: secrets.token_urlsafe(32) for role in ['admin','researcher','sales','readonly']}
    identities = [DevelopmentIdentity(token_sha256=hashlib.sha256(token.encode()).hexdigest(),
        principal=Principal(employee_id='fixture-'+role, role=role, countries=['SG']),
        expires_at=datetime.now(timezone.utc)+timedelta(hours=1)) for role,token in tokens.items()]
    settings = ApiSettings(mode='development', isolated_root=tmp_path, database=stores['database'],
        osm_database=stores['osm_database'], worker_database=worker.path)
    app = create_app(settings, identities=identities)
    return dict(app=app, client=TestClient(app, raise_server_exceptions=False), lead=lead, worker=worker,
        tokens=tokens, settings=settings, identities=identities, stores=stores)


def headers(api, role='admin', key=None, revision=None):
    value = {'Authorization':'Bearer '+api['tokens'][role]}
    if key: value['Idempotency-Key']=key
    if revision is not None: value['If-Match']='"'+str(revision)+'"'
    return value


def spec():
    return dict(scope=dict(country_code='SG',region='sg_west_tile8',
        industries=['ready_mix_concrete_manufacturer'], purposes=['registry_identity'],providers=['fixture']),
        provider='fixture',handler='offline_fixture',schedule=dict(timezone='Asia/Singapore',
        local_time='09:00:00',anchor_date='2026-10-15'))


def test_health_openapi_and_production_auth_fail_closed(api):
    from verdantrock_leads.api import create_app
    from verdantrock_leads.api.contracts import ApiSettings
    c=api['client']
    assert c.get('/v1/health').json()['data']['real_network_enabled'] is False
    schema=c.get('/openapi.json').json()
    assert '/v1/leads' in schema['paths'] and 'BearerAuth' in schema['components']['securitySchemes']
    assert c.get('/v1/leads').status_code==401
    prod=TestClient(create_app(ApiSettings(), identities=api['identities']))
    assert prod.get('/v1/leads',headers=headers(api)).status_code==503


def test_server_identity_not_client_claim_and_expired_tokens(api):
    c=api['client']
    assert c.get('/v1/leads',headers={'X-Role':'admin','X-Employee':'fixture-admin'}).status_code==401
    assert c.get('/v1/leads',headers={'Authorization':'Bearer invalid','X-Role':'admin'}).status_code==401
    for identity in api['identities']: identity.expires_at=datetime.now(timezone.utc)-timedelta(seconds=1)
    assert c.get('/v1/leads',headers=headers(api)).status_code==401


def test_leads_filters_projection_pagination_detail_evidence(api):
    c=api['client'];h=headers(api,'readonly')
    r=c.get('/v1/leads?country_code=SG&provider=sg_acra&sort_order=desc&limit=1',headers=h)
    assert r.status_code==200
    page=r.json()['data']; row=page['items'][0]
    assert page['total']==1 and row['fields']['company_name']
    assert row['registration'] is None  # Current field grant covers name, not all raw registry columns.
    assert row['confirmations']['production']=='unknown' and row['geometry'] is None
    assert 'company_name' in row['allowed_fields'] and row['map_display']=='blocked'
    identity=row['id']
    assert c.get('/v1/leads/'+identity,headers=h).headers['etag']=='"0"'
    ev=c.get('/v1/leads/'+identity+'/evidence',headers=h).json()['data']
    assert ev['fields']==row['fields'] and 'dto_json' not in json.dumps(ev)
    assert c.get('/v1/leads?text=NONEXISTENT',headers=h).json()['data']['items']==[]
    assert c.get('/v1/leads?offset=1',headers=h).json()['data']['items']==[]
    assert c.get('/v1/leads/00000000-0000-0000-0000-000000000000',headers=h).status_code==404


def test_revoked_field_rights_apply_to_detail_and_evidence(api):
    # Narrow current ceiling, without changing any stored grant.
    service=api['app'].state.leads
    service.registry.config.rights.commercial_internal='denied'
    rows=api['client'].get('/v1/leads',headers=headers(api)).json()['data']['items']
    assert rows[0]['fields']=={} and rows[0]['industries']==[]
    assert api['client'].get('/v1/leads/'+rows[0]['id']+'/evidence',headers=headers(api)).json()['data']['fields']=={}


def test_map_api_never_promotes_odbl_review_right_to_display_right(api):
    c=api['client'];h=headers(api)
    r=c.get('/v1/map/places',headers=h)
    assert r.status_code==200
    row=r.json()['data']['items'][0]
    assert row['geometry'] is None and row['address'] is None and row['address_type']=='unknown'
    assert row['coordinate_accuracy']=='unknown' and row['allowed_fields']==[]
    assert row['fields']=={} and row['map_display']=='blocked' and row['source_record_id'] is None
    assert 'OpenStreetMap contributors' in row['attribution']
    assert '103.76' not in r.text and 'SYNTHETIC CONCRETE' not in r.text
    assert c.get('/v1/map/places?text=SYNTHETIC',headers=h).status_code==403


def test_review_requires_permission_revision_key_and_server_actor(api):
    c=api['client'];id=api['stores']['candidate_id'];url='/v1/reviews/registrations/'+id
    body=dict(action='defer',dimension='industry',reason='Isolated review awaiting evidence')
    assert c.post(url,json=body,headers=headers(api,'sales','a','0')).status_code==403
    assert c.post(url,json=body,headers=headers(api,'researcher')).status_code==428
    assert c.post(url,json={**body,'actor':'spoofed'},headers=headers(api,'researcher','a','0')).status_code==422
    h=headers(api,'researcher','review-one','0')
    a=c.post(url,json=body,headers=h);assert a.status_code==200
    assert c.post(url,json=body,headers=h).json()['data']['replayed']
    assert c.post(url,json={**body,'reason':'changed'},headers=h).status_code==409
    assert c.post(url,json=body,headers=headers(api,'researcher','new','0')).status_code==409
    audit=c.get('/v1/reviews/registrations/'+id+'/history',headers=headers(api)).json()['data']
    assert audit['items'][0]['actor']=='fixture-researcher'
    undo=c.post(url,json={**body,'action':'undo'},headers=headers(api,'researcher','undo',a.json()['data']['revision']))
    assert undo.status_code==200
    assert c.get('/v1/reviews',headers=headers(api)).status_code==200


def test_relationship_confirm_undo_and_map_link_are_reference_only(api):
    service=api['lead'];place=service.query(LeadQuery(kind='map_place')).items[0]
    relation=service.propose_relationship(api['stores']['candidate_id'],place.id,permission())
    c=api['client'];url='/v1/reviews/relationships/'+relation['relationship_id']
    payload=dict(action='confirm',reason='Independent isolated evidence reviewed',evidence=evidence(relation).model_dump(mode='json'))
    r=c.post(url,json=payload,headers=headers(api,'researcher','link','0'));assert r.status_code==200
    assert c.post(url,json=payload,headers=headers(api,'researcher','link','0')).json()['data']['replayed']
    identity=service.query(LeadQuery(provider='sg_acra')).items[0].id
    linked=c.get('/v1/leads/'+identity+'/places',headers=headers(api)).json()['data']['items']
    assert linked[0]['relationship_status']=='confirmed' and linked[0]['geometry'] is None
    assert c.get('/v1/relationships',headers=headers(api)).json()['data']['items'][0]['history'][0]['actor']=='fixture-researcher'
    assert c.post(url,json=dict(action='undo',reason='Correct isolated action'),headers=headers(api,'researcher','undo-link',r.json()['data']['revision'])).status_code==200


def test_worker_commands_persist_idempotency_and_concurrency(api):
    c=api['client'];url='/v1/worker/plans';h=headers(api,key='create')
    r=c.post(url,json=spec(),headers=h);assert r.status_code==201
    p=r.json()['data'];identity=p['plan_id']
    assert c.post(url,json=spec(),headers=h).json()['data']['plan_id']==identity
    assert c.post(url,json={**spec(),'fixture_steps':4},headers=h).status_code==409
    # Recreate app: replay is persisted, not an in-process dictionary.
    from verdantrock_leads.api import create_app
    second=TestClient(create_app(api['settings'],identities=api['identities']))
    assert second.post(url,json=spec(),headers=h).json()['data']['plan_id']==identity
    u=url+'/'+identity
    r=c.put(u,json={**spec(),'fixture_steps':4},headers=headers(api,key='update',revision=p['revision']))
    assert r.status_code==200 and r.json()['data']['revision']!=p['revision']
    assert c.post(u+'/enable',json={},headers=headers(api,key='enable-stale',revision=p['revision'])).status_code==409
    new=r.json()['data']['revision']
    enabled=c.post(u+'/enable',json={},headers=headers(api,key='enable',revision=new));assert enabled.status_code==200
    assert c.post(u+'/pause',json={},headers=headers(api,key='pause',revision=enabled.json()['data']['revision'])).status_code==200
    assert c.get(url,headers=headers(api,'readonly')).status_code==403


def test_real_provider_paths_and_auth_grant_escalation_blocked(api):
    c=api['client'];p=spec()
    p.update(handler='provider',provider='google_places');p['scope']['providers']=['google_places']
    assert c.post('/v1/worker/plans',json=p,headers=headers(api,key='real')).status_code==403
    assert c.post('/v1/worker/plans',json={**spec(),'source_database':'data/leads.sqlite3'},headers=headers(api,key='path')).status_code==422
    assert c.post('/v1/worker/authorizations',json={},headers=headers(api,key='grant')).status_code in {404,405}
    assert api['worker'].budget()['requests']==0


def test_trigger_is_202_not_success_and_no_tokens_exposed(api):
    c=api['client']
    p=c.post('/v1/worker/plans',json=spec(),headers=headers(api,key='p')).json()['data']
    u='/v1/worker/plans/'+p['plan_id']
    p=c.post(u+'/enable',json={},headers=headers(api,key='en',revision=p['revision'])).json()['data']
    r=c.post(u+'/trigger',json={},headers=headers(api,key='run',revision=p['revision']))
    assert r.status_code==202 and r.json()['data']['status']=='queued'
    identity=r.json()['data']['execution_id']
    assert c.post(u+'/trigger',json={},headers=headers(api,key='run',revision=p['revision'])).json()['data']['execution_id']==identity
    Worker(api['worker']).run_once()
    blocked=c.get('/v1/worker/runs/'+identity,headers=headers(api)).json()['data']
    assert blocked['status']=='blocked' and blocked['error_code']=='authorization_missing'
    raw=json.dumps(blocked)
    assert not any(s in raw for s in ['lease_token','lease_owner','lease_until','source_database','osm_database','spec_json'])
    assert c.get('/v1/worker/history',headers=headers(api)).status_code==200
    assert c.get('/v1/worker/logs',headers=headers(api)).status_code==200
    assert c.get('/v1/worker/budget',headers=headers(api,'researcher')).status_code==403


def test_bad_input_and_unhandled_errors_never_echo_input(api, monkeypatch):
    c=api['client'];secret='DO_NOT_LOG_SECRET_EXAMPLE'
    r=c.post('/v1/worker/plans',json={**spec(),'secret':secret},headers=headers(api,key='invalid'))
    assert r.status_code==422 and secret not in r.text
    assert 'secret' not in r.text  # Unknown client field paths are not trusted diagnostics.
    monkeypatch.setattr(api['app'].state.leads,'query',lambda *a,**k:(_ for _ in ()).throw(RuntimeError(secret)))
    r=c.get('/v1/leads',headers=headers(api))
    assert r.status_code==500 and secret not in r.text and r.json()['error']['code']=='internal_error'
    assert r.headers['cache-control']=='no-store'


def test_body_limit_remote_host_and_country_scope(api):
    c=api['client']
    assert c.post('/v1/worker/plans',content='x'*70000,headers={**headers(api),'Content-Type':'application/json'}).status_code==413
    remote=TestClient(api['app'],client=('192.0.2.1',1234))
    assert remote.get('/v1/leads',headers=headers(api)).status_code==403
    assert c.get('/v1/leads?country_code=MY',headers=headers(api)).status_code==403


def test_concurrent_http_commands_commit_once_and_reject_stale_writer(api):
    c=api['client'];h=headers(api,key='concurrent-create')
    with ThreadPoolExecutor(4) as pool:
        results=list(pool.map(lambda _: c.post('/v1/worker/plans',json=spec(),headers=h),range(4)))
    assert {r.status_code for r in results}=={201}
    p=results[0].json()['data'];assert len({r.json()['data']['plan_id'] for r in results})==1
    url='/v1/worker/plans/'+p['plan_id']
    with ThreadPoolExecutor(2) as pool:
        results=list(pool.map(lambda i:c.put(url,json={**spec(),'fixture_steps':i+4},
            headers=headers(api,key='writer-'+str(i),revision=p['revision'])),range(2)))
    assert sorted(r.status_code for r in results)==[200,409]


def test_registration_undo_cannot_hide_sales_dimension(api):
    c=api['client'];id=api['stores']['candidate_id'];url='/v1/reviews/registrations/'+id
    r=c.post(url,json=dict(action='defer',dimension='sales',reason='Administrator isolated sales review'),
        headers=headers(api,key='sales-review',revision='0'))
    assert r.status_code==200
    r=c.post(url,json=dict(action='undo',dimension='industry',reason='Attempt to undo another dimension'),
        headers=headers(api,'researcher','hidden-sales',r.json()['data']['revision']))
    assert r.status_code==422


def test_worker_enabled_toggle_has_no_aba_revision(api):
    c=api['client'];p=c.post('/v1/worker/plans',json=spec(),headers=headers(api,key='toggle')).json()['data']
    url='/v1/worker/plans/'+p['plan_id'];old=p['revision']
    for action in ['enable','pause']:
        p=c.post(url+'/'+action,json={},headers=headers(api,key=action,revision=p['revision'])).json()['data']
    assert p['revision']!=old


def test_isolated_worker_completion_waiting_resume_cancel_and_lease_redaction(api):
    from verdantrock_leads.worker.contracts import StandingAuthorization
    c=api['client'];s=api['worker']
    p=c.post('/v1/worker/plans',json=spec(),headers=headers(api,key='fixture')).json()['data']
    now=datetime.now(timezone.utc)
    grant=s.install_authorization(StandingAuthorization(authority_id=s.authority_id,scope_hash=p['scope_hash'],
        valid_from=now-timedelta(seconds=10),valid_until=now+timedelta(hours=1),minimum_interval_seconds=1,
        maximum_runs=5,maximum_requests=0,maximum_requests_per_run=0,maximum_requests_per_day=0,
        maximum_cost_microusd=0,license_version='fixture-v1',actor='ISOLATED FIXTURE',reference='Test fixture authorization only'))
    s.bind_authorization(p['plan_id'],grant['authorization_id'])
    u='/v1/worker/plans/'+p['plan_id']
    p=c.get(u,headers=headers(api)).json()['data']
    p=c.post(u+'/enable',json={},headers=headers(api,key='enable-fixture',revision=p['revision'])).json()['data']
    r=c.post(u+'/trigger',json={},headers=headers(api,key='completed-fixture',revision=p['revision'])).json()['data']
    claimed=s.claim('fixture-worker')
    waiting=s.finish(r['execution_id'],claimed['lease_token'],'waiting','waiting')
    r=c.get('/v1/worker/runs/'+r['execution_id'],headers=headers(api)).json()['data']
    assert r['status']=='waiting'
    r=c.post('/v1/worker/runs/'+r['execution_id']+'/resume',json={},
        headers=headers(api,key='resume-fixture',revision=r['revision'])).json()['data']
    Worker(s).run_once()
    completed=c.get('/v1/worker/runs/'+r['execution_id'],headers=headers(api)).json()['data']
    assert completed['status']=='completed' and completed['receipt']['synthetic']
    r=c.post(u+'/trigger',json={},headers=headers(api,key='cancel-fixture',revision=p['revision'])).json()['data']
    r=c.post('/v1/worker/runs/'+r['execution_id']+'/cancel',json={},
        headers=headers(api,key='cancel',revision=r['revision']))
    assert r.status_code==200 and r.json()['data']['status']=='cancelled'
    assert c.get('/v1/worker/authorizations/'+grant['authorization_id'],headers=headers(api)).status_code==200
    assert 'lease_token' not in c.get('/v1/worker/history',headers=headers(api)).text


def test_startup_rejects_formal_and_alias_input_paths(api,tmp_path):
    from verdantrock_leads.api import create_app
    from verdantrock_leads.api.contracts import ApiSettings
    with pytest.raises(ValueError,match='protected_database'):
        create_app(ApiSettings(mode='development',isolated_root=Path.cwd(),database=Path('data/leads.sqlite3'),
            osm_database=Path('data/osm_leads.sqlite3'),worker_database=api['worker'].path))
    escaped=api['settings'].model_copy(update={'database':Path('data/leads.sqlite3')})
    with pytest.raises(ValueError,match='isolated_database_required'):
        create_app(escaped)


def test_cli_can_export_offline_schema_without_opening_databases(tmp_path):
    from verdantrock_leads.api.__main__ import main
    target=tmp_path/'openapi.json'
    assert main(['schema','--output',str(target)])==0
    schema=json.loads(target.read_text(encoding='utf-8'))
    assert schema['openapi'].startswith('3.')
    parameters=schema['paths']['/v1/worker/plans/{id}/trigger']['post']['parameters']
    assert {'Idempotency-Key','If-Match'} <= {p['name'] for p in parameters}
    assert main(['schema','--output',str(target)])==2


def test_unknown_and_duplicate_query_parameters_are_rejected(api):
    c=api['client'];h=headers(api)
    assert c.get('/v1/map/places?country_code=MY&include_raw=true',headers=h).status_code==422
    assert c.get('/v1/leads?country_code=SG&country_code=MY',headers=h).status_code==422


def test_task_list_pagination_traverses_beyond_first_service_page(api):
    from verdantrock_leads.worker.contracts import TaskSpec
    for _ in range(101):
        api['worker'].create_plan(TaskSpec.model_validate(spec()))
    r=api['client'].get('/v1/worker/plans?limit=1&offset=100',headers=headers(api))
    assert r.status_code==200 and r.json()['data']['total']==101
    assert len(r.json()['data']['items'])==1


def test_inaccessible_legacy_relation_does_not_hide_other_reviews(api, monkeypatch):
    from uuid import uuid4
    hidden = str(uuid4())
    monkeypatch.setattr(api['app'].state.leads, 'relationships', lambda: [{'candidate_id': hidden}])
    for endpoint in ('reviews','relationships'):
        response=api['client'].get('/v1/'+endpoint, headers=headers(api))
        assert response.status_code==200
        assert response.json()['data']['partial'] is True
        assert response.json()['data']['total'] is None
        assert hidden not in response.text


def test_log_cursor_stops_on_last_event_and_legacy_budget_uses_visible_scope(api):
    from verdantrock_leads.worker.contracts import TaskSpec
    worker = api['worker']
    plan = worker.create_plan(TaskSpec.model_validate(spec()), enabled=True)
    for index in range(2):
        worker.trigger(plan['plan_id'], f'log-page-{index}')
    client = api['client']
    def page(after):
        response = client.get('/v1/worker/logs', params={'limit': 1, 'after_id': after}, headers=headers(api))
        assert response.status_code == 200
        return response.json()['data']
    cursor = 0
    events = worker.logs()
    assert len(events) >= 2
    for idx, event in enumerate(events):
        data = page(cursor)
        cursor = event['id']
        assert [r['id'] for r in data['items']] == [cursor]
        assert data['next_after_id'] == (cursor if idx + 1 < len(events) else None)
        assert data['partial'] == (idx + 1 < len(events))
    for dimension, key in [('provider', 'fixture'), ('country', 'SG')]:
        result = client.get('/v1/worker/desktop-budget', params={'dimension': dimension, 'key': key}, headers=headers(api))
        assert result.status_code == 200
        assert result.json()['data']['schema'] == 'worker-budget-legacy-desktop.v1'
    denied = client.get('/v1/worker/desktop-budget', params={'dimension':'country','key':'MY'}, headers=headers(api))
    assert denied.status_code == 403


def test_worker_log_country_scope_and_private_apis_are_not_exposed(api):
    from verdantrock_leads.worker.contracts import TaskSpec
    data=spec();data['scope']['country_code']='MY'
    plan=api['worker'].create_plan(TaskSpec.model_validate(data),enabled=True)
    run=api['worker'].trigger(plan['plan_id'],'outside-country')
    r=api['client'].get('/v1/worker/logs',headers=headers(api))
    assert r.status_code==200 and run['execution_id'] not in r.text
    for path in ['claim','ledger','heartbeat','recover','bind','authorize-fixture']:
        assert api['client'].post('/v1/worker/'+path,json={},headers=headers(api,key='forbidden')).status_code in {404,405}
