import {useEffect,useRef,useState} from 'react'
import {createPortal} from 'react-dom'
import type * as L from 'leaflet'
import license from './leaflet-license'
import 'leaflet/dist/leaflet.css'
import {Crosshair,Maximize,Minus,Plus,ScanSearch} from 'lucide-react'
import {controlApi} from './control-client'
import {clusterPins,siteRank,type Pin,type MapArea} from './enterprise-map'
import type {Coordinates,MapBounds} from './place-map'
import type {RouteView} from './driving'
import type {ReactNode} from 'react'

type Scene={land:Coordinates[][][];roads:[number,string,Coordinates[]][];labels:[string,number,number,number][];packs:string[];outlines?:[number,Coordinates[]][]}
type Leaf=typeof import('leaflet')
interface Live{L:Leaf;map:L.Map;canvas:HTMLCanvasElement;group:L.LayerGroup}
type Props={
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
function paint(live:Live,scene:Scene){
  const {map,canvas,L}=live
  const size=map.getSize()
  const ratio=Math.min(2,window.devicePixelRatio||1)
  canvas.width=Math.round(size.x*ratio);canvas.height=Math.round(size.y*ratio)
  canvas.style.width=size.x+'px';canvas.style.height=size.y+'px'
  L.DomUtil.setPosition(canvas,map.containerPointToLayerPoint([0,0]))
  const ctx=canvas.getContext('2d')!
  ctx.scale(ratio,ratio)
  ctx.fillStyle='#c3e1ef'
  ctx.fillRect(0,0,size.x,size.y)
  const project=([lon,lat]:Coordinates)=>map.latLngToContainerPoint([lat,lon])
  function path(points:Coordinates[]){
    for(let i=0;i<points.length;i++){
      const p=project(points[i])
      if(i)ctx.lineTo(p.x,p.y)
      else ctx.moveTo(p.x,p.y)
    }
  }
  ctx.fillStyle='#f3f2ed'
  for(const poly of scene.land){
    ctx.beginPath()
    for(const ring of poly){path(ring);ctx.closePath()}
    ctx.fill('evenodd')
  }
  const zoom=map.getZoom()
  ctx.lineCap='round';ctx.lineJoin='round'
  ctx.save()
  for(const major of [false,true]){
    ctx.beginPath()
    for(const [level,points] of scene.outlines??[])if((level<=5)===major)path(points)
    ctx.setLineDash(major?[6,4]:[3,4])
    ctx.lineWidth=major?1.45:1
    ctx.strokeStyle=major?'rgba(87,111,143,.64)':'rgba(107,124,146,.53)'
    ctx.stroke()
  }
  ctx.restore()
  for(let rank=7;rank>=0;rank--){
    ctx.beginPath()
    for(const [order,,points] of scene.roads)if(order===rank)path(points)
    const width=(zoom>=17?11:zoom>=15?7:zoom>=13?4:zoom>=10?1.8:zoom>=8?1.1:.65)*
      (rank<=1?1.65:rank<=3?1.25:rank>=7?.55:rank>=5?.8:1)
    ctx.strokeStyle=rank<3?'#cfaa68':rank<6?'#c8c8bf':'#d2d4d0'
    ctx.lineWidth=width+(zoom>=13?1.8:.55)
    ctx.stroke()
    ctx.strokeStyle=rank<2?'#f4b75e':rank<4?'#ffe3a4':'#fff'
    ctx.lineWidth=width;ctx.stroke()
  }
  const rects:number[][]=[]
  live.group.eachLayer(layer=>{
    if(!(layer instanceof L.Marker))return
    const p=map.latLngToContainerPoint(layer.getLatLng())
    const radius=(layer.getElement()?.offsetWidth||30)/2+3
    rects.push([p.x-radius,p.y-radius,p.x+radius,p.y+radius])
  })
  ctx.textAlign='center';ctx.textBaseline='middle'
  function label(title:string,x:number,y:number,level:number,angle=0){
    if(!title||x<8||y<9||x>size.x-8||y>size.y-12||title.length>36)return
    if(zoom<9.5&&level>=2||zoom<10.5&&level>=4)return
    const font=level<0?14:level===0?(zoom>=10?15:13):level>=10&&zoom>=15?13:level<=3||level>=10?12:11
    ctx.font=(level<=0?'600 ':'400 ')+font+'px "Microsoft YaHei", sans-serif'
    const pad=level<0?5:zoom<10?12:level<3?9:6
    const half=ctx.measureText(title).width/2+pad
    const w=half*Math.abs(Math.cos(angle))+font*Math.abs(Math.sin(angle))
    const h=font*Math.abs(Math.cos(angle))+half*Math.abs(Math.sin(angle))
    if(x<w-pad||x>size.x-w+pad||y<h||y>size.y-h)return
    if(rects.some(([l,t,r,b])=>l<x+w&&r>x-w&&t<y+h&&b>y-h))return
    rects.push([x-w,y-h,x+w,y+h])
    ctx.save();ctx.translate(x,y);ctx.rotate(angle)
    ctx.strokeStyle='rgba(255,255,255,.95)';ctx.lineWidth=3.2
    ctx.strokeText(title,0,0)
    ctx.fillStyle=level<0?'#294e48':level<3?'#39474b':level<10?'#5f6c72':'#39494f'
    ctx.fillText(title,0,0);ctx.restore()
    return true
  }
  const seen=new Set<string>()
  // General geographic labels only. They are never included in the pin layer or bounds.
  if(zoom<7.5){
    for(const [title,lon,lat] of [['广东省',114.7,24.3],['越南',107.5,16],['马来西亚',113.7,3.45],['新加坡',103.84,1.32]] as const){
      const p=project([lon,lat])
      for(const [dx,dy] of [[0,0],[0,-25],[0,27],[48,0],[-48,0],[52,-19],[0,44],[0,-48]]){
        if(label(title,p.x+dx,p.y+dy,-1))break
      }
      seen.add(title)
    }
  }
  for(const [name,rank,lon,lat] of scene.labels.sort((a,b)=>a[1]-b[1])){
    if(seen.has(name)||zoom<6.5&&(!/[市]$/.test(name)||name.length>6))continue
    const p=project([lon,lat])
    if(p.x<0||p.x>size.x||p.y<0||p.y>size.y)continue
    if(label(name,p.x,p.y,rank))seen.add(name)
  }
  if(zoom>=11)for(const [rank,name,points] of scene.roads){
    if(!name||seen.has(name)||rank>3&&zoom<13||rank>5&&zoom<14)continue
    // Pick a visible, nearly straight section. A way may start and end off-screen.
    let best=0,x=0,y=0,angle=0
    let a=project(points[0])
    for(let i=1;i<points.length;i++){
      const b=project(points[i]),dx=b.x-a.x,dy=b.y-a.y
      const length=Math.hypot(dx,dy)
      if(length>best){
        const t=Math.max(.08,Math.min(.92,((size.x/2-a.x)*dx+(size.y/2-a.y)*dy)/(length*length)))
        const cx=a.x+t*dx,cy=a.y+t*dy
        if(cx>10&&cx<size.x-10&&cy>12&&cy<size.y-12){
          x=cx;y=cy;best=length
          angle=dx===0?-Math.PI/2:Math.atan(dy/dx)
        }
      }
      a=b
    }
    if(best>5&&label(name,x,y,10,angle))seen.add(name)
  }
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
  const [version,tick]=useState(0)
  const [status,setStatus]=useState('正在加载本机地图…')
  const [popup,setPopup]=useState<HTMLElement>()
  const [coincident,setCoincident]=useState<Pin[]>([])
  const [credit,showCredit]=useState(false)
  useEffect(()=>{
    let closed=false,dispose=()=>{}
    void import('leaflet').then(L=>{
      if(closed||!node.current)return
      const map=L.map(node.current,{zoomControl:false,attributionControl:false,minZoom:4,maxZoom:19,
        zoomAnimation:false,fadeAnimation:false,markerZoomAnimation:false,zoomSnap:.5,
        maxBounds:[[ -7,84],[35,133]],maxBoundsViscosity:.95})
      const canvas=L.DomUtil.create('canvas','geo-surface',map.getPanes().overlayPane)
      const group=L.layerGroup().addTo(map)
      const instance={L,map,canvas,group}
      let generation=0,timer:number|undefined,scene:Scene|undefined
      function move(){
        if(closed)return
        const seq=++generation
        setCoincident([])
        tick(n=>n+1)
        if(scene)paint(instance,scene)
        if(timer)window.clearTimeout(timer)
        timer=window.setTimeout(async()=>{
          const b=map.getBounds().pad(.14)
          const bbox:MapBounds=[Math.max(78,b.getWest()),Math.max(-13,b.getSouth()),Math.min(140,b.getEast()),Math.min(40,b.getNorth())]
          try{
            const {data}=await controlApi.execute<Scene>({operation:'map_layer',bbox,zoom:Math.round(map.getZoom())})
            if(closed||seq!==generation)return
            if(!data||!Array.isArray(data.roads)||!Array.isArray(data.land)||!Array.isArray(data.labels))throw Error('shape')
            scene=data
            paint(instance,data)
            setStatus(data.packs.length?'':'此范围未装配详细道路')
          }catch{
            if(closed||seq!==generation)return
            scene=undefined
            canvas.width=0
            setStatus('本机底图暂不可用，请核对地图授权或刷新。')
          }
        },120)
      }
      map.on('moveend',move)
      map.on('click',e=>{
        const state=latest.current
        if(state.picking)state.onPick([e.latlng.lng,e.latlng.lat])
        else{setCoincident([]);state.onClose()}
      })
      const ro=new ResizeObserver(()=>map.invalidateSize({pan:false,animate:false}))
      ro.observe(node.current)
      ready(instance)
      dispose=()=>{window.clearTimeout(timer);ro.disconnect();map.off();map.remove()}
    }).catch(()=>{if(!closed)setStatus('地图组件未能载入。')})
    return ()=>{closed=true;dispose()}
  },[])
  useEffect(()=>{
    if(!live)return
    fit(live.map,latest.current.pins,latest.current.home,latest.current.regions)
  },[live,props.fitKey])
  useEffect(()=>{
    if(!live||!props.picking||!props.pickBounds)return
    fit(live.map,[],props.pickBounds)
  },[live,props.picking,props.pickBounds?.join(',')])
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
    }else if(start||end)fitRoute(map,route)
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
    group.clearLayers()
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
    const box=map.getBounds().pad(.08)
    const shown=props.pins.filter(p=>box.contains([p.lat,p.lon]))
    const clusters=clusterPins(shown,p=>{const {x,y}=map.latLngToContainerPoint([p.lat,p.lon]);return [x,y]})
    for(const groupPins of clusters){
      const items=groupPins.items
      const current=items.find(p=>p.company.id===props.focus?.company.id&&p.address===props.focus.address)
      const first=current||items[0],many=items.length>1
      const count=new Set(items.map(p=>p.company.id)).size
      const size=many?count>=100?42:35:current?24:17
      const text=many?(count===1?items.length+' 个场所':count+' 家企业'):first.company.name
      const marker=L.marker([first.lat,first.lon],{
        icon:L.divIcon({className:'geo-marker '+(many?'group':siteRank(first))+(current?' chosen':''),
          iconSize:[size,size],html:many?String(count===1?items.length:count):''}),
        keyboard:true,title:text,alt:text,riseOnHover:true
      }).addTo(group)
      marker.getElement()?.setAttribute('aria-label','查看 '+text)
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
    return ()=>{group.clearLayers()}
  },[live,version,props.pins,props.focus,props.picking,props.regions,!!route])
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
    {status&&<p role="status" className="geo-loading">{status}</p>}
    <div className="geo-legend">{route?<span>{route.journey?'驾车路线 · Valhalla · 无实时路况':'本机驾车规划'}</span>:props.regions?<span>区域内的未定位企业 · 不代表企业地址</span>:<>
      <span><i className="verified"/>已核实</span><span><i className="exact"/>门牌匹配</span><span><i className="approx"/>近似位置</span></>}</div>
    <button className="geo-attribution" onClick={()=>showCredit(!credit)}>© OpenStreetMap contributors · GeoNames · Natural Earth</button>
    {credit&&<div className="geo-credit">
      <strong>离线地图 · WGS84</strong>
      <p>道路、区划及地点 © OpenStreetMap contributors · Geofabrik · ODbL 1.0 · openstreetmap.org/copyright</p>
      <p>地名 © GeoNames · CC BY 4.0 · geonames.org<br/>海岸线 Natural Earth · 公共领域</p>
      <p>虚线为本地区划参考。仅供内部访前规划，无实时路况，请以现场通行规定为准。</p>
      <details><summary>Leaflet 许可</summary><pre>{license}</pre></details>
      <button className="btn btn--sm" onClick={()=>showCredit(false)}>关闭</button>
    </div>}
  </div>
}
