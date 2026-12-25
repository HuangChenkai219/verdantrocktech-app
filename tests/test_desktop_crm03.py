"""Four-market contracts. Every repository and decision here belongs to a test fixture."""
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from types import SimpleNamespace
import pytest
from verdantrock_crm.models import CustomerWrite, LeadLinkPreview, LeadLinkWrite, UnlinkWrite
from verdantrock_crm.repository import CrmRepository
from verdantrock_crm.service import CrmService


def uid():
    return str(uuid4())


@pytest.fixture
def env(tmp_path):
    repo=CrmRepository.create(tmp_path/'crm.sqlite3',isolated_root=tmp_path)
    actor=SimpleNamespace(employee_id=uid(),role='admin',countries=['CN','SG','MY','VN'],shared_countries=['SG'])
    sources={}
    def add(cc='CN',number='REG-1',name='Synthetic concrete'):
        key=('' if cc=='SG' else cc.lower()+':')+uid()
        fields=dict(name=name,industry='Concrete')
        if number:fields['registration_id']=number
        sources[key]=dict(country_code=cc,enterprise_id=key,eligible=True,prefills=fields,
            directory_visible=True,provenance=dict(review='fixture',source='fixture'),reference_only=True)
        return key
    service=CrmService(repo,employee_directory=lambda a:[dict(id=a.employee_id,role=a.role,enabled=True,countries=a.countries)],
        lead_projection=lambda k,*a,**kw:sources[k],require_basis=True)
    return service,actor,add,sources


def preview(s,u,k):
    return s.preview_link(u,LeadLinkPreview(lead_id=k))


def link(s,u,k,**kw):
    review=preview(s,u,k)
    return LeadLinkWrite(lead_id=k,reason='持续跟进',confirmed=True,preview_revision=review['preview_revision'],**kw)


@pytest.mark.parametrize('cc',['CN','MY','VN','SG'])
def test_four_markets_reference_only(env,cc):
    s,u,add,sources=env
    k=add(cc)
    body=link(s,u,k,supplement={'address':'Independent factory','independent_basis':'Visit'})
    op=uid()
    receipt=s.link(u,op,body)
    assert receipt==s.link(u,op,body)==s.operation(u,op)['result']
    cid=receipt['value']['customer_id']
    assert s.active_links(u)['items']=={k:cid}
    assert preview(s,u,k)['current_link']['id']==receipt['id']
    assert s.get_customer(u,cid)['value']['name']=='Synthetic concrete'
    assert s.links(u,customer_id=cid)['items'][0]['value']['directory_visible']
    assert b'Synthetic concrete' not in s.repository.path.read_bytes()
    sources[k].update(eligible=False,blocked_reason='source_not_available')
    masked=s.get_customer(u,cid)['value']
    assert masked['address']=='Independent factory' and masked['source_status']=='restricted'
    assert 'Synthetic' not in str(masked) and masked['independent_writable']
    assert not preview(s,u,k)['eligible']
    assert not s.links(u,customer_id=cid)['items'][0]['value']['current_eligible']
    sources[k].update(eligible=True,blocked_reason=None)
    s.unlink(u,uid(),receipt['id'],receipt['revision'],UnlinkWrite(reason='review'))
    assert s.active_links(u)['items']=={}
    assert preview(s,u,k)['duplicate_candidates']['reliable_identifier'][0]['id']==cid
    s.link(u,uid(),link(s,u,k,customer_id=cid))
    assert s.links(u,lead_id=k)['total']==2 and s.stats(u,cc)['customers']==1


def test_stale_and_forbidden(env):
    s,u,add,sources=env
    k=add()
    stale=link(s,u,k)
    sources[k]['prefills']['address']='changed'
    with pytest.raises(ValueError,match='revision_conflict'):s.link(u,uid(),stale)
    with pytest.raises(ValueError,match='source_fields_denied'):
        s.link(u,uid(),link(s,u,k,supplement={'address':'copy','independent_basis':'manual'}))
    sources[k].update(eligible=False,blocked_reason='crm_destination_rights_required')
    assert preview(s,u,k)['permitted_prefills']=={}
    with pytest.raises(ValueError,match='source_ineligible'):s.link(u,uid(),stale)
    assert not s.active_links(u)['items']
    u.countries=['SG']
    with pytest.raises(ValueError,match='scope_forbidden'):preview(s,u,k)


def test_trusted_matching_concurrency(env):
    s,u,add,sources=env
    k=add()
    other=s.write_customer(u,uid(),CustomerWrite(country_code='CN',name='Synthetic concrete',owner_id=u.employee_id,
        registration_id='REG-2',independent_basis='visit'))
    customer=s.write_customer(u,uid(),CustomerWrite(country_code='CN',name='Plant',owner_id=u.employee_id,
        registration_id='REG-1',independent_basis='visit',sites=[dict(id=uid(),name='A'),dict(id=uid(),name='B')]))
    assert len(preview(s,u,k)['duplicate_candidates']['reliable_identifier'])==1
    with pytest.raises(ValueError,match='identity_conflict'):s.link(u,uid(),link(s,u,k,customer_id=other['id']))
    body=link(s,u,k,customer_id=customer['id'])
    def submit(_):
        try:return s.link(u,uid(),body)['value']['customer_id']
        except ValueError as err:return str(err)
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(submit,range(2)))==sorted([customer['id'],'lead_already_linked'])
    assert s.stats(u,'CN')['customers']==2 and len(s.get_customer(u,customer['id'])['value']['sites'])==2
    k2=add(number=None)
    with pytest.raises(ValueError,match='identity_conflict'):s.link(u,uid(),link(s,u,k2,customer_id=other['id']))
    with pytest.raises(ValueError,match='same_name_review'):s.link(u,uid(),link(s,u,k2))


def test_regional_contract():
    for invalid in ['sg:'+uid(),'CN:'+uid(),'vn:'+uid()+'?x','cn:fake','my:'+uid()+'/x']:
        with pytest.raises(ValueError):LeadLinkPreview(lead_id=invalid)
    assert LeadLinkPreview(lead_id='my:'+uid())


def test_regional_evidence_gate(monkeypatch):
    import sys
    from pathlib import Path
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
    import dev_crm_transfer as port
    k=uid()
    row=dict(country_code='CN',enterprise_id=k,source='https://fixture.invalid/1',name='Fixture',
             company_type='Concrete',address='Fixture road',address_type='Plant',phone='123',uscc='CONFIDENTIAL')
    actor=SimpleNamespace(countries=['CN'],role='admin',employee_id='owner')
    listing=lambda cc,only_ids:{cc:[row] if only_ids=={k} else []}
    key='cn:'+k
    grant={}
    def read(**options):
        return port.project(key,actor,listing,lambda *_:grant,**options)
    assert not read()['eligible']
    row.update(field_sources={'uscc':'https://registration.invalid/legal','phone':'https://hidden.invalid/tel'})
    grant.update(fields=['name','industry'],revision='rev',evidence=port.evidence(key,row))
    assert read()['prefills']==dict(name='Fixture',industry='Concrete')
    assert 'CONFIDENTIAL' not in str(read())
    grant['fields'].append('registration_id')
    assert 'registration_id' not in read()['prefills']
    row['uscc']='91445300MA0000000F'
    grant['evidence']=port.evidence(key,row)
    assert read()['field_basis']['registration_id']=='registration.invalid'
    assert 'hidden.invalid' not in str(read())
    assert 'phone' not in read()['field_basis']
    with pytest.raises(ValueError,match='source_fields_denied'):
        port.check_independent(key,listing,{'address':' Fixture road '})
    with pytest.raises(ValueError,match='source_fields_denied'):
        port.check_independent(key,listing,{'notes':'Copied: 91445300MA0000000F'})
    port.check_independent(key,listing,{'address':'Other verified plant'})
    assert not read(purpose='export')['eligible']
    row['source']='https://fixture.invalid/2'
    assert not read()['eligible']
    actor.countries=['SG']
    with pytest.raises(ValueError,match='scope_forbidden'):read()


def test_independent_edit_and_expiry_receipt(env):
    s,u,add,sources=env
    key=add()
    body=link(s,u,key,supplement={'independent_basis':'Visit','notes':'first visit'})
    row=s.link(u,uid(),body)
    cid=row['value']['customer_id']
    customer=s.get_customer(u,cid)
    data=customer['value']
    update=CustomerWrite(**{k:v for k,v in data.items() if k in CustomerWrite.model_fields})
    update.notes='independent follow-up note'
    update.address='Independent verified address'
    op=uid()
    edited=s.write_customer(u,op,update,cid,customer['revision'])
    assert edited['value']['name']=='Synthetic concrete'
    assert b'Synthetic concrete' not in s.repository.path.read_bytes()
    sources[key].update(eligible=False,blocked_reason='source_not_available')
    value=s.operation(u,op)['result']['value']
    assert value['notes']==update.notes and value['source_status']=='restricted'
    assert not s.customers(u,country_code='CN',text='Synthetic concrete')['items']
    assert s.customers(u,country_code='CN',text='Independent verified address')['total']==1
    assert s.active_links(u)['items'][key]==cid


def test_reject_mismatched_market_and_forged_pointer(env):
    s,u,add,sources=env
    k=add('VN')
    sources[k]['enterprise_id']='cn:'+k[3:]
    with pytest.raises(ValueError,match='identity_conflict'):preview(s,u,k)
    sources[k].update(enterprise_id=k,country_code='MY')
    with pytest.raises(ValueError,match='identity_conflict'):preview(s,u,k)
    assert not s.active_links(u)['items']


def test_reissued_name_based_directory_key_is_not_a_trusted_match(env):
    s,u,add,sources=env
    k=add('MY',number=None)
    sources[k]['provenance']['admission']='first'
    result=s.link(u,uid(),link(s,u,k))
    cid=result['value']['customer_id']
    s.unlink(u,uid(),result['id'],result['revision'],UnlinkWrite(reason='review'))
    sources[k]['provenance']['admission']='different evidence'
    assert not preview(s,u,k)['duplicate_candidates']['reliable_identifier']
    assert s.get_customer(u,cid)['value']['source_status']=='restricted'
    with pytest.raises(ValueError,match='identity_conflict|source_fields_denied'):
        s.link(u,uid(),link(s,u,k,customer_id=cid))
