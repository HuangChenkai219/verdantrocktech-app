import {usePageActivity} from '../layouts/page-activity'
import {useEffect,useState} from 'react'
import {useConnection} from './connection'
import {displayRead,dropDisplays} from './display-reads'
import {collectionApi} from './collection-control'

type DirectoryState={task:{state:string}}
export const busy=(value?:DirectoryState)=>!!value&&!['completed','idle','blocked','stopped'].includes(value.task.state)

// Refresh the current task and its authorized projections. Polling never replays a collection.
export function useRegionalCollection<State extends DirectoryState>(
  operation:'vietnam_leads'|'china_leads',enabled:boolean,database=false
){
  const {session}=useConnection()
  const activity=usePageActivity()
  const [data,setData]=useState<State>()
  const [failed,fail]=useState(false)
  const [revision,reload]=useState(0)
  useEffect(()=>{
    if(!enabled){setData(undefined);fail(false);return}
    let closed=false
    let timer:number
    async function read(){
      await activity.ready();if(closed)return
      try{
        const load=()=>collectionApi.execute<State>({operation})
        const response=database?await displayRead(session,operation,load,v=>!busy(v.data)):await load()
        if(closed)return
        setData(response.data)
        fail(false)
        if(busy(response.data)||database)timer=window.setTimeout(read,busy(response.data)?1800:30000)
      }catch{if(!closed){setData(undefined);fail(true)}}
    }
    void read()
    return()=>{closed=true;window.clearTimeout(timer)}
  },[operation,enabled,database,revision,database&&session?.display_revision])
  return {data:enabled?data:undefined,loading:enabled&&!data&&!failed,readError:enabled&&failed,refresh:()=>{dropDisplays(operation);reload(n=>n+1)}}
}
