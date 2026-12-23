import {PageActions} from '../layouts/PageActions';
import {useEffect,useState} from 'react';
import {Link,useNavigate,useSearchParams} from 'react-router-dom';
import {collectionApi} from './collection-control';
import {normalizeFault} from './client';
import type {ApiFault} from './contracts';
import {ErrorNotice,useConnection} from './connection';
import './lead-operations.css';

const heads = {SY01B:'商品混凝土',CR10A:'自动化预制','SB(PC)':'预制结构构件',SY01C:'基础建材供应'};
type Settings={cache_only:boolean;workheads:string[]};
type Summary={settings:Settings;revision:string;day:string;grants:Record<string,{state:string;until?:string;daily?:number}>;
  snapshots:{pages:number;n:number;earliest:string|null};pending:{id:string;provider:string;status:string}[];
  usage:{provider:string;status:string;n:number;today:number;cost:number}[]};
type Preview={previous:string|null;blocked:boolean;offset:number;limit:number;fields:string};
type Cleanup={status:'completed'|'partial'|'unknown';counts?:{candidate:number;review:number;metadata:number;csv:number}};
function CandidateCleanup({employee}:{employee:string}){
  const key='acra:retention:'+employee;
  const [pending,setPending]=useState(()=>localStorage.getItem(key));
  const [confirm,setConfirm]=useState(false);
  const [saving,setSaving]=useState(false);
  const [message,setMessage]=useState('');
  async function run(){
    if(saving||(!confirm&&!pending))return;
    setSaving(true);setMessage('');
    const operation_id=pending||crypto.randomUUID();
    try{
      localStorage.setItem(key,operation_id);setPending(operation_id);
      const {data}=await collectionApi.execute<Cleanup>({operation:'acra_retention_cleanup',operation_id});
      const c=data?.counts;
      if(!c||!['completed','partial'].includes(data.status)||![c.candidate,c.review,c.metadata,c.csv].every(n=>Number.isSafeInteger(n)&&n>=0)){
        setMessage('原操作结果未确认，请保留原操作编号核对。');return;
      }
      setMessage(`${data.status==='completed'?'清理完成':'部分完成，请核查维护记录'} · 候选 ${c.candidate} · 复核 ${c.review} · 元数据 ${c.metadata} · 文件 ${c.csv}`);
      localStorage.removeItem(key);setPending(null);
    }catch(e){
      const error=normalizeFault(e);
      setMessage('维护未确认 · '+error.code+'。请按原操作编号核实。');
    }finally{setConfirm(false);setSaving(false);}
  }
  return <section aria-label="登记资料维护">
    <h3>ACRA 到期资料</h3>
    <p>只按原留存期限回收过期资料，无法撤销。未到期资料保留。</p>
    {pending?<><p>原操作编号 {pending}</p><button className="btn" disabled={saving} onClick={()=>void run()}>按原编号继续核对</button></>:
      confirm?<div className="toolbar"><button className="btn btn--danger" disabled={saving} onClick={()=>void run()}>确认清理到期资料</button>
        <button className="btn" disabled={saving} onClick={()=>setConfirm(false)}>取消清理</button></div>:
      <button className="btn" onClick={()=>{setMessage('');setConfirm(true);}}>清理到期资料</button>}
    {message&&<p role="status">{message}</p>}
  </section>;
}

export function LeadOperations({mode,pageActions=false,embedded=false,onSaved}:{
  mode:'parameters'|'maintenance';pageActions?:boolean;embedded?:boolean;onSaved?:()=>void
}){
  const {session,generation}=useConnection();
  const [data,setData]=useState<Summary|null>(null);
  const [draft,setDraft]=useState<Settings|null>(null);
  const [revision,setRevision]=useState(0);
  const [busy,setBusy]=useState(false);
  const [notice,setNotice]=useState('');
  const [error,setError]=useState<ApiFault|null>(null);
  const [field,setField]=useState<'workhead'|'keyword'>('keyword');
  const [value,setValue]=useState('precast');
  const [offset,setOffset]=useState(0);
  const [limit,setLimit]=useState(50);
  const [preview,setPreview]=useState<Preview|null>(null);
  const navigate=useNavigate();
  const [params]=useSearchParams();
  useEffect(()=>{
    let closed=false;
    setData(null);setDraft(null);setPreview(null);setError(null);
    if(session?.role!=='admin'||!session.countries.includes('SG'))return;
    collectionApi.execute<Summary>({operation:'bca_collection_summary'}).then(({data:result})=>{
      if(closed)return;
      if(!result?.settings||!Array.isArray(result.settings.workheads)||!result.grants||!result.snapshots||
          !Array.isArray(result.pending)||!Array.isArray(result.usage))throw {code:'invalid_api_response'};
      setData(result);setDraft(result.settings);
    }).catch(e=>{if(!closed)setError(normalizeFault(e));});
    return()=>{closed=true;};
  },[session?.employee_id,generation,revision]);
  async function save(){
    if(!draft||!data||busy)return;
    setBusy(true);setError(null);setNotice('');
    try{
      const result=await collectionApi.execute<{settings:Settings;revision:string}>({
        operation:'bca_collection_options',operation_id:crypto.randomUUID(),revision:data.revision,...draft});
      if(!result.data?.revision)throw {code:'invalid_api_response'};
      const latest=(await collectionApi.execute<Summary>({operation:'bca_collection_summary'})).data
      if(latest.revision!==result.data.revision||latest.settings.cache_only!==draft.cache_only||
        [...latest.settings.workheads].sort().join()!==[...draft.workheads].sort().join())throw {code:'revision_conflict'}
      setData(latest);setDraft(latest.settings);onSaved?.();setNotice('已保存，下次一键采集生效。');
    }catch(e){setError(normalizeFault(e));}finally{setBusy(false);}
  }
  async function query(execute:boolean){
    if(busy)return;
    setError(null);setBusy(true);
    try{
      const response=await collectionApi.execute<Preview>({operation:'bca_collection_query',
        operation_id:crypto.randomUUID(),field,value,offset,limit,execute});
      if(execute)navigate('/leads/tasks');
      else setPreview(response.data);
    }catch(e){setError(normalizeFault(e));}finally{setBusy(false);}
  }
  const invalid=!Number.isInteger(offset)||!Number.isInteger(limit)||offset<0||limit<1||limit>100||offset+limit>1000||
    !(field==='keyword'?/^[a-z]{2,32}(?:[ -][a-z]{2,32}){0,3}$/:/^(?:[A-Z]{2}[0-9]{2}[A-Z]?|SB\(PC\))$/).test(value);
  const refreshButton=<button className="btn" disabled={busy} onClick={()=>{setNotice('');setRevision(v=>v+1);}}>刷新资料</button>;
  const changed=!!draft&&!!data&&(draft.cache_only!==data.settings.cache_only||
      [...draft.workheads].sort().join()!==[...data.settings.workheads].sort().join())
  return <section className={embedded?'lead-ops ops-editor':'card lead-ops'} data-lead-ops={mode}>
    {!embedded&&<div className="toolbar"><h2>{mode==='parameters'?'行业与范围':'资料维护'}</h2>
      <span className="toolbar__spacer"/>{pageActions?<PageActions>{refreshButton}</PageActions>:refreshButton}</div>}
    <ErrorNotice error={error}/>
    {!data&&!error&&<p role="status">正在读取资料…</p>}
    {notice&&<p role="status">{notice}</p>}
    {data&&draft&&mode==='parameters'&&<>
      <fieldset disabled={busy}><legend>{embedded?'一键采集范围':'新加坡 · 一键采集'}</legend>
        <div className="toolbar ops-heads">{Object.entries(heads).map(([code,label])=><label key={code}>
          <input type="checkbox" checked={draft.workheads.includes(code)}
            onChange={e=>{setNotice('');setDraft({...draft,workheads:e.target.checked?[...draft.workheads,code]:draft.workheads.filter(c=>c!==code)});}}/>
          <span>{label} <small>{code}</small></span></label>)}</div>
        <label><input type="checkbox" checked={draft.cache_only} onChange={e=>{setNotice('');setDraft({...draft,cache_only:e.target.checked});}}/>
          仅分析本机留存，不联网、不入库</label>
        <p>仅查询所选类别，按 UEN 去重。同名冲突待核实，缺失字段只从获准证据补齐。</p>
        {!draft.workheads.length&&<small role="alert">至少选择一个登记类别。</small>}
        <div className="toolbar"><button className="btn btn--primary" disabled={!draft.workheads.length||!changed} onClick={()=>void save()}>保存采集参数</button>
          <button className="btn" disabled={!changed} onClick={()=>{setDraft(data.settings);setNotice('');}}>还原已保存值</button>
          <Link className="btn btn--text" to="/leads/tasks">前往采集任务</Link></div>
      </fieldset>
      <details className="ops-lookup" open={params.get('section')==='query'}><summary>定向补查 · 预览与执行</summary>
        <p>仅限公开行业词或登记类别。每页最多 100 条，最多 1,000 条。只保存获准字段，不自动入库。</p>
        <fieldset disabled={busy} className="toolbar ops-lookup-form" onChange={()=>setPreview(null)}>
          <label>检索方式 <select className="select" value={field} onChange={e=>{setField(e.target.value as typeof field);setValue(e.target.value==='keyword'?'precast':'CR10B');}}><option value="keyword">行业词</option><option value="workhead">登记类别</option></select></label>
          <label>查询词 <input className="input" value={value} maxLength={80} onChange={e=>setValue(e.target.value)}/></label>
          <label>起始偏移 <input className="input" type="number" value={offset} min={0} onChange={e=>setOffset(e.target.valueAsNumber)}/></label>
          <label>每页条数 <input className="input" type="number" value={limit} min={1} max={100} onChange={e=>setLimit(e.target.valueAsNumber)}/></label>
          <button className="btn" onClick={()=>void query(false)} disabled={busy||invalid}>预览查询</button>
        </fieldset>
        {invalid&&<p role="alert">请检查行业词、类别和分页范围。</p>}
        {preview&&<><p>偏移 {preview.offset}，最多 {preview.limit} 条 · {preview.fields}</p>
          {preview.blocked?<p>同来源有未决请求，禁止再次发送。请核对运行日志。</p>:
          preview.previous&&!['completed','partial'].includes(preview.previous)?<p>该页已有执行记录：{preview.previous}，请核对原回执。</p>:
          <button className="btn btn--primary" disabled={busy||invalid} onClick={()=>void query(true)}>{preview.previous?'复用此页留存':'确认联网补查这一页'}</button>}</>}
      </details>
    </>}
    {data&&mode==='maintenance'&&<>
      <p>在期 BCA 加密投影回执 {data.snapshots.pages} 页，{data.snapshots.n} 条来源记录。{data.snapshots.earliest&&'最早到期：'+new Date(data.snapshots.earliest).toLocaleString()}</p>
      <p>系统按期限回收。仅核验原执行，不重发未知结果。</p>
      <details><summary>核对未决执行（{data.pending.length}）</summary>
        {data.pending.map(r=><p key={r.id}><Link to={'/leads/logs?run='+r.id}>{r.provider} · {r.id}</Link> · {r.status}</p>)}</details>
    </>}
    {mode==='maintenance'&&session?.role==='admin'&&session.countries.includes('SG')&&
      <CandidateCleanup key={session.employee_id} employee={session.employee_id}/>}
  </section>;
}
