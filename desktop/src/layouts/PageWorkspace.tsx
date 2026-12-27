import {memo,useLayoutEffect,useMemo,useRef,type ReactNode} from 'react'
import {createPortal} from 'react-dom'
import {Route,Routes,useLocation,useOutlet,type Location} from 'react-router-dom'
import {PageActionHost} from './PageActions'
import {PageActivity,PageForeground,pageActivity} from './page-activity'
import {pages} from './navigation'
import {ConnectionSnapshot,useConnection} from '../api/connection'

type Entry={route:Location;content:ReactNode}
const known=new Set(pages.map(p=>p.to))

// Retain React state and the actual scrollable DOM. Park inactive pages outside
// the document so they cannot participate in focus, hit testing or layout.
const Page=memo(function Page({host,entry,active,actions}:{
  host:HTMLElement;entry:Entry;active:boolean;actions:HTMLDivElement|null
}){
  const node=useMemo(()=>document.createElement('div'),[])
  const gate=useMemo(pageActivity,[])
  const scroll=useRef([0,0])
  const offsets=useRef(new Map<Element,[number,number]>())
  useLayoutEffect(()=>{
    node.className='body-inner'
    node.dataset.pagePath=entry.route.pathname
    if(!active){gate.set(false);return}
    host.appendChild(node)
    // WebView2 drops scroll offsets on detachment, even when the React
    // instance survives. Only record scroll containers that actually moved.
    function remember(event:Event){
      const target=event.target
      if(!(target instanceof Element)||!node.contains(target))return
      if(target.scrollLeft||target.scrollTop)offsets.current.set(target,[target.scrollLeft,target.scrollTop])
      else offsets.current.delete(target)
    }
    host.scrollTo(scroll.current[0],scroll.current[1])
    for(const [element,[x,y]] of offsets.current){
      if(node.contains(element))element.scrollTo(x,y)
      else offsets.current.delete(element)
    }
    node.addEventListener('scroll',remember,true)
    gate.set(true)
    return ()=>{
      scroll.current=[host.scrollLeft,host.scrollTop]
      node.removeEventListener('scroll',remember,true)
      for(const element of offsets.current.keys()){
        if(node.contains(element))offsets.current.set(element,[element.scrollLeft,element.scrollTop])
        else offsets.current.delete(element)
      }
      gate.set(false)
      node.remove()
    }
  },[host,node,active,gate,entry.route.pathname])
  useLayoutEffect(()=>()=>{gate.set(true)},[gate])
  return createPortal(
    <PageForeground.Provider value={active}>
      <PageActivity.Provider value={gate}>
        <ConnectionSnapshot active={active}>
          <PageActionHost.Provider value={active?actions:null}>
            <Routes location={entry.route}>
              <Route path="*" element={entry.content}/>
            </Routes>
          </PageActionHost.Provider>
        </ConnectionSnapshot>
      </PageActivity.Provider>
    </PageForeground.Provider>,node)
})

function Workspace({host,actions,refresh}:{host:HTMLElement;actions:HTMLDivElement|null;refresh:Map<string,number>}){
  const route=useLocation(),outlet=useOutlet()
  const path=route.pathname.replace(/\/$/,'')
  const visited=useRef(new Map<string,Entry>())
  const next=new Map(visited.current)
  const key=known.has(path)?path:'redirect'
  if(key!=='redirect')next.delete('redirect')
  if(next.get(key)?.route!==route)next.set(key,{route,content:outlet})
  useLayoutEffect(()=>{visited.current=next})
  return <>{[...next].map(([id,entry])=>
    <Page key={id+':'+(refresh.get(id)??0)} entry={entry} host={host} active={id===key} actions={actions}/>
  )}</>
}

export function PageWorkspace({host,actions,refresh}:{host:HTMLElement|null;actions:HTMLDivElement|null;refresh:Map<string,number>}){
  const {session,health,error,generation}=useConnection()
  const scope=JSON.stringify([generation,session?.employee_id,session?.role,session?.countries,
    session?.crm_countries,session?.company_records,health?.startup_profile,error?.code])
  return host?<Workspace key={scope} host={host} actions={actions} refresh={refresh}/>:null
}
