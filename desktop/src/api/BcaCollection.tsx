import {usePageActivity} from '../layouts/page-activity'
import {ChevronRight, Database, Plus, Search, ShieldAlert, CalendarClock, SlidersHorizontal} from 'lucide-react'
import {useEffect,useRef,useState} from 'react'
import {Link,useNavigate,useSearchParams} from 'react-router-dom'
import {Drawer} from '../components/ui/Drawer'
import {Tabs} from '../components/ui/Tabs'
import {PageActions} from '../layouts/PageActions'
import {AcraAutomationSettings} from '../pages/settings/AcraAutomationSettings'
import {OsmReview,OvertureReview} from '../pages/settings/FusionSettings'
import {AcraBatchPanel} from './AcraBatchPanel'
import {collectionApi,type VietnamSource} from './collection-control'
import {normalizeFault} from './client'
import {ErrorNotice} from './connection'
import type {ApiFault} from './contracts'
import {countryLabels,countries,type Country} from './lead-routes'
import {tasks,sources,taskState,running,requestFor,type Task,type TaskId,type Snapshot} from './collection-catalog'
import {useCollectionDesk,displayTime,grantName} from './useCollectionDesk'
import {LeadRefresh} from './LeadRefresh'
import {RegisteredPlans} from './RegisteredPlans'
import {TaskForm,TaskResultPanel} from './TaskForm'
import './collection-desk.css'

const stages = {idle:'就绪', reading:'准备中', collecting:'读取 BCA 登记', review:'待负责人确认',
  pausing:'已请求暂停，等待当前步骤完成',paused:'已暂停',stopping:'已请求停止，正在收尾',stopped:'已停止',
  matching:'核对企业', admitting:'核对正式准入', completed:'已完成', blocked:'未完成'};
type Status = {operation_id:string|null; state:keyof typeof stages; rows:number; synthetic:boolean;
  error:string|null; result:null|{added:number;enriched:number;existing:number;pending:number;requests:number;
    companies?:number;expired?:number;outside?:number;complete?:number;cached?:number;failed_pages?:number;
    preview?:boolean;workheads?:Record<string,number>}};
const issues:Record<string,string> = {authorization_missing:'请先由原 Owner 签发 BCA 产品权限。',
  emergency_stopped:'全局急停已生效，未启动新采集。',
  authorization_expired:'产品权限已到期。', authorization_revoked:'产品权限已撤销。',
  unsafe_resume:'存在待核对的原执行，请勿重复发送。', request_budget:'今日请求预算已用完。',
  source_rights:'当前来源权限或去重基线不完整。',workspace_busy:'工作区繁忙，请稍后刷新。'};

type Gate={stopped:boolean;can_stop:boolean;can_reopen:boolean;revision:string};

export function BcaCollection(){
  const activity=usePageActivity()

  const [status,setStatus]=useState<Status>();
  const [gate,setGate]=useState<Gate>();
  const [gateError,setGateError]=useState<ApiFault|null>(null);
  const [changing,setChanging]=useState(false);
  const [confirmReopen,setConfirmReopen]=useState<string|null>(null);
  const gateVersion=useRef(0);
  async function refreshGate(){
    const n=++gateVersion.current;
    await activity.ready();if(n!==gateVersion.current)return
    try{
      const {data}=await collectionApi.execute<Gate>({operation:'collection_emergency_status'});
      if(n!==gateVersion.current)return;
      if(!data||typeof data.stopped!=='boolean'||typeof data.can_stop!=='boolean'||typeof data.can_reopen!=='boolean'||!/^\d+$/.test(data.revision))
        throw {code:'invalid_api_response'};
      setGate(data);setGateError(null);
      setConfirmReopen(previous=>previous===data.revision?previous:null);
    }catch(e){if(n===gateVersion.current){setGate(undefined);setGateError(normalizeFault(e));}}
  }
  useEffect(()=>{
    if(changing)return;
    void refreshGate();
    const id=window.setInterval(refreshGate,10000);
    return()=>{window.clearInterval(id);gateVersion.current++;};
  },[changing]);
  async function changeGate(stopped:boolean){
    if(!gate||changing||(stopped?!gate.can_stop:!gate.can_reopen||confirmReopen!==gate.revision))return;
    setChanging(true);setConfirmReopen(null);setError(null);
    try{
      const operation_id=crypto.randomUUID();
      const {data}=await collectionApi.execute<{operation_id:string;status:string;resource:{stopped:boolean}}>({
        operation:'collection_emergency',operation_id,expected_revision:gate.revision,
        body:{provider:'*',stopped,reason:stopped?'Owner requested emergency stop':'Owner confirmed reopening dispatch'}});
      if(data?.operation_id!==operation_id||data.status!=='committed'||data.resource?.stopped!==stopped)
        throw {code:'invalid_api_response'};
      await load();
    }catch(e){setError(normalizeFault(e));}
    finally{setChanging(false);}
  }
  const [error,setError]=useState<ApiFault|null>(null);
  const [sending,setSending]=useState(false);
  const version=useRef(0);
  const busy=!!status && !['idle','completed','blocked','stopped'].includes(status.state);
  async function load(start=false,action?:'pause'|'resume'|'stop'){
    if(action&&!status?.operation_id)return;
    const n=++version.current;
    if(!start&&!action){await activity.ready();if(n!==version.current)return}
    if(start)setSending(true);
    try{
      const {data}=await collectionApi.execute<Status>(action&&status?.operation_id?
        {operation:'bca_collection_control',target:status.operation_id,operation_id:crypto.randomUUID(),action}:start?
        {operation:'bca_collection_start',operation_id:crypto.randomUUID()}:{operation:'bca_collection_status'});
      if(n!==version.current)return;
      if(!data || !Object.prototype.hasOwnProperty.call(stages,data.state) || !Number.isSafeInteger(data.rows)
        || typeof data.synthetic!=='boolean' || (data.state==='completed' && (!data.result ||
          ![data.result.added,data.result.enriched,data.result.existing,data.result.pending,data.result.requests]
            .every(v=>Number.isSafeInteger(v)&&v>=0))))throw {code:'invalid_api_response'};
      setStatus(data);setError(null);
    }catch(e){if(n===version.current)setError(normalizeFault(e));}
    finally{if(start)setSending(false);}
  }
  useEffect(()=>{void load();return()=>{version.current++;};},[]);
  useEffect(()=>{
    if(!busy||sending||error)return;
    const timer=window.setTimeout(()=>void load(),500);
    return()=>window.clearTimeout(timer);
  },[status,sending,busy,error]);

  const desk=useCollectionDesk()
  const [params,setParams]=useSearchParams()
  const navigate=useNavigate()
  const [tab,setTab]=useState('manual')
  const [country,filter]=useState<Country|''>('')
  const [keyword,search]=useState('')
  const [stateFilter,chooseState]=useState('')
  const [revision,bump]=useState(0)
  const [panel,show]=useState<'create'|'detail'|'acra'|'schedule'|'safety'|null>(null)
  const [current,selectTask]=useState<TaskId>('cn')
  const [submitting,submit]=useState<TaskId>()
  const [uncertain,mark]=useState<TaskId>()
  const [accepted,setAccepted]=useState<{id:TaskId;snapshot:Snapshot}>()
  const task=tasks.find(t=>t.id===current)!
  const acra=desk.acra.data
  const scheduled=acra?.scheduler
  const states={...desk.states,bca:status} as Partial<Record<TaskId,Snapshot>>
  const stopped=!!gate?.stopped
  function refresh(){
    void refreshGate();void load();desk.refresh();desk.acra.refresh();desk.wide.refresh();bump(n=>n+1)
  }
  function open(id:TaskId,mode:'create'|'detail'){
    selectTask(id);show(mode)
  }
  useEffect(()=>{
    // Links from the overview only open a view; they never dispatch work.
    const key=params.get('task')||params.get('detail')
    const found=tasks.find(t=>t.id===key)
    if(found)open(found.id,params.has('task')?'create':'detail')
    else if(params.get('create')==='1')open(tasks[0].id,'create')
    else if(params.get('tab')==='schedule')setTab('schedule')
    else return
    const rest=new URLSearchParams(params)
    for(const k of ['task','detail','create','tab'])rest.delete(k)
    setParams(rest,{replace:true})
  },[params,setParams])
  function blocked(t:Task){
    if(t.kind!=='manual')return ''
    if(stopped)return '已全局停止派发，恢复后才能启动任务。'
    if(gateError||!gate||changing)return '正在核对全局派发权限，请稍后刷新。'
    if(submitting||sending||accepted)return '正在核对新任务，请稍等。'
    if(uncertain===t.id)return '尚未确认上次提交，请先刷新状态。'
    if(t.id==='bca'&&status?.synthetic)return busy?'当前任务仍在运行。':''
    if(!desk.data)return desk.error?'读取授权失败，请刷新状态。':'正在读取任务资料…'
    const grants=sources.filter(s=>s.tasks.includes(t.id)).map(s=>desk.grants[s.grant])
    if(!grants.some(g=>g?.state==='active'))return grants.some(g=>g?.state)?'未取得有效的采集授权。':'暂未取得来源权限状态。'
    if(!states[t.id]||(t.id==='bca'&&error))return '状态尚未确认，请刷新。'
    if(running(states[t.id]))return '当前任务仍在执行，请查看进度。'
    if(tasks.some(other=>other.id!==t.id&&other.kind==='manual'&&running(states[other.id])))return '已有采集任务执行中，请在当前任务结束后再试。'
    return ''
  }
  function stateOf(t:Task){
    if(t.id==='query')return desk.grants.query?.state==='active'?'可补查':grantName(desk.grants.query)
    if(t.id==='identity'||t.id==='osm'||t.id==='overture')return '按需审阅'
    if(t.id==='wide'&&desk.grants.sg_wide?.state!=='active')return grantName(desk.grants.sg_wide)
    if(t.id==='schedule')return !scheduled?'未知':!scheduled.settings.enabled?'未启用':
      !scheduled.host?'调度离线':scheduled.state==='authorization_required'?'授权失效':'已启用'
    if(submitting===t.id)return '提交中'
    if(uncertain===t.id)return '待核对'
    if(!states[t.id]&&desk.data&&t.kind==='manual'){
      const grants=sources.filter(s=>s.tasks.includes(t.id)).map(s=>desk.grants[s.grant])
      if(grants.length&&grants.every(g=>g&&g.state!=='active'))return grantName(grants[0])
    }
    return taskState(states[t.id])
  }
  async function start(source:VietnamSource,refreshDirectory:boolean){
    if(task.kind==='planner'){show('acra');return}
    if(task.id==='schedule'){show('schedule');return}
    if(task.id==='query'){navigate('/leads/config?section=query');return}
    if(blocked(task))return
    show('detail')
    if(task.id==='bca'){await load(true);return}
    submit(task.id)
    const key=crypto.randomUUID()
    try{
      const {data}=await collectionApi.execute<Snapshot>(requestFor(task.id,key,source,refreshDirectory))
      if(!data||data.operation_id!==key||!data.state)throw new Error()
      setAccepted({id:task.id,snapshot:data})
    }catch{mark(task.id)}
    finally{submit(undefined);desk.refresh()}
  }
  useEffect(()=>{
    if(accepted&&desk.data?.workspace?.tasks[accepted.id]?.operation_id===accepted.snapshot.operation_id)setAccepted(undefined)
  },[accepted,desk.data])
  const selectedState=accepted?.id===current?accepted.snapshot:states[current]
  const previous=desk.data?.workspace?.previous?.[current]
  const list=tasks.filter(t=>t.kind!=='schedule')
  const filtered=list.filter(t=>(!country||t.country===country)&&(!stateFilter||stateOf(t)===stateFilter)&&
    [t.title,countryLabels[t.country],t.scope,...sources.filter(s=>s.tasks.includes(t.id)).map(s=>s.title)]
      .join(' ').toLowerCase().includes(keyword.trim().toLowerCase()))
  const tabs=[{key:'manual',label:'日常采集'},{key:'schedule',label:'定时采集'},{key:'plans',label:'已有计划'}]
  return <section className="desk" data-collection-control data-bca-task={status?.state}>
    <PageActions>
      <button className="btn" disabled={sending||changing} onClick={refresh}>刷新状态</button>
      <button className="btn btn--primary top-action" onClick={()=>open(tasks.find(t=>t.country===country)?.id??'cn','create')}><Plus size={17}/>新建任务</button>
    </PageActions>
    <div className="desk-tabs">
      <Tabs items={tabs} activeKey={tab} onChange={setTab}/>
      <button className="desk-link desk-safety" onClick={()=>show('safety')}><ShieldAlert size={16}/>{stopped?'已全局停止':'工作区安全控制'}</button>
    </div>
    {tab!=='schedule'&&<LeadRefresh stopped={stopped} revision={revision} showSchedule={()=>setTab('schedule')}/>}
    <ErrorNotice error={gateError??error??desk.error}/>
    {stopped&&<p className="desk-reason" role="alert">全局急停已生效，已暂停新的采集派发。</p>}
    {uncertain&&<p className="desk-reason" role="alert">上次操作未确认，请核对原任务，避免重复派发。
      <button className="btn" onClick={()=>{refresh();mark(undefined)}}>刷新状态</button></p>}
    {tab==='manual'&&<>
      <div className="desk-controls">
        <label className="desk-search"><Search size={16}/><input aria-label="搜索任务" placeholder="搜索任务或数据源" value={keyword} onChange={e=>search(e.target.value)}/></label>
        <select aria-label="任务国家或地区" value={country} onChange={e=>filter(e.target.value as Country|'')}>
          <option value="">全部国家</option>{countries.map(k=><option key={k} value={k}>{countryLabels[k]}</option>)}
        </select>
        <select aria-label="任务状态" value={stateFilter} onChange={e=>chooseState(e.target.value)}>
          <option value="">全部状态</option>{[...new Set([...list.map(stateOf),stateFilter].filter(Boolean))].map(s=><option key={s}>{s}</option>)}
        </select>
        <span className="desk-count">共 {filtered.length} 项</span>
      </div>
      <div className="desk-table">
        <table><thead><tr><th>任务名称</th><th>国家或地区</th><th>状态</th><th>执行情况</th><th>操作</th></tr></thead>
          <tbody>{filtered.map(t=>{
            const snapshot=states[t.id],result=snapshot?.result
            const title=stateOf(t)
            return <tr key={t.id} data-task={t.id} onClick={()=>open(t.id,'detail')}>
              <td><button className="desk-title"><Database size={17}/><span>{t.title}</span></button></td>
              <td>{countryLabels[t.country]}</td>
              <td><span className="desk-state" data-tone={tone(title)}>{title}</span></td>
              <td className="desk-secondary">{t.id==='query'?'按条件预览':t.id==='acra'?(acra?.batch?'已请求 '+acra.batch.actual_requests+' 次':'批次规划'):
                t.id==='wide'?(desk.wide.data?.committed_shards==null?'—':'已提交 '+desk.wide.data.committed_shards+' 个分片'):
                result?.preview?'仅预览':result?'新增 '+result.added+' · 补全 '+result.enriched:
                snapshot&&snapshot.state!=='idle'?'已处理 '+snapshot.rows+' 项':
                desk.data?.workspace?.previous?.[t.id]?'上次入库 '+new Date(desk.data.workspace.previous[t.id]!.at).toLocaleDateString('zh-CN'):'—'}</td>
              <td><button className="desk-link">查看详情<ChevronRight size={15}/></button></td>
            </tr>
          })}</tbody>
        </table>
        {!filtered.length&&<p className="desk-empty">没有匹配的采集任务</p>}
      </div>
      <small className="desk-muted">显示本次启动后的任务进度。已登记的后台计划可在“已有计划”中查看。</small>
    </>}
    {tab==='plans'&&<RegisteredPlans revision={revision}/>}
    {tab==='schedule'&&<div className="refresh-stack">
      <LeadRefresh stopped={!!stopped} revision={revision}/>
      <div className="desk-scheduled">
      <ErrorNotice error={desk.acra.error}/>
      <span className="desk-symbol"><CalendarClock size={21}/></span>
      <div><h3>{scheduled?.settings.joint_overture?'ACRA 与 Overture 联合采集':'ACRA 企业登记定时采集'}</h3>
        <p>{stateOf(tasks.find(t=>t.id==='schedule')!)} · {scheduled?
          (scheduled.settings.local_times??[scheduled.settings.local_time]).join('、')+' · '+scheduled.settings.timezone:'正在读取计划'}</p>
        {scheduled?.settings.enabled&&<p>下次执行 {displayTime(scheduled.next_run_at)}</p>}
      </div>
      <button className="btn" onClick={()=>show('schedule')}><SlidersHorizontal size={16}/>配置定时采集</button>
      </div>
    </div>}
    <Drawer open={panel==='create'} width={520} title="新建任务" onClose={()=>show(null)}>
      {panel==='create'&&<TaskForm key={current} task={task} select={selectTask} grants={desk.grants} locked={!!blocked(task)}
        reason={blocked(task)} cacheOnly={desk.data?.settings.cache_only} onStart={start} onClose={()=>show(null)}/>}
    </Drawer>
    <Drawer open={panel==='detail'} title="任务详情" width={540} onClose={()=>show(null)}>
      {panel==='detail'&&<div className="desk-detail">
        <h3>{task.title}</h3><p className="desk-muted">{countryLabels[task.country]} · {stateOf(task)}</p><p>{task.scope}</p>
        {current==='bca'&&<>
          {status?.synthetic&&<p>隔离验证 · 不联网</p>}
          {status&&busy&&<div className="toolbar">
      {['reading','collecting','matching'].includes(status.state)&&
        <button className="btn" disabled={sending} onClick={()=>void load(true,'pause')}>暂停采集</button>}
      {status.state==='paused'&&<button className="btn" disabled={sending} onClick={()=>void load(true,'resume')}>继续采集</button>}
      {['reading','collecting','matching','pausing','paused'].includes(status.state)&&
        <button className="btn btn--danger" disabled={sending} onClick={()=>void load(true,'stop')}>停止本次采集</button>}
      <small>当前页结算后生效，已留存的记录会保留。审批和入库期间不能中断。</small>
    </div>}

          <Link className="desk-link" to="/leads/config">采集参数</Link>
        </>}
        {selectedState?.error&&<p role="alert" className="desk-reason">{issues[selectedState.error]||'请核对任务回执和来源权限。'}</p>}
        {selectedState&&task.kind==='manual'&&<TaskResultPanel task={task} snapshot={selectedState}/>}
        {previous&&!selectedState?.result&&<div className="desk-result">
          <h3>上次入库</h3>
          <p>{displayTime(previous.at)} · 新增 {previous.added??'—'} 家 · 补全 {previous.enriched??'—'} 家</p>
        </div>}
        <h3>关联数据源</h3>
        {sources.filter(s=>s.tasks.includes(task.id)).map(s=><Link key={s.id} className="desk-link" to={'/leads/sources?source='+s.id}>{s.title} <ChevronRight size={14}/></Link>)}
        <div className="toolbar">
          <button className="btn btn--primary" onClick={()=>open(current,'create')}>新建任务</button>
          <Link className="desk-link" to="/leads/logs">执行记录</Link>
          {task.kind==='manual'&&!selectedState?.result&&<Link className="desk-link" to={task.destination}>查看正式线索</Link>}
        </div>
      </div>}
    </Drawer>
    <Drawer open={panel==='safety'} width={480} title="工作区安全控制" onClose={()=>{show(null);setConfirmReopen(null)}}>
      <div className="desk-detail"><div className="toolbar" data-dispatch-gate>
      <strong role="status">{gate?.stopped?'全局急停已生效':gate?'全局派发未停止':'正在核对全局派发状态'}</strong>
      {gate&&!gate.can_reopen&&<small>{gate.can_stop?'可停止整个工作区。':''}恢复派发需要覆盖全部任务国家的管理权限。</small>}
      {gate?.stopped?<>{confirmReopen===gate.revision?
        <><button className="btn btn--primary" disabled={changing} onClick={()=>void changeGate(false)}>确认恢复派发</button>
        <button className="btn" onClick={()=>setConfirmReopen(null)}>取消恢复</button></>:
        <button className="btn" disabled={!gate.can_reopen||changing} onClick={()=>setConfirmReopen(gate.revision)}>恢复全局派发</button>}</>:
        <button className="btn btn--danger" disabled={!gate?.can_stop||changing} onClick={()=>void changeGate(true)}>全局紧急停止</button>}
      <small>阻止新的采集派发，当前步骤安全收尾。不会撤回已发请求或重发未决任务。</small>
    </div>
    <ErrorNotice error={gateError}/></div>
    </Drawer>
    <Drawer open={panel==='schedule'} width={790} title="定时采集" onClose={()=>{show(null);desk.acra.refresh()}}>
      {panel==='schedule'&&<AcraAutomationSettings section="schedule"/>}
    </Drawer>
    <Drawer open={panel==='acra'} title={task.title} width={880} onClose={()=>{show(null);desk.acra.refresh();desk.wide.refresh()}}>
      {panel==='acra'&&(current==='overture'?<OvertureReview/>:current==='osm'?<OsmReview/>:
        current==='identity'||current==='wide'?<AcraAutomationSettings section={current}/>:<AcraBatchPanel/>)}
    </Drawer>
  </section>
}
function tone(title:string){
  if(['已完成','已授权','已启用','可补查'].includes(title))return 'green'
  if(['执行受阻','部分完成','待核对','失败','已暂停','已过期'].includes(title))return 'amber'
  return title==='运行中'?'blue':'muted'
}
