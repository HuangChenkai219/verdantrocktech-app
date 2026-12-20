import type { AcraReviewWrite, ApiFault, Envelope, ReadRequest, ReviewWrite, ReviewReceipt } from "./contracts.ts";
import {isFormalAdmission, isFormalCompletionPlan, isFormalFollowupPage, isFormalLead, isFormalLeadPage, isFusionPage, isFusionRow} from './fusion-view.ts';
export const fault = (code: string, status = 0): ApiFault => ({status,code,request_id:"",fields:[]});
export function normalizeFault(error: unknown): ApiFault {
  if (error && typeof error === "object" && "code" in error) {
    const e = error as Partial<ApiFault>;
    return {status:typeof e.status === "number" ? e.status : 0,code:typeof e.code === "string" ? e.code : "bridge_error",request_id:e.request_id || "",fields:Array.isArray(e.fields) ? e.fields : []};
  }
  return fault("bridge_unavailable");
}
export function validReceipt(value:unknown): value is ReviewReceipt {
  if(!value||typeof value!=="object")return false;
  const r=value as ReviewReceipt;
  return typeof r.candidate_id==="string"&&typeof r.operation_id==="string"&&typeof r.action_id==="string"&&typeof r.revision==="string"&&r.revision===r.action_id&&typeof r.replayed==="boolean";
}
export function createClient(transport: (request: ReadRequest) => Promise<unknown>,writeTransport?: (request:ReviewWrite|AcraReviewWrite)=>Promise<unknown>) {
  return { async read<T>(request: ReadRequest): Promise<Envelope<T>> {
    try {
      const response = await transport(request) as Envelope<T>;
      if (!response || response.api_version !== "lead-http.v1" || typeof response.request_id !== "string" || !("data" in response)) throw fault("contract_mismatch");
      const data=response.data as unknown;
      const object=(v:unknown):v is Record<string,unknown>=>!!v&&typeof v==="object"&&!Array.isArray(v);
      const strings=(v:unknown)=>Array.isArray(v)&&v.every(x=>typeof x==="string");
      const count=(v:unknown):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=0;
      if(request.operation==='formal_batch_admission'&&(!object(data)||typeof data.revision!=='string'
        ||!(/^[a-f0-9]{64}$/).test(data.revision)||typeof data.writable!=='boolean'||!count(data.assessed)
        ||!count(data.eligible)||!count(data.existing)||!object(data.blocked)||!Object.values(data.blocked).every(count)
        ||data.assessed!==data.eligible+data.existing+Object.values(data.blocked).reduce<number>((n,value)=>n+Number(value),0))) {
        throw fault('invalid_api_response');
      }
      const lead=(v:unknown)=>object(v)&&typeof v.id==="string"&&object(v.fields)&&strings(v.allowed_fields)&&strings(v.blocked_fields)&&strings(v.industries)&&object(v.confirmations)&&typeof v.review_status==="string";
      if(request.operation==="lead"&&!lead(data))throw fault("invalid_api_response");
      if (request.operation === 'lead_fusion' && !isFusionPage(data)
          || request.operation === 'lead_fusion_detail' && !isFusionRow(data)
          || request.operation === 'formal_leads' && !isFormalLeadPage(data)
          || request.operation === 'formal_lead' && !isFormalLead(data)
          || request.operation === 'formal_followups' && (!isFormalFollowupPage(data) || data.lead_id!==request.id)
          || request.operation === 'formal_lead_completion_plan' && (!isFormalCompletionPlan(data)
            || data.enterprise_id !== request.id || data.region !== request.region || data.industry !== request.industry)
          || request.operation === 'formal_lead_admission' && !isFormalAdmission(data)) throw fault('invalid_api_response');
      if(["leads","plans","history","reviews","relationships","registration_history","places","map_places","suggestions","logs"].includes(request.operation)){
        if(!object(data)||!Array.isArray(data.items)||(data.total!==null&&typeof data.total!=="number")||typeof data.partial!=="boolean"||(data.next_offset!==null&&typeof data.next_offset!=="number"))throw fault("invalid_api_response");
        if(["leads","places"].includes(request.operation)&&!data.items.every(lead))throw fault("invalid_api_response");
      }
      return response;
    } catch (e) {
      const error=normalizeFault(e);
      if(error.status===401&&typeof window!=="undefined")window.dispatchEvent(new CustomEvent("d13:identity-invalid",{detail:error}));
      throw error;
    }
  }, async write(request:ReviewWrite|AcraReviewWrite):Promise<Envelope<ReviewReceipt>> {
    try {
      if(!writeTransport)throw fault("native_review_required");
      const response=await writeTransport(request) as Envelope<ReviewReceipt>;
      if(!response||response.api_version!=="lead-http.v1"||typeof response.request_id!=="string"||!validReceipt(response.data))throw fault("invalid_api_response");
      return response;
    } catch(e) {
      const error=normalizeFault(e);
      if(error.status===401&&typeof window!=="undefined")window.dispatchEvent(new CustomEvent("d13:identity-invalid",{detail:error}));
      throw error;
    }
  } };
}
declare global { interface Window { __TAURI_INTERNALS__?: { invoke: (command:string,args:Record<string,unknown>)=>Promise<unknown> } } }
export const api = createClient(async request => {
  if (!window.__TAURI_INTERNALS__) throw fault("native_bridge_required");
  return window.__TAURI_INTERNALS__.invoke("api_read", {request});
},async request=>{
  if(!window.__TAURI_INTERNALS__)throw fault("native_bridge_required");
  return window.__TAURI_INTERNALS__.invoke("api_review",{request});
});
