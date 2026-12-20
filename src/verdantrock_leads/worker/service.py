"""Durable M3 application boundary. All mutating operations are isolated-only."""
from datetime import datetime,timedelta,timezone
from contextlib import contextmanager
import json
import sqlite3
from pathlib import Path
from uuid import UUID,uuid4

from ..lead_collection.contracts import ExecutionReceipt,stable_id,fingerprint
from ..multi_source.usage import UsageLedger
from ..multi_source.config import Limits
from .contracts import (TaskSpec, StandingAuthorization, DevWebsiteAuthorization, WorkerError, task_hash,
                        AcraCDownloadAuthorization, CODES, WEBSITE_FIXTURE_PROVIDER, DEV_WEBSITE_PROVIDER,
                        SG_WEBSITE_PROVIDER, SgWebsiteAuthorization, SG_BCA_PROVIDER, BcaLookupAuthorization,
                        CONTACT_FOOTER_OPERATION, OsmEmailAuthorization, SgPbfAuthorization, DevPbfDelegation)
from .schedule import next_occurrence,dispatch_due,DEV_LOCAL_CATCH_UP_SECONDS
from .store import Store

UTC=timezone.utc


def encoded(value):return json.dumps(value,sort_keys=True,separators=(',',':'))
def stamp(value):return value.astimezone(UTC).isoformat(timespec='microseconds')


class WorkerService:
    """No direct DB access is required by M3. Clock injection is for isolated tests."""
    def __init__(self,path,*,clock=None,provider_registry=None,collection_only=False):
        self.store=Store(path);self.path=self.store.path;self.authority_id=self.store.authority_id
        self.clock=clock or (lambda:datetime.now(UTC))
        self.provider_registry=provider_registry
        self.collection_only=collection_only
        self.execution_fence=None

    @staticmethod
    def _governed(con):
        from .usage_governance_schema import INACTIVE, MODE_KEY
        mode=con.execute('SELECT value FROM worker_meta WHERE key=?',(MODE_KEY,)).fetchone()
        return mode is not None and mode[0]!=INACTIVE

    def _provider_gate(self,spec):
        from .acra_identity_lookup import IdentityLookupRegistry
        from .acra_wide_projection import WideProjectionRegistry
        if spec.acra_wide_scope_sha256 is not None:
            if type(self.provider_registry) is not WideProjectionRegistry:
                raise WorkerError('real_network_disabled')
            self.provider_registry.validate(spec,self.path)
            return
        if spec.osm_pbf_scope_sha256:
            from .sg_pbf_contacts import PbfRegistry
            if self.collection_only or type(self.provider_registry) is not PbfRegistry:
                raise WorkerError('real_network_disabled')
            self.provider_registry.validate(spec,self.path)
            return
        if spec.osm_email_scope_sha256:
            from .sg_contact_email import MailRegistry
            if self.collection_only or type(self.provider_registry) is not MailRegistry:
                raise WorkerError('real_network_disabled')
            self.provider_registry.validate(spec,self.path)
            return
        if spec.overture_scope_sha256 is not None:
            self._overture_range_registry().validate(spec,self.path)
            return
        if spec.provider == SG_BCA_PROVIDER:
            from .sg_bca import BcaLookupRegistry
            if self.collection_only or type(self.provider_registry) is not BcaLookupRegistry:
                raise WorkerError('real_network_disabled')
            self.provider_registry.validate(spec, self.path)
            return
        if type(self.provider_registry) is IdentityLookupRegistry:
            self.provider_registry.validate(spec,self.path)
            return
        if spec.provider == DEV_WEBSITE_PROVIDER:
            self._live_website_registry().validate(spec, self.path)
            return
        if spec.provider == SG_WEBSITE_PROVIDER:
            from .sg_website import SgWebsiteRegistry
            if self.collection_only or type(self.provider_registry) is not SgWebsiteRegistry:
                raise WorkerError('real_network_disabled')
            self.provider_registry.validate(spec, self.path)
            return
        if spec.provider == WEBSITE_FIXTURE_PROVIDER:
            from .website_provider import WebsiteEnrichmentRegistry
            if type(self.provider_registry) is not WebsiteEnrichmentRegistry:
                raise WorkerError('real_network_disabled')
            self.provider_registry.validate(spec, self.path)
            return
        from .acra_provider import ProviderRegistry
        from .compiled_provider import OfflineCompiledRegistry
        from .retained_provider import RetainedRegistry
        from .osm_package_provider import OsmPackageRegistry
        from .received_acra_provider import ReceivedAcraRegistry
        from .csv_acra_provider import CsvAcraRegistry
        from .owner_csv_provider import OwnerCsvRegistry
        if spec.handler=='provider' and type(self.provider_registry) in {ReceivedAcraRegistry,CsvAcraRegistry,OwnerCsvRegistry}:
            self.provider_registry.validate(spec,self.path);return
        if spec.handler=='provider' and spec.provider=='osm' and type(self.provider_registry) is OsmPackageRegistry:
            self.provider_registry.validate(spec,self.path);return
        if spec.handler=='provider' and type(self.provider_registry) is RetainedRegistry:
            self.provider_registry.validate(spec,self.path);return
        if spec.handler=='offline_compiled' and type(self.provider_registry) is OfflineCompiledRegistry:
            self.provider_registry.validate(spec,self.path);return
        if type(self.provider_registry) is not ProviderRegistry:
            raise WorkerError('real_network_disabled')
        self.provider_registry.validate(spec,self.path)

    def _live_website_registry(self):
        from .dev_website import DevWebsiteRegistry
        if self.collection_only or type(self.provider_registry) is not DevWebsiteRegistry:
            raise WorkerError('real_network_disabled')
        return self.provider_registry

    def _overture_range_registry(self):
        from .overture_range import OvertureRangeRegistry
        if self.collection_only or type(self.provider_registry) is not OvertureRangeRegistry:
            raise WorkerError('real_network_disabled')
        return self.provider_registry

    def provider_status(self,identity):
        from .provider_accounting import status
        return status(self,identity)

    def management_command(self, *, operation_id, actor, command, target_id=None, payload=None, expected_revision=None):
        """Atomic, audited M3 commands; no direct table access is required by HTTP."""
        from .management import execute
        return execute(self, operation_id=operation_id, actor=actor, command=command,
            target_id=target_id, payload=payload, expected_revision=expected_revision)

    def publication_gate(self,spec):
        from .authorization_bridge import gate
        return gate(self,spec)

    def application_receipt(self,operation_id):
        from .authorization_bridge import receipt
        return receipt(self,operation_id)

    def publication_authority_command(self,**command):
        from .authorization_bridge import command as execute
        return execute(self,**command)

    @classmethod
    def create(cls,path,*,clock=None,provider_registry=None):
        store=Store.create(path)
        return cls(store.path,clock=clock,provider_registry=provider_registry)

    def _event(self,con,identity,code):
        if code not in CODES and code not in {'queued','claimed','heartbeat','checkpoint','recovered','paused','enabled','authorized','revoked','version_locked','request_reserved','resumed'}:
            code='handler_failed'
        con.execute('INSERT INTO worker_events(run_id,code,created_at) VALUES(?,?,?)',(identity,code,stamp(self.clock())))

    @contextmanager
    def _control_connection(self,connection=None):
        if connection is not None:
            with self.store.queue_scope(connection,'control'):yield connection
        else:
            with self.store.queue_write('control') as con:yield con

    def _require_controls(self,con):
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='worker_emergency'").fetchone():
            raise WorkerError('schema_version')

    def emergency_state(self,provider='*',*,connection=None):
        self._validate_emergency_provider(provider)
        if connection is None:
            with self.store.connect() as con:return self.emergency_state(provider,connection=con)
        self._require_controls(connection)
        row=connection.execute('SELECT * FROM worker_emergency WHERE provider=?',(provider,)).fetchone()
        if not row:return dict(provider=provider,stopped=False,revision=0,actor=None,reason=None,updated_at=None)
        value=dict(row);value['stopped']=bool(value['stopped']);return value

    @staticmethod
    def _validate_emergency_provider(provider):
        import re
        if not isinstance(provider,str) or not re.fullmatch(r'\*|[a-z0-9_-]{1,60}',provider):raise WorkerError('invalid_input')

    def control_emergency(self,provider,stopped,actor,reason,expected_revision,*,connection=None):
        self._validate_emergency_provider(provider)
        if (type(stopped) is not bool or type(expected_revision) is not int or expected_revision<0 or
            not isinstance(actor,str) or not 1<=len(actor.strip())<=120 or
            not isinstance(reason,str) or not 1<=len(reason.strip())<=500 or
            any(ord(c)<32 for c in actor+reason)):raise WorkerError('invalid_input')
        with self._control_connection(connection) as con:
            state=self.emergency_state(provider,connection=con)
            if state['revision']!=expected_revision:raise WorkerError('revision_conflict')
            revision=expected_revision+1;now=stamp(self.clock())
            con.execute('''INSERT INTO worker_emergency VALUES(?,?,?,?,?,?)
                ON CONFLICT(provider) DO UPDATE SET stopped=excluded.stopped,revision=excluded.revision,
                actor=excluded.actor,reason=excluded.reason,updated_at=excluded.updated_at''',
                (provider,int(stopped),revision,actor,reason,now))
            con.execute('INSERT INTO worker_control_audit(provider,stopped,revision,actor,reason,created_at) VALUES(?,?,?,?,?,?)',
                (provider,int(stopped),revision,actor,reason,now))
            return self.emergency_state(provider,connection=con)

    def _emergency_gate(self,con,provider):
        # Legacy authorities remain readable without implicit migration.
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='worker_emergency'").fetchone():return
        if con.execute('SELECT 1 FROM worker_emergency WHERE provider IN (?,?) AND stopped=1',('*',provider)).fetchone():
            raise WorkerError('emergency_stopped')

    def create_plan(self,spec:TaskSpec,*,enabled=False):
        spec=TaskSpec.model_validate(spec.model_dump(mode='json'))
        if spec.handler=='offline_compiled' or spec.handler=='provider' and spec.provider=='osm':
            self._provider_gate(spec);self.provider_registry.authorize_plan(spec,self.path)
        if enabled and spec.handler=='provider':self._provider_gate(spec)
        with self.store.queue_write('configure') as con:
            if self._governed(con):raise WorkerError('real_network_disabled')
            identity=self._insert_plan(con,spec,enabled)
        return self.plan(identity)

    def stage_acra_c_readiness(self, anchor_date, *, pilot=None):
        from .acra_pilot import READINESS_PILOT, readiness_plan_id, readiness_spec
        identity=readiness_plan_id(self.authority_id, pilot or READINESS_PILOT)
        spec=readiness_spec(anchor_date)
        with self.store.queue_write('configure') as con:
            if self._governed(con):raise WorkerError('real_network_disabled')
            existing=con.execute('SELECT scope_hash,enabled,authorization_id,revision FROM worker_plans WHERE id=?',
                                 (identity,)).fetchone()
            if existing:
                if tuple(existing)!=(task_hash(spec),0,None,1):raise WorkerError('authorization_scope')
            else:
                self._insert_plan(con,spec,False,identity=identity)
        return self.plan(identity)

    def _deny_acra_c_readiness_activation(self, plan_id):
        from .acra_pilot import READINESS_PILOT, SUCCESSOR_PILOT, readiness_plan_id
        if plan_id in {readiness_plan_id(self.authority_id,pilot) for pilot in (READINESS_PILOT,SUCCESSOR_PILOT)}:
            raise WorkerError('authorization_scope')

    def stage_pinned_acra_download(self, plan_id, execution_id, grant):
        from types import SimpleNamespace
        from .acra_pilot import PinnedPilotAuthority

        transport=self._acra_pilot_transport()
        if (transport is None or type(transport.approval) is not PinnedPilotAuthority
                or type(grant) is not AcraCDownloadAuthorization
                or grant.authority_id!=self.authority_id):raise WorkerError('authorization_scope')
        run=dict(plan_id=plan_id,scope_hash=grant.scope_hash,authorization_id=grant.authorization_id,trigger_kind='manual')
        scope,_=transport.approval.validate(SimpleNamespace(execution_id=execution_id,run=run,service=self))
        if (grant.pinned_version!=scope['binding_sha256'] or grant.license_version!=self.provider_registry.adapter.permission_version
                or not grant.valid_from<=self.clock()<grant.valid_until):raise WorkerError('authorization_scope')
        with self.store.queue_write('collection') as con:
            p=con.execute('SELECT * FROM worker_plans WHERE id=?',(plan_id,)).fetchone()
            usage=con.execute('SELECT id,operation,status FROM provider_usage WHERE run_id=?',(execution_id,)).fetchall()
            if [tuple(row) for row in usage]!=[(scope['pinned_snapshot']['usage_ledger_call_id'],'acra_c_metadata_discovery','ok')]:
                raise WorkerError('request_budget')
            if (self._governed(con) or not p or p['enabled'] or p['authorization_id'] is not None
                    or p['scope_hash']!=grant.scope_hash or task_hash(TaskSpec.model_validate_json(p['spec_json']))!=grant.scope_hash
                    or con.execute('SELECT 1 FROM worker_runs WHERE id=? OR plan_id=?',(execution_id,plan_id)).fetchone()):
                raise WorkerError('authorization_scope')
            con.execute('INSERT INTO worker_authorizations(id,grant_json) VALUES(?,?)',(grant.authorization_id,grant.model_dump_json()))
            con.execute('INSERT INTO worker_runs(id,plan_id,occurrence_key,trigger_kind,spec_json,scope_hash,authorization_id,status,created_at) VALUES(?,?,?,?,?,?,?,?,?)',
                        (execution_id,plan_id,'manual:'+scope['operation_id'],'manual',p['spec_json'],p['scope_hash'],
                         grant.authorization_id,'queued',stamp(self.clock())))
            self._event(con,execution_id,'queued')

    def _insert_plan(self,con,spec,enabled,*,identity=None):
        identity=identity or str(uuid4())
        if con.execute('SELECT count(*) FROM worker_plans').fetchone()[0]>=1000:raise WorkerError('resource_limit')
        con.execute('INSERT INTO worker_plans(id,spec_json,scope_hash,revision,enabled,next_run_at) VALUES(?,?,?,?,?,?)',
            (identity,spec.model_dump_json(),task_hash(spec),1,int(enabled),
             stamp(next_occurrence(spec.schedule,self.clock(),inclusive=True))))
        return identity

    def plan(self,identity):
        with self.store.connect() as con:r=con.execute('SELECT * FROM worker_plans WHERE id=?',(identity,)).fetchone()
        if not r:raise WorkerError('not_found')
        v=dict(r);v['plan_id']=v.pop('id');v['spec']=json.loads(v.pop('spec_json'));return v

    def plans(self,*,limit=100,offset=0):
        if not 1<=limit<=100 or not 0<=offset<=100000:raise WorkerError('invalid_input')
        with self.store.connect() as con:ids=[r[0] for r in con.execute('SELECT id FROM worker_plans ORDER BY id LIMIT ? OFFSET ?',(limit,offset))]
        return [self.plan(i) for i in ids]

    def update_plan(self,identity,spec:TaskSpec,*,expected_revision:int):
        self._deny_acra_c_readiness_activation(identity)
        spec=TaskSpec.model_validate(spec.model_dump(mode='json'))
        if spec.handler=='offline_compiled' or spec.handler=='provider' and spec.provider=='osm':
            self._provider_gate(spec);self.provider_registry.authorize_plan(spec,self.path)
        with self.store.queue_write('configure') as con:
            if self._governed(con):raise WorkerError('configuration_changed')
            r=con.execute('SELECT * FROM worker_plans WHERE id=?',(identity,)).fetchone()
            if not r:raise WorkerError('not_found')
            if r['revision']!=expected_revision:raise WorkerError('revision_conflict')
            if r['enabled'] and spec.handler=='provider':self._provider_gate(spec)
            con.execute('UPDATE worker_plans SET spec_json=?,scope_hash=?,revision=revision+1,next_run_at=? WHERE id=?',
                (spec.model_dump_json(),task_hash(spec),stamp(next_occurrence(spec.schedule,self.clock(),inclusive=True)),identity))
        return self.plan(identity)

    def set_enabled(self,identity,enabled:bool):
        self._deny_acra_c_readiness_activation(identity)
        with self.store.queue_write('configure') as con:
            r=con.execute('SELECT spec_json,enabled FROM worker_plans WHERE id=?',(identity,)).fetchone()
            if not r:raise WorkerError('not_found')
            if enabled and TaskSpec.model_validate_json(r[0]).handler in {'provider','offline_compiled'}:self._provider_gate(TaskSpec.model_validate_json(r[0]))
            con.execute('UPDATE worker_plans SET enabled=?,revision=revision+? WHERE id=?',
                (int(enabled),int(bool(r['enabled'])!=bool(enabled)),identity))
            self._event(con,None,'enabled' if enabled else 'paused')
        return self.plan(identity)

    def install_authorization(self,grant:StandingAuthorization):
        grant_type = StandingAuthorization
        if type(grant) is DevWebsiteAuthorization:
            self._live_website_registry().verify_grant(grant)
            grant_type = DevWebsiteAuthorization
        grant=grant_type.model_validate(grant.model_dump(mode='json'))
        if grant.authority_id!=self.authority_id:raise WorkerError('authorization_scope')
        with self.store.queue_write('configure') as con:
            old=con.execute('SELECT grant_json FROM worker_authorizations WHERE id=?',(grant.authorization_id,)).fetchone()
            if old and json.loads(old[0])!=grant.model_dump(mode='json'):raise WorkerError('authorization_scope')
            con.execute('INSERT OR IGNORE INTO worker_authorizations(id,grant_json) VALUES(?,?)',
                (grant.authorization_id,grant.model_dump_json()))
        return self.authorization(grant.authorization_id)

    def authorization(self,identity):
        with self.store.connect() as con:r=con.execute('SELECT * FROM worker_authorizations WHERE id=?',(identity,)).fetchone()
        if not r:raise WorkerError('not_found')
        value=json.loads(r['grant_json']);value.pop('reference');value.pop('actor')
        return dict(**value,revoked=bool(r['revoked']))

    def authorizations(self,*,limit=100,offset=0):
        """Read-only bounded public catalogue; grants remain in this authority."""
        if not 1<=limit<=100 or not 0<=offset<=10000:raise WorkerError('invalid_input')
        with self.store.connect() as con:
            identities=[r[0] for r in con.execute('SELECT id FROM worker_authorizations ORDER BY id LIMIT ? OFFSET ?',
                (limit,offset))]
        return [self.authorization(identity) for identity in identities]

    def bind_authorization(self,plan_id,authorization_id):
        self._deny_acra_c_readiness_activation(plan_id)
        with self.store.queue_write('configure') as con:
            p=con.execute('SELECT scope_hash FROM worker_plans WHERE id=?',(plan_id,)).fetchone()
            g=con.execute('SELECT grant_json FROM worker_authorizations WHERE id=?',(authorization_id,)).fetchone()
            if not p or not g:raise WorkerError('not_found')
            if json.loads(g[0])['scope_hash']!=p[0]:raise WorkerError('authorization_scope')
            con.execute('UPDATE worker_plans SET authorization_id=? WHERE id=?',(authorization_id,plan_id))

    def revoke_authorization(self,identity):
        with self.store.queue_write('configure') as con:
            if not con.execute('SELECT 1 FROM worker_authorizations WHERE id=?',(identity,)).fetchone():raise WorkerError('not_found')
            con.execute('UPDATE worker_authorizations SET revoked=1 WHERE id=?',(identity,));self._event(con,None,'revoked')

    def set_source_policy(self,provider,*,approved,license_version):
        # This is a test authority; no real Provider can be enabled here.
        if provider == DEV_WEBSITE_PROVIDER:
            registry = self._live_website_registry()
            if license_version != registry.adapter.permission_version or self.path != registry.adapter.worker_path:
                raise WorkerError('source_rights')
        elif provider == WEBSITE_FIXTURE_PROVIDER:
            from .website_provider import WebsiteEnrichmentRegistry
            if (type(self.provider_registry) is not WebsiteEnrichmentRegistry
                    or license_version != self.provider_registry.adapter.permission_version):
                raise WorkerError('real_network_disabled')
            self.provider_registry.adapter.validate_worker(self.path)
        elif provider not in {'fixture','sg_acra'}:
            from .autonomy import _fixture_providers
            from .compiled_provider import OfflineCompiledRegistry
            from .osm_package_provider import OsmPackageRegistry
            with self.store.connect() as con:
                synthetic_b=provider=='fixture_b' and provider in _fixture_providers(con) and license_version=='fixture-v1'
            if not synthetic_b and (provider not in {'osm','overture'} or not (type(self.provider_registry) is OfflineCompiledRegistry or provider=='osm' and type(self.provider_registry) is OsmPackageRegistry) or
                    license_version!=self.provider_registry.adapter.permission_version):raise WorkerError('real_network_disabled')
        if not license_version or len(license_version)>100:raise WorkerError('invalid_input')
        with self.store.queue_write('configure') as con:
            con.execute('INSERT INTO worker_sources VALUES(?,?,?) ON CONFLICT(provider) DO UPDATE SET approved=excluded.approved,license_version=excluded.license_version',
                (provider,int(approved),license_version))

    def _enqueue(self,con,p,key,kind):
        self._deny_acra_c_readiness_activation(p['id'])
        identity=stable_id('worker_execution',self.authority_id,p['id'],key)
        old=con.execute('SELECT * FROM worker_runs WHERE id=?',(identity,)).fetchone()
        if old:
            if kind!='schedule' and old['scope_hash']!=p['scope_hash']:raise WorkerError('operation_conflict')
            return identity
        self._emergency_gate(con,TaskSpec.model_validate_json(p['spec_json']).provider)
        if self._governed(con):
            if self.execution_fence is None:raise WorkerError('real_network_disabled')
            self.execution_fence.authorize_plan(con,p)
        con.execute('INSERT INTO worker_runs(id,plan_id,occurrence_key,trigger_kind,spec_json,scope_hash,authorization_id,status,created_at) VALUES(?,?,?,?,?,?,?,?,?)',
            (identity,p['id'],key,kind,p['spec_json'],p['scope_hash'],p['authorization_id'],'queued',stamp(self.clock())))
        self._event(con,identity,'queued');return identity

    def trigger(self,plan_id,operation_id):
        import re
        if not isinstance(operation_id,str) or not re.fullmatch('[a-zA-Z0-9_-]{1,100}',operation_id):raise WorkerError('invalid_input')
        with self.store.queue_write('dispatch') as con:
            p=con.execute('SELECT * FROM worker_plans WHERE id=?',(plan_id,)).fetchone()
            if not p:raise WorkerError('not_found')
            if not p['enabled']:raise WorkerError('plan_paused')
            identity=self._enqueue(con,p,'manual:'+operation_id,'manual')
        return self.run(identity)

    def tick(self):
        if self._acra_pilot_transport() is not None or getattr(getattr(self.provider_registry,'adapter',None),'observed_pilot',None):
            raise WorkerError('real_network_disabled')
        now=self.clock();ids=[]
        with self.store.queue_write('dispatch') as con:
            governed=self._governed(con)
            if governed and self.execution_fence is None:raise WorkerError('real_network_disabled')
            if (self.collection_only or governed) and not self.automatic_gate(con)['automatic_enabled']:return ids
            plans=con.execute('SELECT * FROM worker_plans WHERE enabled=1 AND next_run_at<=? '
                +self._collection_filter('worker_plans.id')+' ORDER BY next_run_at, rowid',(stamp(now),)).fetchall()
            for p in plans:
                spec=TaskSpec.model_validate_json(p['spec_json']);due=datetime.fromisoformat(p['next_run_at'])
                try:self._emergency_gate(con,spec.provider)
                except WorkerError as error:
                    if error.code=='emergency_stopped':continue
                    raise
                selected=dispatch_due(spec.schedule,due,now,
                    catch_up_limit=DEV_LOCAL_CATCH_UP_SECONDS if self.collection_only else None)
                if selected is not None:
                    day=selected.astimezone(__import__('zoneinfo').ZoneInfo(spec.schedule.timezone)).date().isoformat()
                    slot=stamp(selected) if spec.schedule.local_times is not None else day
                    try:
                        ids.append(self._enqueue(con,p,'daily:'+slot,'schedule'))
                    except WorkerError as exc:
                        if not governed:raise
                        self._event(con,None,exc.code)
                elif self.collection_only:
                    con.execute('INSERT INTO worker_collection_audit(actor,target,action,result,reason,created_at) VALUES(?,?,?,?,?,?)',
                        ('scheduler',p['id'],'automatic_slot','expired',stamp(due),stamp(now)))
                con.execute('UPDATE worker_plans SET next_run_at=? WHERE id=?',(stamp(next_occurrence(spec.schedule,now)),p['id']))
        return ids

    @staticmethod
    def automatic_gate(con):
        row=con.execute("SELECT value FROM worker_meta WHERE key='collection_automatic_gate'").fetchone()
        return json.loads(row[0]) if row else dict(automatic_enabled=True,revision='0')

    def _authorization(self,con,row,*,starting=False):
        from .observed_live import PREFIX
        from .collection_live import PREFIX as COLLECTION_PREFIX
        from .acra_identity_lookup import IdentityLookupRegistry, PREFIX as IDENTITY_PREFIX
        from .acra_wide_projection import WideProjectionRegistry
        from .contracts import (AcraCObservedAuthorization, AcraCollectionAuthorization, AcraIdentityAuthorization,
                                AcraWideProjectionAuthorization, OvertureRangeAuthorization)
        if self._governed(con):
            if self.execution_fence is None:raise WorkerError('real_network_disabled')
            return self.execution_fence.authorize_run(con,row)
        spec=TaskSpec.model_validate_json(row['spec_json'])
        self._emergency_gate(con,spec.provider)
        if spec.provider=='sg_acra' and con.execute(
                "SELECT 1 FROM sqlite_master WHERE name='worker_provider_runs'").fetchone():
            from .observed_acra import CHILD_PREFIX
            protocol=con.execute('SELECT child_authorization_id FROM worker_provider_runs WHERE run_id=?',(row['id'],)).fetchone()
            if protocol and protocol[0].startswith(CHILD_PREFIX):
                pilot=getattr(getattr(self.provider_registry,'adapter',None),'observed_pilot',None)
                if pilot is None or pilot.execution_id!=row['id']:
                    raise WorkerError('real_network_disabled')
        try:
            from .autonomy import check_run
        except ImportError:
            # A missing control service can never turn a delegated D18 run into
            # a legacy-only grant. Both scheduled and manual child runs belong
            # to their persisted child plan.
            if con.execute("SELECT 1 FROM sqlite_master WHERE name='worker_collection_children'").fetchone():
                if con.execute('SELECT 1 FROM worker_collection_children WHERE plan_id=? OR run_id=?',
                    (row['plan_id'],row['id'])).fetchone():raise WorkerError('authorization_missing')
        else:
            checked=check_run(self,con,row)
            if self.collection_only and checked is not True:raise WorkerError('authorization_missing')
        p=con.execute('SELECT * FROM worker_plans WHERE id=?',(row['plan_id'],)).fetchone()
        if not p:raise WorkerError('not_found')
        if p['scope_hash']!=row['scope_hash']:raise WorkerError('scope_changed')
        if con.execute("SELECT 1 FROM worker_runs WHERE scope_hash=? AND id!=? AND status='needs_reconciliation'",(row['scope_hash'],row['id'])).fetchone():
            raise WorkerError('unsafe_resume')
        g=con.execute('SELECT * FROM worker_authorizations WHERE id=?',(row['authorization_id'],)).fetchone()
        if not g:raise WorkerError('authorization_missing')
        pinned=spec.provider=='sg_acra' and str(row['authorization_id']).startswith('acra_c_download_')
        collection=spec.provider=='sg_acra' and str(row['authorization_id']).startswith(COLLECTION_PREFIX)
        identity=spec.provider=='sg_acra' and str(row['authorization_id']).startswith(IDENTITY_PREFIX)
        observed=collection or spec.provider=='sg_acra' and str(row['authorization_id']).startswith(PREFIX)
        overture = spec.overture_scope_sha256 is not None
        wide = spec.acra_wide_scope_sha256 is not None
        grant_type = (DevPbfDelegation if spec.osm_pbf_scope_sha256 and row['authorization_id'].startswith('dev_bb_') else
                      SgPbfAuthorization if spec.osm_pbf_scope_sha256 else
                      OsmEmailAuthorization if spec.osm_email_scope_sha256 else
                      AcraWideProjectionAuthorization if wide else OvertureRangeAuthorization if overture
                      else BcaLookupAuthorization if spec.provider == SG_BCA_PROVIDER
                      else AcraIdentityAuthorization if identity else AcraCollectionAuthorization if collection else AcraCObservedAuthorization if observed
                      else AcraCDownloadAuthorization if pinned
                      else SgWebsiteAuthorization if spec.provider == SG_WEBSITE_PROVIDER
                      else DevWebsiteAuthorization if spec.provider == DEV_WEBSITE_PROVIDER else StandingAuthorization)
        grant=grant_type.model_validate_json(g['grant_json']);now=self.clock()
        if grant_type is DevWebsiteAuthorization:
            self._live_website_registry().verify_grant(grant)
        if g['revoked']:raise WorkerError('authorization_revoked')
        if not grant.valid_from<=now<grant.valid_until:raise WorkerError('authorization_expired')
        if grant.scope_hash!=row['scope_hash'] or grant.authority_id!=self.authority_id:raise WorkerError('authorization_scope')
        spec=TaskSpec.model_validate_json(row['spec_json'])
        if spec.handler in {'provider','offline_compiled'}:
            self._provider_gate(spec)
            from .owner_csv_provider import OwnerCsvRegistry
            if type(self.provider_registry) is OwnerCsvRegistry:self.provider_registry.authorize_run(row)
            if grant.license_version!=self.provider_registry.adapter.permission_version:raise WorkerError('source_rights')
        source=con.execute('SELECT * FROM worker_sources WHERE provider=?',(spec.provider,)).fetchone()
        if pinned or observed:
            from types import SimpleNamespace
            transport=self._acra_pilot_transport()
            if transport is None or not (transport.observed if observed else transport.pinned):
                raise WorkerError('real_network_disabled')
            scope,_=transport.approval.validate(SimpleNamespace(execution_id=row['id'],run=dict(row),service=self))
            if pinned and scope['binding_sha256']!=grant.pinned_version:raise WorkerError('source_version_changed')
            if observed and (p['enabled'] or p['authorization_id'] is not None
                    or grant.valid_until!=datetime.fromisoformat(scope['valid_until'])):
                raise WorkerError('authorization_scope')
        elif overture:
            if p['enabled'] or p['authorization_id'] is not None:
                raise WorkerError('authorization_scope')
            self._overture_range_registry().adapter.verify_run(self,row,grant)
        elif identity:
            if type(self.provider_registry) is not IdentityLookupRegistry or p['enabled'] or p['authorization_id'] is not None:
                raise WorkerError('authorization_scope')
            self.provider_registry.adapter.verify_run(self, row, grant)
        elif wide:
            if type(self.provider_registry) is not WideProjectionRegistry or p['enabled'] or p['authorization_id'] is not None:
                raise WorkerError('authorization_scope')
            self.provider_registry.adapter.verify_run(self, row, grant)
        elif spec.osm_pbf_scope_sha256 or spec.osm_email_scope_sha256 or spec.provider in {SG_WEBSITE_PROVIDER, SG_BCA_PROVIDER}:
            if p['enabled'] or p['authorization_id'] is not None:
                raise WorkerError('authorization_scope')
            self.provider_registry.adapter.verify_run(self, row, grant)
        elif not source or not source['approved'] or source['license_version']!=grant.license_version:raise WorkerError('source_rights')
        if starting and not row['started_at']:
            previous=con.execute('SELECT started_at FROM worker_runs WHERE authorization_id=? AND started_at IS NOT NULL ORDER BY started_at DESC',
                (grant.authorization_id,)).fetchall()
            if len(previous)>=grant.maximum_runs:raise WorkerError('run_budget')
            if previous and (now-datetime.fromisoformat(previous[0][0])).total_seconds()<grant.minimum_interval_seconds:
                raise WorkerError('frequency_limit')
        return grant

    def _leased_run(self,con,identity,token):
        r=con.execute('SELECT * FROM worker_runs WHERE id=?',(identity,)).fetchone()
        if not r:raise WorkerError('not_found')
        if r['deadline'] is not None and self.clock().timestamp()>=r['deadline']:raise WorkerError('task_timeout')
        if r['status']!='running' or r['lease_token']!=token or r['lease_until']<=self.clock().timestamp():raise WorkerError('lease_lost')
        # A known response may still settle its existing transaction. No new
        # request can reserve while external_pending remains set.
        if not r['external_pending']:
            if r['cancel_requested']:raise WorkerError('cancelled')
            if 'pause_requested' in r.keys() and r['pause_requested']:raise WorkerError('run_paused')
        return r

    def _checked(self,con,identity,token):
        row=self._leased_run(con,identity,token)
        self._authorization(con,row)
        return row

    def check(self,identity,token):
        with self.store.connect() as con:self._checked(con,identity,token)

    def compiled_result(self,identity):
        """Reproduce immutable synthetic review rows; never pretend ingestion."""
        row=self.run(identity);spec=TaskSpec.model_validate(row['spec'])
        from .retained_provider import RetainedRegistry
        from .osm_package_provider import OsmPackageRegistry
        from .received_acra_provider import ReceivedAcraRegistry
        from .csv_acra_provider import CsvAcraRegistry
        from .owner_csv_provider import OwnerCsvRegistry
        if spec.handler=='provider' and type(self.provider_registry) in {ReceivedAcraRegistry,CsvAcraRegistry,OwnerCsvRegistry}:
            adapter=self.provider_registry.adapter;receipt=adapter.ingress.receipt(spec.provider,identity)
            synthetic=receipt['synthetic'] if receipt else adapter.source.synthetic
            return dict(execution_id=identity,worker_status=row['status'],synthetic=synthetic,
                storage_scope='synthetic_test' if synthetic else 'isolated_business',production_authorized=False,
                input_origin=receipt['input_origin'] if receipt else None,new_collection=bool(receipt and receipt['new_collection']),
                ingested=bool(receipt and receipt['ingested']),business_ingested=bool(receipt and receipt['business_ingested']),
                persistence=receipt,records=[],blocked_reason=None if receipt else 'no_committed_target_receipt')
        if spec.handler=='provider' and spec.provider=='osm' and type(self.provider_registry) is OsmPackageRegistry:
            # Original durable receipts remain queryable after execution permission expires.
            from ..lead_collection.osm_ingress import OsmIngress
            receipt=OsmIngress.read_receipt(self.provider_registry.adapter.database,identity)
            synthetic=receipt['synthetic'] if receipt else True
            return dict(execution_id=identity,worker_status=row['status'],synthetic=synthetic,
                storage_scope='synthetic_test' if synthetic else 'isolated_odbl_business',production_authorized=False,
                ingested=bool(receipt and receipt['committed']),business_ingested=bool(receipt and receipt['business_ingested']),
                persistence=receipt,records=[],blocked_reason=None if receipt else 'no_committed_target_receipt')
        if spec.handler=='provider' and type(self.provider_registry) is RetainedRegistry:
            self._provider_gate(spec)
            receipt=self.provider_registry.adapter.ingress.receipt(spec.provider,identity)
            return dict(execution_id=identity,worker_status=row['status'],synthetic=False,storage_scope='isolated_business',
                input_origin='retained_local_no_new_collection',new_collection=False,production_authorized=False,
                ingested=bool(receipt and receipt['business_ingested']),business_ingested=bool(receipt and receipt['business_ingested']),
                persistence=receipt,records=[],blocked_reason=None if receipt else 'no_committed_target_receipt')
        if spec.handler!='offline_compiled':raise WorkerError('invalid_input')
        self._provider_gate(spec)
        ingress=self.provider_registry.adapter.ingress
        if ingress is not None:
            receipt=ingress.receipt(spec.provider,identity)
            return dict(execution_id=identity,worker_status=row['status'],synthetic=True,
                storage_scope='synthetic_test',ingested=bool(receipt and receipt['committed']),business_ingested=False,
                persistence=receipt,records=[],projection='durable_test_receipt_not_business_ingress',
                blocked_reason=None if receipt else 'no_committed_target_receipt',
                odbl_http_fields='blocked' if spec.provider=='osm' else 'not_applicable')
        if row['status']!='completed':raise WorkerError('invalid_input')
        if self.authorization(row['authorization_id'])['license_version']!=self.provider_registry.adapter.permission_version:
            raise WorkerError('source_version_changed')
        batch=self.provider_registry.adapter.batch(spec)
        if batch.records and {r.source_version for r in batch.records}!={row['source_version']}:raise WorkerError('source_version_changed')
        if len(batch.records)!=(row['checkpoint'] or {}).get('observed_count'):raise WorkerError('step_conflict')
        return dict(batch.model_dump(mode='json'),execution_id=identity,compile_hash=spec.compile_hash,
            projection='recomputed_from_hash_bound_synthetic_fixture',ingested=False)

    def _collection_filter(self, plan_column):
        if not self.collection_only:return ''
        return (' AND EXISTS (SELECT 1 FROM worker_collection_children child WHERE child.plan_id='
                +plan_column+')')

    def _acra_pilot_transport(self):
        from .acra_pilot import FilteredDownloadTransport
        transport=getattr(getattr(self.provider_registry,'adapter',None),'transport',None)
        return transport if type(transport) is FilteredDownloadTransport else None

    def claim(self,worker_id,*,lease_seconds=30,execution_id=None,resume_observed=False):
        if not 1<=lease_seconds<=300:raise WorkerError('invalid_input')
        transport=self._acra_pilot_transport()
        observed=getattr(getattr(self.provider_registry,'adapter',None),'observed_pilot',None)
        adapter=getattr(self.provider_registry,'adapter',None)
        if (transport is not None or observed or getattr(adapter,'requires_directed_execution',False)) and execution_id is None:
            raise WorkerError('real_network_disabled')
        if (observed and execution_id!=observed.execution_id) or (resume_observed and not observed):
            raise WorkerError('authorization_scope')
        predicate=(" AND json_extract(r.spec_json,'$.provider') NOT IN (?,?)"
                   " AND json_extract(r.spec_json,'$.osm_email_scope_sha256') IS NULL"
                   " AND json_extract(r.spec_json,'$.osm_pbf_scope_sha256') IS NULL"
                   " AND coalesce(r.authorization_id,'') != ?")
        params=('queued', SG_WEBSITE_PROVIDER, SG_BCA_PROVIDER,
                'sg_overture_range_'+CONTACT_FOOTER_OPERATION)
        if execution_id is not None:
            try:
                if str(UUID(execution_id)) != execution_id:raise ValueError()
            except (ValueError,TypeError,AttributeError):
                raise WorkerError('invalid_input') from None
            predicate=' AND r.id=? AND r.started_at IS NULL AND r.external_pending=0'
            params=('queued', execution_id)
        if transport is not None:
            from types import SimpleNamespace
            run=self.run(execution_id)
            if run['status']!='queued' or run['started_at'] is not None or run['external_pending']:
                return None
            transport.check(SimpleNamespace(execution_id=execution_id,run=run,service=self))
            if resume_observed and transport.observed:raise WorkerError('unsafe_resume')
        if resume_observed:
            return self._claim_observed_reconciliation(worker_id,execution_id,lease_seconds)
        with self.store.queue_write('claim') as con:
            governed=self._governed(con)
            if governed and self.execution_fence is None:raise WorkerError('real_network_disabled')
            rows=con.execute('SELECT r.* FROM worker_runs r WHERE r.status=? '
                +self._collection_filter('r.plan_id')+predicate+' ORDER BY r.created_at, r.rowid LIMIT 1000',params).fetchall()
            for r in rows:
                if con.execute("SELECT 1 FROM worker_runs WHERE plan_id=? AND status='running'",(r['plan_id'],)).fetchone():continue
                if not governed and (str(r['authorization_id']).startswith(('dev_bb_', 'sg_bca_once_')) or
                        con.execute("""SELECT 1 FROM worker_runs WHERE status='running'
                            AND (authorization_id GLOB 'dev_bb_*' OR authorization_id GLOB 'sg_bca_once_*')""").fetchone()):
                    from .dev_standing import can_claim
                    if not can_claim(con, r):continue
                try:self._authorization(con,r,starting=True)
                except WorkerError as e:
                    if e.code=='emergency_stopped' or governed and e.code in {'authorization_paused','plan_paused'}:continue
                    self._terminal(con,r,'blocked',e.code);continue
                now=self.clock();spec=TaskSpec.model_validate_json(r['spec_json']);token=str(uuid4())
                deadline=r['deadline'] or now.timestamp()+spec.timeout_seconds
                if now.timestamp()>=deadline:self._terminal(con,r,'failed','task_timeout');continue
                con.execute("UPDATE worker_runs SET status='running',lease_owner=?,lease_token=?,lease_until=?,deadline=?,heartbeat_at=?,started_at=coalesce(started_at,?) WHERE id=?",
                    (worker_id,token,now.timestamp()+lease_seconds,deadline,stamp(now),stamp(now),r['id']))
                con.execute('UPDATE worker_plans SET last_attempt_at=? WHERE id=?',(stamp(now),r['plan_id']))
                self._event(con,r['id'],'claimed')
                found=r['id'];break
            else:return None
        return self.run(found,internal=True)

    def _claim_observed_reconciliation(self,worker_id,execution_id,lease_seconds):
        with self.store.queue_write('claim') as con:
            row=con.execute('SELECT * FROM worker_runs WHERE id=?',(execution_id,)).fetchone()
            at=self.clock().timestamp()
            if (self._governed(con) or not row or not row['started_at']
                    or row['status'] not in {'running','needs_reconciliation'}
                    or (row['lease_until'] is not None and row['lease_until']>at)
                    or row['cancel_requested'] or row['pause_requested']):
                return None
            self._authorization(con,row)
            if row['deadline']<=at:raise WorkerError('task_timeout')
            con.execute("UPDATE worker_runs SET status='running',lease_owner=?,lease_token=?,lease_until=?,heartbeat_at=? WHERE id=?",
                        (worker_id,str(uuid4()),at+lease_seconds,stamp(self.clock()),execution_id))
            self._event(con,execution_id,'observed_reconciliation_claimed')
        return self.run(execution_id,internal=True)

    def heartbeat(self,identity,token,*,lease_seconds=30):
        with self.store.queue_write('claim') as con:
            self._checked(con,identity,token)
            con.execute('UPDATE worker_runs SET heartbeat_at=?,lease_until=? WHERE id=?',(stamp(self.clock()),self.clock().timestamp()+lease_seconds,identity))

    def commit_step(self,identity,token,key,checkpoint,count):
        if not isinstance(key,str) or len(key)>100 or type(count) is not int or not 0<=count<=1000:raise WorkerError('invalid_input')
        # Typed, content-free checkpoint: no source records, URLs or arbitrary JSON.
        if set(checkpoint)-{'step','offset','observed_count'} or any(type(v) is not int or not 0<=v<=1000000 for v in checkpoint.values()):raise WorkerError('invalid_input')
        raw=encoded(checkpoint)
        with self.store.queue_write('checkpoint') as con:
            r=self._checked(con,identity,token)
            if r['external_pending']:raise WorkerError('unsafe_resume')
            old=con.execute('SELECT checkpoint_json,result_count FROM worker_steps WHERE run_id=? AND step_key=?',(identity,key)).fetchone()
            if old:
                if tuple(old)!=(raw,count):raise WorkerError('step_conflict')
                return
            total=con.execute('SELECT coalesce(sum(result_count),0) FROM worker_steps WHERE run_id=?',(identity,)).fetchone()[0]
            if total+count>TaskSpec.model_validate_json(r['spec_json']).limits.max_records:raise WorkerError('resource_limit')
            con.execute('INSERT INTO worker_steps VALUES(?,?,?,?)',(identity,key,raw,count))
            con.execute('UPDATE worker_runs SET checkpoint_json=? WHERE id=?',(raw,identity));self._event(con,identity,'checkpoint')

    def effects(self,identity):
        with self.store.connect() as con:return con.execute('SELECT coalesce(sum(result_count),0) FROM worker_steps WHERE run_id=?',(identity,)).fetchone()[0]

    def lock_version(self,identity,token,version):
        if not isinstance(version,str) or not 1<=len(version)<=100 or any(ord(c)<32 for c in version):raise WorkerError('invalid_input')
        with self.store.queue_write('checkpoint') as con:
            r=self._checked(con,identity,token);g=self._authorization(con,r)
            if r['source_version'] and r['source_version']!=version or g.version_policy=='pinned' and g.pinned_version!=version:
                raise WorkerError('source_version_changed')
            con.execute('UPDATE worker_runs SET source_version=?,locked_hash=? WHERE id=?',(version,fingerprint(dict(scope_hash=r['scope_hash'],version=version)),identity))
            self._event(con,identity,'version_locked')

    def ledger(self,identity,token):
        def guard(con,provider,run_id,operation,cost):
            con.row_factory=sqlite3.Row
            r=self._checked(con,identity,token);g=self._authorization(con,r);spec=TaskSpec.model_validate_json(r['spec_json'])
            if provider!=spec.provider or run_id!=identity:raise WorkerError('real_network_disabled')
            if provider == SG_BCA_PROVIDER and operation == 'bca_cr10b_leads':
                from .sg_bca_leads import check_budget
                check_budget(con, self.clock())
            if provider == SG_BCA_PROVIDER and operation == 'bca_scale_page':
                from .sg_bca_leads import check_scale_page
                check_scale_page(con, self.clock(), self.provider_registry.adapter)
            if type(g) is DevPbfDelegation:
                from .dev_standing import budget
                budget(con,self.clock(),1,issued=self.provider_registry.adapter.value['issued_at'])
            if spec.handler=='provider':
                self._provider_gate(spec)
                from .contracts import AcraIdentityAuthorization
                if spec.overture_scope_sha256 is not None:
                    if cost != 0 or operation not in {'overture_places_head','overture_places_range'}:
                        raise WorkerError('invalid_input')
                elif spec.osm_pbf_scope_sha256 or spec.osm_email_scope_sha256 or provider in {WEBSITE_FIXTURE_PROVIDER, DEV_WEBSITE_PROVIDER, SG_WEBSITE_PROVIDER, SG_BCA_PROVIDER} or type(g) is AcraIdentityAuthorization:
                    if cost != 0 or operation not in self.provider_registry.adapter.operations:
                        raise WorkerError('invalid_input')
                elif operation not in {'acra_metadata','acra_initiate_download','acra_poll_download','acra_download_file'}:
                    raise WorkerError('invalid_input')
            elif spec.handler!='offline_fixture' or operation!='fixture_request':raise WorkerError('real_network_disabled')
            if type(g) is AcraCDownloadAuthorization:
                caps={'acra_initiate_download':1,'acra_poll_download':2,'acra_metadata':1,'acra_download_file':1}
                sent=con.execute('SELECT count(*) FROM provider_usage WHERE run_id=? AND operation=?',(identity,operation)).fetchone()[0]
                if operation not in caps or sent>=caps[operation]:raise WorkerError('request_budget')
            used=con.execute('SELECT count(*),coalesce(sum(u.cost_microusd),0) FROM provider_usage u JOIN worker_runs r ON u.run_id=r.id WHERE r.authorization_id=?',(g.authorization_id,)).fetchone()
            per_run=con.execute('SELECT count(*) FROM provider_usage WHERE run_id=?',(identity,)).fetchone()[0]
            daily=con.execute('SELECT count(*) FROM provider_usage u JOIN worker_runs r ON u.run_id=r.id WHERE r.authorization_id=? AND substr(u.created_at,1,10)=?',(g.authorization_id,self.clock().date().isoformat())).fetchone()[0]
            if type(cost) is not int or cost<0:raise WorkerError('invalid_input')
            if used[0]>=g.maximum_requests or per_run>=min(g.maximum_requests_per_run,spec.limits.max_requests) or daily>=g.maximum_requests_per_day:raise WorkerError('request_budget')
            if used[1]+cost>g.maximum_cost_microusd:raise WorkerError('cost_budget')
            if r['external_pending']:raise WorkerError('unsafe_resume')
            try:
                from .autonomy import check_reservation
            except ImportError:
                if con.execute("SELECT 1 FROM sqlite_master WHERE name='worker_collection_children'").fetchone():
                    if con.execute('SELECT 1 FROM worker_collection_children WHERE plan_id=? OR run_id=?',
                        (r['plan_id'],r['id'])).fetchone():raise WorkerError('authorization_missing')
            else:check_reservation(self,con,r,provider,operation,cost)
            con.execute('UPDATE worker_runs SET external_pending=1 WHERE id=?',(identity,));self._event(con,identity,'request_reserved')
        return UsageLedger(self.path,initialize=False,reservation_guard=guard,clock=self.clock)

    def request_limits(self,identity):
        r=self.run(identity);spec=TaskSpec.model_validate(r['spec'])
        # Fixture transport tests use the same legacy quota ceilings, not a new HTTP client.
        return Limits(max_requests_per_run=max(1,spec.limits.max_requests),max_requests_per_day=1000,
            monthly_budget_usd=spec.limits.max_cost_usd,timeout_seconds=min(60,spec.timeout_seconds),retries=0,min_interval_seconds=0,max_response_mb=1)

    def acknowledge_request(self,identity,token,ticket,checkpoint,count,*,settled_status='ok'):
        if set(checkpoint)-{'step','offset','observed_count'} or any(type(v) is not int or not 0<=v<=1000000 for v in checkpoint.values()) or type(count) is not int or not 0<=count<=1000:
            raise WorkerError('invalid_input')
        with self.store.queue_write('request') as con:
            run=self._checked(con,identity,token)
            call=con.execute('SELECT status,provider FROM provider_usage WHERE id=? AND run_id=?',(ticket,identity)).fetchone()
            from .acra_identity_lookup import PREFIX as IDENTITY_PREFIX
            from .acra_wide_projection import PREFIX as WIDE_PREFIX
            acra_known_failure = str(run['authorization_id']).startswith((IDENTITY_PREFIX,WIDE_PREFIX)) and settled_status in {'http_error','format_error','response_limit'}
            bca_known_failure = (call and call['provider']==SG_BCA_PROVIDER
                                 and settled_status in {'http_error','format_error','response_limit'})
            mail_failure = (call and call['provider']=='osm' and (str(run['authorization_id']).startswith('dev_bb_')
                            or run['authorization_id'] in {'sg_osm_mail_01','sg_osm_contact_only_01','sg_geofabrik_contact_01','sg_bbbike_contact_01'})
                            and settled_status in {'http_error','format_error','response_limit'})
            if (not call or call['status']!=settled_status or settled_status!='ok' and not acra_known_failure and not bca_known_failure and not mail_failure and
                    (call['provider'] not in {WEBSITE_FIXTURE_PROVIDER, DEV_WEBSITE_PROVIDER, SG_WEBSITE_PROVIDER}
                     or settled_status not in {'http_error','network_error','response_limit'})):
                raise WorkerError('unsafe_resume')
            raw=encoded(checkpoint)
            old=con.execute('SELECT checkpoint_json,result_count FROM worker_steps WHERE run_id=? AND step_key=?',(identity,'request:'+str(ticket))).fetchone()
            if old:
                if tuple(old)!=(raw,count):raise WorkerError('step_conflict')
                return
            total=con.execute('SELECT coalesce(sum(result_count),0) FROM worker_steps WHERE run_id=?',(identity,)).fetchone()[0]
            if total+count>TaskSpec.model_validate_json(run['spec_json']).limits.max_records:raise WorkerError('resource_limit')
            con.execute('INSERT INTO worker_steps VALUES(?,?,?,?)',(identity,'request:'+str(ticket),raw,count))
            con.execute('UPDATE worker_runs SET external_pending=0,checkpoint_json=? WHERE id=?',(raw,identity))
            self._event(con,identity,'checkpoint')

    def _terminal(self,con,r,status,code,*,verified_real=False):
        from .retained_provider import RetainedRegistry
        from .osm_package_provider import OsmPackageRegistry
        from .received_acra_provider import ReceivedAcraRegistry
        from .csv_acra_provider import CsvAcraRegistry
        from .owner_csv_provider import OwnerCsvRegistry
        spec=TaskSpec.model_validate_json(r['spec_json'])
        osm_real=False
        if spec.osm_pbf_scope_sha256:
            from .sg_pbf_contacts import PbfRegistry
            osm_real = type(self.provider_registry) is PbfRegistry and spec == self.provider_registry.adapter.spec
        if spec.osm_email_scope_sha256:
            from .sg_contact_email import MailRegistry
            osm_real = type(self.provider_registry) is MailRegistry and spec == self.provider_registry.adapter.spec
        if spec.handler=='provider' and spec.provider=='osm' and type(self.provider_registry) is OsmPackageRegistry:
            from ..lead_collection.osm_ingress import OsmIngress
            receipt=OsmIngress.read_receipt(self.provider_registry.adapter.database,r['id'])
            osm_real=bool(receipt and not receipt['synthetic'])
        used=0 if self._governed(con) else con.execute('SELECT count(*) FROM provider_usage WHERE run_id=?',(r['id'],)).fetchone()[0]
        count=con.execute('SELECT coalesce(sum(result_count),0) FROM worker_steps WHERE run_id=?',(r['id'],)).fetchone()[0]
        transport=self._acra_pilot_transport()
        from .observed_live import PREFIX
        from .collection_live import PREFIX as COLLECTION_PREFIX
        from .acra_identity_lookup import IdentityLookupRegistry
        from .acra_wide_projection import WideProjectionRegistry
        acra_live=bool(transport and not transport.synthetic and (
            transport.pinned and str(r['authorization_id']).startswith('acra_c_download_')
            or transport.observed and str(r['authorization_id']).startswith((PREFIX,COLLECTION_PREFIX))))
        pinned_detail = None
        if transport and transport.pinned and transport.scope and transport.scope['execution_id']==r['id']:
            from .provider_accounting import pinned_receipt_detail
            pinned_detail = pinned_receipt_detail(con,r['id'],transport.scope)
        overture_real=False
        if spec.overture_scope_sha256 is not None:
            from .overture_range import OvertureRangeRegistry
            overture_real=(type(self.provider_registry) is OvertureRangeRegistry
                and spec==self.provider_registry.adapter.spec and not self.provider_registry.adapter.grant.synthetic)
        bca_real = False
        if spec.provider == SG_BCA_PROVIDER:
            from .sg_bca import BcaLookupRegistry
            bca_real = (type(self.provider_registry) is BcaLookupRegistry and spec == self.provider_registry.adapter.spec
                        and not self.provider_registry.adapter.grant.synthetic)
        receipt=ExecutionReceipt(execution_id=r['id'],task_id=r['plan_id'],plan_id=r['plan_id'],scope_hash=r['scope_hash'],
            authorization_id=r['authorization_id'] or 'missing',status=status if status in {'completed','waiting','partial','skip_unchanged','failed','cancelled'} else 'blocked',
            actual_requests=used,processed_records=count,known_total_records=None,acra_pinned=pinned_detail,
            synthetic=not verified_real and spec.handler!='local_query' and spec.provider not in {DEV_WEBSITE_PROVIDER, SG_WEBSITE_PROVIDER} and not (
                spec.handler=='provider' and (spec.provider=='sg_acra' and type(self.provider_registry) is RetainedRegistry
                or acra_live or osm_real or overture_real or bca_real or type(self.provider_registry) in {IdentityLookupRegistry,WideProjectionRegistry}
                or type(self.provider_registry) in {ReceivedAcraRegistry,CsvAcraRegistry,OwnerCsvRegistry} and not self.provider_registry.adapter.source.synthetic)))
        con.execute('UPDATE worker_runs SET status=?,error_code=?,receipt_json=?,ended_at=?,lease_token=NULL,lease_until=NULL WHERE id=?',
            (status,code if code in CODES else 'handler_failed',receipt.model_dump_json(),stamp(self.clock()),r['id']))
        self._event(con,r['id'],code)
        if status in {'completed','skip_unchanged'}:con.execute('UPDATE worker_plans SET last_success_at=? WHERE id=?',(stamp(self.clock()),r['plan_id']))

    def finish(self,identity,token,status,code='completed'):
        if status not in {'completed','partial','waiting','skip_unchanged','failed','blocked','cancelled','needs_reconciliation','paused'}:raise WorkerError('invalid_input')
        with self.store.queue_write('finish') as con:
            r=con.execute('SELECT * FROM worker_runs WHERE id=?',(identity,)).fetchone()
            if not r or r['lease_token']!=token or r['status']!='running' or r['lease_until']<=self.clock().timestamp():raise WorkerError('lease_lost')
            if r['external_pending']:
                if self.execution_fence is not None:self.execution_fence.recover(con,r)
                status='needs_reconciliation';code='unsafe_resume'
            elif r['cancel_requested']:status='cancelled';code='cancelled'
            elif 'pause_requested' in r.keys() and r['pause_requested']:
                self._pause_at_checkpoint(con,r);return
            elif status=='paused':raise WorkerError('unsafe_resume')
            self._terminal(con,r,status,code)

    def _pause_at_checkpoint(self,con,row):
        con.execute("""UPDATE worker_runs SET status='paused',paused_at=?,pause_requested=1,
            lease_token=NULL,lease_until=NULL,ended_at=NULL,error_code='run_paused',receipt_json=NULL WHERE id=?""",
            (stamp(self.clock()),row['id']))
        self._event(con,row['id'],'run_paused')

    def pause_run(self,identity,*,connection=None):
        with self._control_connection(connection) as con:
            self._require_controls(con)
            r=con.execute('SELECT * FROM worker_runs WHERE id=?',(identity,)).fetchone()
            if not r:raise WorkerError('not_found')
            if r['status'] in {'queued','waiting'}:
                if r['external_pending']:self._terminal(con,r,'needs_reconciliation','unsafe_resume')
                else:self._pause_at_checkpoint(con,r)
            elif r['status']=='running':
                con.execute('UPDATE worker_runs SET pause_requested=1 WHERE id=?',(identity,))
                self._event(con,identity,'run_paused')
            elif r['status']!='paused':raise WorkerError('unsafe_resume')
            return self._run_value(con.execute('SELECT * FROM worker_runs WHERE id=?',(identity,)).fetchone())

    def continue_run(self,identity,*,connection=None):
        with self._control_connection(connection) as con:
            self._require_controls(con)
            r=con.execute('SELECT * FROM worker_runs WHERE id=?',(identity,)).fetchone()
            if not r or r['status']!='paused' or r['external_pending'] or r['cancel_requested']:
                raise WorkerError('unsafe_resume')
            self._authorization(con,r)
            elapsed=max(0,(self.clock()-datetime.fromisoformat(r['paused_at'])).total_seconds()) if r['paused_at'] else 0
            con.execute("""UPDATE worker_runs SET status='queued',pause_requested=0,paused_at=NULL,
                ended_at=NULL,error_code=NULL,receipt_json=NULL,deadline=CASE WHEN deadline IS NULL THEN NULL ELSE deadline+? END
                WHERE id=?""",(elapsed,identity))
            self._event(con,identity,'resumed')
            return self._run_value(con.execute('SELECT * FROM worker_runs WHERE id=?',(identity,)).fetchone())

    def release(self,identity,token):
        with self.store.queue_write('recover') as con:
            r=self._checked(con,identity,token)
            if r['external_pending']:raise WorkerError('unsafe_resume')
            con.execute("UPDATE worker_runs SET status='queued',lease_token=NULL,lease_until=NULL WHERE id=?",(identity,))
            self._event(con,identity,'worker_stopped')

    def recover(self):
        count=0
        with self.store.queue_write('recover') as con:
            if self._governed(con) and self.execution_fence is None:raise WorkerError('real_network_disabled')
            rows=con.execute("SELECT * FROM worker_runs WHERE status='running' AND lease_until<=? "
                +self._collection_filter('worker_runs.plan_id'),(self.clock().timestamp(),)).fetchall()
            for r in rows:
                if self.execution_fence is not None:
                    outcome=self.execution_fence.recover(con,r)
                    if outcome is not None:
                        self._terminal(con,r,*outcome);count+=1;continue
                    pending=False
                else:
                    pending=con.execute("SELECT 1 FROM provider_usage WHERE run_id=? AND status='reserved'",(r['id'],)).fetchone()
                if r['external_pending'] or pending:self._terminal(con,r,'needs_reconciliation','unsafe_resume')
                elif r['cancel_requested']:self._terminal(con,r,'cancelled','cancelled')
                elif 'pause_requested' in r.keys() and r['pause_requested']:self._pause_at_checkpoint(con,r)
                elif r['deadline']<=self.clock().timestamp():self._terminal(con,r,'failed','task_timeout')
                else:
                    con.execute("UPDATE worker_runs SET status='queued',lease_token=NULL,lease_until=NULL WHERE id=?",(r['id'],));self._event(con,r['id'],'recovered')
                count+=1
        return count

    def cancel(self,identity,*,connection=None):
        with self._control_connection(connection) as con:
            r=con.execute('SELECT * FROM worker_runs WHERE id=?',(identity,)).fetchone()
            if not r:raise WorkerError('not_found')
            if r['status'] in {'queued','waiting','paused'}:
                if r['external_pending']:self._terminal(con,r,'needs_reconciliation','unsafe_resume')
                else:self._terminal(con,r,'cancelled','cancelled')
            elif r['status']=='running':
                con.execute('UPDATE worker_runs SET cancel_requested=1 WHERE id=?',(identity,))
                self._event(con,identity,'cancelled')
            return self._run_value(con.execute('SELECT * FROM worker_runs WHERE id=?',(identity,)).fetchone())

    def resume(self,identity):
        with self.store.queue_write('recover') as con:
            r=con.execute('SELECT * FROM worker_runs WHERE id=?',(identity,)).fetchone()
            if not r or r['status']!='waiting' or r['external_pending']:raise WorkerError('unsafe_resume')
            self._authorization(con,r)
            con.execute("UPDATE worker_runs SET status='queued',ended_at=NULL WHERE id=?",(identity,));self._event(con,identity,'resumed')

    @staticmethod
    def _run_value(r,*,internal=False):
        v=dict(r);v['execution_id']=v.pop('id')
        for source,dest in [('spec_json','spec'),('checkpoint_json','checkpoint'),('receipt_json','receipt')]:v[dest]=json.loads(v.pop(source)) if v[source] else None
        if not internal:v.pop('lease_token',None)
        return v

    def run(self,identity,*,internal=False):
        with self.store.connect() as con:r=con.execute('SELECT * FROM worker_runs WHERE id=?',(identity,)).fetchone()
        if not r:raise WorkerError('not_found')
        v=self._run_value(r,internal=internal)
        if v['spec']['handler']=='provider':v['provider_execution']=self.provider_status(identity)
        return v

    def prior_version(self,plan_id,scope_hash,identity):
        with self.store.connect() as con:
            r=con.execute("SELECT source_version FROM worker_runs WHERE plan_id=? AND scope_hash=? AND id!=? AND status IN ('completed','skip_unchanged') ORDER BY ended_at DESC LIMIT 1",(plan_id,scope_hash,identity)).fetchone()
        return r[0] if r else None

    def history(self,plan_id=None,*,limit=100,offset=0):
        if not 1<=limit<=100 or not 0<=offset<=100000:raise WorkerError('invalid_input')
        with self.store.connect() as con:
            ids=[r[0] for r in con.execute('SELECT id FROM worker_runs '+('WHERE plan_id=? ' if plan_id else '')+'ORDER BY created_at DESC,id LIMIT ? OFFSET ?',
                ((plan_id,) if plan_id else ())+(limit,offset))]
        return [self.run(i) for i in ids]

    def logs(self,identity=None,*,after_id=0,limit=100):
        if not 0<=after_id or not 1<=limit<=100:raise WorkerError('invalid_input')
        with self.store.connect() as con:
            return [dict(r) for r in con.execute('SELECT * FROM worker_events WHERE id>? '+('AND run_id=? ' if identity else '')+'ORDER BY id LIMIT ?',
                (after_id,identity,limit) if identity else (after_id,limit))]

    def budget(self,authorization_id=None,*,dimension=None,key=None,countries=None):
        if dimension is not None:
            return self.store.governed_usage(clock=self.clock).summary(dimension,key,countries=countries)
        from .usage_governance_schema import INACTIVE, MODE_KEY
        with self.store.connect() as con:
            sql='SELECT count(*),coalesce(sum(u.cost_microusd),0) FROM provider_usage u'
            where=[]
            if authorization_id:
                sql+=' JOIN worker_runs r ON u.run_id=r.id'
                where.append('r.authorization_id=?')
            mode=con.execute('SELECT value FROM worker_meta WHERE key=?',(MODE_KEY,)).fetchone()
            governed=mode is not None and mode[0]!=INACTIVE
            if governed:
                where.append('NOT EXISTS (SELECT 1 FROM usage_request_context c WHERE c.usage_id=u.id)')
            if where:
                sql+=' WHERE '+' AND '.join(where)
            row=con.execute(sql,(authorization_id,) if authorization_id else ()).fetchone()
        result=dict(requests=row[0],estimated_cost_microusd=row[1],authority_id=self.authority_id,
                    synthetic=True,real_network_enabled=False)
        if governed:
            result['governed_view_available']=True
        return result
