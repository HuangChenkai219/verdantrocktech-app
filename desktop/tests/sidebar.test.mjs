import test from 'node:test'
import assert from 'node:assert/strict'
import {createServer} from 'vite'
import {fileURLToPath} from 'node:url'

test('compact navigation uses the actual page graph, with local per-user preferences',async t=>{
 const vite=await createServer({
   root:fileURLToPath(new URL('../',import.meta.url)),configFile:false,
   server:{middlewareMode:true,hmr:false,watch:null},optimizeDeps:{noDiscovery:true,include:[]},
   appType:'custom',esbuild:{jsx:'automatic'}
 })
 try{
   const nav=await vite.ssrLoadModule('/src/layouts/navigation.ts')
   const {pages,restoreNavigation,toggleGroup,togglePin}=nav
   await t.test('all pages can be reached, including account, without duplicate settings names',()=>{
     assert.equal(new Set(pages.map(p=>p.to)).size,23)
     assert.equal(pages.find(p=>p.to==='/settings/account')?.label,'账户设置')
     assert.equal(pages.find(p=>p.to==='/settings/module/leads')?.label,'线索偏好')
     assert.equal(pages.find(p=>p.to==='/customers/database')?.label,'客户档案')
   })
   await t.test('groups toggle independently and pinned links survive reload',()=>{
     const fresh=restoreNavigation(null)
     assert.deepEqual(fresh.open,['/leads','/customers'])
     const both=toggleGroup(fresh,'/material')
     assert.deepEqual(both.open,['/leads','/customers','/material'])
     assert.deepEqual(toggleGroup(both,'/leads').open,['/customers','/material'])
     const saved=togglePin(both,'/leads/database')
     assert.deepEqual(restoreNavigation(JSON.stringify(saved)),saved)
     assert.deepEqual(togglePin(saved,'/leads/database').pins,[])
     assert.deepEqual(togglePin(fresh,'/settings/account'),fresh)
     assert.deepEqual(togglePin(fresh,'/leads/database?scope=cn'),fresh)
   })
   await t.test('stored data is restricted to known paths, never query strings or arbitrary links',()=>{
     const clean=restoreNavigation(JSON.stringify({mini:true,open:['/leads','/leads','/missing'],pins:['/leads/tasks','/leads/tasks','http://example.invalid','/leads/database?lead=id','/settings/account']}))
     assert.deepEqual(clean,{mini:true,open:['/leads'],pins:['/leads/tasks']})
     assert.deepEqual(restoreNavigation('{bad'),restoreNavigation(null))
     assert.deepEqual(restoreNavigation('{"open":[]}').open,[])
   })
 }finally{await vite.close()}
})
