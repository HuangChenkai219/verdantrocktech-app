"""CIDB scope, certification and company matching. No business data or external calls."""
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from types import SimpleNamespace
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import dev_cidb_review as review
from verdantrock_leads.management.service import ManagementService
from verdantrock_leads.management.contracts import EmployeeWrite
from verdantrock_leads.worker.contracts import WorkerError


def test_independent_cidb_policy_expires_and_cannot_move_workspace(tmp_path, monkeypatch):
    db = ManagementService.create(tmp_path/'management.sqlite3', isolated_root=tmp_path)
    employee = db.bootstrap_employee(EmployeeWrite(issuer='https://fixture.invalid', subject='test',
        display_name='Local fixture', role='admin', countries=['SG']))
    owner = SimpleNamespace(service=db, directory=tmp_path, _current=lambda con: db.get(employee['id'], con=con),
                            _reusable=lambda *_: True)
    now = datetime.now(timezone.utc)
    binding = dict(profile='DEV_LOCAL', owner=employee['id'], worker='a')
    monkeypatch.setattr(review.dev_standing, 'binding_for', lambda *_: binding.copy())
    worker = SimpleNamespace(clock=lambda: now)
    with pytest.raises(WorkerError, match='authorization_missing'):
        review.current(owner, worker)
    grant = review.commit_review(owner, employee, worker, {})
    assert grant['provider'] == 'cidb' and grant['country'] == 'MY'
    assert not any(grant[k] for k in ('automatic', 'marketing', 'export', 'crm', 'cost'))
    assert (grant['daily'], grant['interval'], grant['retention_days']) == (180, 3, 30)
    assert review.current(owner, worker) == grant
    assert db.get(employee['id'])['value']['countries'] == ['SG']
    binding['worker'] = 'b'
    with pytest.raises(WorkerError, match='authorization_scope'):
        review.current(owner, worker)
    binding['worker'] = 'a'
    worker.clock = lambda: now + timedelta(days=90)
    with pytest.raises(WorkerError, match='authorization_expired'):
        review.current(owner, worker)


def test_router_limits_cidb_to_approved_my_channels():
    from dev_cidb import endpoint
    from verdantrock_leads.lead_collection.router import CountrySourceRouter
    from verdantrock_leads.lead_collection.errors import LeadError
    config = Path(__file__).resolve().parents[1]/'config'
    for country, provider in [('SG','cidb'), ('MY','myhijau')]:
        with pytest.raises(LeadError):
            CountrySourceRouter.plan_cidb(config, country_code=country, provider=provider)
    assert '2025' in endpoint('book')
    assert 'ccpm.cidb.gov.my' in endpoint('local')
    assert 'convince.cidb.gov.my' in endpoint('online')
    with pytest.raises(WorkerError):
        endpoint('https://other.invalid/')


def fixture_record(number, name, pps, product, expiry='25/12/2026', addr='12 West Industrial Estate, Perak', email='contact@fixture.example'):
    return [(36, f'{number}.'), (62, name), (36, 'Add.: '+addr), (36, 'Tel:'), (62, '03-55113257'),
            (160, 'Email: '+email), (46, 'PPS NO.:'), (94, pps), (46, 'Start date: 26/12/2025'),
            (160, 'Expired date: '+expiry), (45, 'Product Name:'), (45, product), (45, 'Brand:'),
            (160, 'Malaysian Standard:'), (46, 'Example'), (160, 'MS 1314'), (46, 'Certification Body:'),
            (160, 'CERT NO.'), (46, 'SIRIM QAS'), (160, 'TEST-CERT')]


def test_cross_page_company_multiple_sites_and_pps_stay_distinct():
    from verdantrock_leads.lead_collection.cidb import parse_pages, combine
    from verdantrock_leads.lead_collection.myhijau import product_type
    day = date(2026, 12, 15)
    one = fixture_record(1, 'ACME SDN. BHD.', '1251226PK1001', 'Precast Reinforced Concrete Square Piles')
    second = fixture_record(1, 'ACME SDN. BHD.', '1251226PK1002', 'Precast Pretensioned Spun Concrete Piles', addr='23 South Industrial Estate, Johor')
    later = fixture_record(2, 'Different Sdn Bhd', '1251226PK1003', 'Ready Mix Concrete')
    expired = fixture_record(3, 'Expired Sdn Bhd', '1241226PK1004', 'Ready Mix Concrete','14/12/2026')
    wrong = fixture_record(4, 'Agent Sdn Bhd', '1251226PK1005', 'Steel Framing System')
    imported = fixture_record(5, 'Importer Sdn Bhd', '2251226CN1005', 'Portland Cement')
    rows, stats = parse_pages([(360, one), (361, second[2:]+second[6:]+later+expired+wrong+imported)], day)
    assert stats['expired'] == 1
    assert len(rows) == 3
    a, b, historical = rows
    assert historical['certificate_status']=='expired' and historical['cidb']['active']==0
    assert a['company_type'] == '管桩' and a['cidb']['count'] == 2
    assert a['address'].startswith('23 South') and a['cidb']['pps'] == '1251226PK1002'
    assert b['company_type'] == '商品混凝土' and a['phone'] == b['phone']
    assert product_type('Precast Reinforced Concrete Square Piles') == '预制混凝土'
    previous = dict(a, source='https://www.myhijau.my/directory/product/209/1/2', email='', phone='+60355113258')
    del previous['cidb']
    result, delta = combine([previous], rows)
    assert delta == dict(added=2, enriched=1, existing=0)
    assert result[0]['phone'] == previous['phone'] and result[0]['email'] == a['email']
    assert combine(result, rows)[1] == dict(added=0,enriched=0,existing=3)


def test_expired_supplier_never_lends_contacts_to_new_company():
    from verdantrock_leads.lead_collection.cidb import parse_pages
    one = fixture_record(1, 'Old SDN BHD', '1251226PK1001', 'Ready Mix Concrete', '01/12/2026')
    two = fixture_record(2, 'New SDN BHD', '1251226PK1002', 'Ready Mix Concrete')
    rows, stats = parse_pages([(376, one + two[:3] + two[6:])], date(2026,12,15))
    assert [v['name'] for v in rows] == ['Old SDN BHD'] and stats['entries'] == 2

def test_manufacturer_conflicts_and_non_incorporated_business():
    from verdantrock_leads.lead_collection.cidb import parse_pages
    one = fixture_record(1, 'First Sdn Bhd', '1251226PK1001', 'Ready Mix Concrete')
    one[14] = (46, 'Manufacturer ID: Another')
    one.insert(16,(46, 'Company Sdn Bhd'))
    two = fixture_record(2, 'Good Concrete Trading', '1251226PK1002', 'Ready Mix Concrete')
    two[14] = (46, 'Good Concrete Trading')
    rows, stats = parse_pages([(376, one + two)], date(2026,12,15))
    assert [v['name'] for v in rows] == ['Good Concrete Trading']
    assert stats['ambiguous_manufacturer'] == 1


def test_admission_combines_independent_evidence_without_duplicate_objects(tmp_path):
    import dev_myhijau as my
    import dev_cidb
    from verdantrock_leads.worker.service import WorkerService
    from verdantrock_leads.lead_collection.cidb import parse_pages
    import json

    db = ManagementService.create(tmp_path/'management.sqlite3', isolated_root=tmp_path)
    user = db.bootstrap_employee(EmployeeWrite(issuer='https://fixture.invalid',subject='fixture',
        display_name='Owner',role='admin',countries=['SG']))
    owner = SimpleNamespace(service=db,directory=tmp_path)
    WorkerService.create(tmp_path/'worker.sqlite3')
    cid = dev_cidb.Certification(owner, {}, lambda _:user)
    now = datetime.now(timezone.utc)
    cid.policy_reader = lambda *_: review.policy(dict(owner=user['id']), 'fixture', now)
    scope, actor = cid.authorize()
    existing = fixture_record(1, 'Another SDN BHD', '1251226PK1001', 'Ready Mix Concrete','25/12/2038')
    new = fixture_record(2, 'New SDN BHD', '1251226PK1002', 'Precast Pretensioned Spun Concrete Piles','25/12/2038')
    rows, stats = parse_pages([(376,existing+new)],date(2026,12,15))
    first = dict(rows[0], email='',source='https://www.myhijau.my/directory/product/208/1/2')
    del first['cidb']
    with db.connect(True) as con:
        db._insert(con,my.KIND,user['id'],dict(enterprise_id=first['enterprise_id'],grant='parent',
            file='prior',sha256='unchanged',provider='myhijau'),first['enterprise_id'])
    def save():
        return cid.admit(scope,actor,rows,stats,now,[first],[],lambda *_:None)
    result = save()
    assert (result['added'],result['enriched'],result['existing']) == (1,1,0)
    again = save()
    assert (again['added'],again['enriched'],again['existing']) == (0,0,2)
    assert len(cid.read()) == 2
    with db.connect() as con:
        data = [json.loads(r[0]) for r in con.execute("SELECT value FROM objects WHERE kind=?",(my.KIND,))]
        assert len(data) == 2 and any(v.get('sha256')=='unchanged' for v in data)
        assert all('cidb_ref' in v and 'email' not in v and 'phone' not in v for v in data)
        assert con.execute("SELECT count(*) FROM audit WHERE action='cidb_formal_admit'").fetchone()[0]==1
