"""FastAPI transport, identity and projection only. All business writes use M1/M2."""
from __future__ import annotations

from pathlib import Path
import re
import math
from typing import Annotated, Literal
from uuid import UUID, uuid4
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Query, Request, Response, Path as ApiPath
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import ValidationError
from starlette.exceptions import HTTPException

from ..lead_collection.contracts import LeadQuery, RegistrationReviewCommand, RelationshipCommand
from ..lead_collection.errors import LeadError
from ..lead_collection.service import LeadCollectionService
from ..multi_source.types import ProviderError
from ..worker.contracts import TaskSpec, WorkerError
from ..worker.management import management_revision
from ..worker.service import WorkerService
from ..worker.store import protect
from .auth import ApiError, DevelopmentIdentity, PERMISSIONS, Principal, authenticate
from .contracts import (API_VERSION, ApiSettings, EmptyBody, Envelope, ErrorEnvelope, LeadResource,
    MapPlace, Page, LogPage, PlanBody, PlanResource, RegistrationReviewBody, RelationshipReviewBody, RunResource)

BEARER = HTTPBearer(auto_error=False, scheme_name='BearerAuth')
LIMIT = Annotated[int, Query(ge=1,le=100)]
OFFSET = Annotated[int, Query(ge=0,le=10000)]
ROOT = Path(__file__).resolve().parents[3]


def _strict_query(request: Request):
    route=request.scope.get('route')
    dependant=getattr(route,'dependant',None)
    known={p.alias for p in dependant.query_params} if dependant else set()
    for key in request.query_params:
        if key not in known or len(request.query_params.getlist(key))!=1:
            raise ApiError('invalid_input',422)


def _check_settings(settings: ApiSettings):
    if settings.mode != 'development':
        return
    if not settings.isolated_root:
        raise ValueError('isolated_root_required')
    root = settings.isolated_root.resolve()
    # Explicit test root must not encompass the production data directory.
    if (ROOT/'data').is_relative_to(root):
        raise ValueError('protected_database')
    for path in (settings.database,settings.osm_database,settings.worker_database):
        if path is None or not path.resolve().is_relative_to(root) or not path.is_file():
            raise ValueError('isolated_database_required')
        protect(path)


def _lead(row) -> LeadResource:
    """M1 internal review projection is NOT blanket HTTP/map authorization.

    Current ACRA grant covers company_name, not raw registration columns. OSM's
    hard ceiling is odbl only: disclose system references and fixed licence notice,
    never map tags/coordinates/derived classifications through this API.
    """
    if row.storage_scope=='synthetic_test':
        readable='synthetic_test_review' in row.permitted_destinations and row.provider!='osm'
        fields=row.fields if readable else {}
        allowed=set(fields)|({'industry'} if readable and row.industries else set())
        return LeadResource(id=row.id,revision=row.revision,entity_id=row.entity_id,kind='map_place',provider=row.provider,
            source_record_id=row.source_record_id if readable else None,source_version=row.source_version if readable else None,
            country_code=row.country_code,region=row.region if readable else None,fields=fields,
            geometry=None,industries=row.industries if readable else [],review_status=row.review_status,
            confirmations=row.confirmations,source_url=row.source_url if readable else None,source_license=row.source_license,
            attribution=row.attribution,allowed_fields=sorted(allowed),
            blocked_fields=sorted({'company_name','address','geometry','industry','phone','email','website','registration'}-allowed),
            synthetic=True,storage_scope='synthetic_test',persistence=row.persistence)
    if row.provider == 'overture' or row.provider=='osm' and 'map_api:provenance' in row.permitted_destinations:
        permitted=set(row.permitted_destinations)
        fields={k:v for k,v in row.fields.items() if 'map_api:'+k in permitted}
        allowed_fields=list(fields)
        geometry=row.geometry if 'map_api:geometry' in permitted else None
        if geometry is not None:
            allowed_fields.append('geometry')
        provenance='map_api:provenance' in permitted
        if provenance:
            allowed_fields.extend(['source_record_id','source_version','source_url','source_license','attribution','country_code','region'])
        industries=row.industries if 'map_api:industry' in permitted else []
        if industries:
            allowed_fields.append('industry')
        return LeadResource(id=row.id,revision=row.revision,kind='map_place',provider=row.provider,fields=fields,
            geometry=geometry,industries=industries,source_record_id=row.source_record_id if provenance else None,
            source_version=row.source_version if provenance else None,country_code=row.country_code if provenance else None,
            region=row.region if provenance else None,review_status=row.review_status,confirmations=row.confirmations,
            source_url=row.source_url if provenance else None,source_license=row.source_license if provenance else None,
            attribution=row.attribution if provenance else '',allowed_fields=sorted(allowed_fields),
            blocked_fields=sorted({'company_name','address','geometry','industry','website','phone','email','registration',
                'source_record_id','source_version','source_url','source_license','attribution','country_code','region'}-set(allowed_fields)),
            map_display='permitted' if 'map_display' in permitted else 'blocked',synthetic=row.synthetic,
            storage_scope=row.storage_scope,persistence=row.persistence)
    if row.provider != 'sg_acra':
        return LeadResource(id=row.id,revision=row.revision,kind='map_place',provider=row.provider,
            fields={},review_status='pending',confirmations={'production':'unknown','sales':'pending'},
            source_license='ODbL-1.0' if row.provider=='osm' else None,
            attribution='© OpenStreetMap contributors; ODbL 1.0' if row.provider=='osm' else '',
            blocked_fields=['source_record_id','company_name','geometry','address','industry','source_version'],
            synthetic=row.synthetic)
    readable = 'source_review' in row.permitted_destinations
    return LeadResource(id=row.id,revision=row.revision,entity_id=row.entity_id,candidate_id=row.candidate_id,
        company_id=row.company_id,kind=row.kind,provider=row.provider,
        # Stable source identifiers are retained independently of a display field grant.
        source_record_id=row.source_record_id,source_version=row.source_version,country_code=row.country_code,
        fields={'company_name':row.fields['company_name']} if readable and 'company_name' in row.fields else {},
        industries=row.industries if readable else [],review_status=row.review_status,
        confirmations=row.confirmations,source_url=row.source_url,source_license=row.source_license,
        attribution=row.attribution,allowed_fields=['company_name'] if readable and row.fields else [],
        blocked_fields=['registration','address','geometry','website','phone','email'],synthetic=row.synthetic,
        storage_scope=row.storage_scope,persistence=row.persistence)


def _plan(row) -> PlanResource:
    spec = dict(row['spec'])
    for k in ('source_database','osm_database'):
        spec.pop(k,None)
    return PlanResource(plan_id=row['plan_id'],revision=management_revision(row),definition_revision=row['revision'],
        spec=PlanBody.model_validate(spec),scope_hash=row['scope_hash'],enabled=bool(row['enabled']),
        next_run_at=row['next_run_at'],authorization_id=row['authorization_id'],
        last_attempt_at=row['last_attempt_at'],last_success_at=row['last_success_at'])


def _run(row) -> RunResource:
    fields = RunResource.model_fields.keys()-{'revision'}
    return RunResource(**{k:row[k] for k in fields if k in row}, revision=management_revision(row))


def create_app(settings: ApiSettings | None = None, *, identities: list[DevelopmentIdentity] | None = None,
        management=None, identity_adapter=None, publication=None, identity_flow=None, wecom_flow=None, crm=None, material=None,
        owner_runtime=None, formal_leads=None) -> FastAPI:
    """Default production mode starts locked. Dev identities require isolated stores."""
    settings = settings or ApiSettings()
    _check_settings(settings)
    app = FastAPI(title='VerdantRock Lead Collection API',version='1.0.0',docs_url=None,redoc_url=None,
        dependencies=[Depends(_strict_query)],
        responses={n:{'model':ErrorEnvelope} for n in (400,401,403,404,409,413,422,428,500,503)})
    app.state.settings = settings
    if management is not None and settings.mode=='development':
        if not management.path.is_relative_to(settings.isolated_root.resolve()):
            raise ValueError('isolated_management_required')
        from ..management.identity import FixtureIdentityAdapter
        if identity_adapter is not None and type(identity_adapter) is not FixtureIdentityAdapter:
            raise ValueError('production_identity_unconfigured')
    app.state.crm = None
    if crm is not None and settings.mode=='development':
        from verdantrock_crm.service import CrmService
        if type(crm) is not CrmService or not crm.repository.path.is_relative_to(settings.isolated_root.resolve()):
            raise ValueError('isolated_crm_required')
        if management is None:
            raise ValueError('crm_employee_authority_required')
        app.state.crm=crm
    app.state.material = None
    if material is not None and settings.mode=='development':
        from verdantrock_material.service import MaterialService
        if type(material) is not MaterialService or not material.repository.path.is_relative_to(settings.isolated_root.resolve()):
            raise ValueError('isolated_material_required')
        if management is None:
            raise ValueError('material_employee_authority_required')
        app.state.material=material
    app.state.management = management if settings.mode=='development' else None
    app.state.owner_runtime = None
    if owner_runtime is not None and settings.mode=='development':
        from ..management.owner_runtime import OwnerRuntime
        if type(owner_runtime) is not OwnerRuntime or owner_runtime.service is not management:
            raise ValueError('owner_management_authority_required')
        app.state.owner_runtime = owner_runtime
    app.state.identity_adapter = identity_adapter if settings.mode=='development' else None
    app.state.publication = None
    app.state.identity_flow = identity_flow if settings.mode=='development' else None
    app.state.wecom_flow = wecom_flow if settings.mode=='development' else None
    if wecom_flow is not None and settings.mode=='development':
        from ..management.wecom import WecomFlow,OfflineWecomGateway
        from ..management.wecom_gateway import isolated_gateway
        if (type(wecom_flow) is not WecomFlow or wecom_flow.management is not management or
            type(wecom_flow.gateway) is not OfflineWecomGateway and not isolated_gateway(wecom_flow.gateway)):
            raise ValueError('production_identity_unconfigured')
        if identity_adapter is not None or identity_flow is not None:
            raise ValueError('single_identity_flow_required')
    if identity_flow is not None and settings.mode=='development':
        from ..management.oidc import OidcFlow,OfflineOidcGateway
        if type(identity_flow) is not OidcFlow or identity_flow.management is not management or type(identity_flow.gateway) is not OfflineOidcGateway:
            raise ValueError('production_identity_unconfigured')
    app.state.identities = list(identities or [])
    app.state.leads = (LeadCollectionService(settings.database,settings.osm_database,
        config_dir=settings.config_dir,allow_writes=True,test_ingress=settings.test_ingress) if settings.mode=='development' else None)
    if app.state.leads is not None:
        app.state.leads.overture.permission=settings.overture_map_permission
    app.state.worker = WorkerService(settings.worker_database) if settings.mode=='development' else None
    if publication is not None and settings.mode=='development':
        from ..management.publication import PublicationService
        from ..worker.osm_package_provider import OsmPackageProvider,OsmPackageRegistry
        target=(settings.osm_database.resolve() if type(publication.adapter) is OsmPackageProvider and type(publication.worker.provider_registry) is OsmPackageRegistry else settings.database.resolve())
        if (type(publication) is not PublicationService or publication.management is not management or
            publication.worker.path!=settings.worker_database.resolve() or publication.adapter.database!=target):
            raise ValueError('isolated_publication_required')
        app.state.publication=publication;app.state.worker=publication.worker
        from ..lead_collection.simulation_export import SimulationReviewPermit
        from ..worker.acra_provider import ProviderRegistry
        if type(publication.worker.provider_registry) is ProviderRegistry:
            app.state.leads.simulation_review_permit=SimulationReviewPermit(publication.worker,isolated_root=settings.isolated_root)

    def error(request,code,status,fields=None):
        response = JSONResponse(dict(api_version=API_VERSION,error=dict(code=code,fields=fields or []),
            request_id=getattr(request.state,'request_id',str(uuid4()))),status_code=status)
        if status==401:
            response.headers['WWW-Authenticate']='Bearer'
        return response

    @app.middleware('http')
    async def boundary(request: Request,call_next):
        request.state.request_id = str(uuid4())  # Never trust a client log correlation header.
        try:
            host=urlsplit('//'+request.headers.get('host','')).hostname
            if host not in {'127.0.0.1','localhost','::1','testserver'}:
                raise ApiError('host_denied',403)
            csv_receive=request.method=='POST' and request.url.path=='/v1/experience/acra-csv/receive'
            if csv_receive:
                if request.headers.get('content-type','').split(';')[0]!='text/csv':raise ApiError('csv_required',400)
                # The fixed authenticated receiver streams/counts this body;
                # do not cache the entire official CSV in the JSON middleware.
                declared=request.headers.get('content-length')
                if declared is not None and (not declared.isdigit() or int(declared)>128*1024*1024):raise ApiError('request_too_large',413)
            elif request.method in {'POST','PUT','PATCH'}:
                if request.headers.get('content-type','').split(';')[0] != 'application/json':
                    raise ApiError('json_required',400)
                # Only the two closed material file operations accept bounded native-generated
                # base64. Other business commands keep the original 64 KiB request budget.
                import re
                file_upload=request.method=='POST' and (request.url.path=='/v1/material/files' or
                    re.fullmatch(r'/v1/material/files/[0-9a-f-]{36}/versions',request.url.path))
                maximum=7*1024*1024+65536 if file_upload and app.state.material is not None else 65536
                parts=[];size=0
                async for chunk in request.stream():
                    size+=len(chunk)
                    if size>maximum:
                        raise ApiError('request_too_large',413)
                    parts.append(chunk)
                request._body=b''.join(parts)
            response=await call_next(request)
        except ApiError as exc:
            response=error(request,exc.code,exc.status)
        except Exception:
            response=error(request,'internal_error',500)
        response.headers['Cache-Control']='no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Referrer-Policy']='no-referrer'
        response.headers['Content-Security-Policy']="default-src 'none'; frame-ancestors 'none'"
        response.headers['X-Request-ID']=request.state.request_id
        return response

    @app.exception_handler(ApiError)
    async def api_error(request,exc):
        return error(request,exc.code,exc.status)

    @app.exception_handler(LeadError)
    @app.exception_handler(WorkerError)
    async def business_error(request,exc):
        code=exc.code
        status=(404 if code=='not_found' else 409 if code in {'revision_conflict','operation_conflict',
            'source_version_changed','scope_changed','unsafe_resume','no_reversible_action'} else
            503 if code in {'database_unavailable','schema_version'} else 403 if code in {
            'rights_denied','export_denied','read_only','protected_database','real_network_disabled',
            'authorization_missing','authorization_expired','authorization_scope','authorization_revoked',
            'source_rights','plan_paused','request_budget','cost_budget','run_budget','frequency_limit'} else 422)
        return error(request,code,status)

    @app.exception_handler(RequestValidationError)
    @app.exception_handler(ValidationError)
    async def validation_error(request,exc):
        # No input/msg/context or arbitrary client key is echoed back.
        allowed={'country_code','industry','provider','limit','offset','sort_by','sort_order','action','dimension',
            'reason','scope','handler','schedule','timezone','local_time','anchor_date','fixture_steps','id'}
        fields=sorted({'.'.join(str(p) for p in e['loc'] if p in allowed) for e in exc.errors()}
            - {''})[:10]
        return error(request,'invalid_input',422,fields)

    @app.exception_handler(HTTPException)
    async def http_error(request,exc):
        return error(request,'not_found' if exc.status_code==404 else 'method_not_allowed',exc.status_code)

    def require(permission):
        def dependency(request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None,Depends(BEARER)]):
            if settings.mode!='development':
                raise ApiError('production_identity_unconfigured',503)
            if not request.client or request.client.host not in {'127.0.0.1','::1','testclient'}:
                raise ApiError('development_loopback_only',403)
            principal=(app.state.management.authenticate(credentials.credentials) if app.state.management is not None
                else authenticate(credentials.credentials,app.state.identities)) if credentials else None
            if not principal:
                raise ApiError('unauthenticated',401)
            if app.state.wecom_flow is not None:
                app.state.wecom_flow.validate_session(principal)
            if permission not in PERMISSIONS[principal.role]:
                raise ApiError('forbidden',403)
            request.state.principal=principal
            return principal
        return dependency

    read=Depends(require('read'));review=Depends(require('review'))
    task_read=Depends(require('tasks_read'));task_write=Depends(require('tasks_write'))
    budget_read=Depends(require('budget'))

    def ok(request,data):
        return dict(api_version=API_VERSION,data=data,request_id=request.state.request_id)

    def country(principal,value):
        if value and value not in principal.countries:
            raise ApiError('scope_forbidden',403)

    def view(identity,principal):
        row=app.state.leads.detail(str(identity));country(principal,row.country_code)
        return row

    def registry(candidate_id,principal):
        # Resolve opaque legacy candidate through the public service, never HTTP ORM access.
        from ..lead_collection.contracts import stable_id
        row=view(stable_id('registry_candidate',str(candidate_id)),principal)
        if row.provider!='sg_acra':
            raise ApiError('not_found',404)
        return row

    def key_revision(request, *, needs_revision=True):
        key=request.headers.get('idempotency-key','')
        revision=request.headers.get('if-match','')
        if not key or needs_revision and not revision:
            raise ApiError('precondition_required',428)
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,100}',key):
            raise ApiError('invalid_input',422)
        if needs_revision:
            if not re.fullmatch(r'"[a-zA-Z0-9_-]{1,100}"',revision):
                raise ApiError('invalid_input',422)
            revision=revision[1:-1]
        return key,revision

    def restrict_plan(row,principal):
        country(principal,row['spec']['scope']['country_code'])
        return row

    def restrict_run(row,principal):
        country(principal,row['spec']['scope']['country_code'])
        return row

    def relationship(identity,principal):
        item=next((r for r in app.state.leads.relationships() if r['relationship_id']==str(identity)),None)
        if item is None:
            raise ApiError('not_found',404)
        registry(item['candidate_id'],principal)
        return item

    def relation_projection(item):
        return {k:item[k] for k in ('relationship_id','candidate_id','place_id','relation','status','revision','review_id','history')}

    def visible_relations(principal):
        # Fusion-only or expired candidates cannot be resolved by the legacy registry.
        # Omit those links without losing unrelated records or exposing their identifiers.
        visible = []
        incomplete = False
        for relation in app.state.leads.relationships():
            try:
                registry(relation['candidate_id'], principal)
            except ApiError as exc:
                if exc.code not in {'scope_forbidden','not_found'}:
                    raise
                continue
            except LeadError as exc:
                if exc.code != 'not_found':
                    raise
                incomplete = True
                continue
            visible.append(relation_projection(relation))
        return visible, incomplete

    def page(items,limit,offset,*,partial=False,total_known=True):
        return dict(items=items[offset:offset+limit],limit=limit,offset=offset,total=len(items) if total_known else None,
            next_offset=offset+limit if offset+limit<len(items) else None,partial=partial)

    def scoped_worker_rows(fetch,principal):
        # Traverse the public service in bounded pages, then apply country scope
        # before API pagination. Never sort/filter only one fetched page.
        result=[];partial=False
        for offset in range(0,1000,100):
            batch=fetch(limit=100,offset=offset)
            result.extend(r for r in batch if r['spec']['scope']['country_code'] in principal.countries)
            if len(batch)<100:
                break
        else:
            partial=True
        return result,partial

    @app.get('/v1/health',response_model=Envelope[dict])
    def health(request:Request):
        return ok(request,dict(status='ok',api_version=API_VERSION,lead_contract='lead-collection.v1',
            worker_contract='lead-worker.v1',mode=settings.mode,production_auth_configured=False,
            real_network_enabled=False))

    @app.get('/docs',response_class=HTMLResponse,include_in_schema=False)
    def docs():
        return '<!doctype html><title>VerdantRock API</title><h1>Lead HTTP v1</h1><p>Offline OpenAPI schema: <a href="/openapi.json">openapi.json</a></p>'

    @app.get('/v1/session',response_model=Envelope[Principal])
    def session(request:Request,principal=read):
        return ok(request,principal)

    @app.get('/v1/leads',response_model=Envelope[Page[LeadResource]])
    def leads(request:Request,principal=read,country_code:Annotated[str | None,Query(pattern='^[A-Z]{2}$')]=None,
        region:str | None=None,industry:str | None=None,review_status:str | None=None,
        provider:Literal['sg_acra','osm','overture','all']='sg_acra',text:Annotated[str | None,Query(max_length=200)]=None,
        limit:LIMIT=50,offset:OFFSET=0,sort_by:Literal['id','company_name']='id',sort_order:Literal['asc','desc']='asc'):
        country(principal,country_code)
        # Scope before sorting/pagination: no hidden cross-country rows in totals or text search.
        if not country_code and len(principal.countries)>1:
            raise ApiError('explicit_country_required',422)
        q=LeadQuery(country_code=country_code or principal.countries[0],region=region,industry=industry,
            review_status=review_status,provider=None if provider=='all' else provider,text=text,limit=limit,offset=offset)
        result=app.state.leads.query(q,sort_by=sort_by,descending=sort_order=='desc',projection=_lead)
        return ok(request,dict(items=[_lead(r) for r in result.items],total=result.total,limit=limit,offset=offset,
            next_offset=result.next_offset,partial=result.partial))

    @app.get('/v1/leads/{id}',response_model=Envelope[LeadResource])
    def lead_detail(id:UUID,request:Request,response:Response,principal=read):
        row=view(id,principal);response.headers['ETag']='"'+row.revision+'"'
        return ok(request,_lead(row))

    @app.get('/v1/leads/{id}/evidence',response_model=Envelope[dict])
    def lead_evidence(id:UUID,request:Request,principal=read):
        original=view(id,principal);row=_lead(original)
        # Reuse M1's evidence availability check, project via the same field allowlist.
        app.state.leads.evidence(str(id))
        projected={k:getattr(row,k) for k in ('id','fields','source_version','source_url','source_license',
            'attribution','confirmations','allowed_fields','blocked_fields')}
        projected['field_evidence']={k:v for k,v in original.field_evidence.items() if k in row.allowed_fields}
        return ok(request,projected)

    def map_place(row,**relationship):
        projected=_lead(row)
        return MapPlace(**projected.model_dump(),
            address=projected.fields.get('address'),address_type='unknown',coordinate_accuracy='unknown',**relationship)

    @app.get('/v1/map/places',response_model=Envelope[Page[MapPlace]])
    def places(request:Request,principal=read,limit:LIMIT=50,offset:OFFSET=0,text:str | None=None,
               country_code:Annotated[str|None,Query(pattern='^[A-Z]{2}$')]=None,bbox:str|None=None,
               provider:Literal['osm','overture']='osm'):
        if text is not None:
            raise ApiError('rights_denied',403)
        if country_code is None:
            if len(principal.countries)!=1:raise ApiError('explicit_country_required',422)
            country_code=principal.countries[0]
        if country_code not in principal.countries:raise ApiError('country_forbidden',403)
        bounds=None
        if bbox is not None:
            try:
                bounds=[float(v) for v in bbox.split(',')]
                if len(bounds)!=4 or not all(math.isfinite(v) for v in bounds):raise ValueError()
                west,south,east,north=bounds
                if not (-180<=west<east<=180 and -90<=south<north<=90):raise ValueError()
            except ValueError:raise ApiError('invalid_bbox',422) from None
        result=app.state.leads.query(LeadQuery(country_code=country_code,provider=provider,kind='map_place',limit=limit,offset=offset))
        items=[map_place(r) for r in result.items]
        if bounds is not None:
            # Spatial matching must only use the HTTP destination projection.
            # Even membership/count must not reveal a masked source coordinate.
            def within(row):
                geometry=row.geometry or {};coords=geometry.get('coordinates')
                return (geometry.get('type')=='Point' and isinstance(coords,list) and len(coords)==2
                    and all(type(v) in (int,float) and math.isfinite(v) for v in coords)
                    and west<=coords[0]<=east and south<=coords[1]<=north)
            items=[row for row in items if within(row)]
        return ok(request,dict(items=items,limit=limit,offset=offset,
            total=None if bounds else result.total,next_offset=result.next_offset,partial=bool(bounds) or result.partial))

    @app.get('/v1/leads/{id}/places',response_model=Envelope[Page[MapPlace]])
    def linked_places(id:UUID,request:Request,principal=read,limit:LIMIT=50,offset:OFFSET=0):
        candidate=view(id,principal);items=[]
        for relation in app.state.leads.relationships():
            if relation['candidate_id']==candidate.candidate_id:
                place=view(relation['place_id'],principal)
                items.append(map_place(place,relationship_id=relation['relationship_id'],
                    relationship_status=relation['status']))
        return ok(request,page(items,limit,offset,partial=len(items)>=1000))

    @app.get('/v1/reviews',response_model=Envelope[Page[dict]])
    def reviews(request:Request,principal=read,limit:LIMIT=50,offset:OFFSET=0):
        rows=[];partial=False
        for code in principal.countries:
            for source_offset in range(0,1000,100):
                p=app.state.leads.query(LeadQuery(country_code=code,provider='sg_acra',limit=100,offset=source_offset))
                partial=partial or p.partial
                rows.extend(dict(review_kind='registration',candidate_id=r.candidate_id,id=r.id,revision=r.revision,
                    status=r.review_status,confirmations=r.confirmations) for r in p.items)
                if p.next_offset is None:
                    break
            else:
                partial=True
        from ..lead_collection.contracts import stable_id
        links, incomplete = visible_relations(principal)
        partial = partial or incomplete
        for r in links:
            rows.append(dict(review_kind='relationship',id=stable_id('registry_candidate',r['candidate_id']),**r))
        return ok(request,page(sorted(rows,key=lambda r:r.get('id',r.get('relationship_id',''))),limit,offset,
            partial=partial,total_known=not partial))

    @app.get('/v1/reviews/registrations/{id}/history',response_model=Envelope[Page[dict]])
    def registration_history(id:UUID,request:Request,principal=read,limit:LIMIT=50,offset:OFFSET=0):
        registry(id,principal)
        return ok(request,app.state.leads.registration_history(str(id),limit=limit,offset=offset))

    @app.get('/v1/relationships',response_model=Envelope[Page[dict]])
    def relations(request:Request,principal=read,limit:LIMIT=50,offset:OFFSET=0):
        rows, incomplete = visible_relations(principal)
        partial = incomplete or len(rows)>=1000
        return ok(request,page(rows,limit,offset,partial=partial,total_known=not partial))

    @app.get('/v1/relationships/{id}',response_model=Envelope[dict])
    def relationship_detail(id:UUID,request:Request,response:Response,principal=read):
        row=relationship(id,principal);response.headers['ETag']='"'+row['revision']+'"'
        return ok(request,relation_projection(row))

    @app.get('/v1/relationships/{id}/history',response_model=Envelope[Page[dict]])
    def relationship_history(id:UUID,request:Request,principal=read,limit:LIMIT=50,offset:OFFSET=0):
        row=relationship(id,principal)
        return ok(request,page(row['history'],limit,offset))

    @app.get('/v1/leads/{id}/suggestions',response_model=Envelope[Page[dict]])
    def suggestions(id:UUID,request:Request,principal=read,provider:Literal['osm','overture'] | None=None):
        row=view(id,principal)
        items=app.state.leads.suggestions(row.candidate_id) if row.candidate_id else []
        if provider is not None:
            items=[r for r in items if r.get('place_provider','osm')==provider]
        for item in items:
            place=view(item['place_id'],principal)
            if 'map_api:association' not in place.permitted_destinations:
                raise ApiError('rights_denied',403)
        return ok(request,page(items,100,0))

    @app.get('/v1/reviews/registrations/{id}/capabilities',response_model=Envelope[dict])
    def registration_capabilities(id:UUID,request:Request,principal=read):
        registry(id,principal)
        result=app.state.leads.registration_capabilities(str(id))
        if 'review' not in PERMISSIONS[principal.role]:
            result.update(dimensions=[],actions=[],undo_dimension=None,blocked_reason='forbidden')
        return ok(request,result)

    @app.get('/v1/reviews/registrations/{id}/operations/{operation_id}',response_model=Envelope[dict])
    def registration_operation(id:UUID,operation_id:Annotated[str, ApiPath(pattern='^[a-zA-Z0-9_-]{1,100}$')],request:Request,principal=review):
        registry(id,principal)
        return ok(request,app.state.leads.registration_operation(str(id),operation_id,principal.employee_id))

    @app.post('/v1/reviews/registrations/{id}',response_model=Envelope[dict])
    def registration_review(id:UUID,body:RegistrationReviewBody,request:Request,response:Response,principal=review):
        registry(id,principal)
        if body.dimension=='sales' and 'sales_review' not in PERMISSIONS[principal.role]:
            raise ApiError('forbidden',403)
        key,revision=key_revision(request)
        result=app.state.leads.review_registration(RegistrationReviewCommand(**body.model_dump(),candidate_id=str(id),
            operation_id=key,expected_revision=revision,actor=principal.employee_id))
        result=result|{'operation_id':key}
        response.headers['ETag']='"'+result['revision']+'"'
        return ok(request,result)

    @app.post('/v1/reviews/relationships/{id}',response_model=Envelope[dict])
    def relationship_review(id:UUID,body:RelationshipReviewBody,request:Request,response:Response,principal=review):
        relationship(id,principal);key,revision=key_revision(request)
        result=app.state.leads.review_relationship(RelationshipCommand(**body.model_dump(),relationship_id=str(id),
            operation_id=key,expected_revision=revision,actor=principal.employee_id))
        response.headers['ETag']='"'+result['revision']+'"'
        return ok(request,result)

    @app.get('/v1/worker/plans',response_model=Envelope[Page[PlanResource]])
    def plans(request:Request,principal=task_read,limit:LIMIT=50,offset:OFFSET=0):
        rows,partial=scoped_worker_rows(app.state.worker.plans,principal)
        return ok(request,page([_plan(r) for r in rows],limit,offset,partial=partial,total_known=not partial))

    @app.get('/v1/worker/plans/{id}',response_model=Envelope[PlanResource])
    def plan_detail(id:UUID,request:Request,response:Response,principal=task_read):
        value=_plan(restrict_plan(app.state.worker.plan(str(id)),principal));response.headers['ETag']='"'+value.revision+'"'
        return ok(request,value)

    def worker_command(request,principal,command,identity=None,body=None):
        key,revision=key_revision(request,needs_revision=command!='create')
        payload={}
        if body:
            country(principal,body.scope.country_code)
            if body.handler in {'provider','offline_compiled'} or body.compiled_query is not None or body.provider not in {'fixture','sg_acra'}:
                raise ApiError('real_network_disabled',403)
            # Preserve M3's persisted command hashes for pre-M2.1 requests.
            payload=body.model_dump(mode='json',exclude={'acra_selection'} if body.acra_selection is None else set())
            if body.handler=='local_query':
                payload.update(source_database=str(settings.database.resolve()),osm_database=str(settings.osm_database.resolve()))
            TaskSpec.model_validate(payload)
        if identity:
            row=app.state.worker.run(str(identity)) if command in {'cancel','resume'} else app.state.worker.plan(str(identity))
            restrict_run(row,principal) if command in {'cancel','resume'} else restrict_plan(row,principal)
        result=app.state.worker.management_command(operation_id=key,actor=principal.employee_id,command=command,
            target_id=str(identity) if identity else None,payload=payload,expected_revision=revision if command!='create' else None)
        return result

    @app.post('/v1/worker/plans',response_model=Envelope[PlanResource],status_code=201)
    def create_plan(body:PlanBody,request:Request,response:Response,principal=task_write):
        result=worker_command(request,principal,'create',body=body);value=_plan(result['result'])
        response.headers['ETag']='"'+value.revision+'"';response.headers['Idempotency-Replayed']=str(result['replayed']).lower()
        return ok(request,value)

    @app.put('/v1/worker/plans/{id}',response_model=Envelope[PlanResource])
    def update_plan(id:UUID,body:PlanBody,request:Request,response:Response,principal=task_write):
        result=worker_command(request,principal,'update',id,body);value=_plan(result['result'])
        response.headers['ETag']='"'+value.revision+'"';response.headers['Idempotency-Replayed']=str(result['replayed']).lower()
        return ok(request,value)

    # Fixed routes and a closed command list: no arbitrary service-method dispatcher.
    def plan_action(command,status=200):
        def endpoint(id:UUID,body:EmptyBody,request:Request,response:Response,principal=task_write):
            result=worker_command(request,principal,command,id)
            value=_run(result['result']) if command=='trigger' else _plan(result['result'])
            response.headers['ETag']='"'+value.revision+'"';response.headers['Idempotency-Replayed']=str(result['replayed']).lower()
            return ok(request,value)
        app.post('/v1/worker/plans/{id}/'+command,status_code=status,
            response_model=Envelope[RunResource] if command=='trigger' else Envelope[PlanResource],
            name='plan_'+command)(endpoint)

    for command in ('enable','pause','trigger'):
        plan_action(command,202 if command=='trigger' else 200)

    @app.get('/v1/worker/runs/{id}',response_model=Envelope[RunResource])
    def run_detail(id:UUID,request:Request,response:Response,principal=task_read):
        value=_run(restrict_run(app.state.worker.run(str(id)),principal));response.headers['ETag']='"'+value.revision+'"'
        return ok(request,value)

    def run_action(command):
        def endpoint(id:UUID,body:EmptyBody,request:Request,response:Response,principal=task_write):
            result=worker_command(request,principal,command,id);value=_run(result['result'])
            response.headers['ETag']='"'+value.revision+'"';response.headers['Idempotency-Replayed']=str(result['replayed']).lower()
            return ok(request,value)
        app.post('/v1/worker/runs/{id}/'+command,response_model=Envelope[RunResource],name='run_'+command)(endpoint)

    for command in ('cancel','resume'):
        run_action(command)

    @app.get('/v1/worker/history',response_model=Envelope[Page[RunResource]])
    def history(request:Request,principal=task_read,plan_id:UUID | None=None,limit:LIMIT=50,offset:OFFSET=0):
        if plan_id:
            restrict_plan(app.state.worker.plan(str(plan_id)),principal)
        rows,partial=scoped_worker_rows(lambda **kw:app.state.worker.history(str(plan_id) if plan_id else None,**kw),principal)
        return ok(request,page([_run(r) for r in rows],limit,offset,partial=partial,total_known=not partial))

    @app.get('/v1/worker/logs',response_model=Envelope[LogPage])
    def logs(request:Request,principal=task_read,execution_id:UUID | None=None,after_id:Annotated[int,Query(ge=0)]=0,limit:LIMIT=50):
        if execution_id:
            restrict_run(app.state.worker.run(str(execution_id)),principal)
        elif principal.role!='admin':
            raise ApiError('execution_required',403)
        batch=app.state.worker.logs(str(execution_id) if execution_id else None,after_id=after_id,limit=limit)
        rows=[]
        for event in batch:
            if event['run_id'] and execution_id is None:
                run=app.state.worker.run(event['run_id'])
                if run['spec']['scope']['country_code'] not in principal.countries:
                    continue
            rows.append(event)
        # A full page may also be the last page. Look ahead without consuming the next event.
        more = len(batch) == limit and bool(app.state.worker.logs(
            str(execution_id) if execution_id else None, after_id=batch[-1]['id'], limit=1))
        return ok(request,dict(items=rows,limit=limit,offset=0,total=None,next_offset=None,partial=more,
            next_after_id=batch[-1]['id'] if more else None))

    @app.get('/v1/worker/budget',response_model=Envelope[dict])
    def budget(request:Request,principal=budget_read,dimension:Annotated[str|None,Query(max_length=32)]=None,
               key:Annotated[str|None,Query(max_length=240)]=None):
        if (dimension is None)!=(key is None):
            raise ApiError('invalid_input',422)
        if dimension is None:
            return ok(request,app.state.worker.budget())
        try:
            result=app.state.worker.budget(dimension=dimension,key=key,countries=principal.countries)
        except ProviderError as error:
            statuses={'usage_governance_unconfigured':503,'budget_scope_denied':403,'usage_not_found':404}
            raise ApiError(error.code,statuses.get(error.code,422)) from None
        return ok(request,result)

    @app.get('/v1/worker/authorizations/{id}',response_model=Envelope[dict])
    def authorization(id:str,request:Request,principal=budget_read):
        if not re.fullmatch(r'm2_fixture_[a-f0-9-]{36}',id):
            raise ApiError('invalid_input',422)
        return ok(request,app.state.worker.authorization(id))

    from .management_routes import install
    install(app,require=require,ok=ok,key_revision=key_revision)
    from .publication_routes import install as install_publication
    install_publication(app,require=require,ok=ok,key_revision=key_revision)
    from .control_routes import install as install_controls
    install_controls(app,require=require,ok=ok,plan_view=_plan,run_view=_run,restrict_plan=restrict_plan,restrict_run=restrict_run)
    from .experience_routes import install as install_experience
    install_experience(app,require=require,ok=ok,view=view,registry=registry,relationship=relationship,key_revision=key_revision)
    from .source_routes import install as install_source_reads
    install_source_reads(app,require=require,ok=ok)
    from .field_routes import install as install_fields
    install_fields(app,require=require,ok=ok,view=view)
    from .planning_routes import install as install_planning
    install_planning(app,require=require,ok=ok)
    from .quality_profiles import install as install_quality_profiles
    install_quality_profiles(app,require=require,ok=ok)
    from .eteams_routes import install as install_eteams
    install_eteams(app,require=require,ok=ok)
    from .runtime_status import install as install_runtime
    install_runtime(app,require=require,ok=ok)
    from .oidc_routes import install as install_oidc
    install_oidc(app,ok=ok)
    from .wecom_routes import install as install_wecom
    install_wecom(app,ok=ok)
    from .crm_routes import install as install_crm
    install_crm(app,require=require,ok=ok,key_revision=key_revision)
    from .material_routes import install as install_material
    install_material(app,require=require,ok=ok,key_revision=key_revision)
    from .collection_control_routes import install as install_collection_control
    install_collection_control(app,require=require,ok=ok)
    from .desktop_governance_routes import install as install_desktop_governance
    install_desktop_governance(app,require=require,ok=ok)
    from .acra_csv_routes import install as install_csv
    install_csv(app,require=require,ok=ok)
    from .owner_routes import install as install_owner
    install_owner(app,ok=ok)
    from .acra_candidates import install as install_acra_candidates
    install_acra_candidates(app,require=require,ok=ok,bearer=BEARER)
    from .fusion_routes import install as install_fusion
    from .formal_lead_routes import install as install_formal_leads
    from ..lead_collection.formal_leads import FormalLeadService

    if formal_leads is not None:
        if settings.mode!='development' or type(formal_leads) is not FormalLeadService or formal_leads.management is not management:
            raise ValueError('isolated_formal_lead_authority_required')
        if app.state.crm is not None:
            legacy_projection = crm.lead_projection

            def lead_projection(identity, actor, *, require_crm, purpose):
                result = formal_leads.projection(identity,actor,require_crm=require_crm,purpose=purpose)
                return legacy_projection(identity,actor,require_crm=require_crm,purpose=purpose) if result is None and legacy_projection else result

            crm.lead_projection = lead_projection
            formal_leads.crm_status = crm.active_lead_customer
    install_fusion(app,require=require,ok=ok,candidate_store=lambda _:None,leads=app.state.leads,formal=formal_leads)
    install_formal_leads(app,require=require,ok=ok,service=formal_leads,allow_admission=bool(formal_leads and settings.review_writes))
    original_openapi=app.openapi

    def documented_openapi():
        schema=original_openapi()
        for path,operations in schema['paths'].items():
            for method,operation in operations.items():
                # Owner preconditions and operation UUID are covered by its signed body.
                if path in {'/v1/owner/control','/v1/acra-candidates/retention/cleanup'}:
                    continue
                if method not in {'post','put'} or path in {'/v1/crm/lead-links/preview','/v1/experience/eteams-preview','/v1/experience/compile','/v1/experience/preview','/v1/auth/login','/v1/auth/callback','/v1/auth/oidc/start','/v1/auth/oidc/callback','/v1/auth/wecom/start','/v1/auth/wecom/callback'}:
                    continue
                parameters=operation.setdefault('parameters',[])
                if not any(p.get('name')=='Idempotency-Key' for p in parameters):
                    parameters.append(dict(name='Idempotency-Key',**{'in':'header'},required=True,
                        schema=dict(type='string',pattern='^[a-zA-Z0-9_-]{1,100}$'),
                        description='Persistent command key; reuse exactly the same body and precondition on transport retry.'))
                    material_create=path.startswith('/v1/material/') and len(path.strip('/').split('/'))==3
                    if not material_create and path not in {'/v1/crm/customers','/v1/crm/followups','/v1/crm/opportunities','/v1/crm/exports','/v1/worker/plans','/v1/employees','/v1/configurations',
                            '/v1/configurations/batch','/v1/exports','/v1/authorization-requests','/v1/publications'}:
                        parameters.append(dict(name='If-Match',**{'in':'header'},required=True,schema=dict(type='string'),
                            description='Quoted opaque revision from ETag; no wildcard or weak ETag.'))
        return schema

    app.openapi=documented_openapi
    return app
