import {useState} from 'react'
import {Link} from 'react-router-dom'
import {collectionApi} from './collection-control'
import {CN_LEAD_DATABASE} from './lead-routes'
import {busy,useRegionalCollection} from './useRegionalCollection'
import type {MalaysianLead} from './MyHijau'

export type ChinaLead=Omit<MalaysianLead,'cream'|'cidb'> & {
  country_code:'CN'
  sources:string[]
  attribution:string
  uscc?:string
  sites?:string[]
  phones?:string[]
  evidence_type?:string
  province?:string
  city?:string
  cities?:string[]
}

type Result={
  added:number,enriched:number,existing:number,requests:number,failures:number,targets:number,
  writes:number,records:number,duplicates:number,review:number,excluded:number,cached:number
}
type State={
  authorized:boolean
  items:ChinaLead[]
  task:{operation_id?:string,state:string,rows:number,error?:string,result?:Result}
}

export function useChina(enabled:boolean,database=false){
  return useRegionalCollection<State>('china_leads',enabled,database)
}

export function China({stopped=false}:{stopped?:boolean}){
  const {data,readError,refresh}=useChina(true)
  const [sending,send]=useState(false)
  const [unconfirmed,mark]=useState<string>()
  const pending=unconfirmed&&data?.task.operation_id!==unconfirmed
  const canStart=data?.authorized&&!stopped&&!sending&&!busy(data)&&!pending
  async function start(){
    if(!canStart)return
    const key=crypto.randomUUID()
    send(true)
    try{
      await collectionApi.execute({operation:'china_collect',operation_id:key})
      mark(undefined)
    }catch{mark(key)}
    finally{send(false);refresh()}
  }
  const result=data?.authorized&&data.task.state==='completed'?data.task.result:undefined
  return <section className="task-preview" aria-label="中国大陆采集">
    <h3>中国大陆 · 广东预拌混凝土名录</h3>
    <p>核对云浮、湛江住建部门公开资料，区分在产记录和资质记录，同一企业的多个站点合并展示。</p>
    {stopped&&<p role="status">工作区已停止派发。</p>}
    {data&&!data.authorized&&<p role="status">请由负责人核对中国大陆来源授权。</p>}
    {busy(data)&&<p role="status">正在核对中国大陆资料，已处理 {data?.task.rows} 项。</p>}
    {result&&<div role="status">
      <p>中国大陆新增 {result.added} 家 · 补全 {result.enriched} 家 · 已有 {result.existing} 家</p>
      <p>读取 {result.records} 条 · 重复 {result.duplicates} 条 · 待核实 {result.review} 条 · 排除 {result.excluded} 条</p>
      <p>本次请求 {result.requests} 次 · 复用 {result.cached} 份资料 · 写入 {result.writes} 家</p>
      {!!result.failures&&<p>部分资料无法读取，结果仅含已核实的企业。</p>}
    </div>}
    {(readError||pending||data?.task.error)&&<p role="alert">请先刷新核对中国大陆任务结果。<button className="btn" onClick={refresh}>刷新状态</button></p>}
    <div className="toolbar">
      <button className="btn" disabled={!canStart} onClick={()=>void start()}>中国大陆一键采集</button>
      <Link className="btn btn--text" to={CN_LEAD_DATABASE}>查看中国大陆正式线索</Link>
    </div>
  </section>
}
