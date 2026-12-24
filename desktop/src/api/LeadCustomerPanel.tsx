import {useEffect,useState,useRef} from 'react';
import {Link} from 'react-router-dom';
import {Modal} from '../components/ui/Modal';
import {ErrorNotice,useConnection} from './connection';
import {crmApi,useCrmActions,useCrmRead,useCrmFlow,type CrmPage,type CrmRecord} from '../crm/client';
import {FlowNotice,OwnerSelect,Paging,type Employee,type Customer} from '../crm/components';
import {normalizeFault} from './client';
import type {ApiFault} from './contracts';

interface LinkValue {lead_id:string;customer_id:string;active:boolean;current_eligible?:boolean;customer_status?:string;reason:string}
interface Preview {country_code?:string;eligible:boolean;blocked_reasons:string[];permitted_prefills:Record<string,unknown>;duplicate_candidates:{reliable_identifier:{id:string;name:string}[];name_only:{id:string;name:string}[]};current_link:CrmRecord<LinkValue>|null}
/** Association never copies a Review-only field. All admission/identity decisions are server-owned. */
export function LeadCustomerPanel({leadId,compact=false}:{leadId:string;compact?:boolean}){
 const c=useConnection();const {flow,state,locked}=useCrmFlow();const links=useCrmRead<CrmPage<CrmRecord<LinkValue>>>({operation:'links',lead_id:leadId});
 const [open,setOpen]=useState(false);const [preview,setPreview]=useState<Preview|null>(null);const [error,setError]=useState<ApiFault|null>(null);const [loading,setLoading]=useState(false);const [customer,setCustomer]=useState('');const [owner,setOwner]=useState('');const [reason,setReason]=useState('');const [confirmed,setConfirmed]=useState(false);
 const employees=useCrmRead<CrmPage<Employee>>(open?{operation:'employees'}:null);
 const country=preview?.country_code||'';
 const actions=useCrmActions(country||'SG');
 const [offset,setOffset]=useState(0);
 const [search,setSearch]=useState('');
 const canLink=actions.has('lead_preview')&&actions.has('link_lead');
 const customers=useCrmRead<CrmPage<Customer>>(open&&preview?.eligible&&country&&canLink?
   {operation:'customers',country_code:country,text:search,offset}:null);
 const ownerValid=employees.data?.items.some(e=>e.id===owner&&e.countries.includes(country));
 const selectedValid=customers.data?.items.some(row=>row.id===customer&&!row.value.source_status);
 function changePage(next:number){setOffset(next);setCustomer('');setConfirmed(false);}
 const identityKey=JSON.stringify([leadId,c.session?.employee_id,c.session?.countries,c.session?.role,c.generation,c.error?.code]);const latestIdentity=useRef(identityKey);latestIdentity.current=identityKey;const previewTicket=useRef(0);
 useEffect(()=>{previewTicket.current++;setOpen(false);setPreview(null);setError(null);setCustomer('');setReason('');setConfirmed(false);return()=>{previewTicket.current++;};},[identityKey]);
 const active=c.session&&!c.error?links.data?.items.find(r=>r.value.active):undefined;
 useEffect(()=>{links.refresh();if(state.completed)setOpen(false);},[state.completed]);
 async function inspect(){if(!c.session||c.error||!canLink)return;setOffset(0);setSearch('');const identity=identityKey;const ticket=++previewTicket.current;setOpen(true);setPreview(null);setError(null);setLoading(true);setCustomer('');setOwner(c.session?.employee_id||'');setReason('');setConfirmed(false);try{const r=await crmApi.execute<Preview>({operation:'lead_preview',body:{lead_id:leadId}});if(ticket===previewTicket.current&&identity===latestIdentity.current)setPreview(r.data);}catch(e){if(ticket===previewTicket.current&&identity===latestIdentity.current)setError(normalizeFault(e));}finally{if(ticket===previewTicket.current&&identity===latestIdentity.current)setLoading(false);}}
 const duplicates=preview?[...preview.duplicate_candidates.reliable_identifier,...preview.duplicate_candidates.name_only]:[];
 return <span data-lead-crm={leadId} onClick={e=>e.stopPropagation()}>
  {active?<><span className="tag">已关联客户 · {active.value.customer_status||'查看后台状态'}</span><Link className="btn btn--text" to={'/customers/database?customer='+active.value.customer_id+'&country=SG'}>查看关联客户</Link></>:<button className="btn btn--text" disabled={!canLink||!links.data||!!links.error} onClick={()=>void inspect()}>添加为客户</button>}
  {!compact&&<><ErrorNotice error={links.error}/><p>客户录入、线索关联、Sales资格和外部同步独立。解除关联不删除来源证据，资料更新不双向覆盖。</p></>}
  <Modal open={open&&!!c.session&&!c.error} title="添加为客户 · 核对资料与关联" width={620} onClose={()=>{if(!state.busy){previewTicket.current++;setOpen(false);setPreview(null);}}}>
   <FlowNotice/><ErrorNotice error={error||employees.error||customers.error}/>{loading&&<p>正在重新检查来源许可、Sales资格及现有关联…</p>}
   {preview&&!preview.eligible&&<div className="notice notice--warning" data-crm-admission-blocked>不能导入或关联受限线索：请核对来源用途和销售资格。不复制受限字段。{actions.has('create_customer')&&<Link className="btn btn--text" to="/customers/database">独立手动建立客户</Link>}</div>}
   {preview?.current_link&&<p>已有客户关联，禁止重复创建。<Link className="btn btn--text" to={'/customers/database?customer='+preview.current_link.value.customer_id+'&country='+country}>查看现有客户</Link></p>}
   {preview?.eligible&&!preview.current_link&&(!country||!canLink)&&<p role="status">当前地区或操作权限尚未确认，暂不能关联。</p>}
   {preview?.eligible&&country&&canLink&&!preview.current_link&&<>
    <p>允许带入的资料：{Object.values(preview.permitted_prefills).filter(Boolean).join(' · ')}</p>
    {duplicates.length>0&&<p>后端发现待人工核实的重复候选：{duplicates.map(r=>r.name).join('；')}。名称相同不证明法律主体相同；可靠标识冲突由后台阻止重复建档。</p>}
    <label>查找已有客户<input className="input" maxLength={300} value={search} onChange={e=>{changePage(0);setSearch(e.target.value)}} placeholder="企业名称或登记号"/></label>
    <label>关联方式<select className="select" aria-label="线索客户选择" value={customer} onChange={e=>{setCustomer(e.target.value);setConfirmed(false)}}><option value="">以许可资料建立新客户</option>{customers.data?.items.map(r=><option disabled={!!r.value.source_status} key={r.id} value={r.id}>{r.value.name} · {r.value.registration_id||'无登记号'}</option>)}</select></label>
    {(offset>0||customers.data?.next_offset!=null)&&<Paging page={customers.data} offset={offset} setOffset={changePage}/>}
    {!customer&&<OwnerSelect value={owner} onChange={setOwner} employees={employees.data?.items||[]} country={country}/>}
    <label>确认理由<input className="input" aria-label="线索关联理由" maxLength={1000} value={reason} onChange={e=>setReason(e.target.value)}/></label>
    <label style={{display:'flex',alignItems:'center',gap:8,margin:'12px 0'}}><input style={{width:'auto',flexShrink:0}} type="checkbox" aria-label="确认客户主体与许可范围" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/>已核对客户身份、重复记录和资料使用权限</label>
    <button className="btn btn--primary" disabled={locked||!confirmed||!reason.trim()||!customers.data||!!active||(customer?!selectedValid:!ownerValid)} onClick={()=>void flow.submit({operation:'link_lead',operation_id:crypto.randomUUID(),expected_revision:'0',body:{lead_id:leadId,customer_id:customer||null,owner_id:customer?null:owner,confirmed,reason}})}>确认添加或关联客户</button>
   </>}
  </Modal>
 </span>;
}
