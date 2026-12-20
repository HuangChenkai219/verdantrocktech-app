import sys
from pathlib import Path
from threading import Event
from uuid import uuid4
import pytest
from test_sg_bca_bulk import row, page
from test_sg_bca_leads import NOW
from verdantrock_leads.lead_collection import sg_bca_leads as leads

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from dev_sg_bca_oneclick import Task, classify


def test_collection_parameters_limit_fetch_before_dispatch():
    from dev_sg_bca_scale import pages
    requested=[]
    list(pages(lambda cursor: requested.append(cursor), workheads=['CR10A']))
    assert requested==['CR10A:0:100']


def test_cache_preview_uses_saved_workheads_and_does_not_commit():
    from dataclasses import replace
    import dev_sg_bca_scale as scale
    original=leads.parse(page(row()),0).records[0]
    rows=[replace(original,workhead='CR10A'),replace(original,workhead='SY01B')]
    def forbidden(*_):
        pytest.fail('preview must not enter formal admission')
    result=scale.assess(rows,[{},{}],NOW.date(),{'CR10A'},set(),{},set(),lambda *_:None,
                        forbidden,cache_only=True,requests=0,cached=0,failures=[])
    assert result['workheads']=={'CR10A':1} and result['cached']==1
    assert result['preview'] and result['added']==result['enriched']==result['requests']==0


def test_emergency_blocks_manual_dispatch_until_explicit_reopen(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from fastapi.responses import JSONResponse
    import dev_sg_bca_oneclick as host
    from verdantrock_leads.api.auth import ApiError, Principal
    from verdantrock_leads.management.service import ManagementService
    from verdantrock_leads.management.contracts import EmployeeWrite
    from verdantrock_leads.worker.autonomy import CollectionControlService
    from verdantrock_leads.worker.service import WorkerService
    from verdantrock_leads.worker.contracts import WorkerError
    management=ManagementService.create(tmp_path/'management.sqlite3',isolated_root=tmp_path)
    user=management.bootstrap_employee(EmployeeWrite(issuer='https://fixture.invalid',subject='test',
        display_name='Isolated',role='admin',countries=['SG']))
    actor=Principal(employee_id=user['id'],role='admin',countries=['SG'])
    worker=WorkerService.create(tmp_path/'worker.sqlite3')
    control=CollectionControlService(worker,management)
    api=FastAPI()
    @api.exception_handler(ApiError)
    def failure(_,err):
        return JSONResponse({'code':err.code},status_code=err.status)
    waiting=Event()
    started=Event()
    def run(update):
        started.set()
        waiting.wait(5)
        update('matching',1)
        return {}
    task=Task(run,synthetic=True)
    assert hasattr(host,'install_emergency')
    host.install_emergency(api,task,control,lambda _:lambda:actor,lambda data:data)
    host.install(api,task,lambda _:True,lambda data:data)
    with TestClient(api) as client:
        url='/v1/collection-control/emergency'
        def set_gate(flag, rev, key):
            return client.post(url,headers={'Idempotency-Key':key,'If-Match':f'"{rev}"'},
                json={'provider':'*','stopped':flag,'reason':'Isolated emergency control'})
        initial=client.get(url).json()
        assert initial['can_change'] and not initial['stopped']
        task.start(str(uuid4()))
        assert started.wait(3)
        key=str(uuid4())
        assert set_gate(True,0,key).status_code==200
        assert set_gate(True,0,key).json()['revision']=='1'
        waiting.set()
        task.thread.join(3)
        assert task.status()['state']=='stopped'
        assert set_gate(False,0,str(uuid4())).status_code==409
        with worker.store.connect() as db,pytest.raises(WorkerError,match='emergency_stopped'):
            worker._emergency_gate(db,'sg_acra')
        def launch():
            return client.post('/v1/bca-collection',headers={'Idempotency-Key':str(uuid4())},json={})
        assert launch().json()['code']=='emergency_stopped'
        assert set_gate(False,1,str(uuid4())).status_code==200
        assert launch().status_code==200
        task.thread.join(3)
        assert task.status()['state']=='completed'


def test_classification_preserves_identified_candidates_and_formal_keys():
    rows = leads.parse(page(row(),row(),row(uen_no='203099999B',company_name='Beta'),
                            row(uen_no='203099999C',company_name='Gamma')),0).records
    a,b,c = [leads.enterprise_id('203099999'+x) for x in 'ABC']
    plan = classify(rows, {c}, {b:{'name','company_type'}}, set())
    assert plan.new == {a} and plan.enrich == {b} and plan.existing == {c}
    assert plan.missing[b] == {'business_contact','address'}
    assert not classify(rows, {a,b,c}, {b:{'name'}}, set()).eligible
    assert not classify(rows, {a,c}, {b:{'name','company_type','address','business_contact'}}, set()).eligible


def test_task_does_not_replay_on_duplicate_delivery_or_concurrent_click():
    pending, done = Event(), Event()
    calls = []
    def run(update):
        calls.append(1)
        update('matching', 2)
        pending.wait(3)
        done.set()
        return dict(added=1, enriched=1)
    task = Task(run, synthetic=True)
    key = str(uuid4())
    task.start(key)
    task.start(key)
    assert task.start(str(uuid4()))['operation_id'] == key
    pending.set()
    assert done.wait(3)
    task.thread.join(3)
    assert task.start(key)['state']=='completed' and len(calls)==1
    assert task.status()['result']['enriched']==1


@pytest.mark.parametrize('action', ['resume','stop'])
def test_pause_stops_at_page_boundary_and_commands_are_bound_to_active_key(action):
    from verdantrock_leads.api.auth import ApiError
    import time
    gate=Event()
    calls=[]
    def run(update):
        assert gate.wait(4)
        update('collecting',10)
        calls.append(2)
        return dict(added=0)
    task=Task(run,synthetic=True)
    key=str(uuid4())
    task.start(key)
    with pytest.raises(ApiError):
        task.control(str(uuid4()),'pause')
    assert task.control(key,'pause')['state']=='pausing'
    gate.set()
    for _ in range(100):
        if task.status()['state']=='paused':
            break
        time.sleep(.01)
    assert task.status()['state']=='paused' and not calls
    task.control(key, action)
    task.thread.join(4)
    assert task.status()['state']==('completed' if action=='resume' else 'stopped')
    assert calls==([2] if action=='resume' else [])
    with pytest.raises(ApiError):
        task.control(key,'resume')


def test_local_task_routes_deny_stale_and_invalid_commands():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    import dev_sg_bca_oneclick as host
    from fastapi.responses import JSONResponse
    from verdantrock_leads.api.auth import ApiError
    api=FastAPI()
    @api.exception_handler(ApiError)
    def failure(_,err):
        return JSONResponse({'code':err.code},status_code=err.status)
    task=Task(lambda _: {}, synthetic=True)
    host.install(api,task,lambda _:True,lambda data:data)
    with TestClient(api) as client:
        headers={'Idempotency-Key':str(uuid4())}
        url='/v1/bca-collection'
        assert client.post(url,headers=headers,json={'url':'https://invalid.invalid'}).status_code==422
        assert client.post(url,headers=headers,json={'target':str(uuid4()),'action':'stop'}).status_code==409
        assert client.post(url,headers=headers,json={}).status_code==200
        task.thread.join(2)
        assert client.post(url,headers=headers,json={}).json()['state']=='completed'


def test_plan_summary_allows_directed_read_without_exposing_internal_keys():
    from dev_lead_operations import public_plan
    row=dict(plan_id=str(uuid4()),authorization_id='internal',enabled=False,
             spec=dict(provider='sg_bca',scope=dict(country_code='SG'),bca_scope_sha256='hidden',
                       source_database='hidden', website_permission_id='hidden'))
    result=public_plan(row)
    assert result['spec']['provider']=='sg_bca'
    assert 'hidden' not in str(result) and 'internal' not in str(result)
