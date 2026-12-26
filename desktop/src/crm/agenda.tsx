import {useEffect,useState} from 'react'
import {Link} from 'react-router-dom'
import {CalendarClock,Check,ChevronLeft,ChevronRight,CalendarDays} from 'lucide-react'
import {VisitActions} from './VisitActions'
import {ErrorNotice,useConnection} from '../api/connection'
import type {ApiFault} from '../api/contracts'
import {Drawer} from '../components/ui/Drawer'
import {Tag} from '../components/ui/Tag'
import {useCrmActions,useCrmFlow,useCrmRead,type CrmPage} from './client'
import type {Bucket} from './flow'
import {canRecord,countryNames,CountrySelect,Field,label,localDateInput,useReceiptRefresh,type Customer,type Followup} from './components'
import {moveReminder} from './reminder'
import {SiteSelect} from './CustomerForm'
import {when} from './presentation'

export type TaskBucket=Exclude<Bucket,'history'>
export type Activity=Followup & {customer_name:string;site_name?:string;can_change:boolean;is_current:boolean;reminder_flags:TaskBucket[]}
export type Agenda=CrmPage<Activity>&{counts:Record<TaskBucket,number>;as_of:string}
export type Editor={action:'note'|'visit'|'plan'|'reschedule'|'complete'|'cancel';entry?:Activity;site?:string;customer?:string}
export const bucketNames:Record<Bucket,string>={pending:'全部待办',today:'今日待办',upcoming:'即将到期',overdue:'已逾期',due:'到期提醒',history:'跟进历史'}
export const message:Record<string,string>={
  duplicate_customer:'该登记号已有客户档案，请搜索原档案并添加基地。',
  same_name_review:'存在同名客户。请先核实法人身份，确属不同法人后再确认建档。',
  duplicate_site:'同一客户的基地名称或标识重复，请检查基地。',
  duplicate_primary:'每个基地或企业整体只能有一位主要联系人。',
  site_has_history:'此基地已有跟进或拜访历史，请保留基地并更新关联资料。',
  site_not_found:'基地与当前客户不匹配，请刷新后重新选择。',
  independent_basis_required:'请注明独立取得资料的依据。',
  source_fields_denied:'原来源字段发生变化，请重新打开档案。',source_ineligible:'原资料已失效或身份待核，请核实后再操作。',
  identity_conflict:'企业身份存在冲突，请核实客户主体。',revision_conflict:'记录已更新，请关闭并刷新后重试。',
  reminder_after_due:'提醒不能晚于计划时间。',terminal_plan:'计划已完成或取消。',request_too_large:'本次内容过长，请缩减说明后重试。'
}
export function BusinessError({error}:{error:ApiFault|null}){
  return error&&message[error.code]?<p role="alert" className="notice notice--warning">{message[error.code]}</p>:<ErrorNotice error={error}/>
}

export function useAgenda(bucket:Bucket,filter:{country_code?:string;customer_id?:string;site_id?:string}={},limit=30,enabled=true){
  const scope=JSON.stringify([bucket,filter.country_code,filter.customer_id,filter.site_id])
  const [pages,setPages]=useState({scope,stack:[0]})
  const stack=pages.scope===scope?pages.stack:[0]
  const offset=stack[stack.length-1]
  const page=useCrmRead<Agenda>(enabled?{operation:'agenda',bucket,...filter,offset,limit}:null)
  function first(){setPages({scope,stack:[0]});page.refresh()}
  useReceiptRefresh(first)
  useEffect(()=>{
    if(page.data&&offset>=Number(page.data.total)&&offset>0)setPages({scope,stack:[0]})
  },[page.data,offset,scope])
  return {...page,offset,first,previous:()=>setPages({scope,stack:stack.slice(0,-1)}),
    next:()=>{const n=page.data?.next_offset;if(n!=null)setPages({scope,stack:[...stack,n]})}}
}

export function CrmDueIndicator(){
  const {session,health}=useConnection()
  const enabled=!!session&&['admin','sales','readonly'].includes(session.role)&&health?.startup_profile!=='SAFE_START'
  const {data,error}=useAgenda('due',{},1,enabled)
  if(!enabled||!data?.counts.due&&!error)return null
  const text=error?'提醒待核':'到期提醒 '+data?.counts.due
  return <Link className="crm-reminder" role="status" aria-live="polite" title={text} aria-label={text}
    to="/customers/follow?view=due&country=all"><CalendarClock size={16}/><span>{text}</span></Link>
}

export function AgendaFooter({page}:{page:ReturnType<typeof useAgenda>}){
  const result=page.data
  return <footer className="crm-pages"><span>{result?.total==null?'总量未知':'共 '+result.total+' 条'}
    {!!result?.items.length&&'　'+(page.offset+1)+'–'+(page.offset+result.items.length)}</span>
    <span className="toolbar__spacer"/>
    <button type="button" className="icon-btn" aria-label="上一页" disabled={!page.offset} onClick={page.previous}><ChevronLeft size={16}/></button>
    <button type="button" className="icon-btn" aria-label="下一页" disabled={result?.next_offset==null} onClick={page.next}><ChevronRight size={16}/></button>
  </footer>
}

export function ActivityTag({row}:{row:Activity}){
  const v=row.value
  if(!row.is_current)return <Tag>已被更新</Tag>
  if(v.status==='completed')return <Tag tone="success">{v.method==='visit'?'已拜访':'已完成'}</Tag>
  if(v.status==='cancelled')return <Tag>已取消</Tag>
  if(row.reminder_flags.includes('overdue'))return <Tag tone="danger">已逾期</Tag>
  if(row.reminder_flags.includes('due'))return <Tag tone="warning">已到提醒时间</Tag>
  return <Tag tone="primary">{v.method==='visit'?'待拜访':'待跟进'}</Tag>
}

export function ActivityCard({row,edit,canChange,showCustomer=false}:{
  row:Activity;edit:(editor:Editor)=>void;canChange:boolean;showCustomer?:boolean
}){
  const v=row.value
  const active=row.is_current&&v.status==='planned'
  const operation=v.action==='reschedule'?'已改期':v.action==='cancel'?'已取消':v.action==='complete'?'已完成':v.status==='planned'?'计划':'已记录'
  return <article className="crm-activity" data-state={v.status}>
    <header>
      <span>{when(v.status==='planned'?v.due_at:v.followed_at||row.created_at)} · {label(v.method)}{(!row.is_current||v.action==='reschedule')&&' · '+operation}</span>
      <ActivityTag row={row}/>
    </header>
    {showCustomer&&<Link className="crm-name" to={'/customers/database?country='+v.country_code+'&customer='+v.customer_id}>
      {row.customer_name}</Link>}
    <p>{row.site_name&&<strong>{row.site_name} · </strong>}{v.content}</p>
    {v.result&&<p>{v.status==='cancelled'?'取消原因':'结果'} · {v.result}</p>}
    {active&&<small>提醒 · {when(v.remind_at||v.due_at)}</small>}
    {v.next_plan&&<small>下一步 · {v.next_plan}{v.next_due_at?'　'+when(v.next_due_at):''}</small>}
    {active&&v.method==='visit'&&<VisitActions customerId={v.customer_id} siteId={v.site_id}/>}
    {active&&canChange&&row.can_change&&<div className="record-actions crm-activity-actions">
      <button className="btn btn--sm" onClick={()=>edit({entry:row,action:'complete'})}><Check size={14}/>{v.method==='visit'?'完成拜访':'完成跟进'}</button>
      <button className="btn btn--sm" onClick={()=>edit({entry:row,action:'reschedule'})}><CalendarDays size={14}/>修改计划</button>
      <button className="btn btn--sm btn--text" onClick={()=>edit({entry:row,action:'cancel'})}>取消计划</button>
    </div>}
    {active&&!row.can_change&&<small>需先核对客户身份与资料权限。</small>}
  </article>
}

const channels=['phone','wechat','email','meeting','visit','other']
const titles={note:'记录跟进',visit:'安排拜访',plan:'安排跟进',reschedule:'修改计划',complete:'完成跟进',cancel:'取消计划'}
function Channel({value,set,title}:{value:string;set:(v:string)=>void;title:string}){
  return <Field title={title}><select aria-label={title} className="select" value={value} onChange={e=>set(e.target.value)}>
    {channels.map(c=><option key={c} value={c}>{label(c)}</option>)}
  </select></Field>
}
function DateField({value,set,title}:{value:string;set:(v:string)=>void;title:string}){
  return <Field title={title}><input aria-label={title} type="datetime-local" className="input" value={value} onChange={e=>set(e.target.value)}/></Field>
}
function iso(v:string){return v?new Date(v).toISOString():null}

export function ActivityEditor({editor,country,close}:{editor:Editor;country:string;close:()=>void}){
  const {action,entry}=editor
  const prior=entry?.value
  const planned=action==='plan'||action==='visit'||action==='reschedule'
  const result=action==='note'||action==='complete'
  const [id,select]=useState(prior?.customer_id||editor.customer||'')
  const [site,base]=useState<string|null>(prior?.site_id||editor.site||null)
  const [search,query]=useState('')
  const [market,chooseMarket]=useState(country)
  const [offset,go]=useState(0)
  const [method,channel]=useState(prior?.method||(action==='visit'?'visit':'phone'))
  const [content,describe]=useState(prior?.content||'')
  const [outcome,record]=useState('')
  const [time,schedule]=useState(localDateInput(planned&&prior?prior.due_at:new Date(Date.now()+(planned?86400000:0)).toISOString()))
  const [alert,remind]=useState(localDateInput(planned?prior?.remind_at:null))
  const [next,arrange]=useState('')
  const [nextMethod,setMethod]=useState('phone')
  const [nextTime,plan]=useState('')
  const [nextAlert,warn]=useState('')
  const [validation,explain]=useState('')
  const [sent,mark]=useState(false)
  const account=useCrmRead<Customer>(id?{operation:'customer',id}:null)
  const customer=account.data?.value
  const cc=prior?.country_code||customer?.country_code||market
  const actions=useCrmActions(cc)
  const customers=useCrmRead<CrmPage<Customer>>(!prior&&!editor.customer&&cc?
    {operation:'customers',country_code:cc,text:search,offset}:null)
  const {flow,state,locked}=useCrmFlow()
  const visit=method==='visit'
  const title=action==='complete'&&visit?'完成拜访':titles[action]
  const canWrite=!!customer&&canRecord(customer)&&actions.has(entry?'change_followup':'create_followup')
  async function save(){
    if(!canWrite||!customer||locked)return
    if(action!=='cancel'&&!time)return explain('请填写时间。')
    if(!content.trim())return explain('请填写本次内容。')
    if(action==='complete'&&!outcome.trim())return explain('请记录本次结果。')
    if(planned&&alert&&alert>time)return explain('提醒不能晚于计划时间。')
    if(result&&nextTime&&!next.trim())return explain('请填写下一步计划。')
    if(result&&nextAlert&&(!nextTime||nextAlert>nextTime))return explain('请核对下次跟进时间及提醒时间。')
    const following={next_method:nextMethod,next_plan:next,next_due_at:iso(nextTime),next_remind_at:iso(nextAlert)}
    explain('');mark(true)
    const operation_id=crypto.randomUUID()
    if(entry){
      const body=action==='reschedule'?{action,content,due_at:iso(time),remind_at:iso(alert)}:
        action==='cancel'?{action,result:outcome}:{action,result:outcome,followed_at:iso(time),...following}
      await flow.submit({operation:'change_followup',id:entry.id,expected_revision:entry.revision,operation_id,body})
    }else{
      await flow.submit({operation:'create_followup',operation_id,body:{
        customer_id:id,site_id:site,method,content,owner_id:customer.owner_id,due_at:iso(time),
        ...(planned?{status:'planned',remind_at:iso(alert)}:{status:'completed',result:outcome,followed_at:iso(time),...following})
      }})
    }
    if(!flow.state.error&&!flow.state.pending)close()
  }
  return <Drawer open title={title} width={574} onClose={()=>{if(!state.busy)close()}} footer={<>
    <button className="btn" onClick={close} disabled={state.busy}>返回</button>
    <button className={action==='cancel'?'btn btn--danger':'btn btn--primary'} disabled={!canWrite||locked} onClick={()=>void save()}>
      {state.busy?'保存中…':action==='cancel'?'确认取消':action==='reschedule'?'保存修改':action==='complete'?'确认完成':planned?'保存计划':'保存跟进'}
    </button></>}>
    <div className="crm-editor">
      {prior||editor.customer?<div className="crm-meta"><strong>{customer?.name||'正在读取客户…'}</strong>
        <span>{countryNames[cc]||cc}</span>{entry?.site_name&&<span>{entry.site_name}</span>}</div>:<>
        <Field title="客户地区"><CountrySelect country={market} onChange={value=>{
          chooseMarket(value);select('');base(null);query('');go(0)
        }}/></Field>
        <Field title="搜索客户"><input className="input" aria-label="搜索跟进客户" value={search} placeholder="企业、联系人或基地" maxLength={200}
          onChange={e=>{query(e.target.value);go(0);select('');base(null)}}/></Field>
        <Field title="选择客户"><select className="select" aria-label="跟进客户" value={id}
          onChange={e=>{select(e.target.value);base(null)}}><option value="">请选择</option>
          {customers.data?.items.map(c=><option key={c.id} value={c.id} disabled={!canRecord(c.value)}>{c.value.name}</option>)}
        </select></Field>
        {(offset>0||customers.data?.next_offset!=null)&&<div className="crm-inline">
          <button className="btn" disabled={!offset} onClick={()=>{select('');base(null);go(Math.max(0,offset-100))}}>上一页</button>
          <button className="btn" disabled={customers.data?.next_offset==null} onClick={()=>{select('');base(null);go(customers.data!.next_offset!)}}>下一页</button>
        </div>}
      </>}
      <ErrorNotice error={account.error||customers.error}/>
      {customer&&!canRecord(customer)&&<p role="alert">请先核对客户身份与资料权限。</p>}
      {!prior&&<SiteSelect title="本次所属基地" sites={customer?.sites||[]} value={site} onChange={base}/>}
      {!prior&&action!=='visit'&&<Channel value={method} set={channel} title="跟进方式"/>}
      {prior&&!planned?<p className="crm-original">{when(prior.due_at)} · {prior.content}</p>:
        <Field title={visit?'拜访目的':'跟进内容'}><textarea className="input" rows={3} aria-label={visit?'拜访目的':'跟进内容'}
          value={content} maxLength={5000} onChange={e=>describe(e.target.value)}/></Field>}
      {action!=='cancel'&&<div className="crm-form-grid">
        <DateField title={planned?(visit?'拜访时间':'计划时间'):'实际时间'} value={time} set={value=>{
          if(planned)remind(moveReminder(time,alert,value))
          schedule(value)
        }}/>
        {planned&&<DateField title="提醒时间" value={alert} set={remind}/>}
      </div>}
      {planned&&<p className="crm-help">按本机时间显示。提醒留空时按计划时间提醒，改期自动保留提前量。</p>}
      {!planned&&<Field title={action==='cancel'?'取消原因':visit?'拜访结果':'沟通结果'}>
        <textarea className="input" rows={2} aria-label={action==='cancel'?'取消原因':visit?'拜访结果':'沟通结果'}
          maxLength={5000} value={outcome} onChange={e=>record(e.target.value)}/></Field>}
      {result&&<section className="crm-section">
        <strong>下一步计划</strong>
        <Field title="下次内容"><input className="input" aria-label="下一步计划" value={next} maxLength={5000} onChange={e=>arrange(e.target.value)}/></Field>
        <Channel title="下次方式" value={nextMethod} set={setMethod}/>
        <div className="crm-form-grid">
          <DateField title="下次跟进时间" value={nextTime} set={value=>{
            warn(moveReminder(nextTime,nextAlert,value));plan(value)
          }}/>
          <DateField title="下次提醒时间" value={nextAlert} set={warn}/>
        </div><p className="crm-help">填写下次跟进时间后，一并加入待办。留空只保存文字计划。</p>
      </section>}
      {validation&&<p role="alert" className="notice notice--warning">{validation}</p>}
      {sent&&<BusinessError error={state.error}/>}
    </div>
  </Drawer>
}
