import {plain,visibleLocations,type Pin,type MappedLead,type Waypoint} from './enterprise-map.ts'
import {isCoordinate,type Coordinates} from './place-map.ts'

export type Step={instruction:string;roads:string[];turn:number;metres:number;seconds:number;from_index:number;to_index:number}
export type Journey={crs:'WGS84';engine:string;geometry:Coordinates[];steps:Step[];offsets:[number,number];metres:number;seconds:number;live_traffic:false}
export type Stop={xy:Coordinates;name:string;detail:string;public_id?:string;pin?:Pin;visit?:MappedLead;device?:boolean}
export type Side='start'|'end'
export type RouteView={start?:Stop;end?:Stop;choosing?:Side;journey?:Journey;step?:number;view:number
  preview?:{side:Side;stop:Stop};resolve?:MappedLead}
export type LocalPlace={point:Coordinates;name:string;region:string;address:string;kind:string}

export function asPlace(s:LocalPlace):Stop{
  if(!Array.isArray(s.point)||s.point.length!==2||!isCoordinate(...s.point)||!s.name||!s.region||!s.address)
    throw Error('invalid place')
  return {name:s.name,xy:s.point,detail:s.region+' · '+s.address}
}

// No watch, disk cache, analytics or fallback to an IP-based lookup.
export function deviceStart(geo:Pick<Geolocation,'getCurrentPosition'>|undefined):Promise<Stop>{
  return new Promise((resolve,reject)=>{
    if(!geo){reject(Error('unavailable'));return}
    // The browser's 12s acquisition timeout begins after consent. The fallback
    // is only for a stalled WebView; allow time for the user to handle its prompt.
    const timer=setTimeout(()=>reject(Error('timeout')),120000)
    try{
      geo.getCurrentPosition(({coords,timestamp})=>{
        clearTimeout(timer)
        const {longitude:x,latitude:y,accuracy}=coords
        if(!isCoordinate(x,y)||!Number.isFinite(accuracy)||accuracy<0||!Number.isFinite(timestamp)||Date.now()-timestamp>120000){
          reject(Error('unavailable'));return
        }
        if(accuracy>1500){reject(Error('coarse'));return}
        resolve({name:'我的位置',detail:'定位精度约 '+Math.ceil(accuracy)+' 米 · 仅本次使用',xy:[x,y],device:true})
      },e=>{clearTimeout(timer);reject(Error(e.code===1?'denied':e.code===3?'timeout':'unavailable'))},
      {maximumAge:0,enableHighAccuracy:true,timeout:12000})
    }catch{clearTimeout(timer);reject(Error('unavailable'))}
  })
}

export function stopFromPin(pin:Pin):Stop{
  const grade=pin.road_level==='road'?'道路附近':pin.road_level==='building'?'建筑附近':pin.road_level==='address'?'门牌匹配':'人工核实'
  return {xy:[pin.lon,pin.lat],name:pin.company.name,detail:grade+' · '+pin.address,pin}
}
export function roadStops(rows:MappedLead[]){
  return visibleLocations(rows,null,'routable').map(stopFromPin)
}
export function findStops(all:Stop[],input:string){
  const query=plain(input)
  return all.filter(s=>!query||plain(s.name+' '+s.detail).includes(query))
}
export function waypoint(stop:Stop):Waypoint{
  if(!stop.pin)return {point:stop.xy}
  if(!stop.pin.route_key)throw Error('missing site')
  return {id:stop.pin.company.id,site:stop.pin.route_key}
}
export const journeyLength=(m:number)=>m>=1000?(m/1000).toFixed(m>=10000?1:2)+' 公里':m+' 米'
export function journeyTime(seconds:number){
  if(seconds<60)return '不到 1 分钟'
  const n=Math.round(seconds/60)
  return [n>=60&&Math.floor(n/60)+' 小时',n%60!==0&&n%60+' 分钟'].filter(Boolean).join(' ')
}
const count=(n:number)=>Number.isSafeInteger(n)&&n>=0
export function validJourney(data:Journey){
  if(data?.crs!=='WGS84'||data.live_traffic!==false||!count(data.metres)||!data.metres||!count(data.seconds)||
    !Array.isArray(data.offsets)||data.offsets.length!==2||!data.offsets.every(n=>count(n)&&n<=450)||
    !Array.isArray(data.geometry)||data.geometry.length<2||data.geometry.length>160000||
    !data.geometry.every(p=>Array.isArray(p)&&p.length===2&&isCoordinate(p[0],p[1]))||!Array.isArray(data.steps))return false
  let previous=0
  for(const step of data.steps){
    if(!step||typeof step.instruction!=='string'||!step.instruction.trim()||!count(step.metres)||!count(step.seconds)||
      !Array.isArray(step.roads)||!step.roads.every(r=>typeof r==='string')||step.from_index!==previous||
      !count(step.to_index)||step.to_index<previous||step.to_index>=data.geometry.length)return false
    previous=step.to_index
  }
  return previous===data.geometry.length-1
}
