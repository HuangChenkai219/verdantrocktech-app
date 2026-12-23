import {test} from 'node:test'
import assert from 'node:assert/strict'
import {tasks,sources,requestFor,fetchPlans,taskState,allowedSources} from '../src/api/collection-catalog.ts'

test('every collection profile is named, grouped and connected to only its own sources',()=>{
  assert.equal(new Set(tasks.map(t=>t.id)).size,tasks.length)
  assert.equal(new Set(sources.map(s=>s.id)).size,sources.length)
  for(const task of tasks){
    assert.ok(task.title&&task.country&&task.destination&&task.action&&task.scope)
    assert.ok(sources.some(s=>s.tasks.includes(task.id)))
    assert.ok(sources.filter(s=>s.tasks.includes(task.id)).every(s=>s.country===task.country))
  }
  for(const source of sources){
    assert.ok(source.title&&source.use&&source.purpose&&source.grant)
    for(const key of source.tasks)assert.ok(tasks.some(t=>t.id===key))
    if(!source.tasks.length)assert.ok(source.readOnly)
  }
  for(const id of ['cn','vn','myhijau','cidb','cream','bca','acra','query','schedule','wide','identity','overture','osm']){
    assert.ok(tasks.some(t=>t.id===id),id)
  }
  for(const task of tasks.filter(t=>t.kind==='manual')){
    assert.equal(typeof requestFor(task.id,'command').operation,'string')
  }
})

test('commands are explicit, never send an arbitrary source or enable scheduled collection',()=>{
  const req=(id,source,refresh=false)=>requestFor(id,'op',source,refresh)
  assert.deepEqual(req('cn'),{operation:'china_collect',operation_id:'op'})
  assert.equal(req('bca').operation,'bca_collection_start')
  for(const id of ['cidb','cream','myhijau'])assert.equal(req(id).operation,id+'_collect')
  assert.equal(req('myhijau',undefined,true).refresh,true)
  for(const s of ['materials','yellow','provincial','all'])assert.equal(req('vn',s).source,s)
  assert.throws(()=>req('vn','foreign'))
  for(const s of ['schedule','acra','query','unknown'])assert.throws(()=>req(s))
})

test('authorization and latest status are distinct; idle is not a completed run',()=>{
  const grants={vn_materials:{state:'active'},vn_yellowpages:{state:'authorization_expired'}}
  assert.deepEqual(allowedSources(grants),['materials'])
  assert.equal(taskState({state:'idle',rows:0}),'待运行')
  assert.equal(taskState({state:'reading',rows:0}),'运行中')
  assert.equal(taskState({state:'completed',rows:10,result:{failures:2}}),'部分完成')
  assert.equal(taskState(null),'未知')
})

test('read all registered plans across pages and reject stale offsets',async()=>{
  const calls=[]
  const items=await fetchPlans(async offset=>{
    calls.push(offset)
    return {items:[{plan_id:String(offset)}],offset,next_offset:offset===0?1:null}
  })
  assert.equal(items.length,2)
  assert.deepEqual(calls,[0,1])
  await assert.rejects(()=>fetchPlans(async offset=>({items:[],offset,next_offset:offset})))
})


test('new regional collection commands must be registered on the task and source pages',async()=>{
  const {readFile}=await import('node:fs/promises')
  const transport=await readFile(new URL('../src/api/collection-control.ts',import.meta.url),'utf8')
  const announced=[...transport.matchAll(/operation\s*:\s*['"]([a-z_]+(?:_collect|_collection_start))['"]/g)].map(m=>m[1])
  const reachable=tasks.filter(t=>t.kind==='manual').map(t=>requestFor(t.id,'preview').operation)
  assert.deepEqual([...new Set(announced)].sort(),[...new Set(reachable)].sort(),
    'Register the task, market, associated sources and results link in collection-catalog.ts')
  for(const task of tasks.filter(t=>t.kind==='manual')){
    assert.equal(task.destination,'/leads/database?scope='+task.country)
  }
})
