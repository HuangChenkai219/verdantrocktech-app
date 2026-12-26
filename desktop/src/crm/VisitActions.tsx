import {useState} from 'react'
import {Link} from 'react-router-dom'
import {MapPin,ChevronDown,ChevronUp,Route} from 'lucide-react'
import {useConnection,ErrorNotice} from '../api/connection'
import {MapNavigation} from '../api/MapNavigation'
import {mapLink} from '../api/enterprise-map'
import {useCrmRead,type CrmRecord,type CrmPage} from './client'
import type {Customer} from './components'
import {sourceLink} from './access'
import {visitAddress,visitPath} from './visit'

type Association=CrmRecord<{lead_id:string;country_code:string;active:boolean;current_eligible:boolean;directory_visible?:boolean}>

export function VisitActions({customerId,siteId}:{customerId:string;siteId?:string|null}){
  const {session,health}=useConnection()
  const [open,setOpen]=useState(false)
  const customer=useCrmRead<Customer>(open?{operation:'customer',id:customerId}:null)
  const links=useCrmRead<CrmPage<Association>>(open?{operation:'links',customer_id:customerId}:null)
  if(session?.role!=='admin'||health?.startup_profile!=='DEV_LOCAL_NORMAL')return null
  const route=customer.data&&visitPath(customer.data,siteId)
  const address=customer.data&&visitAddress(customer.data,siteId)?.address
  const source=links.data?.items.find(item=>sourceLink(item.value))
  const Expand=open?ChevronUp:ChevronDown
  return <div className="crm-visit">
    <button className="btn btn--sm" aria-expanded={open} onClick={()=>setOpen(!open)}>
      <MapPin size={15}/>拜访地点<Expand size={14} aria-hidden="true"/>
    </button>
    {open&&<>
      <ErrorNotice error={customer.error||links.error}/>
      {customer.loading&&<span>正在核对地址…</span>}
      {customer.data&&(route?<><span>{address}</span><Link className="btn btn--sm" to={route}><Route size={14}/>规划本机路线</Link></>:
        source&&!siteId?<Link className="btn btn--sm" to={mapLink(source.value.lead_id)+'&visit=1'}>在企业地图核对场所</Link>:
        <small>此场所没有可用地址，请先核实。</small>)}
      {source&&(address||!siteId)?<MapNavigation compact id={source.value.lead_id} address={address||undefined}/>:
        !links.loading&&address&&<small>未关联可用于手机导航的正式线索，仅在本机规划。</small>}
    </>}
  </div>
}
