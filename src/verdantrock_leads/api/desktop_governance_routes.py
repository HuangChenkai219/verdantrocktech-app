"""Versioned, read-only desktop projections over the existing authorities."""
import json
from typing import Literal
from uuid import UUID

from fastapi import Depends, Query, Request

from ..multi_source.types import ProviderError
from ..worker.contracts import WorkerError
from .auth import ApiError
from .contracts import Envelope

Dimension = Literal['company', 'provider', 'account', 'dataset', 'country', 'region',
                    'employee', 'grant', 'grant_revision', 'task', 'run', 'plan', 'usage', 'operation']


def _table(con, name):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def _run_evidence(worker, identity, actor):
    row = worker.run(identity)
    if row['spec']['scope']['country_code'] not in actor.countries:
        raise ApiError('scope_forbidden', 403)
    with worker.store.connect() as con:
        con.execute('BEGIN')
        has_context = _table(con, 'usage_request_context')
        if has_context:
            query = '''SELECT u.id,u.provider,u.sku,u.status,u.created_at,r.state,r.operation_id,r.country
                       FROM provider_usage u LEFT JOIN usage_request_context r ON r.usage_id=u.id
                       WHERE u.run_id=? AND (r.country IS NULL OR r.country=?) ORDER BY u.id DESC LIMIT 101'''
            rows = con.execute(query, (identity, row['spec']['scope']['country_code'])).fetchall()
        else:
            rows = con.execute('''SELECT id,provider,sku,status,created_at,NULL state,NULL operation_id
                                  FROM provider_usage WHERE run_id=? ORDER BY id DESC LIMIT 101''', (identity,)).fetchall()
        items = [dict(usage_id=r['id'], provider=r['provider'], sku=r['sku'], observed_at=r['created_at'],
                      state=r['state'], legacy_state=r['status'] if r['state'] is None else None,
                      operation_id=r['operation_id'], evidence_class='synthetic' if r['state'] or r['provider'] in {'fixture','fixture_b'}
                      else 'historical_unclassified') for r in rows[:100]]
        execution = None
        if has_context and _table(con, 'worker_execution_refs'):
            ref = con.execute('''SELECT f.reference_json FROM worker_execution_refs f
                JOIN usage_request_context r ON r.usage_id=f.usage_id AND r.operation_id=f.operation_id
                JOIN provider_usage u ON u.id=f.usage_id AND u.run_id=f.run_id
                WHERE f.run_id=? AND r.country=?''', (identity, row['spec']['scope']['country_code'])).fetchone()
            if ref:
                value = json.loads(ref[0])
                execution = {key: value[key] for key in (
                    'provider_id', 'dataset_id', 'country_scope', 'region_scope', 'grant_id', 'grant_revision', 'owner_decision_id',
                    'policy_revision', 'publication_id', 'publication_revision', 'operation_id', 'usage_id',
                    'normalized_request_hash', 'task_id', 'run_id') if key in value}
        gate = 'standing_execution_unconfigured'
        if execution and worker.execution_fence is not None:
            try:
                stored_run = con.execute('SELECT * FROM worker_runs WHERE id=?', (identity,)).fetchone()
                worker.execution_fence.authorize_run(con, stored_run)
                gate = 'synthetic_authority_verified'
            except WorkerError as error:
                gate = error.code
    return dict(schema='worker-execution-desktop.v1', run_id=identity, items=items, truncated=len(rows)>100,
                reference=execution, authority_check=gate, blocked_reason=row.get('error_code'),
                external_pending=bool(row.get('external_pending')), real_network_enabled=False)


def _budget(worker, dimension, key, actor):
    if dimension in {'country', 'region'} and key.split(':', 1)[0] not in actor.countries:
        raise ApiError('scope_forbidden', 403)
    result = worker.budget(dimension=dimension, key=key, countries=actor.countries)
    # Display-only allowlist. Never expose the internal grant binding or reservation buckets.
    binding = result.pop('binding', None)
    result.pop('reservation_limits', None)
    if binding is not None:
        result['run_id'] = binding['run']
        result['valid_from'] = binding['grant']['valid_from']
        result['valid_until'] = binding['grant']['valid_until']
    limits = result.get('limits') or {}
    # Only these buckets inherently have a single country. A country-filtered
    # company/account/other total cannot establish that bucket's remaining quota.
    result['requests_remaining'] = {
        period: max(0, limits[f'requests_{period}'] - counts['requests'])
        if dimension in {'country', 'region'} and limits.get(f'requests_{period}') is not None else None
        for period, counts in result['periods_utc'].items()
    }
    return dict(schema='worker-budget-desktop.v1', **result)


def _legacy_overview(worker, actor, dimension='company', key=None):
    countries = actor.countries
    if dimension == 'country':
        if key not in countries:
            raise ApiError('scope_forbidden', 403)
        countries = [key]
    placeholders = ','.join('?' for _ in countries)
    provider = key if dimension == 'provider' else None
    with worker.store.connect() as con:
        rows = con.execute(f'''SELECT u.provider,u.status,count(*) entries,sum(u.cost_microusd) estimated_microusd
            FROM provider_usage u JOIN worker_runs w ON w.id=u.run_id
            WHERE json_extract(w.spec_json,'$.scope.country_code') IN ({placeholders})
            AND (? IS NULL OR u.provider=?)
            GROUP BY u.provider,u.status ORDER BY u.provider,u.status''', (*countries, provider, provider))
        return dict(schema='worker-budget-legacy-desktop.v1', country_filtered=True,
                    items=[dict(row) for row in rows], real_network_enabled=False)


def install(app, *, require, ok):
    administrator = Depends(require('administration'))
    budget_reader = Depends(require('budget'))

    @app.get('/v1/owner/desktop-status', response_model=Envelope[dict])
    def owner_status(request: Request, actor=administrator):
        if 'SG' not in actor.countries:
            raise ApiError('scope_forbidden', 403)
        service = app.state.management
        enrolled = None
        if service is not None:
            with service.connect() as con:
                enrolled = con.execute("""SELECT 1 FROM objects WHERE kind='owner_identity'
                                          AND natural_key='windows-owner-v1'""").fetchone() is not None
        return ok(request, dict(schema='owner-desktop-status.v1', enrolled=enrolled,
                                native_host_configured=app.state.owner_runtime is not None))

    @app.get('/v1/worker/desktop-budget', response_model=Envelope[dict])
    def budget(request: Request, dimension: Dimension, key: str | None = Query(default=None, min_length=1, max_length=240), actor=budget_reader):
        try:
            if key is None:
                if dimension != 'company':
                    raise ApiError('invalid_input', 422)
                key = app.state.worker.store.governed_usage(clock=app.state.worker.clock).company
            result = _budget(app.state.worker, dimension, key, actor)
        except ProviderError as error:
            if error.code == 'usage_governance_unconfigured' and (
                    (dimension == 'company' and key is None) or dimension in {'country', 'provider'}):
                return ok(request, _legacy_overview(app.state.worker, actor, dimension, key))
            statuses = {'usage_governance_unconfigured': 503, 'budget_scope_denied': 403, 'usage_not_found': 404}
            raise ApiError(error.code, statuses.get(error.code, 422)) from None
        return ok(request, result)

    @app.get('/v1/worker/runs/{id}/execution-evidence', response_model=Envelope[dict])
    def run_evidence(id: UUID, request: Request, actor=budget_reader):
        return ok(request, _run_evidence(app.state.worker, str(id), actor))
