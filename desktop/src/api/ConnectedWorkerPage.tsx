import {Plus} from 'lucide-react';
import {PageActions} from '../layouts/PageActions';
import {PlanningPanel} from './ExperiencePanels';
import {CollectionControlPanel} from './CollectionControlPanel';
import {BudgetPanel,RunEvidencePanel} from './WorkerEvidencePanel';
import { useEffect, useState } from "react";
import {useSearchParams} from 'react-router-dom';
import { Table, type Column } from "../components/ui/Table";
import { Drawer } from "../components/ui/Drawer";
import { Tabs } from "../components/ui/Tabs";
import { Tag } from "../components/ui/Tag";
import { ConnectionBar, ErrorNotice, useRead, useConnection } from "./connection";
import { AcraBatchPanel } from "./AcraBatchPanel";
import type { ApiPage, PlanDto, RunDto } from "./contracts";
import { pageSummary } from "./view-model";

import {Modal} from '../components/ui/Modal';
import {ControlForm} from './ControlForm';
import {useControlRead,useControlFlow} from './control-client';
import type {ControlWrite} from './control-flow';
import type {Schema} from './config-form';
import {offlinePlan,planningContextKey,type PlanningRegion} from './d5-planning';
const statusLabel:Record<string,string>={queued:"已排队",running:"运行中",completed:"已完成",partial:"部分完成",blocked:"已阻断",waiting:"等待",needs_reconciliation:"需要人工对账",failed:"失败",cancelled:"已取消",skip_unchanged:"版本未变跳过"};
export default function ConnectedWorkerPage(props:{historyOnly?:boolean}){
  const c=useConnection();
  const [showPlanning,setShowPlanning]=useState(false);
  if(!props.historyOnly && c.health?.startup_profile==='DEV_LOCAL_NORMAL' &&
      c.session?.role==='admin' && c.session.countries.includes('SG')){
    return <div className="page" data-live-page="plans">
      <PageActions><button className="btn" onClick={()=>setShowPlanning(true)}>ACRA 批次规划</button></PageActions>
      <ConnectionBar control/>
      <CollectionControlPanel/>
      <Drawer open={showPlanning} title="ACRA 批次规划" width={1000} onClose={()=>setShowPlanning(false)}>
        {showPlanning&&<AcraBatchPanel/>}
      </Drawer>
    </div>;
  }
  return <WorkerPage key={planningContextKey(c.session,c.generation)+String(c.error?.code)} {...props}/>;
}
function WorkerPage({historyOnly=false}:{historyOnly?:boolean}){
  const [query]=useSearchParams();
  const connection=useConnection();const normal=connection.health?.startup_profile==='DEV_LOCAL_NORMAL';const country=connection.session?.countries[0]||'';
  const [planning,setPlanning]=useState(false);
  const [retainedOpen,setRetainedOpen]=useState(false);
  const retained=useControlRead<Record<string,unknown>>(retainedOpen?{operation:'retained_source'}:null);
  const [planOffset,setPlanOffset]=useState(0);const [runOffset,setRunOffset]=useState(0);const [planFilter,setPlanFilter]=useState('');
  const plans=useRead<ApiPage<PlanDto>>({operation:"plans",offset:planOffset});const history=useRead<ApiPage<RunDto>>({operation:"history",offset:runOffset,plan_id:planFilter||undefined});
  const processStatus=useControlRead<Record<string,unknown>>({operation:'process_status'});
  const [tab,setTab]=useState("config");const [selected,setSelected]=useState<PlanDto|RunDto|null>(null);const [keyword,setKeyword]=useState("");
  const linkedRun=useRead<RunDto>(historyOnly&&query.get('run')?{operation:'run',id:query.get('run')!}:null);
  useEffect(()=>{if(linkedRun.data){setSelected(linkedRun.data);setTab('config');}},[linkedRun.data]);
  const schemas=useControlRead<{plan:Schema;capabilities?:{task_write?:boolean}}>({operation:'schema'});const {flow,state,locked}=useControlFlow();
  const [editor,setEditor]=useState<Record<string,unknown>|null>(null);const [editId,setEditId]=useState<{id:string;revision:string}|null>(null);
  const sources=useControlRead<{regions:PlanningRegion[]}>(country?{operation:'providers',country_code:country}:null);
  const seed=offlinePlan(country,sources.data?.regions||[],new Date().toISOString().slice(0,10));
  const [detailHistoryOffset,setDetailHistoryOffset]=useState(0);const [logAfter,setLogAfter]=useState(0);const [logPrevious,setLogPrevious]=useState<number[]>([]);
  const [confirm,setConfirm]=useState<ControlWrite|null>(null);
  useEffect(()=>{if(!state.receipt)return;setEditor(null);setConfirm(null);plans.refresh();history.refresh();detail.refresh();logs.refresh();planHistory.refresh();authority.refresh();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  },[state.receipt]);
  const create=()=>{if(!seed||sources.loading||sources.error)return;setEditId(null);setEditor(seed);};
  const isRun=!!selected&&"execution_id" in selected;
  const detail=useRead<PlanDto|RunDto>(selected?isRun?{operation:"run",id:(selected as RunDto).execution_id}:{operation:"plan",id:(selected as PlanDto).plan_id}:null);
  const logs=useRead<ApiPage<Record<string,unknown>>&{next_after_id?:number|null}>(selected&&isRun&&tab==="history"?{operation:"logs",execution_id:(selected as RunDto).execution_id,after_id:logAfter}:null);
  const planHistory=useRead<ApiPage<RunDto>>(selected&&!isRun&&tab==='history'?{operation:'history',plan_id:selected.plan_id,offset:detailHistoryOffset}:null);
  const authorizationId=!isRun?(detail.data as PlanDto|null)?.authorization_id:null;
  const authority=useRead<Record<string,unknown>>(tab==='authority'&&authorizationId?{operation:'worker_authorization',id:authorizationId}:null);
  const compiled=useControlRead<Record<string,unknown>>(selected&&isRun&&tab==='compiled'?{operation:'compile_run',id:(selected as RunDto).execution_id}:null);
  const storedReceipt=compiled.data?.persistence as {committed?:boolean;lead_ids?:unknown}|null|undefined;
  const storedLeads=storedReceipt?.committed===true&&Array.isArray(storedReceipt.lead_ids)?storedReceipt.lead_ids.filter((id):id is string=>typeof id==='string'&&/^[0-9a-f-]{36}$/.test(id)):[];
  const resetDetail=()=>{setDetailHistoryOffset(0);setLogAfter(0);setLogPrevious([]);};
  const editorScope=(editor?.scope||{}) as Record<string,unknown>;
  const editorChoices:Record<string,{value:string;label:string}[]>=!editId?{'scope.region':(sources.data?.regions||[]).map(r=>({value:r.key,label:r.key})),'scope.industries':(sources.data?.regions.find(r=>r.key===editorScope.region)?.industries||[]).map(v=>({value:v,label:v}))}:{};
  const updateEditor=(next:Record<string,unknown>)=>{if(editId){setEditor(next);return;}const scope=next.scope as Record<string,unknown>;const previous=editor?.scope as Record<string,unknown>;const region=sources.data?.regions.find(r=>r.key===scope.region);
   setEditor({...next,provider:'fixture',handler:'offline_fixture',acra_selection:null,scope:{...scope,country_code:country,providers:['fixture'],purposes:['registry_identity'],...(scope.region!==previous.region?{industries:region?.industries.slice(0,1)||[]}:{})},limits:{...(next.limits as Record<string,unknown>),max_requests:0,max_cost_usd:'0'}});
  };
  const batchButtons=(data:ApiPage<unknown>|null,offset:number,setOffset:(n:number)=>void,label:string)=><div><button className="btn btn--sm" disabled={!offset} onClick={()=>setOffset(Math.max(0,offset-(data?.limit||100)))}>上一批{label}</button><button className="btn btn--sm" disabled={data?.next_offset==null} onClick={()=>setOffset(data!.next_offset!)}>下一批{label}</button></div>;
  const planColumns:Column<PlanDto>[]=[{key:"name",title:"任务名称",width:220,render:r=><span className="link">{r.plan_id}</span>},
    {key:"country",title:"国家/地区",width:96,render:r=>r.spec.scope.country_code},
    {key:"provider",title:"采集数据源",width:180,render:r=>`${r.spec.provider} · ${r.spec.handler}`},
    {key:"frequency",title:"执行频率",width:110,render:r=>`${r.spec.schedule.local_time} ${r.spec.schedule.timezone}`},
    {key:"last",title:"上次运行",width:140,render:r=>r.last_attempt_at||"—"},
    {key:"next",title:"下次计划",width:140,render:r=>r.next_run_at},
    {key:"mode",title:"执行范围",width:100,render:r=>r.execution_mode},
    {key:"status",title:"计划状态",width:96,render:r=><Tag tone="neutral">{r.enabled?"隔离计划启用":"暂停"}</Tag>},
    {key:"actions",title:"操作",width:120,render:r=><button className="btn btn--text btn--sm" onClick={e=>{e.stopPropagation();resetDetail();setSelected(r);setTab("config");}}>详情</button>}];
  const runColumns:Column<RunDto>[]=[{key:"execution_id",title:"执行编号",width:240,render:r=><span className="link">{r.execution_id}</span>},
    {key:"plan_id",title:"任务",width:220},{key:"created_at",title:"运行时间",width:160},
    {key:"status",title:"执行结果",width:150,render:r=><Tag tone={r.status==="blocked"||r.status==="needs_reconciliation"?"warning":"neutral"}>{statusLabel[r.status]||r.status}</Tag>},
    {key:"error_code",title:"阻断/异常原因",width:180,render:r=>r.error_code||"—"},
    {key:"heartbeat_at",title:"执行心跳",width:160,render:r=>r.heartbeat_at||"—"},
    {key:"checkpoint",title:"检查点",width:160,render:r=>JSON.stringify(r.checkpoint)}];
  const open=(r:PlanDto|RunDto)=>{resetDetail();setSelected(r);setTab("config");};
  return <div className="page" data-live-page={historyOnly?"history":"plans"}>
    {!historyOnly&&<CollectionControlPanel/>}
    <PageActions>
      <button className="btn" onClick={()=>{plans.refresh();history.refresh();detail.refresh();logs.refresh();}}>刷新后台状态</button>
      {!normal&&<>
        <button className="btn" onClick={()=>setRetainedOpen(v=>!v)} aria-expanded={retainedOpen} aria-label="历史真实来源适配">历史来源</button>
        <button className="btn" onClick={()=>setPlanning(true)} aria-label="采集规划与配置预览">采集规划</button>
      </>}
      {!historyOnly&&<button className="btn btn--primary top-action" disabled={locked||!schemas.data||schemas.data.capabilities?.task_write===false||!seed||sources.loading||!!sources.error||connection.health?.startup_profile==='SAFE_START'} onClick={create}><Plus size={17}/>新建任务</button>}
    </PageActions>
    {!historyOnly&&<><ErrorNotice error={sources.error}/><p>新计划仅使用当前首个授权国家 {country||'未知'} 的可信已配置地区及行业，固定离线演练；缺少可信范围时保持新建关闭。</p></>}
    {!normal&&<><Drawer open={planning} title="采集规划与依赖检查" width={1000} onClose={()=>setPlanning(false)}><AcraBatchPanel/><PlanningPanel/></Drawer></>}<ConnectionBar control/>{!normal&&<>{retainedOpen&&<section className="card" data-retained-source><h3>本工作区的历史资料与准入</h3><ErrorNotice error={retained.error}/><p>本地保留资料重放；不访问外部来源，不扩大原许可。</p><pre style={{whiteSpace:'pre-wrap'}}>{JSON.stringify(retained.data,null,2)}</pre></section>}</>}<details className="worker-diagnostics"><summary>进程诊断</summary><section className="card" data-worker-process><h3>所属开发进程状态</h3><ErrorNotice error={processStatus.error}/><button className="btn" onClick={processStatus.refresh}>刷新所属进程</button><pre style={{whiteSpace:'pre-wrap'}}>{JSON.stringify(processStatus.data,null,2)}</pre><p>进程存活与运行级心跳独立；不代表来源在线、业务正常或获得生产采集许可。</p></section></details><ErrorNotice error={state.error}/><ErrorNotice error={schemas.error}/>{state.pending&&<div className="notice notice--warning">操作 {state.pending.operation_id} 结果未确认，写入已锁定。<button className="btn" disabled={state.busy} onClick={()=>void flow.reconcile()}>仅查询原操作回执</button></div>}{state.receipt&&<div className="notice" data-control-receipt>后台已返回真实回执；列表与详情正在重新读取。<pre style={{maxHeight:160,overflow:'auto'}}>{JSON.stringify(state.receipt,null,2)}</pre></div>}<div className="toolbar"><input className="input input--search" placeholder="筛选当前已返回记录" value={keyword} onChange={e=>setKeyword(e.target.value)}/><span className="toolbar__meta">仅当前返回批次本地筛选，不代表完整服务端搜索</span><span className="toolbar__spacer"/>{!normal&&<><button className="btn" disabled>批量启用 · 只读</button><button className="btn" disabled>批量暂停 · 只读</button></>}</div>
    {historyOnly&&<details><summary>高级诊断</summary><BudgetPanel/></details>}
    <ErrorNotice error={historyOnly?history.error:plans.error}/>
    <ErrorNotice error={linkedRun.error}/>
    {historyOnly?<Table columns={runColumns.filter(col=>['plan_id','created_at','status'].includes(col.key))} data={(history.data?.items||[]).filter(r=>JSON.stringify(r).includes(keyword))} rowKey={r=>r.execution_id} onRowClick={open} resizable emptyTitle={history.loading?"正在读取执行历史":"没有可显示的后台执行"}/>:<Table columns={planColumns} data={(plans.data?.items||[]).filter(r=>JSON.stringify(r).includes(keyword))} rowKey={r=>r.plan_id} onRowClick={open} resizable emptyTitle={plans.loading?"正在读取计划":"没有可显示的后台计划"}/>}
    {!historyOnly&&batchButtons(plans.data,planOffset,setPlanOffset,'计划')}
    <p style={{padding:12}}>{historyOnly?history.data&&pageSummary(history.data):plans.data&&pageSummary(plans.data)}</p>
    <label>按计划查看执行<select className="select" aria-label="执行历史计划筛选" value={planFilter} onChange={e=>{setPlanFilter(e.target.value);setRunOffset(0);}}><option value="">全部可读计划</option>{planFilter&&!plans.data?.items.some(p=>p.plan_id===planFilter)&&<option value={planFilter}>{planFilter}（当前筛选，非本批计划）</option>}{plans.data?.items.map(p=><option key={p.plan_id}>{p.plan_id}</option>)}</select></label>
    {!historyOnly&&<><div className="drawer-section__title">执行历史</div><ErrorNotice error={history.error}/><Table columns={runColumns.filter(col=>['plan_id','created_at','status'].includes(col.key))} data={history.data?.items||[]} rowKey={r=>r.execution_id} onRowClick={open} resizable/></>}
    {batchButtons(history.data,runOffset,setRunOffset,'执行')}
    {!historyOnly&&<BudgetPanel/>}
    <Drawer open={!!selected} title={selected?isRun?`执行 ${(selected as RunDto).execution_id}`:`计划 ${selected.plan_id}`:""} width={560} onClose={()=>setSelected(null)} footer={<>{detail.data&&!normal&&<>
       {!isRun&&<button className="btn" disabled={locked||!schemas.data||schemas.data.capabilities?.task_write===false} onClick={()=>{const p=detail.data as PlanDto;setEditId({id:p.plan_id,revision:p.revision});setEditor(structuredClone(p.spec) as unknown as Record<string,unknown>);}}>编辑计划</button>}
       {(isRun?['cancel','resume']:['enable','pause','trigger']).map(action=><button key={action} className="btn" disabled={locked||!schemas.data||schemas.data.capabilities?.task_write===false} onClick={()=>{const d=detail.data!;setConfirm({operation:isRun?'run_action':'plan_action',operation_id:crypto.randomUUID(),id:isRun?(d as RunDto).execution_id:d.plan_id,expected_revision:d.revision,action} as ControlWrite);}}>{{enable:'启用计划',pause:'暂停计划',trigger:'手动触发',cancel:'取消执行',resume:'安全恢复'}[action]}</button>)}
      </>}</>}>
      <button className="btn btn--sm" onClick={()=>{detail.refresh();logs.refresh();history.refresh();planHistory.refresh();authority.refresh();}}>刷新当前详情</button><ErrorNotice error={detail.error}/><Tabs items={[{key:"config",label:isRun?"执行状态":"配置详情"},{key:"history",label:"运行历史"},...(isRun&&!normal?[{key:"compiled",label:"编译执行结果"}]:[]),{key:"progress",label:"进度与检查点"},{key:"error",label:"异常信息"},...(!isRun?[{key:'authority',label:'执行授权'}]:[])]} activeKey={tab} onChange={setTab}/>
      {isRun&&(tab==='config'||tab==='history')&&<RunEvidencePanel key={(selected as RunDto).execution_id} id={(selected as RunDto).execution_id}/>}
      {tab==="history"&&<><p>{isRun?(logs.data?`${pageSummary(logs.data)} · 后续游标 ${logs.data.next_after_id??"无"}`:"正在读取日志"):(planHistory.data?pageSummary(planHistory.data):"未取得历史")}</p>{isRun?<div><button className="btn btn--sm" disabled={!logPrevious.length} onClick={()=>{setLogAfter(logPrevious[logPrevious.length-1]);setLogPrevious(v=>v.slice(0,-1));}}>上一批日志</button><button className="btn btn--sm" disabled={logs.data?.next_after_id==null} onClick={()=>{setLogPrevious(v=>[...v,logAfter]);setLogAfter(logs.data!.next_after_id!);}}>下一批日志</button></div>:batchButtons(planHistory.data,detailHistoryOffset,setDetailHistoryOffset,'计划执行')}</>}
      {tab==='authority'&&<div className="drawer-section"><ErrorNotice error={authority.error}/><p>仅查看已安装的隔离执行授权；只读结果不授予生产权限。</p>{authorizationId?<pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{JSON.stringify(authority.data,null,2)}</pre>:<p>计划未返回执行授权引用。</p>}</div>}
      {tab==='compiled'&&<section data-compiled-run><ErrorNotice error={compiled.error}/><p>{storedReceipt?.committed===true?compiled.data?.storage_scope==='isolated_business'?(compiled.data?.business_ingested===true?(compiled.data?.input_origin==='reviewed_acra_new_capture'?'ACRA 封存观察已提交隔离业务库；不代表生产授权或Sales资格。':'历史真实资料已提交隔离业务库；未新增采集，不代表生产授权或Sales资格。'):'原提交回执已确认；本批次仅重复资料，没有新增业务记录。'):'目标测试分区已提交；不代表正式业务入库或Sales资格。':'尚无成功持久化回执；Worker完成不等同业务入库。'}</p>{storedLeads.map(id=><a className="btn btn--sm" key={id} href={'#/leads/database?lead='+encodeURIComponent(id)}>查看持久化候选 {id.slice(0,8)}</a>)}<pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{JSON.stringify(compiled.data,null,2)}</pre></section>}{detail.data&&tab!=='authority'&&tab!=='compiled'&&<div className="drawer-section" data-detail-request-id={detail.requestId} data-log-request-id={logs.requestId}><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{JSON.stringify(tab==="config"?detail.data:tab==="history"?isRun?logs.data?.items:planHistory.data?.items:tab==="progress"?isRun?{status:(detail.data as RunDto).status,heartbeat_at:(detail.data as RunDto).heartbeat_at,checkpoint:(detail.data as RunDto).checkpoint}:"请选择实际执行记录查看检查点":isRun?{status:(detail.data as RunDto).status,error_code:(detail.data as RunDto).error_code,provider_execution:(detail.data as RunDto).provider_execution}:"计划本身不等同运行结果",null,2)}</pre><ErrorNotice error={logs.error||planHistory.error}/></div>}
    </Drawer>
    <Modal open={!!editor} title={editId?'编辑隔离计划':'新建暂停计划'} width={640} onClose={()=>{if(!state.busy)setEditor(null);}}>
     <p>保存不签发授权。直接计划仅支持离线演练/现有本地查询；Provider 执行需经过配置发布与授权交接。次数、时区、预算由后台检查。</p>
     <form onSubmit={e=>{e.preventDefault();if(editor&&!locked)void flow.submit(editId?{operation:'update_plan',operation_id:crypto.randomUUID(),id:editId.id,expected_revision:editId.revision,body:editor}:{operation:'create_plan',operation_id:crypto.randomUUID(),body:editor});}}>
     {editor&&schemas.data&&<ControlForm schema={{...schemas.data.plan,properties:Object.fromEntries(Object.entries(schemas.data.plan.properties||{}).filter(([key])=>!['compiled_query','compile_hash'].includes(key)))}} value={editor} onChange={updateEditor} disabled={locked} choices={editorChoices} lockedFields={editId?[]:['handler','provider','scope.country_code','scope.providers','scope.purposes','limits.max_requests','limits.max_cost_usd','acra_selection']}/>}<ErrorNotice error={state.error}/>
     <button type="submit" className="btn btn--primary" disabled={locked||!editId&&(!seed||!!sources.error||sources.loading)}>保存计划</button></form>
    </Modal>
    <Modal open={!!confirm} title="确认隔离任务操作" onClose={()=>{if(!state.busy)setConfirm(null);}}>
     <p>{confirm&&'action'in confirm?confirm.action:''}：遵守后台许可、预算、版本和安全恢复门禁。不能撤回已经发出的请求，未知外部请求保持阻断。</p><ErrorNotice error={state.error}/>
     <button className="btn btn--primary" disabled={locked} onClick={()=>confirm&&void flow.submit(confirm)}>提交任务操作</button>
    </Modal>
  </div>;
}
