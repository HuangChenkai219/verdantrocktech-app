from datetime import datetime, timedelta
import json
from shutil import copyfile
from uuid import uuid4

import pytest

from test_acra_c_observed_binding import InterruptedProcess, observed, forbid_external_http
from test_owner_dev_bootstrap import dev_owner, workspace
from test_task5_2_5_batch import payload

from verdantrock_leads.worker.runtime import Worker
from verdantrock_leads.worker.service import WorkerService
from verdantrock_leads.b2b_sources.acra.isolated_candidates import CandidateError, CandidateStore, expiry_policy


def change_csv(e, raw):
    wire=list(e['transport'].responses)
    wire[-2]=(200,raw,{'Content-Type':'text/csv'})
    e['transport'].replace([(status,content,*([headers['Content-Type']] if headers else []))
                            for status,content,headers in wire])


@pytest.mark.parametrize('kind,count',[('normal',1),('multi',2),('zero',0)])
def test_worker_commits_candidate_receipt(observed,kind,count):
    e = observed
    if kind=='multi':change_csv(e,payload()+payload(uen='202612346B').splitlines(keepends=True)[1])
    if kind=='zero':change_csv(e,payload().splitlines(keepends=True)[0])
    store = CandidateStore.initialize_fixture(e['adapter'].database,clock=lambda:e['now'][0])
    worker = Worker(e['service'], lease_seconds=90)
    execution = e['run']['execution_id']
    assert worker.run_once(execution_id=execution)
    receipt = store.receipt(execution)
    assert receipt and receipt['committed'] and receipt['candidate_count'] == count
    assert e['service'].run(execution)['status'] == 'completed'
    assert len(store.list()['items'])==count
    assert store.workbench_counts()==(count,count)
    assert not worker.run_once(execution_id=execution)
    with store.connect() as con:
        assert con.execute('PRAGMA foreign_key_check').fetchall()==[]
        assert all(con.execute(f'SELECT count(*) FROM {table}').fetchone()[0]==count
                   for table in ('acra_candidates','acra_observations','review_queue','acra_actions'))
        assert con.execute('SELECT count(*) FROM companies').fetchone()[0]==0
    with pytest.raises(Exception,match='immutable candidate receipt'):
        with store.connect(write=True) as con:con.execute("UPDATE acra_c_candidate_receipts SET body='{}'")


@pytest.mark.parametrize('kind', ['empty','utf8','projection','filters','duplicate','too_many','wide','oversize'])
def test_invalid_csv_never_reaches_candidate_transaction(observed,kind):
    original=payload().splitlines(keepends=True)
    invalid={
        'empty':b'', 'utf8':b'\xff', 'projection':payload().replace(b'entity_name',b'private_contact'),
        'filters':payload(status='Struck Off'), 'duplicate':payload()+original[1],
        'too_many':original[0]+original[1]*21, 'wide':original[0]+original[1].rstrip()+b',other\n',
        'oversize':original[0]+b'x'*(2097152-len(original[0])+1),
    }[kind]
    if kind=='oversize':
        from verdantrock_leads.b2b_sources.acra.pinned_csv import validate_rows,COLUMNS
        with pytest.raises(ValueError,match='file_size_limit'):validate_rows(invalid,list(COLUMNS),2097152,20)
        return
    e=observed
    change_csv(e,invalid)
    store=CandidateStore.initialize_fixture(e['adapter'].database)
    identity=e['run']['execution_id']
    assert Worker(e['service'],lease_seconds=90).run_once(execution_id=identity)
    assert store.receipt(identity) is None
    with store.connect() as con:assert con.execute('SELECT count(*) FROM acra_candidates').fetchone()[0]==0


@pytest.mark.parametrize('fault',['before','after','zero_after','receipt_unreadable'])
def test_candidate_crash_uses_original_receipt(observed,monkeypatch,fault):
    e=observed
    if fault=='zero_after':change_csv(e,payload().splitlines(keepends=True)[0])
    store=CandidateStore.initialize_fixture(e['adapter'].database)
    name='_stage' if fault=='before' else 'accept'
    original=getattr(CandidateStore,name)
    fired=False
    def interrupt(*args,**kwargs):
        nonlocal fired
        value=original(*args,**kwargs)
        if not fired:
            fired=True
            raise InterruptedProcess
        return value
    monkeypatch.setattr(CandidateStore,name,interrupt)
    identity=e['run']['execution_id']
    with pytest.raises(InterruptedProcess):Worker(e['service'],lease_seconds=90).run_once(execution_id=identity)
    prior=e['service'].run(identity,internal=True)
    assert fired and prior['status']=='running'
    assert not Worker(e['service']).run_once(execution_id=identity,resume_observed=True)
    old_receipt=store.receipt(identity)
    assert bool(old_receipt)==(fault!='before')
    e['now'][0]=datetime.fromtimestamp(prior['lease_until'],e['now'][0].tzinfo)+timedelta(seconds=1)
    if fault=='receipt_unreadable':
        read=CandidateStore.receipt
        def unreadable(*args,**kwargs):raise CandidateError('candidate_receipt_unknown')
        monkeypatch.setattr(CandidateStore,'receipt',unreadable)
    service=WorkerService(e['service'].path,clock=lambda:e['now'][0],provider_registry=e['registry'])
    assert Worker(service,lease_seconds=90).run_once(execution_id=identity,resume_observed=True)
    assert service.budget()['requests']==len(e['transport'].calls)==6
    if fault=='receipt_unreadable':monkeypatch.setattr(CandidateStore,'receipt',read)
    assert service.run(identity)['status']==('needs_reconciliation' if fault in {'before','receipt_unreadable'} else 'completed')
    assert store.receipt(identity)==old_receipt
    with store.connect() as con:
        assert con.execute('SELECT count(*) FROM acra_candidates').fetchone()[0]==(old_receipt['candidate_count'] if old_receipt else 0)


@pytest.fixture
def received(observed):
    e=observed
    store=CandidateStore.initialize_fixture(e['adapter'].database,clock=lambda:e['now'][0])
    assert Worker(e['service'],lease_seconds=90).run_once(execution_id=e['run']['execution_id'])
    return e,store,store.list()['items'][0]['id']


def test_fusion_targeted_read_keeps_old_review_and_rechecks_rights(received, monkeypatch):
    from pathlib import Path
    from verdantrock_leads.api import fusion_routes

    monkeypatch.setattr(fusion_routes, 'REGISTRY_OBSERVATION_CAP', 5)
    candidate_observations = fusion_routes.candidate_observations
    e, store, case = received
    config = Path(__file__).resolve().parents[1] / 'config'
    receipt = store.receipt(e['run']['execution_id'])
    revisions = {receipt['rights_grant_revision']}
    store.admitted_revisions = lambda: set(revisions)
    review = store.review(case, 'owner', str(uuid4()), '0', 'evidence_usable', 'fixture', authorized=True)
    original, = candidate_observations(store, config)[0]
    fields = store.detail(case)['fields']
    later = dict(receipt, received_at=(e['now'][0] + timedelta(seconds=1)).isoformat(timespec='microseconds'))
    with store.connect(write=True) as con:
        for number in range(6):
            store._stage(con, later, dict(fields, uen=f'2027{number:05d}A'))
    assert case not in {row.case_id for row in candidate_observations(store, config)[0]}
    rows, partial = candidate_observations(store, config, enterprise_ids={original.enterprise_id})
    assert not partial and rows == [original] and rows[0].review_revision == review['revision']
    same_name, partial = candidate_observations(store, config, legal_name=fields['entity_name'].upper())
    assert not partial and len({row.enterprise_id for row in same_name}) == 7
    monkeypatch.setattr(fusion_routes, 'LEGAL_NAME_MATCH_CAP', 3)
    bounded, partial = candidate_observations(store, config, legal_name=fields['entity_name'])
    assert partial and len(bounded) == 3
    assert not candidate_observations(store, config, legal_name='Separate legal name')[0]
    revisions.clear()
    assert not candidate_observations(store, config, enterprise_ids={original.enterprise_id})[0]
    assert not candidate_observations(store, config, legal_name=fields['entity_name'])[0]


def test_fusion_search_pages_the_current_registration_batch_without_admitting_candidates(received):
    from pathlib import Path
    from verdantrock_leads.api.fusion_routes import candidate_observations
    from verdantrock_leads.lead_collection.fusion import FusionQuery, FusionService
    from verdantrock_leads.lead_collection.fusion_scoring import ScoringRules

    e, store, case = received
    config = Path(__file__).resolve().parents[1] / 'config'
    receipt = store.receipt(e['run']['execution_id'])
    rights = {receipt['rights_grant_revision']}
    store.admitted_revisions = lambda: set(rights)
    fields = store.detail(case)['fields']
    later = dict(receipt, received_at=(e['now'][0] + timedelta(seconds=1)).isoformat(timespec='microseconds'))
    with store.connect(write=True) as connection:
        for index in range(1695):
            store._stage(connection, later, dict(fields, uen=f'2027{index:05d}A', entity_name=f'Fixture {index:04d}'))
    service = FusionService(registry=lambda: candidate_observations(store, config),
        maps=lambda: ((), False), rules=ScoringRules(), clock=lambda: e['now'][0] + timedelta(seconds=1))
    tail = service.query(FusionQuery(offset=1600, limit=100))
    assert tail['total'] == 1696 and not tail['partial'] and tail['next_offset'] is None
    assert len(tail['items']) == 96
    found = service.query(FusionQuery(text=fields['entity_name'], industry='23951'))
    [original] = found['items']
    assert original['candidate_id'] == case
    assert original['status'] == 'single_source' and not original['can_admit']
    assert not service.source(original['enterprise_id'])['commercial_relevance']
    rights.clear()
    assert service.query(FusionQuery())['items'] == []


def test_candidate_triage_searches_before_paging_and_uses_authorized_industry_sides(received):
    e, store, case = received
    fields = store.detail(case)['fields']
    receipt = store.receipt(e['run']['execution_id'])
    receipt['execution_id'] = str(uuid4())
    receipt['industry_queries'] = [{'side':'primary','code':'23951'}, {'side':'secondary','code':'43904'}]
    receipt['receipt_id'] = store._receipt_id(receipt)
    with store.connect(write=True) as con:
        con.execute('INSERT INTO acra_c_candidate_receipts VALUES(?,?,?,?)',
                    (receipt['execution_id'], receipt['receipt_id'], receipt['binding_sha256'], json.dumps(receipt)))
        store._stage(con, dict(receipt, received_at=(e['now'][0]-timedelta(seconds=1)).isoformat(timespec='microseconds')),
            dict(fields, uen='202712345A', entity_name='Straße 50% Precast',
                 secondary_ssic_code='43904', secondary_ssic_description='Fixture secondary industry'))
        for index in range(3):
            store._stage(con, receipt, dict(fields, uen=f'2027{index:05d}A', entity_name=f'Fixture {index}'))
    assert store.list(limit=1)['next_offset']==1
    item, = store.list(name='STRASSE 50%', limit=1)['items']
    assert item['uen']=='202712345A'
    product = '管桩免压蒸掺合料'
    assert product in item['product_matches']
    assert item['industry_matches']==[{'side':'primary','code':'23951'},{'side':'secondary','code':'43904'}]
    assert not store.list(name='STRASSE 50_')['items']
    assert [row['uen'] for row in store.list(product=product, side='secondary')['items']]==['202712345A']
    assert not store.list(product=product, side='primary')['items']
    assert not store.list(product=product, code='23951')['items']
    store.admitted_revisions=lambda:()
    assert not store.list(name='STRASSE 50%')['items']


def test_candidate_read_sorts_use_local_memory(received):
    _,store,_=received
    with store.connect() as con:
        assert con.execute('PRAGMA temp_store').fetchone()[0]==2


def test_review_replay_conflict_reverse_and_no_promotion(received):
    e,store,case=received
    with pytest.raises(CandidateError,match='acra_review_forbidden'):
        store.review(case,'worker',str(uuid4()),'0','evidence_usable','not a human',authorized=False)
    key=str(uuid4())
    approved=store.review(case,'owner',key,'0','evidence_usable','registry observation usable',authorized=True)
    assert store.review(case,'owner',key,'0','evidence_usable','registry observation usable',authorized=True)['replayed']
    with pytest.raises(CandidateError,match='candidate_review_conflict'):
        store.review(case,'owner',key,'0','rejected','different decision',authorized=True)
    result=store.review(case,'owner',str(uuid4()),approved['revision'],'undo','reverse original',authorized=True)
    assert result['status']=='pending'
    detail=store.detail(case,can_review=True)
    assert [entry['action'] for entry in detail['history']]==['undo','evidence_usable']
    with store.connect() as con:
        assert con.execute('SELECT company_id,production_confirmation,factory_confirmation,sales_approval FROM acra_candidates').fetchone()[:]==(None,'unknown','unknown','pending')
        assert con.execute('SELECT count(*) FROM companies').fetchone()[0]==0
    original=store.receipt(e['run']['execution_id'])
    with pytest.raises(CandidateError,match='candidate_execution_conflict'):
        store._matches(original,{**original,'binding_sha256':'different'},dict(receipt_id=original['source_receipt_id']))


def test_retention_is_separate_expiry_denial_and_cleanup(received,monkeypatch):
    from verdantrock_leads.b2b_sources.acra import isolated_candidates
    from verdantrock_leads.b2b_sources.acra.pinned_csv_evidence import CleanupRejected
    e,store,case=received
    store.review(case,'owner',str(uuid4()),'0','needs_supplement','limited audit reason',authorized=True)
    expires=e['scope'].expires_at
    assert expiry_policy(expires,{'candidate':expires-timedelta(minutes=1)})['candidate']!=expiry_policy(expires)['csv']
    e['now'][0]=expires
    assert store.list()['items']==[]
    assert store.workbench_counts()==(0,0)
    with pytest.raises(CandidateError,match='candidate_expired'):store.detail(case)
    old=isolated_candidates.prune_expired
    def corrupt(*_a,**_k):raise CleanupRejected('unverified_capsule',0)
    monkeypatch.setattr(isolated_candidates,'prune_expired',corrupt)
    first=store.cleanup(e['store'])
    assert first['counts']==dict(candidate=1,review=1,metadata=2,csv=0) and first['errors']==['unverified_capsule']
    monkeypatch.setattr(isolated_candidates,'prune_expired',old)
    key=str(uuid4())
    second=store.cleanup(e['store'],operation_id=key)
    assert second['counts']==dict(candidate=0,review=0,metadata=0,csv=1)
    assert store.cleanup(e['store'],operation_id=key)==second
    assert store.receipt(e['run']['execution_id'])['committed']
    with store.connect() as con:
        assert con.execute('SELECT reason FROM review_actions').fetchone()[0]==''
        assert con.execute('SELECT count(*) FROM acra_observations').fetchone()[0]==0


def test_safe_start_owner_api_and_expired_data(received,workspace,monkeypatch):
    from fastapi.testclient import TestClient
    from dev_safe_start import create_safe_api
    from verdantrock_leads.api import acra_candidates
    import d4_workspaces as ws

    e,store,case=received
    directory,_,_,tokens=workspace
    copyfile(store.path,directory/store.path.name)
    owner=dev_owner(monkeypatch)(directory)
    config=ws.read_json(directory/'desktop-connection.json')
    config.update(owner.session(config))
    monkeypatch.setattr(acra_candidates,'CandidateStore',lambda path:CandidateStore(path,clock=lambda:e['now'][0]))
    app=create_safe_api(directory,config)
    owner_headers={'Authorization':'Bearer '+config['token']}
    worker_headers={'Authorization':'Bearer '+tokens['researcher']['access_token'],'Idempotency-Key':str(uuid4()),'If-Match':'"0"'}
    with TestClient(app) as client:
        assert client.get('/v1/health').json()['data']['worker_state']=='WORKER_DISABLED'
        assert client.get('/v1/acra-candidates',headers=owner_headers).json()['data']['items'][0]['id']==case
        route='/v1/acra-candidates/'+case
        detail=client.get(route,headers=owner_headers).json()['data']
        assert detail['can_review'] and len(detail['fields'])==9
        body=dict(decision='evidence_usable',reason='isolated test review')
        assert client.post(route+'/review',json=body,headers=worker_headers).status_code==401
        key=str(uuid4())
        result=client.post(route+'/review',json=body,headers={**owner_headers,'Idempotency-Key':key,'If-Match':'"0"'})
        assert result.status_code==200,result.text
        assert client.get(route+'/review/'+key,headers=owner_headers).json()['data']['state']=='persisted'
        assert client.post('/v1/worker/plans',json={},headers=owner_headers).status_code==403
        e['now'][0]=e['scope'].expires_at
        assert client.get(route,headers=owner_headers).status_code==410
