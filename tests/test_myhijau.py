"""MY only. No network and no existing workspace writes."""
from datetime import date, datetime, timezone
from pathlib import Path
import sqlite3
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import dev_myhijau_review as review
from verdantrock_leads.lead_collection.myhijau import parse_detail, discover
from verdantrock_leads.management.service import ManagementService
from verdantrock_leads.management.contracts import EmployeeWrite
from verdantrock_leads.worker.contracts import WorkerError


def test_busy_review_has_one_command_and_rechecks_identity(tmp_path,monkeypatch):
    db=ManagementService.create(tmp_path/'management.sqlite3',isolated_root=tmp_path)
    employee=db.bootstrap_employee(EmployeeWrite(issuer='https://fixture.invalid',subject='test',
                                      display_name='Local fixture',role='admin',countries=['SG']))
    owner=SimpleNamespace(service=db,directory=tmp_path,_current=lambda con:db.get(employee['id'],con=con),
                          _reusable=lambda *_:True)
    binding=dict(profile='DEV_LOCAL',owner=employee['id'],worker='fixture')
    monkeypatch.setattr(review.dev_standing,'binding_for',lambda *_:binding)
    worker=SimpleNamespace(clock=lambda:datetime.now(timezone.utc))
    original=review.sign
    keys=[]
    def locked(writer,user,connection,kind,action,key,payload):
        assert writer.service.exclusive_writes
        keys.append(key)
        if len(keys)==1:
            exc=sqlite3.OperationalError('database is locked')
            exc.sqlite_errorcode=sqlite3.SQLITE_BUSY
            raise exc
        return original(writer,user,connection,kind,action,key,payload)
    monkeypatch.setattr(review,'sign',locked)
    payload=review.commit_review(owner,employee,worker,{})
    assert keys==[payload['revision']]*2
    assert review.current(owner,worker)==payload
    with db.connect() as con:
        assert con.execute('SELECT count(*) FROM commands WHERE operation_id=?',(keys[0],)).fetchone()[0]==1
        assert con.execute('SELECT count(*) FROM objects WHERE kind=?',(review.KIND,)).fetchone()[0]==1
    binding['worker']='mismatch'
    with pytest.raises(WorkerError):
        review.current(owner,worker)


def test_no_retry_other_sqlite_error():
    calls=[]
    def fail():
        calls.append(1)
        raise sqlite3.OperationalError('unavailable')
    with pytest.raises(sqlite3.OperationalError):
        review.retry_busy(fail)
    assert calls==[1]


def detail(role='Manufacturer',tel='03-55113257',country='Malaysia',expiry='01-01-2030',product='Ready-Mixed Concrete'):
    parts=['+60389210800','Company','Fixture MY Sdn. Bhd.','Product Name',product,
           'A3. Manufacturer / Seller Information','Ownership',role,'Manufacturer name','Fixture MY Sdn Bhd',
           'Country of manufacturing',country,'Expiry Date',expiry,'Company Address','Address',
           '101 Test Street, Kuala Lumpur','Country','Malaysia','Phone Number',tel]
    return ''.join('<div>'+p+'</div>' for p in parts).encode()


def test_discovery_and_contact_boundaries():
    from verdantrock_leads.lead_collection.myhijau import product_type
    assert product_type('Low Carbon Concrete')=='低碳混凝土'
    assert product_type('Low carbon ready-mixed concrete')=='商品混凝土'
    assert product_type('Prestressed Spun Concrete Piles')=='管桩'
    assert product_type('Precast reinforced concrete square piles')=='预制混凝土'
    assert product_type('Portland Composite Cement')=='水泥'
    assert product_type('Ground Granulated Blast Furnace Slag (GGBS)') is None
    def get(path,listing):
        if path.startswith('company/'):
            return {'data':[{'id':456}]}
        if listing:
            return {'data':[{'id':123,'name':'Ready Mixed Concrete'}]}
        return detail()
    rows=discover(get,date(2026,12,15))
    assert len(rows)==1 and rows[0]['phone']=='+60355113257'
    for key in [dict(role='Seller'),dict(tel='+60389210800'),dict(country='Singapore'),
                dict(product='Concrete pump equipment')]:
        assert not parse_detail(detail(**key),'product/208/456/123',date(2026,12,15))


def test_cross_source_matching_and_formal_readback(tmp_path,monkeypatch):
    """Two independent legacy hits, one new manufacturer, plus a repeated product."""
    import json
    import dev_myhijau as my
    from verdantrock_leads.worker.service import WorkerService
    from datetime import timedelta
    root=tmp_path/'data'
    root.mkdir()
    (tmp_path/'config').mkdir()
    (tmp_path/'config/global_catalog.yaml').write_bytes(Path('config/global_catalog.yaml').read_bytes())
    with sqlite3.connect(root/'leads.sqlite3') as db:
        db.execute('create table companies (company_name text,country_code text)')
        db.executemany('insert into companies values (?,?)',[('Existing Mix Sdn. Bhd.','MY'),('Another Mix','SG')])
    with sqlite3.connect(root/'osm_leads.sqlite3') as db:
        db.execute('create table osm_records (content_json text)')
        db.execute('insert into osm_records values (?)',(json.dumps(dict(company_name='SITE PILES SDN BHD',country_code='MY')),))
    monkeypatch.setattr(my.workspaces,'ROOT',tmp_path)
    mgmt=ManagementService.create(tmp_path/'management.sqlite3',isolated_root=tmp_path)
    actor=mgmt.bootstrap_employee(EmployeeWrite(issuer='https://fixture.invalid',subject='owner',
        display_name='Test',role='admin',countries=['SG']))
    worker=WorkerService.create(tmp_path/'worker.sqlite3')
    scope=review.policy(dict(owner=actor['id'],worker=worker.authority_id),'fixture',worker.clock())
    monkeypatch.setattr(my,'current',lambda *_:scope)
    directory=my.Directory(SimpleNamespace(service=mgmt,directory=tmp_path),{},lambda db:actor)
    names=['EXISTING MIX','Site Piles','Another Mix','Another Mix']
    calls=[]
    def pages(path,listing):
        calls.append(path)
        if path=='company/208':return {'data':[{'id':str(i+1)} for i in range(4)]}
        if path.startswith('company/'):return {'data':[]}
        if listing:return {'data':[{'id':1,'name':'Ready Mixed Concrete'}]}
        name=names[int(path.split('/')[2])-1]
        return detail().replace(b'Fixture MY',name.encode())
    def fetcher(*args):
        batch=[]
        def get(path,listing):
            batch.append(path)
            return pages(path,listing)
        return get,batch
    directory.fetcher=fetcher
    first=directory.run(lambda *_:None)
    assert (first['added'],first['enriched'],first['existing'])==(1,2,0)
    first_ids={r['enterprise_id'] for r in directory.read()}
    assert len(first_ids)==3
    assert all(b'Another Mix' not in f.read_bytes() for f in directory.cache.glob('*.dpapi'))
    again=directory.run(lambda *_:None)
    assert again['existing']==3 and again['requests']==0 and len(calls)==13
    assert {r['enterprise_id'] for r in directory.read()}==first_ids
    later=worker.clock()+timedelta(days=31)
    directory.worker.clock=lambda:later
    assert directory.read()==[]
    directory.cleanup()
    assert not list(directory.cache.glob('*.dpapi'))


def test_route_limits_cannot_expand_to_sg_or_another_product():
    from verdantrock_leads.lead_collection.router import CountrySourceRouter
    from verdantrock_leads.lead_collection.errors import LeadError
    plan=CountrySourceRouter.plan_myhijau
    assert plan('config',country_code='MY',provider='myhijau',available_requests=6)['max_requests']==6
    for country,provider in [('SG','myhijau'),('MY','osm')]:
        with pytest.raises(LeadError):
            plan('config',country_code=country,provider=provider,available_requests=60)


def test_pages_restart_and_incremental_listing():
    from verdantrock_leads.lead_collection.myhijau_scan import scan
    pages={}
    class Cache:
        refresh=False
        def load(self,key,*,listing):
            return pages.get(key)
        def save(self,key,value):
            pages[key]=value
    calls=[]
    def get(path,listing,page=1):
        calls.append((path,page))
        if path=='company/208':
            return dict(data=[{'id':n} for n in range(1,12)] if page==1 else [{'id':12}],total=12,total_pages=2)
        if path=='company/209':
            return dict(data=[{'id':1}])
        if listing:
            return dict(data=[dict(id=page,name='Concrete pump' if page==1 else 'Precast concrete slab')],
                        total=2,total_pages=2)
        return detail().replace(b'Fixture MY',('Plant '+path.split('/')[2]).encode())
    def collect(limit):
        return scan(get,date(2026,12,15),('208','209'),[],Cache(),lambda:limit-len(calls),pytest.fail)
    first,summary=collect(9)
    assert len(first)==2 and summary['remaining']==11 and summary['partial']
    rows,summary=collect(100)
    assert len(rows)==12 and summary['visited']==13 and not summary['partial']
    assert calls.count(('company/208',1))==1 and calls.count(('company/208',2))==1
    assert calls.count(('product/208/1',2))==1
    count=len(calls)
    assert len(collect(count)[0])==12 and len(calls)==count
