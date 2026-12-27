import {useCallback,useEffect,useRef,useState} from 'react'
import {controlApi} from './control-client'
import {normalizeFault} from './client'
import {asPlace,type LocalPlace,type Stop} from './driving'
import type {WorldSession} from './world-tiles'
import type {Coordinates} from './place-map'
import type {Country} from './lead-routes'

export const palette={blue:'#2463bb',green:'#06724d',amber:'#af6406',plum:'#7851ab',rose:'#b3415c'}
export type Shade=keyof typeof palette
export type Layer={id:string;name:string;color:Shade;visible:boolean}
export type Mark={id:string;name:string;point:Coordinates;layer:string}
type Book={revision:number;layers:Layer[];marks:Mark[]}
type Edit={command:'layer';id:string|null;name:string;color:Shade;visible:boolean}
 |{command:'mark';id:string|null;name:string;point:Coordinates;layer:string}
 |{command:'remove_layer'|'remove_mark';id:string}
export type BookCommand=Edit&{action:'notebook';revision:number}
export type Visibility={companies:boolean;coverage:boolean;buildings:boolean;places:boolean;roads:boolean}
export const initialVisibility:Visibility={companies:true,coverage:true,buildings:true,places:true,roads:true}

type Network={default_online:boolean;public:boolean}
export type MapStatus='loading'|'online'|'partial'|'unavailable'
let preferOffline=false
function endTrial(session:WorldSession){
  void controlApi.execute({operation:'map_edit',operation_id:crypto.randomUUID(),
    body:{action:'global_close',view:session.view}}).catch(()=>{})
}

export function useMapBook(){
  const [network,availability]=useState<Network>()
  const [world,setWorld]=useState<WorldSession>()
  const [worldNote,notify]=useState('')
  const [connecting,start]=useState(false)
  const [mode,setMode]=useState<MapStatus>('loading')
  const opening=useRef(false)
  const alive=useRef(true)
  const stopWorld=useCallback(()=>{
    preferOffline=true
    setWorld(undefined);notify('')
  },[])
  useEffect(()=>{alive.current=true;return()=>{alive.current=false}},[])
  useEffect(()=>{if(world)return ()=>endTrial(world)},[world])
  const startWorld=useCallback(async()=>{
    if(opening.current)return
    opening.current=true;start(true);notify('');preferOffline=false
    try{
      const operation_id=crypto.randomUUID()
      const {data:reply}=await controlApi.execute<WorldSession&{status:string;operation_id:string}>({
        operation:'map_edit',operation_id,body:{action:'global_open',confirmed:true}
      })
      if(reply.operation_id!==operation_id||reply.status!=='ready'||!reply.view)throw Error('map unavailable')
      if(alive.current&&!preferOffline){setMode('loading');setWorld(reply)}
      else endTrial(reply)
    }catch{notify('在线地图暂不可用，已显示离线地图。点击重连')}
    finally{opening.current=false;start(false)}
  },[])
  useEffect(()=>{
    if(network?.default_online&&!preferOffline)void startWorld()
  },[network?.default_online,startWorld])
  const [data,set]=useState<Book>()
  const [busy,wait]=useState(false)
  const [error,fail]=useState('')
  const [visible,show]=useState(initialVisibility)
  const guard=useRef(false)
  const sequence=useRef(0)
  const reload=useCallback(async()=>{
    if(guard.current)return
    const token=++sequence.current
    try{
      const {data}=await controlApi.execute<Book&{network?:Network}>({operation:'map_notebook'})
      if(sequence.current!==token)return
      if(!data?.layers?.length||!Array.isArray(data.marks))throw Error('book')
      availability(data.network);set(data);fail('')
    }catch{
      if(sequence.current===token){set(undefined);fail('暂时无法读取我的地点，请刷新后再试。')}
    }
  },[])
  useEffect(()=>{void reload();return()=>{++sequence.current}},[reload])
  async function commit(change:Edit){
    if(!data||guard.current)return false
    guard.current=true
    const token=++sequence.current
    wait(true);fail('')
    const operation_id=crypto.randomUUID()
    try{
      const {data:reply}=await controlApi.execute<{operation_id:string;status:string;book:Book}>({
        operation:'map_edit',operation_id,body:{...change,revision:data.revision,action:'notebook'}
      })
      if(token!==sequence.current)return false
      if(reply?.operation_id!==operation_id||reply.status!=='committed'||reply.book?.revision!==data.revision+1)
        throw Error('receipt')
      set(reply.book)
      return true
    }catch(e){
      const code=normalizeFault(e).code
      if(token===sequence.current){
        if(code==='duplicate_layer')fail('已有同名图层，请换个名称。')
        else if(code==='layer_not_empty')fail('请先移动该图层中的标记。')
        else if(code==='invalid_input')fail('请检查名称、坐标或图层数量。')
        else{set(undefined);fail('保存结果待核对。请刷新我的地点，确认后再操作。')}
      }
      return false
    }finally{guard.current=false;wait(false)}
  }
  return {data,busy,error,commit,reload,visible,show,network,connecting,world,startWorld,stopWorld,mode,setMode,worldNote}
}
export type MapBook=ReturnType<typeof useMapBook>

export function markedStop(mark:Mark,layer?:Layer):Stop{
  return {name:mark.name,xy:mark.point,detail:'我的地点 · '+(layer?.name||'已标记')}
}
export function savedStops(book:MapBook,text:string){
  const needle=text.toLowerCase().trim()
  return (book.data?.marks??[]).map(m=>markedStop(m,book.data?.layers.find(group=>group.id===m.layer)))
    .filter(s=>!needle||(s.name+' '+s.detail).toLowerCase().includes(needle))
}
type PlaceResult={country:Country;crs:string;items:LocalPlace[]}
export async function findPublicPlaces(country:Country,query:string):Promise<Stop[]>{
  const {data}=await controlApi.execute<PlaceResult>({operation:'map_places',country,query})
  if(data.country!==country||data.crs!=='WGS84')throw Error('invalid map')
  return data.items.map(asPlace)
}
