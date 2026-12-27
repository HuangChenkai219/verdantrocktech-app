import {usePageActivity} from '../layouts/page-activity'
import {useEffect,useState} from 'react'
import {useConnection} from './connection'
import {normalizeFault} from './client'
import {controlApi} from './control-client'
import {connectionIdentity} from '../system/client'
import type {ApiFault} from './contracts'

type LeadTotal={total:number|null;partial:boolean}

// Session startup counts and /experience/summary belong to one country.
// Never show either as a global total, even during startup or a failed refresh.
export function useLeadTotal(revision:number){
    const activity=usePageActivity()
    const connection=useConnection()
    const enabled=connection.health?.startup_profile==='DEV_LOCAL_NORMAL'&&connection.session?.role==='admin'&&!connection.error
    const token=JSON.stringify([connectionIdentity(connection),connection.health?.startup_profile,revision])
    const [snapshot,setSnapshot]=useState<{token:string;total:number|null;error:ApiFault|null}>()
    useEffect(()=>{
        if(!enabled)return
        let closed=false
        let timer:number|undefined
        async function load(){
            await activity.ready();if(closed)return
            let delay=30000
            try{
                const {data}=await controlApi.execute<LeadTotal>({operation:'workbench_lead_total'})
                if(closed)return
                if(data.partial===true){
                    delay=2500
                    setSnapshot({token,total:null,error:null})
                }else{
                    if(data.partial!==false||data.total==null||!Number.isSafeInteger(data.total)||data.total<0)
                        throw {code:'invalid_api_response'}
                    setSnapshot({token,total:data.total,error:null})
                }
            }catch(error){
                if(closed)return
                setSnapshot({token,total:null,error:normalizeFault(error)})
            }
            timer=window.setTimeout(load,delay)
        }
        void load()
        return ()=>{closed=true;window.clearTimeout(timer)}
    },[enabled,token])
    const current=enabled&&snapshot?.token===token?snapshot:null
    return {enabled,total:current?.total,error:current?.error,loading:enabled&&current?.total==null&&!current?.error}
}
