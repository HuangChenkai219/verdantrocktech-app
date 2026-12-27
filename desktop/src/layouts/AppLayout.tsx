import {useEffect,useMemo,useRef,useState} from 'react';
import {Link, useLocation} from 'react-router-dom';
import {Bell, CircleHelp, Pin, PinOff, RefreshCw} from 'lucide-react';
import {Sidebar,RailIcon} from './Sidebar';
import {ACCOUNT_PAGE} from '../pages/settings/SettingsLayout';
import {CrmDueIndicator} from '../crm/agenda';
import {PageWorkspace} from './PageWorkspace';
import {dropDisplays} from '../api/display-reads'
import {NAV_ITEMS} from '../config/nav';
import {useConnection} from '../api/connection';
import {LEAD_DATABASE} from '../api/lead-routes';
import {Modal} from '../components/ui/Modal';
import {toast, ToastHost} from '../components/ui/Toast';
import {maxPins, pinnable, toggleGroup, togglePin, useNavigationPreferences} from './navigation';
import {WindowControls} from '../desktop/WindowControls';
import './layout.css';

export function AppLayout({workspaceSlot}:{workspaceSlot?: (node:HTMLDivElement|null)=>void}) {
  const {pathname,key,search}=useLocation()
  const {session,health,generation}=useConnection()
  const scope=JSON.stringify([session?.employee_id,session?.role,session?.countries,session?.crm_countries,generation])
  const remembered=useMemo(()=>new Map<string,string>(),[scope])
  const [reloads,setReloads]=useState(new Map<string,number>())
  const [actions,setActions]=useState<HTMLDivElement|null>(null);
  const {nav,save}=useNavigationPreferences(session?.employee_id);
  const [help,setHelp]=useState(false);
  const [confirmReload,confirm]=useState(false);
  const [content,setContent]=useState<HTMLElement|null>(null)
  const dirty=useRef(new Set<string>())
  const path=pathname.replace(/\/$/,'');
  const group=NAV_ITEMS.find(item=>path===item.path||path.startsWith(item.path+'/'));
  const leaf=group?.items?.find(item=>path===group.path+'/'+item.path);
  const title=path==='/settings/'+ACCOUNT_PAGE.path?ACCOUNT_PAGE.label:leaf?.label??group?.label??'绿磐科技';
  const canPin=pinnable.some(item=>item.to===path);
  const pinned=nav.pins.includes(path);
  const pinLabel=pinned?'取消固定':'固定当前页';
  function pinPage(){
    if(!pinned&&nav.pins.length>=maxPins){
      toast.info('最多固定 '+maxPins+' 个页面，请先取消一个。');
      return;
    }
    const next=togglePin(nav,path);
    save(pinned&&group&&!nav.open.includes(group.path)?toggleGroup(next,group.path):next);
  }
  useEffect(()=>{
    document.title=title+' · 绿磐科技';
    // Each parked page restores its own scroll position.
  },[path,title]);
  useEffect(()=>{
    setHelp(false);
    confirm(false);
    const back=(e:KeyboardEvent)=>{
      if(e.defaultPrevented||!e.altKey||e.ctrlKey||e.metaKey||e.shiftKey||document.querySelector('[role=dialog]'))return;
      if(e.key==='ArrowLeft'||e.key==='ArrowRight'){
        e.preventDefault(); window.history.go(e.key==='ArrowLeft'?-1:1);
      }
    };
    window.addEventListener('keydown',back);
    return ()=>window.removeEventListener('keydown',back);
  },[key]);
  useEffect(()=>{
    const query=new URLSearchParams(search)
    for(const name of ['focus','customer','visit','crm','site','opportunity'])query.delete(name)
    remembered.set(path,query.size?'?'+query.toString():'')
  },[path,search,remembered])
  function refreshPage(){
    dirty.current.delete(path);confirm(false)
    dropDisplays()
    setReloads(prev=>new Map(prev).set(path,(prev.get(path)??0)+1))
  }
  function reload(){
    if(dirty.current.has(path)||content?.querySelector('[role=dialog]'))confirm(true)
    else refreshPage()
  }
  return <div className={'app-layout app'+(nav.mini?' mini':'')}>
    <Sidebar key={session?.employee_id} remembered={remembered} nav={nav} save={save} workspaceSlot={workspaceSlot}/>
    <section className="main-view">
      <header className="shell-toolbar" aria-label="页面工具" data-tauri-drag-region="deep">
        {nav.mini&&<button className="icon-btn expand-rail" aria-label="展开导航" title="展开导航" onClick={()=>save({...nav,mini:false})}><RailIcon/></button>}
        <h1>{title}</h1>
        {!path.startsWith('/customers/')&&path!==LEAD_DATABASE&&!(['/workbench','/leads/overview','/leads/tasks','/leads/sources','/leads/map','/leads/config','/leads/logs'].includes(path)&&health?.startup_profile==='DEV_LOCAL_NORMAL'&&session?.role==='admin')&&
          session?.countries.length===1&&<span className="region">{session.countries[0]==='SG'?'新加坡':session.countries[0]}</span>}
        <div className="flexfill"/>
        <div className="page-actions" ref={setActions} data-tauri-drag-region="false"/>
        <CrmDueIndicator/>
        <div className="tool-icons" role="group" aria-label="通用操作">
          {canPin&&<button className="icon-btn pin-page" aria-label={pinLabel} title={pinLabel} aria-pressed={pinned} onClick={pinPage}>
            {pinned?<PinOff size={16}/>:<Pin size={16}/>}
          </button>}
          <button aria-label="刷新当前页面" title="刷新当前页面" className="icon-btn refresh" onClick={reload}><RefreshCw size={18}/></button>
          <Link className="icon-btn bell" aria-label="个人通知" title="个人通知" to="/settings/notifications"><Bell size={19}/></Link>
          <button className="icon-btn help" aria-label="使用帮助" title="使用帮助" onClick={()=>setHelp(true)}><CircleHelp size={19}/></button>
        </div>
        <WindowControls/>
      </header>
      <main tabIndex={0} ref={setContent} className="app-layout__content" data-route-path={path}
        onChangeCapture={e=>{if((e.target as HTMLElement).closest('form:not(.toolbar),[role=dialog]'))dirty.current.add(path)}}>
        <PageWorkspace host={content} actions={actions} refresh={reloads}/>
      </main>
    </section>
    <ToastHost/>
    <Modal title="使用帮助" open={help} onClose={()=>setHelp(false)}>
      <section className="shell-help">
        <h3>切换页面</h3><p>各分组可分别展开或收起。按 Alt + ← 或 Alt + → 在访问记录中切换。</p>
        <h3>固定常用页</h3><p>点击顶栏图钉，把当前业务页面移到工作台下方。最多固定 {maxPins} 个，再次点击即可放回原分组。</p>
        <h3>账户与外观</h3><p>点击左下角头像进入账户设置。展开头像上方的系统设置，可调整外观和查看通知。</p>
        <h3>线索筛选</h3><p>在线索数据库选择“已转客户”，或从跟进状态中选择“待跟进”。</p>
        <h3>业务操作</h3><p>进入采集任务后可查看当前进度。结果未确认时请先查询原记录。</p>
      </section>
    </Modal>
    <Modal title="刷新当前页面？" open={confirmReload} confirmText="重新加载" onConfirm={refreshPage} onClose={()=>confirm(false)}>
      页面中可能有未保存的编辑。刷新会丢弃这些编辑，不会取消已提交的后台操作。
    </Modal>
  </div>;
}
