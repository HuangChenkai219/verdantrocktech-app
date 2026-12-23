import {useEffect,useState,useSyncExternalStore} from 'react';
import {fault,normalizeFault} from './client';
import {useConnection} from './connection';
import {controlFlow,type ControlRead,type ControlWrite} from './control-flow';
import type {MapRequest} from './enterprise-map';
import type {Envelope,ApiFault} from './contracts';
export const controlApi={async execute<T=unknown>(request:ControlRead|ControlWrite|MapRequest):Promise<Envelope<T>>{
 try{if(!window.__TAURI_INTERNALS__)throw fault('native_control_required');const r=await window.__TAURI_INTERNALS__.invoke('api_control',{request}) as Envelope<T>;
 if(!r||r.api_version!=='lead-http.v1'||typeof r.request_id!=='string'||!('data'in r))throw fault('invalid_api_response');return r;
 }catch(e){const error=normalizeFault(e);if(error.status===401)window.dispatchEvent(new CustomEvent('d13:identity-invalid',{detail:error}));throw error;}
}};
export function useControlRead<T>(r:ControlRead|null){const c=useConnection();const key=JSON.stringify(r);const [tick,setTick]=useState(0);const [state,setState]=useState<{data:T|null;error:ApiFault|null;loading:boolean}>({data:null,error:null,loading:!!r});
 useEffect(()=>{let closed=false;setState({data:null,error:c.error,loading:!!r});if(!r||!c.session||c.error)return;controlApi.execute<T>(r).then(e=>{if(!closed)setState({data:e.data,error:null,loading:false});}).catch(e=>{if(!closed)setState({data:null,error:normalizeFault(e),loading:false});});return()=>{closed=true;};
 // eslint-disable-next-line react-hooks/exhaustive-deps
 },[key,c.session?.employee_id,c.session?.role,JSON.stringify(c.session?.countries),c.generation,c.error?.code,tick]);return {...state,refresh:()=>setTick(n=>n+1)};
}
export function useControlFlow(){const c=useConnection();const f=controlFlow(c.session?.employee_id||'disconnected',controlApi);const state=useSyncExternalStore(f.subscribe,()=>f.state);return {flow:f,state,locked:!c.session||!!c.error||state.busy||!!state.pending||state.error?.code==='control_storage_unavailable'};}
