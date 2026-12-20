import {Plus} from 'lucide-react';
import {MyHijau} from './MyHijau';
import {Vietnam} from './Vietnam';
import {China} from './China';
import {Modal} from '../components/ui/Modal';
import {PageActions} from '../layouts/PageActions';
import {useEffect, useRef, useState} from 'react';
import {Link} from 'react-router-dom';
import {collectionApi} from './collection-control';
import {normalizeFault} from './client';
import {ErrorNotice} from './connection';
import type {ApiFault} from './contracts';

const stages = {idle:'就绪', reading:'准备中', collecting:'读取 BCA 登记', review:'待负责人确认',
  pausing:'已请求暂停，等待当前步骤完成',paused:'已暂停',stopping:'已请求停止，正在收尾',stopped:'已停止',
  matching:'核对企业', admitting:'核对正式准入', completed:'已完成', blocked:'未完成'};
type Status = {operation_id:string|null; state:keyof typeof stages; rows:number; synthetic:boolean;
  error:string|null; result:null|{added:number;enriched:number;existing:number;pending:number;requests:number;
    companies?:number;expired?:number;outside?:number;complete?:number;cached?:number;failed_pages?:number;
    preview?:boolean;workheads?:Record<string,number>}};
const categories = [['SY01B','商品混凝土'],['CR10A','自动化预制'],['SB(PC)','预制结构构件'],['SY01C','基础建材供应']];
const issues:Record<string,string> = {authorization_missing:'请先由原 Owner 签发 BCA 产品权限。',
  emergency_stopped:'全局急停已生效，未启动新采集。',
  authorization_expired:'产品权限已到期。', authorization_revoked:'产品权限已撤销。',
  unsafe_resume:'存在待核对的原执行，请勿重复发送。', request_budget:'今日请求预算已用完。',
  source_rights:'当前来源权限或去重基线不完整。',workspace_busy:'工作区繁忙，请稍后刷新。'};

type Gate={stopped:boolean;can_stop:boolean;can_reopen:boolean;revision:string};

export function BcaCollection(){
  const [creating,setCreating]=useState(false);
  const [status,setStatus]=useState<Status>();
  const [gate,setGate]=useState<Gate>();
  const [gateError,setGateError]=useState<ApiFault|null>(null);
  const [changing,setChanging]=useState(false);
  const [confirmReopen,setConfirmReopen]=useState<string|null>(null);
  const gateVersion=useRef(0);
  async function refreshGate(){
    const n=++gateVersion.current;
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
  const result=status?.result;
  const canStart=!!status&&!error&&!busy&&!sending&&!changing&&!gate?.stopped;
  const start=()=>{
    if(!canStart)return;
    setCreating(false);
    void load(true);
  };
  return <section className="card collection-control" data-collection-control data-bca-task={status?.state}>
    <PageActions>
      <button className="btn" disabled={sending||changing} onClick={()=>{void refreshGate();void load();}}>刷新状态</button>
      <button className="btn btn--primary top-action" onClick={()=>setCreating(true)}><Plus size={17}/>新建任务</button>
    </PageActions>
    <Modal open={creating} title="新建任务" focusCancel onClose={()=>setCreating(false)}>
      <div className="task-preview">
        <China stopped={gate?.stopped||changing}/>
        <Vietnam/>
        <MyHijau/>
        <h3>新加坡 BCA 行业目录</h3>
        <p>商品混凝土、预制构件及定向建材供应</p>
        <p role="status">{busy?'当前任务仍在执行，请先完成或停止本次采集。':gate?.stopped?'工作区已停止派发。':error?'暂时无法读取任务状态，请先刷新。':!status?'正在读取当前状态…':status.synthetic?'隔离验证 · 不联网':'优先复用已保存资料，缺页按授权联网。正式写入需本机审阅。'}</p>
        <button className="btn btn--primary" disabled={!canStart} onClick={start}>一键采集</button>
      </div>
    </Modal>
    <details className="biz-admin"><summary>工作区安全控制</summary><div className="toolbar" data-dispatch-gate>
      <strong role="status">{gate?.stopped?'全局急停已生效':gate?'全局派发未停止':'正在核对全局派发状态'}</strong>
      {gate&&!gate.can_reopen&&<small>{gate.can_stop?'可停止整个工作区。':''}恢复派发需要覆盖全部任务国家的管理权限。</small>}
      {gate?.stopped?<>{confirmReopen===gate.revision?
        <><button className="btn btn--primary" disabled={changing} onClick={()=>void changeGate(false)}>确认恢复派发</button>
        <button className="btn" onClick={()=>setConfirmReopen(null)}>取消恢复</button></>:
        <button className="btn" disabled={!gate.can_reopen||changing} onClick={()=>setConfirmReopen(gate.revision)}>恢复全局派发</button>}</>:
        <button className="btn btn--danger" disabled={!gate?.can_stop||changing} onClick={()=>void changeGate(true)}>全局紧急停止</button>}
      <small>阻止新的采集派发，当前步骤安全收尾。不会撤回已发请求或重发未决任务。</small>
    </div>
    <ErrorNotice error={gateError}/></details>
    <div className="toolbar">
      <div><h2>一键采集 · 新加坡 BCA</h2>
        <p>{status?.synthetic?'隔离验证 · 不联网':'商品混凝土、预制构件及胶凝材料 · 优先复用留存，每批最多 1,000 条'}</p>
        {!status?.synthetic&&<small>历史登记可证明基本业务。缺页按授权联网，正式写入和到期换证需本机审阅。</small>}
      </div>
    </div>
    <ErrorNotice error={error}/>
    {status&&busy&&<div className="toolbar">
      {['reading','collecting','matching'].includes(status.state)&&
        <button className="btn" disabled={sending} onClick={()=>void load(true,'pause')}>暂停采集</button>}
      {status.state==='paused'&&<button className="btn" disabled={sending} onClick={()=>void load(true,'resume')}>继续采集</button>}
      {['reading','collecting','matching','pausing','paused'].includes(status.state)&&
        <button className="btn btn--danger" disabled={sending} onClick={()=>void load(true,'stop')}>停止本次采集</button>}
      <small>当前页结算后生效，已留存的记录会保留。审批和入库期间不能中断。</small>
    </div>}
    {status&&<div role="status" aria-live="polite">
      <p>{stages[status.state]} · 已读取 {status.rows} 条 {busy&&<progress aria-label="采集进度"/>}</p>
      {status.error&&<p>{issues[status.error]||'请核对原任务回执和权限。'}</p>}
      {result&&<>
        <h3>{result.preview?'本次仅核对资料，未写入正式库':`本次正式入库 ${result.added+result.enriched} 家`}</h3>
        <p>新增企业 {result.added} · 资料补全 {result.enriched} · 已有正式线索 {result.existing} · 待核实 {result.pending}</p>
      </>}
      {result?.companies!==undefined&&<p>去重企业 {result.companies} · 目标四字段齐备 {result.complete} · 登记已过期或日期不明 {result.expired} 条 · 画像依据不足 {result.outside} 条 · 复用 {result.cached} 条</p>}
      {!!result?.failed_pages&&<p role="alert">有 {result.failed_pages} 个分页未通过校验，统计仅含已验证页面。</p>}
      {result?.workheads&&<p>来源记录 · {categories.map(([code,name])=>name+' '+(result.workheads?.[code]??0)).join(' · ')}</p>}
    </div>}
    <Link className="btn btn--text" to="/leads/database?scope=formal">查看正式线索</Link>
    <Link className="btn btn--text" to="/leads/config">采集参数</Link>
    <Link className="btn btn--text" to="/leads/logs">查看执行记录</Link>
  </section>;
}
