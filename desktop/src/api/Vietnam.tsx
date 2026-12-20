import {useState} from 'react'
import {busy,useRegionalCollection} from './useRegionalCollection'
import {Link} from 'react-router-dom'
import {collectionApi,type VietnamSource} from './collection-control'
import {VN_LEAD_DATABASE} from './lead-routes'
import type {MalaysianLead} from './MyHijau'

export type VietnamLead=Omit<MalaysianLead,'cream'|'cidb'> & {country_code:'VN',sources:string[],attribution:string,tax_id?:string}
type Source=Exclude<VietnamSource,'all'>
const sources: {value:Source,label:string}[]=[
  {value:'provincial',label:'仅越南省级名录'},
  {value:'yellow',label:'仅越南黄页'},
  {value:'materials',label:'工贸部与建材公告'},
]
type Result={
  added:number,enriched:number,existing:number,requests:number,failures:number,notices?:number,
  directory_pages?:number,cached_pages?:number,pending_pages?:number,held?:number,
  yellow?:{pages:number,records:number,local:number,pending:number,denied:boolean},
  provincial?:{pages:number,records:number,local:number,pending:number,cached:number,review:number,excluded:number},
}
type State=Partial<Record<Source,boolean>>&{
  authorized:boolean,items:VietnamLead[],task:{state:string,rows:number,error?:string,result?:Result}
}
export function useVietnam(enabled:boolean,database=false){
  return useRegionalCollection<State>('vietnam_leads',enabled,database)
}

export function Vietnam(){
  const {data,readError,refresh}=useVietnam(true)
  const [sending,send]=useState(false)
  const [selection,choose]=useState('all')
  const available=sources.filter(({value})=>data?.[value])
  const source=available.length===1?available[0].value:
    available.length>1&&selection==='all'?'all':available.find(({value})=>value===selection)?.value
  const [unconfirmed,mark]=useState(false)
  async function start(){
    if(sending||busy(data)||!data?.authorized||!source)return
    send(true)
    try{
      await collectionApi.execute({operation:'vietnam_collect',operation_id:crypto.randomUUID(),source})
      mark(false)
    }catch{mark(true)}
    finally{send(false);refresh()}
  }
  const result=data?.task.result
  const provincial=result?.provincial
  return <section className="task-preview" aria-label="越南采集">
    <h3>越南企业采集</h3>
    <p>优先续采缺页，复用有效资料，按企业合并不同来源的记录。</p>
    {available.length===1&&<p>采集来源 · {available[0].label}</p>}
    {available.length>1&&<label>采集来源 <select aria-label="越南采集来源" disabled={sending||busy(data)} value={source??''} onChange={e=>choose(e.target.value)}>
      {!source&&<option value="" disabled>请选择来源</option>}
      <option value="all">全部已授权来源</option>
      {available.map(({value,label})=><option key={value} value={value}>{label}</option>)}
    </select></label>}
    {provincial&&<div role="status">
      <p>省级名录在线读取 {provincial.pages-provincial.cached} 页 · 复用 {provincial.cached} 页 · 待核对 {provincial.pending} 页</p>
      <p>名录记录 {provincial.records} 条 · 本地样本 {provincial.local} 条 · 待核实 {provincial.review} 条 · 排除 {provincial.excluded} 条</p>
    </div>}
    {result?.yellow&&<p role="status">黄页在线目录 {result.yellow.pages} 页 · 在线档案 {result.yellow.records} 个 · 本地档案 {result.yellow.local} 个 · 待核对 {result.yellow.pending} 页</p>}
    {result?.yellow?.denied&&<p role="status">黄页拒绝访问，已保留进度。请确认来源恢复开放后再续采。</p>}
    {data&&!data.authorized&&<p role="status">请由负责人核对越南来源授权。</p>}
    {busy(data)&&<p role="status">正在核对越南资料，已处理 {data?.task.rows} 项。</p>}
    {result&&<p role="status">越南新增 {result.added} 家 · 补全 {result.enriched} 家 · 已有 {result.existing} 家 · 本次请求 {result.requests} 次</p>}
    {result?.directory_pages!==undefined&&<p role="status">目录已核对 {result.directory_pages} 页 · 复用 {result.cached_pages} 页 · 待核对 {result.pending_pages} 页</p>}
    {!!result?.held&&<p role="status">重新核对后有 {result.held} 家缺少目标业务依据，已保留历史记录。</p>}
    {result?.notices!==undefined&&<p role="status">已读取 {result.notices} 份建材公告 · 正式线索 {data?.items.length} 家</p>}
    {!!result?.failures&&<p role="status">部分页面未取得可用资料，结果仅含已核实的企业。</p>}
    {(readError||unconfirmed||data?.task.error)&&<p role="alert">请核对越南来源及任务结果。<button className="btn" onClick={refresh}>刷新状态</button></p>}
    <div className="toolbar">
      <button className="btn" disabled={sending||busy(data)||!data?.authorized||!source} onClick={()=>void start()}>越南一键采集</button>
      <Link className="btn btn--text" to={VN_LEAD_DATABASE}>查看越南正式线索</Link>
    </div>
  </section>
}
