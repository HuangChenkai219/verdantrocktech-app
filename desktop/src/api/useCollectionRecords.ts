import {useEffect,useState} from 'react'
import {controlApi} from './control-client'
import {normalizeFault} from './client'
import {useConnection} from './connection'
import {allRecords,type RecordPage,type Section,type RecordRow} from './collection-records'
import type {ApiFault} from './contracts'

type View={rows?:RecordRow[];loading:boolean;error?:ApiFault}
export function useCollectionRecords(section:Section,revision:number,active=true){
  const connection=useConnection()
  const [view,update]=useState<View>({loading:true})
  useEffect(()=>{
    if(!active)return
    let closed=false
    update({loading:true})
    const load=()=>allRecords(async offset=>{
      if(closed)throw Error('superseded')
      const reply=await controlApi.execute<RecordPage>({operation:'collection_records',section,offset})
      return reply.data
    })
    async function read(){
      try{
        let rows:RecordRow[]
        try{rows=await load()}
        catch(e){
          // A run may have arrived between pages. Retry a changed read once,
          // but never retry a denied request or render an incomplete prefix.
          if(closed||!(e instanceof Error))throw e
          rows=await load()
        }
        if(!closed)update({rows,loading:false})
      }catch(e){if(!closed)update({error:normalizeFault(e),loading:false})}
    }
    if(connection.error)update({error:connection.error,loading:false})
    else if(connection.session)void read()
    return ()=>{closed=true}
  },[section,revision,active,connection.session?.employee_id,connection.generation,connection.error])
  return view
}
