"""Synthetic tests only. Nothing here requires a network or the user's database."""
from pathlib import Path
import json
import sqlite3
import sys
from types import SimpleNamespace
from uuid import uuid4
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from dev_collection_records import read_records,record_page,regional_scope,manual_details
from verdantrock_leads.api.auth import Principal,ApiError
from verdantrock_leads.worker.contracts import WorkerError

STAMP='2026-12-21T01:02:03+00:00'
ACTOR=Principal(employee_id=str(uuid4()),role='admin',countries=['SG'])


@pytest.fixture
def stores():
    worker=sqlite3.connect(':memory:')
    management=sqlite3.connect(':memory:')
    worker.row_factory=management.row_factory=sqlite3.Row
    worker.executescript("""
    CREATE TABLE worker_runs(id,plan_id,status,created_at,started_at,ended_at,trigger_kind,spec_json,
        error_code,receipt_json,external_pending);
    CREATE TABLE provider_usage(id INTEGER PRIMARY KEY,provider,run_id,created_at,operation,status,cost_microusd);
    CREATE TABLE worker_events(id INTEGER PRIMARY KEY,run_id,code,created_at);
    """)
    management.executescript("""
    CREATE TABLE commands(actor,operation_id,result);
    CREATE TABLE audit(id INTEGER PRIMARY KEY,actor,target,action,result,at,detail);
    CREATE TABLE objects(id,owner,kind,created_at,value);
    """)
    for country,provider in [('SG','sg_bca'),('MY','fixture')]:
        key=str(uuid4())
        spec=dict(scope=dict(country_code=country),provider=provider,handler='provider')
        worker.execute('insert into worker_runs values(?,?,?,?,?,?,?,?,?,?,?)',
            (key,str(uuid4()),'completed',STAMP,STAMP,STAMP,'manual',json.dumps(spec),'completed',
             json.dumps(dict(processed_records=7,synthetic=False,secret='PRIVATE')),0))
        worker.execute('insert into worker_events values(null,?,?,?)',(key,'checkpoint',STAMP))
        worker.execute("insert into provider_usage values(null,?,?,?,'bca_scale_page','ok',0)",(provider,key,STAMP))
    yield worker,management
    worker.close();management.close()


def admit(db,provider,owner=ACTOR.employee_id):
    key=str(uuid4())
    receipt=dict(id=key,added=3,existing=5,enriched=1,requests=0,secret='PRIVATE',unknown=None)
    db.execute("insert into audit values(null,?,?,?,'success',?,'{}')",(owner,key,provider+'_formal_admit',STAMP))
    db.execute("insert into commands values(?,?,?)",(owner,key,json.dumps(receipt)))
    return key


def test_project_worker_and_regional_receipts_without_recounting_requests(stores):
    w,m=stores
    admit(m,'cn_gd_six')
    admit(m,'cn_gd_six','someone-else')
    admit(m,'myhijau')
    key=admit(m,'vn_yellowpages')
    for run in (key,'no-completion'):
        w.execute("insert into provider_usage values(null,'vn_yellowpages',?,?,'PRIVATE','reserved',0)",(run,STAMP))
    scope={'cn_gd_six','vn_yellowpages'}
    runs=read_records(w,m,ACTOR,scope,'runs')
    assert len(runs)==3
    assert {v['provider'] for v in runs}=={'cn_gd_six','sg_bca','vn_yellowpages'}
    assert next(r for r in runs if r['provider']=='cn_gd_six')['added']==3
    assert next(r for r in runs if r['provider']=='sg_bca')['processed']==7
    requests=read_records(w,m,ACTOR,scope,'requests')
    assert len(requests)==3 and sum(v['status']=='reserved' for v in requests)==2
    assert any(v['source']=='sg_scale' for v in requests)
    assert 'PRIVATE' not in str(runs+requests)
    assert len(read_records(w,m,ACTOR,set(),'events'))==1
    assert not read_records(w,m,ACTOR,set(),'changes')


def test_result_must_match_the_command_and_provider(stores):
    w,m=stores
    key=admit(m,'myhijau')
    m.execute('update commands set result=?',(json.dumps(dict(id='other',added=999)),))
    result=read_records(w,m,ACTOR,{'myhijau'},'runs')
    assert all('added' not in v for v in result)
    assert any(v.get('status')=='unconfirmed' and v['id']==key for v in result)
    assert len(read_records(w,m,ACTOR,set(),'runs'))==1


def test_grant_scope_depends_on_current_employee():
    def fake(owner):
        return SimpleNamespace(authorize=lambda:({},SimpleNamespace(employee_id=owner)))
    def expired():raise WorkerError('authorization_expired')
    assert regional_scope(dict(cn_gd_six=fake(ACTOR.employee_id),cream=fake('different'),
        vn_provincial=SimpleNamespace(authorize=expired),unrelated=fake(ACTOR.employee_id)),ACTOR)=={'cn_gd_six'}


def test_records_have_a_stable_continuation_and_no_silent_cap():
    rows=[dict(id=str(n),at=STAMP) for n in range(1257)]
    result=[];offset=0
    while True:
        page=record_page(rows,offset)
        result.extend(page['items'])
        assert page['total']==len(rows) and offset==page['offset']
        if page['next_offset'] is None:break
        offset=page['next_offset']
    assert rows==result
    with pytest.raises(ApiError):record_page(rows,-1)


def test_store_only_operational_counters_and_keep_unknown_unknown():
    detail=manual_details(dict(state='completed',result=dict(id=str(uuid4()),added=0,enriched=2,
        unknown='PRIVATE',addresses=['PRIVATE'],requests=3,partial=True)))
    assert detail['added']==0 and detail['enriched']==2 and detail['partial']
    assert 'existing' not in detail and 'PRIVATE' not in json.dumps(detail)
    assert 'added' not in manual_details(dict(state='blocked',error='PRIVATE'))


def test_manual_summary_survives_reopen_without_duplicate_admission(tmp_path):
    from dev_collection_records import remember
    from dev_sg_bca_oneclick import Task
    from verdantrock_leads.management.service import ManagementService
    database=tmp_path/'management.sqlite3'
    store=ManagementService.create(database,isolated_root=tmp_path)
    ops=SimpleNamespace(owner=SimpleNamespace(service=store),verify=lambda db:{'id':ACTOR.employee_id})
    task=Task(lambda progress:dict(added=0,enriched=0,existing=6,preview=True,requests=0,secret='PRIVATE'))
    task.on_finish=lambda value,source:remember(ops,'bca',value)
    operation=str(uuid4())
    task.start(operation)
    task.thread.join(5)
    assert task.status()['state']=='completed' and not task.status().get('history_unavailable')
    remember(ops,'bca',task.status())
    key=str(uuid4())
    with store.connect(True) as db:
        store._audit(db,ACTOR.employee_id,key,'cn_gd_six_formal_admit')
        db.execute('INSERT INTO commands(actor,operation_id,digest,result) VALUES(?,?,?,?)',
                   (ACTOR.employee_id,key,'fixture',json.dumps(dict(id=key,added=3))))
    remember(ops,'cn',dict(operation_id=str(uuid4()),state='completed',result=dict(id=key,added=3)))
    with sqlite3.connect(database) as db,sqlite3.connect(':memory:') as worker:
        db.row_factory=worker.row_factory=sqlite3.Row
        worker.execute("""CREATE TABLE worker_runs(id,plan_id,status,created_at,started_at,ended_at,
                       trigger_kind,spec_json,error_code,receipt_json,external_pending)""")
        rows=read_records(worker,db,ACTOR,{'cn_gd_six'},'runs')
        assert len(rows)==2 and len([r for r in rows if r['kind']=='manual'])==1
        preview=next(r for r in rows if r['id']==operation)
        assert preview['existing']==6 and preview['preview'] and preview['requests']==0
        assert 'PRIVATE' not in str([r[0] for r in db.execute('select detail from audit')])


def test_history_append_failure_does_not_repeat_or_change_the_result():
    from dev_sg_bca_oneclick import Task
    calls=[]
    def run(progress):
        calls.append('once')
        return dict(existing=1)
    task=Task(run)
    def unavailable(*_):raise sqlite3.OperationalError()
    task.on_finish=unavailable
    key=str(uuid4())
    task.start(key)
    task.thread.join(3)
    reply=task.start(key)
    assert reply['state']=='completed' and reply['history_unavailable'] and len(calls)==1
