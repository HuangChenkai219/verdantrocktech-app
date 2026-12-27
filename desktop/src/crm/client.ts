import {usePageActivity} from '../layouts/page-activity'
import {useEffect,useState,useSyncExternalStore} from 'react';
import {displayRead,dropDisplays} from '../api/display-reads'
import {fault,normalizeFault} from '../api/client';
import {allowedCrmActions,type CrmSchema} from './access';
import {useConnection} from '../api/connection';
import type {ApiFault,Envelope} from '../api/contracts';
import {crmFlow,isCrmRecord,type CrmRead,type CrmWrite} from './flow';
export type {CrmRead,CrmWrite,CrmRecord} from './flow';
export interface CrmPage<T>{items:T[];total:number|null;next_offset:number|null;partial:boolean;offset?:number;limit?:number}
export const crmApi={async execute<T=unknown>(request:CrmRead|CrmWrite):Promise<Envelope<T>>{try{if('operation_id' in request)dropDisplays()
if(!window.__TAURI_INTERNALS__)throw fault('native_crm_required');const r=await window.__TAURI_INTERNALS__.invoke('api_crm',{request}) as Envelope<unknown>;if(!r||r.api_version!=='lead-http.v1'||typeof r.request_id!=='string'||!('data'in r))throw fault('invalid_api_response');if(['recycle_bin','agenda','customers','followups','opportunities','exports','customer_history','opportunity_history','export_history','links','employees'].includes(request.operation)){const p=r.data as CrmPage<unknown>;if(!p||!Array.isArray(p.items)||typeof p.partial!=='boolean'||p.total!==null&&!Number.isInteger(p.total)||p.next_offset!==null&&(!Number.isInteger(p.next_offset)||p.next_offset<0||'offset'in request&&p.next_offset<=(request.offset||0)))throw fault('invalid_api_response');if(['recycle_bin','agenda','customers','followups','opportunities','exports','links'].includes(request.operation)&&!p.items.every(isCrmRecord))throw fault('invalid_api_response');}if(['customer','opportunity','export'].includes(request.operation)&&!isCrmRecord(r.data))throw fault('invalid_api_response');if('operation_id' in request)dropDisplays()
return r as Envelope<T>;}catch(e){const error=normalizeFault(e);if(error.status===401)window.dispatchEvent(new CustomEvent('d13:identity-invalid',{detail:error}));throw error;}}};
export function useCrmRead<T>(request:CrmRead|null){
 const activity=usePageActivity()
 const c=useConnection();
 const key=JSON.stringify(request);
 const scope=JSON.stringify([key,c.session?.employee_id,c.session?.role,c.session?.countries,c.session?.crm_countries,c.generation,c.health?.startup_profile,c.error?.code]);
 const [tick,setTick]=useState(0);
 const [state,setState]=useState<{scope:string;data:T|null;error:ApiFault|null}|null>(null);
 useEffect(()=>{
   if(!request||!c.session||c.error)return;
   let cancelled=false;
   let timer:ReturnType<typeof setTimeout>|undefined;
   async function read(current:CrmRead,retry=true){
     await activity.ready();if(cancelled)return
     try{
       const readNow=()=>crmApi.execute<T>(current)
       const result=['customer','customers','links','active_links','stats','employees'].includes(current.operation)
         ?await displayRead(c.session,'crm:'+key,readNow,r=>!(r.data as {partial?:boolean})?.partial,30000)
         :await readNow()
       if(!cancelled)setState({scope,data:result.data,error:null});
     }catch(e){
       if(cancelled)return;
       const error=normalizeFault(e);
       // The directory and association snapshot can contend at startup. Only
       // retry these two read-only checks once. Never replay a customer action.
       if(retry&&['active_links','schema'].includes(current.operation)
         &&(error.code==='api_timeout'||error.code==='api_disconnected'||error.status===503)){
         setState(null);
         timer=setTimeout(()=>void read(current,false),1200);
         return;
       }
       setState({scope,data:null,error});
     }
     // A long-open drawer must recheck rights, including after a failed read.
     if(!cancelled&&['recycle_bin','agenda','customer','customers','links','schema','stats','lead_preview'].includes(current.operation)){
       timer=setTimeout(()=>void read(current),current.operation==='agenda'?15000:30000);
     }
   }
   void read(request);
   return()=>{cancelled=true;clearTimeout(timer)};
 // The serialized scope includes the entire request and authorization context.
 // eslint-disable-next-line react-hooks/exhaustive-deps
 },[scope,tick,c.session?.display_revision]);
 const current=request&&c.session&&!c.error&&state?.scope===scope?state:null;
 return {data:current?.data??null,error:c.error??current?.error??null,
   loading:!!request&&!!c.session&&!c.error&&!current,refresh:()=>{dropDisplays('crm:'+key);setTick(n=>n+1)}};
}

export function useCrmActions(country:string){
 const connection=useConnection();
 const schema=useCrmRead<CrmSchema>(connection.health?.startup_profile==='SAFE_START'?null:{operation:'schema'});
 return allowedCrmActions(connection,country,schema.data);
}
export function useCrmFlow(){const c=useConnection();const flow=crmFlow(c.session?.employee_id||'disconnected',crmApi);const state=useSyncExternalStore(flow.subscribe,()=>flow.state,()=>flow.state);return {flow,state,locked:!c.session||!!c.error||state.busy||!!state.pending||state.error?.code==='crm_storage_unavailable'};}
