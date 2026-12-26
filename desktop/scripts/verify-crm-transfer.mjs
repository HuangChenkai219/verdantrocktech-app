// Only run via tests/desktop_crm03_host.py. Real WebView2 UI and Tauri bridge; disposable credentials and DB.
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
assert.match(basename(fixture),/^crm03-[\w-]+$/)
assert.equal(dirname(fixture),resolve(desktop,'../.pytest-tmp'))
assert.equal(basename(config),'desktop-connection.json')
assert(['create','reopen','revoked'].includes(phase))
const {chromium}=createRequire(resolve(process.env.CODEX_NODE_MODULES,'playwright/package.json'))('playwright')
const out=resolve(desktop,'../.desktop-tools',process.env.VERDANTROCK_CARD_TEST==='1'?'ui-cards':'','crm03/native')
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
  async function card(name,index=0){
    if(await drawer.isVisible())await btn('关闭',drawer).click()
    assert.equal(await row(name,index).getByText(/添加为客户|标记为客户|查看档案/).count(),0)
    await row(name,index).locator('.biz-name').click()
    await drawer.getByRole('heading',{name,exact:true}).waitFor()
  }
  const act=async(name,index=0)=>{
    await card(name,index)
    await btn('添加为客户',drawer).click()
  }
  const approve=async(existing=false,double=false)=>{
    const save=btn(existing?'确认关联已有客户':'确认建立潜在客户',panel)
    assert.equal(await save.isDisabled(),true)
    await field('确认客户主体与许可范围',panel).check()
    if(double)await save.dblclick()
    else await save.click()
    await panel.waitFor({state:'hidden'})
  }
  const back=async()=>{
    await navigate('/leads/database')
    await page.locator('.biz-scroll').waitFor()
  }
  const openCustomer=async(name,n=0)=>{
    await card(name,n)
    await drawer.getByText('已转客户 · 查看档案').click()
    await tab('来源关联',drawer).waitFor()
  }
  const switchMarket=async cc=>{
    await page.locator('.biz-country-trigger').click()
    const choice=page.locator('.biz-country-options').getByRole('checkbox',{name:cc,exact:true})
    await choice.check()
    await page.keyboard.press('Escape')
    await page.locator('.biz-country-options').waitFor({state:'hidden'})
  }
  const cn='合成南方建材'
  const countries=[cn,'MY Fixture Concrete','VN Fixture Concrete','SG Fixture Concrete']
  go('enter actual business list')
  await exact('线索采集').waitFor({timeout:35000})
  if(phase==='reopen'){
    const metric=page.locator('.wb-stat').filter({hasText:'已转客户'}).locator('.wb-stat__value')
    await metric.filter({hasText:/^5$/}).waitFor()
    await navigate('/leads/overview')
    await page.locator('[data-live-overview]').waitFor()
    await metric.filter({hasText:/^5$/}).waitFor()
  }
  await back()
  await row(countries[3]).waitFor()
  if(phase==='create'){
    await count(0)
    go('blocked disclosure')
    await act('合成受限企业')
    await exact('暂不能直接转入或关联',panel).waitFor()
    assert(!await panel.getByText('Fixture only').count())
    await btn('取消',panel).click()
    go('unverified homonym cannot be linked')
    await act('合成同名企业')
    await exact('已核实为不同法人',panel).waitFor()
    await panel.locator('option:disabled').filter({hasText:'身份未匹配'}).nth(1).waitFor({state:'attached'})
    assert.equal(await panel.locator('option:disabled').filter({hasText:'身份未匹配'}).count(),2)
    await btn('取消',panel).click()
    for(const [i,name] of countries.entries()){
      go('new prospect '+i)
      await act(name)
      const identity=panel.locator('dl>div').filter({hasText:'企业名称'}).locator('dd')
      await identity.waitFor()
      assert.equal((await identity.innerText()).split(' · ')[0].trim(),name)
      assert.equal(await panel.getByText('Fixture only').count(),0)
      if(i===0){
        await panel.locator('summary').filter({hasText:'补充独立'}).click()
        await field('独立资料来源',panel).fill('隔离现场演练')
        await field('独立取得的地址',panel).fill('独立取得的甲厂地址')
        await field('业务备注',panel).fill('保留业务记录')
        await panel.getByText(/registration\.invalid/).waitFor()
        assert.equal(await panel.getByText(/hidden\.invalid/).count(),0)
        await field('已核实为不同法人',panel).check()
        await snap('preview')
      }
      if(i===1){
        await panel.locator('summary').filter({hasText:'补充独立'}).click()
        await field('独立资料来源',panel).fill('演练现场')
        await field('业务备注',panel).fill('MY independent note')
      }
      await approve(false,i===0)
      await count(i+1)
      await btn('关闭',drawer).click()
    }
    go('link existing legal identity from detail')
    await row(cn,1).locator('.biz-name').click()
    await btn('添加为客户',drawer).click()
    await panel.getByText(/已匹配可信企业身份/).waitFor()
    await approve(true)
    await count(5)
    await drawer.getByText('已转客户 · 查看档案').click()
    await tab('生产基地',drawer).click()
    await drawer.getByText(/甲厂/).first().waitFor()
    await drawer.getByText(/乙厂/).first().waitFor()
    await tab('来源关联',drawer).click()
    await drawer.getByText('查看原始线索').click()
    await drawer.getByText('91440800MA0000000B',{exact:true}).waitFor()
    await btn('关闭',drawer).click()
    go('unlink and re-link using same enterprise key')
    await openCustomer(cn)
    await tab('来源关联',drawer).click()
    await exact('解除关联',drawer).click()
    await field('解除原因',drawer).fill('隔离关联核验')
    await btn('确认解除关联',drawer).click()
    await exact('已解除关联',drawer).waitFor()
    await back()
    await count(4)
    await act(cn)
    await panel.getByText(/已匹配可信企业身份/).waitFor()
    await approve(true)
    await count(5)
  }
  if(await drawer.isVisible())await btn('关闭',drawer).click()
  go('four-market filter and counts')
  await count(5)
  await segment('已转客户').click()
  await exact('共 5 家').waitFor()
  await snap('converted')
  assert.equal(await page.locator('.biz-scroll tbody tr').count(),5)
  for(const [label,n] of [['中国大陆',2],['新加坡',1],['马来西亚',1],['越南',1]]){
    go('filter '+label)
    await switchMarket(label)
    await count(n)
    await exact('共 '+n+' 家').waitFor()
    await switchMarket('全部国家')
    await count(5)
  }
  if(phase==='reopen'){
    for(const [idx,name] of countries.entries()){
      go('round trip '+idx)
      await openCustomer(name)
      await tab('来源关联',drawer).click()
      await drawer.getByText('查看原始线索').click()
      await drawer.getByText(name,{exact:true}).waitFor()
      await drawer.getByText('已转客户 · 查看档案').waitFor()
      await btn('关闭',drawer).click()
      await switchMarket('全部国家')
      await count(5)
    }
  }
  if(phase==='revoked'){
    go('withdrawn fields masked, independent facts preserved')
    await openCustomer(cn)
    await exact('独立取得的甲厂地址',drawer).waitFor()
    await exact('保留业务记录',drawer).waitFor()
    assert(!String(await drawer.innerText()).includes('91445300MA0000000F'))
    await tab('来源关联',drawer).click()
    await exact('资料受限',drawer).first().waitFor()
    assert.equal(await drawer.getByText('查看原始线索').count(),0)
    await snap('restricted')
    await btn('关闭',drawer).click()
    await back()
    await count(5)
    go('expired MY review keeps independent note and link history')
    await openCustomer(countries[1])
    await exact('MY independent note',drawer).waitFor()
    assert(!String(await drawer.innerText()).includes(countries[1]))
    await tab('来源关联',drawer).click()
    await exact('资料受限',drawer).waitFor()
    assert.equal(await drawer.getByText('查看原始线索').count(),0)
    await btn('关闭',drawer).click()
    await drawer.waitFor({state:'hidden'})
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
  if(page&&!page.isClosed())await page.locator('.window-close').click({timeout:4000}).catch(()=>{})
  if(browser)await browser.close().catch(()=>{})
  if(child.exitCode===null){
    await Promise.race([closed,delay(12000)])
    if(child.exitCode===null){child.kill();throw Error('Isolated window did not exit normally')}
  }
  assert.equal(child.exitCode,0)
}
