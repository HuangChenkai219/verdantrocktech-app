import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import {usePageActivity} from '../layouts/page-activity'
import { connectDisplays,resetDisplays } from './display-reads'
import { api, normalizeFault } from "./client";
import type { ApiFault, HealthDto, ReadRequest, SessionDto } from "./contracts";

interface ConnectionState { session:SessionDto|null; health:HealthDto|null; error:ApiFault|null; checking:boolean; generation:number; reconnect:()=>void }
const Context=createContext<ConnectionState>({session:null,health:null,error:null,checking:true,generation:0,reconnect:()=>{}});
export function ConnectionSnapshot({active,children}:{active:boolean;children:ReactNode}){
  const connection=useContext(Context)
  const snapshot=useRef(connection)
  if(active)snapshot.current=connection
  return <Context.Provider value={snapshot.current}>{children}</Context.Provider>
}
export function ConnectionProvider({children}:{children:ReactNode}) {
  const [session,setSession]=useState<SessionDto|null>(null);
  const [health,setHealth]=useState<HealthDto|null>(null);
  const [error,setError]=useState<ApiFault|null>(null);
  const [checking,setChecking]=useState(true);
  const [generation,setGeneration]=useState(0);
  const reconnect=useCallback(()=>{resetDisplays();setSession(null);setHealth(null);setError(null);setChecking(true);setGeneration(v=>v+1);},[]);
  useEffect(()=>{
    const invalidate=(event:Event)=>{resetDisplays();setSession(null);setHealth(null);setError((event as CustomEvent<ApiFault>).detail);setChecking(false);};
    window.addEventListener("d13:identity-invalid",invalidate);
    return()=>{resetDisplays();window.removeEventListener("d13:identity-invalid",invalidate)};
  },[]);
  useEffect(()=>{
    let cancelled=false;
    let busy=false;
    const check=async()=>{
      if(busy)return;busy=true;
      try {
        const result=await api.read<SessionDto>({operation:"session"});
        const checked=(result as {desktop_health?:HealthDto}).desktop_health
        const heartbeat=checked??(await api.read<HealthDto>({operation:"health"})).data
        if(!cancelled){
          connectDisplays(result.data)
          setSession(prev=>JSON.stringify(prev)===JSON.stringify(result.data)?prev:result.data)
          setHealth(prev=>JSON.stringify(prev)===JSON.stringify(heartbeat)?prev:heartbeat)
          setError(null)
        }
      } catch(e){if(!cancelled){resetDisplays();setSession(null);setHealth(null);setError(normalizeFault(e));}}
      finally{busy=false;if(!cancelled)setChecking(false);}
    };
    void check();const timer=window.setInterval(check,10000);
    return()=>{cancelled=true;clearInterval(timer);};
  },[generation]);
  return <Context.Provider value={{session,health,error,checking,generation,reconnect}}>{children}</Context.Provider>;
}
export const useConnection=()=>useContext(Context);

export function useRead<T>(request:ReadRequest|null, revalidateMs?:number) {
  const connection=useConnection();
  const page=usePageActivity()
  const key=JSON.stringify(request);
  const [state,setState]=useState<{data:T|null;error:ApiFault|null;loading:boolean;requestId:string;validatedAt?:number}>({data:null,error:null,loading:!!request,requestId:""});
  const [revision,setRevision]=useState(0);
  useEffect(()=>{
    let cancelled=false;
    setState({data:null,error:null,loading:!!request,requestId:""});
    if(!request)return;
    if(connection.error){setState({data:null,error:connection.error,loading:false,requestId:connection.error.request_id});return;}
    if(!connection.session)return;
    let busy=false;
    const refresh=async()=>{
      if(busy)return;
      busy=true;
      try{
        await page.ready();if(cancelled)return
        const result=await api.read<T>(request);
        if(!cancelled)setState({data:result.data,error:null,loading:false,requestId:result.request_id,validatedAt:Date.now()});
      }catch(e){if(!cancelled)setState({data:null,error:normalizeFault(e),loading:false,requestId:""});}
      finally{busy=false;}
    };
    void refresh();
    const timer=revalidateMs===undefined?undefined:window.setInterval(refresh,revalidateMs);
    return()=>{cancelled=true;clearInterval(timer);};
    // Request identity, connection identity and explicit refresh control lifecycle; stale responses never restore old data.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  },[key,connection.generation,connection.session?.employee_id,connection.session?.role,JSON.stringify(connection.session?.countries),connection.error?.code,revision,revalidateMs]);
  return {...state,refresh:()=>setRevision(v=>v+1)};
}

export function ErrorNotice({error}:{error:ApiFault|null}){
 if(!error)return null;
 const offline=error.code==='safe_start_route_unavailable'||error.code==='dev_local_safe_start_read_only'
 const message=error.code==='customer_recycled'?'客户在回收站，请到客户档案恢复后再操作。':offline?'当前为安全模式，请在正常模式下使用此功能。':
 /unknown|receipt|unconfirmed|pending|reconcil/.test(error.code)?'结果尚未确认，请先查询原记录，避免重复提交。':
 error.status===401?'登录已过期，请重新打开工作区。':
 error.status===403?'当前账号没有此操作权限。':
 error.status===409?'资料已有变化，请刷新后重试。':
 error.status===410?'该记录已过期。':
 error.status===422?'请检查填写内容和操作条件。':
 error.status===404?'当前工作区暂未提供这项服务。':
 /timeout/.test(error.code)?'读取超时，请稍后刷新。':'服务暂不可用，请稍后刷新或重新连接。'
 return <div className="notice notice--warning" role="alert" data-api-error={error.code} data-request-id={error.request_id}>{message}</div>
}
export function ConnectionBar(_props:{review?:boolean;configuration?:boolean;control?:boolean;crm?:boolean;material?:boolean;system?:boolean}){
 const c=useConnection()
 if(c.session&&!c.error)return <span hidden data-connection-state="connected"/>
 return <div className="biz-connection" data-connection-state={c.checking?'connecting':'disconnected'}>
 {c.checking?'正在连接工作区…':'工作区连接已断开'}<button className="btn" onClick={c.reconnect}>重新连接</button></div>
}
