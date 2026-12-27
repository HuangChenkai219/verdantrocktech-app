import {useEffect,useState,type ReactNode} from 'react';
import {useSearchParams} from 'react-router-dom';
import {countries as leadCountries,countryLabels} from '../api/lead-routes';
import {crmCountries,preferredCountry} from './access';
import {ConnectionBar,ErrorNotice,useConnection} from '../api/connection';
import {Table} from '../components/ui/Table';
import {useCrmFlow,useCrmRead,type CrmPage,type CrmRecord} from './client';
export interface Employee {id:string;display_name:string;role:string;countries:string[]}
export interface Site {id:string;name:string;address:string}
export interface Contact {id?:string;name:string;email:string;phone:string;title:string;role?:string;wechat?:string;primary?:boolean;site_id?:string|null}
export interface Demand {site_id?:string|null;product:string;scenario:string;quantity:string|null;unit:string;notes:string}
export interface CustomerValue {
 source_status?:'restricted'|'unavailable';independent_writable?:boolean
 name:string;country_code:string;owner_id:string;registration_id:string;website:string;address:string
 industry:string;status:string;notes:string;contacts:Contact[];sites?:Site[];demands?:Demand[]
 independent_basis?:string;different_entity_confirmed?:boolean
 provenance?:{kind:string;lead_ids?:string[];source_fields?:string[];evidence?:unknown}
}
export const canRecord=(value:CustomerValue)=>!value.source_status||value.independent_writable===true;
export type Customer=CrmRecord<CustomerValue>;
export interface FollowupValue {
 customer_id:string;country_code?:string;site_id?:string|null;content:string;due_at:string;remind_at?:string|null
 status:string;followed_at?:string|null;owner_id?:string;method:string;result?:string
 next_plan:string;next_due_at?:string|null;next_remind_at?:string|null;next_method?:string
 action?:'complete'|'reschedule'|'cancel';supersedes?:string
}
export type Followup=CrmRecord<FollowupValue>;
export interface OpportunityValue {customer_id:string;title:string;amount:string;currency:string;owner_id?:string;stage:string;close_reason:string;notes:string;expected_close_at:string|null}
export type Opportunity=CrmRecord<OpportunityValue>;
export interface Statistics {status_counts?:Record<string,number>;customer_days?:{date:string;count:number}[]|null;customers:number|null;followups:number|null;opportunities:number|null;amounts_by_currency:Record<string,string>;stages:Record<string,number>;classification_counts:Record<string,number>;owner_counts:Record<string,number>;stage_amounts_by_currency:Record<string,Record<string,string>>}
export const STAGES=['prospecting','qualified','proposal','negotiation','won','lost'];
export const labels:Record<string,string>={prospect:'潜在客户',active:'活跃客户',inactive:'已暂停',prospecting:'初步接洽',qualified:'需求确认',proposal:'商务报价',negotiation:'商务谈判',won:'成交',lost:'关闭/流失',planned:'待跟进',completed:'已跟进',wechat:'微信',cancelled:'已取消',phone:'电话',email:'邮件',visit:'拜访',meeting:'面谈',other:'其他',manual:'手动建档',lead_projection:'许可线索转化'};
export const label=(s:string)=>labels[s]||s;
export function Field({title,children}:{title:string;children:ReactNode}){return <label className="field-grid__item"><span className="field-grid__label">{title}</span>{children}</label>;}
export function JsonDetail({value}:{value:unknown}){return <pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{JSON.stringify(value,null,2)}</pre>;}
export const countryNames:Record<string,string>=Object.fromEntries(leadCountries.map(cc=>[cc.toUpperCase(),countryLabels[cc]]));
export function CountrySelect({country,onChange,sharedOnly=false,allowAll=false}:{country:string;onChange:(v:string)=>void;sharedOnly?:boolean;allowAll?:boolean}){
 const {session}=useConnection();
 const countries=sharedOnly?(session?.countries??[]):crmCountries(session);
 return <select className="select" aria-label="CRM国家" value={country} disabled={!countries.length} onChange={e=>onChange(e.target.value)}>
   {allowAll&&countries.length>0&&<option value="ALL">全部国家</option>}
   {!countries.length&&<option value="">暂无可用地区</option>}
   {countries.map(code=><option key={code} value={code}>{countryNames[code]||code}</option>)}
   {session&&Object.keys(countryNames).filter(code=>!countries.includes(code)).map(code=>
     <option key={code} disabled value={code}>{countryNames[code]}（未授权）</option>)}
 </select>;
}
export function useCountry(sharedOnly=false){
 const {session}=useConnection();
 const [params]=useSearchParams();
 const requested=params.get('country');
 const countries=sharedOnly?(session?.countries??[]):crmCountries(session);
 const [selection,setSelection]=useState<string|null>(null);
 useEffect(()=>{setSelection(null)},[session?.employee_id,requested]);
 return [preferredCountry(countries,selection??requested),setSelection] as const;
}
export function ownerLabel(employee:Employee,identity?:string){
  return employee.display_name+(employee.id===identity?'（本人）':'')
}
export function OwnerSelect({value,onChange,employees,country}:{value:string;onChange:(v:string)=>void;employees:Employee[];country:string}){
  const {session}=useConnection()
  return <select className="select" aria-label="负责人" value={value} onChange={e=>onChange(e.target.value)} required>
    <option value="">请选择负责人</option>
    {employees.filter(e=>e.countries.includes(country)).map(e=>
      <option key={e.id} value={e.id}>{ownerLabel(e,session?.employee_id)}</option>)}
  </select>
}
export function FlowNotice(){const {flow,state}=useCrmFlow();return <><ErrorNotice error={state.error}/>{state.error?.code==='crm_storage_unavailable'&&<p role="alert">无法可靠保存操作标记，CRM写入已关闭。</p>}{state.pending&&<div className="notice notice--warning" data-crm-pending>操作结果待确认，请先查询原记录。<button className="btn" disabled={state.busy} onClick={()=>void flow.reconcile()}>查询保存结果</button></div>}{state.receipt!=null&&<div className="notice" data-crm-receipt>操作已确认，最新资料以当前可见记录为准。</div>}</>;}
export function CrmConnection(){
 const {session,health}=useConnection();
 return <><ConnectionBar crm/><FlowNotice/>
   {session&&health?.startup_profile==='DEV_LOCAL_NORMAL'&&<details className="crm-scope">
     <summary>{crmCountries(session).includes('CN')?'当前可用操作':'当前账号未获中国大陆客户权限'}<span>查看权限</span></summary>
     <p>仅在已授权地区管理客户。手动建档须使用独立取得且允许保存的资料。线索关联与地图导航另行核权。</p>
   </details>}
 </>;
}
export function Paging({page,offset,setOffset}:{page:CrmPage<unknown>|null;offset:number;setOffset:(n:number)=>void}){return <div className="toolbar"><span className="toolbar__meta">{page?`当前返回 ${page.items.length} 条 · 总量 ${page.total??'未知'}${page.partial?' · 部分结果':''}`:'尚未取得数据'}</span><span className="toolbar__spacer"/><button className="btn" disabled={!offset} onClick={()=>setOffset(Math.max(0,offset-(page?.limit||100)))}>上一批</button><button className="btn" disabled={page?.next_offset==null} onClick={()=>setOffset(page!.next_offset!)}>下一批</button></div>;}
export {CustomerForm} from './CustomerForm';
export function emptyCustomer(country:string):CustomerValue{return {name:'',country_code:country,owner_id:'',registration_id:'',website:'',address:'',industry:'',status:'prospect',notes:'',contacts:[],sites:[],demands:[],independent_basis:''};}
export function customerBody(value:CustomerValue):Record<string,unknown>{return Object.fromEntries(['name','country_code','owner_id','registration_id','website','address','industry','status','notes','contacts','sites','demands','independent_basis','different_entity_confirmed'].map(k=>[k,value[k as keyof CustomerValue]]));}
export function opportunityBody(value:OpportunityValue):Record<string,unknown>{return Object.fromEntries(['customer_id','title','amount','currency','owner_id','stage','close_reason','notes','expected_close_at'].map(k=>[k,value[k as keyof OpportunityValue]]));}
export function localDateInput(value:string|null|undefined){if(!value)return '';const date=new Date(value);return new Date(date.getTime()-date.getTimezoneOffset()*60000).toISOString().slice(0,16);}
interface ExportValue {country_code:string;kind:string;status?:string;row_count?:number;[key:string]:unknown}
export function ExportPanel({country,kind='customers'}:{country:string;kind?:string}){const [offset,setOffset]=useState(0);const [selected,setSelected]=useState<string|null>(null);const [limit,setLimit]=useState(500);const {flow,state,locked}=useCrmFlow();const list=useCrmRead<CrmPage<CrmRecord<ExportValue>>>(country?{operation:'exports',country_code:country,offset}:null);const detail=useCrmRead<CrmRecord<ExportValue>>(selected?{operation:'export',id:selected}:null);const history=useCrmRead<CrmPage<{id:number;actor:string;action:string;revision:string;at:string}>>(selected?{operation:'export_history',id:selected}:null);useEffect(()=>{list.refresh();detail.refresh();history.refresh();},[state.completed]);return <section className="card" data-crm-exports><div className="card__title">CRM手动导出与历史</div><div className="toolbar"><span>服务端按国家、业务类型和授权范围生成CSV</span><input className="input" style={{width:100}} aria-label="CRM导出上限" type="number" min={1} max={1000} value={limit} onChange={e=>setLimit(Number(e.target.value))}/><button className="btn" disabled={locked||!country||limit<1||limit>1000} onClick={()=>void flow.submit({operation:'create_export',operation_id:crypto.randomUUID(),body:{country_code:country,kind,limit}})}>生成CRM导出</button><button className="btn" onClick={list.refresh}>刷新导出历史</button></div><ErrorNotice error={list.error||detail.error||history.error}/><Table columns={[{key:'id',title:'导出ID',width:260},{key:'kind',title:'类型',render:r=>r.value.kind},{key:'status',title:'状态',render:r=>r.value.status||'未知'},{key:'count',title:'条数',render:r=>r.value.row_count??'未知'},{key:'actor',title:'操作员工',render:r=>String(r.value.requested_by||'未知')},{key:'created_at',title:'生成时间'},{key:'save',title:'本机文件',render:r=><button className="btn" disabled={locked} onClick={()=>void flow.submit({operation:'save_export',operation_id:crypto.randomUUID(),id:r.id})}>保存CRM CSV</button>}]} data={list.data?.items||[]} rowKey={r=>r.id} onRowClick={r=>setSelected(r.id)}/><Paging page={list.data} offset={offset} setOffset={setOffset}/>{detail.data&&<details open><summary>导出详情</summary><JsonDetail value={detail.data}/></details>}<details open={!!selected}><summary>导出生成与下载审计</summary><Table columns={[{key:"action",title:"操作"},{key:"actor",title:"员工ID"},{key:"at",title:"时间"},{key:"revision",title:"版本"}]} data={history.data?.items||[]} rowKey={r=>String(r.id)}/></details><p className="analysis-note">本机保存须取得原生保存回执；取消不算已保存。E-teams、企业微信同步及附件尚未接线。</p></section>;}
export function useReceiptRefresh(refresh:()=>void){const {state}=useCrmFlow();useEffect(()=>{if(state.completed)refresh();},[state.completed]);}
