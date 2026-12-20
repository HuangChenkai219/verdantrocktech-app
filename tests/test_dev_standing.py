"""Isolated DEV_LOCAL fixtures. No live identity, network or real databases."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4
import sqlite3

import pytest

from verdantrock_leads.worker import dev_standing as dev
from verdantrock_leads.worker.contracts import WorkerError

NOW = datetime(2026, 12, 12, tzinfo=timezone.utc)
BIND = dict(profile='DEV_LOCAL', workspace='fixture', worker='fixture', owner=str(uuid4()))


def policy():
    return dev.policy(BIND, str(uuid4()), NOW)


def test_standing_scope_does_not_clone_entire_catalog(monkeypatch):
    from verdantrock_leads.search_planning.catalog import Catalog
    from verdantrock_leads.lead_collection.osm_package import singapore_pbf_review_scope
    def no_full_copy(*args, **kwargs):
        pytest.fail("single-area evidence read copied all country and keyword models")
    monkeypatch.setattr(Catalog, 'model_copy', no_full_copy)
    assert singapore_pbf_review_scope()['country_code'] == 'SG'


def test_repeated_policy_checks_reuse_only_identical_catalog_text(monkeypatch, tmp_path):
    from verdantrock_leads.search_planning import catalog
    import os
    path = tmp_path / 'global_catalog.yaml'
    path.write_text('countries: []\nareas: []\nindustries: []\nkeywords: []\nversion: "5.7"\n', encoding='utf8')
    calls = []
    parse = catalog.yaml.load
    def observe(text, *, Loader):
        assert Loader in (catalog.yaml.SafeLoader, getattr(catalog.yaml, 'CSafeLoader', catalog.yaml.SafeLoader))
        calls.append(text)
        return parse(text, Loader=Loader)
    monkeypatch.setattr(catalog.yaml, 'load', observe)
    first = catalog.load_catalog(tmp_path)
    first.keywords.append(None)
    assert catalog.load_catalog(tmp_path).keywords == []
    assert len(calls) == 1
    stat = path.stat()
    path.write_text(path.read_text(encoding='utf8').replace('5.7','5.8'), encoding='utf8')
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    assert catalog.load_catalog(tmp_path).version == '5.8'
    assert len(calls) == 2


def test_independent_windows_and_rights():
    grant = policy()
    assert dev.allowed(grant, BIND, NOW, 'acquire', fields=['phone','email'])
    for change in ({'profile':'production'}, {'worker':'new'}, {'owner':'another'}, {'workspace':'other'}):
        with pytest.raises(WorkerError):
            dev.allowed(grant, BIND | change, NOW, 'acquire')
    for action in ('crm','export','formal','paid','schedule'):
        with pytest.raises(WorkerError):
            dev.allowed(grant, BIND, NOW, action)
    with pytest.raises(WorkerError):
        dev.allowed(grant, BIND, NOW,'analyze',fields=['description'])
    with pytest.raises(WorkerError):
        dev.allowed(grant, BIND, NOW,'acquire',product='sg_bca')
    with pytest.raises(WorkerError):
        dev.allowed(grant | dict(revoked=True), BIND,NOW,'analyze')
    with pytest.raises(WorkerError):
        dev.allowed(grant, BIND, NOW+timedelta(days=90),'acquire')
    expiry = dev.retention_end(grant,NOW)
    assert expiry==NOW+timedelta(days=30)
    assert dev.allowed(grant, BIND, NOW+timedelta(days=2),'analyze',retained_until=expiry)
    with pytest.raises(WorkerError):
        dev.allowed(grant, BIND, expiry,'analyze',retained_until=expiry)


def test_budget_counts_unknown_and_scope():
    with sqlite3.connect(':memory:') as db:
        db.executescript("""CREATE TABLE provider_usage(provider,operation,status,created_at);
        CREATE TABLE worker_runs(id,status,external_pending,spec_json,authorization_id);""")
        db.execute("INSERT INTO worker_runs VALUES ('old','needs_reconciliation',1,?,?)",
                   ('{"provider":"overture","handler":"provider"}','overture'))
        db.execute("INSERT INTO provider_usage VALUES ('osm','sg_geofabrik_pbf','UNKNOWN',?)",(NOW.isoformat(),))
        dev.budget(db,NOW,2)
        for i in range(5):
            db.execute("INSERT INTO provider_usage VALUES ('osm','sg_bbbike_pbf','ok',?)",(NOW.isoformat(),))
        with pytest.raises(WorkerError,match='request_budget'):
            dev.budget(db,NOW,2)
        dev.budget(db,NOW,1)
        dev.budget(db,NOW+timedelta(days=1),2)
        assert db.execute("SELECT count(*) FROM provider_usage WHERE status='UNKNOWN'").fetchone()==(1,)


def test_synthetic_parsing_remains_unattended():
    from verdantrock_leads.enrichment.contacts import parse_phone
    assert parse_phone('6123 4567','SG').plan_valid


def test_worker_admission_scoped_to_source_and_resource():
    import json
    row=dict(id='new',spec_json=json.dumps(dict(handler='provider',provider='osm')))
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE worker_runs(id,status,external_pending,spec_json)')
        for name,provider,profile in [('failed','overture','sg_overture_range_v1'),
                                      ('old','osm','sg_geofabrik_contact_v1')]:
            db.execute("INSERT INTO worker_runs VALUES(?,'needs_reconciliation',1,?)",
                       (name,json.dumps(dict(handler='provider',provider=provider,limits=dict(profile=profile)))))
        dev.check_product_conflict(db)
        assert dev.can_claim(db,row)
        db.execute("INSERT INTO worker_runs VALUES('other','running',0,?)",
                   (json.dumps(dict(handler='provider',provider='sg_acra')),))
        assert dev.can_claim(db,row)
        db.execute("INSERT INTO worker_runs VALUES('other2','running',0,?)",
                   (json.dumps(dict(handler='provider',provider='sg_bca')),))
        assert not dev.can_claim(db,row)
        db.execute("UPDATE worker_runs SET status='completed' WHERE id='other2'")
        db.execute("UPDATE worker_runs SET status='running' WHERE id='old'")
        assert not dev.can_claim(db,row)
        db.execute("UPDATE worker_runs SET status='needs_reconciliation',spec_json=? WHERE id='old'",
                   (json.dumps(dict(handler='provider',provider='osm',limits=dict(profile='sg_bbbike_contact_v1'))),))
        with pytest.raises(WorkerError,match='unsafe_resume'):
            dev.check_product_conflict(db)


def test_local_access_independent_of_external_interval():
    value=policy()
    value['valid_until']=(NOW+timedelta(minutes=3)).isoformat()
    later=NOW+timedelta(days=1)
    with pytest.raises(WorkerError,match='authorization_expired'):
        dev.allowed(value,BIND,later,'acquire')
    for action in ('analyze','read','derive'):
        assert dev.allowed(value,BIND,later,action,retained_until=dev.retention_end(value,NOW))
    value['products'][dev.PRODUCT]['grant']['retention']='denied'
    with pytest.raises(WorkerError,match='source_rights'):
        dev.allowed(value,BIND,later,'read',retained_until=dev.retention_end(value,NOW))


def test_unbound_or_production_owner_is_denied(monkeypatch):
    monkeypatch.syspath_prepend(str(dev.pbf.ROOT/'scripts'))
    with pytest.raises(WorkerError,match='protected_database'):
        dev.binding_for(SimpleNamespace(directory='production'),SimpleNamespace(path='test'))


def test_one_scan_three_cohorts_not_capped_by_sample(tmp_path):
    import osmium
    from hashlib import sha256
    from verdantrock_leads.multi_source.osm_local import ExtractManifest
    from verdantrock_leads.worker import sg_pbf_contacts as pbf
    path=tmp_path/'fixture.osm.pbf'
    with osmium.SimpleWriter(str(path)) as writer:
        def point(i,tags,coords=(103.82,1.34)):
            writer.add_node(osmium.osm.mutable.Node(id=i,location=coords,tags=tags,version=1))
        point(1,dict(name='Fixture Concrete',industrial='concrete_plant',phone='61234567'))
        for n in range(2,57):
            point(n,dict(name=f'Workshop {n}',building='industrial'))
        point(57,{'name':'Fixture GGBS','contact:email':'amy@fixture.test','addr:street':'Main Road'})
        point(58,{'name':'Fixture GGBS','email':'amy@fixture.test'})
        point(59,dict(name='Fixture Keyword',phone='81234567'))
        point(60,{'name':'Fixture Cement','email':'private@fixture.test','email:private':'yes'})
        point(61,dict(name='Outside Concrete',industrial='concrete_plant'),(101.68,3.13))
        point(62,{'name':'Outside Cement','addr:country':'MY'})
    manifest=ExtractManifest(source_url=pbf.BB_ROOT+pbf.BB_FILE,license='ODbL-1.0',
        attribution='fixture',data_version='test',sha256=sha256(path.read_bytes()).hexdigest(),
        downloaded_at=NOW,country_codes=['SG'],synthetic=True)
    report, rows=dev.scan(path,manifest.model_dump(mode='json'),['fixture keyword'])
    a,b,c=(report['levels'][k] for k in 'ABC')
    assert a['objects']==1 and a['phone']==1
    assert b['objects']==56 and b['new_objects']==55 and b['new_contactable_labels']==0
    assert c['objects']==5 and c['names']==4 and c['email']==3
    assert c['address']==1 and c['any_contact']==5 and c['new_contactable_labels']==2
    assert len(rows)==50 and not report['scan_truncated']
    assert 'private@fixture.test' not in str(rows)
    assert 'amy@fixture.test' not in str(report)
