import {useEffect, useState} from 'react'
import {MapPinned, UserRound, type LucideIcon} from 'lucide-react'
import {NAV_ITEMS} from '../config/nav'
import {ACCOUNT_PAGE} from '../pages/settings/SettingsLayout'
import type {IconComponent} from '../types/nav'
import {toast} from '../components/ui/Toast'

export type PageLink = {to:string; label:string; root:string; icon:IconComponent|LucideIcon}
export type Navigation = {mini:boolean; open:string[]; pins:string[]}

export const pages:PageLink[] = NAV_ITEMS.flatMap<PageLink>(module=>{
  const root=module.path
  if(!module.items)return [{root,to:module.path,label:module.label,icon:module.icon}]
  return module.items.map(item=>{
    const to=module.path+'/'+item.path
    return {root,to,label:item.label,icon:to==='/leads/map'?MapPinned:item.icon}
  })
})
pages.push({root:'/settings',to:'/settings/'+ACCOUNT_PAGE.path,label:ACCOUNT_PAGE.label,icon:UserRound})
export const pinnable=pages.filter(p=>p.root!=='/settings'&&p.root!==p.to)
export const maxPins=4
const groups=NAV_ITEMS.filter(m=>m.items).map(m=>m.path)
const paths=pinnable.map(p=>p.to)
const defaults=['/leads','/customers']

function known(values:unknown,allow:string[],fallback:string[]=[]){
  return Array.isArray(values)?[...new Set(values.filter((v):v is string=>typeof v==='string'&&allow.includes(v)))]:fallback
}

export function restoreNavigation(raw:string|null):Navigation{
  let value
  try{value=JSON.parse(raw??'null')}catch{/* Discard invalid preferences. */}
  return {mini:value?.mini===true,open:known(value?.open,groups,defaults),pins:known(value?.pins,paths).slice(0,maxPins)}
}

export function toggleGroup(nav:Navigation,root:string){
  if(!groups.includes(root))return nav
  return {...nav,open:nav.open.includes(root)?nav.open.filter(p=>p!==root):[...nav.open,root]}
}

export function togglePin(nav:Navigation,path:string){
  if(!paths.includes(path))return nav
  if(nav.pins.includes(path))return {...nav,pins:nav.pins.filter(p=>p!==path)}
  return nav.pins.length<maxPins?{...nav,pins:[path,...nav.pins]}:nav
}

function load(key:string){
  try{return restoreNavigation(localStorage.getItem(key))}catch{return restoreNavigation(null)}
}

// Store only route names. Never store search text, filters or customer identifiers.
export function useNavigationPreferences(employee:string | undefined){
  const key='verdantrock:sidebar:v1:'+(employee||'demo')
  const [entry,setEntry]=useState(()=>({key,nav:load(key)}))
  useEffect(()=>{
    setEntry(prev=>prev.key===key?prev:{key,nav:load(key)})
  },[key])
  const nav=entry.key===key?entry.nav:load(key)
  function save(next:Navigation){
    setEntry({key,nav:next})
    try{localStorage.setItem(key,JSON.stringify(next))}
    catch{toast.error('导航偏好仅在本次打开期间有效。')}
  }
  return {nav,save}
}
