"""Run the packaged CRM-02 desktop against a disposable local workspace, never the live pointer."""
from collections import Counter
from contextlib import closing, contextmanager
from datetime import datetime, timezone, timedelta
from hashlib import sha256
import gc
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
from threading import Thread
import time
from uuid import uuid4

import uvicorn
from fastapi.responses import JSONResponse

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'scripts'), str(ROOT/'src')]
import d4_workspaces as ws
import windows_dev
from dev_local_owner import DevLocalOwner
from dev_safe_start import create_safe_api
from verdantrock_crm.repository import CrmRepository
from verdantrock_crm.models import FollowupWrite
from verdantrock_leads.api.auth import Principal
from verdantrock_leads.b2b_sources.acra.rights_revisions import RightsRegistry
from verdantrock_leads.management.contracts import EmployeeWrite
from verdantrock_leads.management.identity import FixtureIdentityAdapter
from verdantrock_leads.management.service import ManagementService
from verdantrock_leads.worker.service import WorkerService

MARKETS=['CN','SG','MY','VN']
OUTPUT=ROOT/'.desktop-tools'/('ui-cards/crm02-native-temp' if os.environ.get('VERDANTROCK_CARD_TEST')=='1' else 'crm02-native-temp')
EXE=OUTPUT/'bin/verdantrock-desktop.exe'


def provision(folder):
    ws.ROOT=folder
    home=ws.base_path()/('d1_3_'+str(uuid4()))
    assert home.resolve().is_relative_to(folder.resolve()) and not home.exists()
    home.mkdir(parents=True)
    flags={flag: flag in windows_dev.LOCAL_FLAGS for flag in ws.FLAGS}
    marker=dict(profile='DEV_LOCAL',workspace_id=home.name[5:])
    ws.atomic_json(home/'d13-manifest.json',dict(flags,directory=str(home),development_only=True,real_network_enabled=False))
    ws.atomic_json(home/'windows-dev-profile.json',marker)
    ws.atomic_json(ws.base_path()/'windows-dev-local.json',marker)
    management=ManagementService.create(home/'management.sqlite3',isolated_root=home)
    employee=management.bootstrap_employee(EmployeeWrite(issuer=FixtureIdentityAdapter.issuer,
        subject=home.name+'-admin', display_name='CRM-02 隔离验收',role='admin',countries=MARKETS))
    ws.atomic_json(home/'d14b-employees.json',{'admin':employee['id']})
    config=dict(flags,port=18431,development_only=True,token='',expires_at=datetime.now(timezone.utc).isoformat())
    ws.atomic_json(home/'desktop-connection.json',config)
    ws.atomic_json(home/'settings.json',dict(isolated_root=str(home),database=str(home/'leads.sqlite3'),
        osm_database=str(home/'osm_leads.sqlite3'),worker_database=str(home/'worker.sqlite3'),
        config_dir=str(folder/'config'),mode='development',host='127.0.0.1',port=config['port']))
    for name in ('leads.sqlite3','osm_leads.sqlite3'):
        (home/name).touch()
    CrmRepository.create(home/'crm.sqlite3',isolated_root=home)
    worker=WorkerService.create(home/'worker.sqlite3')
    owner=DevLocalOwner(home)
    config.update(owner.session(config))
    ws.atomic_json(home/'desktop-connection.json',config)
    binding=dict(workspace_id=home.name[5:],candidate_authority=str(uuid4()),worker_authority=worker.authority_id,
        candidate=str(home/'acra-c-pilot-candidates.sqlite3'),protocol=str(home/'acra-c-pilot-protocol.sqlite3'))
    return home,binding,Principal(employee_id=employee['id'],role='admin',countries=MARKETS)


@contextmanager
def host(home,binding,*,test_notebook=False):
    # Recreate the real DEV_LOCAL_NORMAL host for each desktop session. Do not launch its scheduler.
    assert ws.base_path()==home.parent and home.resolve().is_relative_to((ROOT/'.pytest-tmp').resolve())
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0))
        listener.listen()
        config=ws.read_json(home/'desktop-connection.json')
        config['port']=listener.getsockname()[1]
        settings=ws.read_json(home/'settings.json')
        ws.atomic_json(home/'settings.json',dict(settings,port=config['port']))
        ws.atomic_json(home/'desktop-connection.json',config)
        management=ManagementService(home/'management.sqlite3',isolated_root=home)
        registry=RightsRegistry(management,binding)
        app=create_safe_api(home,config,candidate_stores={'rights_registry':registry},operational=True)
        requests=Counter()

        @app.middleware('http')
        async def isolate(request,call_next):
            if request.method!='GET' and not request.url.path.startswith('/v1/crm/'):
                # Only the disposable fixture may exercise its notebook and stub tile host.
                if not (test_notebook and request.method=='POST' and request.url.path=='/v1/enterprise-map'
                        and (await request.json()).get('action') in (
                            ('notebook','global_open','global_tile','global_close','public_search','public_route')
                            if getattr(app.state,'mock_world_tiles',False) else ('notebook',))):
                    return JSONResponse({'error':{'code':'isolated_fixture_only'}},403)
            response=await call_next(request)
            if request.url.path.startswith('/v1/crm/'):
                requests[(request.method,response.status_code)]+=1
            return response

        server=uvicorn.Server(uvicorn.Config(app,access_log=False,log_level='warning'))
        thread=Thread(target=server.run,kwargs={'sockets':[listener]},daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if server.started:break
                time.sleep(.05)
            assert server.started
            yield app.state.crm, requests
        finally:
            server.should_exit=True
            thread.join(15)
            app.state.formal_leads.directory.close()
            assert not thread.is_alive()


def verify(service,actor):
    cn=service.customers(actor,country_code='CN')
    assert cn['total']==1
    customer=cn['items'][0]
    data=customer['value']
    assert data['name']=='合成管桩企业' and data['status']=='prospect'
    assert data['provenance']['kind']=='manual'
    assert data['independent_basis']=='客户直接提供'
    assert [s['name'] for s in data['sites']]==['甲厂','乙厂']
    a,b=(s['id'] for s in data['sites'])
    assert [(c['site_id'],c['role'],c['primary']) for c in data['contacts']]==[(a,'技术负责人',True),(b,'采购负责人',True)]
    assert [(d['site_id'],d['product']) for d in data['demands']]==[(a,'管桩免压蒸掺合料'),(b,'超级粉煤灰')]
    assert data['demands'][1]['quantity'] is None
    assert service.agenda(actor,site_id=b,bucket='history')['total']==0
    events=service.agenda(actor,customer_id=customer['id'],bucket='history')['items']
    assert len(events)==4
    nxt,done,moved,first=[e['value'] for e in events]
    assert all(e['value']['site_id']==a for e in events)
    assert first['due_at']!=moved['due_at'] and first['remind_at']!=moved['remind_at']
    assert moved['supersedes']==events[-1]['id'] and done['supersedes']==events[2]['id']
    assert done['status']=='completed' and done['result']=='已确认甲厂技术需求'
    assert done['successor_id']==events[0]['id'] and nxt['method']=='wechat'
    assert nxt['content']=='微信回访甲厂' and nxt['status']=='planned'
    assert service.agenda(actor)['total']==1 and service.agenda(actor,bucket='due')['total']==0
    assert service.agenda(actor,country_code='SG',bucket='history')['items'][0]['value']['status']=='cancelled'
    assert service.agenda(actor,country_code='SG')['total']==0
    my=service.customers(actor,country_code='MY',status='active',text='合成自定义产品')
    assert my['total']==1 and my['items'][0]['value']['demands'][0]['site_id'] is None
    for cc in MARKETS:
        assert service.stats(actor,cc)['customers']==1
    return dict(markets={cc:1 for cc in MARKETS},cn_customers=1,sites=2,contacts=2,demands=2,
                cn_history=4,visits_completed=1,pending=1,due=0,other_site_activity=0,
                sg_cancelled=1,my_company_demand=True)


def verify_pagination(home,binding,actor):
    """Supplement only after both unseeded customer journeys have been checked."""
    with host(home,binding) as (service,requests):
        company=service.customers(actor,country_code='VN')['items'][0]
        stamp=datetime.now().astimezone().replace(second=0,microsecond=0)
        for i in range(36):
            due=stamp+timedelta(days=4,minutes=i) if i<35 else stamp.replace(hour=0,minute=0)
            service.write_followup(actor,str(uuid4()),FollowupWrite(customer_id=company['id'],
                due_at=due,method='phone',content=f'跨页隔离计划 {i:02}'))
        counts=service.agenda(actor)['counts']
        assert counts==dict(pending=37,today=1,upcoming=36,overdue=1,due=1)
        subprocess.run(['node',str(ROOT/'desktop/scripts/verify-crm-daily.mjs'),
                        str(home/'desktop-connection.json'),'pages'],check=True,timeout=180,
                       env=dict(os.environ,TEMP=str(home.parents[2]),TMP=str(home.parents[2]),TMPDIR=str(home.parents[2])))
        assert not any(method!='GET' and status<300 for (method,status) in requests)
        assert service.agenda(actor)['counts']==counts
        return dict(seed_via_service=36,windows_ui_writes=0,pages=[30,7],counts=counts)


def main():
    assert sys.platform=='win32' and EXE.is_file() and EXE.stat().st_nlink==1
    (ROOT/'.pytest-tmp').mkdir(exist_ok=True)
    original=ws.ROOT
    temp=tempfile.TemporaryDirectory(prefix='crm02-',dir=ROOT/'.pytest-tmp')
    try:
        folder=Path(temp.name).resolve()
        home,binding,actor=provision(folder)
        checks={}
        for phase in ['create','reopen']:
            with host(home,binding) as (service,requests):
                if phase=='create':
                    assert service.customers(actor,country_code='CN')['total']==0
                else:
                    assert verify(service,actor)==checks['create']
                print('Isolated API ready:',phase,flush=True)
                subprocess.run(['node',str(ROOT/'desktop/scripts/verify-crm-daily.mjs'),
                                str(home/'desktop-connection.json'),phase],check=True,timeout=300,
                               env=dict(os.environ,TEMP=str(folder),TMP=str(folder),TMPDIR=str(folder)))
                checks[phase]=verify(service,actor)
                writes=sum(n for (method,status),n in requests.items() if method!='GET' and status<300)
                print('native',phase,checks[phase],'writes',writes,flush=True)
                assert writes==(10 if phase=='create' else 0)
            with closing(sqlite3.connect((home/'crm.sqlite3').as_uri()+'?mode=ro',uri=True)) as con:
                assert con.execute('PRAGMA quick_check').fetchone()[0]=='ok'
                assert con.execute('SELECT count(*) FROM crm_receipts').fetchone()[0]==10
                assert con.execute('SELECT count(*) FROM crm_active_links').fetchone()[0]==0
        pages=verify_pagination(home,binding,actor)
        with closing(sqlite3.connect((home/'worker.sqlite3').as_uri()+'?mode=ro',uri=True)) as con:
            assert con.execute('SELECT count(*) FROM provider_usage').fetchone()[0]==0
        summary=dict(synthetic=True,exe_sha256=sha256(EXE.read_bytes()).hexdigest(),checks=checks,provider_usage=0,
                     process_restarts=1,api_restarts=1,integrity='ok',receipts=10,separate_pagination=pages)
        (OUTPUT/'native'/'result.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    finally:
        ws.ROOT=original
        for attempt in range(40):
            gc.collect()
            try:
                temp.cleanup()
                break
            except PermissionError:
                if attempt==39:raise
                time.sleep(.5)


if __name__=='__main__':
    main()
