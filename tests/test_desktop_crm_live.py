"""Native Owner approval may add independent CRM records only. No live database is used."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from test_owner_dev_bootstrap import workspace, dev_owner, _bound_review_registry
import d4_workspaces as ws
from dev_safe_start import create_safe_api
from verdantrock_crm.repository import CrmRepository
from verdantrock_leads.worker.service import WorkerService


@pytest.fixture
def local(workspace,monkeypatch):
    directory,db,employees,_=workspace
    owner=dev_owner(monkeypatch)(directory)
    config=ws.read_json(directory/'desktop-connection.json')
    config.update(owner.session(config))
    ws.atomic_json(directory/'desktop-connection.json',config)
    worker=WorkerService.create(directory/'worker.sqlite3')
    CrmRepository.create(directory/'crm.sqlite3',isolated_root=directory)
    for f in ('leads.sqlite3','osm_leads.sqlite3'):
        (directory/f).touch()
    registry=_bound_review_registry(directory,db,worker.authority_id)
    def host():
        return create_safe_api(directory,config,candidate_stores={'rights_registry':registry},operational=True)
    return owner,config,worker,host,employees['admin']


def test_native_decision_scopes_only_crm_and_survives_reopen(local,monkeypatch):
    import dev_crm_access as scope
    owner,config,worker,host,employee=local
    headers={'Authorization':'Bearer '+config['token']}
    calls=[]
    def confirm(directory,connection,prompt,*,title):
        assert directory==owner.directory and connection==config
        calls.append(title)
        return owner,owner.require_existing(config),worker
    monkeypatch.setattr(scope,'review',confirm)
    with TestClient(host()) as client:
        def read(path):
            response=client.get('/v1/'+path,headers=headers)
            assert response.status_code==200
            return response.json()['data']
        assert read('session')['countries']==read('crm/schema')['countries']==['SG']
        assert scope.decide()=='approved'
        assert scope.decide()=='already_active'
        assert len(calls)==1
        assert read('session')['countries']==['SG']==read('me')['value']['countries']
        assert read('session')['crm_countries']==scope.MARKETS==read('crm/schema')['countries']
        assert read('crm/employees')['items'][0]['countries']==scope.MARKETS
        for cc in scope.MARKETS:
            body=dict(name='Synthetic '+cc,country_code=cc,owner_id=employee,independent_basis='Independent fixture')
            response=client.post('/v1/crm/customers',headers=headers|{'Idempotency-Key':str(uuid4())},json=body)
            assert response.status_code==201
            cid=response.json()['data']['id']
            site=str(uuid4())
            body.update(sites=[dict(id=site,name='Fixture site')],
                        contacts=[dict(name='Fixture contact',site_id=site,role='技术负责人',phone='示例电话')],
                        demands=[dict(site_id=site,product='超级粉煤灰')])
            updated=client.put('/v1/crm/customers/'+cid,json=body,headers=headers|{
                'Idempotency-Key':str(uuid4()),'If-Match':response.headers['ETag']})
            assert updated.status_code==200
            value=read('crm/customers/'+cid)['value']
            assert value['sites'][0]['id']==value['contacts'][0]['site_id']==value['demands'][0]['site_id']==site
            now=datetime.now(timezone.utc)
            visit=dict(customer_id=cid,site_id=site,method='visit',content='Synthetic visit',
                       due_at=(now+timedelta(hours=2)).isoformat(),remind_at=(now-timedelta(minutes=1)).isoformat())
            plan=client.post('/v1/crm/followups',json=visit,headers=headers|{'Idempotency-Key':str(uuid4())})
            assert plan.status_code==201
            assert read('crm/agenda?bucket=due&country_code='+cc)['total']==1
            change=dict(action='reschedule',due_at=(now+timedelta(days=2)).isoformat(),
                        remind_at=(now+timedelta(days=1)).isoformat(),content='Synthetic change')
            moved=client.post('/v1/crm/followups/'+plan.json()['data']['id']+'/change',json=change,
                              headers=headers|{'Idempotency-Key':str(uuid4()),'If-Match':plan.headers['ETag']})
            assert moved.status_code==201
            assert read('crm/agenda?bucket=due&country_code='+cc)['total']==0
            assert read('crm/stats?country_code='+cc)['customers']==1
        for endpoint in ('experience/summary','crm/opportunities','crm/exports'):
            assert client.get('/v1/'+endpoint+'?country_code=CN',headers=headers).status_code==403
        assert client.get('/v1/crm/customers?country_code=US',headers=headers).status_code==403
        assert client.get('/v1/crm/schema').status_code==401
        assert client.post('/v1/crm/exports',headers=headers,json={}).status_code==403
        assert client.post('/v1/crm/opportunities',headers=headers,json={}).status_code==403
    with TestClient(host()) as client:
        assert read('crm/schema')['countries']==scope.MARKETS
        assert read('crm/customers?country_code=CN')['total']==1
        assert read('crm/agenda?bucket=pending')['total']==4
        assert scope.decide(revoke=True)=='revoked'
        assert read('crm/schema')['countries']==['SG']
        assert read('crm/agenda?bucket=pending')['total']==1
        assert client.get('/v1/crm/customers?country_code=CN',headers=headers).status_code==403
        assert read('crm/customers?country_code=SG')['total']==1
    assert owner.require_existing(config)['value']['countries']==['SG']


def test_no_decision_on_cancel_and_invalid_receipt_is_not_accepted(local,monkeypatch):
    import dev_crm_access as scope
    from verdantrock_leads.worker.contracts import WorkerError
    owner,config,worker,_,_=local
    def reject(*a,**kw):
        raise WorkerError('authorization_missing')
    monkeypatch.setattr(scope,'review',reject)
    with pytest.raises(WorkerError):
        scope.decide()
    current=owner.require_existing(config)
    assert scope.countries(owner,current)==['SG']
    monkeypatch.setattr(scope,'review',lambda *a,**kw:(owner,current,worker))
    assert scope.decide()=='approved'
    with owner.service.connect(True) as db:
        db.execute("DELETE FROM audit WHERE action=?",(scope.ACTION,))
    assert scope.countries(owner,current)==['SG']
