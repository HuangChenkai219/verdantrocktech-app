import {sessionProfile} from '../system/flow';
import {ChevronRight} from 'lucide-react';
import {NavLink} from 'react-router-dom';
import {useEffect,useState} from 'react';
import {useConnection} from '../api/connection';
import {useSystemRead} from '../system/client';
import type {Employee} from '../system/flow';

/** The indicator describes connection state only. Permissions remain server-side. */
export function DemoStatus({local=false}:{local?:boolean}){
  const {session,health,error,checking}=useConnection();
  const initial=health?.startup_profile==='DEV_LOCAL_NORMAL'?sessionProfile(session?.desktop_profile,session?.employee_id):null;
  const profile=useSystemRead<Employee>(session&&!initial&&!error?{operation:'profile'}:null);
  const [blocked,setBlocked]=useState(false);
  useEffect(()=>{
    const show=()=>setBlocked(true);
    window.addEventListener('d1:external-blocked',show);
    return ()=>window.removeEventListener('d1:external-blocked',show);
  },[]);
  const name=initial?.value.display_name??(profile.data?.id===session?.employee_id?profile.data?.value.display_name:undefined);
  const label=name||session?.role||'工作区';
  const status=checking?'正在连接':error||!session?'未连接':health?.startup_profile==='DEV_LOCAL_NORMAL'?'本机工作区':health?.startup_profile==='SAFE_START'?'安全启动':'隔离 API';
  return <>
    <NavLink to="/settings/account" aria-label="账户设置" className="user-line" data-d1-status={local?'local':'live'} title={label+' · 账户设置'}>
      <span className="avatar">{label.slice(0,1).toUpperCase()}</span>
      <div className="nav-text"><b>{label}</b><small>{status}{local?' · 本地偏好':''}</small></div>
      <ChevronRight className="account-chevron nav-text" size={15} aria-hidden="true"/>
    </NavLink>
    {blocked&&<div className="external-blocked" role="alert">已拦截外部导航，未发送数据。
      <button className="btn" onClick={()=>setBlocked(false)}>关闭</button>
    </div>}
  </>;
}
