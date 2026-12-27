"""Clock and dispatch boundaries for LEAD-REFRESH-01. Never change Windows time."""
from datetime import datetime, timedelta, timezone
import sys
from pathlib import Path
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from dev_lead_refresh import schedule, due, settings, initial, Engine

T=datetime(2027,1,10,1,tzinfo=timezone.utc)
DAY=timedelta(days=1)

def test_three_days_and_missed_run():
    expiry=T+3*DAY
    assert not due(expiry,T-timedelta(seconds=1),3)
    assert due(expiry,T,3)
    assert due(expiry,T+6*DAY,3)
    assert not due(expiry,T,2)
    assert schedule(T,24)==T+DAY

def test_options_exclude_unapproved_actions():
    base=initial()['settings']
    assert base['days']==3 and base['hours']==24
    for patch in (dict(days=True),dict(days=0),dict(hours=0),dict(url='test'),dict(sources={'yf':True})):
        with pytest.raises(ValueError):settings(dict(base,**patch))

from types import SimpleNamespace
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import dev_lead_refresh as refresh
from verdantrock_leads.worker.contracts import WorkerError


class Clocked(Engine):
    def __init__(self,path):
        self.t=T
        self.calls=[]
        self.behavior={}
        self.dates={cc:{str(n):T+DAY*3 for n in range(2)} for cc in refresh.MARKETS}
        super().__init__(SimpleNamespace(owner=SimpleNamespace(directory=path),worker=SimpleNamespace(clock=lambda:self.t)))

    def grant(self):
        return dict(revision='fixture',sources={cc:dict(targets=self.dates[cc],end=(T+90*DAY).isoformat())
                                               for cc in refresh.MARKETS})

    def outstanding(self,cc,run=None):
        if hasattr(self.ops.worker,'store'):return super().outstanding(cc,run)
        return 0,False

    def already_checked(self,cc,now):
        return False

    def inventory(self,grant,cc):
        if self.behavior.get(cc)=='expired':raise WorkerError('authorization_expired')
        return self.dates[cc].copy()

    def dispatch(self,grant,cc,run,wanted,rev):
        self.calls.append((cc,len(wanted)))
        issue=self.behavior.get(cc)
        if issue and issue!='partial':return {},[issue],1
        keys=wanted-{'0'} if issue=='partial' else wanted
        self.dates[cc].update({k:self.t+DAY*30 for k in keys})
        return {k:dict(until=(self.t+DAY*30).isoformat(),changed=self.t>T) for k in keys},[],1


def test_shutdown_catchup_cycles_and_after_expiry(tmp_path):
    e=Clocked(tmp_path)
    e.t=T-DAY
    e.tick()
    assert not e.calls
    e.t=T
    e.tick()
    assert len(e.calls)==3
    again=Clocked(tmp_path)
    again.dates=e.dates
    again.tick()
    assert not again.calls
    for n in (27,58,85):
        again.t=T+n*DAY
        again.tick()
        again.tick()
    assert len(again.calls)==9
    assert all(row['result']['changed']==2 for row in again.describe()['sources'].values())


def test_failures_are_local_and_retry_bounded(tmp_path):
    e=Clocked(tmp_path)
    e.behavior=dict(my='http_404',vn='provider_error',cn='expired')
    e.tick()
    a=e.describe()['sources']
    assert a['my']['result']['review']==2
    assert a['cn']['status']=='authorization_expired'
    assert a['vn']['result']['failed']==2
    for n in (1,2,3):
        e.t=T+DAY*n
        e.tick()
    assert Counter(e.calls)==Counter({('my',2):1,('vn',2):2})


from collections import Counter

def test_partial_does_not_block_later_renewals(tmp_path):
    e=Clocked(tmp_path)
    e.behavior['vn']='partial'
    e.tick()
    e.t+=27*DAY
    e.tick()
    assert ('vn',1) in e.calls and e.describe()['sources']['vn']['held']==1


def test_turn_off_pause_resume_now_and_command_replay(tmp_path):
    e=Clocked(tmp_path)
    for field,value in [('enabled',False),('enabled',True),('paused',True)]:
        d=e.describe()
        body=dict(settings=dict(d['settings'],**{field:value}),revision=d['revision'])
        key=str(uuid4())
        e.command(key,body)
        e.command(key,body)
    e.tick()
    assert not e.calls
    s=e.describe()
    e.command(str(uuid4()),dict(settings=dict(s['settings'],paused=False,sources=dict(my=True,cn=False,vn=False)),
                               revision=s['revision']))
    e.command(str(uuid4()),dict(now=True,revision=e.describe()['revision']))
    e.tick()
    assert e.calls==[('my',2)]
    e.command(str(uuid4()),dict(now=True,revision=e.describe()['revision']))
    e.tick()
    assert len(e.calls)==1


def test_os_lease_crash_and_concurrent_hosts(tmp_path):
    e=Clocked(tmp_path)
    gate=Event()
    release=Event()
    original=e.dispatch
    def slow(*args):
        gate.set()
        release.wait(10)
        return original(*args)
    e.dispatch=slow
    with ThreadPoolExecutor() as pool:
        job=pool.submit(e.tick)
        assert gate.wait(10)
        with pytest.raises(refresh.ws.WorkspaceError):Clocked(tmp_path).tick()
        release.set()
        job.result()
    assert len(e.calls)==3
    state=e.load()
    state['running']=dict(id='prior',cc='my',count=2)
    e.save(state)
    e.t+=DAY
    e.tick()
    assert e.describe()['sources']['my']['status']=='interrupted'
    assert e.calls.count(('my',2))==1


def test_cidb_worker_dispatch_match_commit_and_readback(tmp_path,monkeypatch):
    import requests
    import dev_cidb_review
    import dev_refresh_sources as src
    import dev_refresh_review as policy
    from test_cidb import fixture_record
    from verdantrock_leads.management.service import ManagementService
    from verdantrock_leads.management.contracts import EmployeeWrite
    from verdantrock_leads.worker.service import WorkerService
    from verdantrock_leads.multi_source.usage import UsageLedger
    from dev_company_records import CompanyRecords
    from dev_cidb import Certification
    db=ManagementService.create(tmp_path/'management.sqlite3',isolated_root=tmp_path)
    employee=db.bootstrap_employee(EmployeeWrite(issuer='https://fixture.invalid',subject='fixture',
        display_name='Owner',role='admin',countries=['SG']))
    owner=SimpleNamespace(service=db,directory=tmp_path,_current=lambda _:employee)
    worker=WorkerService.create(tmp_path/'worker.sqlite3')
    p=Certification(owner,{},owner._current)
    stamp=p.worker.clock()
    scope=dev_cidb_review.policy(dict(owner=employee['id']),'fixture',stamp-27*DAY)
    monkeypatch.setattr(Certification,'policy_reader',staticmethod(lambda *_:scope))
    store=CompanyRecords.create(tmp_path/'fixture.db','fixture')
    monkeypatch.setattr(refresh,'installed',lambda *_:store)
    monkeypatch.setattr(src,'installed',lambda *_:store)
    def layout(address):
        return [(376,fixture_record(1,'Another SDN BHD','1251226PK1001','Ready Mix Concrete','25/12/2038',addr=address))]
    rows,stats=src.parse_pages(layout('Original Road'),stamp.date())
    p.admit(*p.authorize(),rows,stats,stamp-27*DAY,[],[],lambda *_:None)
    my=policy.targets(p,'my',store)
    grant=dict(binding=scope['binding'],issued_at=stamp.isoformat(),revision='fixture',
               sources={k:my for k in refresh.MARKETS})
    monkeypatch.setattr(src,'decision',lambda *_:grant)
    monkeypatch.setattr(refresh,'decision',lambda *_:grant)
    requests_made=[]
    def serve(self,url,**kwargs):
        requests_made.append(url)
        response=requests.Response()
        response.status_code=200 if len(requests_made)==1 else 404
        response._content=b'%PDF-fixture'
        response._content_consumed=True
        return response
    monkeypatch.setattr(requests.Session,'get',serve)
    monkeypatch.setattr(UsageLedger,'wait_seconds',lambda *_:0)
    monkeypatch.setattr(src,'pages',lambda *a,**kw:[(376,layout('Updated Road')[0][1]+
        fixture_record(2,'Unrelated SDN BHD','1251226PK1002','Ready Mix Concrete','25/12/2038'))])
    e=Engine(SimpleNamespace(owner=owner,connection={},worker=p.worker))
    e.command(str(uuid4()),dict(revision=0,settings=dict(initial()['settings'],sources=dict(my=True,vn=False,cn=False))))
    e.tick()
    assert len(requests_made)==2,e.describe()
    assert len(p.read())==1 and p.read()[0]['address']=='Updated Road',e.describe()
    assert p.read()[0]['enterprise_id']==rows[0]['enterprise_id']
    assert e.describe()['sources']['my']['result']['changed']==1
    replay=p.admit(*p.authorize(),rows,stats,stamp-27*DAY,[],[],lambda *_:None)
    assert replay['evidence_writes']==0 and p.read()[0]['address']=='Updated Road'
    e.tick()
    assert len(requests_made)==2

def test_manual_after_completed_daily_scan_clears_queue(tmp_path):
    e=Clocked(tmp_path)
    e.t=T-DAY
    e.tick()
    assert not e.calls
    e.command(str(uuid4()),dict(now=True,revision=0))
    e.tick()
    assert len(e.calls)==3
    assert e.describe()['running'] is None
    e.command(str(uuid4()),dict(now=True,revision=1))
    e.tick()
    assert len(e.calls)==3 and not e.describe()['running']

def test_no_request_to_extend_past_grant(tmp_path):
    e=Clocked(tmp_path)
    e.t=T+DAY*87
    e.dates={k:{'0':T+90*DAY} for k in refresh.MARKETS}
    e.tick()
    assert e.calls==[]
    assert e.describe()['sources']['my']['status']=='authorization_scope'


@pytest.mark.parametrize('status,reason,blocked',[(403,'http_403',True),(404,'http_404',False),
                                                 (429,'http_429',True),(503,'http_503',False)])
def test_receipt_failures_do_not_resend(status,reason,blocked):
    from dev_refresh_sources import Batch
    b=Batch.__new__(Batch)
    b.receipts={};b.attempts=[];b.cc='my';b.seen=set();b.halt=False;b.errors=[];b.challenges=set()
    def refuse(key):
        b.attempts.append(1)
        b.receipts[key]={'status':status}
        raise WorkerError('api_http_error')
    b.fetch=refuse
    assert not b.read('book',lambda _:1)
    assert not b.read('book',lambda _:1)
    assert b.errors==[reason] and b.halt==blocked and len(b.attempts)==1

def test_early_failure_retry_is_bounded_without_suppressing_due_cycle(tmp_path):
    e=Clocked(tmp_path)
    e.t=T-14*DAY
    e.behavior['vn']='http_500'
    e.command(str(uuid4()),dict(revision=0,now=True))
    e.tick()
    e.t+=DAY
    e.tick()
    e.t+=DAY
    e.tick()
    assert e.calls.count(('vn',2))==2
    assert not e.describe()['sources']['vn']['held']
    e.behavior.clear()
    e.t=T
    e.tick()
    assert e.calls.count(('vn',2))==3
    assert e.describe()['sources']['vn']['result']['success']==2


def test_transient_outage_probes_only_three_independent_datasets():
    from dev_refresh_sources import Batch,sonla
    b=Batch.__new__(Batch)
    b.p=SimpleNamespace()
    b.cc='vn';b.receipts={};b.attempts=[];b.seen=set();b.halt=False
    b.errors=[];b.challenges=set();b.unavailable=set()
    def unavailable(key):
        b.attempts.append(key)
        b.receipts[key]={'status':500}
        raise WorkerError('api_http_error')
    b.fetch=unavailable
    assert not sonla(b)
    assert b.attempts==['conformity_1','search_registration_concrete_1','search_enterprises_concrete_1']


def test_response_must_match_first_party_fingerprint_and_challenge_stops():
    from dev_refresh_sources import Batch
    from hashlib import sha256
    b=Batch.__new__(Batch)
    b.cc='my';b.receipts={};b.attempts=[];b.seen=set();b.halt=False;b.errors=[];b.challenges=set()
    b.fetch=lambda key:b'%PDF-fixture'
    b.receipts['book']=dict(status=200,digest='invalid')
    with pytest.raises(WorkerError,match='source_version_changed'):b.read('book',bytes)
    b.scope={};b.actor=b.run='fixture'
    b.p=SimpleNamespace(reject=lambda *args:None)
    body=b'<html>verify you are human</html>'
    b.fetch=lambda key:body
    b.receipts['book2024']=dict(status=200,digest=sha256(body).hexdigest(),ticket=1)
    b.check_challenge('book2024',body)
    assert not b.read('book2024',bytes) and b.halt and b.errors==['captcha']


def test_contact_and_identity_gaps_never_replace_complete_records():
    from dev_refresh_review import anchor
    from dev_refresh_sources import safe_match
    row=dict(country_code='VN',enterprise_id='x',tax_id='5000001234',name='Fixture',address='Headquarters',
             address_type='Office',company_type='Precast',segments=['mix'],phone='12345')
    assert safe_match('vn',dict(row,address='New registered address'),row,anchor(row))
    for change in (dict(private=True),dict(tax_id='5000001111'),dict(phone='',email='x@fixture.invalid')):
        assert not safe_match('vn',dict(row,**change),row,anchor(row))

@pytest.mark.parametrize('expired',[False,True])
def test_unchanged_document_keeps_original_time_and_uses_only_real_fresh_observation(expired):
    from hashlib import sha256
    import json
    from dev_refresh_sources import Batch
    from dev_refresh_review import anchor,ROUTES
    row=dict(country_code='CN',enterprise_id='id',name='Factory',address='1 Example Road',address_type='Plant',
             company_type='Concrete',segments=['mix'],phone='12345',channels=['zj_xls'],sources=[ROUTES['cn']['zj_xls']])
    body=json.dumps(row,sort_keys=True).encode()
    b=Batch.__new__(Batch)
    b.now=lambda:T
    b.p=SimpleNamespace(endpoint=ROUTES['cn'].__getitem__,load_blob=lambda *_:body)
    expiry=T-DAY if expired else T+DAY
    b.scope=dict(revision='test',retention_days=30)
    b.sub=dict(end=(T+20*DAY).isoformat(),targets={'id':dict(anchor=anchor(row),until=expiry.isoformat())})
    b.grant={'revision':'scope'};b.run='run'
    b.stored={'id':dict(until=expiry.isoformat(),grant='test',sha256=sha256(body).hexdigest(),file='old')}
    if expired:b.p.load_blob=lambda *_:pytest.fail('must not open expired evidence')
    b.receipts={}
    assert b.material('cn','id',row) is None
    b.receipts['zj_xls']=dict(status=200,version='same',digest='fresh',ticket=1,received=T)
    data,ref=b.material('cn','id',row)
    assert not ref['changed'] and data==body and ref['versions']==['same']
    assert ref['received_at']==T.isoformat() and ref['original_at']==(expiry-30*DAY).isoformat()
    assert ref['until']==(T+20*DAY).isoformat()
    assert b.stored['id']['until']==expiry.isoformat()
