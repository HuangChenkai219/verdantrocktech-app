import {useEffect,useState} from 'react'
import {Database,ChevronRight,Search} from 'lucide-react'
import {Link} from 'react-router-dom'
import {api} from './client'
import {Drawer} from '../components/ui/Drawer'
import {countryLabels,type Country} from './lead-routes'
import {fetchPlans} from './collection-catalog'
import {displayTime} from './useCollectionDesk'
import type {ApiPage,PlanDto,RunDto} from './contracts'
import {useRead,ErrorNotice} from './connection'

const names:Record<string,string>={sg_acra:'ACRA 企业登记',sg_bca:'BCA 建筑企业名录',osm:'OpenStreetMap',overture:'Overture Maps',fixture:'隔离演练'}
const label=(p:PlanDto)=>names[p.spec.provider]||p.spec.provider
const country=(p:PlanDto)=>countryLabels[p.spec.scope.country_code.toLowerCase() as Country]||p.spec.scope.country_code
const fixture=(p:PlanDto)=>p.spec.handler==='offline_fixture'||p.spec.provider==='fixture'
const terms:Record<string,string>={
  ready_mix_concrete:'商品混凝土',precast_concrete:'预制混凝土',concrete_products:'混凝土制品',cement:'水泥',
  construction_materials:'建材制造',building_materials_supplier:'建材供应',construction_materials_distributor:'建材经销',
  building_contractor:'建筑承包',infrastructure_contractor:'基础设施承包',contractor_directory:'承包商名录',
  mineral_materials:'矿物材料',bca_materials_supply:'建材供应登记',
}
function unit(p:PlanDto){
  const list=p.spec.scope.industries?.map(k=>terms[k.replace(/_manufacturer$/,'')]??'其他行业')??[]
  return [...new Set(list)].join('、')
}
const times=(p:PlanDto)=>{
  const schedule=p.spec.schedule as {local_time?:string;local_times?:string[];timezone?:string}
  const zone=schedule.timezone==='Asia/Singapore'?'新加坡时间':schedule.timezone
  return [(schedule.local_times?.length?schedule.local_times:[schedule.local_time]).map(x=>x?.slice(0,5)).join('、'),zone].filter(Boolean).join(' ')||'—'
}
export function RegisteredPlans({revision}:{revision:number}){
  const [plans,setPlans]=useState<PlanDto[]>()
  const [failed,fail]=useState(false)
  const [filter,setFilter]=useState('')
  const [word,setWord]=useState('')
  const [status,setStatus]=useState('')
  const [selected,select]=useState<PlanDto>()
  const runs=useRead<ApiPage<RunDto>>(selected?{operation:'history',plan_id:selected.plan_id,offset:0}:null)
  useEffect(()=>{
    let closed=false
    fail(false);setPlans(undefined);select(undefined)
    fetchPlans(async offset=>(await api.read<ApiPage<PlanDto>>({operation:'plans',offset})).data)
      .then(d=>{if(!closed)setPlans(d)},()=>{if(!closed)fail(true)})
    return ()=>{closed=true}
  },[revision])
  const filtered=plans?.filter(p=>(!filter||p.spec.provider===filter)&&
    (!status||(status==='enabled'?p.enabled:!p.enabled))&&
    [country(p),label(p),unit(p),p.plan_id].join(' ').toLowerCase().includes(word.trim().toLowerCase()))
  return <>
    <div className="desk-controls">
      <label className="desk-search"><Search size={16}/><input aria-label="搜索已有计划" placeholder="搜索计划、地区或行业" value={word} onChange={e=>setWord(e.target.value)}/></label>
      <select aria-label="计划来源" value={filter} onChange={e=>setFilter(e.target.value)}><option value="">全部来源</option>
        {[...new Set(plans?.map(p=>p.spec.provider))].map(k=><option key={k} value={k}>{names[k]||k}</option>)}
      </select>
      <select aria-label="计划状态" value={status} onChange={e=>setStatus(e.target.value)}>
        <option value="">全部状态</option><option value="enabled">已启用</option><option value="disabled">未启用</option>
      </select>
      <span className="desk-count">{filtered?'共 '+filtered.length+' 项':''}</span>
    </div>
    {failed?<p role="alert">未能完整读取已有计划，请刷新状态。</p>:!plans?<p role="status">正在核对已有计划…</p>:<>
      <div className="desk-table">
        <table><thead><tr><th>计划来源</th><th>国家或地区</th><th>设定时刻</th><th>最近执行</th><th>状态</th><th>操作</th></tr></thead>
        <tbody>{filtered?.map(p=><tr key={p.plan_id}>
          <td><button className="desk-title" onClick={()=>select(p)}><Database size={17}/><span>{label(p)}<small className="desk-scope">{unit(p)||'未指定行业'}</small></span></button></td>
          <td>{country(p)}</td><td>{times(p)}</td><td>{displayTime(p.last_attempt_at)}</td>
          <td><span className="desk-state" data-tone={fixture(p)?'muted':p.enabled?'green':'muted'}>{fixture(p)?'演练 · ':''}{p.enabled?'已启用':'未启用'}</span></td>
          <td><button className="desk-link" onClick={()=>select(p)}>查看详情<ChevronRight size={14}/></button></td>
        </tr>)}</tbody></table>
        {!filtered?.length&&<p className="desk-empty">没有符合筛选条件的计划</p>}
      </div>
      <small className="desk-muted">完整保留后台计划。隔离演练不会产生正式线索，计划是否启用与最近一次执行结果分开显示。</small>
    </>}
    <Drawer open={!!selected} title="计划详情" onClose={()=>select(undefined)}>
      {selected&&<div className="desk-detail"><h3>{label(selected)}</h3>
        <dl>{[['国家或地区',country(selected)],['范围',unit(selected)||'—'],['类型',fixture(selected)?'隔离演练':'来源计划'],
          ['计划时刻',times(selected)],['下次计划',selected.enabled?displayTime(selected.next_run_at):'未启用'],['最近成功',displayTime(selected.last_success_at)]]
          .map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
        <h3>最近执行</h3><ErrorNotice error={runs.error}/>
        {runs.loading?'正在读取…':runs.data?.items.length===0?'暂无执行记录':runs.data?.items.map(r=>
          <p key={r.execution_id}><Link className="desk-link" to={'/leads/logs?run='+encodeURIComponent(r.execution_id)}>{displayTime(r.created_at)} · 查看记录</Link></p>)}
      </div>}
    </Drawer>
  </>
}
