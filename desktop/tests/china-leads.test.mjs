import test from 'node:test'
import assert from 'node:assert/strict'
import {regionalRow,matchesRegional,matchesRegion,listedCities,guangdongCities} from '../src/api/regional-leads.ts'
import {sources,settingGroups,requestFor} from '../src/api/collection-catalog.ts'

test('the Guangdong supplementary publishers stay in the same six-city collection task and search',()=>{
  const list=sources.filter(s=>s.country==='cn'&&s.tasks.includes('cn'))
  const settings=settingGroups.find(s=>s.id==='cn').sources
  assert.deepEqual(settings.map(s=>s.id).sort(),list.map(s=>s.id).sort())
  for(const id of ['cn_zh','cn_gz']){
    assert.ok(list.some(s=>s.id===id&&s.provider==='cn_gd_six'&&s.grant==='cn_gd_history'))
  }
  assert.equal(requestFor('cn','key').operation,'china_collect')
  const updated={...company,website:'https://business.example.cn/about'}
  assert.equal(matchesRegional(updated,'business.example.cn'),true)
  assert.equal(regionalRow(updated).id,regionalRow(company).id)
})

const company={
  country_code:'CN',enterprise_id:'1',name:'测试混凝土有限公司',address:'测试园区 A 站',
  address_type:'生产地址',company_type:'预拌混凝土',product:'商品混凝土',phone:'0766-1234567',
  email:'',phones:['0766-1234567','0759-7654321'],sites:['测试园区 A 站','测试分站 B'],
  uscc:'91440000EXAMPLE123',segments:['mix'],source:'https://example.test',sources:[],expiry:''
}

test('CN identity is isolated from other markets and distinct companies sharing a phone',()=>{
  const cn=regionalRow(company)
  assert.equal(cn.id,'cn:1')
  assert.equal(cn.country,'cn')
  assert.equal(cn.addressLabel,'生产地址')
  assert.equal(cn.contact,'0766-1234567 · 0759-7654321')
  assert.equal(regionalRow({...company,country_code:'VN'}).id,'vn:1')
  assert.equal(regionalRow({...company,country_code:undefined}).id,'my:1')
  assert.notEqual(regionalRow({...company,enterprise_id:'2'}).id,cn.id)
})

test('search reaches secondary stations, phones and codes without requiring a code',()=>{
  for(const value of ['测试分站','07597654321','0766-1234567','91440000example123']){
    assert.equal(matchesRegional(company,value),true,value)
  }
  const noCode={...company,uscc:undefined,phones:undefined,sites:undefined}
  assert.equal(matchesRegional(noCode,'混凝土'),true)
  assert.equal(matchesRegional(noCode,'不存在'),false)
  assert.equal(matchesRegional({...noCode,country_code:'VN',tax_id:'0012345678'},'0012345678'),true)
})

test('Guangdong filters rely only on listed coverage, keep multi-city companies unique and exclude non-CN rows',()=>{
  assert.deepEqual(guangdongCities,['珠海市','深圳市','广州市','佛山市','中山市','阳江市','云浮市','湛江市'])
  const lead={...company,province:'广东省',city:'云浮市',cities:['云浮市','湛江市'],address:'广州市注册地址'}
  assert.deepEqual(listedCities(lead),['云浮市','湛江市'])
  assert.ok(matchesRegion(lead,'广东省','湛江市'))
  assert.ok(!matchesRegion(lead,'广东省','广州市'))
  assert.ok(matchesRegion({...lead,cities:undefined},'广东省','云浮市'))
  assert.ok(!matchesRegion({...lead,country_code:'VN'},'广东省',''))
  assert.ok(!matchesRegion(company,'广东省',''))
  assert.ok(matchesRegion(company,'',''))
})
