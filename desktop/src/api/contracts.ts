export interface Envelope<T> { api_version: "lead-http.v1"; data: T; request_id: string }
export interface ApiPage<T> { items: T[]; limit: number; offset: number; total: number | null; next_offset: number | null; partial: boolean }
export interface LeadDto {
  id: string; revision: string; kind: string; provider: string; candidate_id: string | null;
  source_record_id: string | null; source_version: string | null; country_code: string | null;
  region: string | null; fields: Record<string,string>; industries: string[];
  review_status: string; confirmations: Record<string,string>; source_url: string | null;
  source_license: string | null; attribution: string; allowed_fields: string[]; blocked_fields: string[];
  geometry: unknown; synthetic: boolean;
  storage_scope?: 'business'|'synthetic_test'|'isolated_business'; persistence?: Record<string,unknown>;
}
export interface EvidenceDto { id: string; fields: Record<string,string>; field_evidence: Record<string,unknown>; source_version: string | null; source_url: string | null; source_license: string | null; attribution: string; confirmations: Record<string,string>; allowed_fields: string[]; blocked_fields: string[] }
export interface HealthDto { status: string; api_version: string; lead_contract: string; worker_contract: string; mode: string; real_network_enabled: boolean;
  startup_profile?:"SAFE_START"|"DEV_LOCAL_NORMAL"; acra_scheduler_host?:boolean; local_business_writes?:boolean }
export interface SessionDto {
  employee_id: string; role: string; countries: string[]; crm_countries?: string[]
  company_records?: boolean
  display_revision?:string
  display_until?:string
  desktop_profile?: unknown
  startup_counts?: {formal_leads:number;converted_leads:number}|null
}
export interface PlanDto { plan_id: string; revision: string; enabled: boolean; spec: {provider:string;handler:string;scope:{country_code:string;region:string;industries:string[]};schedule:{timezone:string;local_time:string}}; next_run_at:string;last_attempt_at:string|null;last_success_at:string|null;authorization_id:string|null;execution_mode:string }
export interface RunDto { revision:string;execution_id:string;plan_id:string;status:string;created_at:string;started_at:string|null;ended_at:string|null;heartbeat_at:string|null;checkpoint:Record<string,number>;error_code:string|null;receipt:Record<string,unknown>|null;provider_execution:Record<string,unknown>|null }
export type BudgetDimension = 'company'|'provider'|'account'|'dataset'|'country'|'region'|'employee'|'grant'|'grant_revision'|'task'|'run'|'plan'|'usage'|'operation';
export type FusionMode = 'registry_first'|'map_first';
export type FusionStatus = 'single_source'|'pending_match'|'consistent'|'conflict'|'unconfirmed';
export interface FusionFilters {
  country_code: string;
  mode: FusionMode;
  text?: string;
  region?: string;
  industry?: string;
  status?: FusionStatus;
  min_value?: number;
  location_precision?: string;
  bbox?: string;
  limit?: number;
  offset?: number;
}
export interface FusionScore {
  score: number;
  maximum: number;
  ruleset: string;
  dimensions: {key:string; points:number|null; maximum:number; state:string}[];
}
export interface BcaDirectoryHistory {
  kind: 'historical_registration';
  catalogue_through: string;
  source_url: string;
  licence_url: string;
  version_binding: 'catalogue_date_unpinned';
  current_eligibility_attested: false;
  business_activity_attested: false;
  partial: boolean;
  observations: {id:string; accessed_at:string; possibly_truncated:boolean; descriptor_projection_verified:boolean;
    entries:{workhead:string; grade:string; expiry_date:string}[]}[];
}
export interface FusionRow {
  id: string;
  enterprise_id: string|null;
  candidate_id: string|null;
  lead_id?: string|null;
  synthetic?: boolean;
  name: string;
  country_code: string;
  region: string|null;
  industries: string[];
  products: string[];
  status: FusionStatus;
  review_status: string;
  locations: {id:string; name:string; region:string|null; latitude:number|null; longitude:number|null;
    precision:string; provider:string; attribution:string; source_url:string|null}[];
  value: FusionScore;
  confidence: FusionScore;
  source_observations: {provider:string; id:string; version:string|null; attribution:string; coincident_unreviewed?:true}[];
  bca_history?: BcaDirectoryHistory;
  matches?: {place_id:string;place_provider:string;place_name?:string;level:string}[];
  registry_suggestions?: {candidate_id:string;name:string;level:'conflict'|'high_confidence_candidate'|'needs_review';can_review:boolean}[];
  website: string|null;
  can_admit: boolean;
}
export interface FusionPage {
  items: FusionRow[];
  total: number|null;
  next_offset: number|null;
  partial: boolean;
  providers: {registry:string; map:string; website:string};
  ruleset: string;
}
export interface FormalLeadDto {
  company_record?:boolean;verified_at?:string;first_seen?:string;freshness?:'current'|'review';history?:{at:string;source:string}[]
  id: string;
  enterprise_id: string;
  country_code: string;
  name: string|null;
  state: string;
  crm_eligible: boolean;
  revision: string|number;
  admitted_at: string;
  complete_profile_admission?: boolean;
  profile_fields?: {
    field: Exclude<RequiredCompanyField,'name'>;
    value:string;
    address_type:'registered_address'|'office_address'|'operating_place'|'production_facility'|null;
    source_provider:string;
    source_url:string;
    observed_at:string;
    evidence_id:string;
    destination_review_id:string;
  }[];
  follow_up_stage?: FollowUpStage|null;
  follow_up_priority?: FollowUpPriority|null;
}
export type FollowUpStage = 'new'|'contacted'|'qualifying'|'waiting'|'closed';
export type FollowUpPriority = 'low'|'normal'|'high';
export type FollowUpOutcome = 'internal_review'|'contact_made'|'no_reply'|'meeting'|'qualified'|'closed';
export interface FormalFollowup {
  stage:FollowUpStage;
  priority:FollowUpPriority;
  outcome:FollowUpOutcome;
  next_followup_on:string|null;
}
export interface FormalFollowupPage {
  lead_id:string;
  revision:string;
  writable:boolean;
  stage:FollowUpStage;
  priority:FollowUpPriority;
  next_followup_on:string|null;
  items:(FormalFollowup & {id:string;recorded_at:string})[];
  next_offset:number|null;
}
export const requiredCompanyFields = ['name', 'address', 'company_type', 'business_contact'] as const;
export type RequiredCompanyField = typeof requiredCompanyFields[number];

export interface FormalLeadAdmission {
  eligible: boolean;
  blocked_reason: string|null;
  revision: string|number;
  lead_id: string|null;
  missing_required_fields?: RequiredCompanyField[];
  completion_regions?: {key:string;industries:string[]}[];
}
export interface FormalLeadCompletionPlan {
  enterprise_id:string;
  region:string;
  industry:string;
  missing_required_fields:RequiredCompanyField[];
  destination_review_required:RequiredCompanyField[];
  attribution_review_required?:RequiredCompanyField[];
  destination_evidence?:FormalProfileDestinationEvidence[];
  website_fields_for_review:string[];
  evidence_conflict:boolean;
  evidence_revision:string;
  plan:{tasks:{provider:string;blocked_reasons:string[]}[]}|null;
  actual_requests:0;
  authorization_created:false;
  worker_started:false;
}
export interface FormalProfileDestinationEvidence {
  field: 'address'|'company_type'|'business_contact';
  evidence_id:string;
  evidence_revision:string;
  provider:string;
  expires_at:string;
  address_type:'registered_address'|'office_address'|'operating_place'|'production_facility'|null;
  approved:boolean;
  crm_allowed:boolean;
}
export type ReadRequest =
  | {operation:'fusion_scoring'|'formal_destinations'}
  | {operation:'fusion_scoring_operation'|'fusion_scoring_recompute_operation'|'fusion_score_history';id:string}
  | ({operation:'lead_fusion'} & FusionFilters)
  | {operation:'lead_fusion_detail';id:string}
  | {operation:'fusion_relationship';candidate_id:string;place_id:string}
  | {operation:'fusion_relationship_operation';candidate_id:string;place_id:string;id:string}
  | {operation:'formal_leads';country_code:string;offset?:number;limit?:number;text?:string;business_profiles?:boolean;
      converted_only?:boolean;map_search?:boolean;industry?:string;ids?:string[];
      stage?:FollowUpStage;priority?:FollowUpPriority;sort?:'newest'|'priority'}
  | {operation:'formal_lead'|'formal_lead_admission'|'formal_lead_operation';id:string}
  | {operation:'formal_lead_completion_plan';id:string;region:string;industry:string}
  | {operation:'formal_batch_admission'} | {operation:'formal_batch_admission_operation';id:string}
  | {operation:'formal_followups';id:string;offset?:number;limit?:number}
  | {operation:'formal_followup_operation';id:string}
  | {operation:"acra_candidates";status?:string;since?:string;shard?:string;offset?:number;batch_id?:string;code?:string;uen?:string;
      name?:string;product?:string;side?:"primary"|"secondary"}
  | {operation:"acra_wide_status"}
  | {operation:"acra_batch_catalog"}
  | {operation:"acra_batch_status"}
  | {operation:"acra_batch_preview";shards:string[];codes:string[];selection:"primary"|"secondary"|"either";records:number}
  | {operation:"acra_candidate";id:string}
  | {operation:"acra_candidate_review_receipt";id:string;operation_id:string}
  | {operation:'owner_desktop_status'} | {operation:'run_execution_evidence';id:string}
  | {operation:'desktop_budget';dimension:BudgetDimension;key?:string}
  | {operation:"health"|"session"|"budget"}|{operation:"reviews"|"relationships"|"plans";offset?:number}
  | {operation:"history";offset?:number;plan_id?:string}
  | {operation:"leads";provider?:'sg_acra'|'osm'|'overture'|'all';country_code?:string;text?:string;offset?:number;region?:string;industry?:string;review_status?:string;sort_by?:"id"|"company_name";sort_order?:"asc"|"desc"}
  | {operation:"lead"|"evidence"|"suggestions"|"plan"|"run"|"worker_authorization";id:string}
  | {operation:"places"|"registration_history";id:string;offset?:number}
  | {operation:"map_places";provider:"osm"|"overture";country_code?:string;offset?:number}
  | {operation:"logs";execution_id?:string;after_id?:number}
  | {operation:"review_capabilities";id:string}
  | {operation:"review_operation";id:string;operation_id:string}
  | {operation:"export_capabilities"}
  | {operation:"exports"|"export_history";offset?:number}
  | {operation:"export_detail"|"export_audit";id:string}
  | {operation:"export_operation";operation_id:string};
export type ReviewDimension="industry"|"production"|"factory";
export type ReviewAction="confirm"|"reject"|"defer"|"undo";
export type AcraDecision="evidence_usable"|"rejected"|"needs_supplement"|"undo";
export interface ReviewWrite {operation:"registration_review";candidate_id:string;operation_id:string;expected_revision:string;action:ReviewAction;dimension:ReviewDimension;reason:string;evidence_url:string|null;rights_status:"permitted"|"unknown"|"denied"|"contract_required";rights_basis:string}
export interface AcraReviewWrite {operation:"acra_candidate_review";candidate_id:string;operation_id:string;expected_revision:string;decision:AcraDecision;reason:string}
export interface ReviewReceipt {candidate_id:string;operation_id:string;action_id:string;revision:string;replayed:boolean;industry_confirmation?:string;production_confirmation?:string;factory_confirmation?:string;sales_approval?:string}
export interface ReviewCapabilities {candidate_id:string;revision:string;dimensions:ReviewDimension[];actions:Exclude<ReviewAction,"undo">[];undo_dimension:ReviewDimension|null;blocked_reason:string|null;confirmation_requires:string[]}
export interface ReviewOperation {state:"persisted"|"not_found";operation_id:string;receipt:ReviewReceipt|null}
export interface ReviewEvent {action_id:string;action:string;actor:string;reason:string;evidence_url:string|null;reverses_action_id:string|null;created_at:string}
export interface ApiFault { status:number; code:string; request_id:string; fields:string[] }
export interface ExportQuery {country_code:string;provider:"sg_acra";region?:string;review_status?:string;text?:string;limit:number}
export type ExportRequest={operation:"create";operation_id:string;mode:"review"|"sales";query:ExportQuery;expires_in_seconds:number}|{operation:"save";operation_id:string;export_id:string}|{operation:"status";operation_id:string};
export interface ExportCapabilities {review:boolean;sales:boolean;countries:string[];providers:string[];max_records:number;fields:string[];blocked_fields:string[];usage:string}
export interface ExportJob {id:string;owner:string;kind:"export";created_at:string;revision:number;value:{operation_id:string;request:{mode:string;query:ExportQuery};status:"processing"|"completed"|"failed";error_code?:string;sha256?:string;expires_at:string;receipt?:{exported_records:number;selected_records:number;excluded_records?:number;attribution?:string;business_use?:string}}}
export interface ExportSave {state:"saved"|"cancelled"|"not_found";operation_id:string;export_id?:string;sha256?:string;bytes?:number;file_name?:string}
