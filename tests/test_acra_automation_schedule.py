"""Fixed-clock checks for the existing Worker calendar as used by ACRA automation."""
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from verdantrock_leads.worker.acra_automation_schedule import (
    AcraAutomationSchedule,
    evaluate_schedule,
)


def at(day, hour=0, minute=0, second=0):
    return datetime(2026, 11, day, hour, minute, second, tzinfo=UTC)


def test_automation_defaults_to_off_and_never_selects_a_slot_when_disabled():
    settings = AcraAutomationSchedule()
    assert settings.model_dump() == {
        'enabled': False,
        'timezone': 'Asia/Shanghai',
        'local_time': '08:00',
        'missed_policy': 'skip',
        'shards': ['Others'],
        'background': False,
    }
    decision = evaluate_schedule(settings, now=at(29), next_run_at=at(29))
    assert decision.next_run_at is None
    assert decision.due_at is None
    assert decision.occurrence_key is None


@pytest.mark.parametrize('change', [
    {'timezone': 'invalid/timezone'},
    {'local_time': '8:00'},
    {'local_time': '24:00'},
    {'local_time': '08:60'},
    {'local_time': '08:00:01'},
    {'missed_policy': 'all'},
    {'shards': []},
    {'shards': ['A', 'A']},
    {'shards': ['*']},
    {'shards': ['A', 'C', 'Others', 'A']},
    {'enabled': 'true'},
    {'background': 'false'},
    {'local_times': ['08:00']},
    {'local_times': ['08:00', '08:00']},
    {'local_times': ['08:00', '24:00']},
    {'local_times': ['08:00', '09:00', '10:00', '11:00', '12:00']},
])
def test_settings_validate_bounded_cadence_and_shards(change):
    with pytest.raises(ValidationError):
        AcraAutomationSchedule(**change)


def test_initialize_from_current_time_and_do_not_replay_disabled_interval():
    settings = AcraAutomationSchedule(enabled=True, missed_policy='coalesce')
    decision = evaluate_schedule(settings, now=at(29, 0, 5), next_run_at=None)
    assert decision.next_run_at == at(30)
    assert decision.due_at is None
    assert decision.occurrence_key is None


def test_uses_local_date_in_original_daily_occurrence_key():
    settings = AcraAutomationSchedule(enabled=True, local_time='00:00')
    decision = evaluate_schedule(settings, now=at(28, 16), next_run_at=None)
    assert decision.due_at == at(28, 16)
    assert decision.occurrence_key == 'daily:2026-11-29'
    assert decision.next_run_at == at(29, 16)


def test_advanced_cursor_survives_restart_and_clock_rollback():
    settings = AcraAutomationSchedule(enabled=True)
    decision = evaluate_schedule(settings, now=at(29), next_run_at=at(29))
    assert decision.occurrence_key == 'daily:2026-11-29'
    persisted = decision.next_run_at.isoformat()
    for now in (at(29), at(28, 23), at(29, 0, 1)):
        restart = evaluate_schedule(settings, now=now, next_run_at=datetime.fromisoformat(persisted))
        assert restart.next_run_at == at(30)
        assert restart.due_at is None
        assert restart.occurrence_key is None


@pytest.mark.parametrize(('policy', 'now', 'due_at'), [
    ('skip', at(29, 0, 1), at(29)),
    ('skip', at(29, 0, 1, 1), None),
    ('coalesce', at(29, 1), at(29)),
    ('coalesce', at(29, 1, 0, 1), None),
])
def test_a_forward_jump_only_considers_latest_slot_within_policy_window(policy, now, due_at):
    settings = AcraAutomationSchedule(enabled=True, missed_policy=policy)
    decision = evaluate_schedule(settings, now=now, next_run_at=at(21))
    assert decision.next_run_at == at(30)
    assert decision.due_at == due_at
    assert decision.occurrence_key == ('daily:2026-11-29' if due_at is not None else None)


def test_dst_missing_time_skips_day():
    settings = AcraAutomationSchedule(enabled=True, timezone='America/New_York', local_time='02:30')
    now = datetime(2026, 3, 8, tzinfo=UTC)
    decision = evaluate_schedule(settings, now=now, next_run_at=None)
    assert decision.next_run_at == datetime(2026, 3, 9, 6, 30, tzinfo=UTC)
    assert decision.occurrence_key is None


def test_dst_overlap_uses_first_fold_and_does_not_repeat():
    settings = AcraAutomationSchedule(enabled=True, timezone='America/New_York', local_time='01:30')
    first = at(1, 5, 30)
    planned = evaluate_schedule(settings, now=first - timedelta(minutes=30), next_run_at=None)
    assert planned.next_run_at == first
    dispatch = evaluate_schedule(settings, now=first, next_run_at=planned.next_run_at)
    assert dispatch.occurrence_key == 'daily:2026-11-01'
    assert dispatch.next_run_at == at(2, 6, 30)
    second = evaluate_schedule(settings, now=at(1, 6, 30), next_run_at=dispatch.next_run_at)
    assert second.occurrence_key is None
    assert second.next_run_at == dispatch.next_run_at


def test_rejects_naive_clocks_and_cursor_that_does_not_match_a_scheduled_slot():
    settings = AcraAutomationSchedule(enabled=True)
    with pytest.raises(ValueError, match='aware_clock_required'):
        evaluate_schedule(settings, now=at(29).replace(tzinfo=None), next_run_at=None)
    with pytest.raises(ValueError, match='aware_clock_required'):
        evaluate_schedule(settings, now=at(29), next_run_at=at(29).replace(tzinfo=None))
    with pytest.raises(ValueError, match='schedule_cursor_mismatch'):
        evaluate_schedule(settings, now=at(29), next_run_at=at(28, 0, 1))


def test_multi_slot_occurrences_remain_distinct_on_the_same_local_day():
    settings = AcraAutomationSchedule(enabled=True, local_times=['13:30', '08:00'])
    assert settings.schedule_times == ('08:00', '13:30')
    first = evaluate_schedule(settings, now=at(29), next_run_at=None)
    assert first.occurrence_key == 'daily:2026-11-29/08:00'
    assert first.next_run_at == at(29, 5, 30)
    same = evaluate_schedule(settings, now=at(29, 0, 1), next_run_at=first.next_run_at)
    assert same.occurrence_key is None
    second = evaluate_schedule(settings, now=at(29, 5, 30), next_run_at=first.next_run_at)
    assert second.occurrence_key == 'daily:2026-11-29/13:30'
    assert second.next_run_at == at(30)


def test_multi_slot_catchup_coalesces_to_only_latest_recent_slot():
    settings = AcraAutomationSchedule(enabled=True, local_times=['08:00', '13:30'], missed_policy='coalesce')
    due = evaluate_schedule(settings, now=at(29, 6), next_run_at=at(21))
    assert due.occurrence_key == 'daily:2026-11-29/13:30'
    assert due.next_run_at == at(30)


def test_host_keeps_legacy_identity_and_uses_one_key_per_utc_slot(monkeypatch):
    from contextlib import nullcontext
    from pathlib import Path
    from types import SimpleNamespace
    from uuid import UUID

    from verdantrock_leads.lead_collection.contracts import stable_id

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    import dev_acra_automation as host

    old = AcraAutomationSchedule(enabled=True)
    current = AcraAutomationSchedule(enabled=True, local_times=['08:00', '13:30'])
    original = stable_id('acra-standing-daily','workspace','daily:2026-11-29')

    def connect():
        return nullcontext(SimpleNamespace(execute=lambda *_: SimpleNamespace(fetchall=lambda: [(original,)])))

    registry = SimpleNamespace(binding={'workspace_id':'workspace'}, management=SimpleNamespace(connect=connect))
    monkeypatch.setattr(host, '_batch', lambda *_: ({'delegation':{'schedule_revision':'legacy'}},'owner'))
    monkeypatch.setattr(host, '_verified_decision', lambda *_: ({'settings':old.model_dump()},'owner'))
    first_due = evaluate_schedule(current, now=at(29), next_run_at=None).due_at
    assert host._schedule_operation(registry, first_due) == UUID(original)
    extra_due = evaluate_schedule(current, now=at(29,5,30), next_run_at=None).due_at
    extra = host._schedule_operation(registry, extra_due)
    assert extra != UUID(original)
    switched_timezone = AcraAutomationSchedule(enabled=True,timezone='UTC',local_time='05:30')
    switched_due = evaluate_schedule(switched_timezone, now=at(29,5,30), next_run_at=None).due_at
    assert host._schedule_operation(registry, switched_due) == extra


@pytest.mark.parametrize(('old', 'new', 'due', 'legacy_day', 'reused'), [
    (AcraAutomationSchedule(enabled=True, local_time='00:30'),
     AcraAutomationSchedule(enabled=True, timezone='UTC', local_time='16:30'),
     at(28, 16, 30), '2026-11-29', True),
    (AcraAutomationSchedule(enabled=True, timezone='America/New_York', local_time='01:30'),
     AcraAutomationSchedule(enabled=True, timezone='UTC', local_time='06:30'),
     at(1, 6, 30), '2026-11-01', False),
])
def test_host_matches_legacy_occurrences_by_utc_instant(monkeypatch, old, new, due, legacy_day, reused):
    from contextlib import closing, nullcontext
    from pathlib import Path
    import sqlite3
    from types import SimpleNamespace
    from uuid import UUID

    from verdantrock_leads.lead_collection.contracts import stable_id

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    import dev_acra_automation as host

    legacy = stable_id('acra-standing-daily', 'workspace', f'daily:{legacy_day}')
    utc_slot = stable_id('acra-standing-daily', 'workspace', f'utc:{due.isoformat()}')
    monkeypatch.setattr(host, '_batch', lambda *_: ({'delegation': {'schedule_revision': 'legacy'}}, 'owner'))
    monkeypatch.setattr(host, '_verified_decision', lambda *_: ({'settings': old.model_dump()}, 'owner'))

    with closing(sqlite3.connect(':memory:')) as con:
        con.execute('CREATE TABLE objects(kind TEXT, natural_key TEXT)')
        con.execute('INSERT INTO objects VALUES (?,?)', (host.PLAN_KIND, legacy))
        registry = SimpleNamespace(binding={'workspace_id': 'workspace'},
                                   management=SimpleNamespace(connect=lambda: nullcontext(con)))
        new_due = evaluate_schedule(new, now=due, next_run_at=None).due_at
        assert new_due == due
        assert host._schedule_operation(registry, new_due) == UUID(legacy if reused else utc_slot)


def test_host_resumes_only_bound_unexpired_batch_after_dispatch_grace(monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace
    from uuid import uuid4

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    import dev_acra_automation as host

    conf = {'settings': AcraAutomationSchedule(enabled=True).model_dump(), 'activated_at': at(28, 23, 59).isoformat(),
            'grant_revision': 'grant', 'revision': 'config'}
    registry = SimpleNamespace(clock=lambda: at(29,0,2))
    previous = uuid4()
    draft = {'batch_id': str(previous), 'valid_until': at(29,0,15).isoformat(),
             'delegation': {'trigger':'schedule', 'schedule_revision':'config'}}
    progress = {'state': 'running', 'children': [{'status':'queued'}]}
    dispatches = []
    monkeypatch.setattr(host, '_targets', lambda *_,**__: (None,{'candidate':'stub'},registry,None))
    monkeypatch.setattr(host, 'configuration', lambda _: conf)
    monkeypatch.setattr(host, 'standing', lambda _: ({'revision':'grant','scope':{'max_daily_slots':1,'max_records':10}},'owner'))
    monkeypatch.setattr(host, 'last_batch', lambda _: (draft,'owner'))
    monkeypatch.setattr(host, 'CandidateStore', lambda _: None)
    monkeypatch.setattr(host, 'summary', lambda *_,**__: progress)
    monkeypatch.setattr(host, '_start', lambda *args,**kwargs: dispatches.append((args,kwargs)))

    host.scheduled_tick('directory','connection')
    assert len(dispatches)==1
    assert dispatches[0][0]==('directory','connection',previous,['Others'],10)
    assert dispatches[0][1]==dict(mode='schedule',settings_revision='config',
                                queries=AcraAutomationSchedule().industry_queries,allow_dispatch=None)
    progress['children'][0]['status']='running'
    host.scheduled_tick('directory','connection')
    assert len(dispatches)==1
    progress['children'][0]['status']='queued'
    draft['valid_until']=at(29,0,1).isoformat()
    host.scheduled_tick('directory','connection')
    assert len(dispatches)==1


def test_normal_host_only_resumes_existing_manual_queue_once_budget_opens(monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace
    from uuid import uuid4

    from verdantrock_leads.worker.collection_live import STANDING_QUEUE

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    import dev_acra_automation as host

    identity=uuid4()
    registry=SimpleNamespace(clock=lambda:at(29))
    draft={'batch_id':str(identity),'delegation':{'trigger':'manual','queue':STANDING_QUEUE}}
    progress={'state':'waiting_budget','children':[{'status':'queued'}]}
    dispatches=[]
    monkeypatch.setattr(host,'_targets',lambda *_,**__: (None,{'candidate':'stub'},registry,None))
    monkeypatch.setattr(host,'configuration',lambda _:None)
    monkeypatch.setattr(host,'last_batch',lambda _:(draft,'owner'))
    monkeypatch.setattr(host,'CandidateStore',lambda _:None)
    monkeypatch.setattr(host,'summary',lambda *_,**__:progress)
    monkeypatch.setattr(host,'_start',lambda *args,**kwargs: dispatches.append((args,kwargs)))

    host.scheduled_tick('directory','connection',resume_manual=True)
    assert not dispatches
    progress['state']='running'
    host.scheduled_tick('directory','connection')
    assert not dispatches
    host.scheduled_tick('directory','connection',resume_manual=True)
    assert dispatches==[(('directory','connection',identity,(),0),
                         {'mode':'manual','resume_manual':True,'allow_dispatch':None})]
    host.scheduled_tick('directory','connection',resume_manual=True,allow_dispatch=lambda:False)
    assert len(dispatches)==1


def test_host_shutdown_blocks_next_child_without_changing_batch(monkeypatch):
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    import dev_acra_automation as host

    open_window=[True]
    decisions=[]

    def dispatch(*_,allow_next):
        decisions.append(allow_next())
        open_window[0]=False
        decisions.append(allow_next())

    monkeypatch.setattr(host,'CandidateStore',lambda _:None)
    monkeypatch.setattr(host,'_dispatch',dispatch)
    host._dispatch_batch(None,None,{'candidate':'stub'}, {'delegation':{'trigger':'manual'}},'owner',
                         allow_dispatch=lambda:open_window[0])
    assert decisions==[True,False]


def test_dispatch_rechecks_window_after_durable_staging(monkeypatch, tmp_path):
    from pathlib import Path
    from types import SimpleNamespace

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    import dev_acra_collection as host

    execution = 'exact-child'
    child = {'execution': execution}
    draft = {'seal': {}, 'children': [child]}
    registry = SimpleNamespace(binding={})
    worker = SimpleNamespace()
    candidate = tmp_path / 'candidate.sqlite3'
    stores = {'protocol': tmp_path / 'protocol.sqlite3', 'candidate': candidate}
    progress = {'state': 'running', 'children': [{'execution_id': execution, 'status': 'queued'}]}
    window_open = True
    close_during_staging = True
    claims = []
    stages = []

    def stage(_worker, _draft, selected):
        nonlocal window_open
        assert selected is child
        stages.append(selected['execution'])
        if close_during_staging:
            window_open = False
        return selected['execution']

    monkeypatch.setattr(host, 'ObservedStoreSeal', lambda *_: 'checked-seal')
    monkeypatch.setattr(host, 'BatchStore', lambda _: None)
    monkeypatch.setattr(host, 'make_engine', lambda _: SimpleNamespace(dispose=lambda: None))
    monkeypatch.setattr(host, 'summary', lambda *_, **__: progress)
    monkeypatch.setattr(host, 'CollectionLiveApproval', lambda *_: SimpleNamespace(stage=stage))
    monkeypatch.setattr(host, 'load_acra', lambda _: None)
    monkeypatch.setattr(host, 'load_batch_config', lambda _: None)
    monkeypatch.setattr(host, 'ProviderRegistry', SimpleNamespace(for_acra_c_pilot=lambda *_: SimpleNamespace(adapter=SimpleNamespace())))
    monkeypatch.setattr(host, 'Worker', lambda *_, **__: SimpleNamespace(run_once=lambda **kw: claims.append(kw['execution_id'])))

    assert host._dispatch(worker, registry, stores, draft, 'owner', None, None,
                          allow_next=lambda: window_open) == progress
    assert stages == [execution]
    assert claims == []
    window_open, close_during_staging = True, False
    host._dispatch(worker, registry, stores, draft, 'owner', None, None, allow_next=lambda: window_open)
    assert stages == [execution, execution]
    assert claims == [execution]


def test_normal_host_rechecks_window_and_background_before_each_child(monkeypatch, tmp_path):
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    import dev_acra_automation as host
    import dev_acra_wide_review as native

    class TickOnce:
        def __init__(self):
            self.waited = False
            self.stopped = False

        def wait(self, interval):
            if interval != 5:
                return False
            completed = self.waited
            self.waited = True
            return completed

        def is_set(self):
            return self.stopped

        def set(self):
            self.stopped = True

    class InlineThread:
        def __init__(self, *, target, name):
            self.start = target if name == 'acra-standing-scheduler' else lambda: None

        def join(self):
            pass

    open_window, background = True, False
    decisions = []

    def tick(*_, allow_dispatch, **__):
        nonlocal open_window, background
        decisions.append(allow_dispatch())
        open_window = False
        decisions.append(allow_dispatch())
        background = True
        decisions.append(allow_dispatch())
        background = False

    monkeypatch.setattr(host, 'Event', TickOnce)
    monkeypatch.setattr(host, 'Thread', InlineThread)
    monkeypatch.setattr(host, 'check_artifact', lambda: 'artifact')
    monkeypatch.setattr(host, 'artifact_path', lambda artifact: artifact)
    monkeypatch.setattr(host, 'existing_dev_window', lambda *_: open_window)
    monkeypatch.setattr(host, 'validate_local', lambda _: 'connection')
    monkeypatch.setattr(host, 'background_enabled', lambda *_: background)
    monkeypatch.setattr(host, 'wide_background_enabled', lambda *_: False)
    monkeypatch.setattr(native, 'wide_campaign_tick', lambda *_, **__: None)
    monkeypatch.setattr(host, 'scheduled_tick', tick)

    assert host.window_scheduler(tmp_path, 'connection', lambda: 42) == 42
    assert decisions == [True, False, True]


def test_wide_background_does_not_enable_daily_dispatch(monkeypatch, tmp_path):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    import dev_acra_automation as host
    import dev_acra_wide_review as native

    class DesktopClose:
        ticks = iter([False, True])
        stopped = False

        def wait(self, interval):
            return next(self.ticks) if interval == 5 else False

        def is_set(self):
            return self.stopped

        def set(self):
            self.stopped = True

    calls = []
    background = [True]

    def wide_tick(*args, allow_dispatch, **kwargs):
        calls.append(('wide', allow_dispatch()))
        background[0] = False
        calls.append(('wide_after_disable', allow_dispatch()))

    class InlineThread:
        def __init__(self, *, target, name):
            self.start = target if name == 'acra-standing-scheduler' else lambda: None

        def join(self):
            pass

    monkeypatch.setattr(host, 'Event', DesktopClose)
    monkeypatch.setattr(host, 'Thread', InlineThread)
    monkeypatch.setattr(host, 'check_artifact', lambda: 'artifact')
    monkeypatch.setattr(host, 'artifact_path', lambda artifact: artifact)
    monkeypatch.setattr(host, 'existing_dev_window', lambda *_: False)
    monkeypatch.setattr(host, 'validate_local', lambda _: 'connection')
    monkeypatch.setattr(host, 'background_enabled', lambda *_: False)
    monkeypatch.setattr(host, 'wide_background_enabled', lambda *_: background[0])
    monkeypatch.setattr(native, 'wide_campaign_tick', wide_tick)
    monkeypatch.setattr(host, 'scheduled_tick', lambda *_, allow_dispatch, **__: calls.append(('daily', allow_dispatch())))

    assert host.window_scheduler(tmp_path, 'connection', lambda: 42) == 42
    assert calls == [('wide', True), ('wide_after_disable', False), ('daily', False)]


def test_retire_previous_build_only_after_window_closes(monkeypatch, tmp_path):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    import dev_acra_automation as host

    visible = iter([True, False])
    builds = iter([{'desktop_sha256':'r20'}, {'desktop_sha256':'r21'}])
    retired = []
    class SchedulerThread:
        def __init__(self, *, name, target):
            self.name = name
        def start(self):
            pass
        def join(self):
            retired.append(self.name)

    monkeypatch.setattr(host, 'Thread', SchedulerThread)
    monkeypatch.setattr(host, 'check_artifact', lambda:next(builds))
    monkeypatch.setattr(host, 'artifact_path', lambda profile:profile['desktop_sha256'])
    monkeypatch.setattr(host, 'existing_dev_window', lambda *_:next(visible))
    monkeypatch.setattr(host.workspaces, 'read_json', lambda _:dict(desktop_sha256='r21'))
    monkeypatch.setattr(host, 'validate_local', lambda _:pytest.fail('must retire before new dispatch'))
    assert host.window_scheduler(tmp_path, {}, lambda:42, desktop_sha256='r20') == 42
    assert retired == ['acra-standing-scheduler','overture-source-work']
