import test from 'node:test'
import assert from 'node:assert/strict'
import {deviceStart,asPlace} from '../src/api/driving.ts'
import {filterMap,blankFilters,visibleLocations} from '../src/api/enterprise-map.ts'
import {roadStops,waypoint,validJourney,journeyTime,journeyLength,findStops} from '../src/api/driving.ts'

const street={lon:106.3,lat:12.5,source:'OSM',address:'Đường Số 3',crs:'WGS84',precision:'street',
  road_level:'road',route_key:'a'.repeat(64)}
test('only explicit single-use fixes or selected public places give local routing coordinates',async()=>{
  const fix=(accuracy)=>({getCurrentPosition:(success,err,opt)=>{
    assert.equal(opt.maximumAge,0)
    success({coords:{longitude:113.3,latitude:22.1,accuracy},timestamp:Date.now()})
  }})
  const current=await deviceStart(fix(45))
  assert.equal(current.device,true)
  assert.deepEqual(waypoint(current),{point:[113.3,22.1]})
  await assert.rejects(deviceStart(fix(5000)),/coarse/)
  for(const code of [1,2,3])await assert.rejects(deviceStart({getCurrentPosition:(_,fail)=>fail({code})}))
  await assert.rejects(deviceStart(undefined))
  const place={name:'示例酒店',address:'示例路2号',region:'广东省 · 珠海市',point:[113.48,22.24]}
  assert.deepEqual(waypoint(asPlace(place)),{point:place.point})
  assert.throws(()=>asPlace({...place,point:[22,113]}))
})
const company={id:'vn:enterprise',name:'Công ty A',country:'vn',city:'',locations:[
  {...street,precision:'place',route_key:null,road_level:null},street,
  {...street,road_level:'address',precision:'address',route_key:'b'.repeat(64),address:'Số 8'}]}
test('routing uses only current road-qualified locations, preserves multiple sites, and sends no business fields',()=>{
  const all=[company,{...company,id:'no-road',locations:[company.locations[0]]}]
  const rows=filterMap(all,{...blankFilters,status:'routable'},null)
  assert.equal(rows.length,1)
  assert.equal(visibleLocations(rows,null,'routable').length,2)
  const options=roadStops(all)
  assert.equal(options.length,2)
  assert.equal(findStops(options,'duong so')[0].name,company.name)
  assert.equal(findStops(options,'cong ty').length,2)
  assert.deepEqual(waypoint(options[0]),{id:company.id,site:street.route_key})
  assert.deepEqual(waypoint({xy:[106,12]}),{point:[106,12]})
  assert.equal(roadStops([{...company,locations:[{...street,route_key:undefined}]}]).length,0)
})
test('directions require a complete connected indexed track, time and offsets',()=>{
  const track={crs:'WGS84',live_traffic:false,metres:4026,seconds:304,offsets:[0,38],
    geometry:[[113,22],[113.01,22.01],[113.02,22.02]],
    steps:[{instruction:'直行',roads:[],from_index:0,to_index:1,metres:1026,seconds:94},
           {instruction:'左转',roads:['测试路'],from_index:1,to_index:2,metres:3000,seconds:210}]}
  assert.ok(validJourney(track))
  for(const props of [{crs:'other'},{geometry:[]},{geometry:[[113,22],[null,22],[114,22]]},
    {steps:track.steps.slice(0,1)},{steps:[track.steps[1]]},{seconds:-1},{metres:0},{offsets:[0,501]}])
    assert.equal(validJourney({...track,...props}),false)
  assert.equal(journeyLength(4026),'4.03 公里')
  assert.equal(journeyLength(273),'273 米')
  assert.equal(journeyTime(3660),'1 小时 1 分钟')
  assert.equal(journeyTime(19),'不到 1 分钟')
})
