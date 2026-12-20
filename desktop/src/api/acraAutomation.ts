import {fault} from "./client";

export type IndustryQuery = {code:string;side:"primary"|"secondary"};
export const standardAcraQuery:IndustryQuery = {code:"23951",side:"primary"};

export function expandAcraQueries(codes:string[], side:IndustryQuery["side"]|"either"):IndustryQuery[] {
  const sides:IndustryQuery["side"][]=side==="either"?["primary","secondary"]:[side];
  return codes.flatMap(code=>sides.map(match=>({code,side:match})));
}

type QuerySelection = Partial<IndustryQuery> | {queries:IndustryQuery[]};
export type AcraSchedule = {enabled:boolean; joint_overture?:boolean; shards:string[]; local_time:string;local_times?:string[]|null;
  query?:IndustryQuery|null;queries?:IndustryQuery[]|null;timezone:string; missed_policy:"skip"|"coalesce"; background:boolean};
export type AcraStandingStatus = {
  rights:Record<string,string>;
  standing:{shards:string[]; manual:boolean; automatic:boolean; valid_until:string;
    max_daily_slots?:number; queries?:Record<string,IndustryQuery[]>}|null;
  scheduler:{settings:AcraSchedule; host:boolean; state?:"off"|"host_unavailable"|"authorization_required"|"ready"; next_run_at:string|null;
    windows_login?:"off"|"on"|"conflict"|"unavailable"};
  scoped_worker?:"idle"|"running"|"recovery_required";
};
type Command = ({operation:"acra_standing_approve"; shards:string[]; slots?:number;validity_days?:number}&QuerySelection)
  | ({operation:"acra_standing_approve_sources"; shards:string[]}&QuerySelection)
  | {operation:"acra_standing_revoke"}
  | ({operation:"acra_standing_manual"; shards:string[]; records:number}&QuerySelection)
  | ({operation:"acra_identity_lookup"; uen?:string; legal_name?:string}&IndustryQuery)
  | {operation:"acra_wide_measurement"; shard:string}
  | {operation:"acra_wide_campaign"; action:"review"|"revoke"|"background_enable"|"background_disable"}
  | ({operation:"acra_standing_schedule"; shards:string[]; enabled:boolean; times:string[]; timezone:string;
      missed:"skip"|"coalesce"; background?:boolean;joint_overture?:boolean}&QuerySelection)
  | {operation:"windows_login_startup"; enabled:boolean}
  | {operation:"acra_close_unresolved"; batch_id:string; execution_id:string};

export function standingAllows(standing:AcraStandingStatus["standing"]|undefined,shard:string,query:IndustryQuery) {
  return !!standing?.shards.includes(shard)&&(standing.queries?.[shard]??[standardAcraQuery])
    .some(value=>value.code===query.code&&value.side===query.side);
}

export async function automationCommand(command:Command, operation_id=crypto.randomUUID()) {
  const bridge=window.__TAURI_INTERNALS__;
  if(!bridge) throw fault("native_bridge_required");
  const response=await bridge.invoke("api_workspace",{request:{...command,operation_id}}) as
    {api_version:string; data:{state:string; error?:string; excluded?:Record<string,string>; records?:number|null; requests?:number|null;
      matches?:number|null; completeness?:string|null; entity_bytes?:number|null; elapsed_seconds?:number|null;
      worker_peak_rss_bytes?:number|null; cost_microusd?:number|null; committed_candidates?:number|null;
      candidate_receipt_id?:string|null}};
  if(response?.api_version!=="lead-http.v1"||!response.data)throw fault("contract_mismatch");
  return response.data;
}
