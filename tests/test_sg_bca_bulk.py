from datetime import date, timedelta
import json
from pathlib import Path
from uuid import uuid4

import pytest

from verdantrock_leads.lead_collection import sg_bca_bulk as bulk
from verdantrock_leads.lead_collection.contracts import stable_id
from verdantrock_leads.lead_collection.sg_bca import DATASET_ID
from verdantrock_leads.worker import sg_bca_bulk as run
from verdantrock_leads.worker.contracts import WorkerError
from verdantrock_leads.worker.runtime import Worker
from verdantrock_leads.worker.service import WorkerService

COLUMNS = 'company_name,uen_no,workhead,expiry_date,building_no,street_name,unit_no,building_name,tel_no'
TODAY = date(2026, 12, 13)


def row(**values):
    return dict(company_name='Synthetic Group', uen_no='203099999A', workhead='CR10B',
                expiry_date='01/01/2030', building_no='1', street_name='Test Road', unit_no=None,
                building_name='', tel_no='9123 4567') | values


def page(*rows, **updates):
    result = dict(resource_id=DATASET_ID, records=rows, fields=[{} for _ in range(9)], limit=10)
    return json.dumps(dict(success=True, result=result | updates)).encode()


def test_project_and_count_distinct_companies_without_inventing_production():
    assert bulk.request_plan()['parameters'] == dict(resource_id=DATASET_ID, offset=0, limit=10,
        fields=COLUMNS, filters='{"workhead":"CR10B"}')
    data = bulk.parse(page(row(), row(tel_no='61234567'), row(uen_no='203099999B', tel_no='private 91234567'),
                           row(uen_no='203099999C', street_name='', tel_no='+65 6123 4567')))
    assert data.records[0].phones == ('+6591234567',)
    assert data.records[0].address == '1 Test Road'
    known = stable_id('registered_entity', 'SG-ACRA', '203099999A')
    summary = bulk.metrics(data, TODAY, {known})
    assert summary['companies'] == 3 and summary['contactable'] == 2
    assert summary['phone_coverage_pct'] == 66.67
    assert summary['net_new_contactable_candidates'] == 1
    assert summary['directory_profiles'] == 1
    assert summary['verified_four_field_leads'] == 0
    assert bulk.metrics(data, TODAY, None)['net_new_contactable_candidates'] is None


def test_keep_missing_uen_and_exclude_expired_from_target_counts():
    data = bulk.parse(page(row(expiry_date='01/01/2026'), row(uen_no='', company_name='Other')))
    summary = bulk.metrics(data, TODAY, set())
    assert summary['companies'] == 2 and summary['contactable'] == 2
    assert summary['unexpired_contactable'] == 1
    assert summary['net_new_contactable_candidates'] is None
    assert bulk.metrics(bulk.parse(page()), TODAY, set())['phone_coverage_pct'] is None


@pytest.mark.parametrize('raw', [
    page(row(workhead='CR10A')), page(row(additional_info='private')), page(*[row()] * 11),
    page(row(), offset=10), page(row(), fields=[{}] * 10), page(row(), resource_id='wrong'),
    page(row(tel_no=123)), page(row(), limit=100), page(row(company_name='')),
    page(row()).replace(b'"success": true', b'"success": false,"success": true'),
])
def test_reject_projection_drift(raw):
    with pytest.raises(ValueError, match='^bca_'):
        bulk.parse(raw)


@pytest.mark.parametrize('echo', ['{"workhead":"CR10B"}', {'workhead': ['CR10B']}, {'workhead': 'CR10B'}])
def test_filter_echo_does_not_replace_actual_workhead_check(echo):
    sample = bulk.parse(page(row(), filters=echo))
    assert len(sample.records) == 1
    with pytest.raises(ValueError, match='^bca_workhead_mismatch$'):
        bulk.parse(page(row(workhead='CR10A'), filters=echo))
    with pytest.raises(ValueError, match='^bca_filter_mismatch$'):
        bulk.parse(page(row(), filters={'workhead': 'CR10A'}))


@pytest.mark.parametrize('mode,status', [('ok', 'completed'), ('timeout', 'needs_reconciliation'),
                                         ('drift', 'failed')])
def test_one_ticket_one_call_no_values_in_worker(tmp_path, mode, status, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    import dev_sg_contact_access as host
    service = WorkerService.create(tmp_path / 'worker.sqlite3')
    now = service.clock()
    calls = []

    def send(ctx, plan):
        calls.append(plan)
        if mode == 'timeout':
            raise TimeoutError
        return 200, 'application/json', page(row(workhead='CR10A' if mode == 'drift' else 'CR10B'))

    adapter = run.BulkLookup(service, uuid4(), uuid4(), now, now+timedelta(minutes=2),
                             fixture_transport=send, baseline=set())
    adapter.stage(service)
    assert WorkerService(service.path).claim('background') is None
    Worker(service).run_once(execution_id=adapter.execution)
    assert service.run(adapter.execution)['status'] == status
    assert calls == [bulk.request_plan()]
    with service.store.connect() as db:
        diagnostic = str([tuple(r) for r in db.execute('SELECT * FROM worker_steps')])
        assert db.execute('SELECT count(*) FROM provider_usage').fetchone()[0] == 1
        if mode == 'ok':
            with pytest.raises(WorkerError, match='authorization_scope'):
                host.bca_receipt(db, adapter.execution)
    assert '9123 4567' not in diagnostic and '+6591234567' not in diagnostic
    assert 'Synthetic Group' not in diagnostic and '203099999A' not in diagnostic
    if mode == 'ok':
        assert adapter.summary['contactable'] == 1 and 'sg_bca_bulk.v2' in diagnostic
        assert 'directory_profiles' in diagnostic
    elif mode == 'drift':
        assert 'bca_workhead_mismatch' in diagnostic
    with pytest.raises(WorkerError):
        adapter.stage(service)


def test_no_unbound_real_bulk(tmp_path):
    service = WorkerService.create(tmp_path / 'worker.sqlite3')
    now = service.clock()
    with pytest.raises(WorkerError):
        run.BulkLookup(service, uuid4(), uuid4(), now, now+timedelta(minutes=2), baseline=None)
    with pytest.raises(WorkerError):
        run.BulkLookup(service, uuid4(), uuid4(), now, now+timedelta(minutes=2), fixture_transport=run.bca._get)


def test_current_parent_and_supplement_required_at_every_check(tmp_path, monkeypatch):
    service = WorkerService.create(tmp_path / 'worker.sqlite3')
    binding = dict(profile='DEV_LOCAL', owner=str(uuid4()), worker=service.authority_id)
    now = service.clock()
    parent = run.dev.policy(binding, str(uuid4()), now)
    revision = uuid4()
    value = run.supplement(parent, revision, now)
    monkeypatch.setattr(run.dev, 'latest', lambda *_: (parent, binding))
    monkeypatch.setattr(run, '_latest', lambda *_: (value, binding['owner']))
    owner = run.SimpleNamespace(service=service.store)
    adapter = run.BulkLookup(service, revision, binding['owner'], now, now+timedelta(minutes=30), owner=owner)
    parent['revision'] = str(uuid4())
    with pytest.raises(WorkerError, match='authorization_scope'):
        adapter.verify(service)
    parent['revision'] = value['parent']
    value['grant']['crm_storage'] = 'permitted'
    with pytest.raises(WorkerError, match='authorization_scope'):
        adapter.verify(service)
    value['revoked'] = True
    with pytest.raises(WorkerError, match='authorization_revoked'):
        adapter.verify(service)


def test_parent_is_unchanged_and_supplement_cannot_outlive_it(tmp_path):
    service = WorkerService.create(tmp_path / 'worker.sqlite3')
    binding = dict(profile='DEV_LOCAL', owner=str(uuid4()), worker=service.authority_id)
    parent = run.dev.policy(binding, str(uuid4()), service.clock() - timedelta(days=90, minutes=-3))
    value = run.supplement(parent, uuid4(), service.clock())
    assert value['valid_until'] == parent['valid_until']
    assert list(parent['products']) == ['osm.bbbike.sg']
    assert value['grant']['retention'] == 'denied' and value['grant']['crm_storage'] == 'denied'
    assert value['query']['maximum_requests'] == 1
    with pytest.raises(WorkerError):
        run.supplement(dict(parent, revoked=True), uuid4(), service.clock())


def test_formal_baseline_requires_complete_authorized_identity_set(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    import dev_sg_contact_access as host
    identity = str(uuid4())
    item = dict(id=stable_id('formal_sales_lead', identity), enterprise_id=identity,
                country_code='SG', state='prospect')
    data = dict(items=[item], total=1, partial=False, next_offset=None)
    monkeypatch.setattr(host, 'get_local_api', lambda *a, **kw: {'data': data})
    connection = dict(port=1, token='fixture')
    assert host.bca_formal_baseline(connection) == {identity}
    item['state'] = 'needs_recheck'
    assert host.bca_formal_baseline(connection) is None
    item['state'] = 'prospect'
    data['partial'] = True
    assert host.bca_formal_baseline(connection) is None
