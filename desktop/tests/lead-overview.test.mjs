import assert from 'node:assert/strict'
import {test} from 'node:test'
import {computeOverview,activeTasks,chartGeometry,previousTasks} from '../src/api/overview-data.ts'

const days=Array.from({length:30},(_,i)=>({date:'2026-11-'+String(i+1).padStart(2,'0'),count:i>=23?i-23:0}))
const full={total:100,partial:false,countries:{sg:5,cn:29,my:63,vn:3},days}

test('visible countries, trend, totals and percentages are from one snapshot',()=>{
  const r=computeOverview(full)
  assert.deepEqual(r.countries.map(x=>x.code),['my','cn','sg','vn'])
  assert.equal(r.today,6)
  assert.equal(r.week,21)
  assert.equal(r.countries[0].share,63)
  assert.equal(computeOverview({...full,days:null}).week,null)
  assert.equal(computeOverview({total:null,partial:true}),null)
  for(const bad of [{total:70},{countries:{sg:100,other:0}},{days:days.slice(1)},{days:[days[1],...days.slice(1)]}]){
    assert.throws(()=>computeOverview({...full,...bad}))
  }
})

test('empty periods, spikes, and single-region zero counts stay meaningful',()=>{
  const zero=days.map(d=>({...d,count:0}))
  const r=computeOverview({total:0,partial:false,countries:{sg:0},days:zero})
  assert.equal(r.today,0);assert.equal(r.countries[0].share,0)
  for(const range of [7,30]){
    const g=chartGeometry(zero,range)
    assert.equal(g.points.length,range)
    assert.ok(g.max>0&&g.points.every(p=>p.y===100))
    const peak=chartGeometry([...zero.slice(0,29),{...zero[29],count:999}],range)
    assert.ok(peak.max>=999&&peak.points[range-1].y>=0)
    assert.equal(peak.points[0].x,0)
    assert.equal(peak.points[range-1].x,100)
  }
})

test('worker and regional runs are not counted twice; previous tasks are ordered by real write time',()=>{
  assert.equal(activeTasks(1,{bca:{state:'reading'},cn:{state:'collecting'},acra:{state:'running'},vn:{state:'blocked'}}),2)
  assert.equal(activeTasks(null,{}),null)
  assert.equal(activeTasks(1,undefined),null)
  const rows=previousTasks({cn:{at:'2026-10-06T08:00:00+08:00',added:0,enriched:1},vn:{at:'2026-10-06T04:00:00Z',added:1,enriched:0}})
  assert.deepEqual(rows.map(r=>r.id),['vn','cn'])
  assert.equal(rows[1].added,0)
})
