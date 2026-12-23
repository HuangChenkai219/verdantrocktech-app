import {useState} from 'react'
import {Link} from 'react-router-dom'
import {CheckCircle2, Circle, ChevronRight, Database} from 'lucide-react'
import {countries,countryLabels} from './lead-routes'
import {allowedSources,sources,tasks,variants,type Grant,type Snapshot,type Task,type TaskId} from './collection-catalog'
import type {VietnamSource} from './collection-control'
import {grantName} from './useCollectionDesk'

type Props={
  task:Task;select:(key:TaskId)=>void;grants:Record<string,Grant>;locked:boolean;reason?:string
  onStart:(source:VietnamSource,refresh:boolean)=>void;onClose:()=>void;cacheOnly?:boolean
}

export function TaskForm({task,select,grants,locked,reason,onStart,onClose,cacheOnly}:Props){
  const [variant,choose]=useState<VietnamSource>('all')
  const [refresh,setRefresh]=useState(false)
  const modes=tasks.filter(t=>t.country===task.country)
  const available=allowedSources(grants)
  const source=available.length===1?available[0]:variant
  const visible=sources.filter(s=>s.tasks.includes(task.id)&&(
    task.id!=='vn'||source==='all'||s.grant===variants.find(v=>v.id===source)?.grant))
  const disabled=locked||(task.id==='vn'&&source!=='all'&&!available.some(id=>id===source))
  return <div className="desk-create">
    <div className="desk-create__body">
      <fieldset><legend>采集地区</legend>
        <div className="desk-areas">{countries.map(code=>
          <button key={code} type="button" aria-pressed={task.country===code}
            onClick={()=>{if(code!==task.country)select(tasks.find(t=>t.country===code)!.id)}}>
            {countryLabels[code]}</button>)}</div>
      </fieldset>
      <fieldset><legend>采集方式</legend>
        <div className="desk-modes">{modes.map(t=>{
          const Icon=t.id===task.id?CheckCircle2:Circle
          return <button type="button" key={t.id} aria-pressed={task.id===t.id} onClick={()=>select(t.id)}>
            <Icon size={16}/><span>{t.title}</span>
          </button>
        })}</div>
      </fieldset>
      {task.id==='vn'&&<label className="desk-field">采集来源
        <select className="select" aria-label="越南采集来源" value={source} onChange={e=>choose(e.target.value as VietnamSource)}>
          {available.length!==1&&<option value="all">全部已授权来源</option>}
          {variants.map(v=><option key={v.id} value={v.id} disabled={!available.some(id=>id===v.id)}>{v.name}</option>)}
        </select>
      </label>}
      {task.id==='myhijau'&&<label className="desk-check"><input type="checkbox" checked={refresh} onChange={e=>setRefresh(e.target.checked)}/>增量刷新，核对产品变更</label>}
      <div className="desk-preview"><h3>任务预览</h3>
        <div><strong>采集范围</strong><span>{task.scope}</span></div>
        <div><strong>数据来源</strong><ul>{visible.map(s=><li key={s.id}>
          <Database size={14}/><span>{s.title}</span><small>{grantName(grants[s.grant])}</small>
        </li>)}</ul></div>
        {task.kind==='manual'&&<div><strong>执行方式</strong><span>
          {task.id==='bca'&&cacheOnly?'仅分析本机留存，不联网、不入库。':task.id==='myhijau'&&refresh?'刷新目录并核对增量。':'手动执行，优先复用获准的本地资料。'}
          {task.id==='bca'&&!cacheOnly&&'正式写入需负责人审阅。'}
        </span></div>}
      </div>
      {reason&&<p role="status" className="desk-reason">{reason}</p>}
      {task.kind==='manual'&&<Link className="desk-link" to={task.destination}>查看{countryLabels[task.country]}正式线索</Link>}
    </div>
    <div className="desk-create__actions">
      <button type="button" className="btn" onClick={onClose}>取消</button>
      <button type="button" className="btn btn--primary" disabled={disabled} onClick={()=>onStart(source,refresh)}>{task.action}</button>
    </div>
  </div>
}

export function TaskResultPanel({task,snapshot}:{task:Task;snapshot:Snapshot}){
  const r=snapshot.result
  if(!r)return <p className="desk-muted">{snapshot.state==='idle'?'本次启动后尚未执行。':'已处理 '+snapshot.rows+' 项'}</p>
  const p=r.provincial,y=r.yellow
  return <div className="desk-result" aria-live="polite">
    <h3>{r.preview?'仅预览，未写入正式库':'本次采集结果'}</h3>
    <p>{countryLabels[task.country]}新增 {r.added} 家 · 补全 {r.enriched} 家 · 已有 {r.existing} 家</p>
    <p>本次请求 {r.requests} 次{r.cached!=null&&' · 复用 '+r.cached+' 份资料'}{r.writes!=null&&' · 写入 '+r.writes+' 家'}</p>
    {r.writes!=null&&r.writes>r.added+r.enriched&&<p>仅更新来源记录 {r.writes-r.added-r.enriched} 家，未计入新增或补全。</p>}
    {r.records!=null&&<p>读取 {r.records} 条 · 重复 {r.duplicates} 条 · 待核实 {r.review} 条 · 排除 {r.excluded} 条</p>}
    {r.online_pages!=null&&<p>直连来源共 {r.online_pages} 页（含留存） · 公开索引留存 {r.indexed_pages} 页</p>}
    {r.cities&&<details><summary>分市采集结果</summary>{Object.entries(r.cities).map(([city,row])=>
      <p key={city}>{city} · 跨来源匹配 {row.matched} 家 · 四字段齐全 {row.complete} 家 · 新增 {row.added} 家 · 补全 {row.enriched} 家</p>)}</details>}
    {r.directory_pages!=null&&<p>目录已核对 {r.directory_pages} 页 · 复用 {r.cached_pages} 页 · 待核对 {r.pending_pages} 页</p>}
    {r.notices!=null&&<p>已读取 {r.notices} 份建材公告</p>}
    {!!r.held&&<p>{task.id==='cn'?'有 '+r.held+' 家新资料存在冲突，保留原有正式记录。':'有 '+r.held+' 家缺少业务依据，保留历史记录。'}</p>}
    {p&&<p>省级名录在线读取 {p.pages-p.cached} 页 · 复用 {p.cached} 页 · 待核对 {p.pending} 页 · 待核实 {p.review} 条 · 排除 {p.excluded} 条</p>}
    {y&&<p>黄页目录 {y.pages} 页 · 在线档案 {y.records} 个 · 本地档案 {y.local} 个 · 待核对 {y.pending} 页</p>}
    {y?.denied&&<p>黄页拒绝访问，已保留进度。</p>}
    {r.entries!=null&&<p>目录 {r.entries} 条{r.visited!=null&&' · 已核对 '+r.visited+' 条'}{r.products!=null&&' · 产品 '+r.products+' 项'}{r.expired!=null&&' · 已过期 '+r.expired+' 条'}</p>}
    {r.partial&&<p>仍有未完成的页面，请稍后续采。</p>}
    {r.pending!=null&&<p>待核实 {r.pending} 家</p>}
    {r.companies!=null&&<p>去重企业 {r.companies} · 四字段齐备 {r.complete} · 登记已过期或日期不明 {r.expired} 条 · 画像依据不足 {r.outside} 条</p>}
    {r.workheads&&<p>{Object.entries(r.workheads).map(([code,n])=>code+' '+n+' 条').join(' · ')}</p>}
    {!!(r.failed_pages||r.failures)&&<p className="desk-reason">部分资料无法读取，结果仅含已核实的企业。</p>}
    <Link className="desk-link" to={task.destination}>查看正式线索 <ChevronRight size={15}/></Link>
  </div>
}
