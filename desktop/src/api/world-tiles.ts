import type * as L from 'leaflet'
import {VectorTile,type VectorTileFeature} from '@mapbox/vector-tile'
import {PbfReader} from 'pbf'
import {controlApi} from './control-client'
import type {MapStatus,Visibility} from './map-book'

type Coord={x:number;y:number;z:number}
export type WorldSession={view:string}

// Leaflet's world is 256·2^z pixels wide. Our 512px tiles therefore use
// vector level z-1. Overscale the original vector geometry beyond level 14.
export function vectorCell(c:Coord){
  const z=Math.max(1,Math.min(c.z-1,14))
  const factor=2**(c.z-1-z)
  const x=Math.floor(c.x/factor),y=Math.floor(c.y/factor)
  return {z,x,y,factor,left:(c.x-x*factor)*512,top:(c.y-y*factor)*512}
}

function draw(ctx:CanvasRenderingContext2D,c:Coord,tile:VectorTile,v:Visibility,occupied:number[][]){
  const cell=vectorCell(c)
  const z=c.z
  let budget=320000
  ctx.lineCap='round';ctx.lineJoin='round'
  function each(layer:string,fn:(f:VectorTileFeature,kind:string,scale:number)=>void){
    const list=tile.layers[layer]
    if(!list)return
    if(list.length>50000||!list.extent)throw Error('layer')
    const scale=cell.factor*512/list.extent
    for(let i=0;i<list.length&&budget>0;i++){
      const f=list.feature(i)
      const box=f.bbox()
      if(box[0]*scale>cell.left+524||box[1]*scale>cell.top+524||
        box[2]*scale<cell.left-12||box[3]*scale<cell.top-12)continue
      fn(f,String(f.properties.class||''),scale)
    }
  }
  const path=(f:VectorTileFeature,scale:number)=>{
    ctx.beginPath()
    for(const ring of f.loadGeometry()){
      budget-=ring.length
      ring.forEach((p,i)=>{
        const x=p.x*scale-cell.left,y=p.y*scale-cell.top
        if(i)ctx.lineTo(x,y)
        else ctx.moveTo(x,y)
      })
      if(f.type===3)ctx.closePath()
    }
  }
  if(z>=9)for(const layer of ['landcover','landuse','park','water','building']){
    if(!v.buildings&&['building','landuse'].includes(layer))continue
    each(layer,(f,k,s)=>{
      if(f.type!==3)return
      const fill=layer==='water'?'#cce6ed':layer==='building'?'#dcdad1':
        layer==='park'||['grass','wood','forest','park','meadow','recreation_ground'].includes(k)?'#c8e3be':
        k==='residential'?'#f5f4ee':k==='industrial'?'#e7e2ec':['school','college','university'].includes(k)?'#f8edce':''
      if(!fill)return
      path(f,s);ctx.fillStyle=fill;ctx.fill('evenodd')
      if(layer==='building'&&z>=17){ctx.lineWidth=.7;ctx.strokeStyle='#c4c1b4';ctx.stroke()}
    })
  }
  if(z>=8)each('waterway',(f,_,s)=>{
    path(f,s);ctx.lineWidth=z>=15?2:1;ctx.strokeStyle='#a6d2ea';ctx.stroke()
  })
  if(z>=6)each('boundary',(f,_,s)=>{
    if(f.type!==2||Number(f.properties.admin_level)>6)return
    path(f,s);ctx.lineWidth=1.05;ctx.setLineDash([4,4]);ctx.strokeStyle='#66857faa';ctx.stroke();ctx.setLineDash([])
  })
  if(v.roads&&z>=7){
    const ways:[VectorTileFeature,number,number][]=[]
    each('transportation',(f,k,s)=>{
      if(f.type!==2)return
      const rank=['motorway','trunk','primary','secondary','tertiary','minor','service','path'].indexOf(k)
      if(rank<0||rank>=6&&z<14||rank>=4&&z<11)return
      ways.push([f,rank,s])
    })
    ways.sort((a,b)=>b[1]-a[1])
    for(const outline of [true,false])for(const [f,r,s] of ways){
      path(f,s)
      const width=(z>=17?9:z>=15?5:z>=13?2.7:z>=10?1.3:.8)*(r<2?1.55:r<4?1.18:r<6?.88:.55)
      ctx.lineWidth=width+(outline?(z>=13?1.65:.5):0)
      ctx.strokeStyle=outline?(r<=3?'#d6b579':'#c6c6bb'):r<2?'#f6bc69':r<4?'#ffe4ac':'#fff'
      ctx.stroke()
    }
  }
  const seen=new Set<string>()
  ctx.textAlign='center';ctx.textBaseline='middle'
  for(const key of ['place','poi','transportation_name','water_name']){
    if((!v.places&&key==='poi')||(!v.roads&&key==='transportation_name')||
      (key==='poi'&&z<14)||(key==='transportation_name'&&z<12))continue
    each(key,(f,k,s)=>{
      if(k==='country'||k==='state'&&z<=8)return
      const p=f.properties
      const text=String(p['name:zh-Hans']||p['name:zh']||p.name||p['name:en']||'')
      if(!text||seen.has(text)||text.length>44)return
      const line=f.loadGeometry()[0]
      if(!line?.length)return
      const pt=line[Math.floor(line.length/2)]
      const x=pt.x*s-cell.left,y=pt.y*s-cell.top
      const large=key==='place'&&['city','town','capital'].includes(k)
      ctx.font=(large?'600 14':'400 11')+'px "Microsoft YaHei",sans-serif'
      const half=ctx.measureText(text).width/2+4
      if(x<half||x>512-half||y<10||y>502||occupied.some(([a,b,w])=>Math.abs(x-a)<w+half&&Math.abs(y-b)<20))return
      seen.add(text);occupied.push([x,y,half])
      ctx.lineWidth=3;ctx.strokeStyle='#fffffff2';ctx.strokeText(text,x,y)
      ctx.fillStyle=key==='water_name'?'#266487':key==='poi'?'#466859':'#465459'
      ctx.fillText(text,x,y)
    })
  }
}

export function worldLayer(L:typeof import('leaflet'),map:L.Map,session:WorldSession,initial:Visibility,
  paintBase:(ctx:CanvasRenderingContext2D,coords:L.Coords)=>number[][],report:(value:MapStatus)=>void){
  type Job={coords:L.Coords;target:HTMLCanvasElement;done:L.DoneCallback}
  const queued:Job[]=[]
  const cache=new Map<string,VectorTile>()
  const pending=new Map<string,Promise<VectorTile>>()
  const removed=new WeakSet<HTMLElement>()
  const misses=new Set<HTMLElement>(),ready=new Set<HTMLElement>()
  let closed=false,active=0,options=initial,failures=0,blockedUntil=0
  function announce(){
    if(closed)return
    if(misses.size)report(ready.size?'partial':'unavailable')
    else report(ready.size?'online':'loading')
  }
  async function request(key:string,z:number,x:number,y:number){
    const prior=cache.get(key)
    if(prior){cache.delete(key);cache.set(key,prior);return prior}
    const loading=pending.get(key)
    if(loading)return loading
    if(Date.now()<blockedUntil)throw Error('offline')
    const operation_id=crypto.randomUUID()
    const next=controlApi.execute<{packet:string;operation_id:string}>({
      operation:'map_edit',operation_id,body:{action:'global_tile',view:session.view,z,x,y}
    }).then(({data})=>{
      if(closed||data.operation_id!==operation_id||typeof data.packet!=='string'||data.packet.length>5600000)throw Error('tile')
      const bytes=Uint8Array.from(atob(data.packet),ch=>ch.charCodeAt(0))
      const tile=new VectorTile(new PbfReader(bytes))
      if(cache.size>=36)cache.delete(cache.keys().next().value!)
      cache.set(key,tile)
      return tile
    }).finally(()=>pending.delete(key))
    pending.set(key,next)
    return next
  }
  async function run({coords,target,done}:Job){
    active++
    const {z,x,y}=vectorCell(coords)
    try{
      const tile=await request([z,x,y].join('/'),z,x,y)
      if(closed||removed.has(target))return
      const ctx=target.getContext('2d')!
      ctx.scale(target.width/512,target.height/512)
      const occupied=paintBase(ctx,coords)
      draw(ctx,coords,tile,options,occupied)
      failures=0;ready.add(target)
      done(undefined,target)
    }catch{
      if(!closed&&!removed.has(target)){
        if(++failures>=3)blockedUntil=Date.now()+12000
        // Preserve the already-painted local streets under each failed cell.
        target.getContext('2d')?.clearRect(0,0,target.width,target.height)
        misses.add(target)
        done(undefined,target)
      }
    }finally{active--;announce();pump()}
  }
  function pump(){
    if(closed)return
    while(queued.length&&active<3){
      const job=queued.shift()!
      if(removed.has(job.target)||job.coords.z!==Math.round(map.getZoom()))continue
      void run(job)
    }
  }
  class World extends L.GridLayer{
    protected createTile(coords:L.Coords,done:L.DoneCallback){
      const target=document.createElement('canvas')
      target.width=target.height=Math.round(512*Math.min(1.5,window.devicePixelRatio||1))
      queued.push({coords,target,done})
      queueMicrotask(pump)
      return target
    }
  }
  const overlay=new World({tileSize:512,noWrap:true,keepBuffer:1,updateWhenIdle:true,zIndex:3})
  overlay.on('tileunload',({tile}:L.TileEvent)=>{
    removed.add(tile);misses.delete(tile);ready.delete(tile);announce()
  })
  const recover=()=>{
    if(!closed&&misses.size){failures=blockedUntil=0;overlay.redraw()}
  }
  window.addEventListener('online',recover)
  overlay.addTo(map)
  return {
    update(next:Visibility){
      const redraw=next.places!==options.places||next.roads!==options.roads||next.buildings!==options.buildings
      options=next
      if(redraw)overlay.redraw()
    },
    close(){closed=true;window.removeEventListener('online',recover);queued.length=0;cache.clear();overlay.remove()}
  }
}
