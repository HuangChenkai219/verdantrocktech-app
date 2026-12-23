import {PageActions} from '../layouts/PageActions';
import {useEffect,useMemo,useRef,useState} from 'react';

import {useSearchParams} from 'react-router-dom';
import {Tag} from '../components/ui/Tag';
import {Table,type Column} from '../components/ui/Table';
import {Modal} from '../components/ui/Modal';
import {Drawer} from '../components/ui/Drawer';
import {Tabs} from '../components/ui/Tabs';
import {PlusIcon,SearchIcon,TrashIcon} from '../components/ui/icons';
import {ConnectionBar,ErrorNotice,useConnection} from './connection';
import {fault,normalizeFault} from './client';
import {configurationApi,useConfigRead,type Schemas} from './config-client';
import {configFlow,configurationRows,LatestRead,type ConfigKind,type Configuration,type ConfigBody} from './config-flow';
import {defaultValue,prepareValue} from './config-form';
import {ConfigurationForm,type Directory} from './ConfigurationForm';
import type {ApiFault,ApiPage} from './contracts';
import {configurationTarget,planningContextKey} from './d5-planning';

import PublicationPanel from './PublicationPanel';
import {CollectionSettings} from './CollectionSettings';
const TABS=[{key:'country',label:'国家配置'},{key:'region',label:'地区配置'},{key:'industry',label:'行业优先级'},
 {key:'keyword',label:'关键词配置'},{key:'search_rule',label:'搜索规则'},{key:'provider',label:'Provider配置'},
 {key:'dedup',label:'去重规则'},{key:'execution_policy',label:'运行计划'}];
interface Activation {id:string;saved_revision:string;effective:boolean;published_snapshots:unknown[];blocked_reasons:string[];real_network_enabled:boolean}
/** Workbuddy header/card/Tabs/Table/Modal are preserved; data and delivery use M3.1. */
export default function ConnectedConfigPage(){
 const c=useConnection(),key=planningContextKey(c.session,c.generation)+String(c.error?.code)
 if(c.health?.startup_profile==='DEV_LOCAL_NORMAL'&&c.session?.role==='admin')
   return <CollectionSettings key={key}/>
 return <ConfigurationPage key={key}/>
}
function ConfigurationPage(){
 const normal=useConnection().health?.startup_profile==='DEV_LOCAL_NORMAL';
 const [publicationOpen,setPublicationOpen]=useState(false);
 const [query,setQuery]=useSearchParams();const target=configurationTarget(query);const queryKey=query.toString();
 const connection=useConnection();const [tab,setTab]=useState(target.tab);const kind=tab as ConfigKind;
 const [keyword,setKeyword]=useState('');const [selected,setSelected]=useState<string[]>([]);const [offset,setOffset]=useState(0);
 const schemas=useConfigRead<Schemas>({operation:'schema'});
 const list=useConfigRead<ApiPage<Configuration>>(tab==='dedup'?null:{operation:'list',kind,offset});
 const [directory,setDirectory]=useState<Directory|null>(null);const [directoryError,setDirectoryError]=useState<ApiFault|null>(null);const [refreshTick,setRefreshTick]=useState(0);
 const [modal,setModal]=useState(false);const [editing,setEditing]=useState<Configuration|null>(null);const [drafts,setDrafts]=useState<Record<string,unknown>[]>([]);const [batch,setBatch]=useState(false);
 const form=useRef<HTMLFormElement>(null);const editRead=useRef(new LatestRead());const [localError,setLocalError]=useState<ApiFault|null>(null);
 const [opened,setOpened]=useState<string|null>(null);const [drawerTab,setDrawerTab]=useState('detail');const [historyOffset,setHistoryOffset]=useState(0);
 const detail=useConfigRead<Configuration>(opened?{operation:'detail',id:opened}:null);
 const history=useConfigRead<ApiPage<Record<string,unknown>>>(opened?{operation:'history',id:opened,offset:historyOffset}:null);
 const activation=useConfigRead<Activation>(opened?{operation:'activation',id:opened}:null);
 const flow=useMemo(()=>configFlow(connection.session?.employee_id||'unavailable',configurationApi),[connection.session?.employee_id]);
 const [state,setState]=useState(flow.state);const [verified,setVerified]=useState<Configuration[]>([]);const [verifying,setVerifying]=useState(false);const [verificationTick,setVerificationTick]=useState(0);
 const handledQuery=useRef<string|null>(null);
 useEffect(()=>{if(modal||state.busy||handledQuery.current===queryKey)return;handledQuery.current=queryKey;editRead.current.invalidate();setTab(target.tab);setOffset(0);setKeyword('');setSelected([]);setOpened(null);
 // URL context selects a typed category; provider narrowing stays within the returned batch.
 // eslint-disable-next-line react-hooks/exhaustive-deps
 },[queryKey,modal,state.busy]);
 useEffect(()=>{setState(flow.state);return flow.subscribe(()=>setState(flow.state));},[flow]);
 useEffect(()=>{editRead.current.invalidate();setModal(false);setOpened(null);setVerified([]);setLocalError(null);return()=>editRead.current.invalidate();},[connection.session?.employee_id]);
 useEffect(()=>{
  let cancelled=false;setDirectory(null);setDirectoryError(null);if(!connection.session)return;
  if(connection.error){setDirectoryError(connection.error);return;}
  Promise.all([configurationApi.directory('country'),configurationApi.directory('region'),configurationApi.directory('industry')])
   .then(([country,region,industry])=>{if(!cancelled)setDirectory({country,region,industry});}).catch(e=>{if(!cancelled)setDirectoryError(normalizeFault(e));});
  return()=>{cancelled=true;};
 },[connection.session?.employee_id,connection.generation,connection.error?.code,refreshTick]);
 useEffect(()=>{
  if(!state.receipt)return;let cancelled=false;setVerifying(true);setVerified([]);
  Promise.all(configurationRows(state.receipt).map(r=>configurationApi.execute<Configuration>({operation:'detail',id:r.id})))
   .then(rows=>{if(!cancelled){setVerified(rows.map(r=>r.data));setModal(false);list.refresh();detail.refresh();history.refresh();activation.refresh();setRefreshTick(n=>n+1);}})
   .catch(e=>{if(!cancelled)setLocalError(normalizeFault(e));}).finally(()=>{if(!cancelled)setVerifying(false);});return()=>{cancelled=true;};
  // A backend receipt triggers a fresh GET; it is never replaced with local form values.
  // eslint-disable-next-line react-hooks/exhaustive-deps
 },[state.receipt,verificationTick]);
 const blocked=normal||state.busy||!!state.pending||!connection.session||!!connection.error||!schemas.data||!!schemas.error||!!directoryError||!directory||verifying||state.error?.code==='configuration_storage_unavailable';
 const providerFilter=tab==='provider'?target.provider:'';
 const rows=(list.data?.items||[]).filter(r=>(!providerFilter||r.value.provider===providerFilter)&&(!keyword||JSON.stringify(r.value).toLowerCase().includes(keyword.toLowerCase())||r.id.includes(keyword)));
 const newDraft=()=>defaultValue(schemas.data![kind]);
 function add(asBatch=false){if(blocked||tab==='dedup')return;editRead.current.invalidate();setEditing(null);setDrafts([newDraft()]);setBatch(asBatch);setLocalError(null);setModal(true);}
 async function edit(row:Configuration,toggle=false){
  const ticket=editRead.current.start();setLocalError(null);try{const fresh=(await configurationApi.execute<Configuration>({operation:'detail',id:row.id})).data;if(!editRead.current.current(ticket))return;
   setEditing(fresh);setBatch(false);setDrafts([{...fresh.value,...(toggle?{enabled:!fresh.value.enabled}:{})}]);setModal(true);
  }catch(e){if(editRead.current.current(ticket))setLocalError(normalizeFault(e));}
 }
 function submit(){if(blocked)return;try{
  const items:ConfigBody[]=drafts.map(value=>({kind,value:prepareValue(value)}));const operation_id=crypto.randomUUID();setLocalError(null);setVerified([]);
  if(editing)void flow.submit({operation:'update',operation_id,id:editing.id,expected_revision:editing.revision,body:items[0]});
  else if(batch)void flow.submit({operation:'batch',operation_id,items});
  else void flow.submit({operation:'create',operation_id,body:items[0]});
 }catch{setLocalError(fault('configuration_form_invalid',422));}}
 const refresh=()=>{list.refresh();schemas.refresh();detail.refresh();history.refresh();activation.refresh();setRefreshTick(n=>n+1);setVerificationTick(n=>n+1);};
 const columns:Column<Configuration>[]=[
  {key:'id',title:'配置 ID',width:170,render:r=>r.id},
  {key:'name',title:'名称',width:220,render:r=>String(r.value.name||r.value.key||r.value.provider||r.value.language||r.value.country_code||r.value.code||'—')},
  {key:'scope',title:'层级/类别',width:140,render:r=>String(r.value.level||r.kind.slice(14))},
  {key:'detail',title:'配置说明',render:r=>JSON.stringify(r.value)},
  {key:'enabled',title:'草稿状态',width:110,render:r=><Tag tone={r.value.enabled?'success':'neutral'}><span className="tag__dot"/>{r.value.enabled?'草稿已启用':'草稿已停用'}</Tag>},
  {key:'updatedAt',title:'更新时间 / 版本',width:190,render:r=>`${r.updated_at} / ${r.revision}`},
  {key:'actions',title:'操作',width:200,render:r=><div onClick={e=>e.stopPropagation()} style={{display:'flex',gap:4}}>
   <button className="btn btn--text btn--sm" disabled={blocked} onClick={()=>void edit(r)}>编辑</button>
   <button className="btn btn--text btn--sm" disabled={blocked} onClick={()=>void edit(r,true)}>{r.value.enabled?'停用草稿':'启用草稿'}</button>
   <button className="btn btn--text btn--sm" disabled title="后端未提供删除配置API"><TrashIcon size={13}/>删除</button>
  </div>},
 ];
return <div className="page">
  <PageActions>
    <button className="btn" onClick={refresh}>刷新真实配置</button>
    <button className="btn" onClick={()=>setPublicationOpen(true)}>配置发布与交接</button>
    <button className="btn" disabled={blocked||tab==='dedup'} onClick={()=>add(true)}>批量新增</button>
    <button className="btn btn--primary" data-config-add disabled={blocked||tab==='dedup'} onClick={()=>add()}><PlusIcon size={14}/>新增配置</button>
  </PageActions>
  <ConnectionBar configuration/>{normal?<p>下方通用配置草稿仅供本机查阅。修改和发布需配置写入权限，实际 BCA 参数使用上方表单。</p>:<><Drawer open={publicationOpen} title="配置发布与授权交接" width={1040} onClose={()=>setPublicationOpen(false)}><PublicationPanel/></Drawer></>}
  <ErrorNotice error={schemas.error||list.error||directoryError||state.error||localError}/>
  {state.pending&&<div className="notice notice--warning" data-config-pending>保存结果尚待确认，禁止再次提交。{state.pending.operation_id}<button className="btn btn--sm" disabled={state.busy} onClick={()=>void flow.reconcile()}>查询配置操作结果</button></div>}
  {state.receipt&&<div className="notice" data-config-receipt>后台保存回执已收到，{verifying?'正在重新读取…':verified.length?'已从API重新读取草稿：':'重新读取未确认，请刷新查询。'}{verified.map(r=><span key={r.id} data-config-verified={r.id}> {r.id} / revision {r.revision}；effective={String(r.effective)} </span>)}</div>}
  <div className="card" style={{padding:0}}>
   <div style={{padding:'4px 12px 0'}}><Tabs items={TABS} activeKey={tab} onChange={k=>{if(modal||state.busy)return;editRead.current.invalidate();setTab(k);setOffset(0);setKeyword('');setSelected([]);setOpened(null);if(k!=='dedup'){const next=new URLSearchParams(query);next.set('tab',k);if(k!=='provider')next.delete('provider');setQuery(next,{replace:true});}}}/></div>
   <div style={{padding:12,display:'flex',flexDirection:'column',gap:12}}>
    <div className="toolbar"><div style={{position:'relative'}}><input className="input input--search" style={{paddingLeft:30}} placeholder="搜索名称 / 说明（本批）" value={keyword} onChange={e=>setKeyword(e.target.value)}/><span style={{position:'absolute',left:9,top:7,color:'var(--color-text-tertiary)'}}><SearchIcon size={14}/></span></div>
     <span className="toolbar__spacer"/>{!normal&&<>
     <button className="btn" disabled title="当前API仅支持单项更新和原子新增">批量修改 · 未接入</button><button className="btn" disabled>批量启用 · 未接入</button><button className="btn" disabled>批量停用 · 未接入</button><span className="toolbar__meta">已选 {selected.length} 项</span></>}
    </div>
    <div className="toolbar"><span className="toolbar__meta">{tab==='dedup'?'新加坡企业按 UEN 匹配。只有名称相同、地址重合或号码共享，不自动合并。':`总量未知 · 本批 ${list.data?.items.length??0} 条。点击行查看版本审计和激活阻碍。`}</span></div>
    {providerFilter&&<p>当前来源：{providerFilter}；仅定位本批已保存草稿，不代表所有分页。<button className="btn btn--text btn--sm" onClick={()=>{const next=new URLSearchParams(query);next.delete('provider');setQuery(next,{replace:true});}}>显示本批全部来源</button></p>}
     {tab==='dedup'?<div className="admin-note">相同企业键复用已有记录。缺字段时保留原来源并补证。遇到归属冲突请在企业地图中核对关联证据。</div>:<Table columns={normal?columns.filter(col=>col.key!=='actions'):columns} data={rows} rowKey={r=>r.id} selectable={!normal} selectedKeys={selected} onSelectionChange={setSelected} onRowClick={r=>{setOpened(r.id);setHistoryOffset(0);setDrawerTab('detail');}} pageSize={10} emptyTitle="该分类下暂无可显示的配置" emptyDesc="新增配置需后台管理权限。"/>}
    <div><button className="btn btn--sm" disabled={!offset||tab==='dedup'} onClick={()=>setOffset(Math.max(0,offset-100))}>上一批配置</button><button className="btn btn--sm" disabled={list.data?.next_offset==null||tab==='dedup'} onClick={()=>setOffset(list.data!.next_offset!)}>下一批配置</button></div>
   </div>
  </div>
  <Modal open={modal} width={640} title={`${editing?'编辑':batch?'批量新增':'新增'}${TABS.find(t=>t.key===tab)?.label} · 仅草稿`} onClose={()=>{if(!state.busy&&!state.pending){editRead.current.invalidate();setModal(false);}}} onConfirm={!blocked?()=>form.current?.requestSubmit():undefined} confirmText="保存草稿">
   <ErrorNotice error={state.error||localError}/>
   {state.pending&&<button className="btn btn--sm" disabled={state.busy} onClick={()=>void flow.reconcile()}>查询配置操作结果</button>}
   {editing&&<p>服务器ID：{editing.id}；编辑版本：{editing.revision}。冲突时须重新读取，禁止覆盖他人的版本。</p>}
   <form ref={form} data-config-form onSubmit={e=>{e.preventDefault();submit();}}>
    {schemas.data&&directory&&drafts.map((v,i)=><fieldset key={i} style={{border:batch?'1px solid var(--color-border)':'none',padding:batch?12:0,marginBottom:12}}>{batch&&<legend>第 {i+1} 项</legend>}<ConfigurationForm kind={kind} schema={schemas.data![kind]} directory={directory} value={v} onChange={next=>setDrafts(all=>all.map((r,n)=>n===i?next:r))} editing={!!editing} disabled={state.busy||!!state.pending} countries={connection.session?.countries||[]} prefix={String(i)} id={editing?.id}/></fieldset>)}
   </form>
   {batch&&<button className="btn btn--sm" disabled={blocked||drafts.length>=20} onClick={()=>setDrafts(all=>[...all,newDraft()])}>再加一项（最多20项）</button>}
   {editing&&<button className="btn btn--sm" disabled={state.busy||!!state.pending} onClick={()=>void edit(editing)}>丢弃本表单修改并重新读取当前版本</button>}
   <p>通用配置与来源权限分开管理。保存草稿不会启动采集。</p>
  </Modal>
  <Drawer open={!!opened} title="配置详情与生效状态" width={620} onClose={()=>setOpened(null)}>
   <ErrorNotice error={detail.error||history.error||activation.error}/>
   <Tabs items={[{key:'detail',label:'配置详情'},{key:'history',label:'版本审计'},{key:'activation',label:'激活状态'}]} activeKey={drawerTab} onChange={setDrawerTab}/>
   {drawerTab==='detail'&&detail.data&&<><p>{detail.data.id} · revision {detail.data.revision} · effective={String(detail.data.effective)}</p><pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{JSON.stringify(detail.data.value,null,2)}</pre></>}
   {drawerTab==='history'&&<><p>后台版本审计；无历史值回滚接口。当前批次 {history.data?.items.length??0} 条，总量未知。</p><pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{JSON.stringify(history.data?.items||[],null,2)}</pre><button className="btn btn--sm" disabled={!historyOffset} onClick={()=>setHistoryOffset(Math.max(0,historyOffset-100))}>上一批审计</button><button className="btn btn--sm" disabled={history.data?.next_offset==null} onClick={()=>setHistoryOffset(history.data!.next_offset!)}>下一批审计</button></>}
   {drawerTab==='activation'&&activation.data&&<><p>已保存版本：{activation.data.saved_revision}；实际生效：{String(activation.data.effective)}；真实联网：{String(activation.data.real_network_enabled)}</p><p>已发布快照：{activation.data.published_snapshots.length}</p><p>阻碍：{activation.data.blocked_reasons.join('、')}</p><button className="btn" disabled>发布 / 激活 · 本阶段未开放</button></>}
  </Drawer>
 </div>;
}
