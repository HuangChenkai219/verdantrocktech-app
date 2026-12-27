"""Process-safe quota reservation. Attempt costs are upper estimates, not invoices."""
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID
import sqlite3
import time
from .config import Limits
from .types import ProviderError


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def insert_usage(con, provider, run_id, created_at, operation, sku, cost, scheduled_at):
    """The original request fact, shared by both legacy and governed reservation."""
    return con.execute("""INSERT INTO provider_usage
        (provider,run_id,created_at,operation,sku,cost_microusd,status,scheduled_at)
        VALUES (?,?,?,?,?,?,'reserved',?)""",
        (provider,run_id,created_at,operation,sku,cost,scheduled_at)).lastrowid


def _require_legacy_writer(con):
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='usage_governed_insert'").fetchone():
        raise ProviderError('usage_governed_writer_required')


class UsageLedger:
    def __init__(self, path: Path, initialize: bool = True, reservation_guard=None, clock=None,
                 reservation_recorder=None):
        self.path = Path(path)
        self.reservation_guard = reservation_guard
        self.clock = clock
        self.reservation_recorder = reservation_recorder
        if initialize:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(self.connect()) as con, con:
                con.execute("CREATE TABLE IF NOT EXISTS provider_usage (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                            "provider TEXT NOT NULL, run_id TEXT NOT NULL, created_at TEXT NOT NULL, "
                            "operation TEXT NOT NULL, sku TEXT NOT NULL, cost_microusd INTEGER NOT NULL, status TEXT NOT NULL, "
                            "scheduled_at REAL NOT NULL DEFAULT 0)")

    def connect(self):
        return sqlite3.connect(self.path, timeout=30)

    def reserve_map_view(self, run_id: str, operation: str) -> int:
        """Only for a signed, foreground OpenFreeMap renderer. Not a collection allowance."""
        if self.reservation_guard is None or operation not in ('view','metadata','style'):
            raise ProviderError('map_scope_required')
        try:
            if str(UUID(run_id))!=run_id:raise ValueError
        except (ValueError,TypeError,AttributeError):
            raise ProviderError('invalid_run_id') from None
        return self._reserve('openfreemap',run_id,operation,'interactive',0,
            Limits(max_requests_per_run=1,min_interval_seconds=.10,monthly_budget_usd=0),interactive=True)

    def reserve(self, provider: str, run_id: str, operation: str, sku: str,
                cost: int, limits: Limits) -> int:
        """Reserve before sending even retries. SQLite immediate transaction avoids race overspend."""
        return self._reserve(provider,run_id,operation,sku,cost,limits)

    def _reserve(self,provider,run_id,operation,sku,cost,limits,*,interactive=False):
        if interactive and (provider!='openfreemap' or sku!='interactive' or cost!=0 or self.reservation_guard is None):
            raise ProviderError('map_scope_required')
        if cost < 0:
            raise ProviderError("invalid_price")
        observed = self.clock().astimezone(timezone.utc) if self.clock else datetime.now(timezone.utc)
        now = observed.isoformat()
        request_time = observed.timestamp()
        with closing(self.connect()) as con, con:
            con.execute("BEGIN IMMEDIATE")
            _require_legacy_writer(con)
            # Optional owning application gate shares this reservation transaction.
            # Legacy providers retain their existing behavior when no gate is set.
            if self.reservation_guard is not None:
                self.reservation_guard(con, provider, run_id, operation, cost)
            count = con.execute("SELECT count(*) FROM provider_usage WHERE provider=? AND run_id=?",
                                (provider, run_id)).fetchone()[0]
            daily = con.execute("SELECT count(*) FROM provider_usage WHERE provider=? AND substr(created_at,1,10)=?",
                                (provider, now[:10])).fetchone()[0]
            monthly = con.execute("SELECT coalesce(sum(cost_microusd),0) FROM provider_usage WHERE provider=? AND substr(created_at,1,7)=?",
                                  (provider, now[:7])).fetchone()[0]
            if count >= limits.max_requests_per_run:
                raise ProviderError("run_quota")
            if not interactive and daily >= limits.max_requests_per_day:
                raise ProviderError("daily_quota")
            if Decimal(monthly + cost) > Decimal(str(limits.monthly_budget_usd)) * 1000000:
                raise ProviderError("monthly_budget")
            previous_slot = con.execute("SELECT coalesce(max(scheduled_at),0) FROM provider_usage WHERE provider=?",(provider,)).fetchone()[0]
            scheduled = max(request_time, previous_slot + limits.min_interval_seconds)
            if scheduled - request_time > 60:
                raise ProviderError("rate_limit_busy")
            ticket = insert_usage(con,provider,run_id,now,operation,sku,cost,scheduled)
            if self.reservation_recorder is not None:
                self.reservation_recorder(con,ticket)
            return ticket

    def wait_seconds(self, reservation: int) -> float:
        with closing(self.connect()) as con, con:
            slot = con.execute("SELECT scheduled_at FROM provider_usage WHERE id=?",(reservation,)).fetchone()[0]
        request_time = self.clock().timestamp() if self.clock else time.time()
        return max(0, slot - request_time)

    def finish(self, reservation: int, status: str, *, expected: tuple[str,str,str] | None = None) -> None:
        if status not in {"ok", "http_error", "network_error", "format_error", "response_limit"}:
            raise ProviderError("invalid_usage_status")
        with closing(self.connect()) as con, con:
            con.execute("BEGIN IMMEDIATE")
            _require_legacy_writer(con)
            if expected is None:
                con.execute("UPDATE provider_usage SET status=? WHERE id=?", (status, reservation))
            else:
                # A late receipt may settle only its own still-reserved operation.
                changed=con.execute("""UPDATE provider_usage SET status=? WHERE id=? AND status='reserved'
                    AND provider=? AND run_id=? AND operation=?""",(status,reservation,*expected))
                if changed.rowcount!=1:
                    raise ProviderError('usage_reservation_conflict')

    def summary(self, provider: str | None = None, run_id: str | None = None) -> dict:
        clauses, args = [], []
        for key, value in (("provider", provider), ("run_id", run_id)):
            if value:
                clauses.append(f"{key}=?")
                args.append(value)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with closing(self.connect()) as con, con:
            requests, cost = con.execute("SELECT count(*),coalesce(sum(cost_microusd),0) FROM provider_usage" + where, args).fetchone()
            rows = con.execute("SELECT provider,sku,status,count(*),sum(cost_microusd) FROM provider_usage" + where +
                               " GROUP BY provider,sku,status", args).fetchall()
        return {"requests": requests, "estimated_usd": float(Decimal(cost) / 1000000),
                "cost_basis": "paid_tier_snapshot_2026-10-09_no_free_credit_assumed_all_attempts",
                "by_sku": [{"provider":p,"sku":s,"status":t,"attempts":n,"estimated_usd":c/1000000}
                           for p,s,t,n,c in rows]}
