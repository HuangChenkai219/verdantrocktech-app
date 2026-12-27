import {usePageActivity} from '../layouts/page-activity'
import {useEffect,useState} from 'react';
import {ErrorNotice} from './connection';
import {normalizeFault} from './client';
import type {ApiFault} from './contracts';
import {ownerApi,STANDING_LABELS,standingAction,type StandingAction,type StandingGrant} from './owner';

interface Catalog {items:StandingGrant[];next_after_id:string|null}
interface History {items:unknown[];before_revision:string|null}

export function StandingGrantPanel({enabled,onAction}:{enabled:boolean;onAction:(action:StandingAction,grant:StandingGrant)=>void}){
 const activity=usePageActivity()
 const [cursor,setCursor]=useState<string|undefined>();
 const [catalog,setCatalog]=useState<Catalog|null>(null);
 const [selected,setSelected]=useState<{id:string;before?:string}|null>(null);
 const [history,setHistory]=useState<History|null>(null);
 const [error,setError]=useState<ApiFault|null>(null);
 const [historyError,setHistoryError]=useState<ApiFault|null>(null);
 const [operation,setOperation]=useState(''),[receipt,setReceipt]=useState<unknown>(null);
 const [receiptError,setReceiptError]=useState<ApiFault|null>(null),[readingReceipt,setReadingReceipt]=useState(false);
 useEffect(()=>{
  let cancelled=false, busy=false;
  async function load(){
   if(busy)return;
   busy=true;
   try{await activity.ready();if(cancelled)return;const {data}=await ownerApi.execute<Catalog>({operation:'standing_catalog',after_id:cursor});if(!cancelled){setCatalog(data);setError(null);}}
   catch(fault){if(!cancelled){setCatalog(null);setError(normalizeFault(fault));}}
   finally{busy=false;}
  }
  void load();const timer=window.setInterval(()=>void load(),10000);
  return()=>{cancelled=true;window.clearInterval(timer);};
 },[cursor]);
 useEffect(()=>{
  if(!selected)return;
  let cancelled=false;
  void ownerApi.execute<History>({operation:'standing_history',id:selected.id,before_revision:selected.before}).then(({data})=>{
   if(!cancelled)setHistory(data);
  }).catch(fault=>{if(!cancelled)setHistoryError(normalizeFault(fault));});
  return()=>{cancelled=true;};
 },[selected]);
 async function readReceipt(){
  if(readingReceipt)return;
  setReadingReceipt(true);setReceiptError(null);setReceipt(null);
  try{setReceipt((await ownerApi.execute({operation:'receipt',operation_id:operation.trim()})).data);}
  catch(fault){setReceiptError(normalizeFault(fault));}finally{setReadingReceipt(false);}
 }
 function showHistory(id:string,before?:string){setHistory(null);setHistoryError(null);setSelected({id,before});}
 return <section data-standing-governance>
  <h4>常设授权 · 合成管理范围</h4>
  <p>授权管理状态、来源权利、Worker 执行条件和生产准入分别判定。当前真实来源执行关闭。</p>
  <ErrorNotice error={error}/>
  {catalog?.items.length===0&&<p>当前 Owner 无常设授权。</p>}
  {catalog?.items.map(grant=>{const {snapshot}=grant;const {terms,source}=snapshot;return <details key={snapshot.id}>
   <summary>{source.provider_id} / {source.dataset_id} · {grant.current_status} · 修订 {snapshot.revision}</summary>
   <p>{snapshot.id} · {source.product_id} · {terms.purpose} · {terms.valid_from} → {terms.valid_until}</p>
   <p>{Object.entries(terms.regions).map(([country,regions])=>`${country} / ${regions.join('、')}`).join('；')}</p>
   <p>员工 {terms.subjects.employees.join('、')||'按角色'} · 角色 {terms.subjects.roles.join('、')||'无'} · 当前检查 {grant.blocked_reason||'无返回阻断'}</p>
   <button className="btn" onClick={()=>showHistory(snapshot.id)}>历史审批与修订</button>
   {grant.actions.filter(standingAction).map(action=><button key={action} className="btn" disabled={!enabled} onClick={()=>onAction(action,grant)}>{STANDING_LABELS[action]}</button>)}
  </details>;})}
  {cursor&&<button className="btn" onClick={()=>{setCatalog(null);setCursor(undefined);}}>返回授权首页</button>}
  {catalog?.next_after_id&&<button className="btn" onClick={()=>{setCursor(catalog.next_after_id!);setCatalog(null);}}>下一批授权</button>}
  {selected&&<div><p>授权 {selected.id} · 原始修订</p><ErrorNotice error={historyError}/><pre>{JSON.stringify(history?.items,null,2)}</pre>
   {history?.before_revision&&<button className="btn" onClick={()=>showHistory(selected.id,history.before_revision!)}>较早修订</button>}</div>}
  <label>历史操作 ID<input className="input" value={operation} onChange={event=>setOperation(event.target.value)} maxLength={36}/></label>
  <button className="btn" disabled={readingReceipt||operation.trim().length!==36} onClick={()=>void readReceipt()}>读取原操作回执</button>
  <ErrorNotice error={receiptError}/>{receipt!==null&&<pre>{JSON.stringify(receipt,null,2)}</pre>}
 </section>;
}
