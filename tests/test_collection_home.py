"""The daily screen only reads task snapshots and approved provider aggregates."""
import sys
from pathlib import Path
from types import SimpleNamespace
import sqlite3

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))


def test_status_is_gated_and_never_reads_companies():
    from dev_collection_home import dashboard
    from verdantrock_leads.worker.contracts import WorkerError
    def denied():
        raise WorkerError('authorization_expired')
    active=SimpleNamespace(authorize=lambda:({'daily':30,'valid_until':'2027-01-01'},None))
    expired=SimpleNamespace(authorize=denied)
    task=SimpleNamespace(status=lambda:{'state':'completed','rows':4,'result':{'added':3}})
    db=sqlite3.connect(':memory:')
    db.execute('CREATE TABLE provider_usage(id INTEGER,provider TEXT,operation TEXT,status TEXT,created_at TEXT,cost_microusd INTEGER)')
    db.executemany("INSERT INTO provider_usage VALUES(?,?,?,?,?,0)",[
        (1,'cn_gd_six','zs_check','ok','2026-01-02'),(2,'cn_gd_six','zhuhai_1','http_error','2026-01-02'),
        (3,'cidb','book','ok','2026-01-02'),(4,'unknown_private','private','ok','2026-01-02')])
    data=dashboard(db,'2026-01-02',{'cn_gd_six':active,'cidb':expired},{'cn':task,'cidb':task})
    assert data['tasks']['cn']['state']=='completed' and 'cidb' not in data['tasks']
    assert data['grants']['cidb']['state']=='authorization_expired'
    assert data['activity']['cn_zs']['ok']==1 and data['activity']['cn_list']['errors']==1
    assert data['activity']['cn_zs']['today']==1 and 'cidb' not in data['activity']
    assert 'unknown_private' not in str(data)
    assert 'SELECT' not in str(data)


def test_completed_admissions_only_use_the_current_owner_and_grant():
    from dev_collection_home import last_admissions
    db=sqlite3.connect(':memory:')
    db.executescript('''
      CREATE TABLE audit(id INTEGER,actor TEXT,target TEXT,action TEXT,result TEXT,at TEXT);
      CREATE TABLE commands(actor TEXT,operation_id TEXT,result TEXT);
      INSERT INTO audit VALUES(1,'a','ok','cn_gd_six_formal_admit','success','2026-10-01'),
      (2,'b','other','cn_gd_six_formal_admit','success','2026-10-02'),
      (3,'a','old','cn_gd_readymix_formal_admit','success','2026-10-03'),
      (4,'a','bad','cn_gd_six_formal_admit','failed','2026-10-04');
      INSERT INTO commands VALUES ('a','ok','{"added":3,"enriched":1,"name":"hidden"}'),
      ('b','other','{"added":999}'),('a','old','{"added":99}'),('a','bad','{"added":99}');
    ''')
    assert last_admissions(db,'a',{'cn_gd_six':{'state':'active'}})=={
      'cn':{'at':'2026-10-01','added':3,'enriched':1}}
    assert last_admissions(db,'a',{'cn_gd_six':{'state':'authorization_expired'}})=={}


def test_bca_activities_do_not_count_each_request_against_every_product():
    from dev_collection_home import activity_key
    assert activity_key('sg_bca','bca_scale_page')=='sg_scale'
    assert activity_key('sg_bca','bca_cr10b_bulk')=='sg_bca'
    assert activity_key('sg_bca','bca_directory_lookup')=='sg_query'
