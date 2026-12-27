import {test} from 'node:test'
import assert from 'node:assert/strict'
import {companyLayers,customerCoverage,accountMatches,distinctRows,layerView} from '../src/api/company-layers.ts'
import {blankFilters,visibleLocations} from '../src/api/enterprise-map.ts'
import {mapCoverage} from '../src/api/map-coverage.ts'

const point={lon:103.84,lat:1.32,precision:'address',crs:'WGS84',source:'OSM',address:'fixture',verified:false}
const sg={id:'s',country:'sg',address:'sample',name:'Example',locations:[point],sites:[],segments:[]}
const cn={...sg,country:'cn',id:'cn:1',province:'广东省',locations:[]}
const vn={...sg,country:'vn',id:'vn:1',province:'山罗省',locations:[]}
const accounts=[{id:'a',name:'Customer',country:'sg',address:'',sites:[]},{id:'b',name:'Unlocated',country:'sg',address:'',sites:[]}]
const rows=[sg,cn,vn]

test('only an active pointer in the same authorized market joins a customer to map positions',()=>{
  const d=companyLayers(rows,{s:'a','vn:1':'b'},accounts)
  assert.deepEqual(d.totals,{leads:{total:2,located:0},customers:{total:2,located:1}})
  assert.equal(d.rows.find(r=>r.id==='s').customerId,'a')
  assert.deepEqual(d.unlocated.map(c=>c.id),['b'])
  assert.equal(d.rows.find(r=>r.id==='vn:1').customerId,undefined)
  assert.equal(companyLayers(rows,{},accounts).totals.leads.total,3)
  assert.equal(companyLayers(rows,{},accounts).totals.customers.located,0)
  assert.equal(companyLayers(rows,undefined,accounts).totals,null)
  assert.equal(companyLayers(rows,{},undefined).totals,null)
  assert(!('customerId' in sg))
  assert.equal(accountMatches(accounts[1],blankFilters,null),true)
  assert.equal(accountMatches(accounts[1],blankFilters,[100,0,104,10]),false)
  assert.equal(accountMatches(accounts[1],{...blankFilters,status:'routable'},null),false)
})

test('one customer may have several real sites and still counts once',()=>{
  const d=companyLayers([sg,{...sg,id:'s2',locations:[{...point,lon:103.91}]}],{s:'a',s2:'a'},accounts)
  assert.equal(distinctRows(d.rows).length,1)
  assert.equal(visibleLocations(d.rows,null).length,2)
  assert.equal(d.totals.customers.located,1)
  assert.equal(d.totals.leads.total,0)
})

test('customer coverage is independent of collection config, including sites and unknown provinces',()=>{
  const d=companyLayers(rows,{s:'a'},accounts)
  const area=customerCoverage(accounts,d.rows,[])
  assert.deepEqual([...area.countries],['sg'])
  assert.equal(area.provinces.size,0)
  assert(!area.countries.has('cn')&&!area.provinces.has('vn:山罗省'))
  const active=customerCoverage([...accounts,{id:'c',country:'cn',address:'江苏省苏州市',sites:['浙江省杭州市']},
    {id:'d',country:'my',address:'Johor Bahru, Johor',sites:[]},{id:'e',country:'vn',address:'',sites:[]}],d.rows,[])
  assert.deepEqual([...active.provinces].sort(),['cn:江苏省','cn:浙江省','my:柔佛州'].sort())
  assert(active.countries.has('vn'))
  assert.equal(customerCoverage([],[],[]).countries.size,0)
  assert(mapCoverage(rows).countries.has('cn'))
  const outline={country:'cn',label:'广东省',shape:[[[[112,22],[115,22],[115,25],[112,25],[112,22]]]]}
  const a=[{id:'c',country:'cn',address:'',sites:[]}]
  const fresh={...cn,province:'',customerId:'c',locations:[{...point,lon:113,lat:23}]}
  assert(customerCoverage(a,[fresh],[outline]).provinces.has('cn:广东省'))
  assert(!customerCoverage(a,[{...fresh,locations:[{...fresh.locations[0],precision:'locality'}]}],[outline]).provinces.size)
})

test('choosing customers switches coverage, both layers can be hidden or restored',()=>{
  const all={leads:true,customers:true,primary:'leads'}
  const clients=layerView(all,'customers','select')
  assert.deepEqual(clients,{leads:false,customers:true,primary:'customers'})
  const hidden=layerView(clients,'customers','toggle')
  assert(!hidden.leads&&!hidden.customers)
  const leads=layerView(hidden,'leads','toggle')
  assert.equal(leads.primary,'leads')
  assert.equal(layerView(leads,'customers','toggle').primary,'customers')
})

test('reads due while a page is parked wait on one gate and resume on return',async()=>{
  const {pageActivity}=await import('../src/layouts/page-activity.ts')
  const gate=pageActivity()
  assert(gate.visible())
  gate.set(false)
  const first=gate.ready()
  const second=gate.ready()
  assert.equal(first,second)
  let calls=0
  first.then(()=>calls++)
  await Promise.resolve()
  assert.equal(calls,0)
  gate.set(true)
  await second
  assert.equal(calls,1)
  gate.set(false)
  assert.notEqual(gate.ready(),first)
  gate.set(true)
})
