import {countryLabels,type Country} from './lead-routes.ts'
import {sources} from './collection-catalog.ts'

export type Section='runs'|'requests'|'events'|'changes'
export type RecordRow={
  id:string;kind:'run'|'receipt'|'manual'|'request'|'event'|'audit'|'change'
  at:string;country:Country|'';provider:string;status:string
  plan?:string;trigger?:string;started?:string|null;ended?:string|null;error?:string|null
  synthetic?:boolean;tool?:boolean;source?:string;action?:string;run?:string;closed?:boolean
  preview?:boolean;pending_external?:boolean;cost?:number;http?:number;stage?:string;stages?:string[]
  processed?:number;requests?:number;added?:number;enriched?:number;existing?:number
  cached?:number;targets?:number;entries?:number;failures?:number;matched?:number
  pending?:number;review?:number;excluded?:number;duplicates?:number;records?:number
  visited?:number;writes?:number;held?:number;failed_pages?:number;pending_pages?:number
  times?:string[];zone?:string;joint?:boolean;enabled?:boolean;workheads?:string[];cache_only?:boolean
  quota?:number;until?:string;retention_days?:number;shard?:string;hours?:number;days?:number
}
export type RecordPage={items:RecordRow[];offset:number;next_offset:number|null;total:number}
export const rowKey=(r:RecordRow)=>r.kind+':'+r.id

export async function allRecords(read:(offset:number)=>Promise<RecordPage>){
  const items:RecordRow[]=[],seen=new Set<string>()
  let total:number|undefined
  for(;;){
    const p=await read(items.length)
    if(!p||p.offset!==items.length||!Number.isSafeInteger(p.total)||p.total<0||
      (total!==undefined&&total!==p.total)||!Array.isArray(p.items))throw Error('incomplete page')
    total=p.total
    for(const r of p.items){
      if(!r?.id||!r.kind||!r.provider||!r.status||!Number.isFinite(Date.parse(r.at))||seen.has(rowKey(r)))
        throw Error('inconsistent history')
      items.push(r);seen.add(rowKey(r))
    }
    if(p.next_offset===null){
      if(items.length!==total)throw Error('incomplete history')
      return items
    }
    if(!p.items.length||p.next_offset!==items.length||items.length>=total)throw Error('invalid cursor')
  }
}

export const providerLabels:Record<string,string>={
  lead_refresh:'线索自动维护',
  sg_bca:'BCA 建筑企业名录',sg_acra:'ACRA 企业登记',osm:'OpenStreetMap',overture:'Overture Maps',
  myhijau:'MyHIJAU 绿色产品',cidb:'CIDB 建材认证',cream:'CREAM 与官网补全',
  vn_materials:'工贸部与建材公告',vn_provincial:'山罗省开放数据',vn_yellowpages:'越南黄页',
  cn_gd_six:'广东六城联合采集',cn_gd_readymix:'湛江与云浮住建名录',fixture:'隔离演练',
  local_enterprise_map:'本地地图资料',manual_map_links_manual:'单家地图跳转',manual_map_links_google:'Google Maps 跳转',
  baidu_map_qr:'百度地图单家扫码',manual_map_links:'高德与 Google Maps',
  map02_trial_geoapify:'Geoapify 定位试验',map02_trial_tianditu:'天地图定位试验',map02_trial_sfmap:'丰图定位试验',
  review:'企业信息复核',admission:'正式线索准入',configuration:'采集配置',website:'企业官网',
}
export const providerTitle=(key:string)=>providerLabels[key]||'其他登记来源'
const sourceTitles=new Map(sources.map(s=>[s.id,s.title]))
export const regionName=(r:RecordRow)=>r.country?countryLabels[r.country]??'地区待核对':r.tool?'地图工具':'工作区'
const changes:Record<string,string>={
  settings:'维护设置',reserve:'预约核验',unreserve:'取消预约',
  rights:'登记使用范围',metadata:'目录读取',pilot:'样本审阅',once:'单次执行',download:'资料下载',
  identity:'企业身份核验',projection:'分片字段范围',lookup:'定向查询',range:'地点查询范围',
  batch:'批量范围',website:'官网核对',footer:'联系方式核对',
  grant:'来源授权',options:'采集参数',schedule:'定时设置',quota:'额度调整',scale:'登记范围',
  directory:'名录范围',wide:'批量分片',background:'后台调度',supplement:'补充范围',contact:'联系方式范围',
  admission_scope:'准入范围',query:'补查范围',navigation:'导航授权',
}
const actions:Record<string,string>={
  receive:'收到来源响应',local:'导入本机材料',linked_local:'关联本机材料',reject:'响应校验未通过',
  formal_lead_admitted:'单条准入',formal_lead_batch_admitted:'批量准入记录',
  formal_lead_profile_destination_reviewed:'核对企业信息用途',formal_lead_destination_reviewed:'核对线索去向',
  sg_bca_retain_evidence:'留存来源资料',sg_bca_save_options:'保存采集参数',
  acra_standing_worker_dispatch:'定时任务派发',acra_collection_attended_batch:'手动批次',
  acra_collection_close_unresolved:'未决事项结案',acra_wide_close_unresolved:'分片未决事项结案',
  sg_overture_batch_child:'地图子任务',sg_overture_footer_close_unresolved:'未决事项结案',
  acra_c_metadata_discovery:'登记目录检查',acra_c_observed_execute_once:'登记查询',
  acra_c_pinned_download:'获取指定版本',acra_standing_schedule_configuration:'定时参数保存',
  acra_wide_campaign_background_configure:'后台调度配置',configuration_write:'保存配置',
}
const eventLabels:Record<string,string>={
  request_reserved:'请求预留',checkpoint:'进度保存',queued:'任务排队',claimed:'任务已领取',version_locked:'确认来源版本',
  completed:'任务完成',provider_request_mapped:'关联来源请求',provider_checkpoint:'来源进度保存',
  closed_unresolved:'未决事项结案',provider_completed:'来源处理完成',run_paused:'任务暂停',cancelled:'取消任务',
  resumed:'继续执行',recovered:'恢复进度',failed:'任务失败',blocked:'执行受阻',started:'开始执行',
}
const reasons:Record<string,string>={
  response_format:'返回资料的格式未通过校验',unsafe_resume:'上次请求结果未确认，需核对原记录',
  invalid_registry_row:'登记内容不完整',invalid_ssic:'行业分类代码无效',authorization_scope:'超出当前授权范围',
  source_rights:'来源使用范围受限',resource_limit:'达到资源限制',request_budget:'达到请求额度',
  handler_failed:'处理过程发生异常',api_http_error:'来源服务返回异常',provider_error:'来源读取失败',
  content_review_required:'资料需要人工复核',metadata_projected_types_missing:'字段类型说明不完整',
  network_error:'网络连接失败',format_error:'资料格式不符',http_error:'来源响应异常',response_limit:'响应超过大小限制',
  task_timeout:'读取超时',emergency_stopped:'全局紧急停止已生效',authorization_expired:'授权已到期',
  authorization_revoked:'授权已撤销',authorization_missing:'尚未取得授权',revision_conflict:'记录已更新，请刷新核对',
}
export function recordTitle(r:RecordRow){
  if(r.kind==='event'&&r.action==='check')return '线索维护检查'
  if(r.trigger==='maintenance'&&r.provider==='cn_gd_readymix')return '湛江住建名录'
  if(r.kind==='audit')return actions[r.action??'']??'业务操作'
  if(r.kind==='event')return eventLabels[r.status]??reasons[r.status]??'运行事件'
  if(r.kind==='request'&&r.source&&sourceTitles.has(r.source))return sourceTitles.get(r.source)!
  if(r.kind==='change')return providerTitle(r.provider)+' · '+(changes[r.action??'']||'配置记录')+(r.shard?' · '+r.shard:'')
  if(r.source==='sg_query')return 'BCA 定向补查'
  return providerTitle(r.provider)
}
export function recordType(r:RecordRow){
  if(r.synthetic)return '隔离演练'
  if(r.tool)return '地图工具'
  if(r.kind==='change')return changes[r.action??'']||'配置记录'
  if(r.kind==='audit')return '业务事件'
  if(r.kind==='event')return '运行事件'
  if(r.kind==='request')return '来源请求'
  if(r.trigger==='maintenance')return '线索维护'
  if(r.kind==='receipt')return '入库回执'
  if(r.preview)return '仅预览'
  if(r.trigger==='schedule')return '定时采集'
  if(r.trigger==='manual'||r.kind==='manual')return '手动采集'
  return '后台执行'
}

export type Tone='green'|'amber'|'red'|'blue'|'muted'
export function displayStatus(r:RecordRow):{label:string;tone:Tone;state:string}{
  const status=(label:string,tone:Tone,state:string)=>({label,tone,state})
  if(r.kind==='change')return status('已记录','muted','recorded')
  if(r.kind==='event'&&eventLabels[r.status]&&!['failed','blocked','closed_unresolved','cancelled'].includes(r.status)){
    if(r.status==='completed'||r.status==='provider_completed')return status('完成','green','completed')
    return status('进度','blue','progress')
  }
  if(r.kind==='audit'&&r.status==='success'&&r.action!=='reject')return status('已记录','muted','recorded')
  if(r.status==='closed_unresolved'||r.closed&&['unknown','reserved'].includes(r.status))return status('未决已结案','muted','closed')
  if(r.pending_external||['needs_reconciliation','unconfirmed','reserved','unknown'].includes(r.status))
    return status(r.status==='reserved'?'预留待核对':'待核对','amber','pending')
  if(['completed','succeeded','ok','committed','success'].includes(r.status)&&r.action!=='reject')
    return status(r.kind==='request'?'成功':'已完成','green','completed')
  if(['running','queued','collecting','reading','admitting','matching','waiting'].includes(r.status))
    return status(r.status==='queued'?'排队中':r.status==='waiting'?'等待中':'执行中','blue','running')
  if(r.status==='partial')return status('部分完成','amber','partial')
  if(r.status==='skip_unchanged')return status('未变更','muted','skipped')
  if(['stopped','paused','cancelled'].includes(r.status))return status(r.status==='paused'?'已暂停':'已停止','muted','stopped')
  if(r.status==='blocked')return status('受阻','red','failed')
  if(r.status==='failed'||reasons[r.status]||r.action==='reject')return status('失败','red','failed')
  return status('待确认','muted','unclassified')
}
const refreshLabels:Record<string,string>={
  reserved:'已预留，发送情况待核对',send_intent:'发送结果待核对',receiving:'接收中断，需核对回执',
  saving_receipt:'回执保存结果待核对',settling:'账本结算待核对',before_send_failed:'发送前检查未通过',
  connect_failed:'连接超时，未建立连接',send_unknown:'发送结果未知，请勿重复提交',
  response_interrupted:'接收中断，未取得完整内容',receipt_failed:'回执保存失败，请核对原请求',
  settlement_failed:'账本结算未确认',write_failed:'正式写回失败',write_unknown:'正式写回结果待核对',
}
export function refreshStageText(stages?:string[]){
  return [...new Set(stages?.filter(key=>Object.prototype.hasOwnProperty.call(refreshLabels,key)).map(key=>refreshLabels[key]))].join(' · ')
}

export function summaryText(r:RecordRow){
  const detail=refreshStageText(r.stage?[r.stage]:r.stages)
  if(detail&&!r.closed)return detail
  if(r.action==='check')return '检查 '+r.processed+' 家 · 临期 '+r.pending+' 家'
  if(r.trigger==='maintenance')return '更新 '+(r.writes??'—')+' 家 · 请求 '+(r.requests??'—')+' 次'
  if(r.action==='unreserve')return '已取消单次核验'
  if(r.action==='reserve'&&r.until)return '一次核验 · '+new Date(r.until).toLocaleString('zh-CN',{hour12:false})
  if(r.action==='settings')return (r.enabled?'运行':'停用或暂停')+' · 每 '+r.hours+' 小时 · 提前 '+r.days+' 天'
  if(r.kind==='event'||r.kind==='audit')return providerTitle(r.provider)
  if(r.kind==='change'){
    if(r.action==='schedule')return [r.enabled===false?'关闭':'定时',r.joint?'联合采集':'单一来源',...(r.times??[])].join(' · ')
    if(r.action==='options')return [r.cache_only?'仅本机':'按授权采集',...(r.workheads??[])].join(' · ')
    return providerTitle(r.provider)
  }
  if(r.kind==='request'){
    if(r.closed)return '原请求未决，已结案'
    if(r.status==='ok')return r.tool?'操作已记录':'请求成功'
    if(r.status==='reserved'||r.status==='unknown')return '结果未确认，请勿重复发送'
    return reasons[r.status]??'请核对来源记录'
  }
  if(r.preview)return '仅预览 · 未入库'
  if(r.added!=null||r.enriched!=null)
    return [r.added!=null&&'新增 '+r.added,r.enriched!=null&&'补全 '+r.enriched].filter(Boolean).join(' · ')
  if(displayStatus(r).state==='closed')return '按原记录结案，结果未确认'
  if(r.error&&reasons[r.error])return reasons[r.error]
  if(displayStatus(r).state==='pending')return '原请求结果待确认'
  if(r.processed!=null)return '已处理 '+r.processed.toLocaleString('zh-CN')+' 条'
  return r.synthetic?'仅用于隔离演练':r.status==='completed'?'已完成，未提供数量':'查看执行详情'
}
export function runMetrics(rows:RecordRow[]){
  const counts={business:0,completed:0,partial:0,failed:0,pending:0,closed:0,exercises:0}
  for(const r of rows){
    if(r.synthetic){counts.exercises++;continue}
    counts.business++
    const k=displayStatus(r).state
    if(k==='completed'||k==='partial'||k==='failed'||k==='pending'||k==='closed')counts[k]++
  }
  return counts
}
export type Filters={text?:string;country?:string;provider?:string;state?:string;since?:string;until?:string;mode?:string;plan?:string;run?:string}
export const dayKey=(date:Date)=>[String(date.getFullYear()),String(date.getMonth()+1).padStart(2,'0'),String(date.getDate()).padStart(2,'0')].join('-')
export const timeText=(at:string)=>new Date(at).toLocaleTimeString('zh-CN',{hour12:false})
export function filterRecords(rows:RecordRow[],f:Filters){
  const terms=f.text?.trim().toLowerCase().split(/\s+/).filter(Boolean)??[]
  return rows.filter(r=>{
    if(f.country&&f.country!==r.country||f.provider&&f.provider!==r.provider||f.state&&f.state!==displayStatus(r).state||
       f.plan&&f.plan!==r.plan||f.run&&f.run!==r.run||f.mode==='exercise'&&!r.synthetic||
       f.mode==='business'&&(r.synthetic||r.tool)||f.mode==='tool'&&!r.tool)return false
    const date=dayKey(new Date(r.at))
    if(f.since&&date<f.since||f.until&&date>f.until)return false
    if(!terms.length)return true
    const text=[recordTitle(r),providerTitle(r.provider),sourceTitles.get(r.source??''),regionName(r),recordType(r),displayStatus(r).label,
      summaryText(r),date,r.id,r.run,r.plan,r.error,r.provider,r.status,r.http].join(' ').toLowerCase()
    return terms.every(t=>text.includes(t))
  })
}
