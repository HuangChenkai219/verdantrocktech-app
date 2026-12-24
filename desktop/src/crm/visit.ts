import type {Customer} from './components'
import {countries,type Country} from '../api/lead-routes.ts'

// Routes contain stable IDs only; the destination gets re-read with current scope.
export function visitAddress(row:Customer,site?:string|null){
  const country=row.value.country_code.toLowerCase() as Country
  // Imported addresses must go through the authorized original map destination.
  if(!site&&row.value.provenance?.source_fields?.includes('address'))return null
  const address=site?row.value.sites?.find(s=>s.id===site)?.address:row.value.address
  if(!countries.includes(country)||!address?.trim())return null
  return {country,address:address.trim()}
}
export function visitPath(row:Customer,site?:string|null){
  if(!visitAddress(row,site))return null
  return '/leads/map?crm='+encodeURIComponent(row.id)+(site?'&site='+encodeURIComponent(site):'')
}
