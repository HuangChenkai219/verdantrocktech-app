import {fault,normalizeFault} from '../api/client.ts';
import type {ApiFault,ApiPage,Envelope} from '../api/contracts.ts';
export interface Employee {id:string;kind:'employee';owner:string;revision:string;value:{display_name:string;role:string;countries:string[];enabled:boolean;issuer?:string;preferences?:Partial<ProfileBody>};created_at?:string;updated_at?:string}
export interface ProfileBody {display_name:string;locale:'zh-CN'|'en'|'ms';theme:'system'|'light'|'dark';timezone:string}
export interface Notification {id:string;kind:'notification';owner:string;revision:string;created_at:string;updated_at:string;value:{event:string;resource_id:string;read:boolean}}
export interface Audit {id:number;actor:string;target:string|null;action:string;result:string;at:string;detail:Record<string,unknown>}
export type SystemRead={operation:'profile'}|{operation:'notifications'|'employees'|'audit';offset?:number}|{operation:'receipt';operation_id:string};
export type SystemWrite={operation:'update_profile';operation_id:string;expected_revision:string;body:ProfileBody}|{operation:'notification_read';id:string;operation_id:string;expected_revision:string;body:Record<string,never>}|{operation:'logout'|'revoke_sessions';operation_id:string;expected_revision:string;body:Record<string,never>};
export interface Receipt {status:'committed';operation_id:string;actor:string;action:string;target:string;result:unknown}
export interface Pending {operation_id:string;operation:SystemWrite['operation'];target:string}
interface Storage {read:()=>Pending|null;save:(p:Pending|null)=>void}
export interface SystemClient {execute:<T=unknown>(r:SystemRead|SystemWrite)=>Promise<Envelope<T>>}
const uuid=(v:unknown):v is string=>typeof v==='string'&&/^[a-f0-9]{8}-[a-f0-9]{4}-[1-5][a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i.test(v);
const object=(v:unknown):v is Record<string,unknown>=>!!v&&typeof v==='object'&&!Array.isArray(v);
const employee=(v:unknown):v is Employee=>{const e=v as Employee;if(!object(e)||!uuid(e.id)||e.kind!=='employee'||typeof e.revision!=='string'||!object(e.value)||typeof e.value.display_name!=='string'||!['admin','sales','researcher','readonly'].includes(e.value.role)||!Array.isArray(e.value.countries)||!e.value.countries.every(c=>typeof c==='string'&&/^[A-Z]{2}$/.test(c))||typeof e.value.enabled!=='boolean')return false;const p=e.value.preferences;return p===undefined||object(p)&&(p.locale===undefined||['zh-CN','en','ms'].includes(p.locale))&&(p.theme===undefined||['system','light','dark'].includes(p.theme))&&(p.timezone===undefined||typeof p.timezone==='string'&&!!p.timezone);};
const notification=(v:unknown):v is Notification=>{const n=v as Notification;return object(n)&&uuid(n.id)&&n.kind==='notification'&&typeof n.revision==='string'&&uuid(n.owner)&&object(n.value)&&typeof n.value.event==='string'&&typeof n.value.read==='boolean'&&uuid(n.value.resource_id)&&typeof n.created_at==='string';};
export function profileBody(row:Employee):ProfileBody {const p=row.value.preferences;return {display_name:row.value.display_name,locale:p?.locale||'zh-CN',theme:p?.theme||'system',timezone:p?.timezone||'Asia/Singapore'};}

export function sessionProfile(value:unknown,actor:string|undefined):Employee|null {
    return employee(value)&&value.id===actor?value:null;
}

export function isDevLocalOwnerProfile(profile: Employee | null, employeeId: string | undefined): boolean {
    return !!profile && profile.id === employeeId && profile.value.enabled && profile.value.role === 'admin'
        && profile.value.issuer === 'https://dev-local.verdantrock.invalid/windows-owner/v1';
}

export function validateSystemResponse(request:SystemRead|SystemWrite,value:unknown,actor:string):Envelope<unknown>{
 const r=value as Envelope<unknown>;if(!object(r)||r.api_version!=='lead-http.v1'||typeof r.request_id!=='string'||!('data'in r))throw fault('invalid_api_response');
 if(request.operation==='profile'&&(!employee(r.data)||r.data.id!==actor))throw fault('invalid_system_profile');
 if(['notifications','employees','audit'].includes(request.operation)){const p=r.data as ApiPage<unknown>;const offset='offset'in request?request.offset||0:0;if(!object(p)||!Array.isArray(p.items)||!Number.isInteger(p.offset)||p.offset!==offset||!Number.isInteger(p.limit)||p.limit<1||p.limit>100||typeof p.partial!=='boolean'||p.total!==null&&(!Number.isInteger(p.total)||p.total<0)||p.next_offset!==null&&(!Number.isInteger(p.next_offset)||p.next_offset<=offset||p.next_offset>10000))throw fault('invalid_system_page');if(request.operation==='notifications'&&!p.items.every(n=>notification(n)&&n.owner===actor)||request.operation==='employees'&&!p.items.every(employee)||request.operation==='audit'&&!p.items.every(a=>object(a)&&typeof a.action==='string'&&typeof a.actor==='string'&&typeof a.at==='string'))throw fault('invalid_system_page');}
 return r;
}
const actions={update_profile:'profile_update',notification_read:'notification_read',logout:'logout',revoke_sessions:'sessions_revoke'};
/** Delivery ledger only. Business data and permissions remain authoritative on the server. */
export class SystemFlow {
 state:{pending:Pending|null;busy:boolean;receipt:Receipt|null;error:ApiFault|null;completed:number};private client:SystemClient;private storage:Storage;private actor:string;private listeners=new Set<()=>void>();
 constructor(actor:string,client:SystemClient,storage:Storage){this.actor=actor;this.client=client;this.storage=storage;try{const p=storage.read();if(p&&(!uuid(p.operation_id)||!uuid(p.target)||!Object.prototype.hasOwnProperty.call(actions,p.operation)||Object.keys(p).some(k=>!['operation_id','operation','target'].includes(k))||p.operation!=='notification_read'&&p.target!==actor))throw Error();this.state={pending:p,busy:false,receipt:null,error:null,completed:0};}catch{this.state={pending:null,busy:false,receipt:null,error:fault('system_storage_unavailable'),completed:0};}}
 subscribe=(fn:()=>void)=>{this.listeners.add(fn);return()=>{this.listeners.delete(fn);};};
 private update(p:Partial<typeof this.state>){this.state={...this.state,...p};this.listeners.forEach(f=>f());}
 private complete(value:unknown){const p=this.state.pending,r=value as Receipt;if(!p||!object(r)||r.status!=='committed'||r.actor!==this.actor||r.operation_id!==p.operation_id||r.action!==actions[p.operation]||r.target!==p.target)throw fault('system_receipt_mismatch');if(p.operation==='update_profile'&&(!employee(r.result)||r.result.id!==this.actor)||p.operation==='notification_read'&&(!notification(r.result)||r.result.owner!==this.actor||r.result.id!==p.target||!r.result.value.read))throw fault('system_receipt_mismatch');if(['logout','revoke_sessions'].includes(p.operation)){const v=r.result as {id?:string;revoked?:boolean;all_sessions?:boolean};if(!v||v.id!==this.actor||v.revoked!==true||v.all_sessions!==(p.operation==='revoke_sessions'))throw fault('system_receipt_mismatch');}this.storage.save(null);this.update({pending:null,receipt:r,error:null,completed:this.state.completed+1});}
 async submit(request:SystemWrite){if(this.state.busy||this.state.pending||this.state.error?.code==='system_storage_unavailable')return;const p:Pending={operation:request.operation,operation_id:request.operation_id,target:request.operation==='notification_read'?request.id:this.actor};try{this.storage.save(p);}catch{this.update({error:fault('system_storage_unavailable')});return;}this.update({pending:p,busy:true,receipt:null,error:null});try{const result=(await this.client.execute(request)).data;const receipt=result as Receipt;if(receipt?.status==='committed')this.complete(receipt);else await this.lookup();}catch(e){const error=normalizeFault(e);this.update({error});if([400,403,409,410,422,428].includes(error.status)){try{this.storage.save(null);this.update({pending:null});}catch{this.update({error:fault('system_storage_unavailable')});}}else await this.lookup();}finally{this.update({busy:false});}}
 private async lookup(){const p=this.state.pending;if(!p)return;try{this.complete((await this.client.execute({operation:'receipt',operation_id:p.operation_id})).data);}catch(e){this.update({error:normalizeFault(e)});}}
 async reconcile(){if(this.state.busy||!this.state.pending)return;this.update({busy:true});try{await this.lookup();}finally{this.update({busy:false});}}
}
