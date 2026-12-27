import {usePageActivity} from '../layouts/page-activity'
import {useEffect} from 'react'
import {useConnection} from '../api/connection'
import {useCrmFlow,useCrmRead} from './client'

// One pointer lookup per list, never one request per row. Membership is checked by the host.
export function useLeadLinks(){
 const {health,session}=useConnection()
 const normal=health?.startup_profile==='DEV_LOCAL_NORMAL'&&session?.role==='admin'
 const {state}=useCrmFlow()
 const request=useCrmRead<{items:Record<string,string>}>(normal?{operation:'active_links'}:null)
 const activity=usePageActivity()
 const refresh=()=>{if(activity.visible())request.refresh()}
 useEffect(()=>{
   if(!normal)return
   if(state.completed)request.refresh()
   const timer=window.setInterval(refresh,120000)
   window.addEventListener('focus',refresh)
   return ()=>{window.clearInterval(timer);window.removeEventListener('focus',refresh)}
 },[normal,state.completed])
 const items=request.data?.items
 return {...request,normal,multi:normal&&!!session?.crm_countries,items,count:items?Object.keys(items).length:null,completed:state.completed}
}
