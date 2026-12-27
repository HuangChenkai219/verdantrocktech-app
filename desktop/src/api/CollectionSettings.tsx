import {useEffect,useMemo,useState} from 'react'
import {Link,useSearchParams} from 'react-router-dom'
import {ArrowUpRight,Check,ChevronRight,Database,FileClock,Globe2,Layers3,RefreshCw,
  Search,SearchCheck,Settings2,ShieldCheck,Timer,X} from 'lucide-react'
import {PageActions} from '../layouts/PageActions'
import {Drawer} from '../components/ui/Drawer'
import {Tabs} from '../components/ui/Tabs'
import {ErrorNotice} from './connection'
import {countryLabels,type Country} from './lead-routes'
import {activityOf,collectionCountries,settingGroups,sources,tasks,type SettingGroup} from './collection-catalog'
import {displayTime,grantName,useCollectionDesk,type Desk} from './useCollectionDesk'
import {industryLabels} from './BusinessLeads'
import {LeadOperations} from './LeadOperations'
import {RegisteredPlans} from './RegisteredPlans'
import {AcraAutomationSettings} from '../pages/settings/AcraAutomationSettings'
import {MarketIllustration} from './MarketIllustration'
import {ConfigArchive} from './ConfigArchive'
import './collection-desk.css'
import './collection-pages.css'

const areas:Country[]=collectionCountries
const tabs=[{key:'scope',label:'采集范围'},{key:'industry',label:'行业与准入'},
  {key:'plans',label:'定时与计划'},{key:'archive',label:'配置记录'}]
const purpose:Record<string,string>={
  mix:'商品混凝土、工程混凝土与搅拌站',spun:'预应力管桩及其他离心混凝土制品',
  precast:'预制构件、预制厂及混凝土制品',cement:'水泥与胶凝材料生产、粉磨',
  mortar:'干混砂浆及水泥基建材生产',project:'有明确产品应用依据的专项工程',
}
const cadence:Record<string,string>={cn:'广东省',sg:'登记与场所',my:'产品与认证',vn:'名录与公告'}

function Policy(){
  return <div className="cs-policy">
    <section className="ops-sheet">
      <div className="ops-subhead"><Layers3 size={18}/><h2>目标行业</h2><small>同一企业可归入多个行业</small></div>
      <div className="cs-industries">{Object.keys(industryLabels).map((k,i)=>
        <div key={k}><b>{String(i+1).padStart(2,'0')}</b><div><strong>{industryLabels[k]}</strong><p>{purpose[k]}</p></div></div>)}</div>
    </section>
    <section className="ops-sheet">
      <div className="ops-subhead"><ShieldCheck size={18}/><h2>正式线索准入</h2></div>
      <p>经营内容须与超级粉煤灰、超级掺合料或管桩免压蒸掺合料相关。行业分类只用于发现企业。</p>
      <div className="cs-fields">{['企业名称','注明类型的地址','基本业务类型','企业联系方式'].map(v=>
        <span key={v}><Check size={15}/>{v}</span>)}</div>
      <div className="ops-rule"><strong>去重与补全</strong><p>按企业身份去重，同一企业跨来源补全缺失字段。名称相同或共用网站不能单独确认同一法人。</p></div>
      <div className="ops-rule"><strong>地址与联系方式</strong><p>分别保留登记、办公与生产地址。公开登记的企业联系方式默认归该企业，存在明确归属冲突时再核实。</p></div>
      <div className="ops-rule"><strong>历史资料</strong><p>历史登记可以证明经营内容。读取和留存仍受来源许可及期限约束。</p></div>
    </section>
  </div>
}

function GroupDetail({group,desk,onSaved,focus}:{group:SettingGroup;desk:Desk;onSaved:()=>void;focus:string}){
  const controls=Array.from(new Set(group.sources.flatMap(s=>s.tasks))).map(id=>tasks.find(t=>t.id===id)!)
  return <div className="ops-detail">
    <div className="ops-eyebrow"><Globe2 size={15}/>{countryLabels[group.country]}<span>·</span>{group.sources.length} 个来源</div>
    <p>{group.hint}</p>
    {group.id==='bca'&&<LeadOperations mode="parameters" embedded onSaved={onSaved}/>}
    {group.id==='registry'&&desk.acra.data?.standing&&<div className="ops-rule">
      <strong>企业登记范围</strong><p>已授权 {desk.acra.data.standing.shards.length} 个分片 ·
        {desk.acra.data.standing.manual?' 可手动执行':' 未开放手动执行'} · {desk.acra.data.standing.automatic?'允许定时':'仅限手动'}</p>
    </div>}
    <div className="ops-subhead"><Database size={16}/><h3>来源及使用范围</h3></div>
    {group.sources.map(s=>{
      const grant=desk.grants[s.grant],usage=activityOf(desk.data,s)
      return <div className="ops-source" key={s.id} data-target={s.id===focus}>
        <div><strong>{s.title}</strong><span className="ops-plain">{s.readOnly?'仅回读':grantName(grant)}</span></div>
        <p>{s.use}</p>
        <div className="ops-meta">
          {grant?.daily!=null&&<span>授权日额度 {grant.daily} 次</span>}
          {grant?.until&&<span>有效至 {displayTime(grant.until).split(' ')[0]}</span>}
          {usage&&<span>累计请求 {usage.n} 次</span>}
        </div>
        <Link className="ops-link" to={'/leads/sources?source='+s.id}>来源详情<ChevronRight size={14}/></Link>
      </div>
    })}
    {new Set(group.sources.map(s=>s.grant)).size<group.sources.length&&
      <small>同一授权下的来源共享额度，按 UTC 日计算。</small>}
    <div className="ops-links">
      {controls.filter(t=>t.kind!=='settings'&&t.id!=='bca').map(t=>
        <Link className="ops-link" key={t.id} to={t.kind==='schedule'?'/leads/tasks?tab=schedule':'/leads/tasks?task='+t.id}>
          {t.kind==='manual'?'查看任务参数':t.action}<ArrowUpRight size={14}/>
        </Link>)}
      <Link className="ops-link" to={'/leads/logs?country='+group.country}>查看本地区日志<ChevronRight size={14}/></Link>
    </div>
  </div>
}

function ScopeCard({code,groups,desk,open}:{code:Country;groups:SettingGroup[];desk:Desk;open:(g:SettingGroup)=>void}){
  const count=sources.filter(s=>s.country===code).length
  return <section className="mc-card" data-market={code}>
    <header><MarketIllustration country={code}/>
      <div><h2>{countryLabels[code]}</h2><span>{code.toUpperCase()}</span></div>
      <p>{cadence[code]}<i/> {count} 个来源</p></header>
    <div className="mc-list">{groups.map(g=>{
      const rights=g.sources.map(s=>desk.grants[s.grant])
      const readonly=g.sources.every(s=>s.readOnly)
      const active=rights.every(v=>v?.state==='active')
      const mixed=rights.some(v=>v?.state==='active')
      const urgent=rights.some(v=>['authorization_expired','authorization_revoked','revoked','authorization_missing','source_rights'].includes(v?.state))
      const hint=g.id==='bca'&&desk.data?(desk.data.settings.cache_only?'仅本机留存':desk.data.settings.workheads.length+' 个类别'):
        readonly?'仅回读':active?'已授权':urgent?'需核对':mixed?'按来源授权':rights.some(v=>v?.state==='review')?'按需审阅':grantName(rights[0])
      return <button className="mc-item" type="button" key={g.id} data-group={g.id} title={g.hint} onClick={()=>open(g)}>
        <span>{g.title}</span>
        <small data-tone={readonly?'muted':urgent?'amber':active?'green':'neutral'}>{hint}</small>
        <ChevronRight size={15}/>
      </button>
    })}</div>
  </section>
}

function PlanView({desk,revision,settings}:{desk:Desk;revision:number;settings:()=>void}){
  const current=desk.acra.data?.scheduler
  const s=current?.settings
  const times=s?.local_times?.length?s.local_times:s?.local_time?[s.local_time]:[]
  return <div className="desk cs-plans">
    <section className="ops-sheet cs-schedule">
      <span className="ops-symbol"><Timer size={20}/></span>
      <div><h3>{s?.joint_overture?'ACRA 与 Overture 联合采集':'新加坡定时采集'}</h3>
        <p>{!s?'正在核对设置':!s.enabled?'当前未启用':current?.state==='authorization_required'?'授权待核对':!current?.host?'调度离线':'已启用'}
        {times.length?' · '+times.map(v=>v.slice(0,5)).join('、')+' · '+(s?.timezone==='Asia/Shanghai'?'北京时间':s?.timezone==='Asia/Singapore'?'新加坡时间':s?.timezone||'时区待核对'):''}</p>
        {s?.enabled&&current?.next_run_at&&<small>下次计划 {displayTime(current.next_run_at)}</small>}
      </div>
      <button className="btn" onClick={settings}><Settings2 size={15}/>配置定时采集</button>
    </section>
    <div className="ops-subhead"><FileClock size={17}/><h3>已登记计划</h3></div>
    <RegisteredPlans revision={revision}/>
  </div>
}

export function CollectionSettings(){
  const desk=useCollectionDesk()
  const [params,set]=useSearchParams()
  const [word,search]=useState('')
  const [revision,refresh]=useState(0)
  const [schedule,toggle]=useState(false)
  const query=params.get('section')==='query'
  const legacy=params.get('tab')||''
  const selectedSource=params.get('source')??''
  const initial=params.get('section')==='bca'||query?'bca':params.get('group')
  const selected=settingGroups.find(g=>g.id===initial||g.sources.some(s=>s.id===selectedSource))
  const tab=tabs.some(t=>t.key===legacy)?legacy:legacy==='dedup'?'industry':legacy?'archive':'scope'
  const groups=useMemo(()=>settingGroups.filter(g=>{
    const text=[g.title,g.hint,countryLabels[g.country],g.country,...g.sources.flatMap(s=>[s.title,s.use,s.purpose])].join(' ')
    return text.toLowerCase().includes(word.toLowerCase().trim())
  }),[word])
  const reload=()=>{desk.refresh();desk.acra.refresh();desk.wide.refresh();refresh(r=>r+1)}
  useEffect(()=>{if(tab!=='scope')search('')},[tab])
  function switchTab(k:string){set(k==='scope'?{}:{tab:k},{replace:true})}
  return <div className="collection-page cs-page" data-live-page="configs">
    <PageActions>
      <button className="btn" onClick={reload}><RefreshCw size={15}/>刷新</button>
      <Link className="btn btn--primary" to="/leads/tasks">采集任务<ArrowUpRight size={15}/></Link>
    </PageActions>
    <div className="ops-tabs">
      <Tabs items={tabs} activeKey={tab} onChange={switchTab}/>
      {tab==='scope'&&<label className="ops-search"><Search size={16}/>
        <input aria-label="搜索采集配置" placeholder="搜索国家、来源或范围" value={word} onChange={e=>search(e.target.value)}/>
        {word&&<button type="button" className="ops-clear" aria-label="清空搜索" onClick={()=>search('')}><X size={14}/></button>}
      </label>}
    </div>
    <ErrorNotice error={desk.error??desk.acra.error??desk.wide.error}/>
    {tab==='scope'&&<div className="cs-scroll">
      <div className="mc-grid">{areas.map(c=>{
        const list=groups.filter(g=>g.country===c)
        return list.length?<ScopeCard code={c} groups={list} key={c} desk={desk} open={g=>set({group:g.id},{replace:true})}/>:null
      })}</div>
      {!groups.length?<div className="ops-empty">没有匹配的配置 <button className="btn btn--sm" onClick={()=>search('')}>清空搜索</button></div>:
      <div className="cs-summary">
        <span><span className="ops-dot"/>{groups.length} 组采集范围 · {groups.flatMap(g=>g.sources).length} 个来源</span>
        <Link className="ops-link" to="/leads/config?section=query"><SearchCheck size={15}/>BCA 定向补查</Link>
      </div>}
    </div>}
    {tab==='industry'&&<div className="cs-scroll"><Policy/></div>}
    {tab==='plans'&&<PlanView desk={desk} revision={revision} settings={()=>toggle(true)}/>}
    {tab==='archive'&&<ConfigArchive revision={revision} initialKind={legacy} provider={params.get('provider')??''}/>}
    <Drawer open={!!selected} title={selected?.title||'采集范围'} width={538} onClose={()=>switchTab('scope')}>
      {selected&&<GroupDetail group={selected} desk={desk} onSaved={reload} focus={selectedSource}/>}
    </Drawer>
    <Drawer open={schedule} title="定时采集" width={790} onClose={()=>{toggle(false);desk.acra.refresh()}}>
      {schedule&&<AcraAutomationSettings section="schedule"/>}
    </Drawer>
  </div>
}
