// Render the real navigation graph. No WebView, test database or API is needed.
import test from 'node:test';
import assert from 'node:assert/strict';
import {createElement as h} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {Routes,Route} from 'react-router-dom';
import {StaticRouter} from 'react-router-dom/server.js';
import {createServer} from 'vite';
import {fileURLToPath} from 'node:url';

test('active sidebar and MyHIJAU result resolve to the same business database',async()=>{
 const root=fileURLToPath(new URL('../',import.meta.url));
 const vite=await createServer({
   root,configFile:false,server:{middlewareMode:true,hmr:false,watch:null},
   optimizeDeps:{noDiscovery:true,include:[]},appType:'custom',
   esbuild:{jsx:'automatic'},
   plugins:[{name:'test-connection-context',enforce:'pre',transform(code,id){
     if(id.endsWith('/src/api/connection.tsx'))return code+'\nexport {Context as SessionUnderTest};';
   }}],
 });
 try{
   const {NAV_ITEMS}=await vite.ssrLoadModule('/src/config/nav.ts');
   const {SessionUnderTest}=await vite.ssrLoadModule('/src/api/connection.tsx');
   const {MyHijau}=await vite.ssrLoadModule('/src/api/MyHijau.tsx');
   const {Vietnam}=await vite.ssrLoadModule('/src/api/Vietnam.tsx');
   const {BusinessLeads}=await vite.ssrLoadModule('/src/api/BusinessLeads.tsx');
   const {AppLayout}=await vite.ssrLoadModule('/src/layouts/AppLayout.tsx');
   const {Sidebar}=await vite.ssrLoadModule('/src/layouts/Sidebar.tsx');
   const module=NAV_ITEMS.find(n=>n.path==='/leads');
   const entries=module?.items?.filter(n=>n.path==='database')??[];
   assert.equal(entries.length,1,'Expected a single live leads database route');
   assert.equal(entries[0].page,BusinessLeads,'Sidebar is pointing at a retired database implementation');
   const session={employee_id:'session-test',role:'admin',countries:['SG'],
     startup_counts:{formal_leads:71,converted_leads:3}};
   function render(location,profile='DEV_LOCAL_NORMAL',child=null){
     const value={session,health:{startup_profile:profile},generation:1,checking:false,error:null};
     return renderToStaticMarkup(h(SessionUnderTest.Provider,{value},
       h(StaticRouter,{location},child??h(Routes,null,h(Route,{path:module.path+'/*',element:h(module.page)})))));
   }
   const workbench=NAV_ITEMS.find(n=>n.path==='/workbench');
   const startup=render('/workbench','DEV_LOCAL_NORMAL',h(workbench.page));
   assert.doesNotMatch(startup,/>71<\/div>/,'A single-country startup count must never appear as the workbench total');
   assert.match(startup,/正式线索.*统计中/);
   assert.match(startup,/已转客户.*>3<\/div>/);
   assert.doesNotMatch(render('/workbench','DEV_LOCAL_NORMAL',h(AppLayout)),/class="region"/);
   assert.match(render('/leads/tasks'),/新建任务/);
   for(const mini of [false,true]){
     const sidebar=render('/leads/database','DEV_LOCAL_NORMAL',
       h(Sidebar,{nav:{mini,open:['/leads','/customers'],pins:[]},save:()=>{}}));
     assert.doesNotMatch(sidebar,/<input\b|搜索页面|Control\+k|匹配页面/);
     assert.match(sidebar,/href="#?\/workbench"/);
     assert.match(sidebar,/aria-label="线索采集"/);
   }
   const vn=render('/leads/tasks','DEV_LOCAL_NORMAL',h(Vietnam));
   assert.match(vn,/越南一键采集/);
   assert.match(vn,/href="\/leads\/database\?scope=vn"/);
   assert.match(render('/leads/database?scope=vn'),/国家筛选[^>]*>越南/);
   assert.match(render('/leads/database?scope=my,vn'),/已选 2 国/);
   const result=render('/leads/tasks','DEV_LOCAL_NORMAL',h(MyHijau));
   assert.match(result,/CIDB 建材认证/);
   assert.match(result,/CIDB 一键采集/);
   assert.match(result,/CREAM 与官网补全/);
   const href=result.match(/href="([^"]+)"[^>]*>查看马来西亚正式线索</)?.[1];
   assert.ok(href,'No results link on collection task');
   assert.equal(href,'/leads/database?scope=my','Preserve existing result deep links');
   assert.match(render(href+'&view=all'),/data-my-directory/);
   const actual=render(href);
   assert.match(actual,/data-my-directory/,'Task link missed MyHIJAU in the active database');
   assert.match(actual,/搜索企业/);
   assert.match(actual,/国家筛选[^>]*>马来西亚/);
   assert.doesNotMatch(actual,/ACRA 登记候选|暂无可展示的完整企业资料/);
   const main=render('/leads/database');
   assert.doesNotMatch(main,/data-my-directory/);
   assert.match(main,/搜索企业/);
   assert.match(main,/国家筛选[^>]*>全部国家/);
   assert.ok(main.indexOf('国家筛选')<main.indexOf('跟进状态筛选'));
   assert.ok(main.indexOf('行业分类筛选')>main.indexOf('国家筛选'));
   for(const label of ['全部行业','商品与工程混凝土','管桩与离心制品','预制构件与混凝土制品','水泥与胶凝材料','砂浆与水泥基建材','专项工程应用'])assert.ok(main.includes(label));
   assert.doesNotMatch(main,/矿物掺合料与资源化|材料供应及渠道/);
   assert.doesNotMatch(main,/新加坡线索|马来西亚线索/);
   assert.match(render('/leads/database?scope=sg&stage=new'),/国家筛选[^>]*>新加坡/);
   assert.match(render('/leads/database?scope=sg,my'),/国家筛选[^>]*>已选 2 国/);
   assert.match(render('/leads/database?scope=sg,my,vn'),/国家筛选[^>]*>已选 3 国/);
   assert.match(render('/leads/database?scope=sg,my,vn,cn'),/国家筛选[^>]*>全部国家/);
   assert.match(render('/leads/database?scope=my,cn'),/国家筛选[^>]*>已选 2 国/);
   const cn=render('/leads/database?scope=cn');
   assert.match(cn,/国家筛选[^>]*>中国大陆/);
   assert.match(cn,/省份筛选/);
   assert.match(main,/城市筛选/);
   assert.doesNotMatch(render('/leads/database?scope=vn'),/省份筛选|城市筛选/);
   assert.match(render('/leads/database?scope=cn&city=湛江市'),/value="湛江市" selected/);
   assert.doesNotMatch(cn,/data-my-directory|当前无权查看/);
   assert.match(render('/leads/database?scope=cn','SAFE_START'),/当前无权查看/);
   const {China}=await vite.ssrLoadModule('/src/api/China.tsx');
   const china=render('/leads/tasks','DEV_LOCAL_NORMAL',h(China));
   assert.match(china,/<button[^>]*disabled[^>]*>中国大陆一键采集<\/button>/);
   assert.match(china,/href="\/leads\/database\?scope=cn"/);
   for(const path of ['/leads/database',href]){
     const shell=render(path,'DEV_LOCAL_NORMAL',h(AppLayout));
     assert.match(shell,/<h1>线索数据库<\/h1>/);
     assert.doesNotMatch(shell,/class="region"/);
   }
   assert.match(render('/leads/tasks','DEV_LOCAL_NORMAL',h(AppLayout)),/class="region"/);
   assert.doesNotMatch(render(href,'SAFE_START'),/data-my-directory/);
 }finally{await vite.close();}
});
