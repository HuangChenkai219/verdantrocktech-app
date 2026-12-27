import test from 'node:test';
import assert from 'node:assert/strict';
import {CrmFlow,crmFlow} from '../src/crm/flow.ts';
const operation_id='12345678-1234-4234-8234-123456789abc';
const request={operation:'create_customer',operation_id,body:{name:'Independent Customer'}};
const row={id:'customer',kind:'customer',revision:'revision',value:{name:'Independent Customer'},operation_id};
const envelope=data=>({api_version:'lead-http.v1',request_id:'r',data});
const storage=()=>{let pending=null;return {read:()=>pending,save:v=>pending=v};};
test('unknown write reconciles same operation without resubmission',async()=>{let writes=0;const flow=new CrmFlow({execute:async r=>{if(r.operation==='receipt'){assert.equal(r.operation_id,operation_id);return envelope({status:'committed',operation_id,result:row});}writes++;throw {status:0,code:'api_timeout'};}},storage());await flow.submit(request);assert.equal(writes,1);assert.equal(flow.state.receipt.id,'customer');assert.equal(flow.state.pending,null);});
test('missing receipt stays locked after renderer reload and refuses a new key',async()=>{let writes=0;const saved=storage();const client={execute:async r=>{if(r.operation==='receipt')return envelope({operation_id,status:'not_found',result:null});writes++;throw {status:0,code:'api_timeout'};}};const original=new CrmFlow(client,saved);await original.submit(request);const reloaded=new CrmFlow(client,saved);await reloaded.reconcile();await reloaded.submit({...request,operation_id:crypto.randomUUID()});assert.equal(writes,1);assert.ok(reloaded.state.pending);assert.equal(reloaded.state.receipt,null);});
test('forbidden or validation errors are definitive failures without success',async()=>{for(const status of [401,403,409,422]){let writes=0;const flow=new CrmFlow({execute:async()=>{writes++;throw {status,code:'denied'};}},storage());await flow.submit(request);assert.equal(flow.state.pending,null);assert.equal(flow.state.receipt,null);assert.equal(flow.state.error.status,status);assert.equal(writes,1);}});
test('receipt for different operation or record kind cannot unlock pending write',async()=>{for(const invalid of [{...row,operation_id:crypto.randomUUID()},{...row,kind:'opportunity'}]){const flow=new CrmFlow({execute:async()=>envelope(invalid)},storage());await flow.submit(request);assert.ok(flow.state.pending);assert.equal(flow.state.receipt,null);}});
test('storage failure blocks before sending write',async()=>{let writes=0;const flow=new CrmFlow({execute:async()=>{writes++;return envelope(row);}},{read:()=>null,save:()=>{throw Error('storage');}});await flow.submit(request);assert.equal(writes,0);assert.equal(flow.state.error.code,'crm_storage_unavailable');});
test('native save uncertainty queries original status without downloading again',async()=>{let saves=0;const flow=new CrmFlow({execute:async r=>{if(r.operation==='save_status')return envelope({operation_id,state:'saved',id:'export'});saves++;throw {status:0,code:'local_save_unconfirmed'};}},storage());await flow.submit({operation:'save_export',id:'export',operation_id});assert.equal(saves,1);assert.equal(flow.state.pending,null);assert.equal(flow.state.receipt.state,'saved');});
test('unconfirmed save state remains locked',async()=>{const flow=new CrmFlow({execute:async r=>r.operation==='save_status'?envelope({operation_id,state:'unknown'}):Promise.reject({status:0,code:'api_timeout'})},storage());await flow.submit({operation:'save_export',id:'export',operation_id});assert.ok(flow.state.pending);assert.equal(flow.state.receipt,null);});
test('actor transition prevents old operation lookup using new identity',async()=>{const data=new Map();globalThis.sessionStorage={getItem:k=>data.get(k)||null,setItem:(k,v)=>data.set(k,v),removeItem:k=>data.delete(k)};globalThis.localStorage=globalThis.sessionStorage;globalThis.sessionStorage={getItem:()=>null,setItem:()=>{},removeItem:()=>{}};let rejectWrite;let reads=0;const actorA=crmFlow('actor-a',{execute:async r=>{if(r.operation==='receipt'){reads++;return envelope(null);}return new Promise((_,reject)=>{rejectWrite=reject;});}});const pending=actorA.submit(request);crmFlow('actor-b',{execute:async()=>envelope(null)});rejectWrite({status:0,code:'api_timeout'});await pending;assert.equal(reads,0);assert.ok(actorA.state.pending);assert.ok(data.has('d2:crm:pending:actor-a'));});


test('CRM-02 recovers superseding follow-up from its original key without accepting a different plan',async()=>{
  const expected={operation:'change_followup',operation_id,id:'plan',expected_revision:'revision',body:{action:'cancel'}};
  const saved=storage();
  let writes=0;
  let parent='other';
  const client={execute:async r=>{
    if(r.operation!=='receipt'){writes++;throw {status:0,code:'api_timeout'}}
    return envelope({operation_id,status:'committed',result:{...row,kind:'followup',id:'next',value:{supersedes:parent}}})
  }};
  const flow=new CrmFlow(client,saved);
  await flow.submit(expected);
  assert.ok(flow.state.pending);
  const afterRestart=new CrmFlow(client,saved);
  parent='plan';
  await afterRestart.reconcile();
  assert.equal(writes,1);
  assert.equal(afterRestart.state.receipt?.id,'next');
  assert.equal(saved.read(),null);
});

test('a customer batch reconciles the original receipt without resubmitting a delete',async()=>{
  const calls=[]
  const receipt={...row,kind:'customer_batch',value:{action:'recycle',count:2,ids:['a','b']}}
  const client={execute:async r=>{
    calls.push(r.operation)
    assert.equal(r.operation_id,operation_id)
    if(r.operation==='receipt')return envelope({status:'committed',operation_id,result:receipt})
    throw {status:0,code:'api_timeout'}
  }}
  const flow=new CrmFlow(client,storage())
  await flow.submit({operation:'customer_batch',operation_id,body:{action:'recycle',confirmed:true}})
  assert.deepEqual(calls,['customer_batch','receipt'])
  assert.equal(flow.state.pending,null)
  assert.equal(flow.state.receipt.value.count,2)
})
