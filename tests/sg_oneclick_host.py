"""Ephemeral Windows UI acceptance. No real workspace, source credentials or network transport."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
from contextlib import contextmanager
import threading
import time
import os
from uuid import uuid4

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'scripts'), str(ROOT/'src')]
from dev_sg_bca_oneclick import Task, install, process
from dev_sg_bca_leads import grant_and_admit, profiles, leads, flow, Principal, FormalLeadService, WorkerService, Worker
from verdantrock_leads.api.formal_lead_routes import install as install_formal
from verdantrock_leads.api.auth import ApiError
from verdantrock_leads.management.service import ManagementService
from verdantrock_leads.management.contracts import EmployeeWrite
from verdantrock_leads.lead_collection.formal_leads import LEAD
from verdantrock_leads.lead_collection.sg_bca_bulk import FIELDS


@contextmanager
def isolated_desktop():
    temp = tempfile.TemporaryDirectory(prefix='bca-ui-', dir=ROOT/'.pytest-tmp')
    try:
        yield temp.name
    finally:
        # WebView2 can still own its profile after the app process has exited.
        # Retry only Windows sharing violations on this invocation's private directory.
        deadline = time.monotonic()+90
        while True:
            try:
                temp.cleanup()
                break
            except PermissionError as exc:
                if getattr(exc,'winerror',None)!=32 or time.monotonic()>=deadline:
                    raise
                time.sleep(.5)


def main():
    safe = os.getenv('BCA_TEST_SAFE') == '1'
    final = os.getenv('LEAD_FINAL_TEST') == '1'
    (ROOT/'.pytest-tmp').mkdir(exist_ok=True)
    with isolated_desktop() as temp:
        path = Path(temp)/'test_tmp'/('d1_3_'+str(uuid4()))
        path.mkdir(parents=True)
        management = ManagementService.create(path/'management.sqlite3', isolated_root=path)
        owner = management.bootstrap_employee(EmployeeWrite(issuer='https://fixture.invalid', subject='test-bca-owner',
            display_name='Fixture', role='admin', countries=['SG']))
        actor = Principal(employee_id=owner['id'], role='admin', countries=['SG'])
        worker = WorkerService.create(path/'worker.sqlite3')
        now = worker.clock()
        expiry = now+timedelta(hours=1)
        scope = flow.policy(dict(profile='DEV_LOCAL',owner=actor.employee_id,worker=worker.authority_id,
                            storage=str(path)), str(uuid4()), now, expiry)
        def company(code, name, phone):
            return dict(company_name=name, uen_no=code, tel_no=phone, building_no='12', street_name='Test Street',
                        unit_no='', building_name='', expiry_date='31/12/2030', workhead='CR10B')
        new = company('203099999A','Fixture New Precast','61234567')
        known = company('203099999B','Fixture Existing Precast','91234567')
        existing = leads.enterprise_id(known['uen_no'])
        with management.connect(True) as db:
            management._insert(db,'fixture_candidate',actor.employee_id,dict(enterprise_id=existing,
                name=known['company_name'], address='12 Test Street',company_type=leads.CATEGORY),existing)
        def fixture(ctx, request):
            assert request == leads.plan(0)
            data = dict(resource_id=leads.DATASET_ID,fields=[{} for _ in FIELDS],
                        records=[new,known],total=2,limit=10,offset=0)
            return 200,'application/json',json.dumps(dict(success=True,result=data)).encode()
        adapter = flow.Page(worker,scope,0,fixture_transport=fixture)
        adapter.stage(worker)
        Worker(worker).run_once(execution_id=adapter.execution)
        def evidence():
            page = flow.read_page(worker,scope,0,synthetic=True)
            records = page.records
            meta = [dict(received=now.isoformat(),expires=expiry.isoformat())]*len(records)
            items = profiles(records,meta,scope)
            return records,{k:v.model_copy(update={'synthetic':True}) for k,v in items.items()}
        assert len(evidence()[1])==2
        service = FormalLeadService(management,lambda key:evidence()[1].get(key),verify_owner=lambda _:owner,
                        synthetic=True,require_complete_profile=True)
        def baseline():
            with management.connect() as db:
                known_rows = [json.loads(r[0]) for r in db.execute("SELECT value FROM objects WHERE kind='fixture_candidate'")]
                formal = {json.loads(r[0])['enterprise_id'] for r in db.execute('SELECT value FROM objects WHERE kind=?',(LEAD,))}
            return formal, {r['enterprise_id']:set(r)-{'enterprise_id'} for r in known_rows}
        results = []
        def run(update):
            if final:
                time.sleep(2)
            records,items = evidence()
            update('collecting',len(records))
            if final:
                time.sleep(.7)
            formal, pool = baseline()
            update('matching',len(records))
            if final and operations.settings()['settings']['cache_only']:
                from dataclasses import replace
                from dev_sg_bca_scale import assess
                settings=operations.settings()['settings']
                sample=[replace(records[0],workhead='CR10A'),replace(records[1],workhead='SY01B')]
                def no_write(*_):
                    raise AssertionError('unexpected admission')
                return assess(sample,[{},{}],now.date(),settings['workheads'],formal,pool,set(),
                              update,no_write,cache_only=True,requests=0,cached=0,failures=[])
            def commit(selection):
                cohort = {k:items[k] for k in selection.eligible}
                service.admission_cohort = lambda:cohort
                receipt = grant_and_admit(service,actor,str(uuid4()),cohort,expiry)
                return dict(state=receipt['status'],admitted=receipt['admitted'])
            results.append(process(records,formal,pool,set(),update,commit,0))
            return results[-1]
        task = Task(run, synthetic=True)
        token = secrets.token_hex(32)
        app = FastAPI()
        @app.exception_handler(ApiError)
        async def api_error(request, exc):
            return JSONResponse(dict(api_version='lead-http.v1',request_id=str(uuid4()),
                                     error=dict(code=exc.code)),status_code=exc.status)
        def response(data):
            return dict(api_version='lead-http.v1',request_id=str(uuid4()),data=data)
        def authorize(request: Request):
            if request.headers.get('authorization')!='Bearer '+token:
                raise HTTPException(401)
            return actor
        @app.get('/v1/health')
        def health():
            return response(dict(mode='development',startup_profile='SAFE_START' if safe else 'DEV_LOCAL_NORMAL',status='ok',
                api_version='lead-http.v1',lead_contract='lead-collection.v1',worker_contract='lead-worker.v1',
                real_network_enabled=False))
        @app.get('/v1/session')
        def session(request: Request):
            return response(authorize(request).model_dump(mode='json'))
        if not safe:
            operations=None
            if os.environ.get('MY_DIRECTORY_TEST')=='1':
                from types import SimpleNamespace
                import dev_myhijau as my
                import dev_cidb as cid
                local=my.Directory(SimpleNamespace(service=management,directory=path),{},lambda db:owner)
                cert=cid.Certification(local.owner,{},lambda db:owner)
                cert.policy_reader=lambda *_:cid.dev_cidb_review.policy({'owner':actor.employee_id}, 'fixture-cidb',now)
                cid_calls=[]
                if os.getenv('MY_CIDB_TEST')=='1':
                    sys.path.insert(0,str(ROOT/'tests'))
                    from test_cidb import fixture_record
                    def synthetic_pages(body, update):
                        assert body==b'%PDF-fixture'
                        existing=fixture_record(1,'Fixture MY Sdn Bhd','1251226PK1001','Ready Mix Concrete','26/12/2038',
                                                email='office@fixture.invalid')
                        new=fixture_record(2,'Fixture CIDB Sdn Bhd','1251226PK1002','Precast Pretensioned Spun Concrete Piles','26/12/2020')
                        return [(360,existing+new+new[6:])]
                    cid.pages=synthetic_pages
                my.current=lambda *_:dict(revision='fixture',binding={'owner':actor.employee_id},
                                          valid_until=expiry.isoformat(),daily=60,country='MY',provider='myhijau')
                generations=[]
                def directory_page(self,url,**kwargs):
                    import requests
                    res=requests.Response()
                    res.status_code=200
                    if url==cid.BOOK and os.getenv('MY_CIDB_TEST')=='1':
                        cid_calls.append(1)
                        res._content=b'%PDF-fixture'
                        res._content_consumed=True
                        return res
                    assert url.startswith(my.ORIGIN)
                    route=url[len(my.ORIGIN):]
                    if route=='company/208':
                        generations.append(1)
                    pages={'company/208':[{'id':721},{'id':722}],'company/209':[],
                           'company/79':[],'company/218':[],'company/211':[],
                           'product/208/721':[{'id':345,'name':'Ready-Mixed Concrete'}],
                           'product/208/722':[{'id':346,'name':'Ready-Mixed Concrete'}]}
                    if len(generations)>1:
                        pages['company/208'][0]['updated_at']='new'
                        pages['company/209']=[{'id':723}]
                        pages['product/209/723']=[{'id':347,'name':'Prestressed Spun Concrete Piles'}]
                    if route in pages:
                        res._content=json.dumps({'data':pages[route]}).encode()
                        res.headers['Content-Type']='application/json'
                    else:
                        assert route in ('product/208/721/345','product/208/722/346','product/209/723/347')
                        role='Seller' if route.endswith('346') else 'Manufacturer'
                        fields=['+603-89210800','Company','Fixture MY Sdn Bhd','Product Name','Ready-Mixed Concrete',
                                'Manufacturer / Seller Information','Ownership',role,'Manufacturer name','Fixture MY Sdn Bhd',
                                'Country of manufacturing','Malaysia','Expiry Date','01-01-2030','Company Address',
                                'Address','101 Test Street, Kuala Lumpur','Country','Malaysia','Phone Number','03-55113257']
                        if len(generations)>1:
                            fields.extend(["Contact person's email","sales@fixture.invalid"])
                        if route.endswith('347'):
                            fields=[x.replace('Fixture MY Sdn Bhd','Fixture Pile Sdn Bhd').replace('Ready-Mixed Concrete','Prestressed Spun Concrete Piles') for x in fields]
                        res._content=''.join('<div>'+v+'</div>' for v in fields).encode()
                        res.headers['Content-Type']='text/html'
                    res._content_consumed=True
                    return res
                my.requests.Session.get=directory_page
                local.baseline=lambda:set()
                def isolated_run(update):
                    try:
                        return local.run(update)
                    except Exception as exc:
                        print('MY isolated failure',type(exc).__name__,getattr(exc,'code',''),flush=True)
                        raise
                mt=Task(isolated_run,synthetic=True)
                mt.worker=worker
                my.install(app,local,mt,authorize,response)
                ct=Task(cert.run,synthetic=True)
                ct.worker=worker
                cid.install(app,local,mt,cert,ct,authorize,response)
            if final:
                from types import SimpleNamespace
                from dev_lead_operations import LeadOperations
                from dev_sg_bca_oneclick import install_emergency
                from verdantrock_leads.worker.autonomy import CollectionControlService
                install_emergency(app,task,CollectionControlService(worker,management),lambda _:authorize,response)
                from verdantrock_leads.api.desktop_governance_routes import install as install_governance
                operations=LeadOperations(SimpleNamespace(service=management,directory=path),{},lambda db:owner)
                app.state.worker=worker
                install_governance(app,require=lambda _:authorize,ok=lambda req,data:response(data))

                @app.get('/v1/acra-batches/status')
                def disabled_schedule(request: Request):
                    authorize(request)
                    return response(dict(rights={},standing=dict(shards=['Others'],manual=False,automatic=False,
                        max_daily_slots=2,valid_until=expiry.isoformat()),scheduler=dict(host=False,state='off',
                        next_run_at=None,settings=dict(enabled=False,shards=['Others'],local_time='08:00',
                        timezone='Asia/Singapore',missed_policy='skip',background=False))))

                @app.get('/v1/acra-batches/catalog')
                def catalog(request: Request):
                    authorize(request)
                    return response(dict(industries=[dict(code='23951',category='Fixture')]))
            install(app,task,authorize,response,operations=operations)
        install_formal(app,require=lambda _:authorize,ok=lambda req,data:response(data),service=service,
                       allow_admission=final and not safe)
        assert baseline()==(set(),{existing:{'name','company_type','address'}})
        if os.environ.get('MY_DIRECTORY_TEST')=='1':
            # A page boundary between two countries exposes skipped and repeated rows.
            from dataclasses import replace
            sample=evidence()[0][0]
            records=[replace(sample,uen=f'2030{i:05d}A',name=f'Fixture SG {i:02d}') for i in range(51)]
            meta=[dict(received=now.isoformat(),expires=expiry.isoformat())]*len(records)
            seeded={k:v.model_copy(update={'synthetic':True}) for k,v in profiles(records,meta,scope).items()}
            service.source=seeded.get
            service.source_many=lambda ids:{key:seeded[key] for key in ids if key in seeded}
            service.admission_cohort=lambda:seeded
            receipt=grant_and_admit(service,actor,str(uuid4()),seeded,expiry)
            assert receipt['admitted']==51
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0))
            listener.listen()
            config = path/'desktop-connection.json'
            config.write_text(json.dumps(dict(port=listener.getsockname()[1],token=token,development_only=True,
                review_writes=True,expires_at=expiry.isoformat())),encoding='utf8')
            host=uvicorn.Server(uvicorn.Config(app,access_log=False,log_level='warning'))
            thread=threading.Thread(target=host.run,kwargs={'sockets':[listener]},daemon=True)
            thread.start()
            try:
                subprocess.run(['node',str(ROOT/'desktop/scripts/verify-bca-oneclick.mjs'),str(config)],check=True,timeout=240)
            finally:
                host.should_exit=True
                thread.join(5)
                if os.environ.get('MY_DIRECTORY_TEST')=='1':
                    import gc
                    gc.collect()
        if os.environ.get('MY_DIRECTORY_TEST')=='1':
            expected=2 if os.getenv('MY_SCALE_TEST')=='1' else 1
            assert len(local.read())==expected
            assert mt.status()['result']['existing']==expected and mt.status()['result']['requests']==0
            if os.getenv('MY_CIDB_TEST')=='1':
                assert cid_calls==[1] and len(cert.read())==2
                assert ct.status()['result']['evidence_writes']==0
                assert ct.status()['result']['requests']==0
                with management.connect() as db:
                    assert db.execute('SELECT count(*) FROM objects WHERE kind=?',(my.KIND,)).fetchone()[0]==2
                print('CIDB isolated cross-source storage and replay OK')
            import gc
            gc.collect()
            print('MY isolated readback OK')
            return
        if safe:
            assert not results and not baseline()[0]
            print('SAFE_START: no BCA task or admission')
            return
        assert len(results)==2 and results[0]['added']==1 and results[0]['enriched']==1
        assert results[1]==dict(added=0,enriched=0,existing=2,pending=0,requests=0)
        keys,pool=baseline()
        assert len(keys)==2 and set(pool)=={existing} and existing in keys
        rows=service.list(actor)['items']
        assert len(rows)==2
        original=next(r for r in rows if r['enterprise_id']==existing)
        if final:
            history=service.followups(actor, original['id'])['items']
            assert len(history)==1 and history[0]['outcome']=='internal_review'
            assert history[0]['stage']=='qualifying' and history[0]['priority']=='high'
            assert not service.followups(actor,next(r['id'] for r in rows if r['enterprise_id']!=existing))['items']
        assert any(f['field']=='business_contact' and f['value']=='+6591234567'
                   for f in service.get(actor,original['id'])['profile_fields'])
        with worker.store.connect() as db:
            assert db.execute('SELECT count(*) FROM provider_usage').fetchone()[0]==1
        print(json.dumps(dict(clicks=results, unique_enterprises=len(keys),formal=len(rows),
                              original_identity=True,external_requests=0,synthetic=True)))


if __name__=='__main__':
    main()
