"""D18 orchestration over original Worker plans, runs and accounting.

The metadata does not execute providers or hold business records. Every child is
an original Worker execution, and its guard is usable by a standalone process.
"""
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import re
import sqlite3
from uuid import uuid4

from ..api.auth import ApiError
from ..lead_collection.contracts import CollectionScope, PlanLimits, fingerprint
from .autonomy_contracts import OfflineGrant, TaskDefinition, TaskAction
from .contracts import DailySchedule, StandingAuthorization, TaskSpec, WorkerError, task_hash
from .schedule import next_occurrence
from .service import encoded, stamp


def _has_schema(con):
    return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='worker_collection_tasks'").fetchone())


def _management(con):
    """Read only a trusted persisted binding; never create/open an arbitrary DB."""
    binding = con.execute("SELECT value FROM worker_meta WHERE key='collection_management_path'").fetchone()
    if not binding: raise WorkerError('authorization_missing')
    path = Path(binding[0]).resolve()
    try:
        db = sqlite3.connect(path.as_uri()+'?mode=ro', uri=True, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        row = db.execute('SELECT version,bound_path FROM management_version').fetchone()
        if not row or row['version'] != 'management0001' or row['bound_path'] != str(path):
            db.close(); raise WorkerError('authorization_scope')
        return db
    except (sqlite3.Error, OSError, ValueError):
        raise WorkerError('authorization_missing') from None


def _objects(db):
    rows=db.execute('SELECT * FROM objects LIMIT 5001').fetchall()
    if len(rows)>5000: raise WorkerError('resource_limit')
    return {r['id']: dict(id=r['id'], revision=str(r['revision']), kind=r['kind'],
        value=json.loads(r['value'])) for r in rows}


def _fixture_delay(con):
    row=con.execute("SELECT value FROM worker_meta WHERE key='collection_fixture_step_delay_seconds'").fetchone()
    try: value=float(row[0]) if row else None
    except (ValueError,TypeError): raise WorkerError('authorization_scope') from None
    if value is None or not 0<=value<=20: raise WorkerError('authorization_missing')
    return value


def _execution_policies(objects,spec):
    policies=[r['value'] for r in objects.values() if r['kind']=='configuration:execution_policy' and
        r['value']['country_code']==spec.scope.country_code and r['value']['industry'] in spec.scope.industries and
        r['value']['region'] in {spec.scope.region,'all','*'}]
    if any(not p['enabled'] for p in policies): raise WorkerError('source_rights')
    return policies


def _employee(objects, identity, principal=None):
    row = objects.get(identity)
    if not row or row['kind'] != 'employee' or not row['value']['enabled']:
        raise WorkerError('authorization_revoked')
    value = row['value']
    if value['role'] not in {'admin', 'researcher'}: raise WorkerError('authorization_scope')
    if principal and (value['role'] != principal.role or value['countries'] != principal.countries):
        raise WorkerError('authorization_scope')
    return row


def _fixture_providers(con):
    row=con.execute("SELECT value FROM worker_meta WHERE key='collection_fixture_providers'").fetchone()
    providers=json.loads(row[0]) if row else ['fixture']
    if providers not in (['fixture'],['fixture','fixture_b']):raise WorkerError('authorization_scope')
    return providers


def _definition(objects, definition, countries, providers=('fixture',)):
    if not set(definition.provider_ids)<=set(providers): raise WorkerError('real_network_disabled')
    industry = objects.get(definition.industry_id)
    if not industry or industry['kind'] != 'configuration:industry' or not industry['value']['enabled']:
        raise WorkerError('source_rights')
    enabled_countries = {r['value']['code'] for r in objects.values()
        if r['kind'] == 'configuration:country' and r['value']['enabled']}
    for target in definition.targets:
        if target.country_code not in countries: raise WorkerError('authorization_scope')
        if target.country_code not in enabled_countries: raise WorkerError('source_rights')
        for identity in target.regions:
            seen = set()
            while identity:
                row = objects.get(identity)
                if identity in seen or not row or row['kind'] != 'configuration:region':
                    raise WorkerError('source_rights')
                value = row['value']
                if not value['enabled'] or value['country_code'] != target.country_code:
                    raise WorkerError('source_rights')
                seen.add(identity); identity = value.get('parent_id')
    for identity in definition.keyword_ids:
        row = objects.get(identity)
        if not row or row['kind'] != 'configuration:keyword': raise WorkerError('source_rights')
        value = row['value']
        if (not value['enabled'] or value['country_code'] not in {t.country_code for t in definition.targets}
                or value['industry'] != industry['value']['key']): raise WorkerError('source_rights')
    return industry


def _configuration_basis(objects, definition, industry):
    countries = {target.country_code for target in definition.targets}
    selected = {definition.industry_id, *definition.keyword_ids}
    regions = set()
    for target in definition.targets:
        for identity in target.regions:
            while identity:
                selected.add(identity)
                value = objects[identity]['value']
                regions.add((target.country_code, value['key']))
                identity = value.get('parent_id')
    for identity, row in objects.items():
        value = row['value']
        if row['kind']=='configuration:country' and value['code'] in countries:
            selected.add(identity)
        if row['kind'] in {'configuration:execution_policy','configuration:provider','configuration:search_rule'}:
            country = value.get('country_code')
            region = value.get('region')
            if (country in countries and value.get('industry') in {None,industry['value']['key']}
                    and (region in {None,'all','*'} or (country,region) in regions)):
                selected.add(identity)
    return {identity:objects[identity]['revision'] for identity in sorted(selected)}


AUTOMATIC_GATE_ID='00000000-0000-0000-0000-000000000025'


def _stored_basis(con, task_id):
    row=con.execute('SELECT value FROM worker_meta WHERE key=?',('configuration_basis:'+task_id,)).fetchone()
    return json.loads(row[0]) if row else None


def _check_basis(service, con, task_id, objects, definition, industry):
    if service.collection_only:
        basis=_stored_basis(con,task_id)
        if basis is None: raise WorkerError('configuration_unpinned')
        if basis!=_configuration_basis(objects,definition,industry): raise WorkerError('configuration_changed')


def _grant(con, identity, owner, definition, now, objects):
    row = con.execute('SELECT * FROM worker_collection_grants WHERE id=?', (identity,)).fetchone()
    if not row: raise WorkerError('authorization_missing')
    if row['revoked']: raise WorkerError('authorization_revoked')
    grant = OfflineGrant.model_validate_json(row['definition_json'])
    if grant.employee_id != owner: raise WorkerError('authorization_scope')
    if not grant.valid_from <= now < grant.valid_until: raise WorkerError('authorization_expired')
    employee = _employee(objects, owner)
    target_countries = {t.country_code for t in definition.targets}
    if not target_countries <= set(grant.countries) & set(employee['value']['countries']):
        raise WorkerError('authorization_scope')
    if not set(definition.provider_ids) <= set(grant.provider_ids) or not set(grant.provider_ids)<=set(_fixture_providers(con)):
        raise WorkerError('real_network_disabled')
    for key in ('max_requests', 'max_cost_microusd', 'daily_max_requests', 'daily_max_cost_microusd'):
        if getattr(definition, key) > getattr(grant, key):
            raise WorkerError('cost_budget' if 'cost' in key else 'request_budget')
    return grant


def _budget(con, task, grant, now, *, run_id=None):
    """One reservation per original run; unknown reservations are never released."""
    definition = TaskDefinition.model_validate_json(task['definition_json'])
    old = con.execute('SELECT 1 FROM worker_collection_reservations WHERE run_id=?', (run_id,)).fetchone() if run_id else None
    runs = con.execute('SELECT count(*) FROM worker_collection_reservations WHERE grant_id=?', (task['grant_id'],)).fetchone()[0]
    if not old and runs >= grant.maximum_runs: raise WorkerError('run_budget')
    # Include every usage status, especially reserved/unknown, in shared ceilings.
    for column, identity, request_limit, cost_limit, daily_requests, daily_cost in (
        ('grant_id', task['grant_id'], grant.max_requests, grant.max_cost_microusd,
            grant.daily_max_requests, grant.daily_max_cost_microusd),
        ('task_id', task['id'], definition.max_requests, definition.max_cost_microusd,
            definition.daily_max_requests, definition.daily_max_cost_microusd)):
        rows = con.execute('SELECT u.cost_microusd,u.created_at FROM provider_usage u '
            'JOIN worker_collection_reservations b ON b.run_id=u.run_id WHERE b.'+column+'=?', (identity,)).fetchall()
        day = now.date().isoformat(); today = [r for r in rows if r['created_at'][:10] == day]
        if len(rows) > request_limit or len(today) > daily_requests: raise WorkerError('request_budget')
        if sum(r['cost_microusd'] for r in rows) > cost_limit or sum(r['cost_microusd'] for r in today) > daily_cost:
            raise WorkerError('cost_budget')
    if run_id and not old:
        con.execute('INSERT INTO worker_collection_reservations VALUES(?,?,?,?,0,0)',
            (run_id, task['id'], task['grant_id'], now.date().isoformat()))


def check_run(service, con, row):
    """Execution-time guard: no web-process callbacks or in-memory authorizations."""
    if not _has_schema(con): return None
    child = con.execute('SELECT * FROM worker_collection_children WHERE plan_id=?', (row['plan_id'],)).fetchone()
    if not child: return None
    task = con.execute('SELECT * FROM worker_collection_tasks WHERE id=?', (child['task_id'],)).fetchone()
    if not task: raise WorkerError('authorization_missing')
    if not row['external_pending']:
        if task['state'] == 'stopped': raise WorkerError('cancelled')
        if task['state'] == 'paused': raise WorkerError('run_paused')
    # Once tick has dispatched an occurrence it remains an existing run.
    # Disabling automatic scheduling prevents future slots, not these runs.
    db = _management(con)
    try:
        objects = _objects(db); definition = TaskDefinition.model_validate_json(task['definition_json'])
        employee = _employee(objects, task['owner'])
        industry_row=_definition(objects, definition, employee['value']['countries'],_fixture_providers(con))
        grant = _grant(con, task['grant_id'], task['owner'], definition, service.clock(), objects)
        _check_basis(service,con,task['id'],objects,definition,industry_row)
        spec = TaskSpec.model_validate_json(row['spec_json'])
        policies=_execution_policies(objects,spec)
        if row['trigger_kind']=='schedule':
            for policy in policies:
                if policy['daily_runs']==0: raise WorkerError('frequency_limit')
                previous=con.execute("SELECT count(*) FROM worker_collection_reservations b JOIN worker_runs r ON r.id=b.run_id "
                    "WHERE r.plan_id=? AND r.trigger_kind='schedule' AND b.day=? AND r.id!=?",
                    (row['plan_id'],service.clock().date().isoformat(),row['id'])).fetchone()[0]
                if previous>=policy['daily_runs']: raise WorkerError('run_budget')
        industry = objects[definition.industry_id]['value']['key']
        expected_region = objects[child['region_id']]['value']['key'] if child['region_id'] else 'all'
        if (spec.handler != 'offline_fixture' or spec.provider not in definition.provider_ids or
                spec.scope.providers != [spec.provider] or
                spec.scope.country_code != child['country_code'] or spec.scope.region != expected_region or
                spec.scope.industries != [industry] or spec.fixture_steps!=3 or
                spec.step_delay_seconds!=_fixture_delay(con) or
                spec.limits.max_requests > definition.max_requests or
                spec.limits.max_cost_usd * 1000000 > definition.max_cost_microusd):
            raise WorkerError('authorization_scope')
        _budget(con, task, grant, service.clock(), run_id=row['id'])
    finally: db.close()
    return True


def check_reservation(service, con, row, provider, operation, cost):
    """Runs in the ORIGINAL UsageLedger reservation transaction before insertion."""
    if not _has_schema(con): return None
    child=con.execute('SELECT task_id FROM worker_collection_children WHERE plan_id=?',(row['plan_id'],)).fetchone()
    if not child: return None
    if provider not in _fixture_providers(con) or operation!='fixture_request': raise WorkerError('real_network_disabled')
    if type(cost) is not int or cost<0: raise WorkerError('invalid_input')
    check_run(service,con,row)
    task=con.execute('SELECT * FROM worker_collection_tasks WHERE id=?',(child[0],)).fetchone()
    definition=TaskDefinition.model_validate_json(task['definition_json'])
    db=_management(con)
    try:
        objects=_objects(db)
        grant=_grant(con,task['grant_id'],task['owner'],definition,service.clock(),objects)
        spec=TaskSpec.model_validate_json(row['spec_json']);policies=_execution_policies(objects,spec)
        if provider!=spec.provider:raise WorkerError('authorization_scope')
    finally: db.close()
    for column,identity,requests,cost_limit,daily_requests,daily_cost in (
        ('grant_id',task['grant_id'],grant.max_requests,grant.max_cost_microusd,grant.daily_max_requests,grant.daily_max_cost_microusd),
        ('task_id',task['id'],definition.max_requests,definition.max_cost_microusd,definition.daily_max_requests,definition.daily_max_cost_microusd)):
        usages=con.execute('SELECT u.cost_microusd,u.created_at FROM provider_usage u '
            'JOIN worker_collection_reservations b ON u.run_id=b.run_id WHERE b.'+column+'=?',(identity,)).fetchall()
        today=[u for u in usages if u['created_at'][:10]==service.clock().date().isoformat()]
        if len(usages)+1>requests or len(today)+1>daily_requests: raise WorkerError('request_budget')
        if sum(u['cost_microusd'] for u in usages)+cost>cost_limit or sum(u['cost_microusd'] for u in today)+cost>daily_cost:
            raise WorkerError('cost_budget')
    for policy in policies:
        per_run=con.execute('SELECT count(*) FROM provider_usage WHERE run_id=?',(row['id'],)).fetchone()[0]
        day=service.clock().date().isoformat()
        scoped=con.execute('SELECT u.cost_microusd FROM provider_usage u JOIN worker_runs r ON r.id=u.run_id '
            "WHERE substr(u.created_at,1,10)=? AND json_extract(r.spec_json,'$.scope.country_code')=? "
            "AND json_extract(r.spec_json,'$.scope.region')=? AND json_extract(r.spec_json,'$.scope.industries[0]')=?",
            (day,spec.scope.country_code,spec.scope.region,spec.scope.industries[0])).fetchall()
        if per_run+1>policy['requests_per_run'] or len(scoped)+1>policy['requests_per_day']: raise WorkerError('request_budget')
        if sum(u['cost_microusd'] for u in scoped)+cost>policy['budget_microusd']: raise WorkerError('cost_budget')
    return True


class CollectionControlService:
    """Explicitly constructed only for a new isolated D18 workspace."""
    def __init__(self, worker, management, config_dir=None, *, bind=True, fixture_step_delay_seconds=None, fixture_providers=None):
        self.worker = worker; self.management = management; self.config_dir = config_dir
        with (worker.store.queue_write('configure') if bind else worker.store.connect()) as con:
            if not _has_schema(con): raise ApiError('collection_control_unconfigured', 503)
            if fixture_providers is not None:
                if not bind or fixture_providers!=['fixture','fixture_b']:raise ValueError('invalid_fixture_profile')
                previous=_fixture_providers(con)
                if previous!=fixture_providers:
                    if con.execute('SELECT 1 FROM worker_collection_tasks LIMIT 1').fetchone():raise ApiError('authorization_scope',403)
                    con.execute("INSERT INTO worker_meta VALUES('collection_fixture_providers',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(encoded(fixture_providers),))
            row = con.execute("SELECT value FROM worker_meta WHERE key='collection_management_path'").fetchone()
            if row and row[0] != str(management.path): raise ApiError('authorization_scope', 403)
            if not row:
                if not bind: raise ApiError('collection_control_unconfigured', 503)
                con.execute('INSERT INTO worker_meta VALUES(?,?)', ('collection_management_path', str(management.path)))
            profile=con.execute("SELECT value FROM worker_meta WHERE key='collection_fixture_step_delay_seconds'").fetchone()
            if fixture_step_delay_seconds is not None and (type(fixture_step_delay_seconds) not in {int,float} or not 0<=fixture_step_delay_seconds<=20):
                raise ValueError('invalid_fixture_profile')
            if profile and fixture_step_delay_seconds is not None and float(profile[0])!=fixture_step_delay_seconds:
                raise ApiError('authorization_scope',403)
            if not profile:
                if not bind: raise ApiError('collection_control_unconfigured',503)
                con.execute('INSERT INTO worker_meta VALUES(?,?)',('collection_fixture_step_delay_seconds',str(fixture_step_delay_seconds or 0)))

    def _actor(self, con, actor, *, admin=False):
        db = _management(con)
        try:
            objects = _objects(db); row = _employee(objects, actor.employee_id, actor)
            if admin and actor.role != 'admin': raise ApiError('forbidden', 403)
            return objects
        finally: db.close()

    @staticmethod
    def _emergency_countries(con, objects):
        # The current gate is provider/global, not country-specific. A country-
        # limited administrator must not reopen another country's executions.
        countries={r['value']['code'] for r in objects.values()
            if r['kind']=='configuration:country' and r['value']['enabled']}
        for row in con.execute('SELECT spec_json FROM worker_plans'):
            countries.add(json.loads(row[0])['scope']['country_code'])
        return countries

    def _receipt_scope(self, con, actor, receipt, objects):
        resource=receipt.get('resource')
        if not resource: return
        if receipt['type'].startswith('task_') and receipt['resource_id']!=AUTOMATIC_GATE_ID:
            self._task_row(con,actor,resource['task_id'])
            countries={r['country_code'] for r in resource['definition']['targets']}
        elif receipt['type'].startswith('grant_'):
            countries=set(resource['definition']['countries'])
        else:
            countries=self._emergency_countries(con,objects)
        if not countries<=set(actor.countries): raise ApiError('scope_forbidden',403)

    @staticmethod
    def _error(error):
        if isinstance(error, ApiError): return error
        code = error.code
        return ApiError(code, 404 if code == 'not_found' else 409 if code in
            {'revision_conflict', 'operation_conflict', 'unsafe_resume', 'run_budget', 'request_budget', 'cost_budget',
             'configuration_changed','configuration_unpinned'} else 403)

    def _command(self, actor, key, kind, target, revision, payload, work, *, admin=False, stop_owner=None):
        if not isinstance(key, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,100}', key): raise ApiError('invalid_input', 422)
        digest = fingerprint(dict(kind=kind, target=target, revision=revision, payload=payload))
        try:
            with self.worker.store.queue_write('collection') as con:
                objects = self._actor(con, actor, admin=admin)
                old = con.execute('SELECT * FROM worker_collection_commands WHERE actor=? AND operation_id=?',
                    (actor.employee_id, key)).fetchone()
                if old:
                    if old['digest'] != digest: raise ApiError('operation_conflict', 409)
                    stored=json.loads(old['result_json'])
                    if stored['status']=='rejected': raise ApiError(stored['error']['code'],stored['error']['status'])
                    if not (kind=='emergency' and target=='*' and payload.get('stopped') is True
                            and self._workspace_owner(con,actor,stop_owner)):
                        self._receipt_scope(con,actor,stored,objects)
                    return stored
                resource = work(con, objects)
                result = dict(operation_id=key, status='committed', type=kind,
                    resource_id=resource['resource_id'], revision=resource['revision'], resource=resource)
                con.execute('INSERT INTO worker_collection_commands VALUES(?,?,?,?)',
                    (actor.employee_id, key, digest, encoded(result)))
                con.execute('INSERT INTO worker_collection_audit(actor,target,action,result,reason,created_at) VALUES(?,?,?,?,?,?)',
                    (actor.employee_id, result['resource_id'], kind, 'committed', payload.get('reason', ''), stamp(self.worker.clock())))
                return result
        except (WorkerError, ApiError) as error:
            api_error=self._error(error)
            with self.worker.store.queue_write('collection') as con:
                con.execute('INSERT INTO worker_collection_audit(actor,target,action,result,reason,created_at) VALUES(?,?,?,?,?,?)',
                    (actor.employee_id, target, kind, error.code, payload.get('reason', ''), stamp(self.worker.clock())))
                # A rejected receipt is authoritative only when no earlier command with
                # this actor/key exists; never replace a committed or different body.
                rejected=dict(operation_id=key,status='rejected',type=kind,resource_id=target,
                    revision=revision,resource=None,error=dict(code=api_error.code,status=api_error.status))
                con.execute('INSERT OR IGNORE INTO worker_collection_commands VALUES(?,?,?,?)',
                    (actor.employee_id,key,digest,encoded(rejected)))
            raise api_error from None

    def operation(self, actor, key):
        with self.worker.store.connect() as con:
            objects=self._actor(con, actor)
            row = con.execute('SELECT result_json FROM worker_collection_commands WHERE actor=? AND operation_id=?',
                (actor.employee_id, key)).fetchone()
            if not row: raise ApiError('not_found', 404)
            receipt=json.loads(row[0])
            self._receipt_scope(con,actor,receipt,objects)
            return receipt

    def _grant_resource(self, row):
        value = json.loads(row['definition_json'])
        now = self.worker.clock()
        active = not row['revoked'] and datetime.fromisoformat(value['valid_from']) <= now < datetime.fromisoformat(value['valid_until'])
        return dict(resource_id=row['id'], grant_id=row['id'], revision=str(row['revision']), definition=value,
            employee_id=row['employee_id'], revoked=bool(row['revoked']), active=active, synthetic=True,
            mode='synthetic_offline', created_at=row['created_at'], updated_at=row['updated_at'])

    def issue_grant(self, actor, key, body: OfflineGrant):
        body = OfflineGrant.model_validate(body)
        payload = body.model_dump(mode='json')
        def work(con, objects):
            employee = _employee(objects, body.employee_id)
            if not set(body.countries) <= set(actor.countries) & set(employee['value']['countries']):
                raise ApiError('scope_forbidden', 403)
            if not set(body.provider_ids)<=set(_fixture_providers(con)): raise WorkerError('real_network_disabled')
            if body.valid_until <= self.worker.clock(): raise WorkerError('authorization_expired')
            identity = str(uuid4()); now = stamp(self.worker.clock())
            con.execute('INSERT INTO worker_collection_grants(id,employee_id,definition_json,created_by,created_at,updated_at) VALUES(?,?,?,?,?,?)',
                (identity, body.employee_id, encoded(payload), actor.employee_id, now, now))
            return self._grant_resource(con.execute('SELECT * FROM worker_collection_grants WHERE id=?', (identity,)).fetchone())
        return self._command(actor, key, 'grant_create', None, None, payload, work, admin=True)

    def revoke_grant(self, actor, key, identity, revision, reason):
        def work(con, objects):
            row = con.execute('SELECT * FROM worker_collection_grants WHERE id=?', (identity,)).fetchone()
            if not row: raise ApiError('not_found', 404)
            if str(row['revision']) != str(revision): raise ApiError('revision_conflict', 409)
            if not set(json.loads(row['definition_json'])['countries']) <= set(actor.countries): raise ApiError('scope_forbidden', 403)
            con.execute('UPDATE worker_collection_grants SET revoked=1,revision=revision+1,updated_at=? WHERE id=?',
                (stamp(self.worker.clock()), identity))
            return self._grant_resource(con.execute('SELECT * FROM worker_collection_grants WHERE id=?', (identity,)).fetchone())
        return self._command(actor, key, 'grant_revoke', identity, str(revision), dict(reason=reason), work, admin=True)

    def _task_row(self, con, actor, identity):
        row = con.execute('SELECT * FROM worker_collection_tasks WHERE id=?', (identity,)).fetchone()
        if not row or actor.role != 'admin' and row['owner'] != actor.employee_id: raise ApiError('not_found', 404)
        if not {t['country_code'] for t in json.loads(row['definition_json'])['targets']} <= set(actor.countries):
            raise ApiError('scope_forbidden', 403)
        return row

    def _task_resource(self, con, row):
        children = []
        definition = json.loads(row['definition_json'])
        for r in con.execute('SELECT c.plan_id,c.country_code,c.region_id,r.* FROM worker_collection_children c '
                'JOIN worker_runs r ON r.plan_id=c.plan_id WHERE c.task_id=? ORDER BY r.created_at,r.rowid', (row['id'],)):
            count = con.execute('SELECT coalesce(sum(result_count),0) FROM worker_steps WHERE run_id=?', (r['id'],)).fetchone()[0]
            provider = TaskSpec.model_validate_json(r['spec_json']).provider
            requests = con.execute('SELECT count(*) FROM provider_usage WHERE run_id=?',(r['id'],)).fetchone()[0]
            children.append(dict(plan_id=r['plan_id'], run_id=r['id'], country_code=r['country_code'], region_id=r['region_id'],
                status=r['status'], processed_records=count, error_code=r['error_code'], started_at=r['started_at'], ended_at=r['ended_at'],
                external_pending=bool(r['external_pending']),pause_requested=bool(r['pause_requested']),
                heartbeat_at=r['heartbeat_at'],provider=provider,simulated_requests=requests))
        # Fixture records have stable (plan, step) identities across repeated runs.
        # Count each once; no synthetic record contributes to the real target.
        offline=con.execute('SELECT coalesce(sum(n),0) FROM (SELECT c.plan_id,s.step_key,max(s.result_count) n '
            'FROM worker_steps s JOIN worker_runs r ON r.id=s.run_id JOIN worker_collection_children c ON c.plan_id=r.plan_id '
            'WHERE c.task_id=? GROUP BY c.plan_id,s.step_key)',(row['id'],)).fetchone()[0]
        unknown=sum(c['status']=='needs_reconciliation' or
                    (c['external_pending'] and c['status']!='running') for c in children)
        in_flight=sum(c['external_pending'] and c['status']=='running' for c in children)
        processed=sum(c['processed_records'] for c in children)
        latest = {c['plan_id']:c for c in children}
        statuses = {c['status'] for c in latest.values()}
        blocked = sorted({c['error_code'] for c in children if c['error_code'] and
            (c['status']=='needs_reconciliation' or c is latest[c['plan_id']] and c['status'] in {'blocked','failed'})})
        errors = [c for c in children if c['error_code'] and c['status'] in {'blocked','failed','needs_reconciliation'}]
        recent_error = max(errors,key=lambda c:c['ended_at'] or c['started_at'] or '',default=None)
        for provider in definition['provider_ids']:
            try: self.worker._emergency_gate(con,provider)
            except WorkerError as error: blocked=sorted(set(blocked)|{error.code})
        if unknown: status = 'needs_reconciliation'
        elif row['state']=='paused' and 'running' in statuses: status='pausing'
        elif row['state']=='stopped' and statuses & {'queued','running','waiting','paused'}: status='stopping'
        elif row['state'] != 'active': status = row['state']
        elif 'running' in statuses: status = 'running'
        elif 'queued' in statuses: status = 'blocked' if blocked else 'queued'
        elif statuses and statuses <= {'completed', 'skip_unchanged'}: status = 'target_shortfall'
        elif statuses & {'blocked','failed'}: status = 'blocked'
        else: status = 'waiting'
        plans = [dict(p) for p in con.execute('SELECT p.id,p.enabled,p.next_run_at,p.revision FROM worker_plans p JOIN worker_collection_children c ON c.plan_id=p.id WHERE c.task_id=?', (row['id'],))]
        progress=con.execute('SELECT max(e.created_at) FROM worker_events e JOIN worker_runs r ON r.id=e.run_id '
            'JOIN worker_collection_children c ON c.plan_id=r.plan_id WHERE c.task_id=?',(row['id'],)).fetchone()[0]
        usage=con.execute("SELECT count(*),coalesce(sum(u.cost_microusd),0),"
            "coalesce(sum(u.status='reserved'),0),coalesce(sum(CASE WHEN u.status!='reserved' THEN u.cost_microusd ELSE 0 END),0) "
            'FROM provider_usage u JOIN worker_collection_reservations b ON b.run_id=u.run_id WHERE b.task_id=?',(row['id'],)).fetchone()
        automatic_available=not self.worker.collection_only or self.worker.automatic_gate(con)['automatic_enabled']
        return dict(task_id=row['id'], resource_id=row['id'], revision=str(row['revision']), owner=row['owner'], grant_id=row['grant_id'],
            definition=definition, automatic_enabled=bool(row['automatic_enabled']),
            next_run_at=min((p['next_run_at'] for p in plans if p['enabled']), default=None) if automatic_available and row['automatic_enabled'] and row['state']=='active' else None,
            plans=plans, configuration_revisions=_stored_basis(con,row['id']),
            recent_error=recent_error['error_code'] if recent_error else None,
            reconciliation_required=bool(unknown),
            children=children, counts=dict(real_net_new=0, offline_processed=offline,
                processed_records=processed, synthetic_generated=processed, unknown=unknown, in_flight=in_flight),
            status=status,requested_state=row['state'],blocked_reasons=blocked,target_satisfied=False,synthetic=True,
            quantities=dict(duplicates=processed-offline,invalid=None,review_pending=None,unknown_records=None,
                skipped_records=None,failed_records=None,
                failed_runs=sum(c['status'] in {'failed','blocked'} for c in children),
                skipped_runs=sum(c['status'] in {'skip_unchanged','cancelled'} for c in children)),
            usage=dict(simulated_requests=usage[0],actual_external_requests=0,estimated_cost_microusd=usage[1],
                unresolved_reservations=usage[2],settled_estimate_microusd=usage[3]),
            started_at=min((c['started_at'] for c in children if c['started_at']), default=None),
            created_at=row['created_at'],updated_at=max([row['updated_at'],progress or row['updated_at']]+
                [max(c['ended_at'] or row['updated_at'],c['started_at'] or row['updated_at'],c['heartbeat_at'] or row['updated_at']) for c in children]))

    def task(self, actor, identity):
        try:
            with self.worker.store.connect() as con:
                self._actor(con, actor)
                return self._task_resource(con, self._task_row(con, actor, identity))
        except WorkerError as error: raise self._error(error) from None

    def tasks(self, actor):
        try:
            with self.worker.store.connect() as con:
                self._actor(con, actor)
                rows = con.execute('SELECT * FROM worker_collection_tasks '+('' if actor.role=='admin' else 'WHERE owner=? ')+
                    'ORDER BY created_at DESC LIMIT 100', () if actor.role=='admin' else (actor.employee_id,)).fetchall()
                visible = [r for r in rows if {t['country_code'] for t in json.loads(r['definition_json'])['targets']} <= set(actor.countries)]
                return dict(items=[self._task_resource(con,r) for r in visible])
        except WorkerError as error: raise self._error(error) from None

    def _select_grant(self, con, actor, definition, objects):
        last_error = WorkerError('authorization_missing')
        for row in con.execute('SELECT id FROM worker_collection_grants WHERE employee_id=? ORDER BY created_at DESC', (actor.employee_id,)):
            try:
                grant = _grant(con, row[0], actor.employee_id, definition, self.worker.clock(), objects)
                return row[0], grant
            except WorkerError as error: last_error = error
        raise last_error

    def _schedule(self, definition):
        return DailySchedule(timezone=definition.schedule.timezone, local_time=definition.schedule.local_times[0],
            local_times=definition.schedule.local_times, anchor_date=self.worker.clock().date(), missed_policy='coalesce')

    def create_task(self, actor, key, definition: TaskDefinition):
        definition = TaskDefinition.model_validate(definition); payload = definition.model_dump(mode='json')
        def work(con, objects):
            industry = _definition(objects, definition, actor.countries,_fixture_providers(con))
            grant_id, grant = self._select_grant(con, actor, definition, objects)
            identity = str(uuid4()); now = stamp(self.worker.clock())
            con.execute('INSERT INTO worker_collection_tasks(id,owner,grant_id,definition_json,automatic_enabled,created_at,updated_at) VALUES(?,?,?,?,?,?,?)',
                (identity, actor.employee_id, grant_id, encoded(payload), int(definition.schedule.enabled), now, now))
            if self.worker.collection_only:
                con.execute('INSERT INTO worker_meta VALUES (?,?)',('configuration_basis:'+identity,
                    encoded(_configuration_basis(objects,definition,industry))))
            areas = [(target,region) for target in definition.targets for region in target.regions or [None]]
            for provider in definition.provider_ids:
                for target, region in areas:
                    spec = TaskSpec(scope=CollectionScope(country_code=target.country_code,
                        region=objects[region]['value']['key'] if region else 'all', industries=[industry['value']['key']],
                        providers=[provider]), provider=provider, handler='offline_fixture', schedule=self._schedule(definition),
                        limits=PlanLimits(max_requests=min(10,definition.max_requests),
                            max_cost_usd=Decimal(min(1000000,definition.max_cost_microusd))/1000000,max_records=100),
                        fixture_steps=3,step_delay_seconds=_fixture_delay(con))
                    plan_id = str(uuid4()); scope_hash = task_hash(spec)
                    legacy = StandingAuthorization(authority_id=self.worker.authority_id, scope_hash=scope_hash,
                        valid_from=grant.valid_from, valid_until=grant.valid_until, minimum_interval_seconds=1,
                        maximum_runs=grant.maximum_runs, maximum_requests=grant.max_requests,
                        maximum_requests_per_run=min(10,definition.max_requests),
                        maximum_requests_per_day=min(10000,grant.daily_max_requests),
                        maximum_cost_microusd=grant.max_cost_microusd, license_version='fixture-v1',
                        actor=actor.employee_id, reference='D18 scoped synthetic offline execution only')
                    con.execute('INSERT INTO worker_authorizations(id,grant_json) VALUES(?,?)', (legacy.authorization_id, legacy.model_dump_json()))
                    con.execute('INSERT INTO worker_plans(id,spec_json,scope_hash,revision,enabled,next_run_at,authorization_id) VALUES(?,?,?,?,?,?,?)',
                        (plan_id, spec.model_dump_json(), scope_hash, 1, int(definition.schedule.enabled),
                            stamp(next_occurrence(spec.schedule, self.worker.clock())), legacy.authorization_id))
                    plan = con.execute('SELECT * FROM worker_plans WHERE id=?', (plan_id,)).fetchone()
                    run_id = self.worker._enqueue(con, plan, 'manual:d18:'+key, 'manual')
                    con.execute('INSERT INTO worker_collection_children VALUES(?,?,?,?,?)', (plan_id, run_id, identity, target.country_code, region))
                    check_run(self.worker, con, con.execute('SELECT * FROM worker_runs WHERE id=?',(run_id,)).fetchone())
            return self._task_resource(con, con.execute('SELECT * FROM worker_collection_tasks WHERE id=?', (identity,)).fetchone())
        return self._command(actor,key,'task_create',None,None,payload,work)

    def action(self, actor, key, identity, revision, action, body: TaskAction):
        if action not in {'start','auto_enable','auto_disable','pause','continue','stop'}: raise ApiError('invalid_input',422)
        body=TaskAction.model_validate(body)
        if identity==AUTOMATIC_GATE_ID and self.worker.collection_only:
            if body.schedule is not None or action not in {'auto_enable','auto_disable'}:raise ApiError('invalid_input',422)
            return self._automatic_action(actor,key,revision,action,body)
        if body.schedule is not None and action not in {'auto_enable','auto_disable'}: raise ApiError('invalid_input',422)
        payload=body.model_dump(mode='json')
        def work(con, objects):
            task=self._task_row(con,actor,identity)
            if str(task['revision'])!=str(revision): raise ApiError('revision_conflict',409)
            definition=TaskDefinition.model_validate_json(task['definition_json'])
            runs=con.execute('SELECT r.* FROM worker_runs r JOIN worker_collection_children c ON r.plan_id=c.plan_id WHERE c.task_id=?',(identity,)).fetchall()
            if action in {'start','continue','auto_enable'}:
                if task['owner']!=actor.employee_id: raise ApiError('scope_forbidden',403)
                industry=_definition(objects,definition,actor.countries,_fixture_providers(con))
                grant=_grant(con,task['grant_id'],task['owner'],definition,self.worker.clock(),objects)
                _check_basis(self.worker,con,identity,objects,definition,industry)
                if any(r['status']=='needs_reconciliation' or r['external_pending'] for r in runs): raise WorkerError('unsafe_resume')
                if task['state']=='stopped': raise ApiError('unsafe_resume',409)
            automatic=bool(task['automatic_enabled']); state=task['state']
            if action in {'auto_enable','auto_disable'}:
                automatic=action=='auto_enable'
                schedule=body.schedule or definition.schedule
                changed=(schedule.timezone!=definition.schedule.timezone or schedule.local_times!=definition.schedule.local_times)
                if changed and any(r['status'] in {'queued','running','waiting','paused','needs_reconciliation'} or r['external_pending'] for r in runs):
                    raise ApiError('operation_conflict',409)
                definition=definition.model_copy(update={'schedule':schedule.model_copy(update={'enabled':automatic})})
                for child in con.execute('SELECT plan_id FROM worker_collection_children WHERE task_id=?',(identity,)).fetchall():
                    plan=con.execute('SELECT * FROM worker_plans WHERE id=?',(child[0],)).fetchone()
                    spec=TaskSpec.model_validate_json(plan['spec_json'])
                    scope_hash=plan['scope_hash'];authorization=plan['authorization_id']
                    if changed:
                        spec=spec.model_copy(update={'schedule':self._schedule(definition)});scope_hash=task_hash(spec)
                        prior=con.execute('SELECT grant_json FROM worker_authorizations WHERE id=?',(authorization,)).fetchone()
                        if not prior:raise WorkerError('authorization_missing')
                        derived=StandingAuthorization.model_validate_json(prior[0]).model_copy(update={
                            'authorization_id':'m2_fixture_'+str(uuid4()),'scope_hash':scope_hash})
                        con.execute('INSERT INTO worker_authorizations(id,grant_json) VALUES(?,?)',(derived.authorization_id,derived.model_dump_json()))
                        authorization=derived.authorization_id
                    # A switch does not alter a running definition. An idle time
                    # edit gets a new hash-bound child grant, while the shared
                    # parent delegation/usage ledger is never reset.
                    con.execute('UPDATE worker_plans SET enabled=?,spec_json=?,scope_hash=?,authorization_id=?,next_run_at=?,revision=revision+1 WHERE id=?',
                        (int(automatic and state=='active'),spec.model_dump_json(),scope_hash,authorization,
                            stamp(next_occurrence(spec.schedule,self.worker.clock())),child[0]))
            elif action=='pause':
                state='paused'
                for r in runs:
                    if r['status'] in {'queued','waiting','running'}: self.worker.pause_run(r['id'],connection=con)
            elif action=='continue':
                state='active'
                # Guard reads task state before continuing the original run.
                con.execute("UPDATE worker_collection_tasks SET state='active' WHERE id=?",(identity,))
                for r in runs:
                    if r['status']=='paused': self.worker.continue_run(r['id'],connection=con)
            elif action=='stop':
                state='stopped';automatic=False
                for r in runs:
                    if r['status'] in {'queued','waiting','running','paused'}: self.worker.cancel(r['id'],connection=con)
            elif action=='start':
                if state!='active': raise ApiError('unsafe_resume',409)
                if any(r['status'] in {'queued','waiting','running','paused'} for r in runs): raise ApiError('operation_conflict',409)
                for child in con.execute('SELECT plan_id FROM worker_collection_children WHERE task_id=? ORDER BY rowid',
                                         (identity,)).fetchall():
                    plan=con.execute('SELECT * FROM worker_plans WHERE id=?',(child[0],)).fetchone()
                    run_id=self.worker._enqueue(con,plan,'manual:d18:'+key,'manual')
                    check_run(self.worker,con,con.execute('SELECT * FROM worker_runs WHERE id=?',(run_id,)).fetchone())
            con.execute('UPDATE worker_collection_tasks SET state=?,automatic_enabled=?,definition_json=?,revision=revision+1,updated_at=? WHERE id=?',
                (state,int(automatic),definition.model_dump_json(),stamp(self.worker.clock()),identity))
            if action in {'pause','continue','stop'}:
                con.execute('UPDATE worker_plans SET enabled=? WHERE id IN (SELECT plan_id FROM worker_collection_children WHERE task_id=?)',
                    (int(automatic and state=='active'),identity))
            return self._task_resource(con,con.execute('SELECT * FROM worker_collection_tasks WHERE id=?',(identity,)).fetchone())
        return self._command(actor,key,'task_'+action,identity,str(revision),payload,work)

    def _automatic_action(self, actor, key, revision, action, body):
        def work(con, objects):
            if not self._emergency_countries(con,objects)<=set(actor.countries):raise ApiError('scope_forbidden',403)
            previous=self.worker.automatic_gate(con)
            if previous['revision']!=str(revision):raise ApiError('revision_conflict',409)
            enabled=action=='auto_enable'
            if enabled and not previous['automatic_enabled']:
                # Explicitly disabled intervals are not outage catch-up.
                now=self.worker.clock()
                rows=con.execute('SELECT p.id,p.spec_json FROM worker_plans p JOIN worker_collection_children c ON c.plan_id=p.id WHERE p.enabled=1').fetchall()
                for row in rows:
                    spec=TaskSpec.model_validate_json(row['spec_json'])
                    con.execute('UPDATE worker_plans SET next_run_at=? WHERE id=?',(stamp(next_occurrence(spec.schedule,now)),row['id']))
            value=dict(automatic_enabled=enabled,revision=str(int(revision)+1))
            con.execute("INSERT INTO worker_meta VALUES ('collection_automatic_gate',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(encoded(value),))
            return dict(value,resource_id=AUTOMATIC_GATE_ID,task_id=AUTOMATIC_GATE_ID)
        return self._command(actor,key,'task_'+action,AUTOMATIC_GATE_ID,str(revision),body.model_dump(mode='json'),work,admin=True)

    @staticmethod
    def _workspace_owner(con,actor,verify_owner):
        if verify_owner is None or actor.role!='admin':
            return False
        db=_management(con)
        try:
            current=verify_owner(db)
            return bool(current and current['id']==actor.employee_id)
        finally:
            db.close()

    def emergency_status(self,actor,*,verify_owner=None):
        with self.worker.store.connect() as con:
            objects = self._actor(con,actor,admin=True)
            state = self.worker.emergency_state(connection=con)
            full=self._emergency_countries(con,objects)<=set(actor.countries)
            return dict(stopped=state['stopped'],revision=str(state['revision']),can_change=full,
                        can_stop=full or self._workspace_owner(con,actor,verify_owner),can_reopen=full)

    def emergency(self,actor,key,body,revision,*,verify_owner=None):
        payload=body.model_dump(mode='json')
        def work(con,objects):
            if body.provider=='fixture_b' and body.provider not in _fixture_providers(con):raise WorkerError('real_network_disabled')
            if not self._emergency_countries(con,objects)<=set(actor.countries) and not (
                    body.provider=='*' and body.stopped and self._workspace_owner(con,actor,verify_owner)):
                raise ApiError('scope_forbidden',403)
            value=self.worker.control_emergency(body.provider,body.stopped,actor=actor.employee_id,reason=body.reason,
                expected_revision=int(revision),connection=con)
            return dict(value,resource_id=body.provider,revision=str(value['revision']))
        return self._command(actor,key,'emergency',body.provider,str(revision),payload,work,admin=True,
                             stop_owner=verify_owner)

    def catalog(self,actor):
        try:
            with self.worker.store.connect() as con:
                objects=self._actor(con,actor)
                def configured(kind):
                    return [r for r in objects.values() if r['kind']=='configuration:'+kind and
                        r['value'].get('country_code',r['value'].get('code') if kind=='country' else None) in [None,*actor.countries]]
                grants=[self._grant_resource(r) for r in con.execute('SELECT * FROM worker_collection_grants ORDER BY created_at DESC')
                    if (actor.role=='admin' or r['employee_id']==actor.employee_id) and
                    set(json.loads(r['definition_json'])['countries'])<=set(actor.countries)]
                providers=[dict(id=p,name='Synthetic offline '+p,allowed=True,reason=None,mode='synthetic_offline') for p in _fixture_providers(con)]
                providers += [dict(id=p,name=p,allowed=False,reason='real_network_disabled',mode='blocked_real')
                    for p in ('sg_acra','osm','overture','google_places')]
                employees=[dict(id=r['id'],revision=r['revision'],display_name=r['value']['display_name'],
                    role=r['value']['role'],countries=r['value']['countries'],enabled=r['value']['enabled']) for r in objects.values()
                    if r['kind']=='employee' and r['value']['enabled'] and r['value']['role'] in {'admin','researcher'} and
                    set(r['value']['countries']) & set(actor.countries)] if actor.role=='admin' else []
                emergencies=[self.worker.emergency_state(p,connection=con) for p in ('*',*_fixture_providers(con),'sg_acra','osm','overture','google_places')]
                return dict(revision='0',automatic=self.worker.automatic_gate(con) if self.worker.collection_only else None,
                    countries=configured('country'),regions=configured('region'),industries=configured('industry'),
                    keywords=configured('keyword'),search_rules=configured('search_rule'),execution_policies=configured('execution_policy'),
                    provider_configurations=configured('provider'),providers=providers,grants=grants,employees=employees,emergency=emergencies,
                    capabilities=dict(can_execute=any(g['active'] and g['employee_id']==actor.employee_id for g in grants),
                        can_grant=actor.role=='admin',can_emergency=actor.role=='admin' and self._emergency_countries(con,objects)<=set(actor.countries),
                        create_task=any(g['active'] and g['employee_id']==actor.employee_id for g in grants),
                        issue_grant=actor.role=='admin',emergency=actor.role=='admin' and self._emergency_countries(con,objects)<=set(actor.countries),
                        actions=['start','auto_enable','auto_disable','pause','continue','stop']))
        except WorkerError as error: raise self._error(error) from None
