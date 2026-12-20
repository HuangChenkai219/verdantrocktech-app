import {useState} from 'react';
import {Link} from 'react-router-dom';
import {ErrorNotice,useRead} from './connection';
import type {BudgetDimension} from './contracts';

const labels:Record<BudgetDimension,string>={company:'公司',provider:'Provider',account:'计费账户',dataset:'数据集',country:'国家',region:'地区',employee:'员工',grant:'授权',grant_revision:'授权修订',task:'任务',run:'运行',plan:'计划',usage:'Usage ID',operation:'Operation ID'};
const value=(item:unknown)=>typeof item==='number'||typeof item==='string'?item:'未取得';
const style={whiteSpace:'pre-wrap',overflowWrap:'anywhere'} as const;
interface Budget {
 schema:string;bucket:string;limits:Record<string,number|null>|null;periods_utc:Record<string,{requests:number;charged_microusd:number}>;
 requests_remaining:Record<string,number|null>;reserved:number;sent:number;confirmed:number;unknown:number;released:number;
 confirmed_microusd:number|null;actual_microusd:number|null;unsettled_microusd:number;reserved_microusd:number;
 request?:{usage_id:number;operation_id:string;state:string};events?:unknown[];run_id?:string;valid_from?:string;valid_until?:string;
}
interface LegacyBudget {schema:'worker-budget-legacy-desktop.v1';items:{provider:string;status:string;entries:number;estimated_microusd:number}[]}
interface ExecutionEvidence {
 items:{usage_id:number;provider:string;sku:string;observed_at:string;state:string|null;legacy_state:string|null;operation_id:string|null;evidence_class:string}[];
 reference:Record<string,unknown>|null;authority_check:string;blocked_reason:string|null;external_pending:boolean;truncated:boolean;
}

export function BudgetPanel(){
 const [dimension,setDimension]=useState<BudgetDimension>('company'),[key,setKey]=useState('');
 const [query,setQuery]=useState<{dimension:BudgetDimension;key?:string}>({dimension:'company'});
 return <section className="drawer-section" data-budget-state>
  <h3>统一 UsageLedger 预算</h3>
  <form className="toolbar" onSubmit={event=>{event.preventDefault();setQuery({dimension,key:key.trim()||undefined});}}>
   <label>预算维度<select className="select" value={dimension} onChange={event=>{setDimension(event.target.value as BudgetDimension);setKey('');}}>{Object.entries(labels).map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label>
   <label>范围键<input className="input" maxLength={240} value={key} onChange={event=>setKey(event.target.value)} required={dimension!=='company'}/></label>
   <button className="btn" type="submit" disabled={dimension!=='company'&&!key.trim()}>查询原账本</button>
  </form>
  <p>旧账本支持公司（范围键留空）、Provider（如 sg_bca）和国家（如 SG）。治理账本另支持地区（国家:地区ID）、授权修订（Grant ID:修订）和数据集（provider/product/dataset）等。</p>
  <p role="status">当前查询 · {labels[query.dimension]} {query.key}
   {(dimension!==query.dimension||key.trim()!==(query.key??''))?' · 新筛选尚未应用':''}</p>
  <BudgetResult key={JSON.stringify(query)} dimension={query.dimension} scopeKey={query.key}/>
 </section>;
}

function BudgetResult({dimension,scopeKey}: {dimension:BudgetDimension;scopeKey?:string}) {
 const reading=useRead<Budget|LegacyBudget>({operation:'desktop_budget',dimension,key:scopeKey});
 const data=reading.error?null:reading.data;
 const legacy=data?.schema==='worker-budget-legacy-desktop.v1'&&'items' in data?data:null;
 return <div>
  <ErrorNotice error={reading.error}/>
  {reading.loading&&<p>正在读取权威账本。</p>}
  {reading.error?.code==='usage_governance_unconfigured'&&<p>本工作区尚未装配治理分项。可在原运行详情查看旧账本证据。</p>}
  {legacy&&<div data-legacy-budget><p>本工作区读取的是可见国家的旧账本。治理分项、发送次数、可用余额和账单未取得。</p>
   <p>可见账本记录 {legacy.items.reduce((n,row)=>n+row.entries,0)} 条 · 预估合计 {legacy.items.reduce((n,row)=>n+row.estimated_microusd,0)} 微美元</p>
   {!legacy.items.length&&<p>所选范围没有可见记录。</p>}
   <ul>{legacy.items.map(row=><li key={`${row.provider}:${row.status}`}>{row.provider} · {row.status} · {row.entries} 条 · 预估 {row.estimated_microusd} 微美元</li>)}</ul></div>}
  {data?.schema==='worker-budget-desktop.v1'&&'periods_utc' in data&&<>
   <p>合成账本 · {labels[dimension]} {data.bucket} · 发送交接 {data.sent} · 已确认 {data.confirmed} · 预留 {data.reserved} · UNKNOWN {data.unknown} · 已释放 {data.released}</p>
   <dl className="kv">
    {(['daily','monthly','total'] as const).map(period=><div key={period} style={{display:'contents'}}><dt>{{daily:'每日',monthly:'每月',total:'累计'}[period]}请求（UTC）</dt><dd>已占用 {value(data.periods_utc[period]?.requests)} / 上限 {value(data.limits?.[`requests_${period}`])} · 剩余 {value(data.requests_remaining[period])} · 费用上限 {value(data.limits?.[`cost_${period}_microusd`])} 微美元</dd></div>)}
    <dt>合成费用（微美元）</dt><dd>已确认 {value(data.confirmed_microusd)} · 未结算 {value(data.unsettled_microusd)} · 预留估算 {value(data.reserved_microusd)} · 账单 {value(data.actual_microusd)}</dd>
    <dt>并发上限与授权有效期</dt><dd>{value(data.limits?.concurrency)} · {value(data.valid_from)} → {value(data.valid_until)}</dd>
   </dl>
   {data.request&&<><p>Usage ID {data.request.usage_id} · Operation ID {data.request.operation_id} · {data.request.state}</p>
    {data.run_id&&<Link to={'/leads/logs?run='+encodeURIComponent(data.run_id)}>查看原运行</Link>}
    {data.request.state==='UNKNOWN'&&<p role="alert">待对账 · 原预留继续占用额度。</p>}
    <details open><summary>发送意图、交接、响应与结算证据</summary><pre style={style}>{JSON.stringify(data.events,null,2)}</pre></details></>}
  </>}
  <button className="btn" onClick={reading.refresh}>刷新预算与证据</button>
 </div>;
}

export function RunEvidencePanel({id}:{id:string}){
 const reading=useRead<ExecutionEvidence>({operation:'run_execution_evidence',id});
 const [usage,setUsage]=useState<number|null>(null);
 const data=reading.error?null:reading.data;
 return <section data-run-execution-evidence>
  <h4>执行围栏、请求与对账</h4><ErrorNotice error={reading.error}/>
  {reading.loading&&<p>正在读取原运行请求证据。</p>}
  {data&&<><p>当前授权检查 {data.authority_check} · 运行阻断 {data.blocked_reason??'未记录'} · {data.external_pending?'存在待对账结果':'没有在途标记'} · 只读核对，不重发请求</p>
   {data.reference&&<details><summary>执行引用、授权与发布版本</summary><pre style={style}>{JSON.stringify(data.reference,null,2)}</pre></details>}
   {!data.items.length&&<p>此运行没有可见账本记录。</p>}
   {data.truncated&&<p>仅显示最近 100 条。</p>}
   <ul>{data.items.map(row=><li key={row.usage_id}>Usage ID {row.usage_id} · {row.provider}/{row.sku} · {row.evidence_class==='synthetic'?'合成':'历史来源未分类'} · {row.state??`旧账本 ${row.legacy_state}，无治理交接证据`} · {row.observed_at} · 操作 {row.operation_id??'原账本未记录'}
    {row.state&&<button className="btn" onClick={()=>setUsage(row.usage_id)}>查阅请求与对账证据</button>}</li>)}</ul>
   {usage!==null&&data.items.some(row=>row.usage_id===usage&&row.state)&&<BudgetResult dimension="usage" scopeKey={String(usage)}/>}
  </>}
  <button className="btn" onClick={reading.refresh}>刷新原运行证据</button>
 </section>;
}
