"""CRM-02. All records and employee grants are independent, disposable fixtures."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from verdantrock_crm import models
from verdantrock_crm.models import CustomerWrite, FollowupWrite, LeadLinkWrite
from verdantrock_crm.repository import CrmRepository
from verdantrock_crm.service import CrmService


def key():
    return str(uuid4())


@pytest.fixture
def env(tmp_path):
    users = [SimpleNamespace(employee_id=key(),role=role,countries=countries)
             for role,countries in [('admin',['CN','SG']),('sales',['CN']),('readonly',['CN']),('admin',['SG'])]]
    people = [dict(id=x.employee_id,enabled=True,countries=x.countries,role=x.role) for x in users]
    def open_crm():
        return CrmService(CrmRepository(tmp_path/'crm.sqlite3',isolated_root=tmp_path),
                          employee_directory=lambda _:people)
    CrmRepository.create(tmp_path/'crm.sqlite3',isolated_root=tmp_path)
    return open_crm(), *users, open_crm


def dossier(actor):
    a,b = key(),key()
    return CustomerWrite(name='合成管桩企业',country_code='CN',owner_id=actor.employee_id,
        registration_id='Fixture-01',independent_basis='客户直接提供',
        sites=[dict(id=a,name='甲厂',address='示例路一号'),dict(id=b,name='乙厂',address='示例路二号')],
        contacts=[dict(name='甲工',role='技术负责人',title='总工',phone='示例电话',site_id=a,primary=True),
                  dict(name='乙工',role='采购',wechat='示例微信',site_id=b,primary=True)],
        demands=[dict(site_id=a,product='管桩免压蒸掺合料',scenario='管桩',quantity='12.5',unit='吨/月'),
                 dict(site_id=b,product='超级粉煤灰'),dict(product='未来产品',notes='待核实')])


def test_two_sites_and_duplicate_control(env):
    crm,user,sales,reader,sg,reopen=env
    item=dossier(user)
    op=key()
    first=crm.write_customer(user,op,item)
    assert crm.write_customer(user,op,item)==first
    current=reopen().get_customer(user,first['id'])
    assert current['value']['status']=='prospect'
    assert [v['site_id'] for v in current['value']['contacts']]==[str(s.id) for s in item.sites]
    assert current['value']['demands'][1]['quantity'] is None
    assert current['value']['demands'][2]['site_id'] is None
    for word in ('乙工','甲厂','示例微信','超级粉煤灰','管桩免压蒸掺合料','未来产品'):
        assert crm.customers(user,country_code='CN',text=word)['total']==1
    with pytest.raises(ValueError,match='duplicate_customer'):
        crm.write_customer(user,key(),dossier(user).model_copy(update={'registration_id':'ＦＩＸＴＵＲＥ-01'}))
    with pytest.raises(ValueError,match='same_name_review'):
        crm.write_customer(user,key(),CustomerWrite(name=item.name,owner_id=user.employee_id,country_code='CN',independent_basis='客户直接提供'))
    second=CustomerWrite(name=item.name,owner_id=user.employee_id,country_code='CN',registration_id='OTHER-02',independent_basis='独立取得')
    crm.write_customer(user,key(),second)
    assert crm.stats(user,'CN')['customers']==2
    assert crm.customers(sales,country_code='CN')['total']==0
    with pytest.raises(ValueError,match='scope_forbidden'):
        crm.get_customer(sg,current['id'])
    with pytest.raises(ValueError,match='forbidden'):
        crm.write_customer(reader,key(),item)
    with pytest.raises(ValueError,match='site'):
        crm.write_followup(user,key(),FollowupWrite(customer_id=first['id'],site_id=key(),content='cross-site',due_at=datetime.now(timezone.utc)))
    bad=item.model_copy(update={'contacts':[item.contacts[0],item.contacts[0]]})
    with pytest.raises(ValueError,match='primary'):
        crm.write_customer(user,key(),bad,first['id'],first['revision'])
    changed=crm.write_customer(user,key(),item.model_copy(update={'status':'active'}),first['id'],first['revision'])
    assert crm.customers(user,country_code='CN',status='active')['items'][0]['id']==changed['id']


def test_visit_reschedule_finish_next_action_and_restart(env):
    crm,user,sales,reader,sg,reopen=env
    created=crm.write_customer(user,key(),dossier(user))
    cid=created['id']
    site=created['value']['sites'][0]['id']
    t=datetime(2031,3,5,10,tzinfo=timezone(timedelta(hours=8)))
    plan=crm.write_followup(user,key(),FollowupWrite(customer_id=cid,site_id=site,method='visit',
        content='技术交流',due_at=t+timedelta(hours=3),remind_at=t-timedelta(minutes=1)))
    assert crm.agenda(user,at=t)['counts']['due']==1
    assert crm.agenda(user,at=t)['counts']['today']==1
    move=models.FollowupChange(action='reschedule',due_at=t+timedelta(days=2),
        remind_at=t+timedelta(days=1),content='改为现场拜访')
    with pytest.raises(ValueError,match='not_found'):
        crm.change_followup(sales,key(),plan['id'],plan['revision'],move)
    with pytest.raises(ValueError,match='forbidden'):
        crm.change_followup(reader,key(),plan['id'],plan['revision'],move)
    with pytest.raises(ValueError,match='revision_conflict'):
        crm.change_followup(user,key(),plan['id'],key(),move)
    moved=crm.change_followup(user,key(),plan['id'],plan['revision'],move)
    with pytest.raises(ValueError,match='revision_conflict'):
        crm.change_followup(user,key(),plan['id'],plan['revision'],move)
    assert crm.agenda(user,at=t)['counts']==dict(pending=1,today=0,upcoming=1,overdue=0,due=0)
    assert crm.agenda(user,at=t+timedelta(days=1),bucket='due')['total']==1
    assert crm.agenda(user,at=t+timedelta(days=3),bucket='overdue')['total']==1
    finish=models.FollowupChange(action='complete',result='已确定技术负责人',followed_at=t+timedelta(days=2),
        next_plan='微信联系',next_method='wechat',next_due_at=t+timedelta(days=5))
    operation=key()
    done=crm.change_followup(user,operation,moved['id'],moved['revision'],finish)
    fresh=reopen()
    assert fresh.operation(user,operation)['result']==done
    assert fresh.change_followup(user,operation,moved['id'],moved['revision'],finish)==done
    assert done['value']['result']=='已确定技术负责人'
    assert fresh.stats(user,'CN')['customers']==1
    assert fresh.get_customer(user,cid)['value']['demands'][1]==created['value']['demands'][1]
    pending=fresh.agenda(user,at=t+timedelta(days=3))
    assert pending['total']==1 and pending['counts']['due']==0
    nxt=pending['items'][0]
    assert nxt['value']['method']=='wechat' and nxt['value']['site_id']==site
    assert fresh.agenda(user,site_id=created['value']['sites'][1]['id'])['total']==0
    assert fresh.agenda(sg)['total']==fresh.agenda(sales)['total']==0
    assert fresh.followups(user,country_code='CN',customer_id=cid)['total']==4
    with pytest.raises(ValueError,match='terminal|revision_conflict'):
        fresh.change_followup(user,key(),done['id'],done['revision'],finish)
    fresh.change_followup(user,key(),nxt['id'],nxt['revision'],models.FollowupChange(action='cancel',result='计划取消'))
    assert reopen().agenda(user,at=t+timedelta(days=6))['total']==0
    assert reopen().followups(user,country_code='CN',customer_id=cid)['total']==5


def test_reminders_across_pages_and_regions(env):
    crm,user,sales,reader,sg,reopen=env
    row=crm.write_customer(user,key(),CustomerWrite(name='Synthetic CN',country_code='CN',owner_id=user.employee_id))
    old=crm.write_customer(user,key(),CustomerWrite(name='Synthetic SG',country_code='SG',owner_id=user.employee_id))
    t=datetime(2030,5,8,5,tzinfo=timezone.utc)
    for i in range(104):
        crm.write_followup(user,key(),FollowupWrite(customer_id=row['id'],content=f'call {i}',
            due_at=t+timedelta(days=3,minutes=i)))
    crm.write_followup(user,key(),FollowupWrite(customer_id=old['id'],content='SG',due_at=t-timedelta(days=2)))
    crm.write_followup(user,key(),FollowupWrite(customer_id=row['id'],content='late',due_at=t-timedelta(minutes=10)))
    fresh=reopen()
    late=fresh.agenda(user,at=t,bucket='overdue',country_code='CN')
    assert late['total']==1 and late['items'][0]['value']['content']=='late'
    assert fresh.agenda(reader,at=t)['total']==105
    assert fresh.agenda(sg,at=t)['total']==1
    assert fresh.agenda(sales,at=t)['total']==0
    page1=fresh.agenda(user,at=t,limit=100)
    page2=fresh.agenda(user,at=t,limit=100,offset=page1['next_offset'])
    assert page1['counts']==page2['counts']==dict(pending=106,today=1,upcoming=104,overdue=2,due=2)
    assert len({r['id'] for r in page1['items']+page2['items']})==106
    assert fresh.followups(user,country_code='CN',customer_id=row['id'],offset=100)['total']==105


def test_expired_projection_keeps_independent_facts_not_identity_conflicts(env):
    crm,user,*_=env
    lead=key()
    projection=dict(eligible=True,country_code='CN',enterprise_id=key(),
        prefills={'name':'Limited source','address':'Restricted address','registration_id':'sensitive'})
    crm.lead_projection=lambda *args,**kw:projection
    link=crm.link(user,key(),LeadLinkWrite(lead_id=lead,confirmed=True,reason='fixture only'))
    cid=link['value']['customer_id']
    before=crm.get_customer(user,cid)
    dto=dossier(user).model_copy(update=projection['prefills'])
    crm.write_customer(user,key(),dto,cid,before['revision'])
    projection.update(eligible=False,blocked_reason='source_not_available',prefills={})
    safe=crm.get_customer(user,cid)
    assert safe['value']['source_status']=='restricted' and 'Restricted address' not in str(safe)
    assert safe['value']['sites'][0]['name']=='甲厂'
    update=CustomerWrite.model_validate({k:v for k,v in safe['value'].items() if k in CustomerWrite.model_fields})
    receipt=crm.write_customer(user,key(),update.model_copy(update={'notes':'direct conversation'}),cid,safe['revision'])
    assert 'sensitive' not in str(receipt) and 'Restricted address' not in str(receipt)
    with pytest.raises(ValueError,match='source_fields_denied'):
        crm.write_customer(user,key(),update.model_copy(update={'name':'copy'}),cid,receipt['revision'])
    plan=crm.write_followup(user,key(),FollowupWrite(customer_id=cid,site_id=update.sites[0].id,
        method='visit',content='Independent visit',due_at=datetime.now(timezone.utc)))
    assert crm.agenda(user)['total']==1
    projection.update(blocked_reason='identity_conflict')
    with pytest.raises(ValueError,match='source_ineligible|identity_conflict'):
        crm.write_followup(user,key(),FollowupWrite(customer_id=cid,content='blocked',due_at=datetime.now(timezone.utc)))
    with pytest.raises(ValueError,match='source_ineligible|identity_conflict'):
        crm.change_followup(user,key(),plan['id'],plan['revision'],models.FollowupChange(action='complete',result='blocked'))
    assert crm.agenda(user)['total']==1
    assert 'Limited source' not in str(crm.agenda(user))


def test_each_collection_market_accepts_independent_customer_when_permitted(env):
    crm,user,*_=env
    user.countries.extend(['MY','VN'])  # this temporary fixture's employee shares the same scope list
    for cc in ('CN','MY','VN','SG'):
        row=crm.write_customer(user,key(),CustomerWrite(name='Isolated company',owner_id=user.employee_id,
            country_code=cc,registration_id='Fixture',independent_basis='Direct meeting'))
        assert crm.customers(user,country_code=cc)['items'][0]['id']==row['id']
        assert crm.stats(user,cc)['customers']==1
    assert crm.agenda(user)['total']==0


def test_rollback_when_successor_cannot_be_saved_and_original_key_retries(env):
    import sqlite3
    crm,user,*_,reopen=env
    saved=crm.write_customer(user,key(),dossier(user))
    t=datetime.now(timezone.utc)
    plan=crm.write_followup(user,key(),FollowupWrite(customer_id=saved['id'],content='Meet',due_at=t,
        method='visit',site_id=saved['value']['sites'][0]['id']))
    op=key()
    change=models.FollowupChange(action='complete',result='done',next_plan='next',next_due_at=t+timedelta(days=3))
    with crm.repository.connect(True) as db:
        db.execute("""CREATE TRIGGER reject_successor BEFORE INSERT ON crm_objects
                      WHEN json_extract(NEW.value,'$.origin_id') IS NOT NULL
                      BEGIN SELECT RAISE(ABORT,'fixture'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        crm.change_followup(user,op,plan['id'],plan['revision'],change)
    after=reopen()
    assert after.operation(user,op) is None
    assert after.agenda(user,bucket='history')['total']==1
    assert after.agenda(user)['items'][0]['id']==plan['id']
    with after.repository.connect(True) as db:
        db.execute('DROP TRIGGER reject_successor')
    result=after.change_followup(user,op,plan['id'],plan['revision'],change)
    assert after.change_followup(user,op,plan['id'],plan['revision'],change)==result
    assert after.agenda(user)['total']==1
    assert after.agenda(user,bucket='history')['total']==3
    with pytest.raises(ValueError,match='idempotency_conflict'):
        after.change_followup(user,op,plan['id'],plan['revision'],models.FollowupChange(action='cancel'))


def test_activity_integrity_rejects_deleted_site_and_bad_dates(env):
    crm,user,*_=env
    dto=dossier(user)
    saved=crm.write_customer(user,key(),dto)
    t=datetime.now(timezone.utc)
    visit=FollowupWrite(customer_id=saved['id'],site_id=dto.sites[0].id,content='Appointment',due_at=t)
    with pytest.raises(ValueError,match='reminder_after_due'):
        crm.write_followup(user,key(),visit.model_copy(update={'remind_at':t+timedelta(hours=1)}))
    plan=crm.write_followup(user,key(),visit)
    for change in (models.FollowupChange(action='reschedule'),models.FollowupChange(action='complete'),
                   models.FollowupChange(action='complete',result='done',next_due_at=t)):
        with pytest.raises(ValueError):
            crm.change_followup(user,key(),plan['id'],plan['revision'],change)
    with pytest.raises(ValueError,match='site_has_history'):
        crm.write_customer(user,key(),dto.model_copy(update={'sites':[],'contacts':[],'demands':[]}),saved['id'],saved['revision'])
    assert crm.agenda(user)['total']==1


def test_active_link_blocks_identity_replacement_and_explicit_same_name_works(env):
    crm,user,*_=env
    entity=key()
    crm.lead_projection=lambda *a,**kw:dict(eligible=True,country_code='CN',enterprise_id=entity,
                                            prefills={'name':'Original','registration_id':'MAIN'})
    original=CustomerWrite(name='Original',registration_id='MAIN',country_code='CN',owner_id=user.employee_id,
                           independent_basis='Direct')
    row=crm.write_customer(user,key(),original)
    crm.link(user,key(),LeadLinkWrite(lead_id=key(),customer_id=row['id'],confirmed=True,reason='fixture'))
    with pytest.raises(ValueError,match='identity_conflict'):
        crm.write_customer(user,key(),original.model_copy(update={'registration_id':'DIFFERENT'}),row['id'],row['revision'])
    other=original.model_copy(update={'registration_id':'','different_entity_confirmed':True})
    assert crm.write_customer(user,key(),other)['id']!=row['id']
    with pytest.raises(ValueError,match='duplicate_customer'):
        crm.write_customer(user,key(),original.model_copy(update={'different_entity_confirmed':True}))


def test_expired_independent_followup_notes_and_latest_scope(env):
    crm,user,*_=env
    projection=dict(eligible=True,country_code='CN',enterprise_id=key(),prefills={'name':'Original'})
    crm.lead_projection=lambda *a,**kw:projection
    link=crm.link(user,key(),LeadLinkWrite(lead_id=key(),confirmed=True,reason='fixture'))
    cid=link['value']['customer_id']
    original=crm.get_customer(user,cid)
    dto=dossier(user).model_copy(update={'name':'Original'})
    prior=crm.write_customer(user,key(),dto,cid,original['revision'])
    assert prior['value']['registration_id']=='Fixture-01' and 'registration_id' not in prior['value']['provenance']['source_fields']
    projection.update(eligible=False,blocked_reason='crm_destination_rights_required',prefills={})
    t=datetime.now(timezone.utc)
    for method in ('wechat','phone','email','meeting'):
        note=crm.write_followup(user,key(),FollowupWrite(customer_id=cid,site_id=dto.sites[1].id,content='Meeting',
            due_at=t,followed_at=t,result='Agreed',status='completed',method=method))
        assert note['value']['result']=='Agreed'
    assert crm.agenda(user,bucket='history')['total']==4
    assert crm.agenda(user)['total']==0
    assert 'Original' not in str(crm.agenda(user,bucket='history'))
    assert crm.get_customer(user,cid)['revision']==prior['revision']
    assert crm.get_customer(user,cid)['value']['registration_id']=='Fixture-01'
