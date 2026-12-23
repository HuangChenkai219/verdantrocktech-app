import {countries,type Country} from './lead-routes.ts'
import {tasks,type Snapshot,type TaskId} from './collection-catalog.ts'

export type Day={date:string;count:number}
export type OverviewResponse={partial:true;total:null}|{
  total:number;partial:false;countries:Partial<Record<Country,number>>;days:Day[]|null
}
type Receipt={at:string;added:number|null;enriched:number|null}
function count(n:unknown):n is number{
  return typeof n==='number'&&Number.isSafeInteger(n)&&n>=0
}
function invalid():never{throw {code:'invalid_api_response'}}

export function computeOverview(data:OverviewResponse){
  if(data?.partial===true&&data.total===null)return null
  if(!data||data.partial!==false||!count(data.total)||!data.countries)return invalid()
  const regions=Object.entries(data.countries).map(([key,value])=>{
    const code=key as Country
    if(!countries.includes(code)||!count(value))return invalid()
    return {code,count:value,share:data.total?100*value/data.total:0}
  }).sort((a,b)=>b.count-a.count)
  if(regions.reduce((n,r)=>n+r.count,0)!==data.total)return invalid()
  const days=data.days
  if(days!==null){
    if(!Array.isArray(days)||days.length!==30)return invalid()
    for(const [i,row] of days.entries()){
      if(!row||!count(row.count)||!/^\d{4}-\d{2}-\d{2}$/.test(row.date)||!Number.isFinite(Date.parse(row.date))
        ||(i>0&&Date.parse(row.date)-Date.parse(days[i-1].date)!==86400000))return invalid()
    }
    if(days.reduce((n,d)=>n+d.count,0)>data.total)return invalid()
  }
  return {total:data.total,countries:regions,days,today:days?.[days.length-1].count??null,
    week:days?.slice(-7).reduce((sum,d)=>sum+d.count,0)??null}
}

// Scale to integer ticks, including periods with no additions.
export function chartGeometry(days:Day[],range:7|30){
  const selected=days.slice(-range)
  const peak=Math.max(1,...selected.map(d=>d.count))
  const scale=10**Math.floor(Math.log10(peak/4))
  const step=Math.max(1,([1,2,2.5,5,10].find(n=>4*n*scale>=peak)??10)*scale)
  const max=Math.ceil(step)*4
  const points=selected.map((d,i)=>({...d,x:100*i/Math.max(selected.length-1,1),y:100*(1-d.count/max)}))
  return {max,points}
}

export function activeTasks(worker:number|null|undefined,regional:Partial<Record<TaskId,Snapshot>>|undefined){
  if(!count(worker)||!regional)return null
  // SG providers are already included by the Worker. Only add independent regional tasks.
  return worker+tasks.filter(t=>t.kind==='manual'&&t.country!=='sg'&&
    ['reading','collecting','matching','admitting','review','running','pausing','stopping'].includes(regional[t.id]?.state??'')).length
}

export function previousTasks(records:Partial<Record<TaskId,Receipt>>){
  return tasks.flatMap(t=>{
    const value=records[t.id]
    return value&&Number.isFinite(Date.parse(value.at))?[{id:t.id,title:t.title,...value}]:[]
  }).sort((a,b)=>Date.parse(b.at)-Date.parse(a.at))
}
