"""Open only an isolated WebView and synthetic maintenance schedule for native acceptance."""
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import timedelta
from unittest.mock import patch
import os
import subprocess
import threading
import socket
import time
import uvicorn
import desktop_crm02_host as base
from test_lead_refresh import Clocked,T
from fastapi.responses import JSONResponse

ROOT=Path(__file__).resolve().parents[1]


def run(folder):
    home,binding,_=base.provision(folder)
    pending=os.environ.get('VERDANTROCK_PENDING_TEST')=='1'
    transport=pending and os.environ.get('VERDANTROCK_REFRESH_TEST')=='1'
    path='refresh012/bin' if transport else 'refresh011/live/bin' if pending else 'refresh011/bin'
    binary=ROOT/'.desktop-tools'/path/'verdantrock-desktop.exe'
    assert binary.is_file() and binary.stat().st_nlink==1 and home.resolve().is_relative_to(folder)
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0))
        listener.listen()
        config=base.ws.read_json(home/'desktop-connection.json')
        config['port']=listener.getsockname()[1]
        settings=base.ws.read_json(home/'settings.json')
        base.ws.atomic_json(home/'settings.json',dict(settings,port=config['port']))
        base.ws.atomic_json(home/'desktop-connection.json',config)
        registry=base.RightsRegistry(base.ManagementService(home/'management.sqlite3',isolated_root=home),binding)
        class ReminderFixture(Clocked):
            def grant(self):
                decision=super().grant()
                for cc in ('vn','my'):
                    decision['sources'][cc]['end']=(self.t+timedelta(days=9)).isoformat()
                return decision
            def already_checked(self,cc,now):
                return cc=='my' and now>T
        engine=ReminderFixture(home)
        engine.behavior=dict(my='unsafe_resume',vn='handler_failed') if pending else dict(vn='partial')
        with patch('dev_lead_refresh.Engine',lambda ops:engine):
            app=base.create_safe_api(home,config,candidate_stores={'rights_registry':registry},operational=True)
        assert app.state.lead_refresh is engine
        @app.middleware('http')
        async def isolated(request,call_next):
            if request.url.path.startswith('/v1/acra-') or (request.method!='GET' and request.url.path!='/v1/lead-refresh'):
                return JSONResponse({},403)
            return await call_next(request)
        server=uvicorn.Server(uvicorn.Config(app,access_log=False,log_level='warning'))
        t=threading.Thread(target=server.run,kwargs={'sockets':[listener]},daemon=True)
        t.start()
        try:
            for _ in range(150):
                if server.started:break
                time.sleep(.1)
            assert server.started
            engine.tick()
            assert len(engine.calls)==3
            if pending:
                from uuid import uuid4
                from verdantrock_leads.multi_source.usage import UsageLedger
                from verdantrock_leads.multi_source.config import Limits
                engine.ops.worker=base.WorkerService(home/'worker.sqlite3')
                ledger=UsageLedger(engine.ops.worker.path,initialize=False,clock=engine.clock)
                fixture=engine.load()
                outcomes={r['cc']:r for r in fixture['history']}
                for cc,source,key,stage in [('my','cidb','book','response_interrupted'),
                                             ('my','cidb','book2024','receipt_failed'),
                                             ('vn','vn_provincial','conformity_1','send_unknown')]:
                    row=outcomes[cc]
                    ticket=ledger.reserve(source,row['run'] if transport else str(uuid4()),key,'public',0,
                        Limits(max_requests_per_run=2,max_requests_per_day=80,min_interval_seconds=3,monthly_budget_usd=0))
                    if transport:
                        row.setdefault('phases',{})[str(ticket)]=stage
                        row.setdefault('stages',[]).append(stage)
                        row['requests']=len(row['phases'])
                        fixture['sources'][cc]['result'].update(stages=row['stages'],requests=row['requests'])
                if transport:engine.save(fixture)
            engine.t+=timedelta(days=1)
            engine.start()
            env=dict(os.environ,VERDANTROCK_D13_CONFIG=str(home/'desktop-connection.json'),
                     WEBVIEW2_USER_DATA_FOLDER=str(folder/'view'))
            for k in ('VERDANTROCK_ACRA_RIGHTS_ROOT','VERDANTROCK_DEV_ROOT','VERDANTROCK_DEV_ROLE',
                      'VERDANTROCK_DEV_CANDIDATE','WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS'):
                env.pop(k,None)
            print('Starting isolated maintenance, pending fixture:',pending,flush=True)
            code=subprocess.call([str(binary)],cwd=ROOT/'desktop',env=env)
            print('native exit',code,'synthetic settings changes',engine.describe()['revision'],'synthetic calls',len(engine.calls))
            assert code==0
            if pending:
                assert len(engine.calls)==3 and not engine.load().get('reservation')
                assert ledger.summary()['requests']==3
            assert engine.calls[:3]==[('my',2),('vn',2),('cn',2)]
            print('Source calls in order',engine.calls,'pending single check',bool(engine.load().get('reservation')))
            assert not engine.load().get('manual') and not engine.load()['running']
        finally:
            engine.close()
            server.should_exit=True
            t.join(10)
            app.state.formal_leads.directory.close()


if __name__=='__main__':
    with TemporaryDirectory(prefix='refresh01-',dir=ROOT/'.pytest-tmp',ignore_cleanup_errors=True) as t:
        run(Path(t).resolve())
