// Only run via tests/desktop_crm02_host.py. Real WebView2 UI and Tauri bridge; disposable credentials and DB.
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
assert.match(basename(fixture),/^crm02-[\w-]+$/)
assert.equal(dirname(fixture),resolve(desktop,'../.pytest-tmp'))
assert.equal(basename(config),'desktop-connection.json')
assert(['create','reopen','pages'].includes(phase))
const {chromium}=createRequire(resolve(process.env.CODEX_NODE_MODULES,'playwright/package.json'))('playwright')
const out=resolve(desktop,'../.desktop-tools',process.env.VERDANTROCK_CARD_TEST==='1'?'ui-cards':'','crm02-native-temp/native')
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
  const navigate=async destination=>{
    const target=page.locator('[data-route="'+destination+'"]').first()
    if(!await target.isVisible())await exact('客户管理').click()
    await target.click()
    await page.locator('[data-crm-page="'+destination.split('/').at(-1)+'"]').waitFor()
  }
  function local(minutes){
    const v=new Date(Date.now()+minutes*60000)
    return new Date(v.getTime()-v.getTimezoneOffset()*60000).toISOString().slice(0,16)
  }
  go('open customer database from sidebar')
  await exact('客户管理').waitFor({timeout:35000})
  await navigate('/customers/database')
  await btn('新增客户').waitFor()
  const cc=field('CRM国家')
  await cc.selectOption('CN')
  const company='合成管桩企业'
  if(phase==='create'){
    go('one legal entity, two sites')
    await btn('新增客户').click()
    await field('企业名称',drawer).fill(company)
    await field('独立资料来源',drawer).fill('客户直接提供')
    await field('业务类型',drawer).fill('管桩与离心制品')
    await field('统一社会信用代码',drawer).fill('SYNTHETIC-CN-01')
    await tab(/生产基地/,drawer).click()
    const siteIds=[]
    for(const [i,name] of ['甲厂','乙厂'].entries()){
      await btn('添加基地',drawer).click()
      await field('基地名称',drawer).nth(i).fill(name)
      await field('基地地址',drawer).nth(i).fill('隔离示例园区'+(i+1)+'号')
    }
    go('contacts and roles')
    await tab(/联系人/,drawer).click()
    for(const [i,name] of ['甲工','乙工'].entries()){
      await btn('添加联系人',drawer).click()
      await field('联系人姓名',drawer).nth(i).fill(name)
      await field('职位',drawer).nth(i).fill(i?'采购经理':'总工')
      await field('业务角色',drawer).nth(i).fill(i?'采购负责人':'技术负责人')
      await field('微信',drawer).nth(i).fill('crm02-test-'+i)
      const site=field('所属基地',drawer).nth(i)
      await site.selectOption({label:i?'乙厂':'甲厂'})
      siteIds.push(await site.inputValue())
      await field('主要联系人',drawer).nth(i).check()
    }
    await snap('contacts')
    go('independent product needs')
    await tab(/产品需求/,drawer).click()
    for(const [i,name] of ['管桩免压蒸掺合料','超级粉煤灰'].entries()){
      await btn('添加产品需求',drawer).click()
      await field('感兴趣的产品',drawer).nth(i).fill(name)
      await field('所属基地',drawer).nth(i).selectOption(siteIds[i])
      await field('使用场景',drawer).nth(i).fill(i?'预制试配':'免压蒸管桩')
    }
    await field('预计用量',drawer).first().fill('12.5')
    await field('用量单位',drawer).first().fill('吨/月')
    await snap('demands')
    go('save dossier')
    await btn('保存客户',drawer).click()
    await tab('联系人',drawer).click()
    await drawer.locator('.record-item').first().waitFor()
    await snap('contact-view')
    await tab('产品需求',drawer).click()
    await drawer.locator('.record-item').first().waitFor()
    await snap('demand-view')
    await tab('生产基地',drawer).click()
    await exact('甲厂',drawer).waitFor()
    await snap('sites')
    go('plan A visit')
    await btn('拜访此基地',drawer.locator('.crm-base-card').first()).click()
    await field('本次所属基地',drawer).locator('option').filter({hasText:'甲厂'}).waitFor({state:'attached'})
    assert.equal(await field('本次所属基地',drawer).inputValue(),siteIds[0])
    await field('拜访目的',drawer).fill('现场交流甲厂需求')
    await field('拜访时间',drawer).fill(local(60))
    await field('提醒时间',drawer).fill(local(-5))
    await btn('保存计划',drawer).click()
    await page.locator('.crm-reminder').waitFor()
    await tab('基本资料',drawer).click()
    await exact('现场交流甲厂需求',drawer).or(drawer.getByText(/现场交流甲厂需求/)).first().waitFor()
    await snap('reminder')
    go('reschedule; old due reminder must disappear')
    await drawer.locator('.record-section').first().getByText(/甲工/).waitFor()
    assert.equal(await drawer.getByText('暂无可用的联系方式或地址。').count(),0)
    assert.equal(await drawer.locator('.record-footer .btn--primary').count(),1)
    await snap('profile')
    await drawer.evaluate(el=>el.style.width='375px')
    assert.equal(await drawer.evaluate(el=>Array.from(el.querySelectorAll('.record-footer,.record-sheet,.record-tabs,.record-heading'))
      .every(node=>node.scrollWidth<=node.clientWidth+1)),true)
    await snap('narrow-profile')
    await drawer.evaluate(el=>el.style.width='692px')
    await btn('修改计划',drawer).click()
    const oldAlert=await field('提醒时间',drawer).inputValue()
    await field('拜访时间',drawer).fill(local(2940))
    const shifted=await field('提醒时间',drawer).inputValue()
    assert.ok(shifted&&Date.parse(shifted)>Date.parse(oldAlert)+86400000)
    await field('提醒时间',drawer).fill(local(2820))
    await field('拜访目的',drawer).fill('改期后核实甲厂需求')
    await btn('保存修改',drawer).click()
    await drawer.getByText(/改期后核实甲厂需求/).waitFor()
    await page.locator('.crm-reminder').waitFor({state:'hidden'})
    go('complete visit atomically with next action')
    await btn('完成拜访',drawer).click()
    await field('拜访结果',drawer).fill('已确认甲厂技术需求')
    await field('下一步计划',drawer).fill('微信回访甲厂')
    await field('下次方式',drawer).selectOption('wechat')
    await field('下次跟进时间',drawer).fill(local(4350))
    await field('下次提醒时间',drawer).fill(local(4260))
    await snap('complete')
    await btn('确认完成',drawer).click()
    await drawer.getByText(/微信回访甲厂/).first().waitFor()
    await tab('跟进记录',drawer).click()
    await drawer.getByText(/已确认甲厂技术需求/).waitFor()
    await snap('history')
    await btn('关闭',drawer).click()
    go('verify legal identifier duplication protection')
    await btn('新增客户').click()
    await field('企业名称',drawer).fill('重复建档检查')
    await field('独立资料来源',drawer).fill('客户直接提供')
    await field('统一社会信用代码',drawer).fill('synthetic-cn-01')
    await btn('保存客户',drawer).click()
    await drawer.getByText(/该登记号已有客户档案/).waitFor()
    await btn('取消',drawer).click()
    go('independent SG MY VN customers')
    for(const market of ['SG','MY','VN']){
      await cc.selectOption(market)
      await btn('新增客户').click()
      await field('企业名称',drawer).fill(market+' 合成企业')
      await field('独立资料来源',drawer).fill('独立取得的测试样例')
      await btn('保存客户',drawer).click()
      await tab('基本资料',drawer).waitFor()
      if(market==='MY'){
        go('edit status and company-level demand')
        await btn('编辑资料',drawer).click()
        await field('客户状态',drawer).selectOption('active')
        await tab(/产品需求/,drawer).click()
        await btn('添加产品需求',drawer).click()
        await field('感兴趣的产品',drawer).fill('合成自定义产品')
        await btn('保存客户',drawer).click()
        await tab('产品需求',drawer).click()
        await exact('合成自定义产品',drawer).waitFor()
        await exact('活跃客户',drawer).waitFor()
      }
      if(market==='VN'){
        go('empty sections open matching drafts, cancel without a write')
        for(const [name,add,label] of [['生产基地','添加基地','基地名称'],['联系人','添加联系人','联系人姓名'],['产品需求','添加产品需求','感兴趣的产品']]){
          await tab(name,drawer).click()
          await btn(add,drawer.locator('.record-footer')).click()
          await field(label,drawer).waitFor()
          assert.equal(await btn('保存客户',drawer).isDisabled(),true)
          await btn('取消',drawer).click()
          await tab(name,drawer).waitFor()
          assert.equal(await drawer.locator('.record-item').count(),0)
        }
      }
      if(market==='SG'){
        go('plan overdue follow-up and cancel')
        await btn('安排跟进',drawer).click()
        await field('跟进内容',drawer).fill('取消演练')
        await field('计划时间',drawer).fill(local(-30))
        await btn('保存计划',drawer).click()
        await exact('已逾期',drawer).waitFor()
        await page.locator('.crm-reminder').waitFor()
        await btn('取消计划',drawer).click()
        await field('取消原因',drawer).fill('客户来电取消')
        await btn('确认取消',drawer).click()
        await drawer.getByText(/暂无待办/).waitFor()
        await page.locator('.crm-reminder').waitFor({state:'hidden'})
      }
      await btn('关闭',drawer).click()
      await exact(market+' 合成企业').waitFor()
    }
  }else if(phase==='reopen'){
    go('read persistent profile and history')
    await field('搜索客户').fill('不存在的隔离企业')
    await exact('暂无匹配的客户').waitFor()
    await field('搜索客户').fill('超级粉煤灰')
    await field('客户状态筛选').selectOption('prospect')
    await page.getByRole('button',{name:/合成管桩企业/}).click()
    await drawer.getByText(/微信回访甲厂/).waitFor()
    await tab('生产基地',drawer).click()
    await exact('乙厂',drawer).waitFor()
    await drawer.getByText(/乙工 · 采购负责人/).waitFor()
    await drawer.getByText(/超级粉煤灰/).waitFor()
    await tab('跟进记录',drawer).click()
    await drawer.getByText(/已确认甲厂技术需求/).waitFor()
    assert.equal(await drawer.locator('.crm-activity').count(),4)
    await field('筛选基地',drawer).selectOption({label:'乙厂'})
    await drawer.getByText(/还没有沟通或拜访记录/).waitFor()
    await btn('关闭',drawer).click()
    go('check restored pending list across authorized markets')
    await navigate('/customers/follow')
    assert.equal(await field('跟进地区').inputValue(),'')
    await page.locator('.crm-task-scroll').getByText(/微信回访甲厂/).waitFor()
    assert.equal(await page.locator('.crm-task-scroll .crm-activity').count(),1)
    await snap('pending')
    await page.getByRole('button',{name:/即将到期/}).click()
    await page.locator('.crm-task-scroll').getByText(/微信回访甲厂/).waitFor()
    await page.getByRole('button',{name:/到期提醒/}).click()
    await exact('暂无到期提醒').waitFor()
    await page.getByRole('button',{name:/跟进历史/}).click()
    await page.locator('.crm-activity').nth(5).waitFor()
    await page.locator('.crm-task-scroll').getByText(/客户来电取消/).waitFor()
    await snap('timeline')
    await navigate('/customers/overview')
    await page.locator('.wb-stat__value').first().getByText('1',{exact:true}).or(page.locator('.wb-stat__value').first().filter({hasText:/^1$/})).first().waitFor()
    await snap('overview')
    go('verify home excludes superseded and completed visits')
    await page.locator('.rail-home').click()
    const pending=page.locator('.wb-panel').filter({hasText:'待办事项'})
    await pending.getByText('微信回访甲厂',{exact:true}).waitFor()
    assert.equal(await pending.getByText(/现场交流甲厂需求|改期后核实甲厂需求|取消演练/).count(),0)
    await snap('workbench')
  }else{
    go('check complete cross-market totals beyond the visible page')
    await navigate('/customers/follow')
    const rows=page.locator('.crm-task-scroll .crm-activity')
    const cards=page.locator('.crm-task-scroll .crm-activity p')
    await rows.nth(29).waitFor()
    const first=await cards.allTextContents()
    assert.equal(first.length,30)
    assert.equal(await page.locator('[data-bucket=pending] span').innerText(),'37')
    await btn('下一页').click()
    await rows.nth(6).waitFor()
    const second=await cards.allTextContents()
    assert.equal(second.length,7)
    assert.equal(new Set([...first,...second]).size,37)
    assert.equal(await page.locator('[data-bucket=pending] span').innerText(),'37')
    await snap('second-page')
    for(const [bucket,count] of Object.entries({today:1,upcoming:36,overdue:1,due:1})){
      const target=page.locator('[data-bucket='+bucket+']')
      await target.click()
      await target.locator('span').getByText(String(count),{exact:true}).or(target.locator('span').filter({hasText:new RegExp('^'+count+'$')})).first().waitFor()
      if(count===1)await exact('跨页隔离计划 35').waitFor()
    }
    await snap('overdue')
    await field('跟进地区').selectOption('CN')
    await exact('暂无到期提醒').waitFor()
    await page.locator('.crm-reminder').click()
    await exact('跨页隔离计划 35').waitFor()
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
  if(page&&!page.isClosed())await page.locator('.window-close').click({timeout:4000}).catch(()=>{})
  if(browser)await browser.close().catch(()=>{})
  if(child.exitCode===null){
    await Promise.race([closed,delay(5000)])
    if(child.exitCode===null){child.kill();throw Error('Isolated window did not exit normally')}
  }
  assert.equal(child.exitCode,0)
}
