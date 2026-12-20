"""HTTP adapter for application management; no SQL or ledger writes here."""
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, Query, Request, Response

from ..management.contracts import (ApprovalDecision, AuthorizationRequest, ConfigurationBatch,
    ConfigurationWrite, EmployeeWrite, ExportRequest, LoginCallback, ProfileWrite)
from .auth import ApiError
from .contracts import EmptyBody, Envelope


def install(app, *, require, ok, key_revision):
    service=app.state.management
    current=Depends(require('read'));admin=Depends(require('administration'))
    research=Depends(require('approval_request'))
    limit_type=Annotated[int,Query(ge=1,le=100)]
    offset_type=Annotated[int,Query(ge=0,le=10000)]

    def ready(request):
        settings=app.state.settings
        if settings.mode!='development': raise ApiError('production_identity_unconfigured',503)
        if not request.client or request.client.host not in {'127.0.0.1','::1','testclient'}:
            raise ApiError('development_loopback_only',403)
        if service is None: raise ApiError('management_unconfigured',503)
        if (app.state.identity_adapter is None and app.state.identity_flow is None and app.state.wecom_flow is None
                and not getattr(request.state,'dev_local_owner_verified',False)):
            raise ApiError('identity_adapter_unconfigured',503)

    def result(request,response,row):
        if 'revision' in row: response.headers['ETag']='"'+row['revision']+'"'
        return ok(request,row)

    def system_result(request,principal,key,row):
        # This request already authenticated before the transaction. In particular,
        # logout may revoke its own session; subsequent queries still need a new one.
        return ok(request,service.system_operation(principal,key)
            if request.headers.get('x-desktop-receipt')=='system.v1' else row)

    def owned_request(actor,identity):
        row=service.get(str(identity))
        if row['kind']!='authorization_request': raise ApiError('not_found',404)
        if actor.role!='admin' and row['owner']!=actor.employee_id: raise ApiError('not_found',404)
        if row['value']['request']['scope']['country_code'] not in actor.countries: raise ApiError('scope_forbidden',403)
        return row

    @app.post('/v1/auth/login',response_model=Envelope[dict])
    def login(body:EmptyBody,request:Request):
        ready(request)
        if app.state.identity_adapter is None: raise ApiError('identity_adapter_unconfigured',503)
        return ok(request,service.challenge())

    @app.post('/v1/auth/callback',response_model=Envelope[dict])
    def callback(body:LoginCallback,request:Request):
        ready(request)
        if app.state.identity_adapter is None: raise ApiError('identity_adapter_unconfigured',503)
        return ok(request,service.login(body.state,body.code,app.state.identity_adapter))

    @app.post('/v1/auth/logout',response_model=Envelope[dict])
    def logout(body:EmptyBody,request:Request,principal=current):
        ready(request);key,revision=key_revision(request)
        return system_result(request,principal,key,service.logout(principal,key,revision,request.headers['authorization'].split(' ',1)[1]))

    @app.post('/v1/me/sessions/revoke',response_model=Envelope[dict])
    def revoke_sessions(body:EmptyBody,request:Request,principal=current):
        ready(request);key,revision=key_revision(request)
        return system_result(request,principal,key,service.logout(principal,key,revision,request.headers['authorization'].split(' ',1)[1],True))

    @app.get('/v1/me',response_model=Envelope[dict])
    def me(request:Request,response:Response,principal=current):
        ready(request);row=service.get(principal.employee_id)
        return result(request,response,dict(row,**{k:row['value'][k] for k in ('role','enabled','display_name','countries')}))

    @app.put('/v1/me/profile',response_model=Envelope[dict])
    def profile(body:ProfileWrite,request:Request,response:Response,principal=current):
        ready(request);key,revision=key_revision(request)
        row=service.profile(principal,key,revision,body)
        response.headers['ETag']='"'+row['revision']+'"'
        return system_result(request,principal,key,row)

    @app.get('/v1/me/operations/{operation_id}',response_model=Envelope[dict])
    def system_operation(operation_id:UUID,request:Request,principal=current):
        ready(request);return ok(request,service.system_operation(principal,str(operation_id)))

    @app.get('/v1/employees',response_model=Envelope[dict])
    def employees(request:Request,principal=admin,limit:limit_type=50,offset:offset_type=0):
        ready(request);return ok(request,service.list('employee',limit=limit,offset=offset))

    @app.post('/v1/employees',response_model=Envelope[dict],status_code=201)
    def employee_create(body:EmployeeWrite,request:Request,response:Response,principal=admin):
        ready(request);key,_=key_revision(request,needs_revision=False)
        if set(body.countries)-set(principal.countries): raise ApiError('scope_forbidden',403)
        return result(request,response,service.employee_write(principal,key,body))

    @app.get('/v1/employees/{id}',response_model=Envelope[dict])
    def employee_detail(id:UUID,request:Request,response:Response,principal=admin):
        ready(request);row=service.get(str(id))
        if row['kind']!='employee': raise ApiError('not_found',404)
        return result(request,response,row)

    @app.put('/v1/employees/{id}',response_model=Envelope[dict])
    def employee_update(id:UUID,body:EmployeeWrite,request:Request,response:Response,principal=admin):
        ready(request);key,revision=key_revision(request)
        if set(body.countries)-set(principal.countries): raise ApiError('scope_forbidden',403)
        return result(request,response,service.employee_write(principal,key,body,str(id),revision))

    @app.get('/v1/roles',response_model=Envelope[dict])
    def roles(request:Request,principal=admin):
        from .auth import PERMISSIONS
        return ok(request,{role:sorted(values) for role,values in PERMISSIONS.items()})

    @app.post('/v1/employees/{id}/sessions/revoke',response_model=Envelope[dict])
    def employee_revoke(id:UUID,body:EmptyBody,request:Request,principal=admin):
        ready(request);key,revision=key_revision(request)
        return ok(request,service.revoke_employee_sessions(principal,key,revision,str(id)))

    @app.get('/v1/employees/{id}/history',response_model=Envelope[dict])
    def employee_history(id:UUID,request:Request,principal=admin,limit:limit_type=50,offset:offset_type=0):
        ready(request)
        if service.get(str(id))['kind']!='employee': raise ApiError('not_found',404)
        return ok(request,service.audit(target=str(id),limit=limit,offset=offset))

    @app.get('/v1/configuration-schema',response_model=Envelope[dict])
    def config_schema(request:Request,principal=admin):
        from ..management.contracts import CONFIG_MODELS
        ready(request);return ok(request,{k:v.model_json_schema() for k,v in CONFIG_MODELS.items()})

    @app.post('/v1/configurations',response_model=Envelope[dict],status_code=201)
    def config_create(body:ConfigurationWrite,request:Request,response:Response,principal=admin):
        ready(request);key,_=key_revision(request,needs_revision=False)
        return result(request,response,service.configuration(principal,key,[body]))

    @app.post('/v1/configurations/batch',response_model=Envelope[dict],status_code=201)
    def config_batch(body:ConfigurationBatch,request:Request,response:Response,principal=admin):
        ready(request);key,_=key_revision(request,needs_revision=False)
        return result(request,response,service.configuration(principal,key,body.items))

    @app.get('/v1/configurations',response_model=Envelope[dict])
    def configs(request:Request,principal=admin,
            kind:Literal['country','region','industry','keyword','search_rule','provider','execution_policy']='country',
            limit:limit_type=50,offset:offset_type=0):
        ready(request);return ok(request,service.list('configuration:'+kind,limit=limit,offset=offset))

    @app.get('/v1/configurations/operations/{operation_id}',response_model=Envelope[dict])
    def config_operation(operation_id:UUID,request:Request,principal=admin):
        ready(request);return ok(request,service.configuration_operation(principal,str(operation_id)))

    @app.get('/v1/configurations/{id}',response_model=Envelope[dict])
    def config_detail(id:UUID,request:Request,response:Response,principal=admin):
        ready(request);row=service.get(str(id))
        if not row['kind'].startswith('configuration:'): raise ApiError('not_found',404)
        return result(request,response,row)

    @app.put('/v1/configurations/{id}',response_model=Envelope[dict])
    def config_update(id:UUID,body:ConfigurationWrite,request:Request,response:Response,principal=admin):
        ready(request);key,revision=key_revision(request)
        return result(request,response,service.configuration(principal,key,[body],str(id),revision))

    @app.get('/v1/configurations/{id}/history',response_model=Envelope[dict])
    def config_history(id:UUID,request:Request,principal=admin,limit:limit_type=50,offset:offset_type=0):
        ready(request)
        if not service.get(str(id))['kind'].startswith('configuration:'): raise ApiError('not_found',404)
        return ok(request,service.audit(target=str(id),limit=limit,offset=offset))

    @app.get('/v1/configurations/{id}/activation',response_model=Envelope[dict])
    def config_activation(id:UUID,request:Request,principal=admin):
        ready(request);row=service.get(str(id))
        if not row['kind'].startswith('configuration:'): raise ApiError('not_found',404)
        publications=[]
        if app.state.publication is not None:
            for publication in service.list('publication',limit=100)['items']:
                value=publication['value']
                if value['status']=='published' and any(ref['id']==str(id) and ref['revision']==row['revision']
                        for ref in value['snapshot']['configurations']):
                    publications.append(dict(publication_id=publication['id'],snapshot_hash=value['snapshot_hash'],worker_plan_id=value['worker_plan_id']))
        return ok(request,dict(id=row['id'],saved_revision=row['revision'],effective=False,
            published_snapshots=publications,isolated_publication_available=app.state.publication is not None,
            real_network_enabled=False,standing_authorizations_modified=False,
            blocked_reasons=([] if app.state.publication is not None else ['configuration_publish_not_enabled'])+['source_authorization_required',
                'runtime_scope_and_budget_validation_required']))

    @app.post('/v1/authorization-requests',response_model=Envelope[dict],status_code=201)
    def approval_create(body:AuthorizationRequest,request:Request,response:Response,principal=research):
        ready(request);key,_=key_revision(request,needs_revision=False)
        return result(request,response,service.request_authorization(principal,key,body))

    @app.get('/v1/authorization-requests',response_model=Envelope[dict])
    def approvals(request:Request,principal=research,limit:limit_type=50,offset:offset_type=0):
        ready(request);page=service.list('authorization_request',
            owner=None if principal.role=='admin' else principal.employee_id,limit=limit,offset=offset)
        items=[row for row in page['items'] if row['value']['request']['scope']['country_code'] in principal.countries]
        if len(items)!=len(page['items']):page.update(total=None,partial=True)
        return ok(request,dict(page,items=items))

    @app.get('/v1/authorization-requests/{id}',response_model=Envelope[dict])
    def approval_detail(id:UUID,request:Request,response:Response,principal=research):
        ready(request);return result(request,response,owned_request(principal,id))

    @app.post('/v1/authorization-requests/{id}/decision',response_model=Envelope[dict])
    def approval_decision(id:UUID,body:ApprovalDecision,request:Request,response:Response,principal=admin):
        ready(request);owned_request(principal,id);key,revision=key_revision(request)
        if body.action=='revoke' and app.state.publication is not None:
            value=app.state.publication.revoke_request(principal,key,str(id),revision,body)
        else: value=service.decision(principal,key,revision,str(id),body)
        return result(request,response,value)

    @app.get('/v1/authorization-requests/{id}/history',response_model=Envelope[dict])
    def approval_history(id:UUID,request:Request,principal=research,limit:limit_type=50,offset:offset_type=0):
        ready(request);owned_request(principal,id)
        return ok(request,service.audit(target=str(id),limit=limit,offset=offset))

    @app.get('/v1/authorizations',response_model=Envelope[dict])
    def effective_authorizations(request:Request,principal=admin,limit:limit_type=50,offset:offset_type=0):
        from datetime import datetime, timezone
        ready(request);now=datetime.now(timezone.utc)
        # Return the authority's records, not business approvals as usable grants.
        values=app.state.worker.authorizations(limit=limit,offset=offset)
        items=[dict(v,effective=not v['revoked'] and datetime.fromisoformat(v['valid_from'])<=now<datetime.fromisoformat(v['valid_until'])) for v in values]
        return ok(request,dict(items=items,total=None,limit=limit,offset=offset,
            next_offset=offset+limit if len(values)==limit else None,partial=False,
            real_network_enabled=False,authority='lead-worker.v1'))

    @app.post('/v1/exports',response_model=Envelope[dict],status_code=202)
    def export_create(body:ExportRequest,request:Request,response:Response,principal=current):
        ready(request);key,_=key_revision(request,needs_revision=False)
        return result(request,response,service.export(principal,key,body,app.state.leads))

    @app.get('/v1/exports',response_model=Envelope[dict])
    def exports(request:Request,principal=current,limit:limit_type=50,offset:offset_type=0):
        ready(request);return ok(request,service.list('export',owner=principal.employee_id,limit=limit,offset=offset))

    @app.get('/v1/exports/capabilities',response_model=Envelope[dict])
    def export_capabilities(request:Request,principal=current):
        ready(request)
        return ok(request,dict(review=principal.role in {'admin','researcher'},sales=principal.role in {'admin','sales'},
            countries=principal.countries,providers=['sg_acra'],max_records=100,
            fields=['candidate_id','company_name','country_code','review_status','production_confirmation','sales_approval',
                'source_provider','source_version','source_url','source_license','attribution'],
            blocked_fields=['registration','address','geometry','website','phone','email'],
            usage='internal_review_only; Sales requires independent qualification and source rights'))

    @app.get('/v1/exports/history',response_model=Envelope[dict])
    def export_history(request:Request,principal=current,limit:limit_type=50,offset:offset_type=0):
        ready(request);return ok(request,service.export_history(principal,limit=limit,offset=offset))

    @app.get('/v1/exports/operations/{operation_id}',response_model=Envelope[dict])
    def export_operation(operation_id:str,request:Request,principal=current):
        ready(request);return ok(request,service.export_operation(principal,operation_id))

    @app.get('/v1/exports/{id}',response_model=Envelope[dict])
    def export_detail(id:UUID,request:Request,response:Response,principal=current):
        ready(request);return result(request,response,service.owned(principal,str(id),'export'))

    @app.get('/v1/exports/{id}/history',response_model=Envelope[dict])
    def export_audit(id:UUID,request:Request,principal=current,limit:limit_type=50,offset:offset_type=0):
        ready(request);service.owned(principal,str(id),'export')
        return ok(request,service.audit(target=str(id),limit=limit,offset=offset))

    @app.get('/v1/exports/{id}/download')
    def export_download(id:UUID,request:Request,principal=current):
        ready(request);key=request.headers.get('idempotency-key')
        content=service.download(principal,str(id),app.state.leads,operation_key=key)
        return Response(content,media_type='text/csv; charset=utf-8',headers={
            'Content-Disposition':'attachment; filename="lead-export-'+str(id)+'.csv"',
            'X-Content-SHA256':__import__('hashlib').sha256(content).hexdigest(),'X-Export-Id':str(id)})

    @app.get('/v1/notifications',response_model=Envelope[dict])
    def notifications(request:Request,principal=current,limit:limit_type=50,offset:offset_type=0):
        ready(request);return ok(request,service.list('notification',owner=principal.employee_id,limit=limit,offset=offset))

    @app.post('/v1/notifications/{id}/read',response_model=Envelope[dict])
    def notification_read(id:UUID,body:EmptyBody,request:Request,response:Response,principal=current):
        ready(request);service.owned(principal,str(id),'notification');key,revision=key_revision(request)
        row=service.read_notification(principal,key,revision,str(id))
        response.headers['ETag']='"'+row['revision']+'"'
        return system_result(request,principal,key,row)

    @app.get('/v1/audit',response_model=Envelope[dict])
    def audit(request:Request,principal=admin,limit:limit_type=50,offset:offset_type=0):
        ready(request);return ok(request,service.audit(limit=limit,offset=offset))
