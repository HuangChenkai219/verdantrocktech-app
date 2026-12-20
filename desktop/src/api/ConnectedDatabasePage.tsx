import {CrossSourcePanel} from './MultiSourcePanel';
import {EteamsPreview} from './EteamsPreview';
import {PlaceMap} from './PlaceMap';
import {FieldReviewPanel} from './FieldReviewPanel';
import {planningContextKey} from './d5-planning';
import {QualityPanel,type QualityResult} from './QualityPanel';
import {LeadCustomerPanel} from './LeadCustomerPanel';
import {Link,useSearchParams} from 'react-router-dom';
import {FormalLeadPanel} from './FormalLeadPanel';
import {ReviewQueue,RelationshipPanel} from './ExperiencePanels';
import {useControlRead} from './control-client';
import { useEffect, useState } from "react";
import { Table, type Column } from "../components/ui/Table";
import { Drawer } from "../components/ui/Drawer";
import { Tabs } from "../components/ui/Tabs";
import { Tag } from "../components/ui/Tag";
import { SearchIcon } from "../components/ui/icons";
import { ConnectionBar, ErrorNotice, useRead, useConnection } from "./connection";
import type { ApiPage, EvidenceDto, LeadDto } from "./contracts";
import { leadView, pageSummary } from "./view-model";
import { ReviewPanel } from "./ReviewPanel";
import { ExportPanel } from "./ExportPanel";
import { AcraCandidatePanel } from "./AcraCandidatePanel";

type Row=ReturnType<typeof leadView>;
const labels:Record<string,string>={name:"企业名称",country:"国家",region:"省份/城市",category:"企业类别",address:"企业地址",phone:"联系电话",website:"企业网站",source:"数据来源",production:"验证状态",review:"复核状态",sync:"E-teams 同步"};
const widths=[240,90,100,110,240,140,180,160,96,96,106];
export default function ConnectedDatabasePage(){
  const c=useConnection();const [params]=useSearchParams();
  const key=planningContextKey(c.session,c.generation)+String(c.error?.code);
  if((c.health?.startup_profile==='DEV_LOCAL_NORMAL'||params.get('scope')==='registry')&&params.get('scope')!=='formal'&&!params.has('lead')&&params.get('scope')!=='places'){
    return <div className="page" data-live-page="leads">
      <header className="page__header"><h1 className="page__title">线索数据库</h1>
        <div className="toolbar"><Link className="btn btn--text" to="/leads/database?scope=formal">正式线索</Link>
        <Link className="btn btn--text" to="/leads/map">企业地图与去重</Link>
        <Link className="btn btn--text" to="/leads/database?scope=places">来源地点</Link></div></header>
      <ConnectionBar/><h2>ACRA 登记候选</h2>
      <p>按获准范围显示在期登记观察。点击企业名称核对来源、产品关联和复核历史。</p>
      <AcraCandidatePanel key={key} routeFilters/>
    </div>;
  }
  return params.get('scope')==='formal'?<div className="page" data-live-page="formal-leads">
    <div className="toolbar"><Link className="btn btn--text" to="/leads/database">来源候选</Link><Link className="btn btn--text" to="/leads/database?scope=registry">登记候选</Link><Link className="btn btn--text" to="/leads/map">企业地图</Link></div>
    <ConnectionBar/><FormalLeadPanel key={key} routeFilters/></div>:<DatabaseSession key={key}/>;
}
function DatabaseSession(){
  const [keyword,setKeyword]=useState("");const [search,setSearch]=useState("");const [offset,setOffset]=useState(0);
  const [selected,setSelected]=useState<string[]>([]);const [current,setCurrent]=useState<LeadDto|null>(null);
  const [tab,setTab]=useState("basic");const [visible,setVisible]=useState(Object.keys(labels));const [menu,setMenu]=useState(false);
  const connection=useConnection();const [query,setQuery]=useSearchParams();const [reviewQueue,setReviewQueue]=useState(false);
  const [acraCandidates,setAcraCandidates]=useState(false);
  const normal=connection.health?.startup_profile==='DEV_LOCAL_NORMAL';
  const [filter,setFilter]=useState({provider:(normal?'all':'sg_acra') as 'sg_acra'|'osm'|'overture'|'all',country_code:useConnection().session?.countries[0]||'',region:'',industry:'',review_status:'',sort_by:'id' as 'id'|'company_name',sort_order:'asc' as 'asc'|'desc'});const [applied,setApplied]=useState(filter);
  const list=useRead<ApiPage<LeadDto>>({operation:"leads",...applied,region:applied.region||undefined,industry:applied.industry||undefined,review_status:applied.review_status||undefined,text:search,offset});
  useEffect(()=>{if(query.get('lead'))setReviewQueue(false);},[query]);
  const linked=useRead<LeadDto>(query.get('lead')?{operation:'lead',id:query.get('lead')!}:null);useEffect(()=>{if(linked.data)setCurrent(linked.data);},[linked.data]);
  const [placesOffset,setPlacesOffset]=useState(0);
  useEffect(()=>{setPlacesOffset(0);},[current?.id]);
  const quality=useControlRead<QualityResult>(current&&tab==='quality'?{operation:'quality',id:current.id}:null);
  const detail=useRead<LeadDto>(current?{operation:"lead",id:current.id}:null);
  const evidence=useRead<EvidenceDto>(current&&tab==="verify"?{operation:"evidence",id:current.id}:null);
  const suggestions=useRead<ApiPage<Record<string,unknown>>>(current&&tab==="dedup"?{operation:"suggestions",id:current.id}:null);
  const places=useRead<ApiPage<LeadDto>>(current&&tab==="map"?{operation:"places",id:current.id,offset:placesOffset}:null);
  const relations=useRead<ApiPage<Record<string,unknown>>>(current&&tab==="dedup"?{operation:"relationships"}:null);
  const rows=(list.data?.items||[]).map(leadView);
  const columns:Column<Row>[] = Object.keys(labels).filter(k=>visible.includes(k)).map(key=>({key,title:labels[key],width:widths[Object.keys(labels).indexOf(key)],
    render:r=>key==="name"?<span className="link">{r.name}</span>:key==="sync"?"未接入":key==="production"?<Tag tone="neutral">生产：{r.production}</Tag>:key==="review"?<Tag tone="neutral">{r.review}</Tag>:String(r[key as keyof Row]??"—")}));
  columns.push({key:'crm',title:'客户关联',width:170,render:r=><LeadCustomerPanel leadId={r.id} compact/>});
  columns.push({key:'storage',title:'存储范围',width:150,render:r=><Tag tone="neutral">{r.raw.storage_scope==='isolated_business'?(r.raw.persistence?.input_origin==='approved_real_osm_package'?'真实 OSM 许可包':r.raw.persistence?.input_origin==='reviewed_acra_new_capture'?'ACRA 新封存观察':'历史真实资料重放'):r.raw.storage_scope==='synthetic_test'?'测试已持久化':r.raw.synthetic?'隔离合成记录':'数据库记录'}</Tag>});
  const d=detail.data?leadView(detail.data):null;
  return <div className="page" data-live-page="leads">
    <header className="page__header"><div><h1 className="page__title">线索数据库</h1><div className="page__subtitle">{list.data?pageSummary(list.data):list.loading?"正在读取隔离后台…":"未取得后台数据"} · 数据库候选与测试存储分别标识，不代表销售资格</div></div>
      <div className="toolbar"><Link className="btn btn--text" to="/leads/database?scope=formal">正式线索</Link>{normal?<span>仅限本机核对，导出未获授权</span>:<ExportPanel search={search}/>}</div></header>
    <ConnectionBar review/><ErrorNotice error={list.error}/>
    <div className="toolbar" style={{flexWrap:"wrap"}}><div style={{position:"relative"}}><input className="input input--search" style={{paddingLeft:30}} placeholder="搜索企业名称" value={keyword} onChange={e=>setKeyword(e.target.value)} onKeyDown={e=>{if(e.key==="Enter"){setSearch(keyword);setApplied(filter);setOffset(0);}}}/><span style={{position:"absolute",left:9,top:7}}><SearchIcon size={14}/></span></div>
      <button className="btn" onClick={()=>{setSearch(keyword);setApplied(filter);setOffset(0);list.refresh();}}>查询</button>
      <select className="select" aria-label="筛选国家" value={filter.country_code} onChange={e=>setFilter(f=>({...f,country_code:e.target.value,region:'',industry:''}))}>{(connection.session?.countries||['SG']).map(code=><option key={code}>{code}</option>)}</select>
      <select className="select" aria-label="筛选数据来源" value={filter.provider} onChange={e=>setFilter(f=>({...f,provider:e.target.value as typeof f.provider}))}><option value="sg_acra">ACRA 历史候选</option><option value="overture">Overture</option><option value="osm">OSM · ODbL字段受限</option><option value="all">全部允许来源</option></select>
      <input className="input" aria-label="筛选地区" placeholder="后台精确地区" value={filter.region} onChange={e=>setFilter(f=>({...f,region:e.target.value}))}/><input className="input" aria-label="筛选行业" placeholder="行业键" value={filter.industry} onChange={e=>setFilter(f=>({...f,industry:e.target.value}))}/>
      <input className="input" aria-label="筛选复核状态" placeholder="后台复核状态" value={filter.review_status} onChange={e=>setFilter(f=>({...f,review_status:e.target.value}))}/>
      <select className="select" aria-label="服务端排序字段" value={filter.sort_by} onChange={e=>setFilter(f=>({...f,sort_by:e.target.value as 'id'|'company_name'}))}><option value="id">编号排序</option><option value="company_name">名称排序</option></select><select className="select" aria-label="服务端排序方向" value={filter.sort_order} onChange={e=>setFilter(f=>({...f,sort_order:e.target.value as 'asc'|'desc'}))}><option value="asc">升序</option><option value="desc">降序</option></select>
      {normal?<Link className="btn btn--text" to="/leads/database">登记候选与复核</Link>:<button className="btn" onClick={()=>setReviewQueue(true)}>复核汇总</button>}
      <button className="btn" onClick={()=>setAcraCandidates(true)}>ACRA C 隔离候选</button>
      <div style={{position:"relative"}}><button className="btn" onClick={()=>setMenu(!menu)}>显示列</button>{menu&&<div style={{position:"absolute",zIndex:20,background:"var(--color-bg-white)",padding:8,minWidth:140}}>{Object.keys(labels).map(k=><label key={k} style={{display:"block"}}><input type="checkbox" checked={visible.includes(k)} onChange={()=>setVisible(v=>v.includes(k)?v.filter(x=>x!==k):[...v,k])}/>{labels[k]}</label>)}</div>}</div>
      <span className="toolbar__spacer"/><button className="btn" disabled>批量确认有效 · 只读</button><span className="toolbar__meta">已选 {selected.length} 项</span></div>
    <Table columns={columns} data={rows} rowKey={r=>r.id} selectable selectedKeys={selected} onSelectionChange={setSelected} onRowClick={r=>{setCurrent(r.raw);setTab("basic");}} resizable emptyTitle={list.loading?"正在读取后台":"没有可显示的后台候选"} emptyDesc={list.error?"请查看真实错误并重新连接，不使用Mock补齐":"空值和受限字段保持原状"}/>
    <div className="table__pagination" style={{padding:12,display:"flex",gap:8}}><span>{list.data?pageSummary(list.data):"总量未知"}</span><button className="btn btn--sm" disabled={!offset} onClick={()=>setOffset(Math.max(0,offset-12))}>上一页</button><button className="btn btn--sm" disabled={list.data?.next_offset==null} onClick={()=>setOffset(list.data!.next_offset!)}>下一页</button><button className="btn btn--sm" onClick={list.refresh}>刷新</button></div>
    <Drawer open={!!current} title={d?.name||"正在读取线索详情"} width={560} onClose={()=>{setCurrent(null);if(query.has('lead')){const next=new URLSearchParams(query);next.delete('lead');setQuery(next,{replace:true});}}} footer={current?<EteamsPreview key={current.id} id={current.id}/>:undefined}>
      {current&&<LeadCustomerPanel key={current.id} leadId={current.id}/>}
      <ErrorNotice error={detail.error}/>{detail.loading&&<p>正在读取详情…</p>}{d&&<><Tabs items={[{key:"basic",label:"基本资料"},{key:"verify",label:"来源验证"},{key:"map",label:"地图位置"},{key:"dedup",label:"去重记录"},{key:"review",label:"审核记录"},{key:"quality",label:"质量与补全"}]} activeKey={tab} onChange={setTab}/><div style={{paddingTop:16}}>
        {d.raw.storage_scope==='isolated_business'&&<section className="drawer-section" data-ingress-provenance><Tag tone="neutral">{d.raw.persistence?.input_origin==='approved_real_osm_package'?'真实 OSM 许可包 · 独立 ODbL 隔离存储':d.raw.persistence?.input_origin==='reviewed_acra_new_capture'?'ACRA 新封存观察 · 隔离业务库':'历史真实资料 · 隔离业务库'}</Tag><p>{d.raw.persistence?.input_origin==='approved_real_osm_package'?'仅按当前字段许可显示，未确认企业、工厂、Sales资格或生产授权；采集时间和对象版本以来源证据为准。':d.raw.persistence?.input_origin==='reviewed_acra_new_capture'?'接收观察、Worker目标提交与来源请求分别记录；未自动确认工厂、Sales或生产资格。':'经原始许可重新核验的离线重放；未新增采集，未认定工厂或Sales资格，未取得生产授权。'}</p><pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{JSON.stringify(d.raw.persistence,null,2)}</pre>{Array.isArray(d.raw.persistence?.execution_ids)&&(d.raw.persistence!.execution_ids as string[]).map(id=><a className="btn btn--sm" key={id} href={'#/leads/logs?run='+encodeURIComponent(id)}>查看采集批次 {id.slice(0,8)}</a>)}</section>}{d.raw.storage_scope==='synthetic_test'&&<section className="drawer-section" data-ingress-provenance><Tag tone="neutral">专用隔离测试存储 · 非正式业务线索</Tag><p>已提交到测试分区；未确认法人、工厂或Sales资格。质量未评估，来源关联仅为测试来源声明；不能导出或自动转为客户。</p><pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{JSON.stringify(d.raw.persistence,null,2)}</pre>{Array.isArray(d.raw.persistence?.execution_ids)&&(d.raw.persistence!.execution_ids as string[]).map(id=><a className="btn btn--sm" key={id} href={'#/leads/logs?run='+encodeURIComponent(id)}>查看采集批次 {id.slice(0,8)}</a>)}</section>}
        {tab==="basic"&&<><dl className="kv">{[["线索编号",d.id],["企业名称",d.name],["国家/地区",`${d.country} · ${d.region}`],["企业类别",d.category],["企业地址",d.address],["联系电话",d.phone],["企业网站",d.website],["数据来源",d.source],["复核状态",d.review],["行业确认",d.raw.confirmations.industry||"unknown"],["生产确认",d.production],["工厂确认",d.raw.confirmations.factory||"unknown"],["销售准入",d.sales],["被阻断字段",d.raw.blocked_fields.join("、")||"—"],["合成数据",String(d.raw.synthetic)]].map(([label,value])=><div key={label} style={{display:"contents"}}><dt>{label}</dt><dd>{value}</dd></div>)}</dl></>}
        {tab==="verify"&&<><ErrorNotice error={evidence.error}/><div className="drawer-section"><div className="drawer-section__title">后台来源与字段证据</div>{evidence.data?<><dl className="kv"><dt>版本</dt><dd>{evidence.data.source_version||"—"}</dd><dt>来源地址</dt><dd>{evidence.data.source_url||"—"}</dd><dt>许可</dt><dd>{evidence.data.source_license||"—"}</dd><dt>署名</dt><dd>{evidence.data.attribution||"—"}</dd><dt>允许字段</dt><dd>{evidence.data.allowed_fields.join("、")||"—"}</dd><dt>阻断字段</dt><dd>{evidence.data.blocked_fields.join("、")||"—"}</dd></dl><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{JSON.stringify(evidence.data.field_evidence,null,2)}</pre></>:<p>{evidence.loading?"正在读取证据…":"未取得证据"}</p>}</div></>}
        {tab==="map"&&<><ErrorNotice error={places.error}/><PlaceMap rows={places.data?.items||[]}/><p>后台已关联地点：{places.data?pageSummary(places.data):"未知"}</p><Table columns={[{key:"id",title:"地点ID",width:220},{key:"source",title:"来源",render:r=>r.provider},{key:"name",title:"许可名称",render:r=>r.fields.company_name||"未返回"},{key:"address",title:"许可地址",render:r=>r.fields.address||"未返回或受限"},{key:"geometry",title:"坐标投影",render:r=>r.geometry?JSON.stringify(r.geometry):"未返回或无显示许可"}]} data={places.data?.items||[]} rowKey={r=>r.id}/><button className="btn" disabled={!placesOffset} onClick={()=>setPlacesOffset(Math.max(0,placesOffset-(places.data?.limit||100)))}>上一批关联地点</button><button className="btn" disabled={places.data?.next_offset==null} onClick={()=>setPlacesOffset(places.data!.next_offset!)}>下一批关联地点</button></>}
        {tab==="dedup"&&<>{current?.candidate_id&&<CrossSourcePanel key={current.id} leadId={current.id}/>}{current?.candidate_id&&<RelationshipPanel key={current.candidate_id} candidateId={current.candidate_id}/>}<ErrorNotice error={suggestions.error||relations.error}/><div className="drawer-section__title">后台关联关系与建议（只读）</div><p>候选建议：{suggestions.data?pageSummary(suggestions.data):"未知"}；关系列表：{relations.data?pageSummary(relations.data):"未知"}。只在当前返回批次筛选本候选，不自动加载后续页。</p><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{JSON.stringify({suggestions:suggestions.data?.items,relationships:relations.data?.items.filter(r=>r.candidate_id===d.raw.candidate_id)},null,2)}</pre><p>本批无记录不等同不存在关系；前端不执行身份合并。</p></>}

      {tab==='quality'&&<><ErrorNotice error={quality.error}/><QualityPanel data={quality.data} canReview={!!current?.candidate_id} onReview={()=>setTab('review')} onRelationships={()=>setTab('dedup')}/><FieldReviewPanel key={current!.id} leadId={current!.id} onResult={()=>{list.refresh();detail.refresh();quality.refresh();}}/></>}
      </div></>}{current?.candidate_id&&(tab==="basic"||tab==="review")&&<ReviewPanel key={current.candidate_id} candidateId={current.candidate_id} onResult={()=>{list.refresh();detail.refresh();}}/>}</Drawer>
    <Drawer open={reviewQueue} width={1000} title="复核汇总" onClose={()=>setReviewQueue(false)}><ReviewQueue/></Drawer>
    <Drawer open={acraCandidates} width={1000} title="ACRA C 隔离候选" onClose={()=>setAcraCandidates(false)}>{acraCandidates&&<AcraCandidatePanel/>}</Drawer>
  </div>;
}
