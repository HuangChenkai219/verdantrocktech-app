import {usePageActivity} from '../layouts/page-activity'
import {useEffect,useState} from 'react'
import {api,normalizeFault} from './client'
import {displayRead,dropDisplays} from './display-reads'
import {useConnection} from './connection'
import type {FormalLeadDto,ApiFault,FollowUpStage,FollowUpPriority} from './contracts'
import {connectionIdentity} from '../system/client'
import {eligibleProfile,stages,priorities} from './business-profile'

export const PAGE_SIZE=50
type Item=NonNullable<ReturnType<typeof eligibleProfile>>
type Page={
 items:FormalLeadDto[];total:number|null;next_offset:number|null;partial:boolean
 all_count?:number|null;converted_count?:number|null;industries?:string[]
}
type Filters={
 text?:string;stage?:string;priority?:string;converted?:boolean
 industry?:string;map?:boolean;ids?:string[];offset?:number;markers?:boolean
}
type Result={
 rows:Item[];total:number|null;next:boolean;partial:boolean;all?:number|null
 converted?:number|null;industries:string[]
}
const empty:Result={rows:[],total:0,next:false,partial:false,industries:[]}
const pending=new Map<string,Promise<Result>>()

function project(page:Page){
 const rows=page.items.map(eligibleProfile).filter((v):v is Item=>v!==null)
 if(rows.length!==page.items.length)throw {code:'invalid_api_response'}
 return rows
}

async function readPage(filter:Filters):Promise<Result>{
 const {ids,offset=0}=filter
 const query={
  operation:'formal_leads' as const,country_code:'SG',business_profiles:true,
  text:filter.text?.trim()||undefined,
  stage:filter.stage&&Object.prototype.hasOwnProperty.call(stages,filter.stage)?filter.stage as FollowUpStage:undefined,
  priority:filter.priority&&Object.prototype.hasOwnProperty.call(priorities,filter.priority)?filter.priority as FollowUpPriority:undefined,
  converted_only:filter.converted||undefined,industry:filter.industry||undefined,map_search:filter.map||undefined,
 }
 if(ids!==undefined){
  // Explicit selections are the local favourites or the already verified pin owners.
  // The server checks them anew, under the same restrictions as the directory.
  const items:Item[]=[]
  let partial=false
  let last:Page|undefined
  for(let first=0;first<ids.length;first+=100){
   last=(await api.read<Page>({...query,ids:ids.slice(first,first+100),offset:0,limit:100})).data
   items.push(...project(last))
   partial ||= last.partial
  }
  items.sort((a,b)=>b.admitted_at.localeCompare(a.admitted_at))
  return {rows:filter.markers?items:items.slice(offset,offset+PAGE_SIZE),total:partial?null:items.length,
    next:offset+PAGE_SIZE<items.length,partial,industries:last?.industries??[],all:last?.all_count,converted:last?.converted_count}
 }
 const page=(await api.read<Page>({...query,offset,limit:PAGE_SIZE})).data
 const rows=project(page)
 return {rows,partial:page.partial,total:page.total,next:page.next_offset!==null,
  all:page.all_count,converted:page.converted_count,
  industries:page.industries??Array.from(new Set(rows.map(r=>r.industry)))}
}

// Share simultaneous reads even on older hosts without a display generation.
function request(key:string,filter:Filters){
 const active=pending.get(key)
 if(active)return active
 const work=readPage(filter).finally(()=>{if(pending.get(key)===work)pending.delete(key)})
 pending.set(key,work)
 return work
}

export function useBusinessLeads(filter:Filters, enabled=true){
 const connection=useConnection()
 const activity=usePageActivity()
 const identity=connectionIdentity(connection)
 const allowed=Boolean(enabled&&connection.session?.countries.includes('SG')&&!connection.error)
 const [tick,setTick]=useState(0)
 const [state,setState]=useState<{key:string;data:Result;error?:ApiFault}>()
 const key=JSON.stringify([identity,filter])
 const skip=filter.ids?.length===0
 useEffect(()=>{
  if(!allowed||skip){setState(undefined);return}
  let closed=false
  let timer:number|undefined
  let retried=false
  async function load(){
   await activity.ready();if(closed)return
   try{
    const data=await displayRead(connection.session,'sg:'+key,
      ()=>request(JSON.stringify([key,connection.session?.display_revision]),filter),v=>!v.partial)
    if(closed)return
    setState({key,data})
    timer=window.setTimeout(load,data.partial?2500:120000)
   }catch(e){
    if(closed)return
    const error=normalizeFault(e)
    if(!retried&&error.code==='formal_directory_changing'){
     retried=true
     timer=window.setTimeout(load,300)
     return
    }
    setState({key,data:empty,error})
   }
  }
  if(filter.text)timer=window.setTimeout(load,160)
  else void load()
  return()=>{closed=true;window.clearTimeout(timer)}
  // The serialized key includes all filter fields and the connection identity.
 },[key,allowed,skip,tick,connection.session?.display_revision])
 const current=state?.key===key&&allowed&&!skip?state:undefined
 const data=current?.data??empty
 return {...data,allowed,tick,error:current?.error??connection.error,
  loading:!skip&&!current&&(allowed||connection.checking),
  refresh:()=>{dropDisplays('sg:');pending.delete(JSON.stringify([key,connection.session?.display_revision]));setTick(v=>v+1)}}
}
