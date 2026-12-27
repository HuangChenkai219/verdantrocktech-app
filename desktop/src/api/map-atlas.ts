/// <reference types="vite/client" />
import type {Country} from './lead-routes'
import type {AreaShape} from './enterprise-map'
import type {Coordinates} from './place-map'
import {provinceZoom,type mapCoverage} from './map-coverage'

type Coverage=ReturnType<typeof mapCoverage>&{customers?:boolean}
export type City=[string,string,string,number,number,number]
export function cityPoints(cities:City[]){
  return cities.map(([,name,,x,y,level])=>({name,level,xy:world([x,y])}))
}
type Polygon=Coordinates[][]
const markets:Record<string,Country>={'156':'cn','458':'my','704':'vn','702':'sg'}
const titles:[string,number,number,number][]=[
  ['中国',104.2,29.2,2],['越南',107.65,16.35,4],['马来西亚',114.4,3.5,4],['新加坡',103.84,1.3,4],
  ['蒙古',103.2,46.6,4],['印度',78.8,21.1,4],['日本',138.8,36.1,4],['韩国',127.9,36.1,5],
  ['菲律宾',122.8,12.4,5],['泰国',100.1,15.35,5],['缅甸',96.1,21,5],['印度尼西亚',115,-4.6,4],
  ['老挝',102.55,19.9,6],['柬埔寨',104.8,12.5,6],['文莱',114.9,4.55,7],
]

// Normalized Web Mercator coordinates, computed once per polygon. This is
// background cartography only and cannot supply a location or a search result.
export function world([lon,lat]:Coordinates):Coordinates{
  const s=Math.sin(Math.max(-85.051129,Math.min(85.051129,lat))*Math.PI/180)
  return [(lon+180)/360,.5-Math.log((1+s)/(1-s))/(4*Math.PI)]
}
function polygon(country:Country|undefined,label:string,rings:Polygon){
  let l=1,r=0,t=1,b=0
  const points=rings.map(ring=>ring.map(xy=>{
    const p=world(xy)
    l=Math.min(l,p[0]);r=Math.max(r,p[0]);t=Math.min(t,p[1]);b=Math.max(b,p[1])
    return p
  }))
  return {l,r,t,b,country,label,points,key:'',anchor:null as Coordinates|null}
}
type Outline=ReturnType<typeof polygon>
let countries:Outline[]=[]
export async function loadAtlas(){
  if(countries.length)return
  const {default:raw}=await import('./map-countries.json?raw')
  countries=(JSON.parse(raw) as [string,Polygon][]).map(([id,points])=>polygon(markets[id],'',points))
}
export function boundaries(shapes:AreaShape[]){
  const result:Outline[]=[]
  if(!shapes.length||typeof document==='undefined')return result
  // OSM administrative units can extend offshore. Use the same country
  // silhouettes as the base for masks and for display-only label placement.
  const pen=document.createElement('canvas').getContext('2d')!
  const masks=new Map<Country,Path2D>()
  function rings(p:Outline,path:Path2D){
    for(const ring of p.points){
      ring.forEach(([x,y],i)=>i?path.lineTo(x,y):path.moveTo(x,y))
      path.closePath()
    }
  }
  for(const p of countries)if(p.country){
    const mask=masks.get(p.country)??new Path2D()
    rings(p,mask)
    masks.set(p.country,mask)
  }
  for(const shape of shapes){
    // Small islands get their own borders but only the largest part has a label.
    const polygons=shape.shape.map(parts=>polygon(shape.country,'',parts))
    const size=(p:Outline)=>(p.r-p.l)*(p.b-p.t)
    polygons.sort((a,b)=>size(b)-size(a))
    const main=polygons[0],mask=masks.get(shape.country)
    if(main&&mask){
      const region=new Path2D()
      rings(main,region)
      // Prefer a central point inside both paths, including on concave coasts.
      let distance=Infinity
      for(let i=-4;i<=4;i++)for(let j=-4;j<=4;j++){
        if(i*i+j*j>=distance)continue
        const x=(main.l+main.r)/2+i*(main.r-main.l)/10
        const y=(main.t+main.b)/2+j*(main.b-main.t)/10
        if(pen.isPointInPath(region,x,y,'evenodd')&&pen.isPointInPath(mask,x,y,'evenodd')){
          distance=i*i+j*j
          main.label=shape.label;main.anchor=[x,y]
        }
      }
    }
    for(const p of polygons)result.push({...p,key:shape.country+':'+shape.label})
  }
  return result
}
export const size=512
export function drawAtlas(ctx:CanvasRenderingContext2D,tile:{x:number;y:number;z:number},
  outlines:Outline[],coverage:Coverage,shade:boolean,cities:ReturnType<typeof cityPoints>){
  const z=tile.z,scale=256*2**z,ox=tile.x*size,oy=tile.y*size
  const detailed=z>=provinceZoom
  ctx.fillStyle='#cce6ed'
  ctx.fillRect(0,0,size,size)
  ctx.lineJoin='round'
  const labels:[string,number,number,boolean][]=[]
  const masks=new Map<Country,Path2D>()
  function draw(p:Outline,local:boolean){
    const l=p.l*scale-ox,r=p.r*scale-ox,t=p.t*scale-oy,b=p.b*scale-oy
    if(l>size+2||r< -2||t>size+2||b< -2||r-l<.5||b-t<.5)return
    const configured=p.country&&coverage.countries.has(p.country)
    const active=shade&&configured&&(!detailed||p.country==='sg'||local&&coverage.provinces.has(p.key))
    const tint=coverage.customers?(z<=8?'#6697cf':z<=10?'#a2c5ec':'#d7e7fa'):
      (z<=8?'#75ad98':z<=10?'#aecfbb':'#dceade')
    const fill=active?tint:local?null:configured&&shade&&!coverage.customers?'#e3eee6':'#f6f5ef'
    const path=new Path2D()
    for(const ring of p.points){
      let lastX=Infinity,lastY=Infinity
      for(const point of ring){
        const x=point[0]*scale-ox,y=point[1]*scale-oy
        if(Math.abs(x-lastX)+Math.abs(y-lastY)<.65)continue
        if(lastX===Infinity)path.moveTo(x,y)
        else path.lineTo(x,y)
        lastX=x;lastY=y
      }
      path.closePath()
    }
    if(!local&&p.country&&detailed){
      const mask=masks.get(p.country)??new Path2D()
      mask.addPath(path)
      masks.set(p.country,mask)
    }
    if(fill){ctx.fillStyle=fill;ctx.fill(path,'evenodd')}
    ctx.strokeStyle=active?(coverage.customers?'#265991':'#306c5b'):local?'#91a99e':
      configured&&shade?(coverage.customers?'#5b7ea2':'#537f70'):'#98aaa5'
    ctx.lineWidth=local?(active?1.25:.85):configured?1.5:1
    ctx.stroke(path)
    if(local&&z<=10&&p.label&&p.anchor&&p.country!=='sg'&&r-l>54&&b-t>32)
      labels.push([p.label,p.anchor[0]*scale-ox,p.anchor[1]*scale-oy,!!active])
  }
  for(const p of countries)draw(p,false)
  if(detailed)for(const [country,mask] of masks){
    ctx.save()
    ctx.clip(mask,'evenodd')
    for(const p of outlines)if(p.country===country)draw(p,true)
    ctx.restore()
  }
  if(z<=7)for(const [name,lon,lat,min] of titles){
    if(z<min)continue
    const [x,y]=world([lon,lat])
    const dx=name==='越南'&&z<=5?39:0
    labels.push([name,x*scale-ox+dx,y*scale-oy+(name==='新加坡'?26:0),false])
  }
  if(z>=5&&z<=13)for(const {name,level,xy} of cities){
    if(z<level)continue
    const x=xy[0]*scale-ox,y=xy[1]*scale-oy
    if(x>=-100&&x<=size+100&&y>=-22&&y<=size+22)labels.push([name,x,y,false])
  }
  ctx.textBaseline='middle';ctx.textAlign='center'
  ctx.lineWidth=3
  const placed:number[][]=[]
  for(const [name,x,y,highlight] of labels){
    if(x< -90||x>size+90||y< -24||y>size+24)continue
    const half=name.length*7+5
    if(placed.some(([a,b,w])=>Math.abs(x-a)<w+half&&Math.abs(y-b)<22))continue
    placed.push([x,y,half])
    ctx.font=(highlight||!detailed?'600 ':'500 ')+(detailed?'12':'14')+'px "Microsoft YaHei", sans-serif'
    ctx.strokeStyle='rgba(255,255,255,.92)';ctx.strokeText(name,x,y)
    ctx.fillStyle=highlight?(coverage.customers?'#184c86':'#144e40'):'#425e58';ctx.fillText(name,x,y)
  }
  return placed
}
