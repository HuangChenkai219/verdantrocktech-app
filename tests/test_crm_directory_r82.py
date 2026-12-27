"""Only synthetic customers, staff and permissions."""
from types import SimpleNamespace
from uuid import uuid4, UUID

import pytest

from verdantrock_crm.models import CustomerWrite
from verdantrock_crm.repository import CrmRepository
from verdantrock_crm.service import CrmService


def test_customer_all_is_one_authorized_page_not_a_write_country(tmp_path):
    owner=str(uuid4())
    who=SimpleNamespace(employee_id=owner,role='admin',countries=['CN','SG','MY','VN'])
    repo=CrmRepository.create(tmp_path/'test.sqlite3',isolated_root=tmp_path)
    people=[dict(id=owner,enabled=True,role='admin',countries=who.countries)]
    service=CrmService(repo,employee_directory=lambda actor:people)
    for i,cc in enumerate(['CN','MY','SG','VN','CN','SG']):
        service.write_customer(who,str(uuid4()),CustomerWrite(name=f'Fixture {i}',country_code=cc,
            owner_id=owner,industry='mix' if i%2==0 else 'pipe'))
    who.countries=['SG','CN']
    first=service.customers(who,country_code='ALL',limit=2)
    after=service.customers(who,country_code='ALL',limit=2,offset=first['next_offset'])
    assert first['total']==after['total']==4 and after['next_offset'] is None
    both=first['items']+after['items']
    assert len({r['id'] for r in both})==4
    assert [r['value']['country_code'] for r in both]==['CN','SG','CN','SG']
    assert set(first['industries'])=={'mix','pipe'}
    assert service.customers(who,country_code='ALL',text='fixture',industry='mix',owner_id=owner)['total']==3
    assert service.customers(who,country_code='SG')['total']==2
    with pytest.raises(ValueError):service.customers(who,country_code='MY')
    with pytest.raises(ValueError):service.followups(who,country_code='ALL')
    with pytest.raises(ValueError):CustomerWrite(name='Fixture',country_code='ALL',owner_id=owner)
    who.role='sales'
    who.employee_id=str(uuid4())
    assert service.customers(who,country_code='ALL')['total']==0
    who.countries=[]
    with pytest.raises(ValueError):service.customers(who,country_code='ALL')


def test_responsible_directory_does_not_create_logins_and_reuses_owner(tmp_path):
    import sys
    from pathlib import Path
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
    import dev_crm_assignees as roster
    who=SimpleNamespace(employee_id=str(uuid4()),role='admin',countries=['CN','MY'])
    owner=dict(id=who.employee_id,value=dict(subject='test',enabled=True,role='admin',display_name='legacy',countries=who.countries))
    assert roster.directory(tmp_path,owner)==[owner]
    names=['测试甲','测试乙','测试丙']
    roster.initialize(tmp_path,owner,names)
    people=roster.directory(tmp_path,owner)
    assert len(people)==3 and people[0]['id']==who.employee_id
    assert owner['value']['display_name']=='legacy'
    assert all(r['value']['role']=='assignee' for r in people[1:])
    assert len({UUID(p['id']) for p in people})==3
    assert roster.directory(tmp_path,owner)==people
    with pytest.raises(FileExistsError):roster.initialize(tmp_path,owner,names)
    repo=CrmRepository.create(tmp_path/'customers.sqlite3',isolated_root=tmp_path)
    crm=CrmService(repo,employee_directory=lambda actor:roster.directory(tmp_path,owner))
    assert [v['display_name'] for v in crm.employees(who)['items']]==names
    body=CustomerWrite(name='Fixture',country_code='MY',owner_id=people[2]['id'])
    row=crm.write_customer(who,str(uuid4()),body)
    assert crm.customers(who,country_code='ALL',owner_id=people[2]['id'])['total']==1
    crm.write_customer(who,str(uuid4()),body.model_copy(update={'owner_id':UUID(people[1]['id'])}),row['id'],row['revision'])
    assert crm.get_customer(who,row['id'])['value']['owner_id']==people[1]['id']
    assert crm.customers(who,country_code='ALL',owner_id=people[2]['id'])['total']==0
    with pytest.raises(ValueError):crm._owner(who,people[1]['id'],'SG')
    with pytest.raises(ValueError):crm._owner(who,str(uuid4()),'CN')
    with pytest.raises(ValueError):crm.employees(SimpleNamespace(role='assignee',countries=['CN']))
    assert roster.directory(tmp_path,{**owner,'id':str(uuid4())})[0]['value']['display_name']=='legacy'
