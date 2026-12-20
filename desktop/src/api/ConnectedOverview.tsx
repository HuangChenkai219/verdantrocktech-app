import {useState} from 'react';
import {useLeadTotal} from './useLeadTotal';
import {PageActions} from '../layouts/PageActions';
import {Link} from 'react-router-dom';
import {Table} from '../components/ui/Table';
import {ConnectionBar,ErrorNotice,useConnection} from './connection';
import {useSummary} from './ExperiencePanels';
export function ConnectedOverview(){
    const local=useConnection().health?.startup_profile==='DEV_LOCAL_NORMAL';
    const [revision,refreshTotal]=useState(0);
    const total=useLeadTotal(revision);
    const summary=useSummary(), data=summary.data;
    const stats=[
         ['运行任务',data?.active_runs],
         ['正式线索',total.enabled?total.total:data?.formal_leads], ['已转为客户的线索',data?.converted_leads],
    ] as const;
    return <div className="page" data-live-overview>
        <PageActions><button className="btn" onClick={()=>{summary.refresh();refreshTotal(value=>value+1)}}>刷新总览</button>{local&&<Link className="btn btn--text" to="/leads/database">查看正式线索</Link>}</PageActions>
        <ConnectionBar control/><ErrorNotice error={summary.error??total.error??null}/>
        <div className="stat-grid">{stats.map(([label,value])=><div className="stat-card" key={label}><div>
            <div className="stat-card__name">{label}</div><div className="stat-card__value">{value??'未知'}</div>
        </div></div>)}</div>
        <div className="overview-grid"><div className="card"><h3>最近执行</h3>
            <Table columns={[{key:'provider',title:'来源'},{key:'status',title:'状态'},{key:'created_at',title:'时间'}]} data={data?.recent_runs||[]} rowKey={r=>r.execution_id}/>
            <Link className="btn btn--text" to="/leads/logs">查看运行详情</Link>
        </div><div className="card"><h3>最近异常</h3>
            {data?.worker_partial&&<p>执行统计未完整读取。</p>}
            {(data?.alerts||[]).map(a=><p key={a.execution_id}><Link className="btn btn--text" to={'/leads/logs?run='+a.execution_id}>查看执行详情</Link></p>)}
        </div></div>
    </div>;
}
