import {detailLink} from '../api/enterprise-map';
import type {HealthDto,SessionDto} from '../api/contracts';
import type {CrmWrite} from './flow';

type Action = CrmWrite['operation'] | 'lead_preview';
export interface CrmSchema { countries:string[]; actions:Action[] }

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
    return new Set(schema.actions.filter(a=>['create_customer','update_customer','create_followup','change_followup'].includes(a)));
  }
  return new Set(schema.actions);
}

export function preferredCountry(countries:string[],requested?:string|null){
  if(requested && countries.includes(requested))return requested;
  return countries.includes('CN')?'CN':countries[0]||'';
}

export function sourceLink(link:{country_code:string;lead_id:string;current_eligible?:boolean;active?:boolean;directory_visible?:boolean}){
  if(!link.active || !link.current_eligible || !link.directory_visible || link.country_code!=='SG' ||
    !/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(link.lead_id))return null;
  return detailLink({country:'sg',id:link.lead_id});
}
