import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {mapCoverage,provinceZoom} from '../src/api/map-coverage.ts'
import {settingGroups} from '../src/api/collection-catalog.ts'
import {connectDisplays,displayRead,dropDisplays,resetDisplays} from '../src/api/display-reads.ts'

test('map scope is derived from configured markets and established province names',()=>{
  const rows=[{country:'my',address:'Johor Bahru, Johor'},{country:'vn',address:'Hà Nội'},
    {country:'vn',address:'unknown'},{country:'sg',address:'Singapore'}]
  const data=mapCoverage(rows)
  assert.deepEqual(data.countries,new Set(settingGroups.map(g=>g.country)))
  assert.deepEqual([...data.provinces].sort(),['cn:广东省','my:柔佛州','vn:山罗省','vn:河内市'].sort())
  assert(!data.provinces.has('sg:新加坡'))
  assert.equal(provinceZoom,6)
  const atlas=JSON.parse(readFileSync(new URL('../src/api/map-countries.json',import.meta.url)))
  for(const id of ['156','458','704','702']){
    const parts=atlas.filter(([iso])=>iso===id)
    assert(parts.length>0)
    for(const [,rings] of parts)for(const ring of rings){
      assert.deepEqual(ring[0],ring.at(-1))
      for(const [x,y] of ring)assert(Number.isFinite(x)&&Number.isFinite(y)&&Math.abs(x)<=180&&Math.abs(y)<=90)
    }
  }
})

test('country rings never span the canvas across the antimeridian',()=>{
  const atlas=JSON.parse(readFileSync(new URL('../src/api/map-countries.json',import.meta.url)))
  for(const [iso,polygon] of atlas)for(const ring of polygon){
    assert.deepEqual(ring[0],ring.at(-1))
    for(let i=1;i<ring.length;i++){
      assert(Math.abs(ring[i-1][0]-ring[i][0])<=180,iso+' crosses the map at '+ring[i][1])
    }
  }
})

test('display reads coalesce by revision, discard failures, bypass partial results and clear on refresh',async()=>{
  const a={employee_id:'a',role:'admin',countries:['SG'],display_revision:'1',display_until:new Date(Date.now()+5000).toISOString()}
  const b={...a,display_revision:'2'}
  let calls=0
  const request=(s=a)=>displayRead(s,'map:directory',async()=>++calls)
  try{
    connectDisplays(a)
    assert.deepEqual(await Promise.all([request(),request(),request()]),[1,1,1])
    connectDisplays({...a})
    assert.equal(await request(),1)
    dropDisplays('map:')
    assert.equal(await request(),2)
    connectDisplays(b)
    assert.equal(await request(b),3)
    assert.equal(await request(a),4)
    assert.equal(await request({...b,role:'member'}),5)
    assert.equal(await request(b),3)
    dropDisplays()
    await assert.rejects(displayRead(b,'map:directory',async()=>{throw Error('offline')}))
    assert.equal(await displayRead(b,'map:directory',async()=>++calls,()=>false),6)
    assert.equal(await request(b),7)
    resetDisplays()
    assert.equal(await request(b),8)
    connectDisplays({...a,display_until:new Date(0).toISOString()})
    assert.equal(await request(a),9)
    assert.equal(await request(a),10)
  }finally{resetDisplays()}
})
