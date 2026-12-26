import type {MalaysianLead} from './MyHijau'
import type {ChinaLead} from './China'

import type {CompanyInfo} from './LeadCustomerPanel'
export type RegionalLead=CompanyInfo & MalaysianLead & Pick<ChinaLead,'uscc'|'sites'|'phones'|'evidence_type'|'province'|'city'|'cities'> & {
  country_code?:'MY'|'VN'|'CN',sources?:string[],attribution?:string,tax_id?:string
  website?:string;site_types?:Record<string,string>
}

export const guangdongCities=['珠海市','深圳市','广州市','佛山市','中山市','阳江市','云浮市','湛江市']

export function listedCities(row:RegionalLead){
  return [...new Set([row.city,...(row.cities??[])].filter((city):city is string=>!!city))]
}

export function matchesRegion(row:RegionalLead,province:string,city:string){
  if(!province&&!city)return true
  return row.country_code==='CN'&&row.province===province&&(!city||listedCities(row).includes(city))
}

export function regionalRow(row:RegionalLead){
  const country=row.country_code==='CN'?'cn':row.country_code==='VN'?'vn':'my'
  return {
    id:country+':'+row.enterprise_id,
    country,
    name:row.name,
    addressLabel:row.address_type,
    address:row.address,
    industry:row.company_type,
    contact:[...new Set([row.phone,...(row.phones??[]),row.email].filter(Boolean))].join(' · '),
    freshness:row.freshness,
    regional:row,
  } as const
}

export function matchesRegional(row:RegionalLead,needle:string){
  const phones=[row.phone,...(row.phones??[])]
  const fields=[row.name,row.address,row.company_type,row.product,row.email,row.website,row.tax_id,row.uscc,...phones,...(row.sites??[])]
  if(fields.some(value=>value?.toLowerCase().includes(needle)))return true
  if(row.country_code!=='CN'||!/^\+?[\d ()（）-]+$/.test(needle))return false
  const digits=needle.replace(/\D/g,'')
  return !!digits&&phones.some(phone=>phone?.replace(/\D/g,'').includes(digits))
}
