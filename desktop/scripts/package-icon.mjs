// Generate the Windows icon from the original artwork with the bundled Tauri CLI.
// Only the outer silhouette is masked. White inside the mark stays fully opaque.
import {execFileSync} from 'node:child_process'
import {copyFileSync, mkdirSync, readFileSync, writeFileSync} from 'node:fs'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'

const desktop=fileURLToPath(new URL('../',import.meta.url))
const scratch=join(desktop,'src-tauri','target','brand-icons')
const icons=join(desktop,'src-tauri','icons')
const photo=readFileSync(join(desktop,'src','assets','verdantrock.jpg'))
const input=join(scratch,'logo.svg')
mkdirSync(scratch,{recursive:true})
// Original 1254 x 1254 canvas. Inset slightly past the JPEG fringe at each edge.
writeFileSync(input,`<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
  width="1024" height="1024" viewBox="137 119 980 980">
  <defs><clipPath id="mark"><path d="M198 393 Q198 377 215 367 L610 150 Q627 141 645 150
    L1041 369 Q1056 377 1056 392 V821 Q1056 837 1040 846 L645 1068 Q627 1078 608 1068
    L215 848 Q199 839 199 823 Z"/></clipPath></defs>
  <image width="1254" height="1254" clip-path="url(#mark)" xlink:href="data:image/jpeg;base64,${photo.toString('base64')}"/>
</svg>`)
function render(source, sizes=[]){
  execFileSync(process.execPath,[join(desktop,'node_modules','@tauri-apps','cli','tauri.js'),
    'icon',source,'--output',scratch,...sizes.flatMap(n=>['-p',String(n)])],{cwd:desktop,stdio:'inherit'})
}
// Direct SVG rendering at 16–48 px aliases the embedded JPEG. Downsample from RGBA instead.
render(input,[1024])
const master=join(scratch,'1024x1024.png')
render(master)
const sizes=[16,20,24,28,30,32,36,40,42,48,54,56,60,64,72,80,84,96,128,256]
render(master,sizes)
// ICO directory followed by one independent 32-bit PNG per Windows scale.
const header=Buffer.alloc(6+16*sizes.length)
header.writeUInt16LE(1,2)
header.writeUInt16LE(sizes.length,4)
let offset=header.length
const layers=sizes.map((size,i)=>{
  const png=readFileSync(join(scratch,size+'x'+size+'.png'))
  if(png.readUInt32BE(16)!==size||png.readUInt32BE(20)!==size||png[25]!==6)throw Error('Expected square RGBA layer')
  const pos=6+16*i
  header[pos]=header[pos+1]=size===256?0:size
  header.writeUInt16LE(1,pos+4)
  header.writeUInt16LE(32,pos+6)
  header.writeUInt32LE(png.length,pos+8)
  header.writeUInt32LE(offset,pos+12)
  offset+=png.length
  return png
})
writeFileSync(join(icons,'icon.ico'),Buffer.concat([header,...layers]))
for(const file of ['icon.icns','icon.png','32x32.png','64x64.png','128x128.png','128x128@2x.png',
                   'StoreLogo.png',...[30,44,71,89,107,142,150,284,310].map(n=>'Square'+n+'x'+n+'Logo.png')]){
  copyFileSync(join(scratch,file),join(icons,file))
}
copyFileSync(join(scratch,'icon.png'),join(desktop,'app-icon.png'))
copyFileSync(join(scratch,'64x64.png'),join(desktop,'src','assets','favicon.png'))
