import {detailLink} from '../api/enterprise-map';
import type {HealthDto,SessionDto} from '../api/contracts';
import type {CrmWrite} from './flow';

type Action = CrmWrite['operation'] | 'lead_preview';
export interface CrmSchema { countries:string[]; actions:Action[]; regional_preview?:boolean }

export function crmCountries(session:SessionDto|null){
  return session?.crm_countries??session?.countries??[];
}

export function allowedCrmActions(
  connection:{session:SessionDto|null;health:HealthDto|null;error:unknown},
  country:string, schema:CrmSchema|null
):ReadonlySet<Action>{
  const {session,health,error}=connection;
  if(error || !health || health.startup_profile==='SAFE_START' || !session ||
    !['sales','admin'].includes(session.role) || !crmCountries(session).includes(country) ||
    !schema?.countries?.includes(country) || !Array.isArray(schema.actions)) return new Set();
  if(!session.countries.includes(country)){
    const allowed=['create_customer','update_customer','create_followup','change_followup'];
    if(session.role==='admin')allowed.push('customer_batch')
    if(schema.regional_preview&&session.role==='admin')allowed.push('lead_preview','link_lead','unlink');
    return new Set(schema.actions.filter(a=>allowed.includes(a)));
  }
  return new Set(schema.actions);
}

export function preferredCountry(countries:string[],requested?:string|null){
  if(requested && countries.includes(requested))return requested;
  return countries.includes('CN')?'CN':countries[0]||'';
}

export function sourceLink(link:{country_code:string;lead_id:string;current_eligible?:boolean;active?:boolean;directory_visible?:boolean}){
  if(!link.active || !link.current_eligible || !link.directory_visible)return null;
  const country=link.country_code.toLowerCase();
  if(country!=='sg'&&country!=='cn'&&country!=='my'&&country!=='vn')return null;
  const prefix=country==='sg'?'':country+':';
  if(!link.lead_id.startsWith(prefix)||!/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/.test(link.lead_id.slice(prefix.length)))return null;
  return detailLink({country,id:link.lead_id});
}
