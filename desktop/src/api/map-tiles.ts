import type * as L from 'leaflet'
import type {Coordinates,MapBounds} from './place-map'
import type {Visibility} from './map-book'
import {controlApi} from './control-client'
import {drawAtlas,size,world} from './map-atlas'

type Scene={zones?:[string,Coordinates[][]][];landmarks?:[string,string,number,number][];land:Coordinates[][][];roads:[number,string,Coordinates[]][];labels:[string,number,number,number][];packs:string[];outlines?:[number,Coordinates[]][]}
type Surface={cities:Parameters<typeof drawAtlas>[5];boundaries:Parameters<typeof drawAtlas>[2];coverage:Parameters<typeof drawAtlas>[3];shade:boolean;visible:Visibility}

function canvas(){
  const tile=document.createElement('canvas')
  const pixelRatio=Math.min(1.5,window.devicePixelRatio||1)
  tile.width=tile.height=Math.round(size*pixelRatio)
  tile.getContext('2d')!.scale(tile.width/size,tile.height/size)
  return tile
}
function paint(ctx:CanvasRenderingContext2D,coords:L.Coords,scene:Scene,visible:Visibility){
  const zoom=coords.z,scale=256*2**zoom
  const project=(point:Coordinates)=>{
    const [x,y]=world(point)
    return {x:scale*x-coords.x*size,y:scale*y-coords.y*size}
  }
  const tileSize={x:size,y:size}
  function path(points:Coordinates[]){
    for(let i=0;i<points.length;i++){
      const p=project(points[i])
      if(i)ctx.lineTo(p.x,p.y)
      else ctx.moveTo(p.x,p.y)
    }
  }
  // At street scales replace the generalized country coastline with the
  // high-detail local land mask. The color stays quiet behind road labels.
  if(zoom>=12&&scene.land?.length){
    ctx.fillStyle='#cce6ed';ctx.fillRect(0,0,size,size)
    ctx.fillStyle='#eff2e9'
    for(const polygon of scene.land){
      ctx.beginPath()
      for(const ring of polygon){path(ring);ctx.closePath()}
      ctx.fill('evenodd')
    }
  }
  const fills:Record<string,string>={residential:'#f4f2ec',industry:'#e9e5ea',campus:'#f6eccd',park:'#c6e3be',water:'#aed7eb',building:'#dedbd2'}
  for(const [kind,color] of Object.entries(fills)){
    if(!visible.buildings&&kind!=='water'&&kind!=='park')continue
    ctx.fillStyle=color
    ctx.strokeStyle='#c7c4ba';ctx.lineWidth=.7
    for(const [area,rings] of scene.zones??[]){
      if(area!==kind)continue
      ctx.beginPath()
      for(const ring of rings){path(ring);ctx.closePath()}
      ctx.fill('evenodd')
      if(kind==='building'&&zoom>=17)ctx.stroke()
    }
  }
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
  if(visible.roads)for(let rank=7;rank>=0;rank--){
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
  ctx.textAlign='center';ctx.textBaseline='middle'
  function label(title:string,x:number,y:number,level:number,angle=0){
    if(!title||x<8||y<9||x>tileSize.x-8||y>tileSize.y-12||title.length>36)return
    if(zoom<9.5&&level>=2||zoom<10.5&&level>=4)return
    const font=level<0?14:level===0?(zoom>=10?15:13):level>=10&&zoom>=15?13:level<=3||level>=10?12:11
    ctx.font=(level<=0?'600 ':'400 ')+font+'px "Microsoft YaHei", sans-serif'
    const pad=level<0?5:zoom<10?12:level<3?9:6
    const half=ctx.measureText(title).width/2+pad
    const w=half*Math.abs(Math.cos(angle))+font*Math.abs(Math.sin(angle))
    const h=font*Math.abs(Math.cos(angle))+half*Math.abs(Math.sin(angle))
    if(x<w-pad||x>tileSize.x-w+pad||y<h||y>tileSize.y-h)return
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
  for(const [name,rank,lon,lat] of scene.labels.sort((a,b)=>a[1]-b[1])){
    if(seen.has(name)||zoom<6.5&&(!/[市]$/.test(name)||name.length>6))continue
    const p=project([lon,lat])
    if(p.x<0||p.x>tileSize.x||p.y<0||p.y>tileSize.y)continue
    if(label(name,p.x,p.y,rank))seen.add(name)
  }
  if(visible.places)for(const [name,kind,lon,lat] of scene.landmarks??[]){
    if(!name||seen.has(name))continue
    const {x,y}=project([lon,lat])
    if(label(name,x,y-10,kind==='community'?2:5)){
      seen.add(name)
      ctx.beginPath();ctx.arc(x,y+2,3,0,Math.PI*2)
      ctx.fillStyle=kind==='community'?'#277a67':kind==='station'?'#3867b2':kind==='gate'?'#c97621':'#757c90'
      ctx.fill();ctx.strokeStyle='#fff';ctx.lineWidth=1.1;ctx.stroke()
    }
  }
  if(visible.roads&&zoom>=11)for(const [rank,name,points] of scene.roads){
    if(!name||seen.has(name)||rank>3&&zoom<13||rank>5&&zoom<14)continue
    // Pick a visible, nearly straight section. A way may start and end off-screen.
    let best=0,x=0,y=0,angle=0
    let a=project(points[0])
    for(let i=1;i<points.length;i++){
      const b=project(points[i]),dx=b.x-a.x,dy=b.y-a.y
      const length=Math.hypot(dx,dy)
      if(length>best){
        const t=Math.max(.08,Math.min(.92,((tileSize.x/2-a.x)*dx+(tileSize.y/2-a.y)*dy)/(length*length)))
        const cx=a.x+t*dx,cy=a.y+t*dy
        if(cx>10&&cx<tileSize.x-10&&cy>12&&cy<tileSize.y-12){
          x=cx;y=cy;best=length
          angle=dx===0?-Math.PI/2:Math.atan(dy/dx)
        }
      }
      a=b
    }
    if(best>5&&label(name,x,y,10,angle))seen.add(name)
  }
}
// Only in-memory canvases for this map. Leaflet translates existing tiles
// during a drag. New work is bounded and a discarded tile cannot repaint a
// different view. The public atlas is independent of the local road worker.
export function installTiles(L:typeof import('leaflet'),map:L.Map,initial:Surface,
  finished:Map<string,HTMLCanvasElement>,status:(s:string)=>void){
  let surface=initial,closed=false,active=0,online=false
  const options={tileSize:size,noWrap:true,updateWhenIdle:false,keepBuffer:1,updateInterval:100}
  class Atlas extends L.GridLayer{
    protected createTile(coords:L.Coords){
      const tile=canvas()
      drawAtlas(tile.getContext('2d')!,coords,surface.boundaries,surface.coverage,surface.shade,surface.cities)
      return tile
    }
  }
  const base=new Atlas({...options,zIndex:1}).addTo(map)
  const available=[[109.4,20,117.4,25.6],[99.4,.7,119.8,7.65],[101.9,8,109.8,23.6]]
  function intersects([l,b,r,t]:MapBounds){
    return available.some(([w,s,e,n])=>l<e&&r>w&&b<n&&t>s)
  }
  type Target={tile:HTMLCanvasElement;done:L.DoneCallback}
  const style=(v:Visibility)=>[+v.buildings,+v.places,+v.roads].join('')
  type Job={coords:L.Coords;bbox:MapBounds;targets:Target[];started:boolean;visible:Visibility}
  const jobs=new Map<string,Job>()
  const errors=new Set<HTMLElement>()
  const removed=new WeakSet<HTMLElement>()
  function report(){
    if(closed||!map.getZoom()||online)return
    const b=map.getBounds()
    const outside=map.getZoom()>=7&&!intersects([b.getWest(),b.getSouth(),b.getEast(),b.getNorth()])
    status(outside?'此范围未装配详细道路':errors.size?'部分道路未能加载，移动地图或刷新后重试。':'')
  }
  function finish({tile,done}:Target,source?:HTMLCanvasElement){
    if(closed||removed.has(tile))return
    if(source)tile.getContext('2d')!.drawImage(source,0,0,size,size)
    done(undefined,tile)
  }
  async function load(key:string,job:Job){
    job.started=true
    active++
    try{
      const {data}=await controlApi.execute<Scene>({operation:'map_layer',bbox:job.bbox,zoom:job.coords.z})
      if(closed)return
      if(!Array.isArray(data?.roads)||!Array.isArray(data.labels)||!data.packs?.length)throw Error('missing')
      const result=canvas()
      paint(result.getContext('2d')!,job.coords,data,job.visible)
      if(finished.size>=18)finished.delete(finished.keys().next().value!)
      finished.set(key,result)
      for(const t of job.targets)finish(t,result)
    }catch{
      for(const t of job.targets)if(!removed.has(t.tile)){
        errors.add(t.tile)
        finish(t)
      }
    }finally{
      jobs.delete(key)
      active--
      report()
      pump()
    }
  }
  function pump(){
    if(closed)return
    for(const [key,job] of jobs){
      if(active>=2)break
      if(job.started)continue
      if(!job.targets.some(t=>!removed.has(t.tile))){jobs.delete(key);continue}
      void load(key,job)
    }
  }
  class Details extends L.GridLayer{
    protected createTile(coords:L.Coords,done:L.DoneCallback){
      const key=style(surface.visible)+'/'+coords.z+'/'+coords.x+'/'+coords.y
      const t={tile:canvas(),done}
      const a=map.unproject([coords.x*size-2,coords.y*size-2],coords.z)
      const b=map.unproject([(coords.x+1)*size+2,(coords.y+1)*size+2],coords.z)
      const bbox:MapBounds=[Math.max(-180,a.lng),b.lat,Math.min(180,b.lng),a.lat]
      const hit=finished.get(key)
      if(hit||!intersects(bbox)){
        if(hit){finished.delete(key);finished.set(key,hit)}
        queueMicrotask(()=>finish(t,hit))
      }else{
        const prior=jobs.get(key)
        if(prior)prior.targets.push(t)
        else jobs.set(key,{coords,bbox,targets:[t],started:false,visible:surface.visible})
        queueMicrotask(pump)
      }
      return t.tile
    }
  }
  const roads=new Details({...options,zIndex:2,minZoom:7,bounds:[[.6,99],[26,120]]})
  roads.on('tileunload',({tile}:L.TileEvent)=>{removed.add(tile);if(errors.delete(tile))report()})
  roads.addTo(map)
  map.on('moveend',report)
  return {
    setWorld(enabled:boolean){
      online=enabled
      if(enabled)status('')
      else if(!closed)report()
    },
    paintBase(ctx:CanvasRenderingContext2D,coords:L.Coords){
      return drawAtlas(ctx,coords,surface.boundaries,surface.coverage,surface.shade,surface.cities)
    },
    setSurface(next:Surface){
      const prev=surface
      surface=next
      if(prev.cities!==next.cities||prev.boundaries!==next.boundaries||prev.coverage!==next.coverage||prev.shade!==next.shade)base.redraw()
      if(style(prev.visible)!==style(next.visible))roads.redraw()
    },
    retry(){if(errors.size){errors.clear();roads.redraw();report()}},
    close(){closed=true;jobs.clear();map.off('moveend',report)}
  }
}
