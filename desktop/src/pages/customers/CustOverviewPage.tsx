import {MetricStrip} from '../../components/ui/MetricStrip'
import {PageActions} from '../../layouts/PageActions';
import {Link} from 'react-router-dom';
import {ErrorNotice} from '../../api/connection';
import {Tag} from '../../components/ui/Tag';
import {useCrmRead,type CrmPage} from '../../crm/client';
import {CrmConnection,CountrySelect,label,useCountry,useReceiptRefresh,type Customer,type Followup,type Statistics} from '../../crm/components';
export default function CustOverviewPage(){const [country,setCountry]=useCountry();const stats=useCrmRead<Statistics>(country?{operation:'stats',country_code:country}:null);const customers=useCrmRead<CrmPage<Customer>>(country?{operation:'customers',country_code:country}:null);const follows=useCrmRead<CrmPage<Followup>>(country?{operation:'followups',country_code:country}:null);const refresh=()=>{stats.refresh();customers.refresh();follows.refresh();};useReceiptRefresh(refresh);const data=stats.data;const counts=['prospect','active','inactive'].map(status=>({status,count:customers.data?.items.filter(c=>c.value.status===status).length??null}));const max=Math.max(1,...counts.map(c=>c.count||0));return <div className="page" data-crm-page="overview">
  <PageActions>
    <CountrySelect country={country} onChange={setCountry}/>
    <button className="btn" onClick={refresh}>刷新总览</button>
  </PageActions>
  <CrmConnection/><ErrorNotice error={stats.error||customers.error||follows.error}/><MetricStrip label="客户统计" items={[
    {name:'客户总数',value:data?.customers},
    {name:'跟进记录',value:data?.followups},
    {name:'商机总数',value:data?.opportunities},
    {name:'已成交商机',value:data?.stages.won},
  ]}/>
  <div className="overview-grid"><div className="card"><div className="card__title">客户分布 <small>当前授权国家</small></div><div className="hbar"><div className="hbar__row"><span className="hbar__label">{country||'未连接'}</span><span className="hbar__track"><span className="hbar__fill" style={{width:data?.customers?'100%':'0%',display:'block'}}/></span><span className="hbar__value">{data?.customers??'未知'}</span></div></div><p className="analysis-note">统计由按国家权限计算；不把未查询国家补为零。</p></div><div className="card"><div className="card__title">客户关系状态 <small>当前已返回批次</small></div><div className="hbar">{counts.map(c=><div className="hbar__row" key={c.status}><span className="hbar__label">{label(c.status)}</span><span className="hbar__track"><span className="hbar__fill" style={{width:`${(c.count||0)/max*100}%`,display:'block'}}/></span><span className="hbar__value">{c.count??'未知'}</span></div>)}</div><Link className="btn btn--text" to="/customers/database">查看客户档案</Link></div><div className="card"><div className="card__title">近期跟进记录 <small>当前批次</small></div><div className="timeline">{follows.data?.items.slice(-8).reverse().map(r=><div className="timeline__item" key={r.id}><div className="timeline__time">{r.value.followed_at||r.created_at} · {label(r.value.method)}</div><div className="timeline__text">{r.value.content}</div><Tag>{label(r.value.status)}</Tag></div>)}{follows.data&&!follows.data.items.length&&<p>当前无跟进记录</p>}</div><Link className="btn btn--text" to="/customers/follow">查看跟进记录</Link></div><div className="card"><div className="card__title">常用操作</div><Link className="btn btn--text" to="/customers/database">新增独立手动客户</Link><Link className="btn btn--text" to="/customers/opps">查看商机</Link></div></div></div>;}
