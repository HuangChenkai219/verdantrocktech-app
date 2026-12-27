"""Maintenance regressions with synthetic identifiers, a controlled clock and no outbound network."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import dev_refresh_sources as sources
import dev_refresh_review as review
import dev_lead_refresh as refresh
from dev_refresh_sources import Batch, safe_match
from dev_refresh_review import anchor, ROUTES
from verdantrock_leads.worker.contracts import WorkerError
from verdantrock_leads.lead_collection.cn_identity import identity
from verdantrock_leads.lead_collection.contracts import stable_id, fingerprint

NOW=datetime(2027,1,17,1,tzinfo=timezone.utc)
DAY=timedelta(days=1)


def original(cc):
    name='Test Plant'
    eid=identity(name) if cc=='cn' else stable_id('MY','company','test plant')
    row=dict(country_code=cc.upper(),enterprise_id=eid,name=name,address='Site A',
             address_type='Plant',company_type='Concrete',segments=['mix'],phone='10001',email='a@fixture.invalid')
    if cc=='my':
        row.update(source=ROUTES[cc]['book']+'#page=1')
        row['cidb']=dict(pps='10001',evidence=[dict(pps='10001',source=row['source'])])
    else:
        row.update(channels=['zj_xls'],sources=[ROUTES[cc]['zj_xls']])
    return row


def offline(cc,row):
    b=Batch.__new__(Batch)
    b.cc=cc
    b.now=lambda:NOW
    b.scope=dict(revision='test',retention_days=30)
    eid=row['enterprise_id']
    expiry=(NOW-DAY).isoformat()
    b.sub=dict(end=(NOW+45*DAY).isoformat(),targets={eid:dict(anchor=anchor(row),until=expiry)})
    b.grant={'revision':'bound'}
    b.run='fixture-run'
    ref=dict(until=expiry,grant='test',sha256=sha256(json.dumps(row,sort_keys=True).encode()).hexdigest(),file='expired')
    b.stored={eid:ref if cc=='cn' else dict(cidb_ref=ref)}
    b.p=SimpleNamespace(endpoint=ROUTES[cc].__getitem__,
                        load_blob=Mock(side_effect=AssertionError('expired evidence must never be read')))
    b.receipts={channel:dict(ticket=i,status=200,version='new',digest=sha256(channel.encode()).hexdigest(),received=NOW)
                for i,channel in enumerate(ROUTES[cc],1)}
    return b


@pytest.mark.parametrize('cc',['cn','my'])
def test_expired_name_key_never_carries_a_conflicting_company(cc):
    r=original(cc)
    b=offline(cc,r)
    contender=original(cc)
    contender.update(address='Site B',phone='99999',email='other@fixture.invalid')
    if cc=='my':
        contender['cidb']['evidence'][0]['pps']='19999'
        contender['cidb']['pps']='19999'
    assert b.material(cc,r['enterprise_id'],contender) is None
    b.p.load_blob.assert_not_called()


@pytest.mark.parametrize('cc',['cn','my'])
def test_name_anchor_is_for_lookup_only(cc):
    r=original(cc)
    assert not safe_match(cc,r,None,anchor(r))


def test_conflicting_registration_cannot_keep_old_id():
    r=dict(original('cn'),uscc='91445300MA0000000F')
    assert not safe_match('cn',dict(r,uscc='91440800MA0000000B'),r,anchor(r))


def test_replaced_pps_cannot_hide_behind_same_address_and_name():
    r=original('my')
    new=original('my')
    new['cidb'].update(pps='12222',evidence=[dict(pps='12222',source=r['source'])])
    new.update(phone='99999',email='other@fixture.invalid')
    assert not safe_match('my',new,r,anchor(r))


def test_expired_vn_tax_id_matches_without_claiming_unchanged():
    r=dict(original('cn'),country_code='VN',tax_id='5000001234',sources=['registration_1'])
    b=offline('cn',r)
    key=r['enterprise_id']
    b.stored={key:dict(provincial_ref=dict(until=(NOW-DAY).isoformat(),grant='test',file='expired'))}
    b.p.endpoint=lambda key:key
    b.receipts={'registration_1':dict(ticket=1,status=200,version='new',digest='fresh',received=NOW)}
    _,proof=b.material('vn',key,r)
    assert proof['changed'] is None
    b.p.load_blob.assert_not_called()


@pytest.mark.parametrize('first',['search_enterprises_concrete_1','phone_5000001234','embedded_enterprises_12'])
def test_enterprise_outage_stops_tax_supplement_and_sibling_pages(first):
    b=Batch.__new__(Batch)
    b.cc='vn';b.receipts={};b.attempts=[];b.seen=set();b.halt=False
    b.errors=[];b.challenges=set();b.unavailable=set()
    def fetch(key):
        b.attempts.append(key)
        if key==first:
            b.receipts[key]={'status':500}
            raise WorkerError('api_http_error')
        b.receipts[key]=dict(status=200,digest=sha256(b'ok').hexdigest())
        return b'ok'
    b.fetch=fetch
    assert b.read(first,bytes) is None
    for key in ('phone_5000005678','search_enterprises_du_1','embedded_enterprises_25'):
        assert b.read(key,bytes) is None
    assert b.read('registration_1',bytes)==b'ok'
    assert b.read('conformity_1',bytes)==b'ok'
    assert b.attempts==[first,'registration_1','conformity_1']

from test_lead_refresh import Clocked
from uuid import uuid4


def test_scheduled_check_receipt_even_when_no_fetch_and_single_market_only(tmp_path):
    e=Clocked(tmp_path)
    e.t=NOW
    e.dates={cc:{'1':NOW+20*DAY} for cc in review.MARKETS}
    e.tick()
    assert e.describe()['checks'][0]['checked']==3
    assert not e.calls
    e.command(str(uuid4()),dict(revision=0,now=True,source='my'))
    e.tick()
    assert e.calls==[('my',1)]
    assert e.describe()['next']==refresh.schedule(NOW,24).isoformat()
    assert e.describe()['checks'][0]['markets']==['my']
    assert e.describe()['checks'][0]['mode']=='manual'
    e.t+=3*DAY
    e.tick()
    assert e.describe()['checks'][0]['late']
    assert e.describe()['checks'][0]['mode']=='automatic'


def test_quota_day_one_shot_survives_restart_and_never_resends(tmp_path):
    e=Clocked(tmp_path)
    e.t=NOW
    e.dates={cc:{'1':NOW+20*DAY} for cc in review.MARKETS}
    e.tick()
    e.already_checked=lambda cc,t:cc=='my'
    key=str(uuid4())
    e.command(key,dict(revision=0,reserve='my'))
    e.command(key,dict(revision=0,reserve='my'))
    e.tick()
    assert not e.calls
    assert e.describe()['sources']['my']['reserved']==(NOW+DAY).isoformat()
    again=Clocked(tmp_path)
    again.t=NOW+DAY
    again.dates=e.dates
    again.tick()
    again.tick()
    assert again.calls==[('my',1)]
    assert not again.describe()['sources']['my']['reserved']
    again.t+=DAY
    again.tick()
    assert again.calls==[('my',1)]


def test_explicit_cancel_and_bad_source(tmp_path):
    e=Clocked(tmp_path)
    e.t=NOW
    e.dates={cc:{'1':NOW+20*DAY} for cc in review.MARKETS}
    e.tick()
    with pytest.raises(ValueError):e.command(str(uuid4()),dict(revision=0,now=True,source='yf'))
    e.already_checked=lambda cc,t:cc=='my'
    e.command(str(uuid4()),dict(revision=0,reserve='my'))
    e.command(str(uuid4()),dict(revision=1,unreserve='my'))
    e.t+=DAY
    e.already_checked=lambda cc,t:False
    e.tick()
    assert not e.calls


def test_grants_warn_together_before_expiry_and_expired_not_executable(tmp_path):
    e=Clocked(tmp_path)
    e.t=NOW
    oldgrant=e.grant()
    for k,offset in (('my',7),('cn',14),('vn',25)):
        oldgrant['sources'][k]['end']=(NOW+offset*DAY).isoformat()
    e.grant=lambda:oldgrant
    assert {x['cc'] for x in e.describe()['warnings']}=={'my','cn'}
    e.t+=8*DAY
    assert not e.describe()['sources']['my']['executable']
    with pytest.raises(WorkerError):e.command(str(uuid4()),dict(revision=0,now=True,source='my'))


def test_known_tax_and_old_digest_after_expiry():
    r=original('cn')
    b=offline('cn',r)
    _,proof=b.material('cn',r['enterprise_id'],r)
    assert proof['changed'] is False
    assert not b.p.load_blob.called


def test_verified_cidb_attestation_matches_new_observation_after_expiry():
    from dev_refresh_identity import cidb_proof
    r=original('my')
    eid=r['enterprise_id']
    b=offline('my',r)
    ref=b.stored[eid]['cidb_ref']
    ref['identity_proof']=cidb_proof(r,ref)
    body,proof=b.material('my',eid,dict(r,phone='changed'))
    assert proof['changed'] is True and b'changed' in body
    assert not b.material('my',eid,dict(r,address='conflicting',phone='changed'))
    ref['identity_proof']['ref']='unbound'
    assert not b.material('my',eid,r)
    b.p.load_blob.assert_not_called()

def test_synthetic_two_books_306_expiry_with_sqlite_contention(tmp_path,monkeypatch):
    """Real encrypted fixture store, two synthetic HTTP responses, 285 + 63 - 42."""
    import sqlite3
    from contextlib import closing
    from threading import Event
    from concurrent.futures import ThreadPoolExecutor
    from test_cidb import fixture_record
    from dev_cidb import Certification
    import dev_cidb_review
    from dev_company_records import CompanyRecords
    from verdantrock_leads.management.service import ManagementService
    from verdantrock_leads.management.contracts import EmployeeWrite
    from verdantrock_leads.worker.service import WorkerService
    import requests

    management=ManagementService.create(tmp_path/'management.sqlite3',isolated_root=tmp_path)
    emp=management.bootstrap_employee(EmployeeWrite(issuer='https://fixture.invalid',subject='fixture',
        display_name='Local Fixture',role='admin',countries=['SG']))
    owner=SimpleNamespace(service=management,directory=tmp_path,_current=lambda db:emp)
    WorkerService.create(tmp_path/'worker.sqlite3')
    registry=CompanyRecords.create(tmp_path/'archive.db','test-scope')
    monkeypatch.setattr(refresh,'installed',lambda *_:registry)
    monkeypatch.setattr(sources,'installed',lambda *_:registry)
    now=[datetime.now(timezone.utc)]
    scope=dev_cidb_review.policy(dict(owner=emp['id']),'test',now[0]-28*DAY)
    monkeypatch.setattr(Certification,'policy_reader',staticmethod(lambda *_:scope))
    init=Certification.__init__
    def create(self,*args):
        init(self,*args)
        self.worker.clock=lambda:now[0]
    monkeypatch.setattr(Certification,'__init__',create)
    p=Certification(owner,{},owner._current)

    def blocks(edition,changed=False):
        cells=[]
        for n in (range(1,286) if edition==2025 else range(244,307)):
            email='updated@fixture.invalid' if changed and n==1 else 'original@fixture.invalid'
            cells.extend(fixture_record(n,'Fixture Batch '+str(n)+' SDN BHD','1'+str(edition)+str(1000+n),
                'Ready Mix Concrete','25/12/2038',addr=str(n)+' Example Estate',email=email))
        return [(376 if edition==2025 else 232,cells)]
    recent=sources.parse_pages(blocks(2025),now[0].date())
    older=sources.parse_pages(blocks(2024),now[0].date(),edition=2024)
    original_rows,stats=sources.combine_editions(*recent,*older,now[0].date())
    assert len(original_rows)==306 and stats['overlap']==42
    p.admit(*p.authorize(),original_rows,stats,now[0]-27*DAY,[],[],lambda *_:None)
    old_ids={r['enterprise_id'] for r in p.read()}
    section=review.targets(p,'my',registry)
    grant=dict(binding=scope['binding'],issued_at=now[0].isoformat(),revision='test-decision',
               sources={k:section for k in refresh.MARKETS})
    monkeypatch.setattr(refresh,'decision',lambda *_:grant)
    monkeypatch.setattr(sources,'decision',lambda *_:grant)
    ops=SimpleNamespace(owner=owner,worker=p.worker,connection={})
    engine=refresh.Engine(ops)
    engine.prepare_identities(grant)
    proofs=engine.load()['identity_proofs']
    assert len(proofs)==306
    assert 'fixture.invalid' not in json.dumps(proofs) and 'Example Estate' not in json.dumps(proofs)
    engine.command(str(uuid4()),dict(revision=0,settings=dict(refresh.initial()['settings'],sources=dict(my=True,cn=False,vn=False))))
    now[0]+=5*DAY
    assert not p.read()
    old_paths={item['cidb_ref']['file'] for item in review.admissions(p,'my',p.authorize()[1]).values()}
    raw_loader=Certification.load_blob
    def protected_load(self,scope,k,file):
        assert file not in old_paths
        return raw_loader(self,scope,k,file)
    monkeypatch.setattr(Certification,'load_blob',protected_load)
    calls=[]
    def receive(self,url,**kwargs):
        calls.append(url)
        reply=requests.Response()
        reply.status_code=200
        reply._content=b'%PDF-fixture'+str(len(calls)).encode()
        reply._content_consumed=True
        return reply
    monkeypatch.setattr(requests.Session,'get',receive)
    monkeypatch.setattr(sources,'pages',lambda raw,callback,edition:blocks(edition,True))
    # Hold another writer just as the receipt is requested. A normal read remains possible.
    waiting=Event()
    writer=management._command
    def contender(*args,**kwargs):
        waiting.set()
        return writer(*args,**kwargs)
    monkeypatch.setattr(management,'_command',contender)
    with ThreadPoolExecutor(max_workers=1) as pool:
        with closing(sqlite3.connect(management.path)) as con:
            con.execute('BEGIN IMMEDIATE')
            work=pool.submit(engine.tick)
            if not waiting.wait(25):
                con.rollback()
                work.result()
                pytest.fail(str(engine.describe()))
            with management.connect() as reader:
                assert reader.execute("SELECT count(*) FROM objects WHERE kind='formal_lead_admission_my'").fetchone()[0]==306
            assert not work.done()
            con.commit()
        work.result(timeout=90)
    status=refresh.Engine(ops).describe()
    assert status['sources']['my']['result']['success']==306,status
    assert status['sources']['my']['result']['changed']==1
    assert status['sources']['my']['result']['change_unknown']==0
    assert len(calls)==len(set(calls))==2
    assert len([r for r in p.read() if r['email']=='updated@fixture.invalid'])==1
    assert {r['enterprise_id'] for r in p.read()}==old_ids
    refs=review.admissions(p,'my',p.authorize()[1])
    assert sum(len(r['cidb_ref']['usage'])==2 for r in refs.values())==42
    with p.worker.store.connect() as db:
        tickets=db.execute("SELECT scheduled_at,status FROM provider_usage ORDER BY id").fetchall()
        assert len(tickets)==2 and all(r[1]=='ok' for r in tickets)
        assert tickets[1][0]-tickets[0][0]>=3
    with management.connect() as db:
        assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
    refresh.Engine(ops).tick()
    assert len(calls)==2

def test_old_edition_cannot_supply_proof_for_a_substituted_current_certificate():
    from dev_refresh_identity import cidb_proof,compare,material_bytes
    r=original('my')
    r['cidb']['evidence'].append(dict(pps='10007',source=ROUTES['my']['book2024']+'#page=2'))
    other=original('my')
    other['cidb']['evidence'][0]['pps']='19999'
    other['cidb']['pps']='19999'
    other['cidb']['evidence'].append(r['cidb']['evidence'][1])
    token=anchor(r)
    ref={'sha256':'sealed'}
    proof=cidb_proof(r,ref)
    body=material_bytes('my',other)
    assert not safe_match('my',other,r,token)
    assert not compare('my',r['enterprise_id'],other,token,ref,body,None,proof)[0]


def test_missing_evidence_on_one_side_is_not_corroboration():
    r=original('cn')
    r.pop('phone')
    other=dict(r,email='unrelated@fixture.invalid',address='New Site')
    assert not safe_match('cn',other,r,anchor(r))


def test_batch_preview_and_commit_refuse_ambiguous_update(monkeypatch):
    r=original('cn')
    b=offline('cn',r)
    eid=r['enterprise_id']
    b.fence=lambda:None
    b.by_anchor={anchor(r):eid}
    from contextlib import nullcontext
    b.p.source='cn_gd_readymix'
    b.p.management=SimpleNamespace(connect=lambda:nullcontext(None))
    b.p.owner=SimpleNamespace(directory=None,_current=lambda db:None)
    b.p.store_blob=Mock(side_effect=AssertionError('must not store conflicting identity'))
    b.p.command=Mock(side_effect=AssertionError('no authorization to commit a conflicting observation'))
    monkeypatch.setattr(sources,'installed',lambda *_:SimpleNamespace(directory=lambda _:{}))
    for rows in ([dict(r,address='Warehouse B',phone='91000')],[r,r]):
        assert not b.apply(rows,{eid},preview=True)
        assert not b.apply(rows,{eid})
    b.p.load_blob.assert_not_called()
    assert b.apply([r],{eid},preview=True)[eid]['changed'] is False


def test_partial_sonla_recovery_allows_other_datasets_then_a_fresh_batch():
    from test_lead_refresh_edge_cases import outage_batch
    failing=outage_batch({'registration'})
    assert failing.read('registration_143',bytes) is None
    assert failing.read('search_registration_cement_1',bytes) is None
    assert failing.read('phone_1111111101',bytes)==b'fixture'
    assert failing.read('conformity_1',bytes)==b'fixture'
    assert len(failing.attempts)==3
    recovered=outage_batch(set())
    for op in ['registration_143','conformity_1','search_enterprises_concrete_1','phone_1111111101']:
        assert recovered.read(op,len)==7
        assert recovered.read(op,len) is None
    assert len(recovered.attempts)==4

def test_verified_refresh_history_is_scoped_and_never_duplicated():
    from dev_collection_records import refresh_records
    at=NOW.isoformat()
    call=str(uuid4())
    state=dict(history=[dict(run=call,manual=False,at=at,cc='my',success=2,failed=0,review=0,requests=2),
                        dict(at=at,cc='vn',review=0,failed=29,success=0)],
               checks=[dict(id=str(uuid4()),at=at,mode='automatic',markets=['my'],checked=2,pending=0,late=False)],
               configuration=[dict(id=str(uuid4()),at=at,action='reserve',cc='my',until=at)],
               identity_proofs={'secret':'UNSAFE'})
    assert not refresh_records(state,set(),'runs',[])
    runs=refresh_records(state,{'cidb'},'runs',[])
    assert len(runs)==1 and runs[0]['id']==call and runs[0]['requests']==2
    assert not refresh_records(state,{'cidb'},'runs',runs)
    assert not refresh_records(state,{'vn_provincial'},'runs',[])
    events=refresh_records(state,{'cidb'},'events',[])
    assert len(events)==1 and events[0]['processed']==2
    cfg=refresh_records(state,{'cidb'},'changes',[])
    assert len(cfg)==1 and cfg[0]['action']=='reserve'
    assert 'UNSAFE' not in str((runs,cfg,events))


def test_source_catalog_assigns_existing_alternative_operations():
    from dev_collection_home import activity_key
    assert activity_key('vn_materials','sonla_site_contact')=='vn_sites'
    assert activity_key('vn_materials','sonla_construction_4')=='vn_notices'
    assert activity_key('vn_materials','pdf_abc')=='vn_institute'

def test_r79_upgrade_only_checks_local_state_and_preserves_retry_time(tmp_path):
    e=Clocked(tmp_path)
    e.t=NOW+timedelta(hours=8)
    e.dates={cc:{'1':NOW+20*DAY} for cc in review.MARKETS}
    next_check=(NOW+DAY).isoformat()
    data=refresh.initial()
    data.update(grant='fixture',next=next_check,revision=1)
    data['sources']['vn']=dict(status='retry',day=NOW.date().isoformat(),
        result=dict(failed=1,retry=True),retries=1)
    e.save(data)
    e.tick()
    assert not e.calls and e.describe()['next']==next_check
    assert e.describe()['checks'][0]['mode']=='startup'
    e.t=NOW+DAY-timedelta(minutes=45) # UTC has rolled over but the 09:00 slot has not arrived.
    e.command(str(uuid4()),dict(revision=1,settings=dict(data['settings'],days=4)))
    e.tick()
    assert not e.calls and e.describe()['next']==next_check
    e.t=NOW+DAY
    e.tick()
    assert e.calls==[('vn',1)]


def test_new_schedule_does_not_hide_existing_unknown_or_admit_unobserved_rows():
    unknown=refresh.result({'k'},{'k':{'changed':None}},[],1,NOW)
    assert unknown['success']==1 and unknown['change_unknown']==1 and not unknown['changed']
    blocked=refresh.result({'k'},{},['unsafe_resume'],None,NOW)
    assert blocked['requests'] is None and not blocked['retry'] and blocked['review']==1
    r=original('cn')
    b=offline('cn',r)
    b.receipts['zj_xls']['received']=NOW+DAY
    assert b.material('cn',r['enterprise_id'],r) is None

def test_r80_first_slot_with_three_sources_and_pending_legacy_retry(tmp_path):
    """Mirror counts and cutoffs, never replay customer or sensitive source data."""
    clock=datetime(2026,12,26,14,tzinfo=timezone.utc)
    tomorrow=datetime(2026,12,27,1,tzinfo=timezone.utc)
    e=Clocked(tmp_path)
    e.t=clock
    e.dates={cc:{str(i):clock+n*DAY for i in range(total)}
             for cc,total,n in [('my',306,19),('vn',29,20),('cn',78,30)]}
    data=refresh.initial()
    data.update(grant='fixture',next=tomorrow.isoformat(),revision=1,
                sources=dict(vn=dict(retries=1,status='retry',day=clock.date().isoformat(),
                                    result=dict(retry=True,failed=29,reason='http_500'))))
    e.save(data)
    e.already_checked=lambda cc,t:cc=='my'
    e.tick()
    assert not e.calls and e.describe()['checks'][0]['checked']==413
    e.command(str(uuid4()),dict(revision=1,reserve='my'))
    assert e.describe()['sources']['my']['reserved']==tomorrow.isoformat()
    # A stopped computer misses the slot. The next normal launch must make up
    # only the two due actions, with independent results and a single attempt.
    restored=Clocked(tmp_path)
    restored.dates=e.dates
    restored.behavior['vn']='http_500'
    restored.t=tomorrow+timedelta(hours=3)
    restored.tick()
    restored.tick()
    assert restored.calls==[('my',306),('vn',29)]
    state=restored.describe()
    assert state['sources']['my']['result']['one_shot']
    assert state['sources']['my']['result']['success']==306
    assert state['sources']['vn']['result']['review']==29
    assert not state['sources']['vn']['result']['retry']
    assert not state['sources']['my']['reserved']
    assert state['checks'][0]['late']
    assert state['next']==(tomorrow+DAY).isoformat()
    restored.t+=DAY
    restored.tick()
    assert len(restored.calls)==2


def ledger_engine(tmp_path):
    """Clocked scheduler with actual SQLite reservations and no external transport."""
    from verdantrock_leads.worker.service import WorkerService
    from verdantrock_leads.multi_source.usage import UsageLedger
    from verdantrock_leads.multi_source.config import Limits
    e=Clocked(tmp_path)
    e.t=NOW
    e.dates={cc:{'1':NOW+20*DAY} for cc in review.MARKETS}
    e.ops.worker=WorkerService.create(tmp_path/'worker.sqlite3')
    e.already_checked=refresh.Engine.already_checked.__get__(e)
    ledger=UsageLedger(e.ops.worker.path,initialize=False,clock=e.clock)
    def reserve(provider,operation):
        return ledger.reserve(provider,str(uuid4()),operation,'public',0,Limits(
            max_requests_per_run=10,max_requests_per_day=80,min_interval_seconds=3,monthly_budget_usd=0))
    return e,ledger,reserve


def test_two_unresolved_books_cannot_queue_even_after_quota_rollover(tmp_path):
    e,ledger,reserve=ledger_engine(tmp_path)
    reserve('cidb','book')
    other=reserve('cidb','book2024')
    with ledger.connect() as con:
        con.execute("UPDATE provider_usage SET status='UNKNOWN' WHERE id=?",(other,))
    e.tick()
    assert not e.describe()['sources']['my']['can_reserve']
    for request in [dict(reserve='my'),dict(now=True,source='my')]:
        with pytest.raises(WorkerError,match='unsafe_resume'):
            e.command(str(uuid4()),dict(revision=0,**request))
    e.t+=DAY
    e.command(str(uuid4()),dict(revision=0,now=True))
    e.tick()
    assert e.calls==[('vn',1),('cn',1)]
    assert not e.describe()['sources']['my']['executable']
    assert ledger.summary('cidb')['requests']==2


def test_ledger_ignores_unrelated_operations_and_preserves_partial_source_access(tmp_path):
    e,ledger,reserve=ledger_engine(tmp_path)
    reserve('cn_gd_readymix','unrelated')
    reserve('cidb','book')
    reserve('vn_provincial','conformity_1')
    e.tick()
    status=e.describe()['sources']
    assert status['cn']['unconfirmed']==0
    for cc in ['my','vn']:
        assert status[cc]['unconfirmed']==1 and status[cc]['executable']
    assert ledger.summary()['requests']==3


def test_sonla_unsettled_later_pages_do_not_block_independent_entry_points(tmp_path):
    e,_,reserve=ledger_engine(tmp_path)
    for key in ('conformity_1','registration_143','embedded_enterprises_12'):
        reserve('vn_provincial',key)
    status=e.describe()['sources']['vn']
    assert status['executable'] and status['unconfirmed']==3
    for key in ('search_registration_concrete_1','search_enterprises_concrete_1'):
        reserve('vn_provincial',key)
    assert not e.describe()['sources']['vn']['executable']


def test_sonla_unknown_does_not_fan_out_in_same_dataset():
    b=Batch.__new__(Batch)
    b.cc='vn';b.receipts={};b.attempts=[];b.seen=set();b.halt=False
    b.errors=[];b.challenges=set();b.unavailable=set()
    def fetch(key):
        b.attempts.append(key)
        raise WorkerError('unsafe_resume')
    b.fetch=fetch
    for key in ['search_enterprises_concrete_1','phone_5000005678','embedded_enterprises_12',
                'search_registration_concrete_1','registration_143','conformity_1']:
        assert b.read(key,bytes) is None
    assert b.attempts==['search_enterprises_concrete_1','search_registration_concrete_1','conformity_1']
    assert b.halt and not refresh.result({'k'},{},b.errors,3,NOW)['retry']


def test_unconfirmed_usage_during_dispatch_is_not_a_generic_handler_failure(tmp_path,monkeypatch):
    from verdantrock_leads.multi_source.config import Limits
    e,ledger,_=ledger_engine(tmp_path)
    run=str(uuid4())
    class BrokenResponse:
        def __init__(self,*args):
            self.attempts=[]
        def collect(self):
            self.attempts.append(ledger.reserve('vn_provincial',run,'conformity_1','public',0,
                Limits(max_requests_per_run=1,max_requests_per_day=80,min_interval_seconds=3,monthly_budget_usd=0)))
            raise RuntimeError('private transport detail')
    e.ops.connection={}
    monkeypatch.setattr(refresh,'Batch',BrokenResponse)
    assert refresh.Engine.dispatch(e,e.grant(),'vn',run,{'a'},0)==({},['unsafe_resume'],1)
    assert ledger.summary('vn_provincial')['by_sku'][0]['status']=='reserved'
