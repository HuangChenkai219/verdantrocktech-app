import {useEffect,useRef,useState} from 'react'
import {createPortal} from 'react-dom'
import {ContactRound,ShieldCheck,UserRoundPlus} from 'lucide-react'
import {Link,useNavigate} from 'react-router-dom'
import {allowedCrmActions,crmCountries,type CrmSchema} from '../crm/access'
import type {useLeadLinks} from '../crm/useLeadLinks'
import {normalizeFault} from './client'
import type {ApiFault} from './contracts'
import {Modal} from '../components/ui/Modal'
import {ErrorNotice,useConnection} from './connection'
import {crmApi,useCrmActions,useCrmRead,useCrmFlow,type CrmPage,type CrmRecord} from '../crm/client'
import {FlowNotice,OwnerSelect,Paging,type Employee,type Customer,countryNames} from '../crm/components'
import './lead-customer.css'

type Association=CrmRecord<{customer_id:string;active:boolean}>
type Match={id:string;name:string}
interface Preview {
 company_record?:boolean
 country_code:string;eligible:boolean;blocked_reasons:string[];permitted_prefills:Record<string,string>
 duplicate_candidates:{reliable_identifier:Match[];name_only:Match[];partial:boolean}
 current_link:Association|null;preview_revision:string
 field_basis:Record<string,string>
}
const fieldNames:Record<string,string>={name:'企业名称',registration_id:'登记号',industry:'业务类型',address:'企业地址',website:'企业官网'}
const customerPath=(cc:string,id:string)=>'/customers/database?country='+cc+'&customer='+encodeURIComponent(id)
const region=(key:string)=>key.includes(':')?key.slice(0,2).toUpperCase():'SG'

function reason(code:string,cc:string){
 if(code==='crm_destination_rights_required'){
   if(cc==='SG')return '该来源尚无客户库去向许可，请核对登记产品和字段用途。'
   if(cc==='CN')return '广东名录的采集许可未覆盖客户管理。请先核实原始及补充来源的适用范围。'
   if(cc==='VN')return '请先核实目录、省级资料及黄页中涉及的各项来源是否可用于客户管理。'
   return '请先核实名录、认证及官网补充字段是否可用于客户管理。'
 }
 if(code==='source_not_available')return '原始资料已失效或暂不可用，请先核对来源和期限。'
 if(code==='identity_conflict'||code==='company_field_evidence_conflict')return '企业主体或来源证据冲突，需先核实法人身份。'
 if(code==='source_fields_denied')return '来源未授权带入建档必需的企业名称。'
 return '当前线索未满足转入条件，请先核对企业身份、资料完整性和来源权限。'
}

export function LeadCustomerDialog({leadId,close}:{leadId:string;close:()=>void}){
 const country=region(leadId)
 const {session}=useConnection()
 const actions=useCrmActions(country)
 const canPreview=actions.has('lead_preview')
 const {flow,state,locked}=useCrmFlow()
 const [start]=useState(state.completed)
 const [owner,setOwner]=useState(session?.employee_id||'')
 const [customer,setCustomer]=useState<string|null>(null)
 const [offset,setOffset]=useState(0)
 const [search,setSearch]=useState('')
 const [confirmed,confirm]=useState(false)
 const [distinct,setDistinct]=useState(false)
 const [basis,setBasis]=useState('')
 const [notes,setNotes]=useState('')
 const [address,setAddress]=useState('')
 const preview=useCrmRead<Preview>(canPreview?{operation:'lead_preview',body:{lead_id:leadId}}:null)
 const p=preview.data
 useEffect(()=>{confirm(false);setDistinct(false);setCustomer(null)},[p?.preview_revision])
 const ready=p?.country_code===country&&p.eligible&&!p.current_link&&actions.has('link_lead')
 const employees=useCrmRead<CrmPage<Employee>>(ready?{operation:'employees'}:null)
 const customers=useCrmRead<CrmPage<Customer>>(ready?{operation:'customers',country_code:country,text:search,offset}:null)
 const exact=p?.duplicate_candidates.reliable_identifier??[]
 const similar=p?.duplicate_candidates.name_only??[]
 const target=customer??(exact.length===1?exact[0].id:'')
 const existing=!!target
 const supplement=!existing&&!!(notes.trim()||address.trim()||basis.trim())
 const ownerValid=employees.data?.items.some(e=>e.id===owner&&e.countries.includes(country))
 const ok=ready&&!!customers.data&&!!p.preview_revision&&!locked&&confirmed&&
   (existing?exact.some(m=>m.id===target):ownerValid&&!exact.length&&(!similar.length||distinct)&&(!supplement||!!basis.trim()))
 function changePage(next:number){setOffset(next);confirm(false)}
 useEffect(()=>{if(state.completed!==start)close()},[state.completed,start])
 function submit(){
   if(!ok||!p)return
   void flow.submit({operation:'link_lead',operation_id:crypto.randomUUID(),expected_revision:'0',
     body:{lead_id:leadId,preview_revision:p.preview_revision,customer_id:target||null,owner_id:existing?null:owner,
       reason:'决定持续跟进',confirmed,different_entity_confirmed:!existing&&distinct,
       supplement:supplement?{independent_basis:basis.trim(),notes:notes.trim(),address:address.trim()}:null}})
 }
 return createPortal(<Modal open title="添加为客户 · 核对资料与关联" width={620} focusCancel onClose={()=>{if(!state.busy)close()}}>
  <div className="lead-convert" data-lead-crm={leadId} onChange={()=>confirm(false)}>
   <FlowNotice/>
   {state.error?.code==='source_fields_denied'&&<p role="alert">补充资料与受限来源字段重合，请仅填写独立取得的业务事实。</p>}
   <ErrorNotice error={preview.error||employees.error||customers.error}/>
   {!canPreview&&!preview.loading&&<p role="status">正在核对{countryNames[country]}的客户操作权限。若未开放，请核对账号和工作区。</p>}
   {preview.loading&&<p role="status">正在核对来源许可、主体身份及已有客户…</p>}
   {p?.current_link?<Link className="btn" to={customerPath(country,p.current_link.value.customer_id)}>已关联 · 查看客户档案</Link>:
    p&&!p.eligible?<section className="notice notice--warning" data-crm-admission-blocked>
      <strong>暂不能直接转入或关联</strong>
      <p>{reason(p.blocked_reasons[0],country)}</p>
      <p>若已从企业或现场独立取得获准保存的资料，可单独建档。请勿转抄受限字段。</p>
      {actions.has('create_customer')&&<Link className="btn" to={'/customers/database?country='+country}>前往{countryNames[country]}客户档案</Link>}
    </section>:ready&&p&&<>
     <section className="lead-convert__preview"><strong>{countryNames[country]} · 允许带入的资料</strong>
      <dl>{Object.entries(p.permitted_prefills).map(([k,v])=>v&&<div key={k}><dt>{fieldNames[k]||k}</dt><dd>{v}<small> · {p.field_basis?.[k]||'已核准资料'}</small></dd></div>)}</dl>
      <small>仅带入上述获准字段。来源失效时，相应字段将隐藏。</small>
     </section>
     {exact.length>0?<p role="status">已匹配可信企业身份，请关联已有客户，保留原档案及生产基地。</p>:
      <p>将建立潜在客户。决定持续跟进即可建档，多个生产基地归在同一法人名下。</p>}
     <label>查找已有客户<input className="input" maxLength={300} value={search} onChange={e=>{changePage(0);setSearch(e.target.value)}} placeholder="企业名称或登记号"/></label>
     <label>关联方式<select className="select" aria-label="线索客户选择" value={target} onChange={e=>setCustomer(e.target.value)}>
       <option disabled={!!exact.length} value="">{exact.length?'选择已核实的客户':'以许可资料建立新客户'}</option>
       {exact.map(m=><option key={m.id} value={m.id}>关联 · {m.name}</option>)}
       {customers.data?.items.filter(r=>!exact.some(m=>m.id===r.id)).map(r=><option disabled key={r.id} value={r.id}>{r.value.name} · 身份未匹配</option>)}
     </select></label>
     {(offset>0||customers.data?.next_offset!=null)&&<Paging page={customers.data} offset={offset} setOffset={changePage}/>}
     {!existing&&similar.length>0&&<div className="notice notice--warning">
       <p>发现同名客户。仅凭名称、电话或地址不能合并。若为同一法人，请先在原档核实登记号。</p>
       {similar.map(m=><Link key={m.id} className="btn btn--text" to={customerPath(country,m.id)}>核对 · {m.name}</Link>)}
       <label className="lead-convert__check"><input type="checkbox" checked={distinct} onChange={e=>setDistinct(e.target.checked)}/>已核实为不同法人</label>
     </div>}
     {!existing&&<>{employees.data?.items.length===1&&ownerValid?<small>负责人 · 本人</small>:
       <label>负责人<OwnerSelect value={owner} onChange={setOwner} employees={employees.data?.items||[]} country={country}/></label>}
      <details><summary>补充独立取得的业务资料（可选）</summary>
       <small>仅填写有权保存的资料，不能转抄受限的线索内容。</small>
       <label>独立资料来源<input className="input" placeholder="例如现场拜访、企业直接提供" value={basis} maxLength={300} onChange={e=>setBasis(e.target.value)}/></label>
       {!p.permitted_prefills.address&&<label>独立取得的地址<input className="input" value={address} maxLength={1000} onChange={e=>setAddress(e.target.value)}/></label>}
       <label>业务备注<input className="input" value={notes} maxLength={5000} onChange={e=>setNotes(e.target.value)}/></label>
      </details></>}
    </>}
  </div>
  {ready&&<div className="lead-convert"><label className="lead-convert__check"><input type="checkbox" aria-label="确认客户主体与许可范围" checked={confirmed} onChange={e=>confirm(e.target.checked)}/>已核对法人身份、重复记录和资料使用权限</label>
   <button className="btn btn--primary" disabled={!ok} onClick={submit}>{state.busy?'正在提交…':existing?'确认关联已有客户':'确认建立潜在客户'}</button>
  </div>}
 </Modal>,document.body)
}

// Legacy lead views use the same confirmation dialog.
export function LeadCustomerPanel({leadId}:{leadId:string}){
 const [open,setOpen]=useState(false)
 const links=useCrmRead<CrmPage<Association>>({operation:'links',lead_id:leadId})
 const {state}=useCrmFlow()
 const actions=useCrmActions(region(leadId))
 useEffect(()=>{if(state.completed)links.refresh()},[state.completed])
 const active=links.data?.items.find(r=>r.value.active)
 return <span onClick={e=>e.stopPropagation()}>
  {active?<Link className="btn btn--text" to={customerPath(region(leadId),active.value.customer_id)}>查看关联客户</Link>:
    <button className="btn btn--text" disabled={!links.data||!actions.has('lead_preview')} onClick={()=>setOpen(true)}>添加为客户</button>}
  <ErrorNotice error={links.error}/>
  {open&&<LeadCustomerDialog leadId={leadId} close={()=>setOpen(false)}/>}
 </span>
}


export function markChoice(cc:string,p:Preview){
 if(!p||p.country_code!==cc)return 'review'
 if(p.current_link?.value.customer_id)return 'open'
 if(!p.eligible||!p.preview_revision||!p.permitted_prefills.name||p.duplicate_candidates.partial)return 'review'
 const {reliable_identifier,name_only}=p.duplicate_candidates
 if(reliable_identifier.length===1)return 'link'
 if(reliable_identifier.length||name_only.length)return 'review'
 return 'create'
}

// The user's click is the decision to follow this company. Only ambiguous cases need a second step.
export function useCompanyMark(links:ReturnType<typeof useLeadLinks>){
 const connection=useConnection()
 const {session}=connection
 const navigate=useNavigate()
 const {state,flow,locked}=useCrmFlow()
 const schema=useCrmRead<CrmSchema>(links.normal?{operation:'schema'}:null)
 const [dialog,setDialog]=useState('')
 const [busy,setBusy]=useState('')
 const [failure,fail]=useState<ApiFault|null>(null)
 const guard=useRef(0)
 const pending=useRef(false)
 const scope=JSON.stringify([session?.employee_id,session?.role,session?.countries,session?.crm_countries,connection.generation])
 useEffect(()=>{
   setDialog('');fail(null);setBusy('');pending.current=false
   return ()=>{guard.current++}
 },[scope])
 async function mark(id:string,fast:boolean){
   if(!session||pending.current||locked)return
   if(!fast){setDialog(id);return}
   const current=++guard.current
   pending.current=true;setBusy(id);fail(null)
   try{
     const p=(await crmApi.execute<Preview>({operation:'lead_preview',body:{lead_id:id}})).data
     if(current!==guard.current)return
     const cc=region(id)
     const choice=markChoice(cc,p)
     if(choice==='open'&&p.current_link){navigate(customerPath(cc,p.current_link.value.customer_id));return}
     if(choice==='review'||!p.company_record){setDialog(id);return}
     const target=choice==='link'?p.duplicate_candidates.reliable_identifier[0].id:null
     await flow.submit({operation:'link_lead',operation_id:crypto.randomUUID(),expected_revision:'0',
       body:{lead_id:id,customer_id:target,owner_id:target?null:session.employee_id,
         preview_revision:p.preview_revision,confirmed:true,reason:'本人标记为潜在客户'}})
     if(current!==guard.current)return
     if(flow.state.error){fail(flow.state.error);links.refresh()}
     else if(target&&!flow.state.pending)navigate(customerPath(cc,target))
   }catch(error){if(current===guard.current)fail(normalizeFault(error))}
   finally{if(current===guard.current){pending.current=false;setBusy('')}}
 }
 function action(id:string,archived:boolean){
   const cc=region(id)
   if(!links.normal||!crmCountries(session).includes(cc))return null
   const customer=links.items?.[id]
   if(customer)return <Link className="btn btn--primary" to={customerPath(cc,customer)}>
     <ContactRound size={16} aria-hidden="true"/>已转客户 · 查看档案
   </Link>
   if(links.error||schema.error)return <button className="btn" onClick={()=>{
     if(links.error)links.refresh()
     if(schema.error)schema.refresh()
   }}>重新核对客户状态</button>
   if(!links.items||schema.loading)return <small role="status">正在核对客户状态…</small>
   if(!allowedCrmActions(connection,cc,schema.data).has('link_lead'))return null
   const checkOnly=session?.company_records===true&&!archived
   const Icon=checkOnly?ShieldCheck:UserRoundPlus
   return <button type="button" className={checkOnly?'btn':'btn btn--primary'} disabled={!!busy||locked}
     onClick={()=>void mark(id,session?.company_records===true&&!checkOnly)}>
     <Icon size={16} aria-hidden="true"/>
     {busy===id?'正在核对…':checkOnly?'查看转入条件':session?.company_records?'标记为客户':'添加为客户'}
   </button>
 }
 const feedback=<>
   {dialog&&<LeadCustomerDialog key={dialog+scope} leadId={dialog} close={()=>setDialog('')}/>}
   {!dialog&&state.pending&&!state.busy&&<FlowNotice/>}
   <ErrorNotice error={failure||schema.error}/>
 </>
 return {action,feedback}
}

export type CompanyInfo={
 company_record?:boolean;verified_at?:string;first_seen?:string;freshness?:'current'|'review'
 history?:{at:string;source:string}[]
}
export function CompanyTrace({info,country}:{info:CompanyInfo;country:string}){
 if(!info.company_record)return null
 const date=(stamp?:string)=>stamp?new Date(stamp).toLocaleDateString('zh-CN'):'待核实'
 return <details className="company-trace">
    <summary>{info.freshness==='review'?'资料待核实':'企业档案'} · 最近核实 {date(info.verified_at)}</summary>
    <div>首次收录 {date(info.first_seen)}</div>
    {country==='SG'&&<p>新加坡 BCA · Listing of Registered Contractors · <a href="https://data.gov.sg/open-data-licence" target="_blank" rel="noreferrer">新加坡开放数据许可</a></p>}
    {(info.history?.length??0)>1&&<ol>{info.history?.map((r,i)=>
      <li key={i}>{date(r.at)} · {i===0?'当前记录':'历史核实'}</li>)}</ol>}
 </details>
}
