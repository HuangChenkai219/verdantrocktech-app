import test from 'node:test';
import assert from 'node:assert/strict';
import {createElement as h} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {StaticRouter} from 'react-router-dom/server.js';
import {createServer} from 'vite';
import {fileURLToPath} from 'node:url';

test('CRM-01: route and authority use the current session and host',async()=>{
 const vite=await createServer({
   root:fileURLToPath(new URL('../',import.meta.url)),configFile:false,
   server:{middlewareMode:true,hmr:false,watch:null},optimizeDeps:{noDiscovery:true,include:[]},
   appType:'custom',esbuild:{jsx:'automatic'},
   plugins:[{name:'crm-test-context',enforce:'pre',transform(code,id){
     if(id.endsWith('/src/api/connection.tsx'))return code+'\nexport {Context as TestContext};';
   }}]
 });
 try{
   const {TestContext}=await vite.ssrLoadModule('/src/api/connection.tsx');
   const {CountrySelect}=await vite.ssrLoadModule('/src/crm/components.tsx');
   const session={employee_id:'fixture',role:'admin',countries:['SG']};
   const context={session,health:{startup_profile:'DEV_LOCAL_NORMAL'},checking:false,generation:1,error:null};
   const render=child=>renderToStaticMarkup(h(TestContext.Provider,{value:context},
     h(StaticRouter,{location:'/customers/database'},child)));
   const selected=render(h(CountrySelect,{country:'SG',onChange:()=>{}}));
   assert.match(selected,/中国大陆.*未授权/);
   assert.match(selected,/新加坡/);
   const {countries,countryLabels}=await vite.ssrLoadModule('/src/api/lead-routes.ts');
   for(const key of countries)assert.ok(selected.includes(countryLabels[key]),key);
   assert.match(selected,/马来西亚.*未授权/);
   assert.match(selected,/越南.*未授权/);
   const {allowedCrmActions,preferredCountry,sourceLink}=await vite.ssrLoadModule('/src/crm/access.ts');
   const {markChoice}=await vite.ssrLoadModule('/src/api/LeadCustomerPanel.tsx');
   const ordinary={country_code:'CN',eligible:true,preview_revision:'current',permitted_prefills:{name:'示例企业'},
     duplicate_candidates:{reliable_identifier:[],name_only:[],partial:false}};
   assert.equal(markChoice('CN',ordinary),'create');
   assert.equal(markChoice('SG',ordinary),'review');
   assert.equal(markChoice('CN',{...ordinary,eligible:false}),'review');
   assert.equal(markChoice('CN',{...ordinary,current_link:{value:{customer_id:'a'}}}),'open');
   assert.equal(markChoice('CN',{...ordinary,duplicate_candidates:{...ordinary.duplicate_candidates,reliable_identifier:[{id:'a'}]}}),'link');
   assert.equal(markChoice('CN',{...ordinary,duplicate_candidates:{...ordinary.duplicate_candidates,name_only:[{id:'b'}]}}),'review');
   const grants={countries:['SG','CN'],actions:['create_followup','link_lead','lead_preview','unlink']};
   assert.equal(preferredCountry(['SG','CN']),'CN');
   assert.equal(preferredCountry(['SG'],'CN'),'SG');
   assert.equal(preferredCountry(['SG','CN'],'SG'),'SG');
   assert.equal(preferredCountry([]),'');
   assert.deepEqual([...allowedCrmActions(context,'CN',grants)],[]);
   const crmSession={...session,crm_countries:['CN','SG','MY','VN']};
   const daily=allowedCrmActions({...context,session:crmSession},'CN',
     {...grants,actions:[...grants.actions,'create_customer','update_opportunity','create_export','change_followup']});
   assert.deepEqual([...daily].sort(),['change_followup','create_customer','create_followup']);
   assert.deepEqual(session.countries,['SG']);
   const scopedSelect=sharedOnly=>renderToStaticMarkup(h(TestContext.Provider,{value:{...context,session:crmSession}},
     h(CountrySelect,{country:'SG',sharedOnly,onChange:()=>{}})));
   assert.doesNotMatch(scopedSelect(false),/未授权/);
   assert.match(scopedSelect(true),/中国大陆.*未授权/);
   assert.deepEqual([...allowedCrmActions(context,'SG',null)],[]);
   assert.deepEqual([...allowedCrmActions({...context,session:{...session,role:'readonly'}},'SG',grants)],[]);
   assert.deepEqual([...allowedCrmActions({...context,health:{startup_profile:'SAFE_START'}},'SG',grants)],[]);
   const actions=allowedCrmActions(context,'SG',grants);
   assert.ok(actions.has('create_followup') && actions.has('link_lead'));
   assert.ok(!actions.has('create_customer') && !actions.has('create_export') && !actions.has('create_opportunity'));
   const record={active:true,current_eligible:true,directory_visible:true,country_code:'SG',lead_id:'12345678-1234-4111-8111-111111111111'};
   assert.equal(sourceLink({...record,directory_visible:false}),null);
   assert.equal(sourceLink(record),'/leads/database?scope=sg&focus='+record.lead_id);
   assert.equal(sourceLink({...record,current_eligible:false}),null);
   assert.equal(sourceLink({...record,active:false}),null);
   assert.equal(sourceLink({...record,country_code:'CN'}),null);
   for(const cc of ['CN','MY','VN']){
     const lead_id=cc.toLowerCase()+':'+record.lead_id;
     assert.equal(sourceLink({...record,country_code:cc,lead_id}),
       '/leads/database?scope='+cc.toLowerCase()+'&focus='+encodeURIComponent(lead_id));
     assert.equal(sourceLink({...record,lead_id}),null);
   }
   const transfer=allowedCrmActions({...context,session:crmSession},'CN',{...grants,regional_preview:true});
   assert(transfer.has('lead_preview')&&transfer.has('link_lead')&&transfer.has('unlink'));
   for(const [file,expected] of [
     ['CustOverviewPage','客户新增趋势'],['CustDatabasePage','搜索客户'],
     ['CustFollowPage','跟进视图'],['CustOppsPage','商机视图'],['CustAnalysisPage','客户行业分布']
   ]){
     const {default:Page}=await vite.ssrLoadModule('/src/pages/customers/'+file+'.tsx');
     const html=render(h(Page));
     assert.ok(html.includes(expected),file+' should provide '+expected);
     assert.doesNotMatch(html,/未接线|CRM操作号|商机编号|客户编号/);
     if(['CustOverviewPage','CustAnalysisPage'].includes(file)){
       assert.match(html,/wb-stats metric-strip/);
       assert.match(html,/未知|统计中/);
       assert.doesNotMatch(html,/wb-stat__value[^>]*>0</);
     }
   }
 }finally{await vite.close()}
});

test('CRM-02 route uses only a customer key and a site key, never a raw address',async()=>{
 const {visitPath}=await import('../src/crm/visit.ts');
 const row={id:'11111111-1111-4111-8111-111111111111',value:{country_code:'CN',address:'Contact street',
   sites:[{id:'22222222-2222-4222-8222-222222222222',address:'Factory street'}]}};
 const site=row.value.sites[0].id;
 const path=visitPath(row,site);
 assert.equal(path,'/leads/map?crm='+row.id+'&site='+site);
 assert.equal(visitPath(row,'other'),null);
 assert.equal(visitPath({...row,value:{...row.value,provenance:{kind:'lead_projection',source_fields:['address']}}}),null);
 assert.equal(visitPath({...row,value:{...row.value,address:''}}),null);
 assert.equal(visitPath({...row,value:{...row.value,source_status:'restricted',address:''}},site),path);
});

test('CRM-02 moves the alert with a changed appointment without retaining the old time',async()=>{
 const {moveReminder}=await import('../src/crm/reminder.ts');
 const old='2027-01-03T10:00',alert='2027-01-03T09:30';
 assert.equal(moveReminder(old,alert,'2027-01-06T08:15'),'2027-01-06T07:45');
 assert.equal(moveReminder(old,old,'2027-01-07T00:10'),'2027-01-07T00:10');
 assert.equal(moveReminder(old,'','2027-01-08T14:00'),'');
 assert.equal(moveReminder(old,alert,''),'');
});
