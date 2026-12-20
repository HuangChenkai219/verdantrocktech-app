"""Bounded daily ACRA scheduling using the Worker calendar and occurrence identity."""
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator, model_validator

from ..b2b_sources.acra.collection_plan import SHARDS, IndustryQuery, exact_queries
from ..b2b_sources.models import SafeModel
from .contracts import DailySchedule
from .schedule import DEV_LOCAL_CATCH_UP_SECONDS, UTC, dispatch_due, latest_due, next_occurrence


MAX_DAILY_SLOTS = 4
LocalTime = Annotated[str, Field(pattern=r'^[0-9]{2}:[0-9]{2}$')]


class AcraAutomationSchedule(SafeModel):
    enabled: bool = Field(default=False, strict=True)
    timezone: str = Field(default='Asia/Shanghai', min_length=1, max_length=80)
    local_time: LocalTime = '08:00'
    local_times: list[LocalTime] | None = Field(default=None, min_length=2, max_length=MAX_DAILY_SLOTS,
                                               exclude_if=lambda value: value is None)
    missed_policy: Literal['skip', 'coalesce'] = 'skip'
    shards: list[str] = Field(default_factory=lambda: ['Others'], min_length=1, max_length=27)
    background: bool = Field(default=False, strict=True)
    joint_overture: bool = Field(default=False, strict=True, exclude_if=lambda value:not value)
    query: IndustryQuery | None = Field(default=None, exclude_if=lambda value: value is None)
    queries: list[IndustryQuery] | None = Field(default=None, min_length=1, max_length=20,
                                                exclude_if=lambda value: value is None)

    @model_validator(mode='after')
    def validate_queries(self):
        exact_queries(self.query, self.queries)
        return self

    @property
    def industry_queries(self):
        return exact_queries(self.query, self.queries)

    @field_validator('timezone')
    @classmethod
    def known_timezone(cls, value: str) -> str:
        return DailySchedule.known_zone(value)

    @field_validator('local_time')
    @classmethod
    def valid_local_time(cls, value: str) -> str:
        DailySchedule.valid_time(value + ':00')
        return value

    @field_validator('local_times')
    @classmethod
    def valid_local_times(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        if len(set(value)) != len(value):
            raise ValueError('duplicate_time')
        return sorted(cls.valid_local_time(item) for item in value)

    @property
    def schedule_times(self) -> tuple[str, ...]:
        return tuple(self.local_times) if self.local_times else (self.local_time,)

    @field_validator('shards')
    @classmethod
    def distinct_shards(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value) or set(value)-set(SHARDS):
            raise ValueError('duplicate_shard')
        return value


@dataclass(frozen=True)
class ScheduleDecision:
    next_run_at: datetime | None
    due_at: datetime | None = None
    occurrence_key: str | None = None


def occurrence_keys(settings: AcraAutomationSchedule, due_at: datetime) -> tuple[str, str]:
    """Return historic daily and new per-slot identities for the same instant."""
    local = due_at.astimezone(ZoneInfo(settings.timezone))
    daily = 'daily:' + local.date().isoformat()
    return daily, daily + '/' + local.strftime('%H:%M')


def evaluate_schedule(
    settings: AcraAutomationSchedule,
    *,
    now: datetime,
    next_run_at: datetime | None,
) -> ScheduleDecision:
    """Select at most one slot and return the UTC cursor to persist with dispatch.

    Initialize with no cursor when saving a new schedule. After a restart use
    the persisted cursor, which stays fixed if the wall clock moves backward.
    """
    if now.utcoffset() is None or (next_run_at is not None and next_run_at.utcoffset() is None):
        raise ValueError('aware_clock_required')
    if not settings.enabled:
        return ScheduleDecision(None)

    now = now.astimezone(UTC)
    zone = ZoneInfo(settings.timezone)
    anchor = next_run_at if next_run_at is not None else now
    schedule = DailySchedule(
        timezone=settings.timezone,
        local_time=settings.local_time + ':00',
        local_times=[time + ':00' for time in settings.schedule_times],
        anchor_date=anchor.astimezone(zone).date(),
        missed_policy=settings.missed_policy,
    )
    cursor = next_occurrence(schedule, anchor.astimezone(UTC), inclusive=True)
    if next_run_at is not None and cursor != next_run_at.astimezone(UTC):
        raise ValueError('schedule_cursor_mismatch')
    if now < cursor:
        return ScheduleDecision(cursor)

    # An on-time slot can run even if earlier slots were skipped while offline.
    first_due = latest_due(schedule, cursor, now) if settings.missed_policy == 'skip' else cursor
    due = dispatch_due(schedule, first_due, now, catch_up_limit=DEV_LOCAL_CATCH_UP_SECONDS)
    following = next_occurrence(schedule, now)
    if due is None:
        return ScheduleDecision(following)
    daily, slot = occurrence_keys(settings, due)
    return ScheduleDecision(following, due, slot if settings.local_times else daily)
