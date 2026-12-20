// Native UI-02 acceptance, with a newly provisioned D1.3 isolated workspace only.
import {createRequire} from 'node:module'
import {spawn} from 'node:child_process'
import {createServer} from 'node:net'
import {resolve,dirname,basename} from 'node:path'
import {readFile,writeFile,mkdir,mkdtemp} from 'node:fs/promises'
import {createHash} from 'node:crypto'
import assert from 'node:assert/strict'
import {fileURLToPath} from 'node:url'
const desktop=resolve(dirname(fileURLToPath(import.meta.url)),'..'),repo=dirname(desktop)
const qa=resolve(repo,'.desktop-tools/ui02-build/qa')
const fixture=(await readFile(resolve(qa,'fixture.txt'),'utf8')).trim()
assert.equal(dirname(fixture),resolve(repo,'data/test_tmp'))
assert.match(basename(fixture),/^d1_3_[a-f0-9-]{36}$/)
const manifest=JSON.parse(await readFile(resolve(fixture,'d13-manifest.json'),'utf8'))
assert.ok(manifest.development_only && manifest.real_network_enabled===false && manifest.crm_writes && manifest.material_writes)
const output=process.env.UI02_OUTPUT
await mkdir(output,{recursive:true})
const exe=resolve(repo,'.desktop-tools/ui02-build/target/debug/verdantrock-desktop.exe')
const hash=createHash('sha256').update(await readFile(exe)).digest('hex')
const {chromium}=createRequire(resolve(process.env.CODEX_NODE_MODULES,'playwright/package.json'))('playwright')
const webview=await mkdtemp(resolve(qa,'wv-'))
const socket=createServer()
await new Promise(r=>socket.listen(0,'127.0.0.1',r))
const port=socket.address().port
await new Promise(r=>socket.close(r))
const child=spawn(exe,[],{cwd:desktop,stdio:'ignore',windowsHide:true,env:{...process.env,
 VERDANTROCK_D13_CONFIG:resolve(fixture+'_admin','desktop-connection.json'),WEBVIEW2_USER_DATA_FOLDER:webview,
 WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS:'--remote-debugging-port='+port}})
let browser,page
const delay=ms=>new Promise(r=>setTimeout(r,ms))
const routes=JSON.parse(await readFile(resolve(qa,'baseline.json'),'utf8')).routes.desktop
const report={hash,mode:'isolated-local-api',pages:[],errors:[],checks:{}}
const snapshot=()=>writeFile(resolve(output,'native.json'),JSON.stringify(report,null,2))
const shot=name=>page.screenshot({scale:'css',path:resolve(output,name+'.png')})
async function state(route){
 await page.waitForFunction(path=>document.querySelector('main')?.dataset.routePath===path,route)
 await delay(400)
 const result=await page.locator('main.app-layout__content').evaluate(m=>({text:m.innerText.slice(0,96),length:m.innerText.length,
   errors:[...m.querySelectorAll('[data-api-error]')].map(n=>n.dataset.apiError),overflow:m.scrollWidth-m.clientWidth,
   titles:[...m.querySelectorAll('h1,h2,.page__title,.settings-page__title')].map(n=>n.textContent).slice(0,5)}))
 assert.ok(result.length>10,route)
 assert.equal(await page.locator('.module-menu,.settings-menu,.sidebar').count(),0)
 assert.equal(await page.locator('.rail [aria-current=page]').count(),1)
 return result
}
try{
 for(let i=0;i<90&&!browser;i++){
   try{browser=await chromium.connectOverCDP('http://127.0.0.1:'+port)}catch{if(child.exitCode!==null)break;await delay(300)}
 }
 assert.ok(browser,'WebView2 not ready')
 const ctx=browser.contexts()[0]
 page=ctx.pages()[0]||await ctx.waitForEvent('page')
 page.setDefaultTimeout(6500)
 page.on('pageerror',e=>report.errors.push(e.message.slice(0,140)))
 page.on('request',r=>{if(!/^(http:\/\/(tauri|ipc)\.localhost|data:|ipc:)/.test(r.url()))report.errors.push('unexpected request')})
 await page.waitForFunction(()=>location.origin==='http://tauri.localhost'&&document.querySelector('#root'))
 // This flag only dismisses the historical template prompt. The app still requires its own backend session.
 await page.evaluate(()=>{sessionStorage.setItem('verdantrock:d1-demo:entered','1');location.hash='/workbench'})
 await page.reload()
 const rail=page.locator('.rail')
 await rail.waitFor()
 const role=(s)=>page.getByRole('button',{name:s,exact:true})
 await page.locator('[data-connection-state=connected]').first().waitFor({timeout:18000})
 assert.equal(await rail.locator('.nav-item:not([data-quick])').count(),6)
 assert.deepEqual((await rail.locator('[data-route]').evaluateAll(nodes=>nodes.map(n=>n.dataset.route))).sort(),routes.filter(r=>r!=='/workbench').sort())
 for(const route of ['/workbench',...routes.filter(p=>p!=='/workbench')]){
   if(route==='/workbench') await rail.locator('a[href="#/workbench"]').click()
   else{
     const module=rail.locator('[data-module="/'+route.split('/')[1]+'"]')
     const control=module.locator('button').first()
     if((await control.getAttribute('aria-expanded'))==='false')await control.click()
     await module.locator('[data-route="'+route+'"]').click()
     assert.equal(await control.getAttribute('aria-expanded'),'true')
   }
   const result=await state(route)
   console.log(route,result.length,result.overflow,result.errors.join(','))
   report.pages.push({route,...result});await shot(route.slice(1).replaceAll('/','-'));await snapshot()
 }

 const uid=String(Date.now()).slice(-6)
 const visit=async route=>{await page.goto('http://tauri.localhost/#'+route);await state(route)}
 const label=name=>page.getByLabel(name,{exact:true})
 await visit('/customers/database')
 await role('新增客户').click()
 await label('企业名称').fill('UI02 隔离回归 '+uid)
 await label('负责人').selectOption({index:1})
 await label('registration_id').fill('UI02-'+uid)
 await role('保存客户').click()
 await page.getByText('UI02 隔离回归 '+uid,{exact:true}).first().waitFor()
 await page.reload();await page.getByText('UI02 隔离回归 '+uid,{exact:true}).first().waitFor()
 report.checks.crmSaveReload=true
 await shot('crm-reloaded')
 await visit('/material/products')
 await role('新建产品').click()
 await label('product.name').fill('UI02 隔离材料 '+uid)
 await label('product.category').fill('合成测试')
 await label('product.owner_id').selectOption({index:1})
 await label('product.description').fill('UI02 独立回归')
 await role('保存材料记录').click()
 await page.getByText('UI02 隔离材料 '+uid,{exact:true}).first().waitFor()
 await page.reload();await page.getByText('UI02 隔离材料 '+uid,{exact:true}).first().waitFor()
 report.checks.productSaveReload=true
 await shot('product-reloaded')
 await snapshot()
 await role('收起导航').click();await delay(370);assert.equal(await page.locator('.mini .rail').count(),1)
 await role('展开导航').click();await delay(360)
 report.checks.fold=true
 for(const route of routes){
   await page.goto('http://tauri.localhost/#'+route)
   await page.reload()
   await state(route)
   report.pages.find(x=>x.route===route).reload=true
 }
 report.checks.direct=routes.length
 await page.goto('http://tauri.localhost/#/workbench')
 await state('/workbench')
 await rail.locator('[data-quick=review]').click()
 await page.waitForFunction(()=>document.querySelector('[data-acra-candidates] select')?.value==='pending')
 await rail.locator('[data-quick=follow]').click()
 await page.waitForFunction(()=>document.querySelector('[aria-label="正式线索"] form select')?.value==='new')
 await page.goBack({waitUntil:"commit"})
 await page.waitForFunction(()=>document.querySelector('[data-acra-candidates] select')?.value==='pending')
 await page.goForward({waitUntil:"commit"})
 await page.waitForFunction(()=>document.querySelector('[aria-label="正式线索"] form select')?.value==='new')
 report.checks.filtersAndHistory=true
 await snapshot()
 assert.deepEqual(report.errors,[])
 console.log('NATIVE PASS',report.checks)
}catch(e){
 console.error(e.stack.slice(0,620))
 if(page){console.log((await page.locator('body').innerText()).slice(0,270));await shot('issue').catch(()=>{})}
 process.exitCode=1
}finally{
 await snapshot()
 await browser?.close().catch(()=>{})
 if(child.exitCode===null)child.kill()
}
