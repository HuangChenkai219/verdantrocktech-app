import test from 'node:test'
import assert from 'node:assert/strict'
import jsQR from 'jsqr'
import {checkedGrid,qrGrid,safeMapLink} from '../src/api/map-qr.ts'

test('domestic QR codes decode to the same WGS84 destination with opposite axes',async()=>{
  const a='https://uri.amap.com/marker?position=113.400000%2C22.200000&coordinate=wgs84&src=VerdantRock&callnative=1'
  const b='https://api.map.baidu.com/marker?output=html&src=webapp.VerdantRock.Visits&location=22.200000%2C113.400000&coord_type=wgs84&title=%E6%8B%9C%E8%AE%BF%E7%9B%AE%E7%9A%84%E5%9C%B0&content=%E8%AF%B7%E6%A0%B8%E5%AF%B9%E5%AE%9E%E9%99%85%E5%85%A5%E5%8F%A3'
  for(const [provider,link] of [['amap',a],['baidu',b]]){
    assert.ok((await checkedGrid(provider,link,[113.4,22.2])).length>20)
    await assert.rejects(checkedGrid(provider,link,[113.401,22.2]))
    await assert.rejects(checkedGrid(provider,link.replace('wgs84','gcj02')))
    await assert.rejects(checkedGrid(provider,link+'&origin=private'))
  }
  assert.equal(safeMapLink('baidu',b.replace('22.200000%2C113.400000','113.400000%2C22.200000')),false)
})

test('QR reads back the complete encoded address and expected provider, without an image service',()=>{
  for(const [provider,text] of [
    ['amap','https://uri.amap.com/search?keyword='+encodeURIComponent('示例混凝土厂 A&B + 南门')+'&city=440100&callnative=1'],
    ['amap','https://uri.amap.com/marker?position=113.123,22.456&coordinate=wgs84&callnative=1'],
    ['google','https://www.google.com/maps/search/?api=1&query='+encodeURIComponent('Đường Số 3, Tân An, Việt Nam')],
    ['google','https://www.google.com/maps/dir/?api=1&destination='+encodeURIComponent('88 Demo Road, #08-01, Singapore')+'&travelmode=driving'],
    ['google','https://www.google.com/maps/dir/?api=1&destination=1.3521%2C103.8198&travelmode=driving&dir_action=navigate'],
  ]){
    const grid=qrGrid(provider,text),scale=6,N=grid.length*scale
    const bytes=new Uint8ClampedArray(N*N*4).fill(255)
    grid.forEach((row,y)=>row.forEach((on,x)=>{
      if(!on)return
      assert.ok(x>=4&&y>=4&&x<grid.length-4&&y<grid.length-4)
      for(let j=y*scale;j<(y+1)*scale;j++)for(let i=x*scale;i<(x+1)*scale;i++)bytes.fill(0,4*(j*N+i),4*(j*N+i)+3)
    }))
    assert.equal(jsQR(bytes,N,N)?.data,text)
    assert.equal(safeMapLink(provider==='amap'?'google':'amap',text),false)
  }
})
test('QR rejects non-provider and ambiguous destinations',()=>{
  for(const [provider,url] of [
    ['amap','http://uri.amap.com/search?keyword=x'],
    ['amap','https://uri.amap.com@other.invalid/search?keyword=x'],
    ['amap','https://uri.amap.com/search?keyword=x&callback=https%3A%2F%2Fbad.invalid'],
    ['google','https://www.google.com/redirect?query=x'],
    ['google','https://www.google.com/maps/search/?api=1&query=X&query=Y'],
    ['google','https://www.google.com/maps/search/?api=1&query='+('x'.repeat(2048))],
    ['google','https://www.google.com/maps/search/?api=1&query=X#Z'],
    ['google','https://www.google.com/maps/dir/?api=1&destination=Example%2C%20Singapore&travelmode=driving&dir_action=navigate'],
    ['google','https://www.google.com/maps/dir/?api=1&travelmode=driving']
  ])assert.throws(()=>qrGrid(provider,url))
})
