import {useCallback,useEffect,useRef,useState} from 'react'
import {CalendarClock,History,RefreshCw} from 'lucide-react'
import {Drawer} from '../components/ui/Drawer'
import {collectionApi} from './collection-control'
import {displayTime} from './useCollectionDesk'
import './lead-refresh.css'

const labels={my:'马来西亚 · CIDB',vn:'越南 · 山罗省',cn:'广东 · 湛江'}
type Region=keyof typeof labels
const regions=Object.keys(labels) as Region[]
export type RefreshSettings={enabled:boolean;paused:boolean;hours:number;days:number;sources:Record<Region,boolean>}
type Outcome={success:number;changed:number;failed:number;review:number;requests:number|null;at:string;reason:string}
type Entry={count:number|null;held:number;pending:number|null;expiry?:string;trigger?:string;last?:string;valid?:string;limit:number;status:string;result?:Outcome}
type Status={authorized:boolean;settings:RefreshSettings;revision:number;next?:string;last?:string;problem?:string;
  running?:Region|'queued';sources:Record<Region,Entry>;history:(Outcome&{cc:Region;manual:boolean})[]}
const reasons:Record<string,string>={
  authorization_missing:'等待负责人在正常工作区确认维护范围',authorization_expired:'执行许可已到期，请核对原许可',
  authorization_revoked:'维护授权已撤销',authorization_scope:'来源或账户范围已变，请重新核对',
  http_403:'来源拒绝访问，请核对访问条件',http_404:'原链接失效，请核对新版地址',http_429:'来源限流，已停止请求',
  captcha:'来源需要人工验证',unsafe_resume:'上次请求结果未明，需先核对回执',interrupted:'执行中断，需先核对回执',
  response_format:'页面或名录版式已变，需复核',source_version_changed:'原版次或证据已变，需复核',
  emergency_stopped:'已急停',plan_paused:'已暂停',request_budget:'已达请求限额',frequency_limit:'今天已经检查，未重复请求',
  provider_error:'连接失败',task_timeout:'连接超时',unmatched:'缺少新的完整证据或身份不确定，已保留有效资料',
  busy:'其他采集正在运行，稍后重试',maintenance_unavailable:'暂时无法读取维护进度，请刷新'
}
const explain=(key?:string)=>key?reasons[key]??(key.startsWith('http_')?'来源暂不可用':'更新未完成，请核对来源和原回执'):''
const fmt=(v?:number|null)=>v==null?'—':String(v)

export function LeadRefresh({stopped,revision}:{stopped:boolean;revision:number}){
  const [data,set]=useState<Status>()
  const [busy,change]=useState(false)
  const [message,notify]=useState('')
  const [open,toggle]=useState(false)
  const serial=useRef(0)
  const read=useCallback(async()=>{
    const seq=++serial.current
    try{
      const response=await collectionApi.execute<Status>({operation:'lead_refresh'})
      if(seq===serial.current){set(response.data);notify('')}
    }catch{if(seq===serial.current)notify('维护状态读取失败，请刷新状态。')}
  },[])
  const running=data?.running
  useEffect(()=>{
    if(busy)return
    void read()
    const timer=setInterval(()=>void read(),running?4000:30000)
    return ()=>{serial.current++;clearInterval(timer)}
  },[read,revision,running,busy])
  if(!data)return <p className="desk-muted" role="status">{message||'正在核对线索维护范围…'}</p>
  const {settings:cfg,sources,authorized}=data
  const enabled=authorized&&cfg.enabled
  const muted=!enabled||cfg.paused||stopped
  const save=async(patch?:Partial<RefreshSettings>)=>{
    const seq=++serial.current
    change(true)
    try{
      const response=await collectionApi.execute<Status>({operation:'lead_refresh_change',operation_id:crypto.randomUUID(),
        body:patch?{revision:data.revision,settings:{...cfg,...patch}}:{revision:data.revision,now:true}})
      if(seq===serial.current){set(response.data);notify('')}
    }catch{notify('操作结果待核对，请刷新后查看，不要重复提交。')}
    finally{change(false)}
  }
  const state=stopped?'已急停':!authorized?'待确认':!enabled?'已关闭':cfg.paused?'已暂停':running?'更新中':!Object.values(cfg.sources).some(Boolean)?'未选择来源':'已启用'
  return <section className="lead-refresh" aria-label="线索自动维护">
    <div className="refresh-head">
      <span className="desk-symbol"><CalendarClock size={21}/></span>
      <div className="refresh-heading"><h3>线索自动维护</h3><p>只更新现有临期资料，已长期保存的企业不重复采集。</p></div>
      <label className="desk-check"><input type="checkbox" role="switch" aria-label="自动维护总开关" checked={enabled} disabled={!authorized||busy}
        onChange={e=>void save({enabled:e.target.checked,paused:false})}/>{state}</label>
      <button className="btn" disabled={!enabled||busy} onClick={()=>void save({paused:!cfg.paused})}>{cfg.paused?'恢复维护':'暂停维护'}</button>
      <button className="btn btn--primary" disabled={muted||busy||!!running||!Object.values(cfg.sources).some(Boolean)}
        onClick={()=>void save()}><RefreshCw size={15}/>{running?'正在更新':'立即更新'}</button>
    </div>
    <div className="desk-controls refresh-options">
      <select aria-label="检查频率" disabled={busy||!authorized} value={cfg.hours} onChange={e=>void save({hours:+e.target.value})}>
        {[24,12,6].map(h=><option key={h} value={h}>{h===24?'每天检查一次':'每 '+h+' 小时检查'}</option>)}
      </select>
      <select aria-label="提前更新天数" disabled={busy||!authorized} value={cfg.days} onChange={e=>void save({days:+e.target.value})}>
        {Array.from({length:14},(_,i)=><option key={i} value={i+1}>提前 {i+1} 天更新</option>)}
      </select>
      <small>上次检查 {displayTime(data.last)}　下次检查 {muted?'—':displayTime(data.next)}</small>
      <button className="desk-link" onClick={()=>toggle(true)}><History size={15}/>维护记录</button>
    </div>
    {(message||data.problem)&&<p className="desk-reason" role="alert">{message||explain(data.problem)}</p>}
    <div className="desk-table">
      <table><thead><tr>{['维护来源','企业','待更新','成功','失败','需处理','最近更新','进入更新期'].map(x=><th key={x}>{x}</th>)}</tr></thead>
        <tbody>{regions.map(cc=>{
          const entry=sources[cc],r=entry.result
          const hint=running===cc?'正在从原来源获取':!cfg.sources[cc]?'此来源已关闭':entry.status==='frequency_limit'?explain(entry.status):
            r?.reason?explain(r.reason)+(entry.status==='retry'?'，下个检查日重试':''):entry.held?'部分资料需要人工处理':null
          return <tr key={cc}><td>
            <label className="desk-check"><input type="checkbox" aria-label={labels[cc]} checked={authorized&&cfg.sources[cc]} disabled={busy||!authorized}
              onChange={e=>void save({sources:{...cfg.sources,[cc]:e.target.checked}})}/>{labels[cc]}</label>
            {hint&&<small className="refresh-hint">{hint}</small>}</td>
            <td>{fmt(entry.count)}</td><td>{fmt(entry.pending)}</td><td>{fmt(r?.success)}</td><td>{fmt(r?.failed)}</td>
            <td>{r?Math.max(entry.held,r.review):'—'}</td>
            <td>{displayTime(entry.last)}</td><td>{displayTime(entry.trigger)}</td></tr>
        })}</tbody>
      </table>
    </div>
    <small>结果按各来源最近一次更新统计。立即更新会检查所有已选来源，同一天内不会重复获取同一文件。</small>
    <Drawer open={open} width={640} title="维护记录" onClose={()=>toggle(false)}>
      <div className="desk-detail"><h3>执行范围</h3>
        {regions.map(cc=><p key={cc}>{labels[cc]} · 每日上限 {sources[cc].limit} 次 · 有效至 {displayTime(sources[cc].valid)}</p>)}
        <h3>最近处理结果</h3>
        {!data.history.length&&<p className="desk-muted">还没有重新获取记录。每天检查不一定需要联网。</p>}
        {data.history.map((r,i)=><div className="refresh-entry" key={r.cc+i}>
          <strong>{labels[r.cc]} · {r.manual?'手动更新':'定时维护'}</strong>
          <p>{displayTime(r.at)} · 请求 {fmt(r.requests)} 次</p>
          <p>成功 {r.success} 家，其中资料变化 {r.changed} 家。失败 {r.failed} 家，需处理 {r.review} 家。</p>
          {r.reason&&<p className="desk-reason">{explain(r.reason)}</p>}
        </div>)}
      </div>
    </Drawer>
  </section>
}
