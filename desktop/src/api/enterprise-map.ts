import {isCoordinate,type MapBounds} from './place-map.ts'
import type {Country} from './lead-routes.ts'
import {provinceOf,unconfirmed} from './provinces.ts'

export type LocationPurpose='registered'|'office'|'contact'|'business'|'factory_verified'|'production_address'|'listed'|'approximate'|'entrance'
export type Position={
  lon:number;lat:number;address:string;purpose:LocationPurpose;source:string;source_id?:string
  precision:string;verified:boolean;crs:string;matched?:string;span_m?:number;checked_at?:string
  road_level?:'road'|'address'|'building'|'verified'|null;route_key?:string
  supporting_name?:string;evidence?:string
}
export type MappedLead={
  customerId?:string;customerName?:string
  freshness?:'current'|'review'
  id:string;enterprise_id:string;country:Country;name:string;industry:string;segments:string[]
  contact:string;address:string;addressLabel:string;sites:string[];city:string;cities:string[]
  province:string;stage:string;address_key:string;revision:number;locations:Position[]
}
export type Pin=Position&{company:MappedLead}
export type AreaShape={country:Country;label:string;shape:[number,number][][][]}
export type MapArea=AreaShape&{count:number}
export type MapRequest={operation:'enterprise_map'}|{operation:'map_notebook'}
  |{operation:'map_edit';operation_id:string;body:import('./map-book').BookCommand|{action:'global_open';confirmed:true}|{action:'global_tile';view:string;x:number;y:number;z:number}|{action:'global_close';view:string}
    |{action:'public_search';confirmed:true;query:string}|{action:'public_route';confirmed:true;start:string;end:string}}|{operation:'map_layer';bbox:MapBounds;zoom:number}
  |{operation:'map_places';country:Country|'world';query:string}
  |{operation:'map_route';operation_id:string;start:Waypoint;end:Waypoint}
  |{operation:'map_destinations';id:string}
  |{operation:'map_link_review';operation_id:string;profile:'google'|'manual'|'trial'|'baidu'}
  |{operation:'map_handoff';operation_id:string;id:string;token:string;site:string;action:'company'|'address'|'point'|'route';delivery:'open'|'qr';confirmed:true}
  |{operation:'map_edit';operation_id:string;body:{action:'retry'}|{
    action:'save';id:string;revision:number;original?:string;address_key:string;address:string;purpose:LocationPurpose
    lon:number;lat:number;confirmed:boolean;factory_evidence:boolean;crs:'WGS84'
  }}
export type Waypoint={point:[number,number]}|{id:string;site:string}
export type Rank='verified'|'exact'|'approx'|'unlocated'
export const statusLabels:Record<Rank,string>={verified:'已核实',exact:'门牌匹配',approx:'近似位置',unlocated:'未定位'}
export const detailStatuses:Record<string,string>={
  routable:'道路级及以上',
  entrance:'已核实车辆入口',factory_verified:'已核实生产基地',business:'已核实经营场所',
  place:'楼宇或园区',street:'道路近似',locality:'村落或社区',company_place:'同名地点待核实',
  manual_approximate:'人工近似标注',postal:'邮编近似',
}
export const purposeLabels:Record<LocationPurpose,string>={
  registered:'注册地址',office:'办公地址',contact:'企业联系地址',business:'经营场所',entrance:'已核实车辆入口',
  factory_verified:'已核实生产基地',production_address:'来源生产地址',listed:'名录站点',approximate:'近似位置'
}
export const precisionText:Record<string,string>={
  company_place:'同名企业地点待核实',
  address:'门牌匹配',street:'道路近似',locality:'村落或社区近似',place:'楼宇、园区或地点近似',postal:'邮编近似',
  manual:'人工核实',manual_approximate:'人工标注 · 近似',verified_location:'已核实经营场所',source_coordinates:'来源地点坐标',estimated:'近似位置'
}
export const countryBounds:Record<Country,MapBounds>={
  cn:[109.4,20.15,117.3,25.5],my:[99.5,0.8,119.6,7.5],sg:[103.55,1.17,104.1,1.49],vn:[102,8.1,109.8,23.5],
}
export const blankFilters={country:'',province:'',city:'',industry:'',status:'',text:'',stage:''}
export type MapFilters=typeof blankFilters
export const detailLink=(row:Pick<MappedLead,'country'|'id'>)=>'/leads/database?scope='+row.country+'&focus='+encodeURIComponent(row.id)
export const mapLink=(id:string)=>'/leads/map?focus='+encodeURIComponent(id)
export const plain=(v:string)=>v.normalize('NFKD').toLowerCase().replace(/\p{M}/gu,'').replace(/đ/g,'d').replace(/\s+/g,' ').trim()

export function regionOf(row:MappedLead){
  return row.country==='sg'?'新加坡':provinceOf(row.country,row)
}
export function citiesOf(row:MappedLead){
  const names=[...new Set([row.city,...(row.cities??[])].filter(Boolean))]
  if(names.length)return names
  if(row.country==='sg')return ['新加坡']
  const parts=row.address.split(/[,;，]/).map(p=>p.trim()).filter(Boolean).reverse()
  if(row.country==='vn'){
    const local=parts.find(p=>/^(?:TP[. ]|thành phố |thị xã |huyện |quận )/i.test(p))
    if(local)return [local]
    const province=regionOf(row)
    if(province.endsWith('市'))return [province]
  }
  if(row.country==='my'){
    const town=parts.map(s=>s.replace(/^\d{5}\s+/,'')).find(s=>s.length>2&&s.length<33&&
      !/^(?:jln |jalan |lot |no\.?|malaysia|taman |kampung |mukim |lorong |kg |sungai |kawasan |persiaran |level )/i.test(s)&&
      !/\d/.test(s)&&provinceOf('my',{address:s})!==unconfirmed&&
      !/^(johor|kedah|kelantan|melaka|malacca|negeri sembilan|pahang|pulau pinang|penang|perak|perlis|sabah|sarawak|selangor|terengganu)( darul .*)?$/i.test(s))
    if(town)return [town.toLowerCase().replace(/\b[a-z]/g,c=>c.toUpperCase())]
  }
  return ['城市待核实']
}
export const siteRank=(p:Position):Rank=>p.verified?'verified':p.precision==='address'?'exact':'approx'
export function placesFor(row:MappedLead){
  return row.locations.filter(p=>p.crs==='WGS84'&&!!p.source&&isCoordinate(p.lon,p.lat))
}
export function topRank(row:MappedLead):Rank{
  const pins=placesFor(row)
  return pins.some(p=>p.verified)?'verified':pins.some(p=>p.precision==='address')?'exact':pins.length?'approx':'unlocated'
}
export const contains=(p:Position,b:MapBounds|null)=>!b||(p.lon>=b[0]&&p.lon<=b[2]&&p.lat>=b[1]&&p.lat<=b[3])
export const byPrecision=(p:Position,status:string)=>!status||siteRank(p)===status||p.precision===status||
  (status==='routable'&&!!p.road_level&&!!p.route_key)||
  (p.verified&&p.purpose===status)
export function areaLabel(r:MappedLead){
  return r.country==='cn'?r.city:regionOf(r)
}
// Frame the place where the operator should look. No coordinate is assigned.
export function correctionBounds(row:MappedLead,areas:AreaShape[]):MapBounds{
  const region=areas.find(v=>v.country===row.country&&v.label===areaLabel(row))
  let west=180,south=90,east=-180,north=-90
  for(const polygon of region?.shape??[])for(const [x,y] of polygon[0]??[]){
    if(!isCoordinate(x,y))continue
    west=Math.min(west,x);east=Math.max(east,x);south=Math.min(south,y);north=Math.max(north,y)
  }
  return west<east&&south<north?[west,south,east,north]:countryBounds[row.country]
}
export function groupAreas(rows:MappedLead[],shapes:AreaShape[]){
  const groups=new Map(shapes.map(s=>[s.country+':'+s.label,{...s,count:0}]))
  const missing:MappedLead[]=[]
  const ids=new Set<string>()
  for(const r of rows){
    if(ids.has(r.id)||placesFor(r).length)continue
    ids.add(r.id)
    const group=groups.get(r.country+':'+areaLabel(r))
    if(group?.shape.length)group.count++
    else missing.push(r)
  }
  const areas=[...groups.values()].filter(s=>s.count).sort((a,b)=>b.count-a.count)
  return {areas,missing,covered:ids.size-missing.length}
}
export function filterMap(rows:MappedLead[],f:MapFilters,box:MapBounds|null){
  const word=plain(f.text)
  return rows.filter(r=>(!f.country||r.country===f.country)&&(!f.province||regionOf(r)===f.province)
    &&(!f.city||citiesOf(r).includes(f.city))&&(!f.industry||r.segments.includes(f.industry))
    &&(!f.stage||r.stage===f.stage)&&(!f.status||topRank(r)===f.status||
      (Object.prototype.hasOwnProperty.call(detailStatuses,f.status)&&placesFor(r).some(p=>byPrecision(p,f.status)&&contains(p,box))))
    &&(!box||placesFor(r).some(p=>contains(p,box)))
    &&(!word||[r.name,r.customerName??'',r.address,...r.sites,...r.locations.map(p=>p.address)].some(v=>plain(v).includes(word))))
}
export function visibleLocations(rows:MappedLead[],box:MapBounds|null,status=''):Pin[]{
  return rows.flatMap(company=>placesFor(company).filter(p=>contains(p,box)&&byPrecision(p,status)).map(p=>({...p,company})))
}
export function coverage(rows:MappedLead[]){
  const stats={verified:0,exact:0,approx:0,unlocated:0}
  for(const r of rows)stats[topRank(r)]++
  return stats
}

type Cluster={x:number;y:number;items:Pin[]}
// Work in Leaflet screen pixels after projection. Keep coincident companies separate.
export function clusterPins(pins:Pin[],project:(p:Pin)=>[number,number]){
  const buckets=new Map<string,Cluster[]>()
  const out:Cluster[]=[]
  for(const pin of pins){
    const [x,y]=project(pin)
    const i=Math.floor(x/44),j=Math.floor(y/44)
    let hit:Cluster|undefined
    for(let a=i-1;a<=i+1&&!hit;a++)for(let b=j-1;b<=j+1&&!hit;b++){
      hit=buckets.get(a+':'+b)?.find(c=>Math.hypot(x-c.x,y-c.y)<40)
    }
    if(!hit){
      hit={x,y,items:[]}
      const key=i+':'+j
      const list=buckets.get(key)??[]
      list.push(hit);buckets.set(key,list);out.push(hit)
    }
    hit.items.push(pin)
  }
  return out
}
