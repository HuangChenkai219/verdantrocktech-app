import {PageActions} from '../layouts/PageActions'
import {useEffect,useMemo,useRef,useState,type ReactNode} from 'react'
import {Link,useSearchParams} from 'react-router-dom'
import {countries,countryLabels,selectedCountries,type Country} from './lead-routes'
import {Search,Star,ChevronLeft,ChevronRight,MapPin,Building2,ClipboardList,BadgeCheck,ContactRound,Route} from 'lucide-react'
import {RecordHeading,RecordFacts,RecordSection,RecordFooter} from '../components/ui/RecordCard'
import {Tag} from '../components/ui/Tag'
import {mapLink} from './enterprise-map'
import {MapNavigation} from './MapNavigation'
import {ErrorNotice,useConnection} from './connection'
import {connectionIdentity} from '../system/client'
import {Drawer} from '../components/ui/Drawer'
import {FormalFollowupDetails} from './FormalLeadPanel'
import {CompanyTrace,useCompanyMark} from './LeadCustomerPanel'
import {useLeadLinks} from '../crm/useLeadLinks'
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
  const regionalRows=useMemo<RegionalLead[]>(()=>[
    ...(my.data?.authorized?my.data.items:[]),
    ...(vn.data?.authorized?vn.data.items:[]),
    ...(cn.data?.authorized?cn.data.items:[]),
  ],[my.data,vn.data,cn.data])
  const regionalItems=useMemo(()=>market&&province?regionalRows.filter(row=>
    provinceOf(market,row)===province&&(!city||matchesRegion(row,province,city))):regionalRows,[market,province,city,regionalRows])
  const needle=word.trim().toLowerCase()
  const links=useLeadLinks()
  const {action:customerAction,feedback}=useCompanyMark(links)
  const keys=useMemo(()=>new Map(regionalItems.map(row=>[row,regionalRow(row).id])),[regionalItems])
  const matches=useMemo(()=>stage||priority?[]:regionalItems.filter(row=>
    (view!=='converted'||!!links.items?.[keys.get(row)!]) &&
    (!industry||row.segments?.includes(industry)) &&
    (view!=='saved'||stars.includes(keys.get(row)!)) &&
    matchesRegional(row,needle)),[stage,priority,regionalItems,view,links.items,keys,industry,stars,needle])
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
      regionalItems.filter(r=>links.items?.[keys.get(r)!]).length+
      (sgEnabled?Object.keys(links.items).filter(k=>!k.includes(':')).length:0)):
    sgEnabled?sg.converted??counts.converted:0
  const all=sgAll==null||regionalLoading||regionalError?undefined:sgAll+regionalItems.length
  const saved=(sgEnabled?sgStars.length:0)+regionalItems.filter(r=>stars.includes(keys.get(r)!)).length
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
  function toggleFavorite(id:string){
    star(xs=>xs.includes(id)?xs.filter(x=>x!==id):[...xs,id])
  }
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
      <div className="biz-scroll" ref={list} role="region" aria-label="企业列表" tabIndex={0}><table><thead><tr>{['企业名称','地址','业务类型','联系方式','跟进状态','快捷操作'].map(l=><th key={l}>{l}</th>)}</tr></thead>
        <tbody>{rows.map(r=>{
          const isRegional='regional' in r
          const linked=canReadRegional?!!links.items?.[r.id]:!isRegional&&r.state==='converted'
          const favorite=stars.includes(r.id)
          return <tr key={r.id} onClick={()=>select(r.id)} data-current={current?.id===r.id||undefined}>
            <td><button type="button" className="biz-name" aria-haspopup="dialog" aria-expanded={current?.id===r.id}
              onClick={e=>{e.stopPropagation();select(r.id)}} title={r.name}>{r.name}</button>
              {r.freshness==='review'&&<small className="company-review">资料待核实</small>}</td>
            <td><small>{countryLabels[isRegional?r.country:'sg']} · {r.addressLabel}</small>
              <span className="biz-snippet" title={r.address}>{r.address}</span></td>
            <td><span className="biz-snippet" title={r.industry}>{r.industry}</span></td>
            <td><span className="biz-snippet" title={r.contact}>{r.contact}</span></td>
            <td><div className="biz-stage">
              {linked&&<Tag tone="success">已转客户</Tag>}
              {isRegional?!linked&&<small>未设置</small>:<Tag tone={r.follow_up_stage==='new'?'warning':'neutral'}>{stages[r.follow_up_stage||'new']}</Tag>}
            </div></td>
            <td><div className="biz-shortcuts">
              {canReadRegional&&<Link className="icon-btn" aria-label={'在地图查看'+r.name} title="在地图查看" to={mapLink(r.id)}
                onClick={e=>e.stopPropagation()}><MapPin size={16}/></Link>}
              <button type="button" className="icon-btn" aria-label={'收藏'+r.name} title={favorite?'取消收藏':'收藏企业'}
                aria-pressed={favorite} onClick={e=>{e.stopPropagation();toggleFavorite(r.id)}}><Star size={16} fill={favorite?'currentColor':'none'}/></button>
            </div></td>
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
    {current&&<LeadDetail key={current.id} row={current} admin={admin} mapEnabled={!!canReadRegional}
      onClose={closeDetail} onChanged={sg.refresh} favorite={stars.includes(current.id)}
      toggleFavorite={()=>toggleFavorite(current.id)}
      action={customerAction(current.id,!!('regional' in current?current.regional:current).company_record)}
      feedback={feedback}/>}
    {!current&&feedback}
  </div>
}

type LeadRow=ReturnType<typeof regionalRow>|ReturnType<typeof useBusinessLeads>['rows'][number]

function LeadDetail({row,admin,mapEnabled,onClose,onChanged,favorite,toggleFavorite,action,feedback}:{
  row:LeadRow;admin:boolean;mapEnabled:boolean;onClose:()=>void;onChanged:()=>void
  favorite:boolean;toggleFavorite:()=>void;action:ReactNode;feedback:ReactNode
}){
  const local='regional' in row?row.regional:null
  const followup='regional' in row?null:row
  const country='regional' in row?row.country:'sg'
  const phones=local?[...new Set([local.phone,...local.phones??[]].filter(Boolean))]:[]
  const sites=[...new Set(local?.sites??[])]
  const info='regional' in row?row.regional:row
  const registration=local?.attribution||(local?.certificate_status?
    (registrationStatus[local.certificate_status]||'期限未知')+(local.expiry?' · '+local.expiry:''):'企业官网')
  const cidb=local?.cidb
  return <Drawer open onClose={onClose} width={568}
    title={<RecordHeading icon={Building2} title="企业详情" name={row.name}>
      <span>{countryLabels[country]}</span><span>{row.industry}</span>
      {row.freshness==='review'&&<Tag tone="warning">资料待核实</Tag>}
    </RecordHeading>}
    footer={<>
      {feedback}
      <RecordFooter secondary={<button type="button" className="btn" onClick={toggleFavorite} aria-pressed={favorite}>
        <Star size={16} fill={favorite?'currentColor':'none'} aria-hidden="true"/>{favorite?'已收藏':'收藏企业'}
      </button>}>{action}</RecordFooter>
    </>}>
    <div className="biz-detail record-sheet">
      <RecordSection icon={ContactRound} title="联系与拜访">
        <RecordFacts rows={[
          local?['企业电话',phones.length?phones.map(phone=><span key={phone}>{phone}</span>):null]:['联系方式',row.contact],
          ['公共邮箱',local?.email],['企业官网',local?.website],[row.addressLabel,row.address],
          'regional' in row&&row.country!=='cn'&&['省份',provinceOf(row.country,row.regional)],
          !!local?.province&&['名录覆盖地区',[local.province,...listedCities(local)].join(' · ')]
        ]}/>
        {mapEnabled&&<div className="record-actions">
          <Link className="btn" to={mapLink(row.id)}><MapPin size={15}/>查看地图</Link>
          <Link className="btn" to={mapLink(row.id)+'&visit=1'}><Route size={15}/>规划路线</Link>
          <MapNavigation compact id={row.id}/>
        </div>}
      </RecordSection>

      <RecordSection icon={ClipboardList} title="业务与登记">
        <RecordFacts rows={local?[
          ['产品',local.product],['行业分类',local.segments?.map(s=>industryLabels[s]).filter(Boolean).join('、')||row.industry],
          ['统一社会信用代码',local.uscc],['企业税号',local.tax_id],['业务依据',local.evidence_type],
          ['登记情况',registration],sites.length>0&&['名录站点',sites.map(site=>
            <span key={site}>{local.site_types?.[site]&&local.site_types[site]+' · '}{site}</span>)]
        ]:[
          ['跟进状态',stages[followup?.follow_up_stage||'new']],['优先级',priorities[followup?.follow_up_priority||'normal']]
        ]}/>
        {!local&&admin&&<FormalFollowupDetails leadId={row.id} onChanged={onChanged}/>}
      </RecordSection>

      {(cidb||local?.cream)&&<RecordSection icon={BadgeCheck} title="产品认证">
        <RecordFacts rows={[
          cidb&&['CIDB 认证产品',cidb.product],cidb&&['登记地址',cidb.address],
          cidb&&['登记记录',cidb.count+' 项 · 期限内 '+cidb.active+' 项'],
          cidb&&['代表证书',(cidb.pps||'未注明')+' · '+(cidb.expiry?'登记至 '+cidb.expiry:'期限未知')],
          local?.cream&&['CREAM 登记',local.cream.product+' · '+local.cream.status]
        ]}/>
      </RecordSection>}

      <CompanyTrace info={info} country={country.toUpperCase()}/>
      <details className="record-disclosure"><summary>资料来源</summary>
        {'regional' in row?<>{[...new Set([...(row.regional.sources||[row.regional.source]),row.regional.cream?.source,cidb?.source].filter(Boolean))].map(s=><p key={s}>{s}</p>)}
          {Object.entries(row.regional.field_sources||{}).map(([key,link])=><p key={key}>{({phone:'电话',email:'邮箱',uscc:'信用代码',website:'官网',address:'地址'} as Record<string,string>)[key]||'企业资料'} · {link}</p>)}
        </>:row.profile_fields?.map(f=><p key={f.destination_review_id}>{f.address_type?addressNames[f.address_type]:f.field==='business_contact'?'联系方式':'业务类型'} · {f.source_provider} · {new Date(f.observed_at).toLocaleDateString()}</p>)}
      </details>
    </div>
  </Drawer>
}
