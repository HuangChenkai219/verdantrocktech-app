import {usePageActivity} from '../layouts/page-activity'
import {useEffect,useRef,useState} from 'react';
import {Modal} from '../components/ui/Modal';
import {Tag} from '../components/ui/Tag';
import {Table} from '../components/ui/Table';
import {ErrorNotice,useConnection,useRead} from './connection';
import {normalizeFault} from './client';
import type {ApiFault} from './contracts';
import {pendingStorage} from './pending-storage';
import {OWNER_ACTIONS,STANDING_LABELS,standingAction,prepareStandingAction,OwnerFlow,ownerApi,ownerStatus,ownerMaterials,ownerPolicyCurrent,prepareOwnerAction,type StandingGrant,type OwnerAction,type OwnerActionInput,type OwnerMaterials,type OwnerStatus} from './owner';
import {StandingGrantPanel} from './StandingGrantPanel';

const labels:Record<OwnerAction,string>={...STANDING_LABELS,enroll:'登记本机 Owner',reauth:'重新验证 Windows 身份',activate_policy:'激活治理政策',migrate:'创建迁移 Subject',source_review:'记录来源审核决定',seal:'记录封存批准',execute_seal:'执行已批准封存',worker_execution:'记录 Worker 批准',execute_worker:'执行已批准 Worker',revoke:'撤销政策或决定'};
const descriptions:Record<(typeof OWNER_ACTIONS)[number],string>={enroll:'在 Windows 原生凭据窗口输入当前登录账户密码，验证后登记唯一 Owner。PIN 不适用于此窗口；页面不接收凭据。',reauth:'使用 Windows 原生凭据窗口重新验证当前登录账户，取得短期 Owner 会话。',activate_policy:'绑定当前政策文件与代码摘要；激活政策不会自动批准业务动作。',migrate:'引用原 Subject 摘要创建新 Subject，保留原待审记录与历史决定。',source_review:'人工核对文件来源、版本、许可与使用范围，仅记录本次来源审核决定。',seal:'记录当前 Subject 的封存批准；正式封存仍需单独执行。',execute_seal:'使用当前 Subject 对应的有效决定执行正式封存，并查询业务回执。',worker_execution:'记录限定范围及期限的 Worker 批准；此步骤不会启动 Worker。',execute_worker:'通过原发布、权限与 Worker 门禁执行当前已批准任务；以具体业务回执为准。',revoke:'撤销所选政策或决定；被撤销的授权不得继续用于执行。'};
const emptyInput:OwnerActionInput={reason:'',valid_until:'',display_name:'',manual_source_review:false,lawful_use_confirmed:false,external_requirement:'',target_id:''};
const preStyle={whiteSpace:'pre-wrap',overflowWrap:'anywhere',maxHeight:360,overflow:'auto'} as const;
const json=(value:unknown)=>JSON.stringify(value,null,2)??'未提供';
const text=(value:unknown)=>typeof value==='string'?value:'未提供';
function OwnerError({error}:{error:ApiFault|null}){
 const descriptions:Record<string,string>={owner_storage_unavailable:'无法可靠保存原操作标记，相关写入已关闭。',owner_result_unknown:'本次结果不确定，请保留原操作 ID 并查询回执。',owner_not_dispatched:'原生宿主确认本次业务动作尚未投递；请处理下列原因后重新核对。',owner_cancelled:'已在原生窗口取消，本次业务动作尚未投递。',owner_credential_prompt_failed:'Windows 凭据窗口未能打开；请记录下方阶段和 Win32 错误码，本次没有登记。',owner_credential_unpack_failed:'Windows 返回的凭据结构无法解析，本次没有登记。',owner_windows_password_invalid:'Windows 账户密码验证失败；请使用当前账户密码，不要输入 PIN。',owner_credential_validation_failed:'Windows 账户验证失败；请记录下方 Win32 错误码，本次没有登记。',owner_verification_unavailable:'Windows 身份验证线程不可用；请保留请求关联 ID 供诊断。',owner_identity_unavailable:'无法读取当前 Windows 登录身份，登记已阻断。',owner_identity_mismatch:'验证前后的 Windows 登录身份与固定工作区不一致，登记已阻断。',owner_window_unavailable:'无法取得当前应用窗口，未开始身份验证。',owner_diagnostics_unavailable:'无法记录本次原生验证诊断，登记已阻断。',owner_challenge_invalid:'一次性 Challenge 已失效或不匹配，本次没有登记。',owner_windows_proof:'原生宿主证明未通过服务端校验，本次没有登记。',owner_session_required:'需要重新验证 Windows Owner 身份。',owner_session_expired:'Owner 会话已到期，请单独续验身份后查询原业务回执。',owner_expiry_required:'请填写未来且不超过政策上限的有效期。',owner_reason_required:'请填写本次动作的具体原因。',owner_manual_review_required:'来源审核须由本人完成两项人工核对声明。',owner_external_review_required:'尚未确认适用的外部独立审批要求。',owner_action_unavailable:'当前服务端材料未提供此动作，需刷新并完成前置步骤。',owner_revoke_target_required:'请选择当前服务端政策或决定作为撤销对象。'};
 return error&&descriptions[error.code]?<div className="notice notice--warning" role="alert" data-api-error={error.code}>{descriptions[error.code]} · {error.code}{error.request_id?` · 关联 ID ${error.request_id}`:''}{error.fields.length?` · ${error.fields.join('、')}`:''}</div>:<ErrorNotice error={error}/>;
}

export default function OwnerGovernancePanel(){
 const activity=usePageActivity()
 const connection=useConnection();
 const localStatus=useRead<{enrolled:boolean|null;native_host_configured:boolean}>({operation:'owner_desktop_status'});
 const [flow]=useState(()=>new OwnerFlow(ownerApi,pendingStorage('owner-governance-pending.v1')));
 const [authFlow]=useState(()=>new OwnerFlow(ownerApi,pendingStorage('owner-governance-auth-pending.v1')));
 const [status,setStatus]=useState<OwnerStatus|null>(null),[materials,setMaterials]=useState<OwnerMaterials|null>(null);
 const [error,setError]=useState<ApiFault|null>(null),[formError,setFormError]=useState<ApiFault|null>(null),[reading,setReading]=useState(false);
 const [selected,setSelected]=useState<OwnerAction|null>(null),[input,setInput]=useState<OwnerActionInput>(emptyInput),[tick,setTick]=useState(0),[now,setNow]=useState(Date.now());
 const [standingGrant,setStandingGrant]=useState<StandingGrant|null>(null);
 const mounted=useRef(true),sequence=useRef(0);
 useEffect(()=>{mounted.current=true;const timer=window.setInterval(()=>{if(activity.visible())setNow(Date.now())},1000);return()=>{mounted.current=false;sequence.current++;window.clearInterval(timer);};},[]);
 async function refresh(){
  localStatus.refresh();
  const current=++sequence.current;setReading(true);setError(null);setStatus(null);setMaterials(null);
  try{
   const next=ownerStatus((await ownerApi.execute({operation:'status'})).data);
   if(!mounted.current||sequence.current!==current)return;
   setStatus(next);
   if(next.authenticated&&!next.locked){const reviewed=ownerMaterials((await ownerApi.execute({operation:'materials'})).data);if(mounted.current&&sequence.current===current)setMaterials(reviewed);}
  }catch(value){if(mounted.current&&sequence.current===current){setMaterials(null);setError(normalizeFault(value));}}
  finally{if(mounted.current&&sequence.current===current)setReading(false);}
 }
 useEffect(()=>{void refresh();
 // Refresh after workspace/identity generation changes without trusting the fixture account.
 // eslint-disable-next-line react-hooks/exhaustive-deps
 },[connection.generation]);
 const sessionExpiry=Date.parse(text(status?.session_expires_at)),freshExpiry=Date.parse(text(status?.fresh_auth_until));
 const authenticated=!!status?.authenticated&&!status.locked&&Number.isFinite(sessionExpiry)&&sessionExpiry>now;
 const fresh=authenticated&&Number.isFinite(freshExpiry)&&freshExpiry>now;
 useEffect(()=>{if(!authenticated){setMaterials(null);setSelected(null);}},[authenticated]);
 const nativeBusy=reading||flow.busy||authFlow.busy;
 const authLocked=nativeBusy||!!authFlow.pending||authFlow.error?.code==='owner_storage_unavailable';
 const locked=authLocked||!!error||!!flow.pending||flow.error?.code==='owner_storage_unavailable';
 function available(action:OwnerAction){
  if(!status)return false;
  if(action==='enroll')return !authLocked&&!flow.pending&&status.enrolled===false;
  if(action==='reauth')return !authLocked&&status.enrolled===true;
  if(locked)return false;
  if(!fresh||!status.actions.includes(action))return false;
  if(standingAction(action))return !!standingGrant?.actions.includes(action);
  if(action==='activate_policy')return !!status.policy_document;
  if(action==='revoke')return !!status.policy||status.decisions.length>0;
  if(!ownerPolicyCurrent(status,now))return false;
  return !!materials?.action_payloads?.[action];
 }
 async function submit(){
  if(!selected||!available(selected))return;
  let payload;try{payload=standingAction(selected)&&standingGrant&&status?prepareStandingAction(selected,standingGrant,status,input):prepareOwnerAction(selected,status,materials,input);}catch(value){setFormError(normalizeFault(value));return;}
  const target=selected==='enroll'||selected==='reauth'?authFlow:flow;
  setFormError(null);const task=target.submit(selected,crypto.randomUUID(),payload);setTick(value=>value+1);await task;
  if(!mounted.current)return;setTick(value=>value+1);if(!target.pending){setSelected(null);if(target===authFlow&&target.result)connection.reconnect();await refresh();}
 }
 async function reconcile(target:OwnerFlow){const task=target.reconcile();setTick(value=>value+1);await task;if(!mounted.current)return;setTick(value=>value+1);if(!target.pending){setSelected(null);if(target===authFlow&&target.result)connection.reconnect();await refresh();}}
 return <section className="setting-group" data-owner-governance data-owner-refresh={tick}>
  <h3 className="setting-group__title">本机 Owner 治理</h3>
  <p className="setting-group__desc">single_owner_governance.v1 · Windows 本机信任，不证明外部法律身份。原生窗口逐次确认具体业务动作。</p>
  <div className="toolbar" style={{flexWrap:'wrap'}}><button className="btn" disabled={nativeBusy} onClick={()=>void refresh()}>刷新 Owner 状态与材料</button><Tag tone={authenticated?'success':'neutral'}>{authenticated?'原生 Owner 会话已认证':'Owner 会话未认证'}</Tag>{flow.pending&&<button className="btn" disabled={nativeBusy} onClick={()=>void reconcile(flow)}>查询原业务回执</button>}{authFlow.pending&&<button className="btn" disabled={nativeBusy} onClick={()=>void reconcile(authFlow)}>查询原身份回执</button>}</div>
  <OwnerError error={error}/>
  {!status&&<p data-owner-desktop-status>当前工作区 Owner {localStatus.data?.enrolled===false?'尚未登记':localStatus.data?.enrolled===true?'已有登记':'登记状态未取得'} · Windows 身份未验证 · {localStatus.data?.native_host_configured===false?'原生治理宿主未装配':'政策状态需原生会话读取'}</p>}
  {!status&&<ErrorNotice error={localStatus.error}/>}
  {authFlow.error&&<div><p>上次 Owner 登记或续验结果：</p><OwnerError error={authFlow.error}/></div>}
  {flow.error&&<OwnerError error={flow.error}/>}
  {flow.pending&&<p role="status">{labels[flow.pending.action]}结果尚未确认。原操作 ID：<code>{flow.pending.operation_id}</code>。业务写入锁定，只查询此回执，禁止重发或换 ID。会话到期时可单独续验身份，再查询原业务回执。</p>}
  {authFlow.pending&&<p role="status">身份操作结果尚未确认，操作 ID：<code>{authFlow.pending.operation_id}</code>。仅查询原身份回执；原业务操作锁保持不变。</p>}
  {status&&<dl className="kv"><dt>Owner 登记</dt><dd>{status.enrolled===true?'已登记':status.enrolled===false?'尚未登记':'未知'}</dd><dt>会话有效至</dt><dd>{authenticated?text(status.session_expires_at):'未取得有效 Owner 会话'}</dd><dt>本次验证新鲜期</dt><dd>{authenticated?text(status.fresh_auth_until):'未验证'}</dd><dt>政策状态</dt><dd>{authenticated?status.policy?text(status.policy.value.state||status.policy.value.status||'已登记政策，请查阅政策内容'):'尚无已登记政策':'Owner 认证后读取'}</dd></dl>}
  <div className="toolbar" style={{flexWrap:'wrap'}}>{OWNER_ACTIONS.map(action=><button key={action} className={action==='revoke'?'btn btn--danger':'btn'} disabled={!available(action)} onClick={()=>{setInput({...emptyInput});setFormError(null);setSelected(action);}}>{labels[action]}</button>)}</div>
  <p>来源审核、封存批准、Worker 批准分别产生决定；执行封存与执行 Worker 是独立动作。未授权、过期或结果不确定的动作保持关闭。</p>
  <p>真实官方 CSV 与 synthetic 测试资料分别记录。人工来源证据不等于官方数字签名；文件 SHA256 支持完整性核对。外部要求双人审批时，单 Owner 不能替代。</p>
  {authenticated&&materials&&<>
   <p><Tag tone="neutral">{materials.synthetic===true?'synthetic · 测试资料':materials.synthetic===false?'真实 CSV 登记资料 · 来源与权利仍按人工证据核对':'资料分类未返回'}</Tag></p>
   <h4>当前私有审查材料</h4><p>本批 {materials.candidates?.length??'未知'} 条观察记录，历史已知 {materials.candidates?.filter(row=>row.historical_known===true).length??'未知'} 条，历史未见 {materials.candidates?.filter(row=>row.historical_known===false).length??'未知'} 条。观察记录不能据此视为已确认工厂；行业、生产、工厂与 Sales 结论仍分别受原证据和权限门禁约束。</p>
   <dl className="kv">{(['pending_id','revision','legacy_subject_sha256','current_processing_sha256','file_sha256','projection_sha256'] as const).map(key=><div key={key} style={{display:'contents'}}><dt>{key}</dt><dd style={{overflowWrap:'anywhere'}}>{text(materials[key])}</dd></div>)}</dl>
   <Table columns={[{key:'uen',title:'UEN'},{key:'name',title:'企业名称'},{key:'ssic',title:'SSIC'},{key:'entity_type',title:'实体类型'},{key:'status',title:'状态'},{key:'historical_known',title:'历史观察',render:row=>row.historical_known===true?'历史已知':row.historical_known===false?'历史未见':'未知'}]} data={materials.candidates||[]} rowKey={row=>String(row.uen)} emptyTitle="无可展示的已认证候选"/>
   <details><summary>完整私有来源、权利、Subject 与动作材料</summary><pre style={preStyle}>{json(materials)}</pre></details>
  </>}
  {authenticated&&status&&<details><summary>当前政策与决定（服务端记录）</summary><pre style={preStyle}>{json({policy_document:status.policy_document,policy:status.policy,decisions:status.decisions})}</pre></details>}
  {authenticated&&status?.policy&&<p>政策 single_owner_governance.v1 · 修订 {status.policy.revision} · {ownerPolicyCurrent(status,now)?'已激活且有效':'当前未生效'}</p>}
  {authenticated&&status?.actions.includes('standing_submit')&&<StandingGrantPanel enabled={fresh&&!locked} onAction={(action,grant)=>{setStandingGrant(grant);setInput(emptyInput);setFormError(null);setSelected(action);}}/>}
  {authenticated&&[authFlow.result,flow.result].map(result=>result&&<div key={result.operation_id} role="status"><h4>已收到 {labels[result.action]} 回执</h4><p>操作 ID：{result.operation_id}。以下仅说明本次动作的服务端结果；批准决定不代表已封存或已执行 Worker。</p><pre style={preStyle}>{json(result.result)}</pre></div>)}
  <p>本面板不授予 Sales、生产写入或真实联网采集许可。Release：Deferred / Pending Owner Approval。</p>
  <Modal open={selected!==null} title={selected?(standingAction(selected)?STANDING_LABELS[selected]:labels[selected]):''} width={640} danger={selected==='revoke'||selected==='standing_revoke'} onClose={()=>{if(!flow.busy&&!authFlow.busy)setSelected(null);}}>
   {selected&&<><p>{standingAction(selected)?'按当前授权修订、摘要及政策提交。':descriptions[selected]}</p><p>请在 Windows 原生窗口核对操作及材料。</p>
    {selected==='enroll'&&<label className="field"><span className="field__label">Owner 显示名称（可选）</span><input className="input" maxLength={100} value={input.display_name} onChange={event=>setInput({...input,display_name:event.target.value})}/></label>}
    {!['enroll','reauth'].includes(selected)&&<>
     <label className="field"><span className="field__label">本次决定或执行原因</span><textarea className="input" required maxLength={2000} value={input.reason} onChange={event=>setInput({...input,reason:event.target.value})}/></label>
     {['activate_policy','source_review','seal','worker_execution'].includes(selected)&&<label className="field"><span className="field__label">限定有效期（本机时间；提交时转换 UTC）</span><input className="input" type="datetime-local" required value={input.valid_until} onChange={event=>setInput({...input,valid_until:event.target.value})}/><span>政策最长 30 天；决定期限不得晚于当前政策。确切期限以原生确认与服务端校验为准。</span></label>}
     {selected==='standing_renew'&&<label className="field">新期限（本机时间）<input className="input" type="datetime-local" required value={input.valid_until} onChange={event=>setInput({...input,valid_until:event.target.value})}/></label>}
     {selected==='revoke'&&<label className="field"><span className="field__label">撤销对象及当前版本</span><select className="select" value={input.target_id} onChange={event=>setInput({...input,target_id:event.target.value})}><option value="">选择服务端对象</option>{[status?.policy,...status?.decisions||[]].map(row=>row&&<option key={row.id} value={row.id}>{row.id} · revision {row.revision}</option>)}</select></label>}
     {(selected==='activate_policy'||selected==='source_review')&&<label><input type="checkbox" checked={input.external_requirement==='no_external_dual_identified'} onChange={event=>setInput({...input,external_requirement:event.target.checked?'no_external_dual_identified':''})}/>我已核对适用要求，目前未发现必须独立双人审批的外部要求；若有要求则不能以本流程替代。</label>}
     {selected==='source_review'&&<><label style={{display:'block'}}><input type="checkbox" checked={!!input.manual_source_review} onChange={event=>setInput({...input,manual_source_review:event.target.checked})}/>我已人工复核当前原文件、来源、版本与摘要；这不是验证官方数字签名。</label><label style={{display:'block'}}><input type="checkbox" checked={!!input.lawful_use_confirmed} onChange={event=>setInput({...input,lawful_use_confirmed:event.target.checked})}/>我已核对本次限定范围的合法使用依据与权利材料。</label></>}
     <details open><summary>此动作绑定的服务端材料</summary><pre style={preStyle}>{json(standingAction(selected)?standingGrant?.snapshot:selected==='activate_policy'?status?.policy_document:selected==='revoke'?{target_id:input.target_id}:materials?.action_payloads?.[selected])}</pre></details>
    </>}
    <OwnerError error={formError||flow.error||authFlow.error}/><button className="btn btn--primary" disabled={!available(selected)} onClick={()=>void submit()}>在原生窗口核对并确认</button>
   </>}
  </Modal>
 </section>;
}
