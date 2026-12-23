import type {VietnamSource} from './collection-control'
import {useRegionalCollection} from './useRegionalCollection'
import type {MalaysianLead} from './MyHijau'

export type VietnamLead=Omit<MalaysianLead,'cream'|'cidb'> & {country_code:'VN',sources:string[],attribution:string,tax_id?:string}
type Source=Exclude<VietnamSource,'all'>
type Result={
  added:number,enriched:number,existing:number,requests:number,failures:number,notices?:number,
  directory_pages?:number,cached_pages?:number,pending_pages?:number,held?:number,
  yellow?:{pages:number,records:number,local:number,pending:number,denied:boolean},
  provincial?:{pages:number,records:number,local:number,pending:number,cached:number,review:number,excluded:number},
}
type State=Partial<Record<Source,boolean>>&{
  authorized:boolean,items:VietnamLead[],task:{state:string,rows:number,error?:string,result?:Result}
}
export function useVietnam(enabled:boolean,database=false){
  return useRegionalCollection<State>('vietnam_leads',enabled,database)
}
