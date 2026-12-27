import test from 'node:test'
import assert from 'node:assert/strict'
import {sources,tasks,settingGroups} from '../src/api/collection-catalog.ts'
import {allRecords,displayStatus,filterRecords,recordTitle,runMetrics,summaryText} from '../src/api/collection-records.ts'

const row=(i,props={})=>({id:String(i),kind:'run',provider:'sg_bca',country:'sg',at:'2026-12-15T10:11:12Z',status:'completed',...props})
test('configuration groups cover every source exactly once and retain every task',()=>{
 const rows=settingGroups.flatMap(g=>g.sources)
 assert.deepEqual(rows.map(s=>s.id).sort(),sources.map(s=>s.id).sort())
 for(const g of settingGroups)assert.ok(g.sources.length&&g.sources.every(s=>s.country===g.country))
 assert.deepEqual([...new Set(rows.flatMap(s=>s.tasks))].sort(),tasks.map(t=>t.id).sort())
})
test('each registered source can be found by its displayed name and country in the journal',()=>{
 const requests=sources.map((s,i)=>row(i,{kind:'request',source:s.id,provider:s.provider,country:s.country,status:'ok'}))
 for(const [i,s] of sources.entries()){
  assert.equal(recordTitle(requests[i]),s.title,s.id)
  const matches=filterRecords(requests,{text:s.title,country:s.country})
  assert.ok(matches.some(r=>r.source===s.id),s.id)
  assert.ok(matches.every(r=>r.country===s.country),s.id)
 }
})
test('full history loads all pages, preserves distinct receipts and rejects missing, duplicate or changed pages',async()=>{
 const values=Array.from({length:1235},(_,i)=>row(i))
 const page=offset=>({offset,items:values.slice(offset,offset+500),total:values.length,next_offset:offset+500<values.length?offset+500:null})
 assert.deepEqual(await allRecords(async offset=>page(offset)),values)
 for(const edit of [{offset:0},{next_offset:null},{items:[values[0]]},{total:700}])
  await assert.rejects(allRecords(async offset=>offset===500?{...page(offset),...edit}:page(offset)))
 const types=[row(1),row(1,{kind:'receipt'})]
 assert.equal((await allRecords(async()=>({offset:0,total:2,items:types,next_offset:null}))).length,2)
})
test('business counts exclude exercises, distinguish closed outcomes, requests and real admissions',()=>{
 const a=row(1,{kind:'receipt',country:'cn',provider:'cn_gd_six',added:0,enriched:1,existing:12,requests:0})
 const b=row(2,{synthetic:true,status:'failed'})
 const c=row(3,{status:'closed_unresolved'})
 const d=row(4,{status:'needs_reconciliation'})
 assert.deepEqual(runMetrics([a,b,c,d]),{business:3,completed:1,partial:0,failed:0,pending:1,closed:1,exercises:1})
 assert.match(summaryText(a),/新增 0 .*补全 1/)
 assert.doesNotMatch(summaryText(row(5)),/新增/)
 assert.match(displayStatus(row(6,{kind:'request',status:'unknown',closed:true})).label,/结案/)
 assert.doesNotMatch(recordTitle(c),/undefined/)
})
test('search matches localized titles, dates, plan identifiers and source details over the entire result',()=>{
 const list=[row(1,{country:'my',provider:'cidb',plan:'match',status:'failed'}),row(2,{provider:'vn_yellowpages',country:'vn'}),row(3,{country:'cn',provider:'cn_gd_six',source:'cn_zs'})]
 assert.equal(filterRecords(list,{text:'马来西亚 cidb'}).length,1)
 assert.equal(filterRecords(list,{country:'vn',text:'黄页'})[0].id,'2')
 assert.equal(filterRecords(list,{text:'中山'})[0].id,'3')
 assert.equal(filterRecords(list,{plan:'match',state:'failed'})[0].id,'1')
 assert.equal(filterRecords(list,{since:'2027-01-01'}).length,0)
 assert.equal(filterRecords(list,{mode:'exercise'}).length,0)
})

test('maintenance and one-shot reservations are not treated as newly created leads',()=>{
 const check=row(1,{kind:'event',action:'check',provider:'lead_refresh',country:'',processed:413,pending:0})
 const planned=row(2,{kind:'change',action:'reserve',country:'my',provider:'cidb',until:'2027-01-01T01:00:00Z'})
 const receipt=row(3,{kind:'receipt',trigger:'maintenance',country:'cn',provider:'cn_gd_readymix',writes:78,requests:3,added:0})
 assert.equal(recordTitle(check),'线索维护检查')
 assert.equal(summaryText(check),'检查 413 家 · 临期 0 家')
 assert.match(recordTitle(planned),/预约核验/)
 assert.equal(recordTitle(receipt),'湛江住建名录')
 assert.equal(summaryText(receipt),'更新 78 家 · 请求 3 次')
 assert.deepEqual(filterRecords([check,planned,receipt],{text:'预约核验',country:'my'}),[planned])
 assert.equal(recordTitle(row(4,{kind:'request',source:'vn_sites',country:'vn'})),'越南企业官网')
})

test('maintenance distinguishes evidence stages, independent failures and unknown legacy rows',()=>{
 const item=row(20,{kind:'request',provider:'cidb',status:'reserved'})
 assert.match(summaryText({...item,stage:'response_interrupted',http:200}),/接收中断/)
 assert.match(summaryText({...item,stage:'send_unknown'}),/发送结果/)
 assert.match(summaryText({...item,stage:'receipt_failed'}),/回执保存失败/)
 assert.match(summaryText({...item,stage:'settlement_failed'}),/账本/)
 assert.match(summaryText({...item,stage:'before_send_failed',status:'network_error'}),/发送前/)
 assert.match(summaryText({...item,stage:'connect_failed',status:'network_error'}),/连接超时/)
 assert.match(summaryText(row(30,{trigger:'maintenance',status:'failed',stages:['write_failed']})),/写回失败/)
 assert.match(summaryText(row(31,{trigger:'maintenance',status:'failed',stages:['write_unknown']})),/写回结果/)
 assert.equal(displayStatus({...item,stage:'response_interrupted',http:200}).state,'pending')
 assert.equal(summaryText(item),'结果未确认，请勿重复发送')
 assert.doesNotMatch(summaryText({...item,stage:'private detail'}),/private/)
})
