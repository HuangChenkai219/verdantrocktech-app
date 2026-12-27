import {usePageActivity} from '../layouts/page-activity'
import {useEffect,useState} from 'react'
import {Link} from 'react-router-dom'
import {ArrowUpRight,ChevronRight,Clock3,Database,FileClock,Plus,TriangleAlert} from 'lucide-react'
import {MetricStrip} from '../components/ui/MetricStrip'
import {Drawer} from '../components/ui/Drawer'
import {PageActions} from '../layouts/PageActions'
import {connectionIdentity} from '../system/client'
import {normalizeFault} from './client'
import {controlApi} from './control-client'
import type {ApiFault} from './contracts'
import {ConnectionBar,ErrorNotice,useConnection} from './connection'
import {useSummary,type Summary as WorkerSummary} from './ExperiencePanels'
import {activityOf,sources,taskState} from './collection-catalog'
import {countryLabels,LEAD_DATABASE} from './lead-routes'
import {useCollectionDesk,type Desk} from './useCollectionDesk'
import {activeTasks,computeOverview,previousTasks,type OverviewResponse} from './overview-data'
import {LeadTrend} from './LeadTrend'
import './lead-overview.css'

type Totals=NonNullable<ReturnType<typeof computeOverview>>
const format=(n:number)=>n.toLocaleString('zh-CN')
const shortTime=(s:string)=>new Date(s).toLocaleString('zh-CN',{
  month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false,
})
function useVisibleMetrics(){
  const activity=usePageActivity()
  const [revision,refresh]=useState(0)
  const [view,setView]=useState<{data?:Totals;error?:ApiFault;loading:boolean}>({loading:true})
  useEffect(()=>{
    let closed=false
    let timer:number
    async function load(){
      await activity.ready();if(closed)return
      let delay=60000
      try{
        const {data}=await controlApi.execute<OverviewResponse>({operation:'lead_overview'})
        if(closed)return
        const next=computeOverview(data)
        if(next)setView({data:next,loading:false})
        else{
          setView({loading:true})
          delay=3000
        }
      }catch(e){
        if(!closed)setView({error:normalizeFault(e),loading:false})
      }
      if(!closed)timer=window.setTimeout(load,delay)
    }
    void load()
    return ()=>{closed=true;window.clearTimeout(timer)}
  },[revision])
  return {...view,refresh:()=>{setView({loading:true});refresh(n=>n+1)}}
}

function RegionBreakdown({data,loading}:{data?:Totals;loading:boolean}){
  return <section className="lo-panel" aria-label="地区分布">
    <div className="lo-heading">
      <h2>地区分布</h2>
      <Link className="lo-action" to={LEAD_DATABASE}>查看全部<ChevronRight size={15}/></Link>
    </div>
    {data?.countries.length?<div className="lo-regions">{data.countries.map(r=>
      <Link key={r.code} to={LEAD_DATABASE+'?scope='+r.code} className="lo-country"
        title={'查看'+countryLabels[r.code]+'正式线索'}>
        <span>{countryLabels[r.code]}</span>
        <span className="lo-track" aria-hidden><i style={{width:r.share+'%'}}/></span>
        <strong>{format(r.count)}</strong>
        <span className="lo-share">{r.share.toFixed(1)}%</span>
      </Link>)}</div>:<p className="lo-empty">{loading?'正在汇总地区…':data?'暂无可见地区':'暂未取得完整地区数据'}</p>}
  </section>
}

const providerNames:Record<string,string>={
  sg_bca:'BCA 建筑企业名录',sg_acra:'ACRA 企业登记',osm:'OpenStreetMap',overture:'Overture Maps',
}
const workerName=(provider?:string)=>providerNames[provider||'']??'采集任务'
const workerStatus=(status:string)=>taskState({state:status,rows:0})
const runLink=(id:string)=>'/leads/logs?run='+encodeURIComponent(id)
function ExecutionRows({summary,loading}:{summary:WorkerSummary|null;loading:boolean}){
  const runs=summary?.recent_runs
  if(!runs?.length)return <p className="lo-empty">{loading?'正在读取执行记录…':
    !summary||summary.worker_partial?'执行记录暂不可用':'暂无执行记录'}</p>
  return <div className="lo-table-wrap"><table aria-label="最近执行">
    <thead><tr><th>新加坡来源任务</th><th>执行状态</th><th>执行时间</th></tr></thead>
    <tbody>{runs.slice(0,5).map(r=><tr key={r.execution_id}>
      <td><Link to={runLink(r.execution_id)}>{workerName(r.provider)}</Link></td>
      <td>{workerStatus(r.status)}</td><td>{shortTime(r.created_at)}</td>
    </tr>)}</tbody>
  </table></div>
}

function LatestActivity({desk,summary,loading}:{desk:Desk;summary:WorkerSummary|null;loading:boolean}){
  const [mode,setMode]=useState<'receipts'|'runs'>('receipts')
  const receipts=desk.data?.workspace?.previous
  const rows=previousTasks(receipts??{})
  return <section className="lo-panel lo-activity" aria-label="采集动态">
    <div className="lo-heading">
      <div className="lo-tabs" role="group" aria-label="采集动态视图">
        <button className="lo-tab" aria-pressed={mode==='receipts'} onClick={()=>setMode('receipts')}>最近入库</button>
        <button className="lo-tab" aria-pressed={mode==='runs'} onClick={()=>setMode('runs')}>最近执行</button>
      </div>
      <Link className="lo-action" to={mode==='runs'?'/leads/logs':'/leads/tasks'}>
        {mode==='runs'?'运行日志':'全部任务'}<ChevronRight size={15}/></Link>
    </div>
    {mode==='runs'?<ExecutionRows summary={summary} loading={loading}/>:rows.length?
      <div className="lo-table-wrap"><table aria-label="各采集任务最近一次入库">
        <thead><tr><th>采集任务</th><th>新增</th><th>补全</th><th>入库时间</th></tr></thead>
        <tbody>{rows.map(r=><tr key={r.id}>
          <td><Link title={r.title} to={'/leads/tasks?detail='+r.id}>{r.title}</Link></td>
          <td>{r.added??'—'}</td><td>{r.enriched??'—'}</td><td>{shortTime(r.at)}</td>
        </tr>)}</tbody>
      </table></div>:<p className="lo-empty">{desk.error?'暂时无法读取入库记录':!desk.data?'正在读取入库记录…':
        receipts?'暂无已确认的入库记录':'当前版本未提供入库记录'}</p>}
  </section>
}

const issues:Record<string,string>={
  unsafe_resume:'上次请求结果未确认，请核对原记录。',response_format:'返回内容未通过校验。',request_budget:'可用请求额度不足。',
  source_rights:'请核对数据源的使用权限。',authorization_expired:'采集授权已过期。',api_http_error:'来源未返回可用资料。',
  task_timeout:'请求超时，请核对执行记录。',provider_error:'暂时无法连接数据源。',network_error:'连接中断，请核对原记录。',
}
function RunIssues({summary}:{summary:WorkerSummary|null}){
  return <div className="lo-issues">
    {!summary||summary.worker_partial?<p>执行统计暂未完整读取。</p>:
      <p>新加坡来源任务有 {summary.needs_reconciliation??'—'} 项执行待核对。下方列出最近的异常记录，历史失败可能已经处理。</p>}
    {summary?.alerts.map(r=><Link key={r.execution_id} className="lo-issue" to={runLink(r.execution_id)}>
      <span><strong>{workerName(r.provider)} · {workerStatus(r.status)}</strong>
        <small>{issues[r.error_code]??'查看原执行记录了解详情。'}</small></span>
      <span>{r.created_at&&shortTime(r.created_at)} <ArrowUpRight size={14}/></span>
    </Link>)}
    <Link className="lo-action" to="/leads/logs">查看运行日志<ChevronRight size={15}/></Link>
  </div>
}

function CollectionStatus({desk,summary}:{desk:Desk;summary:WorkerSummary|null}){
  const [drawer,open]=useState<'runs'|'sources'|null>(null)
  const schedule=desk.acra.data?.scheduler
  const scheduleText=!schedule?'—':!schedule.settings.enabled?'未启用':!schedule.host?'调度离线':
    schedule.state==='authorization_required'?'授权失效':'已启用'
  const count=summary?.worker_partial?null:summary?.needs_reconciliation
  const pending=sources.flatMap(s=>{
    const n=activityOf(desk.data,s)?.pending
    return n?[{...s,pending:n}]:[]
  })
  const links=[
    {label:'定时采集',icon:Clock3,value:scheduleText,to:'/leads/tasks?tab=schedule',
      warning:schedule?.settings.enabled&&scheduleText!=='已启用'},
    {label:'待核对执行',icon:FileClock,value:count==null?'—':count+' 项',panel:'runs' as const,warning:!!count},
    {label:'待核对来源',icon:TriangleAlert,value:desk.data?.workspace?pending.length+' 项':'—',panel:'sources' as const,warning:pending.length>0},
    {label:'数据源管理',icon:Database,value:sources.length+' 项',to:'/leads/sources'},
  ]
  return <section className="lo-panel" aria-label="采集状态">
    <div className="lo-heading"><h2>采集状态</h2></div>
    <div className="lo-status">{links.map(({label,icon:Icon,value,panel,to,warning})=>{
      const text=<><span aria-hidden className="lo-icon"><Icon size={17}/></span>
        <span>{label}</span><span className="lo-value">{value}</span><ChevronRight size={16}/></>
      return to?<Link key={label} className="lo-row" data-warning={!!warning} to={to}>{text}</Link>:
        <button key={label} className="lo-row" data-warning={!!warning} onClick={()=>open(panel!)}>{text}</button>
    })}</div>
    <Drawer open={!!drawer} onClose={()=>open(null)} width={510} title={drawer==='runs'?'执行核对与最近异常':'待核对来源'}>
      {drawer==='runs'?<RunIssues summary={summary}/>:<div className="lo-issues">
        <p>{!desk.data?.workspace?'暂时无法读取来源状态。':pending.length?
          '这些来源有请求结果尚未确认。请先核对原记录，避免重复请求。':'当前未发现待核对来源。'}</p>
        {pending.map(s=><Link className="lo-issue" key={s.id} to={'/leads/sources?source='+s.id}>
          <span><strong>{s.title}</strong><small>{countryLabels[s.country]} · {s.purpose}</small></span>
          <span>{s.pending} 次 <ChevronRight size={16}/></span>
        </Link>)}
      </div>}
    </Drawer>
  </section>
}

import {useLeadLinks} from '../crm/useLeadLinks'

function NormalOverview(){
  const links=useLeadLinks()
  const metrics=useVisibleMetrics()
  const summary=useSummary()
  const desk=useCollectionDesk({wide:false})
  const s=summary.data
  const data=metrics.data
  const countLoading=metrics.loading
  const stats=[
    {name:'正式线索',value:data?.total,countLoading},
    {name:'今日新增',value:data?.today,countLoading},
    {name:'近7日新增',value:data?.week,countLoading},
    {name:'已转客户',value:links.count,countLoading:links.loading},
    {name:'运行任务',value:activeTasks(s?.worker_partial?null:s?.active_runs,desk.data?.workspace?.tasks),
      countLoading:summary.loading||(!desk.data&&!desk.error)},
  ]
  function refresh(){
    links.refresh();metrics.refresh();summary.refresh();desk.refresh();desk.acra.refresh()
  }
  return <div className="page lead-overview" data-live-overview>
    <PageActions>
      <button className="btn" onClick={refresh}>刷新总览</button>
      <Link className="btn btn--primary" to="/leads/tasks?create=1"><Plus size={16}/>新建任务</Link>
    </PageActions>
    <ConnectionBar control/>
    <ErrorNotice error={metrics.error??summary.error??desk.error??desk.acra.error??null}/>
    <MetricStrip label="线索统计" items={stats}/>
    <div className="lo-grid">
      <LeadTrend days={data?.days} loading={metrics.loading}/>
      <RegionBreakdown data={data} loading={metrics.loading}/>
      <LatestActivity desk={desk} summary={s} loading={summary.loading}/>
      <CollectionStatus desk={desk} summary={s}/>
    </div>
  </div>
}

export function ConnectedOverview(){
  const c=useConnection()
  const normal=c.health?.startup_profile==='DEV_LOCAL_NORMAL'&&c.session?.role==='admin'&&c.session.countries.includes('SG')
  return normal?<NormalOverview key={connectionIdentity(c)}/>:<RestrictedOverview/>
}

function RestrictedOverview(){
  const summary=useSummary()
  const data=summary.data
  return <div className="page lead-overview" data-live-overview>
    <PageActions><button className="btn" onClick={summary.refresh}>刷新总览</button></PageActions>
    <ConnectionBar control/><ErrorNotice error={summary.error}/>
    <MetricStrip label="线索统计" items={[
      {name:'运行任务',value:data?.active_runs},{name:'正式线索',value:data?.formal_leads},{name:'已转客户',value:data?.converted_leads}
    ]}/>
    <div className="lo-grid">
      <section className="lo-panel"><div className="lo-heading"><h2>最近执行</h2>
        <Link className="lo-action" to="/leads/logs">运行日志<ChevronRight size={15}/></Link></div>
        <ExecutionRows summary={data} loading={summary.loading}/>
      </section>
      <section className="lo-panel"><div className="lo-heading"><h2>最近异常</h2></div>
        <RunIssues summary={data}/>
      </section>
    </div>
  </div>
}
