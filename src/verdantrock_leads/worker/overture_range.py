"""Directed Singapore Places receive path on the existing Worker and request ledger."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Literal
from uuid import UUID

from pydantic import Field

from ..b2b_sources.models import SafeModel
from ..lead_collection.contracts import CollectionScope, fingerprint, stable_id
from ..lead_collection.errors import LeadError
from ..lead_collection.sg_overture import (
    PlacesLimits, PlacesSchemaError, RegionalPlacesRangeScope, _require_permission, import_sg_controlled_ranges,
)
from ..multi_source.overture_controlled import TrialError
from ..multi_source.overture_controlled.http import ControlledHTTP
from ..multi_source.config import Limits
from ..multi_source.types import ProviderError
from ..response_diagnostics import ResponseRejection
from .contracts import (CONTACT_FOOTER_OPERATION, DailySchedule, OvertureRangeAuthorization,
                        OvertureRangeLimits, TaskSpec, WorkerError, task_hash)
from .runtime import ExecutionContext, ResultEnvelope
from .service import stamp
from .store import protect


PREFIX = 'sg_overture_range_'
OPERATION = 'overture_places_range'
HEAD_OPERATION = 'overture_places_head'
STEP_PREFIX = 'places-receive:'
INDUSTRIES = ['ready_mix_concrete', 'precast_concrete', 'concrete_products', 'cement']
DECISION_KIND = 'sg_overture_range_decision'
CONTACT_DECISION_KIND = 'sg_contacts_footer_once'
DECISION_ACTION = 'sg_overture_range_review'


class _OvertureFullAssetRequestLimits(Limits):
    """Ledger limits for a single, verified V3 Overture asset approval only."""

    max_requests_per_run: int = Field(ge=3, le=224)
    max_requests_per_day: int = Field(ge=3, le=256)


class OvertureSealedPlan(SafeModel):
    """The earlier approved asset, verified footer and complete set of planned groups."""

    scope_sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    footer_sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    row_groups: tuple[int, ...] = Field(min_length=1,max_length=4096)
    blocked_ranges: tuple[tuple[int,int], ...] = Field(default=(),max_length=224)


class RangeDecision(SafeModel):
    """Exact review payload. The host verifies its immutable Owner decision on use."""

    operation_id: UUID
    owner_id: UUID
    worker_authority: str
    target: Path
    scope: RegionalPlacesRangeScope
    permission_sha256: str
    limits: OvertureRangeLimits
    places_limits: PlacesLimits
    source_daily_requests: int
    max_range_bytes: int
    # A Parquet footer may include statistics for excluded columns. This permits
    # transient inspection, never persistence of the footer or those values.
    allow_structural_footer_receive: Literal[True]
    issued_at: datetime
    valid_until: datetime
    excluded_footer_statistics: Literal['transient_structure_only'] | None = None
    unreviewed_footer_metadata: Literal['transient_ignore'] | None = None
    compact_projection: Literal['arrow_dictionary'] | None = None
    resume_execution_id: UUID | None = None
    commit_complete_groups: Literal[True] | None = None
    transport_policy: Literal['overture_resume_transport_v1'] | None = None
    sealed_plan: OvertureSealedPlan | None = None
    batch_group_index: int | None = Field(default=None, ge=0)
    contact_footer_etag: str | None = Field(default=None, pattern=r'^"[A-Za-z0-9-]{1,100}"$')

    def review_payload(self):
        # Earlier decisions retain their exact signed payload and scope hash.
        exclude = {field for field in ('excluded_footer_statistics', 'unreviewed_footer_metadata', 'compact_projection',
                                       'resume_execution_id', 'commit_complete_groups','transport_policy','sealed_plan',
                                       'batch_group_index','contact_footer_etag')
                   if getattr(self, field) is None}
        return self.model_dump(mode='json', exclude=exclude)


def verified_range_history(con, management, authorization_id):
    """Resolve a signed historical decision only. Never issue a new execution grant."""
    from .collection_live import _verified_decision

    if not authorization_id.startswith(PREFIX):
        raise WorkerError('authorization_scope')
    operation = authorization_id.removeprefix(PREFIX)
    contact = operation == CONTACT_FOOTER_OPERATION
    if contact:
        value, actor = _verified_decision(con, management, CONTACT_DECISION_KIND, operation, DECISION_ACTION)
    else:
        try:
            value, actor = _verified_decision(con, management, DECISION_KIND, operation, DECISION_ACTION)
        except WorkerError as error:
            if error.code != 'authorization_missing':
                raise
            from .overture_batch import previous_dispatch
            value, actor = previous_dispatch(con, management, operation)
    try:
        decision = RangeDecision.model_validate(value['execution'])
        if (decision.scope.synthetic or str(decision.owner_id) != actor
                or str(decision.operation_id) != operation
                or contact != (decision.contact_footer_etag is not None)
                or fingerprint(value['permission']) != decision.permission_sha256):
            raise WorkerError('authorization_scope')
        if contact:
            from .sg_contact_footer import validate_history
            validate_history(decision, value, actor)
    except (KeyError, TypeError, ValueError) as error:
        raise WorkerError('authorization_scope') from error
    return decision


class NativeRangeApproval:
    """Read a persisted native decision from the active DEV_LOCAL Owner authority."""

    def __init__(self, owner, connection):
        from dev_local_owner import DevLocalOwner

        if type(owner) is not DevLocalOwner:
            raise WorkerError('authorization_scope')
        self.owner = owner
        self.connection = connection

    def __call__(self, decision):
        from .collection_live import _verified_decision

        if decision.scope.synthetic or decision.target.parent != self.owner.directory:
            raise WorkerError('authorization_scope')
        with self.owner.service.connect() as con:
            if decision.batch_group_index is not None:
                from .overture_batch import verify_dispatch

                verify_dispatch(self.owner, self.connection, con, decision)
                return
            kind = DECISION_KIND if decision.contact_footer_etag is None else CONTACT_DECISION_KIND
            value, actor = _verified_decision(con, self.owner.service, kind, str(decision.operation_id), DECISION_ACTION)
            employee = self.owner._current(con)
            if (not employee or employee['id'] != actor or actor != str(decision.owner_id)
                    or value.get('execution') != decision.review_payload()
                    or fingerprint(value.get('permission')) != decision.permission_sha256
                    or not self.owner._reusable(con,employee,self.connection,datetime.now(timezone.utc))):
                raise WorkerError('authorization_scope')

    def previous_decision(self, authorization_id):
        with self.owner.service.connect() as con:
            return verified_range_history(con, self.owner.service, authorization_id)


class OvertureRangeRegistry:
    def __init__(self, adapter):
        self.adapter = adapter

    def validate(self, spec, worker_path):
        if worker_path != self.adapter.worker_path or spec != self.adapter.spec:
            raise WorkerError('authorization_scope')


class OvertureRangeProvider:
    requires_directed_execution = True

    def __init__(self, service, app, decision, verify_decision, fixture_transport=None):
        self.app = app
        self.worker_path = service.path
        self.decision = decision = RangeDecision.model_validate(decision.model_dump())
        self.verify_decision = verify_decision
        self.fixture_transport = fixture_transport
        self.scope = decision.scope
        if decision.contact_footer_etag is not None:
            from .sg_contact_footer import validate_decision
            validate_decision(decision)
        profile = decision.limits.profile
        expanded_budget = profile != 'sg_overture_range_v1'
        daily_ceiling = {'sg_overture_range_v1':24, 'sg_overture_range_v2':72, 'sg_overture_range_v3':256}[profile]
        if (decision.issued_at.utcoffset() is None or decision.valid_until.utcoffset() is None
                or not timedelta(seconds=1) <= decision.valid_until-decision.issued_at <= timedelta(minutes=15)
                or decision.worker_authority != service.authority_id or decision.target != app.database
                or not decision.limits.max_requests <= decision.source_daily_requests <= daily_ceiling
                or expanded_budget and decision.compact_projection != 'arrow_dictionary'
                or profile == 'sg_overture_range_v3' and not decision.commit_complete_groups
                or (decision.resume_execution_id or decision.commit_complete_groups) and not expanded_budget
                or (decision.transport_policy or decision.sealed_plan) and (profile != 'sg_overture_range_v3'
                    or not decision.commit_complete_groups or decision.resume_execution_id is not None)
                or decision.sealed_plan is not None and (
                    decision.transport_policy is None
                    or tuple(sorted(set(decision.sealed_plan.row_groups))) != decision.sealed_plan.row_groups
                    or len(set(decision.sealed_plan.blocked_ranges)) != len(decision.sealed_plan.blocked_ranges)
                    or any(not 4 <= start < end < self.scope.expected_size
                           for start,end in decision.sealed_plan.blocked_ranges))
                or decision.batch_group_index is not None and (
                    decision.sealed_plan is None or decision.batch_group_index not in decision.sealed_plan.row_groups)
                or not 1024 <= decision.max_range_bytes <= min(decision.limits.max_bytes, 8*1024**2)
                or decision.places_limits.max_records != decision.limits.max_records
                or self.scope.synthetic != (fixture_transport is not None)
                or not self.scope.synthetic and type(verify_decision) is not NativeRangeApproval):
            raise WorkerError('authorization_scope')
        protect(app.database)
        if (self.worker_path.parent != app.database.parent or not app.database.is_file()
                or app.database.stat().st_nlink != 1 or self.worker_path.stat().st_nlink != 1):
            raise WorkerError('protected_database')
        self.permission_version = fingerprint(decision.review_payload())
        self.plan = stable_id(PREFIX, service.authority_id, str(decision.operation_id), 'plan')
        self.execution = stable_id(PREFIX, service.authority_id, str(decision.operation_id), 'execution')
        self.spec = TaskSpec(provider='overture', handler='provider', limits=decision.limits,
            scope=CollectionScope(country_code='SG', region='Singapore', industries=INDUSTRIES,
                                  purposes=['place_discovery'], providers=['overture']),
            schedule=DailySchedule(anchor_date=decision.issued_at.date()),
            timeout_seconds=min(840,int((decision.valid_until-decision.issued_at).total_seconds())),
            overture_scope_sha256=self.permission_version)
        self.grant = OvertureRangeAuthorization(synthetic=self.scope.synthetic, authority_id=service.authority_id,
            authorization_id=PREFIX+str(decision.operation_id), scope_hash=task_hash(self.spec),
            valid_from=decision.issued_at, valid_until=decision.valid_until, minimum_interval_seconds=2,
            maximum_requests=decision.limits.max_requests, maximum_requests_per_run=decision.limits.max_requests,
            maximum_requests_per_day=decision.source_daily_requests, license_version=self.permission_version,
            pinned_version=self.scope.scope_hash, actor=str(decision.owner_id), reference=self.scope.source_authorization_reference)

    def verify(self, now):
        self.verify_decision(self.decision)
        if not self.decision.issued_at <= now < self.decision.valid_until:
            raise WorkerError('authorization_expired')
        try:
            _require_permission(self.app, self.scope)
        except LeadError:
            raise WorkerError('source_rights') from None
        if fingerprint(self.app.overture.permission.model_dump(mode='json')) != self.decision.permission_sha256:
            raise WorkerError('source_rights')
        if ((self.decision.excluded_footer_statistics or self.decision.unreviewed_footer_metadata)
                and not self.app.overture.permission.regional_profile):
            raise WorkerError('source_rights')

    def verify_run(self, service, run, grant):
        self.verify(service.clock())
        if (run['id'] != self.execution or run['plan_id'] != self.plan or run['trigger_kind'] != 'manual'
                or grant != self.grant):
            raise WorkerError('authorization_scope')

    def execute(self, context):
        context.lock_version(self.scope.scope_hash)
        campaign = WorkerRangeCampaign(context, self)
        transport = ControlledHTTP._for_worker(campaign)
        try:
            scope = self.scope
            if scope.etag is None:
                etag = transport.pinned_asset_etag(scope.official_url,scope.expected_size)
                scope = scope.model_copy(update={'etag':etag})
            if self.decision.contact_footer_etag is not None:
                from .sg_contact_footer import inspect_footer
                self.contact_summary = inspect_footer(transport, scope, self.decision.contact_footer_etag)
                result = dict(processed_records=0, network_requests=9, statistics={})
            else:
                campaign.load_group_checkpoint(scope.scope_hash)
                result = import_sg_controlled_ranges(self.app, transport, scope, limits=self.decision.places_limits)
            result['head_requests'] = int(self.scope.etag is None)
            result['network_requests'] += int(not self.scope.synthetic and self.scope.etag is None)
        except TrialError as error:
            code = {'needs_reconciliation':'unsafe_resume','byte_limit':'resource_limit','request_limit':'request_budget',
                    'duration_limit':'run_budget',
                    'daily_quota':'request_budget','range_invalid':'overture_range_invalid','asset_changed':'overture_asset_changed',
                    'http_error':'overture_http_error','network_prohibited':'overture_network_prohibited',
                    'row_group_too_large':'resource_limit','scan_limit':'resource_limit','rights_denied':'source_rights'
                    }.get(error.code, 'response_format')
            detail = error.code if error.code in {'row_group_too_large', 'scan_limit', 'byte_limit', 'duration_limit'} else code
            campaign.rejection(detail, stage='transport')
            raise WorkerError(code) from None
        except PlacesSchemaError as error:
            campaign.rejection(error.reason, stage='schema')
            raise WorkerError('source_rights' if error.code == 'rights_denied' else 'response_format') from None
        except LeadError as error:
            code = {'source_version_changed':'source_version_changed','rights_denied':'source_rights',
                    'resource_limit':'resource_limit','invalid_input':'response_format'}.get(error.code,'provider_error')
            stage = 'schema' if code in {'response_format','source_rights'} else 'projection'
            campaign.rejection(code,stage=stage)
            raise WorkerError(code) from None
        finally:
            if not self.scope.synthetic:
                transport.sender.close()
        count = result['processed_records']
        campaign.result(result)
        context.service.commit_step(context.execution_id, context.token, 'places-result', {'observed_count':count}, count)
        if result.get('partial') and not self.decision.commit_complete_groups:
            campaign.save_group_checkpoint(scope.scope_hash, result['statistics']['completed_groups'])
        return ResultEnvelope('partial' if result.get('partial') else 'completed',count,synthetic=self.scope.synthetic)


def stage_range_review(service, app, decision, verify_decision, *, fixture_transport=None):
    """Stage a disabled one-use plan. This boundary cannot grant source rights."""
    adapter = OvertureRangeProvider(service, app, decision, verify_decision, fixture_transport)
    adapter.verify(service.clock())
    if not decision.scope.synthetic:
        # Workers must use the already-bound DEV_LOCAL workspace and normal host.
        from d4_workspaces import base_path
        root = base_path().resolve()
        if (adapter.worker_path.name!='worker.sqlite3' or app.database.name!='leads.sqlite3'
                or not adapter.worker_path.is_relative_to(root)
                or adapter.worker_path.parent!=verify_decision.owner.directory):
            raise WorkerError('protected_database')
    with service.store.queue_write('collection') as con:
        if service.collection_only or service._governed(con):
            raise WorkerError('real_network_disabled')
        service._emergency_gate(con, 'overture')
        existing = con.execute('''SELECT * FROM worker_runs WHERE substr(authorization_id,1,?)=?
                       AND (id=? OR status IN ('queued','running','needs_reconciliation') OR external_pending=1)''',
                       (len(PREFIX),PREFIX,adapter.execution)).fetchall()
        if existing:
            if (len(existing) != 1 or decision.batch_group_index is None
                    or not _untouched_batch_dispatch(con, existing[0], adapter)):
                raise WorkerError('unsafe_resume')
            service.provider_registry = OvertureRangeRegistry(adapter)
            return adapter.execution
        service._insert_plan(con,adapter.spec,False,identity=adapter.plan)
        con.execute('INSERT INTO worker_authorizations(id,grant_json) VALUES(?,?)',
                    (adapter.grant.authorization_id,adapter.grant.model_dump_json()))
        con.execute('''INSERT INTO worker_runs(id,plan_id,occurrence_key,trigger_kind,spec_json,scope_hash,
                       authorization_id,status,created_at) VALUES(?,?,?,?,?,?,?,'queued',?)''',
                    (adapter.execution,adapter.plan,'manual:'+str(decision.operation_id),'manual',adapter.spec.model_dump_json(),
                     task_hash(adapter.spec),adapter.grant.authorization_id,stamp(service.clock())))
        service._event(con,adapter.execution,'queued')
    service.provider_registry = OvertureRangeRegistry(adapter)
    return adapter.execution


def _untouched_batch_dispatch(con, row, adapter):
    if (row['id'] != adapter.execution or row['plan_id'] != adapter.plan or row['trigger_kind'] != 'manual'
            or row['status'] != 'queued' or row['authorization_id'] != adapter.grant.authorization_id
            or row['scope_hash'] != task_hash(adapter.spec) or row['external_pending']
            or row['lease_token'] or row['cancel_requested'] or row['pause_requested']
            or con.execute('SELECT 1 FROM provider_usage WHERE run_id=?',(adapter.execution,)).fetchone()):
        return False
    grant = con.execute('SELECT grant_json FROM worker_authorizations WHERE id=?',
                        (adapter.grant.authorization_id,)).fetchone()
    return (grant is not None and TaskSpec.model_validate_json(row['spec_json']) == adapter.spec
            and OvertureRangeAuthorization.model_validate_json(grant[0]) == adapter.grant)


def recover_batch_dispatch(service, operation, *, expire_queued):
    """Fence one stopped child. Durable request reservations are retained."""
    identity = stable_id(PREFIX,service.authority_id,str(operation),'execution')
    with service.store.queue_write('recover') as con:
        row = con.execute('SELECT * FROM worker_runs WHERE id=?',(identity,)).fetchone()
        if row is None or row['authorization_id']!=PREFIX+str(operation):
            return
        if row['status']=='queued' and expire_queued and not row['external_pending']:
            service._terminal(con,row,'cancelled','authorization_expired',verified_real=True)
        elif row['status']=='running' and (row['lease_until'] or 0)<=service.clock().timestamp():
            pending = row['external_pending'] or con.execute(
                "SELECT 1 FROM provider_usage WHERE run_id=? AND status='reserved'",(identity,)).fetchone()
            if pending:
                service._terminal(con,row,'needs_reconciliation','unsafe_resume',verified_real=True)
            else:
                service._terminal(con,row,'failed','task_timeout',verified_real=True)


class WorkerRangeCampaign:
    """Translate existing range checkpoints into the original Worker ledger transaction."""

    def __init__(self, context, adapter):
        if type(context) is not ExecutionContext or context.service._overture_range_registry().adapter is not adapter:
            raise TrialError('worker_execution_required')
        self.context = context
        self.run_id = context.execution_id
        self.adapter = adapter
        self.approval = adapter.grant
        self.fixture_transport = adapter.fixture_transport
        self.excluded_footer_statistics = adapter.decision.excluded_footer_statistics
        self.unreviewed_footer_metadata = adapter.decision.unreviewed_footer_metadata
        self.compact_projection = adapter.decision.compact_projection
        self.group_budgeting = adapter.decision.limits.profile != 'sg_overture_range_v1'
        self.commit_complete_groups = adapter.decision.commit_complete_groups
        self.transport_policy = adapter.decision.transport_policy
        self.batch_group_index = adapter.decision.batch_group_index
        self.blocked_ranges = frozenset(adapter.decision.sealed_plan.blocked_ranges if adapter.decision.sealed_plan else ())
        self.completed_group_prefix = []
        self.expected_footer_sha256 = None
        self.observed_footer_sha256 = None
        # The transport and RangeFile only use this one per-response bound.
        self.caps = SimpleNamespace(max_response_bytes=adapter.decision.max_range_bytes)
        self.check()

    def check(self):
        self.context.check()
        if self.run_id != self.adapter.execution:
            raise TrialError('worker_execution_required')

    def check_approval(self, grant):
        self.check()
        if grant != self.approval:
            raise TrialError('worker_execution_required')

    def _steps(self, con):
        return con.execute('SELECT step_key,checkpoint_json FROM worker_steps WHERE run_id=?', (self.run_id,)).fetchall()

    def _calls(self, con):
        calls = [json.loads(row[1]) for row in self._steps(con) if row[0].startswith(STEP_PREFIX)]
        return sorted(calls,key=lambda call:call['usage_id'])

    def snapshot(self):
        with self.context.service.store.connect() as con:
            calls = self._calls(con)
            values = dict(self._steps(con))
            footer = json.loads(values['places-footer'])['sha256'] if 'places-footer' in values else None
        scope = self.adapter.scope
        if 'places-etag' in values:
            scope = scope.model_copy(update={'etag':json.loads(values['places-etag'])['etag']})
        return {'state':dict(calls=calls,assets=[scope.transport_asset],release=scope.release,
            regional_scope_sha256=scope.scope_hash, bytes_received=sum(call['received'] for call in calls),
            footer_policy='checkpoint_before_decode',footer_sha256={scope.official_url:footer} if footer else {})}

    def reserve(self, operation, *, url_key, requested_range):
        head = operation=='head' and requested_range is None
        if not head and (operation!='range' or not requested_range):
            raise TrialError('url_denied')
        self.check()
        service = self.context.service
        ledger = service.ledger(self.run_id,self.context.token)
        credit = 0 if head else requested_range[1]-requested_range[0]+1
        ledger_operation = HEAD_OPERATION if head else OPERATION
        decision = self.adapter.decision
        def recorder(con, usage):
            calls = self._calls(con)
            if decision.contact_footer_etag is not None:
                from .sg_contact_footer import check_range
                check_range(len(calls), requested_range)
            if (requested_range is not None and tuple(requested_range) in self.blocked_ranges
                    or any(call['requested_range']==requested_range for call in calls)):
                raise WorkerError('unsafe_resume')
            if credit > self.caps.max_response_bytes or credit+sum(call['credit'] for call in calls)>decision.limits.max_bytes:
                raise TrialError('byte_limit')
            claim = dict(usage_id=usage,operation=ledger_operation,url_key=url_key,requested_range=requested_range,
                         credit=credit,received=0,status='reserved',http_status=None)
            con.execute('INSERT INTO worker_steps VALUES(?,?,?,0)', (self.run_id,STEP_PREFIX+str(usage),json.dumps(claim)))
        ledger.reservation_recorder = recorder
        minimum_interval = 0 if decision.scope.synthetic else 2
        if decision.limits.profile == 'sg_overture_range_v3':
            limits = _OvertureFullAssetRequestLimits(max_requests_per_run=decision.limits.max_requests,
                max_requests_per_day=decision.source_daily_requests, monthly_budget_usd=decision.limits.max_cost_usd,
                timeout_seconds=min(60,self.adapter.spec.timeout_seconds), min_interval_seconds=minimum_interval)
        else:
            limits = service.request_limits(self.run_id).model_copy(update={
                'max_requests_per_day':decision.source_daily_requests,'min_interval_seconds':minimum_interval,
            })
        try:
            usage = ledger.reserve('overture',self.run_id,ledger_operation,'regional_entity_bytes',0,limits)
        except ProviderError as error:
            raise TrialError('request_limit' if error.code=='run_quota' else error.code) from None
        return usage,usage

    def allow_head(self, url, size):
        self.check()
        scope=self.adapter.scope
        return scope.etag is None and url==scope.official_url and size==scope.expected_size

    def _call(self, con, usage):
        row = con.execute('SELECT checkpoint_json FROM worker_steps WHERE run_id=? AND step_key=?',
                          (self.run_id,STEP_PREFIX+str(usage))).fetchone()
        if not row:
            raise TrialError('needs_reconciliation')
        return json.loads(row[0])

    def _save(self, con, call):
        con.execute('UPDATE worker_steps SET checkpoint_json=? WHERE run_id=? AND step_key=?',
                    (json.dumps(call),self.run_id,STEP_PREFIX+str(call['usage_id'])))

    def authorize_send(self, usage, ticket):
        if usage!=ticket:
            raise TrialError('needs_reconciliation')
        self.context.delay(self.context.service.ledger(self.run_id,self.context.token).wait_seconds(ticket))
        with self.context.service.store.queue_write('request') as con:
            row = self.context.service._checked(con,self.run_id,self.context.token)
            call = self._call(con, usage)
            if (not row['external_pending'] or call['status']!='reserved' or row['cancel_requested']
                    or row['pause_requested'] or self.context.stop.is_set()):
                raise TrialError('needs_reconciliation')
            call['status']='sending'
            self._save(con,call)

    def record(self, usage, *, received=0, http_status=None, complete=False, error=None, uncertain=False,
               fingerprint=None, rejection=None):
        service = self.context.service
        with service.store.queue_write('request') as con:
            # Allow recording non-content facts after a right is withdrawn mid-wire,
            # but only while this Worker still owns the original send.
            run = service._leased_run(con,self.run_id,self.context.token)
            call = self._call(con,usage)
            if not run['external_pending'] or call['status']!='sending' or not 0<=call['received']+received<=call['credit']:
                raise TrialError('needs_reconciliation')
            call['received']+=received
            if http_status is not None:call['http_status']=http_status
            if fingerprint is not None:
                if (fingerprint.execution_id!=self.run_id or fingerprint.usage_id!=usage
                        or fingerprint.body_bytes!=call['received'] or fingerprint.http_status!=call['http_status']):
                    raise TrialError('needs_reconciliation')
                call['response_fingerprint']=fingerprint.model_dump(mode='json')
            if rejection is not None:call['response_rejection']=rejection.model_dump(mode='json')
            if complete or error:
                status = 'ok' if complete else 'UNKNOWN' if uncertain else 'http_error'
                call['status']=status
                settled = con.execute('UPDATE provider_usage SET status=? WHERE id=? AND run_id=? AND status=?',
                                      (status,usage,self.run_id,'reserved'))
                if settled.rowcount != 1:
                    raise TrialError('needs_reconciliation')
                if not uncertain:
                    con.execute('UPDATE worker_runs SET external_pending=0 WHERE id=?',(self.run_id,))
            self._save(con,call)

    def record_failure(self,usage,diagnostic):
        with self.context.service.store.queue_write('request') as con:
            self.context.service._leased_run(con,self.run_id,self.context.token)
            call = self._call(con,usage)
            call['network_diagnostic']=diagnostic
            self._save(con,call)

    def _checkpoint(self, name, values):
        with self.context.service.store.queue_write('request') as con:
            self.context.service._leased_run(con,self.run_id,self.context.token)
            con.execute('INSERT INTO worker_steps VALUES(?,?,?,0)',(self.run_id,name,json.dumps(values)))

    def checkpoint_footer(self, observed):
        self.check()
        if self.expected_footer_sha256 and observed != self.expected_footer_sha256:
            raise TrialError('asset_changed')
        self.observed_footer_sha256 = observed
        self._checkpoint('places-footer',{'sha256':observed})

    def checkpoint_etag(self, observed):
        self.check()
        self._checkpoint('places-etag',{'etag':observed})

    def checkpoint_structure(self, observed):
        self.check()
        self._checkpoint('places-structure',observed)

    def checkpoint_group_limit(self, observed):
        self.check()
        self._checkpoint('places-group-limit',observed)

    def checkpoint_group_plan(self, observed):
        self.check()
        sealed = self.adapter.decision.sealed_plan
        if sealed is not None and tuple(group['index'] for group in observed['row_groups']) != sealed.row_groups:
            raise TrialError('asset_changed')
        self._checkpoint('places-group-plan',observed)

    def checkpoint_committed_group(self, index, result):
        self._checkpoint(f'places-group-committed:{index}', {
            'observed_count':result['processed_records'], 'projection_bytes':result['received_bytes'],
            'outcomes':result['outcomes'],
        })

    def load_group_checkpoint(self, scope_sha256):
        decision = self.adapter.decision
        if decision.sealed_plan is not None:
            if decision.sealed_plan.scope_sha256 != scope_sha256:
                raise TrialError('asset_changed')
            self.expected_footer_sha256 = decision.sealed_plan.footer_sha256
            return
        if decision.resume_execution_id is None:
            return
        previous_id = str(decision.resume_execution_id)
        with self.context.service.store.connect() as con:
            previous = con.execute('''SELECT authorization_id FROM worker_runs
                WHERE id=? AND status='partial' AND external_pending=0 AND substr(authorization_id,1,?)=?''',
                (previous_id,len(PREFIX),PREFIX)).fetchone()
            steps = dict(con.execute('''SELECT step_key,checkpoint_json FROM worker_steps WHERE run_id=? AND step_key IN
                ('places-group-continuation','places-transfer-metrics','places-result','places-etag','places-footer')''',
                (previous_id,)))
        if previous is None:
            raise TrialError('needs_reconciliation')
        if 'places-group-continuation' in steps:
            checkpoint = json.loads(steps['places-group-continuation'])
        else:
            # The first V2 run can finish on the earlier Worker while this revision is installed.
            required = {'places-transfer-metrics','places-result','places-etag','places-footer'}
            if not required.issubset(steps) or not isinstance(self.adapter.verify_decision,NativeRangeApproval):
                raise TrialError('needs_reconciliation')
            signed = self.adapter.verify_decision.previous_decision(previous[0])
            result = json.loads(steps['places-transfer-metrics'])
            if signed.limits.profile != 'sg_overture_range_v2' or not result.get('partial'):
                raise TrialError('needs_reconciliation')
            scope = signed.scope.model_copy(update=json.loads(steps['places-etag']))
            checkpoint = dict(scope_sha256=scope.scope_hash,permission_sha256=signed.permission_sha256,
                              footer_sha256=json.loads(steps['places-footer'])['sha256'],
                              groups=result['statistics']['completed_groups'])
        if (checkpoint['scope_sha256'] != scope_sha256
                or checkpoint['permission_sha256'] != decision.permission_sha256):
            raise TrialError('asset_changed')
        self.expected_footer_sha256 = checkpoint['footer_sha256']
        self.completed_group_prefix = checkpoint['groups']

    def save_group_checkpoint(self, scope_sha256, groups):
        self._checkpoint('places-group-continuation',dict(scope_sha256=scope_sha256,
            permission_sha256=self.adapter.decision.permission_sha256,footer_sha256=self.observed_footer_sha256,
            groups=self.completed_group_prefix+groups))

    def fits_group_budget(self, ranges):
        self.check()
        service = self.context.service
        decision = self.adapter.decision
        day = service.clock().astimezone(timezone.utc).date().isoformat()
        with service.store.connect() as con:
            used = con.execute("SELECT count(*) FROM provider_usage WHERE provider='overture' AND substr(created_at,1,10)=?",
                               (day,)).fetchone()[0]
            calls = self._calls(con)
        if len(ranges)+used > decision.source_daily_requests or len(ranges)+len(calls) > decision.limits.max_requests:
            return 'request_limit'
        if sum(end-start for start,end in ranges)+sum(call['credit'] for call in calls)>decision.limits.max_bytes:
            return 'byte_limit'
        # Pause at a whole-group boundary when the remaining wall clock cannot
        # cover expected transfer plus the signed maximum for one outstanding segment.
        allowance = (5*len(ranges)+65 if self.transport_policy else 2*len(ranges)+30)
        if service.clock()+timedelta(seconds=allowance)>=decision.valid_until:
            return 'duration_limit'
        return None

    def result(self, result):
        self._checkpoint('places-transfer-metrics',result)

    def rejection(self, code, *, stage):
        self._checkpoint('places-run-rejection',ResponseRejection(stage=stage,code=code).model_dump(mode='json'))

    @contextmanager
    def commit_fence(self):
        self.check()
        with self.context.service.store.queue_write('finish') as con:
            run = self.context.service._checked(con,self.run_id,self.context.token)
            if run['external_pending'] or self.context.stop.is_set():
                raise WorkerError('unsafe_resume')
            yield
