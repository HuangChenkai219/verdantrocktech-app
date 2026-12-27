import {collectionCountries,collectionRegions,settingGroups} from './collection-catalog.ts'
import {regionOf,type MappedLead} from './enterprise-map.ts'
import {provinceLabels} from './provinces.ts'

export const provinceZoom=6
export function mapCoverage(rows:MappedLead[]){
  const countries=new Set(collectionCountries)
  const provinces=new Set<string>()
  for(const group of settingGroups){
    const label=collectionRegions[group.id]
    if(label)provinces.add(group.country+':'+label)
  }
  for(const row of rows){
    if(row.country==='sg'||!countries.has(row.country))continue
    const label=regionOf(row)
    if(provinceLabels[row.country].includes(label))provinces.add(row.country+':'+label)
  }
  return {countries,provinces}
}
