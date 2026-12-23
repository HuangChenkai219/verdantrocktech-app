import {useEffect,useState} from 'react'
import {Link,useSearchParams} from 'react-router-dom'
import {ChevronRight,Globe2,Search} from 'lucide-react'
import {Drawer} from '../components/ui/Drawer'
import {MetricStrip} from '../components/ui/MetricStrip'
import {PageActions} from '../layouts/PageActions'
import {ErrorNotice} from './connection'
import {countries,countryLabels} from './lead-routes'
import {activityOf,sources,tasks,type Source,type Activity} from './collection-catalog'
import {displayTime,grantName,useCollectionDesk} from './useCollectionDesk'
import './collection-desk.css'

const summaryLabel=(a?:Activity)=>!a?'暂无记录':a.pending?'有待核对':a.errors?(a.ok?'部分成功':'读取受阻'):'有成功记录'

export function SourceDirectory(){
  const desk=useCollectionDesk()
  const [params,setParams]=useSearchParams()
  const [selected,select]=useState<Source>()
  const [word,search]=useState('')
  const [country,area]=useState('')
  const [purpose,choose]=useState('')
  const [status,setStatus]=useState('')
  useEffect(()=>{
    const initial=sources.find(s=>s.id===params.get('source'))
    if(initial){select(initial);const q=new URLSearchParams(params);q.delete('source');setParams(q,{replace:true})}
  },[params,setParams])
  const label=(s:Source)=>s.grant==='sg_sites'?'逐次审阅':grantName(desk.grants[s.grant])
  const subset=sources.filter(s=>(!country||country===s.country)&&(!purpose||s.purpose===purpose)&&
    (!status||status===label(s))&&[s.title,s.purpose,s.use,countryLabels[s.country]].join(' ').toLowerCase().includes(word.trim().toLowerCase()))
  const grant=selected&&desk.grants[selected.grant]
  const activity=selected&&activityOf(desk.data,selected)
  const count=(known:string[])=>desk.data?sources.filter(s=>known.includes(label(s))).length:null
  return <section className="desk desk-sources" data-lead-ops="sources">
    <PageActions><button className="btn" onClick={()=>{desk.refresh();desk.acra.refresh();desk.wide.refresh()}}>刷新资料</button></PageActions>
    <MetricStrip label="来源概览" items={[
      {name:'数据源总数',value:sources.length},{name:'已授权',value:count(['已授权'])},
      {name:'需核对授权',value:count(['未授权','已过期','已撤销','范围不符','使用受限','待核实'])},
      {name:'覆盖国家或地区',value:new Set(sources.map(s=>s.country)).size}]}/>
    <ErrorNotice error={desk.error??desk.acra.error}/>
    <div className="desk-controls">
      <label className="desk-search"><Search size={16}/><input aria-label="搜索数据源" value={word} onChange={e=>search(e.target.value)} placeholder="搜索数据源或用途"/></label>
      <select aria-label="来源国家或地区" value={country} onChange={e=>area(e.target.value)}>
        <option value="">全部国家</option>{countries.map(c=><option key={c} value={c}>{countryLabels[c]}</option>)}
      </select>
      <select aria-label="来源用途" value={purpose} onChange={e=>choose(e.target.value)}>
        <option value="">全部用途</option>{[...new Set(sources.map(s=>s.purpose))].map(p=><option key={p}>{p}</option>)}
      </select>
      <select aria-label="授权状态" value={status} onChange={e=>setStatus(e.target.value)}>
        <option value="">全部授权状态</option>{[...new Set([...sources.map(label),status].filter(Boolean))].map(v=><option key={v}>{v}</option>)}
      </select>
      <span className="desk-count">共 {subset.length} 项</span>
    </div>
    <div className="desk-table">
      <table><thead><tr><th>数据源</th><th>国家或地区</th><th>用途</th><th>授权状态</th><th>读取情况</th><th aria-label="详情"/></tr></thead>
      <tbody>{subset.map(s=>{
        const a=activityOf(desk.data,s)
        return <tr key={s.id} data-source={s.id} onClick={()=>select(s)}>
          <td><button className="desk-title"><Globe2 size={17}/><span>{s.title}<small>{s.use}</small></span></button></td>
          <td>{countryLabels[s.country]}</td><td>{s.purpose}</td>
          <td><span className="desk-state" data-tone={label(s)==='已授权'?'green':label(s)==='已过期'?'amber':'muted'}>{label(s)}</span></td>
          <td className="desk-secondary">{!desk.data?'—':summaryLabel(a)}{s.readOnly&&s.country==='cn'?' · 暂停扩量':''}</td>
          <td><ChevronRight size={16}/></td>
        </tr>
      })}</tbody></table>
      {!subset.length&&<p className="desk-empty">没有匹配的数据源</p>}
    </div>
    <small className="desk-muted">授权状态和历史读取结果分开显示。点击来源可查看使用范围、共享额度和关联任务。</small>
    <Drawer open={!!selected} title="来源详情" onClose={()=>select(undefined)}>
      {selected&&<div className="desk-detail">
        <h3>{selected.title}</h3><p>{selected.use}</p>
        <dl>{[['国家或地区',countryLabels[selected.country]],['用途',selected.purpose],['授权状态',label(selected)],
              ['有效期至',displayTime(grant?.until)],['每日额度',grant?.daily!=null?grant.daily+' 次':'—'],
              ['最近请求',displayTime(activity?.latest)],['今日请求（UTC）',activity?.today??'—'],['累计请求',activity?.n??'—'],
              ['成功 / 异常 / 待核对',activity?[activity.ok,activity.errors,activity.pending].join(' / '):'—'],
              ['累计费用（美元）',activity?activity.cost/1000000:'—']]
          .map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
        {grant?.daily!=null&&sources.filter(s=>s.grant===selected.grant).length>1&&
          <p className="desk-muted">以下来源共用同一额度：{sources.filter(s=>s.grant===selected.grant).map(s=>s.title).join('、')}</p>}
        <h3>关联任务</h3>
        {selected.tasks.map(id=><Link className="desk-link" key={id} to={'/leads/tasks?task='+id}>
          {tasks.find(t=>t.id===id)?.title}<ChevronRight size={15}/></Link>)}
        {!selected.tasks.length&&<p className="desk-muted">{selected.country==='cn'?'已暂停该地区扩量，已核实的正式线索仍可在授权期内查看。':'该来源按原业务流程使用，无独立启动入口。'}</p>}
        <Link className="desk-link" to="/leads/logs">查看运行日志</Link>
      </div>}
    </Drawer>
  </section>
}
