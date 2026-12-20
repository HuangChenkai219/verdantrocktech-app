"""Coverage and retention checks use synthetic records and isolated clocks."""
from datetime import datetime, timezone, timedelta, date
from pathlib import Path
from types import SimpleNamespace
import sqlite3
import sys

import pytest
from test_formal_leads import workflow

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from verdantrock_leads.worker.contracts import WorkerError


def test_unconfirmed_product_stays_blocked_without_blocking_directory():
    from dev_myhijau import check_pending
    db=sqlite3.connect(':memory:')
    db.execute('CREATE TABLE provider_usage(provider,operation,status)')
    db.execute("INSERT INTO provider_usage VALUES('myhijau','product_detail','reserved')")
    check_pending(db,'directory')
    with pytest.raises(WorkerError, match='unsafe_resume'):
        check_pending(db,'product_detail')
    db.execute("INSERT INTO provider_usage VALUES('myhijau','directory','UNKNOWN')")
    with pytest.raises(WorkerError, match='unsafe_resume'):
        check_pending(db,'directory')
    assert db.execute('select count(*) from provider_usage').fetchone()[0]==2


def test_admission_updates_are_separate_from_first_approval():
    from dev_sg_bca_leads import delta_key
    assert delta_key('parent',1,{'a':'x'}) != delta_key('parent',1,{'a':'y'})
    assert delta_key('parent',1,{'a':'x'}) != delta_key('parent',2,{'a':'x'})
    assert delta_key('parent',1,{'a':'x','b':'y'}) == delta_key('parent',1,{'b':'y','a':'x'})

def test_only_fresh_linked_manufacturer_and_correct_role():
    from verdantrock_leads.lead_collection.myhijau_list import project_company
    now=datetime(2026,12,16,tzinfo=timezone.utc)
    company=dict(id=17,company_name='Unity Sdn Bhd',phone_no='03-55113257',address_1='12 Test Road',
                 city='Ipoh',postcode='31200')
    product=dict(company='17',name='Cementitious Plaster',id='345',role=2,expiry='01-02-2020')
    entry=project_company(company,[product],'208',now,now,now)
    assert entry['segments']==['mortar'] and entry['certificate_status']=='expired'
    assert entry['phone']=='+60355113257' and entry['email']==''
    assert not project_company(company,[dict(product,role=1)],'208',now,now,now)
    assert not project_company(company,[dict(product,company='18')],'208',now,now,now)
    assert not project_company(company,[product],'208',now-timedelta(days=30),now,now)


def test_renewal_deadline_uses_received_at_and_never_extends_on_cache_read():
    from dev_cidb import renewal_due
    now=datetime(2026,12,16,tzinfo=timezone.utc)
    assert not renewal_due(now, now+timedelta(days=26), now+timedelta(days=90))
    assert renewal_due(now, now+timedelta(days=28), now+timedelta(days=90))
    assert not renewal_due(now, now+timedelta(days=28), now+timedelta(days=29))
    assert not renewal_due(now, now+timedelta(days=90), now+timedelta(days=90))


def test_signed_refresh_restores_same_lead_and_followup(workflow):
    from test_sg_bca_bulk import row,page
    from dev_sg_bca_leads import grant_and_admit, grant_profile_fields, leads
    from uuid import uuid4
    actor,_,clock,_,service,*_=workflow
    end=clock[0]+timedelta(days=2)
    observation=leads.parse(page(row(expiry_date='01/01/2020')),0).records[0]
    def fresh(until):
        return leads.admission(observation,'signed-scope',clock[0],until).model_copy(update={'synthetic':True})
    item=fresh(end)
    items={item.enterprise_id:item}
    service.source=items.get
    service.admission_cohort=lambda:items
    service.require_complete_profile=True
    admission=grant_and_admit(service,actor,str(uuid4()),items,end)
    key=admission['items'][0]['id']
    initial=service.followups(actor,key)
    service.follow_up(actor,key,str(uuid4()),initial['revision'],dict(stage='contacted',priority='high',outcome='contact_made',next_followup_on='2026-12-02'))
    clock[0]=end
    assert service.get(actor,key)['state']=='needs_recheck'
    renewed=end+timedelta(days=2)
    items[item.enterprise_id]=fresh(renewed)
    assert service.get(actor,key)['state']=='needs_recheck'
    grant_profile_fields(service,actor,str(uuid4()),items,renewed)
    restored=service.get(actor,key)
    assert restored['id']==key and restored['state']=='prospect'
    assert restored['follow_up_stage']=='contacted' and restored['follow_up_priority']=='high'
    assert service.batch_preview(actor)['existing']==1 and service.batch_preview(actor)['eligible']==0

def test_project_website_requires_same_entity_and_work_scope():
    from dev_cream import additional_websites
    def page(*lines):
        return ''.join(f'<p>{v}</p>' for v in lines).encode()
    contact=page('Contact - Geo Sepakat Engineering Sdn Bhd','Call us','03-55113257','Get Direction','1 Jalan Office Selangor')
    assert additional_websites(dict(geo=contact),[])==[]
    work=page('Services - Geo Sepakat Engineering Sdn Bhd','High Pressure Grouting and Jet Grouting')
    assert additional_websites(dict(geo=contact,geo_work=work),[])[0]['segments']==['project']
    assert not additional_websites(dict(geo=contact,geo_work=work.replace(b'Geo Sepakat',b'Other')),[])

def test_malaysia_identity_survives_real_blob_expiry_and_reobservation(tmp_path):
    import json
    import dev_cidb_review as review
    import dev_myhijau as my
    from dev_cidb import Certification
    from verdantrock_leads.management.service import ManagementService
    from verdantrock_leads.management.contracts import EmployeeWrite
    from verdantrock_leads.worker.service import WorkerService
    from verdantrock_leads.lead_collection.cidb import parse_pages
    from test_cidb import fixture_record
    db=ManagementService.create(tmp_path/'management.sqlite3',isolated_root=tmp_path)
    user=db.bootstrap_employee(EmployeeWrite(issuer='https://fixture.invalid',subject='fixture',
        display_name='Owner',role='admin',countries=['SG']))
    owner=SimpleNamespace(service=db,directory=tmp_path)
    WorkerService.create(tmp_path/'worker.sqlite3')
    cid=Certification(owner,{},lambda _:user)
    start=datetime(2026,12,16,tzinfo=timezone.utc)
    cid.policy_reader=lambda *_:review.policy(dict(owner=user['id']),'fixture',start)
    now=[start]
    cid.worker.clock=lambda:now[0]
    scope,actor=cid.authorize()
    def store(observed):
        rows,stats=parse_pages([(376,fixture_record(1,'NEW SDN BHD','1251226PK1001','Ready Mix Concrete','25/12/2026'))],now[0].date())
        return cid.admit(scope,actor,rows,stats,observed,[],[],lambda *_:None)
    assert store(start)['added']==1
    def inspect():
        with db.connect() as con:
            r=con.execute("SELECT id,value FROM objects WHERE kind=?",(my.KIND,)).fetchone()
            return r[0],json.loads(r[1])['cidb_ref']['until']
    old,limit=inspect()
    now[0]=start+timedelta(days=28)
    assert len(cid.read())==1 and cid.read()[0]['certificate_status']=='expired'
    assert store(start)['evidence_writes']==0 and inspect()==(old,limit)
    now[0]=start+timedelta(days=30)
    assert not cid.read() and inspect()==(old,limit)
    with pytest.raises(WorkerError,match='source_rights'):
        store(start)
    store(now[0])
    assert len(cid.read())==1 and inspect()[0]==old and inspect()[1]!=limit
    now[0]=start+timedelta(days=60)
    assert not cid.read()
