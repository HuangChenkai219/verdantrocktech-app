import {placesFor,plain,regionOf,topRank,type AreaShape,type MappedLead,type MapFilters} from './enterprise-map.ts'
import {provinceLabels,provinceOf,unconfirmed} from './provinces.ts'
import type {Country} from './lead-routes.ts'
import type {MapBounds,Coordinates} from './place-map.ts'

export type Account={customerOnly:true;id:string;country:Country;name:string;address:string;sites:string[];industry:string}
export type BusinessLayer='leads'|'customers'
export type LayerView=Record<BusinessLayer,boolean>&{primary:BusinessLayer}
export type Totals=Record<BusinessLayer,{total:number;located:number}>
export const defaultLayers:LayerView={leads:true,customers:true,primary:'leads'}
export function layerView(current:LayerView,key:BusinessLayer,operation:'select'|'toggle'):LayerView{
  if(operation==='select')return {leads:key==='leads',customers:key==='customers',primary:key}
  const other=key==='leads'?'customers':'leads'
  return {...current,[key]:!current[key],primary:current[key]?other:key}
}
export function companyKey(row:MappedLead){return row.customerId?'customer:'+row.customerId:row.id}
export function distinctRows(rows:MappedLead[]){
  const chosen=new Map<string,MappedLead>()
  const rank={verified:3,exact:2,approx:1,unlocated:0}
  for(const row of rows){
    const key=companyKey(row),previous=chosen.get(key)
    if(!previous||rank[topRank(row)]>rank[topRank(previous)])chosen.set(key,row)
  }
  return [...chosen.values()]
}

export function companyLayers(rows:MappedLead[],links?:Record<string,string>,accounts?:Account[]){
  // A missing projection is not evidence that every account is unlinked.
  if(!links||!accounts)return {totals:null,rows,unlocated:[] as Account[]}
  const active=new Map(accounts.map(c=>[c.id,c]))
  const matched=new Set<string>(),located=new Set<string>()
  const leads={total:0,located:0}
  const directory=rows.map(row=>{
    const account=active.get(links[row.id])
    const point=placesFor(row).length>0
    if(!account||account.country!==row.country){
      leads.total++
      if(point)leads.located++
      return row
    }
    matched.add(account.id)
    if(point)located.add(account.id)
    return {...row,customerId:account.id,customerName:account.name}
  })
  return {totals:{leads,customers:{total:active.size,located:located.size}},rows:directory,
    unlocated:accounts.filter(c=>!matched.has(c.id))}
}

const mainland='北京市 天津市 上海市 重庆市 河北省 山西省 辽宁省 吉林省 黑龙江省 江苏省 浙江省 安徽省 福建省 江西省 山东省 河南省 湖北省 湖南省 广东省 海南省 四川省 贵州省 云南省 陕西省 甘肃省 青海省 内蒙古自治区 广西壮族自治区 西藏自治区 宁夏回族自治区 新疆维吾尔自治区'.split(' ')
function addressProvince(country:Country,address:string){
  if(country==='sg'||!address)return ''
  const words=address.trim().replace(/^(?:中华人民共和国|中国大陆|中国)[，,\s]*/,'')
  if(country==='cn')return mainland.find(name=>words.startsWith(name))||''
  return provinceLabels[country].find(name=>words.startsWith(name)||words.endsWith(name))||
    provinceOf(country,{address})
}
export function accountMatches(c:Account,filters:MapFilters,box:MapBounds|null){
  if(box||filters.city||filters.stage||filters.industry||
    filters.country&&filters.country!==c.country||filters.status&&filters.status!=='unlocated')return false
  const addresses=[c.address,...c.sites]
  if(filters.province&&!addresses.some(a=>(addressProvince(c.country,a)||unconfirmed)===filters.province))return false
  const text=plain(filters.text)
  return !text||[c.name,...addresses].some(s=>plain(s).includes(text))
}

function inRing(ring:Coordinates[],x:number,y:number){
  let inside=false
  for(let i=0,j=ring.length-1;i<ring.length;j=i++){
    const [a,b]=ring[i],[c,d]=ring[j]
    if((b>y)!==(d>y)&&x<(c-a)*(y-b)/(d-b)+a)inside=!inside
  }
  return inside
}
export function customerCoverage(accounts:Account[],rows:MappedLead[],shapes:AreaShape[]){
  const countries=new Set<Country>(),provinces=new Set<string>()
  const clients=new Map(accounts.map(c=>[c.id,c.country]))
  function add(cc:Country,name:string){
    if(!name||name===unconfirmed||cc==='sg')return
    if((cc==='cn'?mainland:provinceLabels[cc]).includes(name))provinces.add(cc+':'+name)
  }
  for(const c of accounts){
    countries.add(c.country)
    for(const address of [c.address,...c.sites])add(c.country,addressProvince(c.country,address))
  }
  for(const row of rows){
    const cc=row.country
    if(!row.customerId||clients.get(row.customerId)!==cc||cc==='sg')continue
    add(cc,row.province)
    add(cc,regionOf(row))
    add(cc,addressProvince(cc,row.address))
    for(const p of placesFor(row)){
      if(!p.verified&&p.precision!=='address'&&p.road_level!=='building')continue
      const matching=shapes.filter(s=>s.country===cc&&s.shape.some(poly=>poly.length&&
        inRing(poly[0],p.lon,p.lat)&&!poly.slice(1).some(r=>inRing(r,p.lon,p.lat))))
      if(matching.length===1)add(cc,matching[0].label)
    }
  }
  return {countries,provinces,customers:true}
}

export type LayerControls={
  layers:LayerView
  selectLayers:(layers:LayerView)=>void
  totals:Totals|null
}
