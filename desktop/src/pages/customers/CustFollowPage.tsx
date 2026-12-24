import {useState} from 'react'
import {useSearchParams} from 'react-router-dom'
import {CalendarPlus,Plus,RefreshCw} from 'lucide-react'
import {PageActions} from '../../layouts/PageActions'
import {ErrorNotice,useConnection} from '../../api/connection'
import {useCrmActions,useCrmFlow,useCrmRead,type CrmPage} from '../../crm/client'
import {CrmConnection,countryNames,ExportPanel,type Customer} from '../../crm/components'
import {crmCountries,preferredCountry} from '../../crm/access'
import {ActivityCard,ActivityEditor,AgendaFooter,bucketNames,useAgenda,type Editor} from '../../crm/agenda'
import type {Bucket} from '../../crm/flow'
import {VisitActions} from '../../crm/VisitActions'

export default function CustFollowPage(){
  const {session}=useConnection()
  const allowed=crmCountries(session)
  const [params,setParams]=useSearchParams()
  const requested=params.get('country')
  const country=requested==='all'||(!requested&&allowed.length>1)?'':preferredCountry(allowed,requested)
  const filter=params.get('customer')||undefined
  const bucket=(Object.keys(bucketNames) as Bucket[]).find(k=>k===params.get('view'))||'pending'
  const [editor,edit]=useState<Editor|null>(null)
  const [exporting,setExporting]=useState(false)
  const [term,search]=useState('')
  const [offset,go]=useState(0)
  const targetCountry=country||preferredCountry(allowed)
  const actions=useCrmActions(targetCountry)
  const {locked}=useCrmFlow()
  const page=useAgenda(bucket,{country_code:country||undefined,customer_id:filter},30,!!allowed.length)
  const customers=useCrmRead<CrmPage<Customer>>(country?{operation:'customers',country_code:country,text:term,offset}:null)
  const pinned=useCrmRead<Customer>(filter?{operation:'customer',id:filter}:null)
  const options=customers.data?.items.slice()||[]
  if(pinned.data&&pinned.data.value.country_code===country&&!options.some(c=>c.id===filter))options.unshift(pinned.data)
  function change(view:Bucket,cc=country,customer=filter||''){
    setParams({view,country:cc||'all',...(cc&&customer?{customer}:{})})
    setExporting(false)
    edit(null)
  }
  function refresh(){page.first();customers.refresh();pinned.refresh()}
  const counts=page.data?.counts
  const canWrite=actions.has('create_followup')
  return <div className="page crm-work" data-crm-page="follow">
    <PageActions>
      <button className="btn" onClick={refresh} aria-label="刷新跟进"><RefreshCw size={15}/>刷新</button>
      {canWrite&&<>
        <button className="btn" disabled={locked} onClick={()=>edit({action:'visit',customer:filter})}><CalendarPlus size={16}/>安排拜访</button>
        <button className="btn btn--primary" disabled={locked} onClick={()=>edit({action:'note',customer:filter})}><Plus size={16}/>记录跟进</button>
      </>}
    </PageActions>
    <ErrorNotice error={page.error||customers.error||pinned.error}/>
    <section className="card crm-task-panel">
      <div className="crm-buckets" role="group" aria-label="跟进视图">
        {(['pending','today','upcoming','overdue','due','history'] as const).map(k=>
          <button key={k} type="button" aria-pressed={bucket===k} data-bucket={k} onClick={()=>change(k)}>
            {bucketNames[k]}{k!=='history'&&<span>{counts?.[k]??'—'}</span>}
          </button>)}
      </div>
      <div className="toolbar">
        <select className="select" aria-label="跟进地区" value={country} onChange={e=>{
          change(bucket,e.target.value,'');search('');go(0)
        }}>
          <option value="">全部授权地区</option>
          {allowed.map(c=><option key={c} value={c}>{countryNames[c]||c}</option>)}
        </select>
        {country&&<>
          <select className="select" aria-label="跟进客户筛选" value={filter||''} onChange={e=>change(bucket,country,e.target.value)}>
            <option value="">全部客户</option>
            {options.map(c=><option key={c.id} value={c.id}>{c.value.name}</option>)}
          </select>
          {(term||offset>0||customers.data?.next_offset!=null)&&<>
            <input className="input" aria-label="查找筛选客户" placeholder="查找客户" maxLength={200} value={term} onChange={e=>{search(e.target.value);go(0)}}/>
            <button className="btn" disabled={offset===0} onClick={()=>go(Math.max(0,offset-100))}>上批客户</button>
            <button className="btn" disabled={customers.data?.next_offset==null} onClick={()=>go(customers.data!.next_offset!)}>下批客户</button>
          </>}
        </>}
        <span className="toolbar__spacer"/>
        {canWrite&&<button className="btn btn--text" disabled={locked} onClick={()=>edit({action:'plan',customer:filter})}>安排跟进</button>}
        {country&&actions.has('create_export')&&<button className="btn" onClick={()=>setExporting(v=>!v)}>导出</button>}
      </div>
      <p className="crm-legend">{bucket==='history'?'保留原计划、改期、完成和取消的历史记录。':
        bucket==='due'?'已到提醒时间且尚未处理。改期、完成或取消后自动更新。':
        bucket==='upcoming'?'明天起 7 个自然日内的待办，按本机日期计算。':
        bucket==='today'?'包含今日尚未完成的计划，已过计划时间的同时列入逾期。':
        bucket==='overdue'?'已过计划时间且尚未完成的待办。':'按计划时间排列，涵盖当前筛选范围内所有待办。'}
      </p>
      <div className="crm-task-scroll" role="region" aria-label={bucketNames[bucket]} tabIndex={0} key={page.offset+'-'+params}>
        {page.data?.items.map(row=><div key={row.id}>
          <ActivityCard row={row} edit={edit} canChange={actions.has('change_followup')&&!locked} showCustomer/>
          {row.value.method==='visit'&&row.is_current&&row.value.status==='planned'&&
            <VisitActions customerId={row.value.customer_id} siteId={row.value.site_id}/>}
        </div>)}
        {!page.data?.items.length&&<p className="lo-empty">{page.loading?'正在读取…':!page.data?'当前无法确认待办':'暂无'+bucketNames[bucket].replace('全部','')}</p>}
      </div>
      <AgendaFooter page={page}/>
    </section>
    {exporting&&country&&actions.has('create_export')&&<ExportPanel country={country} kind="followups"/>}
    <CrmConnection/>
    {editor&&<ActivityEditor key={session?.employee_id} editor={editor} country={targetCountry} close={()=>{edit(null);page.first()}}/>}
  </div>
}
