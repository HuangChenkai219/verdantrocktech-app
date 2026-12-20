"""Small generated PBF only, no HTTP or application databases."""
from datetime import datetime,timezone
from hashlib import sha256

import pytest

from verdantrock_leads.worker.sg_pbf_contacts import project_contacts,proposal,GEOFABRIK_SG,ROOT
from verdantrock_leads.multi_source.osm_local import (LocalOSMSource,RegionalContactLimits,
    ExtractManifest,SearchRequest,LocalError)
from verdantrock_leads.lead_collection.osm_package import TAGS,SG_REVIEW_TAGS
from verdantrock_leads.worker.contracts import SgPbfLimits,TaskSpec,DailySchedule


def test_geofabrik_contacts(tmp_path):
    import osmium
    path=tmp_path/'fixture.osm.pbf'
    tags={'name':'Fixture Concrete','industrial':'concrete_plant','phone':'61234567',
          'contact:phone':'81234567','contact:email':'role@fixture.test','email':'a.b@fixture.test',
          'addr:street':'Fixture Road','addr:unit':'1','note':'not retained'}
    with osmium.SimpleWriter(str(path)) as writer:
        for i,coords in enumerate([(103.82,1.34),(101.68,3.13),(114.94,4.90)],1):
            writer.add_node(osmium.osm.mutable.Node(id=i,location=coords,tags=tags,version=1))
    now=datetime.now(timezone.utc)
    scope=proposal(now,'test',tmp_path)['region']
    manifest=ExtractManifest(source_url=GEOFABRIK_SG,license='ODbL-1.0',attribution='fixture',
        data_version='test',downloaded_at=now,sha256=sha256(path.read_bytes()).hexdigest(),
        country_codes=['MY','SG','BN'],synthetic=True)
    opts=dict(path=path,manifest=manifest,tag_config=ROOT/'config/osm_tags.yaml')
    source=LocalOSMSource(options=opts,singapore_limits=RegionalContactLimits(),target_industries=True)
    batch=source.search(SearchRequest(country_code='SG',region=scope['region'],bbox=scope['bbox'],
                                     queries=['fixture'],max_records=5000))
    assert len(batch.candidates)==1
    rows,counts=project_contacts(batch,lambda _: None,lambda _:None)
    assert rows[0]['osm_id']=='node/1'
    assert set(rows[0]['tags'])==set(tags)-{'note'}
    assert counts['parsed_email']==counts['parsed_phone']==2
    assert counts['pending_contacts']==counts['acra_matched']==0
    assert not ({'phone','email'} & (TAGS|SG_REVIEW_TAGS))
    with pytest.raises(LocalError):
        LocalOSMSource(options={**opts,'manifest':manifest.model_copy(update={'source_url':'https://fixture.invalid/other'})},
                       singapore_limits=RegionalContactLimits(),target_industries=True)


def test_budget_fence():
    with pytest.raises(ValueError):
        SgPbfLimits(max_bytes=260000001)
    with pytest.raises(ValueError):
        TaskSpec(provider='osm',handler='provider',scope=dict(country_code='SG',region='sg_osm_pbf_review',
            purposes=['contact_evidence'],industries=['cement'],providers=['osm']),
            limits=SgPbfLimits(),schedule=DailySchedule(anchor_date=datetime.now().date()))


def test_cache_failure_stops_before_file_request(tmp_path):
    from types import SimpleNamespace
    from verdantrock_leads.worker.sg_pbf_contacts import ContactRun
    from verdantrock_leads.worker.contracts import WorkerError
    path=tmp_path/'existing.osm.pbf'
    path.write_bytes(b'fixture')
    def checksum_only(ctx,index,*args,**kwargs):
        if index!=0:
            pytest.fail('no PBF request allowed')
        return ('a'*32,)
    trial=SimpleNamespace(path=path,diagnostic={},receive=checksum_only)
    with pytest.raises(WorkerError,match='protected_database'):
        ContactRun.execute(trial,SimpleNamespace(check=lambda:None))
    assert trial.diagnostic['stage']=='cache_open'
    assert path.read_bytes()==b'fixture'


def test_single_bbbike_record_through_isolated_reader(tmp_path):
    import osmium
    from verdantrock_leads.worker.sg_pbf_contacts import BB_ROOT,BB_FILE,bb_limits
    from verdantrock_leads.lead_collection.contracts import stable_id
    from verdantrock_leads.lead_collection.osm_package import singapore_pbf_review_scope
    path=tmp_path/BB_FILE
    tags={'name':'Fixture Materials Pte Ltd','industrial':'concrete_plant',
          'contact:phone':'81234567','email':'person@fixture.test',
          'addr:street':'Example Road','addr:unit':'12','note':'not allowed'}
    with osmium.SimpleWriter(str(path)) as writer:
        writer.add_node(osmium.osm.mutable.Node(id=777,location=(103.82,1.34),tags=tags,version=1))
    manifest=ExtractManifest(source_url=BB_ROOT+BB_FILE,license='ODbL-1.0',attribution='fixture',
        data_version='fixture',sha256=sha256(path.read_bytes()).hexdigest(),
        downloaded_at=datetime.now(timezone.utc),country_codes=['SG'],synthetic=True)
    source=LocalOSMSource(options=dict(path=path,manifest=manifest,tag_config=ROOT/'config/osm_tags.yaml'),
                          singapore_limits=bb_limits(),target_industries=True,bbbike_contacts=True)
    scope=singapore_pbf_review_scope(ROOT/'config')
    batch=source.search(SearchRequest(country_code='SG',region=scope['region'],bbox=scope['bbox'],
                                     queries=['fixture'],max_records=50))
    def lookup(name):
        return dict(partial=False,next_offset=None,items=[dict(name=tags['name'],synthetic=False,
            enterprise_id='fixture',status='consistent',locations=[dict(provider='osm',relationship_reviewed=True,
            id=stable_id('map_place','osm','node/777'))])])
    rows,summary=project_contacts(batch,lookup,lambda _:False)
    assert summary['objects']==summary['distinct_labels']==summary['contactable_labels']==1
    assert summary['parsed_email']==summary['parsed_phone']==summary['both_objects']==1
    assert summary['acra_matched']==summary['new_contactable']==summary['new_four_candidates']==1
    assert rows[0]['osm_id']=='node/777' and 'note' not in rows[0]['tags']
    assert {x['normalized'] for x in rows[0]['contacts']}=={'+6581234567','person@fixture.test'}
    assert project_contacts(batch,lookup,lambda _:True)[1]['new_contactable']==0
    assert project_contacts(batch,lookup,lambda _:None)[1]['unknown_baseline']==1


def test_bbbike_checksum_and_caps():
    from verdantrock_leads.worker.sg_pbf_contacts import checksum_entry
    assert checksum_entry(b'a'*32+b'  Other.osm.pbf\n') is None
    assert checksum_entry(b'a'*32+b'  Singapore.osm.pbf\n')=='a'*32
    assert checksum_entry(b'SHA256 (Singapore.osm.pbf) = '+b'f'*64+b'\n')=='f'*64
    with pytest.raises(ValueError):
        SgPbfLimits(profile='sg_bbbike_contact_v1')
    with pytest.raises(ValueError):
        SgPbfLimits(profile='sg_bbbike_contact_v1',max_bytes=67108864,max_records=5000)


def test_close_does_not_settle_or_repeat():
    import sqlite3
    from verdantrock_leads.worker.sg_pbf_contacts import close_prior
    db=sqlite3.connect(':memory:')
    db.executescript("""CREATE TABLE worker_runs(id,status,external_pending,lease_token);
        CREATE TABLE worker_commands(operation_id,actor,command,target_id,payload_hash,result_json,created_at);
        CREATE TABLE worker_events(run_id,code,created_at);
        CREATE TABLE provider_usage(run_id,id,status);""")
    rid='5e55cfb4-0de0-546c-b63a-2e26b7927698'
    db.execute("INSERT INTO worker_runs VALUES(?,'needs_reconciliation',1,NULL)",(rid,))
    db.execute("INSERT INTO provider_usage VALUES(?,532,'UNKNOWN')",(rid,))
    for _ in range(2):
        close_prior(db,dict(execution=rid,usage=532,outcome='UNKNOWN',revision='fixture'),'fixture',datetime.now(timezone.utc))
    assert db.execute('SELECT status,external_pending FROM worker_runs').fetchone()==('closed_unresolved',0)
    assert db.execute('SELECT status FROM provider_usage').fetchone()==('UNKNOWN',)
    assert db.execute('SELECT count(*) FROM worker_events').fetchone()==(1,)
    db.close()
