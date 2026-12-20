import {useCallback,useEffect,useState} from 'react'
import {Copy,Minus,Square,X} from 'lucide-react'
import {toast} from '../components/ui/Toast'

type WindowAction='minimize'|'toggle_maximize'|'close'|'is_maximized'

function invokeWindow(action:WindowAction){
  return window.__TAURI_INTERNALS__!.invoke('plugin:window|'+action,{})
}

/** Installed only in the desktop WebView. Drag and double-click are handled by Tauri. */
export function WindowControls({standalone=false}:{standalone?:boolean}){
  const native=typeof window!=='undefined'&&!!window.__TAURI_INTERNALS__
  const [maximized,setMaximized]=useState(false)
  const refresh=useCallback(async()=>{
    const value=await invokeWindow('is_maximized')
    if(typeof value==='boolean')setMaximized(value)
  },[])
  useEffect(()=>{
    if(!native)return
    let frame=0
    const sync=()=>{
      cancelAnimationFrame(frame)
      frame=requestAnimationFrame(()=>{void refresh().catch(()=>{})})
    }
    sync()
    window.addEventListener('resize',sync)
    window.addEventListener('focus',sync)
    return ()=>{
      cancelAnimationFrame(frame)
      window.removeEventListener('resize',sync)
      window.removeEventListener('focus',sync)
    }
  },[native,refresh])
  if(!native)return null
  const toggleLabel=maximized?'还原窗口':'最大化窗口'
  async function perform(action:Exclude<WindowAction,'is_maximized'>){
    try{
      await invokeWindow(action)
      if(action==='toggle_maximize')await refresh()
    }catch{
      toast.error('窗口操作未完成，请重试。')
    }
  }
  return <div className={'window-controls'+(standalone?' window-controls--standalone':'')}
      role="group" aria-label="窗口操作" data-tauri-drag-region>
    <button type="button" aria-label="最小化窗口" title="最小化" onClick={()=>void perform('minimize')}><Minus size={16}/></button>
    <button type="button" aria-label={toggleLabel} title={toggleLabel} onClick={()=>void perform('toggle_maximize')}>
      {maximized?<Copy size={14}/>:<Square size={13}/>}
    </button>
    <button type="button" className="window-close" aria-label="关闭窗口" title="关闭窗口" onClick={()=>void perform('close')}><X size={17}/></button>
  </div>
}
