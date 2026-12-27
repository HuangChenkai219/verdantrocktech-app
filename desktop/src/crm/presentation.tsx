import type {ReactNode} from 'react'
import {Link} from 'react-router-dom'
import {ArrowUpRight, ChevronLeft, ChevronRight} from 'lucide-react'
import {MetricStrip} from '../components/ui/MetricStrip'
import {Tag} from '../components/ui/Tag'
import {label, type Statistics} from './components'
import type {CrmPage} from './client'
import '../api/lead-overview.css'

export function when(value?:string|null, withTime=true){
  if(!value || !Number.isFinite(Date.parse(value)))return '—'
  return new Date(value).toLocaleString('zh-CN',{
    year:'numeric',month:'2-digit',day:'2-digit',
    ...(withTime?{hour:'2-digit',minute:'2-digit',hour12:false}:{})
  })
}

export function money(amount:string,currency:string){
  const n=Number(amount)
  return Number.isFinite(n)?n.toLocaleString('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2})+' '+currency:'—'
}

export function CustomerMetrics({data,loading}:{data:Statistics|null;loading:boolean}){
  return <MetricStrip label="客户统计" items={[
    {name:'客户总数',value:data?.customers,countLoading:loading},
    {name:'跟进记录',value:data?.followups,countLoading:loading},
    {name:'商机总数',value:data?.opportunities,countLoading:loading},
    {name:'已成交商机',value:data?.stages.won,countLoading:loading},
  ]}/>
}

export function RelStatus({value}:{value:string}){
  return <Tag tone={value==='active'||value==='completed'||value==='won'?'success':
    value==='lost'?'danger':value==='inactive'?'neutral':value==='planned'?'warning':'primary'}>{label(value)}</Tag>
}

export function Panel({title,to,action,children}:{title:string;to?:string;action?:string;children:ReactNode}){
  return <section className="lo-panel" aria-label={title}>
    <div className="lo-heading"><h2>{title}</h2>
      {to&&<Link className="lo-action" to={to}>{action||'查看全部'}<ArrowUpRight size={15}/></Link>}
    </div>{children}
  </section>
}

type Item={key:string;title:string;count:number;to?:string}
export function Bars({items,total}:{items:Item[];total?:number|null}){
  if(total==null)return <p className="lo-empty">暂未取得完整统计</p>
  if(!items.length)return <p className="lo-empty">暂无记录</p>
  return <div className="crm-bars">{items.map(({key,title,count,to})=>{
    const share=total?count/total:0
    const row=<><span title={title}>{title}</span><span className="lo-track"><i style={{width:share*100+'%'}}/></span>
      <strong>{count.toLocaleString('zh-CN')}</strong><small>{total?(share*100).toFixed(1)+'%':'—'}</small></>
    return to?<Link key={key} to={to}>{row}</Link>:<div key={key}>{row}</div>
  })}</div>
}

export function PageFooter({page,offset,setOffset,note}:{page:CrmPage<unknown>|null;offset:number;setOffset:(v:number)=>void;note?:string}){
  const size=page?.items.length??0
  return <footer className="crm-pages">
    <span>{page?.total==null?'总量未知':'共 '+page.total+' 条'}{size?'　'+(offset+1)+'–'+(offset+size):''}</span>
    {(note||page?.partial)&&<span>{note||'仅显示当前可读记录'}</span>}
    <span className="toolbar__spacer"/>
    <button type="button" className="icon-btn" aria-label="上一页" disabled={!offset} onClick={()=>setOffset(Math.max(0,offset-100))}><ChevronLeft size={16}/></button>
    <button type="button" className="icon-btn" aria-label="下一页" disabled={page?.next_offset==null} onClick={()=>{if(page?.next_offset!=null)setOffset(page.next_offset)}}><ChevronRight size={16}/></button>
  </footer>
}

const events:Record<string,string>={
  'customer.create':'建立档案','customer.convert':'从线索建档','customer.update':'更新资料',
  'customer.assign':'批量分配负责人','customer.recycle':'移入回收站','customer.restore':'恢复档案',
  'owner.transfer':'变更负责人','opportunity.create':'新建商机','opportunity.update':'更新商机',
}
export function HistoryRows({rows}:{rows?:{id:number;action:string;at:string}[]}){
  return <div className="crm-events">{rows?.map(r=><div key={r.id}>
    <strong>{events[r.action]||'更新记录'}</strong><span>{when(r.at)}</span>
  </div>)}
  {rows&&!rows.length&&<p className="lo-empty">暂无历史记录</p>}</div>
}
