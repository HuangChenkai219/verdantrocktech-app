from datetime import datetime, timedelta, timezone
import json
from uuid import uuid4
from pathlib import Path

import pytest
from test_formal_leads import workflow

from test_sg_bca_bulk import row, page
from verdantrock_leads.lead_collection import sg_bca_leads as leads
from verdantrock_leads.lead_collection.contracts import stable_id
from verdantrock_leads.worker import sg_bca_leads as flow
from verdantrock_leads.worker.contracts import WorkerError
from verdantrock_leads.worker.runtime import Worker
from verdantrock_leads.worker.service import WorkerService

NOW = datetime(2026, 12, 13, tzinfo=timezone.utc)


def test_page_offsets_and_actual_last_page():
    plan = leads.plan(10)
    assert plan['parameters']['offset'] == 10 and plan['parameters']['limit'] == 10
    assert plan['parameters']['sort'] == '_id asc'
    assert not leads.parse(page(row(), offset=10, total=11), 10).possibly_truncated
    assert not leads.parse(page(*[row()] * 10, total=10), 0).possibly_truncated
    with pytest.raises(ValueError):
        leads.parse(page(row(), offset=0), 10)
    for offset in (-10, 1, 50, True):
        with pytest.raises(ValueError):
            leads.plan(offset)


def test_official_business_type_counts_without_production_and_pool_overlap_only_once():
    sample = leads.parse(page(row(), row(), row(uen_no='203099999B', company_name='Beta'),
        row(company_name='Gamma', uen_no='203099999C', expiry_date='01/01/2026'),
        row(company_name='Delta', uen_no='203099999D', tel_no='private 81234567')), 0)
    ids = [stable_id('registered_entity', 'SG-ACRA', '203099999'+c) for c in 'AB']
    result = leads.stats(sample.records, NOW.date(), {ids[0]}, set(ids))
    assert result['companies'] == 4 and result['phone_coverage_pct'] == 75
    assert result['four_fields'] == 3 and result['unexpired_four_fields'] == 2
    assert result['net_new_contactable'] == 1 and result['matched_existing'] == 2
    assert result['formal_matches'] == 1 and result['pool_matches'] == 2
    assert leads.stats(sample.records, NOW.date(), set(), set(), partial=True)['net_new_contactable'] is None
    assert leads.stats(sample.records, NOW.date(), set(), None)['net_new_contactable'] is None
    evidence = leads.admission(sample.records[0], 'scope', NOW, NOW+timedelta(days=1))
    assert {f.field for f in evidence.qualification_fields if f.ready_for_review(NOW)} == {
        'address','company_type','business_contact'}
    assert all(f.fact.evidence_kind == 'registry' for f in evidence.qualification_fields)
    assert not evidence.automatic_commercial_relevance


def test_worker_retains_once_and_reads_back_only_bound_ciphertext(tmp_path):
    worker = WorkerService.create(tmp_path/'worker.sqlite3')
    now = worker.clock()
    scope = flow.policy(dict(profile='DEV_LOCAL', owner=str(uuid4()), worker=worker.authority_id,
                             storage=str(tmp_path)), str(uuid4()), now, now+timedelta(days=90))
    sent = []
    def send(ctx, query):
        sent.append(query)
        return 200, 'application/json', page(row(), total=1)
    adapter = flow.Page(worker, scope, 0, fixture_transport=send)
    adapter.stage(worker)
    assert Worker(worker).run_once(execution_id=adapter.execution)
    assert worker.run(adapter.execution)['status'] == 'completed'
    stored = flow.read_page(worker, scope, 0, synthetic=True)
    assert stored.records[0].phones == ('+6591234567',)
    assert len(sent) == 1
    with pytest.raises(WorkerError):
        flow.Page(worker, scope, 10, fixture_transport=send).stage(worker)
    with pytest.raises(WorkerError):
        adapter.stage(worker)
    with worker.store.connect() as db:
        assert 'Synthetic Group' not in str(list(db.iterdump()))
    path = next(tmp_path.glob('*.dpapi'))
    assert b'Synthetic Group' not in path.read_bytes()
    path.write_bytes(path.read_bytes()[:-2])
    with pytest.raises((ValueError, WorkerError)):
        flow.read_page(worker, scope, 0, synthetic=True)


def test_page_chain_expires_without_extending_or_deleting_other_files(tmp_path):
    worker = WorkerService.create(tmp_path/'worker.sqlite3')
    now = worker.clock()
    scope = flow.policy(dict(profile='DEV_LOCAL', owner=str(uuid4()), worker=worker.authority_id,
                             storage=str(tmp_path)), str(uuid4()), now, now+timedelta(days=90))
    def send(ctx, query):
        return 200, 'application/json', page(*[row()] * 10, total=15)
    adapter = flow.Page(worker, scope, 0, fixture_transport=send)
    adapter.stage(worker)
    Worker(worker).run_once(execution_id=adapter.execution)
    assert flow.read_page(worker, scope, 0, synthetic=True).possibly_truncated
    flow.Page(worker, scope, 10, fixture_transport=send).stage(worker)
    other = tmp_path/'cr10b-unrelated.dpapi'
    other.write_bytes(b'keep')
    assert flow.cleanup(worker, tmp_path) == 0
    worker.clock = lambda: now+timedelta(days=30)
    assert flow.read_page(worker, scope, 0, synthetic=True) is None
    assert flow.cleanup(worker, tmp_path) == 1 and other.read_bytes() == b'keep'
    with pytest.raises(WorkerError):
        flow.cycle(scope, now+timedelta(days=90))


def test_product_budget_includes_unknown_and_reservations():
    import sqlite3
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE provider_usage(provider,operation,created_at,status)')
    for status in ['UNKNOWN', 'reserved', 'ok', 'ok', 'format_error']:
        flow.check_budget(db, NOW)
        db.execute('INSERT INTO provider_usage VALUES (?,?,?,?)',
                   ('sg_bca', 'bca_cr10b_leads', NOW.isoformat(), status))
    with pytest.raises(WorkerError, match='request_budget'):
        flow.check_budget(db, NOW)
    flow.check_budget(db, NOW+timedelta(days=1))


def test_readback_rejects_revoked_delegation(tmp_path):
    worker = WorkerService.create(tmp_path/'worker.sqlite3')
    now = worker.clock()
    scope = flow.policy(dict(profile='DEV_LOCAL', owner=str(uuid4()), worker=worker.authority_id,
                             storage=str(tmp_path)), str(uuid4()), now, now+timedelta(days=90))
    adapter = flow.Page(worker, scope, 0,
                        fixture_transport=lambda *_: (200, 'application/json', page(row())))
    adapter.stage(worker)
    Worker(worker).run_once(execution_id=adapter.execution)
    assert flow.read_page(worker, scope, 0, synthetic=True)
    with worker.store.queue_write('collection') as db:
        db.execute('UPDATE worker_authorizations SET revoked=1')
    with pytest.raises(WorkerError, match='authorization_revoked'):
        flow.read_page(worker, scope, 0, synthetic=True)


def test_no_second_collection_and_no_counting_cache_as_new(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    import dev_sg_bca_leads as host
    worker = WorkerService.create(tmp_path/'worker.sqlite3')
    now = worker.clock()
    scope = flow.policy(dict(profile='DEV_LOCAL', owner=str(uuid4()), worker=worker.authority_id,
                             storage=str(tmp_path)), str(uuid4()), now, now+timedelta(days=90))
    sample = leads.parse(page(row()), 0)
    def send(*args):
        return 200, 'application/json', page(row())
    adapter = flow.Page(worker, scope, 0, fixture_transport=send)
    adapter.stage(worker)
    Worker(worker).run_once(execution_id=adapter.execution)
    monkeypatch.setattr(host, 'DevLocalOwner', lambda *a, **kw: object())
    monkeypatch.setattr(flow, 'current', lambda *_: scope)
    monkeypatch.setattr(flow.dev, 'cache_directory', lambda *a, **kw: tmp_path)
    monkeypatch.setattr(flow, 'read_page', lambda *a, **kw: sample)
    monkeypatch.setattr(host, 'summarize', lambda *a: {'retained_rows': 1})
    result = host.command(tmp_path, {}, 'bca-leads-status', False)
    assert result['new_requests'] == result['new_retained_rows'] == 0
    assert result['summary']['retained_rows'] == 1


def test_maintenance_only_touches_own_expired_ciphertext(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    import dev_sg_bca_leads as host
    cache = tmp_path/'source-cache'
    cache.mkdir()
    unrelated = cache/'other.dpapi'
    unrelated.write_bytes(b'keep')
    assert host.maintain(tmp_path) == 0
    assert unrelated.read_bytes() == b'keep'


def test_formal_batch_only_signed_fields_no_crm_and_expiry(workflow, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    import dev_sg_bca_leads as host
    actor, _, clock, _, service, *_ = workflow
    expiry = clock[0]+timedelta(days=2)
    item = leads.admission(leads.parse(page(row()),0).records[0], 'fixture', clock[0], expiry)
    item = item.model_copy(update={'synthetic':True})
    items = {item.enterprise_id:item}
    service.source = items.get
    service.admission_cohort = lambda:items
    service.require_complete_profile = True
    key = str(uuid4())
    result = host.grant_and_admit(service, actor, key, items, expiry)
    assert result['admitted'] == 1
    assert result == host.grant_and_admit(service, actor, key, items, expiry)
    saved = service.get(actor,result['items'][0]['id'])
    assert len(saved['profile_fields']) == 3 and not saved['crm_eligible']
    clock[0] = expiry
    assert service.get(actor,saved['id'])['state'] == 'needs_recheck'
