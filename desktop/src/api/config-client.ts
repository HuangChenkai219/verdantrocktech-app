import {useEffect,useState} from 'react';
import {fault,normalizeFault} from './client';
import {useConnection} from './connection';
import {CONFIG_KINDS,isConfiguration,type ConfigKind,type ConfigRead,type ConfigWrite,type Configuration} from './config-flow';
import type {ApiFault,ApiPage,Envelope} from './contracts';
import type {Schema} from './config-form';
export type Schemas=Record<ConfigKind,Schema>;
function page(value:unknown):value is ApiPage<unknown>{const p=value as ApiPage<unknown>;return !!p&&Array.isArray(p.items)&&typeof p.partial==='boolean'&&(p.total===null||Number.isInteger(p.total))&&(p.next_offset===null||(Number.isInteger(p.next_offset)&&p.next_offset>p.offset));}
export const configurationApi={
 async execute<T=unknown>(request:ConfigRead|ConfigWrite):Promise<Envelope<T>>{
  try{
   if(!window.__TAURI_INTERNALS__)throw fault('native_configuration_required');
   const r=await window.__TAURI_INTERNALS__.invoke('api_config',{request}) as Envelope<unknown>;
   if(!r||r.api_version!=='lead-http.v1'||typeof r.request_id!=='string'||!('data' in r))throw fault('invalid_api_response');
   const data=r.data;
   if(request.operation==='schema'&&(!data||CONFIG_KINDS.some(k=>!(data as Schemas)[k]?.properties)))throw fault('invalid_configuration_schema');
   if(['list','history'].includes(request.operation)&&!page(data))throw fault('invalid_api_response');
   if(request.operation==='list'&&!(data as ApiPage<unknown>).items.every(v=>isConfiguration(v)&&v.kind==='configuration:'+request.kind))throw fault('invalid_api_response');
   if(request.operation==='detail'&&(!isConfiguration(data)||data.id!==request.id))throw fault('invalid_api_response');
   if(request.operation==='activation'){
    const a=data as {id:string;saved_revision:string;effective:boolean;blocked_reasons:string[];published_snapshots:unknown[]};
    if(!a||a.id!==request.id||typeof a.saved_revision!=='string'||typeof a.effective!=='boolean'||!Array.isArray(a.blocked_reasons)||!Array.isArray(a.published_snapshots))throw fault('invalid_api_response');
   }
   return r as Envelope<T>;
  }catch(e){const error=normalizeFault(e);if(error.status===401)window.dispatchEvent(new CustomEvent('d13:identity-invalid',{detail:error}));throw error;}
 },
 async directory(kind:ConfigKind){
  const rows:Configuration[]=[];const seen=new Set<string>();let offset=0;
  for(;;){
   const p=(await configurationApi.execute<ApiPage<Configuration>>({operation:'list',kind,offset})).data;
   if(p.offset!==offset)throw fault('configuration_directory_incomplete')
   for(const row of p.items){
    if(seen.has(row.id))throw fault('configuration_directory_incomplete')
    seen.add(row.id);rows.push(row)
   }
   if(p.next_offset===null&&!p.partial)return rows;
   if(p.next_offset===null||p.next_offset!==rows.length||p.next_offset<=offset)throw fault('configuration_directory_incomplete');offset=p.next_offset;
  }
 }
};
export function useConfigRead<T>(request:ConfigRead|null){
 const connection=useConnection();const key=JSON.stringify(request);const [tick,setTick]=useState(0);
 const [state,setState]=useState<{data:T|null;error:ApiFault|null;loading:boolean}>({data:null,error:null,loading:!!request});
 useEffect(()=>{let cancelled=false;setState({data:null,error:null,loading:!!request});if(!request)return;
  if(connection.error){setState({data:null,error:connection.error,loading:false});return;}if(!connection.session)return;
  configurationApi.execute<T>(request).then(r=>{if(!cancelled)setState({data:r.data,error:null,loading:false});}).catch(e=>{if(!cancelled)setState({data:null,error:normalizeFault(e),loading:false});});return()=>{cancelled=true;};
  // The serialized request is the request identity; stale replies never restore old data.
  // eslint-disable-next-line react-hooks/exhaustive-deps
 },[key,connection.session?.employee_id,connection.error?.code,connection.generation,tick]);
 return {...state,refresh:()=>setTick(n=>n+1)};
}
