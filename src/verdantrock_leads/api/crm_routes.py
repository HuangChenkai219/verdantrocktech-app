"""Typed HTTP transport for the independent CRM application package."""
import json
from uuid import UUID
from typing import Literal
from fastapi import Depends, Query, Request, Response
from verdantrock_crm.models import CustomerBatch,CustomerWrite, FollowupWrite, FollowupChange, OpportunityWrite, ExportWrite, LeadKey, LeadLinkPreview, LeadLinkWrite, UnlinkWrite
from .auth import ApiError
from .contracts import Envelope


CRM_ACTIONS = frozenset({'customer_batch','create_customer','update_customer','create_followup','change_followup','create_opportunity',
                         'update_opportunity','create_export','save_export','lead_preview','link_lead','unlink'})


def install(app, *, require, ok, key_revision, write_actions=CRM_ACTIONS):
    current=Depends(require('read'))

    def action(name):
        if name not in write_actions:
            raise ApiError('crm_action_forbidden',403)

    def invoke(name,*args,**kwargs):
        service=getattr(app.state,'crm',None)
        if service is None:raise ApiError('crm_unconfigured',503)
        try:
            result=getattr(service,name)(*args,**kwargs)
            if not isinstance(result,bytes) and len(json.dumps(result,ensure_ascii=False,separators=(',',':')).encode('utf-8'))>448*1024:raise ValueError('response_scope_too_large')
            return result
        except ValueError as error:
            code=str(error)
            if code=='not_found':status=404
            elif code=='revision_conflict':status=409
            elif code in {'idempotency_conflict','lead_already_linked','customer_recycled','link_inactive','terminal_stage','duplicate_customer',
                          'identity_conflict','same_name_review','terminal_plan','site_has_history'}:status=409
            elif code.endswith('_unavailable'):status=503
            elif 'forbidden' in code or 'rights' in code or code=='source_ineligible':status=403
            else:status=422
            raise ApiError(code,status) from error

    def result(request,response,row):
        reply=ok(request,row)
        # DEV_LOCAL supplies an already-constructed JSONResponse.
        target=reply if isinstance(reply,Response) else response
        if row and 'revision' in row:target.headers['ETag']='"'+row['revision']+'"'
        if isinstance(reply,Response) and request.scope['route'].status_code:
            reply.status_code=request.scope['route'].status_code
        return reply

    @app.get('/v1/crm/schema',response_model=Envelope[dict])
    def schema(request:Request,principal=current):
        invoke('_role',principal)
        actions = CRM_ACTIONS.intersection(write_actions) if principal.role in {'admin','sales'} else set()
        if principal.role!='admin':actions=actions-{'customer_batch'}
        return ok(request,dict(
            models={model.__name__:model.model_json_schema() for model in
                    [CustomerWrite,FollowupWrite,FollowupChange,OpportunityWrite,ExportWrite,LeadLinkPreview,LeadLinkWrite,UnlinkWrite]},
            countries=principal.countries,actions=sorted(actions),
            regional_preview=getattr(app.state.crm,'regional_preview',False),
            stages=['prospecting','qualified','proposal','negotiation','won','lost'],disabled=['attachments','sync']))

    @app.get('/v1/crm/employees',response_model=Envelope[dict])
    def employees(request:Request,principal=current):return ok(request,invoke('employees',principal))

    @app.get('/v1/crm/customers',response_model=Envelope[dict])
    def customers(request:Request,country_code:str=Query(pattern=r'^(?:[A-Z]{2}|ALL)$'),text:str=Query(default='',max_length=300),industry:str|None=Query(default=None,max_length=150),status:Literal['prospect','active','inactive']|None=None,owner_id:UUID|None=None,offset:int=Query(default=0,ge=0,le=10000),limit:int=Query(default=50,ge=1,le=100),principal=current):
        return ok(request,invoke('customers',principal,country_code=country_code,text=text,industry=industry,status=status,owner_id=owner_id,offset=offset,limit=limit))

    @app.post('/v1/crm/customers',response_model=Envelope[dict],status_code=201)
    def customer_create(body:CustomerWrite,request:Request,response:Response,principal=current):
        action('create_customer')
        key,_=key_revision(request,needs_revision=False)
        return result(request,response,invoke('write_customer',principal,key,body))

    @app.get('/v1/crm/recycle-bin',response_model=Envelope[dict])
    def recycle_bin(request:Request,country_code:str=Query(pattern=r'^(?:[A-Z]{2}|ALL)$'),
                    text:str=Query(default='',max_length=200),offset:int=Query(default=0,ge=0,le=10000),
                    limit:int=Query(default=50,ge=1,le=100),principal=current):
        action('customer_batch')
        return ok(request,invoke('recycle_bin',principal,country_code=country_code,text=text,offset=offset,limit=limit))

    @app.post('/v1/crm/customer-batches',response_model=Envelope[dict])
    def customer_batch(body:CustomerBatch,request:Request,response:Response,principal=current):
        action('customer_batch')
        key,_=key_revision(request,needs_revision=False)
        return result(request,response,invoke('customer_batch',principal,key,body))

    @app.get('/v1/crm/customers/{id}',response_model=Envelope[dict])
    def customer_detail(id:UUID,request:Request,response:Response,principal=current):return result(request,response,invoke('get_customer',principal,str(id)))

    @app.put('/v1/crm/customers/{id}',response_model=Envelope[dict])
    def customer_update(id:UUID,body:CustomerWrite,request:Request,response:Response,principal=current):
        action('update_customer')
        key,revision=key_revision(request)
        return result(request,response,invoke('write_customer',principal,key,body,str(id),revision))

    @app.get('/v1/crm/customers/{id}/history',response_model=Envelope[dict])
    def customer_history(id:UUID,request:Request,offset:int=Query(default=0,ge=0,le=10000),limit:int=Query(default=50,ge=1,le=100),principal=current):
        invoke('get_customer',principal,str(id))
        return ok(request,invoke('history',principal,str(id),offset,limit))

    @app.get('/v1/crm/followups',response_model=Envelope[dict])
    def followups(request:Request,country_code:str=Query(pattern=r'^[A-Z]{2}$'),customer_id:UUID|None=None,offset:int=Query(default=0,ge=0,le=10000),limit:int=Query(default=50,ge=1,le=100),principal=current):
        return ok(request,invoke('followups',principal,country_code=country_code,customer_id=customer_id,offset=offset,limit=limit))

    @app.post('/v1/crm/followups',response_model=Envelope[dict],status_code=201)
    def followup_create(body:FollowupWrite,request:Request,response:Response,principal=current):
        action('create_followup')
        key,_=key_revision(request,needs_revision=False)
        return result(request,response,invoke('write_followup',principal,key,body))

    @app.post('/v1/crm/followups/{id}/change',response_model=Envelope[dict],status_code=201)
    def followup_change(id:UUID,body:FollowupChange,request:Request,response:Response,principal=current):
        action('change_followup')
        key,revision=key_revision(request)
        return result(request,response,invoke('change_followup',principal,key,str(id),revision,body))

    @app.get('/v1/crm/agenda',response_model=Envelope[dict])
    def agenda(request:Request,country_code:str|None=Query(None,pattern=r'^[A-Z]{2}$'),
               bucket:Literal['history','pending','today','upcoming','overdue','due']='pending',
               customer_id:UUID|None=None,site_id:UUID|None=None,
               offset:int=Query(default=0,ge=0,le=2147483647),limit:int=Query(default=50,ge=1,le=100),principal=current):
        return ok(request,invoke('agenda',principal,country_code=country_code,customer_id=customer_id,
                                 site_id=site_id,bucket=bucket,offset=offset,limit=limit))

    @app.get('/v1/crm/opportunities',response_model=Envelope[dict])
    def opportunities(request:Request,country_code:str=Query(pattern=r'^[A-Z]{2}$'),customer_id:UUID|None=None,offset:int=Query(default=0,ge=0,le=10000),limit:int=Query(default=50,ge=1,le=100),principal=current):
        return ok(request,invoke('opportunities',principal,country_code=country_code,customer_id=customer_id,offset=offset,limit=limit))

    @app.post('/v1/crm/opportunities',response_model=Envelope[dict],status_code=201)
    def opportunity_create(body:OpportunityWrite,request:Request,response:Response,principal=current):
        key,_=key_revision(request,needs_revision=False)
        return result(request,response,invoke('write_opportunity',principal,key,body))

    @app.get('/v1/crm/opportunities/{id}',response_model=Envelope[dict])
    def opportunity_detail(id:UUID,request:Request,response:Response,principal=current):return result(request,response,invoke('get_opportunity',principal,str(id)))

    @app.put('/v1/crm/opportunities/{id}',response_model=Envelope[dict])
    def opportunity_update(id:UUID,body:OpportunityWrite,request:Request,response:Response,principal=current):
        key,revision=key_revision(request)
        return result(request,response,invoke('write_opportunity',principal,key,body,str(id),revision))

    @app.get('/v1/crm/opportunities/{id}/history',response_model=Envelope[dict])
    def opportunity_history(id:UUID,request:Request,offset:int=Query(default=0,ge=0,le=10000),limit:int=Query(default=50,ge=1,le=100),principal=current):
        invoke('get_opportunity',principal,str(id))
        return ok(request,invoke('history',principal,str(id),offset,limit))

    @app.get('/v1/crm/stats',response_model=Envelope[dict])
    def stats(request:Request,country_code:str=Query(pattern=r'^[A-Z]{2}$'),principal=current):return ok(request,invoke('stats',principal,country_code))

    @app.get('/v1/crm/exports',response_model=Envelope[dict])
    def exports(request:Request,country_code:str=Query(pattern=r'^[A-Z]{2}$'),offset:int=Query(default=0,ge=0,le=10000),limit:int=Query(default=50,ge=1,le=100),principal=current):
        return ok(request,invoke('exports',principal,country_code=country_code,offset=offset,limit=limit))

    @app.post('/v1/crm/exports',response_model=Envelope[dict],status_code=201)
    def export_create(body:ExportWrite,request:Request,response:Response,principal=current):
        key,_=key_revision(request,needs_revision=False)
        return result(request,response,invoke('create_export',principal,key,body))

    @app.get('/v1/crm/exports/{id}',response_model=Envelope[dict])
    def export_detail(id:UUID,request:Request,response:Response,principal=current):return result(request,response,invoke('get_export',principal,str(id)))

    @app.get('/v1/crm/exports/{id}/history',response_model=Envelope[dict])
    def export_history(id:UUID,request:Request,offset:int=Query(default=0,ge=0,le=10000),limit:int=Query(default=50,ge=1,le=100),principal=current):
        invoke('get_export',principal,str(id))
        return ok(request,invoke('history',principal,str(id),offset,limit))

    @app.get('/v1/crm/exports/{id}/download')
    def export_download(id:UUID,request:Request,principal=current):
        # Download is a GET but records an audit event and a receipt.
        if 'save_export' not in write_actions:
            raise ApiError('crm_export_forbidden',403)
        key,_=key_revision(request,needs_revision=False)
        row=invoke('get_export',principal,str(id));content=invoke('download_export',principal,str(id),key)
        return Response(content,media_type='text/csv; charset=utf-8',headers={'Content-Disposition':f'attachment; filename="crm-{id}.csv"','X-Export-Id':str(id),'X-Content-SHA256':row['value']['sha256'],'X-Operation-Id':key})

    @app.get('/v1/crm/operations/{operation_id}',response_model=Envelope[dict])
    def operation(operation_id:UUID,request:Request,principal=current):
        row=invoke('operation',principal,str(operation_id))
        if row is None:raise ApiError('not_found',404)
        return ok(request,row)

    @app.post('/v1/crm/lead-links/preview',response_model=Envelope[dict])
    def preview(body:LeadLinkPreview,request:Request,principal=current):
        action('lead_preview')
        return ok(request,invoke('preview_link',principal,body))

    @app.post('/v1/crm/lead-links',response_model=Envelope[dict],status_code=201)
    def link_create(body:LeadLinkWrite,request:Request,response:Response,principal=current):
        action('link_lead')
        if request.headers.get('if-match','').strip('\"')!='0':raise ApiError('initial_revision_required',428)
        key,_=key_revision(request,needs_revision=False)
        return result(request,response,invoke('link',principal,key,body))

    @app.get('/v1/crm/lead-links/status',response_model=Envelope[dict])
    def active_links(request:Request,principal=current):
        return ok(request,invoke('active_links',principal))

    @app.get('/v1/crm/lead-links',response_model=Envelope[dict])
    def links(request:Request,lead_id:LeadKey|None=None,customer_id:UUID|None=None,offset:int=Query(default=0,ge=0,le=10000),limit:int=Query(default=50,ge=1,le=100),principal=current):
        return ok(request,invoke('links',principal,lead_id=lead_id,customer_id=customer_id,offset=offset,limit=limit))

    @app.post('/v1/crm/lead-links/{id}/unlink',response_model=Envelope[dict])
    def unlink(id:UUID,body:UnlinkWrite,request:Request,response:Response,principal=current):
        key,revision=key_revision(request)
        action('unlink')
        return result(request,response,invoke('unlink',principal,key,str(id),revision,body))
