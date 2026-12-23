import {useEffect,useMemo,useState,type ReactNode} from 'react'
import {Link,useSearchParams} from 'react-router-dom'
import {ArrowUpRight,ArrowDown,ArrowUp,CalendarDays,ChevronRight,ClipboardList,Database,FileCheck2,FlaskConical,
  ListFilter,RefreshCw,Search,Server,Settings2,Timer,TriangleAlert,X} from 'lucide-react'
import {Drawer} from '../components/ui/Drawer'
import {Tabs} from '../components/ui/Tabs'
import {MetricStrip} from '../components/ui/MetricStrip'
import {PageActions} from '../layouts/PageActions'
import {ErrorNotice,useRead} from './connection'
import {useControlRead} from './control-client'
import {BudgetPanel,RunEvidencePanel} from './WorkerEvidencePanel'
import {countries,countryLabels} from './lead-routes'
import type {RunDto} from './contracts'
import {useCollectionRecords} from './useCollectionRecords'
import {dayKey,displayStatus,filterRecords,providerTitle,recordTitle,recordType,regionName,rowKey,runMetrics,
  summaryText,timeText,type Filters,type RecordRow} from './collection-records'
import {PageBar} from './RecordPager'
import {displayTime} from './useCollectionDesk'
import './collection-pages.css'

const pages=[{key:'runs',label:'执行记录'},{key:'requests',label:'请求明细'},{key:'events',label:'过程事件'}]
type View='runs'|'requests'|'events'
const names:Record<string,string>={completed:'已完成',failed:'失败或受阻',partial:'部分完成',pending:'待核对',
  closed:'未决已结案',running:'执行中',progress:'进度',skipped:'跳过',stopped:'暂停或停止',recorded:'已记录',unclassified:'待确认'}
const size=15
const format=(n:number)=>n.toLocaleString('zh-CN')
const dateTime=(at:string)=>displayTime(at)
function Badge({record}:{record:RecordRow}){
  const state=displayStatus(record)
  return <span className="ops-badge" data-tone={state.tone}>{state.label}</span>
}
function Summary({rows,loading,view}:{rows?:RecordRow[];loading:boolean;view:View}){
  const totals=useMemo(()=>{
    if(!rows)return
    const counts=runMetrics(rows)
    const total=(s:string)=>rows.filter(r=>displayStatus(r).state===s).length
    if(view==='requests')return [
      ['请求记录',rows.length],['成功',total('completed')],['失败',total('failed')],['待核对',total('pending')],['未决已结案',total('closed')],
    ] as const
    if(view==='events')return [
      ['过程事件',rows.length],['运行事件',rows.filter(r=>r.kind==='event').length],
      ['业务事件',rows.filter(r=>r.kind==='audit').length],['涉及执行',new Set(rows.map(r=>r.run).filter(Boolean)).size],
    ] as const
    return [['业务执行',counts.business],['已完成',counts.completed],['部分完成',counts.partial],
      ['失败或受阻',counts.failed],['待核对',counts.pending],['未决已结案',counts.closed]] as const
  },[rows,view])
  const defaults=view==='runs'?['业务执行','已完成','部分完成','失败或受阻','待核对','未决已结案']:
    view==='events'?['过程事件','运行事件','业务事件','涉及执行']:['请求记录','成功','失败','待核对','未决已结案']
  return <MetricStrip label={view==='runs'?'业务执行概览，不含隔离演练':'日志概览'}
    items={defaults.map((name,i)=>({name,value:totals?format(totals[i][1]):null,countLoading:loading}))}/>
}
function Diagnostics(){
  const process=useControlRead<Record<string,unknown>>({operation:'process_status'})
  return <div className="ops-detail">
    <div className="ops-subhead"><Server size={18}/><h3>本机进程</h3></div>
    <ErrorNotice error={process.error}/>
    <details className="ops-advanced"><summary>进程诊断</summary><pre>{JSON.stringify(process.data,null,2)}</pre></details>
    <button className="btn btn--sm" onClick={process.refresh}>刷新进程状态</button>
    <BudgetPanel/>
  </div>
}
function WorkerDetails({id}:{id:string}){
  const detail=useRead<RunDto>({operation:'run',id})
  return <>
    <ErrorNotice error={detail.error}/>
    <RunEvidencePanel id={id}/>
    <details className="ops-advanced"><summary>执行参数与检查点</summary><pre>{JSON.stringify(detail.data,null,2)}</pre></details>
  </>
}

type DetailProps={r:RecordRow;related:(view:View,run:string)=>void;byPlan:(plan:string)=>void;parent?:RecordRow;openParent:()=>void}
function Detail({r,related,byPlan,parent,openParent}:DetailProps){
  const [tech,set]=useState(false)
  const state=displayStatus(r)
  const activity=r.kind==='run'||r.kind==='manual'||r.kind==='receipt'
  const facts:[string,ReactNode][]=[
    ['国家或地区',regionName(r)],['记录类型',recordType(r)],['来源',providerTitle(r.provider)],
    [r.kind==='receipt'?'回执时间':'记录时间',dateTime(r.at)],
  ]
  if(r.started)facts.push(['开始执行',dateTime(r.started)])
  if(r.ended)facts.push(['结束时间',dateTime(r.ended)])
  if(r.started&&r.ended){
    const elapsed=Date.parse(r.ended)-Date.parse(r.started)
    if(elapsed>=0)facts.push(['执行用时',elapsed<1000?'不到 1 秒':elapsed<60000?Math.round(elapsed/1000)+' 秒':Math.round(elapsed/6000)/10+' 分钟'])
  }
  const fields:[keyof RecordRow,string][]=[['added','新增企业'],['enriched','补全企业'],['existing','已有企业'],
    ['requests','来源请求'],['processed','处理记录'],['records','来源条目'],['entries','目录条目'],['targets','目标企业'],
    ['cached','复用留存'],['matched','已匹配'],['duplicates','重复记录'],['review','待复核'],['pending','待处理'],
    ['held','暂缓'],['excluded','排除'],['failures','失败数'],['failed_pages','失败页'],['pending_pages','待续采页']]
  const numbers=fields.filter(([key])=>typeof r[key]==='number')
  return <div className="ops-detail">
    <div className="jr-title"><div><h3>{recordTitle(r)}</h3><p>{summaryText(r)}</p></div><Badge record={r}/></div>
    {r.synthetic&&<p className="jr-warn">本条属于隔离演练，不计入业务执行和正式企业成果。</p>}
    {state.state==='pending'&&<p className="jr-warn">结果尚未确认，请核对对应请求和回执，避免重复发送。</p>}
    {r.kind==='request'&&<p>这里记录的是一次请求。企业新增和补全以对应入库回执为准。</p>}
    {activity&&!!numbers.length&&<div className="jr-numbers" data-balance={numbers.length%3===1}>{numbers.map(([key,label])=>
      <div key={key}><small>{label}</small><strong>{format(r[key] as number)}</strong></div>)}</div>}
    {r.kind==='receipt'&&<p>数量来自该批次的入库回执，可能包含历史企业或跨来源补全。</p>}
    <dl className="ops-facts">{facts.map(([k,value])=><div key={k}><dt>{k}</dt><dd>{value}</dd></div>)}</dl>
    {(r.kind==='run'||r.kind==='receipt'||r.plan||parent)&&<div className="ops-links">
      {r.kind==='run'&&<button className="ops-link" onClick={()=>related('events',r.id)}>查看本次步骤<ChevronRight size={14}/></button>}
      {(r.kind==='run'||r.kind==='receipt')&&<button className="ops-link" onClick={()=>related('requests',r.id)}>关联请求<ChevronRight size={14}/></button>}
      {r.plan&&<button className="ops-link" onClick={()=>byPlan(r.plan!)}>同一计划的执行<ChevronRight size={14}/></button>}
      {parent&&<button className="ops-link" onClick={openParent}>返回对应执行<ChevronRight size={14}/></button>}
      {r.kind==='receipt'&&r.country&&<Link className="ops-link" to={'/leads/database?scope='+r.country}>查看本地区企业<ArrowUpRight size={14}/></Link>}
    </div>}
    <details className="ops-advanced" onToggle={e=>{if(e.target===e.currentTarget)set(e.currentTarget.open)}}>
      <summary>技术诊断与原始编号</summary>
      <dl className="ops-facts"><div><dt>记录编号</dt><dd>{r.id}</dd></div>
        {r.run&&<div><dt>执行关联</dt><dd>{r.run}</dd></div>}{r.plan&&<div><dt>计划编号</dt><dd>{r.plan}</dd></div>}
        <div><dt>原始状态</dt><dd>{r.status}</dd></div>{r.error&&<div><dt>诊断代码</dt><dd>{r.error}</dd></div>}
        {r.http!=null&&<div><dt>HTTP 状态</dt><dd>{r.http}</dd></div>}
        {r.cost!=null&&<div><dt>费用（美元）</dt><dd>{r.cost/1_000_000}</dd></div>}
      </dl>
      {tech&&r.kind==='run'&&<WorkerDetails id={r.id}/>}
    </details>
  </div>
}

const stateOptions=['completed','partial','failed','pending','closed','running','progress','stopped','recorded','skipped','unclassified']
export function CollectionJournal(){
  const [params,setParams]=useSearchParams()
  const [revision,refresh]=useState(0)
  const view:View=params.get('view')==='events'?'events':params.get('view')==='requests'?'requests':'runs'
  const [filters,change]=useState<Filters>({country:params.get('country')||'',provider:params.get('provider')||'',plan:params.get('plan')||''})
  const [more,expand]=useState(false)
  const [ascending,order]=useState(false)
  const [page,go]=useState(0)
  const [active,open]=useState('')
  const [diagnostics,diagnose]=useState(false)
  const [visits,visit]=useState<Set<string>>(()=>new Set([view]))
  useEffect(()=>{visit(v=>v.has(view)?v:new Set([...v,view]))},[view])
  const runs=useCollectionRecords('runs',revision)
  const requests=useCollectionRecords('requests',revision,view==='requests'||visits.has('requests'))
  const events=useCollectionRecords('events',revision,view==='events'||visits.has('events'))
  const reading={runs,requests,events}[view]
  const queryId=params.get('run')
  const rows=reading.rows
  const selected=rows?.find(r=>active?rowKey(r)===active:view==='runs'&&!!queryId&&r.id===queryId)
  const parent=selected?.run&&runs.rows?.find(r=>r.id===selected.run&&r.provider===selected.provider)||undefined
  const providers=useMemo(()=>Array.from(new Set(rows?.filter(r=>!filters.country||r.country===filters.country).map(r=>r.provider)))
    .sort((a,b)=>providerTitle(a).localeCompare(providerTitle(b),'zh-CN')),[rows,filters.country])
  const filtered=useMemo(()=>{
    const found=rows?filterRecords(rows,filters):[]
    return ascending?found.reverse():found
  },[rows,filters,ascending])
  const current=Math.max(0,Math.min(page,Math.ceil(filtered.length/size)-1))
  const changeFilters=(next:Filters)=>{change(prev=>({...prev,...next}));go(0)}
  function switchTo(next:View,query:Filters={}){
    setParams(next==='runs'?{}:{view:next},{replace:true})
    open('');go(0);order(false);expand(false);change(query)
  }
  function close(){
    open('')
    if(queryId){const p=new URLSearchParams(params);p.delete('run');setParams(p,{replace:true})}
  }
  const reset=()=>{change({});go(0);order(false);expand(false);setParams(view==='runs'?{}:{view},{replace:true})}
  const extra=!!(filters.since||filters.until||filters.mode||filters.plan||filters.run)
  const states=new Set(rows?.map(v=>displayStatus(v).state))
  const match=filters.run?runs.rows?.find(v=>v.id===filters.run):runs.rows?.find(v=>v.plan===filters.plan&&v.plan)
  const plans=useMemo(()=>[...new Map(runs.rows?.filter(r=>r.plan).map(r=>[r.plan!,r])).values()],[runs.rows])
  const load=()=>refresh(r=>r+1)
  return <div className="collection-page jr-page" data-live-page="history">
    <PageActions>
      <button className="btn btn--text" onClick={()=>diagnose(true)}><Settings2 size={15}/>高级诊断</button>
      <button className="btn" onClick={load}><RefreshCw size={15}/>刷新日志</button>
    </PageActions>
    <Summary view={view} rows={rows} loading={reading.loading}/>
    <div className="ops-tabs">
      <Tabs items={pages} activeKey={view} onChange={v=>switchTo(v as View)}/>
      <span className="ops-overline">{view==='runs'?'顶部统计不含隔离演练':view==='requests'?'每次来源请求单独记录':'包含后台步骤和业务操作'}</span>
    </div>
    <div className="ops-tools">
      <label className="ops-search"><Search size={16}/><input aria-label="搜索全部日志" placeholder="搜索任务、来源或结果"
        value={filters.text??''} onChange={e=>changeFilters({text:e.target.value})}/>
        {filters.text&&<button className="ops-clear" aria-label="清空搜索" onClick={()=>changeFilters({text:''})}><X size={14}/></button>}
      </label>
      <select className="select" aria-label="国家或地区" value={filters.country??''} onChange={e=>changeFilters({country:e.target.value,provider:''})}>
        <option value="">全部国家</option>{countries.map(k=><option value={k} key={k}>{countryLabels[k]}</option>)}
      </select>
      <select className="select" aria-label="日志来源" value={filters.provider??''} onChange={e=>changeFilters({provider:e.target.value})}>
        <option value="">全部来源</option>{providers.map(p=><option value={p} key={p}>{providerTitle(p)}</option>)}
      </select>
      <select className="select" aria-label="执行结果" value={filters.state??''} onChange={e=>changeFilters({state:e.target.value})}>
        <option value="">全部结果</option>{stateOptions.filter(k=>states.has(k)||k===filters.state).map(k=>
          <option value={k} key={k}>{view==='requests'&&k==='completed'?'成功':names[k]}</option>)}
      </select>
      <button className="btn" aria-expanded={more} data-active={extra||more} onClick={()=>expand(!more)}><ListFilter size={15}/>更多筛选</button>
      <button className="ops-link" onClick={reset}>重置</button>
    </div>
    {more&&<div className="jr-extra">
      <label><CalendarDays size={15}/>日期<input aria-label="起始日期" type="date" max={filters.until} value={filters.since||''} onChange={e=>changeFilters({since:e.target.value})}/></label>
      <label>至<input aria-label="截止日期" type="date" min={filters.since} value={filters.until||''} onChange={e=>changeFilters({until:e.target.value})}/></label>
      <select className="select" aria-label="记录范围" value={filters.mode??''} onChange={e=>changeFilters({mode:e.target.value})}>
        <option value="">全部记录</option><option value="business">业务记录</option>
        <option value="exercise">隔离演练</option>{view==='requests'&&<option value="tool">地图工具</option>}
      </select>
      <select className="select" aria-label="按计划查看执行" value={filters.plan??''} onChange={e=>changeFilters({plan:e.target.value})}>
        <option value="">全部可读计划</option>
        {plans.map(r=><option key={r.plan} value={r.plan}>{providerTitle(r.provider)} · {dayKey(new Date(r.at))} · {r.plan?.slice(0,6)}</option>)}
      </select>
    </div>}
    {extra&&<div className="jr-scope">
      <span>{[filters.run?'关联请求或事件':filters.plan?'同一计划':'',match&&recordTitle(match),
        filters.mode==='exercise'?'隔离演练':filters.mode==='business'?'业务记录':filters.mode==='tool'?'地图工具':'',
        filters.since||filters.until?[filters.since||'起始',filters.until||'至今'].join(' — '):''].filter(Boolean).join(' · ')}</span>
      {filters.run&&match&&<button className="ops-link" onClick={()=>{switchTo('runs');open(rowKey(match))}}>返回执行详情</button>}
      <button className="ops-link" aria-label="清除附加筛选" onClick={()=>changeFilters({mode:'',since:'',until:'',run:'',plan:''})}><X size={14}/></button>
    </div>}
    {queryId&&rows&&!selected&&<div className="jr-scope" role="status">未找到对应的可读执行。<button className="ops-link" onClick={close}>关闭</button></div>}
    <div className="ops-paper">
      <div className="ops-scroll" tabIndex={0} key={JSON.stringify([view,filters,current,ascending])}>
        <table className="ops-table jr-table" aria-label={pages.find(p=>p.key===view)?.label}>
          <thead><tr>
            <th aria-sort={ascending?'ascending':'descending'}><button className="jr-sort" onClick={()=>{order(!ascending);go(0)}}>时间{ascending?<ArrowUp size={13}/>:<ArrowDown size={13}/>}</button></th>
            <th>{view==='runs'?'采集任务':view==='requests'?'请求来源':'事件'}</th>
            <th>地区</th><th>结果</th><th>{view==='events'?'关联来源':'结果摘要'}</th><th aria-label="查看详情"/>
          </tr></thead>
          <tbody>{filtered.slice(current*size,(current+1)*size).map(r=>{
            const date=new Date(r.at)
            const Icon=r.synthetic?FlaskConical:r.kind==='receipt'?FileCheck2:r.kind==='request'?Database:r.trigger==='schedule'?Timer:ClipboardList
            return <tr key={rowKey(r)} onClick={()=>open(rowKey(r))} aria-selected={selected===r}>
              <td><time dateTime={r.at} title={dateTime(r.at)}>{dayKey(date)}<small>{timeText(r.at)}</small></time></td>
              <td><button className="ops-entry" title={recordTitle(r)}>
                <span className="jr-glyph" data-kind={r.synthetic?'fixture':r.kind}><Icon size={16} strokeWidth={1.7}/></span>
                <span>{recordTitle(r)}<small>{recordType(r)}</small></span>
              </button></td>
              <td>{regionName(r)}</td><td><Badge record={r}/></td>
              <td><span className="jr-summary" title={summaryText(r)}>{summaryText(r)}</span></td>
              <td><ChevronRight size={16}/></td>
            </tr>
          })}</tbody>
        </table>
        {reading.error?<div className="ops-empty"><TriangleAlert size={18}/>日志未完整载入 <button className="ops-link" onClick={load}>重新读取</button>
          <ErrorNotice error={reading.error}/></div>:
          reading.loading?<div className="ops-empty" role="status">正在读取完整记录…</div>:
          !filtered.length&&<div className="ops-empty">{filters.run?'没有与该执行直接关联的记录':'没有符合条件的记录'}
            <button className="ops-link" onClick={reset}>重置筛选</button></div>}
      </div>
      <PageBar count={rows?filtered.length:undefined} index={current} size={size} go={go}/>
    </div>
    <Drawer title={view==='runs'?'执行详情':view==='requests'?'请求详情':'事件详情'} open={!!selected} onClose={close}>
      {selected&&<Detail r={selected} key={rowKey(selected)} parent={parent}
        openParent={()=>{if(parent){switchTo('runs');open(rowKey(parent))}}}
        related={(key,run)=>switchTo(key,{run})} byPlan={plan=>switchTo('runs',{plan})}/>}
    </Drawer>
    <Drawer title="日志诊断" width={660} open={diagnostics} onClose={()=>diagnose(false)}>
      {diagnostics&&<Diagnostics/>}
    </Drawer>
  </div>
}
