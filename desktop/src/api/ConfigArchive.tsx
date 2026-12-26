import {useEffect,useMemo,useState} from 'react'
import {ChevronRight,FileClock,Search,Settings2} from 'lucide-react'
import {Drawer} from '../components/ui/Drawer'
import {ErrorNotice} from './connection'
import {configurationApi,useConfigRead} from './config-client'
import {CONFIG_KINDS,type Configuration,type ConfigKind} from './config-flow'
import type {ApiPage} from './contracts'
import {countryLabels,type Country} from './lead-routes'
import {displayTime} from './useCollectionDesk'
import {recordTitle,regionName,summaryText,type RecordRow} from './collection-records'
import {useCollectionRecords} from './useCollectionRecords'
import {PageBar} from './RecordPager'

const kinds:Record<ConfigKind,string>={
  country:'国家',region:'地区',industry:'行业优先级',keyword:'关键词',search_rule:'搜索规则',provider:'数据源',execution_policy:'执行策略',
}
type Entry={id:string;name:string;region:string;type:string;at:string;summary:string;record?:RecordRow;draft?:Configuration}
function asDraft(draft:Configuration):Entry{
  const {value,id,updated_at:at}=draft
  const name=String(value.name??value.provider??(Array.isArray(value.terms)?value.terms.join('、'):value.key??'配置草稿'))
  const country=String(value.country_code||value.code||'').toLowerCase() as Country
  const type=draft.kind.slice('configuration:'.length) as ConfigKind
  return {id,name,type,at,region:countryLabels[country]||'通用',summary:draft.effective?'已生效':value.enabled?'草稿启用':'草稿停用',draft}
}
function ArchiveDetail({entry}:{entry:Entry}){
  const d=entry.draft,r=entry.record
  const maintenance=r?.action==='reserve'||r?.action==='unreserve'||r?.action==='settings'
  const [offset,setOffset]=useState(0)
  const history=useConfigRead<ApiPage<Record<string,unknown>>>(d?{operation:'history',id:d.id,offset}:null)
  const activation=useConfigRead<{effective:boolean;blocked_reasons:string[]}>(d?{operation:'activation',id:d.id}:null)
  const labels:Record<string,string>={name:'配置名称',code:'国家代码',level:'层级',language:'语言',terms:'关键词',priority:'优先级',exclusions:'排除词'}
  return <div className="ops-detail">
    <h3>{entry.name}</h3>
    <dl className="ops-facts">
      <div><dt>范围</dt><dd>{entry.region}</dd></div>
      <div><dt>记录时间</dt><dd>{displayTime(entry.at)}</dd></div>
      <div><dt>类别</dt><dd>{d?kinds[entry.type as ConfigKind]+' · 通用配置':maintenance?'线索自动维护':'授权或参数变更'}</dd></div>
      {d&&<><div><dt>版本</dt><dd>{d.revision}</dd></div>
        <div><dt>运行状态</dt><dd>{(activation.data?.effective??d.effective)?'已生效':'未生效'}</dd></div>
        {Object.entries(labels).filter(([key])=>d.value[key]!=null).map(([key,name])=>
          <div key={key}><dt>{name}</dt><dd>{Array.isArray(d.value[key])?(d.value[key] as unknown[]).join('、')||'无':String(d.value[key])}</dd></div>)}</>}
      {r?.action==='schedule'&&<><div><dt>计划状态</dt><dd>{r.enabled==null?'未记录':r.enabled?'启用':'关闭'}</dd></div>
        <div><dt>调度来源</dt><dd>{r.joint?'ACRA 与 Overture':'ACRA'}</dd></div>
        <div><dt>设定时间</dt><dd>{r.times?.join('、')||'未记录'} {r.zone}</dd></div></>}
      {(r?.action==='options'||r?.action==='settings')&&<div><dt>参数</dt><dd>{entry.summary}</dd></div>}
      {r?.quota!=null&&<div><dt>该次设置额度</dt><dd>{r.quota} 次</dd></div>}
      {r?.until&&<div><dt>{r.action==='reserve'?'计划执行时间':'记录有效期至'}</dt><dd>{displayTime(r.until)}</dd></div>}
      {r?.retention_days!=null&&<div><dt>留存上限</dt><dd>{r.retention_days} 天</dd></div>}
    </dl>
    <p>{d?'通用草稿与当前采集参数分别保存。演练内容不参与正式采集。':
      maintenance?'这是操作时的设置记录。当前预约和最近执行结果请在「采集任务 → 定时采集」中核对。':
      r?.action==='navigation'?'仅限单家企业的地图导航。使用时重新核对有效期和所选场所，不传电脑位置。':
      '此处保留变更当时的记录。当前可用范围请在「采集范围」中查看。'}</p>
    {d&&<>
      <ErrorNotice error={history.error||activation.error}/>
      <details className="ops-advanced"><summary>配置版本与诊断</summary>
        <pre>{JSON.stringify({configuration:d.value,activation:activation.data,history:history.data?.items},null,2)}</pre>
        <div className="toolbar">
          <button className="btn btn--sm" disabled={!offset} onClick={()=>setOffset(Math.max(0,offset-(history.data?.limit||100)))}>上一页</button>
          <button className="btn btn--sm" disabled={history.data?.next_offset==null} onClick={()=>setOffset(history.data!.next_offset!)}>下一页</button>
        </div>
      </details>
    </>}
  </div>
}
export function ConfigArchive({revision,initialKind,provider}:{revision:number;initialKind:string;provider:string}){
  const [word,setWord]=useState(provider)
  const [kind,choose]=useState<string>(Object.prototype.hasOwnProperty.call(kinds,initialKind)?initialKind:'')
  const [page,go]=useState(0)
  const [target,select]=useState<string>()
  const changes=useCollectionRecords('changes',revision)
  const [drafts,setDrafts]=useState<Configuration[]>()
  const [failed,fail]=useState<string[]>([])
  useEffect(()=>{
    let closed=false
    setDrafts(undefined);fail([]);select(undefined)
    void Promise.allSettled(CONFIG_KINDS.map(k=>configurationApi.directory(k))).then(result=>{
      if(closed)return
      setDrafts(result.flatMap(v=>v.status==='fulfilled'?v.value:[]))
      fail(result.flatMap((v,i)=>v.status==='rejected'?[kinds[CONFIG_KINDS[i]]]:[]))
    })
    return()=>{closed=true}
  },[revision])
  const combined=useMemo(()=>{
    const rows:Entry[]=(changes.rows??[]).map(record=>({
      id:record.id,name:recordTitle(record),type:'change',at:record.at,region:regionName(record),
      summary:['schedule','options','settings','reserve','unreserve'].includes(record.action??'')?summaryText(record):'历史记录',record
    }))
    return rows.concat((drafts??[]).map(asDraft)).sort((a,b)=>Date.parse(b.at)-Date.parse(a.at))
  },[changes.rows,drafts])
  const filtered=combined.filter(item=>(!kind||item.type===kind||kind==='draft'&&item.draft)&&
    [item.name,item.summary,item.region,item.draft?.value.provider].join(' ').toLowerCase().includes(word.trim().toLowerCase()))
  const selected=combined.find(v=>v.id===target)
  const waiting=changes.loading||!drafts
  const size=15
  const current=Math.max(0,Math.min(page,Math.ceil(filtered.length/size)-1))
  return <>
    <div className="ops-tools">
      <label className="ops-search"><Search size={16}/><input aria-label="搜索配置记录" value={word} placeholder="搜索配置名称、地区" onChange={e=>{setWord(e.target.value);go(0)}}/></label>
      <select className="select" aria-label="配置记录类型" value={kind} onChange={e=>{choose(e.target.value);go(0)}}>
        <option value="">全部记录</option><option value="change">授权与参数变更</option><option value="draft">通用配置</option>
        {Object.entries(kinds).map(([k,name])=><option value={k} key={k}>{name}</option>)}
      </select>
      {(word||kind)&&<button className="ops-link" onClick={()=>{setWord('');choose('');go(0)}}>重置</button>}
      <span className="ops-overline">{waiting?'正在读取…':(changes.rows?changes.rows.length:'—')+' 条变更 · '+drafts.length+' 条通用配置'}</span>
    </div>
    <ErrorNotice error={changes.error??null}/>
    {!!failed.length&&<p role="alert">以下配置未完整读取，请刷新核对。{failed.join('、')}</p>}
    <div className="ops-paper">
      <div className="ops-scroll" key={current+kind+word} tabIndex={0}>
        <table className="ops-table cs-archive">
          <thead><tr><th>配置名称</th><th>国家或地区</th><th>类型</th><th>记录时间</th><th>状态</th><th aria-label="查看详情"/></tr></thead>
          <tbody>{filtered.slice(current*size,(current+1)*size).map(item=>
            <tr key={item.id} onClick={()=>select(item.id)}>
              <td><button className="ops-entry">{item.draft?<Settings2 size={16}/>:<FileClock size={16}/>}<span>{item.name}</span></button></td>
              <td>{item.region}</td><td>{item.draft?kinds[item.type as ConfigKind]:'变更'}</td>
              <td>{displayTime(item.at)}</td><td>{item.draft?item.summary:item.record?.action==='schedule'&&item.record.enabled!=null?item.record.enabled?'设为启用':'设为关闭':'已记录'}</td><td><ChevronRight size={16}/></td>
            </tr>)}</tbody>
        </table>
        {!filtered.length&&<div className="ops-empty">{waiting?'正在读取配置记录…':failed.length||changes.error?'部分来源未能读取':'没有匹配的配置记录'}</div>}
      </div>
      <PageBar count={waiting?undefined:filtered.length} index={current} size={size} go={go}/>
    </div>
    <Drawer title="配置详情" open={!!selected} onClose={()=>select(undefined)}>{selected&&<ArchiveDetail entry={selected} key={selected.id}/>}</Drawer>
  </>
}
