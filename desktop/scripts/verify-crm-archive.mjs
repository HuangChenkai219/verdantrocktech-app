// Only run via tests/desktop_crm031_host.py. Real WebView2 UI and Tauri bridge; disposable credentials and DB.
import {createRequire} from 'node:module'
import {spawn} from 'node:child_process'
import {createServer} from 'node:net'
import {once} from 'node:events'
import {fileURLToPath} from 'node:url'
import {basename,resolve,dirname} from 'node:path'
import {mkdir,realpath} from 'node:fs/promises'
import assert from 'node:assert/strict'
const desktop=resolve(dirname(fileURLToPath(import.meta.url)),'..')
const config=await realpath(process.argv[2]),phase=process.argv[3]
const fixture=resolve(dirname(config),'../../..')
assert.match(basename(fixture),/^crm031-[\w-]+$/)
assert.equal(dirname(fixture),resolve(desktop,'../.pytest-tmp'))
assert.equal(basename(config),'desktop-connection.json')
assert(['0','30','90','365'].includes(phase))
const {chromium}=createRequire(resolve(process.env.CODEX_NODE_MODULES,'playwright/package.json'))('playwright')
const perf=process.env.VERDANTROCK_MAP_PERF_TEST==='1'
const directoryTest=process.env.VERDANTROCK_CRM_DIRECTORY_TEST==='1'
const placeTest=process.env.VERDANTROCK_PLACES_TEST==='1'
const pagesTest=process.env.VERDANTROCK_PAGE_TEST==='1'
const refreshTest=process.env.VERDANTROCK_REFRESH_TEST==='1'
const out=resolve(desktop,'../.desktop-tools',perf?(refreshTest?'refresh012':pagesTest?'perf85':placeTest?'perf84':directoryTest?'perf82':'perf81'):process.env.VERDANTROCK_CARD_TEST==='1'?'ui-cards':'','crm031/native')
await mkdir(out,{recursive:true})
const reservation=createServer()
reservation.listen(0,'127.0.0.1')
await once(reservation,'listening')
const port=reservation.address().port
await new Promise(r=>reservation.close(r))
const env={...process.env,VERDANTROCK_D13_CONFIG:config,WEBVIEW2_USER_DATA_FOLDER:resolve(fixture,'profile'),
  WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS:'--remote-debugging-port='+port}
for(const k of ['VERDANTROCK_ACRA_RIGHTS_ROOT','VERDANTROCK_DEV_ROOT','VERDANTROCK_DEV_ROLE','VERDANTROCK_DEV_CANDIDATE'])delete env[k]
const child=spawn(resolve(out,'../bin/verdantrock-desktop.exe'),[],{cwd:desktop,env,stdio:['ignore','ignore','inherit']})
const closed=once(child,'exit')
const delay=ms=>new Promise(r=>setTimeout(r,ms))
let browser,page
let step='connect'
const go=s=>{step=s;console.log(phase,s)}
const failed=[],external=[]
try{
  console.log('Isolated desktop PID',child.pid)
  for(let i=0;i<85&&!browser;i++){
    try{browser=await chromium.connectOverCDP('http://127.0.0.1:'+port,{timeout:2500})}
    catch(e){if(i===10||i===48||child.exitCode!=null)console.log('WebView startup',child.exitCode,String(e.message).slice(0,225));if(child.exitCode!=null)break;await delay(480)}
  }
  assert(browser,'No isolated native WebView')
  const ctx=browser.contexts()[0]
  page=ctx.pages()[0]||await ctx.waitForEvent('page')
  page.on('pageerror',e=>failed.push(e.name))
  await ctx.route('**/*',route=>{
    const url=new URL(route.request().url())
    if(!['tauri.localhost','ipc.localhost'].includes(url.hostname)&&!['data:','ipc:','blob:'].includes(url.protocol)){
      external.push('rejected')
      return route.abort()
    }
    return route.continue()
  })
  page.setDefaultTimeout(15000)
  await page.waitForFunction(()=>location.origin==='http://tauri.localhost'&&!!window.__TAURI_INTERNALS__)
  const exact=(name,scope=page)=>scope.getByText(name,{exact:true}).first()
  const btn=(name,scope=page)=>scope.getByRole('button',{name,exact:true}).first()
  const field=(name,scope=page)=>scope.getByLabel(name,{exact:true})
  const tab=(name,scope=page)=>scope.getByRole('tab',{name,exact:true})
  const drawer=page.getByRole('dialog').last()
  const snap=async name=>{await delay(420);await page.screenshot({scale:'css',path:resolve(out,phase+'-'+name+'.png')})}
  const navigate=async path=>{
    const link=page.locator('[data-route="'+path+'"]').first()
    if(!await link.isVisible())await exact(path.startsWith('/leads')?'线索采集':'客户管理').click()
    await link.click()
  }
  const row=(name,n=0)=>page.locator('.biz-scroll tbody tr').filter({hasText:name}).nth(n)
  const panel=page.locator('.modal:has(.lead-convert)')
  const segment=view=>page.locator('.biz-segments button').filter({hasText:view})
  const count=async n=>segment('已转客户').locator('small').getByText(String(n),{exact:true}).or(
      segment('已转客户').locator('small').filter({hasText:new RegExp('^'+n+'$')})).first().waitFor()
  const n=Number(phase)
  const cn='合成华南管桩',my='MY Fixture Concrete Manufacturing and Industrial Building Systems (Northern Region) SDN. BHD.',vn='VN Fixture Concrete',sg='SG Fixture Concrete'
  await exact('线索采集').waitFor({timeout:35000})
  const visibleTotal=async total=>exact('共 '+total+' 家').waitFor()
  async function list(){
    await navigate('/leads/database')
    await visibleTotal(n===0?5:4)
  }
  const marked=(name)=>row(name).getByText('已转客户',{exact:true})
  async function card(name){
    await row(name).locator('.biz-name').click()
    await drawer.getByRole('heading',{name,exact:true}).waitFor()
    await drawer.locator('.record-footer').waitFor()
    assert.equal(await drawer.locator('.record-sheet').evaluate(el=>el.scrollWidth<=el.clientWidth+1),true)
  }
  async function openCustomer(name){
    await card(name)
    await drawer.getByText('已转客户 · 查看档案').click()
    await tab('来源关联',drawer).waitFor()
  }
  async function mark(name,index,scope){
    go('mark '+index)
    if(!scope)await card(name)
    await btn('标记为客户',drawer.locator('.record-footer')).click()
    await marked(name).waitFor()
    await count(index)
    assert.equal(await panel.count(),0)
    if(!scope)await closeDrawer()
  }
  async function closeDrawer(){
    await btn('关闭',drawer).click()
    await drawer.waitFor({state:'hidden'})
  }
  async function map(){
    await navigate('/leads/map')
    const located=page.locator('.geo-company').filter({hasText:cn}).first()
    await located.waitFor()
    if(perf&&!n){
      go('stable map tiles and pins')
      const stage=page.locator('.geo-container')
      await stage.locator('.leaflet-tile-loaded').first().waitFor()
      await stage.locator('.geo-marker').first().waitFor()
      await delay(700)
      const b=await stage.boundingBox()
      assert(b&&b.width>220&&b.height>210)
      const x=b.x+b.width*.65,y=b.y+b.height*.58
      const original=await stage.locator('.geo-marker').first().elementHandle()
      const canvas=await stage.locator('.leaflet-tile-loaded').first().elementHandle()
      async function pan(from,to){
        await page.mouse.move(from,y)
        await page.mouse.down()
        await page.mouse.move(to,y,{steps:14})
        await delay(130)
        await page.mouse.up()
        await delay(250)
      }
      await pan(x,x-92)
      await pan(x-92,x)
      assert(await original.evaluate(node=>node.isConnected))
      assert(await canvas.evaluate(node=>node.isConnected))
      await btn('缩小地图').click()
      await delay(480)
      await exact('已采集或配置的省州').waitFor()
      await snap('area-detail')
      for(let i=0;i<10&&await exact('已采集或配置的省州').isVisible();i++){
        await btn('缩小地图').click()
        await delay(350)
      }
      await exact('已配置国家').waitFor()
      await snap('countries')
      const mapNode=await stage.elementHandle()
      const sessionsBefore=await page.locator('.leaflet-map-pane').count()
      await list()
      const back=Date.now()
      await navigate('/leads/map')
      await located.waitFor()
      await exact('已配置国家').waitFor()
      await stage.locator('.leaflet-tile-loaded').first().waitFor()
      if(pagesTest){
        assert(await mapNode.evaluate(n=>n.isConnected))
        assert.equal(await page.locator('.leaflet-map-pane').count(),sessionsBefore)
        go('same real map DOM retained across visits')
      }
      go('returned to the same zoom in '+(Date.now()-back)+'ms')
      await btn('放大地图').click()
      await exact('已采集或配置的省州').waitFor()
      await snap('province')
      if(directoryTest){
        // Reproduce the high-latitude view from the dateline regression.
        for(let i=0;i<3;i++){await btn('缩小地图').click();await delay(400)}
        const sx=b.x+b.width*.54,sy=b.y+100
        await page.mouse.move(sx,sy)
        await page.mouse.down()
        await page.mouse.move(sx+150,sy+Math.min(380,b.height-160),{steps:26})
        await delay(180)
        await page.mouse.up()
        await snap('northern-europe')
      }
      go('pan retained original tile and marker, zoom changed scope')
      if(placeTest){
        go('local layers and saved starting points')
        const pane=page.locator('.book-panel')
        await btn('图层').click()
        const online=btn('切换为全球在线地图',pane)
        await btn('切换为离线地图',pane).waitFor()
        await page.locator('.book-online').filter({hasText:'全球在线'}).waitFor()
        assert.equal(await pane.getByText(/今日余量|15 分钟|试用/).count(),0)
        await snap('global-default')
        await btn('切换为离线地图',pane).click()
        await online.click()
        await page.locator('.book-online').filter({hasText:'离线备用'}).waitFor()
        await stage.locator('.leaflet-tile-loaded').first().waitFor()
        await page.locator('.book-online').click()
        await page.locator('.book-online').filter({hasText:'全球在线'}).waitFor()
        go('verified online default, no trial, per-cell fallback and reconnect')
        await btn('添加图层',pane).click()
        await field('图层名称',pane).fill('例行拜访')
        await btn('紫色',pane).click()
        await btn('保存图层',pane).click()
        await btn('隐藏例行拜访',pane).waitFor()
        await btn('企业客户图层',pane).click()
        await exact('客户所在国家').waitFor()
        assert.equal(await page.locator('.geo-company').count(),3)
        await snap('customer-layer')
        await btn('放大地图').click()
        await delay(360)
        await btn('企业线索图层',pane).click()
        assert.equal(await page.locator('.geo-company').count(),2)
        await btn('隐藏企业线索',pane).click()
        assert.equal(await page.locator('.geo-company').count(),0)
        await btn('全部显示',pane).click()
        assert.equal(await page.locator('.geo-company').count(),5)
        await btn('缩小地图').click()
        await delay(350)
        go('customer, lead and hidden layers with linked coverage')
        await snap('layers')
        await btn('搜地点').click()
        await field('搜索地图地点',pane).fill('样例花园')
        await pane.locator('.book-line').filter({hasText:'样例花园北门'}).click()
        await btn('保存到我的地点',pane).click()
        await field('所属图层',pane).selectOption({label:'例行拜访'})
        await field('地点名称',pane).fill('样例出发点')
        await btn('保存标记',pane).click()
        await pane.locator('.book-line').filter({hasText:'样例出发点'}).waitFor()
        await list()
        await navigate('/leads/map')
        await located.waitFor()
        await btn('图层').click()
        await btn('隐藏例行拜访',pane).click()
        await btn('显示例行拜访',pane).click()
        await btn('隐藏例行拜访',pane).waitFor()
        await pane.locator('.book-line').filter({hasText:'样例出发点'}).click()
        await snap('mark')
        await btn('设为起点',pane).click()
        await btn('更换起点 样例出发点').click()
        await field('搜索起点地点').fill('样例花园')
        await page.locator('.drive-choice').filter({hasText:'样例花园北门'}).first().click()
        await btn('确认为起点').click()
        await btn('更换起点 样例花园北门').waitFor()
        await btn('返回企业列表').click()
        await btn('标记地点').click()
        await page.mouse.click(b.x+b.width*.27,b.y+b.height*.55)
        await field('地点名称',pane).fill('手动标记')
        await btn('保存标记',pane).click()
        await pane.locator('.book-line').filter({hasText:'手动标记'}).click()
        await btn('编辑标记',pane).click()
        await btn('删除标记',pane).click()
        await btn('确认删除',pane).click()
        await pane.locator('.book-line').filter({hasText:'样例出发点'}).waitFor()
        await btn('关闭地图工具').click()
        go('verified layer visibility, saved point reload, route start and marker removal')
        await btn('搜地点').click()
        await btn('全球地点',pane).click()
        await field('搜索全球地名',pane).fill('样例公园')
        await delay(500)
        assert.equal(await pane.locator('.world-search .book-line').filter({hasText:'样例公园'}).count(),0)
        await btn('确认发送并查询地标',pane).click()
        await pane.locator('.world-search .book-line').filter({hasText:'样例公园'}).click()
        await btn('设为起点',pane).click()
        await btn('全球搜终点').click()
        await field('终点全球地名').fill('样例博物馆')
        await btn('确认发送并查询地标').click()
        await page.locator('.world-search .book-line').filter({hasText:'样例博物馆'}).click()
        await btn('确认为终点').click()
        await btn('确认发送坐标并规划').click()
        await page.locator('.drive-result').getByText(/全球路线/).waitFor()
        await snap('public-route')
        await btn('返回企业列表').click()
        go('verified separate confirmed global search and car route')
      }
    }
    if(!n){
      await located.click()
      const popup=page.locator('.geo-popup')
      await btn('场所详情',popup).waitFor()
      assert.equal(await popup.getByText(/标记为客户|添加为客户|查看转入条件|查看档案/).count(),0)
      await btn('场所详情',popup).click()
      await drawer.getByText('已转客户 · 查看档案').waitFor()
      await snap('map-location')
      await closeDrawer()
    }
    const item=page.locator('.geo-company').filter({hasText:my}).first()
    await item.click()
    assert.equal(await page.locator('.geo-rows,.geo-popup').getByText(/标记为客户|添加为客户|查看转入条件/).count(),0)
    await drawer.getByText(my,{exact:true}).waitFor()
  }
  await list()
  go('directory and search')
  const query=field('搜索企业')
  await query.fill('合成华南')
  await visibleTotal(1)
  const directory=page.locator('.biz-scroll')
  assert.equal(await directory.getByText(/标记为客户|添加为客户|查看转入条件|查看档案/).count(),0)
  await row(cn).getByRole('button',{name:'收藏'+cn,exact:true}).click()
  assert.equal(await drawer.count(),0)
  await card(cn)
  assert.equal(await btn('已收藏',drawer).getAttribute('aria-pressed'),'true')
  await btn('已收藏',drawer).click()
  await btn('收藏企业',drawer).waitFor()
  await drawer.locator('.company-trace summary').click()
  await drawer.getByText(/首次收录/).first().waitFor()
  if(n>=90)await drawer.getByText(/资料待核实/).first().waitFor()
  await snap('company')
  if(!n)await mark(cn,1,drawer)
  await closeDrawer()
  await query.fill('')
  await visibleTotal(n===0?5:4)
  if(!n){
    await snap('list')
    await card(my)
    await drawer.getByRole('heading',{name:my,exact:true}).waitFor()
    await drawer.evaluate(el=>el.style.width='375px')
    assert.equal(await drawer.evaluate(el=>Array.from(el.querySelectorAll('.record-footer,.record-sheet,.record-heading'))
      .every(node=>node.scrollWidth<=node.clientWidth+1)),true)
    await snap('narrow-lead')
    await page.keyboard.press('Escape')
    await drawer.waitFor({state:'hidden'})
    assert.equal(await row(my).locator('.biz-name').evaluate(el=>document.activeElement===el),true)
    await card('合成受限企业')
    assert.equal(await btn('标记为客户',drawer).count(),0)
    await btn('查看转入条件',drawer).click()
    await exact('暂不能直接转入或关联',panel).waitFor()
    await btn('取消',panel).click()
    await closeDrawer()
    await mark(vn,2)
    await mark(sg,3)
    go('mark on map')
    await map()
    await btn('标记为客户',drawer).click()
    await drawer.getByText('已转客户 · 查看档案').waitFor()
    await closeDrawer()
    await list()
    await count(4)
    await openCustomer(cn)
    await snap('customer')
    await tab('来源关联',drawer).click()
    await exact('解除关联',drawer).click()
    await field('解除原因',drawer).fill('隔离验收')
    await btn('确认解除关联',drawer).click()
    await exact('已解除关联',drawer).waitFor()
    await list()
    await count(3)
    go('reuse the existing customer after unlink')
    await card(cn)
    await btn('标记为客户',drawer).click()
    await tab('来源关联',drawer).waitFor()
    await drawer.getByText('企业电话',{exact:true}).waitFor()
    await drawer.getByText('Fixture only',{exact:true}).waitFor()
    await closeDrawer()
    await list()
    await count(4)
    if(pagesTest){
      await drawer.getByRole('heading',{name:cn,exact:true}).waitFor()
      await closeDrawer()
      go('returned to original lead detail, closed it before window shutdown')
    }
  }else{
    await count(4)
    if(n===30){
      for(const [label,company] of [['SG',sg],['MY',my],['VN',vn]]){
        go('unlink and relink '+label+' after cleanup')
        await openCustomer(company)
        await tab('来源关联',drawer).click()
        await exact('解除关联',drawer).click()
        await field('解除原因',drawer).fill('合成取消，保留沟通历史')
        await btn('确认解除关联',drawer).click()
        await exact('已解除关联',drawer).waitFor()
        await list()
        await count(3)
        await card(company)
        await btn('标记为客户',drawer).click()
        await tab('来源关联',drawer).waitFor()
        await closeDrawer()
        await list()
        await count(4)
        if(pagesTest){
          await drawer.getByRole('heading',{name:company,exact:true}).waitFor()
          await closeDrawer()
        }
      }
    }
    if(n===90){
      if(perf){
        async function customers(){
          const start=Date.now()
          await navigate('/customers/database')
          await page.locator('[data-crm-page="database"] tbody tr').first().waitFor()
          return Date.now()-start
        }
        const first=await customers()
        const customerTable=await page.locator('[data-crm-page="database"] table').first().elementHandle()
        go('start repeat list visits')
        const start=Date.now()
        await list()
        const leadMs=Date.now()-start
        const second=await customers()
        if(pagesTest){
          assert(await customerTable.evaluate(n=>n.isConnected))
          const word=field('搜索客户')
          await word.fill('合成华南')
          await delay(480)
          await page.locator('[data-crm-page="database"] .crm-name').filter({hasText:cn}).waitFor()
          await navigate('/leads/database')
          const leadTable=await page.locator('.biz-scroll table').first().elementHandle()
          await customers()
          assert.equal(await word.inputValue(),'合成华南')
          assert(await customerTable.evaluate(n=>n.isConnected))
          await word.fill('')
          await page.locator('[data-crm-page="database"] tbody tr').nth(3).waitFor()
          await list()
          assert(await leadTable.evaluate(n=>n.isConnected))
          go('verified retained list nodes and search text')
        }
        await list()
        await count(4)
        go('end repeat list visits '+JSON.stringify({firstCustomerMs:first,returnLeadMs:leadMs,returnCustomerMs:second}))
        if(directoryTest){
          go('default ALL, market and owner filters')
          await customers()
          const db=page.locator('[data-crm-page="database"]')
          const cc=field('CRM国家',db),who=field('客户负责人筛选',db)
          const names=['测试甲（本人）','测试乙','测试丙']
          assert.equal(await cc.inputValue(),'ALL')
          assert.equal(await cc.locator('option:checked').textContent(),'全部国家')
          await db.locator('tbody tr').nth(3).waitFor()
          assert.equal(await db.locator('tbody tr').count(),4)
          assert.deepEqual(await who.locator('option').allTextContents(),['全部负责人',...names])
          await snap('all-customers')
          await who.selectOption({label:'测试乙'})
          await exact('暂无匹配的客户',db).waitFor()
          await who.selectOption('')
          for(const [market,company] of [['CN',cn],['SG',sg],['MY',my],['VN',vn]]){
            await cc.selectOption(market)
            await db.locator('tbody tr').filter({hasText:company}).first().waitFor()
            assert.equal(await db.locator('tbody tr').count(),1)
          }
          await btn('重置',db).click()
          await db.locator('tbody tr').nth(3).waitFor()
          assert.equal(await cc.inputValue(),'ALL')
          await btn('新增客户').click()
          const actual=field('客户国家或地区',drawer),responsible=field('负责人',drawer)
          assert.equal(await actual.inputValue(),'CN')
          assert.equal(await actual.locator('option[value=ALL]').count(),0)
          assert.equal(await responsible.locator('option:checked').textContent(),names[0])
          await actual.selectOption('MY')
          await responsible.selectOption({label:'测试丙'})
          assert.equal(await responsible.locator('option:checked').textContent(),'测试丙')
          await snap('new-with-owner')
          await btn('取消',drawer).click()
          await db.locator('tbody .crm-name').filter({hasText:cn}).first().click()
          await drawer.getByText('负责人 · 测试甲（本人）',{exact:true}).waitFor()
          await closeDrawer()
          go('verified all countries and three owner choices')
          if(pagesTest){
            go('customer batch verification')
            const chooseTwo=async()=>{
              await btn('批量管理').click()
              await field('选择行',db).nth(0).check()
              await field('选择行',db).nth(1).check()
              await exact('已选 2 家',db).waitFor()
            }
            const modal=page.locator('.modal[role=dialog]').last()
            for(const to of [names[1],names[0]]){
              await chooseTwo()
              await btn('分配负责人',db).click()
              await field('新负责人',modal).selectOption({label:to})
              await btn('确认分配',modal).click()
              await btn('批量管理').waitFor()
              await db.locator('tbody tr').first().getByText(to,{exact:true}).waitFor()
            }
            await chooseTwo()
            await btn('删除客户',db).click()
            await btn('移入回收站',modal).waitFor()
            await snap('batch-confirm')
            await btn('取消',modal).click()
            assert.equal(await db.locator('tbody tr').count(),4)
            await btn('删除客户',db).click()
            await btn('移入回收站',modal).click()
            await btn('批量管理').waitFor()
            await page.waitForFunction(()=>document.querySelectorAll('[data-crm-page="database"] tbody tr').length===2)
            await btn('回收站').click()
            await drawer.locator('tbody tr').nth(1).waitFor()
            await field('全选本页',drawer).check()
            await btn('恢复客户',drawer).click()
            await btn('确认恢复',modal).click()
            await exact('回收站为空',drawer).waitFor()
            await closeDrawer()
            await db.locator('tbody tr').nth(3).waitFor()
            go('two assignments, cancelled delete, recycled and recovered two customers')
          }
          await list()
          await count(4)
        }
      }
      go('region filters with offline evidence')
      await page.locator('.biz-country-trigger').click()
      await page.locator('.biz-country-options').getByRole('checkbox',{name:'中国大陆',exact:true}).check()
      await page.keyboard.press('Escape')
      await visibleTotal(1)
      await count(1)
      await page.locator('.biz-country-trigger').click()
      await page.locator('.biz-country-options').getByRole('checkbox',{name:'全部国家',exact:true}).check()
      await page.keyboard.press('Escape')
      await visibleTotal(4)
      await count(4)
    }
    go('all four after removing caches')
    await segment('已转客户').click()
    await visibleTotal(4)
    for(const name of [cn,my,vn,sg])await marked(name).waitFor()
    assert.equal(await page.locator('.biz-scroll tbody tr').count(),4)
    assert.equal(await page.locator('.biz-scroll .company-review').count(),n>=90?4:0)
    await openCustomer(cn)
    await tab('跟进记录',drawer).click()
    await drawer.getByText(/合成业务记录/).first().waitFor()
    await tab('来源关联',drawer).click()
    await exact('查看原始线索',drawer).click()
    await drawer.getByText(cn,{exact:true}).waitFor()
    await closeDrawer()
    go('map after source expiry')
    await map()
    await drawer.getByText('已转客户 · 查看档案').waitFor()
    await snap('map')
    await closeDrawer()
  }
  if(pagesTest&&n===365){
    go('verify preserved menu pages and refresh isolation')
    const existing=await page.locator('.geo-container').elementHandle()
    const samples=['/leads/database','/customers/database','/customers/follow','/customers/analysis','/leads/overview']
    const nodes=[]
    for(const path of samples){
      await navigate(path)
      const section=page.locator('main[data-route-path="'+path+'"] .body-inner')
      await section.waitFor()
      assert.equal(await page.locator('main .body-inner').count(),1)
      nodes.push(await section.elementHandle())
      if(path==='/leads/database'){
        await page.locator('.biz-scroll tbody tr').first().waitFor()
        await page.locator('.biz-scroll').evaluate(n=>{n.style.minHeight='0';n.style.maxHeight='60px';n.style.overflowY='auto';n.scrollTop=48})
        await page.waitForFunction(()=>document.querySelector('.biz-scroll').scrollTop>0)
        go('scroll offset before switch '+await page.locator('.biz-scroll').evaluate(n=>n.scrollTop))
      }
    }
    for(const [idx,path] of samples.entries()){
      await navigate(path)
      assert(await nodes[idx].evaluate(n=>n.isConnected))
      if(idx===0){
        const y=await page.locator('.biz-scroll').evaluate(n=>n.scrollTop)
        go('scroll offset after return '+y)
        assert(y>0)
      }
      assert.equal(await page.locator('main .body-inner').count(),1)
    }
    await btn('刷新当前页面').click()
    await delay(350)
    assert.equal(await nodes.at(-1).evaluate(n=>n.isConnected),false)
    await navigate('/leads/map')
    assert(await existing.evaluate(n=>n.isConnected))
    go('kept 6 pages, restored scroll, refreshed only one')
  }
  assert.equal(failed.length,0,failed.join(','))
  assert.equal(external.length,0)
  console.log('Native checks passed:',phase)
}catch(error){
  console.error('Native failure at',step,String(error.message).slice(0,400))
  if(page&&!page.isClosed()){
    console.error('Isolated visible feedback:',(await page.locator('body').innerText()).slice(-550))
    await page.screenshot({scale:'css',path:resolve(out,'failure.png')})
  }
  process.exitCode=1
}finally{
  if(page&&!page.isClosed())await page.locator('.modal__footer button').first().click({timeout:600}).catch(()=>{})
  if(page&&!page.isClosed()&&await page.locator('aside.drawer').count())await page.locator('aside.drawer').last().getByRole('button',{name:'关闭',exact:true}).click({timeout:2000}).catch(()=>{})
  if(page&&!page.isClosed())await page.locator('.window-close').click({timeout:4000}).catch(e=>console.log('Window button',String(e.message).slice(0,240)))
  // Keep the debugger attached until the Tauri window has processed its close IPC.
  if(child.exitCode===null)await Promise.race([closed,delay(1800)])
  if(page&&!page.isClosed()&&child.exitCode===null)await page.screenshot({path:resolve(out,phase+'-closing.png')}).catch(()=>{})
  if(browser)await browser.close().catch(()=>{})
  if(child.exitCode===null){
    await Promise.race([closed,delay(12000)])
    if(child.exitCode===null){child.kill();throw Error('Isolated window did not exit normally')}
  }
  assert.equal(child.exitCode,0)
}
