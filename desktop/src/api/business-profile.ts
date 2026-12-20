import type {FormalLeadDto,FollowUpStage,FollowUpPriority} from './contracts.ts'
export const addressNames={registered_address:'注册地址',office_address:'办公地址',operating_place:'经营地址',production_facility:'工厂地址'}
export const stages:Record<FollowUpStage,string>={new:'待跟进',contacted:'已联系',qualifying:'跟进核实',waiting:'等待回复',closed:'结束跟进'}
export const priorities:Record<FollowUpPriority,string>={low:'低',normal:'普通',high:'高'}
export function eligibleProfile(row:FormalLeadDto){
 if(!row.complete_profile_admission||!row.name?.trim()||!['prospect','converted'].includes(row.state)||row.country_code!=='SG')return null
 const fields=row.profile_fields?.filter(f=>f.value.trim()&&f.destination_review_id&&f.evidence_id)
 const address=fields?.find(f=>f.field==='address'&&f.address_type&&addressNames[f.address_type])
 const industry=fields?.find(f=>f.field==='company_type')
 const contact=fields?.find(f=>f.field==='business_contact')
 if(!address?.address_type||!industry||!contact)return null
 return {...row,name:row.name.trim(),address:address.value,addressLabel:addressNames[address.address_type],industry:industry.value,contact:contact.value}
}
