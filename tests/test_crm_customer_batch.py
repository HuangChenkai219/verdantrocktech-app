"""Reversible customer batches. Uses isolated synthetic CRM records only."""
from datetime import datetime,timezone,timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest

from verdantrock_crm.models import CustomerWrite,FollowupWrite
from verdantrock_crm.repository import CrmRepository
from verdantrock_crm.service import CrmService


@pytest.fixture
def batch_env(tmp_path):
    who=SimpleNamespace(employee_id=str(uuid4()),role='admin',countries=['SG','CN'])
    other=str(uuid4())
    employee=lambda uid:dict(id=uid,value=dict(enabled=True,countries=['CN','SG'],role='admin' if uid==who.employee_id else 'assignee'))
    repo=CrmRepository.create(tmp_path/'batch.sqlite3',isolated_root=tmp_path)
    crm=CrmService(repo,employee_directory=lambda _:[employee(who.employee_id),employee(other)])
    customers=[crm.write_customer(who,str(uuid4()),CustomerWrite(name='Sample '+cc,owner_id=who.employee_id,country_code=cc)) for cc in ['SG','CN']]
    return crm,who,other,customers


def request(rows,action='recycle',**kw):
    from verdantrock_crm.models import CustomerBatch
    return CustomerBatch(action=action,confirmed=True,items=[dict(id=r['id'],revision=r['revision']) for r in rows],**kw)


def test_soft_delete_hides_records_and_preserves_relationships_and_history(batch_env):
    crm,who,other,rows=batch_env
    cid=rows[0]['id']
    t=datetime.now(timezone.utc)
    crm.write_followup(who,str(uuid4()),FollowupWrite(customer_id=cid,content='Fixture',status='planned',followed_at=t,due_at=t+timedelta(hours=1),method='phone'))
    # A real active relationship with a synthetic source identity.
    lead=str(uuid4())
    with crm.repository.connect(True) as db:
        link=crm._new('lead_link',dict(country_code='SG',lead_id=lead,customer_id=cid,owner_id=who.employee_id,active=True))
        crm._save(db,who,link,'lead_link.create')
        db.execute('INSERT INTO crm_active_links VALUES(?,?,?)',(lead,link['id'],cid))
    assert crm.active_links(who)['items']=={lead:cid}
    key=str(uuid4())
    result=crm.customer_batch(who,key,request(rows))
    assert result['value']['count']==2 and result['kind']=='customer_batch'
    assert crm.operation(who,key)['result']==result
    assert crm.customer_batch(who,key,request(rows))==result
    with pytest.raises(ValueError,match='idempotency_conflict'):crm.customer_batch(who,key,request(rows[:1]))
    assert crm.active_links(who)['items']=={}
    assert crm.active_lead_customer(who,lead) is None
    assert crm.customers(who,country_code='ALL')['total']==0
    assert crm.followups(who,country_code='SG')['total']==0
    assert crm.agenda(who)['total']==0
    assert crm.stats(who,'SG')['customers']==0
    with pytest.raises(ValueError,match='not_found'):crm.get_customer(who,cid)
    trash=crm.recycle_bin(who,country_code='ALL')
    assert trash['total']==2 and all(row['value']['recycled_at'] for row in trash['items'])
    assert crm.recycle_bin(who,country_code='CN')['total']==1
    crm.customer_batch(who,str(uuid4()),request(trash['items'],'restore'))
    assert crm.active_links(who)['items']=={lead:cid}
    assert crm.followups(who,country_code='SG')['items'][0]['value']['content']=='Fixture'
    assert crm.agenda(who)['total']==1
    assert crm.recycle_bin(who,country_code='ALL')['total']==0
    assert {r['action'] for r in crm.history(who,cid)['items']} >= {'customer.recycle','customer.restore'}


def test_batch_is_versioned_scoped_and_atomic(batch_env):
    crm,who,other,rows=batch_env
    with pytest.raises(ValueError,match='revision_conflict'):
        crm.customer_batch(who,str(uuid4()),request([rows[0],dict(rows[1],revision=str(uuid4()))]))
    with pytest.raises(ValueError,match='scope_forbidden'):
        crm.customer_batch(SimpleNamespace(**vars(who)|dict(countries=['SG'])),str(uuid4()),request(rows))
    for role in ['sales','readonly']:
        denied=SimpleNamespace(**vars(who)|dict(role=role))
        with pytest.raises(ValueError):crm.customer_batch(denied,str(uuid4()),request(rows))
        with pytest.raises(ValueError):crm.recycle_bin(denied,country_code='ALL')
    with pytest.raises(ValueError):crm.customer_batch(who,str(uuid4()),request(rows,'assign',owner_id=str(uuid4())))
    with pytest.raises(ValueError):crm.customer_batch(who,str(uuid4()),request([rows[0],rows[0]]))
    assert crm.customers(who,country_code='ALL')['total']==2
    crm.customer_batch(who,str(uuid4()),request(rows,'assign',owner_id=other))
    assert all(row['value']['owner_id']==other for row in crm.customers(who,country_code='ALL')['items'])
    with pytest.raises(ValueError):crm.customer_batch(who,str(uuid4()),request(rows,'restore'))
    with pytest.raises(ValueError):request([])
    with pytest.raises(ValueError):request(rows*51)
