import qrcode from 'qrcode-generator'

export type DestinationProvider='amap'|'google'|'baidu'
export function safeMapLink(provider:DestinationProvider,link:string):boolean {
  if(!link||link.length>2048||!/^[!-~]+$/.test(link))return false
  try{
    const url=new URL(link)
    if(url.protocol!=='https:'||url.username||url.password||url.port||url.hash)return false
    const p=url.searchParams
    const allowed=(keys:string[])=>{
      const seen=new Set<string>()
      let ok=true
      p.forEach((value,k)=>{
        if(!value||seen.has(k)||!keys.includes(k)||/[\x00-\x1F\x7F]/.test(value))ok=false
        seen.add(k)
      })
      return ok
    }
    if(provider==='google'&&url.hostname==='www.google.com'&&p.get('api')==='1'){
      if(url.pathname==='/maps/search/')return !!p.get('query')&&allowed(['api','query'])
      const destination=p.get('destination')||''
      const point=/^\d+(\.\d+)?,\d+(\.\d+)?$/.test(destination)
      const address=/, (Singapore|Vietnam|Malaysia)$/.test(destination)&&!destination.includes('://')&&!destination.includes('@')
      return url.pathname==='/maps/dir/'&&(point||address)&&p.get('travelmode')==='driving'
        &&(!p.has('dir_action')||point&&p.get('dir_action')==='navigate')&&allowed(['api','destination','travelmode','dir_action'])
    }
    if(provider==='baidu'){
      if(url.hostname!=='api.map.baidu.com'||p.get('src')!=='webapp.VerdantRock.Visits'||p.get('output')!=='html')return false
      if(url.pathname==='/place/search')return !!p.get('query')&&!!p.get('region')&&allowed(['query','region','src','output'])
      const location=p.get('location')||''
      const [lat,lon]=location.split(',').map(Number)
      return url.pathname==='/marker'&&p.get('coord_type')==='wgs84'&&p.get('title')==='拜访目的地'&&p.get('content')==='请核对实际入口'
        &&/^\d+(\.\d+)?,\d+(\.\d+)?$/.test(location)&&lat>=20.1&&lat<=25.55&&lon>=109.4&&lon<=117.34
        &&allowed(['location','coord_type','title','content','src','output'])
    }
    if(provider!=='amap'||url.hostname!=='uri.amap.com'||!['0','1'].includes(p.get('callnative')??''))return false
    if(url.pathname==='/search')return !!p.get('keyword')&&allowed(['keyword','city','callnative','src'])
    if(url.pathname==='/marker')return p.get('coordinate')==='wgs84'&&/^\d+(\.\d+)?,\d+(\.\d+)?$/.test(p.get('position')??'')
      &&allowed(['coordinate','position','callnative','src'])
    return false
  }catch{return false}
}

// ASCII percent-encoded payload, level M and four white modules on every side.
// The view paints only a grid. Never send the link to an external QR renderer.
export function qrGrid(provider:DestinationProvider,link:string):boolean[][] {
  if(!safeMapLink(provider,link))throw new Error('invalid_map_link')
  const code=qrcode(0,'M')
  code.addData(link,'Byte')
  code.make()
  const count=code.getModuleCount()
  return Array.from({length:count+8},(_,y)=>Array.from({length:count+8},(_,x)=>
    x>=4&&y>=4&&x<count+4&&y<count+4&&code.isDark(y-4,x-4)))
}

// Check the actual modules used by the SVG, not just the URL before encoding.
export async function checkedGrid(provider:DestinationProvider,link:string,point?:[number,number]){
  const grid=qrGrid(provider,link)
  const {default:decode}=await import('jsqr')
  const scale=5,n=grid.length*scale
  const image=new Uint8ClampedArray(n*n*4).fill(255)
  grid.forEach((row,y)=>row.forEach((on,x)=>{
    if(!on)return
    for(let i=0;i<scale;i++){
      const pos=((y*scale+i)*n+x*scale)*4
      image.fill(0,pos,pos+4*scale)
    }
  }))
  const actual=decode(image,n,n,{inversionAttempts:'dontInvert'})?.data
  if(actual!==link)throw Error('unreadable_code')
  if(point){
    const [x,y]=point.map(v=>v.toFixed(6))
    const field=provider==='amap'?'position':provider==='baidu'?'location':new URL(link).pathname==='/maps/dir/'?'destination':'query'
    const expected=provider==='amap'?x+','+y:y+','+x
    if(new URL(actual).searchParams.get(field)!==expected)throw Error('different_destination')
  }
  return grid
}
