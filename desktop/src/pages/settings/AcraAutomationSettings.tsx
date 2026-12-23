import {useState} from "react";
import {automationCommand,standardAcraQuery,standingAllows,type AcraSchedule,type AcraStandingStatus,type IndustryQuery} from "../../api/acraAutomation";
import {normalizeFault} from "../../api/client";
import {ErrorNotice,useConnection,useRead} from "../../api/connection";
import type {ApiFault} from "../../api/contracts";

type Command=Parameters<typeof automationCommand>[0];

function scheduleProblem(current:AcraStandingStatus, settings:AcraSchedule, times:string[], queries:IndustryQuery[]) {
  if(!times.length||times.some(value=>!/^([01]\d|2[0-3]):[0-5]\d$/.test(value)))return '请补全每个采集时段。';
  if(new Set(times).size!==times.length)return '采集时段不能重复。';
  if(!settings.timezone.trim()||settings.timezone!==settings.timezone.trim())return '请输入有效的时区名称。';
  try{new Intl.DateTimeFormat('zh-CN',{timeZone:settings.timezone});}
  catch{return '无法识别时区，请使用 Asia/Singapore 等时区名称。';}
  if(!current.scheduler.host)return '调度宿主未启动，无法启用每日计划。';
  if(!current.standing?.automatic)return '暂无有效的自动采集授权。';
  if(times.length>(current.standing.max_daily_slots??1))return '采集时段超过每日上限。';
  if(!settings.shards.length||!queries.length)return '请选择至少一个授权分片和行业。';
  if(settings.shards.some(shard=>queries.some(q=>!standingAllows(current.standing,shard,q))))return '当前分片未覆盖所选行业与登记字段。';
  return '';
}

export function AcraAutomationSettings({section='all'}:{section?:'all'|'schedule'|'wide'|'identity'}={}) {
  const {session,health}=useConnection();
  const owner=session?.role==="admin"&&session.countries.includes("SG");
  const status=useRead<AcraStandingStatus>(owner?{operation:"acra_batch_status"}:null,5000);
  const catalog=useRead<{industries:{code:string;category:string}[]}>(owner?{operation:"acra_batch_catalog"}:null);
  const [selection,setSelection]=useState(["Others"]);
  const [newSources,setNewSources]=useState<string[]>([]);
  const [draft,setDraft]=useState<AcraSchedule|null>(null);
  const [queries,setQueries]=useState([standardAcraQuery]);
  const [slots,setSlots]=useState(1);
  const [validity,setValidity]=useState(30);
  const [busy,setBusy]=useState(false);
  const [result,setResult]=useState("");
  const [error,setError]=useState<ApiFault|null>(null);
  if(!owner)return null;
  const current=status.data;
  const saved=current?.scheduler.settings;
  const editable=draft??saved;
  // The default "Others" shard may not be in the current grant. Never carry
  // an invisible selection into a new schedule, or silently add a shard.
  const settings=editable&&current?.standing
    ? {...editable,shards:editable.shards.filter(shard=>current.standing!.shards.includes(shard))}
    : editable;
  const schedulerState=current?.scheduler.state;
  const login=current?.scheduler.windows_login;
  const times=settings?.local_times??(settings?[settings.local_time]:[]);
  const scheduleQueries=settings?.queries??[settings?.query??standardAcraQuery];
  const maxSlots=current?.standing?.max_daily_slots??1;
  const problem=current&&settings?scheduleProblem(current,settings,times,scheduleQueries):'正在读取调度设置。';
  const industries=catalog.data?.industries??[{code:"23951",category:"预拌混凝土"}];
  const industryFields=(values:IndustryQuery[],onChange:(values:IndustryQuery[])=>void)=><details>
    <summary>行业与登记字段 · 已选 {values.length} 项</summary>
    {industries.map(({code,category})=><fieldset key={code}>
      <legend>{code} · {category}</legend>
      {(["primary","secondary"] as const).map(side=>{
        const matches=(query:IndustryQuery)=>query.code===code&&query.side===side;
        return <label key={side}><input type="checkbox" checked={values.some(matches)}
          onChange={event=>onChange(event.target.checked?[...values,{code,side}]:values.filter(item=>!matches(item)))}/>
          {side==="primary"?"主要行业":"次要行业"}</label>;
      })}
    </fieldset>)}
  </details>;
  const chips=(shards:string[])=>shards.join("、");
  const run=async(command:Command)=>{
    setError(null);setResult("");setBusy(true);
    try {
      const receipt=await automationCommand(command);
      const labels:Record<string,string>={approved:"常设授权已生效",revoked:"常设授权已撤销",configured:"调度设置已保存",startup_configured:"Windows 登录启动设置已保存",cancelled:"已取消",blocked:"操作受阻"};
      const startupBlock = receipt.error==="windows_login_startup_low_integrity"
        ? "当前启动链处于低完整性环境。启用登录启动前须由同一 Windows 用户运行可信的普通权限安装。"
        : receipt.error==="windows_login_startup_registry_access_denied"
          ? "Windows 拒绝写入当前用户的登录启动项。请核对该用户的登录启动权限。"
          : null;
      setResult(startupBlock
        ? startupBlock
        :`${labels[receipt.state]??receipt.state}${receipt.error?` · ${receipt.error}`:""}`);
      if(receipt.state==="configured")setDraft(null);
      if(receipt.state==="approved"&&command.operation==="acra_standing_approve_sources")setNewSources([]);
    }catch(fault){setError(normalizeFault(fault));}
    finally{setBusy(false);status.refresh();}
  };
  if(section==='wide')return <AcraWideCandidateIntake onComplete={status.refresh}/>
  if(section==='identity')return <AcraIdentityLookup industries={industries}/>
  return <section className="setting-group" aria-label="ACRA 自动采集设置">
    <h2 className="setting-group__title">{section==='schedule'?'新加坡 · 每日采集计划':'ACRA 常设授权与自动采集'}</h2>
    <ErrorNotice error={error??status.error}/>
    {result&&<p role="status">{result}</p>}
    {current&&<>
      <p>{current.standing?`已授权 ${chips(current.standing.shards)} · 有效至 ${new Date(current.standing.valid_until).toLocaleString("zh-CN")}`:"当前无有效常设执行授权"}</p>
      {section==='all'&&<><fieldset disabled={busy}>
        <legend>授权分片</legend>
        {industryFields(queries,setQueries)}
        <div className="toolbar">{Object.entries(current.rights).map(([shard,right])=><label key={shard}>
          <input type="checkbox" disabled={right!=="active"} checked={selection.includes(shard)}
            onChange={()=>setSelection(values=>values.includes(shard)?values.filter(value=>value!==shard):[...values,shard])}/>
          {shard} · {right==="active"?"权利有效":"未取得数据权利"}
        </label>)}</div>
        <label>每日时段上限 <select className="select" value={slots} onChange={event=>setSlots(Number(event.target.value))}>
          {[1,2,3,4].map(value=><option key={value}>{value}</option>)}
        </select></label>
        <label>授权有效天数 <input type="number" className="input" min={1} max={90} value={validity} onChange={event=>setValidity(Number(event.target.value))}/></label>
        <button className="btn" disabled={!queries.length||!selection.length||selection.some(shard=>current.rights[shard]!=="active")}
          onClick={()=>void run({operation:"acra_standing_approve",shards:selection,slots,validity_days:validity,queries})}>审阅手动与自动采集授权</button>
        {current.standing&&<button className="btn btn--danger" onClick={()=>void run({operation:"acra_standing_revoke"})}>撤销常设授权</button>}
      </fieldset>
      <fieldset disabled={busy}>
        <legend>新增分片数据权利</legend>
        <p>审阅上方选定的行业和字段。新分片仍需逐库核验实际结构。</p>
        <div className="toolbar">{Object.keys(current.rights).map(shard=><label key={shard}>
          <input type="checkbox" checked={newSources.includes(shard)} onChange={()=>setNewSources(values=>
            values.includes(shard)?values.filter(value=>value!==shard):[...values,shard])}/>{shard}
        </label>)}</div>
        <button className="btn" disabled={!queries.length||!newSources.length} onClick={()=>void run({operation:"acra_standing_approve_sources",shards:newSources,queries})}>集中审阅数据权利</button>
      </fieldset>
      {health?.startup_profile==="DEV_LOCAL_NORMAL"&&<AcraIdentityLookup industries={industries}/>}
      {health?.startup_profile==="DEV_LOCAL_NORMAL"&&<AcraWideCandidateIntake onComplete={status.refresh}/>}
      </>}
      {settings&&<fieldset disabled={busy}>
        <legend>每日计划</legend>
        <label><input type="checkbox" checked={!!settings.joint_overture}
          onChange={event=>setDraft({...settings,joint_overture:event.target.checked})}/>联合定时采集 ACRA 与 Overture</label>
        <p>联合模式下，每个时段按原授权采集登记及最多一组地图数据。地图队列仅在主窗口打开时运行。关闭联合计划会一并暂停地图派发，取消勾选并保存单源计划可恢复原独立队列。</p>
        {current.scheduler.settings.joint_overture&&<p role="status">已保存联合计划 · ACRA + Overture · 地图执行记录请在运行日志核对</p>}
        {editable&&editable.shards.length!==settings.shards.length&&
          <p role="status">已排除未授权的分片，请核对本次计划范围。</p>}
        <p>{current.scheduler.settings.enabled?"自动采集已配置启用":"自动采集关闭"} · {current.scheduler.host?"调度宿主运行中":"调度宿主未启动"}</p>
        {schedulerState==="authorization_required"&&<p role="status">当前计划的常设授权已变更或失效。</p>}
        {current.scoped_worker&&<p>ACRA 定向 Worker · {current.scoped_worker==="running"?"任务执行中":current.scoped_worker==="idle"?"空闲，按需启动":"任务租约已过期，等待检查点核验"}</p>}
        {current.scheduler.next_run_at&&current.scheduler.host&&<p>下一次计划 {new Date(current.scheduler.next_run_at).toLocaleString("zh-CN")}</p>}
        <p>当前授权每日最多 {maxSlots} 次。关闭计划后仍可手动采集，已启动的子任务按安全检查点收尾。关机期间无法采集，休眠不保证执行。</p>
        {industryFields(scheduleQueries,values=>setDraft({...settings,query:null,queries:values}))}
        <div className="toolbar">
          {times.map((time,index)=><label key={index}>时段 {index+1} <input className="input" type="time" value={time}
            onChange={event=>{const updated=times.map((value,i)=>i===index?event.target.value:value);setDraft({...settings,local_time:updated[0],local_times:updated});}}/></label>)}
          <button type="button" className="btn" disabled={times.length>=maxSlots}
            onClick={()=>setDraft({...settings,local_times:[...times,""]})}>添加时段</button>
          <button type="button" className="btn" disabled={times.length<=1}
            onClick={()=>setDraft({...settings,local_times:times.slice(0,-1)})}>移除最后时段</button>
          <label>时区 <input className="input" value={settings.timezone} onChange={event=>setDraft({...settings,timezone:event.target.value})}/></label>
          <label>错过计划 <select className="select" value={settings.missed_policy}
            onChange={event=>setDraft({...settings,missed_policy:event.target.value as AcraSchedule["missed_policy"]})}>
            <option value="skip">跳过</option><option value="coalesce">一小时内最多补跑最近一次</option>
          </select></label>
        </div>
        <label><input type="checkbox" checked={settings.background} onChange={event=>setDraft({...settings,background:event.target.checked})}/>
          关闭主窗口后继续后台运行</label>
        <div className="toolbar">{current.standing?.shards.map(shard=><label key={shard}>
          <input type="checkbox" checked={settings.shards.includes(shard)} onChange={()=>setDraft({...settings,
            shards:settings.shards.includes(shard)?settings.shards.filter(value=>value!==shard):[...settings.shards,shard]})}/>{shard}
        </label>)}</div>
        {problem&&<p role="status">{problem}</p>}
        {draft&&<p role="status">计划修改尚未保存，当前仍按已保存的设置运行。</p>}
        <button className="btn" type="button" disabled={!draft} onClick={()=>setDraft(null)}>还原每日计划</button>
        <button className="btn btn--primary" disabled={!!problem}
          onClick={()=>void run({operation:"acra_standing_schedule",enabled:true,joint_overture:!!settings.joint_overture,shards:settings.shards,times,timezone:settings.timezone,missed:settings.missed_policy,background:settings.background,queries:scheduleQueries})}>保存并启用自动采集</button>
        <button className="btn" disabled={!current.scheduler.settings.enabled}
          onClick={()=>void run({operation:"acra_standing_schedule",enabled:false,joint_overture:!!current.scheduler.settings.joint_overture,shards:current.scheduler.settings.shards,
            times:current.scheduler.settings.local_times??[current.scheduler.settings.local_time],timezone:current.scheduler.settings.timezone,
            missed:current.scheduler.settings.missed_policy,queries:current.scheduler.settings.queries??[current.scheduler.settings.query??standardAcraQuery]})}>关闭自动采集</button>
      </fieldset>}
      {section==='all'&&login&&<fieldset disabled={busy}>
        <legend>Windows 登录启动</legend>
        <p>{login==="on"?"已登记":login==="off"?"未登记":login==="conflict"?"检测到现有值与当前安装不一致":"当前安装无法管理此设置"}。Windows 允许登录启动时，用有效的本机 Owner 会话打开同一主窗口。自动采集仍由上方计划和授权控制。</p>
        <button type="button" className="btn" disabled={(login!=="on"&&login!=="off")||
          (login==="off"&&health?.startup_profile!=="DEV_LOCAL_NORMAL")}
          onClick={()=>void run({operation:"windows_login_startup",enabled:login==="off"})}>{login==="on"?"关闭登录启动":"启用登录启动"}</button>
      </fieldset>}
    </>}
  </section>;
}

type WideAttempt={state:string;error?:string;records?:number|null;committed_candidates?:number|null;
  candidate_receipt_id?:string|null;completeness?:string|null};
type WideCampaignStatus={
  state:string;campaign_id?:string;total_shards:number;pending_shards:number|null;
  committed_shards?:number;
  daily_requests:number;used_requests:number;reset_at:string;valid_until?:string;background_enabled?:boolean;
  shards:(WideAttempt&{shard:string;recovery?:WideAttempt;recovery_action?:string|null})[];
};

const wideLabels:Record<string,string>={
  authorization_missing:"待集中审阅",queued:"待执行",running:"采集中",completed:"采集完成",
  previously_committed:"沿用已验收结果",partial:"已处理，部分记录隔离",failed:"失败",
  waiting_budget:"等待 UTC 日额度",request_budget:"额度配置待核对",needs_reconciliation:"待对账",
  revoked:"执行授权已撤销",authorization_expired:"执行授权已到期",completed_with_errors:"已结束，有分片需核对",
  blocked_by_pending_execution:"等待当前采集收尾",source_rights:"数据使用权需核对",
  background_enabled:"已允许当前队列关窗后续跑",background_disabled:"当前队列已关闭关窗续跑",
  blocked:"执行受阻",closed_unresolved:"已保守结束，原结果未知",authorized_not_started:"已审阅，尚未发送",
  recovery_unverified:"补采证据待核验",
};
const recoveryLabels:Record<string,string>={
  inspect_content:"内容筛查待核对",inspect_structure:"字段或记录结构待核对",
  inspect_recovery:"补采结果需核对",inspect_failure:"失败原因待核对",
};

function AcraWideCandidateIntake({onComplete}:{onComplete:()=>void}) {
  const status=useRead<WideCampaignStatus>({operation:"acra_wide_status"},5000);
  const [busy,setBusy]=useState(false);
  const [result,setResult]=useState("");
  const [error,setError]=useState<ApiFault|null>(null);
  const current=status.data;
  const canReview=current?.state==="authorization_missing";
  const canRevoke=!!current?.campaign_id&&!["revoked","completed","completed_with_errors","authorization_expired"].includes(current.state);
  const canConfigureBackground=!!current?.campaign_id&&["queued","running","waiting_budget","needs_reconciliation"].includes(current.state);
  const run=async(command:Extract<Command,{operation:"acra_wide_campaign"|"acra_wide_measurement"}>)=>{
    setBusy(true);setError(null);setResult("");
    try {
      const receipt=await automationCommand(command);
      setResult((wideLabels[receipt.state]??(receipt.state==="cancelled"?"已取消":receipt.state))+
        (receipt.error?" · "+receipt.error:""));
    } catch (fault) {
      setError(normalizeFault(fault));
    } finally {
      setBusy(false);status.refresh();onComplete();
    }
  };
  const campaignAction=(action:Extract<Command,{operation:"acra_wide_campaign"}>["action"])=>
    void run({operation:"acra_wide_campaign",action});
  const canRetry=!!current&&current.daily_requests-current.used_requests>=6&&
    !["running","needs_reconciliation","revoked","authorization_expired"].includes(current.state);
  return <fieldset disabled={busy}>
    <legend>ACRA 分片批量候选采集</legend>
    <p>集中审阅十个行业的主、次登记活动。B 分片沿用已验收回执。其余分片按日额度串行处理。</p>
    <div className="toolbar">
      {canReview&&<button className="btn btn--primary" onClick={()=>campaignAction("review")}>集中审阅并启用分片队列</button>}
      {canRevoke&&<button className="btn btn--danger" onClick={()=>campaignAction("revoke")}>撤销队列执行授权</button>}
      {canConfigureBackground&&<button className="btn" onClick={()=>campaignAction(current.background_enabled?"background_disable":"background_enable")}>
        {current.background_enabled?"关闭关窗续跑":"允许当前队列关窗续跑"}</button>}
      <button className="btn" onClick={status.refresh}>刷新队列</button>
    </div>
    <ErrorNotice error={error??status.error}/>
    {result&&<p role="status">{result}</p>}
    {current&&<p>{wideLabels[current.state]??current.state} · 登记 {current.total_shards} 个分片
      {current.committed_shards!=null&&` · 已有候选回执 ${current.committed_shards}/${current.total_shards}`}
      {current.pending_shards!=null&&` · 待执行 ${current.pending_shards}`}
      {current.daily_requests!=null&&` · UTC 日额度 ${current.used_requests}/${current.daily_requests}`}
      {current.campaign_id&&(current.background_enabled?" · 已允许关窗续跑":" · 主窗口打开时领取任务")}
      {current.state==="waiting_budget"&&` · 恢复时间 ${new Date(current.reset_at).toLocaleString("zh-CN")}`}
    </p>}
    {!!current?.shards.length&&<details><summary>分片执行与候选回执</summary>
      <table><thead><tr><th>分片</th><th>状态</th><th>扫描行数</th><th>候选观察</th><th>来源完整性</th></tr></thead>
        <tbody>{current.shards.map(row=>{
          const attempt=row.recovery??row;
          const action=row.recovery_action;
          const review=()=>void run({operation:"acra_wide_measurement",shard:row.shard});
          return <tr key={row.shard}><td>{row.shard}</td>
            <td>{wideLabels[attempt.state]??attempt.state}{attempt.error&&attempt.error!=="completed"&&` · ${attempt.error}`}
              {row.recovery&&<div>原执行 {wideLabels[row.state]??row.state}</div>}
              {action&&recoveryLabels[action]&&<div>{recoveryLabels[action]}</div>}
              {action==="review_retry"&&<button className="btn" disabled={!canRetry} onClick={review}>审阅新执行</button>}
              {action==="reconcile"&&<button className="btn" disabled={current.state==="running"} onClick={review}>审阅定向对账</button>}
            </td>
            <td>{attempt.records??"—"}</td><td>{attempt.candidate_receipt_id?(attempt.committed_candidates??"已提交"):"—"}</td>
            <td>{attempt.completeness==="UNKNOWN"?"未知":attempt.completeness??"—"}</td></tr>;
        })}</tbody>
      </table>
    </details>}
  </fieldset>;
}

function AcraIdentityLookup({industries}:{industries:{code:string;category:string}[]}) {
  const [method,setMethod]=useState<"uen"|"legal_name">("uen");
  const [identity,setIdentity]=useState("");
  const [query,setQuery]=useState<IndustryQuery>({code:"43904",side:"primary"});
  const [operation,setOperation]=useState(()=>crypto.randomUUID());
  const [busy,setBusy]=useState(false);
  const [result,setResult]=useState("");
  const [error,setError]=useState<ApiFault|null>(null);
  const normalized=method==="uen"?identity.trim().toUpperCase():identity.trim();
  const allowed=method==="uen"?/^[0-9A-Z]{9,10}$/.test(normalized):normalized.length>0;
  const reset=()=>{setOperation(crypto.randomUUID());setResult("");setError(null);};
  const lookup=async()=>{
    setBusy(true);setError(null);
    try {
      const receipt=await automationCommand({operation:"acra_identity_lookup",...query,[method]:normalized},operation);
      const labels:Record<string,string>={completed:"核验完成",blocked:"核验受阻",cancelled:"已取消",failed:"核验未通过",
        needs_reconciliation:"待对账",authorized_not_started:"已审阅，尚未发送"};
      const requests=receipt.requests==null?"":` · ${receipt.requests} 次预留`;
      const rows=receipt.records==null?"":` · ${receipt.records} 条登记观察`;
      setResult(`${labels[receipt.state]??receipt.state}${requests}${rows}${receipt.error?` · ${receipt.error}`:""}`);
    } catch(error) {setError(normalizeFault(error));}
    finally {setBusy(false);}
  };
  return <fieldset disabled={busy}>
    <legend>ACRA P 分片精确身份核验</legend>
    <div className="toolbar">
      <label>核验方式 <select className="select" value={method} onChange={event=>{
        setMethod(event.target.value as typeof method);setIdentity("");reset();}}>
        <option value="uen">UEN</option><option value="legal_name">精确登记名称</option>
      </select></label>
      <label>{method==="uen"?"UEN":"精确登记名称"} <input className="input" autoComplete="off"
        maxLength={method==="uen"?10:500} value={identity} onChange={event=>{setIdentity(event.target.value);reset();}}/></label>
      <label>目标行业 <select className="select" value={query.code} onChange={event=>{setQuery({...query,code:event.target.value});reset();}}>
        {industries.map(industry=><option key={industry.code} value={industry.code}>{industry.code} · {industry.category}</option>)}
      </select></label>
      <label>登记字段 <select className="select" value={query.side} onChange={event=>{
        setQuery({...query,side:event.target.value as IndustryQuery["side"]});reset();}}>
        <option value="primary">主要行业</option><option value="secondary">次要行业</option>
      </select></label>
    </div>
    <button className="btn" disabled={!allowed||!industries.some(item=>item.code===query.code)} onClick={()=>void lookup()}>
      {result?"读取本次核验状态":"审阅并核验"}
    </button>
    <ErrorNotice error={error}/>
    {result&&<p role="status">{result}</p>}
  </fieldset>;
}
