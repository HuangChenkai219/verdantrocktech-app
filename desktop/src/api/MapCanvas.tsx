import {useEffect,useMemo,useRef,useState} from 'react'
import {useForeground} from '../layouts/page-activity'
import {createPortal} from 'react-dom'
import type * as L from 'leaflet'
import license from './leaflet-license'
import 'leaflet/dist/leaflet.css'
import {Crosshair,Maximize,Minus,Plus,ScanSearch} from 'lucide-react'
import vectorLicense from './vector-LICENSE.txt?raw'
import atlasLicense from './world-atlas-LICENSE.txt?raw'
import {displayView} from './display-reads'
import {useConnection} from './connection'
import {installTiles} from './map-tiles'
import {MapTools} from './MapTools'
import {worldLayer} from './world-tiles'
import type {MapBook} from './map-book'
import type {Country} from './lead-routes'
import {boundaries,cityPoints,loadAtlas,type City} from './map-atlas'
import {companyKey,type LayerControls} from './company-layers'
import {mapCoverage,provinceZoom} from './map-coverage'
import type {AreaShape,MappedLead} from './enterprise-map'
import {clusterPins,countryBounds,type Pin,type MapArea} from './enterprise-map'
import type {Coordinates,MapBounds} from './place-map'
import type {RouteView,Side,Stop} from './driving'
import type {ReactNode} from 'react'

type Leaf=typeof import('leaflet')
interface Live{L:Leaf;map:L.Map;tiles:ReturnType<typeof installTiles>;group:L.LayerGroup}
type Props={
  cities:City[]
  business:LayerControls
  clients:ReturnType<typeof mapCoverage>
  book:MapBook
  market:Country
  onUsePlace?:(side:Side,stop:Stop)=>void
  directory:MappedLead[]
  boundaries:AreaShape[]
  pins:Pin[]
  regions:MapArea[]|null
  onRegion:(region:MapArea)=>void
  onShowRegions:()=>void
  onLeaveRegions:()=>void
  focus:Pin|null
  fitKey:string
  home:MapBounds
  picking:boolean
  pickBounds?:MapBounds
  route?:RouteView
  onSelect:(p:Pin)=>void
  onArea:(box:MapBounds)=>void
  onClose:()=>void
  onPick:(p:Coordinates)=>void
  children?:ReactNode
}
function viewport(map:L.Map):MapBounds{
  const b=map.getBounds()
  return [Math.max(-180,b.getWest()),Math.max(-85,b.getSouth()),Math.min(180,b.getEast()),Math.min(85,b.getNorth())]
}
const latLng=([x,y]:Coordinates):L.LatLngTuple=>[y,x]
function fitRoute(map:L.Map,route:RouteView){
  const points=(route.journey?.geometry??[]).map(latLng)
  for(const stop of [route.start,route.end])if(stop)points.push(latLng(stop.xy))
  if(points.length)map.fitBounds(points,{paddingTopLeft:[46,60],paddingBottomRight:[62,54],maxZoom:15,animate:false})
}

function fit(map:L.Map,pins:Pin[],home:MapBounds,regions?:MapArea[]|null){
  if(regions?.length){
    const points:L.LatLngTuple[]=[]
    for(const area of regions)for(const poly of area.shape)for(const [lon,lat] of poly[0])points.push([lat,lon])
    if(points.length){
      map.fitBounds(points,{paddingTopLeft:[34,65],paddingBottomRight:[44,58],animate:false,maxZoom:11})
      return
    }
  }
  if(!pins.length){
    map.fitBounds([[home[1],home[0]],[home[3],home[2]]],{padding:[18,18],animate:false})
    return
  }
  map.fitBounds(pins.map(p=>[p.lat,p.lon]),{paddingTopLeft:[45,65],paddingBottomRight:[55,70],maxZoom:15,animate:false})
}

export function MapCanvas(props:Props){
  const node=useRef<HTMLDivElement>(null)
  const latest=useRef(props)
  latest.current=props
  const [live,ready]=useState<Live>()
  const {session}=useConnection()
  const active=useForeground()
  const view=useMemo(()=>displayView<{
    tiles:Map<string,HTMLCanvasElement>;position?:{key:string;center:L.LatLng;zoom:number}
  }>(session,'map:view',()=>({tiles:new Map()})),[session?.display_revision])
  const lastView=useRef(view)
  lastView.current=view
  const [zoom,setZoom]=useState(0)
  const collection=useMemo(()=>mapCoverage(props.directory),[props.directory])
  const {layers,totals}=props.business
  const customerMode=layers.primary==='customers'
  const previousLayers=useRef(layers)
  const coverage=customerMode?props.clients:collection
  const cities=useMemo(()=>cityPoints(props.cities),[props.cities])
  const outlines=useMemo(()=>boundaries(props.boundaries),[props.boundaries])
  const {visible,world,stopWorld,mode,setMode,startWorld,worldNote}=props.book
  const worldRef=useRef<ReturnType<typeof worldLayer>>()
  const shade=visible.coverage&&(customerMode?!!totals&&layers.customers:layers.leads)&&!props.regions&&!props.picking&&!props.route
  const surface=useMemo(()=>({boundaries:outlines,coverage,shade,cities}),[outlines,coverage,shade,cities])
  const [status,setStatus]=useState('正在加载本机地图…')
  const [popup,setPopup]=useState<HTMLElement>()
  const [coincident,setCoincident]=useState<Pin[]>([])
  const [credit,showCredit]=useState(false)
  useEffect(()=>{
    let closed=false,dispose=()=>{}
    void Promise.all([import('leaflet'),loadAtlas()]).then(([L])=>{
      if(closed||!node.current)return
      const map=L.map(node.current,{zoomControl:false,attributionControl:false,minZoom:2,maxZoom:19,
        trackResize:false,zoomAnimation:true,fadeAnimation:false,markerZoomAnimation:false,zoomSnap:1,
        maxBounds:[[-85,-180],[85,180]],maxBoundsViscosity:.96})
      L.control.scale({imperial:false,maxWidth:95,position:'bottomright'}).addTo(map)
      const group=L.layerGroup().addTo(map)
      const tiles=installTiles(L,map,surface,view.tiles,setStatus)
      const instance={L,map,tiles,group}
      map.on('zoomend',()=>setZoom(map.getZoom()))
      map.on('movestart',()=>setCoincident(items=>items.length?[]:items))
      map.on('click',e=>{
        const state=latest.current
        if(state.picking)state.onPick([e.latlng.lng,e.latlng.lat])
        else{setCoincident([]);state.onClose()}
      })
      const ro=new ResizeObserver(()=>{
        if(node.current?.isConnected&&node.current.clientWidth)map.invalidateSize({pan:true,animate:false})
      })
      ro.observe(node.current)
      ready(instance)
      dispose=()=>{
        const p=latest.current
        if(p.directory.length&&!p.focus&&!p.picking&&!p.route&&!p.regions&&map.getZoom()!=null){
          lastView.current.position={key:p.fitKey,center:map.getCenter(),zoom:map.getZoom()}
        }
        tiles.close();ro.disconnect();map.off();map.remove()
      }
    }).catch(()=>{if(!closed)setStatus('地图组件未能载入。')})
    return ()=>{closed=true;dispose()}
  },[])
  useEffect(()=>{
    if(!live)return
    const p=latest.current,position=view.position
    if(position&&position.key===p.fitKey&&!p.focus&&!p.route&&!p.regions&&!p.picking){
      live.map.setView(position.center,position.zoom,{animate:false})
      view.position=undefined
    }else fit(live.map,p.pins,p.home,p.regions)
  },[live,props.fitKey])
  useEffect(()=>{
    const previous=previousLayers.current
    previousLayers.current=layers
    if(!live||layers===previous||!active||props.route||props.regions)return
    const map=live.map
    // Fit known countries even when some customers have no usable point.
    // Bounds are for framing only, never used as customer coordinates.
    const frame:L.LatLngTuple[]=props.pins.map(p=>[p.lat,p.lon])
    if(customerMode&&layers.customers&&!layers.leads){
      for(const cc of props.clients.countries){
        const [w,s,e,n]=cc==='cn'?[73.4,18,135,54]:countryBounds[cc]
        frame.push([s,w],[n,e])
      }
    }
    if(frame.length){
      const size=map.getSize()
      map.fitBounds(frame,{animate:false,maxZoom:9,
        paddingTopLeft:[36,58],paddingBottomRight:[size.x>620?344:46,size.x>620?58:Math.round(size.y*.5)]})
    }
  },[live,layers,active,props.pins,props.route,props.regions])
  useEffect(()=>{
    if(live?.tiles.setSurface(surface))worldRef.current?.redraw()
  },[live,surface])
  useEffect(()=>{
    if(!live||!world)return
    live.tiles.setWorld(true)
    const layer=worldLayer(live.L,live.map,world,live.tiles.paintBase,setMode)
    worldRef.current=layer
    return ()=>{layer.close();worldRef.current=undefined
      if(live.map.getContainer().isConnected)live.tiles.setWorld(false)}
  },[live,world,setMode])
  useEffect(()=>{
    if(!live||!active)return
    const frame=requestAnimationFrame(()=>{
      if(node.current?.isConnected){
        live.map.invalidateSize({pan:true,animate:false})
        worldRef.current?.resume()
      }
    })
    return ()=>cancelAnimationFrame(frame)
  },[active,live])
  useEffect(()=>{live?.tiles.retry()},[live,props.directory])
  useEffect(()=>{
    if(!live||!props.picking||!props.pickBounds)return
    fit(live.map,[],props.pickBounds)
  },[live,props.picking,props.pickBounds?.join(',')])
  const pool=useRef(new Map<string,L.Marker>())
  const route=props.route
  useEffect(()=>{
    if(!live||!route)return
    const {map,L}=live
    const layer=L.layerGroup().addTo(map)
    const {start,end,journey,step,preview}=route
    if(preview){
      const point=latLng(preview.stop.xy)
      map.setView(point,16,{animate:false})
      L.circleMarker(point,{radius:15,color:'#1267c9',weight:1,fillOpacity:.12,interactive:false}).addTo(layer)
      L.circleMarker(point,{radius:7,color:'#fff',weight:3,fillColor:'#1267c9',fillOpacity:1,interactive:false}).addTo(layer)
      return ()=>{layer.remove()}
    }
    if(journey){
      const track=journey.geometry.map(latLng)
      const line={interactive:false,smoothFactor:0}
      L.polyline(track,{...line,weight:9,color:'#fff',opacity:.95}).addTo(layer)
      L.polyline(track,{...line,weight:5.5,color:'#1465d9',opacity:1}).addTo(layer)
      if(step!==undefined){
        const s=journey.steps[step]
        L.polyline(track.slice(s.from_index,s.to_index+1),{...line,color:'#06418e',weight:7}).addTo(layer)
        L.circleMarker(track[s.from_index],{radius:7,weight:3,color:'#fff',fillColor:'#095ac5',fillOpacity:1,interactive:false}).addTo(layer)
        map.setView(track[s.from_index],16,{animate:false})
      }else fitRoute(map,route)
    }else if(!route.choosing&&(start||end))fitRoute(map,route)
    for(const [stop,side] of [[start,'start'],[end,'end']] as const){
      if(!stop)continue
      const caption=side==='start'?'起':'终'
      L.marker(latLng(stop.xy),{interactive:false,keyboard:false,title:caption+'点 · '+stop.name,
        icon:L.divIcon({className:'drive-marker '+side,iconSize:[28,28],iconAnchor:[14,14],html:caption})}).addTo(layer)
    }
    return ()=>{layer.remove()}
  },[live,route?.start,route?.end,route?.journey,route?.step,route?.view,route?.preview])
  useEffect(()=>{
    if(!live)return
    const {group,map,L}=live
    if(props.picking||route||props.regions){group.clearLayers();pool.current.clear()}
    if(props.picking||route)return
    if(props.regions){
      const occupied:L.Point[]=[]
      for(const area of props.regions){
        const rings=area.shape.map(poly=>poly.map(ring=>ring.map(([x,y]):L.LatLngTuple=>[y,x])))
        const shape=L.polygon(rings,{weight:1.25,color:'#207665',fillColor:'#329c83',
          fillOpacity:.16+Math.min(.34,area.count/110),bubblingMouseEvents:false}).addTo(group)
        const label=document.createElement('span')
        label.textContent=area.label+' · '+area.count+' 家'
        const center=map.latLngToContainerPoint(shape.getCenter())
        const permanent=!occupied.some(pt=>Math.abs(center.x-pt.x)<108&&Math.abs(center.y-pt.y)<34)
        if(permanent)occupied.push(center)
        shape.bindTooltip(label,{permanent,direction:'center',className:'geo-area-caption',opacity:1})
        shape.on('mouseover',()=>shape.setStyle({weight:2.6,fillOpacity:.53}))
        shape.on('mouseout',()=>shape.setStyle({weight:1.25,fillOpacity:.16+Math.min(.34,area.count/110)}))
        shape.on('click',()=>latest.current.onRegion(area))
      }
      return ()=>{group.clearLayers()}
    }
    // World pixels have a stable origin. Panning must not regroup companies
    // or destroy focused markers. Only a zoom or a new result set changes them.
    const clusters=clusterPins(props.pins,p=>{const {x,y}=map.project([p.lat,p.lon]);return [x,y]})
    const markers=new Map<string,L.Marker>()
    for(const groupPins of clusters){
      const items=groupPins.items
      const current=items.find(p=>p.company.id===props.focus?.company.id&&p.address===props.focus.address)
      const first=current||items[0],many=items.length>1
      const count=new Set(items.map(p=>companyKey(p.company))).size
      const customers=new Set(items.map(p=>p.company.customerId).filter(Boolean)).size
      const color=customers===count?'client':customers?'mixed':'prospect'
      const kind=customers===count?'企业客户':customers?'线索与客户':totals?'企业线索':'企业'
      const size=many?count>=100?42:35:current?24:17
      const text=many?(count===1?items.length+' 个场所':count+' 家企业'+(customers?' · '+customers+' 家客户':'')):
        first.company.customerName||first.company.name
      // Customer membership may arrive after the coordinates. Update the
      // existing marker in place instead of replacing its DOM and keyboard focus.
      const key=JSON.stringify([first.company.id,first.lat,first.lon,first.source_id,first.address])
      const css='geo-marker '+color+(many?' group':'')+(current?' chosen':'')
      const html=many?String(count===1?items.length:count):''
      const icon=L.divIcon({className:css,iconSize:[size,size],html})
      const marker=pool.current.get(key)??L.marker([first.lat,first.lon],{icon,
        keyboard:true,title:text,alt:text,riseOnHover:true})
      markers.set(key,marker)
      marker.options.icon=icon;marker.options.title=text;marker.options.alt=text
      const describe=()=>{
        const element=marker.getElement()
        if(!element)return
        element.setAttribute('aria-label','查看'+kind+' '+text)
        element.title=text
        for(const name of ['client','mixed','prospect','group','chosen'])element.classList.toggle(name,css.split(' ').includes(name))
        if(element.textContent!==html)element.textContent=html
        element.style.width=element.style.height=size+'px'
        element.style.marginLeft=element.style.marginTop=(-size/2)+'px'
      }
      marker.off('click');marker.off('add');marker.on('add',describe)
      describe()
      marker.on('click',()=>{
        if(!many){latest.current.onSelect(first);return}
        const b=L.latLngBounds(items.map(p=>[p.lat,p.lon]))
        const zoom=map.getZoom()
        if(!b.getSouthWest().equals(b.getNorthEast())&&zoom<map.getMaxZoom()){
          const target=map.getBoundsZoom(b,false,L.point(110,110))
          map.setView(b.getCenter(),Math.min(19,Math.max(zoom+1,target)),{animate:false})
        }else setCoincident(items)
      })
    }
    for(const [key,marker] of pool.current)if(!markers.has(key))group.removeLayer(marker)
    pool.current=markers
    const sync=()=>{
      const visible=map.getBounds().pad(.65)
      for(const marker of markers.values()){
        if(visible.contains(marker.getLatLng())){
          if(!group.hasLayer(marker))group.addLayer(marker)
        }else if(group.hasLayer(marker))group.removeLayer(marker)
      }
    }
    sync()
    map.on('moveend',sync)
    return ()=>{map.off('moveend',sync)}
  },[live,zoom,props.pins,props.focus,props.picking,props.regions,!!route,!!totals])
  useEffect(()=>setCoincident([]),[props.pins])
  useEffect(()=>{
    if(!live||!props.focus||props.picking){setPopup(undefined);return}
    const {map,L}=live,point=props.focus
    const target=document.createElement('div')
    const coords:L.LatLngTuple=[point.lat,point.lon]
    map.setView(coords,Math.max(map.getZoom(),point.precision==='street'?14:15),{animate:false})
    const box=L.popup({closeButton:false,autoPan:false,className:'geo-bubble',maxWidth:320,minWidth:272,
      offset:[0,-10],closeOnClick:false}).setLatLng(coords).setContent(target).openOn(map)
    setPopup(target)
    const request=window.requestAnimationFrame(()=>{
      if(!map.hasLayer(box))return
      box.update()
      const height=target.getBoundingClientRect().height
      map.panBy([0,-Math.min(map.getSize().y*.35,height/2+25)],{animate:false})
    })
    return ()=>{window.cancelAnimationFrame(request);box.remove()}
  },[live,props.focus?.company.id,props.focus?.address,props.focus?.lon,props.focus?.lat,props.picking])
  return <div className={'geo-map'+(props.picking?' picking':'')}>
    <div ref={node} role="region" aria-label="企业位置地图" className="geo-container"/>
    <MapTools business={props.business} cities={props.cities} live={live} book={props.book} market={props.market} closePin={props.onClose} route={props.onUsePlace}
      blocked={!!route||props.picking||!!popup||!!props.regions}/>
    {!route&&!props.picking&&!popup&&<div className="geo-search-area">
      {props.regions?<button className="geo-area-toggle" onClick={props.onLeaveRegions}>返回企业点位</button>:
        <><button className="geo-area-toggle" disabled={!live}
          onClick={()=>live&&props.onArea(viewport(live.map))}><ScanSearch size={16}/>搜索此区域</button>
          <button className="geo-area-toggle" onClick={props.onShowRegions}>未定位分布</button></>}
    </div>}
    {props.picking&&<div className="geo-prompt"><Crosshair size={16}/>{route?'在地图上选择'+(route.choosing==='start'?'起点':'终点'):'在地图上点击实际位置'}</div>}
    <div className="geo-tools">
      <button type="button" className="geo-tool" title={route?'查看全程':'适配全部筛选结果'} aria-label={route?'适配驾车路线':'适配企业分布'} onClick={()=>{if(live){
        if(route?.preview)live.map.setView(latLng(route.preview.stop.xy),16,{animate:false})
        else if(route&&(route.start||route.end))fitRoute(live.map,route)
        else{props.onClose();fit(live.map,props.pins,props.home,props.regions)}
      }}}><Maximize size={17}/></button>
      <button type="button" className="geo-tool" aria-label="放大地图" onClick={()=>live?.map.zoomIn()}><Plus size={19}/></button>
      <button type="button" className="geo-tool" aria-label="缩小地图" onClick={()=>live?.map.zoomOut()}><Minus size={19}/></button>
    </div>
    {popup&&props.focus&&!props.picking&&createPortal(props.children,popup)}
    {!route&&coincident.length>0&&<div className="geo-shared">
      <strong>同一位置 · {coincident.length} 个场所</strong>
      {coincident.map((p,i)=><button className="geo-choice" key={i} onClick={()=>{setCoincident([]);props.onSelect(p)}}>{p.company.name}<small>{p.address}</small></button>)}
      <button className="btn btn--sm" onClick={()=>setCoincident([])}>关闭</button>
    </div>}
    {world&&<button className="book-online" onClick={()=>mode==='partial'||mode==='unavailable'?void startWorld():stopWorld()}>
      {mode==='partial'?'部分区域离线 · 重试':mode==='unavailable'?'离线备用 · 重试':mode==='loading'?'在线加载中 · 切换离线':'全球在线 · 切换离线'}
    </button>}
    {worldNote&&<button className="book-online" onClick={()=>void startWorld()}>{worldNote}</button>}
    {status&&!world&&!worldNote&&<p role="status" className="geo-loading">{status}</p>}
    <div className="geo-legend">{route?<span>{route.journey?'驾车路线 · Valhalla · 无实时路况':'驾车路线规划'}</span>:props.regions?<span>区域内的未定位企业 · 不代表企业地址</span>:<>
      {shade&&<span className={'geo-scope'+(customerMode?' client':'')}>{customerMode?
        (zoom>=provinceZoom&&!(coverage.countries.size===1&&coverage.countries.has('sg'))?'客户所在地区':'客户所在国家'):
        (zoom>=provinceZoom?'已采集或配置的省州':'已配置国家')}</span>}
      {layers.leads&&<span><i className="lead-symbol"/>{totals?'企业线索':'企业'}</span>}
      {layers.customers&&totals&&<span><i className="customer-symbol"/>企业客户</span>}
      {!layers.customers&&!layers.leads&&<span>企业图层已隐藏</span>}</>}</div>
    <button className="geo-attribution" onClick={()=>showCredit(!credit)}>{world?'OpenFreeMap © OpenMapTiles · Data from OpenStreetMap · GeoNames · Natural Earth':'© OpenStreetMap contributors · GeoNames · Natural Earth'}</button>
    {credit&&<div className="geo-credit">
      <strong>{world?'全球在线底图':'离线地图'} · WGS84</strong>
      {world&&<p>openfreemap.org · © openmaptiles.org · openstreetmap.org/copyright。在线图块仅供显示。公共地点查询和路线需另行确认。</p>}
      <p>全球地点由 Photon 提供，在线驾车路线使用 FOSSGIS 的 Valhalla 服务。地图纠错入口 www.openstreetmap.org/fixthemap 。</p>
      <p>道路、区划及地点 © OpenStreetMap contributors · Geofabrik · ODbL 1.0 · openstreetmap.org/copyright</p>
      <p>地名 © GeoNames · CC BY 4.0 · geonames.org<br/>海岸线与行政区 Natural Earth · 公共领域 · world-atlas</p>
      <p>绿色表示采集范围，蓝色表示客户所在区域。放大后按省、州和直辖市显示，新加坡按国家显示。区域着色不代表企业位置。</p>
      <p>边界经过简化，仅供内部访前参考。无实时路况，请以现场通行规定为准。</p>
      <details><summary>向量地图组件许可</summary><pre>{vectorLicense}</pre></details>
      <details><summary>world-atlas 许可</summary><pre>{atlasLicense}</pre></details>
      <details><summary>Leaflet 许可</summary><pre>{license}</pre></details>
      <button className="btn btn--sm" onClick={()=>showCredit(false)}>关闭</button>
    </div>}
  </div>
}
