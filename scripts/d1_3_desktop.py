"""Owned, loopback-only D1.3 development supervisor; never modifies formal stores."""
from pathlib import Path
from datetime import datetime, timedelta, timezone
import argparse
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'scripts')]
import m3_offline_tests  # Denies non-loopback DNS/socket and all requests transports.
from verdantrock_leads.legacy_archive import RETIRED, is_d22_archive


def check_directory(directory):
    directory=Path(directory).resolve()
    if directory.parent != (ROOT/'data/test_tmp').resolve() or not directory.name.startswith('d1_3_'):
        raise ValueError('isolated_directory_required')
    return directory


def formal_hashes():
    return {n:hashlib.sha256((ROOT/'data'/n).read_bytes()).hexdigest() for n in ('leads.sqlite3','osm_leads.sqlite3','acra_tasks.sqlite3')}


def prepare(*,review_writes=False,export_writes=False,configuration_writes=False,control_writes=False,experience_fixtures=False,crm_writes=False,material_writes=False,fresh_business=False,fresh_osm=False):
    if material_writes:export_writes=True;review_writes=True
    if crm_writes:export_writes=True;review_writes=True
    from m3_prepare_local import prepare as prepare_copies
    from verdantrock_leads.worker.service import WorkerService
    from verdantrock_leads.worker.contracts import TaskSpec, DailySchedule, StandingAuthorization
    from verdantrock_leads.worker.runtime import ExecutionContext
    from verdantrock_leads.lead_collection.contracts import CollectionScope, PlanLimits
    if control_writes:configuration_writes=export_writes=review_writes=True
    before=formal_hashes()
    directory=ROOT/'data/test_tmp'/('d1_3_'+str(uuid4()))
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    prepare_copies(directory,port=port,fresh_business=fresh_business,fresh_osm=fresh_osm)
    now=datetime.now(timezone.utc)
    service=WorkerService(directory/'worker.sqlite3')
    spec=TaskSpec(scope=CollectionScope(country_code='SG',region='sg_west_tile8',
        industries=['ready_mix_concrete_manufacturer'],purposes=['registry_identity'],providers=['fixture']),
        provider='fixture',handler='offline_fixture',schedule=DailySchedule(timezone='Asia/Singapore',
        local_time='09:00:00',anchor_date=(now+timedelta(days=1)).date()),
        limits=PlanLimits(max_requests=0),fixture_steps=3)
    def grant(plan):
        g=service.install_authorization(StandingAuthorization(scope_hash=plan['scope_hash'],authority_id=service.authority_id,
            valid_from=now-timedelta(minutes=5),valid_until=now+timedelta(hours=4),minimum_interval_seconds=1,
            maximum_runs=4,maximum_requests=1,maximum_cost_microusd=0,maximum_requests_per_run=1,maximum_requests_per_day=1,
            license_version='fixture-v1',actor='D1.3 ISOLATED FIXTURE',reference='Synthetic offline fixture; no external network authority'))
        service.bind_authorization(plan['plan_id'],g['authorization_id'])
    completed=service.create_plan(spec,enabled=True);grant(completed);service.trigger(completed['plan_id'],'d13_fixture_complete')
    blocked=service.create_plan(spec.model_copy(update={'fixture_steps':2}),enabled=True)
    service.trigger(blocked['plan_id'],'d13_fixture_blocked')
    # Public M2 APIs reproduce a conservative unknown-request checkpoint only in the new synthetic ledger.
    reconcile=service.create_plan(spec.model_copy(update={'fixture_steps':4,'limits':PlanLimits(max_requests=1)}),enabled=True)
    grant(reconcile)
    # Drain the two already-queued fixtures in the separate Worker process, not here.
    sessions=json.loads((directory/'dev-sessions.json').read_text())
    if export_writes or configuration_writes:
        from verdantrock_leads.management.service import ManagementService
        from verdantrock_leads.management.identity import FixtureIdentityAdapter,VerifiedIdentity
        from verdantrock_leads.management.contracts import EmployeeWrite
        import secrets
        management=ManagementService.create(directory/'management.sqlite3',isolated_root=directory)
        adapter=FixtureIdentityAdapter();employees={};expiries=[]
        for role in (('researcher','admin','readonly','sales','admin2') if control_writes else ('researcher','admin','readonly','sales')):
            employee=management.bootstrap_employee(EmployeeWrite(issuer=adapter.issuer,subject=directory.name+'-'+role,
                display_name='ISOLATED '+('D3 ' if material_writes else 'D2 ' if crm_writes else 'D1.4-C1 ' if configuration_writes else 'D1.4-B ')+role,role='admin' if role=='admin2' else role,countries=['SG','MY'] if configuration_writes else ['SG']))
            challenge=management.challenge();code=secrets.token_urlsafe(32)
            adapter.register(code,VerifiedIdentity(adapter.issuer,employee['value']['subject']))
            session=management.login(challenge['state'],code,adapter)
            sessions['tokens'][role]=session['access_token'];expiries.append(session['expires_at']);employees[role]=employee['id']
        if control_writes:
            from d14c_environment import initialize
            initialize(directory,management,management.authenticate(sessions['tokens']['admin']))
        sessions['expires_at']=min(expiries)
        (directory/'dev-sessions.json').write_text(json.dumps(sessions),encoding='utf-8')
        (directory/'d14b-employees.json').write_text(json.dumps(employees),encoding='utf-8')
    if review_writes:
        identities=json.loads((directory/'identities.json').read_text(encoding='utf-8'))
        for identity in identities:
            identity['principal']['employee_id']='dev-d14a-'+directory.name[5:]+'-'+identity['principal']['role']
        (directory/'identities.json').write_text(json.dumps(identities),encoding='utf-8')
    for role in (('researcher','admin','readonly','sales','admin2') if control_writes else ('researcher','admin','readonly','sales')):
        target=directory if role=='researcher' else directory/role
        # Bridge accepts only the exact isolated root config name; alternate roles use sibling d1_3_* directories.
        if role!='researcher':
            target=directory.parent/(directory.name+'_'+role);target.mkdir()
        config=dict(port=port,token=sessions['tokens'][role],expires_at=sessions['expires_at'],development_only=True)
        if review_writes:config['review_writes']=True
        if export_writes:config['export_writes']=True
        if configuration_writes:config['configuration_writes']=True
        if control_writes:config['control_writes']=True
        if crm_writes:config['crm_writes']=True
        if material_writes:config['material_writes']=True
        (target/'desktop-connection.json').write_text(json.dumps(config),encoding='utf-8')
    config=json.loads((directory/'desktop-connection.json').read_text())
    for suffix,change in [('missing',{'token':''}),('invalid',{'token':'x'*40})]:
        target=directory.parent/(directory.name+'_'+suffix);target.mkdir()
        (target/'desktop-connection.json').write_text(json.dumps(config|change),encoding='utf-8')
    if experience_fixtures:
        if not control_writes:raise ValueError('explicit_control_environment_required')
        from d15_fixture import prepare as prepare_experience
        prepare_experience(directory)
    if crm_writes:
        from verdantrock_crm.repository import CrmRepository
        CrmRepository.create(directory/'crm.sqlite3',isolated_root=directory)
    if material_writes:
        from verdantrock_material.repository import MaterialRepository
        MaterialRepository.create(directory/'material.sqlite3',isolated_root=directory)
    manifest=dict(directory=str(directory),port=port,formal_before=before,external_http_requests=0,
        fixture_plans={'completed':completed['plan_id'],'blocked':blocked['plan_id'],'reconciliation':reconcile['plan_id']},
        development_only=True,real_network_enabled=False,material_writes=material_writes,crm_writes=crm_writes,review_writes=review_writes,export_writes=export_writes,configuration_writes=configuration_writes,control_writes=control_writes)
    (directory/'d13-manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    assert formal_hashes()==before
    return directory


def api_child(directory, *, locked=False, stop_file=None, read_only_mode=False, startup_progress=None):
    if is_d22_archive(directory):raise ValueError(RETIRED)
    progress=startup_progress or (lambda stage:None)
    progress('api_import_begin')
    import asyncio
    import uvicorn
    from starlette.responses import JSONResponse
    from verdantrock_leads.api.app import create_app
    from verdantrock_leads.api.contracts import ApiSettings
    from verdantrock_leads.api.auth import DevelopmentIdentity
    progress('api_import_complete')
    settings=(ApiSettings(port=json.loads((directory/'desktop-connection.json').read_text())['port']) if locked else ApiSettings.model_validate_json((directory/'settings.json').read_text()))
    ids=[] if locked else [DevelopmentIdentity.model_validate(v) for v in json.loads((directory/'identities.json').read_text())]
    export_writes=not locked and json.loads((directory/'desktop-connection.json').read_text()).get('export_writes',False)
    configuration_writes=not locked and json.loads((directory/'desktop-connection.json').read_text()).get('configuration_writes',False)
    control_writes=not locked and json.loads((directory/'desktop-connection.json').read_text()).get('control_writes',False)
    management=None
    if export_writes or configuration_writes:
        from verdantrock_leads.management.service import ManagementService
        management=ManagementService(directory/'management.sqlite3',isolated_root=directory)
    from verdantrock_leads.management.identity import FixtureIdentityAdapter
    publication=None
    if control_writes:
        from d14c_environment import compose
        if json.loads((directory/'d13-manifest.json').read_text()).get('d6_mode')=='offline_compiled':
            from d6_environment import compose
        if json.loads((directory/'d13-manifest.json').read_text()).get('d8_mode')=='retained_acra_replay':
            from d8_environment import compose
        if json.loads((directory/'d13-manifest.json').read_text()).get('d10_mode')=='approved_osm_package':
            from d10_environment import compose
        if json.loads((directory/'d13-manifest.json').read_text()).get('d12_mode')=='received_acra_synthetic_test':
            from d12_environment import compose
        if json.loads((directory/'d13-manifest.json').read_text()).get('d18_mode')=='collection_control_offline':
            from d18_environment import compose
        from verdantrock_leads.management.publication import PublicationService
        publication=PublicationService(management,compose(directory),isolated_root=directory)
    crm_writes=not locked and json.loads((directory/'desktop-connection.json').read_text()).get('crm_writes',False)
    crm=None
    if crm_writes:
        from verdantrock_crm.repository import CrmRepository
        from verdantrock_crm.service import CrmService
        from verdantrock_leads.lead_collection.service import LeadCollectionService
        from verdantrock_leads.api.auth import ApiError
        lead_source=LeadCollectionService(settings.database,settings.osm_database,config_dir=settings.config_dir,test_ingress=settings.test_ingress)
        def employee_directory(actor):
            values=[]
            for offset in range(0,1000,100):
                page=management.list('employee',limit=100,offset=offset);values.extend(page['items'])
                if page['next_offset'] is None:return values
            raise ApiError('employee_directory_incomplete',503)
        def lead_projection(lead_id,actor,require_crm=True,purpose='crm'):
            row=lead_source.detail(lead_id)
            if row.country_code not in actor.countries:raise ApiError('scope_forbidden',403)
            return lead_source.crm_projection(lead_id,purpose=purpose)
        crm=CrmService(CrmRepository(directory/'crm.sqlite3',isolated_root=directory),employee_directory=employee_directory,lead_projection=lead_projection)
    material_writes=not locked and json.loads((directory/'desktop-connection.json').read_text()).get('material_writes',False)
    material=None
    if material_writes:
        from verdantrock_material.repository import MaterialRepository
        from verdantrock_material.service import MaterialService
        def material_employees(actor):
            values=[]
            for offset in range(0,1000,100):
                page=management.list('employee',limit=100,offset=offset);values.extend(page['items'])
                if page['next_offset'] is None:return values
            raise ValueError('employee_directory_unavailable')
        material=MaterialService(MaterialRepository(directory/'material.sqlite3',isolated_root=directory),employee_directory=material_employees)
    progress('services_composed')
    from d22_environment import compose_owner
    owner_runtime=compose_owner(directory,management) if management is not None and not locked else None
    app=create_app(settings,identities=ids,management=management,identity_adapter=FixtureIdentityAdapter() if management else None,publication=publication,crm=crm,material=material,owner_runtime=owner_runtime)
    from d24_environment import registered,compose
    synthetic_collection=not (locked or read_only_mode) and registered(directory)
    if synthetic_collection:
        app.state.dev_local_collection=compose(directory)
    app.state.acra_csv_workspace_enabled=bool(control_writes and not read_only_mode)
    progress('routes_created')
    review_writes=not locked and json.loads((directory/'desktop-connection.json').read_text()).get('review_writes',False)
    system_writes=not locked and json.loads((directory/'desktop-connection.json').read_text()).get('system_writes',False)
    @app.middleware('http')
    async def read_only(request,call_next):
        if read_only_mode and request.method!='GET':
            return JSONResponse({'api_version':'lead-http.v1','error':{'code':'d11_read_only','fields':[]},'request_id':str(uuid4())},status_code=403)
        if request.method!='GET':
            permitted=review_writes and request.method=='POST' and re.fullmatch(r'/v1/reviews/registrations/[0-9a-f-]{36}',request.url.path)
            if permitted:
                try:permitted=(await request.json()).get('dimension') in {'industry','production','factory'}
                except (ValueError,AttributeError):permitted=False
            if export_writes and request.method=='POST' and request.url.path=='/v1/exports':permitted=True
            if review_writes and settings.review_writes and request.method=='POST' and (
                    re.fullmatch(r'/v1/experience/fields/[0-9a-f-]{36}/proposals',request.url.path) or
                    re.fullmatch(r'/v1/experience/fields/[0-9a-f-]{36}/[0-9a-f-]{36}/decisions',request.url.path) or
                    re.fullmatch(r'/v1/experience/fields/[0-9a-f-]{36}/actions/[0-9a-f-]{36}/undo',request.url.path)):
                permitted=True
            if system_writes and ((request.method=='PUT' and request.url.path=='/v1/me/profile') or
                    (request.method=='POST' and (request.url.path in {'/v1/auth/logout','/v1/me/sessions/revoke'} or
                    re.fullmatch(r'/v1/notifications/[0-9a-f-]{36}/read',request.url.path)))):permitted=True
            if configuration_writes and ((request.method=='POST' and request.url.path in {'/v1/configurations','/v1/configurations/batch'}) or
                    (request.method=='PUT' and re.fullmatch(r'/v1/configurations/[0-9a-f-]{36}',request.url.path))):permitted=True
            if control_writes and ((request.method=='POST' and (request.url.path in {'/v1/experience/preview','/v1/experience/compile','/v1/experience/eteams-preview','/v1/experience/relationship-proposals','/v1/worker/plans','/v1/publications','/v1/authorization-requests'} or
                    re.fullmatch(r'/v1/reviews/relationships/[0-9a-f-]{36}',request.url.path) or re.fullmatch(r'/v1/worker/plans/[0-9a-f-]{36}/(enable|pause|trigger)',request.url.path) or
                    re.fullmatch(r'/v1/worker/runs/[0-9a-f-]{36}/(cancel|resume)',request.url.path) or
                    re.fullmatch(r'/v1/publications/[0-9a-f-]{36}/(validate|decision|publish|handoff|reconcile)',request.url.path) or
                    re.fullmatch(r'/v1/authorization-requests/[0-9a-f-]{36}/decision',request.url.path))) or
                    (request.method=='PUT' and re.fullmatch(r'/v1/worker/plans/[0-9a-f-]{36}',request.url.path))):permitted=True
            if control_writes and request.method=='POST' and request.url.path=='/v1/experience/acra-csv/receive':permitted=True
            if ((synthetic_collection or (control_writes and json.loads((directory/'d13-manifest.json').read_text()).get('d18_mode')=='collection_control_offline'))
                    and request.method=='POST' and (request.url.path in {'/v1/collection-control/tasks','/v1/collection-control/grants','/v1/collection-control/emergency'}
                    or re.fullmatch(r'/v1/collection-control/tasks/[0-9a-f-]{36}/actions/(start|auto_enable|auto_disable|pause|continue|stop)',request.url.path)
                    or re.fullmatch(r'/v1/collection-control/grants/[0-9a-f-]{36}/revoke',request.url.path))):permitted=True
            if crm_writes and ((request.method=='POST' and (request.url.path in {'/v1/crm/customers','/v1/crm/followups','/v1/crm/opportunities','/v1/crm/exports','/v1/crm/lead-links','/v1/crm/lead-links/preview'} or re.fullmatch(r'/v1/crm/(?:lead-links/[0-9a-f-]{36}/unlink|followups/[0-9a-f-]{36}/change)',request.url.path))) or (request.method=='PUT' and re.fullmatch(r'/v1/crm/(customers|opportunities)/[0-9a-f-]{36}',request.url.path))):permitted=True
            if material_writes and ((request.method=='POST' and (re.fullmatch(r'/v1/material/(products|projects|templates|formulas|trials|folders|plans|results|files)',request.url.path) or re.fullmatch(r'/v1/material/files/[0-9a-f-]{36}/versions',request.url.path))) or
                    (request.method=='PUT' and re.fullmatch(r'/v1/material/(products|projects|templates|formulas|trials|folders|plans|results|files)/[0-9a-f-]{36}',request.url.path))):permitted=True
            if owner_runtime is not None and request.method=='POST' and request.url.path=='/v1/owner/control':permitted=True
            if owner_runtime is not None and request.method=='POST' and re.fullmatch(r'/v1/acra-candidates/[0-9a-f-]{36}/review',request.url.path):permitted=True
            if owner_runtime is not None and request.method=='POST' and request.url.path=='/v1/acra-candidates/retention/cleanup':permitted=True
            if not permitted:
                return JSONResponse({'api_version':'lead-http.v1','error':{'code':'d14a_write_not_allowed' if review_writes else 'd13_read_only','fields':[]},'request_id':str(uuid4())},status_code=403)
        response=await call_next(request)
        if request.method in {'POST','PUT'}:
            # Transport-only local fault fixture, never accepted from the renderer or business DTO.
            operation=request.headers.get('idempotency-key','')
            is_export=request.url.path=='/v1/exports'
            is_configuration=request.url.path.startswith('/v1/configurations')
            is_control=request.url.path.startswith(('/v1/worker/','/v1/publications','/v1/authorization-requests','/v1/collection-control/'))
            with (directory/('control-transport.jsonl' if is_control else 'configuration-transport.jsonl' if is_configuration else 'export-transport.jsonl' if is_export else 'review-transport.jsonl')).open('a',encoding='utf-8') as log:
                log.write(json.dumps({'operation_id':operation,'status':response.status_code})+'\n')
            faults=directory/('d14c-faults.json' if is_control else 'd14c1-faults.json' if is_configuration else 'd14b-faults.json' if is_export else 'd14a-faults.json')
            if faults.is_file() and response.status_code in {200,201,202}:
                config=json.loads(faults.read_text(encoding='utf-8'))
                mode=config.pop(operation,None)
                if mode is None:mode=config.pop('next_success',None)
                if mode=='delay_after_commit':
                    faults.write_text(json.dumps(config),encoding='utf-8')
                    await asyncio.sleep(5)
        return response
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=settings.port,access_log=False,
        log_level='error',proxy_headers=False,server_header=False))
    def stop():
        while not server.started and not server.should_exit and not (stop_file or directory/'api.stop').exists():time.sleep(.05)
        if server.started:
            import faulthandler
            faulthandler.cancel_dump_traceback_later()
            progress('listener_started')
        while not (stop_file or directory/'api.stop').exists():time.sleep(.2)
        server.should_exit=True
    threading.Thread(target=stop,daemon=True).start();progress('event_loop_begin');server.run()


def worker_child(directory, *, initialize=True, idle=False, stop_file=None):
    if is_d22_archive(directory):raise ValueError(RETIRED)
    from verdantrock_leads.worker.service import WorkerService
    from verdantrock_leads.worker.runtime import Worker,ExecutionContext
    manifest=json.loads((directory/'d13-manifest.json').read_text())
    from d24_environment import registered,compose
    synthetic_collection=registered(directory)
    if synthetic_collection and (initialize or not idle or stop_file is None):
        raise ValueError('dev_local_collection_owned_supervisor_required')
    service=compose(directory)[0].worker if synthetic_collection else WorkerService(directory/'worker.sqlite3')
    worker=Worker(service,lease_seconds=3,heartbeat_seconds=.5)
    # Exactly the two synthetic, no-network fixture runs prepared by this supervisor.
    if initialize:
        worker.run_once();worker.run_once()
        plan_id=manifest['fixture_plans']['reconciliation']
        service.trigger(plan_id,'d13_fixture_unknown');run=service.claim('d13_fixture_pending',lease_seconds=1)
        if run:
            context=ExecutionContext(service,run)
            context.reserve_request('fixture_request',0)
            time.sleep(1.2);service.recover()
    if manifest.get('control_writes'):
        from d14c_environment import compose,waiting_fixtures
        if manifest.get('d6_mode')=='offline_compiled':
            from d6_environment import compose
        if manifest.get('d8_mode')=='retained_acra_replay':
            from d8_environment import compose
        if manifest.get('d10_mode')=='approved_osm_package':
            from d10_environment import compose
        if manifest.get('d12_mode')=='received_acra_synthetic_test':
            from d12_environment import compose
        if manifest.get('d18_mode')=='collection_control_offline':
            from d18_environment import compose
        service=compose(directory)
        if initialize:waiting_fixtures(service,directory)
    stop=threading.Event()
    def watch():
        while not (stop_file or directory/'worker.stop').exists():time.sleep(.2)
        stop.set()
    threading.Thread(target=watch,daemon=True).start()
    # No provider registry exists. Only unconsumed fixture work could run; no real HTTP handler can execute.
    if synthetic_collection:
        result=Worker(service,stop_event=stop).serve(poll_seconds=.3)
    elif idle and manifest.get('d6_mode')!='offline_compiled' and manifest.get('d8_mode')!='retained_acra_replay' and manifest.get('d10_mode')!='approved_osm_package' and manifest.get('d12_mode')!='received_acra_synthetic_test' and manifest.get('d18_mode')!='collection_control_offline':
        stop.wait();result={'worker_state':'paused_by_workspace_policy','automatic_execution':False}
    else:
        from d22_environment import compose_owner
        owner_runtime=compose_owner(directory)
        def refresh_owner_registry():
            if owner_runtime is not None:
                registry=owner_runtime.business.worker_registry()
                if registry is not None:service.provider_registry=registry
        result=Worker(service,stop_event=stop,before_poll=refresh_owner_registry).serve(poll_seconds=.3)
    ((stop_file.parent if stop_file else directory)/'worker-receipt.json').write_text(json.dumps(result|{'external_http_requests':0,'synthetic':True}),encoding='utf-8')


def supervise(directory):
    directory=check_directory(directory)
    if is_d22_archive(directory):raise ValueError(RETIRED)
    before=json.loads((directory/'d13-manifest.json').read_text())['formal_before']
    children=[]
    try:
        for name in ('api','worker'):
            log=(directory/(name+'.log')).open('w',encoding='utf-8')
            process=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),name,'--directory',str(directory)],
                cwd=ROOT,stdout=log,stderr=log)
            children.append((name,process,log))
        (directory/'owned-processes.json').write_text(json.dumps({'supervisor_pid':os.getpid(),
            'children':{name:p.pid for name,p,_ in children},'created_at':datetime.now(timezone.utc).isoformat(),
            'ownership_id':directory.name,'external_http_requests':0},indent=2),encoding='utf-8')
        while not (directory/'stop').exists():
            if any(p.poll() is not None for _,p,_ in children):raise RuntimeError('owned_child_exited')
            time.sleep(.3)
    finally:
        for name,_,_ in children:(directory/(name+'.stop')).touch()
        for _,p,log in children:
            try:p.wait(timeout=12)
            except subprocess.TimeoutExpired:p.terminate();p.wait(timeout=5)
            log.close()
        (directory/'supervisor-receipt.json').write_text(json.dumps({'owned_children_stopped':True,
            'formal_databases_unchanged':formal_hashes()==before,'external_http_requests':0}),encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['prepare','serve','api','locked','worker','stop'])
    parser.add_argument('--directory',type=Path)
    parser.add_argument('--review-writes',action='store_true',help='Only isolated D1.4-A registration review; never sales or scheduling')
    parser.add_argument('--export-writes',action='store_true',help='Isolated managed export only; no employee/configuration/scheduling writes')
    parser.add_argument('--crm-writes',action='store_true',help='Isolated CRM only; no automatic lead admission or source grants')
    parser.add_argument('--material-writes',action='store_true',help='Isolated R&D records and bounded file vault only; no production storage')
    parser.add_argument('--experience-fixtures',action='store_true',help='Explicit synthetic place/permission fixture only; no production rights')
    parser.add_argument('--control-writes',action='store_true',help='C2/C3 isolated task/publication/approval with exact offline transport only')
    parser.add_argument('--configuration-writes',action='store_true',help='Isolated M3.1 configuration drafts only; no publication or task commands')
    args=parser.parse_args()
    if args.command=='prepare':print(json.dumps({'directory':str(prepare(review_writes=args.review_writes,export_writes=args.export_writes,configuration_writes=args.configuration_writes,control_writes=args.control_writes,experience_fixtures=args.experience_fixtures,crm_writes=args.crm_writes,material_writes=args.material_writes))}))
    else:
        directory=check_directory(args.directory)
        if args.command=='serve':supervise(directory)
        elif args.command=='api':api_child(directory)
        elif args.command=='locked':api_child(directory,locked=True)
        elif args.command=='worker':worker_child(directory)
        else:(directory/'stop').touch()
