import {usePageActivity} from '../layouts/page-activity'
import {useEffect,useMemo,useRef,useState} from 'react'
import {Link,useSearchParams} from 'react-router-dom'
import {Building2,ContactRound,Car,ChevronLeft,ChevronRight,MapPin,PanelLeftClose,PanelLeftOpen,RefreshCw,Search,X} from 'lucide-react'
import {PageActions} from '../layouts/PageActions'
import {useCrmRead} from '../crm/client'
import type {Customer} from '../crm/components'
import {visitAddress} from '../crm/visit'
import {Drawer} from '../components/ui/Drawer'
import {RecordHeading,RecordSection,RecordFacts,RecordFooter} from '../components/ui/RecordCard'
import {Tag} from '../components/ui/Tag'
import {ErrorNotice,useConnection} from './connection'
import {api,normalizeFault} from './client'
import {displayRead,dropDisplays} from './display-reads'
import {controlApi} from './control-client'
import {countryLabels,countries,type Country} from './lead-routes'
import {industryLabels} from './BusinessLeads'
import {stages} from './business-profile'
import {locationCoordinates} from './fusion-view'
import type {ApiFault,FusionPage,FollowUpStage} from './contracts'
import type {Coordinates,MapBounds} from './place-map'
import {areaLabel,blankFilters,citiesOf,countryBounds,coverage,detailLink,filterMap,placesFor,precisionText,
  groupAreas,detailStatuses,correctionBounds,type AreaShape,type MapArea,
  purposeLabels,regionOf,statusLabels,topRank,visibleLocations,
  type LocationPurpose,type MapFilters,type MappedLead,type Position} from './enterprise-map'
import type {City} from './map-atlas'
import {useMapBook} from './map-book'
import {useMapAccounts} from './useMapAccounts'
import {accountMatches,companyKey,companyLayers,customerCoverage,defaultLayers,distinctRows,type LayerView} from './company-layers'
import {MapCanvas} from './MapCanvas'
import {MapNavigation} from './MapNavigation'
import {useCompanyMark} from './LeadCustomerPanel'
import {useLeadLinks} from '../crm/useLeadLinks'
import {useDriving,DrivingPanel} from './DrivingPanel'
import './enterprise-map.css'

type Directory={items:MappedLead[];total:number;packs:string[];routing?:string[];crs:string;valid_until:string;local_layers?:boolean;regions?:AreaShape[];provinces?:AreaShape[];cities?:City[]}
const noShapes:AreaShape[]=[]
const noCities:City[]=[]
const areaKey=(s:MapArea)=>s.country+':'+s.label
const accountLink=(country:Country,id:string)=>'/customers/database?country='+country.toUpperCase()+'&customer='+encodeURIComponent(id)
const pageSize=20
const home:MapBounds=[99,1,119.8,25.5]
type Selected={id:string;address?:string;site?:string}
type Editing={company:MappedLead;point?:Position;xy?:Coordinates}
const empty:MappedLead[]=[]
const tags=(obj:Record<string,string>)=>Object.entries(obj).map(([key,title])=><option value={key} key={key}>{title}</option>)

async function existingLocations(){
  const sites=new Map<string,Position[]>()
  let offset=0
  for(;;){
    const {data}:{data:FusionPage}=await api.read<FusionPage>({operation:'lead_fusion',country_code:'SG',mode:'registry_first',limit:100,offset})
    for(const row of data.items){
      if(!row.enterprise_id)continue
      const key=row.enterprise_id
      const found=sites.get(key)??[]
      for(const site of row.locations){
        const xy=locationCoordinates(site)
        if(!xy||!site.attribution||found.some(s=>s.source_id===site.id))continue
        found.push({lon:xy[0],lat:xy[1],crs:'WGS84',address:site.name,source:site.attribution,source_id:site.id,
          precision:site.precision,verified:site.precision==='verified_location',purpose:'business'})
      }
      sites.set(key,found)
    }
    if(data.next_offset===null)return {sites,partial:data.partial}
    if(data.next_offset<=offset)throw Error('Invalid location cursor')
    offset=data.next_offset
  }
}

// Preserve the mounted layers when a rights heartbeat returns the same rows.
// Equality is checked only on a new response, never while panning.
function retain<T>(prior:T|undefined,next:T):T{
  return prior!==undefined&&(prior===next||JSON.stringify(prior)===JSON.stringify(next))?prior:next
}
function useMapDirectory(){
  const activity=usePageActivity()
  const connection=useConnection()
  const [data,set]=useState<Directory>()
  const [fault,fail]=useState<ApiFault|null>(null)
  const [legacy,save]=useState<Awaited<ReturnType<typeof existingLocations>>>()
  const [revision,reload]=useState(0)
  const [loading,wait]=useState(true)
  useEffect(()=>{
    let closed=false
    let timer:number,expiry:number
    const read=async(background=false)=>{
      await activity.ready();if(closed)return
      if(!background)wait(true)
      try{
        const {data:current}=await displayRead(connection.session,'map:directory',
          ()=>controlApi.execute<Directory>({operation:'enterprise_map'}),r=>r.data.local_layers===true&&
            Array.isArray(r.data.items)&&r.data.total===r.data.items.length&&r.data.crs==='WGS84'&&
            new Set(r.data.items.map(row=>row.id)).size===r.data.total)
        if(closed)return
        if(!Array.isArray(current?.items)||current.total!==current.items.length||current.crs!=='WGS84'||
          new Set(current.items.map(r=>r.id)).size!==current.total)throw {code:'invalid_api_response'}
        window.clearTimeout(expiry)
        const left=current.local_layers?Infinity:Date.parse(current.valid_until)-Date.now()
        if(!current.local_layers&&(!Number.isFinite(left)||left<=0))throw {code:'authorization_expired'}
        if(left<86400000)expiry=window.setTimeout(()=>{set(undefined);fail({code:'authorization_expired',status:403,request_id:'',fields:[]})},left)
        set(prior=>!prior||prior===current?current:{...current,
          items:retain(prior.items,current.items),regions:retain(prior.regions,current.regions),
          cities:retain(prior.cities,current.cities),provinces:retain(prior.provinces,current.provinces)})
        fail(null)
        if(connection.session?.countries.includes('SG')){
          const update=(value:Awaited<ReturnType<typeof existingLocations>>)=>{
            if(!closed)save(prev=>prev&&prev.partial===value.partial&&
              (value===prev||JSON.stringify([...prev.sites])===JSON.stringify([...value.sites]))?prev:value)
          }
          void displayRead(connection.session,'map:sites',existingLocations,v=>!v.partial)
            .then(update,()=>update({partial:true,sites:new Map()}))
        }
      }catch(e){
        if(!closed){fail(normalizeFault(e));set(undefined);save(undefined)}
      }finally{
        if(!closed){wait(false);timer=window.setTimeout(()=>void read(true),90000)}
      }
    }
    if(!connection.session||connection.error){set(undefined);save(undefined);fail(connection.error);return}
    void read(!!data)
    return()=>{closed=true;window.clearTimeout(timer);window.clearTimeout(expiry)}
  },[revision,connection.generation,connection.session?.employee_id,connection.session?.display_revision,connection.error])
  const rows=useMemo(()=>!legacy?.sites.size?data?.items??empty:data?.items.map(row=>{
    const linked=row.country==='sg'?legacy?.sites.get(row.enterprise_id):null
    if(!linked?.length)return row
    const manual=row.locations.filter(p=>p.precision.startsWith('manual'))
    return {...row,locations:[...manual,...linked.filter(p=>!manual.some(m=>m.address===p.address)),
      ...row.locations.filter(p=>!p.precision.startsWith('manual'))]}
  })??empty,[data?.items,legacy])
  return {rows,loading,fault,partial:legacy?.partial,refresh:()=>{dropDisplays('map:');reload(r=>r+1)},packs:data?.packs,routing:data?.routing??[],shapes:data?.regions??noShapes,provinces:data?.provinces??noShapes,cities:data?.cities??noCities}
}

function MapCorrection({edit,pick,save,close}:{edit:Editing;pick:()=>void;save:()=>void;close:()=>void}){
  const {company,point,xy}=edit
  const [address,change]=useState(point?.address??company.address)
  const [purpose,choose]=useState<LocationPurpose>(point?.purpose==='production_address'||point?.purpose==='listed'?'contact':
    point?.purpose??(company.addressLabel==='注册地址'?'registered':company.addressLabel==='办公地址'?'office':'contact'))
  const [longitude,setX]=useState(String(xy?.[0]??point?.lon??''))
  const [latitude,setY]=useState(String(xy?.[1]??point?.lat??''))
  const [verified,confirm]=useState(false)
  const [factory,attest]=useState(false)
  const [posting,send]=useState(false)
  const [notice,note]=useState('')
  const [unknown,lock]=useState(false)
  useEffect(()=>{if(xy){setX(xy[0].toFixed(6));setY(xy[1].toFixed(6));confirm(false)}},[xy])
  const lon=Number(longitude),lat=Number(latitude)
  const ok=verified&&address.trim().length>=4&&longitude&&latitude&&lon>0&&lat>0&&
    Number.isFinite(lon)&&Number.isFinite(lat)&&lon<=180&&lat<=90&&(purpose!=='factory_verified'||factory)
  async function submit(){
    if(!ok||posting||unknown)return
    send(true);note('')
    const operation_id=crypto.randomUUID()
    try{
      const {data}=await controlApi.execute<{status:string;operation_id:string;revision:number}>({operation:'map_edit',operation_id,
        body:{action:'save',id:company.id,address_key:company.address_key,revision:company.revision,
          original:point?.precision.startsWith('manual')?point.address:undefined,address:address.trim(),purpose,lon,lat,
          confirmed:verified,crs:'WGS84',factory_evidence:factory}})
      if(data?.status!=='committed'||data.operation_id!==operation_id||data.revision!==company.revision+1)throw Error('unconfirmed')
      save()
    }catch(e){
      const err=normalizeFault(e)
      if(err.code==='invalid_input')note('请核对坐标、所在国家和场所地址。')
      else if(err.code==='revision_conflict'){lock(true);note('此地址或位置已更新。请关闭并刷新后再标注。')}
      else{lock(true);note('保存结果需要核对。请关闭后刷新地图，再查看原企业。')}
    }finally{send(false)}
  }
  return <div className="geo-editor">
    <strong>{company.name}</strong>
    <label>场所地址<input className="input" maxLength={450} value={address} onChange={e=>{change(e.target.value);confirm(false)}}/></label>
    <label>地址用途<select className="select" value={purpose} onChange={e=>{choose(e.target.value as LocationPurpose);confirm(false);attest(false)}}>
      {(['contact','registered','office','business','factory_verified','entrance','approximate'] as const).map(v=><option key={v} value={v}>{purposeLabels[v]}</option>)}
    </select></label>
    <button type="button" className="btn" onClick={pick}>从地图选点</button>
    <div className="geo-xy"><label>经度<input className="input" type="number" step="any" value={longitude} onChange={e=>{setX(e.target.value);confirm(false)}}/></label>
      <label>纬度<input className="input" type="number" step="any" value={latitude} onChange={e=>{setY(e.target.value);confirm(false)}}/></label></div>
    <small>仅保存有权留存的 WGS84 坐标，勿抄录第三方地图结果。相同地址会更新原位置，新增场所请写明楼栋或入口。</small>
    {purpose==='entrance'&&<small>仅标注已由客户或现场核实的车辆入口。确认后可用于导航。</small>}
    {purpose==='factory_verified'&&<label className="geo-check"><input type="checkbox" checked={factory} onChange={e=>attest(e.target.checked)}/>已有该企业在此生产的独立依据</label>}
    <label className="geo-check"><input type="checkbox" checked={verified} onChange={e=>confirm(e.target.checked)}/>已核对企业、地址用途和标注位置</label>
    {notice&&<p role="alert">{notice}</p>}
    <div className="toolbar"><button className="btn" disabled={posting} onClick={close}>取消</button>
      <button className="btn btn--primary" disabled={!ok||posting||unknown} onClick={()=>void submit()}>{posting?'正在保存…':'保存位置'}</button></div>
  </div>
}

export function GlobalEnterpriseMap(){
  const links=useLeadLinks()
  const mark=useCompanyMark(links)
  const crmDirectory=useMapAccounts(links.normal,links.completed)
  const [layers,setLayers]=useState<LayerView>(defaultLayers)
  const [params,setParams]=useSearchParams()
  const target=params.get('focus')
  const visit=params.get('visit')==='1'
  const crm=params.get('crm')
  const site=params.get('site')
  const [destination,setDestination]=useState<{id:string;site:string|null}>()
  const requested=crm||destination?.id
  const account=useCrmRead<Customer>(requested?{operation:'customer',id:requested}:null)
  const hint=account.data?visitAddress(account.data,crm?site:destination?.site):null
  const {rows,loading,fault,refresh,partial,packs,shapes,provinces,routing,cities:cityLabels}=useMapDirectory()
  const coverageShapes=useMemo(()=>[...provinces,...shapes.filter(s=>s.country!=='cn')],[provinces,shapes])
  const directory=useMemo(()=>companyLayers(rows,links.items,crmDirectory.accounts),[rows,links.items,crmDirectory.accounts])
  const classified=!!directory.totals&&!loading&&!fault
  const clients=useMemo(()=>customerCoverage(crmDirectory.accounts??[],directory.rows,coverageShapes),
    [crmDirectory.accounts,directory.rows,coverageShapes])
  const showing=useMemo(()=>directory.rows.filter(row=>!classified?layers.leads&&layers.customers:
    row.customerId?layers.customers:layers.leads),[directory,classified,layers])
  const driver=useDriving(rows,!!hint&&!fault&&!!routing.length)
  const driving=driver.view
  const mapBook=useMapBook()
  const [filters,setFilters]=useState<MapFilters>({...blankFilters})
  const [selection,select]=useState<Selected>()
  const [box,limit]=useState<MapBounds|null>(null)
  const [area,chooseArea]=useState('')
  const [page,paginate]=useState(0)
  const [list,toggle]=useState(true)
  const [details,inspect]=useState(false)
  const [edit,change]=useState<Editing>()
  const [picking,pick]=useState(false)
  const [retrying,retry]=useState(false)
  const [notice,note]=useState('')
  useEffect(()=>{
    if(!crm||loading||account.loading)return
    if(!hint||fault||!routing.length){
      note(!hint?'该客户或基地地址暂不可用。':'本机路线服务暂未就绪，请检查地图工作区。')
    }else{
      setDestination({id:crm,site})
      setFilters({...blankFilters,country:hint.country})
      driveTo()
    }
    setParams({},{replace:true})
  },[crm,site,loading,account.loading,account.data,account.error,fault,routing.length,rows.length])
  useEffect(()=>{
    if(!destination)return
    if(!driving)setDestination(undefined)
    else if(!account.loading&&(!hint||fault||!routing.length)){
      driver.close()
      setDestination(undefined)
      note('拜访地址已不可用，请返回客户档案重新核实。')
    }
  },[destination,driving,account.loading,hint?.address])
  const scroll=useRef<HTMLDivElement>(null)
  const subset=useMemo(()=>rows.filter(r=>r.country===filters.country),[rows,filters.country])
  const states=useMemo(()=>[...new Set(subset.map(regionOf))].sort((a,b)=>a.localeCompare(b,'zh-CN')),[subset])
  const cities=useMemo(()=>[...new Set(subset.filter(r=>!filters.province||regionOf(r)===filters.province).flatMap(citiesOf))]
    .sort((a,b)=>a.localeCompare(b,'zh-CN')),[subset,filters.province])
  const showingRegions=filters.status==='unlocated'
  const filtered=useMemo(()=>filterMap(showing,filters,box),[showing,filters,box])
  // Never turn the still-loading map into a transient list of standalone CRM links.
  const noPoint=useMemo(()=>classified&&layers.customers?directory.unlocated.filter(c=>accountMatches(c,filters,box)):[],
    [classified,layers.customers,directory,filters,box])
  const regional=useMemo(()=>groupAreas(distinctRows(filtered),shapes),[filtered,shapes])
  const shownAreas=useMemo(()=>!showingRegions?null:area?regional.areas.filter(s=>areaKey(s)===area):regional.areas,[regional,showingRegions,area])
  const matches=useMemo(()=>!area||!showingRegions?filtered:area==='unknown'?regional.missing:
    filtered.filter(r=>r.country+':'+areaLabel(r)===area),[filtered,regional,area,showingRegions])
  const pins=useMemo(()=>visibleLocations(matches,box,filters.status),[matches,box,filters.status])
  const entries=useMemo(()=>[...distinctRows(matches),...(!area||area==='unknown'?noPoint:[])],[matches,area,noPoint])
  const statsRows=useMemo(()=>filters.status?filterMap(showing,{...filters,status:''},box):filtered,[showing,filters,box,filtered])
  const totals=useMemo(()=>{
    const result=coverage(distinctRows(statsRows))
    if(classified&&layers.customers)result.unlocated+=directory.unlocated.filter(c=>accountMatches(c,{...filters,status:''},box)).length
    return result
  },[classified,statsRows,directory,layers.customers,filters,box])
  const pendingRegion=regional.missing.length+noPoint.length
  const current=matches.find(r=>r.id===selection?.id)
  const focus=useMemo(()=>pins.find(p=>p.company.id===selection?.id&&(!selection.address||selection.address===p.address)
    &&(!selection.site||p.source_id===selection.site))??null,[pins,selection])
  const pageCount=Math.max(1,Math.ceil(entries.length/pageSize))
  const range=filters.country?countryBounds[filters.country as Country]:home
  const fitKey=JSON.stringify([filters,rows.length,area,!!driving])
  const roadCount=useMemo(()=>new Set(visibleLocations(statsRows,box,'routable').map(p=>companyKey(p.company))).size,[statsRows,box])
  function driveTo(pin?:typeof pins[number]){
    note('');select(undefined);inspect(false);driver.open(pin)
  }
  function visitCompany(row:MappedLead){
    const choices=visibleLocations([row],null,'routable')
    if(choices.length===1){driveTo(choices[0]);return}
    if(choices.length>1){
      select({id:row.id});inspect(true);note('请选择本次拜访的场所。');return
    }
    note('');select(undefined);inspect(false);driver.open(undefined,row)
  }
  useEffect(()=>{
    if(fault||edit&&!loading&&!rows.some(r=>r.id===edit.company.id&&r.address_key===edit.company.address_key)){
      change(undefined);pick(false);inspect(false);select(undefined)
    }
  },[rows,loading,fault,edit])
  function go(n:number){
    paginate(Math.max(0,n));scroll.current?.scrollTo({top:0})
  }
  function selectLayers(next:LayerView){
    if(next.primary!==layers.primary&&!mapBook.visible.coverage)mapBook.show({coverage:true})
    setLayers(next);select(undefined);go(0);inspect(false);chooseArea('');note('')
  }
  function update(next:Partial<MapFilters>){
    setFilters(current=>({...current,...next}));go(0);select(undefined);limit(null);inspect(false);note('');chooseArea('')
  }
  function selectArea(key:string){
    chooseArea(key);select(undefined);inspect(false);go(0);toggle(true)
  }
  function open(r:MappedLead,p?:Position){
    const point=p??pins.find(item=>item.company.id===r.id)
    select({id:r.id,address:point?.address,site:point?.source_id})
    inspect(!point)
    const i=entries.findIndex(x=>'locations' in x&&companyKey(x)===companyKey(r))
    if(i>=0){
      paginate(Math.floor(i/pageSize))
      requestAnimationFrame(()=>scroll.current?.querySelector('[aria-pressed=true]')?.scrollIntoView({block:'nearest'}))
    }
  }
  useEffect(()=>{
    if(target&&!loading&&!fault){
      const row=rows.find(r=>r.id===target)
      if(row){
        setLayers(defaultLayers)
        setFilters({...blankFilters,country:row.country})
        select({id:target});inspect(!placesFor(row).length)
        if(visit&&routing.length)visitCompany(row)
        paginate(Math.floor(rows.filter(r=>r.country===row.country).findIndex(r=>r.id===row.id)/pageSize))
      }else note('当前企业已不在可查看的正式线索范围内。')
      setParams({},{replace:true})
    }
  },[target,visit,loading,fault,rows,routing.length,setParams])
  useEffect(()=>{if(page>=pageCount)go(pageCount-1)},[page,pageCount])
  const editSite=(r:MappedLead,point?:Position)=>{inspect(false);change({company:r,point});note('')}
  async function retryMissing(){
    if(retrying)return
    const operation_id=crypto.randomUUID()
    retry(true);note('')
    try{
      const {data}=await controlApi.execute<{status:string;operation_id:string}>({operation:'map_edit',operation_id,body:{action:'retry'}})
      if(data?.status!=='completed'||data.operation_id!==operation_id)throw Error('not confirmed')
      refresh();note('已在本机复查未定位地址。')
    }catch{note('本次匹配未确认，请刷新结果。')}
    finally{retry(false)}
  }
  return <div className="geo-page" data-live-page="lead-fusion">
    {(!details||!current)&&mark.feedback}
    <PageActions>
      {driving?<button className="btn" onClick={driver.close}>返回企业地图</button>:<>
      <button className="btn" onClick={()=>{note('');refresh();links.refresh();crmDirectory.refresh()}} disabled={loading||retrying||picking}>刷新地图</button>
      <button className="btn" disabled={loading||retrying||!!fault||!rows.length} title="只在本机重新核对未定位的企业地址" onClick={()=>void retryMissing()}>
        <RefreshCw size={15}/>{retrying?'正在核对…':'重新匹配'}</button>
      {!!routing.length&&<button className="btn btn--primary" disabled={loading||retrying||picking||!!edit} onClick={()=>driveTo()}>
        <Car size={16}/>规划路线</button>}
      </>}
    </PageActions>
    {!driving&&<div className="geo-filters" aria-label="企业地图筛选">
      <label><Search size={16}/><input aria-label="企业或地址" placeholder="搜索企业或地址" value={filters.text} maxLength={300} onChange={e=>update({text:e.target.value})}/></label>
      <select value={filters.country} aria-label="国家或地区" onChange={e=>update({country:e.target.value,city:'',province:'',stage:''})}>
        <option value="">全部国家</option>{countries.map(k=><option key={k} value={k}>{countryLabels[k]}</option>)}
      </select>
      {filters.country&&filters.country!=='sg'&&<>
        <select aria-label="省份筛选" value={filters.province} disabled={!filters.country} onChange={e=>update({province:e.target.value,city:''})}>
          <option value="">全部省份</option>{states.map(v=><option key={v}>{v}</option>)}</select>
        <select aria-label="城市筛选" value={filters.city} disabled={!filters.country} onChange={e=>update({city:e.target.value,province:e.target.value&&filters.country==='cn'?'广东省':filters.province})}>
          <option value="">全部城市</option>{cities.map(v=><option key={v}>{v}</option>)}</select>
      </>}
      <select aria-label="业务类型" value={filters.industry} onChange={e=>update({industry:e.target.value})}><option value="">全部行业</option>{tags(industryLabels)}</select>
      <select aria-label="定位状态" value={filters.status} onChange={e=>update({status:e.target.value})}>
        <option value="">定位状态</option>{tags(statusLabels)}
        <optgroup label="精度与场所">{tags(detailStatuses)}</optgroup>
      </select>
      {filters.country==='sg'&&<select aria-label="跟进状态" value={filters.stage} onChange={e=>update({stage:e.target.value})}><option value="">跟进状态</option>{tags(stages)}</select>}
      <button className="btn btn--text" onClick={()=>update({...blankFilters})}>重置</button>
    </div>}
    <ErrorNotice error={fault}/>
    {(links.error||crmDirectory.failed)&&<small role="status">客户归属暂时无法核对。请刷新地图后再查看分层结果。</small>}
    {notice&&<div className="geo-info" role="status">{notice}<button className="btn btn--text" onClick={()=>note('')}>知道了</button></div>}
    {partial&&<small>新加坡已有场所关联暂未完整读取。</small>}
    {packs&&packs.length<3&&<small>部分离线区域包未就绪，缺失区域仍可查阅企业。</small>}
    <div className="geo-work" data-collapsed={!list&&!driving} data-driving={!!driving}>
      {driving?<DrivingPanel book={mapBook} driver={driver} networks={routing} market={filters.country as Country||'cn'} visitAddress={destination?hint?.address:undefined}/>:list&&<aside className="geo-sidebar">
        <div className="geo-head"><span>{layers.leads&&layers.customers?'企业列表':layers.customers?'企业客户':layers.leads?'企业线索':'企业列表'} <small>{loading||fault||!classified?'…':entries.length+' 家'}</small></span>
          <button className="icon-btn" aria-label="收起企业列表" onClick={()=>toggle(false)}><PanelLeftClose size={16}/></button></div>
        <div className="geo-counts" aria-label="按定位状态筛选">
          {(['verified','exact','approx','unlocated'] as const).map(key=>
            <button className="geo-stat" key={key} disabled={!!fault||loading} aria-pressed={filters.status===key}
              title={'筛选'+statusLabels[key]+'的企业'} onClick={()=>{
                update({status:filters.status===key?'':key})
              }}>
              <i className={key}/><span>{statusLabels[key]}</span><b>{loading||fault?'—':totals[key]}</b>
            </button>)}
        </div>
        {!loading&&!fault&&!showingRegions&&<button className="geo-road-filter" aria-pressed={filters.status==='routable'}
          onClick={()=>update({status:filters.status==='routable'?'':'routable'})}>
          <Car size={15}/>道路级及以上 <b>{roadCount} 家</b>{filters.status==='routable'&&<X size={14}/>}</button>}
        {showingRegions&&<label className="geo-region-picker">
          <span>仅区域 {regional.covered} 家 · 区域待核实 {pendingRegion} 家</span>
          <select aria-label="未定位企业区域" className="select" value={area} onChange={e=>selectArea(e.target.value)}>
            <option value="">全部未定位企业 · {regional.covered+pendingRegion} 家</option>
            {regional.areas.map(s=><option key={areaKey(s)} value={areaKey(s)}>{s.label} · {s.count} 家</option>)}
            {!!pendingRegion&&<option value="unknown">区域待核实 · {pendingRegion} 家</option>}
          </select>
        </label>}
        {box&&<button className="geo-scope" onClick={()=>{limit(null);go(0)}}>仅看当前区域 · 清除 <X size={13}/></button>}
        <div ref={scroll} className="geo-rows" tabIndex={0}>
          {entries.slice(page*pageSize,(page+1)*pageSize).map(row=>!('locations' in row)?
            <Link className="geo-company geo-account" key={'account:'+row.id} to={accountLink(row.country,row.id)}>
              <span><i className="customer-symbol"/><strong>{row.name}</strong><small>未定位</small></span>
              <span><ContactRound size={13}/>{countryLabels[row.country]} · {row.address||'查看客户档案'}</span>
            </Link>:
            <button key={row.id} className="geo-company" aria-pressed={!!current&&companyKey(current)===companyKey(row)} onClick={()=>open(row)}>
              <span><i className={row.customerId?'customer-symbol':classified?'lead-symbol':'unknown'}/><strong>{row.customerName||row.name}</strong><small>{
                topRank(row)==='approx'&&row.locations.some(p=>p.road_level==='building')?'建筑附近':
                topRank(row)==='approx'&&row.locations.some(p=>p.road_level==='road')?'道路附近':statusLabels[topRank(row)]}</small></span>
              <span><MapPin size={13}/>{!filters.country&&countryLabels[row.country]+' · '}{row.address}</span>
            </button>)}
          {!entries.length&&<p className="geo-empty">{loading?'正在核对正式企业…':fault?'未能读取位置资料':
            !layers.leads&&!layers.customers?'企业图层已隐藏':!classified?'正在核对客户归属…':'没有匹配的企业'}</p>}
          {(!layers.leads||!layers.customers)&&<button className="btn btn--text btn--sm" onClick={()=>selectLayers(defaultLayers)}>显示全部企业</button>}
        </div>
        <div className="geo-pages">
          <button className="icon-btn" aria-label="上一页" disabled={!page} onClick={()=>go(page-1)}><ChevronLeft size={16}/></button>
          <span>{page+1} / {pageCount}</span>
          <button className="icon-btn" aria-label="下一页" disabled={page+1>=pageCount} onClick={()=>go(page+1)}><ChevronRight size={16}/></button>
        </div>
      </aside>}
      <div className="geo-stage">
        {!list&&!driving&&<button className="geo-reveal" aria-label="展开企业列表" onClick={()=>toggle(true)}><PanelLeftOpen size={16}/> {classified?entries.length+' 家':'企业列表'}</button>}
        <MapCanvas business={{layers,selectLayers,totals:loading||fault?null:directory.totals}} clients={clients}
          cities={cityLabels} book={mapBook} market={filters.country as Country||'cn'}
          onUsePlace={routing.length?(side,stop)=>{note('');select(undefined);inspect(false);driver.openAt(side,stop)}:undefined}
          directory={rows} boundaries={coverageShapes} pins={pins} focus={driving?null:focus} fitKey={fitKey} home={range} picking={picking||!!driving?.choosing}
          pickBounds={picking&&edit&&!edit.point&&!edit.xy?correctionBounds(edit.company,shapes):undefined}
          route={driving} regions={driving?null:shownAreas} onRegion={r=>selectArea(areaKey(r))}
          onShowRegions={()=>{update({status:'unlocated'});toggle(true)}} onLeaveRegions={()=>update({status:''})}
          onSelect={pin=>open(pin.company,pin)} onClose={()=>select(undefined)}
          onArea={b=>{go(0);limit(b);toggle(true);select(undefined)}} onPick={xy=>{if(driving){driver.pick(xy);return}change(e=>e?{...e,xy}:e);pick(false)}}>
          {focus&&<div className="geo-popup">
            <div><strong>{focus.company.customerName||focus.company.name}</strong><button aria-label="关闭地点" className="icon-btn" onClick={()=>select(undefined)}><X size={15}/></button></div>
            <div className="geo-position-line"><small>{purposeLabels[focus.purpose]} · {precisionText[focus.precision]||'位置待核实'}</small>
              <button className="btn btn--text btn--sm" onClick={()=>inspect(true)}>场所详情</button></div>
            {!focus.verified&&focus.matched&&focus.precision!=='address'&&
              <small className="geo-match">{focus.precision==='company_place'?'匹配依据':'匹配地点'} · {focus.matched}
                {focus.supporting_name&&' · '+focus.supporting_name}
                {focus.road_level==='road'&&!!focus.span_m&&' · 路段跨度 '+focus.span_m+' 米'}</small>}
            <p>{focus.address}</p><p>{focus.company.industry}</p><p>{focus.company.contact}</p>
            <div>
              {!!routing.length&&<button className="btn btn--sm" onClick={()=>focus.route_key?driveTo(focus):visitCompany(focus.company)}>去这里</button>}
              <MapNavigation compact id={focus.company.id} address={focus.address}/>
              {focus.company.customerId?
                <Link className="btn btn--primary btn--sm" to={accountLink(focus.company.country,focus.company.customerId)}>客户档案</Link>:
                <Link className="btn btn--primary btn--sm" to={detailLink(focus.company)}>企业详情</Link>}</div>
          </div>}
        </MapCanvas>
        {picking&&<button className="geo-cancel" onClick={()=>pick(false)}>取消选点</button>}
      </div>
    </div>
    {details&&current&&<Drawer open key={current.id} width={562} onClose={()=>inspect(false)}
      title={<RecordHeading icon={Building2} title="企业位置" name={current.name}>
        <span>{countryLabels[current.country]}</span><span>{current.industry}</span>
        {current.freshness==='review'&&<Tag tone="warning">资料待核实</Tag>}
      </RecordHeading>}
      footer={<>{mark.feedback}<RecordFooter secondary={<Link className="btn" to={detailLink(current)}>查看完整企业详情</Link>}>
        {mark.action(current.id,!!current.freshness)}
      </RecordFooter></>}>
      <div className="geo-info-panel record-sheet">
        <RecordSection icon={ContactRound} title="联系与拜访">
          <RecordFacts rows={[
            ['联系方式',current.contact],[current.addressLabel,current.address],
            ['跟进状态',stages[current.stage as FollowUpStage]]
          ]}/>
          {(!placesFor(current).length||!!routing.length&&!visibleLocations([current],null,'routable').length)&&<div className="record-actions">
            {!!routing.length&&!visibleLocations([current],null,'routable').length&&
              <button className="btn" onClick={()=>visitCompany(current)}>去这里</button>}
            {!placesFor(current).length&&<MapNavigation compact id={current.id} address={current.address}/>}
          </div>}
        </RecordSection>
        {!current.locations.length&&<RecordSection icon={MapPin} title="标注场所">
          <p>暂无可确认的位置。可在地图上选点，或输入已核对的场所坐标。</p>
          <div className="record-actions"><button className="btn" onClick={()=>{editSite(current);pick(true)}}>在地图上标注</button>
            <button className="btn" onClick={()=>editSite(current)}>输入坐标</button></div>
        </RecordSection>}
        {placesFor(current).map((p,i)=><div className="geo-site" key={i}>
          <strong>{purposeLabels[p.purpose]} · {precisionText[p.precision]||'来源坐标'}</strong>
          <p>{p.address}</p>
          {p.precision==='company_place'&&<small>地图地点与企业全名和所在区域相符，实际经营或生产用途尚待核实。</small>}
          <small>{p.verified?'已核实':'未经人工核实'} · {p.source}</small>
          <details><summary>定位依据与坐标</summary>
            <p>{p.source_id} · {p.crs} · {p.lon.toFixed(6)}, {p.lat.toFixed(6)}</p>
            {p.matched&&<p>匹配依据 · {p.matched}{p.supporting_name&&' · '+p.supporting_name}{p.span_m?' · 范围跨度 '+p.span_m+' 米':''}</p>}
          </details>
          <div className="record-actions">
            <button className="btn btn--sm" onClick={()=>{inspect(false);open(current,p)}}>定位到此处</button>
            {!!routing.length&&p.route_key&&<button className="btn btn--sm" onClick={()=>driveTo({...p,company:current})}>去这里</button>}
            <MapNavigation compact id={current.id} address={p.address}/>
            <button className="btn btn--text" onClick={()=>editSite(current,p)}>纠正位置</button>
          </div>
        </div>)}
        {!!current.locations.length&&<button className="btn" onClick={()=>editSite(current)}>添加已知场所</button>}
      </div>
    </Drawer>}
    {edit&&<div className="geo-edit-host" hidden={picking}>
      <Drawer open title="标注企业位置" onClose={()=>{pick(false);change(undefined)}}>
        <MapCorrection edit={edit} close={()=>change(undefined)} pick={()=>pick(true)} save={()=>{
          change(undefined);update({status:''});refresh();note('已保存，正在重新读取企业位置。');select({id:edit.company.id});inspect(true)
        }}/>
      </Drawer>
    </div>}
  </div>
}
