import type {Country} from './lead-routes'
import type {VietnamSource} from './collection-control'
import type {PlanDto} from './contracts'

type TaskDefinition={
  id:string; country:Country; title:string; scope:string; action:string
  destination:string; kind:'manual'|'planner'|'settings'|'schedule'
}

// Registration is shared by the task list, creation drawer and source directory.
export const tasks=[
  {id:'cn',country:'cn',title:'广东六城联合采集',scope:'珠海、深圳、广州、佛山、中山、阳江',action:'中国大陆一键采集',destination:'/leads/database?scope=cn',kind:'manual'},
  {id:'vn',country:'vn',title:'越南多来源采集',scope:'优先续采缺页，按企业合并目录、资质与联系资料。',action:'越南一键采集',destination:'/leads/database?scope=vn',kind:'manual'},
  {id:'myhijau',country:'my',title:'MyHIJAU 绿色产品名录',scope:'从获准的产品目录识别制造商并核对公开联系方式。',action:'马来西亚一键采集',destination:'/leads/database?scope=my',kind:'manual'},
  {id:'cidb',country:'my',title:'CIDB 建材认证',scope:'合并历年产品认证，区分企业联系地址与工厂地址。',action:'CIDB 一键采集',destination:'/leads/database?scope=my',kind:'manual'},
  {id:'cream',country:'my',title:'CREAM 与官网补全',scope:'交叉核对认证记录和企业官网，补全已有企业。',action:'CREAM 与官网补全',destination:'/leads/database?scope=my',kind:'manual'},
  {id:'bca',country:'sg',title:'BCA 建筑企业名录',scope:'按采集参数筛选，优先复用留存，每批最多 1,000 条。',action:'一键采集',destination:'/leads/database?scope=sg',kind:'manual'},
  {id:'acra',country:'sg',title:'ACRA 企业登记',scope:'选择登记分片和行业，先预览批次与用量。',action:'打开批次规划',destination:'/leads/logs',kind:'planner'},
  {id:'wide',country:'sg',title:'ACRA 分片批量采集',scope:'按审核范围分批处理企业登记候选，核对队列和待续采分片。',action:'查看分片队列',destination:'/leads/logs',kind:'planner'},
  {id:'identity',country:'sg',title:'ACRA 企业身份核验',scope:'按注册号或完整法定名称核验 P 分片中的企业。',action:'打开身份核验',destination:'/leads/logs',kind:'planner'},
  {id:'overture',country:'sg',title:'Overture 地图采集',scope:'查看场所接收情况和批量队列，独立核对来源使用范围。',action:'查看地图队列',destination:'/leads/logs',kind:'planner'},
  {id:'osm',country:'sg',title:'OSM 本地场所接收',scope:'先检查本地地图来源包，再根据原有授权确认接收。',action:'检查接收范围',destination:'/leads/logs',kind:'planner'},
  {id:'query',country:'sg',title:'BCA 定向补查',scope:'按行业词或登记类别预览，补查结果先留存。',action:'设置补查范围',destination:'/leads/config',kind:'settings'},
  {id:'schedule',country:'sg',title:'新加坡定时采集',scope:'可使用 ACRA 单一来源，或按授权与 Overture 联合调度。',action:'配置定时采集',destination:'/leads/logs',kind:'schedule'},
] as const satisfies readonly TaskDefinition[]
export type Task=typeof tasks[number]
export type TaskId=Task['id']
export type Grant={state:string;until?:string;daily?:number}
export type Activity={today:number;n:number;ok:number;errors:number;pending:number;latest:string;cost:number}
export type TaskResult={
  added:number;enriched:number;existing:number;requests:number;failures?:number;partial?:boolean
  cached?:number;pending?:number;preview?:boolean;failed_pages?:number;held?:number;writes?:number
  directory_pages?:number;cached_pages?:number;pending_pages?:number;notices?:number
  visited?:number;entries?:number;products?:number;remaining?:number|null;matched?:number;expired?:number
  records?:number;duplicates?:number;review?:number;excluded?:number;targets?:number;indexed_pages?:number;online_pages?:number
  workheads?:Record<string,number>;companies?:number;outside?:number;complete?:number
  cities?:Record<string,{complete:number;matched:number;added:number;enriched:number}>
  yellow?:{denied:boolean;pages:number;records:number;local:number;pending:number}
  provincial?:{pages:number;records:number;local:number;cached:number;review:number;excluded:number;pending:number}
}
export type Snapshot={state:string;rows:number;operation_id?:string|null;error?:string|null;result?:TaskResult|null}
export type Summary={
  settings:{cache_only:boolean;workheads:string[]};day:string
  grants:Record<string,Grant>;usage:{provider:string;status:string;n:number;today:number;cost:number}[]
  workspace?:{grants:Record<string,Grant>;tasks:Partial<Record<TaskId,Snapshot>>;activity:Record<string,Activity>;
    previous?:Partial<Record<TaskId,{at:string;added:number|null;enriched:number|null}>>}
}
export type Source={
  id:string; country:Country; title:string; purpose:string; use:string; grant:string
  tasks:TaskId[]; provider:string; readOnly?:boolean
}
function source(country:Country,id:string,title:string,purpose:string,use:string,grant:string,ids:TaskId[],provider=grant):Source{
  return {country,id,title,purpose,use,grant,tasks:ids,provider}
}
export const sources:Source[]=[
  source('cn','cn_association','广东省预拌混凝土行业协会','行业识别','绿色生产历史名单、检验能力大对比名单，按原日期核对业务','cn_gd_six',['cn']),
  source('cn','cn_list','中国混凝土网','企业名录','六城公开目录、区级条目和关联企业详情，仅复用获准公开索引','cn_gd_six',['cn']),
  source('cn','cn_zh','珠海市住建局','资质核对','预拌混凝土核查、预拌砂浆备案及核查附件','cn_gd_history',['cn'],'cn_gd_six'),
  source('cn','cn_gz','广州市住建局','行业识别','预拌混凝土绿色生产历史名单，仅作有日期的业务依据','cn_gd_history',['cn'],'cn_gd_six'),
  source('cn','cn_zs','中山市住建局','资质核对','预拌混凝土生产企业名录与质量检查公示','cn_gd_six',['cn']),
  source('cn','cn_sz','深圳市住建局','资质核对','预拌混凝土生产企业查询与历史生产企业表','cn_gd_six',['cn']),
  source('cn','cn_sites','广东企业官网','联系补全','经核实的业务和联系方式','cn_gd_six',['cn']),
  {...source('cn','cn_zj','湛江市住建局','资质核对','已有线索按名录与主附件核对，定时采集中可单独维护','cn_gd_readymix',[]),readOnly:true},
  {...source('cn','cn_yf','云浮市住建局','企业名录','保留原有名单查询进度','cn_gd_readymix',[]),readOnly:true},
  source('vn','vn_moit','越南工贸部企业目录','企业名录','跨行业目录和企业经营范围','vn_materials',['vn']),
  source('vn','vn_institute','越南建设经济研究院','行业识别','建材价格及相关公示','vn_materials',['vn']),
  {...source('vn','vn_sites','越南企业官网','联系核实','仅核对已关联企业官网业务与联系信息','vn_materials',[]),readOnly:true},
  source('vn','vn_notices','越南省级建设主管部门','行业识别','各省公开建材公告及附件','vn_materials',['vn']),
  source('vn','vn_yellowpages','越南黄页','企业名录','管桩、干混砂浆及商品混凝土','vn_yellowpages',['vn']),
  source('vn','vn_provincial','山罗省开放数据平台','资质核对','登记信息、生产许可和产品公示，支持已有线索维护','vn_provincial',['vn']),
  source('my','myhijau','MyHIJAU','企业名录','绿色产品及制造商','myhijau',['myhijau']),
  source('my','my_cidb','CIDB 建材名录','企业名录','两版合并核对企业及证书，定时采集中可单独维护','cidb',['cidb']),
  source('my','my_ccpm','CIDB · CCPM','资质核对','本地认证及证书核验','cidb',['cidb']),
  source('my','my_convince','CIDB · CONVINCE','资质核对','公开认证查询','cidb',['cidb']),
  source('my','my_cream','CREAM','资质核对','预制构件与相关产品认证','cream',['cream']),
  source('my','my_sites','马来西亚企业官网','联系补全','核实企业和工厂信息','cream',['cream']),
  source('sg','sg_bca','BCA · 预制混凝土','企业名录','CR10B 企业登记及联系方式','CR10B',['bca'],'sg_bca'),
  source('sg','sg_scale','BCA · 四类建材登记','企业名录','商品混凝土、预制、构件和材料供应','scale',['bca'],'sg_bca'),
  source('sg','sg_query','BCA · 定向查询','行业识别','按登记类别或行业词补查','query',['query'],'sg_bca'),
  source('sg','sg_acra','ACRA 企业登记','企业名录','按登记分片与行业核对企业身份','sg_acra',['acra','schedule']),
  source('sg','sg_wide','ACRA · 分片批次','企业名录','按日额度串行处理登记候选','sg_wide',['wide'],'sg_acra_wide'),
  source('sg','sg_lookup','ACRA · P 分片','资质核对','企业注册号及法定名称','review',['identity'],'sg_lookup'),
  source('sg','overture','Overture Maps','地图资料','联合定时采集与企业地点匹配','overture',['overture','schedule']),
  source('sg','osm','OpenStreetMap · BBBike','地图资料','新加坡本地地图与场所资料','osm',['osm']),
  source('sg','geofabrik','OpenStreetMap · Geofabrik','地图资料','独立来源包，导入前核实使用范围','review',['osm'],'geofabrik'),
  {...source('sg','sg_sites','新加坡企业官网','联系补全','随企业核对流程单独审阅','sg_sites',[],'website'),readOnly:true},
]
// Settings group the same catalog by independently managed collection scope.
// Every source is represented once. Shared quotas are never summed.
function group(id:string,title:string,hint:string,ids:string[]){
  const entries=ids.map(id=>sources.find(s=>s.id===id)!)
  return {id,title,hint,country:entries[0].country,sources:entries}
}
export const settingGroups=[
  group('cn','广东六城联合采集','珠海、深圳、广州、佛山、中山、阳江。补充名录与原六城共享额度，历史证书不能证明当前在产。',['cn_association','cn_list','cn_zh','cn_sz','cn_gz','cn_zs','cn_sites']),
  group('zj','湛江住建名录','保留资质名录及历史公告。已有企业在定时采集中单独维护。',['cn_zj']),
  group('yf','云浮住建名录','保留原有进度，不自动重发未决请求。',['cn_yf']),
  group('bca','BCA 建筑企业名录','登记类别、本机留存与定向补查',['sg_bca','sg_scale','sg_query']),
  group('registry','ACRA 企业登记','企业登记、批量分片与法定身份核对',['sg_acra','sg_wide','sg_lookup']),
  group('other','地图与官网资料','场所匹配和企业联系方式核对',['overture','osm','geofabrik','sg_sites']),
  group('myhijau','MyHIJAU 绿色产品','制造商与绿色产品目录',['myhijau']),
  group('cidb','CIDB 建材认证','生产企业、产品与证书信息',['my_cidb','my_ccpm','my_convince']),
  group('cream','CREAM 与官网补全','证书与企业官网交叉核对',['my_cream','my_sites']),
  group('materials','工贸部与建材公告','跨行业目录、建材价格及省级公示',['vn_moit','vn_institute','vn_notices','vn_sites']),
  group('yellow','越南黄页','管桩、干混砂浆、商品混凝土',['vn_yellowpages']),
  group('provincial','山罗省开放数据','登记信息、许可和产品公示',['vn_provincial']),
]
export type SettingGroup=typeof settingGroups[number]
export const collectionCountries=[...new Set(settingGroups.map(group=>group.country))]
// Only groups with an explicit subnational scope. National directories are
// resolved from the unfiltered, authorized lead directory on the map.
export const collectionRegions:Record<string,string>={
  cn:'广东省',zj:'广东省',yf:'广东省',provincial:'山罗省',
}
export const variants=[
  {id:'materials',grant:'vn_materials',name:'工贸部与建材公告'},
  {id:'provincial',grant:'vn_provincial',name:'越南省级名录'},
  {id:'yellow',grant:'vn_yellowpages',name:'越南黄页'},
] as const
export const allowedSources=(grants:Record<string,Grant>)=>variants.filter(v=>grants[v.grant]?.state==='active').map(v=>v.id)
export function requestFor(id:TaskId,operation_id:string,source:VietnamSource='all',refresh=false){
  switch(id){
    case 'cn':return {operation:'china_collect',operation_id} as const
    case 'vn':
      if(source!=='all'&&!variants.some(v=>v.id===source))throw new Error('Invalid Vietnam source')
      return {operation:'vietnam_collect',operation_id,source} as const
    case 'myhijau':return {operation:'myhijau_collect',operation_id,refresh} as const
    case 'cidb':return {operation:'cidb_collect',operation_id} as const
    case 'cream':return {operation:'cream_collect',operation_id} as const
    case 'bca':return {operation:'bca_collection_start',operation_id} as const
    default:throw new Error('Use the corresponding planner')
  }
}
export function taskState(task?:Snapshot|null){
  if(!task)return '未知'
  const r=task.result
  if(task.state==='completed'&&(r?.partial||r?.failures||r?.failed_pages||r?.pending_pages||r?.yellow?.denied))return '部分完成'
  if(task.state==='waiting_budget')return '等待额度'
  if(task.state==='completed_with_errors')return '部分完成'
  if(task.state==='source_blocked')return '来源受阻'
  return ({idle:'待运行',queued:'已排队',reading:'运行中',matching:'运行中',collecting:'运行中',admitting:'入库中',pausing:'暂停中',paused:'已暂停',stopping:'停止中',stopped:'已停止',review:'待确认',completed:'已完成',blocked:'执行受阻',failed:'失败',running:'运行中',partial:'部分完成',succeeded:'已完成',needs_reconciliation:'待核对',waiting_budget:'等待额度'} as Record<string,string>)[task.state]||'未知'
}
export const running=(task?:Snapshot)=>!!task&&!['idle','completed','stopped','blocked','failed'].includes(task.state)
export async function fetchPlans(read:(offset:number)=>Promise<{items:PlanDto[];offset:number;next_offset:number|null}>){
  const plans:PlanDto[]=[]
  const seen=new Set<string>()
  let offset=0
  for(;;){
    const page=await read(offset)
    if(page.offset!==offset||!Array.isArray(page.items))throw Error('Invalid plan page')
    for(const item of page.items){
      if(!item.plan_id||seen.has(item.plan_id))throw Error('Duplicate plan')
      seen.add(item.plan_id);plans.push(item)
    }
    if(page.next_offset===null)return plans
    if(page.next_offset!==offset+page.items.length||page.next_offset<=offset||page.next_offset>10000)throw Error('Invalid plan offset')
    offset=page.next_offset
  }
}

export function activityOf(summary:Summary|undefined,s:Source):Activity|undefined{
  const current=summary?.workspace?.activity[s.id]
  if(current||!summary||s.country!=='sg'||s.provider==='sg_bca')return current
  const usage=summary.usage.filter(r=>r.provider===s.provider)
  if(!usage.length)return
  const sums:Activity={today:0,n:0,ok:0,errors:0,pending:0,cost:0,latest:''}
  for(const r of usage){
    sums.n+=r.n;sums.today+=r.today;sums.cost+=r.cost
    sums[r.status==='ok'?'ok':['UNKNOWN','reserved'].includes(r.status)?'pending':'errors']+=r.n
  }
  return sums
}
