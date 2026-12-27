import {useEffect,useRef,useState} from 'react'
import {Link,useLocation} from 'react-router-dom'
import {ChevronDown,Pin} from 'lucide-react'
import {NAV_ITEMS} from '../config/nav'
import type {NavItem} from '../types/nav'
import {DemoStatus} from '../desktop/DemoStatus'
import {ModuleIcon,moveIcon} from './ModuleIcon'
import {pages,toggleGroup,type Navigation,type PageLink} from './navigation'

const logo=new URL('../assets/favicon.png',import.meta.url).href
const groups=NAV_ITEMS.filter(item=>item.items&&item.path!=='/settings')
const settings=NAV_ITEMS.find(item=>item.path==='/settings')!
const home=pages.find(p=>p.to==='/workbench')!
const shortNames:Record<string,string>={'/leads':'线索','/customers':'客户','/material':'研发','/settings':'设置'}

export function RailIcon(){
  return <svg className="rail-icon" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" aria-hidden="true">
    <rect x="2.3" y="3.5" width="19.4" height="17" rx="5.3"/>
    <rect x="4.3" y="5.5" width="5.8" height="13" rx="2.8" fill="currentColor" opacity=".12" stroke="none"/>
    <path d="M10.35 7v10"/>
  </svg>;
}

type Props={remembered?:Map<string,string>;nav:Navigation;save:(next:Navigation)=>void;workspaceSlot?:(node:HTMLDivElement|null)=>void}

export function Sidebar({nav,save,workspaceSlot,remembered}:Props){
  const {pathname,key}=useLocation()
  const path=pathname.replace(/\/$/,'')
  const active=pages.find(page=>page.to===path)
  const rail=useRef<HTMLElement>(null)
  const scroll=useRef<HTMLElement>(null)
  const [flyout,setFlyout]=useState('')
  const pins=nav.pins.map(to=>pages.find(page=>page.to===to)!)
  const {mini}=nav

  function closeFlyout(){
    setFlyout('')
  }

  useEffect(closeFlyout,[key,mini])
  // Reveal destinations reached through deep links and browser history once, while
  // still allowing the user to close the current group without changing pages.
  useEffect(()=>{
    if(active&&active.to!==active.root&&active.to!=='/settings/account'&&
       !nav.pins.includes(path)&&!nav.open.includes(active.root)){
      save(toggleGroup(nav,active.root))
    }
  },[path])

  useEffect(()=>{
    if(!flyout)return
    const outside=(event:PointerEvent)=>{
      if(!rail.current?.contains(event.target as Node))closeFlyout()
    }
    const dismiss=(event:KeyboardEvent)=>{
      if(event.key==='Escape'&&!event.isComposing&&!event.defaultPrevented)closeFlyout()
    }
    document.addEventListener('pointerdown',outside)
    document.addEventListener('keydown',dismiss)
    return ()=>{
      document.removeEventListener('pointerdown',outside)
      document.removeEventListener('keydown',dismiss)
    }
  },[flyout])

  useEffect(()=>{
    if(mini)return
    const target=scroll.current?.querySelector<HTMLElement>('[aria-current=page]')
    target?.scrollIntoView({block:'nearest'})
  },[path,mini,nav.pins])

  function pageLink(page:PageLink,pinned=false){
    const Icon=pinned?Pin:page.icon
    const current=path===page.to
    return <Link key={page.to} className={'sub-link'+(current?' active':'')} data-route={page.to}
        to={page.to+(remembered?.get(page.to)??'')} aria-current={current?'page':undefined} onClick={closeFlyout}>
      <Icon size={15}/><span>{page.label}</span>
    </Link>
  }
  function section(module:NavItem){
    const {path:root,label}=module
    const current=active?.root===root&&active.to!=='/settings/account'&&(mini||!nav.pins.includes(path))
    const open=mini?flyout===root:nav.open.includes(root)
    const id='pages-'+root.slice(1)
    const items=pages.filter(p=>p.root===root&&p.to!=='/settings/account'&&(mini||!nav.pins.includes(p.to)))
    const footer=root===settings.path
    return <div className="nav-section" data-module={root} key={root}>
      <button className={'nav-item'+(current?' parent-active':'')} aria-controls={id} aria-expanded={open}
          aria-current={current&&!open?'page':undefined} title={label} aria-label={label}
          onPointerEnter={e=>moveIcon(e.currentTarget)}
          onClick={e=>{
            moveIcon(e.currentTarget)
            if(mini)setFlyout(open?'':root)
            else {
              closeFlyout()
              save(toggleGroup(nav,root))
              if(!open&&!footer)requestAnimationFrame(()=>{
                const list=document.getElementById(id)
                if(list&&scroll.current?.contains(list))list.scrollIntoView({block:'nearest'})
              })
            }
          }}>
        {(mini||footer)&&<ModuleIcon path={root} selected={!!current&&mini}/>}
        <span>{mini?shortNames[root]:label}</span>
        {!mini&&<ChevronDown className="caret" size={14} aria-hidden="true"/>}
      </button>
      <div id={id} className={mini?'rail-flyout':'accordion'} hidden={!open}>
        {open&&<>
          {mini&&<div className="flyout-name">{label}</div>}
          {items.map(page=>pageLink(page))}
        </>}
      </div>
    </div>
  }

  return <aside className="rail" ref={rail} aria-label="工作区导航">
    <header className="brand-row" data-tauri-drag-region="deep">
      <div className="brand"><img className="brand-image" src={logo} width={32} height={32} alt="" draggable={false}/>
        {!mini&&<b>绿磐科技</b>}</div>
      {!mini&&<button className="icon-btn fold" aria-label="收起导航" title="收起导航" onClick={()=>save({...nav,mini:true})}><RailIcon/></button>}
    </header>
    <nav className="rail-scroll" ref={scroll} aria-label="主导航">
      <Link className={'nav-item rail-home'+(path===home.to?' active':'')} to={home.to}
        aria-label={home.label} title={home.label} aria-current={path===home.to?'page':undefined}
        onPointerEnter={e=>moveIcon(e.currentTarget)} onClick={closeFlyout}>
        <ModuleIcon path={home.to} selected={mini&&path===home.to}/><span>{mini?'首页':home.label}</span>
      </Link>
      {!mini&&pins.length>0&&<div className="rail-pins" role="group" aria-label="固定页面">{pins.map(p=>pageLink(p,true))}</div>}
      {groups.map(section)}
    </nav>
    <footer className="rail-footer">
      <div ref={workspaceSlot}/>
      {section(settings)}
      <DemoStatus local={path==='/settings/appearance'}/>
    </footer>
  </aside>
}
