"""Isolated transport, reconciliation and restart cases. No external HTTP."""
from contextlib import closing
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
import json
import sqlite3
import sys
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
import requests
from urllib3.exceptions import SSLError

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import dev_cidb
import dev_lead_refresh as refresh
from dev_refresh_sources import Batch
from test_lead_refresh_transport import interrupted_body
from test_lead_refresh import Clocked, T, DAY
from verdantrock_leads.multi_source.usage import UsageLedger
from verdantrock_leads.worker.contracts import WorkerError


def response(status=200,body=b'%PDF-1.7 synthetic'):
    reply=requests.Response()
    reply.status_code=status
    reply._content=body
    reply._content_consumed=True
    return reply


@pytest.fixture
def rig(tmp_path,monkeypatch):
    path=tmp_path/'fixture.sqlite3'
    ledger=UsageLedger(path)
    provider=dev_cidb.Certification.__new__(dev_cidb.Certification)
    worker=SimpleNamespace(path=path,store=ledger,clock=lambda:rig_state.now,_emergency_gate=Mock())
    provider.worker=worker
    provider.check=Mock()
    provider.endpoint=lambda _: 'https://fixture.invalid/book'
    provider.audit=Mock()
    session=Mock()
    session.get.return_value=response()
    control=Mock()
    monkeypatch.setattr(requests,'Session',lambda:session)
    monkeypatch.setattr(dev_cidb,'UsageLedger',lambda *a,**kw:UsageLedger(*a,clock=worker.clock,**kw))
    def start():
        return provider.fetcher({'daily':2,'interval':3},SimpleNamespace(employee_id='fixture'),
                              str(uuid4()),Mock(),maintenance=control)[0]
    def status():
        with closing(ledger.connect()) as db:
            return db.execute('SELECT id,status FROM provider_usage ORDER BY id').fetchall()
    rig_state=SimpleNamespace(provider=provider,now=T,ledger=ledger,start=start,status=status,
                              maintenance=control,session=session)
    return rig_state


def phases(rig):
    return [call.args[1] for call in rig.maintenance.transport.call_args_list]


@pytest.mark.parametrize('partial',[False,True])
def test_incomplete_receipt_does_not_admit_or_expose_partial_bytes(rig,partial):
    rig.session.get.return_value=interrupted_body(SSLError('sensitive detail'),partial)
    with pytest.raises(WorkerError,match='unsafe_resume'):
        rig.start()('book')
    assert rig.status()==[(1,'reserved')]
    rig.maintenance.received.assert_not_called()
    assert phases(rig)[-1]=='response_interrupted'
    kind,record=rig.provider.audit.call_args.args[-2:]
    assert kind=='cidb_reject' and record['usage']==1
    assert record['rejection']['stage']=='transport'
    proof=record['fingerprint']
    assert proof['body_state']=='incomplete' and proof['http_status']==200
    assert proof['body_bytes']==(len(b'%PDF-1.7 fixture first chunk') if partial else 0)
    assert proof['body_sha256'] is None
    assert 'sensitive detail' not in json.dumps(record) and '%PDF' not in json.dumps(record)


@pytest.mark.parametrize('issue',[requests.ReadTimeout,requests.exceptions.SSLError,requests.ConnectionError])
def test_unknown_send_is_fenced_without_inventing_a_response(rig,issue):
    rig.session.get.side_effect=issue('private message')
    with pytest.raises(WorkerError,match='unsafe_resume'):
        rig.start()('book')
    assert phases(rig)[-1]=='send_unknown' and rig.status()==[(1,'reserved')]
    record=rig.provider.audit.call_args.args[-1]
    assert record['rejection']['code']=='send_unknown' and 'fingerprint' not in record
    assert 'private message' not in json.dumps(record)
    rig.now+=DAY
    with pytest.raises(WorkerError,match='unsafe_resume'):
        rig.start()('book')
    assert rig.session.get.call_count==1 and rig.status()==[(1,'reserved')]


def test_connection_timeout_and_local_preflight_are_distinct(rig):
    rig.maintenance.fence.side_effect=WorkerError('plan_paused')
    with pytest.raises(WorkerError,match='plan_paused'):
        rig.start()('book')
    assert phases(rig)[-1]=='before_send_failed'
    rig.session.get.assert_not_called()
    rig.maintenance.fence.side_effect=None
    rig.now+=DAY
    rig.session.get.side_effect=requests.ConnectTimeout()
    with pytest.raises(WorkerError,match='task_timeout'):
        rig.start()('book')
    assert phases(rig)[-1]=='connect_failed'
    assert refresh.result({'target'},{},['task_timeout'],1,T)['retry']
    rig.now+=DAY
    rig.session.get.side_effect=None
    assert rig.start()('book')==b'%PDF-1.7 synthetic'
    assert rig.status()==[(1,'network_error'),(2,'network_error'),(3,'ok')]


@pytest.mark.parametrize('point',['receipt','ledger'])
def test_ambiguous_local_failure_after_complete_body_is_not_retryable(rig,point,monkeypatch):
    if point=='receipt':
        rig.provider.audit.side_effect=sqlite3.OperationalError('database is locked')
    else:
        monkeypatch.setattr(UsageLedger,'finish',Mock(side_effect=sqlite3.OperationalError('busy')))
    with pytest.raises(WorkerError,match='unsafe_resume'):
        rig.start()('book')
    assert phases(rig)[-1]==('receipt_failed' if point=='receipt' else 'settlement_failed')
    assert rig.status()==[(1,'reserved')]
    rig.maintenance.received.assert_not_called()
    rig.now+=DAY
    with pytest.raises(WorkerError,match='unsafe_resume'):
        rig.start()('book')
    assert rig.session.get.call_count==1


def test_late_settlement_cannot_overwrite_other_ticket_or_terminal_state(rig):
    rig.start()('book')
    with closing(rig.ledger.connect()) as db:
        binding=db.execute('select provider,run_id,operation from provider_usage').fetchone()
    for expected in (binding,(binding[0],str(uuid4()),binding[2])):
        with pytest.raises(dev_cidb.ProviderError):
            rig.ledger.finish(1,'network_error',expected=expected)
    assert rig.status()==[(1,'ok')]


def test_stale_command_does_not_clear_preexisting_unknown(rig):
    rig.start()('book')
    with closing(rig.ledger.connect()) as db, db:
        db.execute("update provider_usage set status='UNKNOWN' where id=1")
        binding=db.execute('select provider,run_id,operation from provider_usage').fetchone()
    with pytest.raises(dev_cidb.ProviderError):
        rig.ledger.finish(1,'ok',expected=binding)
    assert rig.status()==[(1,'UNKNOWN')]


def test_complete_server_failure_can_retry_once_but_truncated_500_cannot(rig):
    rig.session.get.return_value=response(500,b'')
    with pytest.raises(WorkerError,match='api_http_error'):
        rig.start()('book')
    assert rig.status()==[(1,'http_error')]
    rig.now+=DAY
    incomplete=interrupted_body(SSLError('broken'),False)
    incomplete.status_code=500
    rig.session.get.return_value=incomplete
    with pytest.raises(WorkerError,match='unsafe_resume'):
        rig.start()('book')
    assert rig.status()==[(1,'http_error'),(2,'reserved')]
    rig.now+=DAY
    with pytest.raises(WorkerError,match='unsafe_resume'):
        rig.start()('book')
    assert rig.session.get.call_count==2


def test_real_process_exit_leaves_original_ticket_and_blocks_replay(tmp_path):
    import subprocess
    from verdantrock_leads.worker.service import WorkerService
    # The child exits inside the actual requests stream, without unwinding any Python frame.
    program="""
from test_desktop_refresh012 import *
from verdantrock_leads.worker.service import WorkerService
from unittest.mock import patch
import os
home=Path(sys.argv[1])
w=WorkerService.create(home/'worker.sqlite3')
e=Clocked(home)
e.ops.worker=w
def dispatch(grant,cc,run,wanted,rev):
    p=dev_cidb.Certification.__new__(dev_cidb.Certification)
    p.worker=w
    p.check=lambda scope:None
    stream=response()
    def stop(*a):
        yield b'fixture'
        os._exit(37)
    stream.iter_content=stop
    controller=SimpleNamespace(fence=lambda:None,reserve=lambda *a:None,
        transport=lambda ticket,phase:e.checkpoint(run,ticket,phase))
    with patch.object(requests.Session,'get',return_value=stream):
        fetch,_=p.fetcher(dict(daily=2,interval=3),SimpleNamespace(employee_id='fixture'),run,lambda *a:None,maintenance=controller)
        fetch('book')
e.dispatch=dispatch
e.tick()
"""
    child=subprocess.run([sys.executable,'-B','-c',program,str(tmp_path)],cwd=Path(__file__).parent,
                         capture_output=True,text=True,timeout=60)
    assert child.returncode==37,child.stderr
    worker=WorkerService(tmp_path/'worker.sqlite3')
    def restart():
        e=Clocked(tmp_path)
        e.ops.worker=worker
        return e
    e=restart()
    with worker.store.connect() as db:
        row=db.execute('SELECT id,run_id,status FROM provider_usage').fetchone()
        assert row['status']=='reserved'
    assert e.load()['running']['id']==row['run_id']
    e.tick()
    item=next(r for r in e.load()['history'] if r['run']==row['run_id'])
    assert item['requests']==1 and item['review']==2 and not item['retry']
    assert item['phases']=={str(row['id']):'receiving'}
    assert 'phases' not in e.describe()['history'][0]
    assert e.calls==[('vn',2),('cn',2)]
    restored=restart()
    # The fixture stores simulated successful admissions in memory.
    # Reopen with the new deadlines from the two unaffected sources.
    restored.dates=e.dates
    restored.t+=DAY
    restored.tick()
    assert not restored.calls
    assert len([r for r in restored.load()['history'] if r['run']==row['run_id']])==1
    with worker.store.connect() as db:
        assert [tuple(r) for r in db.execute('SELECT id,run_id,status FROM provider_usage')]==[tuple(row)]


@pytest.fixture
def scheduled(tmp_path,monkeypatch):
    import dev_cidb_review
    import dev_refresh_sources as sources
    from dev_refresh_review import targets
    from test_cidb import fixture_record
    from dev_company_records import CompanyRecords
    from verdantrock_leads.management.service import ManagementService
    from verdantrock_leads.management.contracts import EmployeeWrite
    from verdantrock_leads.worker.service import WorkerService
    db=ManagementService.create(tmp_path/'management.sqlite3',isolated_root=tmp_path)
    actor=db.bootstrap_employee(EmployeeWrite(issuer='https://fixture.invalid',subject='fixture',
        display_name='Fixture',role='admin',countries=['SG']))
    owner=SimpleNamespace(service=db,directory=tmp_path,_current=lambda _:actor)
    worker=WorkerService.create(tmp_path/'worker.sqlite3')
    p=dev_cidb.Certification(owner,{},owner._current)
    stamp=worker.clock()
    scope=dev_cidb_review.policy(dict(owner=actor['id']),'fixture',stamp-27*DAY)
    monkeypatch.setattr(dev_cidb.Certification,'policy_reader',staticmethod(lambda *_:scope))
    store=CompanyRecords.create(tmp_path/'fixture.db','temporary')
    for mod in (sources,refresh):
        monkeypatch.setattr(mod,'installed',lambda *_:store)
    def pages(road):
        return [(376,fixture_record(1,'Alpha SDN BHD','1251226PK1001','Ready Mix Concrete','25/12/2038',addr=road))]
    rows,stats=sources.parse_pages(pages('Old Road'),stamp.date())
    p.admit(*p.authorize(),rows,stats,stamp-27*DAY,[],[],lambda *_:None)
    section=targets(p,'my',store)
    assert len(section['targets'])==1
    g=dict(binding=scope['binding'],issued_at=stamp.isoformat(),revision='fixture',
           sources={cc:section for cc in refresh.MARKETS})
    for mod in (sources,refresh):
        monkeypatch.setattr(mod,'decision',lambda *_:g)
    get=Mock(side_effect=[response(),response(404,b'')])
    monkeypatch.setattr(requests.Session,'get',get)
    monkeypatch.setattr(UsageLedger,'wait_seconds',lambda *_:0)
    monkeypatch.setattr(sources,'pages',lambda *a,**kw:pages('New Road'))
    ops=SimpleNamespace(owner=owner,worker=worker,connection={})
    engine=refresh.Engine(ops)
    engine.command(str(uuid4()),dict(revision=0,settings=dict(refresh.initial()['settings'],
        sources=dict(my=True,cn=False,vn=False))))
    return SimpleNamespace(engine=engine,ops=ops,provider=p,db=db,worker=worker,get=get)


@pytest.mark.parametrize('when',['rollback','postcommit','wrong_binding'])
def test_formal_transaction_failure_and_restart_verify_original_receipt(scheduled,when,monkeypatch):
    s=scheduled
    command=s.db._command
    def fail(*args,**kwargs):
        if args[3]=='cidb_formal_admit':
            if when=='rollback':
                raise sqlite3.OperationalError('writer busy')
            command(*args,**kwargs)
            raise SystemExit('isolated crash after durable commit')
        return command(*args,**kwargs)
    monkeypatch.setattr(s.db,'_command',fail)
    if when=='rollback':
        s.engine.tick()
        status=s.engine.describe()['sources']['my']['result']
        assert status['success']==0 and status['review']==1 and not status['retry']
        assert 'write_failed' in status['stages']
        assert s.provider.read()[0]['address']=='Old Road'
    else:
        with pytest.raises(SystemExit):
            s.engine.tick()
        run=s.engine.load()['running']['id']
        if when=='wrong_binding':
            with s.db.connect(True) as con:
                con.execute("UPDATE commands SET digest='mismatch' WHERE operation_id=?",(run,))
        e=refresh.Engine(s.ops)
        e.tick()
        item=next(r for r in e.load()['history'] if r['run']==run)
        if when=='postcommit':
            assert item['success']==1 and item['review']==0 and item['recovered']
            assert s.provider.read()[0]['address']=='New Road'
        else:
            assert item['success']==0 and item['review']==1 and not item['retry']
    refresh.Engine(s.ops).tick()
    assert s.get.call_count==2


def test_receipt_db_lock_does_not_trigger_new_transport_or_leak_error(scheduled,monkeypatch):
    s=scheduled
    cmd=s.db._command
    def fail(*args,**kw):
        if args[3]=='cidb_receive':
            raise sqlite3.OperationalError('sensitive local exception')
        return cmd(*args,**kw)
    monkeypatch.setattr(s.db,'_command',fail)
    s.engine.tick()
    item=s.engine.load()['history'][-1]
    assert item['review']==1 and 'receipt_failed' in item['stages']
    assert set(item['phases'].values())=={'receipt_failed'}
    assert not item['retry'] and s.get.call_count==2
    assert 'sensitive local exception' not in json.dumps(s.engine.describe())
    assert not s.engine.describe()['sources']['my']['can_reserve']
    with s.worker.store.connect() as db:
        assert [r[0] for r in db.execute("select status from provider_usage")]==['reserved','reserved']


def test_receipt_retries_only_local_sql_with_original_receive_time(scheduled,monkeypatch):
    s=scheduled
    cmd=s.db._command
    attempted=[]
    def busy(*args,**kw):
        if args[3]=='cidb_receive' and args[5]['channel']=='book':
            attempted.append((args[1],dict(args[5])))
            if len(attempted)==1:
                exc=sqlite3.OperationalError('busy')
                exc.sqlite_errorcode=sqlite3.SQLITE_BUSY
                raise exc
        return cmd(*args,**kw)
    monkeypatch.setattr(s.db,'_command',busy)
    s.engine.tick()
    assert s.get.call_count==2 and len(attempted)==2 and attempted[0]==attempted[1]
    proof=attempted[0][1]
    with s.db.connect() as db:
        row=db.execute("select value from objects where kind='formal_lead_admission_my'").fetchone()[0]
        ref=json.loads(row)['cidb_ref']
        assert ref['received_at']==proof['received_at']
        assert ref['usage']==[proof['usage_id']]
        assert db.execute("select count(*) from objects where kind='cidb_receive'").fetchone()[0]==2


def test_refresh_history_exposes_only_matching_ticket_phase():
    from dev_collection_records import refresh_records
    run=str(uuid4())
    s={'history':[dict(at=T.isoformat(),cc='vn',run=run,success=0,failed=0,review=1,requests=1,
                       phases={'4':'response_interrupted','5':'sensitive diagnostic'},
                       stages=['response_interrupted','sensitive diagnostic'])]}
    row=dict(kind='request',provider='vn_provincial',run=run,id='4',status='reserved')
    rows=[row,dict(row,run=str(uuid4())),dict(row,provider='cidb'),dict(row,id='5')]
    refresh_records(s,set(),'requests',rows)
    assert all('stage' not in i for i in rows)
    refresh_records(s,{'vn_provincial'},'requests',rows)
    assert row['stage']=='response_interrupted'
    assert all('stage' not in i for i in rows[1:])
    runs=refresh_records(s,{'vn_provincial'},'runs',[])
    assert runs[0]['stages']==['response_interrupted']
    assert 'sensitive' not in json.dumps(rows+runs)


def test_unknown_admission_readback_preserves_evidence(scheduled,monkeypatch):
    s=scheduled
    command=s.db._command
    def crash(*args,**kw):
        value=command(*args,**kw)
        if args[3]=='cidb_formal_admit':raise SystemExit
        return value
    monkeypatch.setattr(s.db,'_command',crash)
    with pytest.raises(SystemExit):
        s.engine.tick()
    run=s.engine.load()['running']['id']
    retry=refresh.Engine(s.ops)
    # A busy reader must not imply that the transaction failed or that another GET is safe.
    monkeypatch.setattr(refresh,'committed_update',Mock(side_effect=sqlite3.OperationalError('busy')))
    retry.tick()
    row=next(r for r in retry.load()['history'] if r['run']==run)
    assert row['review']==1 and 'write_unknown' in row['stages']
    assert s.get.call_count==2 and not row['retry']


def test_proven_connect_failure_retries_once_across_midnight(scheduled,monkeypatch):
    s=scheduled
    clock=[s.worker.clock()]
    s.engine.clock=lambda:clock[0]
    s.get.side_effect=requests.ConnectTimeout()
    # Newly created source adapters have their own worker. Advance all three clocks together.
    init=dev_cidb.Certification.__init__
    def with_clock(self,*args):
        init(self,*args)
        self.worker.clock=s.engine.clock
    monkeypatch.setattr(dev_cidb.Certification,'__init__',with_clock)
    monkeypatch.setattr(dev_cidb,'UsageLedger',lambda *a,**kw:UsageLedger(*a,clock=s.engine.clock,**kw))
    s.engine.tick()
    assert s.get.call_count==2
    assert s.engine.describe()['sources']['my']['result']['retry']
    for idx in [1,2,3]:
        clock[0]+=DAY
        s.engine.tick()
        assert s.get.call_count==4
    assert not s.engine.load()['sources']['my']['result']['retry']
    with s.worker.store.connect() as db:
        assert [r[0] for r in db.execute('select status from provider_usage')]==['network_error']*4


def test_short_identity_encoded_stream_is_not_a_complete_receive(rig):
    reply=response()
    reply.headers['Content-Length']=str(len(reply.content)+40)
    rig.session.get.return_value=reply
    with pytest.raises(WorkerError,match='unsafe_resume'):
        rig.start()('book')
    assert phases(rig)[-1]=='response_interrupted' and rig.status()==[(1,'reserved')]
    rig.maintenance.received.assert_not_called()


def test_transport_all_manual_reservation_and_stale_schedule_share_the_fence(scheduled):
    s=scheduled
    s.get.side_effect=lambda *a,**kw:interrupted_body(SSLError('fixture'),True)
    s.engine.tick()
    assert s.get.call_count==2
    original=s.engine.load()
    assert set(original['history'][-1]['phases'].values())=={'response_interrupted'}
    assert not original['sources']['my']['result']['retry']
    for attempt in [dict(reserve='my'),dict(now=True,source='my')]:
        with pytest.raises(WorkerError,match='unsafe_resume'):
            s.engine.command(str(uuid4()),dict(revision=1,**attempt))
    next_engine=refresh.Engine(s.ops)
    next_engine.clock=lambda:s.worker.clock()+DAY
    next_engine.command(str(uuid4()),dict(revision=1,now=True))
    next_engine.tick()
    # A previously valid appointment may coexist with later unresolved manual work.
    stale=next_engine.load()
    stale['reservation']=dict(cc='my',at=stale['next'],grant='fixture',key=str(uuid4()))
    next_engine.save(stale)
    next_engine.clock=lambda:s.worker.clock()+3*DAY
    next_engine.tick()
    assert not next_engine.load().get('reservation')
    assert next_engine.load()['history']==original['history']
    assert s.get.call_count==2
    with s.worker.store.connect() as db:
        assert [r[0] for r in db.execute('SELECT status FROM provider_usage')]==['reserved','reserved']


def test_failure_after_successful_command_returns_proved_commit(scheduled,monkeypatch):
    s=scheduled
    command=s.db._command
    def interrupted(*args,**kw):
        result=command(*args,**kw)
        if args[3]=='cidb_formal_admit':raise sqlite3.OperationalError('ack unavailable')
        return result
    monkeypatch.setattr(s.db,'_command',interrupted)
    s.engine.tick()
    outcome=s.engine.describe()['sources']['my']['result']
    assert outcome['success']==1 and outcome['recovered'] and not outcome['retry']
    assert s.get.call_count==2
    assert s.provider.read()[0]['address']=='New Road'


def test_failed_after_receipt_does_not_confirm_an_unbound_write(scheduled,monkeypatch):
    s=scheduled
    command=s.db._command
    def interrupted(*args,**kw):
        result=command(*args,**kw)
        if args[3]=='cidb_formal_admit':
            with s.db.connect(True) as db:
                db.execute('update commands set digest=? where operation_id=?',('mismatch',args[1]))
            raise sqlite3.OperationalError('ack unavailable')
        return result
    monkeypatch.setattr(s.db,'_command',interrupted)
    s.engine.tick()
    row=s.engine.describe()['sources']['my']['result']
    assert row['success']==0 and row['review']==1 and 'write_unknown' in row['stages']
    assert s.get.call_count==2


def test_response_metadata_and_rejections_only_join_exact_usage(scheduled):
    from dev_collection_records import read_records
    s=scheduled
    s.get.side_effect=[interrupted_body(SSLError('private fixture'),True),requests.ReadTimeout('private')]
    s.engine.tick()
    _,actor=s.provider.authorize()
    with s.worker.store.connect() as worker,s.db.connect() as db:
        items=read_records(worker,db,actor,{'cidb'},'requests')
        assert not read_records(worker,db,actor,set(),'requests')
    items.sort(key=lambda r:r['id'])
    assert len(items)==2 and items[0]['stage']=='response_interrupted' and items[0]['http']==200
    assert items[1]['stage']=='send_unknown' and 'http' not in items[1]
    assert all(i['status']=='reserved' for i in items)
    assert 'private' not in json.dumps(items)


def test_real_loopback_eof_never_replays_after_reopen(tmp_path):
    """A real TCP peer, short Content-Length body and real requests adapter. Local only."""
    from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
    from threading import Thread
    calls=[]
    class LocalPeer(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass
        def do_GET(self):
            calls.append(self.path)
            self.send_response(200)
            self.send_header('Content-Type','application/octet-stream')
            self.send_header('Content-Length','131072')
            self.end_headers()
            self.wfile.write(b'x'*65540)
            self.close_connection=True
    ledger=UsageLedger(tmp_path/'local.sqlite3')
    worker=SimpleNamespace(path=ledger.path,store=ledger,clock=lambda:T,_emergency_gate=lambda *args:None)
    with ThreadingHTTPServer(('127.0.0.1',0),LocalPeer) as host:
        thread=Thread(target=host.serve_forever,daemon=True)
        thread.start()
        try:
            for attempt in range(2):
                p=dev_cidb.Certification.__new__(dev_cidb.Certification)
                p.worker=worker
                p.check=lambda scope:None
                p.audit=Mock()
                p.endpoint=lambda _:f'http://127.0.0.1:{host.server_port}/fixture'
                fetch,attempts=p.fetcher(dict(daily=2,interval=3),SimpleNamespace(employee_id='fixture'),
                                         str(uuid4()),lambda *args:None)
                with pytest.raises(WorkerError,match='unsafe_resume'):
                    fetch('book')
                if attempt==0:
                    fp=p.audit.call_args.args[-1]['fingerprint']
                    assert fp['http_status']==200 and fp['body_state']=='incomplete'
                    assert fp['body_bytes']==65536 and fp['body_sha256'] is None
                else:
                    assert not attempts
                    p.audit.assert_not_called()
            assert calls==['/fixture']
            assert ledger.summary()['by_sku'][0]['status']=='reserved'
        finally:
            host.shutdown()
            thread.join(5)


def test_busy_sqlite_receipt_rolls_back_without_reissuing_http(scheduled,monkeypatch):
    """Hold a real IMMEDIATE writer across the bounded local retry window."""
    s=scheduled
    original=sqlite3.connect
    db_url=s.db.path.as_uri()+'?mode=rw'
    def short_busy_timeout(*args,**kw):
        if str(args[0])==db_url:
            kw['timeout']=0.05
        return original(*args,**kw)
    monkeypatch.setattr(sqlite3,'connect',short_busy_timeout)
    with closing(original(s.db.path)) as writer:
        writer.execute('BEGIN IMMEDIATE')
        s.engine.tick()
        writer.rollback()
    stats=s.engine.describe()['sources']['my']
    assert stats['unconfirmed']==2 and not stats['can_reserve']
    assert stats['result']['stages']==['receipt_failed']
    assert s.get.call_count==2 and s.provider.read()[0]['address']=='Old Road'
    with s.db.connect() as db:
        assert db.execute("select count(*) from objects where kind='cidb_receive'").fetchone()[0]==0
    with s.worker.store.connect() as db:
        assert [x[0] for x in db.execute('select status from provider_usage')]==['reserved','reserved']
    refresh.Engine(s.ops).tick()
    assert s.get.call_count==2
