import {useEffect,useRef,useState} from 'react'
import {createPortal} from 'react-dom'
import {ArrowUpRight,Building2,Car,MapPin,Navigation,QrCode,Search,X} from 'lucide-react'
import {useConnection} from './connection'
import {controlApi} from './control-client'
import {normalizeFault} from './client'
import type {Country} from './lead-routes'
import {precisionText,purposeLabels,type LocationPurpose} from './enterprise-map'
import {checkedGrid,type DestinationProvider} from './map-qr'
import './map-navigation.css'

type Intent='company'|'address'|'point'|'route'
type Delivery='open'|'qr'
type Site={site:string;purpose:LocationPurpose|null;address_label:string;address:string;precision:string;
  choices:Intent[];verified:boolean;nearby?:boolean;lon?:number;lat?:number}
type Selection={baidu?:boolean;provider:DestinationProvider;available:boolean;can_review:boolean;sites:Site[];token:string;profile:string;
  valid_until:string;country:Country;city:string;name:string}
type Receipt={baidu_url?:string;operation_id:string;provider:DestinationProvider;delivery:Delivery;url:string|null}
type Props={id:string;address?:string;compact?:boolean;preferRoute?:boolean}
const labels={company:'搜企业',address:'搜地址',point:'看坐标',route:'驾车路线'}
const icons={company:Building2,address:Search,point:MapPin,route:Car}
const platformName={baidu:'百度地图',amap:'高德地图',google:'Google Maps'}

function qrPath(grid:boolean[][]){
  return grid.map((row,y)=>row.map((on,x)=>on?'M'+x+' '+y+'h1v1h-1z':'').join('')).join('')
}

function preferred(site:Site):Intent{
  return site.choices.includes('point')&&!site.choices.includes('route')?'point':
    site.choices.includes('route')?'route':site.choices[0]||'company'
}

function PhoneCodes({id,site,options,intent}:{id:string;site:Site;options:Selection;intent:Intent}){
  const [codes,setCodes]=useState<{provider:DestinationProvider;grid:boolean[][]}[]>([])
  const [failed,fail]=useState(false)
  const [revision,retry]=useState(0)
  useEffect(()=>{
    let stale=false
    const operation_id=crypto.randomUUID()
    fail(false)
    void controlApi.execute<Receipt>({operation:'map_handoff',operation_id,id,
      site:site.site,token:options.token,action:intent,delivery:'qr',confirmed:true}).then(async({data})=>{
      if(stale)return
      if(data.operation_id!==operation_id||data.delivery!=='qr'||data.provider!==options.provider||!data.url
        ||Date.parse(options.valid_until)<=Date.now())throw Error('stale')
      const point:[number,number]|undefined=intent==='point'||(intent==='route'&&(site.nearby||site.verified))
        ?[site.lon!,site.lat!]:undefined
      const result=[{provider:data.provider,grid:await checkedGrid(data.provider,data.url,point)}]
      if(options.baidu&&data.provider==='amap'){
        if(!data.baidu_url)throw Error('missing handoff')
        result.push({provider:'baidu',grid:await checkedGrid('baidu',data.baidu_url,point)})
      }
      if(!stale&&Date.parse(options.valid_until)>Date.now())setCodes(result)
    }).catch(()=>{if(!stale)fail(true)})
    return ()=>{stale=true}
  },[id,site,options,intent,revision])
  if(failed)return <div role="alert">未能生成二维码，请检查位置和授权。
    <button className="btn btn--text" onClick={()=>retry(v=>v+1)}>重试</button></div>
  if(!codes.length)return <div role="status">正在本机生成二维码…</div>
  return <div className="map-nav-codes">
    {codes.map(({provider,grid})=><figure key={provider} className="map-nav-code">
      <strong>{platformName[provider]}</strong>
      <svg role="img" aria-label={platformName[provider]+labels[intent]+'二维码 · 已解码核对'} viewBox={'0 0 '+grid.length+' '+grid.length}
        shapeRendering="crispEdges" width={grid.length*Math.max(2,Math.floor(238/grid.length))} xmlns="http://www.w3.org/2000/svg">
        <rect width="100%" height="100%" fill="white"/><path d={qrPath(grid)} fill="#101813"/>
      </svg>
      <figcaption>{intent==='company'||intent==='address'?'扫码搜索，核对地点后点路线':
        provider==='amap'?'扫码后点「路线」':provider==='baidu'?'扫码后点「到这去」':'扫码查看驾车路线'}</figcaption>
    </figure>)}
  </div>
}

function NavigationDialog({id,address,preferRoute,close}:Props&{close:()=>void}){
  const connection=useConnection()
  const [options,show]=useState<Selection>()
  const [index,select]=useState(0)
  const [intent,choose]=useState<Intent>('company')
  const [busy,pending]=useState<Delivery>()
  const [message,note]=useState('')
  const [revision,refresh]=useState(0)
  const [profile,setProfile]=useState<'google'|'manual'|'trial'>('google')
  const [reviewing,review]=useState(false)
  const [error,fail]=useState('')
  const dialog=useRef<HTMLDialogElement>(null)
  const sending=useRef(false)
  useEffect(()=>{
    const element=dialog.current!
    element.showModal()
    return ()=>element.close()
  },[])
  useEffect(()=>{
    let closed=false,expiry:number
    show(undefined);note('');fail('')
    void controlApi.execute<Selection>({operation:'map_destinations',id}).then(({data})=>{
      if(closed)return
      if(!data||!platformName[data.provider])throw Error('provider')
      if(data.available){
        const left=Date.parse(data.valid_until)-Date.now()
        if(!Number.isFinite(left)||left<=0||!Array.isArray(data.sites)||!data.sites.length)throw Error('expired')
        const found=data.sites.findIndex(item=>item.address===address)
        if((preferRoute||address)&&found<0)throw Error('location changed')
        const i=Math.max(0,found)
        select(i);choose(preferred(data.sites[i]))
        expiry=window.setTimeout(()=>{show(undefined);fail('导航授权需要重新核对。')},Math.min(left,86400000))
      }
      show(data)
    }).catch(e=>{if(!closed)fail(normalizeFault(e).status===404?
      '未找到当前可查看的正式企业。请返回线索库刷新。':'未能核对这家企业的当前权限或地址，请刷新。')})
    return ()=>{closed=true;window.clearTimeout(expiry)}
  },[id,address,preferRoute,revision,connection.generation])
  const selected=options?.sites?.[index]
  const platform=options?platformName[options.provider]:'地图'
  const direct=intent==='route'&&selected?.verified&&selected.purpose==='entrance'
  async function requestReview(requested:'baidu'|typeof profile=profile){
    if((requested!=='baidu'&&!options?.can_review)||reviewing||sending.current)return
    sending.current=true;review(true);note('')
    try{
      const {data}=await controlApi.execute<{accepted:boolean}>({operation:'map_link_review',
        operation_id:crypto.randomUUID(),profile:requested})
      if(!data.accepted)throw Error('no permission')
      refresh(r=>r+1)
    }catch{
      note('尚未确认授权。关闭此页后可重新查看，未发送任何企业资料。')
    }finally{review(false);sending.current=false}
  }
  function change(action:Intent){
    choose(action);note('')
  }
  async function openDesktop(){
    const delivery='open'
    if(sending.current||!options?.available||!selected?.choices.includes(intent))return
    sending.current=true;pending(delivery);note('')
    const operation_id=crypto.randomUUID()
    try{
      const {data}=await controlApi.execute<Receipt>({operation:'map_handoff',operation_id,id,
        site:selected.site,token:options.token,action:intent,delivery,confirmed:true})
      if(data.operation_id!==operation_id||data.delivery!==delivery||data.provider!==options.provider)throw Error('ambiguous')
      if(!data.url){
        note('已交给默认浏览器打开。请在地图里核对目的地。')
      }else throw Error('no receipt')
    }catch(e){
      const reason=normalizeFault(e).code
      if(reason==='revision_conflict'||reason==='scope_forbidden'){
        show(undefined);fail('位置或可用范围已变化，请重新核对。')
      }else if(reason==='dev_local_route_write_unavailable'||reason==='review_writes_disabled'){
        note('当前工作区不支持导航操作，请从正常入口重新打开最新版本。')
      }else if(reason==='invalid_map_handoff'||reason==='invalid_input'){
        note('目的地参数未通过核对，未打开浏览器。请重新选择操作或场所。')
      }else if(reason==='browser_unavailable')note('未能打开浏览器，请检查 Windows 默认浏览器设置。')
      else note('未收到打开回执，请先检查浏览器，避免重复打开。')
    }finally{sending.current=false;pending(undefined)}
  }
  const location=selected?.purpose?purposeLabels[selected.purpose]:selected?.address_label
  const textRoute=intent==='route'&&!selected?.verified&&!selected?.nearby
  const market=options?options.country==='cn'?options.city:
    ({sg:'Singapore',my:'Malaysia',vn:'Vietnam',cn:''})[options.country]:''
  const payload=selected&&options?(intent==='company'?[options.name,market].filter(Boolean).join(' · '):
    intent==='address'||textRoute?[selected.address,market].filter(Boolean).join(' · '):
    ('WGS84 · 经度 '+selected.lon?.toFixed(6)+'，纬度 '+selected.lat?.toFixed(6))):''
  return createPortal(<dialog ref={dialog} className="map-nav" aria-label="地图与导航"
    onClick={e=>e.stopPropagation()} onCancel={e=>{e.preventDefault();if(!sending.current)close()}}
    onKeyDown={e=>{if(e.key==='Escape')e.stopPropagation()}}>
    <header><div><Navigation size={18}/>地图与导航</div>
      <button className="icon-btn" disabled={!!busy||reviewing} onClick={close} aria-label="关闭导航"><X size={17}/></button></header>
    <div className="map-nav-body">
      {error?<p role="alert">{error} <button className="btn" onClick={()=>refresh(v=>v+1)}>重新核对</button></p>:
        !options?<p role="status">正在本机核对企业地址…</p>:!options.available?
        <>
          <strong>{platform}单家导航尚未授权</strong>
          <div className="map-nav-notice">打开浏览器或扫码后，外部地图会收到所选企业的公开名称与地区、地址或目的地坐标。请先核对来源许可与平台使用条款。</div>
          {options.can_review&&<>
            <label>使用范围
              <select className="select" aria-label="单家导航使用范围" value={profile} disabled={reviewing}
                onChange={e=>setProfile(e.target.value as typeof profile)}>
                <option value="google">仅海外 · Google Maps</option>
                <option value="manual">高德与 Google Maps · 已具备相应商用许可</option>
                <option value="trial">仅限有使用依据的小样本开发验证</option>
              </select>
            </label>
            <small>负责人须在 Windows 确认。确认不会开通付费服务、购买许可或自动提交企业资料。仅海外范围不开放高德。</small>
            <button className="btn" disabled={reviewing} onClick={()=>void requestReview()}>{reviewing?'等待负责人确认…':'发起负责人审阅'}</button>
          </>}
          {message&&<span role="status">{message}</span>}
        </>:
        selected&&<>
          <div className="map-nav-firm"><strong>{options.name}</strong>
            <span>{options.baidu&&options.provider==='amap'?'高德 · 百度':platform}{options.profile==='trial'?' · 试用验证':''}</span></div>
          {options.sites.length>1&&<label>选择场所
            <select aria-label="选择导航场所" className="select" value={index} disabled={!!busy}
              onChange={e=>{const i=Number(e.target.value);select(i);change(preferred(options.sites[i]))}}>
              {options.sites.map((s,i)=><option value={i} key={s.site}>{s.purpose?purposeLabels[s.purpose]:s.address_label} · {s.address}</option>)}
            </select></label>}
          <div className="map-nav-place">
            <span>{location} · {precisionText[selected.precision]||'未定位'}</span>
            <div>{selected.address}</div>
          </div>
          <div className="map-nav-actions" role="group" aria-label="选择地图操作">
            {selected.choices.map(mode=>{const Icon=icons[mode]
              return <button key={mode} className="map-nav-mode" aria-pressed={intent===mode}
                disabled={!!busy} onClick={()=>change(mode)}><Icon size={16}/>{labels[mode]}</button>})}
          </div>
          {!!selected.choices.length&&<PhoneCodes key={options.token+selected.site+intent} id={id} site={selected} options={options} intent={intent}/>}
          {options.country==='cn'&&!options.baidu&&<button className="btn btn--text" disabled={reviewing}
            onClick={()=>void requestReview('baidu')}>百度地图 · {reviewing?'等待负责人确认':'单独审阅扫码权限'}</button>}
          <div className="map-nav-notice">
            {!selected.choices.length?'地址缺少可安全使用的公开字段。':
              intent==='company'||intent==='address'?'仅按文字搜索。请对照企业名称、地址和入口，确认后再开始导航。':
              selected.nearby?'目的地为道路或建筑附近，出发前请核对实际入口。':
              direct?'已核实车辆入口。手机可预览路线或开始导航。':
              '请核对企业场所及实际出入口。'}
          </div>
          {selected.choices.length>0&&<small>二维码在本机生成。扫码或打开时仅发送目的地，手机路线从手机当前位置出发。
            <br/><b>{payload}</b></small>}
          {message&&<span role="status">{message}</span>}
        </>}
    </div>
    {options?.available&&!!selected?.choices.length&&<footer>
      <span className="map-nav-mobile"><QrCode size={16}/>手机扫码导航</span>
      {options.provider!=='baidu'&&<button className="btn btn--primary" disabled={!!busy||reviewing} onClick={()=>void openDesktop()}>
        {busy==='open'?'打开中…':'电脑打开'+platform}<ArrowUpRight size={16}/></button>}
    </footer>}
  </dialog>,document.body)
}

export function MapNavigation({id,address,compact,preferRoute}:Props){
  const [open,toggle]=useState(false)
  return <>
    <button type="button" className={'btn map-nav-entry '+(compact?'btn--sm':'btn--text')}
      onClick={e=>{e.stopPropagation();toggle(true)}}><Navigation size={15}/>{preferRoute?'手机导航':compact?'扫码导航':'地图与导航'}</button>
    {open&&<NavigationDialog key={id+':'+address} id={id} address={address} preferRoute={preferRoute} close={()=>toggle(false)}/>}
  </>
}
