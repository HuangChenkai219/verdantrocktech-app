import {PageActions} from '../../layouts/PageActions'
import {ErrorNotice} from '../../api/connection'
import {useCrmRead,type CrmPage} from '../../crm/client'
import {CountrySelect,CrmConnection,STAGES,label,useCountry,useReceiptRefresh,type Employee,type Statistics} from '../../crm/components'
import {Bars,CustomerMetrics,money,Panel} from '../../crm/presentation'

export default function CustAnalysisPage(){
  const [country,setCountry]=useCountry()
  const stats=useCrmRead<Statistics>(country?{operation:'stats',country_code:country}:null)
  const employees=useCrmRead<CrmPage<Employee>>({operation:'employees'})
  function refresh(){stats.refresh();employees.refresh()}
  useReceiptRefresh(refresh)
  const data=stats.data
  const industries=Object.entries(data?.classification_counts||{}).sort((a,b)=>b[1]-a[1])
  const owners=Object.entries(data?.owner_counts||{}).sort((a,b)=>b[1]-a[1])
  const amounts=Object.entries(data?.amounts_by_currency||{})
  return <div className="page lead-overview crm-dashboard" data-crm-page="analysis">
    <PageActions><CountrySelect country={country} onChange={setCountry}/>
      <button className="btn" onClick={refresh}>刷新分析</button>
    </PageActions>
    <ErrorNotice error={stats.error||employees.error}/>
    <CustomerMetrics data={data} loading={stats.loading}/>
    <div className="lo-grid">
      <Panel title="商机阶段分布" to={'/customers/opps?country='+country} action="查看商机">
        <Bars total={data?.opportunities} items={STAGES.map(key=>({key,title:label(key),count:data?.stages[key]??0}))}/>
      </Panel>
      <Panel title="预计商机金额">
        {!amounts.length?<p className="lo-empty">{!data?'暂未取得金额数据':'暂无商机金额'}</p>:
          <div className="crm-amounts">{amounts.map(([currency,amount])=><div key={currency}>
            <strong>{money(amount,currency)}</strong>
            {STAGES.map(stage=>{
              const value=data?.stage_amounts_by_currency[stage]?.[currency]
              return value!=null&&<p key={stage}><span>{label(stage)}</span>{money(value,currency)}</p>
            })}
          </div>)}</div>}
        <small>按币种分别统计，预计金额不代表实际收入。</small>
      </Panel>
      <Panel title="客户行业分布" to={'/customers/database?country='+country} action="查看档案">
        <Bars total={data?.customers} items={industries.map(([key,count])=>({key,count,
          title:key==='Unclassified'?'未分类':key}))}/>
      </Panel>
      <Panel title="负责人分布">
        <Bars total={data?.customers} items={owners.map(([key,count],i)=>({key,count,
          title:employees.data?.items.find(e=>e.id===key)?.display_name||'负责人 '+(i+1)+'（姓名待核）'}))}/>
      </Panel>
    </div>
    <CrmConnection/>
  </div>
}
