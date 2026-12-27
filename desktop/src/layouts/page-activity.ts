import {createContext,useContext} from 'react'

// Pollers can await the next foreground visit without starting a second request.
export function pageActivity(){
  let active=true
  let waiting:Promise<void>|undefined
  let wake:(()=>void)|undefined
  return {
    ready:()=>{
      if(active)return Promise.resolve()
      waiting??=new Promise(resolve=>{wake=resolve})
      return waiting
    },
    set(on:boolean){
      active=on
      if(on){wake?.();wake=undefined;waiting=undefined}
    },
    visible:()=>active,
  }
}

export const PageActivity=createContext(pageActivity())
export const PageForeground=createContext(true)
export const usePageActivity=()=>useContext(PageActivity)
export const useForeground=()=>useContext(PageForeground)
