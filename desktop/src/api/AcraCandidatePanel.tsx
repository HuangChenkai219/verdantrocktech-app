import {usePageActivity} from '../layouts/page-activity'
import {useSearchParams} from "react-router-dom";
import { useEffect, useRef, useState } from "react";
import { Table, type Column } from "../components/ui/Table";
import { Tag } from "../components/ui/Tag";
import { api, normalizeFault } from "./client";
import { ErrorNotice, useRead } from "./connection";
import type { AcraDecision, ApiFault, ReviewReceipt } from "./contracts";

type Row={id:string;name:string;uen:string;ssic:string;shard:string;received_at:string;status:string;content_expires_at:string;
  version_confidence:string;batch_id:string|null;registration_match:string|null;
  industry_matches?:{code:string;side:"primary"|"secondary"}[];product_matches?:string[]};
type Detail={id:string;revision:string;status:string;fields:Record<string,string>;evidence:Record<string,string>|null;
  candidate_receipt:Record<string,unknown>|null;can_review:boolean;content_expires_at:string;review_expires_at:string;
  history:{id:string;actor:string;action:string;reason:string;prior_status:string;new_status:string;created_at:string}[]};
const labels:Record<string,string>={pending:"待复核",evidence_usable:"证据可用",rejected:"拒绝",needs_supplement:"待补充资料",undo:"撤销上一决定"};
const matches:Record<string,string>={new:"新候选",duplicate:"重复观察",conflict:"登记变更待核对",new_observation:"新增观察"};
const fields:Record<string,string>={uen:"UEN",entity_name:"登记名称",entity_type_description:"企业类型",entity_status_description:"登记状态",
  registration_incorporation_date:"登记日期",primary_ssic_code:"主要 SSIC",primary_ssic_description:"主要 SSIC 说明",
  secondary_ssic_code:"次要 SSIC",secondary_ssic_description:"次要 SSIC 说明"};
const evidenceLabels:Record<string,string>={snapshot_id:"Snapshot ID",source_receipt_id:"SourceReceipt ID",full_schema_sha256:"Schema SHA256",
  csv_sha256:"CSV SHA256",response_sha256:"Datastore 响应 SHA256",metadata_sha256:"Metadata SHA256",
  projection_schema_sha256:"投影 Schema SHA256",version_confidence:"来源观测",
  binding_sha256:"绑定 SHA256",source_url:"官方来源",licence_url:"来源许可"};
const columns:Column<Row>[]=[
  {key:"name",title:"登记名称"},{key:"uen",title:"UEN"},
  {key:"industry_matches",title:"登记行业命中",render:r=>r.industry_matches?.map(x=>`${x.side==="primary"?"主要":"次要"} ${x.code}`).join("、")||r.ssic},
  {key:"product_matches",title:"待核实的产品关联",render:r=>r.product_matches?.join("、")||"—"},
  {key:"shard",title:"分片"},{key:"version_confidence",title:"Snapshot"},
  {key:"registration_match",title:"匹配状态",render:r=>r.registration_match?matches[r.registration_match]??"待核对":"—"},
  {key:"received_at",title:"接收时间",render:r=>new Date(r.received_at).toLocaleString()},
  {key:"status",title:"复核状态",render:r=><Tag tone="neutral">{labels[r.status]??r.status}</Tag>},
  {key:"content_expires_at",title:"候选到期",render:r=>new Date(r.content_expires_at).toLocaleString()},
];
const REVALIDATE_MS=5000;
const products=["超级粉煤灰","超级掺合料","管桩免压蒸掺合料"];
type Search={batch_id:string;code:string;uen:string;name:string;product:string;side:""|"primary"|"secondary"};
const emptySearch:Search={batch_id:"",code:"",uen:"",name:"",product:"",side:""};

export function AcraCandidatePanel({routeFilters=false}:{routeFilters?:boolean}){
  const [params,setParams]=useSearchParams();
  const [localStatus,setLocalStatus]=useState("");
  const routeStatus=params.get('review')||'';
  const status=routeFilters?(['pending','evidence_usable','rejected','needs_supplement'].includes(routeStatus)?routeStatus:''):localStatus;
  function setStatus(value:string){
    if(!routeFilters){setLocalStatus(value);return;}
    const next=new URLSearchParams(params);
    if(value)next.set('review',value);else next.delete('review');
    setParams(next);
  }
  useEffect(()=>{setOffset(0);setSelected(null);},[status]);
  const [since,setSince]=useState("");
  const [offset,setOffset]=useState(0);
  const [source,setSource]=useState("");
  const [search,setSearch]=useState(emptySearch);
  const [filters,setFilters]=useState(search);
  const [selected,setSelected]=useState<string|null>(null);
  const activity=usePageActivity()
  const [clock,setClock]=useState(Date.now());
  useEffect(()=>{const t=setInterval(()=>{if(activity.visible())setClock(Date.now())},1000);return()=>clearInterval(t);},[]);
  const list=useRead<{items:Row[];next_offset:number|null}>({operation:"acra_candidates",status:status||undefined,
    since:since||undefined,shard:source||undefined,offset,batch_id:filters.batch_id||undefined,
    code:filters.code||undefined,uen:filters.uen||undefined,name:filters.name.trim()||undefined,
    product:filters.product||undefined,side:filters.side||undefined},REVALIDATE_MS);
  const detail=useRead<Detail>(selected?{operation:"acra_candidate",id:selected}:null,REVALIDATE_MS);
  const fresh=(validatedAt?:number)=>validatedAt!==undefined&&clock-validatedAt<=REVALIDATE_MS*2;
  const viewed=fresh(detail.validatedAt)&&detail.data?.id===selected?detail.data:null;
  const visible=viewed&&Date.parse(viewed.content_expires_at)>clock?viewed:null;
  const jsonEvidence=visible?.candidate_receipt?.raw_file_status==="not_retained";
  const fileExpiry=jsonEvidence?undefined:(visible?.candidate_receipt?.retention as Record<string,string>|undefined)?.csv;
  const fileExpired=visible?.candidate_receipt?.raw_file_status==="expired"||(fileExpiry!==undefined&&Date.parse(fileExpiry)<=clock);
  const refresh=()=>{detail.refresh();list.refresh();};
  const candidateColumns=columns.map(column=>column.key==="name"
    ? {...column,render:(row:Row)=><button className="btn btn--sm" onClick={()=>setSelected(row.id)}>{row.name}</button>}
    : column);
  return <section data-acra-candidates>
    <div className="toolbar">
      <label>复核状态 <select className="select" value={status} onChange={e=>{setStatus(e.target.value);setOffset(0);}}>
        <option value="">全部状态</option>{Object.keys(labels).filter(x=>x!=="undo").map(x=><option key={x} value={x}>{labels[x]}</option>)}
      </select></label>
      <label>接收日期起（UTC） <input className="input" type="date" value={since} onChange={e=>{setSince(e.target.value);setOffset(0);}}/></label>
      <label>来源 <select className="select" value={source} onChange={e=>{setSource(e.target.value);setOffset(0);}}>
        <option value="">全部许可分片</option>
        {[..."ABCDEFGHIJKLMNOPQRSTUVWXYZ","Others"].map(shard=><option key={shard} value={shard}>{shard}</option>)}
      </select></label>
      <button className="btn" onClick={refresh}>刷新</button>
    </div>
    <form className="toolbar" onSubmit={event=>{
      event.preventDefault();setFilters(search);setOffset(0);setSelected(null);
    }}>
      <label>登记名称 <input className="input" maxLength={120} value={search.name}
        onChange={e=>setSearch({...search,name:e.target.value})}/></label>
      <label>潜在适用产品 <select className="select" value={search.product} onChange={e=>setSearch({...search,product:e.target.value})}>
        <option value="">全部</option>{products.map(product=><option key={product}>{product}</option>)}
      </select></label>
      <label>登记行业侧 <select className="select" value={search.side} onChange={e=>setSearch({...search,side:e.target.value as Search["side"]})}>
        <option value="">主要或次要</option><option value="primary">主要</option><option value="secondary">次要</option>
      </select></label>
      <label>批次 ID <input className="input" maxLength={36} pattern="[0-9a-f-]{36}" value={search.batch_id}
        onChange={e=>setSearch({...search,batch_id:e.target.value.trim().toLowerCase()})}/></label>
      <label>命中 SSIC <input className="input" maxLength={5} inputMode="numeric" pattern="[0-9]{5}" value={search.code}
        onChange={e=>setSearch({...search,code:e.target.value})}/></label>
      <label>UEN <input className="input" maxLength={10} pattern="[A-Z0-9]{9,10}" value={search.uen}
        onChange={e=>setSearch({...search,uen:e.target.value.trim().toUpperCase()})}/></label>
      <button type="submit" className="btn">筛选候选</button>
      <button type="button" className="btn" onClick={()=>{
        setSearch(emptySearch);setFilters(emptySearch);setOffset(0);setSelected(null);
      }}>清空筛选</button>
    </form>
    <p>产品提示依据本次命中的登记行业，实际经营活动与采购需求需结合独立证据核实。</p>
    <ErrorNotice error={list.error}/>
    <Table columns={candidateColumns} data={(fresh(list.validatedAt)?list.data?.items??[]:[]).filter(row=>Date.parse(row.content_expires_at)>clock)}
      rowKey={row=>row.id} onRowClick={row=>setSelected(row.id)} emptyTitle={list.loading?"正在读取":"暂无可见隔离候选"}/>
    <div className="toolbar"><button className="btn" disabled={!offset} onClick={()=>setOffset(Math.max(0,offset-30))}>上一页</button>
      <button className="btn" disabled={list.data?.next_offset==null} onClick={()=>setOffset(list.data?.next_offset??0)}>下一页</button></div>
    <ErrorNotice error={detail.error}/>
    {viewed&&!visible&&<p role="status">该候选已到期，登记内容已隐藏。</p>}
    {visible&&<section className="drawer-section">
      <h2>登记观察与证据</h2><dl className="kv">
        {Object.entries(fields).map(([key,label])=><div key={key} style={{display:"contents"}}><dt>{label}</dt><dd>{visible.fields[key]||"—"}</dd></div>)}
        {Object.entries(evidenceLabels).filter(([key])=>visible.evidence?.[key]!==undefined)
          .map(([key,label])=><div key={key} style={{display:"contents"}}><dt>{label}</dt><dd style={{overflowWrap:"anywhere"}}>{visible.evidence?.[key]}</dd></div>)}
        <dt>CandidateReceipt</dt><dd style={{overflowWrap:"anywhere"}}>{String(visible.candidate_receipt?.receipt_id??"—")}</dd>
        <dt>接收状态</dt><dd>{visible.candidate_receipt?.committed===true?"已提交 · "+String(visible.candidate_receipt.candidate_count)+" 条":"无可见回执"}</dd>
        {jsonEvidence?<><dt>回应留存</dt><dd>原始 JSON 不留存，已保存核验摘要。</dd></>:<><dt>文件证据到期</dt><dd>{fileExpiry??"—"}</dd></>}
        {fileExpired&&<><dt>原始文件</dt><dd>留存期已结束，无法再核验原文件。SHA256 仅供识别先前接收的字节。</dd></>}
      </dl>
      {Date.parse(visible.review_expires_at)>clock&&<><h3>复核历史</h3><ol>{visible.history.map(item=><li key={item.id}>
        {item.created_at} · {item.actor} · {labels[item.action]??item.action} · {item.reason}
      </li>)}</ol><CandidateDecision key={visible.id} detail={visible} onResult={refresh}/></>}
    </section>}
  </section>;
}

function CandidateDecision({detail,onResult}:{detail:Detail;onResult:()=>void}){
  const [decision,setDecision]=useState<AcraDecision>("evidence_usable");
  const [reason,setReason]=useState("");
  const [confirm,setConfirm]=useState(false);
  const [error,setError]=useState<ApiFault|null>(null);
  const key="acra-c-review:"+detail.id;
  const [operation,setOperation]=useState(()=>{
    try{return sessionStorage.getItem(key);}catch{return "storage_unavailable";}
  });
  const busy=useRef(false);
  const [saving,setSaving]=useState(false);
  if(!detail.can_review)return <p>当前身份无独立复核权限。</p>;
  if(operation==="storage_unavailable")return <p role="alert">无法保存本机复核回执键，复核提交已关闭。</p>;
  const run=async(query:boolean)=>{
    if(busy.current)return;busy.current=true;setSaving(true);setError(null);
    try{
      const id=query?operation:crypto.randomUUID();
      if(!id)return;
      if(query){
        const response=await api.read<{state:string;receipt:ReviewReceipt|null}>({operation:"acra_candidate_review_receipt",id:detail.id,operation_id:id});
        if(response.data.state!=="persisted"||response.data.receipt?.operation_id!==id){
          setError({code:"review_result_unknown",status:0,request_id:"",fields:[]});return;
        }
      }else{
        sessionStorage.setItem(key,id);setOperation(id);
        const response=await api.write({operation:"acra_candidate_review",candidate_id:detail.id,operation_id:id,
          expected_revision:detail.revision,decision,reason});
        if(response.data.operation_id!==id||response.data.candidate_id!==detail.id)throw new Error("receipt_mismatch");
      }
      sessionStorage.removeItem(key);setOperation(null);setReason("");setConfirm(false);onResult();
    }catch(e){
      const error=normalizeFault(e);setError(error);
      if(!query&&[400,401,403,404,409,410,422].includes(error.status)){
        sessionStorage.removeItem(key);setOperation(null);setConfirm(false);
      }
    }finally{busy.current=false;setSaving(false);}
  };
  return <div className="drawer-section">
    <p>复核仅判断该登记观察的证据是否可用。</p><ErrorNotice error={error}/>
    {operation?<button className="btn" disabled={saving} onClick={()=>void run(true)}>查询原复核回执</button>:<>
      <label>复核决定 <select className="select" value={decision} onChange={e=>{setDecision(e.target.value as AcraDecision);setConfirm(false);}}>
        {(["evidence_usable","rejected","needs_supplement",...(detail.revision!=="0"?["undo"]:[])] as AcraDecision[])
          .map(value=><option key={value} value={value}>{labels[value]}</option>)}
      </select></label>
      <label>决定理由 <textarea className="input" required maxLength={1000} value={reason} onChange={e=>{setReason(e.target.value);setConfirm(false);}}/></label>
      {confirm?<div role="group" aria-label="确认复核决定"><p>将记录「{labels[decision]}」及填写的理由。</p>
        <button className="btn btn--primary" disabled={saving} onClick={()=>void run(false)}>确认提交</button>
        <button className="btn" onClick={()=>setConfirm(false)}>取消</button></div>
        :<button className="btn btn--primary" disabled={!reason.trim()} onClick={()=>setConfirm(true)}>审核并确认</button>}
    </>}
  </div>;
}
