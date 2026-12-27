import {useEffect,useRef,useState} from 'react'
import {Globe2,MapPin,Search} from 'lucide-react'
import type {City} from './map-atlas'
import type {Stop} from './driving'
import {isCoordinate} from './place-map'
import {controlApi} from './control-client'
import {normalizeFault} from './client'

const names=new Intl.DisplayNames(['zh-CN'],{type:'region'})
export function WorldSearch({select,locate,allowed,title}:{
  select:(stop:Stop)=>void;locate?:(city:City)=>void;allowed:boolean;title:string
}){
  // The query is deliberately separate from the CRM and local search fields.
  const [text,update]=useState('')
  const [cities,setCities]=useState<City[]>([])
  const [items,results]=useState<Stop[]>([])
  const [message,note]=useState('')
  const [busy,wait]=useState(false)
  const seq=useRef(0)
  const word=text.trim()
  useEffect(()=>()=>{seq.current++},[])
  useEffect(()=>{
    setCities([])
    if(!locate||word.length<2)return
    let stale=false
    const timer=window.setTimeout(()=>{
      void controlApi.execute<{items:City[]}>({operation:'map_places',country:'world',query:word})
        .then(({data})=>{if(!stale)setCities(data.items)},()=>{if(!stale)setCities([])})
    },180)
    return()=>{stale=true;clearTimeout(timer)}
  },[word,!!locate])
  async function submit(){
    if(busy||!allowed||word.length<2)return
    const current=++seq.current,operation_id=crypto.randomUUID()
    wait(true);results([]);note('')
    try{
      const {data}=await controlApi.execute<{operation_id:string;items:Stop[]}>({
        operation:'map_edit',operation_id,body:{action:'public_search',confirmed:true,query:word}
      })
      if(current!==seq.current)return
      if(data.operation_id!==operation_id||!Array.isArray(data.items)||
        data.items.some(s=>!s.public_id||!s.name||!Array.isArray(s.xy)||!isCoordinate(...s.xy)))throw Error('result')
      results(data.items)
      if(!data.items.length)note('没有找到可选的公共地点。请补充城市或使用当地名称。')
    }catch(err){
      if(seq.current!==current)return
      const code=normalizeFault(err).code
      note(code==='invalid_public_query'?'请只输入公开地标名称，不要填写联系方式和坐标。':
        code==='map_public_quota'?'今日公共查询次数已用完，可继续使用本机地点。':'公共服务暂不可用，请使用本机地点或在地图上选点。')
    }finally{if(current===seq.current)wait(false)}
  }
  return <div className="world-search">
    <input className="input" aria-label={title+'全球地名'} placeholder="城市或公开地标，例如 Paris Eiffel Tower"
      value={text} autoComplete="off" maxLength={120} disabled={busy} onChange={e=>{update(e.target.value);results([]);note('')}}/>
    {allowed?<><p>仅查公开地标。点击后向 Photon 发送上方文字，不要输入客户、住所或私人信息。</p>
      <button className="btn btn--sm" type="button" disabled={word.length<2||busy} onClick={()=>void submit()}>
        <Search size={14}/>{busy?'查询中…':'确认发送并查询地标'}</button></>:<p>本机城市检索无需联网。联网搜索需切换到已授权的全球底图。</p>}
    {message&&<p role="status">{message}</p>}
    {items.map(s=><button className="book-line" key={s.public_id} onClick={()=>select(s)}>
      <MapPin size={15}/><span>{s.name}<small>{s.detail}</small></span></button>)}
    {!!items.length&&<small>Photon · © OpenStreetMap contributors</small>}
    {locate&&cities.length>0&&<><h4>本机城市 · 仅定位范围</h4>
      {cities.map((city,i)=><button key={i} className="book-line" onClick={()=>locate(city)}>
        <Globe2 size={15}/><span>{city[1]}<small>{names.of(city[0])||city[0]} · {city[2]}</small></span></button>)}</>}
  </div>
}
