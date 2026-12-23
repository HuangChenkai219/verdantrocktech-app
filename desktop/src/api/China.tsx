import {useRegionalCollection} from './useRegionalCollection'
import type {MalaysianLead} from './MyHijau'

export type ChinaLead=Omit<MalaysianLead,'cream'|'cidb'> & {
  country_code:'CN'
  sources:string[]
  attribution:string
  uscc?:string
  sites?:string[]
  phones?:string[]
  evidence_type?:string
  province?:string
  city?:string
  cities?:string[]
}

type Result={
  added:number,enriched:number,existing:number,requests:number,failures:number,targets:number,
  writes:number,records:number,duplicates:number,review:number,excluded:number,cached:number,
  online_pages:number,indexed_pages:number
  cities:Record<string,{complete:number,added:number,enriched:number,matched:number}>
}
type State={
  authorized:boolean
  can_collect:boolean
  items:ChinaLead[]
  task:{operation_id?:string,state:string,rows:number,error?:string,result?:Result}
}

export function useChina(enabled:boolean,database=false){
  return useRegionalCollection<State>('china_leads',enabled,database)
}
