import {useEffect,useMemo,useRef,useState} from 'react'
import {ArrowDownUp,ArrowLeft,Building2,Car,LocateFixed,Search,MapPin,Maximize,RefreshCw,X} from 'lucide-react'
import {controlApi} from './control-client'
import {normalizeFault} from './client'
import {countryLabels,countries,type Country} from './lead-routes'
import {WorldSearch} from './WorldSearch'
import {MapNavigation} from './MapNavigation'
import {plain} from './enterprise-map'
import type {MappedLead,Pin} from './enterprise-map'
import type {Coordinates} from './place-map'
import {findPublicPlaces,savedStops,type MapBook} from './map-book'
import {deviceStart,roadStops,findStops,stopFromPin,waypoint,validJourney,journeyTime,journeyLength,
  type RouteView,type Side,type Stop,type Journey} from './driving'
import './driving.css'

const sideLabel={start:'起点',end:'终点'}
const errors:Record<string,string>={
  public_point_missing:'公共地点已失效，请重新搜索并选取。',
  map_public_quota:'今日公共路线额度已用完，可在已覆盖地区使用本机路线。',
  map_online_unavailable:'全球路线暂不可用。请检查网络或尝试本机路线。',
  route_snap_too_far:'附近没有足够近的可行车道路，请放大地图重新选点。',
  route_graph_missing:'这一区域的驾车路网尚未安装。',
  route_graph_unavailable:'暂时无法加载本机路网，请检查本地安装。',
  outside_route_area:'选点超出本机路网范围，请在广东、新加坡、马来西亚或越南重新选点。',
  separate_route_networks:'起终点分属独立路网，请在同一路网内选择。',
  route_unreachable:'没有找到连通的驾车路线，请检查起终点，或在附近可通行的道路上选点。',
  route_endpoints_equal:'起终点重合或过近，请重新选择。',
  route_requires_road:'该位置尚未达到道路级，请直接在地图上选点。',
  revision_conflict:'位置已经更新，请返回企业列表刷新后重新选择。',
  not_found:'当前企业已不可用，请返回企业列表刷新。',
  api_timeout:'本次规划超时。请稍后重新规划。'
}
export function useDriving(rows:MappedLead[],localVisit=false){
  const options=useMemo(()=>roadStops(rows),[rows])
  const unresolved=useMemo(()=>{
    const covered=new Set(options.map(o=>o.pin!.company.id))
    return rows.filter(row=>!covered.has(row.id))
  },[rows,options])
  const [view,set]=useState<RouteView>()
  const [message,note]=useState('')
  const [busy,pending]=useState(false)
  const [locating,locate]=useState(false)
  const [form,resetForm]=useState(0)
  const request=useRef(0)
  useEffect(()=>()=>{++request.current},[])
  function replace(next?:RouteView){
    ++request.current
    locate(false);pending(false);note('');set(next)
  }
  function open(pin?:Pin,resolve?:MappedLead){
    resetForm(n=>n+1)
    replace({end:pin?stopFromPin(pin):undefined,resolve,view:0})
  }
  useEffect(()=>{
    if(!view)return
    const stale=[view.start,view.end].some(stop=>stop?.pin&&!options.some(o=>o.pin?.route_key===stop.pin?.route_key))
    const missing=[view.resolve,view.end?.visit,view.start?.visit].some(c=>c&&!rows.some(row=>row.id===c.id&&row.address_key===c.address_key))
    if(stale||missing||(!rows.length&&!localVisit)){
      replace(rows.length?{view:0}:undefined)
      note('企业或场所已更新，请重新选择起终点。')
    }
  },[options,view,rows,localVisit])
  function resolve(company?:MappedLead){
    replace({start:view?.start,resolve:company,view:0})
  }
  function assign(side:Side,value?:Stop){
    const stop=value&&side==='end'&&view?.resolve?{...value,visit:view.resolve}:value
    replace({start:view?.start,end:view?.end,resolve:side==='end'?undefined:view?.resolve,[side]:stop,view:0})
  }
  function pick(xy:Coordinates){
    if(view?.choosing)assign(view.choosing,{xy,name:'地图选点',detail:xy.map(n=>n.toFixed(6)).join(', ')})
  }
  function preview(side:Side,stop:Stop){
    replace({start:view?.start,end:view?.end,resolve:view?.resolve,preview:{side,stop},view:0})
  }
  async function locateMe(){
    if(!view||busy||locating)return
    const seq=++request.current
    locate(true);note('')
    try{
      const stop=await deviceStart(navigator.geolocation)
      if(seq===request.current)preview('start',stop)
    }catch(e){
      if(seq!==request.current)return
      const code=e instanceof Error?e.message:''
      locate(false)
      note((code==='denied'?'未获得定位权限。':code==='coarse'?'定位范围过大，未设为起点。':
        code==='timeout'?'定位超时。':'设备暂时无法定位。')+'可搜索地点、选择企业或在地图选点。')
    }
  }
  async function plan(global=false){
    if(!view?.start||!view.end||busy)return
    const seq=++request.current
    const {start,end}=view
    pending(true);note('');set({start,end,view:0})
    try{
      let data:Journey
      if(global){
        if(!start.public_id||!end.public_id||start.device||end.device||start.pin||end.pin||start.visit||end.visit)throw Error('private')
        const operation_id=crypto.randomUUID()
        const result=await controlApi.execute<{operation_id:string;journey:Journey}>({
          operation:'map_edit',operation_id,body:{action:'public_route',confirmed:true,start:start.public_id,end:end.public_id}
        })
        if(result.data?.operation_id!==operation_id)throw Error('incomplete')
        data=result.data.journey
      }else{
        data=(await controlApi.execute<Journey>({operation:'map_route',operation_id:crypto.randomUUID(),
          start:waypoint(start),end:waypoint(end)})).data
      }
      if(seq!==request.current)return
      if(!validJourney(data))throw Error('incomplete')
      set({start,end,journey:data,view:1})
    }catch(e){
      if(seq===request.current)note(errors[normalizeFault(e).code]||(global?'公共路线未返回完整结果，请检查所选地点。':'未能取得完整的本机驾车路线，请检查路网和选点后重试。'))
    }finally{
      if(seq===request.current)pending(false)
    }
  }
  function openAt(side:Side,stop:Stop){
    resetForm(n=>n+1)
    replace({[side]:stop,view:0})
  }
  return {openAt,options,unresolved,view,form,busy,message,locating,locateMe,open,pick,assign,plan,preview,resolve,
    cancelLocation:()=>replace(view),
    cancelPreview:()=>replace(view&&{...view,preview:undefined}),
    choose:(side:Side)=>replace(view&&{...view,preview:undefined,choosing:view.choosing===side?undefined:side}),
    show:(step?:number)=>set(v=>v&&({...v,step,choosing:undefined,view:v.view+1})),
    swap:()=>replace({start:view?.end,end:view?.start,view:0}),
    close:()=>replace()}
}
type Driver=ReturnType<typeof useDriving>

type Choice={name:string;detail:string;stop?:Stop;company?:MappedLead}

function StopPicker({side,driver,market,hint,book}:{side:Side;driver:Driver;market:Country;hint?:string;book:MapBook}){
  const title=sideLabel[side]
  const selected=driver.view?.[side]
  const resolving=side==='end'?driver.view?.resolve:undefined
  const [word,search]=useState('')
  const [world,setWorld]=useState(false)
  const [active,focus]=useState(false)
  const [index,highlight]=useState(0)
  const [country,region]=useState(resolving?.country||market)
  const [places,setPlaces]=useState<Stop[]>([])
  const [status,feedback]=useState('')
  const list=useRef<HTMLDivElement>(null)
  const input=useRef<HTMLInputElement>(null)
  const [business,toggle]=useState(side==='end'&&!resolving)
  const needle=word.trim()
  useEffect(()=>{if(!resolving)region(market)},[market,resolving])
  useEffect(()=>{
    if(selected){search('');setPlaces([]);focus(false);feedback('')}
  },[selected])
  useEffect(()=>{
    if(!active||business||selected||needle.length<2)return
    let stale=false
    feedback('正在搜索本机地图…')
    const delay=window.setTimeout(async()=>{
      try{
        const results=await findPublicPlaces(country,needle)
        if(stale)return
        setPlaces(results);feedback(results.length?'':'未找到匹配地点。可搜索附近道路，再选取小区出入口。')
      }catch{
        if(!stale)feedback('本机地点搜索暂不可用，请尝试地图选点。')
      }
    },290)
    return ()=>{stale=true;window.clearTimeout(delay)}
  },[country,needle,active,business,selected])
  function update(value:string){
    if(driver.view?.preview||driver.locating)driver.cancelPreview()
    search(value);highlight(0);focus(true);setPlaces([]);feedback('')
    list.current?.scrollTo(0,0)
  }
  function chooseMode(company:boolean,value=''){
    toggle(company);update(value)
    requestAnimationFrame(()=>input.current?.focus())
  }
  const choices:Choice[]=active&&!selected?(business?[
    ...findStops(driver.options,word).map(stop=>({name:stop.name,detail:countryLabels[stop.pin!.company.country]+' · '+stop.detail,stop})),
    ...(side==='end'?driver.unresolved.filter(row=>plain(row.name+' '+row.address).includes(plain(word)))
      .map(company=>({name:company.name,detail:'待确认地点 · '+company.address,company})):[]),
  ].slice(0,30):[...savedStops(book,needle).slice(0,8),...places].map(stop=>({name:stop.name,detail:stop.detail,stop}))):[]
  const choosing=driver.view?.choosing===side
  function select(choice:Choice){
    if(choice.company)driver.resolve(choice.company)
    else if(choice.stop){
      if(choice.stop.pin)driver.assign(side,choice.stop)
      else driver.preview(side,choice.stop)
    }
    focus(false);highlight(0);input.current?.blur()
    if(choice.stop?.pin)search('')
  }
  return <div className={'drive-field '+side} onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))focus(false)}}>
    {side==='start'&&<div className="drive-methods">
      <button className="drive-method" type="button" disabled={driver.busy} onClick={()=>driver.locating?driver.cancelLocation():void driver.locateMe()}>
        <LocateFixed size={14}/>{driver.locating?'取消定位':'我的位置'}</button>
      <button className="drive-method" type="button" aria-pressed={!choosing&&!selected&&!business} onClick={()=>{if(selected||choosing)driver.assign(side);chooseMode(false)}}>
        <Search size={14}/>搜地点</button>
      <button className="drive-method" type="button" aria-pressed={!choosing&&!selected&&business} onClick={()=>{if(selected||choosing)driver.assign(side);chooseMode(true)}}>
        <Building2 size={14}/>选企业</button>
      <button className="drive-method" type="button" disabled={driver.busy} aria-pressed={choosing} onClick={()=>{focus(false);driver.choose(side)}}>
        <MapPin size={14}/>{choosing?'取消':'选点'}</button>
    </div>}
    {!selected&&!resolving&&!hint&&book.network?.public&&!!book.world&&
      <div className="drive-global">
        <button className="btn btn--text btn--sm" type="button" disabled={driver.busy} aria-expanded={world}
          onClick={()=>{focus(false);setWorld(!world)}}>{world?'收起全球搜索':'全球搜'+title}</button>
        {world&&<WorldSearch title={title} allowed select={stop=>{setWorld(false);driver.preview(side,stop)}}/>}
      </div>}
    {hint&&!resolving&&!selected&&<div className="drive-resolve">
      <strong>拜访地址</strong><small>{hint}</small>
      <button type="button" onClick={()=>chooseMode(false,hint.slice(0,140))}>在本机搜地址</button>
      <button type="button" aria-pressed={choosing} onClick={()=>driver.choose('end')}>{choosing?'取消选点':'地图选点'}</button>
    </div>}
    {resolving&&<div className="drive-resolve"><strong>{resolving.name}</strong>
      <small>{resolving.address}</small>
      <p>尚无可靠坐标。搜索后核对地点，或点右侧图钉选点。仅用于本次路线。</p>
      <button onClick={()=>chooseMode(false,resolving.name)}>搜企业名</button>
      <button onClick={()=>chooseMode(false,resolving.address.slice(0,140))}>搜地址</button>
      <button onClick={()=>driver.resolve()}>换企业</button>
    </div>}
    <div className={'drive-picker '+side}>
      <b>{side==='start'?'起':'终'}</b>
      {selected?<button className="drive-selected" aria-label={'更换'+title+' '+selected.name}
        title={selected.name+' · '+selected.detail} onClick={()=>{driver.assign(side);toggle(side==='end');search('');focus(false);setPlaces([])}}>
        <strong>{selected.visit?.name||selected.name}</strong><small>{selected.visit?'本次选点 · '+selected.name:selected.detail}</small><X size={14}/>
      </button>:<>
        {!business&&<select className="drive-market" aria-label={title+'搜索地区'} value={country} onChange={e=>{
          region(e.target.value as Country);update(word);input.current?.focus()
        }}>{countries.map(k=><option key={k} value={k}>{k==='cn'?'广东':countryLabels[k]}</option>)}</select>}
        <input ref={input} className="drive-input" aria-label={'搜索'+title+(business?'企业':'地点')} placeholder={business?'搜索企业名称或地址':'小区、道路、常用地点'}
          value={word} maxLength={140} autoComplete="off" onFocus={()=>{focus(true);highlight(0)}}
          onClick={()=>focus(true)} onChange={e=>update(e.target.value)}
          onKeyDown={e=>{
            if(e.nativeEvent.isComposing)return
            if(e.key==='Escape'){focus(false);e.stopPropagation()}
            if(!active||!choices.length)return
            if(e.key==='Enter'&&choices[index]){select(choices[index]);e.preventDefault()}
            if(e.key==='ArrowDown'||e.key==='ArrowUp'){
              e.preventDefault()
              const n=(index+(e.key==='ArrowDown'?1:-1)+choices.length)%choices.length
              highlight(n);list.current?.children[n]?.scrollIntoView({block:'nearest'})
            }
          }}/>
      </>}
      {side==='end'&&<button type="button" className="icon-btn" aria-pressed={choosing} title={choosing?'取消地图选点':'地图选终点'}
        aria-label="地图选终点" disabled={driver.busy} onClick={()=>{focus(false);driver.choose(side)}}><MapPin size={17}/></button>}
      {active&&!selected&&(business||needle.length>0||choices.length>0)&&<div className="drive-choices" ref={list} aria-label={title+'匹配结果'}>
        {choices.map((s,i)=><button className="drive-choice" key={i} data-current={i===index} onMouseDown={e=>e.preventDefault()} onClick={()=>select(s)}>
          <strong>{s.name}</strong><small>{s.detail}</small>
        </button>)}
        {!choices.length&&<p role="status">{business?'未找到匹配企业。':needle.length<2?'请至少输入两个字符。':status||'正在搜索…'}</p>}
      </div>}
    </div>
  </div>
}

export function DrivingPanel({driver,networks,market,visitAddress,book}:{book:MapBook;driver:Driver;networks:string[];market:Country;visitAddress?:string}){
  const {view,busy,message}=driver
  if(!view)return null
  const {start,end,journey,choosing,preview}=view
  const visit=end?.visit||view.resolve
  const endPin=end?.pin
  const publicPair=!!(book.world&&book.network?.public&&start?.public_id&&end?.public_id&&
    !start.visit&&!end.visit&&!start.pin&&!end.pin&&!start.device&&!end.device)
  const localPair=!!(start&&end&&[[109.4,20,117.4,25.6],[99.4,.7,119.8,7.65],[101.9,8,109.8,23.6]]
    .some(([w,s,e,n])=>[start,end].every(({xy:[x,y]})=>w<=x&&x<=e&&s<=y&&y<=n)))
  const names:Record<string,string>={guangdong:'广东',malaysia:'马来西亚及新加坡',vietnam:'越南'}
  const near=endPin&&['road','building'].includes(endPin.road_level||'')
  const caution=[start,end].some(s=>s?.pin?.road_level==='road')
  return <aside className="geo-sidebar drive-sidebar" aria-label={publicPair?"全球驾车路线":"本机驾车路线"}>
    <div className="drive-heading"><button className="icon-btn" aria-label="返回企业列表" onClick={driver.close}><ArrowLeft size={17}/></button>
      <strong>驾车路线</strong>
      <button className="btn btn--text btn--sm" onClick={()=>driver.open()}>清除路线</button>
    </div>
    <div className="drive-form">
      <div className="drive-pickers" key={driver.form}>
        <StopPicker side="start" book={book} driver={driver} market={endPin?.company.country||visit?.country||market}/>
        <StopPicker side="end" book={book} key={view.resolve?.id||visitAddress||'companies'} driver={driver} market={market} hint={visitAddress}/>
      </div>
      <button className="icon-btn" disabled={busy||!start&&!end||!!preview||!!view.resolve||driver.locating} title="交换起终点" aria-label="交换起终点" onClick={driver.swap}><ArrowDownUp size={17}/></button>
    </div>
    {driver.locating&&<p className="drive-locate" role="status">正在获取电脑位置。若出现系统提示，请确认定位权限。仅用于本次路线。</p>}
    {preview&&<div className="drive-preview">
      <strong>{preview.stop.name}</strong><small>{preview.stop.detail}</small>
      <div><button className="btn btn--primary btn--sm" onClick={()=>driver.assign(preview.side,preview.stop)}>确认为{sideLabel[preview.side]}</button>
        <button className="btn btn--sm" onClick={()=>driver.choose(preview.side)}>调整位置</button>
        <button className="btn btn--sm" onClick={driver.cancelPreview}>取消</button></div>
    </div>}
    {publicPair&&!choosing&&!preview&&journey?.engine!=='Valhalla Global'&&<div className="drive-global-pair">
      <strong>全球驾车 · 公开地点</strong>
      <p>{start?.name} → {end?.name}</p>
      <small>仅向 Valhalla 公共服务发送以上两点的经纬度。对方可能记录请求。</small>
      <button className="btn btn--primary btn--sm" disabled={busy} onClick={()=>void driver.plan(true)}>确认发送坐标并规划</button>
    </div>}
    {(!publicPair||localPair)&&<div className="drive-submit">
      <button className={publicPair?'btn':'btn btn--primary'} disabled={!start||!end||busy||!!choosing||!!preview||driver.locating} onClick={()=>void driver.plan()}>
        {journey?<RefreshCw size={15}/>:<Car size={16}/>}{busy?'正在规划…':publicPair?'本机规划':journey?'重新规划':'规划路线'}</button>
      {visit&&<MapNavigation compact id={visit.id}/>}
      {endPin&&<MapNavigation compact id={endPin.company.id} address={endPin.address} preferRoute/>}
    </div>}
    {message&&<p className="drive-error" role="alert">{message}</p>}
    {preview?null:journey?<div className="drive-scroll" tabIndex={0}>
      <div className="drive-result">
        <div role="status"><strong>{journeyLength(journey.metres)}</strong><b>约 {journeyTime(journey.seconds)}</b></div>
        <small>{journey.engine==='Valhalla Global'?'全球路线 · Valhalla / FOSSGIS · © OpenStreetMap':'本机路线 · 普通驾车'} · 无实时路况</small>
        <p>{near?'路线到达目的地附近。':caution?'起点为道路附近。':'路线止于可通行道路。'}
          {near||caution?'位置可能有偏差，请核对实际入口。':'请核对实际出入口。'}</p>
        {near&&!!endPin.span_m&&<small>终点{endPin.road_level==='road'?'匹配路段':'场所范围'}跨度约 {journeyLength(endPin.span_m)}</small>}
        <small>标记距行车路线 · 起点 {journey.offsets[0]} 米，终点 {journey.offsets[1]} 米</small>
      </div>
      <div className="drive-instructions"><strong>行驶指引 · {journey.steps.length} 步</strong>
        <button className="btn btn--sm btn--text" onClick={()=>driver.show()}><Maximize size={13}/>全程</button>
      </div>
      {journey.steps.map((s,i)=><button className="drive-step" key={i} aria-pressed={view.step===i} onClick={()=>driver.show(i)}>
        <b>{i+1}</b><span>{s.instruction}
          {!!s.metres&&<small>{journeyLength(s.metres)}{s.roads.length?' · '+s.roads.join(' / '):''}</small>}
        </span>
      </button>)}
    </div>:!message&&<div className="drive-help" role="status">
      <strong>{busy?'正在查找可通行道路':choosing?'请在地图上点选'+sideLabel[choosing]:'选择拜访起点和目的地'}</strong>
      <p>{choosing?'再点一次选点按钮可取消。':'使用全球驾车时，请在起点和终点分别选择公开地标。企业、私人标记和设备位置只用于本机规划。'}</p>
      <small>本机路网 · {networks.map(n=>names[n]).join('、')}</small>
    </div>}
  </aside>
}
