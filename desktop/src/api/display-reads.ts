import type {SessionDto} from './contracts'

// The host owns the generation and deadline. Nothing is persisted. A missing
// revision (older hosts, tests, SAFE_START) always goes to the normal API.
type Entry={until:number;work:Promise<unknown>}
const items=new Map<string,Entry>()
const views=new Map<string,unknown>()
export function displayView<T>(session:SessionDto|null,key:string,create:()=>T):T{
  if(!current||current!==displayScope(session))return create()
  if(!views.has(key))views.set(key,create())
  return views.get(key) as T
}
let current=''
let expiry:ReturnType<typeof setTimeout>|undefined
export function resetDisplays(){
  items.clear()
  views.clear()
  current=''
  clearTimeout(expiry)
}
export function displayScope(session?:SessionDto|null){
  if(!session?.display_revision||!session.display_until)return ''
  return JSON.stringify([session.employee_id,session.role,session.countries,session.crm_countries,
    session.company_records,session.display_revision,session.display_until])
}
export function connectDisplays(session:SessionDto){
  const scope=displayScope(session)
  if(scope===current)return
  resetDisplays()
  const left=Date.parse(session.display_until??'')-Date.now()
  if(scope&&left>0){
    current=scope
    expiry=setTimeout(resetDisplays,Math.min(left,120000))
  }
}
export function dropDisplays(prefix=''){
  for(const key of views.keys())if(key.startsWith(prefix))views.delete(key)
  for(const key of items.keys())if(key.startsWith(prefix))items.delete(key)
}
export function displayRead<T>(session:SessionDto|null,key:string,read:()=>Promise<T>,
  reusable:(data:T)=>boolean=()=>true,maxAge=120000):Promise<T>{
  if(!current||displayScope(session)!==current)return read()
  const now=Date.now()
  const until=Math.min(Date.parse(session!.display_until!),now+maxAge)
  if(!(until>now))return read()
  const previous=items.get(key)
  if(previous&&previous.until>now){
    items.delete(key)
    items.set(key,previous)
    return previous.work as Promise<T>
  }
  function discard(){
    if(items.get(key)?.work===work)items.delete(key)
  }
  const work=read().then(data=>{
    if(!reusable(data))discard()
    return data
  }).catch(error=>{discard();throw error})
  if(items.size>=40)items.delete(items.keys().next().value!)
  items.set(key,{until,work})
  return work
}
