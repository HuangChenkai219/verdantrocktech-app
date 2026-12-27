import {useEffect,useRef,useState} from 'react'
import type * as L from 'leaflet'
import {ArrowLeft,Building2,ContactRound,Globe2,Map as MapIcon,MapPinned,Check,Eye,EyeOff,Layers,MapPin,MapPinPlus,Pencil,Plus,Search,Trash2,X} from 'lucide-react'
import {countryLabels,countries,type Country} from './lead-routes'
import {defaultLayers,layerView,type LayerControls} from './company-layers'
import {findPublicPlaces,markedStop,palette,type Layer,type MapBook,type Mark,type Shade} from './map-book'
import type {City} from './map-atlas'
import type {Coordinates} from './place-map'
import type {Side,Stop} from './driving'
import {useForeground} from '../layouts/page-activity'
import {WorldSearch} from './WorldSearch'
import './map-tools.css'

type View='find'|'layers'|'pick'|'detail'|'edit'|'group'
type Place={stop:Stop;mark?:Mark}
type Props={
  cities:City[]
  business:LayerControls
  live?:{L:typeof import('leaflet');map:L.Map}
  book:MapBook
  blocked:boolean
  market:Country
  route?:(side:Side,stop:Stop)=>void
  closePin:()=>void
}
const legend:Record<Shade,string>={blue:'蓝色',green:'绿色',amber:'橙色',plum:'紫色',rose:'玫红'}
const titles:Record<View,string>={find:'搜索地点',layers:'地图图层',pick:'在地图上标记',detail:'地点详情',edit:'保存地点',group:'自定义图层'}
const coordinate=([x,y]:Coordinates)=>x.toFixed(6)+', '+y.toFixed(6)

export function MapTools({live,cities,book,business,blocked,market,route,closePin}:Props){
  const active=useForeground()
  const {layers:standard,totals,selectLayers}=business
  const [view,setView]=useState<View>()
  const [selected,select]=useState<Place>()
  const [query,type]=useState('')
  const [global,setGlobal]=useState(false)
  const [country,change]=useState(market)
  const [results,receive]=useState<Stop[]>([])
  const [status,note]=useState('')
  const [name,rename]=useState('')
  const [layer,choose]=useState('default')
  const [editing,setEditing]=useState<Layer>()
  const [color,shade]=useState<Shade>('blue')
  const [confirm,ask]=useState(false)
  const [moving,move]=useState(false)
  const [back,remember]=useState<'find'|'layers'>('find')
  const needle=query.trim().toLowerCase()
  const panel=useRef<HTMLDivElement>(null)
  const layers=book.data?.layers??[]
  const marks=book.data?.marks??[]
  const references=needle.length>=2?cities.filter(([cc,title,alias])=>cc===country.toUpperCase()&&
    [title,alias].some(s=>s.toLowerCase()===needle||s.replace(/[市县区]$/,'')===needle)).slice(0,4):[]
  const saved=marks.filter(m=>!needle||m.name.toLowerCase().includes(needle))
  function show(next?:View){
    ask(false)
    setView(next)
    panel.current?.scrollTo(0,0)
  }
  function close(){show();select(undefined);move(false);type('');setGlobal(false)}
  function goTo(place:Place){
    closePin();select(place);show('detail')
    if(!live)return
    const [lon,lat]=place.stop.xy
    const level=Math.min(18,Math.max(live.map.getZoom(),16))
    const projected=live.map.project([lat,lon],level)
    // Keep the selected point clear of the panel.
    if(live.map.getSize().x>620)projected.x+=151
    else projected.y+=Math.min(144,live.map.getSize().y*.24)
    live.map.setView(live.map.unproject(projected,level),level,{animate:false})
  }
  function inspect(mark:Mark){
    goTo({stop:markedStop(mark,layers.find(g=>g.id===mark.layer)),mark})
  }
  function startPick(){
    closePin();select(undefined);rename('');move(false)
    choose(layers.find(g=>g.visible)?.id||'default')
    show('pick')
  }
  function editPlace(){
    if(!selected)return
    rename(selected.stop.name==='地图选点'?'':selected.stop.name.slice(0,64))
    choose(selected.mark?.layer||layers.find(g=>g.visible)?.id||'default')
    show('edit')
  }
  function editGroup(g?:Layer){
    setEditing(g);rename(g?.name??'');shade(g?.color??'green');show('group')
  }
  useEffect(()=>{change(market)},[market])
  useEffect(()=>{if(blocked)close()},[blocked])
  useEffect(()=>{
    if(!view||!active)return
    function escape(e:KeyboardEvent){
      if(e.key==='Escape'&&!e.isComposing&&!book.busy)close()
    }
    window.addEventListener('keydown',escape)
    return()=>window.removeEventListener('keydown',escape)
  },[view,book.busy,active])
  useEffect(()=>{
    receive([]);note('')
    if(global||view!=='find'||needle.length<2)return
    let stale=false
    note('正在搜索本机地图…')
    const timer=window.setTimeout(async()=>{
      try{
        const rows=await findPublicPlaces(country,needle)
        if(!stale){
          receive(rows)
          note(rows.length?'':'本机没有匹配地点。可改搜附近道路，再在图上标记入口。')
        }
      }catch{if(!stale)note('搜索暂不可用，可在地图上标记。')}
    },250)
    return()=>{stale=true;window.clearTimeout(timer)}
  },[global,view,needle,country])
  useEffect(()=>{
    if(!live||blocked)return
    const {map,L}=live
    const group=L.layerGroup().addTo(map)
    const picking=view==='pick'
    if(picking)map.getContainer().classList.add('book-picking')
    function place(e:L.LeafletMouseEvent){
      if(book.busy||Math.abs(e.latlng.lat)>85||Math.abs(e.latlng.lng)>180)return
      const xy:Coordinates=[e.latlng.lng,e.latlng.lat]
      closePin()
      if(picking){
        select({stop:{xy,name:name||'地图选点',detail:'手动选点'},mark:moving?selected?.mark:undefined})
        move(false)
        show('edit')
      }else{
        remember('find');select({stop:{name:'地图选点',xy,detail:'手动选点'}});show('detail')
      }
    }
    if(picking)map.on('click',place)
    map.on('contextmenu',place)
    for(const m of marks){
      const g=layers.find(l=>l.id===m.layer)
      if(!g?.visible||m.id===selected?.mark?.id&&view!=='find'&&view!=='layers')continue
      const pin=L.marker([m.point[1],m.point[0]],{
        title:m.name,alt:m.name,riseOnHover:true,zIndexOffset:600,
        icon:L.divIcon({className:'book-pin '+g.color,iconSize:[22,22],iconAnchor:[11,22]})
      }).addTo(group)
      const text=document.createElement('span')
      text.textContent=m.name
      pin.bindTooltip(text,{direction:'top',offset:[0,-23]})
      pin.on('click',()=>{remember('find');inspect(m)})
    }
    if(selected&&(view==='detail'||view==='edit')){
      const [lon,lat]=selected.stop.xy
      L.marker([lat,lon],{interactive:false,keyboard:false,zIndexOffset:1000,
        icon:L.divIcon({className:'book-pin chosen',iconSize:[26,26],iconAnchor:[13,26]})}).addTo(group)
    }
    return()=>{map.off('click',place);map.off('contextmenu',place);group.remove();map.getContainer().classList.remove('book-picking')}
  },[live,blocked,book.data,book.busy,selected,view,moving,name])
  if(blocked)return null
  const canWrite=!!book.data&&!book.busy
  const act=async()=>{
    if(!name.trim())return
    if(view==='group'){
      if(await book.commit({command:'layer',id:editing?.id??null,name,color,visible:editing?.visible??true}))show('layers')
    }else if(view==='edit'&&selected){
      if(await book.commit({command:'mark',id:selected.mark?.id??null,name,layer,point:selected.stop.xy})){
        select(undefined);type('');show('find')
      }
    }
  }
  const tools=(['find','pick','layers'] as const).map((v,i)=>{
    const Icon=[Search,MapPinPlus,Layers][i]
    const caption=['搜地点','标记地点','图层'][i]
    return <button key={v} type="button" title={caption} aria-label={caption} disabled={!live||book.busy}
      className="geo-tool" aria-pressed={v===view} onClick={()=>{
        if(v===view){close();return}
        if(v==='pick'){startPick();return}
        close();remember(v);show(v)
      }}><Icon size={17}/><span>{caption}</span></button>
  })
  return <>
    <div className="geo-tools book-tools">{tools}</div>
    {view==='pick'&&<div className="book-hint" role="status">请在地图上点击实际入口或地点<button className="btn btn--sm" onClick={close}>取消</button></div>}
    {view&&view!=='pick'&&<div className="book-panel" ref={panel} role="region" aria-label={titles[view]}>
      <div className="book-head">
        {['detail','edit','group'].includes(view)&&<button className="icon-btn" disabled={book.busy} aria-label="返回地点面板" onClick={()=>{
          if(view==='group')show('layers')
          else if(view==='edit')show('detail')
          else{select(undefined);show(back)}
        }}><ArrowLeft size={15}/></button>}
        <strong>{titles[view]}</strong>
        <button className="icon-btn" disabled={book.busy} aria-label="关闭地图工具" onClick={close}><X size={16}/></button>
      </div>
      {book.error&&<p className="book-warning" role="status">{book.error} {!book.data&&<button className="btn btn--sm" onClick={()=>void book.reload()}>刷新我的地点</button>}</p>}
      {view==='find'&&<>
        <div className="book-tabs">
          <button aria-pressed={!global} onClick={()=>setGlobal(false)}>本机地点</button>
          <button aria-pressed={global} onClick={()=>setGlobal(true)}>全球地点</button>
        </div>
        {global?<WorldSearch title="搜索" allowed={!!book.world&&!!book.network?.public} select={stop=>goTo({stop})}
          locate={city=>{live?.map.setView([city[4],city[3]],11,{animate:false});close()}}/>:<>
        <div className="book-search">
          <select className="select" aria-label="地点搜索地区" value={country} onChange={e=>change(e.target.value as Country)}>
            {countries.map(c=><option key={c} value={c}>{countryLabels[c]}</option>)}
          </select>
          <input autoFocus className="input" value={query} autoComplete="off" maxLength={140} aria-label="搜索地图地点"
            placeholder="小区、道路、地标" onChange={e=>type(e.target.value)}/>
        </div>
        {!!saved.length&&<><h4>我的地点 · {saved.length}</h4>
          {saved.map(m=><button key={m.id} className="book-line" onClick={()=>inspect(m)}>
            <MapPin size={15} color={palette[layers.find(g=>g.id===m.layer)?.color??'blue']}/>
            <span>{m.name}<small>{layers.find(g=>g.id===m.layer)?.name}</small></span></button>)}</>}
        {needle.length>=2&&<h4>本机地图</h4>}
        {references.map(([,title,alias,x,y],i)=><button key={'city'+i} className="book-line" onClick={()=>{
          live?.map.setView([y,x],10,{animate:false});close()
        }}><Search size={15}/><span>{title}<small>{alias} · 查看城市范围</small></span></button>)}
        {results.map((s,i)=><button key={i} className="book-line" onClick={()=>goTo({stop:s})}>
          <MapPin size={15}/><span>{s.name}<small>{s.detail}</small></span></button>)}
        {status&&!references.length&&<p role="status">{status}</p>}
        <small>详细离线地点覆盖广东、新加坡、马来西亚和越南。其他地区可使用全球地点。</small>
        {needle.length<2&&<p>输入至少两个字，可加城市和区名。也可以右键点击地图，将位置设为起点或终点。</p>}
        </>}
        <button className="btn btn--sm" onClick={startPick}><MapPinPlus size={15}/>在地图上标记</button>
      </>}
      {view==='layers'&&<>
        <div className="book-row standard-head">
          <h4>标准图层</h4>
          <button className="btn btn--sm btn--text" disabled={!totals}
            aria-pressed={standard.leads&&standard.customers} onClick={()=>selectLayers(defaultLayers)}>全部显示</button>
        </div>
        <div className="standard-list">
          {(['leads','customers'] as const).map(k=>{
            const title=k==='leads'?'企业线索':'企业客户'
            const Icon=k==='leads'?Building2:ContactRound
            const State=standard[k]?Eye:EyeOff
            const stats=totals?.[k]
            return <div key={k} data-group={k} data-on={standard[k]} className="standard-layer">
              <button className="layer-focus" aria-label={title+'图层'} title={'只看'+title}
                disabled={!stats} aria-pressed={standard[k]&&standard.primary===k}
                onClick={()=>selectLayers(layerView(standard,k,'select'))}>
                <span className="layer-icon"><Icon size={18}/></span>
                <span><strong>{title}</strong>
                  <small>{stats?'已定位 '+stats.located+' 家 · 共 '+stats.total+' 家':'正在核对'}</small></span>
              </button>
              <button type="button" className="icon-btn" aria-label={(standard[k]?'隐藏':'显示')+title}
                title={standard[k]?'隐藏'+title:'显示'+title} disabled={!stats}
                onClick={()=>selectLayers(layerView(standard,k,'toggle'))}><State size={17}/></button>
            </div>
          })}
        </div>
        {(standard.leads||standard.customers)&&<label className="book-toggle area-switch">
          <MapPinned size={16}/><span>{standard.primary==='customers'?'客户分布着色':'采集范围着色'}</span>
          <input type="checkbox" checked={book.visible.coverage}
            onChange={e=>book.show({coverage:e.target.checked})}/>
        </label>}
        {book.network&&<>
          <h4>底图</h4>
          <div className="book-tabs map-base-choice">
            <button aria-label="切换为全球在线地图" aria-pressed={!!book.world}
              disabled={book.connecting} onClick={()=>{if(!book.world)void book.startWorld()}}>
              <Globe2 size={15}/>{book.connecting?'连接中':'全球在线'}</button>
            <button aria-label="切换为离线地图" aria-pressed={!book.world} disabled={book.connecting}
              onClick={()=>{if(book.world)book.stopWorld()}}><MapIcon size={15}/>本机离线</button>
          </div>
          <small>{book.world?'OpenFreeMap 可见浏览区域，缺图时使用本机地图。':'仅查看本机地图和已保存地点。'}</small>
        </>}
        <h4>我的图层</h4>
        {layers.map(g=>{
          const children=marks.filter(m=>m.layer===g.id)
          const Icon=g.visible?Eye:EyeOff
          return <div key={g.id} className="book-layer">
            <div className="book-row"><i style={{background:palette[g.color]}}/><strong>{g.name} · {children.length}</strong>
              <button className="icon-btn" aria-label={(g.visible?'隐藏':'显示')+g.name} disabled={!canWrite}
                onClick={()=>void book.commit({command:'layer',...g,visible:!g.visible})}><Icon size={16}/></button>
              <button className="icon-btn" disabled={!canWrite} aria-label={'编辑图层'+g.name} onClick={()=>editGroup(g)}><Pencil size={15}/></button>
            </div>
            {children.map(m=><button className="book-line" key={m.id} onClick={()=>inspect(m)}>{m.name}</button>)}
          </div>
        })}
        <button className="btn btn--sm" disabled={!canWrite||layers.length>=24} onClick={()=>editGroup()}><Plus size={15}/>添加图层</button>
      </>}
      {view==='detail'&&selected&&<>
        <strong className="book-title">{selected.stop.name}</strong>
        <p>{selected.stop.detail}</p><small>WGS84 · {coordinate(selected.stop.xy)}</small>
        {route&&<div className="book-row">
          {(['start','end'] as const).map(side=><button key={side} className={'btn btn--sm'+(side==='start'?' btn--primary':'')}
            onClick={()=>{route(side,selected.stop);close()}}>设为{side==='start'?'起点':'终点'}</button>)}
        </div>}
        <button className="btn btn--sm" disabled={!canWrite} onClick={editPlace}>
          <MapPin size={15}/>{selected.mark?'编辑标记':'保存到我的地点'}</button>
      </>}
      {(view==='edit'||view==='group')&&<>
        <label>{view==='edit'?'地点名称':'图层名称'}<input aria-label={view==='edit'?'地点名称':'图层名称'} autoFocus className="input" maxLength={64}
          value={name} onChange={e=>rename(e.target.value)} placeholder={view==='edit'?'例如 小区北门':'例如 常用起点'}/></label>
        {view==='edit'&&selected?<><label>所属图层<select className="select" value={layer} aria-label="所属图层" onChange={e=>choose(e.target.value)}>
          {layers.map(g=><option key={g.id} value={g.id}>{g.name}{g.visible?'':'（已隐藏）'}</option>)}</select></label>
          <div className="book-row"><small>{coordinate(selected.stop.xy)}</small><button className="btn btn--sm" disabled={book.busy} onClick={()=>{move(true);show('pick')}}>重新选点</button></div>
          <p>仅在本机加密保存。请按实际入口选点，不会更改企业地址。</p></>:
          <div className="book-row">{(Object.keys(palette) as Shade[]).map(c=><button type="button" key={c} aria-label={legend[c]}
            style={{background:palette[c]}} className="book-color" aria-pressed={c===color} onClick={()=>shade(c)}>
            {color===c&&<Check size={16}/>}</button>)}</div>}
        <button className="btn btn--primary btn--sm" disabled={!canWrite||!name.trim()} onClick={()=>void act()}>
          {book.busy?'正在保存…':view==='edit'?'保存标记':'保存图层'}</button>
        {((view==='edit'&&selected?.mark)||(view==='group'&&editing&&editing.id!=='default'))&&
         (view==='group'&&marks.some(m=>m.layer===editing?.id)?<p>移走该图层的标记后可删除图层。</p>:
          <button disabled={!canWrite} className="btn btn--sm book-danger" onClick={async()=>{
            if(!confirm){ask(true);return}
            if(await book.commit(view==='edit'?{command:'remove_mark',id:selected!.mark!.id}:{command:'remove_layer',id:editing!.id})){
              select(undefined);show(view==='edit'?'find':'layers')
            }
          }}><Trash2 size={14}/>{confirm?'确认删除':view==='edit'?'删除标记':'删除图层'}</button>)}
      </>}
    </div>}
  </>
}
