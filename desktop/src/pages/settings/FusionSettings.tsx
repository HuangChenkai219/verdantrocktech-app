import {useState} from 'react';
import {api, fault, normalizeFault} from '../../api/client';
import {ErrorNotice, useConnection, useRead} from '../../api/connection';
import type {ApiFault, Envelope} from '../../api/contracts';

type Priority='P1'|'P2'|'P3';
type Rules={version:string;value_weights:Record<string,number>;confidence_weights:Record<string,number>;
  grade_thresholds:[number,number];review_threshold:number;freshness_days:number;
  industry_priority:Record<string,Priority>;map_category_priority:Record<string,Priority>;application_terms:string[]};
type Revision={revision:string;rules:Rules;saved_at:string|null};
type Settings={current:Revision;history:Revision[];history_partial:boolean;writable:boolean};
type SaveReceipt={revision:string;operation_id:string;prior_revision:string};
type BatchReceipt={revision:string;operation_id:string;scored:number;recorded:number;unchanged:number;excluded:number;review_required:number};
type Destination={shard:string;dataset_id:string;source_scope_current:boolean;lead:boolean;crm:boolean;source_until:string|null};
type Destinations={items:Destination[];licence_url:string;fields:string[]};

const captions:Record<string,string>={industry:'行业匹配',products:'产品匹配',operations:'经营活动',information:'信息完整度',
  location:'地点依据',recency:'观测时效',registration:'登记身份',consistency:'来源一致性',website:'官网依据',
  provenance:'来源可追溯性',current:'证据时效'};

function ScoreEditor({employee}:{employee:string}) {
  const settings=useRead<Settings>({operation:'fusion_scoring'});
  const [draft,setDraft]=useState<{revision:string;rules:Rules}|null>(null);
  const [error,setError]=useState<ApiFault|null>(null);
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState('');
  const pendingKey=`sg-scoring-pending:${employee}`;
  const batchKey=`sg-scoring-batch-pending:${employee}`;
  const [pending,setPending]=useState<string|null>(()=>{try{return localStorage.getItem(pendingKey);}catch{return null;}});
  const [batchPending,setBatchPending]=useState<string|null>(()=>{try{return localStorage.getItem(batchKey);}catch{return null;}});
  const current=settings.data?.current;
  const rules=draft?.rules??current?.rules;
  const revision=draft?.revision??current?.revision;
  const editable=!!settings.data?.writable&&!pending&&!batchPending&&!busy;
  const change=<K extends keyof Rules,>(key:K,value:Rules[K])=>{
    if(rules&&revision)setDraft({revision,rules:{...rules,[key]:value}});
  };
  const validWeights=(value:Record<string,number>)=>Object.values(value).every(n=>Number.isInteger(n)&&n>=0&&n<=100)
    && Object.values(value).reduce((a,b)=>a+b,0)===100;
  const consume=(receipt:Envelope<SaveReceipt>,operation:string)=>{
    if(receipt?.api_version!=='lead-http.v1'||receipt.data?.operation_id!==operation||typeof receipt.data.revision!=='string'){
      throw fault('review_result_unknown');
    }
    localStorage.removeItem(pendingKey);setPending(null);setDraft(null);settings.refresh();setMessage('评分规则已保存，企业评分将在读取时重新计算。');
  };
  async function run(queryReceipt:boolean) {
    const operation=queryReceipt?pending:crypto.randomUUID();
    if(!operation||!queryReceipt&&(!editable||!rules||!revision||!window.__TAURI_INTERNALS__))return;
    setError(null);setBusy(true);setMessage('');
    try {
      if(queryReceipt) {
        consume(await api.read<SaveReceipt>({operation:'fusion_scoring_operation',id:operation}),operation);
      } else {
        localStorage.setItem(pendingKey,operation);setPending(operation);
        const result=await window.__TAURI_INTERNALS__!.invoke('api_review',{request:{operation:'fusion_scoring_save',
          operation_id:operation,expected_revision:revision,rules}}) as Envelope<SaveReceipt>;
        consume(result,operation);
      }
    } catch (problem) {
      const known=normalizeFault(problem);
      if(!queryReceipt&&[401,403,409,422,428].includes(known.status)) {
        localStorage.removeItem(pendingKey);setPending(null);settings.refresh();
      }
      setError(known);
    } finally {setBusy(false);}
  }
  async function recompute(queryReceipt:boolean) {
    const operation=queryReceipt?batchPending:crypto.randomUUID();
    if(!operation||busy||!queryReceipt&&(!editable||draft||!current||!window.__TAURI_INTERNALS__))return;
    setError(null);setBusy(true);setMessage('');
    try {
      let receipt:Envelope<BatchReceipt>;
      if(queryReceipt) {
        receipt=await api.read<BatchReceipt>({operation:'fusion_scoring_recompute_operation',id:operation});
      } else {
        localStorage.setItem(batchKey,operation);setBatchPending(operation);
        receipt=await window.__TAURI_INTERNALS__!.invoke('api_review',{request:{operation:'fusion_scoring_recompute',
          operation_id:operation,expected_revision:current!.revision}}) as Envelope<BatchReceipt>;
      }
      const batch=receipt?.data;
      if(receipt?.api_version!=='lead-http.v1'||batch?.operation_id!==operation||
        ![batch.scored,batch.recorded,batch.unchanged,batch.excluded,batch.review_required].every(Number.isSafeInteger)){
        throw fault('review_result_unknown');
      }
      localStorage.removeItem(batchKey);setBatchPending(null);
      setMessage(`已重算 ${batch.scored} 家企业，新增 ${batch.recorded} 份评分记录，${batch.unchanged} 家评分与依据未变化，${batch.review_required} 家待复核。`);
    } catch(problem) {
      const known=normalizeFault(problem);
      if(!queryReceipt&&[401,403,409,422,428].includes(known.status)) {
        localStorage.removeItem(batchKey);setBatchPending(null);settings.refresh();
      }
      setError(known);
    } finally {setBusy(false);}
  }
  return <section className="setting-group" aria-label="新加坡评分规则">
    <h2 className="setting-group__title">新加坡评分规则</h2>
    <ErrorNotice error={error||settings.error}/>
    {settings.data&&!settings.data.writable&&<p>当前为安全启动。以正常模式打开后可编辑评分和业务设置。</p>}
    {message&&<p role="status">{message}</p>}
    {rules&&<fieldset disabled={!editable}>
      <legend>商业价值及数据可信度</legend>
      {(['value_weights','confidence_weights'] as const).map(key=><div key={key} className="toolbar">
        <strong>{key==='value_weights'?'商业价值':'数据可信度'}</strong>
        {Object.entries(rules[key]).map(([name,value])=><label key={name}>{captions[name]||name} <input className="input"
          type="number" min={0} max={100} value={value} onChange={e=>change(key,{...rules[key],[name]:Number(e.target.value)})}/></label>)}
      </div>)}
      <div className="toolbar">
        <label>中等级门槛<input className="input" type="number" min={1} max={99} value={rules.grade_thresholds[0]}
          onChange={e=>change('grade_thresholds',[Number(e.target.value),rules.grade_thresholds[1]])}/></label>
        <label>高等级门槛<input className="input" type="number" min={2} max={100} value={rules.grade_thresholds[1]}
          onChange={e=>change('grade_thresholds',[rules.grade_thresholds[0],Number(e.target.value)])}/></label>
        <label>复核提示门槛<input className="input" type="number" min={0} max={100} value={rules.review_threshold}
          onChange={e=>change('review_threshold',Number(e.target.value))}/></label>
        <label>新鲜度天数<input className="input" type="number" min={1} max={365} value={rules.freshness_days}
          onChange={e=>change('freshness_days',Number(e.target.value))}/></label>
      </div>
      <div className="toolbar">{['23951','43904','23993','23959','23940','23999','46633','46639','41001','42100'].map(code=><label key={code}>
        SSIC {code} <select className="select" value={rules.industry_priority[code]||''} onChange={e=>{
          const next={...rules.industry_priority};const value=e.target.value as Priority|'';
          if(value)next[code]=value;else delete next[code];change('industry_priority',next);
        }}><option value="">规则默认</option><option>P1</option><option>P2</option><option>P3</option></select></label>)}</div>
      <label>核实官网产品应用词，以逗号分隔 <input className="input" maxLength={500} value={rules.application_terms.join(',')}
        onChange={e=>change('application_terms',e.target.value.split(','))}/></label>
      <button className="btn btn--primary" disabled={!draft||!validWeights(rules.value_weights)||!validWeights(rules.confidence_weights)}
        onClick={()=>void run(false)}>保存评分规则</button>
    </fieldset>}
    {pending&&<button className="btn" disabled={busy} onClick={()=>void run(true)}>查询原评分保存回执</button>}
    <button className="btn" disabled={!editable||!!draft||!current} onClick={()=>void recompute(false)}>重算获准的新加坡企业评分</button>
    {batchPending&&<button className="btn" disabled={busy} onClick={()=>void recompute(true)}>查询评分重算回执</button>}
    {current&&<details><summary>当前版本与历史</summary><p>{current.revision}</p><ul>{settings.data?.history.map(row=>
      <li key={`${row.revision}-${row.saved_at}`}>{row.revision} · {row.saved_at&&new Date(row.saved_at).toLocaleString('zh-CN')}</li>)}</ul>
      {settings.data?.history_partial&&<p>当前显示最近 20 个修订。</p>}</details>}
  </section>;
}

function DestinationEditor() {
  const catalog=useRead<Destinations>({operation:'formal_destinations'});
  const [selected,setSelected]=useState<string[]>([]);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState<ApiFault|null>(null);
  const [message,setMessage]=useState('');
  const choices=catalog.data?.items.filter(row=>row.source_scope_current||row.lead||row.crm)||[];
  async function review(scope:'lead'|'lead_crm'|'revoke') {
    if(!window.__TAURI_INTERNALS__||!selected.length||busy)return;
    setBusy(true);setError(null);setMessage('');
    try {
      const proof=await window.__TAURI_INTERNALS__.invoke('api_workspace',{request:{operation:'formal_destination_review',
        operation_id:crypto.randomUUID(),shards:selected,scope}}) as Envelope<{state:string;error?:string}>;
      if(proof?.api_version!=='lead-http.v1'||!proof.data?.state)throw fault('acra_rights_result_check_required',409);
      if(proof.data.state==='blocked')throw fault(proof.data.error||'destination_review_unavailable',403);
      setMessage(proof.data.state==='cancelled'?'已取消。':'已完成当前选择，请以用途状态为准。');
    }catch(problem){setError(normalizeFault(problem));}
    finally{setBusy(false);catalog.refresh();}
  }
  return <section className="setting-group" aria-label="新加坡正式业务用途">
    <h2 className="setting-group__title">新加坡正式业务用途</h2>
    <p>对当前有效分片集中审核。只纳入核实的企业登记名称及 UEN。</p>
    <ErrorNotice error={error||catalog.error}/>{message&&<p role="status">{message}</p>}
    <fieldset disabled={busy}><legend>分片及用途状态</legend>
      {choices.map(row=><label className="setting-row" key={row.dataset_id}><input type="checkbox" checked={selected.includes(row.shard)}
        onChange={()=>setSelected(previous=>previous.includes(row.shard)?previous.filter(shard=>shard!==row.shard):[...previous,row.shard])}/>
        {row.shard} · 正式线索{row.lead?'已获准':'待审阅'} · 客户库{row.crm?'已获准':'待审阅'}</label>)}
      {!choices.length&&<p>当前没有适用原始权利的分片。</p>}
      <div className="toolbar">
        <button className="btn" disabled={!selected.length} onClick={()=>void review('lead')}>只审阅正式线索用途</button>
        <button className="btn" disabled={!selected.length} onClick={()=>void review('lead_crm')}>审阅正式线索和 CRM 用途</button>
        <button className="btn btn--danger" disabled={!selected.length} onClick={()=>void review('revoke')}>撤销所选业务用途</button>
      </div>
    </fieldset>
  </section>;
}

export function OsmReview() {
  const [proof,setProof]=useState<{state:string;records?:number}|null>(null);
  const [error,setError]=useState<ApiFault|null>(null);
  const [busy,setBusy]=useState(false);
  async function run(approve=false) {
    if(!window.__TAURI_INTERNALS__||busy)return;
    setBusy(true);setError(null);
    try {
      const response=await window.__TAURI_INTERNALS__.invoke('api_workspace',{request:approve?
        {operation:'sg_osm_import',operation_id:crypto.randomUUID()}:{operation:'sg_osm_status'}}) as Envelope<{state:string;records?:number;error?:string}>;
      if(response?.api_version!=='lead-http.v1'||!response.data?.state)throw fault('sg_osm_review_unavailable',503);
      if(response.data.state==='blocked')throw fault(response.data.error||'sg_osm_review_unavailable',409);
      setProof(response.data);
    } catch(problem) {setError(normalizeFault(problem));}
    finally {setBusy(false);}
  }
  return <section className="setting-group" aria-label="新加坡地图来源">
    <h2 className="setting-group__title">新加坡地图来源</h2>
    <ErrorNotice error={error}/>
    {proof&&<p role="status">{proof.state==='ready'?`${proof.records} 个本地场所待审阅`:proof.state==='committed'?
      `已入库 ${proof.records} 个场所`:proof.state==='already_installed'?'本机已有来源包':proof.state==='cancelled'?'已取消':'当前无待审阅来源包'}</p>}
    <div className="toolbar">
      <button className="btn" disabled={busy} onClick={()=>void run()}>检查本地地图来源包</button>
      <button className="btn" disabled={busy||proof?.state!=='ready'} onClick={()=>void run(true)}>审阅并接收 OSM 场所</button>
    </div>
  </section>;
}

type OvertureOutcome={state:string;records?:number|null;requests?:number|null;entity_bytes?:number|null;error?:string};
type OvertureReviewResult=OvertureOutcome&{release?:string;published_bytes?:number;last?:OvertureOutcome|null};
type OvertureBatchResult=OvertureOutcome&{committed_groups?:number[];remaining_groups?:number[];max_requests?:number;expires_at?:string};

export function OvertureReview() {
  const [proof,setProof]=useState<OvertureReviewResult|null>(null);
  const [batch,setBatch]=useState<OvertureBatchResult|null>(null);
  const [error,setError]=useState<ApiFault|null>(null);
  const [busy,setBusy]=useState(false);
  async function run(receive=false) {
    if(!window.__TAURI_INTERNALS__||busy)return;
    setBusy(true);setError(null);
    try {
      const response=await window.__TAURI_INTERNALS__.invoke('api_workspace',{request:receive?
        {operation:'sg_overture_receive',operation_id:crypto.randomUUID()}:{operation:'sg_overture_status'}}) as Envelope<OvertureReviewResult>;
      if(response?.api_version!=='lead-http.v1'||!response.data?.state)throw fault('sg_overture_review_unavailable',503);
      setProof(response.data);
      if(response.data.error&&response.data.state==='blocked')setError(fault(response.data.error,409));
    }catch(problem){setError(normalizeFault(problem));}
    finally{setBusy(false);}
  }
  async function runBatch(action:'status'|'review'|'revoke') {
    if(!window.__TAURI_INTERNALS__||busy)return;
    setBusy(true);setError(null);
    try {
      const request=action==='status'?{operation:'sg_overture_batch_status'}:
        {operation:action==='review'?'sg_overture_batch_review':'sg_overture_batch_revoke',operation_id:crypto.randomUUID()};
      const response=await window.__TAURI_INTERNALS__.invoke('api_workspace',{request}) as Envelope<OvertureBatchResult>;
      if(response?.api_version!=='lead-http.v1'||!response.data?.state)throw fault('sg_overture_review_unavailable',503);
      setBatch(response.data);
      if(response.data.error&&response.data.state==='blocked')setError(fault(response.data.error,409));
    }catch(problem){setError(normalizeFault(problem));}
    finally{setBusy(false);}
  }
  const outcome=proof?.last||proof;
  const statusLabels:Record<string,string>={ready:'发布资产已就绪',normal_mode_required:'请使用正常运行模式',
    completed:'分段采集已完成',cancelled:'本次采集已取消',failed:'分段采集失败',blocked:'本次采集暂不可用',
    needs_reconciliation:'请求结果待对账',closed_unresolved:'原执行已结束，请求结果仍未知',
    running:'正在分段采集',queued:'任务等待领取',authorized_not_started:'已审阅，任务尚未开始',
    batch_active:'有限期批量队列已启用'};
  const batchLabels:Record<string,string>={no_batch:'未开启批量执行',ready:'等待领取下一行组',waiting_quota:'等待下一个 UTC 额度周期',
    running:'正在处理下一行组',completed:'已完成获准行组',source_busy:'等待现有来源任务结束',
    needs_reconciliation:'已停止，未知请求待对账',interrupted:'已停止，未取得完整行组回执',
    dispatch_expired:'行组执行窗口已结束，需重新审阅',expired:'批量授权已到期',revoked:'批量授权已撤销',
    source_rights:'现行来源权利待核对',request_budget:'累计授权额度不足',cancelled:'已取消',
    batch_requires_existing_rights_and_receipts:'需先有适用权利及已核验的版本和分组回执',
    normal_mode_required:'请使用正常运行模式'};
  const activeBatch=['ready','waiting_quota','running','source_busy','needs_reconciliation'].includes(batch?.state||'');
  const revocableBatch=activeBatch||['interrupted','dispatch_expired','source_rights','request_budget'].includes(batch?.state||'');
  const reasons:Record<string,string>={request_budget:'请求额度不足',resource_limit:'达到获准的资源上限',source_rights:'来源或字段超出适用权利',
    overture_http_error:'发布服务返回未预期的 HTTP 状态',overture_range_invalid:'发布服务返回的分段或版本边界不符',
    overture_asset_changed:'发布资产版本已变化',response_format:'发布资产格式需核实',overture_network_prohibited:'当前运行环境禁止来源请求'};
  return <section className="setting-group" aria-label="新加坡 Overture Places">
    <h2 className="setting-group__title">新加坡 Overture Places</h2>
    <ErrorNotice error={error}/>
    {busy&&<p role="status">正在核验发布信息或接收分段，请保留主窗口。</p>}
    {outcome&&<p role="status">{statusLabels[outcome.state]||'分段采集状态待核验'}
      {proof?.release&&` · ${proof.release}`}{outcome.requests!=null&&` · ${outcome.requests} 次请求`}
      {outcome.entity_bytes!=null&&` · ${outcome.entity_bytes.toLocaleString()} 字节`}
      {outcome.records!=null&&` · ${outcome.records} 个合法场所`}
      {outcome.error&&reasons[outcome.error]&&` · ${reasons[outcome.error]}`}</p>}
    <div className="toolbar">
      <button className="btn" disabled={busy} onClick={()=>void run()}>检查分段采集状态</button>
      <button className="btn" disabled={busy||!['ready','needs_reconciliation'].includes(proof?.state||'')} onClick={()=>void run(true)}>
        {proof?.state==='needs_reconciliation'?'审阅并结束待对账执行':'审阅并开始分段采集'}</button>
    </div>
    <p>有限期队列在正常模式主窗口打开时领取新行组。已提交行组跨日及重开后继续保留。</p>
    {batch&&<p role="status">{batchLabels[batch.state]||'批量执行状态待核验'}
      {Array.isArray(batch.remaining_groups)&&` · 剩余 ${batch.remaining_groups.length} 组`}
      {batch.requests!=null&&batch.max_requests!=null&&` · 请求 ${batch.requests}/${batch.max_requests}`}
      {batch.expires_at&&` · 到期 ${new Date(batch.expires_at).toLocaleString('zh-CN')}`}</p>}
    <div className="toolbar">
      <button className="btn" disabled={busy} onClick={()=>void runBatch('status')}>检查批量队列</button>
      <button className="btn" disabled={busy||activeBatch} onClick={()=>void runBatch('review')}>审阅剩余行组</button>
      <button className="btn" disabled={busy||!revocableBatch} onClick={()=>void runBatch('revoke')}>撤销批量授权</button>
    </div>
  </section>;
}

export function FusionSettings() {
  const {session,generation}=useConnection();
  return session?.role==='admin'&&session.countries.includes('SG')?<div key={`${session.employee_id}:${generation}`}>
    <OsmReview/><OvertureReview/><ScoreEditor employee={session.employee_id}/><DestinationEditor/>
  </div>:null;
}
