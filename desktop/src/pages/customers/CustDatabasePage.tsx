import {useCustomerBatch} from '../../crm/CustomerBatch'
import {appendCustomerItem,checkCustomer} from '../../crm/CustomerForm'
import {CustomerSections,CustomerTimeline} from '../../crm/CustomerDaily'
import {ActivityEditor,BusinessError,type Editor} from '../../crm/agenda'
import {VisitActions} from '../../crm/VisitActions'
import {useCrmActions} from '../../crm/client';
import {PageActions} from '../../layouts/PageActions';
import {useEffect,useRef,useState} from 'react';
import {crmCountries,preferredCountry,sourceLink} from '../../crm/access';
import {Link,useLocation,useSearchParams} from 'react-router-dom';
import {Table,type Column} from '../../components/ui/Table';
import {Drawer} from '../../components/ui/Drawer';
import {Tabs} from '../../components/ui/Tabs';
import {Building2,CalendarPlus,ClipboardList,ContactRound,MessageSquarePlus,Search,MapPin} from 'lucide-react'
import {RecordHeading,RecordSection,RecordFacts,RecordFooter} from '../../components/ui/RecordCard'
import {Tag} from '../../components/ui/Tag'
import {mapLink} from '../../api/enterprise-map'
import {HistoryRows,PageFooter,RelStatus,money,when} from '../../crm/presentation'
import {PlusIcon,EditIcon} from '../../components/ui/icons';
import {ErrorNotice,useConnection} from '../../api/connection';
import {useCrmRead,useCrmFlow,type CrmPage,type CrmRecord} from '../../crm/client';
import {CrmConnection,CountrySelect,CustomerForm,ExportPanel,countryNames,customerBody,emptyCustomer,label,ownerLabel,useReceiptRefresh,type Customer,type CustomerValue,type Statistics,canRecord,type Employee,type Opportunity} from '../../crm/components';
interface History {id:number;actor:string;action:string;revision:string;at:string}
interface LinkValue {business_fields?:{phone?:string;email?:string;phones?:string[];website?:string;freshness?:string;verified_at?:string};country_code:string;active:boolean;current_eligible:boolean;directory_visible:boolean;lead_id:string;customer_id:string;source_status?:string}
export default function CustDatabasePage(){
 const {session}=useConnection();
 const identity=session?.employee_id;
 const [query,setQuery]=useSearchParams();
 const markets=crmCountries(session)
 const requested=query.get('country')||''
 const country=!markets.length?'':markets.includes(requested)?requested:'ALL'
 const all=country==='ALL'
 const defaultCountry=all?preferredCountry(markets):country
 const selectedQuery=query.get("customer");
 const {key:openKey}=useLocation()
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
 const [unlink,setUnlink]=useState<{id:string;reason:string}|null>(null)
 const tabs=useRef<HTMLDivElement>(null)

 const {flow,locked}=useCrmFlow();
 const list=useCrmRead<CrmPage<Customer>&{industries?:string[]}>(country?{operation:'customers',country_code:country,text:search,...(category?{industry:category}:{}),...(status?{status}:{}),...(owner?{owner_id:owner}:{}),offset}:null);
 const detail=useCrmRead<Customer>(selected?{operation:'customer',id:selected}:null);
 const history=useCrmRead<CrmPage<History>>(selected?{operation:'customer_history',id:selected}:null);
 const employees=useCrmRead<CrmPage<Employee>>({operation:'employees'});
 const links=useCrmRead<CrmPage<CrmRecord<LinkValue>>>(selected?{operation:'links',customer_id:selected}:null);
 const recordCountry=detail.data?.value.country_code||defaultCountry
 const actions=useCrmActions(form?.country_code||recordCountry)
 const showOpportunities=session?.countries.includes(recordCountry)
 const opps=useCrmRead<CrmPage<Opportunity>>(selected&&recordCountry&&showOpportunities?{operation:'opportunities',country_code:recordCountry,customer_id:selected}:null);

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
 const emptySection=tab==='sites'&&!data?.sites?.length?'sites':tab==='contacts'&&!data?.contacts.length?'contacts':
   tab==='demands'&&!data?.demands?.length?'demands':null
 const business=links.data?.items.find(r=>r.value.active&&r.value.current_eligible&&r.value.business_fields?.verified_at)?.value.business_fields
 const phones=[...new Set([business?.phone,...business?.phones??[]].filter(Boolean))].join('\n')
 const primary=data?.contacts.find(c=>c.primary&&!c.site_id)??data?.contacts.find(c=>!c.site_id)
   ??data?.contacts.find(c=>c.primary)??data?.contacts[0]
 const contactSite=primary?.site_id?data?.sites?.find(s=>s.id===primary.site_id):undefined
 const siteAddress=!data?.address?(contactSite?.address?contactSite:data?.sites?.find(s=>s.address)):undefined
 // A form may outlive a source permission. Drop protected draft fields immediately
 // when the revalidated view narrows, including on a failed refresh.
 useEffect(()=>{
   if(editing&&form?.provenance?.kind==='lead_projection'&&
      (!data||!canRecord(data)||form.source_status!==data.source_status||
       form.provenance.source_fields?.some(field=>form[field as keyof CustomerValue]!==data[field as keyof CustomerValue]))){
     setForm(null)
   }
 },[editing,form,data])
 const stats=useCrmRead<Statistics>(country&&!all?{operation:'stats',country_code:country}:null)
 const automatic=actions.has('create_customer')
 const batch=useCustomerBatch(session?.role==='admin'&&actions.has('customer_batch'),
   list.data?.items??[],employees.data?.items??[],JSON.stringify([country,category,owner,status,text,offset]))
 useEffect(()=>{if(offset&&list.data?.total!=null&&offset>=list.data.total)setOffset(0)},[offset,list.data?.total])
 const assignees=employees.data?.items.filter(e=>all||e.countries.includes(country))??[]
 const person=(id:string)=>{
   const entry=employees.data?.items.find(e=>e.id===id)
   return entry?ownerLabel(entry,identity):id===identity?'本人':'姓名待核'
 }
 useEffect(()=>{setSelected(selectedQuery);setTab('basic');setUnlink(null);editActivity(null)},[selectedQuery,openKey])
 useEffect(()=>{setForm(null);setExporting(false);editActivity(null)},[identity,country])
 useEffect(()=>{
   const timer=setTimeout(()=>{setSearch(text.trim());setOffset(0)},250)
   return ()=>clearTimeout(timer)
 },[text])
 function reset(){
   setSearch('');setText('');setCategory('');setOwner('');setStatus('');setOffset(0)
   setQuery({})
 }
 function openCustomer(row:Customer){
   setQuery({customer:row.id,country,...(status?{status}:{})})
 }
 const columns:Column<Customer>[]=[
   {key:'name',title:'企业名称',render:r=>{
     const counts=[all&&(countryNames[r.value.country_code]||r.value.country_code),r.value.sites?.length&&r.value.sites.length+' 个基地',r.value.demands?.length&&r.value.demands.length+' 项需求'].filter(Boolean)
     return <>
       <button type="button" className="crm-name" aria-haspopup="dialog" aria-expanded={selected===r.id}
         onClick={e=>{e.stopPropagation();openCustomer(r)}}>{r.value.name}</button>
       {!!counts.length&&<small>{counts.join(' · ')}</small>}
     </>
   }},
   {key:'industry',title:'业务类型',render:r=>r.value.industry||'—'},
   {key:'contact',title:'联系人',render:r=>r.value.contacts.map(c=>c.name+(c.primary?'（主要）':'')).join('、')||'—'},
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
 const categories=(all?list.data?.industries??[]:Object.keys(stats.data?.classification_counts||{})).filter(s=>s!=='Unclassified'&&s!=='资料待核')
 return <div className="page crm-work" data-crm-page="database">
   <PageActions>
     <button className="btn" type="button" onClick={()=>{refresh();stats.refresh()}} aria-label="刷新后台记录">刷新记录</button>
     {batch.controls}
     {!all&&actions.has('create_export')&&<button className="btn" type="button" onClick={()=>setExporting(v=>!v)}>导出</button>}
     {automatic&&<button className="btn btn--primary" disabled={locked||!country} onClick={()=>{
       markSent(false);setEditing(false);setForm({...emptyCustomer(defaultCountry),owner_id:identity||''})
     }}><PlusIcon size={14}/> 新增客户</button>}
   </PageActions>
   <ErrorNotice error={list.error||employees.error||stats.error}/>
   <section className="card biz-list crm-list" aria-label="客户档案列表">
     <form className="toolbar" onSubmit={e=>{e.preventDefault();setSearch(text.trim());setOffset(0)}}>
       <label className="biz-search"><Search size={16}/><input aria-label="搜索客户" maxLength={200}
         placeholder="搜索企业、基地、联系人或产品" value={text} onChange={e=>setText(e.target.value)}/></label>
       <span className="toolbar__spacer"/>
       <CountrySelect allowAll country={country} onChange={c=>{
         setOffset(0);setCategory('')
         if(c!=='ALL'&&!employees.data?.items.some(e=>e.id===owner&&e.countries.includes(c)))setOwner('')
         setQuery({...(c==='ALL'?{}:{country:c}),...(status?{status}:{})})
       }}/>
       <select aria-label="客户类别筛选" value={category} onChange={e=>{setCategory(e.target.value);setOffset(0)}}>
         <option value="">全部业务类型</option>{categories.map(v=><option key={v}>{v}</option>)}
       </select>
       <select aria-label="客户状态筛选" value={status} onChange={e=>{setStatus(e.target.value);setOffset(0)}}>
         <option value="">全部状态</option>{['prospect','active','inactive'].map(v=><option value={v} key={v}>{label(v)}</option>)}
       </select>
       <select aria-label="客户负责人筛选" value={owner} onChange={e=>{setOwner(e.target.value);setOffset(0)}}>
         <option value="">全部负责人</option>{assignees.map(e=><option key={e.id} value={e.id}>{ownerLabel(e,identity)}</option>)}
       </select>
       {(!all||text||category||owner||status)&&<button type="button" className="btn btn--text" onClick={reset}>重置</button>}
     </form>
     {batch.bar}
     <Table<Customer> columns={columns} data={list.data?.items||[]} rowKey={r=>r.id} {...batch.tableProps}
       onRowClick={batch.selected?undefined:openCustomer} resizable
       emptyTitle={list.loading?'正在读取客户…':list.error?'客户资料暂不可用':'暂无匹配的客户'}
       emptyDesc={list.error?'请刷新重试。':'可切换地区或调整筛选条件。'}/>
     <PageFooter page={list.data} offset={offset} setOffset={setOffset}/>
   </section>
   <CrmConnection/>
   {batch.dialogs}
   {!all&&actions.has('create_export')&&exporting&&<ExportPanel country={country}/>}
   <Drawer key={selected||'empty'} open={!!selected&&!form&&!entry} width={692}
     title={data?<RecordHeading icon={Building2} title="客户档案" name={data.name}>
       <span>{countryNames[data.country_code]||data.country_code}</span>
       <span>负责人 · {person(data.owner_id)}</span><RelStatus value={data.status}/>
     </RecordHeading>:'客户详情'}
     onClose={()=>{setSelected(null);setQuery({country,...(status?{status}:{})})}}
     footer={data&&active&&<RecordFooter secondary={actions.has('update_customer')&&
       <button className="btn" disabled={locked||!canRecord(data)}
         onClick={()=>{
           markSent(false);setEditing(true);freezeRevision(active.revision)
           setForm(emptySection?appendCustomerItem(data,emptySection):{...data,contacts:data.contacts.map(c=>({...c}))})
         }}>
         {emptySection?<><PlusIcon size={14}/>{{contacts:'添加联系人',sites:'添加基地',demands:'添加产品需求'}[emptySection]}</>:<><EditIcon size={14}/>编辑资料</>}
       </button>}>
       {actions.has('create_followup')&&canRecord(data)&&<>
         <button className="btn" disabled={locked} onClick={()=>editActivity({action:'plan',customer:active.id})}><CalendarPlus size={15}/>安排跟进</button>
         <button className="btn" disabled={locked} onClick={()=>editActivity({action:'visit',customer:active.id})}><MapPin size={15}/>安排拜访</button>
         <button className="btn btn--primary" disabled={locked} onClick={()=>editActivity({action:'note',customer:active.id})}><MessageSquarePlus size={15}/>记录跟进</button>
       </>}
     </RecordFooter>}>
     <ErrorNotice error={detail.error}/>
     {detail.loading&&<p>正在核对客户资料…</p>}
     {active&&data&&<div className="crm-detail record-sheet">
       <div className="record-tabs" ref={tabs}>
         <Tabs items={[{key:'basic',label:'基本资料'},{key:'sites',label:'生产基地',count:data.sites?.length},
           {key:'contacts',label:'联系人',count:data.contacts.length},{key:'demands',label:'产品需求',count:data.demands?.length},
           {key:'follows',label:'跟进记录'},...(showOpportunities?[{key:'opps',label:'商机'}]:[]),
           {key:'sources',label:'来源关联'},{key:'history',label:'历史'}]}
           activeKey={tab} onChange={next=>{
             setTab(next);setUnlink(null)
             tabs.current?.closest('.drawer__body')?.scrollTo({top:0})
           }}/>
       </div>
       {data.source_status&&<p role="status" className="notice notice--warning">{data.source_status==='unavailable'?'来源暂时无法核实':'部分来源资料已失效或发生变化'}，相关字段已隐藏。仍可查看原有业务记录。</p>}
       {tab==='basic'&&<>
         <RecordSection icon={ContactRound} title="联系与拜访">
           <ErrorNotice error={links.error}/>
           <RecordFacts rows={[
             ['企业电话',phones],['公共邮箱',business?.email],['企业网站',data.website||business?.website],
             primary&&['联系人',[primary.name,primary.title||primary.role,contactSite?.name].filter(Boolean).join(' · ')],
             primary&&['联系渠道',[primary.phone,primary.email,primary.wechat&&'微信 '+primary.wechat].filter(Boolean).join('\n')],
             ['企业地址',data.address],siteAddress&&['基地地址',siteAddress.name+' · '+siteAddress.address]
           ]}/>
           {links.loading&&!business&&<p className="crm-help">正在核对企业联系方式…</p>}
           {!primary&&!phones&&!business?.email&&!data.address&&!siteAddress&&!data.website&&!business?.website&&!links.loading&&!links.error&&
             <p className="crm-help">暂无可用的联系方式或地址。</p>}
           {(data.address||siteAddress)&&<VisitActions customerId={active.id} siteId={siteAddress?.id}/>}
         </RecordSection>
         <CustomerTimeline customer={active} edit={editActivity} canChange={actions.has('change_followup')&&!locked}/>
         <RecordSection icon={ClipboardList} title="档案信息">
           <RecordFacts rows={[
             ['业务类型',data.industry||'未分类'],['登记号',data.registration_id],
             ['资料来源',data.independent_basis||label(data.provenance?.kind||'待核实')],
             business&&['企业档案',business.freshness==='review'?'资料待核实':'最近核实 '+when(business.verified_at,false)],
             ['建档时间',when(active.created_at)],['最近更新',when(active.updated_at)],['备注',data.notes]
           ]}/>
         </RecordSection>
       </>}
       {['contacts','sites','demands'].includes(tab)&&<CustomerSections customer={active} tab={tab} edit={editActivity} allow={actions.has('create_followup')&&!locked}/>}
       {tab==='follows'&&<CustomerTimeline customer={active} history edit={editActivity} canChange={actions.has('change_followup')&&!locked}/>}
       {tab==='opps'&&<>
         <ErrorNotice error={opps.error}/>
         {opps.loading&&<p role="status">正在读取商机…</p>}
         {opps.data?.items.map(r=><article className="record-item" key={r.id}>
           <header><Link className="crm-name" to={'/customers/opps?country='+recordCountry+'&opportunity='+r.id}>{r.value.title}</Link>
             <RelStatus value={r.value.stage}/></header>
           <RecordFacts rows={[[ '预计金额',money(r.value.amount,r.value.currency)],['预计成交',when(r.value.expected_close_at,false)]]}/>
         </article>)}
         {opps.data&&!opps.data.items.length&&<p className="lo-empty">暂无关联商机</p>}
         {opps.data?.next_offset!=null&&<small>仅显示首批商机</small>}
       </>}
       {tab==='sources'&&<>
         <ErrorNotice error={links.error}/>
         {links.loading&&<p role="status">正在核对关联线索…</p>}
         {links.data?.items.map(r=>{
           const to=sourceLink(r.value)
           const reason=unlink?.id===r.id?unlink.reason:''
           return <article className="record-item" key={r.id}>
             <header><strong>{countryNames[r.value.country_code]||r.value.country_code} · 企业线索</strong>
               <Tag tone={r.value.active?'success':'neutral'}>{r.value.active?'已关联':'已解除关联'}</Tag></header>
             <p>{r.value.source_status==='unavailable'?'暂无法核实':!r.value.current_eligible?'资料受限':
               r.value.directory_visible?'资料可用':'历史关联，未列入日常线索'}</p>
             {to&&<div className="record-actions"><Link className="btn" to={to}>查看原始线索</Link>
               <Link className="btn" to={mapLink(r.value.lead_id)+'&visit=1'}><MapPin size={15}/>拜访路线</Link></div>}
             {r.value.active&&actions.has('unlink')&&<details className="record-disclosure crm-unlink">
               <summary>解除关联</summary>
               <p>保留客户和历史，来源权限保持不变。</p>
               <label>解除原因<input className="input" maxLength={1000} value={reason} onChange={e=>setUnlink({id:r.id,reason:e.target.value})}/></label>
               <button className="btn btn--danger" disabled={locked||!reason.trim()} onClick={()=>void flow.submit({operation:'unlink',
                 operation_id:crypto.randomUUID(),id:r.id,expected_revision:r.revision,body:{reason}})}>确认解除关联</button>
             </details>}
           </article>
         })}
         {links.data&&!links.data.items.length&&<p className="lo-empty">暂无关联线索</p>}
       </>}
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
       <CustomerForm value={form} markets={all?markets:undefined} onChange={setForm} employees={employees.data?.items||[]} edit={editing}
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
   {entry&&<ActivityEditor editor={entry} country={recordCountry} close={()=>{editActivity(null);refresh()}}/>}
 </div>
}
