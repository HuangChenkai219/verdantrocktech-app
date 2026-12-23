import type {FieldRead,FieldWrite} from './field-flow.ts';
import {fault,normalizeFault} from './client.ts';
import type {ApiFault,Envelope} from './contracts.ts';
export type ControlRead={operation:'collection_records';section:'runs'|'events'|'requests'|'changes';offset:number}
  |{operation:'workbench_lead_total'|'lead_overview'}|{operation:'retained_sources';country_code:string}|{operation:'cross_source';id:string}|{operation:'process_status'|'retained_source'|'osm_trial'|'acra_reception'}|FieldRead|{operation:'quality_profile';country_code:string;provider:'sg_acra'|'osm'|'overture'|'google_places'}|{operation:'compile_run'|'eteams_preview';id:string}|{operation:'compile';body:Record<string,unknown>}|{operation:'summary'|'providers';country_code:string}|{operation:'quality'|'relationship';id:string}|{operation:'relationship_history';id:string;offset?:number}|{operation:'source_runs'|'source_usage';country_code:string;provider:'sg_acra'|'osm'|'overture'|'google_places';offset?:number}|{operation:'relationship_receipt';operation_id:string}|{operation:'preview';body:Record<string,unknown>}|{operation:'schema'}|{operation:'worker_receipt'|'receipt';operation_id:string;revocation_request_id?:string}|{operation:'publications'|'authorizations'|'authority';offset?:number}|{operation:'publication'|'publication_history'|'diff'|'authorization'|'authorization_history';id:string};
export type ControlWrite=FieldWrite|{operation:'relationship_review';operation_id:string;id:string;expected_revision:string;body:Record<string,unknown>}|{operation:'relationship_proposal';operation_id:string;expected_revision:string;body:Record<string,unknown>}|{operation:'create_plan'|'request_authorization'|'draft_publication';operation_id:string;body:Record<string,unknown>}|
 {operation:'update_plan'|'authorization_decision';operation_id:string;id:string;expected_revision:string;body:Record<string,unknown>}|
 {operation:'plan_action'|'run_action';operation_id:string;id:string;expected_revision:string;action:'enable'|'pause'|'trigger'|'cancel'|'resume'}|
 {operation:'publication_action';operation_id:string;id:string;expected_revision:string;action:'validate'|'decision'|'publish'|'handoff'|'reconcile';body:Record<string,unknown>};
export interface ManagedRecord {id:string;kind:'authorization_request'|'publication';owner:string;revision:string;created_at:string;updated_at:string;value:Record<string,unknown>;execution_gate?:Record<string,unknown>}
type Result=ManagedRecord|Record<string,unknown>;
interface Pending {operation_id:string;kind:'plan'|'run'|'publication'|'authorization_request'|'relationship';target?:string;trigger?:boolean;revoke?:boolean}
interface Storage {read:()=>Pending|null;save:(value:Pending|null)=>void}
interface Client {execute:(request:ControlWrite|ControlRead)=>Promise<Envelope<unknown>>}
/** Transport tracking only. The Python state machines decide every transition. */
export class ControlFlow {
 state:{pending:Pending|null;busy:boolean;receipt:Result|null;error:ApiFault|null};private client:Client;private storage:Storage;private listeners=new Set<()=>void>();
 constructor(client:Client,storage:Storage){this.client=client;this.storage=storage;try{const p=storage.read();if(p&&(!/^[a-f0-9-]{36}$/.test(p.operation_id)||!['plan','run','publication','authorization_request','relationship'].includes(p.kind)))throw Error();this.state={pending:p,busy:false,receipt:null,error:null};}catch{this.state={pending:null,busy:false,receipt:null,error:fault('control_storage_unavailable')};}}
 subscribe=(f:()=>void)=>{this.listeners.add(f);return()=>{this.listeners.delete(f);};};
 private update(p:Partial<typeof this.state>){this.state={...this.state,...p};this.listeners.forEach(f=>f());}
 private complete(value:unknown){
  const p=this.state.pending;const r=value as Record<string,unknown>;
  if(!p||!r||typeof r!=='object'||typeof r.revision!=='string')throw fault('receipt_mismatch');
  const id=p.kind==='relationship'?r.relationship_id:p.kind==='plan'?r.plan_id:p.kind==='run'?r.execution_id:r.id;
  if(typeof id!=='string'||!/^[a-f0-9-]{36}$/.test(id)||(p.target&&(p.trigger?r.plan_id:p.kind==='plan'?r.plan_id:p.kind==='run'?r.execution_id:p.kind==='relationship'?r.relationship_id:r.id)!==p.target))throw fault('receipt_mismatch');
  if(['publication','authorization_request'].includes(p.kind)&&(r.kind!==p.kind||!r.value||typeof r.value!=='object'))throw fault('receipt_mismatch');
  this.storage.save(null);this.update({pending:null,receipt:r,error:null});
 }
 async submit(r:ControlWrite){
  if(this.state.busy||this.state.pending||this.state.error?.code==='control_storage_unavailable')return;
  const worker=['create_plan','update_plan','plan_action','run_action'].includes(r.operation);
  const p:Pending={operation_id:r.operation_id,kind:r.operation==='relationship_review'||r.operation==='relationship_proposal'?'relationship':worker?r.operation==='run_action'||r.operation==='plan_action'&&r.action==='trigger'?'run':'plan':r.operation==='draft_publication'||r.operation==='publication_action'?'publication':'authorization_request',...('id'in r?{target:r.id}:{}),...(r.operation==='plan_action'&&r.action==='trigger'?{trigger:true}:{}),...(r.operation==='authorization_decision'&&r.body.action==='revoke'?{revoke:true}:{})};
  try{this.storage.save(p);}catch{this.update({error:fault('control_storage_unavailable')});return;}
  this.update({pending:p,busy:true,receipt:null,error:null});
  try{this.complete((await this.client.execute(r)).data);}catch(e){const error=normalizeFault(e);this.update({error});
   const terminal=[400,401,403,404,409,422,428].includes(error.status);
   // 'forbidden' is the contract's RBAC rejection before entering any service.
   const multiphase=error.code!=='forbidden'&&(r.operation==='publication_action'&&['publish','handoff','reconcile'].includes(r.action)||r.operation==='authorization_decision'&&r.body.action==='revoke');
   const outcome=multiphase||!terminal?await this.lookup():'not_found';
   if(terminal&&outcome==='not_found'){try{this.storage.save(null);this.update({pending:null,error});}catch{this.update({error:fault('control_storage_unavailable')});}}
  }finally{this.update({busy:false});}
 }
 private async lookup():Promise<'persisted'|'not_found'|'failed'>{const p=this.state.pending;if(!p)return 'persisted';try{
  const r=(await this.client.execute({operation:p.kind==='relationship'?'relationship_receipt':['plan','run'].includes(p.kind)?'worker_receipt':'receipt',operation_id:p.operation_id,...(p.revoke&&p.target?{revocation_request_id:p.target}:{})})).data as {state:string;operation_id:string;receipt:unknown};
  if(['persisted',...(p.revoke?['authority_persisted']:[])].includes(r.state)&&r.operation_id===p.operation_id){this.complete(r.receipt);return 'persisted';}
  this.update({error:fault('control_result_unknown')});return r.state==='not_found'&&r.operation_id===p.operation_id?'not_found':'failed';
 }catch(e){this.update({error:normalizeFault(e)});return 'failed';}}

 async reconcile(){if(this.state.busy||!this.state.pending)return;this.update({busy:true});try{await this.lookup();}finally{this.update({busy:false});}}
}
const flows=new Map<string,ControlFlow>();
export function controlFlow(identity:string,client:Client){let f=flows.get(identity);if(!f){const key='d14c:control-pending:'+identity;f=new ControlFlow(client,{read:()=>JSON.parse(localStorage.getItem(key)||'null'),save:v=>{if(v)localStorage.setItem(key,JSON.stringify(v));else localStorage.removeItem(key);}});flows.set(identity,f);}return f;}
