from datetime import datetime, timedelta, timezone
import sqlite3
import sys
from pathlib import Path
from uuid import uuid4

import pytest

from test_sg_bca_bulk import page, row
from test_formal_leads import workflow
from verdantrock_leads.lead_collection import sg_bca_scale as target
from verdantrock_leads.lead_collection import sg_bca_leads as leads
from verdantrock_leads.worker import sg_bca_leads as flow
from verdantrock_leads.worker.contracts import WorkerError
from verdantrock_leads.worker.runtime import Worker
from verdantrock_leads.worker.service import WorkerService

NOW = datetime(2026,12,13,tzinfo=timezone.utc)


def test_scale_plan_is_closed_and_validates_every_record():
    plan = target.plan('SY01B:100:100')
    assert plan['parameters']['filters']=='{"workhead":"SY01B"}'
    assert plan['parameters']['offset']==100 and plan['parameters']['limit']==100
    rows = [row(workhead='SY01B',uen_no=f'2030{i:05d}A') for i in range(100)]
    sample = target.parse(page(*rows,limit=100,offset=100,total=201), 'SY01B:100:100')
    assert len(sample.records)==100 and sample.possibly_truncated
    assert sample.records[0].workhead=='SY01B'
    for bad in ['CR08:0:100','CR10B:0:100','SY01B:101:10','SY01B:1000:1','SY01B:0:101','SY01B:00:1']:
        with pytest.raises(ValueError):
            target.plan(bad)
    with pytest.raises(ValueError):
        target.parse(page(row(workhead='CR08'),limit=100), 'SY01B:0:100')
    with pytest.raises(ValueError):
        target.parse(page(*rows,row(),limit=100), 'SY01B:0:100')


def test_quality_expiry_and_multi_head_dedup():
    def item(code, name, expiry='31/12/2027'):
        value=row(workhead=code, company_name=name, expiry_date=expiry)
        return target.parse(page(value,limit=100), code+':0:100').records[0]
    for code in ('CR10A','SY01B','SB(PC)'):
        r=item(code,'Test Pte Ltd')
        assert target.eligible(r,NOW.date())
        assert target.eligible(item(code,'Test','12/12/2026'),NOW.date())
        evidence=leads.admission(r,'scope',NOW,NOW+timedelta(days=30))
        assert code in evidence.qualification_fields[0].fact.value
    for name in ('Test Trading','Test Cement Engineering','Test Piling Contractor','Test Granite'):
        assert not target.eligible(item('SY01C',name),NOW.date())
    assert target.eligible(item('SY01C','Test Cement Industries'),NOW.date())
    assert target.eligible(item('SY01C','Test Spun Piles'),NOW.date())
    assert not target.eligible(item('SY01C','Test Concrete Construction'),NOW.date())


def test_budget_200_includes_unknown_and_legacy():
    db=sqlite3.connect(':memory:')
    db.execute('CREATE TABLE provider_usage(provider,operation,created_at,status)')
    for i in range(200):
        flow.check_budget(db,NOW,scale=True)
        db.execute('INSERT INTO provider_usage VALUES(?,?,?,?)',
            ('sg_bca','bca_cr10b_leads' if i<5 else 'bca_scale_page',NOW.isoformat(),'UNKNOWN'))
    with pytest.raises(WorkerError,match='request_budget'):
        flow.check_budget(db,NOW,scale=True)
    flow.check_budget(db,NOW+timedelta(days=1),scale=True)


def test_real_worker_contract_in_isolation_with_retained_pages(tmp_path):
    service=WorkerService.create(tmp_path/'worker.sqlite3')
    now=service.clock()
    binding=dict(profile='DEV_LOCAL',owner=str(uuid4()),worker=service.authority_id,storage=str(tmp_path))
    original=flow.policy(binding,uuid4(),now,now+timedelta(days=80),'parent')
    scope=flow.scale_policy(original,uuid4(),now)
    assert original['max_rows']==50 and original['product_daily_requests']==5
    assert scope['max_rows']==1000 and scope['product_daily_requests']==200
    def send(ctx, query):
        assert query['parameters']['limit']==100
        return 200,'application/json',page(row(workhead='SY01B'),limit=100,total=1)
    adapter=flow.Page(service,scope,'SY01B:0:100',fixture_transport=send)
    adapter.stage(service)
    Worker(service).run_once(execution_id=adapter.execution)
    assert service.run(adapter.execution)['status']=='completed'
    saved=flow.read_page(service,scope,'SY01B:0:100',synthetic=True)
    assert saved.records[0].workhead=='SY01B'
    assert not saved.possibly_truncated
    with pytest.raises(WorkerError):
        flow.Page(service,scope,'SY01B:100:100',fixture_transport=send).stage(service)
    with service.store.connect() as db:
        assert db.execute('SELECT operation FROM provider_usage').fetchone()[0]=='bca_scale_page'


def test_pagination_fills_remaining_allowance_without_overfetch(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/'scripts'))
    import dev_sg_bca_scale as host
    seen=[]
    def fetch(key):
        code, offset, limit = target.parts(key)
        seen.append((code, offset,limit))
        count = 13 if code=='SY01B' else limit
        return host.flow.bulk.Sample(tuple(range(count)),count==limit,'scalar')
    pages=list(host.pages(fetch))
    assert sum(len(p.records) for _,p in pages)==1000
    assert seen[1]==('CR10A',0,100) and seen[-1]==('CR10A',900,87)


def test_date_and_priority_order_is_stable_across_same_company(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/'scripts'))
    import dev_sg_bca_scale as host
    def observation(code, expiry, phone='61234567'):
        return target.parse(page(row(workhead=code,expiry_date=expiry,tel_no=phone),limit=100),
                            code+':0:100').records[0]
    rows=[observation('SY01B','01/01/2026'),observation('SY01B','01/01/2030',''),
          observation('CR10A','01/01/2029'),observation('SY01C','01/01/2029')]
    picked, references=host.choose(rows, list(range(4)), NOW.date())
    assert references==[2] and picked[0].workhead=='CR10A'


def test_more_than_one_admission_batch_resumes_original_keys(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/'scripts'))
    import dev_sg_bca_leads as host
    from types import SimpleNamespace
    items = {str(uuid4()): SimpleNamespace(source_revision=str(i)) for i in range(137)}
    approved = {key:item.source_revision for key,item in items.items()}
    completed = {}
    groups = []
    def admit(service, actor, part, chunk, expiry):
        assert part not in completed
        groups.append(set(chunk))
        if len(groups)==2:
            raise WorkerError('interrupted')
        completed[part]=dict(admitted=len(chunk),status='committed')
        return completed[part]
    monkeypatch.setattr(host,'grant_and_admit',admit)
    monkeypatch.setattr(host,'previous_batch',lambda service,actor,part:completed.get(part))
    key = str(uuid4())
    def resume(pending):
        return host.admit_chunks(lambda part:part,None,key,pending,approved,NOW)
    with pytest.raises(WorkerError,match='interrupted'):
        resume(items)
    assert len(groups[0])==100
    pending={k:items[k] for k in items.keys()-groups[0]}
    assert resume(pending)==37
    assert groups[1]==groups[2] and not groups[0]&groups[2]
    assert resume({})==0


def test_partial_pending_is_never_an_empty_approved_page(tmp_path):
    service=WorkerService.create(tmp_path/'worker.sqlite3')
    now=service.clock()
    scope=flow.scale_policy(flow.policy(dict(profile='DEV_LOCAL',owner=str(uuid4()),worker=service.authority_id,
        storage=str(tmp_path)),uuid4(),now,now+timedelta(days=89)),uuid4(),now)
    def timeout(*_):
        raise TimeoutError
    adapter=flow.Page(service,scope,'CR10A:0:100',fixture_transport=timeout)
    adapter.stage(service)
    Worker(service).run_once(execution_id=adapter.execution)
    assert service.run(adapter.execution)['status']=='needs_reconciliation'
    with pytest.raises(WorkerError,match='unsafe_resume'):
        flow.read_page(service,scope,'CR10A:0:100',synthetic=True)
    with pytest.raises(WorkerError,match='unsafe_resume'):
        adapter.stage(service)


def test_actual_formal_service_chunks_and_summary_over_100(workflow,monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    import dev_sg_bca_leads as host
    actor, _, clock, _, service, *_ = workflow
    expires = clock[0]+timedelta(days=1)
    profiles = {}
    for n in range(101):
        payload = page(row(workhead='SY01B',uen_no=f'2030{n:05d}B',company_name=f'Fixture {n}'),limit=100)
        record = target.parse(payload, 'SY01B:0:100').records[0]
        item = leads.admission(record,'synthetic',clock[0],expires).model_copy(update={'synthetic':True})
        profiles[item.enterprise_id]=item
    service.require_complete_profile = True
    service.source = profiles.get
    def bind(chunk):
        service.admission_cohort = lambda:chunk
        return service
    approved = {k:v.source_revision for k,v in profiles.items()}
    operation = str(uuid4())
    assert host.admit_chunks(bind,actor,operation,profiles,approved,expires)==101
    assert host.admit_chunks(bind,actor,operation,{},approved,expires)==0
    assert service.workbench_counts(actor)==dict(formal_leads=101,converted_leads=0,formal_counts_partial=False)
