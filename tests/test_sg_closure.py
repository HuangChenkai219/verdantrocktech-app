"""Isolated daily-dispatch contract. All store bindings, the clock and upstream are test-owned."""
import argparse
import json
import os
from contextlib import nullcontext
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
import requests

from test_acra_c_observed_live_bridge import bridge, forbid_external_http
from test_acra_c_metadata import response_data
from test_m1_application import stores
from test_task5_2_5_batch import payload
from verdantrock_leads.api.auth import Principal
from verdantrock_leads.worker import acra_standing as standing
from verdantrock_leads.worker.acra_provider import OfflineAcraTransport
from verdantrock_leads.worker.autonomy import CollectionControlService
from verdantrock_leads.worker.collection_live import (
    append_policy, approve_collection_rights, collection_terms, last_batch, pilot_datasets, summary)
from verdantrock_leads.worker.contracts import WorkerError
from verdantrock_leads.worker.service import WorkerService


def schedule_args(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument('--acra-automation', choices=['configure'], required=True)
    parser.add_argument('--automation-operation', type=UUID, required=True)
    parser.add_argument('--collection-shard', action='append', choices=['A'], required=True)
    parser.add_argument('--collection-query', action='append')
    parser.add_argument('--auto-enabled', action='store_true')
    parser.add_argument('--joint-overture', action='store_true')
    parser.add_argument('--auto-time', action='append')
    parser.add_argument('--auto-timezone', default='UTC')
    parser.add_argument('--auto-missed', choices=['skip','coalesce'], default='skip')
    parser.add_argument('--desktop-parent')
    return parser.parse_args(argv)


@pytest.fixture
def daily(bridge, tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path('scripts').resolve()))
    import dev_acra_automation as host
    from verdantrock_leads.worker.runtime import ExecutionContext
    service, protocol, candidates, rights, _, previous, approve_stores, hashes, _ = bridge
    approve_stores()
    actor = Principal(employee_id=previous.employee,role='admin',countries=['SG'])
    mgmt = rights.management
    verify = lambda db: mgmt.get(actor.employee_id,con=db)
    start = service.clock().replace(hour=8,minute=0,second=0,microsecond=0)
    if start < service.clock():
        start += timedelta(days=1)
    now = [start]
    service.clock = rights.clock = lambda: now[0]
    def advance(context, seconds):
        now[0] += timedelta(seconds=seconds+.01)
        context.check()
    monkeypatch.setattr(ExecutionContext,'delay',advance)
    profile = next(p for p in pilot_datasets() if p.shard=='A')
    approve_collection_rights(rights,actor,str(uuid4()),collection_terms(),[profile],
                              verify_owner=verify,standing_scope=True)
    append_policy(rights,actor,str(uuid4()),verify_owner=verify)
    protocol.import_catalog([profile.model_dump()],source='official_page')
    standing.review(rights,actor,str(uuid4()),standing.StandingScope(shards=['A'],max_daily_slots=2),
                    verify_owner=verify)
    control=CollectionControlService(service,mgmt)
    stores=dict(candidate=candidates.path,protocol=protocol.path,rights_registry=rights,
                provisioned_hashes=hashes,content_enabled=True)
    def current(_):
        with mgmt.connect() as db:
            return verify(db)
    owner=SimpleNamespace(require_existing=current,_current=verify,_reusable=lambda *args:True,service=mgmt)
    state=SimpleNamespace(service=service,stores=stores,rights=rights,actor=actor,control=control,
                          calls=[],root=tmp_path,candidates=candidates,now=now,start=start)
    def local_targets(directory,*_,**kwargs):
        assert directory == tmp_path
        return owner,stores,rights,state.service
    monkeypatch.setattr(host,'_targets',local_targets)
    monkeypatch.setattr(host,'idle_or_safe_start',lambda *a,**k:nullcontext())
    meta=response_data()['data']
    meta.update(datasetId=profile.dataset_id,name=profile.name)
    fields=meta['columnMetadata']['metaMapping']
    for field in fields.values():
        field['dataType']='Text'
    fields['uen']['dataType']='Text (UEN)'
    fields['registration_incorporation_date']['dataType']='Date (YYYY-MM-DD)'
    raw=json.dumps({'code':0,'data':meta}).encode()
    replies=[(200,raw,'application/json'),(201,b'{"code":0,"data":{"message":"started"}}'),
             (201,b'{"code":0,"data":{"status":"SUCCESS","url":"https://data.gov.sg/test.csv"}}'),
             (200,payload(secondary='n.a.'),'text/csv'),(200,raw,'application/json')]
    offline=OfflineAcraTransport(replies)
    def offline_request(session,method,url,**options):
        assert not session.trust_env and options['verify'] and not options['allow_redirects']
        assert profile.dataset_id in url or url.endswith('test.csv')
        state.calls.append(method)
        return offline.request(method,url,**options)
    monkeypatch.setattr(requests.Session,'request',offline_request)
    def configure(argv):
        return host.native_action(tmp_path,{},schedule_args(argv),lambda *_:6)
    def tick():
        host.scheduled_tick(tmp_path,{},allow_dispatch=lambda:True)
        return summary(rights,state.service,candidates)
    def restart():
        state.service=WorkerService(service.path,clock=rights.clock)
        state.control=CollectionControlService(state.service,mgmt,bind=False)
    state.configure, state.tick, state.restart=configure,tick,restart
    return state


def save(daily, enabled):
    args=['--acra-automation','configure','--automation-operation',str(uuid4()),
          '--collection-shard','A','--auto-time','08:01','--auto-timezone','UTC',
          '--collection-query','23951:primary']
    if enabled:
        args.append('--auto-enabled')
    assert daily.configure(args)['state']=='configured'


def test_daily_saves_dispatches_once_survives_restart_and_stays_off(daily):
    save(daily,True)
    daily.tick()
    assert not daily.calls
    daily.restart()
    daily.now[0]=daily.start+timedelta(minutes=1)
    result=daily.tick()
    assert result['state']=='completed', result.get('error')
    assert len(daily.calls)==5
    execution=result['children'][0]['execution_id']
    assert daily.service.run(execution)['trigger_kind']=='schedule'
    assert daily.candidates.receipt(execution)['candidate_count']==1
    daily.restart()
    daily.tick()
    save(daily,False)
    daily.now[0]=daily.start+timedelta(days=1,minutes=1)
    daily.restart()
    daily.tick()
    assert len(daily.calls)==5
    assert not standing.configuration(daily.rights)['settings']['enabled']


def test_global_stop_prevents_due_batch_even_after_restart(daily):
    from verdantrock_leads.worker.autonomy_contracts import EmergencyBody
    save(daily,True)
    daily.control.emergency(daily.actor,str(uuid4()),EmergencyBody(provider='*',stopped=True,
                            reason='Isolated stop'),'0')
    daily.restart()
    daily.now[0]=daily.start+timedelta(minutes=1)
    try:
        daily.tick()
    except WorkerError as exc:
        assert exc.code=='emergency_stopped'
    assert not daily.calls
    assert not daily.service.history()
    assert not last_batch(daily.rights)
    daily.control.emergency(daily.actor,str(uuid4()),EmergencyBody(provider='*',stopped=False,
                            reason='Isolated reopen'),'1')
    daily.tick()
    assert not daily.calls and not last_batch(daily.rights)

@pytest.mark.skipif(os.environ.get('LEAD_CLOSURE_TEST')!='1', reason='requires packaged Windows WebView2')
def test_daily_desktop(daily, monkeypatch, stores):
    """Use the packaged Rust argv bridge against a disposable test-only Owner boundary."""
    import secrets
    import socket
    import subprocess
    from threading import Event, Thread
    from datetime import datetime, timezone
    import venv
    import dev_acra_automation as host
    from test_sg_overture import artifact, place, formal_worker, service, RangeSender
    from verdantrock_leads.worker.runtime import Worker
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse
    from fastapi.security import HTTPBearer
    import uvicorn
    from verdantrock_leads.api import acra_candidates
    from verdantrock_leads.api.auth import ApiError
    from dev_sg_bca_oneclick import Task, install, install_emergency
    from dev_lead_operations import LeadOperations

    # Every invocation is bound to this temporary directory. No production CLI,
    # source credentials, production Owner or Windows security dialogs are used.
    root=daily.root.resolve()
    map_runs=[]
    def dispatch_map(directory,connection,*,allow_dispatch):
        assert allow_dispatch()
        row=place('one')
        row['sources'][0]['dataset']='Krick'
        path,_=artifact(root,[row])
        body=path.read_bytes()
        worker,run,_=formal_worker(stores,RangeSender(body),len(body),
            regional=True,transient_footer_review=True,compact_projection=True,full_asset=True,commit_groups=True,
            existing=(WorkerService(daily.service.path),service(stores)))
        assert allow_dispatch()
        assert Worker(worker,lease_seconds=90).run_once(execution_id=run)
        receipt=worker.run(run)
        assert receipt['status']=='completed' and receipt['receipt']['processed_records']==1,receipt.get('error_code')
        map_runs.append(run)
    def tick():
        # The independent map lane observes the same instant, before the offline
        # ACRA transport advances the fixture clock by its throttle delays.
        host.joint_tick(root,{},lambda:True,dispatch_map)
        return daily.tick()
    assert root.is_relative_to(Path('.pytest-tmp').resolve())
    config=root/'test_tmp'/('d1_3_'+str(uuid4()))/'desktop-connection.json'
    config.parent.mkdir(parents=True)
    venv.EnvBuilder(symlinks=False,with_pip=False).create(root/'.venv')
    (root/'scripts').mkdir()
    (root/'scripts/dev_acra_c_rights.py').write_text("""
from pathlib import Path
import json,sys,http.client
assert sys.argv[1:3]==['--acra-automation','configure']
cfg,=(Path(__file__).resolve().parents[1]/'test_tmp').glob('d1_3_*/desktop-connection.json')
data=json.loads(cfg.read_text())
c=http.client.HTTPConnection('127.0.0.1',data['port'],timeout=12)
c.request('POST','/isolated/configure',json.dumps(sys.argv[1:]),{'Authorization':'Bearer '+data['token'],'Content-Type':'application/json'})
r=c.getresponse()
assert r.status==200
print(json.dumps(json.loads(r.read())))
""",encoding='utf8')
    token=secrets.token_hex(32)
    api=FastAPI()
    api.state.settings=SimpleNamespace(config_dir=Path('config').resolve(),isolated_root=root)
    api.state.owner_runtime=None
    api.state.acra_scheduler_ready=Event()
    api.state.acra_scheduler_ready.set()
    def authorize(request:Request):
        if request.headers.get('authorization')!='Bearer '+token:
            raise ApiError('unauthorized',401)
        return daily.actor
    def envelope(data):
        return dict(api_version='lead-http.v1',request_id=str(uuid4()),data=data)
    @api.exception_handler(ApiError)
    async def denied(request, exc):
        if request.method=='POST':
            print('isolated command rejected',exc.code,exc.status,flush=True)
        return JSONResponse(dict(api_version='lead-http.v1',request_id=str(uuid4()),
                                 error=dict(code=exc.code,fields=[])),status_code=exc.status)
    @api.get('/v1/health')
    def health():
        return envelope(dict(mode='development',startup_profile='DEV_LOCAL_NORMAL',status='ok',
                api_version='lead-http.v1',lead_contract='lead-collection.v1',worker_contract='lead-worker.v1',
                real_network_enabled=False))
    @api.get('/v1/session')
    def session(request:Request):
        return envelope(authorize(request).model_dump(mode='json'))
    @api.post('/isolated/configure')
    def configure(request:Request,argv:list[str]):
        authorize(request)
        return daily.configure(argv)
    # The candidate cleanup uses the fixture clock, never the Windows system clock.
    candidate_cls=acra_candidates.CandidateStore
    monkeypatch.setattr(acra_candidates,'CandidateStore',
        lambda path,**kw:candidate_cls(path,clock=daily.rights.clock,**kw))
    acra_candidates.install(api,require=lambda _:authorize,ok=lambda req,data:envelope(data),
        bearer=HTTPBearer(auto_error=False),verified_owner_session=True,candidate_stores=daily.stores)
    def fail_if_dispatched(update):
        raise WorkerError('source_rights')
    task=Task(fail_if_dispatched,synthetic=True)
    mgmt=daily.rights.management
    operations=LeadOperations(SimpleNamespace(service=mgmt,directory=root),{},lambda db:mgmt.get(daily.actor.employee_id,con=db))
    install(api,task,authorize,envelope,operations=operations)
    install_emergency(api,task,daily.control,lambda _:authorize,envelope)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));sock.listen()
        config.write_text(json.dumps(dict(port=sock.getsockname()[1],token=token,development_only=True,
            review_writes=True,expires_at=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat())),encoding='utf8')
        server=uvicorn.Server(uvicorn.Config(api,access_log=False,log_level='warning'))
        thread=Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
        thread.start()
        def window(phase):
            subprocess.run(['node','desktop/scripts/verify-bca-oneclick.mjs',str(config),phase],
                           timeout=150,check=True)
        try:
            window('configure')
            saved=standing.configuration(daily.rights)
            assert saved['settings']['enabled'] and saved['settings']['local_time']=='08:01'
            assert saved['settings']['joint_overture']
            tick()
            assert not daily.calls and not map_runs
            daily.restart()
            daily.now[0]=daily.start+timedelta(minutes=1)
            result=tick()
            assert len(map_runs)==1
            assert result['state']=='completed' and len(daily.calls)==5
            execution=result['children'][0]['execution_id']
            assert daily.candidates.receipt(execution)['candidate_count']==1
            assert daily.service.run(execution)['trigger_kind']=='schedule'
            daily.restart()
            tick()
            assert len(daily.calls)==5 and len(map_runs)==1
            window('stop')
            assert daily.service.emergency_state()['stopped']
            assert not standing.configuration(daily.rights)['settings']['enabled']
            daily.restart()
            daily.now[0]=daily.start+timedelta(days=1,minutes=1)
            tick()
            assert len(daily.calls)==5
            window('reopen')
            assert not daily.service.emergency_state()['stopped']
            tick()
            assert len(daily.calls)==5 and len(map_runs)==1
            daily.now[0]=daily.start+timedelta(days=100)
            window('expire')
            with daily.candidates.connect() as db:
                assert not db.execute('SELECT 1 FROM acra_c_candidate_cases WHERE observation_id IS NOT NULL').fetchone()
            assert daily.service.budget()['requests']>5
            print('Joint scheduled Worker receipts: ACRA 1, Overture 1, repeat 0, disabled 0')
            print('Verified schedule, restart, exact dispatch, disabled slot, emergency persistence and expiry.')
        finally:
            server.should_exit=True
            thread.join(5)
