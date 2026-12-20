import {useEffect,useId,useRef,useState} from 'react'
import {ChevronDown} from 'lucide-react'
import {countries,countryLabels,type Country} from './lead-routes'

type Props={
  value:Country[]
  available:Country[]
  onChange:(next:Country[])=>void
}

export function LeadCountryFilter({value,available,onChange}:Props){
  const [open,setOpen]=useState(false)
  const root=useRef<HTMLDivElement>(null)
  const trigger=useRef<HTMLButtonElement>(null)
  const id=useId()
  const label=value.length===1?countryLabels[value[0]]:value.length>1&&value.length<countries.length?'已选 '+value.length+' 国':'全部国家'

  useEffect(()=>{
    if(!open)return
    function outside(event:PointerEvent){
      if(!root.current?.contains(event.target as Node))setOpen(false)
    }
    document.addEventListener('pointerdown',outside)
    return ()=>document.removeEventListener('pointerdown',outside)
  },[open])

  function toggle(code:Country){
    const next=countries.filter(c=>c===code?!value.includes(c):value.includes(c))
    onChange(next)
  }

  return <div ref={root} className="biz-country"
    onBlur={e=>{if(e.relatedTarget&&!e.currentTarget.contains(e.relatedTarget))setOpen(false)}}
    onKeyDown={e=>{
      if(open&&e.key==='Escape'){
        e.preventDefault()
        setOpen(false)
        trigger.current?.focus()
      }
    }}>
    <button ref={trigger} type="button" className="btn biz-country-trigger" aria-label={'国家筛选，'+label}
      aria-expanded={open} aria-controls={open?id:undefined} onClick={()=>setOpen(!open)}>
      {label}<ChevronDown size={15} aria-hidden="true"/>
    </button>
    {open&&<div className="biz-country-options" id={id} role="group" aria-label="筛选国家">
      <label><input type="checkbox" checked={value.length===0} onChange={()=>onChange([])}/>全部国家</label>
      {available.map(code=><label key={code}>
        <input type="checkbox" checked={value.includes(code)} onChange={()=>toggle(code)}/>
        {countryLabels[code]}
      </label>)}
    </div>}
  </div>
}
