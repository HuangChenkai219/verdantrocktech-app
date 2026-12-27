import {usePageActivity} from '../layouts/page-activity'
import {useEffect,useState} from 'react';
import {useConnection} from './connection'
import {displayRead,dropDisplays} from './display-reads'
import {collectionApi} from './collection-control';

export type MalaysianLead={enterprise_id:string;name:string;address_type:string;address:string;company_type:string;product:string;phone:string;email:string;expiry:string;source:string;segments?:string[];certificate_status?:string;field_sources?:Record<string,string>;cream?:{source:string;product:string;status:string};cidb?:{active:number;source:string;expiry:string;pps:string;product:string;count:number;address:string}};
type Task={state:string;rows:number;error?:string;result?:{added:number;existing:number;enriched:number;requests:number;visited:number;entries:number;products:number;remaining:number|null;partial:boolean;expired?:number;matched?:number}};
type State={authorized:boolean;items:MalaysianLead[];myhijau_authorized:boolean;cidb_authorized:boolean;task:Task;cidb_task:Task;cream_task?:Task;cream_authorized?:boolean};
const running=(task:Task)=>!['completed','idle','stopped','blocked'].includes(task.state);

export function useMyHijauStatus(enabled:boolean, database=false){
 const {session}=useConnection()
 const activity=usePageActivity()
 const [data,setData]=useState<State>();
 const [readError,setReadError]=useState(false);
 const [revision,reload]=useState(0);
 useEffect(()=>{
   if(!enabled){setData(undefined);setReadError(false);return;}
   let closed=false;let timer:number;
   async function read(){
     await activity.ready();if(closed)return
     try{
       const load=()=>collectionApi.execute<State>({operation:'malaysia_leads'})
       const response=database?await displayRead(session,'malaysia_leads',load,({data})=>
         !running(data.task)&&!running(data.cidb_task)&&!(data.cream_task&&running(data.cream_task))):await load()
       if(closed)return;
       setData(response.data);setReadError(false);
       if(running(response.data.task)||running(response.data.cidb_task)||(response.data.cream_task&&running(response.data.cream_task)))timer=window.setTimeout(read,1600);
       else if(database)timer=window.setTimeout(read,30000);
     }catch{if(!closed){setData(undefined);setReadError(true);}}
   }
   void read();return()=>{closed=true;window.clearTimeout(timer);};
 },[revision,database,enabled,database&&session?.display_revision]);
 return {data:enabled?data:undefined,readError:enabled&&readError,
   loading:enabled&&!data&&!readError,refresh:()=>{dropDisplays('malaysia_leads');reload(x=>x+1)}};
}
