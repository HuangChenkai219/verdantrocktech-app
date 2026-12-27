"""Owner-only views over the existing local collection history, receipts and ledger.

Keep runs, requests and events distinct. The projection never submits work or
infers an admission from a request. No raw source responses or queries leave it.
"""
import json
import re
import sqlite3
from typing import Literal
from uuid import UUID

from fastapi import Depends,Query,Request
from dev_collection_home import activity_key
from verdantrock_leads.api.auth import ApiError
from verdantrock_leads.worker.contracts import WorkerError

REGIONS={'cn_gd_six':'cn','cn_gd_readymix':'cn','vn_materials':'vn','vn_yellowpages':'vn',
         'vn_provincial':'vn','myhijau':'my','cidb':'my','cream':'my'}
SINGAPORE={'sg_bca','sg_acra','overture','osm'}
TOOLS={'local_enterprise_map','manual_map_links_manual','manual_map_links_google',
       'map02_trial_geoapify','map02_trial_tianditu','map02_trial_sfmap'}
COUNTERS=('added','enriched','existing','requests','failures','cached','visited','records','targets',
          'entries','pending','review','excluded','duplicates','remaining','held','writes','matched',
          'failed_pages','pending_pages','notices','online_pages','indexed_pages')
# These admin actions have their own audit provenance. Do not return the audit
# payloads, entity/employee identifiers or arbitrary action/reason strings.
ACTIONS={
    'formal_lead_admitted':'admission','formal_lead_batch_admitted':'admission',
    'formal_lead_profile_destination_reviewed':'review','formal_lead_destination_reviewed':'review',
    'sg_bca_retain_evidence':'sg_bca','sg_bca_save_options':'sg_bca',
    'acra_standing_worker_dispatch':'sg_acra','acra_collection_attended_batch':'sg_acra',
    'acra_collection_close_unresolved':'sg_acra','acra_wide_close_unresolved':'sg_acra',
    'sg_overture_batch_child':'overture','sg_overture_footer_close_unresolved':'overture',
    'acra_c_metadata_discovery':'sg_acra','acra_c_observed_execute_once':'sg_acra',
    'acra_c_pinned_download':'sg_acra','acra_standing_schedule_configuration':'sg_acra',
    'acra_wide_campaign_background_configure':'sg_acra','configuration_write':'configuration',
}
CHANGES={
    'baidu_map_qr_v1':('baidu_map_qr','navigation'),'manual_map_links_v1':('manual_map_links','navigation'),
    'acra_c_rights_revision':('sg_acra','rights'),'acra_c_metadata_grant':('sg_acra','metadata'),
    'acra_c_pilot_decision':('sg_acra','pilot'),'acra_c_observed_execution_grant':('sg_acra','once'),
    'acra_c_pinned_download_grant':('sg_acra','download'),'acra_identity_execution_decision':('sg_acra','identity'),
    'acra_wide_projection_decision':('sg_acra','projection'),'sg_bca_lookup_decision':('sg_bca','lookup'),
    'sg_overture_range_decision':('overture','range'),'sg_overture_batch_decision':('overture','batch'),
    'sg_osm_bbbike_contacts_once':('osm','contact'),'sg_osm_geofabrik_once':('osm','download'),
    'first_party_website_sample_review':('website','website'),'sg_contact_mail_once':('website','contact'),
    'sg_contacts_footer_once':('website','footer'),
    'sg_bca_task_options':('sg_bca','options'),'acra_standing_schedule_revision':('sg_acra','schedule'),
    'acra_standing_execution_revision':('sg_acra','grant'),'acra_wide_campaign_revision':('sg_acra','wide'),
    'acra_wide_campaign_background':('sg_acra','background'),'acra_collection_quota_policy':('sg_acra','quota'),
    'dev_bca_contact_revision':('sg_bca','contact'),'dev_bca_lead_revision':('sg_bca','directory'),
    'sg_bca_scale_revision':('sg_bca','scale'),'sg_multisource_revision':('sg_bca','query'),
    'sg_bca_formal_scope':('sg_bca','admission_scope'),'dev_local_standing_revision':('osm','grant'),
    'myhijau_standing_v1':('myhijau','grant'),'myhijau_daily_supplement_v1':('myhijau','quota'),
    'cidb_my_standing_v1':('cidb','grant'),'my_cream_standing_v1':('cream','grant'),
    'vn_materials_standing_v1':('vn_materials','grant'),'vn_yellowpages_standing_v1':('vn_yellowpages','grant'),
    'vn_provincial_standing_v1':('vn_provincial','grant'),'cn_gd_six_standing_v1':('cn_gd_six','grant'),
    'cn_gd_readymix_standing_v1':('cn_gd_readymix','grant'),
    'cn_gd_six_history_v1':('cn_gd_six','supplement'),
    'cn_gd_publication_addresses_v1':('cn_gd_readymix','supplement')
}
MANUAL='lead_collection_outcome_'
PROVIDERS={'materials':'vn_materials','yellow':'vn_yellowpages','provincial':'vn_provincial','bca':'sg_bca','query':'sg_bca','cn':'cn_gd_six','vn':'vn_materials',
           'myhijau':'myhijau','cream':'cream','cidb':'cidb'}
PAGE=500


def regional_scope(directories,actor):
    allowed=set()
    for name,directory in directories.items():
        if name not in REGIONS:continue
        try:
            _,owner=directory.authorize()
        except WorkerError as e:
            if e.code not in ('authorization_missing','authorization_expired','authorization_revoked',
                              'authorization_scope','source_rights'):raise
            continue
        if owner.employee_id==actor.employee_id:allowed.add(name)
    return allowed


def uid(value):
    try:return value if isinstance(value,str) and str(UUID(value))==value else None
    except ValueError:return None


def number(value):
    return type(value) is int and 0<=value<2**53


def code(value):
    return value if isinstance(value,str) and re.fullmatch('[a-z][a-z0-9_]{0,70}',value) else 'unknown'


def manual_details(snapshot):
    result=snapshot.get('result') or {}
    fields={k:result[k] for k in COUNTERS if number(result.get(k))}
    if number(snapshot.get('rows')):fields['processed']=snapshot['rows']
    if snapshot.get('error'):fields['error']=code(snapshot['error'])
    if result.get('preview') is True or result.get('cache_only') is True:fields['preview']=True
    if (result.get('partial') is True or result.get('failures') or result.get('failed_pages')
            or result.get('pending_pages') or (result.get('yellow') or {}).get('denied')):
        fields['partial']=True
    if uid(result.get('id')):fields['receipt']=result['id']
    return fields


def remember(ops,task,snapshot):
    """Archive a minimal terminal event, including cache-only and stopped runs."""
    key=uid(snapshot.get('operation_id'))
    if not key or snapshot.get('synthetic') or task not in PROVIDERS:return
    with ops.owner.service.connect(True) as db:
        employee=ops.verify(db)
        if not employee:return
        action=MANUAL+task
        if db.execute('SELECT 1 FROM audit WHERE actor=? AND action=? AND target=?',
                      (employee['id'],action,key)).fetchone():return
        ops.owner.service._audit(db,employee['id'],key,action,snapshot['state'],manual_details(snapshot))


def source(provider,operation):
    if provider in REGIONS or provider=='sg_bca':
        return activity_key(provider,operation or '')
    return {'sg_acra':'sg_acra','overture':'overture','osm':'osm'}.get(provider,provider)


def receipt_rows(db,actor,allowed):
    if not allowed:return
    actions={p+'_formal_admit':p for p in allowed}
    for a in db.execute("""SELECT a.action,a.target,a.at,a.result,c.result AS receipt
            FROM audit a LEFT JOIN commands c ON c.actor=a.actor AND c.operation_id=a.target
            WHERE a.actor=? AND a.action IN (SELECT value FROM json_each(?)) ORDER BY a.id""",
            (actor.employee_id,json.dumps(sorted(actions)))):
        provider=actions[a['action']]
        result=json.loads(a['receipt'] or '{}')
        confirmed=a['result']=='success' and result.get('id')==a['target']
        detail=manual_details({'result':result}) if confirmed else {}
        detail.pop('receipt',None)
        yield dict(kind='receipt',id=a['target'],at=a['at'],country=REGIONS[provider],provider=provider,
                   status=('partial' if detail.get('partial') else 'completed') if confirmed else 'unconfirmed',
                   trigger='maintenance' if result.get('maintenance') else 'manual',**detail)


def changes(db,actor,allowed):
    for o in db.execute("""SELECT id,kind,created_at,value FROM objects WHERE owner=?
            AND kind IN (SELECT value FROM json_each(?))""",(actor.employee_id,json.dumps(sorted(CHANGES)))):
        provider,action=CHANGES[o['kind']]
        if provider in REGIONS and provider not in allowed:continue
        if action=='navigation':
            if provider=='baidu_map_qr' and not any(REGIONS.get(k)=='cn' for k in allowed):continue
        elif provider not in REGIONS and 'SG' not in actor.countries:continue
        val=json.loads(o['value'])
        item=dict(kind='change',id=o['id'],at=o['created_at'],country=REGIONS.get(provider,'sg'),
                  provider=provider,action=action,status='recorded')
        if action=='navigation':
            item.update(country='cn' if provider=='baidu_map_qr' else '',tool=True)
            if provider=='manual_map_links' and val.get('profile')=='google':
                item['provider']='manual_map_links_google'
        if isinstance(val.get('shard'),str) and re.fullmatch('[A-Z]|Others',val['shard']):
            item['shard']=val['shard']
        for field in ('product_daily_requests','daily_requests','daily','maximum'):
            if number(val.get(field)):
                item['quota']=val[field]
                break
        for field in ('valid_until','review_expires_at','expires'):
            until=val.get(field)
            if isinstance(until,str) and re.fullmatch(r'\d{4}-\d\d-\d\dT[0-9.:+Z-]+',until):
                item['until']=until
                break
        if number(val.get('retention_days')):item['retention_days']=val['retention_days']
        if action=='schedule':
            cfg=val.get('settings') or {}
            if type(cfg.get('enabled')) is bool:item['enabled']=cfg['enabled']
            item['joint']=cfg.get('joint_overture') is True
            item['times']=[t for t in cfg.get('local_times') or [cfg.get('local_time')]
                           if isinstance(t,str) and re.fullmatch(r'[0-2]\d:[0-5]\d',t)]
            if cfg.get('timezone') in ('Asia/Singapore','Asia/Shanghai','UTC'):item['zone']=cfg['timezone']
        if action=='options':
            item['cache_only']=val.get('cache_only') is True
            item['workheads']=[t for t in val.get('workheads',[]) if t in ('SY01B','CR10A','SB(PC)','SY01C')]
        yield item


def read_records(worker,db,actor,allowed,section):
    if actor.role!='admin':raise ApiError('scope_forbidden',403)
    if section=='changes':return list(changes(db,actor,allowed))
    if section not in ('runs','requests','events'):raise ApiError('invalid_input',422)
    sg='SG' in actor.countries
    rows=[]
    selected={}
    for run in worker.execute("""SELECT id,plan_id,status,trigger_kind,created_at,started_at,ended_at,
            json_extract(spec_json,'$.provider') AS provider,json_extract(spec_json,'$.scope.country_code') AS cc,
            json_extract(spec_json,'$.handler') AS handler,error_code,external_pending,
            json_extract(receipt_json,'$.processed_records') AS processed,
            json_extract(receipt_json,'$.actual_requests') AS requests,
            json_extract(receipt_json,'$.synthetic') AS synthetic FROM worker_runs
            WHERE json_extract(spec_json,'$.scope.country_code') IN (SELECT value FROM json_each(?))""",
            (json.dumps(list(actor.countries)),)):
        provider=code(run['provider'])
        item=dict(kind='run',id=run['id'],plan=run['plan_id'],provider=provider,country=run['cc'].lower(),
                  status=code(run['status']),trigger=code(run['trigger_kind']),at=run['created_at'],
                  started=run['started_at'],ended=run['ended_at'],pending_external=bool(run['external_pending']),
                  synthetic=bool(run['synthetic'] or provider=='fixture' or run['handler']=='offline_fixture'))
        if run['error_code'] and run['error_code']!=run['status']:item['error']=code(run['error_code'])
        for k in ('processed','requests'):
            if number(run[k]):item[k]=run[k]
        selected[item['id']]=item
    if section=='runs':
        rows.extend(selected.values())
        admitted=list(receipt_rows(db,actor,allowed))
        rows.extend(admitted)
        covered={(r['provider'],r['id']) for r in admitted}
    if section=='requests':
        # Receipt metadata is joined by source, execution and usage, never by timestamp.
        responses={}
        interrupted={}
        if allowed:
            for kind,raw in db.execute("""SELECT kind,value FROM objects WHERE owner=?
                    AND kind IN (SELECT value FROM json_each(?))
                    AND json_extract(value,'$.rejection.stage')='transport'""",
                    (actor.employee_id,json.dumps([p+'_reject' for p in sorted(allowed)]))):
                info=json.loads(raw)
                stage=info['rejection']['code']
                if stage not in REFRESH_STAGES:continue
                key=(kind[:-7],info.get('run'),str(info.get('usage')))
                interrupted[key]=stage
                proof=info.get('fingerprint') or {}
                if (stage=='response_interrupted' and proof.get('body_state')=='incomplete'
                        and proof.get('execution_id')==key[1] and str(proof.get('usage_id'))==key[2]
                        and number(proof.get('http_status'))):
                    responses[key]=proof['http_status']
            for r in db.execute("""SELECT kind,json_extract(value,'$.execution_id') AS run,
                    json_extract(value,'$.usage_id') AS usage,json_extract(value,'$.http_status') AS http
                    FROM objects WHERE owner=? AND kind IN (SELECT value FROM json_each(?))""",
                    (actor.employee_id,json.dumps([p+'_receive' for p in sorted(allowed)]))):
                if number(r['http']):responses[(r['kind'][:-8],r['run'],str(r['usage']))]=r['http']
        for u in worker.execute("""SELECT u.id,u.provider,u.run_id,u.created_at,u.operation,u.status,u.cost_microusd,
                    w.id AS worker_id FROM provider_usage u LEFT JOIN worker_runs w ON u.run_id=w.id"""):
            provider=u['provider']
            parent=selected.get(u['run_id'])
            if u['worker_id'] and not parent:continue
            if provider in REGIONS and provider not in allowed:continue
            if not parent and provider not in allowed and not (sg and provider in TOOLS|{'sg_acra'}):continue
            # Tools are anonymous operational counters, not lead collection results.
            country=parent['country'] if parent else REGIONS.get(provider,'' if provider in TOOLS else 'sg')
            item=dict(kind='request',id=str(u['id']),at=u['created_at'],country=country,provider=code(provider),
                      source=source(code(provider),u['operation']),status=code(u['status'].lower()),
                      synthetic=bool(parent and parent['synthetic']),tool=provider in TOOLS)
            if parent:item['run']=parent['id'];item['plan']=parent['plan']
            if uid(u['run_id']) and provider in REGIONS:item['run']=u['run_id']
            if parent and parent['status']=='closed_unresolved':item['closed']=True
            key=(provider,u['run_id'],str(u['id']))
            if key in interrupted:item['stage']=interrupted[key]
            http=responses.get(key)
            if http:item['http']=http
            if number(u['cost_microusd']):item['cost']=u['cost_microusd']
            rows.append(item)
        return rows
    if section=='events':
        for e in worker.execute('SELECT id,run_id,created_at,code FROM worker_events'):
            run=selected.get(e['run_id'])
            if not run:continue
            rows.append(dict(kind='event',id=str(e['id']),run=run['id'],plan=run['plan'],provider=run['provider'],
                country=run['country'],at=e['created_at'],status=code(e['code']),synthetic=run['synthetic']))
    actions={p+suffix:p for p in allowed for suffix in ('_local','_linked_local','_reject','_receive')}
    if sg:actions.update(ACTIONS)
    for a in db.execute('SELECT id,action,target,at,result,detail FROM audit WHERE actor=?',(actor.employee_id,)):
        action=a['action']
        if action.startswith(MANUAL):
            task=action[len(MANUAL):]
            provider=PROVIDERS.get(task)
            if not provider or not ((sg and provider in SINGAPORE) or provider in allowed):continue
            info=json.loads(a['detail'] or '{}')
            values=manual_details(dict(state=a['result'],error=info.get('error'),rows=info.get('processed'),result=info))
            if section=='events':continue
            keys=('vn_materials','vn_yellowpages','vn_provincial') if task=='vn' else (provider,)
            if task=='vn' and not set(keys)<=allowed:continue
            if any((p,info.get('receipt')) in covered for p in keys):continue
            rows.append(dict(kind='manual',id=a['target'],at=a['at'],country=REGIONS.get(provider,'sg'),
                provider=provider,trigger='manual',source='sg_query' if task=='query' else None,
                status='partial' if info.get('partial') else code(a['result']),
                **values))
        elif section=='events' and action in actions:
            provider=actions[action]
            label=action[len(provider)+1:] if provider in REGIONS else action
            rows.append(dict(kind='audit',id=str(a['id']),at=a['at'],provider=provider,
                country=REGIONS.get(provider,'sg' if provider!='configuration' else ''),
                action=label,status=code(a['result'])))
    return rows


def record_page(records,offset):
    if type(offset) is not int or not 0<=offset<=len(records):raise ApiError('invalid_input',422)
    items=records[offset:offset+PAGE]
    return dict(items=items,offset=offset,total=len(records),
                next_offset=offset+PAGE if offset+PAGE<len(records) else None)


REFRESH_STAGES=frozenset({'reserved','send_intent','receiving','saving_receipt','settling',
    'before_send_failed','connect_failed','send_unknown','response_interrupted','receipt_failed',
    'settlement_failed','write_failed','write_unknown'})


def refresh_records(state,allowed,section,existing):
    """Read actual local check/configuration receipts; never infer runs from timestamps."""
    providers={'my':'cidb','cn':'cn_gd_readymix','vn':'vn_provincial'}
    out=[]
    if section=='changes':
        for item in state.get('configuration',[]):
            cc=item.get('cc')
            if cc and providers.get(cc) not in allowed:continue
            if not cc and not set(providers.values())<=allowed:continue
            if not uid(item.get('id')) or item.get('action') not in ('reserve','unreserve','settings'):continue
            out.append(dict(kind='change',id=item['id'],country=cc or '',provider=providers.get(cc,'lead_refresh'),
                at=item['at'],status='recorded',action=item['action'],until=item.get('until'),
                enabled=item.get('enabled'),hours=item.get('hours'),days=item.get('days')))
    elif section=='events':
        for check in state.get('checks',[]):
            markets=check['markets']
            if not markets or not uid(check.get('id')) or any(providers.get(cc) not in allowed for cc in markets):continue
            out.append(dict(kind='event',id=check['id'],at=check['at'],provider='lead_refresh',
                country=markets[0] if len(markets)==1 else '',action='check',
                status='completed' if check.get('expected',len(markets))==len(markets) else 'partial',
                processed=check['checked'],pending=check['pending']))
    elif section=='requests':
        phases={}
        for record in state.get('history',[]):
            provider=providers.get(record.get('cc'))
            run=uid(record.get('run'))
            if not run or provider not in allowed:continue
            for ticket,stage in record.get('phases',{}).items():
                if stage in REFRESH_STAGES:phases[(provider,run,ticket)]=stage
        for item in existing:
            stage=phases.get((item['provider'],item.get('run'),item['id']))
            if stage:item['stage']=stage
    elif section=='runs':
        seen={row['id'] for row in existing}
        for record in state.get('history',[]):
            run=uid(record.get('run'))
            cc=record['cc']
            if not run or run in seen or providers.get(cc) not in allowed:continue
            seen.add(run)
            problems=record['failed']+record['review']
            out.append(dict(kind='run',id=run,at=record['at'],country=cc,provider=providers[cc],
                trigger='maintenance',requests=record['requests'],writes=record['success'],failures=record['failed'],
                review=record['review'],stages=[s for s in record.get('stages',[]) if s in REFRESH_STAGES],
                status=('partial' if record['success'] else 'failed') if problems else 'completed'))
    return out


def install(app,ops,require,respond,*,bca_task):
    # Only future terminal events are appended. Reading history never dispatches work.
    for key,task in dict(ops.manual_tasks,bca=bca_task).items():
        task.on_finish=lambda value,source=None,k=key:remember(ops,source or k,value)

    @app.get('/v1/experience/collection-records')
    def collection_records(request:Request,section:Literal['runs','requests','events','changes'],
                           offset:int=Query(0,ge=0),actor=Depends(require('read'))):
        try:
            scope=regional_scope(ops.directories,actor)
            with ops.worker.store.connect() as worker,ops.owner.service.connect() as db:
                current=ops.verify(db)
                if not current or current['id']!=actor.employee_id:raise ApiError('owner_session_required',401)
                rows=read_records(worker,db,actor,scope,section)
            refresh=getattr(app.state,'lead_refresh',None)
            if refresh and section in ('runs','changes','events','requests'):
                with refresh.lock:
                    rows.extend(refresh_records(refresh.load(),scope,section,rows))
            rows.sort(key=lambda r:(r['at'],r['kind'],r['id']),reverse=True)
            return respond(record_page(rows,offset))
        except (sqlite3.Error,OSError,ValueError,TypeError,KeyError,WorkerError):
            raise ApiError('collection_history_unavailable',503) from None
