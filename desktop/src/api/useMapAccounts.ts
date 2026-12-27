import {usePageActivity} from '../layouts/page-activity'
import {useEffect,useState} from 'react'
import {useConnection} from './connection'
import {crmApi,type CrmPage} from '../crm/client'
import type {Customer} from '../crm/components'
import {crmCountries} from '../crm/access'
import {countries,type Country} from './lead-routes'
import {displayRead,dropDisplays} from './display-reads'
import type {Account} from './company-layers'

// The existing CRM reader applies the user's markets and field restrictions.
// Retain only the small map projection, never contacts, private notes or raw pages.
async function readAccounts(markets:string[]){
  const items=new Map<string,Account>()
  let offset=0,total:number|undefined
  for(;;){
    const {data}=await crmApi.execute<CrmPage<Customer>>({operation:'customers',country_code:'ALL',offset})
    if(data.partial||data.total==null||total!==undefined&&data.total!==total)throw Error('partial')
    total=data.total
    for(const {id,value:v} of data.items){
      const country=v.country_code.toLowerCase() as Country
      if(!countries.includes(country)||!markets.includes(v.country_code)||!id||items.has(id))throw Error('scope')
      items.set(id,{customerOnly:true,id,country,name:v.name||'名称待核实',address:v.address||'',industry:v.industry||'',
        sites:(v.sites??[]).map(s=>s.address).filter(Boolean)})
    }
    if(data.next_offset===null)break
    if(data.next_offset<=offset||data.next_offset>10000)throw Error('cursor')
    offset=data.next_offset
  }
  if(items.size!==total)throw Error('count')
  return [...items.values()]
}

export function useMapAccounts(enabled:boolean,completed:number){
  const {session,error,generation}=useConnection()
  const activity=usePageActivity()
  const markets=crmCountries(session)
  const scope=JSON.stringify([session?.employee_id,session?.role,markets,generation,completed])
  const [tick,bump]=useState(0)
  const [view,setView]=useState<{scope:string;accounts?:Account[]}>()
  useEffect(()=>{
    if(!enabled||!session||error)return
    let closed=false,timer:number
    async function read(){
      await activity.ready();if(closed)return
      try{
        const accounts=await displayRead(session,'crm:mapAccounts',()=>readAccounts(markets),()=>true,30000)
        if(!closed)setView(old=>old?.scope===scope&&JSON.stringify(old.accounts)===JSON.stringify(accounts)?old:{scope,accounts})
      }catch{if(!closed)setView({scope})}
      if(!closed)timer=window.setTimeout(read,30000)
    }
    void read()
    return()=>{closed=true;window.clearTimeout(timer)}
  },[enabled,scope,session?.display_revision,error,tick])
  const current=enabled&&!error&&view?.scope===scope?view:null
  return {accounts:current?.accounts,failed:!!current&&!current.accounts,
    refresh:()=>{dropDisplays('crm:mapAccounts');bump(n=>n+1)}}
}
