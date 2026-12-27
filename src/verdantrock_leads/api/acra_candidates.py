"""Fixed, local candidate review surface, separate from source and CRM commands."""
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import sqlite3
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import Depends, Header, Query, Request
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import Field

from ..b2b_sources.acra.isolated_candidates import CandidateError, CandidateStore, FILENAME
from ..b2b_sources.acra.rights_revisions import RightsError
from ..b2b_sources.models import SafeModel
from .auth import ApiError, PERMISSIONS
from ..b2b_sources.acra.batch import BatchStore
from ..b2b_sources.acra.collection_plan import BatchLimits, BatchSelection, industry_profiles, load_catalog, review_group
from ..lead_collection.router import CountrySourceRouter
from ..worker.acra_quota import AcraCQuota, source_cooldown
from ..worker.collection_live import standing_datasets, policy, recent_batches
from ..worker.contracts import WorkerError
from ..worker.service import WorkerService


class CandidateReview(SafeModel):
    decision: Literal['evidence_usable','rejected','needs_supplement','undo']
    reason: str = Field(min_length=1,max_length=1000)


def install(app, *, require, ok, bearer, verified_owner_session=False, candidate_stores=None):
    read=Depends(require('read'))

    def planning_config(principal):
        if 'SG' not in principal.countries or principal.role=='sales':
            raise ApiError('scope_forbidden',403)
        return Path(getattr(app.state.settings, 'config_dir', Path(__file__).resolve().parents[3]/'config'))

    @app.get('/v1/acra-batches/catalog')
    def acra_batch_catalog(request:Request, principal=read):
        directory=planning_config(principal)
        try:
            catalog=load_catalog(directory)
            return ok(request,dict(datasets=[d.public_status() for d in catalog.datasets],
                industries=industry_profiles(directory),observed_at=catalog.observed_at.isoformat(),
                source_url=catalog.source_url,can_execute=False))
        except (OSError,ValueError):
            raise ApiError('acra_catalog_unavailable',503) from None

    @app.get('/v1/acra-batches/preview')
    def acra_batch_preview(request:Request, shards:Annotated[str,Query(min_length=1,max_length=80)],
            codes:Annotated[str,Query(min_length=5,max_length=59)],
            match:Literal['primary','secondary','either']='primary',
            records:Annotated[int,Query(ge=1,le=20)]=20, principal=read):
        directory=planning_config(principal)
        try:
            selection=BatchSelection(shards=shards.split(','),codes=codes.split(','),match=match)
        except ValueError:
            raise ApiError('invalid_batch_selection',422) from None
        used=None
        maximum=6
        if verified_owner_session:
            workspace=app.state.settings.isolated_root.resolve()
            worker=(workspace/'worker.sqlite3').resolve()
            registry=candidate_stores.get('rights_registry') if candidate_stores else None
            if worker.parent==workspace and worker.is_file():
                try:
                    if registry:
                        maximum=policy(registry)
                    with closing(sqlite3.connect(worker.as_uri()+'?mode=ro',uri=True)) as con:
                        used,_=AcraCQuota(maximum).day_usage(con,datetime.now(timezone.utc))
                except (WorkerError,sqlite3.Error,OSError):
                    pass
        try:
            limits=BatchLimits(records_per_task=records,requests_per_day=maximum,
                               requests_already_reserved=min(used,600) if used is not None else 0)
            result=CountrySourceRouter.plan_acra_batch(directory,selection,limits,uuid4())
            registry=candidate_stores.get('rights_registry') if verified_owner_session and candidate_stores else None
            active_c=False
            if registry:
                try:
                    active_c=bool(registry.require().revision_id)
                except RightsError:
                    pass
            review=review_group(directory,result,[],existing_c_scope=active_c)
        except (ValueError,OSError):
            raise ApiError('acra_catalog_unavailable',503) from None
        return ok(request,{**result,'daily_balance_verified':used is not None,
            'remaining_internal_daily_requests':max(0, limits.requests_per_day-used) if used is not None else None,
            'rights_review':review})

    @app.get('/v1/acra-batches/wide')
    def acra_wide_status(request:Request, principal=read):
        from ..worker.acra_wide_background import CONTINUABLE_STATES, enabled
        from ..worker.acra_wide_campaign import status

        planning_config(principal)
        registry=candidate_stores.get('rights_registry') if candidate_stores else None
        if not verified_owner_session or not registry or principal.role!='admin':
            raise ApiError('acra_candidate_review_forbidden',403)
        workspace=app.state.settings.isolated_root.resolve()
        worker=(workspace/'worker.sqlite3').resolve()
        if worker.parent!=workspace or not worker.is_file():
            raise ApiError('candidate_store_unavailable',503)
        try:
            queue=status(WorkerService(worker),registry)
            background=queue['state'] in CONTINUABLE_STATES and enabled(registry,queue.get('campaign_id'))
            return ok(request,dict(queue,background_enabled=background))
        except (WorkerError,RightsError,OSError,ValueError,sqlite3.Error):
            raise ApiError('acra_wide_campaign_unavailable',503) from None

    @app.get('/v1/acra-batches/status')
    def acra_batch_status(request:Request, principal=read):
        from ..worker.acra_automation_schedule import AcraAutomationSchedule, evaluate_schedule
        from ..worker.acra_standing import configuration, standing

        planning_config(principal)
        registry=candidate_stores.get('rights_registry') if candidate_stores else None
        if not verified_owner_session or not registry or principal.role!='admin':
            raise ApiError('acra_candidate_review_forbidden',403)
        workspace=app.state.settings.isolated_root.resolve()
        worker=(workspace/'worker.sqlite3').resolve()
        if worker.parent!=workspace or not worker.is_file() or not candidate_stores.get('candidate'):
            raise ApiError('candidate_store_unavailable',503)
        try:
            maximum=policy(registry)
            now=datetime.now(timezone.utc)
            service=WorkerService(worker)
            if service.authority_id!=registry.binding['worker_authority']:
                raise WorkerError('authorization_scope')
            with closing(sqlite3.connect(worker.as_uri()+'?mode=ro',uri=True)) as con:
                used,_=AcraCQuota(maximum).day_usage(con,now)
                cooldown=source_cooldown(con)
            rights={}
            for dataset in standing_datasets():
                try:
                    registry.for_dataset(dataset).require()
                    rights[dataset.shard]='active'
                except RightsError:
                    rights[dataset.shard]='review_required'
            batches=recent_batches(registry,service,CandidateStore(candidate_stores['candidate']))
            batch=batches[0] if batches else None
            authorization=None
            grant=None
            try:
                grant,_=standing(registry)
                authorization=dict(shards=grant['scope']['shards'],manual=grant['scope']['manual'],
                    automatic=grant['scope']['automatic'],valid_until=grant['valid_until'],
                    max_daily_slots=grant['scope'].get('max_daily_slots',1),queries=grant['scope'].get('queries',{}))
            except WorkerError:
                pass
            config=configuration(registry)
            schedule=AcraAutomationSchedule.model_validate(config['settings']) if config else AcraAutomationSchedule()
            host_signal=getattr(app.state,'acra_scheduler_ready',None)
            host=host_signal is not None and host_signal.is_set()
            authorized=bool(grant and config and config['grant_revision']==grant['revision'] and grant['scope']['automatic'])
            scheduler_state=('off' if not schedule.enabled else 'host_unavailable' if not host else
                             'authorization_required' if not authorized else 'ready')
            next_run=(evaluate_schedule(schedule,now=now,next_run_at=None).next_run_at
                      if scheduler_state=='ready' else None)
            scheduler=dict(settings=schedule.model_dump(mode='json'),host=host,state=scheduler_state,
                next_run_at=next_run.isoformat() if next_run else None,
                windows_login=getattr(app.state,'windows_login_startup',lambda:'unavailable')())
            running_ids=[row['execution_id'] for item in batches for row in item['children'] if row['status']=='running']
            scoped_worker='idle'
            if running_ids:
                placeholders=','.join('?' for _ in running_ids)
                with closing(sqlite3.connect(worker.as_uri()+'?mode=ro',uri=True)) as con:
                    active=con.execute(f"SELECT 1 FROM worker_runs WHERE id IN ({placeholders}) AND status='running' "
                                       'AND lease_until>? LIMIT 1',(*running_ids,now.timestamp())).fetchone()
                scoped_worker='running' if active else 'recovery_required'
        except (WorkerError,RightsError,sqlite3.Error,OSError,ValueError):
            raise ApiError('candidate_store_unavailable',503) from None
        return ok(request,dict(batch=batch,history=batches[1:],rights=rights,standing=authorization,scheduler=scheduler,cooldown=cooldown,
            scoped_worker=scoped_worker,
            internal_daily=dict(maximum=maximum,used=used,
            remaining=max(0,maximum-used),resets_at=(now.replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=1)).isoformat()),
            windows=dict(per_10_seconds=2,per_60_seconds=5,minimum_interval_seconds=13),official_daily='unknown'))

    @app.middleware('http')
    async def acra_no_cache(request, call_next):
        response = await call_next(request)
        if request.url.path.startswith(('/v1/acra-candidates','/v1/acra-batches')):
            response.headers['Cache-Control'] = 'no-store'
        return response

    def store_for(principal, *, content=True, maintenance=False):
        if 'SG' not in principal.countries:raise ApiError('scope_forbidden',403)
        if principal.role=='sales':raise ApiError('acra_candidate_purpose_forbidden',403)
        root=app.state.settings.isolated_root
        if root is None:raise ApiError('candidate_store_unavailable',503)
        registry=candidate_stores.get('rights_registry') if candidate_stores else None
        options={}
        if registry:
            from ..worker.collection_live import CollectionRightsAccess

            access=CollectionRightsAccess(registry)
            if not maintenance:
                try:
                    access.require()
                except RightsError:
                    if content:raise ApiError('acra_candidate_rights_unverified',403) from None
                    return None
            options['require_revision']=access.require
            options['admitted_revisions']=access.current
        if candidate_stores and registry and candidate_stores.get('provisioned_hashes'):
            from ..worker.observed_live import approved_store_seal
            try:
                options['observed_seal']=approved_store_seal(registry,candidate_stores['provisioned_hashes'])
            except (ValueError,OSError):
                raise ApiError('candidate_store_unavailable',503) from None
        store=CandidateStore(candidate_stores['candidate'] if candidate_stores else root.resolve()/FILENAME,**options)
        if not store.installed():raise ApiError('candidate_store_unavailable',503)
        if candidate_stores and not candidate_stores['content_enabled'] and not registry:
            if content:raise ApiError('acra_candidate_rights_unverified',403)
            return None
        return store

    def owner(principal, credentials, *, required=False):
        if verified_owner_session and credentials and 'acra_candidate_review' in PERMISSIONS[principal.role]:
            return True  # SAFE_START's read dependency validates the same Owner session.
        runtime=app.state.owner_runtime
        if runtime is not None and credentials and 'acra_candidate_review' in PERMISSIONS[principal.role]:
            try:actor=runtime._actor(credentials.credentials)
            except ApiError:
                if required:raise
            else:
                if actor.employee_id==principal.employee_id and 'SG' in actor.countries:
                    return True
        if required:raise ApiError('acra_review_forbidden',403)
        return False

    def perform(request, command):
        try:return ok(request,command())
        except CandidateError as e:raise ApiError(e.code,e.status) from None

    @app.get('/v1/acra-candidates')
    def acra_candidate_list(request:Request, principal=read,
            status:Literal['pending','evidence_usable','rejected','needs_supplement']|None=None,
            since:date|None=None, shard:Annotated[str|None,Query(pattern=r'^(?:[A-Z]|Others)$')]=None,
            batch_id:UUID|None=None, code:Annotated[str|None,Query(pattern=r'^[0-9]{5}$')]=None,
            uen:Annotated[str|None,Query(pattern=r'^[0-9A-Z]{9,10}$')]=None,
            name:Annotated[str|None,Query(max_length=120)]=None,
            product:Annotated[str|None,Query(max_length=20)]=None, side:Literal['primary','secondary']|None=None,
            offset:Annotated[int,Query(ge=0,le=10000)]=0):
        since_at=datetime.combine(since,datetime.min.time(),tzinfo=timezone.utc) if since else None
        def list_visible():
            store=store_for(principal,content=False)
            if store is None:return dict(items=[],next_offset=None)
            return store.list(status=status,since=since_at,shard=shard,offset=offset,
                              batch_id=str(batch_id) if batch_id else None,code=code,uen=uen,
                              name=name,product=product,side=side)
        return perform(request,list_visible)

    @app.get('/v1/acra-candidates/{id}')
    def acra_candidate_detail(id:UUID, request:Request,
            credentials:Annotated[HTTPAuthorizationCredentials|None,Depends(bearer)],principal=read):
        return perform(request,lambda:store_for(principal).detail(str(id),can_review=owner(principal,credentials)))

    @app.post('/v1/acra-candidates/{id}/review')
    def acra_candidate_review(id:UUID, body:CandidateReview, request:Request,
            credentials:Annotated[HTTPAuthorizationCredentials|None,Depends(bearer)],
            operation:Annotated[UUID,Header(alias='Idempotency-Key')],
            revision:Annotated[str,Header(alias='If-Match',pattern=r'^"(?:0|[a-f0-9-]{36})"$')], principal=read):
        return perform(request,lambda:store_for(principal).review(str(id),principal.employee_id,str(operation),
            revision[1:-1],body.decision,body.reason,authorized=owner(principal,credentials,required=True)))

    @app.get('/v1/acra-candidates/{id}/review/{operation}')
    def acra_candidate_review_receipt(id:UUID, operation:UUID, request:Request,
            credentials:Annotated[HTTPAuthorizationCredentials|None,Depends(bearer)],principal=read):
        owner(principal,credentials,required=True)
        return perform(request,lambda:store_for(principal).review_receipt(str(id),principal.employee_id,str(operation)))

    @app.post('/v1/acra-candidates/retention/cleanup')
    def acra_candidate_cleanup(request:Request,
            credentials:Annotated[HTTPAuthorizationCredentials|None,Depends(bearer)],
            operation:Annotated[UUID,Header(alias='Idempotency-Key')],principal=read):
        owner(principal,credentials,required=True)
        return perform(request,lambda:store_for(principal,maintenance=True).cleanup(
            BatchStore(candidate_stores['protocol'] if candidate_stores else
                       app.state.settings.isolated_root.resolve()/'acra-c-pilot-protocol.sqlite3'),
            operation_id=str(operation)))

    return store_for
