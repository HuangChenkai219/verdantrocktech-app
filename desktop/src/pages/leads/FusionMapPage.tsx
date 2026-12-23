import {useEffect,useMemo,useRef,useState} from 'react'
import {Search, List, X, MapPin, ChevronLeft, ChevronRight} from 'lucide-react'
import {PAGE_SIZE,useBusinessLeads} from '../../api/useBusinessLeads'
import {stages} from '../../api/business-profile'
import {api} from '../../api/client'
import type {FusionPage,FusionRow} from '../../api/contracts'
import {ErrorNotice,useConnection} from '../../api/connection'
import {connectionIdentity} from '../../system/client'
import {locationCoordinates,precisionLabels} from '../../api/fusion-view'
import {PlaceMap,type DisplayPlace} from '../../api/PlaceMap'
import {singaporeBounds,type MapBounds} from '../../api/place-map'
import {Drawer} from '../../components/ui/Drawer'
import './fusion-map.css'
import {GlobalEnterpriseMap} from '../../api/GlobalEnterpriseMap'

export default function FusionMapPage(){
 const c=useConnection()
 if(c.health?.startup_profile==='DEV_LOCAL_NORMAL'&&c.session?.role==='admin'&&!c.error)
   return <GlobalEnterpriseMap key={connectionIdentity(c)}/>
 return <EnterpriseMap key={connectionIdentity(c)}/>
}
function EnterpriseMap(){
 const [points,setPoints]=useState<FusionRow[]>([])
 const [partial,flag]=useState(false)
 const [q,search]=useState(''),[industry,filter]=useState(''),[stage,choose]=useState('')
 const [selected,select]=useState(''),[list,show]=useState(false)
 const [area,limit]=useState<MapBounds|null>(null)
 const [version,reset]=useState(0)
 const [locating,locate]=useState(true)
 const [page,setPage]=useState(0)
 const panel=useRef<HTMLElement>(null)
 function goTo(index:number){
  setPage(index)
  panel.current?.scrollTo({top:0})
 }
 const pinIds=useMemo(()=>Array.from(new Set(points.flatMap(p=>p.enterprise_id?[p.enterprise_id]:[]))),[points])
 const criteria={map:true,text:q,stage,industry}
 const directory=useBusinessLeads({...criteria,offset:page*PAGE_SIZE})
 const markers=useBusinessLeads({...criteria,ids:pinIds,markers:true})
 const {allowed,tick,loading,error}=directory
 const [industries,setIndustries]=useState<string[]>([])
 useEffect(()=>{
  if(!allowed||error){setIndustries([]);return}
  if(!loading)setIndustries(directory.industries)
 },[allowed,error,loading,directory.industries])
 useEffect(()=>{
  if(!allowed){setPoints([]);flag(false);locate(false);return}
  let closed=false
  async function read(){
   let offset:number|null=0,incomplete=false
   const matches:FusionRow[]=[]
   while(offset!==null&&!closed){
    const {data}: {data:FusionPage}=await api.read<FusionPage>({operation:'lead_fusion',country_code:'SG',mode:'registry_first',limit:100,offset})
    if(closed)return
    matches.push(...data.items.filter(x=>x.enterprise_id&&x.locations.length))
    incomplete=incomplete||data.partial
    if(data.next_offset!==null&&data.next_offset<=offset){incomplete=true;break}
    offset=data.next_offset
   }
   if(!closed){setPoints(matches);flag(incomplete)}
  }
  // Fetch both projections concurrently. Only current, eligible owners can supply a pin.
  void read().catch(()=>{if(!closed){setPoints([]);flag(true)}}).finally(()=>{if(!closed)locate(false)})
  return()=>{closed=true}
 },[allowed,tick,directory.partial])
 const owners=useMemo(()=>new Map(markers.rows.map(row=>[row.enterprise_id,row])),[markers.rows])
 const locations=useMemo(()=>points.flatMap(x=>{
   const owner=x.enterprise_id?owners.get(x.enterprise_id):undefined
   if(!owner)return []
   return x.locations.flatMap((l):DisplayPlace[]=>{
    const coordinates=locationCoordinates(l)
    if(!coordinates)return []
    const [lon,lat]=coordinates
    if(area&&(lon<area[0]||lon>area[2]||lat<area[1]||lat>area[3]))return []
    return [{id:owner.id+':'+l.id,name:owner.name,ownerId:owner.id,coordinates,attribution:l.attribution,precision:precisionLabels[l.precision]||'经营场所'}]
   })
 }),[points,owners,area])
 const ids=new Set(locations.map(l=>l.ownerId))
 const inView=markers.rows.filter(row=>ids.has(row.id))
 const results=area?inView.slice(page*PAGE_SIZE,(page+1)*PAGE_SIZE):directory.rows
 const total=area?inView.length:directory.total
 const next=area?(page+1)*PAGE_SIZE<inView.length:directory.next
 const current=results.find(r=>r.id===selected)||markers.rows.find(r=>r.id===selected)
 const pending=loading||locating||markers.loading||directory.partial||markers.partial
 return <div className="enterprise-map" data-live-page="lead-fusion">
 <PlaceMap key={version} initialBounds={singaporeBounds} locations={locations} basemap="SG" onOpen={select} onSearchArea={b=>{goTo(0);limit(b);show(true)}}/>
 <form className="map-filter" aria-label="企业地图筛选" onSubmit={e=>{e.preventDefault();show(true)}}>
  <label><Search size={16}/><input aria-label="企业或地址" maxLength={300} placeholder="搜索企业或地址" value={q} onChange={e=>{goTo(0);search(e.target.value);show(true)}}/></label>
  <select aria-label="业务类型" value={industry} onChange={e=>{goTo(0);filter(e.target.value);show(true)}}><option value="">全部业务</option>{industries.map(i=><option key={i}>{i}</option>)}</select>
  <select aria-label="跟进状态" value={stage} onChange={e=>{goTo(0);choose(e.target.value);show(true)}}><option value="">跟进状态</option>{Object.entries(stages).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select>
  <button className="btn" type="button" onClick={()=>{goTo(0);search('');filter('');choose('');limit(null);reset(n=>n+1)}}>重置</button>
  <button className="btn btn--primary" type="button" aria-expanded={list} onClick={()=>show(!list)}><List size={16}/>企业 {loading||error?'…':total??'…'}</button>
 </form>
 <aside ref={panel} className="map-results">
  <div className="map-results-title"><MapPin size={16}/>{error||markers.error||partial?'位置暂未核实':pending?'正在定位企业…':area?'视野内 '+ids.size+' 家':'已定位 '+ids.size+' 家 · 未定位 '+Math.max(0,(total??0)-ids.size)+' 家'}{list&&<button className="icon-btn" aria-label="关闭列表" onClick={()=>show(false)}><X size={16}/></button>}</div>
  <ErrorNotice error={error||markers.error||null}/>{partial&&<small>部分位置暂时无法读取</small>}
  {list&&<div className="map-rows">{results.map(r=><button key={r.id} onClick={()=>select(r.id)}><strong>{r.name}</strong><small>{r.industry} · {pending?'定位中':ids.has(r.id)?'已定位':partial||markers.error?'位置待核实':'暂无坐标'}</small></button>)}{!pending&&!error&&!results.length&&<p>未找到匹配的正式线索</p>}</div>}
  {list&&(page>0||next)&&<div className="map-pages">
   <button className="icon-btn" aria-label="上一页" disabled={!page} onClick={()=>goTo(page-1)}><ChevronLeft size={16}/></button>
   <span>{page+1} / {total===null?'…':Math.max(1,Math.ceil(total/PAGE_SIZE))}</span>
   <button className="icon-btn" aria-label="下一页" disabled={!next} onClick={()=>goTo(page+1)}><ChevronRight size={16}/></button>
  </div>}
 </aside>
 {current&&<Drawer open title="企业详情" onClose={()=>select('')}><div className="biz-detail"><h2>{current.name}</h2><dl>{[[current.addressLabel,current.address],['业务类型',current.industry],['联系方式',current.contact],['跟进状态',stages[current.follow_up_stage||'new']]].map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl></div></Drawer>}
 </div>
}
