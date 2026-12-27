import {usePageActivity} from '../layouts/page-activity'
import {useCallback,useEffect,useRef,useState} from 'react'
import {collectionApi} from './collection-control'
import {normalizeFault} from './client'
import {useConnection,useRead} from './connection'
import type {ApiFault} from './contracts'
import type {AcraStandingStatus} from './acraAutomation'
import {running,type Grant,type Snapshot,type Summary} from './collection-catalog'

export type BatchStatus=AcraStandingStatus&{batch?:{state:string;actual_requests:number}|null}
type WideStatus={state:string;valid_until?:string;daily_requests:number;used_requests:number;committed_shards?:number}
export function useCollectionDesk({wide:withWide=true}:{wide?:boolean}={}){
  const {session,generation}=useConnection()
  const activity=usePageActivity()
  const [data,setData]=useState<Summary>()
  const [error,setError]=useState<ApiFault|null>(null)
  const [revision,invalidate]=useState(0)
  const version=useRef(0)
  const acra=useRead<BatchStatus>({operation:'acra_batch_status'},30000)
  const wide=useRead<WideStatus>(withWide?{operation:'acra_wide_status'}:null,30000)
  const refresh=useCallback(()=>invalidate(n=>n+1),[])
  useEffect(()=>{
    const current=++version.current
    let timer:number
    const read=async()=>{
      await activity.ready();if(current!==version.current)return
      try{
        const {data:d}=await collectionApi.execute<Summary>({operation:'bca_collection_summary'})
        if(current!==version.current)return
        if(!d?.settings||!Array.isArray(d.usage)||!d.grants||!d.day)throw {code:'invalid_api_response'}
        setData(d);setError(null)
        const busy=Object.values(d.workspace?.tasks??{}).some(running)
        timer=window.setTimeout(read,busy?1800:30000)
      }catch(e){
        if(current===version.current){setError(normalizeFault(e));setData(undefined)}
      }
    }
    void read()
    return ()=>{version.current++;window.clearTimeout(timer)}
  },[revision,generation,session?.employee_id])
  const grants:Record<string,Grant>={...data?.grants,...data?.workspace?.grants,review:{state:'review'},sg_sites:{state:'review'}}
  if(wide.data?.state)grants.sg_wide={state:wide.data.valid_until&&Date.parse(wide.data.valid_until)>Date.now()&&
    !['revoked','authorization_expired','authorization_missing'].includes(wide.data.state)?'active':wide.data.state,
    until:wide.data.valid_until,daily:wide.data.daily_requests}
  if(acra.data)grants.sg_acra=acra.data.standing?
    {state:'active',until:acra.data.standing.valid_until}:{state:'authorization_missing'}
  const states:Partial<Record<string,Snapshot>>={...data?.workspace?.tasks}
  if(acra.data)states.acra={state:acra.data.batch?.state??'idle',rows:0}
  if(wide.data?.state)states.wide={state:wide.data.state,rows:wide.data.committed_shards??0}
  return {data,grants,states,error,acra,wide,refresh}
}

export type Desk=ReturnType<typeof useCollectionDesk>
export const grantName=(grant?:Grant)=>({
  active:'已授权',map:'地图展示',review:'逐次审阅',authorization_expired:'已过期',authorization_revoked:'已撤销',revoked:'已撤销',
  authorization_missing:'未授权',authorization_scope:'范围不符',source_rights:'使用受限',
} as Record<string,string>)[grant?.state??'']??'待核实'
export const displayTime=(value?:string|null)=>value?new Date(value).toLocaleString('zh-CN',{hour12:false}):'—'
