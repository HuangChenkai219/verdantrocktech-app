import {checkCustomer} from '../../crm/CustomerForm'
import {CustomerSections,CustomerTimeline} from '../../crm/CustomerDaily'
import {ActivityEditor,BusinessError,type Editor} from '../../crm/agenda'
import {VisitActions} from '../../crm/VisitActions'
import {useCrmActions} from '../../crm/client';
import {PageActions} from '../../layouts/PageActions';
import {useEffect,useState} from 'react';
import {sourceLink} from '../../crm/access';
import {Link,useSearchParams} from 'react-router-dom';
import {Table,type Column} from '../../components/ui/Table';
import {Drawer} from '../../components/ui/Drawer';
import {Tabs} from '../../components/ui/Tabs';
import {Search,MapPin} from 'lucide-react'
import {mapLink} from '../../api/enterprise-map'
import {HistoryRows,PageFooter,RelStatus,money,when} from '../../crm/presentation'
import {PlusIcon,EditIcon} from '../../components/ui/icons';
import {ErrorNotice,useConnection} from '../../api/connection';
import {useCrmRead,useCrmFlow,type CrmPage,type CrmRecord} from '../../crm/client';
import {CrmConnection,CountrySelect,CustomerForm,ExportPanel,countryNames,customerBody,emptyCustomer,label,useCountry,useReceiptRefresh,type Customer,type CustomerValue,type Statistics,canRecord,type Employee,type Opportunity} from '../../crm/components';
interface History {id:number;actor:string;action:string;revision:string;at:string}
interface LinkValue {business_fields?:{phone?:string;email?:string;phones?:string[];website?:string;freshness?:string;verified_at?:string};country_code:string;active:boolean;current_eligible:boolean;directory_visible:boolean;lead_id:string;customer_id:string;source_status?:string}
export default function CustDatabasePage(){
 const {session}=useConnection();
 const identity=session?.employee_id;
 const [country,setCountry]=useCountry();
 const actions=useCrmActions(country);
 const [query,setQuery]=useSearchParams();
 const selectedQuery=query.get("customer");
 const [category,setCategory]=useState("");
 const [status,setStatus]=useState(()=>['prospect','active','inactive'].includes(query.get('status')||'')?query.get('status')!:'');
 const [owner,setOwner]=useState("");
 const [text,setText]=useState('');
 const [search,setSearch]=useState('');
 const [offset,setOffset]=useState(0);
 const [selected,setSelected]=useState<string|null>(query.get('customer'));
 const [tab,setTab]=useState('basic');
 const [form,setForm]=useState<CustomerValue|null>(null);
 const [editing,setEditing]=useState(false);
 const [exporting,setExporting]=useState(false);
 const [unlinkReason,setUnlinkReason]=useState('');

 const {flow,locked}=useCrmFlow();
 const list=useCrmRead<CrmPage<Customer>>(country?{operation:'customers',country_code:country,text:search,...(category?{industry:category}:{}),...(status?{status}:{}),...(owner?{owner_id:owner}:{}),offset}:null);
 const detail=useCrmRead<Customer>(selected?{operation:'customer',id:selected}:null);
 const history=useCrmRead<CrmPage<History>>(selected?{operation:'customer_history',id:selected}:null);
 const employees=useCrmRead<CrmPage<Employee>>({operation:'employees'});
 const links=useCrmRead<CrmPage<CrmRecord<LinkValue>>>(selected?{operation:'links',customer_id:selected}:null);
 const showOpportunities=session?.countries.includes(detail.data?.value.country_code||country)
 const opps=useCrmRead<CrmPage<Opportunity>>(selected&&country&&showOpportunities?{operation:'opportunities',country_code:detail.data?.value.country_code||country,customer_id:selected}:null);

 const refresh=()=>{list.refresh();
 detail.refresh();
 history.refresh();
 links.refresh();

 opps.refresh();
 };
 useReceiptRefresh(refresh);

 const [editingRevision,freezeRevision]=useState('')
 const [sent,markSent]=useState(false)
 const [entry,editActivity]=useState<Editor|null>(null)
 const active=detail.data
 const data=active?.value
 const business=links.data?.items.find(r=>r.value.active&&r.value.current_eligible&&r.value.business_fields?.verified_at)?.value.business_fields
 const phones=[...new Set([business?.phone,...business?.phones??[]].filter(Boolean))].join(' · ')
 // A form may outlive a source permission. Drop protected draft fields immediately
 // when the revalidated view narrows, including on a failed refresh.
 useEffect(()=>{
   if(editing&&form?.provenance?.kind==='lead_projection'&&
      (!data||!canRecord(data)||form.source_status!==data.source_status||
       form.provenance.source_fields?.some(field=>form[field as keyof CustomerValue]!==data[field as keyof CustomerValue]))){
     setForm(null)
   }
 },[editing,form,data])
 const stats=useCrmRead<Statistics>(country?{operation:'stats',country_code:country}:null)
 const automatic=actions.has('create_customer')
 const person=(id:string)=>employees.data?.items.find(e=>e.id===id)?.display_name||'姓名待核'
 useEffect(()=>{setSelected(selectedQuery);setTab('basic');setUnlinkReason('');editActivity(null)},[selectedQuery])
 useEffect(()=>{setForm(null);setExporting(false);editActivity(null)},[identity,country])
 useEffect(()=>{
   const timer=setTimeout(()=>{setSearch(text.trim());setOffset(0)},250)
   return ()=>clearTimeout(timer)
 },[text])
 function reset(){
   setSearch('');setText('');setCategory('');setOwner('');setStatus('');setOffset(0)
   setQuery({country})
 }
 function openCustomer(row:Customer){
   setQuery({customer:row.id,country,...(status?{status}:{})})
 }
 const columns:Column<Customer>[]=[
   {key:'name',title:'企业名称',render:r=><button type="button" className="crm-name" onClick={e=>{e.stopPropagation();openCustomer(r)}}>{r.value.name}{!!r.value.sites?.length&&<small>{r.value.sites.length} 个基地 · {r.value.demands?.length||0} 项需求</small>}</button>},
   {key:'industry',title:'业务类型',render:r=>r.value.industry||'—'},
   {key:'contact',title:'联系人',render:r=>r.value.contacts.map(c=>c.name+(c.primary?' ★':'')).join('、')||'—'},
   {key:'owner',title:'负责人',render:r=>person(r.value.owner_id)},
   {key:'status',title:'客户状态',render:r=><><RelStatus value={r.value.status}/>{r.value.source_status&&<small>来源待核</small>}</>},
   {key:'created_at',title:'建档日期',render:r=>when(r.created_at,false)},
 ]
 async function save(){
   if(!form||editing&&!active||checkCustomer(form))return
   markSent(true)
   await flow.submit(editing&&active?{operation:'update_customer',operation_id:crypto.randomUUID(),id:active.id,expected_revision:editingRevision,body:customerBody(form)}:
     {operation:'create_customer',operation_id:crypto.randomUUID(),body:customerBody(form)})
   if(!flow.state.error&&!flow.state.pending){
     const receipt=flow.state.receipt as Customer
     setForm(null);stats.refresh();refresh()
     if(receipt?.id&&!editing){setStatus('');setCategory('');setText('');setSearch('');setOwner('');setOffset(0);setQuery({country,customer:receipt.id})}
   }
 }
 const categories=Object.keys(stats.data?.classification_counts||{}).filter(s=>s!=='Unclassified'&&s!=='资料待核')
 return <div className="page crm-work" data-crm-page="database">
   <PageActions>
     <button className="btn" type="button" onClick={()=>{refresh();stats.refresh()}} aria-label="刷新后台记录">刷新记录</button>
     {actions.has('create_export')&&<button className="btn" type="button" onClick={()=>setExporting(v=>!v)}>导出</button>}
     {automatic&&<button className="btn btn--primary" disabled={locked||!country} onClick={()=>{
       markSent(false);setEditing(false);setForm({...emptyCustomer(country),owner_id:identity||''})
     }}><PlusIcon size={14}/> 新增客户</button>}
   </PageActions>
   <ErrorNotice error={list.error||employees.error||stats.error}/>
   <section className="card biz-list crm-list" aria-label="客户档案列表">
     <form className="toolbar" onSubmit={e=>{e.preventDefault();setSearch(text.trim());setOffset(0)}}>
       <label className="biz-search"><Search size={16}/><input aria-label="搜索客户" maxLength={200}
         placeholder="搜索企业、基地、联系人或产品" value={text} onChange={e=>setText(e.target.value)}/></label>
       <span className="toolbar__spacer"/>
       <CountrySelect country={country} onChange={c=>{setCountry(c);setOffset(0);setCategory('');setOwner('');setQuery({country:c})}}/>
       <select aria-label="客户类别筛选" value={category} onChange={e=>{setCategory(e.target.value);setOffset(0)}}>
         <option value="">全部业务类型</option>{categories.map(v=><option key={v}>{v}</option>)}
       </select>
       <select aria-label="客户状态筛选" value={status} onChange={e=>{setStatus(e.target.value);setOffset(0)}}>
         <option value="">全部状态</option>{['prospect','active','inactive'].map(v=><option value={v} key={v}>{label(v)}</option>)}
       </select>
       <select aria-label="客户负责人筛选" value={owner} onChange={e=>{setOwner(e.target.value);setOffset(0)}}>
         <option value="">全部负责人</option>{employees.data?.items.map(e=><option key={e.id} value={e.id}>{e.display_name}</option>)}
       </select>
       {(text||category||owner||status)&&<button type="button" className="btn btn--text" onClick={reset}>重置</button>}
     </form>
     <Table columns={columns} data={list.data?.items||[]} rowKey={r=>r.id} onRowClick={openCustomer} resizable
       emptyTitle={list.loading?'正在读取客户…':list.error?'客户资料暂不可用':'暂无匹配的客户'}
       emptyDesc={list.error?'请刷新重试。':'可切换地区或调整筛选条件。'}/>
     <PageFooter page={list.data} offset={offset} setOffset={setOffset}/>
   </section>
   <CrmConnection/>
   {actions.has('create_export')&&exporting&&<ExportPanel country={country}/>}
   <Drawer open={!!selected&&!form&&!entry} title={data?.name||'客户详情'} width={672}
     onClose={()=>{setSelected(null);setQuery({country,...(status?{status}:{})})}}
     footer={<>
       {actions.has('update_customer')&&<button className="btn" disabled={locked||!data||!canRecord(data)}
         onClick={()=>{if(data&&active){markSent(false);setEditing(true);freezeRevision(active.revision);setForm({...data,contacts:data.contacts.map(c=>({...c}))})}}}><EditIcon size={14}/> 编辑资料</button>}
       {actions.has('create_followup')&&active&&data&&canRecord(data)&&<>
         <button className="btn" disabled={locked} onClick={()=>editActivity({action:'plan',customer:active.id})}>安排跟进</button>
         <button className="btn" disabled={locked} onClick={()=>editActivity({action:'visit',customer:active.id})}>安排拜访</button>
         <button className="btn btn--primary" disabled={locked} onClick={()=>editActivity({action:'note',customer:active.id})}>记录跟进</button>
       </>}
     </>}>
     <ErrorNotice error={detail.error}/>
     {detail.loading&&<p>正在核对客户资料…</p>}
     {active&&data&&<div className="crm-detail">
       <div className="crm-meta"><RelStatus value={data.status}/><span>{countryNames[data.country_code]||data.country_code}</span>
         <span>{data.industry||'未分类'}</span><span>负责人 · {person(data.owner_id)}</span></div>
       {data.source_status&&<p role="status" className="notice notice--warning">{data.source_status==='unavailable'?'来源暂时无法核实':'部分来源资料已失效或发生变化'}，相关字段已隐藏。仍可查看原有业务记录。</p>}
       <Tabs items={[{key:'basic',label:'基本资料'},{key:'sites',label:'生产基地'},{key:'contacts',label:'联系人'},{key:'demands',label:'产品需求'},
         {key:'follows',label:'跟进记录'},...(showOpportunities?[{key:'opps',label:'商机'}]:[]),{key:'sources',label:'来源关联'},{key:'history',label:'历史'}]}
         activeKey={tab} onChange={setTab}/>
       {tab==='basic'&&<>
         <CustomerTimeline customer={active} edit={editActivity} canChange={actions.has('change_followup')&&!locked}/>
         <div className="crm-sections">{([['sites','生产基地',data.sites?.length||0],['contacts','联系人',data.contacts.length],['demands','产品需求',data.demands?.length||0]] as const).map(([id,title,n])=>
           <button key={id} onClick={()=>setTab(id)}>{title}<strong>{n}</strong></button>)}</div>
         <dl className="crm-facts">{[
         ['企业名称',data.name],['登记号',data.registration_id],['企业地址',data.address],['企业网站',data.website||business?.website],
         ...(business?[
           ['企业电话',phones],['公共邮箱',business.email],
           ['企业档案',business.freshness==='review'?'资料待核实':'最近核实 '+new Date(business.verified_at!).toLocaleDateString('zh-CN')]
         ]:[]),
         ['资料来源',data.independent_basis||label(data.provenance?.kind||'待核实')],['建档时间',when(active.created_at)],
         ['最近更新',when(active.updated_at)],['备注',data.notes]
       ].map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v||'—'}</dd></div>)}</dl>
         {data.address&&<VisitActions customerId={active.id}/>}
       </>}
       {['contacts','sites','demands'].includes(tab)&&<CustomerSections customer={active} tab={tab} edit={editActivity} allow={actions.has('create_followup')&&!locked}/>}
       {tab==='follows'&&<CustomerTimeline customer={active} history edit={editActivity} canChange={actions.has('change_followup')&&!locked}/>}
       {tab==='opps'&&<div className="crm-events"><ErrorNotice error={opps.error}/>
         {opps.data?.items.map(r=><div key={r.id}><Link className="crm-name" to={'/customers/opps?country='+country+'&opportunity='+r.id}>{r.value.title}</Link>
           <RelStatus value={r.value.stage}/><p>预计金额 · {money(r.value.amount,r.value.currency)}</p></div>)}
         {opps.data&&!opps.data.items.length&&<p className="lo-empty">暂无关联商机</p>}
         {opps.data?.next_offset!=null&&<small>仅显示首批商机</small>}
       </div>}
       {tab==='sources'&&<div className="crm-events"><ErrorNotice error={links.error}/>
         {links.data?.items.map(r=>{
           const to=sourceLink(r.value)
           return <div key={r.id}><strong>{r.value.active?'已关联':'已解除关联'}</strong>
             <span>{r.value.source_status==='unavailable'?'暂无法核实':!r.value.current_eligible?'资料受限':
               r.value.directory_visible?'资料可用':'历史关联，未列入日常线索'}</span>
             {to&&<p><Link className="btn btn--text" to={to}>查看原始线索</Link>
               <Link className="btn btn--text" to={mapLink(r.value.lead_id)+'&visit=1'}><MapPin size={15}/>拜访路线</Link></p>}
             {r.value.active&&actions.has('unlink')&&<details><summary>解除关联</summary>
               <p>保留客户和历史，来源权限保持不变。</p>
               <label>解除原因<input className="input" maxLength={1000} value={unlinkReason} onChange={e=>setUnlinkReason(e.target.value)}/></label>
               <button className="btn" disabled={locked||!unlinkReason.trim()} onClick={()=>void flow.submit({operation:'unlink',operation_id:crypto.randomUUID(),id:r.id,expected_revision:r.revision,body:{reason:unlinkReason}})}>确认解除关联</button>
             </details>}
           </div>
         })}
         {links.data&&!links.data.items.length&&<p className="lo-empty">暂无关联线索</p>}
       </div>}
       {tab==='history'&&<><ErrorNotice error={history.error}/><HistoryRows rows={history.data?.items}/>
         {history.data?.next_offset!=null&&<small>仅显示最近 50 条变更</small>}</>}
     </div>}
   </Drawer>
   <Drawer open={!!form} title={editing?'编辑客户资料':'新增客户'} width={652} onClose={()=>{if(!flow.state.busy)setForm(null)}} footer={<>
     <button className="btn" onClick={()=>setForm(null)} disabled={flow.state.busy}>取消</button>
     <button className="btn btn--primary" aria-label="保存客户" disabled={locked||!actions.has(editing?'update_customer':'create_customer')
       ||(editing&&(!active||!canRecord(active.value)||active.revision!==editingRevision))||!form||!!checkCustomer(form)}
       onClick={()=>void save()}>{flow.state.busy?'保存中…':'保存客户'}</button>
   </>}>
     {form&&<>
       <CustomerForm value={form} onChange={setForm} employees={employees.data?.items||[]} edit={editing}
         initialTab={editing&&['contacts','sites','demands'].includes(tab)?tab:'basic'}/>
       {checkCustomer(form)&&<p role="status" className="crm-help">{checkCustomer(form)}</p>}
       {editing&&active&&active.revision!==editingRevision&&<p role="alert">客户档案已更新，请重新打开后编辑。</p>}
       {sent&&<BusinessError error={flow.state.error}/>}
       {sent&&flow.state.error?.code==='same_name_review'&&<label className="crm-check">
         <input type="checkbox" checked={!!form.different_entity_confirmed} onChange={e=>setForm({...form,different_entity_confirmed:e.target.checked})}/>
         已核实为同名的不同法人
       </label>}
     </>}
   </Drawer>
   {entry&&<ActivityEditor editor={entry} country={country} close={()=>{editActivity(null);refresh()}}/>}
 </div>
}
