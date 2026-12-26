import {useLayoutEffect,useRef,type ReactNode} from 'react'
import type {LucideIcon} from 'lucide-react'
import './record-card.css'

/** Keep the subject visible while reading a long record or acting in the footer. */
export function RecordHeading({icon:Icon,title,name,children}:{
  icon:LucideIcon;title:string;name:string;children?:ReactNode
}){
  const heading=useRef<HTMLDivElement>(null)
  useLayoutEffect(()=>{
    const opener=document.activeElement
    const drawer=heading.current?.closest('.drawer')
    if(!drawer)return
    heading.current?.focus({preventScroll:true})
    return ()=>{
      if(opener instanceof HTMLElement&&opener.isConnected&&drawer.contains(document.activeElement)){
        opener.focus({preventScroll:true})
      }
    }
  },[])
  return <div className="record-heading" ref={heading} tabIndex={-1}>
    <span className="record-symbol" aria-hidden="true"><Icon size={22} strokeWidth={1.8}/></span>
    <div>
      <h2>{name}</h2>
      <div className="record-meta"><span>{title}</span>{children}</div>
    </div>
  </div>
}

export function RecordSection({icon:Icon,title,children,aside}:{
  icon:LucideIcon;title:string;children:ReactNode;aside?:ReactNode
}){
  return <section className="record-section">
    <header><h3><Icon size={16} aria-hidden="true"/>{title}</h3>{aside}</header>
    {children}
  </section>
}

type Fact=readonly [string,ReactNode]
export function RecordFacts({rows}:{rows:readonly (Fact|false|null|undefined)[]}){
  const fields=rows.filter((row):row is Fact=>!!row&&row[1]!=null&&row[1]!=='')
  if(!fields.length)return null
  return <dl className="record-facts">{fields.map(([key,value])=>
    <div key={key}><dt>{key}</dt><dd>{value}</dd></div>
  )}</dl>
}

export function RecordFooter({secondary,children}:{secondary?:ReactNode;children?:ReactNode}){
  return <div className="record-footer">
    {secondary&&<div className="record-secondary">{secondary}</div>}
    {children&&<div className="record-actions">{children}</div>}
  </div>
}
