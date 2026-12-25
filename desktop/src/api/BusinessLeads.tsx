import {PageActions} from '../layouts/PageActions'
import {useEffect,useRef,useState} from 'react'
import {Link,useSearchParams} from 'react-router-dom'
import {countries,countryLabels,selectedCountries,type Country} from './lead-routes'
import {Search,Star,ChevronLeft,ChevronRight,MapPin} from 'lucide-react'
import {mapLink} from './enterprise-map'
import {MapNavigation} from './MapNavigation'
import {ErrorNotice,useConnection} from './connection'
import {connectionIdentity} from '../system/client'
import {Drawer} from '../components/ui/Drawer'
import {FormalFollowupDetails} from './FormalLeadPanel'
import {LeadCustomerDialog} from './LeadCustomerPanel'
import {useLeadLinks} from '../crm/useLeadLinks'
import {crmCountries} from '../crm/access'
import {stages,priorities,addressNames} from './business-profile'
import {PAGE_SIZE,useBusinessLeads} from './useBusinessLeads'
import {useMyHijauStatus} from './MyHijau'
import {useVietnam} from './Vietnam'
import {useChina} from './China'
import {guangdongCities,listedCities,matchesRegion,matchesRegional,regionalRow,type RegionalLead} from './regional-leads'
import {LeadCountryFilter} from './LeadCountryFilter'
import {provinceLabels,provinceOf,provinceScope,unconfirmed} from './provinces'

export const industryLabels:Record<string,string>={mix:'商品与工程混凝土',spun:'管桩与离心制品',precast:'预制构件与混凝土制品',cement:'水泥与胶凝材料',mortar:'砂浆与水泥基建材',project:'专项工程应用'}
const registrationStatus:Record<string,string>={expired:'历史登记，证书已过期',in_date:'名录所载期限内',unknown:'期限未知'}

export function BusinessLeads(){
  const connection=useConnection()
  return <BusinessTable key={connectionIdentity(connection)}/>
}

function BusinessTable(){
  const {session,health,error:connectionError}=useConnection()
  const [params,setParams]=useSearchParams()
  const [stars,star]=useState<string[]>([])
  const [word,search]=useState('')
  const [priority,choose]=useState('')
  const [page,setPage]=useState(0)
  const [selected,select]=useState('')
  const view=params.get('view')||'all'
  const stage=params.get('stage')||''
  const selectedIndustry=params.get('industry')||''
  const industry=Object.prototype.hasOwnProperty.call(industryLabels,selectedIndustry)?selectedIndustry:''
  const admin=session?.role==='admin'&&health?.startup_profile!=='SAFE_START'
  const canReadRegional=admin&&health?.startup_profile==='DEV_LOCAL_NORMAL'&&!connectionError
  const available=countries.filter(code=>code!=='sg'?canReadRegional:session?.countries.includes('SG'))
  const selection=selectedCountries(params)
  const includes=(code:Country)=>available.includes(code)&&(!selection.length||selection.includes(code))
  const cnEnabled=includes('cn')
  const market=canReadRegional?provinceScope(selection):undefined
  const requestedCity=params.get('city')||''
  const city=market==='cn'&&guangdongCities.includes(requestedCity)?requestedCity:''
  const requestedProvince=params.get('province')||''
  const province=city?'广东省':market&&[...provinceLabels[market],unconfirmed].includes(requestedProvince)?requestedProvince:''
  const sgEnabled=includes('sg')
  const myEnabled=includes('my')
  const my=useMyHijauStatus(myEnabled,true)
  const vnEnabled=includes('vn')
  const vn=useVietnam(vnEnabled,true)
  const cn=useChina(cnEnabled,true)
  const regionalRows:RegionalLead[]=[
    ...(my.data?.authorized?my.data.items:[]),
    ...(vn.data?.authorized?vn.data.items:[]),
    ...(cn.data?.authorized?cn.data.items:[]),
  ]
  const regionalItems=market&&province?regionalRows.filter(row=>
    provinceOf(market,row)===province&&(!city||matchesRegion(row,province,city))):regionalRows
  const needle=word.trim().toLowerCase()
  const links=useLeadLinks()
  const [convert,setConvert]=useState('')
  const scopeKey=JSON.stringify([session?.employee_id,session?.crm_countries,session?.countries,session?.role,health?.startup_profile])
  useEffect(()=>{setConvert('')},[scopeKey])
  const matches=stage||priority?[]:regionalItems.filter(row=>
    (view!=='converted'||!!links.items?.[regionalRow(row).id]) &&
    (!industry||row.segments?.includes(industry)) &&
    (view!=='saved'||stars.includes(regionalRow(row).id)) &&
    matchesRegional(row,needle))
  const start=page*PAGE_SIZE
  // Offset the paged SG result by the filtered regional rows.
  const sgStars=stars.filter(id=>!id.startsWith('my:')&&!id.startsWith('vn:')&&!id.startsWith('cn:'))
  const sg=useBusinessLeads({
    text:word,stage,priority,industry:industry?'segment:'+industry:undefined,offset:Math.max(0,start-matches.length),
    converted:view==='converted'&&!canReadRegional,ids:view==='saved'?sgStars:
      view==='converted'&&canReadRegional?Object.keys(links.items??{}).filter(key=>!key.includes(':')):undefined,
  },sgEnabled)
  const first=matches.slice(start,start+PAGE_SIZE).map(regionalRow)
  const rows=[...first,...sg.rows.slice(0,PAGE_SIZE-first.length)]
  const regionalLoading=my.loading||vn.loading||cn.loading
  const regionalError=vn.readError||my.readError||cn.readError
  const loading=regionalLoading||sg.loading||(view==='converted'&&links.loading)
  const partial=sg.partial||regionalError||!!sg.error||(view==='converted'&&!!links.error)
  const total=loading||partial||sg.total==null?null:matches.length+sg.total
  const pageCount=total==null?null:Math.max(1,Math.ceil(total/PAGE_SIZE))
  const next=total==null?sg.next||first.length+sg.rows.length>PAGE_SIZE||start+PAGE_SIZE<matches.length:start+PAGE_SIZE<total
  const list=useRef<HTMLDivElement>(null)
  const [counts,setCounts]=useState<{all?:number;converted?:number}>({})
  useEffect(()=>{
    if(sg.error||sg.partial){setCounts({});return}
    if(!sg.loading&&sg.all!=null&&sg.converted!=null)setCounts({all:sg.all,converted:sg.converted})
  },[sg.all,sg.converted,sg.loading,sg.error,sg.partial])
  const sgAll=sgEnabled?sg.all??counts.all:0
  const converted=canReadRegional?
    (!links.items||regionalLoading||regionalError||sg.partial||sg.error?null:
      regionalItems.filter(r=>links.items?.[regionalRow(r).id]).length+
      (sgEnabled?Object.keys(links.items).filter(k=>!k.includes(':')).length:0)):
    sgEnabled?sg.converted??counts.converted:0
  function customerAction(id:string){
    const cc=id.includes(':')?id.slice(0,2).toUpperCase():'SG'
    if(!canReadRegional||!links.items||!crmCountries(session).includes(cc))return null
    const customer=links.items[id]
    return customer?<Link className="lead-convert-action" to={'/customers/database?country='+cc+'&customer='+customer}
      onClick={e=>e.stopPropagation()}>已转客户 · 查看档案</Link>:
      <button className="lead-convert-action btn btn--text" onClick={e=>{e.stopPropagation();setConvert(id)}}>添加为客户</button>
  }
  const all=sgAll==null||regionalLoading||regionalError?undefined:sgAll+regionalItems.length
  const saved=(sgEnabled?sgStars.length:0)+regionalItems.filter(r=>stars.includes(regionalRow(r).id)).length
  useEffect(()=>{
    if(pageCount!==null&&page>=pageCount)setPage(pageCount-1)
  },[pageCount,page])
  function goTo(index:number){
    setPage(index)
    select('')
    list.current?.scrollTo({top:0})
  }
  // A map deep link can point past the current page. Re-read only an authorized
  // SG ID, or look up the exact country-qualified identity in the regional result.
  const focus=canReadRegional?params.get('focus')||'':''
  const focusSG=useBusinessLeads({ids:focus?[focus]:[]},sgEnabled&&/^[0-9a-f-]{36}$/.test(focus))
  const target=focus?(regionalRows.map(regionalRow).find(row=>row.id===focus)??focusSG.rows.find(row=>row.id===focus)):undefined
  const current=target??rows.find(r=>r.id===selected)
  function closeDetail(){
    select('')
    if(focus){
      const query=new URLSearchParams(params)
      query.delete('focus')
      setParams(query,{replace:true})
    }
  }
  function changeFilters(changes:Record<string,string>){
    const query=new URLSearchParams(params)
    query.delete('focus')
    if('scope' in changes){query.delete('province');query.delete('city')}
    for(const [key,value] of Object.entries(changes)){
      if(value)query.set(key,value)
      else query.delete(key)
    }
    setParams(query)
    goTo(0)
  }
  function reset(){
    search('')
    choose('')
    changeFilters({stage:'',scope:'',industry:''})
  }
  const myOnly=myEnabled&&!sgEnabled&&!vnEnabled&&!cnEnabled
  const noAccess=selection.length>0&&!sgEnabled&&(!myEnabled||my.data?.authorized===false)&&(!vnEnabled||vn.data?.authorized===false)&&(!cnEnabled||cn.data?.authorized===false)
  return <div className="biz-leads" data-live-page="formal-leads">
    <PageActions><div className="biz-segments">
      {([['all','全部企业',all],['converted','已转客户',converted],['saved','已收藏',saved]] as const).map(([v,label,count])=>
        <button key={v} aria-pressed={view===v} onClick={()=>changeFilters({view:v==='all'?'':v,stage:''})}>{label}<small>{count??'—'}</small></button>)}
    </div></PageActions>
    <section className="biz-list card" aria-label="正式线索" data-my-directory={myOnly?'':undefined} aria-busy={loading}>
      <div className="toolbar">
        <label className="biz-search"><Search size={16}/><input aria-label="搜索企业" maxLength={300} placeholder="搜索企业信息" title="搜索企业、地址、联系方式或信用代码" value={word} onChange={e=>{search(e.target.value);goTo(0)}}/></label>
        <span className="toolbar__spacer"/>
        <LeadCountryFilter value={selection} available={available} onChange={codes=>changeFilters({scope:codes.join(',')})}/>
        {market&&<select aria-label="省份筛选" title={market==='vn'?'按现行省市归组，保留资料中的原地址':market==='my'?'按州与联邦直辖区筛选':'按名录覆盖省份筛选'} value={province} onChange={e=>changeFilters({province:e.target.value,city:''})}>
            <option value="">全部省份</option>
            {provinceLabels[market].map(name=><option key={name} value={name}>{name}</option>)}
            {(province===unconfirmed||regionalRows.some(row=>provinceOf(market,row)===unconfirmed))&&<option value={unconfirmed}>{unconfirmed}</option>}
          </select>}
        {market==='cn'&&<select aria-label="城市筛选" title="按名录经营覆盖城市筛选" value={city} onChange={e=>changeFilters({province:e.target.value?'广东省':province,city:e.target.value})}>
            <option value="">全部城市</option>
            {guangdongCities.map(name=><option key={name} value={name}>{name}</option>)}
          </select>}
        <select aria-label="行业分类筛选" value={industry} onChange={e=>changeFilters({industry:e.target.value})}>
          <option value="">全部行业</option>
          {Object.entries(industryLabels).map(([id,label])=><option key={id} value={id}>{label}</option>)}
        </select>
        <select aria-label="跟进状态筛选" value={stage} onChange={e=>changeFilters({stage:e.target.value})}><option value="">跟进状态</option>{Object.entries(stages).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select>
        <select aria-label="优先级筛选" value={priority} onChange={e=>{choose(e.target.value);goTo(0)}}><option value="">优先级</option>{Object.entries(priorities).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select>
        {(word||stage||industry||priority||province||selection.length>0)&&<button className="btn" onClick={reset}>重置</button>}
      </div>
      <ErrorNotice error={sg.error||focusSG.error||null}/>
      {links.error&&<p role="alert">客户关联暂时无法核对。<button className="btn btn--text" onClick={links.refresh}>重新核对</button></p>}
      {focus&&!target&&!loading&&!focusSG.loading&&!regionalError&&<p role="status">当前无法查看这家企业。<button className="btn btn--text" onClick={closeDetail}>返回列表</button></p>}
      {my.readError&&<div role="alert" className="notice notice--warning">马来西亚资料暂时无法读取。<button className="btn" onClick={my.refresh}>重试</button></div>}
      {vn.readError&&<div role="alert" className="notice notice--warning">越南资料暂时无法读取。<button className="btn" onClick={vn.refresh}>重试</button></div>}
      {cn.readError&&<div role="alert" className="notice notice--warning">中国大陆资料暂时无法读取。<button className="btn" onClick={cn.refresh}>重试</button></div>}
      {noAccess&&<p role="status">当前无权查看所选国家的线索，请选择其他国家。</p>}
      {sg.partial&&!sg.error&&!loading&&<p>正在核对其余记录，已核实的企业可以正常查看。</p>}
      <div className="biz-scroll" ref={list} role="region" aria-label="企业列表" tabIndex={0}><table><thead><tr>{['企业名称','地址','业务类型','联系方式','跟进状态','收藏'].map(l=><th key={l}>{l}</th>)}</tr></thead>
        <tbody>{rows.map(r=>{
          const isRegional='regional' in r
          return <tr key={r.id} onClick={()=>select(r.id)}>
            <td><button className="biz-name" onClick={()=>select(r.id)}>{r.name}</button>{customerAction(r.id)}{!canReadRegional&&!isRegional&&r.state==='converted'&&<small>已转客户</small>}</td>
            <td><small>{countryLabels[isRegional?r.country:'sg']} · {r.addressLabel}
              {canReadRegional&&<Link className="lead-map-link" aria-label={'在地图查看'+r.name} title="在地图查看" to={mapLink(r.id)} onClick={e=>e.stopPropagation()}><MapPin size={14}/>地图</Link>}</small>{r.address}</td>
            <td>{r.industry}</td><td>{r.contact}</td>
            <td>{isRegional?<small>未设置</small>:<span className={'tag tag--'+(r.follow_up_stage==='new'?'warning':'neutral')}>{stages[r.follow_up_stage||'new']}</span>}</td>
            <td><button className="icon-btn" aria-label={'收藏'+r.name} aria-pressed={stars.includes(r.id)} onClick={e=>{e.stopPropagation();star(xs=>xs.includes(r.id)?xs.filter(x=>x!==r.id):[...xs,r.id])}}><Star size={16} fill={stars.includes(r.id)?'currentColor':'none'}/></button></td>
          </tr>
        })}</tbody>
      </table></div>
      {!rows.length&&!sg.error&&!regionalError&&!noAccess&&<p role="status" className="biz-empty">{loading?'正在核对企业资料…':!session?'请先连接工作区':sg.partial?'正在核对更多企业…':word||stage||priority||selection.length||view!=='all'?'没有匹配的企业':'暂无可展示的完整企业资料'}</p>}
      <footer>
        <span role="status">{loading||sg.error||regionalError?'—':total==null?'正在统计…':'共 '+total+' 家'}</span>
        {rows.length>0&&<span>{start+1}–{start+rows.length}</span>}
        <span className="flexfill"/>
        <button className="icon-btn" disabled={!page} aria-label="上一页" onClick={()=>goTo(page-1)}><ChevronLeft size={16}/></button>
        <span aria-label="当前页">{page+1} / {pageCount??'…'}</span>
        <button className="icon-btn" disabled={loading||!next} aria-label="下一页" onClick={()=>goTo(page+1)}><ChevronRight size={16}/></button>
      </footer>
    </section>
    {current&&<Drawer open title="企业详情" width={538} onClose={closeDetail}><div className="biz-detail">
      <h2>{current.name}</h2>
      {customerAction(current.id)}
      {canReadRegional&&<div className="toolbar"><Link className="btn btn--text" to={mapLink(current.id)}><MapPin size={16}/>查看地图位置</Link>
        <Link className="btn btn--text" to={mapLink(current.id)+'&visit=1'}>去这里</Link>
        <MapNavigation id={current.id}/></div>}
      {'regional' in current?<><dl>{[
        [current.addressLabel,current.address],
        ...(current.country==='my'||current.country==='vn'?[['省份',provinceOf(current.country,current.regional)]]:[]),
        ...(current.regional.province?[['名录覆盖地区',[current.regional.province,...listedCities(current.regional)].join(' · ')]]:[]),
        ...(current.regional.tax_id?[['企业税号',current.regional.tax_id]]:[]),
        ...(current.regional.uscc?[['统一社会信用代码',current.regional.uscc]]:[]),
        ...(current.regional.website?[['企业官网',current.regional.website]]:[]),
        ['业务类型',current.industry],['产品',current.regional.product],['联系方式',current.contact],
        ['行业分类',current.regional.segments?.map(s=>industryLabels[s]).join('、')||current.industry],
        ...(current.regional.evidence_type?[['业务依据',current.regional.evidence_type]]:[]),
        ['登记情况',current.regional.attribution|| (current.regional.certificate_status?(registrationStatus[current.regional.certificate_status]||'期限未知')+(current.regional.expiry?' · '+current.regional.expiry:''):'企业官网')]
      ].map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
      {!!current.regional.sites?.length&&<div><dt>名录站点</dt><dd>{[...new Set(current.regional.sites)].map(site=>
        <p key={site}>{'regional' in current&&current.regional.site_types?.[site]&&current.regional.site_types[site]+' · '}{site}</p>)}</dd></div>}</dl>
        {current.regional.cidb&&<div><h3>CIDB 建材认证</h3><dl>
          <div><dt>认证产品</dt><dd>{current.regional.cidb.product}</dd></div>
          <div><dt>登记地址</dt><dd>{current.regional.cidb.address}</dd></div>
          <div><dt>登记记录</dt><dd>{current.regional.cidb.count} 项 · 期限内 {current.regional.cidb.active} 项</dd></div>
          <div><dt>代表证书</dt><dd>{current.regional.cidb.pps||'未注明'} · {current.regional.cidb.expiry?'登记至 '+current.regional.cidb.expiry:'期限未知'}</dd></div>
        </dl></div>}
        {current.regional.cream&&<p>CREAM 登记 · {current.regional.cream.product} · {current.regional.cream.status}</p>}
        <details><summary>资料来源</summary>{(current.regional.sources||[current.regional.source]).map(s=><p key={s}>{s}</p>)}
          {current.regional.cream&&<p>{current.regional.cream.source}</p>}
          {Object.entries(current.regional.field_sources||{}).map(([key,link])=><p key={key}>{({phone:'电话',email:'邮箱',uscc:'信用代码',website:'官网',address:'地址'} as Record<string,string>)[key]||'企业资料'} · {link}</p>)}
          {current.regional.cidb&&current.regional.source!==current.regional.cidb.source&&<p>{current.regional.cidb.source}</p>}
        </details></>:<>
        <dl>{[['地址',current.address],['业务类型',current.industry],['联系方式',current.contact],['跟进状态',stages[current.follow_up_stage||'new']],['优先级',priorities[current.follow_up_priority||'normal']]].map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
        {admin&&<FormalFollowupDetails leadId={current.id} onChanged={sg.refresh}/>}
        <details><summary>资料来源</summary>{current.profile_fields?.map(f=><p key={f.destination_review_id}>{f.address_type?addressNames[f.address_type]:f.field==='business_contact'?'联系方式':'业务类型'} · {f.source_provider} · {new Date(f.observed_at).toLocaleDateString()}</p>)}</details>
      </>}
    </div></Drawer>}
    {convert&&canReadRegional&&<LeadCustomerDialog key={convert+scopeKey} leadId={convert} close={()=>setConvert('')}/>}
  </div>
}
