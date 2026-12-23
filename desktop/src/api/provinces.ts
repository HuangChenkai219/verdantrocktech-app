import type {Country} from './lead-routes'

type Market=Exclude<Country,'sg'>
type Place={province?:string; address?:string}
export const unconfirmed='省份待核实'

// Match the administrative part of the address, never company, street or source names.
// Vietnamese historical addresses are grouped under the 34 units in effect since July 2025.
const vn:Record<string,string>={
  河内市:'ha noi|hanoi|hn',胡志明市:'ho chi minh|hcm|hcmc|tphcm|hochiminh|binh duong|ba ria vung tau|vung tau|br vt',
  海防市:'hai phong|haiphong|hai duong',岘港市:'da nang|danang|quang nam',顺化市:'hue|thua thien hue',
  芹苴市:'can tho|soc trang|hau giang',高平省:'cao bang',谅山省:'lang son',莱州省:'lai chau',
  奠边省:'dien bien',山罗省:'son la',宣光省:'tuyen quang|ha giang',老街省:'lao cai|yen bai',
  太原省:'thai nguyen|bac kan|bac can',富寿省:'phu tho|vinh phuc|hoa binh',北宁省:'bac ninh|bac giang',
  兴安省:'hung yen|thai binh',宁平省:'ninh binh|ha nam|nam dinh',广宁省:'quang ninh',清化省:'thanh hoa',
  乂安省:'nghe an',河静省:'ha tinh',广治省:'quang tri|quang binh',广义省:'quang ngai|kon tum',
  嘉莱省:'gia lai|binh dinh',庆和省:'khanh hoa|ninh thuan',林同省:'lam dong|dak nong|dac nong|binh thuan',
  得乐省:'dak lak|daklak|dac lac|phu yen',同奈省:'dong nai|binh phuoc',西宁省:'tay ninh|long an',
  永隆省:'vinh long|ben tre|tra vinh',同塔省:'dong thap|tien giang',金瓯省:'ca mau|bac lieu',安江省:'an giang|kien giang',
}
const my:Record<string,string>={
  柔佛州:'johor|johore|johor bahru|johor bharu|pasir gudang|skudai|kulai|pontian|batu pahat|muar|segamat|kluang|senai|mersing|gelang patah|kota tinggi',
  吉打州:'kedah|alor setar|alor star|sungai petani|kulim|langkawi|sik|jitra|gurun|baling',
  吉兰丹州:'kelantan|kota bharu|pasir mas|gua musang|machang|tanah merah',
  马六甲州:'melaka|malacca|alor gajah|ayer keroh|jasin',
  森美兰州:'negeri sembilan|negeri sembilan dk|n sembilan|seremban|nilai|bahau|port dickson|senawang',
  彭亨州:'pahang|kuantan|temerloh|bentong|mentakab|raub|pekan|jerantut',
  槟城州:'pulau pinang|p pinang|penang|butterworth|georgetown|george town|bayan lepas|bukit mertajam|perai|prai',
  霹雳州:'perak|ipoh|taiping|teluk intan|sitiawan|batu gajah|kampar|lumut',
  玻璃市州:'perlis|kangar|arau|padang besar',沙巴州:'sabah|kota kinabalu|sandakan|tawau|lahad datu|keningau|papar|tuaran',
  砂拉越州:'sarawak|kuching|miri|sibu|bintulu|samarahan|kota samarahan|sarikei|serian',
  雪兰莪州:'selangor|shah alam|petaling jaya|klang|kajang|rawang|puchong|subang jaya|bangi|sepang|semenyih|selayang|banting|dengkil|balakong',
  登嘉楼州:'terengganu|trengganu|kuala terengganu|kemaman|dungun|jerteh|jertih|besut|cukai',
  吉隆坡联邦直辖区:'kuala lumpur|kl',布城联邦直辖区:'putrajaya',纳闽联邦直辖区:'labuan',
}
const normalize=(s:string)=>s.toLowerCase().normalize('NFD').replace(/\p{M}/gu,'').replace(/đ/g,'d')
  .replace(/[.\-–—()]/g,' ').replace(/\s+/g,' ').trim()
const aliases=(names:Record<string,string>)=>new Map(Object.entries(names).flatMap(([label,words])=>
  [label,...words.split('|')].map(word=>[word,label] as const)))
const byName={vn:aliases(vn),my:aliases(my)}
const towns:Record<string,string>={
  雪兰莪州:'jenjarom|bandar sunway|sungai buloh|batang kali|seri kembangan|bandar sri damansara|balakong|batu caves|port klang|ampang jaya|telok panglima garang|taman puchong utama|selangor jeram|pusat perdagangan taman dagang ampang',
  柔佛州:'labis|parit yaani|simpang renggam|tangkak|pekan nanas|yong peng|johor darul takzim|sri gading|ulu choh|buloh kasap|ledang',
  沙巴州:'sipitang|penampang|likas|putatan|keningau|kota belud|kota marudu|kota kinabalu industrial park',
  吉兰丹州:'tumpat|kuala krai',
  吉打州:'yan|kuala nerang|pokok sena',
  砂拉越州:'betong rimbunan hijau|mukah|sri aman|limbang|batu kawa',
  马六甲州:'bukit rambai|merlimau|krubong|cheng',玻璃市州:'chuping',
  霹雳州:'gerik|kamunting|gunung rapat|enggor|batu gajah|parit buntar|tapah|lahat|kampung kepayang|chemor|padang rengas|manjung|sri rapat|kg kepayang',
  森美兰州:'gemas|taman rasah jaya',
  登嘉楼州:'marang|kuala nerus|kuala berang',槟城州:'sungai jawi|seberang perai',
  彭亨州:'kuala lipis|cameron highlands|bandar bera|ringlet|kuantan perdana',吉隆坡联邦直辖区:'sri petaling|bandar baru sri petaling|taman danau desa|taman bukit maluri kepong|kg pandan',
}
for(const [town,label] of aliases(towns))byName.my.set(town,label)
const myPlaces=Array.from(byName.my).sort(([a],[b])=>b.length-a.length)
export const provinceLabels:Record<Market,string[]>={cn:['广东省'],vn:Object.keys(vn),my:Object.keys(my)}
export const provinceScope=(codes:Country[]):Market|undefined=>codes.length===1&&codes[0]!=='sg'?codes[0]:undefined

function locate(country:'my'|'vn',text:string){
  const fragments=normalize(text.replace(/\s*[-–—]\s+/g,', ')).split(/\s*[,;，/\n]\s*/).filter(Boolean).reverse()
  for(const raw of fragments.slice(0,3)){
    const area=raw.replace(/\b(?:viet ?nam|malaysia)$/,'').trim()
    if(!area)continue
    if(country==='vn'){
      const n=area.replace(/^(?:tinh|thanh pho|tp|t p|t)\s*/,'').replace(/\s+(?:city|province|[0-9]{5,6})$/,'').trim()
      return byName.vn.get(area)??byName.vn.get(n)??byName.vn.get(area.split(/(?:^|[^a-z])(?:tinh|thanh pho|tp) /).pop()!)
    }
    const n=area.replace(/^\d{5}\s+/,'').replace(/\s+\d{5}$/,'')
      .replace(/^(?:w p|wp|wilayah persekutuan|federal territory of)\s+/,'')
      .replace(/\s+(?:darul .+|darul\w+|d e|d ehsan|dk|ft)$/,'')
    const exact=byName.my.get(n)
    if(exact)return exact
    if(/^[0-9]{5}$/.test(n))continue
    const tail=n.match(/(?:^|\s)\d{5}\s+(.+)$/)?.[1]
    if(tail&&byName.my.has(tail))return byName.my.get(tail)
    const town=myPlaces.find(([place])=>place.length>=4&&n.endsWith(' '+place))
    if(town&&!/(?:^| )(jalan|jln|lorong|taman|kampung|kg|bukit|tanjung|sungai|lembah)$/.test(n.slice(0,-town[0].length).trim()))return town[1]
    if(!/^(jalan|jln|lorong|lot|no |taman)/.test(n)){
      const state=n.match(/ (johor|sabah|sarawak|melaka|kelantan|kedah|perak|pahang|perlis|pulau pinang|penang|selangor|negeri sembilan|terengganu|kuala lumpur)$/)?.[1]
      if(state)return byName.my.get(state)
    }
  }
}
export function provinceOf(country:Market,row:Place):string{
  if(country==='cn')return row.province==='广东省'?row.province:unconfirmed
  return locate(country,row.province||'')??locate(country,row.address||'')??unconfirmed
}
