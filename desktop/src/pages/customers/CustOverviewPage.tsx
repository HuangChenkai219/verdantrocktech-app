import {useState} from 'react'
import {Link} from 'react-router-dom'
import {ArrowUpRight,Building2,ChartNoAxesCombined,ChevronRight,MessagesSquare,BriefcaseBusiness} from 'lucide-react'
import {PageActions} from '../../layouts/PageActions'
import {ErrorNotice} from '../../api/connection'
import {LeadTrend} from '../../api/LeadTrend'
import {useCrmRead,type CrmPage} from '../../crm/client'
import {CrmConnection,CountrySelect,label,useCountry,useReceiptRefresh,type Customer,type Statistics} from '../../crm/components'
import {useAgenda} from '../../crm/agenda'
import {Bars,CustomerMetrics,Panel,RelStatus,when} from '../../crm/presentation'

export default function CustOverviewPage(){
  const [country,setCountry]=useCountry()
  const [showFollow,toggle]=useState(false)
  const stats=useCrmRead<Statistics>(country?{operation:'stats',country_code:country}:null)
  const customers=useCrmRead<CrmPage<Customer>>(country?{operation:'customers',country_code:country}:null)
  const follows=useAgenda('history',{country_code:country},5,!!country)
  function refresh(){stats.refresh();customers.refresh();follows.refresh()}
  useReceiptRefresh(refresh)
  const data=stats.data
  const path=(page:string)=>'/customers/'+page+'?country='+country
  const page=showFollow?follows:customers
  const entries=[
    {path:'database',name:'客户档案',icon:Building2,value:data?.customers},
    {path:'follow',name:'跟进管理',icon:MessagesSquare,value:data?.followups},
    {path:'opps',name:'商机管理',icon:BriefcaseBusiness,value:data?.opportunities},
    {path:'analysis',name:'客户分析',icon:ChartNoAxesCombined,value:'查看分布'},
  ]
  return <div className="page lead-overview crm-dashboard" data-crm-page="overview">
    <PageActions><CountrySelect country={country} onChange={setCountry}/>
      <button className="btn" onClick={refresh}>刷新总览</button>
    </PageActions>
    <ErrorNotice error={stats.error||customers.error||follows.error}/>
    <CustomerMetrics data={data} loading={stats.loading}/>
    <div className="lo-grid">
      <LeadTrend subject="客户" days={data?.customer_days} loading={stats.loading}/>
      <Panel title="客户状态" to={path('database')} action="查看档案">
        <Bars total={data?.customers} items={data?.status_counts?['prospect','active','inactive'].map(key=>({
          key,title:label(key),count:data.status_counts![key],to:path('database')+'&status='+key
        })):[]}/>
      </Panel>
      <section className="lo-panel lo-activity">
        <div className="lo-heading">
          <div className="lo-tabs">
            <button className="lo-tab" aria-pressed={!showFollow} onClick={()=>toggle(false)}>客户档案</button>
            <button className="lo-tab" aria-pressed={showFollow} onClick={()=>toggle(true)}>跟进记录</button>
          </div>
          <Link className="lo-action" to={showFollow?path('follow')+'&view=history':path('database')}>查看全部<ArrowUpRight size={15}/></Link>
        </div>
        {!page.data?.items.length?<p className="lo-empty">{page.loading?'正在读取…':!page.data?'暂时无法读取':showFollow?'暂无跟进记录':'当前地区暂无客户'}</p>:
        <div className="lo-table-wrap"><table><thead><tr><th>企业名称</th><th>{showFollow?'跟进方式':'客户状态'}</th>
          <th>{showFollow?'跟进日期':'建档日期'}</th></tr></thead><tbody>
          {showFollow?follows.data?.items.map(r=><tr key={r.id}>
            <td><Link to={path('follow')+'&view=history&customer='+r.value.customer_id}>{r.customer_name}</Link></td>
            <td>{label(r.value.method)}</td><td>{when(r.value.followed_at||r.created_at,false)}</td>
          </tr>):customers.data?.items.slice(-5).reverse().map(r=><tr key={r.id}>
            <td><Link to={path('database')+'&customer='+r.id} title={r.value.name}>{r.value.name}</Link></td>
            <td><RelStatus value={r.value.status}/></td><td>{when(r.created_at,false)}</td>
          </tr>)}
        </tbody></table></div>}
        {page.data?.next_offset!=null&&<small>{showFollow?'显示最近五条记录':'仅列出首批记录中的五条'}</small>}
      </section>
      <Panel title="常用入口">
        <div className="lo-status">{entries.map(({icon:Icon,...item})=>
          <Link key={item.path} className="lo-row" to={path(item.path)}>
            <span className="lo-icon"><Icon size={17}/></span><span>{item.name}</span>
            <span className="lo-value">{item.value??'未知'}</span><ChevronRight size={16}/>
          </Link>)}</div>
      </Panel>
    </div>
    <CrmConnection/>
  </div>
}
