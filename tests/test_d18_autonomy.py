"""D18 isolated original-Worker integration. No network or formal data."""
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor

import pytest

from verdantrock_leads.api.auth import ApiError, Principal
from verdantrock_leads.management.contracts import EmployeeWrite, ConfigurationWrite
from verdantrock_leads.management.service import ManagementService
from verdantrock_leads.worker.service import WorkerService
from verdantrock_leads.worker.runtime import Worker
from verdantrock_leads.worker.contracts import WorkerError
from test_m1_application import stores


@pytest.fixture
def env(tmp_path):
    from verdantrock_leads.worker.autonomy import CollectionControlService
    now = [datetime(2026, 10, 24, 1, tzinfo=timezone.utc)]
    worker = WorkerService.create(tmp_path/'worker.sqlite3', clock=lambda: now[0])
    management = ManagementService.create(tmp_path/'management.sqlite3', isolated_root=tmp_path)
    actors = {}
    for role in ('admin', 'researcher'):
        row = management.bootstrap_employee(EmployeeWrite(issuer='https://fixture.invalid', subject=role,
            display_name=role, role=role, countries=['SG', 'MY']))
        actors[role] = Principal(employee_id=row['id'], role=role, countries=['SG', 'MY'])
    rows = management.configuration(actors['admin'], 'configuration', [
        ConfigurationWrite(kind='country', value=dict(code='SG', name='Singapore')),
        ConfigurationWrite(kind='country', value=dict(code='MY', name='Malaysia')),
        ConfigurationWrite(kind='industry', value=dict(key='concrete', name='Concrete')),
    ])['items']
    control = CollectionControlService(worker, management)
    definition = dict(name='SYNTHETIC two countries', targets=[dict(country_code='SG', regions=[]),
        dict(country_code='MY', regions=[])], industry_id=rows[2]['id'], keyword_ids=[],
        provider_ids=['fixture'], target_new_valid=10, max_requests=10, max_cost_microusd=0,
        daily_max_requests=10, daily_max_cost_microusd=0,
        schedule=dict(enabled=False, timezone='UTC', local_times=['09:00:00']))
    return dict(worker=worker, management=management, control=control, actors=actors, now=now,
        definition=definition, root=tmp_path)


def grant(e, **updates):
    from verdantrock_leads.worker.autonomy_contracts import OfflineGrant
    body=dict(employee_id=e['actors']['researcher'].employee_id, countries=['SG', 'MY'], provider_ids=['fixture'],
        valid_from=e['now'][0]-timedelta(seconds=1), valid_until=e['now'][0]+timedelta(days=2),
        max_requests=30, daily_max_requests=30, max_cost_microusd=0, daily_max_cost_microusd=0,
        maximum_runs=30, reason='Explicit synthetic offline delegation')
    body.update(updates)
    return e['control'].issue_grant(e['actors']['admin'], 'grant-create', OfflineGrant(**body))['resource']


def create(e, key='task-create', **updates):
    from verdantrock_leads.worker.autonomy_contracts import TaskDefinition
    return e['control'].create_task(e['actors']['researcher'], key,
        TaskDefinition(**dict(e['definition'], **updates)))


def test_d25_overdue_slot_expires_and_concurrent_recent_ticks_coalesce(env):
    grant(env)
    env['worker'].collection_only = True
    task = create(env, schedule=dict(enabled=True, timezone='UTC', local_times=['09:00:00','09:30:00']))['resource']
    env['now'][0] += timedelta(hours=10)
    assert env['worker'].tick() == []
    assert len(env['control'].task(env['actors']['researcher'],task['task_id'])['children']) == 2
    env['now'][0] += timedelta(hours=22, minutes=31)
    with ThreadPoolExecutor(4) as pool:
        batches=list(pool.map(lambda _: WorkerService(env['worker'].path,clock=lambda:env['now'][0],
            collection_only=True).tick(), range(4)))
    assert sum(map(len,batches))==2
    assert env['worker'].tick()==[]


def test_d25_configuration_revision_drift_blocks_existing_plan(env):
    grant(env)
    env['worker'].collection_only = True
    task = create(env)['resource']
    actor=env['actors']['admin']
    row=env['management'].get(env['definition']['industry_id'])
    env['management'].configuration(actor,'d25-industry-revision',[ConfigurationWrite(kind='industry',
        value=dict(row['value'],name='Revised concrete'))],row['id'],row['revision'])
    assert Worker(env['worker']).run_once() is False
    assert {env['worker'].run(child['run_id'])['error_code'] for child in task['children']} == {'configuration_changed'}
    assert create(env) == env['control'].operation(env['actors']['researcher'],'task-create')


def test_d25_workspace_auto_gate_does_not_change_manual_or_replay_disabled_slots(env):
    from verdantrock_leads.worker.autonomy import AUTOMATIC_GATE_ID
    from verdantrock_leads.worker.autonomy_contracts import TaskAction
    grant(env)
    worker=env['worker']; worker.collection_only=True
    control=env['control']; actor=env['actors']['admin']; why=TaskAction(reason='D25 fixed clock')
    task=create(env,schedule=dict(enabled=True,timezone='UTC',local_times=['09:00:00']))['resource']
    disabled=control.action(actor,'global-off',AUTOMATIC_GATE_ID,'0','auto_disable',why)
    env['now'][0]+=timedelta(hours=8,minutes=5)
    assert worker.tick()==[] and Worker(worker).run_once() and Worker(worker).run_once()
    assert control.action(actor,'global-off',AUTOMATIC_GATE_ID,'0','auto_disable',why)==disabled
    assert control.task(env['actors']['researcher'],task['task_id'])['next_run_at'] is None
    with pytest.raises(ApiError,match='revision_conflict'):
        control.action(actor,'stale',AUTOMATIC_GATE_ID,'0','auto_enable',why)
    control.action(actor,'global-on',AUTOMATIC_GATE_ID,'1','auto_enable',why)
    assert worker.tick()==[] and len(worker.history())==2


def test_missing_grant_and_real_provider_fail_closed(env):
    with pytest.raises(ApiError, match='authorization_missing'): create(env)
    grant(env)
    with pytest.raises(ApiError, match='real_network_disabled'): create(env, key='real-provider',provider_ids=['sg_acra'])
    with env['worker'].store.connect() as con:
        assert con.execute('SELECT count(*) FROM worker_collection_tasks').fetchone()[0] == 0
        assert con.execute('SELECT count(*) FROM worker_runs').fetchone()[0] == 0


def test_joint_sources_keep_distinct_runs_in_priority_order_and_resume(env):
    from verdantrock_leads.worker.autonomy import CollectionControlService

    worker = env['worker']
    env['control'] = CollectionControlService(worker, env['management'], fixture_providers=['fixture','fixture_b'])
    worker.set_source_policy('fixture_b', approved=True,license_version='fixture-v1')
    providers = ['fixture_b','fixture']
    grant(env, provider_ids=providers)
    task = create(env, provider_ids=providers, targets=[dict(country_code='SG')])['resource']
    assert [child['provider'] for child in task['children']] == providers
    assert task['automatic_enabled'] is False
    paused = action(env,task,'pause')
    assert not Worker(worker).run_once()
    worker = WorkerService(worker.path, clock=worker.clock)
    env['worker'] = worker
    env['control'] = CollectionControlService(worker,env['management'],bind=False)
    continued = action(env,paused,'continue')
    assert [child['run_id'] for child in continued['children']] == [child['run_id'] for child in task['children']]
    assert Worker(worker).run_once()
    assert worker.run(task['children'][0]['run_id'])['status'] == 'completed'
    assert worker.run(task['children'][1]['run_id'])['status'] == 'queued'
    assert Worker(worker).run_once()
    result=env['control'].task(env['actors']['researcher'],task['task_id'])
    assert result['counts']['offline_processed'] == 6 and result['counts']['real_net_new'] == 0
    assert result['usage']['actual_external_requests'] == 0
    stopped=action(env,result,'stop')
    assert stopped['status']=='stopped' and not Worker(worker).run_once()


def test_joint_schedule_spawns_one_run_per_provider_per_utc_slot(env):
    from verdantrock_leads.worker.autonomy import CollectionControlService

    worker=env['worker']
    env['control']=CollectionControlService(worker,env['management'],fixture_providers=['fixture','fixture_b'])
    worker.set_source_policy('fixture_b', approved=True,license_version='fixture-v1')
    grant(env, provider_ids=['fixture_b','fixture'])
    task=create(env,provider_ids=['fixture_b','fixture'],targets=[dict(country_code='SG')])['resource']
    assert Worker(worker).run_once() and Worker(worker).run_once()
    schedule=dict(enabled=True,timezone='UTC',local_times=['01:00:02','01:00:04'])
    action(env,task,'auto_enable',schedule=schedule)
    env['now'][0]+=timedelta(seconds=2)
    first=worker.tick()
    assert len(first)==2 and worker.tick()==[]
    assert [worker.run(i)['spec']['provider'] for i in first]==['fixture_b','fixture']
    assert Worker(worker).run_once() and Worker(worker).run_once()
    env['now'][0]+=timedelta(seconds=2)
    later=worker.tick()
    assert len(later)==2 and not set(later)&set(first)
    assert worker.tick()==[]
    assert Worker(worker).run_once() and Worker(worker).run_once()
    env['now'][0]+=timedelta(days=1,seconds=-2)
    following_day=worker.tick()
    assert len(following_day)==2 and not set(following_day)&(set(first)|set(later))
    assert worker.tick()==[]


def test_joint_budget_uses_each_original_provider_and_one_parent_ceiling(env):
    from verdantrock_leads.worker.autonomy import CollectionControlService

    worker=env['worker']
    env['control']=CollectionControlService(worker,env['management'],fixture_providers=['fixture','fixture_b'])
    worker.set_source_policy('fixture_b', approved=True,license_version='fixture-v1')
    providers=['fixture_b','fixture']
    grant(env, provider_ids=providers)
    create(env,provider_ids=providers,targets=[dict(country_code='SG')],max_requests=1,daily_max_requests=1)
    first,second=worker.claim('first'),worker.claim('second')

    def reserve(run, provider):
        ledger=worker.ledger(run['execution_id'],run['lease_token'])
        return ledger.reserve(provider,run['execution_id'],'fixture_request','offline_simulation',0,
                              worker.request_limits(run['execution_id']))

    with pytest.raises(WorkerError,match='real_network_disabled'):
        reserve(first,'fixture')
    assert isinstance(reserve(first,'fixture_b'),int)
    with pytest.raises(WorkerError,match='request_budget'):
        reserve(second,'fixture')
    assert worker.budget()['requests']==1


def test_parent_children_original_worker_receipt_and_synthetic_counts(env):
    grant(env); receipt=create(env); task=receipt['resource']
    assert len(task['children']) == 2 and task['automatic_enabled'] is False
    assert create(env) == receipt
    assert env['control'].operation(env['actors']['researcher'], 'task-create') == receipt
    with pytest.raises(ApiError, match='not_found'):
        env['control'].operation(env['actors']['admin'], 'task-create')
    assert Worker(env['worker']).run_once() and Worker(env['worker']).run_once()
    task=env['control'].task(env['actors']['researcher'], task['task_id'])
    assert task['counts'] == dict(real_net_new=0, offline_processed=6, processed_records=6,
        synthetic_generated=6, unknown=0, in_flight=0)
    assert task['quantities']['duplicates'] == task['quantities']['failed_runs'] == task['quantities']['skipped_runs'] == 0
    assert task['status'] == 'target_shortfall'


def test_independent_worker_rechecks_revocation_and_employee(env):
    g=grant(env); task=create(env)['resource']
    env['control'].revoke_grant(env['actors']['admin'], 'revoke', g['resource_id'], g['revision'], 'Revoke offline permission')
    independent=WorkerService(env['worker'].path, clock=env['worker'].clock)
    assert Worker(independent).run_once() is False
    assert all(r['status']=='blocked' for r in independent.history())


def test_shared_grant_budget_rolls_back_multicountry_atomically(env):
    grant(env, maximum_runs=1)
    with pytest.raises(ApiError, match='run_budget'): create(env)
    with env['worker'].store.connect() as con:
        assert con.execute('SELECT count(*) FROM worker_collection_tasks').fetchone()[0] == 0
        assert con.execute('SELECT count(*) FROM worker_plans').fetchone()[0] == 0


def test_concurrent_identical_create_is_one_parent_original_children(env):
    grant(env)
    with ThreadPoolExecutor(4) as pool: receipts=list(pool.map(lambda _:create(env),range(4)))
    assert all(r==receipts[0] for r in receipts)
    with env['worker'].store.connect() as con:
        assert con.execute('SELECT count(*) FROM worker_collection_tasks').fetchone()[0]==1
        assert con.execute('SELECT count(*) FROM worker_plans').fetchone()[0]==2
        assert con.execute('SELECT count(*) FROM worker_runs').fetchone()[0]==2


def test_api_readonly_binding_and_trusted_fixture_profile(env):
    from verdantrock_leads.worker.autonomy import CollectionControlService
    with pytest.raises(ApiError,match='authorization_scope'):
        CollectionControlService(env['worker'],env['management'],fixture_step_delay_seconds=2)
    with env['worker'].store.connect(True) as con:
        con.execute("DELETE FROM worker_meta WHERE key IN ('collection_management_path','collection_fixture_step_delay_seconds')")
    with pytest.raises(ApiError,match='collection_control_unconfigured'):
        CollectionControlService(env['worker'],env['management'],bind=False)
    control=CollectionControlService(env['worker'],env['management'],fixture_step_delay_seconds=2)
    assert control.catalog(env['actors']['researcher'])['capabilities']['can_execute'] is False
    grant(env); task=create(env)['resource']
    assert all(env['worker'].plan(c['plan_id'])['spec']['step_delay_seconds']==2 for c in task['children'])


def test_task_create_cannot_exceed_grant_country_or_employee_scope(env):
    grant(env,countries=['SG'])
    with pytest.raises(ApiError,match='authorization_scope'): create(env)


def action(e, task, command, key=None, **body):
    from verdantrock_leads.worker.autonomy_contracts import TaskAction
    return e['control'].action(e['actors']['researcher'], key or command, task['task_id'], task['revision'],
        command, TaskAction(**body))['resource']


def test_pause_continue_same_ids_auto_off_manual_and_stop(env):
    grant(env); task=create(env)['resource']; ids=[c['run_id'] for c in task['children']]
    paused=action(env, task, 'pause'); assert paused['status']=='paused'
    assert Worker(env['worker']).run_once() is False
    continued=action(env, paused, 'continue'); assert [c['run_id'] for c in continued['children']]==ids
    assert Worker(env['worker']).run_once() and Worker(env['worker']).run_once()
    done=env['control'].task(env['actors']['researcher'], task['task_id'])
    again=action(env, done, 'start'); assert len(again['children'])==4
    stopped=action(env,again,'stop'); assert stopped['status']=='stopped'
    assert Worker(env['worker']).run_once() is False


def test_expiry_employee_country_and_missing_binding_rechecked(env):
    grant(env); create(env); env['now'][0]+=timedelta(days=3)
    assert Worker(WorkerService(env['worker'].path,clock=env['worker'].clock)).run_once() is False
    assert {r['error_code'] for r in env['worker'].history()}=={'authorization_expired'}


@pytest.mark.parametrize('mutation', ['disabled','country','binding'])
def test_current_identity_and_binding_fail_closed(env,mutation):
    grant(env); create(env)
    if mutation=='binding':
        with env['worker'].store.connect(True) as con:
            con.execute("DELETE FROM worker_meta WHERE key='collection_management_path'")
    else:
        row=env['management'].get(env['actors']['researcher'].employee_id)
        body={k:v for k,v in row['value'].items() if k!='preferences'}
        body.update(enabled=False) if mutation=='disabled' else body.update(countries=['SG'])
        env['management'].employee_write(env['actors']['admin'],'change-employee',EmployeeWrite(**body),row['id'],row['revision'])
    assert Worker(WorkerService(env['worker'].path,clock=env['worker'].clock)).run_once() is False
    assert {r['status'] for r in env['worker'].history()}=={'blocked'}


def test_shared_actual_ledger_request_reservation_is_atomic(env):
    grant(env); create(env,max_requests=1,daily_max_requests=1)
    worker=env['worker']; runs=[worker.claim('first'),worker.claim('second')]
    assert all(runs)
    def reserve(run):
        try:
            ticket=worker.ledger(run['execution_id'],run['lease_token']).reserve('fixture',run['execution_id'],
                'fixture_request','offline_simulation',0,worker.request_limits(run['execution_id']))
            return ticket
        except WorkerError as error: return error.code
    with ThreadPoolExecutor(2) as pool: results=list(pool.map(reserve,runs))
    assert sum(isinstance(r,int) for r in results)==1 and 'request_budget' in results
    assert worker.budget()['requests']==1


def test_configuration_request_policy_rechecked_at_actual_reservation(env):
    policy=env['management'].configuration(env['actors']['admin'],'execution-policy',[
        ConfigurationWrite(kind='execution_policy',value=dict(country_code='SG',region='all',industry='concrete',
            schedule=dict(anchor_date='2026-10-24'),daily_runs=1,requests_per_run=0,requests_per_day=0,budget_microusd=0))])
    grant(env); create(env,targets=[dict(country_code='SG',regions=[])])
    worker=env['worker']; run=worker.claim('policy-worker')
    with pytest.raises(WorkerError,match='request_budget'):
        worker.ledger(run['execution_id'],run['lease_token']).reserve('fixture',run['execution_id'],
            'fixture_request','offline_simulation',0,worker.request_limits(run['execution_id']))
    assert worker.budget()['requests']==0


def test_simulated_cost_denial_and_unknown_never_blind_retry(env):
    grant(env); task=create(env)['resource']; worker=env['worker']; run=worker.claim('first')
    with pytest.raises(WorkerError,match='cost_budget'):
        worker.ledger(run['execution_id'],run['lease_token']).reserve('fixture',run['execution_id'],
            'fixture_request','offline_simulation',1,worker.request_limits(run['execution_id']))
    assert worker.budget()['requests']==0
    worker.ledger(run['execution_id'],run['lease_token']).reserve('fixture',run['execution_id'],
        'fixture_request','offline_simulation',0,worker.request_limits(run['execution_id']))
    worker.finish(run['execution_id'],run['lease_token'],'completed')
    assert worker.run(run['execution_id'])['status']=='needs_reconciliation'
    for command in ('start','continue','auto_enable'):
        with pytest.raises(ApiError,match='unsafe_resume'): action(env,task,command)
    assert len(worker.history())==2
    stopped=action(env,task,'stop')
    assert stopped['status']=='needs_reconciliation' and stopped['requested_state']=='stopped'


def test_emergency_is_atomic_audited_replayable_and_blocks_independent_worker(env):
    from verdantrock_leads.worker.autonomy_contracts import EmergencyBody
    grant(env); create(env)
    body=EmergencyBody(provider='fixture',stopped=True,reason='Pause synthetic offline transport')
    receipt=env['control'].emergency(env['actors']['admin'],'emergency',body,'0')
    assert receipt['resource']['stopped'] and receipt['revision']=='1'
    assert env['control'].emergency(env['actors']['admin'],'emergency',body,'0')==receipt
    assert Worker(WorkerService(env['worker'].path,clock=env['worker'].clock)).run_once() is False
    assert {r['status'] for r in env['worker'].history()}=={'queued'}
    task=env['control'].tasks(env['actors']['researcher'])['items'][0]
    assert task['status']=='blocked' and 'emergency_stopped' in task['blocked_reasons']
    catalog=env['control'].catalog(env['actors']['admin'])
    assert len(catalog['emergency'])==6


def test_country_limited_admin_cannot_change_global_emergency_gate(env):
    from verdantrock_leads.worker.autonomy_contracts import EmergencyBody
    row=env['management'].bootstrap_employee(EmployeeWrite(issuer='https://fixture.invalid',subject='limited-admin',
        display_name='SG limited admin',role='admin',countries=['SG']))
    actor=Principal(employee_id=row['id'],role='admin',countries=['SG'])
    assert env['control'].catalog(actor)['capabilities']['can_emergency'] is False
    for index,provider in enumerate(('*','fixture')):
        with pytest.raises(ApiError,match='scope_forbidden'):
            env['control'].emergency(actor,'limited-emergency-'+str(index),
                EmergencyBody(provider=provider,stopped=True,reason='Limited scope must fail closed'),'0')
    full=env['control'].emergency(env['actors']['admin'],'full-emergency',
        EmergencyBody(provider='*',stopped=True,reason='All current country scope'),'0')
    assert full['resource']['stopped']
    with pytest.raises(ApiError,match='scope_forbidden'):
        env['control'].emergency(actor,'limited-reopen',
            EmergencyBody(provider='*',stopped=False,reason='Must not reopen other country gate'),'1')


def test_bound_owner_stop_only_across_workspace(env):
    from verdantrock_leads.worker.autonomy_contracts import EmergencyBody
    mgmt=env['management']
    user=mgmt.bootstrap_employee(EmployeeWrite(issuer='https://fixture.invalid',subject='owner-sg',
        display_name='Bound owner',role='admin',countries=['SG']))
    actor=Principal(employee_id=user['id'],role='admin',countries=['SG'])
    control=env['control']
    check=lambda db:mgmt.get(actor.employee_id,con=db)
    stop=EmergencyBody(provider='*',stopped=True,reason='Protect workspace')
    state=control.emergency_status(actor,verify_owner=check)
    assert state['can_stop'] and not state['can_reopen']
    with pytest.raises(ApiError,match='scope_forbidden'):
        control.emergency(actor,'wrong-owner',stop,'0',verify_owner=lambda _:None)
    receipt=control.emergency(actor,'owner-stop',stop,'0',verify_owner=check)
    assert receipt['resource']['stopped']
    assert control.emergency(actor,'owner-stop',stop,'0',verify_owner=check)==receipt
    with pytest.raises(ApiError,match='scope_forbidden'):
        control.emergency(actor,'owner-reopen',stop.model_copy(update={'stopped':False}),'1',verify_owner=check)
    assert env['worker'].emergency_state()['stopped']


def test_joint_schedule_at_creation_uses_both_original_providers(env):
    from verdantrock_leads.worker.autonomy import CollectionControlService
    worker=env['worker']
    env['control']=CollectionControlService(worker,env['management'],fixture_providers=['fixture','fixture_b'])
    worker.set_source_policy('fixture_b',approved=True,license_version='fixture-v1')
    grant(env,provider_ids=['fixture','fixture_b'])
    create(env,provider_ids=['fixture','fixture_b'],targets=[dict(country_code='SG')],
           schedule=dict(enabled=True,timezone='UTC',local_times=['01:00:02']))
    assert Worker(worker).run_once() and Worker(worker).run_once()
    env['now'][0]+=timedelta(seconds=2)
    runs=worker.tick()
    assert {worker.run(k)['spec']['provider'] for k in runs}=={'fixture','fixture_b'}
    assert not worker.tick()


def test_receipt_replay_rechecks_current_country_scope(env):
    grant(env); receipt=create(env)
    actor=env['actors']['researcher']
    row=env['management'].get(actor.employee_id)
    env['management'].employee_write(env['actors']['admin'],'narrow-employee-scope',
        EmployeeWrite(**{k:(['SG'] if k=='countries' else row['value'][k]) for k in EmployeeWrite.model_fields}),row['id'],row['revision'])
    narrowed=Principal(employee_id=actor.employee_id,role='researcher',countries=['SG'])
    with pytest.raises(ApiError,match='scope_forbidden'):
        env['control'].operation(narrowed,'task-create')
    from verdantrock_leads.worker.autonomy_contracts import TaskDefinition
    with pytest.raises(ApiError,match='scope_forbidden'):
        env['control'].create_task(narrowed,'task-create',TaskDefinition(**env['definition']))
    assert receipt['status']=='committed'


def test_auto_switch_schedule_edit_and_inflight_manual_are_independent(env):
    grant(env); task=create(env)['resource']; worker=env['worker']
    assert Worker(worker).run_once() and Worker(worker).run_once()
    task=env['control'].task(env['actors']['researcher'],task['task_id'])
    enabled=action(env,task,'auto_enable',schedule=dict(enabled=True,timezone='UTC',local_times=['01:00:02','01:00:04']))
    from verdantrock_leads.worker.contracts import TaskSpec,task_hash
    for child in enabled['children']:
        plan=env['worker'].plan(child['plan_id'])
        assert task_hash(TaskSpec.model_validate(plan['spec']))==plan['scope_hash']
        assert env['worker'].authorization(plan['authorization_id'])['scope_hash']==plan['scope_hash']
    assert enabled['automatic_enabled'] and enabled['definition']['schedule']['local_times']==['01:00:02','01:00:04']
    disabled=action(env,enabled,'auto_disable')
    assert not disabled['automatic_enabled']
    action(env,disabled,'start')
    assert Worker(worker).run_once() and Worker(worker).run_once()
    task=env['control'].task(env['actors']['researcher'],task['task_id'])
    enabled=action(env,task,'auto_enable',key='enable-second')
    env['now'][0]+=timedelta(seconds=2)
    assert len(worker.tick())==2
    assert Worker(worker).run_once() and Worker(worker).run_once()
    env['now'][0]+=timedelta(seconds=2)
    assert len(worker.tick())==2 and worker.tick()==[]
    current=env['control'].task(env['actors']['researcher'],task['task_id'])
    action(env,current,'auto_disable',key='disable-with-queued-schedule')
    assert Worker(worker).run_once() and Worker(worker).run_once()
    assert all(r['status']=='completed' for r in worker.history())
    current=env['control'].task(env['actors']['researcher'],task['task_id'])
    assert current['counts']['real_net_new']==0 and current['counts']['offline_processed']==6
    assert current['counts']['processed_records']==24


def test_schedule_edit_cannot_mutate_inflight_scope_but_auto_off_can(env):
    grant(env);task=create(env)['resource']
    before=[env['worker'].plan(c['plan_id']) for c in task['children']]
    with pytest.raises(ApiError,match='operation_conflict'):
        action(env,task,'auto_enable',schedule=dict(enabled=True,timezone='UTC',local_times=['05:00:00']))
    after=action(env,task,'auto_disable')
    for old,child in zip(before,after['children']):
        new=env['worker'].plan(child['plan_id'])
        assert new['scope_hash']==old['scope_hash'] and new['authorization_id']==old['authorization_id']


def test_parent_regions_keywords_and_current_configuration_revalidate(env):
    rows=env['management'].configuration(env['actors']['admin'],'regions',[
        ConfigurationWrite(kind='region',value=dict(country_code='SG',key='sg',name='SG district',level='district')),
        ConfigurationWrite(kind='keyword',value=dict(country_code='MY',industry='concrete',language='en',terms=['concrete'],exclusions=['test']))
    ])['items']
    grant(env)
    with pytest.raises(ApiError,match='source_rights'):
        create(env,key='bad-region',targets=[dict(country_code='MY',regions=[rows[0]['id']])])
    task=create(env,key='valid-region',targets=[dict(country_code='SG',regions=[rows[0]['id']])])['resource']
    row=rows[0]
    env['management'].configuration(env['actors']['admin'],'disable-region',
        [ConfigurationWrite(kind='region',value=dict(row['value'],enabled=False))],row['id'],row['revision'])
    assert Worker(env['worker']).run_once() is False
    assert env['worker'].run(task['children'][0]['run_id'])['error_code']=='source_rights'


def test_rejected_receipt_actor_owned_and_same_key_cannot_change_body(env):
    with pytest.raises(ApiError,match='authorization_missing'): create(env)
    receipt=env['control'].operation(env['actors']['researcher'],'task-create')
    assert receipt['status']=='rejected' and receipt['error']['code']=='authorization_missing'
    grant(env)
    with pytest.raises(ApiError,match='authorization_missing'): create(env)
    with pytest.raises(ApiError,match='operation_conflict'): create(env,name='changed')
    with pytest.raises(ApiError,match='not_found'):
        env['control'].operation(env['actors']['admin'],'task-create')


def test_replay_conflict_stale_revision_and_no_general_tasks_write(env):
    grant(env); task=create(env)['resource']
    with pytest.raises(ApiError,match='operation_conflict'): create(env,name='changed')
    paused=action(env,task,'pause')
    with pytest.raises(ApiError,match='revision_conflict'): action(env,task,'continue')
    assert paused['revision']!=task['revision']
    from verdantrock_leads.api.auth import PERMISSIONS
    assert 'tasks_write' not in PERMISSIONS['researcher']


def test_repeat_fixture_counts_unique_processed_not_repeated_steps(env):
    grant(env); task=create(env)['resource']; worker=env['worker']
    assert Worker(worker).run_once() and Worker(worker).run_once()
    task=action(env,env['control'].task(env['actors']['researcher'],task['task_id']),'start')
    env['now'][0]+=timedelta(seconds=2)
    assert Worker(worker).run_once() and Worker(worker).run_once()
    task=env['control'].task(env['actors']['researcher'],task['task_id'])
    assert task['counts']['offline_processed']==6


def test_api_closed_scope_rbac_receipt_and_default_unconfigured(env,stores):
    import hashlib
    import secrets
    from fastapi.testclient import TestClient
    from verdantrock_leads.api.app import create_app
    from verdantrock_leads.api.contracts import ApiSettings
    management=env['management']; tokens={role:secrets.token_urlsafe(32) for role in env['actors']}
    with management.connect(True) as con:
        for role,token in tokens.items():
            con.execute('INSERT INTO sessions VALUES(?,?,?,0)',(hashlib.sha256(token.encode()).hexdigest(),
                env['actors'][role].employee_id,(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()))
    settings=ApiSettings(mode='development',isolated_root=env['root'],database=stores['database'],
        osm_database=stores['osm_database'],worker_database=env['worker'].path)
    app=create_app(settings,management=management)
    # The existing delegation fixture uses a fixed clock, independent of host date.
    app.state.worker.clock=env['worker'].clock
    client=TestClient(app,raise_server_exceptions=False)
    def headers(role='researcher',key=None,revision=None):
        result={'Authorization':'Bearer '+tokens[role]}
        if key: result['Idempotency-Key']=key
        if revision: result['If-Match']='"'+revision+'"'
        return result
    base='/v1/collection-control'
    assert client.get(base+'/catalog',headers=headers()).status_code==200
    assert client.post(base+'/tasks',json=env['definition'],headers=headers()).status_code==428
    assert client.post(base+'/grants',json={},headers=headers()).status_code==403
    assert client.post(base+'/tasks',json={**env['definition'],'employee_id':'spoof'},headers=headers(key='spoof')).status_code==422
    grant(env)
    response=client.post(base+'/tasks',json=env['definition'],headers=headers(key='api-create'))
    assert response.status_code==200,response.text
    task=response.json()['data']['resource']
    assert response.headers['etag']=='"1"'
    assert client.get(base+'/operations/api-create',headers=headers()).json()['data']==response.json()['data']
    assert client.get(base+'/operations/api-create',headers=headers('admin')).status_code==404
    assert client.post(base+'/tasks/'+task['task_id']+'/actions/pause',json={},headers=headers(key='pause')).status_code==428
    assert client.post('/v1/worker/plans',json={},headers=headers(key='old-write')).status_code==403
    default=TestClient(create_app(),raise_server_exceptions=False)
    assert default.get(base+'/catalog',headers=headers()).status_code==503
