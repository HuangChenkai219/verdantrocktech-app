"""Read-only, bounded workbench metrics for the bound DEV_LOCAL Owner."""
from contextlib import closing
from datetime import datetime, timezone
import sqlite3

from fastapi import Depends, Query, Request

from ..b2b_sources.acra.isolated_candidates import CandidateError
from ..b2b_sources.acra.rights_revisions import RightsError
from ..lead_collection.errors import LeadError
from ..worker.acra_quota import AcraCQuota
from ..worker.collection_live import policy
from ..worker.contracts import WorkerError
from .auth import ApiError


def _worker_metrics(workspace, registry, country):
    path = (workspace/'worker.sqlite3').resolve()
    if path.parent != workspace or not path.is_file():
        return {}
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=1)) as con:
        con.row_factory = sqlite3.Row
        con.execute('BEGIN')
        identity = dict(con.execute("SELECT key,value FROM worker_meta WHERE key IN ('authority_id','authority_path','mode')"))
        if identity != dict(authority_id=registry.binding['worker_authority'],authority_path=str(path),mode='isolated_only'):
            return {}

        now = datetime.now(timezone.utc)
        scope = "json_extract(spec_json,'$.scope.country_code')=? AND json_extract(spec_json,'$.handler')='provider'"
        active = con.execute(f"SELECT COUNT(*) FROM worker_runs WHERE {scope} AND status='running' AND lease_until>?",
                             (country,now.timestamp())).fetchone()[0]
        pending = con.execute(f"SELECT COUNT(*) FROM worker_runs WHERE {scope} AND status='needs_reconciliation'",
                              (country,)).fetchone()[0]
        fields = "id AS execution_id, plan_id, status, created_at, error_code, json_extract(spec_json,'$.provider') AS provider"
        runs = [dict(row) for row in con.execute(f"SELECT {fields} FROM worker_runs WHERE {scope} ORDER BY created_at DESC,id LIMIT 10",
                                               (country,))]
        alerts = [dict(row) for row in con.execute(f"""SELECT {fields} FROM worker_runs WHERE {scope}
            AND status IN ('failed','blocked','needs_reconciliation') ORDER BY created_at DESC,id LIMIT 10""",(country,))]
        result = dict(active_runs=active,needs_reconciliation=pending,recent_runs=runs,alerts=alerts,worker_partial=False)
        try:
            maximum = policy(registry)
            used, reset = AcraCQuota(maximum).day_usage(con,now)
            result['daily_acra_budget'] = dict(maximum=maximum,used=used,remaining=max(0,maximum-used),resets_at=reset.isoformat())
        except (WorkerError, RightsError, sqlite3.Error):
            pass
    return result


def install(app, *, require, ok, candidates, formal, registry):
    @app.get('/v1/experience/summary')
    def summary(request:Request, country_code:str=Query(pattern='^[A-Z]{2}$'), principal=Depends(require('read'))):
        if country_code != 'SG' or country_code not in principal.countries or principal.role != 'admin':
            raise ApiError('scope_forbidden',403)
        result = dict(country_code=country_code,candidate_basis='authorized_acra_cases',candidate_count=None,
            observed_candidates=None,pending_review=None,partial=True,today_added=None,review_items=[],recent_runs=[],alerts=[],
            active_runs=None,needs_reconciliation=None,worker_partial=True,formal_leads=None,converted_leads=None,
            formal_counts_partial=True,daily_acra_budget=None,network_requests=0)
        try:
            store = candidates(principal,content=False)
            if store is not None:
                count, pending = store.workbench_counts()
                result.update(candidate_count=count,pending_review=pending,partial=False)
        except (ApiError, CandidateError, RightsError, sqlite3.Error, OSError):
            pass
        try:
            result.update(_worker_metrics(app.state.settings.isolated_root.resolve(),registry,country_code))
        except (WorkerError, RightsError, sqlite3.Error, OSError):
            pass
        try:
            result.update(formal.workbench_counts(principal, complete_only=True))
        except (ApiError, LeadError, sqlite3.Error, OSError, ValueError):
            pass
        return ok(request,result)
