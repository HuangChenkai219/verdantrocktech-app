"""One directed BCA lookup through the normal Worker and UsageLedger."""

from dataclasses import asdict
from datetime import datetime, timedelta
import json
from uuid import UUID

import requests
from pydantic import Field, model_validator

from ..api.auth import ApiError, Principal
from ..b2b_sources.models import SafeModel
from ..lead_collection.contracts import fingerprint, stable_id
from ..lead_collection.sg_bca import (
    DATASET_ID, FIELDS, MAXIMUM_RECORDS, MAXIMUM_RESPONSE_BYTES, DirectoryProjectionError, request_plan, validate_response,
)
from ..multi_source.types import ProviderError
from ..response_diagnostics import ResponseFingerprint, ResponseRejection
from .contracts import BcaLookupAuthorization, SG_BCA_PROVIDER, TaskSpec, WorkerError, task_hash
from .runtime import ResultEnvelope
from .service import stamp


MODE = 'sg_bca_directory_lookup_v1'
PARSER_VERSION = 'sg_bca_directory_projection.v5'
PREFIX = 'sg_bca_once_'
OPERATION = 'bca_directory_lookup'
DECISION_KIND = 'sg_bca_lookup_decision'
DECISION_ACTION = 'sg_bca_lookup_review'
LICENCE = 'https://data.gov.sg/open-data-licence'
SOURCE = f'https://data.gov.sg/datasets/{DATASET_ID}/view'
CATALOGUE_THROUGH = '2026-01-12'
EVIDENCE_KIND = 'sg_bca_directory_evidence'
EVIDENCE_ACTION = 'sg_bca_retain_evidence'
REJECTION_STAGES = {
    'bca_response_limit': 'transport',
    'bca_invalid_response': 'schema',
    'bca_descriptor_id_invalid': 'projection',
    'bca_descriptor_duplicate': 'projection',
    'bca_descriptor_scope': 'projection',
    'bca_row_scope': 'projection',
    'bca_row_system_id': 'projection',
    'bca_response_scope': 'projection',
    'bca_filter_encoding': 'projection',
    'bca_filter_mismatch': 'projection',
    'bca_workhead_mismatch': 'projection',
    'bca_record_format': 'content',
    'bca_duplicate_record': 'content',
}


def lookup_execution_id(authority, operation):
    return stable_id(MODE, authority, str(operation), 'execution')


def verified_directory_evidence(con, management, row):
    """Bind the retained observation to its immutable Owner command and receipt."""
    if not row or row['revision'] != 0:
        return None
    value = management._row(row)['value']
    operation = row['natural_key']
    command = con.execute('SELECT digest,result FROM commands WHERE actor=? AND operation_id=?',
                          (row['owner'], operation)).fetchone()
    if (not command or not isinstance(value, dict) or value.get('execution_id') != operation
            or not isinstance(value.get('rows'), list)):
        return None
    expected = dict(id=row['id'], observations=len(value['rows']), execution_id=operation,
                    evidence_sha256=fingerprint(value))
    if (command['digest'] != fingerprint(dict(action=EVIDENCE_ACTION, target=None, payload=value, revision=None))
            or json.loads(command['result']) != expected
            or not con.execute("SELECT 1 FROM audit WHERE actor=? AND target=? AND action=? AND result='success'",
                               (row['owner'], row['id'], EVIDENCE_ACTION)).fetchone()):
        return None
    return value


class BcaLookupDecision(SafeModel):
    operation_id: UUID
    owner_id: UUID = Field(repr=False)
    worker_authority: str
    uen: str = Field(repr=False)
    evidence_enterprise: UUID | None = None
    evidence_candidate_id: UUID | None = Field(default=None, repr=False)
    issued_at: datetime
    valid_until: datetime
    synthetic: bool

    @model_validator(mode='after')
    def scoped_lookup(self):
        request_plan(self.uen)
        if (self.issued_at.utcoffset() is None or self.valid_until.utcoffset() is None
                or not timedelta(seconds=1) <= self.valid_until - self.issued_at <= timedelta(minutes=15)):
            raise ValueError('invalid_bca_lookup_validity')
        if (self.evidence_candidate_id is not None and self.evidence_enterprise is None
                or self.evidence_enterprise is not None and (self.synthetic or str(self.evidence_enterprise)
                != stable_id('registered_entity', 'SG-ACRA', self.uen))):
            raise ValueError('bca_invalid_evidence_subject')
        return self

    def review_payload(self):
        retains = self.evidence_enterprise is not None
        return dict(decision=self.model_dump(mode='json', exclude_none=True), usage=dict(provider=SG_BCA_PROVIDER,
            dataset=DATASET_ID, licence=LICENCE, country='SG', fields=list(FIELDS),
            purpose='contractor_directory_local_history' if retains else 'contractor_directory_unretained_evidence',
            query=request_plan(self.uen), maximum_cost_microusd=0, retains_directory_rows=retains,
            crm_storage=False, csv_export=False))


class NativeBcaApproval:
    """Verify the existing Manager's persisted scoped Owner decision every time."""

    def __init__(self, owner, connection):
        from dev_local_owner import DevLocalOwner

        if type(owner) is not DevLocalOwner:
            raise WorkerError('authorization_scope')
        self.owner, self.connection = owner, connection

    def _verify_locked(self, con, decision, service):
        from .collection_live import _verified_decision

        if decision.synthetic or service.path != self.owner.directory / 'worker.sqlite3':
            raise WorkerError('authorization_scope')
        payload, actor = _verified_decision(con, self.owner.service, DECISION_KIND,
                                           str(decision.operation_id), DECISION_ACTION)
        employee = self.owner._current(con)
        if (not employee or employee['id'] != actor or str(decision.owner_id) != actor
                or 'SG' not in employee['value']['countries'] or payload != decision.review_payload()
                or not self.owner._reusable(con, employee, self.connection, service.clock())):
            raise WorkerError('authorization_scope')
        return employee

    def __call__(self, decision, service):
        with self.owner.service.connect() as con:
            self._verify_locked(con, decision, service)
        return True

    def require_evidence_subject(self, decision):
        from dev_sg_bca_review import _accepted_local_uen, _candidate_local_uen

        try:
            subject = (_candidate_local_uen(self.connection, decision.evidence_candidate_id)
                       if decision.evidence_candidate_id is not None else _accepted_local_uen(self.connection))
        except ApiError as error:
            raise WorkerError('authorization_scope') from error
        if subject != decision.uen:
            raise WorkerError('authorization_scope')

    def retain(self, decision, context, response, page):
        """Record lawful projections with the original Owner and exact settled request."""
        service = context.service
        if (decision.evidence_enterprise is None or response.execution_id != context.execution_id
                or response.body_state != 'complete' or response.parser_version != PARSER_VERSION
                or any(record.uen_no != decision.uen for record in page.records)):
            raise WorkerError('authorization_scope')
        self.require_evidence_subject(decision)
        context.check()
        identity = context.execution_id
        with service.store.connect() as con:
            ticket = con.execute("""SELECT u.created_at FROM provider_usage u JOIN worker_steps s
                ON s.run_id=u.run_id AND s.step_key='request:' || u.id WHERE u.id=? AND u.run_id=?
                AND u.status='ok' AND u.provider=? AND s.result_count=?""",
                (response.usage_id, identity, SG_BCA_PROVIDER, len(page.records))).fetchone()
            if ticket is None:
                raise WorkerError('unsafe_resume')
        evidence = dict(version=1, enterprise_id=str(decision.evidence_enterprise), execution_id=identity,
            authorization_operation_id=str(decision.operation_id), fingerprint=response.model_dump(mode='json'),
            source=dict(dataset_id=DATASET_ID, url=SOURCE, licence=LICENCE, catalogue_through=CATALOGUE_THROUGH,
                        version_binding='catalogue_date_unpinned', accessed_at=ticket['created_at']),
            rows=[dict(asdict(record), expiry_date=record.expiry_date.isoformat()) for record in page.records],
            possibly_truncated=page.possibly_truncated, descriptor_projection_verified=page.descriptor_projection_verified,
            current_eligibility_attested=False,
            business_activity_attested=False)
        if decision.evidence_candidate_id is not None:
            evidence['candidate_id'] = str(decision.evidence_candidate_id)
        with self.owner.service.connect() as con:
            employee = self._verify_locked(con, decision, service)
        principal = Principal(employee_id=employee['id'], role='admin', countries=employee['value']['countries'])

        def save(con, _):
            self._verify_locked(con, decision, service)
            for event in ('UPDATE', 'DELETE'):
                con.execute(f"""CREATE TRIGGER IF NOT EXISTS sg_bca_evidence_no_{event.lower()} BEFORE {event} ON objects
                    WHEN OLD.kind='{EVIDENCE_KIND}' BEGIN SELECT RAISE(ABORT,'immutable BCA evidence'); END""")
            row = self.owner.service._insert(con, EVIDENCE_KIND, employee['id'], evidence, identity)
            return dict(id=row['id'], observations=len(page.records), execution_id=identity,
                        evidence_sha256=fingerprint(evidence))

        self.owner.service._command(principal, identity, None, EVIDENCE_ACTION, None, evidence, save, admin=True)


class BcaLookupRegistry:
    def __init__(self, adapter):
        self.adapter = adapter

    def validate(self, spec, path):
        from .sg_bca_bulk import BulkLookup
        from .sg_bca_leads import Page
        if type(self.adapter) not in (BcaLookup, BulkLookup, Page) or spec != self.adapter.spec or path != self.adapter.worker_path:
            raise WorkerError('authorization_scope')


class ResponseTooLarge(Exception):
    def __init__(self, status, media):
        self.status, self.media = status, media


def _get(context, plan):
    with requests.Session() as session:
        session.trust_env = False
        with session.get(plan['endpoint'], params=plan['parameters'], headers={'Accept':'application/json',
                         'Accept-Encoding':'identity'}, allow_redirects=False, stream=True, timeout=(5, 8)) as response:
            status, media = response.status_code, response.headers.get('Content-Type')
            if status != 200:
                return status, media, None
            if response.headers.get('Content-Encoding', 'identity').strip().lower() != 'identity':
                return status, media, None
            body = bytearray()
            for chunk in response.iter_content(16384):
                context.check()
                if len(body) + len(chunk) > MAXIMUM_RESPONSE_BYTES:
                    raise ResponseTooLarge(status, media)
                body.extend(chunk)
            return status, media, bytes(body)


class BcaLookup:
    requires_directed_execution = True
    operations = frozenset({OPERATION})
    operation = OPERATION
    parser_version = PARSER_VERSION
    summary = None
    interval = 13
    page_size = MAXIMUM_RECORDS
    industry = 'contractor_directory'

    def __init__(self, service, decision, verify, fixture_transport):
        self.decision = decision = BcaLookupDecision.model_validate(decision.model_dump())
        if (service.collection_only or decision.worker_authority != service.authority_id
                or decision.synthetic != (fixture_transport is not None)
                or not decision.synthetic and type(verify) is not NativeBcaApproval):
            raise WorkerError('authorization_scope')
        self.worker_path, self.verify_approval, self.transport = service.path, verify, fixture_transport or _get
        self._configure(service, decision, fingerprint(decision.review_payload()), ['registry_identity'],
                        'Attended BCA directory observation')

    def _configure(self, service, decision, permission, purposes, reference):
        self.plan = stable_id(MODE, service.authority_id, str(decision.operation_id), 'plan')
        self.execution = lookup_execution_id(service.authority_id, decision.operation_id)
        self.permission_version = permission
        self.spec = TaskSpec.model_validate(dict(provider=SG_BCA_PROVIDER, handler='provider', timeout_seconds=30,
            scope=dict(country_code='SG', region='Singapore', industries=[self.industry],
                       purposes=purposes, providers=[SG_BCA_PROVIDER]),
            schedule=dict(anchor_date=decision.issued_at.date()), bca_scope_sha256=self.permission_version,
            limits=dict(max_requests=1, max_records=self.page_size, max_bytes=MAXIMUM_RESPONSE_BYTES, max_cost_usd=0)))
        self.grant = BcaLookupAuthorization(authorization_id=PREFIX + str(decision.operation_id),
            authority_id=service.authority_id, scope_hash=task_hash(self.spec), actor=str(decision.owner_id),
            valid_from=decision.issued_at, valid_until=decision.valid_until, minimum_interval_seconds=self.interval,
            version_policy='pinned', pinned_version=self.permission_version, synthetic=decision.synthetic,
            license_version=self.permission_version, reference=reference)

    def query(self):
        return request_plan(self.decision.uen)

    def decode(self, body):
        return validate_response(body, uen=self.decision.uen)

    def verify(self, service):
        if not self.decision.issued_at <= service.clock() < self.decision.valid_until:
            raise WorkerError('authorization_expired')
        valid = (self.verify_approval(self.decision) if self.decision.synthetic else
                 self.verify_approval(self.decision, service))
        if valid is not True:
            raise WorkerError('authorization_scope')

    def verify_run(self, service, run, grant):
        if (run['id'] != self.execution or run['plan_id'] != self.plan or run['trigger_kind'] != 'manual'
                or run['occurrence_key'] != 'manual:' + str(self.decision.operation_id) or grant != self.grant):
            raise WorkerError('authorization_scope')
        self.verify(service)

    def execute(self, context):
        service, identity, token = context.service, context.execution_id, context.token
        context.lock_version(self.permission_version)
        with service.store.connect() as con:
            if con.execute('SELECT 1 FROM provider_usage WHERE run_id=?', (identity,)).fetchone():
                raise WorkerError('unsafe_resume')
        if self.decision.evidence_candidate_id is not None:
            self.verify_approval.require_evidence_subject(self.decision)
        ledger = service.ledger(identity, token)
        limits = service.request_limits(identity).model_copy(update={'min_interval_seconds':self.interval})
        try:
            usage = ledger.reserve(SG_BCA_PROVIDER, identity, self.operation, 'public_datastore_get', 0, limits)
        except ProviderError as error:
            raise WorkerError('rate_limit_busy' if error.code == 'rate_limit_busy' else 'request_budget') from None
        context.delay(ledger.wait_seconds(usage))
        with service.store.queue_write('request') as con:
            run = service._checked(con, identity, token)
            if context.stop.is_set() or run['cancel_requested'] or run['pause_requested']:
                raise WorkerError('unsafe_resume')
            con.execute("INSERT INTO worker_steps VALUES (?,?,'{}',0)", (identity, f'bca-send:{usage}'))

        count, partial, outcome, failure, rejection, structure = 0, False, 'ok', None, None, None
        try:
            status, media, body = self.transport(context, self.query())
            state = 'complete' if body is not None else 'not_captured'
            if status != 200:
                outcome, failure = 'http_error', 'api_http_error'
            elif media is None or media.partition(';')[0].strip().lower() != 'application/json' or body is None:
                outcome, failure = 'format_error', 'response_format'
        except ResponseTooLarge as error:
            status, media, body, state = error.status, error.media, None, 'too_large'
            outcome, failure = 'response_limit', 'response_limit'
        except (requests.RequestException, TimeoutError, WorkerError):
            self._record(context, usage, 'UNKNOWN', None, ResponseRejection(stage='transport', code='response_read'))
            raise WorkerError('unsafe_resume') from None
        received = ResponseFingerprint.from_body(execution_id=identity, usage_id=usage, format='json',
            parser_version=self.parser_version, http_status=status, content_type=media, body=body, body_state=state)
        with service.store.queue_write('request') as con:
            service._leased_run(con, identity, token)
            con.execute('INSERT INTO worker_steps VALUES (?,?,?,0)',
                        (identity, f'bca-response:{usage}', received.model_dump_json()))
        if failure is None:
            try:
                page = self.decode(body)
                count, partial = len(page.records), page.possibly_truncated
            except ValueError as error:
                outcome, failure = 'format_error', 'response_format'
                code = error.args[0] if (len(error.args) == 1 and type(error.args[0]) is str
                                        and error.args[0] in REJECTION_STAGES) else failure
                rejection = ResponseRejection(stage=REJECTION_STAGES.get(code, 'schema'), code=code)
                if type(error) is DirectoryProjectionError:
                    structure = error.structure
        if failure and rejection is None:
            rejection = ResponseRejection(stage='transport', code=failure)
        self._record(context, usage, outcome, count, rejection, structure=structure)
        if failure:
            raise WorkerError(failure)
        if self.decision.evidence_enterprise is not None:
            try:
                self.verify_approval.retain(self.decision, context, received, page)
            except ApiError as error:
                raise WorkerError('authorization_scope' if error.status in {401, 403, 409} else 'handler_failed') from None
        return ResultEnvelope('partial' if partial else 'completed', count, synthetic=self.decision.synthetic)

    def _record(self, context, usage, outcome, count, rejection, *, structure=None):
        service, identity, token = context.service, context.execution_id, context.token
        with service.store.queue_write('request') as con:
            service._leased_run(con, identity, token)
            if rejection:
                con.execute('INSERT INTO worker_steps VALUES (?,?,?,0)',
                            (identity, f'bca-rejection:{usage}', rejection.model_dump_json()))
            if structure is not None:
                con.execute('INSERT INTO worker_steps VALUES (?,?,?,0)',
                            (identity, f'bca-structure:{usage}', json.dumps(structure, sort_keys=True)))
            if outcome == 'ok' and self.summary is not None:
                service._checked(con, identity, token)
                con.execute('INSERT INTO worker_steps VALUES (?,?,?,0)',
                            (identity, f'bca-summary:{usage}', json.dumps(self.summary, sort_keys=True)))
            con.execute('UPDATE provider_usage SET status=? WHERE id=? AND run_id=?', (outcome, usage, identity))
        if outcome != 'UNKNOWN':
            service.acknowledge_request(identity, token, usage, {'observed_count': count}, count, settled_status=outcome)


def require_lookup_available(service, con, *, execution=None):
    if service._governed(con) or con.execute('''SELECT 1 FROM worker_runs
            WHERE json_extract(spec_json,'$.provider')=? AND
            (id=? OR status IN ('queued','running','needs_reconciliation') OR external_pending=1)''',
            (SG_BCA_PROVIDER, execution)).fetchone():
        raise WorkerError('unsafe_resume')
    service._emergency_gate(con, SG_BCA_PROVIDER)


def stage_lookup(service, decision, verify, *, fixture_transport=None):
    """Stage a disabled one-use task, without creating or expanding source rights."""
    adapter = BcaLookup(service, decision, verify, fixture_transport)
    return _stage(service, adapter)


def _stage(service, adapter):
    decision = adapter.decision
    with service.store.queue_write('collection') as con:
        adapter.verify(service)
        require_lookup_available(service, con, execution=adapter.execution)
        service._insert_plan(con, adapter.spec, False, identity=adapter.plan)
        con.execute('INSERT INTO worker_authorizations (id,grant_json) VALUES (?,?)',
                    (adapter.grant.authorization_id, adapter.grant.model_dump_json()))
        con.execute('''INSERT INTO worker_runs(id,plan_id,occurrence_key,trigger_kind,spec_json,scope_hash,
            authorization_id,status,created_at) VALUES (?,?,?,?,?,?,?,?,?)''',
            (adapter.execution, adapter.plan, 'manual:' + str(decision.operation_id), 'manual', adapter.spec.model_dump_json(),
             adapter.grant.scope_hash, adapter.grant.authorization_id, 'queued', stamp(service.clock())))
        service._event(con, adapter.execution, 'queued')
    service.provider_registry = BcaLookupRegistry(adapter)
    return adapter.execution
