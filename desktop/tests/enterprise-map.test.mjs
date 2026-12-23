import test from 'node:test'
import assert from 'node:assert/strict'
import {filterMap,clusterPins,coverage,siteRank,detailLink,placesFor,visibleLocations,blankFilters,groupAreas,correctionBounds,countryBounds} from '../src/api/enterprise-map.ts'

const point=(lon,lat=22.4,precision='street')=>({lon,lat,precision,crs:'WGS84',source:'OSM',purpose:'registered',verified:false,address:'香洲区示例路1号'})
const items=Array.from({length:128},(_,i)=>({id:'cn:'+i,enterprise_id:String(i),country:'cn',province:'广东省',city:i<100?'珠海市':'深圳市',
  name:'示例企业'+i,address:'广东省测试园区',segments:[i%2?'spun':'mix'],sites:[],locations:i===1?[]:i===2?[point(113.4),point(113.41)]:[point(113.4)]}))

test('manual picking frames the right jurisdiction without fabricating a position',()=>{
  const city={country:'cn',label:'珠海市',shape:[[[[113.1,22.05],[113.6,22.48],[113.4,22.24]]]]}
  const other={...city,country:'vn',shape:[[[[107,17],[108,18]]]]}
  assert.deepEqual(correctionBounds(items[1],[other,city]),[113.1,22.05,113.6,22.48])
  assert.deepEqual(correctionBounds(items[1],[other]),countryBounds.cn)
  assert.deepEqual(placesFor(items[1]),[])
})
test('a region is counted once per unlocated company and creates no pins',()=>{
  const missing=items[1],unknown={...missing,id:'my:3',country:'my',address:'Unconfirmed'}
  const result=groupAreas([missing,missing,unknown,items[2]],[{country:'cn',label:'珠海市',shape:[[[[113.3,22.1],[113.2,22.1],[113.2,22.2],[113.3,22.1]]]]}])
  assert.equal(result.covered,1)
  assert.equal(result.areas[0].count,1)
  assert.deepEqual(result.missing,[unknown])
  assert.deepEqual(visibleLocations([missing,unknown],null),[])
  assert.equal(coverage([missing,unknown]).unlocated,2)
})
test('fine-grained filters display only the selected site',()=>{
  const firm={...items[2],locations:[point(113.31),{...point(113.32,22,'manual'),purpose:'entrance',verified:true}]}
  for(const status of ['street','entrance']){
    const matches=filterMap([firm],{...blankFilters,status},null)
    assert.equal(matches.length,1)
    assert.equal(visibleLocations(matches,null,status).length,1)
  }
  assert.equal(filterMap([firm],{...blankFilters,status:'factory_verified'},null).length,0)
})

test('map owners are not derived from a table page; shares addresses without merging people',()=>{
  const all=filterMap(items,blankFilters,null)
  assert.equal(all.length,128)
  const markers=visibleLocations(all,null)
  assert.equal(markers.length,128)
  assert.equal(new Set(markers.map(p=>p.company.id)).size,127)
  assert.equal(coverage(all).unlocated,1)
  const selected=filterMap(items,{...blankFilters,city:'珠海市',industry:'spun'},null)
  assert.equal(selected.length,50)
  const groups=clusterPins(markers,p=>[p.lon*100000,p.lat*100000])
  assert.equal(groups.length,2)
  assert.equal(groups[0].items.length,127)
  assert.equal(groups[0].items.at(-1).company.id,'cn:127')
  assert.equal(filterMap(items,blankFilters,[113.409,22,113.5,23]).length,1)
  assert.equal(visibleLocations(all,[113.409,22,113.5,23]).length,1)
})

test('country, province, region, company, precision and typed address remain independent',()=>{
  const other={...items[0],id:'vn:1',country:'vn',province:'',city:'',address:'Hà Nội',name:'Nhà Máy A'}
  assert.equal(filterMap([...items,other],{...blankFilters,country:'vn',province:'河内市',text:'nha may'},null).length,1)
  assert.equal(filterMap(items,{...blankFilters,status:'unlocated'},null).length,1)
  assert.equal(filterMap(items,{...blankFilters,status:'exact'},null).length,0)
  assert.equal(siteRank(point(113,22,'address')),'exact')
  assert.equal(siteRank(point(113,22,'company_place')),'approx')
  assert.equal(siteRank(point(113,22,'locality')),'approx')
  assert.equal(siteRank(point(113,22,'place')),'approx')
  assert.equal(siteRank({...point(113),verified:true,precision:'manual'}),'verified')
  assert.equal(detailLink(other),'/leads/database?scope=vn&focus=vn%3A1')
  assert.equal(placesFor({...other,locations:[{...point(112),crs:'GCJ02'},point(999)]}).length,0)
})
