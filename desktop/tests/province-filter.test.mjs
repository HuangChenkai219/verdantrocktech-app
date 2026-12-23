import test from 'node:test'
import assert from 'node:assert/strict'
import {provinceOf,provinceLabels,provinceScope,unconfirmed} from '../src/api/provinces.ts'

test('only single regional markets have their own province filter',()=>{
  assert.equal(provinceScope(['sg']),undefined)
  assert.equal(provinceScope([]),undefined)
  assert.equal(provinceScope(['my','cn']),undefined)
  for(const k of ['vn','cn','my']){
    assert.equal(provinceScope([k]),k)
    assert.ok(provinceLabels[k].every(label=>/^[\u3400-\u9fff]+$/.test(label)))
  }
  assert.equal(provinceLabels.vn.length,34)
  assert.equal(provinceLabels.my.length,16)
})

test('MY state, federal territory and postal towns, do not infer from street names',()=>{
  const my=address=>provinceOf('my',{address})
  assert.equal(my('Jalan Johor, 40150 Shah Alam, Selangor Darul Ehsan, Malaysia'),'雪兰莪州')
  assert.equal(my('Kuching'),'砂拉越州')
  assert.equal(my('Lot 31, 88000 Kota Kinabalu'),'沙巴州')
  assert.equal(my('No.1 Jalan Ipoh, W.P. Kuala Lumpur'),'吉隆坡联邦直辖区')
  assert.equal(my('Johor Bahru, Johor'),'柔佛州')
  assert.equal(my('Jalan Melaka'),unconfirmed)
  assert.equal(my('43000 KAJANG'),'雪兰莪州')
  assert.equal(my('Lot 25, 42700 Jenjarom'),'雪兰莪州')
  assert.equal(my('Pusat Perniagaan BBK Klang'),'雪兰莪州')
  assert.equal(my('Lot 15000, Unit 12'),unconfirmed)
  assert.equal(provinceOf('my',{province:'Pulau Pinang',address:'Jalan Ipoh'}),'槟城州')
})

test('VN matches accent and case variants, aliases, and historical province mergers',()=>{
  const vn=address=>provinceOf('vn',{address})
  assert.equal(vn('Phường Đức Giang, TP. Hà Nội, Việt Nam'),'河内市')
  assert.equal(vn('TP.HCM'),'胡志明市')
  assert.equal(vn('Dĩ An, Bình Dương'),'胡志明市')
  assert.equal(vn('Tỉnh Kiên Giang'),'安江省')
  assert.equal(vn('Quang Nam, Viet Nam'),'岘港市')
  assert.equal(vn('Huyện Tri Tôn, An Giang'),'安江省')
  assert.equal(vn('Sơn La'),'山罗省')
  assert.equal(vn('Vĩnh Thạnh Trung- An Giang'),'安江省')
  assert.equal(vn('Thuan 12Thành Phố Hồ Chí Minh'),'胡志明市')
  assert.equal(vn('Đường Hà Nội'),unconfirmed)
  assert.equal(vn(''),unconfirmed)
  assert.equal(provinceOf('cn',{address:'外省总部',province:'广东省'}),'广东省')
})
