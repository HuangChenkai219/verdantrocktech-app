"""No live workspace in these tests. Production encryption runs under the current Windows user."""
from pathlib import Path
import sys
from uuid import uuid4

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))


@pytest.mark.skipif(sys.platform!='win32',reason='Windows DPAPI')
def test_recovery_pack_is_local_sealed_checked_and_never_overwritten(tmp_path):
    import dev_company_records as records
    file=tmp_path/'recovery.dpapi'
    binding=str(uuid4())
    sample={'cn':[{'name':'Fixture concrete'}],'held':3}
    records.seal(file,binding,sample)
    assert b'Fixture concrete' not in file.read_bytes()
    assert records.unseal(file,binding)==sample
    with pytest.raises(FileExistsError):records.seal(file,binding,{})
    with pytest.raises((ValueError,OSError)):records.unseal(file,str(uuid4()))
    file.write_bytes(file.read_bytes()[:-8])
    with pytest.raises((ValueError,OSError)):records.unseal(file,binding)


from datetime import datetime,timedelta,timezone
import json

T=datetime(2026,12,25,tzinfo=timezone.utc)
def example(cc='cn',name='Synthetic Concrete'):
    return dict(enterprise_id=str(uuid4()),name=name,address='Plant 1',address_type='生产地址',
                company_type='Concrete',segments=['mix'],phone='office',email='help@fixture.invalid',
                source='https://fixture.invalid/record',country_code=cc.upper(),raw='forbidden html')


def meta(source='cn_gd_six',stamp=T):
    return dict(source=source,first=T.isoformat(),verified=stamp.isoformat(),revision=str(uuid4()))


@pytest.mark.skipif(sys.platform!='win32',reason='Windows DPAPI')
def test_durable_history_staleness_and_field_limits(tmp_path):
    from dev_company_records import CompanyRecords
    day=[T]
    path=tmp_path/'company-records.sqlite3'
    def reopen():
        return CompanyRecords(path,'owner-A',clock=lambda:day[0])
    CompanyRecords.create(path,'owner-A')
    store=reopen()
    row=example()
    key='cn:'+row['enterprise_id']
    info=meta()
    assert store.observe('cn',[(row,info)])==1
    assert store.observe('cn',[(row,info)])==0
    assert b'Synthetic Concrete' not in path.read_bytes()
    assert 'raw' not in store.get(key)
    for days in (30,90,365,3650):
        day[0]=T+timedelta(days=days)
        assert reopen().get(key)['name']==row['name']
        assert reopen().get(key)['freshness']==('review' if days>=90 else 'current')
        assert store.get(key)['verified_at']==T.isoformat()
    assert store.observe('cn',[(dict(row,address='Plant 2'),meta(stamp=day[0]))])==1
    assert store.get(key)['address']=='Plant 2'
    assert store.get(key)['first_seen']==T.isoformat()
    assert len(store.get(key)['history'])==2
    assert store.observe('cn',[(row,info)])==0
    assert store.get(key)['address']=='Plant 2'
    store.restrict(key,['phone'],'external withdrawal')
    assert not reopen().get(key).get('phone')
    assert reopen().get(key)['email']
    assert 'office' not in json.dumps(reopen().get(key))
    store.restrict(key,['name'],'revoked')
    assert not reopen().get(key)
    with pytest.raises(ValueError):CompanyRecords(path,'owner-B')


@pytest.mark.skipif(sys.platform!='win32',reason='Windows DPAPI')
def test_restricted_products_private_fields_and_held(tmp_path):
    from dev_company_records import CompanyRecords
    store=CompanyRecords.create(tmp_path/'company-records.sqlite3','owner')
    for source in ('cn_gd_readymix','paid','unknown'):
        assert store.observe('cn',[(example(),meta(source))])==0
    assert store.observe('cn',[(dict(example(),held=True),meta())])==0
    row=dict(example(),private_fields=['phone'],phones=['private'],phone='private')
    assert store.observe('cn',[(row,meta())])==1
    assert 'private' not in json.dumps(store.get('cn:'+row['enterprise_id']))
    assert not store.projection('cn:'+row['enterprise_id'],'export')['eligible']
    store.restrict('cn:'+row['enterprise_id'],['email'],'contractual expiry',T+timedelta(days=1))
    assert not store.get('cn:'+row['enterprise_id'],at=T+timedelta(days=2))


@pytest.mark.skipif(sys.platform!='win32',reason='Windows DPAPI')
def test_region_fallback_preserves_facts_not_provider_payload(tmp_path):
    from dev_company_records import CompanyRecords
    day=[T]
    store=CompanyRecords.create(tmp_path/'records.db','owner',clock=lambda:day[0])
    ordinary=example()
    special=example(name='Temporary only')
    proofs={ordinary['enterprise_id']:meta(),special['enterprise_id']:meta('cn_gd_readymix')}
    assert len(store.merge('cn',[ordinary,special],proofs))==2
    for n in (30,90,365):
        day[0]=T+timedelta(days=n)
        rows=store.merge('cn',[],proofs)
        assert [r['name'] for r in rows]==[ordinary['name']]
        assert rows[0]['verified_at']==T.isoformat()
    key='cn:'+ordinary['enterprise_id']
    store.restrict(key,['name'],'CRM exception',crm_only=True)
    assert not store.projection(key)['eligible']
    assert store.get(key)
    store.restrict(key,['address'],'legal')
    assert not store.merge('cn',[ordinary],proofs)
    assert not store.get(key)


@pytest.mark.skipif(sys.platform!='win32',reason='Windows DPAPI')
def test_singapore_profile_survives_bca_cache_loss(tmp_path):
    from dev_company_records import CompanyRecords
    store=CompanyRecords.create(tmp_path/'records.db','owner')
    lead=str(uuid4())
    master=str(uuid4())
    info=meta('sg_bca')
    view=dict(id=lead,enterprise_id=master,country_code='SG',name='Synthetic SG',
        profile_fields=[dict(field=k,value=v,source_provider='sg_bca',source_url='https://data.gov.sg/datasets/example',
        observed_at=T.isoformat(),address_type='registered_address' if k=='address' else None,
        evidence_id=str(uuid4()),destination_review_id=str(uuid4())) for k,v in [
        ('address','Factory'),('company_type','Concrete'),('business_contact','Company number')]])
    assert store.observe_sg(view,info,'202600001A')
    result=store.sg_view(lead)
    assert result['name']==view['name'] and len(result['profile_fields'])==3
    assert store.projection(lead)['prefills']['registration_id']=='202600001A'
    store.restrict(lead,['phone'],'phone withdrawn')
    assert store.sg_view(lead) is None
    bad=dict(view,id=str(uuid4()),profile_fields=[dict(v,source_provider='paid') for v in view['profile_fields']])
    assert not store.observe_sg(bad,info,'202600001A')


@pytest.mark.skipif(sys.platform!='win32',reason='Windows DPAPI')
def test_current_authorized_directory_only_then_disconnected(tmp_path):
    from dev_company_records import CompanyRecords,RegionalDirectory
    from types import SimpleNamespace
    db=CompanyRecords.create(tmp_path/'company-records.sqlite3','owner')
    row=example()
    account=SimpleNamespace()
    online=[True]
    def read(_cc,**kwargs):
        if not online[0]:raise FileNotFoundError
        return [row]
    directory=RegionalDirectory(db,account,lambda *_:True,read)
    directory.proofs=lambda cc:{row['enterprise_id']:meta()}
    assert directory.rows('cn')[0]['company_record']
    online[0]=False
    assert directory.rows('cn')[0]['name']==row['name']
    assert directory.rows('cn',only_ids={'other'})==[]
    directory.proofs=lambda cc:{row['enterprise_id']:dict(meta(),held=True)}
    assert directory.rows('cn')==[]


def test_local_map_authorization_is_separate_from_acquisition(monkeypatch):
    import dev_map_review as review
    from types import SimpleNamespace
    from contextlib import nullcontext
    from verdantrock_leads.worker.contracts import WorkerError
    actor={'id':'owner'}
    binding=dict(owner='owner')
    doc=review.policy(binding,'test',T)
    who=SimpleNamespace(service=SimpleNamespace(connect=lambda:nullcontext(None)))
    clock=SimpleNamespace(clock=lambda:T+timedelta(days=365))
    monkeypatch.setattr(review.review.dev_standing,'binding_for',lambda *_:binding)
    monkeypatch.setattr(review.review,'_latest',lambda *_:(doc,'owner'))
    with pytest.raises(WorkerError):review.current(who,clock)
    assert review.local_read(who,clock)==doc
    assert doc['valid_until']==(T+timedelta(days=90)).isoformat()
    doc['revoked']=True
    with pytest.raises(WorkerError):review.local_read(who,clock)


@pytest.mark.skipif(sys.platform!='win32',reason='Windows DPAPI')
def test_purpose_specific_restriction_does_not_take_away_unrelated_fields(tmp_path):
    from dev_company_records import CompanyRecords
    store=CompanyRecords.create(tmp_path/'records.db','owner')
    row=dict(example(),email='')
    key='cn:'+row['enterprise_id']
    store.observe('cn',[(row,meta())])
    store.restrict(key,['address'],'no copying the address',crm_only=True)
    assert store.get(key)['address']
    visible=store.projection(key)
    assert visible['eligible'] and 'address' not in visible['prefills']
    assert visible['prefills']['name']==row['name']
    assert not store.projection(key,'export')['eligible']
    store.restrict(key,['phone'],'revoke contact')
    assert store.get(key) is None
    assert store.projection(key)['prefills']['name']==row['name']
    assert not store.projection(key)['directory_visible']


@pytest.mark.skipif(sys.platform!='win32',reason='Windows DPAPI')
def test_no_fallback_to_restricted_raw_on_publication_failure(tmp_path):
    from dev_company_records import CompanyRecords
    store=CompanyRecords.create(tmp_path/'records.db','owner')
    row=dict(example(),email='',private_fields=['phone'])
    known={row['enterprise_id']:meta()}
    assert not store.merge('cn',[row],known)
    label=example(name='First name')
    proof=meta()
    store.observe('cn',[(label,proof)])
    changed=dict(label,private_fields=['phone'])
    store.merge('cn',[changed],{label['enterprise_id']:meta()})
    assert not store.get('cn:'+label['enterprise_id']).get('phone')
    assert not store.merge('cn',[dict(label,held=True)],{label['enterprise_id']:dict(proof,held=True)})


def test_recovery_uses_minimal_business_fields_no_cross_source_upgrade():
    from dev_company_transition import plan
    live=example()
    other=example(name='Other contract')
    seed=dict(format=1,purpose='recovery_only',as_of=T.isoformat(),sg=[],observations=[],
              regional={'cn':[live,other],'my':[],'vn':[]},admissions=[
                 dict(kind='formal_lead_admission_cn',created=T.isoformat(),updated=T.isoformat(),
                      revision=1,record={'provider':p,'enterprise_id':r['enterprise_id']})
                 for p,r in [('cn_gd_six',live),('cn_gd_readymix',other)]])
    capture=plan(seed)
    assert len(capture['cn'])==1
    row,info=capture['cn'][0]
    assert 'raw' not in row and row['name']==live['name'] and info['verified']==T.isoformat()
    seed['admissions'][0]['record']['held']=True
    assert not plan(seed)['cn']


@pytest.mark.skipif(sys.platform!='win32',reason='Windows DPAPI')
def test_shared_master_partial_updates_and_expiry_without_reclassifying_fields(tmp_path):
    from dev_company_records import CompanyRecords
    from types import SimpleNamespace
    from verdantrock_crm.models import LeadLinkPreview,LeadLinkWrite,FollowupWrite,UnlinkWrite
    from verdantrock_crm.repository import CrmRepository
    from verdantrock_crm.service import CrmService
    store=CompanyRecords.create(tmp_path/'records.db','owner',clock=lambda:T+timedelta(days=365))
    row=dict(example(),uscc='91445300MA0000000F',phone='Public telephone',email='fixture@fixture.invalid')
    key='cn:'+row['enterprise_id']
    store.observe('cn',[(row,meta())])
    user=SimpleNamespace(role='admin',employee_id=str(uuid4()),countries=['CN'])
    crm=CrmService(CrmRepository.create(tmp_path/'crm.sqlite3',isolated_root=tmp_path),
        employee_directory=lambda a:[dict(id=a.employee_id,role='admin',enabled=True,countries=a.countries)],
        lead_projection=lambda k,a,**kw:store.projection(k,kw['purpose']))
    snapshot=crm.preview_link(user,LeadLinkPreview(lead_id=key))
    receipt=crm.link(user,str(uuid4()),LeadLinkWrite(lead_id=key,confirmed=True,reason='ongoing work',
                     preview_revision=snapshot['preview_revision']))
    cid=receipt['value']['customer_id']
    def fields():return crm.links(user,customer_id=cid)['items'][0]['value']['business_fields']
    assert fields()['phone']=='Public telephone'
    store.observe('cn',[(dict(row,address='Verified site 2'),meta(stamp=T+timedelta(days=2)))])
    assert crm.get_customer(user,cid)['value']['address']=='Verified site 2'
    store.restrict(key,['phone'],'CRM restriction',crm_only=True)
    assert not fields().get('phone') and fields()['email']==row['email']
    assert store.get(key)['phone']==row['phone']
    store.restrict(key,['name'],'expired')
    assert fields()=={}
    crm.write_followup(user,str(uuid4()),FollowupWrite(customer_id=cid,due_at=T,content='Independent business'))
    assert crm.followups(user,country_code='CN')['total']==1
    assert b'Public telephone' not in crm.repository.path.read_bytes()
    crm.unlink(user,str(uuid4()),receipt['id'],receipt['revision'],UnlinkWrite(reason='keep history'))
    assert crm.stats(user,'CN')['customers']==1 and crm.followups(user,country_code='CN')['total']==1


@pytest.mark.skipif(sys.platform!='win32',reason='Windows DPAPI')
def test_staged_recovery_reopens_and_refuses_existing_target(tmp_path):
    from dev_company_transition import stage
    from dev_company_records import CompanyRecords
    p=tmp_path/'sealed.sqlite3'
    source=example()
    pairs={'cn':[(source,meta())]}
    stage(p,'fixture',pairs)
    assert CompanyRecords(p,'fixture').get('cn:'+source['enterprise_id'])['address']==source['address']
    with pytest.raises(FileExistsError):stage(p,'fixture',pairs)


@pytest.mark.skipif(sys.platform!='win32',reason='Windows DPAPI')
def test_withdrawal_also_masks_an_older_copy_and_cannot_reappear_on_reread(tmp_path):
    from dev_company_records import CompanyRecords
    store=CompanyRecords.create(tmp_path/'records.db','owner')
    row=dict(example(),email='')
    key='cn:'+row['enterprise_id']
    store.observe('cn',[(row,meta())])
    marked=dict(row,private_fields=['phone'])
    assert store.merge('cn',[marked],{row['enterprise_id']:meta()})==[]
    assert store.merge('cn',[row],{row['enterprise_id']:meta()})==[]
    assert 'office' not in json.dumps(store.projection(key))
    assert store.projection(key)['eligible']
    with store.connect() as db:
        assert db.execute('SELECT count(*) FROM restrictions').fetchone()[0]==1
        for rev,blob in db.execute('SELECT revision,sealed FROM facts'):
            assert 'office' not in str(store.open(key+':'+rev,blob))


@pytest.mark.skipif(sys.platform!='win32',reason='Windows DPAPI')
def test_publish_immediately_after_successful_admission_and_skip_cache_hits(tmp_path):
    from dev_myhijau import Directory
    from types import SimpleNamespace
    item=object.__new__(Directory)
    written=[]
    item.writer=SimpleNamespace(_command=lambda *args,**kw:dict(id='committed'))
    item.publish_companies=lambda:written.append('published')
    item.command({},None,'key','test_receive',{},None)
    assert not written
    assert item.command({},None,'key','cn_gd_six_formal_admit',{},None)==dict(id='committed')
    assert written==['published']
    def failed(*args,**kw):raise ValueError('original')
    item.writer._command=failed
    with pytest.raises(ValueError):item.command({},None,'key','cn_gd_six_formal_admit',{},None)
    assert written==['published']


def test_profile_index_can_read_without_an_available_source():
    from verdantrock_leads.lead_collection.formal_leads import FormalLeadService
    def unavailable(*args):raise OSError('offline')
    service=FormalLeadService(None,unavailable,source_many=unavailable,verify_owner=None)
    rows=[{'value':{'enterprise_id':'a'}}]
    with pytest.raises(OSError):service._evidence_for_rows(rows)
    service.company_view=lambda *args:None
    assert service._evidence_for_rows(rows)=={'a':None}


@pytest.mark.skipif(sys.platform!='win32',reason='Windows DPAPI')
def test_real_restriction_applies_to_source_fields_and_history(tmp_path):
    from dev_company_records import CompanyRecords
    clock=[T]
    store=CompanyRecords.create(tmp_path/'records.db','owner',clock=lambda:clock[0])
    row=example()
    key='cn:'+row['enterprise_id']
    store.observe('cn',[(row,meta())])
    store.restrict(key,['email'],'external deadline',T+timedelta(days=10))
    assert store.get(key)['email']
    clock[0]=T+timedelta(days=10)
    store.enforce()
    assert 'email' not in store.get(key)
    assert store.get(key)['phone']
    assert b'help@fixture.invalid' not in store.path.read_bytes()
    assert store.projection(key)['business_fields'].get('email') is None
    with store.connect() as db:
        assert all('email' not in store.open(key+':'+rev,blob)['fields'] for rev,blob in db.execute(
            'SELECT revision,sealed FROM facts'))


def test_preflight_is_scoped_to_business_sources_and_never_creates_a_database(tmp_path):
    from dev_company_transition import validate_baseline
    import sqlite3
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE objects(id TEXT,revision INTEGER,kind TEXT,value TEXT,updated_at TEXT)')
        later=(T+timedelta(days=1)).isoformat()
        db.execute("INSERT INTO objects VALUES('a',0,'formal_lead_admission_cn','{}',?)",(T.isoformat(),))
        db.execute("INSERT INTO objects VALUES('s',0,'unrelated','{}',?)",(later,))
        v=dict(admissions=[dict(id='a',revision=0,record={})],as_of=T.isoformat())
        validate_baseline(db,v)
        db.execute("INSERT INTO objects VALUES('r',0,'dev_bca_lead_revision','{}',?)",(later,))
        with pytest.raises(ValueError,match='source_policy_changed'):validate_baseline(db,v)
        db.execute("UPDATE objects SET revision=1 WHERE id='a'")
        with pytest.raises(ValueError,match='admissions_changed'):validate_baseline(db,v)
    assert not list(tmp_path.iterdir())


def test_business_record_does_not_accept_unverified_registration_or_private_origin():
    from dev_company_records import org_fields
    row=dict(example(),uscc='fake-customer-id')
    assert not org_fields('cn',row).get('uscc')
    assert not org_fields('vn',dict(example('vn'),tax_id='invalid')).get('tax_id')
    assert not org_fields('cn',dict(row,source='https://fixture.invalid/?token=blocked'))


@pytest.mark.skipif(sys.platform!='win32',reason='Windows DPAPI')
def test_live_directory_preserves_authorized_overlay_without_archiving_it(tmp_path):
    from dev_company_records import CompanyRecords
    from dev_enterprise_map import regional_row
    store=CompanyRecords.create(tmp_path/'records.db','owner')
    public=dict(example('my'),email='',source='https://fixture.invalid/contact')
    live=dict(public,name='Current registered title',address='Directory plant',
              address_type='Registered',email='directory@fixture.invalid',segments=['mix','precast'],
              cidb={'address':'Directory plant'},field_sources={'email':'https://fixture.invalid/book'},
              _official_site=(public['name'],public['address'],public['address_type']))
    key='my:'+public['enterprise_id']
    proofs={public['enterprise_id']:meta('my_official')}
    rows=store.merge('my',[live],proofs,public=[public])
    assert len(rows)==1 and rows[0]['company_record']
    assert regional_row('my',rows[0])==regional_row('my',live)|{'freshness':rows[0]['freshness']}
    assert rows[0]['field_sources']==live['field_sources']
    assert store.get(key)['name']==public['name']
    assert store.projection(key)['prefills']['address']==public['address']
    assert not store.projection(key)['business_fields'].get('email')
    expired=store.merge('my',[],proofs,public=[])
    assert expired[0]['address']==public['address'] and 'cidb' not in expired[0]
    store.restrict(key,['email'],'source withdrawal')
    withdrawn=store.merge('my',[live],proofs,public=[public])[0]
    assert not withdrawn.get('email') and 'cidb' not in withdrawn
