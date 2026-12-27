"""Loopback DEV_LOCAL host with explicit diagnostic and operational profiles."""
from datetime import datetime, timezone
import secrets
import re
import socket
import sqlite3
import threading
import time
from pathlib import Path
from uuid import uuid4
from types import SimpleNamespace

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer
from starlette.exceptions import HTTPException as StarletteHTTPException
from verdantrock_leads.api.acra_candidates import install as install_acra_candidates
from verdantrock_leads.api.auth import ApiError, Principal
from verdantrock_leads.api.fusion_routes import install as install_fusion
from verdantrock_leads.api.formal_lead_routes import install as install_formal_leads
from verdantrock_leads.api.preconditions import operation_preconditions
from verdantrock_leads.b2b_sources.acra.isolated_candidates import CandidateError
from verdantrock_leads.b2b_sources.acra.rights_revisions import RightsRegistry
from verdantrock_leads.enrichment.fusion_authority import WebsiteEvidenceAccess, current_formal_website_name
from verdantrock_leads.lead_collection.contracts import stable_id
from verdantrock_leads.lead_collection.bca_history import project_directory_history
from verdantrock_leads.lead_collection.errors import LeadError
from verdantrock_leads.lead_collection.formal_leads import BATCH_ADMISSION_LIMIT, FormalLeadService
from verdantrock_leads.lead_collection.fusion_scoring import load_rules
from verdantrock_leads.lead_collection.scoring_settings import REFRESH_LIMIT, ScoringSettings
from verdantrock_leads.lead_collection.service import LeadCollectionService

import d4_workspaces as workspaces
from dev_local_owner import DevLocalOwner
from dev_formal_lead_rights import destination_catalog
from dev_windows_login_startup import login_startup_status


def install_owner_reads(app, directory, connection, owner, leads, existing_owner, response):
    """Reuse the canonical projections. No generic dispatch, publication or credential endpoints."""
    from verdantrock_leads.api.app import create_app
    from verdantrock_leads.api.contracts import ApiSettings
    paths = {
        '/v1/leads','/v1/leads/{id}','/v1/leads/{id}/evidence','/v1/leads/{id}/places',
        '/v1/leads/{id}/suggestions','/v1/map/places','/v1/reviews','/v1/reviews/registrations/{id}/history',
        '/v1/relationships','/v1/relationships/{id}','/v1/relationships/{id}/history',
        '/v1/worker/history','/v1/worker/runs/{id}','/v1/worker/logs','/v1/worker/budget',
        '/v1/worker/desktop-budget','/v1/worker/runs/{id}/execution-evidence','/v1/worker/process-status',
        '/v1/experience/quality-profiles',
        '/v1/control-schema','/v1/configuration-schema','/v1/configurations','/v1/configurations/{id}',
        '/v1/configurations/{id}/history','/v1/configurations/{id}/activation',
        '/v1/experience/providers','/v1/experience/source-runs','/v1/experience/source-usage',
        '/v1/experience/quality/{id}','/v1/experience/cross-source/{id}',
        '/v1/experience/retained-source','/v1/experience/retained-sources',
        '/v1/notifications','/v1/audit',
    }
    settings = ApiSettings(mode='development',isolated_root=directory,config_dir=app.state.settings.config_dir,
        database=directory/'leads.sqlite3',osm_database=directory/'osm_leads.sqlite3',
        worker_database=directory/'worker.sqlite3',port=connection['port'])
    if not all(path.is_file() for path in (settings.database,settings.osm_database,settings.worker_database)):
        return
    # The ordinary workspace exposes existing R&D projections only when its
    # original material store is present. The owner guard below remains mandatory.
    material = None
    material_db = directory / 'material.sqlite3'
    if connection.get('material_writes') is True and material_db.is_file() and material_db.resolve().parent == directory.resolve():
        from verdantrock_material.repository import MaterialRepository
        from verdantrock_material.service import MaterialService
        material = MaterialService(MaterialRepository(material_db, isolated_root=directory),
                                   employee_directory=lambda _: [owner.require_existing(connection)])
        paths.update({'/v1/material/stats', '/v1/material/employees', '/v1/material/schema'})
        for kind in ('products','projects','trials','templates','formulas','folders','files','plans','results'):
            paths.update({'/v1/material/'+kind+suffix for suffix in ('','/{id}','/{id}/history')})
    reads=create_app(settings,management=owner.service,material=material)
    reads.state.leads=leads
    reads.router.routes[:]=[route for route in reads.router.routes if route.path in paths and route.methods=={'GET'}]

    @reads.middleware('http')
    async def guard(request, call_next):
        if request.method!='GET':
            return response(None,'dev_local_route_write_unavailable',403)
        user=existing_owner(request)
        if not user or user['value']['role']!='admin':
            return response(None,'owner_session_required',401)
        request.state.dev_local_owner_verified=True
        result=await call_next(request)
        result.headers['Cache-Control']='no-store'
        return result

    app.mount('/',reads)


def create_safe_api(directory, connection, *, candidate_stores=None, operational=False):
    if operational and not (candidate_stores and candidate_stores.get('rights_registry')):
        raise workspaces.WorkspaceError('operational_workspace_binding_required')
    owner = DevLocalOwner(directory, read_only=not operational)
    profile_name = 'DEV_LOCAL_NORMAL' if operational else 'SAFE_START'
    config_dir=Path(__file__).resolve().parents[1]/'config'
    expected = workspaces.read_json(directory / 'd14b-employees.json')['admin']
    employee = owner.require_existing(connection)
    if employee['id'] != expected:
        raise workspaces.WorkspaceError('dev_local_owner_workspace_mismatch')
    if operational:
        registry = candidate_stores['rights_registry']
        if registry.management.path != owner.service.path:
            raise workspaces.WorkspaceError('operational_workspace_binding_required')
        # A running host shares Owner transactions. Read through SQLite's normal
        # locking instead of the immutable diagnostic connection.
        candidate_stores = dict(candidate_stores, rights_registry=RightsRegistry(
            owner.service, registry.binding, clock=registry.clock))
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = SimpleNamespace(isolated_root=directory,config_dir=config_dir,database=directory/'leads.sqlite3')
    app.state.owner_runtime = None
    app.state.windows_login_startup=login_startup_status

    def response(data, error=None, status=200):
        payload = {'api_version': 'lead-http.v1', 'request_id': str(uuid4())}
        payload.update({'data': data} if error is None else {'error': {'code': error, 'fields': []}})
        return JSONResponse(payload, status_code=status, headers={'Cache-Control': 'no-store'})

    def existing_owner(request):
        supplied = request.headers.get('authorization', '').encode('utf-8')
        wanted = ('Bearer ' + connection['token']).encode('utf-8')
        if not secrets.compare_digest(supplied, wanted):
            return None
        try:
            employee = owner.require_existing(connection)
        except workspaces.WorkspaceError:
            return None
        return employee if employee['id'] == expected else None

    # Keep the desktop's advertised CRM capabilities tied to the actual host allowlist.
    crm_routes = {
        ('POST','/v1/crm/lead-links/preview'):'lead_preview',
        ('POST','/v1/crm/lead-links'):'link_lead',
        ('POST','/v1/crm/customers'):'create_customer',
        ('POST','/v1/crm/customer-batches'):'customer_batch',
        ('PUT',r'/v1/crm/customers/[a-f0-9-]{36}'):'update_customer',
        ('POST','/v1/crm/followups'):'create_followup',
        ('POST',r'/v1/crm/followups/[a-f0-9-]{36}/change'):'change_followup',
        ('POST',r'/v1/crm/lead-links/[a-f0-9-]{36}/unlink'):'unlink',
    } if operational and connection.get('crm_writes') is True else {}

    @app.middleware('http')
    async def read_only(request, call_next):
        if request.method != 'GET':
            allowed=request.method=='POST' and (re.fullmatch(r'/v1/acra-candidates/[a-f0-9-]{36}/review',request.url.path)
                                               or request.url.path=='/v1/acra-candidates/retention/cleanup')
            if operational and request.method=='POST':
                allowed=allowed or request.url.path in {'/v1/lead-fusion/scoring','/v1/lead-fusion/scoring/recompute',
                    '/v1/formal-leads/batch-admission','/v1/bca-collection','/v1/myhijau',
                    '/v1/collection-control/emergency','/v1/lead-refresh','/v1/cidb','/v1/cream','/v1/vietnam','/v1/china',
                    '/v1/enterprise-map','/v1/enterprise-map/route','/v1/enterprise-map/navigation',
                    '/v1/enterprise-map/navigation/review'} or bool(
                    re.fullmatch(r'/v1/formal-leads/[a-f0-9-]{36}/(?:admit|followups)'
                                 r'|/v1/lead-fusion/relationships/[a-f0-9-]{36}/[a-f0-9-]{36}',
                                 request.url.path))
            crm_allowed=any(method==request.method and re.fullmatch(pattern,request.url.path)
                            for method,pattern in crm_routes)
            allowed=allowed or crm_allowed
            if not allowed:
                return response(None,'dev_local_route_write_unavailable' if operational else 'dev_local_safe_start_read_only',403)
            if existing_owner(request) is None:return response(None, 'owner_session_required',401)
            if request.headers.get('content-type','').split(';')[0]!='application/json':
                return response(None,'json_required',400)
            chunks=[]; size=0
            async for chunk in request.stream():
                size+=len(chunk)
                if size>(65536 if crm_allowed else 8192):return response(None,'request_too_large',413)
                chunks.append(chunk)
            request._body=b''.join(chunks)
        return await call_next(request)

    @app.exception_handler(ApiError)
    async def candidate_error(request, error):
        return response(None,error.code,error.status)

    @app.exception_handler(StarletteHTTPException)
    async def unavailable_route(request, error):
        if error.status_code == 404:
            return response(None,'dev_local_route_unavailable' if operational else 'safe_start_route_unavailable',404)
        return response(None,'dev_local_http_error' if operational else 'safe_start_http_error',error.status_code)

    def require_owner(_permission):
        def require(request:Request):
            employee=existing_owner(request)
            if employee is None:raise ApiError('owner_session_required',401)
            return Principal(employee_id=employee['id'],role='admin',countries=employee['value']['countries'])
        return require

    ok = lambda request,data:response(data)
    candidates = install_acra_candidates(app,require=require_owner,ok=ok,
                            bearer=HTTPBearer(auto_error=False),verified_owner_session=True,
                            candidate_stores=candidate_stores)
    def verify_owner(con):
        current=owner._current(con)
        return current if owner._reusable(con,current,connection,datetime.now(timezone.utc)) else None

    leads = LeadCollectionService(directory/'leads.sqlite3',directory/'osm_leads.sqlite3',
                                  config_dir=config_dir,allow_writes=operational)
    from dev_sg_overture_review import current_permission as overture_permission
    leads.overture.permission_source=lambda:overture_permission(owner,connection)
    scoring = ScoringSettings(owner.service,lambda:load_rules(config_dir),verify_owner)
    def formal_website_subject(identity):
        lead_id = stable_id('formal_sales_lead', identity)
        try:
            row = formal.get(trusted_principal, lead_id)
        except ApiError:
            return None
        return current_formal_website_name(row, identity)

    def website_identity_source(identity):
        return fusion(trusted_principal).identity_source(identity)

    app.state.formal_website_retention = 'disabled'
    app.state.formal_score_refresh = 'starting' if operational else 'disabled'
    website = WebsiteEvidenceAccess(owner.service,leads.database,verify_owner=verify_owner,
                                    formal_subject=formal_website_subject,
                                    candidate_subject=lambda identity:formal.website_candidate_name(
                                        trusted_principal, identity, website_identity_source),
                                    retention_ready=lambda: app.state.formal_website_retention=='ready')
    app.state.website_evidence = website
    fusion = install_fusion(app,require=require_owner,ok=ok,leads=leads,
        candidate_store=lambda principal:candidates(principal,content=False) if candidate_stores and candidate_stores.get('rights_registry') else None,
        scoring=scoring,website_evidence=website.project,admission_website=website.admission_fields,
        allow_scoring_save=operational,allow_relationship_write=operational,
        daily_map=(lambda principal, ids: app.state.formal_leads.current_map_enterprises(principal, ids)) if operational else None,
        bca_history=lambda principal,row,store:project_directory_history(owner.service,verify_owner,principal,row,store))
    trusted_principal = Principal(employee_id=expected,role='admin',countries=employee['value']['countries'])
    def bca_sources(entities, reader=None):
        if not operational:
            return {}
        from dev_sg_bca_leads import read_formal
        from verdantrock_leads.worker.contracts import WorkerError
        try:
            return (reader or read_formal)(owner, entities)
        except (WorkerError, ApiError, OSError, ValueError, sqlite3.Error, workspaces.WorkspaceError):
            return {}

    def formal_sources(entities, reader=None):
        saved = bca_sources(entities,reader)
        remaining = tuple(key for key in entities if key not in saved)
        return {**(fusion(trusted_principal).sources(remaining) if remaining else {}), **saved}

    formal = FormalLeadService(owner.service,
                               lambda entity:bca_sources([entity]).get(entity) or fusion(trusted_principal).source(entity),
                               verify_owner=verify_owner, source_many=formal_sources,
                               admission_cohort=lambda:fusion(trusted_principal).admission_cohort(BATCH_ADMISSION_LIMIT),
                               require_complete_profile=True)
    app.state.formal_leads = formal
    install_formal_leads(app,require=require_owner,ok=ok,service=formal,allow_admission=operational,
        website_identity_source=website_identity_source,
        destinations=lambda:destination_catalog(candidate_stores.get('rights_registry') if candidate_stores else None,formal))
    if operational:
        from dev_sg_bca_oneclick import Task, install as install_bca, install_emergency, run_local
        from verdantrock_leads.worker.autonomy import CollectionControlService

        def authorize_bca(request):
            employee = existing_owner(request)
            if (not employee or employee['value']['role'] != 'admin'
                    or 'SG' not in employee['value']['countries']):
                raise ApiError('owner_session_required',401)

        from dev_lead_operations import LeadOperations, install_plan_reads
        operations=LeadOperations(owner,connection,verify_owner)
        install_plan_reads(app,operations.worker,require_owner,ok)
        task=Task(lambda update: run_local(directory, connection, update,settings=operations.settings()['settings']))
        task.worker=operations.worker
        install_bca(app,task,authorize_bca,response,operations=operations)
        from dev_myhijau import Directory,install as install_my
        my=Directory(owner,connection,verify_owner)
        app.state.myhijau=my
        my_task=Task(my.run)
        my_task.worker=operations.worker
        install_my(app,my,my_task,require_owner('read'),response)
        from dev_cidb import Certification, install as install_cidb, malaysia_directory
        cidb=Certification(owner,connection,verify_owner)
        cidb_task=Task(cidb.run)
        cidb_task.worker=operations.worker
        app.state.cidb=cidb
        from dev_cream import Cream
        cream=Cream(owner,connection,verify_owner)
        cream_task=Task(cream.run)
        cream_task.worker=operations.worker
        app.state.cream=cream
        from dev_vietnam import Vietnam, install as install_vietnam
        app.state.vietnam=Vietnam(owner,connection,verify_owner)
        vn_task=Task(app.state.vietnam.collect)
        vn_task.worker=operations.worker
        install_vietnam(app,app.state.vietnam,vn_task,require_owner('read'),response)
        from dev_china import install as install_china
        from dev_guangdong import Mainland
        app.state.china=Mainland(owner,connection,verify_owner)
        cn_task=Task(app.state.china.run)
        cn_task.worker=operations.worker
        install_china(app,app.state.china,cn_task,require_owner('read'),response)
        install_cidb(app,my,my_task,cidb,cidb_task,require_owner('read'),response,
                     cream=cream,cream_task=cream_task)
        # One set of live task instances for the dashboard and the existing commands.
        vn=app.state.vietnam
        cn=app.state.china
        operations.directories=dict(myhijau=my,cidb=cidb,cream=cream,
            vn_materials=vn,vn_provincial=vn.provincial,vn_yellowpages=vn.yellow,
            cn_gd_six=cn.six,cn_gd_readymix=cn.legacy)
        operations.manual_tasks=dict(myhijau=my_task,cidb=cidb_task,cream=cream_task,
                                     vn=vn_task,cn=cn_task)

        from dev_lead_refresh import install as install_refresh
        install_refresh(app,operations,require_owner,response)
        from dev_collection_records import install as install_collection_records
        install_collection_records(app,operations,require_owner,response,bca_task=task)

        import dev_company_records as company
        records=company.installed(directory,employee)
        app.state.company_records=records
        if records:
            app.state.business_directory=company.make_directory(records,owner,verify_owner,cn,my,cidb,cream,vn)
            formal.company_view=lambda db,who,row,evidence,view:company.sg_business(
                records,formal,db,who,row,evidence,view)

        def regional_listings(only=None,*,map_context=False,only_ids=None):
            if records:
                return {cc:app.state.business_directory.rows(cc,map_context=map_context,only_ids=only_ids)
                        for cc in ('my','vn','cn') if only in (None,cc)}
            # Read exactly the same currently authorized rows as the lead database.
            result={}
            if only in (None,'my'):
                malaysia=malaysia_directory(my,cidb,cream,map_context=True,only_ids=only_ids) if map_context else malaysia_directory(my,cidb,cream)
                if malaysia['authorized']:
                    result['my']=malaysia['items']
            if only in (None,'vn'):
                vn=app.state.vietnam
                enabled=(vn.active(),vn.yellow.active(),vn.provincial.active())
                if any(enabled):
                    result['vn']=vn.combined(*enabled) if only_ids is None else vn.combined(*enabled,only_ids=only_ids)
            if only in (None,'cn') and app.state.china.active():
                result['cn']=app.state.china.read() if only_ids is None else app.state.china.read(only_ids=only_ids)
            return result

        from verdantrock_leads.worker.contracts import WorkerError

        def browse(cc):
            # Only the read-only display surfaces share these projections. CRM
            # eligibility, mutations and navigation recheck their own sources.
            def build():
                if cc=='my':
                    data=malaysia_directory(my,cidb,cream,map_context=True)
                    data['items']=app.state.business_directory.rows(cc,live=data['items'])
                    data['authorized']=bool(data['items']) or data['authorized']
                    return data
                return dict(items=app.state.business_directory.rows(cc,map_context=True))
            try:
                return app.state.display.read(cc,build)
            except (OSError,sqlite3.Error,WorkerError):
                # Keep independently readable facts available, never cache a degraded view.
                return dict(items=app.state.business_directory.rows(cc,live=[]),authorized=False,
                            myhijau_authorized=False,cidb_authorized=False,cream_authorized=False)

        def display_rows(only=None):
            if not records:return regional_listings(only,map_context=True)
            return {cc:browse(cc)['items'] for cc in ('my','vn','cn') if only in (None,cc)}

        def lead_metrics(request,*,trend):
            from dev_lead_overview import visible_counts
            from verdantrock_leads.worker.contracts import WorkerError
            principal=require_owner('read')(request)
            try:
                return response(visible_counts(formal,principal,display_rows,trend=trend))
            except (WorkerError,LeadError,workspaces.WorkspaceError,sqlite3.Error,OSError,ValueError):
                raise ApiError('directory_unavailable',503) from None

        @app.get('/v1/experience/lead-total')
        def visible_lead_total(request: Request):
            return lead_metrics(request,trend=False)

        @app.get('/v1/experience/lead-overview')
        def visible_lead_overview(request: Request):
            return lead_metrics(request,trend=True)

        from dev_enterprise_map import EnterpriseMap,install as install_map
        app.state.enterprise_map=EnterpriseMap(owner,connection,verify_owner,formal,
            display_rows,
            selected=lambda cc,keys:regional_listings(cc,map_context=True,only_ids=keys))
        if records:
            from dev_map_review import local_read
            app.state.enterprise_map.policy_reader=local_read
            app.state.enterprise_map.local_layers=True
        install_map(app,app.state.enterprise_map,require_owner,response)

        try:
            control=CollectionControlService(operations.worker, owner.service, bind=False)
        except ApiError as exc:
            if exc.code!='collection_control_unconfigured':
                raise
        else:
            install_emergency(app,task,control,require_owner,response,verify_owner=verify_owner)
        from verdantrock_crm.repository import CrmRepository
        from verdantrock_crm.service import CrmService
        from verdantrock_leads.api.crm_routes import install as install_crm
        import dev_crm_access as crm_access
        import dev_crm_transfer as transfer

        def crm_employee():
            employee=owner.require_existing(connection)
            return dict(employee,value=dict(employee['value'],countries=crm_access.countries(owner,employee)))

        def require_crm(permission):
            shared=require_owner(permission)
            def current(request:Request):
                principal=shared(request)
                if request.scope['route'].name not in crm_access.DAILY_ROUTES:
                    return principal
                employee=crm_employee()
                if employee['id']!=principal.employee_id:
                    raise ApiError('owner_session_required',401)
                return crm_access.DailyPrincipal(employee_id=principal.employee_id,role=principal.role,
                    countries=employee['value']['countries'],shared_countries=principal.countries)
            return current

        def lead_projection(lead_id,actor,**options):
            if records and records.has(lead_id):
                cc=lead_id[:2].upper() if ':' in lead_id else 'SG'
                if actor.role!='admin' or actor.employee_id!=expected or cc not in actor.countries:
                    raise ValueError('scope_forbidden')
                if cc!='SG':
                    proof=app.state.business_directory.proofs(cc.lower()).get(lead_id[3:])
                    if not proof or proof['held']:
                        return dict(eligible=False,country_code=cc,blocked_reason='source_not_available',prefills={})
                return records.projection(lead_id,options.get('purpose','crm'))
            if ':' in lead_id:
                return transfer.project(lead_id,actor,regional_listings,
                    lambda key,row:transfer.permitted(owner,owner.require_existing(connection),key,row),**options)
            if isinstance(actor,crm_access.DailyPrincipal):
                actor=Principal(employee_id=actor.employee_id,role=actor.role,countries=actor.shared_countries)
            return formal.projection(lead_id,actor,**options)

        def visible_links(actor,items):
            # Intersect system-owned pointers with the same live, complete directory as the list.
            visible=set()
            sg=[key for key in items if ':' not in key]
            for start in range(0,len(sg),100):
                page=formal.business_page(trusted_principal,ids=sg[start:start+100],limit=100)
                if page['partial'] or page['next_offset'] is not None:
                    raise ValueError('directory_unavailable')
                visible.update(row['id'] for row in page['items'])
            from verdantrock_leads.worker.contracts import WorkerError
            for code in ('cn','my','vn'):
                ids={key[3:] for key in items if key.startswith(code+':')}
                if ids and code.upper() in actor.countries:
                    try:rows=regional_listings(code,only_ids=ids).get(code,[])
                    except (WorkerError,OSError,sqlite3.Error,workspaces.WorkspaceError):
                        raise ValueError('directory_unavailable') from None
                    visible.update(code+':'+r['enterprise_id'] for r in rows if r.get('country_code')==code.upper())
            return visible

        from dev_crm_assignees import directory as crm_assignees
        app.state.crm=CrmService(CrmRepository(directory/'crm.sqlite3',isolated_root=directory),
            employee_directory=lambda _:crm_assignees(directory,crm_employee()),lead_projection=lead_projection,
            visible_links=visible_links,check_independent=lambda key,data:transfer.check_independent(key,regional_listings,data),
            require_basis=True)
        warm_lock = threading.Lock()

        def warm_counts():
            # The normal workspace already has a verified session. Prepare only
            # the permitted read projection, in parallel with WebView creation.
            if not warm_lock.acquire(blocking=False):
                return
            def read_counts():
                try:
                    if session_current():
                        formal.workbench_counts(trusted_principal,complete_only=True)
                except (ApiError,LeadError,sqlite3.Error,OSError,ValueError):
                    pass  # The regular workbench request remains authoritative.
                finally:
                    warm_lock.release()
            threading.Thread(target=read_counts,name='desktop-summary-read',daemon=True).start()
        app.state.warm_counts = warm_counts

        # Newly admitted records are snapshotted before ordinary cache maintenance,
        # even if no one has opened the directory. Reading a record never refreshes its date.
        company_epoch=None
        def refresh_companies():
            nonlocal company_epoch
            if not records:return
            with owner.service.connect() as db:
                if not verify_owner(db):return
                stamp=tuple(tuple(r) for r in db.execute("""SELECT kind,count(*),max(updated_at),sum(revision)
                    FROM objects WHERE kind IN ('formal_lead_admission','formal_lead_admission_cn',
                    'formal_lead_admission_vn','formal_lead_admission_my') GROUP BY kind ORDER BY kind"""))
            if stamp==company_epoch:return
            for cc in ('cn','my','vn'):
                browse(cc)
            if 'SG' in trusted_principal.countries:
                with owner.service.connect() as db:
                    current=db.execute("""SELECT * FROM objects WHERE kind='formal_lead_admission'
                        AND json_extract(value,'$.complete_profile_admission')=1
                        AND json_extract(value,'$.synthetic')=?""",(int(formal.synthetic),)).fetchall()
                    for offset in range(0,len(current),100):
                        formal._profiles(db,trusted_principal,current[offset:offset+100])
            company_epoch=stamp
            app.state.company_sync='ready'
        app.state.refresh_companies=refresh_companies
        if records:
            def publish_region(cc):
                from verdantrock_leads.worker.contracts import WorkerError
                try:
                    app.state.business_directory.rows(cc)
                except (WorkerError,ApiError,LeadError,workspaces.WorkspaceError,sqlite3.Error,OSError,ValueError):
                    app.state.company_sync='needs_review'
            for market,services in [('cn',(cn.six,cn.legacy)),('my',(my,cream, cidb)),
                                    ('vn',(vn,vn.yellow,vn.provincial))]:
                for service in services:
                    service.publish_companies=lambda cc=market:publish_region(cc)

        @app.get('/v1/dev-local/reopen-status')
        def reopen_status(request: Request):
            from dev_acra_automation import background_enabled, wide_background_enabled
            if existing_owner(request) is None:
                return response(None,'owner_session_required',401)
            scheduler = getattr(app.state,'acra_scheduler_ready',None)
            from dev_lead_refresh import background
            eligible = bool(scheduler and scheduler.is_set() and
                            (background(directory) or wide_background_enabled(directory,connection)
                             or background_enabled(directory,connection)))
            if eligible:
                warm_counts()
            return response(dict(eligible=eligible,desktop_sha256=getattr(app.state,'desktop_sha256',None)))

        formal.crm_status=app.state.crm.active_lead_customer
        # Bind the transient index to this Owner session and its existing source stores.
        resources = [directory / (stem+'.sqlite3'+suffix)
                     for stem in ('management','crm','worker','leads','osm_leads',
                                  'acra-c-pilot-candidates','acra-c-pilot-protocol')
                     for suffix in ('','-wal')]
        resources.append(directory / 'source-cache')
        if records:resources.append(records.path)

        from dev_display_cache import worker_revision
        from functools import lru_cache
        @lru_cache(maxsize=2)
        def authority_version(stamp):
            return worker_revision(directory/'worker.sqlite3')

        def directory_version():
            versions = []
            worker_files=[]
            for path in resources:
                try:
                    stat = path.stat()
                except FileNotFoundError:
                    versions.append(None)
                else:
                    value=(stat.st_ino,stat.st_size,stat.st_mtime_ns)
                    if records and path.name in ('worker.sqlite3','worker.sqlite3-wal'):
                        worker_files.append(value)
                    else:versions.append(value)
            if worker_files:
                versions.append((worker_files[0][0],authority_version(tuple(worker_files))))
            return tuple(versions)

        from dev_sg_bca_leads import DailyBcaProfiles
        def session_current():
            return owner.reusable(connection)
        if records:
            from dev_display_cache import DisplayWindow,contents,next_boundary
            folders=[obj.cache for obj in (my,cidb,cream,vn,vn.yellow,vn.provincial,cn.six,cn.legacy,app.state.enterprise_map)]
            def display_version():
                geo=directory/'geography'
                layers=[p for p in geo.iterdir() if p.is_dir()] if geo.is_dir() else []
                return directory_version(),contents([*folders,*layers])
            app.state.display=DisplayWindow(display_version,session_current,
                    lambda at:next_boundary(owner,records,at),clock=lambda:records.clock())
            app.state.browse=browse
            app.state.enterprise_map.display=app.state.display
        app.state.bca_view = DailyBcaProfiles(owner,directory_version,session_current)
        formal.enable_directory(directory_version, session_current,
            source_many=lambda ids:formal_sources(ids,app.state.bca_view.read))
        install_crm(app,require=require_crm,ok=ok,key_revision=operation_preconditions,
                    write_actions=crm_routes.values())
        from verdantrock_leads.api.owner_workbench import install as install_owner_workbench

        install_owner_workbench(app,require=require_owner,ok=ok,candidates=candidates,formal=formal,
            registry=candidate_stores['rights_registry'])

        def refresh_formal_scores(offset):
            page = formal.list(trusted_principal,offset=offset,limit=REFRESH_LIMIT)
            identities = [row['enterprise_id'] for row in page['items'] if row['state'] in {'prospect','converted'}]
            scoring.refresh_current(trusted_principal,identities,lambda rules:fusion(trusted_principal,rules))
            return page['next_offset'] or 0

        app.state.refresh_formal_scores = refresh_formal_scores

    @app.get('/v1/health')
    def health():
        scheduler=getattr(app.state,'acra_scheduler_ready',None)
        return response(dict(status='ok', api_version='lead-http.v1', lead_contract='lead-collection.v1',
                             worker_contract='lead-worker.v1', mode='development',
                             production_auth_configured=False, real_network_enabled=False,
                             startup_profile=profile_name, worker_state='WORKER_DISABLED', scheduler_enabled=False,
                             desktop_sha256=getattr(app.state,'desktop_sha256',None),
                             acra_scheduler_host=scheduler is not None and scheduler.is_set(),
                             acra_worker_mode='scoped_on_demand',
                             formal_website_retention=app.state.formal_website_retention,
                             formal_score_refresh=app.state.formal_score_refresh,
                             desktop_reopen_check=operational, local_business_writes=operational))

    @app.get('/v1/session')
    def session(request: Request):
        employee = existing_owner(request)
        if employee is None:
            return response(None, 'owner_session_required', 401)
        identity = dict(employee_id=employee['id'], role='admin', countries=employee['value']['countries'])
        if operational:
            identity['crm_countries'] = crm_access.countries(owner,employee)
            identity['company_records'] = app.state.company_records is not None
            if hasattr(app.state,'display'):
                token,deadline=app.state.display.state()
                identity.update(display_revision=token,display_until=deadline.isoformat())
            identity['desktop_profile'] = public_profile(employee)
            identity['startup_counts'] = formal.directory.ready_counts(trusted_principal)
        return response(identity)

    @app.get('/v1/me')
    def profile(request: Request):
        employee = existing_owner(request)
        if employee is None:
            return response(None, 'owner_session_required', 401)
        return response(public_profile(employee))

    def public_profile(employee):
        value = {key: employee['value'][key] for key in ('display_name', 'role', 'countries', 'enabled', 'issuer')}
        preferences = employee['value'].get('preferences', {})
        value['preferences'] = {key: preferences[key] for key in ('locale', 'theme', 'timezone') if key in preferences}
        public = {key: employee[key] for key in ('id', 'kind', 'owner', 'revision')}
        return public | {'value': value}

    @app.get('/v1/owner/desktop-status')
    def owner_status(request: Request):
        if existing_owner(request) is None:
            return response(None, 'owner_session_required', 401)
        return response(dict(schema='owner-desktop-status.v1', enrolled=True, native_host_configured=False,
                             startup_profile=profile_name, worker_state='WORKER_DISABLED'))

    if operational:
        install_owner_reads(app,directory,connection,owner,leads,existing_owner,response)
    return app


def serve_safe_start(directory, connection, launch_window=None, *, candidate_stores=None, acra_scheduler_ready=None,
                     operational=False, desktop_sha256=None):
    """Keep the local API alive for the GUI, or until interrupted in API-only mode."""
    import uvicorn

    with (workspaces.file_lock(directory / 'd4-start.lock'),
          workspaces.file_lock(directory / 'd4-run.lock')):
        run = workspaces.read_run(directory)
        if (run and workspaces.process_owned(run, directory)) or workspaces.foreign_running(directory):
            raise workspaces.WorkspaceError('safe_start_backend_already_running')
        app = create_safe_api(directory, connection, candidate_stores=candidate_stores,operational=operational)
        app.state.acra_scheduler_ready=acra_scheduler_ready
        app.state.desktop_sha256=desktop_sha256
        cleanup_stop = threading.Event()

        def maintain_evidence():
            from verdantrock_leads.worker.contracts import WorkerError
            score_offset = 0
            first = True
            while not cleanup_stop.is_set():
                directory_index = app.state.formal_leads.directory
                if directory_index is not None:
                    directory_index.expire()
                    app.state.bca_view.expire()
                if app.state.company_records:
                    try:
                        app.state.display.expire()
                        app.state.company_records.enforce()
                        app.state.refresh_companies()
                    except (WorkerError,ApiError,LeadError,workspaces.WorkspaceError,sqlite3.Error,OSError,ValueError):
                        app.state.company_sync='needs_review'
                from dev_sg_bca_leads import maintain as maintain_bca
                try:
                    if hasattr(app.state,'myhijau'):
                        app.state.myhijau.cleanup()
                        app.state.cidb.cleanup()
                        app.state.cream.cleanup()
                        app.state.vietnam.cleanup()
                        app.state.china.cleanup()
                    maintain_bca(directory)
                    app.state.bca_retention = 'ready'
                except (WorkerError, ApiError, workspaces.WorkspaceError, sqlite3.Error, OSError, ValueError):
                    app.state.bca_retention = 'blocked'
                result = app.state.website_evidence.sweep_formal_retention()
                if result['state'] != 'busy':
                    app.state.formal_website_retention = result['state']
                if result['state']=='ready':
                    if first and launch_window is not None:
                        # Retention is checked first. Avoid competing with initial
                        # reads for the same files during a cold window launch.
                        first = False
                        app.state.warm_counts()
                        if cleanup_stop.wait(6):
                            return
                        # Use the existing one-off maintenance pass to prewarm the
                        # authorized directory and boundaries before the first pan.
                        if hasattr(app.state,'display'):
                            try:app.state.enterprise_map.sync_if_changed()
                            except (WorkerError,ApiError,LeadError,workspaces.WorkspaceError,
                                    sqlite3.Error,OSError,ValueError,KeyError):
                                app.state.map_sync='unavailable'
                    try:
                        score_offset = app.state.refresh_formal_scores(score_offset)
                    except (ApiError,CandidateError,LeadError,workspaces.WorkspaceError,sqlite3.Error,OSError):
                        app.state.formal_score_refresh = 'blocked'
                    else:
                        app.state.formal_score_refresh = 'ready'
                else:
                    app.state.formal_score_refresh = 'waiting_for_retention'
                if cleanup_stop.wait(30 if result['state']=='ready' else 5):
                    return
                if hasattr(app.state,'enterprise_map'):
                    try:
                        app.state.enterprise_map.sync_if_changed()
                    except (WorkerError,ApiError,LeadError,workspaces.WorkspaceError,sqlite3.Error,OSError,ValueError,KeyError):
                        # The next local pass rechecks the original scope. Map availability
                        # never determines admission or the formal directory.
                        app.state.map_sync='unavailable'

        cleanup = threading.Thread(target=maintain_evidence, name='local-evidence-maintenance', daemon=True)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            listener.bind(('127.0.0.1', connection['port']))
            listener.listen()
            server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level='error',
                                                  proxy_headers=False, server_header=False,
                                                  timeout_graceful_shutdown=5))
            thread = threading.Thread(target=server.run, kwargs={'sockets': [listener]}, daemon=True)
            thread.start()
            refresh=getattr(app.state,'lead_refresh',None) if operational and acra_scheduler_ready is not None else None
            if operational:
                cleanup.start()
            if refresh:refresh.start()
            try:
                deadline = time.monotonic() + 15
                while not server.started and thread.is_alive() and time.monotonic() < deadline:
                    time.sleep(.05)
                if not server.started:
                    raise workspaces.WorkspaceError('safe_start_api_not_ready')
                mode = 'DEV_LOCAL_NORMAL' if operational else 'SAFE_START'
                print(f'{mode} | Loopback API ready. Global Worker disabled; scoped ACRA Worker is on demand.', flush=True)
                if launch_window is not None:
                    launch_window()
                else:
                    while thread.is_alive():
                        thread.join(timeout=.2)
            finally:
                cleanup_stop.set()
                if refresh:refresh.close()
                if operational:
                    cleanup.join(timeout=5)
                    if app.state.formal_leads.directory is not None:
                        app.state.formal_leads.directory.close()
                server.should_exit = True
                thread.join(timeout=10)
                if thread.is_alive():
                    raise workspaces.WorkspaceError('safe_start_api_shutdown_incomplete')
