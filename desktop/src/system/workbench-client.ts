import {usePageActivity} from '../layouts/page-activity'
import {useEffect,useState} from 'react';
import {useLeadTotal} from '../api/useLeadTotal';
import {useConnection} from '../api/connection';
import {controlApi} from '../api/control-client';
import {normalizeFault} from '../api/client';
import type {Summary} from '../api/ExperiencePanels';
import type {ApiPage} from '../api/contracts';
import {crmCountries} from '../crm/access';
import {crmApi} from '../crm/client';
import type {Activity,Agenda} from '../crm/agenda';
import type {Opportunity,Statistics} from '../crm/components';
import {materialApi,type MaterialRecord} from '../material/client';
import {connectionIdentity,systemApi} from './client';
import {validateSystemResponse,type Notification} from './flow';
import {loadIndependent,type ModuleSnapshot} from './workbench';
export interface MaterialStats {counts:Record<string,number>;active_projects:number;open_plans:number;file_bytes:number}
interface Data {leads:ModuleSnapshot<Summary>;crm:ModuleSnapshot<Pick<Statistics,'customers'>>;followups:ModuleSnapshot<{items:Activity[]}>;opportunities:ModuleSnapshot<{items:Opportunity[]}>;material:ModuleSnapshot<MaterialStats>;plans:ModuleSnapshot<ApiPage<MaterialRecord>>;projects:ModuleSnapshot<ApiPage<MaterialRecord>>;notifications:ModuleSnapshot<ApiPage<Notification>>}

export function useWorkbench(){
    const activity=usePageActivity()
    const connection=useConnection(), identity=connectionIdentity(connection);
    // CRM has its own country grants. Directory approval alone must never grant CRM access.
    const countries=[...new Set(connection.session?.countries??[])];
    const dailyCountries=[...new Set(crmCountries(connection.session))];
    const country=countries.includes('SG')?'SG':countries[0];
    const [tick,setTick]=useState(0);
    const token=JSON.stringify([identity,connection.health?.startup_profile,tick,dailyCountries]);
    const total=useLeadTotal(tick);
    const [state,setState]=useState<{token:string;data:Partial<Data>|null;loading:boolean}>({token:'',data:null,loading:true});
    useEffect(()=>{
        let closed=false;
        const canLoad=!!connection.session&&!connection.error&&!!country;
        setState({token,data:null,loading:canLoad});
        if(!connection.session||connection.error||!country)return;
        const actor=connection.session.employee_id;
        const data=<T,>(p:Promise<{data:T}>)=>p.then(r=>r.data);
        async function crmItems<T extends Opportunity>(operation:'opportunities'){
            const batches=await Promise.all(countries.map(country_code=>data(crmApi.execute<ApiPage<T>>({operation,country_code}))));
            const items=batches.flatMap(batch=>batch.items);
            if(batches.length>1)items.sort((a,b)=>b.created_at.localeCompare(a.created_at));
            return {items};
        }
        void loadIndependent({
            leads:()=>data(controlApi.execute<Summary>({operation:'summary',country_code:country})),
            crm:async()=>{
                const stats=await Promise.all(dailyCountries.map(country_code=>data(crmApi.execute<Statistics>({operation:'stats',country_code}))));
                return {customers:stats.reduce<number|null>((sum,r)=>sum==null||r.customers==null||!Number.isSafeInteger(r.customers)||r.customers<0?null:sum+r.customers,0)};
            },
            followups:()=>data(crmApi.execute<Agenda>({operation:'agenda',bucket:'history',limit:4})),
            opportunities:()=>crmItems<Opportunity>('opportunities'),
            material:()=>data(materialApi.execute<MaterialStats>({operation:'stats'})),
            plans:()=>data(materialApi.execute<ApiPage<MaterialRecord>>({operation:'list',kind:'plan'})),
            projects:()=>data(materialApi.execute<ApiPage<MaterialRecord>>({operation:'list',kind:'project'})),
            notifications:async()=>{
                const request={operation:'notifications'} as const;
                return validateSystemResponse(request,await systemApi.execute(request),actor).data as ApiPage<Notification>;
            },
        },results=>{
            if(!closed)setState({token,data:results,loading:true});
        }).then(results=>{
            if(closed)return;
            setState({token,data:results,loading:false});
            if(results.leads.data?.directory_building||results.leads.error?.code==='api_timeout')
                timer=window.setTimeout(refreshLeadCount,2000);
        });
        // Other cards stay readable while a large authorised directory is being indexed.
        let timer:number|undefined;
        async function refreshLeadCount(){
            await activity.ready()
            if(closed||!country)return;
            try{
                const summary=(await controlApi.execute<Summary>({operation:'summary',country_code:country})).data;
                if(closed)return;
                setState(s=>s.token!==token?s:{...s,data:{...s.data,leads:{data:summary,error:null}}});
                if(summary.directory_building)timer=window.setTimeout(refreshLeadCount,3000);
            }catch(error){
                if(!closed)setState(s=>s.token!==token?s:{...s,data:{...s.data,leads:{data:null,error:normalizeFault(error)}}});
            }
        }
        return()=>{closed=true;window.clearTimeout(timer);};
        // Principal, role, scope, connection and explicit refresh isolate each snapshot.
        // eslint-disable-next-line react-hooks/exhaustive-deps
    },[token]);
    const visible=state.token===token?state.data:null;
    const early=!connection.error && connection.health?.startup_profile==='DEV_LOCAL_NORMAL' &&
        !visible?.leads && tick===0 && country==='SG' ? connection.session?.startup_counts : null;
    const initial=early && Number.isSafeInteger(early.formal_leads) && early.formal_leads>=0 &&
        Number.isSafeInteger(early.converted_leads) && early.converted_leads>=0 &&
        early.converted_leads<=early.formal_leads ? early : null;
    return {initial,data:visible,loading:state.token===token?state.loading:true,countLoading:total.loading,
        formalLeads:total.enabled?total.total:visible?.leads?.data?.formal_leads,
        error:connection.error??total.error??null,refresh:()=>setTick(n=>n+1)};
}
