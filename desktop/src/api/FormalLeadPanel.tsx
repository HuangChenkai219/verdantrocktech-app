import {useSearchParams} from 'react-router-dom';
import {useEffect,useState} from 'react';
import {Link} from 'react-router-dom';
import {api, fault, normalizeFault} from './client';
import {ErrorNotice, useConnection, useRead} from './connection';
import type {ApiFault, Envelope, FormalFollowup, FormalFollowupPage, FormalLeadAdmission, FormalLeadCompletionPlan, FormalLeadDto, FormalProfileDestinationEvidence,
  FollowUpOutcome, FollowUpPriority, FollowUpStage, RequiredCompanyField} from './contracts';
import {LeadCustomerPanel} from './LeadCustomerPanel';

type Receipt = {id:string; enterprise_id:string; operation_id:string; status:'committed'; revision:string};
const labels: Record<string,string> = {
  source_not_available:'当前来源证据不可用', identity_conflict:'企业身份存在冲突',
  identity_unconfirmed:'企业身份仍需复核', commercial_evidence_missing:'缺少足够的商业相关证据',
  lead_destination_rights_required:'正式线索用途尚未获准', crm_destination_rights_required:'CRM 用途尚未获准',
  independent_business_evidence_required:'缺少已核实且获准使用的经营场所证据',
  required_company_fields_missing:'缺少可用于正式线索的企业字段证据',
  company_field_evidence_conflict:'企业字段证据存在冲突，需先复核',
};
const companyFieldLabels: Record<RequiredCompanyField, string> = {
  name: '公司名称', address: '注明类型的公司地址', company_type: '公司业务类型', business_contact: '公开业务联系方式',
};
const websiteFieldLabels: Record<string, string> = {
  company_name: '公司名称', industry_category: '业务类别', business_role: '业务角色', phone: '公司电话', email: '业务邮箱',
};
const planningProviderLabels: Record<string, string> = {sg_acra:'ACRA 登记', osm:'OpenStreetMap', overture:'Overture Maps'};
const planningBlockLabels: Record<string, string> = {
  source_scope_not_enabled: '当前范围未开放', terms_review_required: '待审来源条款',
  new_execution_authorization_required: '待审执行授权', derivative_rights_review_required: '待审派生用途',
  batch_request_limit: '预览请求预算为零', no_existing_registry_candidates: '无当前登记候选',
  registry_rights_denied: '登记用途未授权',
};

type ProfileReviewScope = 'lead'|'lead_crm'|'revoke';
type ProfileReviewRequest = {
  operation:'formal_profile_destination'; operation_id:string; scope:ProfileReviewScope;
  evidence:{enterprise_id:string; evidence_id:string; evidence_revision:string; expires_at:string;
    review_reference:string; address_type:FormalProfileDestinationEvidence['address_type']};
};

function ProfileDestinationReviewForm({enterpriseId, options, onSaved}: {
  enterpriseId:string; options:FormalProfileDestinationEvidence[]; onSaved:()=>void;
}) {
  const [selected, setSelected] = useState('');
  const [kind, setKind] = useState<FormalProfileDestinationEvidence['address_type']>(null);
  const [scope, setScope] = useState<ProfileReviewScope>('lead');
  const [basis, setBasis] = useState('');
  const [pending, setPending] = useState<ProfileReviewRequest|null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiFault|null>(null);
  const field = options.find(item => item.evidence_id === selected);
  const needsType = field?.field === 'address' && field.address_type === null;

  async function submit() {
    if (busy || !window.__TAURI_INTERNALS__) return;
    if (!pending && (!field || !basis.trim() || (needsType && !kind))) return;
    const request:ProfileReviewRequest = pending ?? {operation:'formal_profile_destination',
      operation_id:crypto.randomUUID(), scope, evidence:{enterprise_id:enterpriseId,
      evidence_id:field!.evidence_id,evidence_revision:field!.evidence_revision,expires_at:field!.expires_at,
      review_reference:basis.trim(),address_type:field!.address_type ?? kind}};
    setPending(request);
    setBusy(true);
    setError(null);
    try {
      const envelope = await window.__TAURI_INTERNALS__.invoke('api_workspace',{
        request:{...request, receipt_only:pending !== null},
      }) as Envelope<{
        state:string; operation_id?:string; revision_id?:string; error?:string;
      }>;
      if (envelope?.api_version !== 'lead-http.v1') throw fault('profile_review_receipt_unknown');
      const result = envelope.data;
      if (result?.state === 'blocked') {
        setPending(null);
        setError(fault(result.error || 'profile_destination_review_unavailable'));
        onSaved();
        return;
      }
      if (result?.state === 'cancelled') {
        setPending(null);
        return;
      }
      if (result?.state === 'not_found' && result.operation_id === request.operation_id && pending) {
        setPending(null);
        setError(fault('profile_review_not_committed'));
        onSaved();
        return;
      }
      if (result?.state !== (request.scope === 'revoke' ? 'revoked' : 'approved')
          || result.operation_id !== request.operation_id || typeof result.revision_id !== 'string') {
        throw fault('profile_review_receipt_unknown');
      }
      setPending(null);
      setBasis('');
      onSaved();
    } catch (problem) {
      const failure = normalizeFault(problem);
      if ([401,403,422].includes(failure.status)) setPending(null);
      setError(failure);
    } finally {
      setBusy(false);
    }
  }

  return <form onSubmit={event => { event.preventDefault(); void submit(); }}>
    <ErrorNotice error={error}/>
    <fieldset disabled={busy || !!pending}>
      <legend>企业字段用途复核</legend>
      <label>已有证据<select className="select" value={selected} onChange={event => {
        setSelected(event.target.value); setKind(null); setScope('lead');
      }}>
        <option value="">选择字段</option>
        {options.map(item => <option key={item.evidence_id} value={item.evidence_id}>
          {companyFieldLabels[item.field]} · {item.provider} · {item.evidence_id.slice(0,8)}
          {item.approved ? ' · 已审' : ' · 待审'}
        </option>)}
      </select></label>
      {field && <>
        <p>最迟有效至 <time dateTime={field.expires_at}>{new Date(field.expires_at).toLocaleString('zh-CN')}</time></p>
        {needsType && <label>地址类型<select className="select" required value={kind ?? ''} onChange={event =>
          setKind((event.target.value || null) as FormalProfileDestinationEvidence['address_type'])}>
          <option value="">选择原文明确支持的类型</option>
          {(['office_address','operating_place','production_facility'] as const).map(type =>
            <option key={type} value={type}>{addressTypeLabels[type]}</option>)}
        </select></label>}
        <label>用途<select className="select" value={scope} onChange={event => setScope(event.target.value as ProfileReviewScope)}>
          <option value="lead">正式线索内部使用</option>
          {field.crm_allowed && <option value="lead_crm">正式线索与 CRM 内部保存</option>}
          {field.approved && <option value="revoke">撤销该字段的业务用途</option>}
        </select></label>
        <label>许可依据<input className="input" required maxLength={200} value={basis} onChange={event => setBasis(event.target.value)}/></label>
      </>}
    </fieldset>
    {pending ? <button className="btn" type="submit" disabled={busy}>核对复核回执</button>
      : <button className="btn" type="submit" disabled={busy || !field || !basis.trim() || (needsType && !kind)}>
        打开 Windows 复核
      </button>}
  </form>;
}

function FormalCompletionPanel({enterpriseId, regions, onAdmissionUpdated}: {
  enterpriseId:string; regions:NonNullable<FormalLeadAdmission['completion_regions']>; onAdmissionUpdated:()=>void;
}) {
  const [region, setRegion] = useState('');
  const [industry, setIndustry] = useState('');
  const [submitted, setSubmitted] = useState<{region:string;industry:string}|null>(null);
  const industries = regions.find(option => option.key === region)?.industries ?? [];
  const selectionValid = industries.includes(industry);
  const active = selectionValid && submitted?.region === region && submitted.industry === industry;
  const result = useRead<FormalLeadCompletionPlan>(active
    ? {operation:'formal_lead_completion_plan', id:enterpriseId, region, industry} : null);
  const plan = active && result.data?.enterprise_id === enterpriseId && result.data.region === region
    && result.data.industry === industry ? result.data : null;

  return <details>
    <summary>补证预览</summary>
    <form onSubmit={event => {
      event.preventDefault();
      if (!selectionValid) return;
      if (active) result.refresh();
      else setSubmitted({region, industry});
    }}>
      <label>已配置地区<select className="select" value={region} onChange={event => {
        setRegion(event.target.value); setIndustry(''); setSubmitted(null);
      }}>
        <option value="">选择地区</option>
        {regions.map(option => <option key={option.key} value={option.key}>{option.key}</option>)}
      </select></label>
      <label>已配置行业<select className="select" value={industry} disabled={!region} onChange={event => {
        setIndustry(event.target.value); setSubmitted(null);
      }}>
        <option value="">选择行业</option>
        {industries.map(option => <option key={option} value={option}>{option}</option>)}
      </select></label>
      <button type="submit" className="btn" disabled={!selectionValid || (active && result.loading)}>查看缺项与来源</button>
    </form>
    <ErrorNotice error={active ? result.error : null}/>
    {active && result.loading && <p role="status">正在读取补证计划…</p>}
    {plan && <div aria-live="polite">
      {plan.evidence_conflict ? <p>证据存在冲突。请先复核，当前无补采建议。</p> : <>
        <p>待补证据：{plan.missing_required_fields.map(field => companyFieldLabels[field]).join('、') || '无'}</p>
        {plan.destination_review_required.length > 0 && <p>已有字段待审用途：{plan.destination_review_required.map(field => companyFieldLabels[field]).join('、')}</p>}
        {!!plan.attribution_review_required?.length && <p>已有地图地址候选。请先核对企业归属和地址类型。</p>}
        {plan.plan?.tasks.length ? <ul>{plan.plan.tasks.map(task => <li key={task.provider}>
          {planningProviderLabels[task.provider] || task.provider}
          {task.blocked_reasons.length > 0 && ` · ${task.blocked_reasons.map(code => planningBlockLabels[code] || code).join('、')}`}
        </li>)}</ul> : null}
        {plan.website_fields_for_review.length > 0 && <p>官网字段待审：{plan.website_fields_for_review.map(field => websiteFieldLabels[field] || field).join('、')}</p>}
      </>}
      <p>外部请求 {plan.actual_requests} 次。</p>
      {!plan.evidence_conflict && !!plan.destination_evidence?.length &&
        <ProfileDestinationReviewForm enterpriseId={enterpriseId} options={plan.destination_evidence} onSaved={()=>{
          result.refresh(); onAdmissionUpdated();
        }}/>}
    </div>}
  </details>;
}

function verify(value: unknown, enterpriseId: string, operation: string): Receipt {
  const data=(value as Envelope<Receipt>)?.data;
  if ((value as Envelope<Receipt>)?.api_version!=='lead-http.v1' || data?.enterprise_id!==enterpriseId
      || data?.operation_id!==operation || data?.status!=='committed' || typeof data?.id!=='string') {
    throw fault('formal_admission_result_unknown');
  }
  return data;
}

export function FormalAdmissionPanel({enterpriseId}:{enterpriseId:string}) {
  const {session}=useConnection();
  const preview=useRead<FormalLeadAdmission>(session ? {operation:'formal_lead_admission',id:enterpriseId} : null);
  const storageKey=`formal-admission:${session?.employee_id}:${enterpriseId}`;
  const [pending,setPending]=useState<string|null>(()=>localStorage.getItem(storageKey));
  const [receipt,setReceipt]=useState<Receipt|null>(null);
  const [error,setError]=useState<ApiFault|null>(null);
  const [busy,setBusy]=useState(false);
  const [confirmed,setConfirmed]=useState(false);
  const missingFields = preview.data?.missing_required_fields ?? [];

  function finish(data:Receipt) {
    localStorage.removeItem(storageKey);
    setReceipt(data);setPending(null);setConfirmed(false);
  }

  async function admit() {
    if (!window.__TAURI_INTERNALS__ || pending || !session || !confirmed || !preview.data?.eligible
        || typeof preview.data.revision!=='string' || !/^[a-f0-9]{64}$/.test(preview.data.revision)) return;
    setError(null);setBusy(true);
    const operation=crypto.randomUUID();
    try {
      localStorage.setItem(storageKey,operation);
      setPending(operation);
      const result=await window.__TAURI_INTERNALS__.invoke('api_review',{request:{operation:'formal_lead_admit',
        id:enterpriseId,operation_id:operation,expected_revision:preview.data.revision,confirmed:true}});
      finish(verify(result,enterpriseId,operation));
    } catch (problem) {
      const failure=normalizeFault(problem);
      if ([401,403,409,422,428].includes(failure.status)) {
        localStorage.removeItem(storageKey);setPending(null);setConfirmed(false);preview.refresh();
      }
      setError(failure);
    } finally {setBusy(false);}
  }

  async function queryReceipt() {
    if (!pending) return;
    setError(null);setBusy(true);
    try {finish(verify(await api.read<Receipt>({operation:'formal_lead_operation',id:pending}),enterpriseId,pending));}
    catch (problem) {setError(normalizeFault(problem));}
    finally {setBusy(false);}
  }

  return <section className="card fusion-score" aria-label="正式线索准入">
    <h3>正式线索准入</h3>
    <ErrorNotice error={error||preview.error}/>
    {preview.data?.blocked_reason && <p>{labels[preview.data.blocked_reason]||'尚未满足准入条件'}</p>}
    {missingFields.length > 0 && <p>待补证据：{missingFields.map(field => companyFieldLabels[field]).join('、')}</p>}
    {session?.role === 'admin' && !!preview.data?.completion_regions?.length &&
      <FormalCompletionPanel enterpriseId={enterpriseId} regions={preview.data.completion_regions} onAdmissionUpdated={preview.refresh}/>}
    {receipt && <p role="status">已提交。<Link className="link" to="/leads/database?scope=formal">查看正式线索</Link></p>}
    {pending && <><p>有待确认的准入操作，请先查询回执。</p><button className="btn" disabled={busy} onClick={()=>void queryReceipt()}>查询准入回执</button></>}
    {preview.data?.eligible && !pending && !receipt && <>
      <label><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/>确认将获准企业字段纳入正式线索</label>
      <button className="btn btn--primary" disabled={!confirmed||busy} onClick={()=>void admit()}>纳入正式线索</button>
    </>}
  </section>;
}

const stages:Record<FollowUpStage,string>={new:'待跟进',contacted:'已联系',qualifying:'跟进核实',waiting:'等待回复',closed:'结束跟进'};
const priorities:Record<FollowUpPriority,string>={low:'低',normal:'普通',high:'高'};
const outcomes:Record<FollowUpOutcome,string>={internal_review:'内部复核',contact_made:'已取得联系',no_reply:'暂未回复',
  meeting:'已安排会谈',qualified:'商业条件已核实',closed:'已结束跟进'};
type FollowupReceipt={id:string;lead_id:string;operation_id:string;status:'committed';recorded_at:string};

function FormalFollowupEditor({leadId,onChanged}:{leadId:string;onChanged:()=>void}) {
  const {session}=useConnection();
  const storageKey=`formal-followup:${session?.employee_id}:${leadId}`;
  const [offset,setOffset]=useState(0);
  const history=useRead<FormalFollowupPage>({operation:'formal_followups',id:leadId,offset,limit:10});
  const [draft,setDraft]=useState<Partial<FormalFollowup>>({});
  const [pending,setPending]=useState<string|null>(()=>localStorage.getItem(storageKey));
  const [error,setError]=useState<ApiFault|null>(null);
  const [busy,setBusy]=useState(false);
  const stage=draft.stage??history.data?.stage??'new';
  const priority=draft.priority??history.data?.priority??'normal';
  const due=draft.next_followup_on===undefined?history.data?.next_followup_on??null:draft.next_followup_on;

  function finish(result:unknown, operation:string) {
    const envelope=result as Envelope<FollowupReceipt>;
    const data=envelope?.data;
    if(envelope?.api_version!=='lead-http.v1'||data?.lead_id!==leadId||data.operation_id!==operation
      ||data.status!=='committed'||typeof data.id!=='string'||typeof data.recorded_at!=='string') {
      throw fault('formal_followup_result_unknown');
    }
    localStorage.removeItem(storageKey);
    setPending(null);setDraft({});setOffset(0);history.refresh();onChanged();
  }

  async function submit() {
    if(!window.__TAURI_INTERNALS__||busy||pending||!history.data?.writable||!draft.outcome) return;
    const operation=crypto.randomUUID();
    setBusy(true);setError(null);
    try {
      localStorage.setItem(storageKey,operation);
      setPending(operation);
      const result=await window.__TAURI_INTERNALS__.invoke('api_review',{request:{operation:'formal_followup_record',
        id:leadId,operation_id:operation,expected_revision:history.data.revision,stage,priority,
        outcome:draft.outcome,next_followup_on:due}});
      finish(result,operation);
    } catch (problem) {
      const failure=normalizeFault(problem);
      if([401,403,409,422,428].includes(failure.status) && failure.code!=='operation_conflict') {
        localStorage.removeItem(storageKey);setPending(null);history.refresh();
      }
      setError(failure);
    } finally {setBusy(false);}
  }

  async function queryReceipt() {
    if(!pending||busy) return;
    setBusy(true);setError(null);
    try {finish(await api.read<FollowupReceipt>({operation:'formal_followup_operation',id:pending}),pending);}
    catch(problem){setError(normalizeFault(problem));}
    finally {setBusy(false);}
  }

  return <section aria-label="正式线索跟进">
    <ErrorNotice error={error||history.error}/>
    {history.loading&&<p role="status">正在读取跟进记录…</p>}
    {pending&&<button className="btn" type="button" disabled={busy} onClick={()=>void queryReceipt()}>查询跟进回执</button>}
    {history.data?.writable&&!pending&&<form onSubmit={event=>{event.preventDefault();void submit();}}>
      <div className="toolbar">
        <label>跟进状态<select value={stage} onChange={event=>setDraft({...draft,stage:event.target.value as FollowUpStage})}>
          {Object.entries(stages).map(([key,label])=><option key={key} value={key}>{label}</option>)}
        </select></label>
        <label>优先级<select value={priority} onChange={event=>setDraft({...draft,priority:event.target.value as FollowUpPriority})}>
          {Object.entries(priorities).map(([key,label])=><option key={key} value={key}>{label}</option>)}
        </select></label>
        <label>跟进结果<select required value={draft.outcome??''} onChange={event=>setDraft({...draft,outcome:(event.target.value||undefined) as FollowUpOutcome|undefined})}>
          <option value="">选择结果</option>
          {Object.entries(outcomes).map(([key,label])=><option key={key} value={key}>{label}</option>)}
        </select></label>
        <label>下次跟进<input type="date" className="input" value={due??''} onChange={event=>setDraft({...draft,next_followup_on:event.target.value||null})}/></label>
        <button className="btn btn--primary" type="submit" disabled={busy||!draft.outcome}>保存跟进记录</button>
      </div>
    </form>}
    {history.data&&<>{history.data.items.length===0?<p>暂无跟进记录。</p>:<ul>
      {history.data.items.map(item=><li key={item.id}><time>{new Date(item.recorded_at).toLocaleString('zh-CN')}</time>
        {' · '}{outcomes[item.outcome]}{' · '}{stages[item.stage]}{' · 优先级'}{priorities[item.priority]}
        {item.next_followup_on&&` · 下次跟进 ${item.next_followup_on}`}</li>)}
    </ul>}
    {(offset>0||history.data.next_offset!==null)&&<div className="toolbar">
      <button className="btn" type="button" disabled={!offset} onClick={()=>setOffset(Math.max(0,offset-10))}>上一页跟进</button>
      <button className="btn" type="button" disabled={history.data.next_offset===null} onClick={()=>setOffset(history.data!.next_offset!)}>下一页跟进</button>
    </div>}</>}
  </section>;
}

export function FormalFollowupDetails({leadId,onChanged}:{leadId:string;onChanged:()=>void}) {
  const [open,setOpen]=useState(false);
  return <details onToggle={event=>setOpen(event.currentTarget.open)}>
    <summary>跟进与历史</summary>
    {open&&<FormalFollowupEditor leadId={leadId} onChanged={onChanged}/>}
  </details>;
}

const addressTypeLabels = {registered_address:'注册地址', office_address:'办公地址',
  operating_place:'经营地址', production_facility:'工厂地址'};

function FormalProfileDetails({leadId,canLink}:{leadId:string;canLink:boolean}) {
  const [open, setOpen] = useState(false);
  const detail = useRead<FormalLeadDto>(open ? {operation:'formal_lead',id:leadId} : null);
  return <details onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>企业资料与证据</summary>
    {open && <>
      <ErrorNotice error={detail.error}/>
      {detail.loading && <p role="status">正在核对字段用途…</p>}
      {detail.data?.id === leadId && <>
        {detail.data.profile_fields?.length ? <dl className="kv">
          {detail.data.profile_fields.map(field => <div key={field.destination_review_id} style={{display:'contents'}}>
            <dt>{field.address_type ? addressTypeLabels[field.address_type] : companyFieldLabels[field.field]}</dt>
            <dd>{field.value}<br/><small>{field.source_url} · 观察于 {new Date(field.observed_at).toLocaleDateString('zh-CN')}</small></dd>
          </div>)}
        </dl> : <p>当前没有可用于正式线索的字段证据。</p>}
        {canLink&&<LeadCustomerPanel leadId={leadId}/>}
      </>}
    </>}
  </details>;
}

type Page={items:FormalLeadDto[];next_offset:number|null;total:number|null;partial:boolean;export_blocked_reason?:'export_denied'};

type BatchAdmissionPreview={revision:string;assessed:number;eligible:number;existing:number;blocked:Record<string,number>;writable:boolean};
type BatchAdmissionReceipt={action:string;operation_id:string;admitted:number;status:string};

function FormalBatchAdmission({ownerId,onChanged}:{ownerId:string;onChanged:()=>void}) {
  const storageKey=`formal-batch-admission:${ownerId}`;
  const [pending,setPending]=useState(()=>localStorage.getItem(storageKey));
  const [error,setError]=useState<ApiFault|null>(null);
  const [busy,setBusy]=useState(false);
  const [admitted,setAdmitted]=useState<number|null>(null);
  const preview=useRead<BatchAdmissionPreview>({operation:'formal_batch_admission'});
  const data=preview.data;

  function finish(result:unknown, operation:string) {
    const envelope=result as Envelope<BatchAdmissionReceipt>;
    const receipt=envelope?.data;
    if(envelope?.api_version!=='lead-http.v1'||receipt?.action!=='formal_lead_batch_admitted'
      ||receipt.operation_id!==operation||receipt.status!=='committed'||!Number.isSafeInteger(receipt.admitted)||receipt.admitted<1) {
      throw fault('formal_batch_admission_result_unknown');
    }
    localStorage.removeItem(storageKey);
    setPending(null);setAdmitted(receipt.admitted);preview.refresh();onChanged();
  }

  async function submit() {
    if(!window.__TAURI_INTERNALS__||!data?.writable||data.eligible<1||busy||pending) return;
    const operation=crypto.randomUUID();
    setBusy(true);setError(null);setAdmitted(null);
    try {
      localStorage.setItem(storageKey,operation);
      setPending(operation);
      const result=await window.__TAURI_INTERNALS__.invoke('api_review',{request:{operation:'formal_batch_admit',
        operation_id:operation,expected_revision:data.revision,confirmed:true}});
      finish(result,operation);
    } catch(problem) {
      const failure=normalizeFault(problem);
      if([401,403,409,422,428].includes(failure.status)&&failure.code!=='operation_conflict') {
        localStorage.removeItem(storageKey);setPending(null);preview.refresh();
      }
      setError(failure);
    } finally {setBusy(false);}
  }

  async function recover() {
    if(!pending||busy) return;
    setBusy(true);setError(null);
    try {finish(await api.read<BatchAdmissionReceipt>({operation:'formal_batch_admission_operation',id:pending}),pending);}
    catch(problem) {setError(normalizeFault(problem));}
    finally {setBusy(false);}
  }

  return <section aria-label="批量准入">
    <ErrorNotice error={error||preview.error}/>
    {preview.loading&&<p role="status">正在核验候选及业务去向权限…</p>}
    {data&&<><p>核验 {data.assessed} 家 · 符合条件 {data.eligible} 家 · 已有线索 {data.existing} 家</p>
      {Object.entries(data.blocked).map(([reason,count])=><p key={reason}>{labels[reason]||'候选需要复核'} · {count} 家</p>)}
      {data.writable&&data.eligible>0&&!pending&&<button type="button" className="btn btn--primary"
        disabled={busy||preview.loading} onClick={()=>void submit()}>确认准入 {data.eligible} 家企业</button>}
    </>}
    {admitted!==null&&<p role="status">已新增 {admitted} 条正式线索。</p>}
    {pending&&<button type="button" className="btn" disabled={busy} onClick={()=>void recover()}>查询批量准入回执</button>}
  </section>;
}

export function FormalLeadPanel({routeFilters=false}:{routeFilters?:boolean} = {}) {
  const [params,setParams]=useSearchParams();
  const {session}=useConnection();
  const [text,setText]=useState('');
  const [query,setQuery]=useState('');
  const [localStage,setLocalStage]=useState<FollowUpStage|''>('');
  const fromRoute=params.get('stage')||'';
  const stage=routeFilters?(Object.prototype.hasOwnProperty.call(stages,fromRoute)?fromRoute as FollowUpStage:''):localStage;
  function setStage(value:FollowUpStage|''){
    if(!routeFilters){setLocalStage(value);return;}
    const next=new URLSearchParams(params);
    if(value)next.set('stage',value);else next.delete('stage');
    setParams(next);
  }
  useEffect(()=>setOffset(0),[stage]);
  const [priority,setPriority]=useState<FollowUpPriority|''>('');
  const [sort,setSort]=useState<'newest'|'priority'>('newest');
  const [offset,setOffset]=useState(0);
  const [admissionOpen,setAdmissionOpen]=useState(false);
  const [savedAt,setSavedAt]=useState<Date|null>(null);
  const page=useRead<Page>(session?.countries.includes('SG')?{operation:'formal_leads',country_code:'SG',offset,limit:30,
    text:query,stage:stage||undefined,priority:priority||undefined,sort}:null,45000);
  return <section className="card" aria-label="正式线索">
    <h2>正式线索</h2>
    {savedAt&&<p role="status">已保存跟进记录。{savedAt.toLocaleTimeString('zh-CN')}</p>}
    <form className="toolbar" onSubmit={e=>{e.preventDefault();setQuery(text.trim());setOffset(0);}}>
      <input className="input" aria-label="正式线索企业名称" value={text} maxLength={200} onChange={e=>setText(e.target.value)}/>
      <label>跟进状态筛选<select value={stage} onChange={event=>{setStage(event.target.value as FollowUpStage|'');setOffset(0);}}>
        <option value="">全部跟进状态</option>{Object.entries(stages).map(([key,label])=><option key={key} value={key}>{label}</option>)}
      </select></label>
      <label>优先级筛选<select value={priority} onChange={event=>{setPriority(event.target.value as FollowUpPriority|'');setOffset(0);}}>
        <option value="">全部优先级</option>{Object.entries(priorities).map(([key,label])=><option key={key} value={key}>{label}</option>)}
      </select></label>
      <label>正式线索排序<select value={sort} onChange={event=>{setSort(event.target.value as 'newest'|'priority');setOffset(0);}}>
        <option value="newest">最近准入</option><option value="priority">优先级</option>
      </select></label>
      <button className="btn" type="submit">搜索正式线索</button>
      <button className="btn" type="button" onClick={()=>{setText('');setQuery('');setStage('');setPriority('');setSort('newest');setOffset(0);}}>清空筛选</button>
      <button className="btn" type="button" onClick={page.refresh}>刷新</button>
    </form>
    <ErrorNotice error={page.error}/>
    {session?.role==='admin'&&session.countries.includes('SG')&&<details onToggle={event=>setAdmissionOpen(event.currentTarget.open)}>
      <summary>批量准入正式线索</summary>
      {admissionOpen&&<FormalBatchAdmission key={session.employee_id} ownerId={session.employee_id} onChanged={page.refresh}/>}
    </details>}
    {page.data?.export_blocked_reason==='export_denied' && <p>正式线索的 CSV 导出尚未获准。</p>}
    {page.loading && <p role="status">正在读取正式线索…</p>}
    {page.data?.partial && <p role="status">搜索、筛选或排序仅覆盖最近 1,000 条正式线索。</p>}
    {page.data?.items.length===0 && <p>当前没有符合条件的正式线索。</p>}
    <ul className="fusion-detail__locations">{page.data?.items.map(row=><li key={row.id}>
      <strong>{row.name||'资料需要重新核验'}</strong><p>新加坡 · {row.state==='converted'?'已转为客户':row.state==='prospect'?'待开发':'待重新核验'}</p>
      <time>{new Date(row.admitted_at).toLocaleDateString('zh-CN')}</time>
      {row.follow_up_stage&&row.follow_up_priority&&<p>{stages[row.follow_up_stage]} · 优先级{priorities[row.follow_up_priority]}</p>}
      {!row.complete_profile_admission&&<p>历史准入 · 尚未按四字段标准核验</p>}
      {(row.complete_profile_admission||row.crm_eligible)&&<FormalProfileDetails leadId={row.id} canLink={!!row.crm_eligible}/>}
      {row.state!=='needs_recheck'&&session?.role==='admin'&&<FormalFollowupDetails leadId={row.id} onChanged={()=>{setSavedAt(new Date());page.refresh();}}/>}
      {!row.crm_eligible&&<p>当前资料没有适用的客户库写入权。</p>}
    </li>)}</ul>
    <div className="toolbar">
      {page.data&&<span>第 {Math.floor(offset/30)+1} 页 · 本页 {page.data.items.length} 家{page.data.total!=null&&` · 共 ${page.data.total} 家`}</span>}
      <button className="btn" disabled={!offset} onClick={()=>setOffset(Math.max(0,offset-30))}>上一页</button>
      <button className="btn" disabled={page.data?.next_offset==null} onClick={()=>setOffset(page.data!.next_offset!)}>下一页</button></div>
  </section>;
}
