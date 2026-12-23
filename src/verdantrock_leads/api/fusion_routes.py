"""Rights-filtered lead fusion reads through the existing desktop API."""
from datetime import datetime
from pathlib import Path
import sqlite3
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, Query, Request
from pydantic import Field, model_validator

from ..b2b_sources.acra.collection_plan import load_catalog
from ..b2b_sources.acra.isolated_candidates import CandidateError
from ..b2b_sources.models import SafeModel
from ..lead_collection.contracts import LeadQuery, fingerprint
from ..lead_collection.errors import LeadError, safe_boundary
from ..lead_collection.fusion import REGISTRY_OBSERVATION_CAP, FusionQuery, FusionService, LocationPrecision, MatchStatus, Mode, RegistryObservation
from ..lead_collection.fusion_scoring import load_rules
from .auth import ApiError
from .contracts import Envelope
from .preconditions import operation_preconditions
from ..lead_collection.fusion_scoring import ScoringRules
from ..lead_collection.relationships import RelationshipService


LEGAL_NAME_MATCH_CAP = 100


class FusionRelationshipCommand(SafeModel):
    action: Literal['confirm','reject','revoke']
    evidence_url: str | None = Field(default=None,min_length=1,max_length=1000)
    attested: Literal[True] | None = None

    @model_validator(mode='after')
    def reviewed_reference(self):
        if self.action=='confirm':
            if not self.evidence_url or not self.attested:
                raise ValueError('independent_evidence_required')
        elif self.evidence_url or self.attested:
            raise ValueError('independent_evidence_not_applicable')
        return self


def candidate_observations(store, config_dir, *, enterprise_ids=(), case_ids=(), legal_name=None):
    if store is None:
        return (), False
    catalog = {row.shard:row.dataset_id for row in load_catalog(config_dir).datasets}
    result = []
    selections = dict(enterprise_ids=enterprise_ids, case_ids=case_ids)
    if legal_name is not None:
        selections['legal_name'] = legal_name
        limit = LEGAL_NAME_MATCH_CAP
    else:
        limit = None if enterprise_ids or case_ids else REGISTRY_OBSERVATION_CAP
    rows, partial = store.fusion_observations(limit=limit, **selections)
    for item in rows:
        fields = item['fields']
        dataset = catalog[item['shard']]
        if item['source_url'] != f'https://data.gov.sg/datasets/{dataset}/view':
            continue
        result.append(RegistryObservation(case_id=item['id'],uen=fields['uen'],name=fields['entity_name'],
            industries=tuple(code for code in (fields['primary_ssic_code'],fields['secondary_ssic_code']) if code),
            observed_at=datetime.fromisoformat(item['received_at']),expires_at=datetime.fromisoformat(item['content_expires_at']),
            revision=item['snapshot_id'],status=item['status'],dataset_id=dataset,
            rights_revision=item['rights_revision'],review_revision=item['revision'],
            registration_fingerprint=fingerprint(fields)))
    return result, partial


@safe_boundary
def map_observations(leads):
    observations, partial = [],False
    if leads is None:
        return observations,partial
    for provider in ('osm','overture'):
        offset = 0
        for _ in range(2):
            page = leads.query(LeadQuery(country_code='SG',provider=provider,kind='map_place',limit=100,offset=offset),
                projection=lambda row:row if 'map_api:provenance' in row.permitted_destinations else row.model_copy(
                    update=dict(country_code='',fields={},region=None,geometry=None)))
            observations.extend(page.items)
            partial = partial or page.partial
            offset = page.next_offset
            if offset is None:
                break
        partial = partial or offset is not None
    return observations,partial


def install(app, *, require, ok, candidate_store, leads, formal=None, website_evidence=lambda _:(),
            scoring=None, allow_scoring_save=False, allow_relationship_write=False, bca_history=None,
            admission_website=lambda *_:(), daily_map=None):
    read = Depends(require('read'))
    config_dir = Path(getattr(app.state.settings,'config_dir',Path(__file__).resolve().parents[3]/'config'))

    def service(principal, rules=None):
        if 'SG' not in principal.countries or principal.role == 'sales':
            raise ApiError('scope_forbidden',403)
        def registry(**scope):
            return candidate_observations(candidate_store(principal),config_dir,**scope)
        return FusionService(registry=registry,registry_lookup=registry,maps=lambda:map_observations(leads),
            relationships=leads.relationships if leads else lambda:(),
            rules=rules if rules is not None else scoring.current_rules() if scoring else load_rules(config_dir),
            website=website_evidence, admission_website=admission_website)

    def perform(request, fn):
        try:
            return ok(request,fn())
        except CandidateError as error:
            raise ApiError(error.code,error.status) from None
        except LeadError as error:
            raise ApiError('fusion_not_found' if error.code=='not_found' else 'fusion_source_unavailable',
                           404 if error.code=='not_found' else 503) from None
        except (OSError,sqlite3.DatabaseError):
            raise ApiError('fusion_source_unavailable',503) from None

    def relationship_service(principal):
        if principal.role!='admin' or 'SG' not in principal.countries:
            raise ApiError('scope_forbidden',403)
        if not leads:
            raise ApiError('fusion_source_unavailable',503)
        return RelationshipService(leads)

    def relationship_sources(principal,candidate_id,place_id):
        registrations,_=candidate_observations(candidate_store(principal),config_dir,case_ids={candidate_id})
        observation=next((row for row in registrations if row.case_id==candidate_id),None)
        if observation is None:
            raise LeadError('not_found')
        return observation,leads.detail(place_id)

    def relationship_result(request, action):
        try:
            return ok(request,action())
        except CandidateError as error:
            raise ApiError(error.code,error.status) from None
        except LeadError as error:
            status=dict(not_found=404,rights_denied=403,read_only=403,
                revision_conflict=409,operation_conflict=409,invalid_input=422,independent_evidence_required=422)
            raise ApiError(error.code,status.get(error.code,503)) from None

    @app.get('/v1/lead-fusion/relationships/{candidate_id}/{place_id}',response_model=Envelope[dict])
    def relationship_preview(candidate_id:UUID,place_id:UUID,request:Request,principal=read):
        relations=relationship_service(principal)
        return relationship_result(request,lambda:relations.fusion_preview(
            *relationship_sources(principal,str(candidate_id),str(place_id)),writable=allow_relationship_write))

    @app.post('/v1/lead-fusion/relationships/{candidate_id}/{place_id}',response_model=Envelope[dict])
    def relationship_review(candidate_id:UUID,place_id:UUID,body:FusionRelationshipCommand,request:Request,principal=read):
        if not allow_relationship_write:
            raise ApiError('dev_local_safe_start_read_only',403)
        relations=relationship_service(principal)
        key,revision=operation_preconditions(request,revision_pattern=r'[a-f0-9]{64}')
        return relationship_result(request,lambda:relations.fusion_apply(str(candidate_id),str(place_id),body.action,key,
            revision,principal.employee_id,lambda c,p:relationship_sources(principal,c,p),evidence_url=body.evidence_url))

    @app.get('/v1/lead-fusion/relationships/{candidate_id}/{place_id}/operations/{id}',response_model=Envelope[dict])
    def relationship_operation(candidate_id:UUID,place_id:UUID,id:UUID,request:Request,principal=read):
        relations=relationship_service(principal)
        return relationship_result(request,lambda:relations.fusion_operation(
            str(candidate_id),str(place_id),str(id),principal.employee_id))

    @app.get('/v1/lead-fusion', response_model=Envelope[dict])
    def fusion_list(request:Request, principal=read, country_code:Literal['SG']='SG',mode:Mode='registry_first',
            scope:Literal['formal','all']|None=None,
            text:Annotated[str|None,Query(max_length=200)]=None,region:Annotated[str|None,Query(max_length=100)]=None,
            industry:Annotated[str|None,Query(max_length=100)]=None,status:MatchStatus|None=None,
            min_value:Annotated[int|None,Query(ge=0,le=100)]=None,location_precision:LocationPrecision|None=None,
            bbox:Annotated[str|None,Query(max_length=120)]=None,offset:Annotated[int,Query(ge=0,le=10000)]=0,
            limit:Annotated[int,Query(ge=1,le=100)]=50):
        try:
            query=FusionQuery(country_code=country_code,mode=mode,text=text,region=region,industry=industry,status=status,
                min_value=min_value,location_precision=location_precision,bbox=tuple(map(float,bbox.split(','))) if bbox else None,
                offset=offset,limit=limit)
        except ValueError:
            raise ApiError('fusion_invalid_query',422) from None
        def listing():
            engine = service(principal)
            if scope == 'formal' and daily_map is None:
                raise ApiError('formal_map_unavailable', 503)
            # Only the bound daily workspace defaults to the admitted enterprise scope.
            # Full fusion remains available to the existing authorized review client.
            ids = (lambda candidates: daily_map(principal,candidates)) if daily_map is not None and scope != 'all' else None
            return engine.query(query, map_enterprises=ids)
        return perform(request, listing)

    def require_scoring():
        if scoring is None:
            raise ApiError('fusion_scoring_unavailable',503)
        return scoring

    @app.get('/v1/lead-fusion/scoring', response_model=Envelope[dict])
    def scoring_read(request:Request,principal=read):
        return ok(request,require_scoring().read(principal,writable=allow_scoring_save))

    @app.post('/v1/lead-fusion/scoring', response_model=Envelope[dict])
    def scoring_save(body:ScoringRules,request:Request,principal=read):
        if not allow_scoring_save:
            raise ApiError('dev_local_safe_start_read_only',403)
        key,revision=operation_preconditions(request,revision_pattern=r'[a-z0-9][a-z0-9.-]{0,63}\+[a-f0-9]{12}')
        return ok(request,require_scoring().save(principal,key,revision,body))

    @app.get('/v1/lead-fusion/scoring/operations/{id}', response_model=Envelope[dict])
    def scoring_operation(id:UUID,request:Request,principal=read):
        return ok(request,require_scoring().operation(principal,str(id)))

    @app.post('/v1/lead-fusion/scoring/recompute', response_model=Envelope[dict])
    def scoring_recompute(body:dict,request:Request,principal=read):
        if not allow_scoring_save:
            raise ApiError('dev_local_safe_start_read_only',403)
        if body:
            raise ApiError('invalid_input',422)
        key,revision=operation_preconditions(request,revision_pattern=r'[a-z0-9][a-z0-9.-]{0,63}\+[a-f0-9]{12}')
        return perform(request,lambda:require_scoring().recompute(principal,key,revision,lambda rules:service(principal,rules)))

    @app.get('/v1/lead-fusion/scoring/recompute/{id}', response_model=Envelope[dict])
    def scoring_recompute_operation(id:UUID,request:Request,principal=read):
        return perform(request,lambda:require_scoring().recompute_operation(principal,str(id)))

    @app.get('/v1/lead-fusion/{id}/score-history', response_model=Envelope[dict])
    def scoring_history(id:UUID,request:Request,principal=read):
        return perform(request,lambda:require_scoring().history(principal,str(id),service(principal)))

    @app.get('/v1/lead-fusion/{id}', response_model=Envelope[dict])
    def fusion_detail(id:UUID,request:Request,principal=read):
        def detail():
            row=service(principal).detail(str(id))
            if formal and row['enterprise_id']:
                row['can_admit']=formal.preview(principal,row['enterprise_id'])['eligible']
            if bca_history is not None and row['enterprise_id'] and not row['synthetic']:
                historical = bca_history(principal, row, candidate_store(principal))
                if historical is not None:
                    row['bca_history'] = historical
            return row
        return perform(request,detail)

    @app.middleware('http')
    async def fusion_no_cache(request, call_next):
        response = await call_next(request)
        if request.url.path.startswith(('/v1/lead-fusion','/v1/formal-leads','/v1/enterprise-map')):
            response.headers['Cache-Control']='no-store'
        return response

    return service
