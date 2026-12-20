import {useEffect,useState} from 'react';
import {Link} from 'react-router-dom';
import {collectionApi} from './collection-control';
import {MY_LEAD_DATABASE} from './lead-routes';

export type MalaysianLead={enterprise_id:string;name:string;address_type:string;address:string;company_type:string;product:string;phone:string;email:string;expiry:string;source:string;segments?:string[];certificate_status?:string;field_sources?:Record<string,string>;cream?:{source:string;product:string;status:string};cidb?:{active:number;source:string;expiry:string;pps:string;product:string;count:number;address:string}};
type Task={state:string;rows:number;error?:string;result?:{added:number;existing:number;enriched:number;requests:number;visited:number;entries:number;products:number;remaining:number|null;partial:boolean;expired?:number;matched?:number}};
type State={authorized:boolean;items:MalaysianLead[];myhijau_authorized:boolean;cidb_authorized:boolean;task:Task;cidb_task:Task;cream_task?:Task;cream_authorized?:boolean};
const running=(task:Task)=>!['completed','idle','stopped','blocked'].includes(task.state);

export function useMyHijauStatus(enabled:boolean, database=false){
 const [data,setData]=useState<State>();
 const [readError,setReadError]=useState(false);
 const [revision,reload]=useState(0);
 useEffect(()=>{
   if(!enabled){setData(undefined);setReadError(false);return;}
   let closed=false;let timer:number;
   async function read(){
     try{
       const response=await collectionApi.execute<State>({operation:'malaysia_leads'});
       if(closed)return;
       setData(response.data);setReadError(false);
       if(running(response.data.task)||running(response.data.cidb_task)||(response.data.cream_task&&running(response.data.cream_task)))timer=window.setTimeout(read,1600);
       else if(database)timer=window.setTimeout(read,30000);
     }catch{if(!closed){setData(undefined);setReadError(true);}}
   }
   void read();return()=>{closed=true;window.clearTimeout(timer);};
 },[revision,database,enabled]);
 return {data:enabled?data:undefined,readError:enabled&&readError,
   loading:enabled&&!data&&!readError,refresh:()=>reload(x=>x+1)};
}

export function MyHijau(){
 const {data,readError,refresh}=useMyHijauStatus(true);
 const [sending,setSending]=useState(false);
 const [message,setMessage]=useState('');
 const busy=!!data&&(running(data.task)||running(data.cidb_task)||!!(data.cream_task&&running(data.cream_task)));
 async function start(refreshDirectory=false,cidb=false,cream=false){
   if(!(cream?data?.cream_authorized:cidb?data?.cidb_authorized:data?.myhijau_authorized)||busy||sending)return;
   setSending(true);
   try{
     await collectionApi.execute(cream?{operation:'cream_collect',operation_id:crypto.randomUUID()}:cidb?{operation:'cidb_collect',operation_id:crypto.randomUUID()}:{operation:'myhijau_collect',operation_id:crypto.randomUUID(),refresh:refreshDirectory});
     setMessage('');refresh();
   }catch{setMessage('未确认任务状态，请先刷新核对。');}
   finally{setSending(false);}
 }
 const result=data?.task.result;
 const certificate=data?.cidb_task;
 const report=certificate?.result;
 const extra=data?.cream_task;
 return <section data-my-directory className="task-preview" aria-label="马来西亚采集">
   <h3>马来西亚 MyHIJAU</h3>
   {data&&!data.myhijau_authorized&&<p role="status">当前未取得有效的马来西亚目录权限，请由负责人核对授权。</p>}
   {data?.myhijau_authorized&&<p>优先复用获准的制造商资料。增量刷新核对产品变更，未确认的详情保留原请求。</p>}
   {readError&&<p role="alert">暂时无法读取马来西亚资料，请刷新。</p>}
   {message&&<p role="alert">{message}</p>}
   {data&&running(data.task)&&<p role="status">正在核对目录与产品，已处理 {data?.task.rows} 项。</p>}
   {data?.task.error&&<p role="alert">{data.task.error==='unsafe_resume'?'上次请求结果未确认，请核对原回执。':data.task.error==='request_budget'?'本次可用请求额度已用完，请在下个额度周期重试。':data.task.error==='emergency_stopped'?'工作区已停止派发。':'任务未完成，请核对来源状态及使用范围。'}</p>}
   {result&&<p role="status">新增 {result.added} 家 · 补全 {result.enriched} 家 · 已有 {result.existing} 家</p>}
   {result&&<p role="status">已核对 {result.visited} / {result.entries} 条目录记录 · 产品 {result.products} 项 · 本次请求 {result.requests} 次
     {result.partial?' · 尚未完成，请稍后续采':' · 遍历完成'}</p>}
   <div className="toolbar">
   <button className="btn" disabled={sending||busy||!data?.myhijau_authorized} onClick={()=>void start()}>马来西亚一键采集</button>
   <button className="btn" disabled={sending||busy||!data?.myhijau_authorized} onClick={()=>void start(true)}>增量刷新</button>
   <Link className="btn btn--text" to={MY_LEAD_DATABASE}>查看马来西亚正式线索</Link>
   {(message||readError||data?.task.error)&&<button className="btn" onClick={()=>{setMessage('');refresh();}}>刷新状态</button>}</div>
   <h3>CIDB 建材认证</h3>
   {data&&!data.cidb_authorized&&<p role="status">暂未取得 CIDB 建材名录权限。</p>}
   {data?.cidb_authorized&&<p>按企业合并历年建材登记，证书到期不影响符合条件的线索。</p>}
   {certificate&&running(certificate)&&<p role="status">正在核对建材名录，已处理 {certificate.rows} 项。</p>}
   {certificate?.error&&<p role="alert">{certificate.error==='unsafe_resume'?'上次接收结果未确认，请核对原回执。':certificate.error==='response_format'?'名录内容发生变化，请核对来源。':'未完成建材认证采集，请核对连接和来源权限。'}</p>}
   {report&&<p role="status">CIDB 新增 {report.added} 家 · 补全 {report.enriched} 家 · 已有 {report.existing} 家 · 本次请求 {report.requests} 次</p>}
   {report&&<p role="status">核对 {report.entries} 条认证记录 · 已过期 {report.expired} 条</p>}
   <div className="toolbar"><button className="btn" disabled={sending||busy||!data?.cidb_authorized} onClick={()=>void start(false,true)}>CIDB 一键采集</button>
   <Link className="btn btn--text" to={MY_LEAD_DATABASE}>查看马来西亚线索</Link></div>
   {extra&&running(extra)&&<p role="status">正在核对 CREAM 和企业官网。</p>}
   {extra?.error&&<p role="alert">补全未完成，请核对来源或授权。</p>}
   {extra?.result&&<p role="status">补充来源新增 {extra.result.added} 家 · 补全 {extra.result.enriched} 家 · 已有 {extra.result.existing} 家</p>}
   <div className="toolbar"><button className="btn" disabled={sending||busy||!data?.cream_authorized} onClick={()=>void start(false,false,true)}>CREAM 与官网补全</button></div>
 </section>;
}
