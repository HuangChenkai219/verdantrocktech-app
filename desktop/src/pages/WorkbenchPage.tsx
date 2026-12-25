import {MetricStrip} from '../components/ui/MetricStrip'
import {useAgenda} from '../crm/agenda'
import {label} from '../crm/components'
import {when} from '../crm/presentation'
import {useWorkbench} from '../system/workbench-client';
import {ConnectionBar,ErrorNotice} from '../api/connection';
import { Link, useNavigate } from "react-router-dom";
import { Tag, type TagTone } from "../components/ui/Tag";
import { LeadsIcon } from "../components/icons/LeadsIcon";
import { CustomersIcon } from "../components/icons/CustomersIcon";
import { MaterialIcon } from "../components/icons/MaterialIcon";
import { ChevronRightIcon } from "../components/ui/icons";
import "./workbench.css";

/* ===== 业务快捷入口配置 ===== */
const ENTRIES = [
  {
    path: "/leads",
    name: "线索采集",
    desc: "全球企业线索自动发现、采集与管理。",
    linkText: "进入线索采集",
    icon: LeadsIcon,
  },
  {
    path: "/customers",
    name: "客户管理",
    desc: "集中管理客户资料、跟进记录与合作信息。",
    linkText: "进入客户管理",
    icon: CustomersIcon,
  },
  {
    path: "/material",
    name: "实验研发",
    desc: "管理低碳胶凝材料研发项目与技术资料。",
    linkText: "进入实验研发",
    icon: MaterialIcon,
  },
];

/* ===== 服务端当前权限范围内的独立模块快照 ===== */


/* ===== 当前后台批次的业务链接 ===== */
interface TodoItem {
  id: string;
  title: string;
  sub: string;
  status: string;
  tone: TagTone;
  time: string;
  path: string;
}



/* ===== 服务端记录的最近活动 ===== */


/** 工作台首页：品牌展示 + 业务入口 + 运营概览 + 待办与动态 */
import {useLeadLinks} from '../crm/useLeadLinks'

export default function WorkbenchPage() {
  const links=useLeadLinks()
  const navigate = useNavigate();const summary=useWorkbench();const data=summary.data;
  const STATS=[{name:'正式线索',countLoading:summary.countLoading,value:summary.formalLeads,module:'leads'},{name:'已转客户',value:links.multi?links.count:data?.leads?.data?.converted_leads??summary.initial?.converted_leads,module:'leads'},{name:'客户总数',value:data?.crm?.data?.customers,module:'crm'},{name:'在研项目',value:data?.material?.data?.active_projects,module:'material'},{name:'待办研发计划',value:data?.material?.data?.open_plans,module:'material'}];
  const tasks=useAgenda('pending',{},4)
  const TODOS:TodoItem[]=[...(tasks.data?.items||[]).map(r=>({
      id:'follow:'+r.id,title:r.value.content,sub:[r.customer_name,r.site_name,label(r.value.method)].filter(Boolean).join(' · '),
      status:r.reminder_flags.includes('overdue')?'已逾期':r.value.method==='visit'?'待拜访':'待跟进',
      tone:r.reminder_flags.includes('overdue')?'danger' as const:'warning' as const,time:when(r.value.due_at),
      path:'/customers/follow?view=pending&country='+r.value.country_code+'&customer='+encodeURIComponent(r.value.customer_id)
  })),...(data?.opportunities?.data?.items||[]).filter(r=>!['won','lost'].includes(r.value.stage)).slice(0,4).map(r=>({id:'opp:'+r.id,title:r.value.title,sub:`预计 ${r.value.amount} ${r.value.currency}`,status:r.value.stage,tone:'primary' as const,time:r.value.expected_close_at||'时间未定',path:'/customers/opps?opportunity='+encodeURIComponent(r.id)})),...(data?.plans?.data?.items||[]).filter(r=>!['completed','cancelled'].includes(String(r.value.status))).slice(0,4).map(r=>({id:'plan:'+r.id,title:String(r.value.name||r.id),sub:'研发计划 · '+r.id,status:String(r.value.status),tone:'neutral' as const,time:String(r.value.due_date||'时间未定'),path:'/material/plan?kind=plan&id='+encodeURIComponent(r.id)}))];
  const ACTIVITIES:TodoItem[]=[...(data?.leads?.data?.recent_runs||[]).slice(0,4).map(r=>({id:'run:'+r.execution_id,title:`任务 ${r.plan_id.slice(0,8)}…`,sub:r.execution_id,status:r.status,tone:'neutral' as const,time:r.created_at,path:'/leads/logs'})),...(data?.followups?.data?.items||[]).map(r=>({
      id:'follow:'+r.id,title:r.value.content,sub:[r.customer_name,r.site_name,label(r.value.method)].filter(Boolean).join(' · '),
      status:r.is_current?label(r.value.status):'已更新',tone:'neutral' as const,time:r.created_at,
      path:'/customers/follow?view=history&country='+r.value.country_code+'&customer='+encodeURIComponent(r.value.customer_id)
  })),...(data?.projects?.data?.items||[]).slice(-4).map(r=>({id:'project:'+r.id,title:String(r.value.name||r.id),sub:'研发项目 · '+r.id,status:String(r.value.status||'未知'),tone:'neutral' as const,time:r.updated_at,path:'/material/products?kind=project&id='+encodeURIComponent(r.id)})),...(data?.notifications?.data?.items||[]).slice(-4).map(r=>({id:'notification:'+r.id,title:r.value.event,sub:'个人后台通知 · '+r.value.resource_id,status:r.value.read?'已读':'未读',tone:'neutral' as const,time:r.created_at,path:'/settings/notifications'}))].sort((a,b)=>b.time.localeCompare(a.time));

  return (
    <div className="wb">
      <div className="wb__inner">
        {/* 第二区域：核心业务快捷入口 */}
        <section className="wb-entries">
          {ENTRIES.map(({ path, name, desc, linkText, icon: Icon }) => (
            <Link key={path} to={path} className="wb-entry">
              <span className="wb-entry__icon">
                <Icon size={22} />
              </span>
              <span className="wb-entry__name">{name}</span>
              <span className="wb-entry__desc">{desc}</span>
              <span className="wb-entry__link">
                {linkText} <ChevronRightIcon size={14} />
              </span>
            </Link>
          ))}
        </section>

        <details className="wb-diagnostics"><summary>工作区服务状态</summary><ConnectionBar control/><ErrorNotice error={summary.error}/><button className="btn" onClick={summary.refresh}>刷新</button>{data&&(['leads','crm','material','followups','opportunities','plans','projects','notifications'] as const).map(key=><div key={key} data-workbench-module={key}>{data[key]?.error&&<span>{({leads:'线索采集',crm:'客户统计',material:'研发统计',followups:'客户跟进',opportunities:'客户商机',plans:'研发计划',projects:'研发项目',notifications:'个人通知'})[key]}：状态未知</span>}<ErrorNotice error={data[key]?.error??null}/></div>)}
        </details>
        {/* 第三区域：企业运营概览 */}
        <MetricStrip label="业务概览" items={STATS}/>

        {/* 第四区域：待办事项与最近动态 */}
        <section className="wb-panels">
          <div className="wb-panel">
            <div className="wb-panel__head">
              <span className="wb-panel__title">待办事项</span>
              <button className="wb-panel__more" onClick={() => navigate("/customers/follow?view=pending&country=all")}>
                客户跟进
              </button>
            </div>
            {tasks.error&&<p className="crm-help">客户待办暂时无法核实。</p>}
            {TODOS.length > 0 ? (
              <div className="wb-list">
                {TODOS.map((t) => (
                  <div key={t.id} className="wb-list__item" role="link" tabIndex={0} onKeyDown={e=>{if(e.key==='Enter')navigate(t.path);}} onClick={() => navigate(t.path)}>
                    <div className="wb-list__main">
                      <div className="wb-list__title">{t.title}</div>
                      <div className="wb-list__sub">{t.sub}</div>
                    </div>
                    <div className="wb-list__side">
                      <Tag tone={t.tone}>{t.status}</Tag>
                      <span className="wb-list__time">{t.time}</span>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="empty">
                <div className="empty__title">{summary.loading||tasks.loading?'正在读取待办':tasks.error?'暂无其他待办事项':'暂无待办事项'}</div>
              </div>
            )}
          </div>

          <div className="wb-panel">
            <div className="wb-panel__head">
              <span className="wb-panel__title">最近动态</span>
              <button className="wb-panel__more" onClick={() => navigate("/settings/notifications")}>
                个人通知
              </button>
            </div>
            {ACTIVITIES.length > 0 ? (
              <div className="wb-list">
                {ACTIVITIES.map((a) => (
                  <div key={a.id} className="wb-list__item" role="link" tabIndex={0} onKeyDown={e=>{if(e.key==='Enter')navigate(a.path);}} onClick={() => navigate(a.path)}>
                    <div className="wb-list__main">
                      <div className="wb-list__title">{a.title}</div>
                      <div className="wb-list__sub">{a.sub}</div>
                    </div>
                    <div className="wb-list__side">
                      <Tag tone={a.tone}>{a.status}</Tag>
                      <span className="wb-list__time">{a.id.startsWith('follow:')?when(a.time):a.time}</span>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="empty">
                <div className="empty__title">{summary.loading?'正在读取动态':'暂无最近动态'}</div>
                <div className="empty__desc">读取失败或无权限模块保持未知，当前批次为空不代表全量无活动。</div>
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
