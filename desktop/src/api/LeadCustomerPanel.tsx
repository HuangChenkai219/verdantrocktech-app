import {useEffect,useState,useRef} from 'react';
import {Link} from 'react-router-dom';
import {Modal} from '../components/ui/Modal';
import {ErrorNotice,useConnection} from './connection';
import {crmApi,useCrmRead,useCrmFlow,type CrmPage,type CrmRecord} from '../crm/client';
import {FlowNotice,OwnerSelect,type Employee,type Customer} from '../crm/components';
import {normalizeFault} from './client';
import type {ApiFault} from './contracts';

interface LinkValue {lead_id:string;customer_id:string;active:boolean;current_eligible?:boolean;customer_status?:string;reason:string}
interface Preview {eligible:boolean;blocked_reasons:string[];permitted_prefills:Record<string,unknown>;duplicate_candidates:{reliable_identifier:{id:string;name:string}[];name_only:{id:string;name:string}[]};current_link:CrmRecord<LinkValue>|null}
/** Association never copies a Review-only field. All admission/identity decisions are server-owned. */
export function LeadCustomerPanel({leadId,compact=false}:{leadId:string;compact?:boolean}){
 const c=useConnection();const {flow,state,locked}=useCrmFlow();const links=useCrmRead<CrmPage<CrmRecord<LinkValue>>>({operation:'links',lead_id:leadId});
 const [open,setOpen]=useState(false);const [preview,setPreview]=useState<Preview|null>(null);const [error,setError]=useState<ApiFault|null>(null);const [loading,setLoading]=useState(false);const [customer,setCustomer]=useState('');const [owner,setOwner]=useState('');const [reason,setReason]=useState('');const [confirmed,setConfirmed]=useState(false);
 const employees=useCrmRead<CrmPage<Employee>>(open?{operation:'employees'}:null);
 const customers=useCrmRead<CrmPage<Customer>>(open&&preview?.eligible&&typeof preview.permitted_prefills.country_code==='string'?{operation:'customers',country_code:preview.permitted_prefills.country_code}:null);
 const identityKey=JSON.stringify([c.session?.employee_id,c.generation,c.error?.code]);const latestIdentity=useRef(identityKey);latestIdentity.current=identityKey;const previewTicket=useRef(0);
 useEffect(()=>{previewTicket.current++;setOpen(false);setPreview(null);setError(null);setCustomer('');setReason('');setConfirmed(false);return()=>{previewTicket.current++;};},[identityKey]);
 const active=c.session&&!c.error?links.data?.items.find(r=>r.value.active):undefined;
 useEffect(()=>{links.refresh();if(state.completed)setOpen(false);},[state.completed]);
 async function inspect(){if(!c.session||c.error)return;const identity=identityKey;const ticket=++previewTicket.current;setOpen(true);setPreview(null);setError(null);setLoading(true);setCustomer('');setOwner(c.session?.employee_id||'');setReason('');setConfirmed(false);try{const r=await crmApi.execute<Preview>({operation:'lead_preview',body:{lead_id:leadId}});if(ticket===previewTicket.current&&identity===latestIdentity.current)setPreview(r.data);}catch(e){if(ticket===previewTicket.current&&identity===latestIdentity.current)setError(normalizeFault(e));}finally{if(ticket===previewTicket.current&&identity===latestIdentity.current)setLoading(false);}}
 const duplicates=preview?[...preview.duplicate_candidates.reliable_identifier,...preview.duplicate_candidates.name_only]:[];
 return <span data-lead-crm={leadId} onClick={e=>e.stopPropagation()}>
  {active?<><span className="tag">已关联客户 · {active.value.customer_status||'查看后台状态'}</span><Link className="btn btn--text" to={'/customers/database?customer='+active.value.customer_id}>查看关联客户</Link></>:<button className="btn btn--text" onClick={()=>void inspect()}>添加为客户</button>}
  {!compact&&<><ErrorNotice error={links.error}/><p>客户录入、线索关联、Sales资格和外部同步独立。解除关联不删除来源证据，资料更新不双向覆盖。</p></>}
  <Modal open={open&&!!c.session&&!c.error} title="添加为客户 · 服务端许可与重复审查" width={620} onClose={()=>{if(!state.busy){previewTicket.current++;setOpen(false);setPreview(null);}}}>
   <FlowNotice/><ErrorNotice error={error||employees.error||customers.error}/>{loading&&<p>正在重新检查来源许可、Sales资格及现有关联…</p>}
   {preview&&!preview.eligible&&<div className="notice notice--warning" data-crm-admission-blocked>不能导入或关联受限线索：{preview.blocked_reasons.join('、')||'来源许可或销售资格不足'}。不复制受限字段。<Link className="btn btn--text" to="/customers/database">独立手动建立客户</Link></div>}
   {preview?.current_link&&<p>已有客户关联，禁止重复创建。<Link className="btn btn--text" to={'/customers/database?customer='+preview.current_link.value.customer_id}>查看现有客户</Link></p>}
   {preview?.eligible&&!preview.current_link&&<>
    <p>仅许可字段预填（不会扩大使用权）：{JSON.stringify(preview.permitted_prefills)}</p>
    {duplicates.length>0&&<p>后端发现待人工核实的重复候选：{duplicates.map(r=>r.name+' / '+r.id).join('；')}。名称相同不证明法律主体相同；可靠标识冲突由后台阻止重复建档。</p>}
    <label>关联方式<select className="select" aria-label="线索客户选择" value={customer} onChange={e=>setCustomer(e.target.value)}><option value="">以许可资料建立新客户</option>{customers.data?.items.map(r=><option key={r.id} value={r.id}>{r.value.name} · {r.id}</option>)}</select></label>
    {!customer&&<OwnerSelect value={owner} onChange={setOwner} employees={employees.data?.items||[]} country={String(preview.permitted_prefills.country_code||'')}/>}
    <label>确认理由<input className="input" aria-label="线索关联理由" maxLength={1000} value={reason} onChange={e=>setReason(e.target.value)}/></label>
    <label><input type="checkbox" aria-label="确认客户主体与许可范围" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/>我已审查客户主体、重复候选及许可用途，明确确认本次关联</label>
    <button className="btn btn--primary" disabled={locked||!confirmed||!reason.trim()||!customer&&!owner} onClick={()=>void flow.submit({operation:'link_lead',operation_id:crypto.randomUUID(),expected_revision:'0',body:{lead_id:leadId,customer_id:customer||null,owner_id:customer?null:owner,confirmed,reason}})}>确认添加或关联客户</button>
   </>}
  </Modal>
 </span>;
}
