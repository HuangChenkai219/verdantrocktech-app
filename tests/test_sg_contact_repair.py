"""Offline regression tests for the contact trial. No live Owner or network."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import pytest

from verdantrock_leads.multi_source.config import Limits
from verdantrock_leads.worker import sg_contact_email as mail
from verdantrock_leads.worker.contracts import WorkerError


@pytest.mark.parametrize('status, media, failure, outcome, stage, reason', [
    (502, 'text/plain', 'api_http_error', 'http_error', 'transport', 'api_http_error'),
    (503, 'text/csv', 'api_http_error', 'http_error', 'transport', 'api_http_error'),
    (200, 'text/csv', 'response_format', 'format_error', 'projection', 'mail_projection_rejected'),
    (200, 'text/html', 'response_format', 'format_error', 'projection', 'mail_projection_rejected'),
])
def test_mail_error_receipts(monkeypatch, status, media, failure, outcome, stage, reason):
    # Exercise the real receive, parser, fingerprint, failure and acknowledgement path.
    response = BytesIO(b'bad header\n')
    response.status = status
    response.headers = {'Content-Type': media}
    sent = []
    client = SimpleNamespace(request=lambda *args, **kw: sent.append(args[0]),
                             getresponse=lambda: response, close=lambda: None)
    monkeypatch.setattr(mail.http.client, 'HTTPSConnection', lambda *a, **kw: client)
    bbox = (103.73, 1.33, 103.74, 1.34)
    monkeypatch.setattr(mail, 'trial_scope', lambda: dict(bbox=bbox))
    trial = SimpleNamespace(execution='fixture', counter=[0], remaining_only=False, operations=mail.MailTrial.operations,
                            payload=dict(queries=[mail.query(k, bbox) for k in mail.KEYS]))
    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE provider_usage(id INTEGER PRIMARY KEY,run_id TEXT,status TEXT);
            CREATE TABLE worker_steps(run_id TEXT,step_key TEXT PRIMARY KEY,detail TEXT,n INTEGER);
        """)

        def reserve(provider, run, *args):
            return db.execute("INSERT INTO provider_usage(run_id,status) VALUES(?,'reserved')", (run,)).lastrowid

        def acknowledge(run, token, usage, checkpoint, count, *, settled_status):
            assert settled_status == outcome and count == 0

        ledger = SimpleNamespace(reserve=reserve, wait_seconds=lambda _: 0)
        service = SimpleNamespace(provider_registry=mail.MailRegistry(trial),
            store=SimpleNamespace(connect=lambda: db, queue_write=lambda _: db),
            request_limits=lambda _: Limits(), ledger=lambda *_: ledger, acknowledge_request=acknowledge,
            _checked=lambda *_: dict(pause_requested=False,cancel_requested=False), _leased_run=lambda *_: None)
        ctx = SimpleNamespace(service=service, execution_id='fixture', token='fixture',
                              check=lambda: None, delay=lambda _: None, stop=Event())
        with pytest.raises(WorkerError, match=f'^{failure}$'):
            mail.MailTrial.execute(trial, ctx)
        assert sent == ['POST']
        assert db.execute("SELECT status FROM provider_usage").fetchall() == [(outcome,)]
        steps = {k: json.loads(v) for k,v in db.execute('SELECT step_key,detail FROM worker_steps')}
        fp, error = steps['mail-response:1'], steps['mail-error:1']
        assert fp['http_status'] == status and fp['usage_id'] == 1
        assert (error['stage'], error['code']) == (stage, reason)
        assert 'bad header' not in str(steps)
        if status != 200:
            assert fp['body_state'] == 'not_captured' and fp['body_bytes'] is None


def test_only_contact_email_on_wire(monkeypatch):
    from urllib.parse import parse_qs
    bbox = (103.73,1.33,103.74,1.34)
    monkeypatch.setattr(mail,'trial_scope',lambda: dict(bbox=bbox,boundary_sha256='0'*64))
    payload = mail.projection(datetime.now(timezone.utc),'fixture',remaining_only=True)
    adapter = SimpleNamespace(operation=mail.CONTACT_ONLY,execution='fixture',payload=payload)
    ctx = SimpleNamespace(execution_id='fixture',check=lambda:None,
                          service=SimpleNamespace(provider_registry=mail.MailRegistry(adapter)))
    sent = []
    response = BytesIO()
    response.status, response.headers = 502, {}
    client = SimpleNamespace(request=lambda *a,**kw:sent.append(parse_qs(kw['body'])['data'][0]),
                             getresponse=lambda:response,close=lambda:None)
    monkeypatch.setattr(mail.http.client,'HTTPSConnection',lambda *a,**kw:client)
    assert mail._receive(ctx,0,[0])[0] == 502
    with pytest.raises(WorkerError):
        mail._receive(ctx,1,[0])
    assert len(sent)==1 and '"contact:email"' in sent[0] and '"email"' not in sent[0]


def test_remaining_mail_projection_and_single_slot(monkeypatch):
    bbox = (103.73,1.33,103.74,1.34)
    monkeypatch.setattr(mail,'trial_scope',lambda: dict(bbox=bbox,boundary_sha256='0'*64))
    now = datetime.now(timezone.utc)
    plan = mail.projection(now,'fixture',remaining_only=True)
    assert plan['queries'] == [mail.query('contact:email',bbox)]
    assert (plan['requests'],plan['rows_per_call'],plan['bytes_per_call']) == (1,10,65536)
    with closing(sqlite3.connect(':memory:')) as db:
        db.row_factory = sqlite3.Row
        db.executescript("""
          CREATE TABLE worker_runs(id,status,external_pending,authorization_id);
          CREATE TABLE worker_authorizations(id,revoked,grant_json);
          CREATE TABLE provider_usage(id,run_id,provider,operation,status);
          CREATE TABLE worker_steps(run_id,step_key,checkpoint_json);
          INSERT INTO worker_runs VALUES('orig','failed',0,'sg_osm_mail_01');
          INSERT INTO worker_authorizations VALUES ('sg_osm_mail_01',0,'{"license_version":"original"}');
          INSERT INTO provider_usage VALUES(11,'orig','osm','sg_mail_email','http_error');
          INSERT INTO worker_steps VALUES('orig','mail-response:11','{"http_status":502,"usage_id":11,"execution_id":"orig","body_state":"not_captured"}');
        """)
        mail.check_remaining(db,'orig','original')
        for sql in ["UPDATE worker_authorizations SET revoked=1", "UPDATE worker_runs SET external_pending=1",
                    "UPDATE provider_usage SET status='UNKNOWN'",
                    "INSERT INTO provider_usage VALUES(12,'orig','osm','sg_mail_contact_email','reserved')"]:
            db.execute(sql)
            with pytest.raises(WorkerError):
                mail.check_remaining(db,'orig','original')
            db.rollback()


@pytest.fixture
def footer_case(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/'scripts'))
    import dev_sg_overture_review as host
    import dev_sg_contact_access as cli
    from contextlib import nullcontext
    from verdantrock_leads.management.contracts import EmployeeWrite
    from verdantrock_leads.management.service import ManagementService
    from verdantrock_leads.worker import overture_range as ranges, sg_contact_footer as footer
    from verdantrock_leads.worker.contracts import OvertureRangeAuthorization, task_hash

    service = ManagementService.create(tmp_path/'management.sqlite3',isolated_root=tmp_path)
    employee = service.bootstrap_employee(EmployeeWrite(issuer='https://fixture.invalid',subject='local-test',
        display_name='Fixture Owner',role='admin',countries=['SG']))
    owner = SimpleNamespace(service=service,directory=tmp_path,require_existing=lambda _:employee,
                            _current=lambda _:employee,_reusable=lambda *_:True)
    start = datetime(2026,12,1,1,tzinfo=timezone.utc)
    scope = host._scope(host.SINGAPORE_ASSET,start)
    actor = employee['id']
    authority = str(uuid4())
    op = str(footer.OPERATION)
    run_id = host.stable_id(host.PREFIX,authority,op,'execution')
    auth = host.PREFIX+op
    permission = host._permission(scope,actor).model_dump(mode='json')
    decision = host.RangeDecision(operation_id=op,owner_id=actor,worker_authority=authority,
        target=tmp_path/'leads.sqlite3',scope=scope,permission_sha256=host.fingerprint(permission),
        contact_footer_etag='"fixture-etag"',limits=host.OvertureRangeLimits(
            max_requests=10,max_records=1,max_bytes=1636000),places_limits=host.PlacesLimits(max_records=1),
        source_daily_requests=24,max_range_bytes=262144,allow_structural_footer_receive=True,
        issued_at=start,valid_until=start+timedelta(minutes=5),
        excluded_footer_statistics='transient_structure_only',unreviewed_footer_metadata='transient_ignore')
    version = host.fingerprint(decision.review_payload())
    spec = ranges.TaskSpec(provider='overture',handler='provider',limits=decision.limits,
        scope=dict(country_code='SG',region='Singapore',industries=ranges.INDUSTRIES,
                   purposes=['place_discovery'],providers=['overture']),
        schedule=ranges.DailySchedule(anchor_date=start.date()),timeout_seconds=300,overture_scope_sha256=version)
    grant = OvertureRangeAuthorization(authorization_id=auth,authority_id=authority,synthetic=False,
        scope_hash=task_hash(spec),valid_from=start,valid_until=decision.valid_until,
        minimum_interval_seconds=2,maximum_requests=10,maximum_requests_per_run=10,maximum_requests_per_day=24,
        license_version=version,pinned_version=scope.scope_hash,actor=actor,reference=scope.source_authorization_reference)
    with closing(sqlite3.connect(':memory:')) as db:
        db.row_factory=sqlite3.Row
        db.executescript("""
          CREATE TABLE worker_runs(id,authorization_id,status,external_pending,receipt_json,ended_at,
            lease_token,lease_until,spec_json,scope_hash,source_version,started_at,trigger_kind);
          CREATE TABLE worker_authorizations(id,grant_json,revoked);
          CREATE TABLE provider_usage(id,run_id,provider,operation,status,cost_microusd,scheduled_at,created_at);
          CREATE TABLE worker_steps(run_id,step_key,checkpoint_json);
        """)
        db.execute("INSERT INTO worker_authorizations VALUES(?,?,0)",(auth,grant.model_dump_json()))
        receipt = dict(execution_id=run_id,authorization_id=auth,scope_hash=grant.scope_hash,
                       actual_requests=4,synthetic=False,processed_records=0)
        db.execute("INSERT INTO worker_runs VALUES(?,?,'needs_reconciliation',1,?,?,NULL,NULL,?,?,?,?, 'manual')",
            (run_id,auth,json.dumps(receipt),(start+timedelta(seconds=20)).isoformat(),
             spec.model_dump_json(),grant.scope_hash,scope.scope_hash,start.isoformat()))

        def step(key, value):
            db.execute('INSERT INTO worker_steps VALUES(?,?,?)',(run_id,key,json.dumps(value)))
        step('places-etag',dict(etag='"fixture-etag"'))
        step('places-run-rejection',dict(code='unsafe_resume'))
        for i,interval in enumerate([None,[0,3],[732082165,732082172],[730446177,730708320]],1):
            when = start+timedelta(seconds=2*i)
            operation = 'overture_places_head' if i==1 else 'overture_places_range'
            status = 'UNKNOWN' if i==4 else 'ok'
            db.execute("INSERT INTO provider_usage VALUES(?,?,'overture',?,?,0,?,?)",
                       (i,run_id,operation,status,when.timestamp(),when.isoformat()))
            call = dict(usage_id=i,operation=operation,status=status,credit=[0,4,8,262144][i-1],
                        requested_range=interval,received=[0,4,8,0][i-1],http_status=[200,206,206,None][i-1],
                        url_key=sha256(scope.official_url.encode()).hexdigest())
            if i==4:
                call['network_diagnostic']=dict(category='connection_reset',http_response_received=False)
            step(f'places-receive:{i}',call)
        worker = SimpleNamespace(store=SimpleNamespace(connect=lambda:nullcontext(db)),authority_id=authority,
                                 clock=lambda:start+timedelta(seconds=21))
        prior = dict(id=run_id,authorization_id=auth)
        def review():
            return host._close_footer_review(owner,{},worker,uuid4(),prior,
                lambda *_:pytest.fail('unknown bytes must not enter settlement'))
        def sign():
            cli.sign(owner,employee,{},'sg_contacts_footer_once',host.DECISION_ACTION,footer.OPERATION,
                     dict(execution=decision.review_payload(),permission=permission))
        yield SimpleNamespace(db=db,decision=decision,permission=permission,sign=sign,review=review,
                              owner=owner,auth=auth,worker=worker,host=host)


def test_contact_receipt_review_is_idempotent_and_unknown(footer_case):
    case=footer_case
    case.sign()
    changes=case.db.total_changes
    first=case.review()
    assert first == case.review()
    assert first['state']=='needs_reconciliation' and first['unknown_usage_id']==4
    assert first['entity_bytes']==12 and first['transfer_bytes'] is None
    assert case.db.total_changes==changes
    assert case.db.execute('SELECT external_pending FROM worker_runs').fetchone()[0]==1
    assert case.db.execute('SELECT status FROM provider_usage WHERE id=4').fetchone()[0]=='UNKNOWN'


@pytest.mark.parametrize('fault',['asset','fields','range','purpose','expired','revoked','budget','etag','url'])
def test_contact_review_refuses_mismatched_evidence(footer_case,fault):
    case=footer_case
    db=case.db
    if fault=='asset':
        case.decision.scope.expected_size += 1
    if fault=='fields':
        case.permission['grant']['fields'].append('email')
        case.decision.permission_sha256=case.host.fingerprint(case.permission)
    if fault=='budget':
        case.decision.limits.max_bytes += 1
    case.sign()
    if fault=='range':
        db.execute("UPDATE worker_steps SET checkpoint_json=json_set(checkpoint_json,'$.requested_range[0]',10) WHERE step_key='places-receive:4'")
    if fault=='purpose':
        db.execute("UPDATE worker_runs SET spec_json=json_set(spec_json,'$.scope.purposes[0]','contact_evidence')")
    if fault=='expired':
        db.execute("UPDATE provider_usage SET scheduled_at=scheduled_at+300 WHERE id=4")
    if fault=='revoked':
        db.execute("UPDATE worker_authorizations SET revoked=1")
    if fault=='etag':
        db.execute("UPDATE worker_steps SET checkpoint_json='{}' WHERE step_key='places-etag'")
    if fault=='url':
        db.execute("UPDATE worker_steps SET checkpoint_json=json_set(checkpoint_json,'$.url_key','other') WHERE step_key='places-receive:4'")
    with pytest.raises(WorkerError,match='authorization_scope|authorization_expired|authorization_revoked|unsafe_resume'):
        case.review()


def test_expired_contact_grant_is_read_only(footer_case):
    case=footer_case
    case.sign()
    case.worker.clock=lambda:case.decision.valid_until
    changes=case.db.total_changes
    result=case.review()
    assert result['error']=='authorization_expired' and result['settlement']=='pending'
    assert result['outcome']=='UNKNOWN' and result['transfer_bytes'] is None
    assert case.db.total_changes==changes


def test_unrelated_authorization_cannot_use_special_review(footer_case):
    from verdantrock_leads.worker.overture_range import verified_range_history
    case=footer_case
    case.sign()
    with case.owner.service.connect() as con:
        assert verified_range_history(con,case.owner.service,case.auth)==case.decision
        with pytest.raises(WorkerError, match='authorization_missing'):
            verified_range_history(con,case.owner.service,case.host.PREFIX+str(uuid4()))
        with pytest.raises(WorkerError, match='authorization_scope'):
            verified_range_history(con,case.owner.service,str(case.decision.operation_id))


def test_contact_missing_audit_rejected(footer_case):
    case=footer_case
    case.sign()
    with case.owner.service.connect(True) as con:
        con.execute("UPDATE audit SET result='invalid' WHERE action=?",(case.host.DECISION_ACTION,))
    with pytest.raises(WorkerError,match='authorization_scope'):
        case.review()


def test_single_slot_grant_cannot_use_two_requests():
    now=datetime.now(timezone.utc)
    with pytest.raises(ValueError,match='osm_email_scope_required'):
        mail.OsmEmailAuthorization(authorization_id='sg_osm_contact_only_01',authority_id='fixture',
            scope_hash='f'*64,valid_from=now,valid_until=now+timedelta(minutes=4),
            minimum_interval_seconds=5,license_version='fixture',actor='fixture',
            reference='isolated offline fixture',maximum_requests=2,maximum_requests_per_run=2)
