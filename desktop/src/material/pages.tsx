import {CalendarDays,FlaskConical,FolderOpen} from 'lucide-react';
import {PageActions} from '../layouts/PageActions';
import {useEffect,useRef,useState,type ReactNode} from 'react';
import {Link,useNavigate,useSearchParams} from 'react-router-dom';
import {ErrorNotice,useConnection} from '../api/connection';
import {Tabs} from '../components/ui/Tabs';
import {Modal} from '../components/ui/Modal';
import {Table} from '../components/ui/Table';
import {materialApi,useMaterialFlow,useMaterialRead,type MaterialKind,type MaterialPage,type MaterialRecord} from './client';
import {EntityForm,HistoryModal,MaterialConnection,Paging,RecordDrawer,RecordTable,References,ValueDetail,display,label,materialRoute,useDirectory} from './components';
interface Editor {kind:MaterialKind;record:MaterialRecord|null;mode?:'normal'|'upload'|'upload_version';initial?:Record<string,unknown>}
function useWorkspace(defaultKind:MaterialKind){const connection=useConnection();const [params,setParams]=useSearchParams();const [kind,setKindState]=useState<MaterialKind>(defaultKind);const [text,setText]=useState('');const [offset,setOffset]=useState(0);const [selected,setSelected]=useState<MaterialRecord|null>(null);const [editor,setEditor]=useState<Editor|null>(null);const [history,setHistory]=useState<MaterialRecord|null>(null);const {flow,state,locked,saveLocked}=useMaterialFlow();useEffect(()=>{setSelected(null);setEditor(null);setHistory(null);},[connection.session?.employee_id,connection.session?.role,connection.generation,connection.error?.code]);const productId=params.get('product')||undefined,projectId=params.get('project')||undefined;const list=useMaterialRead<MaterialPage<MaterialRecord>>({operation:'list',kind,text,offset,product_id:productId,project_id:projectId});const detailKind=params.get('kind') as MaterialKind|null;const detail=useMaterialRead<MaterialRecord>(params.get('id')&&detailKind?{operation:'detail',kind:detailKind,id:params.get('id')!}:null);useEffect(()=>{setSelected(detail.data);if(detail.data)setKindState(detail.data.kind);},[detail.data]);useEffect(()=>{let stale=false;list.refresh();if(selected&&connection.session&&!connection.error&&['admin','researcher','readonly'].includes(connection.session.role)){void materialApi.execute<MaterialRecord>({operation:'detail',kind:selected.kind,id:selected.id}).then(r=>{if(!stale)setSelected(r.data);}).catch(()=>{if(!stale)setSelected(null);});}return()=>{stale=true;};},[state.completed,connection.session?.employee_id,connection.session?.role,connection.generation,connection.error?.code]);const setKind=(v:MaterialKind)=>{setKindState(v);setOffset(0);setSelected(null);if(params.has('id'))setParams({});};const open=(r:MaterialRecord)=>setSelected(r);const create=(k=kind,initial:Record<string,unknown>={})=>setEditor({kind:k,record:null,initial});const edit=(r:MaterialRecord)=>setEditor({kind:r.kind,record:r});const chrome=<><ErrorNotice error={list.error||detail.error}/>{list.loading&&<div className="mat-note">正在读取服务端记录…</div>}<HistoryModal record={history} onClose={()=>setHistory(null)}/><Modal open={!!editor} title={editor?`${editor.record?'编辑':'新建'}${label(editor.kind)}${editor.mode&&editor.mode!=='normal'?' · 原生文件选择':''}`:''} width={950} onClose={()=>setEditor(null)}>{editor&&<EntityForm key={`${editor.kind}:${editor.record?.id||'new'}:${editor.mode||''}`} {...editor} onClose={()=>setEditor(null)}/>}</Modal></>;return {kind,setKind,text,setText:(v:string)=>{setText(v);setOffset(0);},offset,setOffset,selected,setSelected,editor,setEditor,history,setHistory,list,flow,state,locked,saveLocked,open,create,edit,chrome};}
function Page({actions,children}:{actions:ReactNode;children:ReactNode}){
  return <div className="page">
    <PageActions>{actions}</PageActions>
    <MaterialConnection/>
    {children}
  </div>;
}

function ViewSwitch({name,items,value,onChange}:{
  name:string;
  items:[string,string,string?][];
  value:string;
  onChange:(value:string)=>void;
}){
  return <span className="mat-switch" role="group" aria-label={name}>
    {items.map(([key,text,full])=><button key={key} type="button" aria-label={full} title={full}
      aria-pressed={value===key} className={value===key?'mat-switch__btn mat-switch__btn--active':'mat-switch__btn'}
      onClick={()=>onChange(key)}>{text}</button>)}
  </span>;
}

function RefreshRecords({refresh}:{refresh:()=>void}){
  return <button className="btn" aria-label="刷新服务端数据" onClick={refresh}>刷新</button>;
}

function Search({value,onChange}:{value:string;onChange:(v:string)=>void}){
  return <div className="toolbar">
    <input className="input input--search" aria-label="材料记录搜索" placeholder="搜索名称或业务ID" value={value} onChange={e=>onChange(e.target.value)}/>
  </div>;
}
function Disabled({children}:{children:ReactNode}){return <button className="btn" disabled title="当前能力未接线，未产生业务写入">{children}（未接线）</button>;}
export function ProductsPage(){const navigate=useNavigate();const w=useWorkspace('product');const [view,setView]=useState('grid');const [tab,setTab]=useState('overview');const dir=useDirectory();const selected=w.selected;const related=selected?Object.fromEntries(['project','trial','file','plan','result'].map(k=>[k,(dir.data[k]||[]).filter(r=>selected.kind==='product'?r.value.product_id===selected.id:r.value.project_id===selected.id)])):{};return <Page actions={<>
    {!selected&&<>
      <ViewSwitch name="产品与项目" items={[['product','产品','产品列表'],['project','项目','研发项目']]} value={w.kind} onChange={v=>w.setKind(v as MaterialKind)}/>
      <ViewSwitch name="展示方式" items={[['grid','卡片','卡片视图'],['list','列表','列表视图']]} value={view} onChange={setView}/>
      <RefreshRecords refresh={w.list.refresh}/>
    </>}
    <button className="btn" disabled={w.locked} onClick={()=>w.create('product')}>新建产品</button>
    <button className="btn btn--primary" aria-label="新建研发项目" disabled={w.locked} onClick={()=>w.create('project',selected?.kind==='product'?{product_id:selected.id}:{})}>新建项目</button>
  </>}>
  {w.chrome}{selected?<><div className="ws__head"><div><div className="ws__title">{String(selected.value.name)}</div><div className="ws__desc">{label(selected.kind)} · {selected.id} · {display(selected.value.status)}</div></div><div className="ws__ops"><button className="btn" onClick={()=>w.setSelected(null)}>返回列表</button><button className="btn" onClick={()=>w.setHistory(selected)}>版本与审计历史</button><button className="btn btn--primary" disabled={w.locked} onClick={()=>w.edit(selected)}>编辑{label(selected.kind)}</button></div></div><Tabs items={[{key:'overview',label:'概览'},...(selected.kind==='product'?[{key:'project',label:'研发项目'}]:[]),{key:'trial',label:'试验记录'},{key:'file',label:'研发文件'},{key:'plan',label:'研发计划'},{key:'result',label:'研发成果'}]} activeKey={tab} onChange={setTab}/><section className="card">{tab==='overview'?<><ValueDetail value={selected.value}/><References value={selected.value}/><ValueDetail value={{id:selected.id,revision:selected.revision}}/></>:<><div className="toolbar"><Link className="btn btn--text" to={`${materialRoute(tab)}?${selected.kind}=${selected.id}`}>前往{label(tab)}工作区</Link></div>{dir.error&&<p role="alert">{dir.error}</p>}<RecordTable records={related[tab]||[]} onOpen={r=>tab==='project'?w.open(r):navigate(materialRoute(r.kind,r.id))}/></>}</section></>:<><Search value={w.text} onChange={w.setText}/>{view==='grid'?<div className="prod-grid">{w.list.data?.items.map(r=><button key={r.id} className="prod-card" onClick={()=>w.open(r)}><div className="prod-card__head"><div><div className="prod-card__name">{String(r.value.name)}</div><div className="prod-card__id">{r.id}</div></div><span className="tag">{display(r.value.status)}</span></div><div className="prod-card__intro">{String(r.value.description||'暂无简介')}</div><div className="prod-card__foot">{display(r.value.stage)} · {display(r.value.version_label)}</div></button>)}{!w.list.loading&&!w.list.data?.items.length&&<div className="card">暂无服务端产品或项目。</div>}</div>:<div className="card" style={{padding:0}}><RecordTable records={w.list.data?.items||[]} onOpen={w.open}/></div>}<Paging page={w.list.data} offset={w.offset} onChange={w.setOffset}/></>}</Page>;}
export function ExperimentsPage(){const w=useWorkspace('trial');const [tab,setTab]=useState('doc');const r=w.selected;
  const [params,setParams]=useSearchParams();
  useEffect(()=>{
    if(params.get('create')!=='trial'||params.has('id')||w.locked)return;
    w.create('trial');
    setParams({}, {replace:true});
  },[params,w.locked]);
  return <Page actions={<>
    <ViewSwitch name="试验数据" items={[['trial','试验','试验记录'],['template','指标模板','指标模板管理'],['formula','配方','配方管理']]}
      value={w.kind} onChange={v=>w.setKind(v as MaterialKind)}/>
    {!r&&<RefreshRecords refresh={w.list.refresh}/>}
    <button className="btn btn--primary" disabled={w.locked} onClick={()=>w.create()}>新建{label(w.kind)}</button>
  </>}>
  {w.chrome}{r?<><div className="ws__head"><div><div className="ws__title">{String(r.value.name)}</div><div className="ws__desc">{r.id} · 批次 {display(r.value.batch_id)} · 修订 {r.revision}</div></div><div className="ws__ops"><button className="btn" onClick={()=>w.setSelected(null)}>返回列表</button><button className="btn" onClick={()=>w.setHistory(r)}>版本与审计历史</button><Disabled>导出记录 PDF</Disabled><button className="btn btn--primary" disabled={w.locked} onClick={()=>w.edit(r)}>编辑记录</button></div></div><div style={{display:'flex',gap:16}}><aside className="exp-nav"><div className="mat-section__title">快速切换</div>{w.list.data?.items.map(row=><button key={row.id} className={`exp-nav__item${r.id===row.id?' exp-nav__item--active':''}`} onClick={()=>w.open(row)}><span className="exp-nav__name">{String(row.value.name)}</span><span className="exp-nav__meta">{display(row.value.batch_id)}</span></button>)}</aside><div style={{flex:1,minWidth:0}}><Tabs items={[{key:'doc',label:'试验文档'},{key:'attach',label:'附件'},{key:'link',label:'关联信息'}]} activeKey={tab} onChange={setTab}/><section className="card">{tab==='doc'?<><div className="mat-section__title">{r.kind==='trial'?'基本信息与检测结果（含单位、方法、标准版本和条件）':label(r.kind)}</div><ValueDetail value={r.value}/><p className="analysis-note">测量是原始记录。科学结论、自动合格判定未接线。跨试验比较须通过服务端兼容性校验。</p></>:tab==='attach'?<><Link className="btn btn--text" to={materialRoute('file')}>前往文件库上传并关联此试验</Link><Disabled>批量导出附件</Disabled></>:<><References value={r.value}/><ValueDetail value={{id:r.id,revision:r.revision,created_at:r.created_at,updated_at:r.updated_at}}/></>}</section></div></div></>:<><Search value={w.text} onChange={w.setText}/><div className="card" style={{padding:0}}><RecordTable records={w.list.data?.items||[]} onOpen={w.open}/></div><Paging page={w.list.data} offset={w.offset} onChange={w.setOffset}/></>}</Page>;}
export function FilesPage(){const connection=useConnection();const [folderParams]=useSearchParams();const actorToken=`${connection.session?.employee_id}:${connection.session?.role}:${connection.generation}:${connection.error?.code}`;const currentActor=useRef(actorToken);currentActor.current=actorToken;const w=useWorkspace('file');const directory=useDirectory();const [folder,setFolder]=useState(folderParams.get('folder')||'');useEffect(()=>setFolder(folderParams.get('folder')||''),[folderParams.get('folder')]);const [grid,setGrid]=useState(false);const [showPanel,setShowPanel]=useState(true);const [preview,setPreview]=useState<{mime_type:string;data_url?:string;file_name:string;sha256:string;bytes:number;preview_state:string}|null>(null);const [previewError,setPreviewError]=useState('');useEffect(()=>{setPreview(null);setPreviewError('');setFolder('');},[connection.session?.employee_id,connection.session?.role,connection.generation,connection.error?.code]);const rows=(w.list.data?.items||[]).filter(r=>!folder||r.value.folder_id===folder);const r=w.selected;const showPreview=async()=>{if(!r)return;const actor=currentActor.current;setPreview(null);setPreviewError('');try{const p=(await materialApi.execute<typeof preview>({operation:'preview_file',id:r.id,revision:r.revision})).data;if(currentActor.current===actor)setPreview(p);}catch{if(currentActor.current===actor)setPreviewError('无法取得当前修订的原生预览。');}};const folders=directory.data.folder||[];const tree=(parent:string|null,depth=0):ReactNode=>depth>12?<p>目录层级超过显示范围</p>:folders.filter(f=>(f.value.parent_id||null)===parent).map(f=><div key={f.id}><button className={`tree-item${folder===f.id?' tree-item--active':''}`} style={{paddingLeft:12+depth*14}} onClick={()=>setFolder(f.id)}>▸ {String(f.value.name)}</button><button className="btn btn--sm" aria-label={`编辑文件夹 ${f.value.name}`} disabled={w.locked} onClick={()=>w.edit(f)}>编辑文件夹</button>{tree(f.id,depth+1)}</div>);return <Page actions={<>
    <ViewSwitch name="文件视图" items={[['list','列表'],['grid','网格']]} value={grid?'grid':'list'} onChange={v=>setGrid(v==='grid')}/>
    <button className="btn" aria-pressed={showPanel} onClick={()=>setShowPanel(v=>!v)}>{showPanel?'关闭详情':'显示详情'}</button>
    <RefreshRecords refresh={w.list.refresh}/>
    <button className="btn" disabled={w.locked} onClick={()=>w.create('folder',folder?{parent_id:folder}:{})}>新建文件夹</button>
    <button className="btn btn--primary" aria-label="上传研发文件" disabled={w.locked} onClick={()=>w.setEditor({kind:'file',record:null,mode:'upload',initial:folder?{folder_id:folder}:{}})}>上传文件</button>
  </>}>
  {w.chrome}<div className={`files${showPanel?'':' files--no-panel'}`} style={{gridTemplateColumns:showPanel?'220px minmax(300px,1fr) 300px':'220px minmax(300px,1fr)'}}><aside className="files__tree"><div className="files__tree-head">文件分类目录</div><button className="tree-item" onClick={()=>setFolder('')}>全部文件（当前返回批次）</button>{tree(null)}{directory.error&&<p role="alert">{directory.error}</p>}<div className="mat-note">目录与文件关联来自服务端；筛选作用于当前分页。支持元数据编辑和原生版本上传。</div></aside><main className="files__main"><Search value={w.text} onChange={w.setText}/>{grid?<div className="prod-grid">{rows.map(row=><button className="prod-card" key={row.id} onClick={()=>w.open(row)}><div className="prod-card__name">{String(row.value.name)}</div><div>{display(row.value.classification)}</div><div>{display(row.value.size)} 字节</div></button>)}</div>:<RecordTable records={rows} onOpen={w.open}/>}<Paging page={w.list.data} offset={w.offset} onChange={w.setOffset}/><div className="toolbar"><Disabled>批量复制</Disabled><Disabled>批量下载</Disabled><Disabled>归档</Disabled><Disabled>删除</Disabled></div></main>{showPanel&&<aside className="files__aside"><div className="files__aside-head">文件详情</div>{r?<><ValueDetail value={r.value}/><References value={r.value}/><div className="toolbar"><button className="btn" disabled={w.locked} onClick={()=>w.edit(r)}>重命名 / 分类 / 移动</button><button className="btn" onClick={()=>w.setHistory(r)}>版本与审计历史</button><button className="btn" onClick={()=>void showPreview()}>预览文件</button><button className="btn" disabled={w.locked} onClick={()=>w.setEditor({kind:'file',record:r,mode:'upload_version'})}>上传新版本</button><button className="btn btn--primary" disabled={w.saveLocked} onClick={()=>void w.flow.submit({operation:'save_file',id:r.id,revision:r.revision,operation_id:crypto.randomUUID()})}>下载到本机</button></div></>:<p>选择文件查看实际元数据与版本。</p>}</aside>}</div><Modal open={!!preview||!!previewError} title="文件预览" width={800} onClose={()=>{setPreview(null);setPreviewError('');}}>{previewError&&<p role="alert">{previewError}</p>}{preview&&<><ValueDetail value={Object.fromEntries(Object.entries(preview).filter(([key])=>key!=='data_url'))}/>{preview.preview_state==='image'&&preview.data_url&&<img src={preview.data_url} alt={preview.file_name} style={{maxWidth:'100%'}}/>}{preview.preview_state!=='image'&&<p>当前格式仅支持元数据预览，可使用原生保存后查看。DOC/XLS不支持在线解析。</p>}</>}</Modal></Page>;}
interface Task {name:string;status:string;progress:number;start_date:string;due_date:string;milestone?:string;owner_id?:string;parent:MaterialRecord;key:string}
function PlanCalendar({tasks,onOpen,mode}:{tasks:Task[];onOpen:(task:Task)=>void;mode:string}){
 const today=new Date().toISOString().slice(0,10);
 const [anchor,setAnchor]=useState(today);
 const first=new Date(`${mode==='month'?anchor.slice(0,7)+'-01':anchor}T00:00:00Z`);
 first.setUTCDate(first.getUTCDate()-(first.getUTCDay()+6)%7);
 const days=Array.from({length:mode==='month'?42:7},(_,i)=>new Date(first.getTime()+i*86400000).toISOString().slice(0,10));
 const shift=(direction:number)=>{const d=new Date(`${anchor}T00:00:00Z`);if(mode==='month'){d.setUTCDate(1);d.setUTCMonth(d.getUTCMonth()+direction);}else d.setUTCDate(d.getUTCDate()+direction*7);setAnchor(d.toISOString().slice(0,10));};
 return <div className="cal"><div className="gantt__toolbar"><button className="btn" onClick={()=>shift(-1)}>上一{mode==='month'?'月':'周'}</button><strong>{mode==='month'?anchor.slice(0,7):`${days[0]} — ${days[6]}`}</strong><button className="btn" onClick={()=>shift(1)}>下一{mode==='month'?'月':'周'}</button><button className="btn" onClick={()=>setAnchor(today)}>回到今天</button></div><div className="cal__grid">{['一','二','三','四','五','六','日'].map(day=><div className="cal__dow" key={day}>周{day}</div>)}{days.map(date=><div key={date} className={`cal__cell${date.slice(0,7)!==anchor.slice(0,7)&&mode==='month'?' cal__cell--dim':''}${date===today?' cal__cell--today':''}`}><span className="cal__day">{Number(date.slice(8))}</span>{tasks.filter(t=>t.start_date<=date&&t.due_date>=date).map(t=><button key={t.key} className={`cal__evt${t.milestone?' cal__evt--ms':t.status==='completed'?' cal__evt--done':''}`} title={`${t.name} · ${t.start_date} — ${t.due_date}`} onClick={()=>onOpen(t)}>{t.milestone?'◆ ':''}{t.name}</button>)}</div>)}</div></div>;
}
export function PlanPage(){const w=useWorkspace('plan');const [view,setView]=useState('list');const [mode,setMode]=useState('month');const rows=w.list.data?.items||[];const tasks:Task[]=rows.flatMap(plan=>[{...plan.value,parent:plan,key:plan.id} as unknown as Task,...((plan.value.tasks||[]) as Record<string,unknown>[]).map((task,i)=>({...task,parent:plan,key:`${plan.id}:${i}`} as unknown as Task))]);const statuses=['planned','active','completed','on_hold','cancelled'];const dates=tasks.flatMap(t=>[t.start_date,t.due_date]).filter(Boolean).sort();const min=dates[0]||new Date().toISOString().slice(0,10),max=dates[dates.length-1]||min;const day=(s:string)=>(new Date(s+'T00:00:00Z').getTime()-new Date(min+'T00:00:00Z').getTime())/86400000;const span=Math.max(1,day(max)+1);return <Page actions={<>
    <ViewSwitch name="计划视图" value={view} onChange={setView}
      items={[['list','列表','列表视图'],['board','看板','看板视图'],['gantt','甘特图'],['calendar','日历','日历视图']]}/>
    {view==='calendar'&&<ViewSwitch name="日历范围" value={mode} onChange={setMode} items={[['month','月','月视图'],['week','周','周视图']]}/>}
    <RefreshRecords refresh={w.list.refresh}/>
    <button className="btn btn--primary" aria-label="新建研发计划" disabled={w.locked} onClick={()=>w.create()}>新建计划</button>
  </>}>
  {w.chrome}<section className="card"><Search value={w.text} onChange={w.setText}/><p className="analysis-note">视图包含当前返回批次的计划及其任务。拖拽排程、提醒和依赖关系编辑未接线。</p></section>{view==='list'?<section className="card" style={{padding:0}}><Table columns={[{key:'name',title:'计划 / 任务',render:t=><span className="link">{t.name}</span>},{key:'status',title:'状态',render:t=>label(t.status)},{key:'start_date',title:'开始日期'},{key:'due_date',title:'截止日期'},{key:'progress',title:'进度',render:t=><span>{t.progress}%</span>},{key:'milestone',title:'里程碑'}]} data={tasks} rowKey={t=>t.key} onRowClick={t=>w.open(t.parent)}/></section>:view==='board'?<div className="plan-board">{statuses.map(status=><section className="plan-col" key={status}><div className="plan-col__head">{label(status)}<span className="plan-col__count">{tasks.filter(t=>t.status===status).length}</span></div>{tasks.filter(t=>t.status===status).map(t=><button key={t.key} className="plan-card" onClick={()=>w.open(t.parent)}><span className="plan-card__name">{t.name}</span><span className="plan-card__meta">{t.start_date} → {t.due_date}</span><span className="progress"><span className="progress__bar" style={{width:`${t.progress}%`}}/></span><span className="plan-card__foot">{t.milestone||'无里程碑'} · {t.progress}%</span></button>)}</section>)}</div>:view==='gantt'?<section className="gantt"><div className="gantt__toolbar">{min} → {max}</div><div className="gantt__layout"><div className="gantt__left"><div className="gantt__left-head">计划 / 任务</div>{tasks.map(t=><button className="gantt__left-row" key={t.key} onClick={()=>w.open(t.parent)} style={{height:36,display:'block'}}>{t.name}</button>)}</div><div className="gantt__right"><div className="gantt__inner" style={{width:Math.max(500,span*24)}}><div className="gantt__head">日期范围：{min} — {max}</div>{tasks.map(t=><div className="gantt__row" key={t.key}><button className="gantt__bar" onClick={()=>w.open(t.parent)} title={`${t.name} ${t.start_date} → ${t.due_date}`} style={{position:'absolute',left:`${day(t.start_date)/span*100}%`,width:`${Math.max(1,(day(t.due_date)-day(t.start_date)+1)/span*100)}%`}}><span className="gantt__bar-fill" style={{width:`${t.progress}%`}}/><span className="gantt__bar-label">{t.progress}% {t.milestone&&'◆'}</span></button></div>)}</div></div></div></section>:<PlanCalendar mode={mode} tasks={tasks} onOpen={t=>w.open(t.parent)}/>}<Paging page={w.list.data} offset={w.offset} onChange={w.setOffset}/><RecordDrawer record={w.selected} onClose={()=>w.setSelected(null)} onEdit={w.edit} onHistory={w.setHistory}><Disabled>任务通知</Disabled><Disabled>拖拽排程</Disabled></RecordDrawer></Page>;}
export function ResultsPage(){const w=useWorkspace('result');return <Page actions={<>
    <RefreshRecords refresh={w.list.refresh}/>
    <button className="btn btn--primary" aria-label="新建研发成果" disabled={w.locked} onClick={()=>w.create()}>新建成果</button>
  </>}>
  {w.chrome}<Search value={w.text} onChange={w.setText}/><section className="card" style={{padding:0}}><RecordTable records={w.list.data?.items||[]} onOpen={w.open}/></section><Paging page={w.list.data} offset={w.offset} onChange={w.setOffset}/><RecordDrawer record={w.selected} onClose={()=>w.setSelected(null)} onEdit={w.edit} onHistory={w.setHistory}><p className="analysis-note">比较仅表示单位、方法、标准版本和试验条件兼容；不代表科学结论或正式发行审批。</p><Disabled>成果审核 / 正式发布</Disabled><Disabled>成果打包导出</Disabled></RecordDrawer></Page>;}
const overviewMetrics = ['product', 'trial', 'file', 'plan', 'result'] as const;

function fileSpace(bytes?:number) {
  if (bytes == null) return '—';
  const units = ['B','KB','MB','GB','TB'];
  let i = 0;
  while (bytes >= 1024 && i < units.length-1) { bytes /= 1024; i++; }
  return bytes.toLocaleString('zh-CN',{maximumFractionDigits:1})+' '+units[i];
}

function RecentRecords({records,empty}:{records?:MaterialRecord[];empty:string}) {
  if (!records?.length) return <p className="rd-empty">{records ? empty : '暂未取得资料'}</p>;
  return <ul className="rd-recent">{records.slice(0,5).map(record=>
    <li key={record.id}>
      <Link to={materialRoute(record.kind,record.id)}>{String(record.value.name)}</Link>
      <span>{record.kind==='project' ? display(record.value.status) : label(record.kind)}</span>
      <time dateTime={record.updated_at}>{record.updated_at.slice(0,10)}</time>
    </li>
  )}</ul>;
}

// Calendar dates are business dates. Use the desktop's local month, including around midnight.
function PlanMonth({plans}:{plans?:MaterialRecord[]}) {
  const now = new Date();
  const year = now.getFullYear(), month = now.getMonth();
  const first = (new Date(year,month,1).getDay()+6)%7;
  const count = new Date(year,month+1,0).getDate();
  const monthKey = year+'-'+String(month+1).padStart(2,'0')+'-';
  const deadlines = plans?.filter(p=>String(p.value.due_date).startsWith(monthKey) &&
    !['cancelled','completed'].includes(String(p.value.status)))
    .sort((a,b)=>String(a.value.due_date).localeCompare(String(b.value.due_date)));
  const due = new Map<string,MaterialRecord[]>();
  for (const plan of deadlines||[]) {
    const date = String(plan.value.due_date);
    due.set(date,[...(due.get(date)||[]),plan]);
  }
  return <section className="card rd-month">
    <div className="rd-heading"><h2>计划日历</h2><span>{year} 年 {month+1} 月</span></div>
    <div className="rd-days">
      {Array.from('一二三四五六日',d=><span className="rd-weekday" key={d}>{d}</span>)}
      {Array.from({length:count},(_,i)=>{
        const day = i+1;
        const date = monthKey+String(day).padStart(2,'0');
        const items = due.get(date);
        return <time key={date} dateTime={date} style={i===0?{gridColumnStart:first+1}:undefined}
          aria-current={day===now.getDate()?'date':undefined} data-due={!!items}
          title={items?.map(p=>String(p.value.name)).join('、')}>{day}</time>;
      })}
    </div>
    <div className="rd-heading rd-deadlines"><h3>本月待完成</h3><CalendarDays size={17}/></div>
    {deadlines?.length ? <ul className="rd-recent">{deadlines.map(p=>
      <li key={p.id}>
        <Link to={materialRoute('plan',p.id)}>{String(p.value.name)}</Link>
        <time dateTime={String(p.value.due_date)}>{String(p.value.due_date).slice(5)} 截止</time>
      </li>
    )}</ul> : <p className="rd-empty">{plans?'本月暂无待完成的计划':'暂未取得计划资料'}</p>}
  </section>;
}

export function OverviewPage() {
  const {state,locked} = useMaterialFlow();
  const stats = useMaterialRead<{
    counts: Record<string,number>; active_projects: number; open_plans: number; file_bytes: number
  }>({operation:'stats'});
  const dir = useDirectory();
  useEffect(()=>stats.refresh(),[state.completed]);
  const recent = dir.ready ? [...dir.data.trial,...dir.data.result]
    .sort((a,b)=>b.updated_at.localeCompare(a.updated_at)) : undefined;

  return <Page actions={<>
    <button className="btn" onClick={stats.refresh}>刷新统计</button>
    <Link className="btn btn--text" to={materialRoute('result')}>查看研发成果</Link>
    {!locked && <Link className="btn btn--primary" to={materialRoute('trial')+'?create=trial'}>新建试验</Link>}
  </>}>
    <ErrorNotice error={stats.error}/>
    <div className="rd-stats" aria-label="研发统计">
      {overviewMetrics.map(kind=>{
        const count = stats.data?.counts[kind];
        return <div key={kind} className="rd-stat">
          <span className="rd-stat__label"><span className="rd-stat__accent"/>{label(kind)}</span>
          <span className="rd-stat__value">
            {count == null ? '—' : <>{count.toLocaleString('zh-CN')}<small>条</small></>}
          </span>
        </div>;
      })}
    </div>
    <div className="rd-overview">
      <div className="rd-activity">
        <section className="card">
          <div className="rd-heading"><h2>研发进展</h2><FolderOpen size={18}/></div>
          <dl className="rd-totals">
            <div><dt>进行中项目</dt><dd>{stats.data?.active_projects??'—'}</dd></div>
            <div><dt>未完成计划</dt><dd>{stats.data?.open_plans??'—'}</dd></div>
            <div><dt>文件占用</dt><dd>{fileSpace(stats.data?.file_bytes)}</dd></div>
          </dl>
          {dir.error&&<p role="alert">研发资料暂时无法读取，请刷新页面。</p>}
          <h3>近期项目</h3>
          <RecentRecords records={dir.data.project} empty="暂无项目"/>
        </section>
        <section className="card">
          <div className="rd-heading"><h2>近期试验与成果</h2><FlaskConical size={18}/></div>
          <RecentRecords records={recent} empty="暂无试验记录或研发成果"/>
        </section>
      </div>
      <PlanMonth plans={dir.data.plan}/>
    </div>
  </Page>;
}
