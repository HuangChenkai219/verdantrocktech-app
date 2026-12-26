import {BriefcaseBusiness,ClipboardList,Edit3} from 'lucide-react'
import {RecordHeading,RecordSection,RecordFacts} from '../../components/ui/RecordCard'
import {useCrmActions} from '../../crm/client';
import {PageActions} from '../../layouts/PageActions';
import {useEffect,useState} from 'react';
import {Link,useSearchParams} from 'react-router-dom';
import {Table,type Column} from '../../components/ui/Table';
import {Drawer} from '../../components/ui/Drawer';
import {Tabs} from '../../components/ui/Tabs';
import {HistoryRows,PageFooter,RelStatus,money,when} from '../../crm/presentation';
import {PlusIcon} from '../../components/ui/icons';
import {ErrorNotice,useConnection} from '../../api/connection';
import {useCrmFlow,useCrmRead,type CrmPage} from '../../crm/client';
import {CrmConnection,CountrySelect,ExportPanel,Field,OwnerSelect,STAGES,label,localDateInput,opportunityBody,useCountry,useReceiptRefresh,type Customer,type Employee,type Opportunity,type OpportunityValue} from '../../crm/components';
interface History {id:number;actor:string;action:string;revision:string;at:string}
const blank=(customer:string):OpportunityValue=>({customer_id:customer,title:'',amount:'0',currency:'SGD',owner_id:'',stage:'prospecting',close_reason:'',notes:'',expected_close_at:null});
export default function CustOppsPage(){const identity=useConnection().session?.employee_id;
 const [country,setCountry]=useCountry(true);
 const actions=useCrmActions(country);
 const [query,setQuery]=useSearchParams();
 const selectedQuery=query.get("opportunity");
 const [view,setView]=useState('kanban');
 const [offset,setOffset]=useState(0);
 const [selected,setSelected]=useState<string|null>(query.get('opportunity'));
 const [tab,setTab]=useState('basic');
 const [form,setForm]=useState<OpportunityValue|null>(null);
 const [editing,setEditing]=useState(false);
 const [exporting,setExporting]=useState(false);
 const {flow,locked}=useCrmFlow();
 const employees=useCrmRead<CrmPage<Employee>>({operation:"employees"});
 useEffect(()=>{setSelected(selectedQuery);},[selectedQuery]);
 useEffect(()=>{setForm(null);setExporting(false);},[identity]);
 const list=useCrmRead<CrmPage<Opportunity>>(country?{operation:'opportunities',country_code:country,offset}:null);
 const detail=useCrmRead<Opportunity>(selected?{operation:'opportunity',id:selected}:null);
 const history=useCrmRead<CrmPage<History>>(selected?{operation:'opportunity_history',id:selected}:null);
 const customers=useCrmRead<CrmPage<Customer>>(country?{operation:'customers',country_code:country}:null);useReceiptRefresh(()=>{list.refresh();detail.refresh();history.refresh();});
 const name=(id:string)=>customers.data?.items.find(c=>c.id===id)?.value.name||'查看客户';
 const active=detail.data
 const canEdit=actions.has('update_opportunity')&&customers.data?.items.some(c=>c.id===active?.value.customer_id&&!c.value.source_status)
 function show(id:string){setQuery({country,opportunity:id});setSelected(id);setTab('basic')}
 const columns:Column<Opportunity>[]=[
   {key:'title',title:'商机名称',render:r=><button className="crm-name" onClick={()=>show(r.id)}>{r.value.title}</button>},
   {key:'customer',title:'客户名称',render:r=>name(r.value.customer_id)},
   {key:'stage',title:'当前阶段',render:r=><RelStatus value={r.value.stage}/>},
   {key:'amount',title:'预计金额',render:r=>money(r.value.amount,r.value.currency)},
   {key:'expected',title:'预计成交',render:r=>when(r.value.expected_close_at,false)},
   {key:'owner',title:'负责人',render:r=>employees.data?.items.find(e=>e.id===r.value.owner_id)?.display_name||'待核实'},
 ]
  const save=async()=>{if(!form)return;await flow.submit(editing&&active?{operation:'update_opportunity',operation_id:crypto.randomUUID(),id:active.id,expected_revision:active.revision,body:opportunityBody(form)}:{operation:'create_opportunity',operation_id:crypto.randomUUID(),body:opportunityBody(form)});if(!flow.state.error&&!flow.state.pending)setForm(null);};
 return <div className="page crm-work" data-crm-page="opps">
   <PageActions>
     <div className="biz-segments" role="group" aria-label="商机视图">
       <button aria-pressed={view==='kanban'} onClick={()=>setView('kanban')}>看板</button>
       <button aria-pressed={view==='table'} onClick={()=>setView('table')}>列表</button>
     </div>
     {actions.has('create_opportunity')&&<button className="btn btn--primary" disabled={locked||!customers.data?.items.some(c=>!c.value.source_status)}
       onClick={()=>{setEditing(false);setForm({...blank(''),currency:country==='CN'?'CNY':'SGD'})}}><PlusIcon size={14}/> 新增商机</button>}
   </PageActions>
   <ErrorNotice error={list.error||customers.error||employees.error}/>
   <section className="card biz-list crm-list">
     <div className="toolbar">
       <CountrySelect sharedOnly country={country} onChange={c=>{setCountry(c);setOffset(0);setSelected(null);setForm(null);setQuery({country:c})}}/>
       <span className="toolbar__spacer"/>
       <button className="btn" onClick={()=>{list.refresh();customers.refresh()}} aria-label="刷新商机">刷新</button>
       {actions.has('create_export')&&<button className="btn" onClick={()=>setExporting(v=>!v)}>导出</button>}
     </div>
     {view==='table'?<Table columns={columns} data={list.data?.items||[]} rowKey={r=>r.id} onRowClick={r=>show(r.id)} resizable
       emptyTitle={list.loading?'正在读取商机…':list.error?'商机暂不可用':'暂无商机'} emptyDesc="可切换地区查看其他商机。"/>:
       <div className="crm-board" role="region" aria-label="商机阶段看板" tabIndex={0}>
         {STAGES.map(stage=>{
           const rows=list.data?.items.filter(r=>r.value.stage===stage)
           return <section data-stage={stage} key={stage}>
             <h2>{label(stage)}<span>{rows?.length??'—'}</span></h2>
             {rows?.map(({id,value:v})=><button key={id} className="crm-deal" onClick={()=>show(id)}>
               <strong>{v.title}</strong><span>{name(v.customer_id)}</span>
               <b>{money(v.amount,v.currency)}</b><small>{v.expected_close_at?'预计 '+when(v.expected_close_at,false):'成交时间待定'}</small>
             </button>)}
             {rows?.length===0&&<p>暂无商机</p>}
           </section>
         })}
       </div>}
     <PageFooter page={list.data} offset={offset} setOffset={setOffset} note={list.data?.next_offset!=null||offset?'仅显示本页商机':undefined}/>
   </section>
   <CrmConnection/>
   {actions.has('create_export')&&exporting&&<ExportPanel country={country} kind="opportunities"/>}
   <Drawer open={!!selected&&!form} title={active?<RecordHeading icon={BriefcaseBusiness} title="商机详情" name={active.value.title}>
       <RelStatus value={active.value.stage}/>
     </RecordHeading>:'商机详情'} width={552}
     onClose={()=>{setSelected(null);setQuery({country})}}
     footer={canEdit&&<button className="btn btn--primary" disabled={locked||!active}
       onClick={()=>{if(active){setEditing(true);setForm({...active.value})}}}><Edit3 size={15}/>编辑商机与阶段</button>}>
     <ErrorNotice error={detail.error||history.error}/>
     {active&&<div className="crm-detail record-sheet">
       <div className="record-tabs"><Tabs items={[{key:'basic',label:'商机资料'},{key:'history',label:'变更历史'}]} activeKey={tab} onChange={setTab}/></div>
       {tab==='history'?<HistoryRows rows={history.data?.items}/>:<RecordSection icon={ClipboardList} title="商务信息">
         <RecordFacts rows={[
           ['关联客户',<Link className="crm-name" to={'/customers/database?country='+country+'&customer='+active.value.customer_id}>{name(active.value.customer_id)}</Link>],
           ['负责人',employees.data?.items.find(e=>e.id===active.value.owner_id)?.display_name||'姓名待核'],
           ['预计金额',money(active.value.amount,active.value.currency)],['预计成交',when(active.value.expected_close_at)],
           ['关闭理由',active.value.close_reason],['备注',active.value.notes]
         ]}/>
       </RecordSection>}
     </div>}
   </Drawer>
   <Drawer open={!!form} title={editing?'编辑商机与阶段':'新增商机'} width={520} onClose={()=>{if(!flow.state.busy)setForm(null);}} footer={<><button className="btn" disabled={flow.state.busy} onClick={()=>setForm(null)}>取消</button><button className="btn btn--primary" disabled={locked||!actions.has(editing?'update_opportunity':'create_opportunity')||!form?.title.trim()||!customers.data?.items.some(c=>c.id===form.customer_id&&!c.value.source_status)||!form.customer_id||!form.owner_id||!form.amount||(['won','lost'].includes(form.stage)&&!form.close_reason.trim())} onClick={()=>void save()}>保存商机</button></>}>{form&&<><p className="analysis-note">商机负责人继承客户负责人；分配调整请在客户主档操作。</p><div className="field-grid"><Field title="商机名称 *"><input className="input" aria-label="商机名称" value={form.title} onChange={e=>setForm({...form,title:e.target.value})}/></Field><Field title="客户 *"><select className="select" aria-label="商机客户" value={form.customer_id} disabled={editing} onChange={e=>setForm({...form,customer_id:e.target.value,owner_id:customers.data?.items.find(c=>c.id===e.target.value)?.value.owner_id||""})}><option value="">选择已建档客户</option>{customers.data?.items.map(c=><option disabled={!!c.value.source_status} key={c.id} value={c.id}>{c.value.name}</option>)}</select></Field><Field title="负责人（继承客户） *"><OwnerSelect value={form.owner_id||""} onChange={owner_id=>setForm({...form,owner_id})} employees={(employees.data?.items||[]).filter(e=>e.id===customers.data?.items.find(c=>c.id===form.customer_id)?.value.owner_id)} country={country}/></Field><Field title="预计金额（货币单位）"><input className="input" aria-label="商机金额" type="number" min={0} step="0.01" value={form.amount} onChange={e=>setForm({...form,amount:e.target.value})}/></Field><Field title="币种"><input className="input" aria-label="商机币种" maxLength={3} value={form.currency} onChange={e=>setForm({...form,currency:e.target.value.toUpperCase()})}/></Field><Field title="阶段"><select className="select" aria-label="商机阶段" value={form.stage} onChange={e=>setForm({...form,stage:e.target.value})}>{STAGES.map(v=><option key={v} value={v}>{label(v)}</option>)}</select></Field><Field title="预计成交时间"><input className="input" aria-label="预计成交时间" type="datetime-local" value={localDateInput(form.expected_close_at)} onChange={e=>setForm({...form,expected_close_at:e.target.value?new Date(e.target.value).toISOString():null})}/></Field><Field title="关闭理由（成交/流失必填）"><textarea className="input" aria-label="关闭理由" value={form.close_reason} onChange={e=>setForm({...form,close_reason:e.target.value})}/></Field><Field title="备注"><textarea className="input" aria-label="商机备注" value={form.notes} onChange={e=>setForm({...form,notes:e.target.value})}/></Field></div></>}<ErrorNotice error={flow.state.error}/></Drawer></div>;
}
