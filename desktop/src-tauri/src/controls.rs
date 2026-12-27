//! Closed task / publication commands, never a URL/method/actor dispatcher.
use serde::Deserialize;
use serde_json::{Value,json};
use crate::bridge::{Bridge,Fault,fault,identifier,page_offset};
#[derive(Debug,Deserialize)]
#[serde(rename_all="snake_case")]
pub enum Action {Enable,Pause,Trigger,Cancel,Resume,Validate,Decision,Publish,Handoff,Reconcile}
#[derive(Debug,Deserialize)]
#[serde(rename_all="snake_case")]
pub enum CollectionAction {Start,AutoEnable,AutoDisable,Pause,Continue,Stop}
#[derive(Debug,Deserialize,serde::Serialize)]
#[serde(rename_all="snake_case")]
pub enum VietnamSource {All,Yellow,Materials,Provincial}
#[derive(Debug,Deserialize)]
#[serde(rename_all="snake_case")]
pub enum CollectionSection { Runs, Requests, Events, Changes }
#[derive(Debug,Deserialize,serde::Serialize)]
#[serde(untagged,deny_unknown_fields)]
pub enum Waypoint {
 Company {id:String,site:String},
 Map {point:[f64;2]},
}
impl Waypoint {
 fn valid(&self)->bool {
  match self {
   Self::Company{id,site}=>crate::map_handoff::valid_id(id)&&site.len()==64&&site.bytes().all(|b|b.is_ascii_hexdigit()),
   Self::Map{point:[lon,lat]}=>(97.0..=121.0).contains(lon)&&(-1.0..=28.0).contains(lat),
  }
 }
}
#[derive(Debug,Deserialize)]
#[serde(tag="operation",rename_all="snake_case",deny_unknown_fields)]
pub enum ControlRequest {
 CollectionCatalog{},CollectionTasks{},CollectionTask{id:String},CollectionReceipt{operation_id:String},
 BcaCollectionStatus{},BcaCollectionStart{operation_id:String},
 BcaCollectionSummary{},
 MyhijauStatus{},MyhijauCollect{operation_id:String,#[serde(default)] refresh:bool},
 LeadRefresh{},LeadRefreshChange{operation_id:String,body:serde_json::Map<String,Value>},
 MalaysiaLeads{},CidbCollect{operation_id:String},CreamCollect{operation_id:String},
 VietnamLeads{},VietnamCollect{operation_id:String,source:Option<VietnamSource>},
 ChinaLeads{},ChinaCollect{operation_id:String},
 WorkbenchLeadTotal{},
 LeadOverview{},
 CollectionRecords{section:CollectionSection,offset:u32},
 EnterpriseMap{},
 MapNotebook{},
 MapPlaces{country:String,query:String},
 MapRoute{operation_id:String,start:Waypoint,end:Waypoint},
 MapDestinations{id:String},
 MapLinkReview{operation_id:String,profile:String},
 MapHandoff{operation_id:String,id:String,token:String,site:String,action:String,delivery:String,confirmed:bool},
 MapLayer{bbox:[f64;4],zoom:u8},
 MapEdit{operation_id:String,body:serde_json::Map<String,Value>},
 CollectionEmergencyStatus{},
 AcraRetentionCleanup{operation_id:String},
 BcaCollectionControl{operation_id:String,target:String,action:String},
 BcaCollectionOptions{operation_id:String,revision:String,cache_only:bool,workheads:Vec<String>},
 BcaCollectionQuery{operation_id:String,field:String,value:String,offset:u32,limit:u32,execute:bool},
 CollectionCreateTask{operation_id:String,body:serde_json::Map<String,Value>},
 CollectionTaskAction{operation_id:String,id:String,expected_revision:String,action:CollectionAction,body:serde_json::Map<String,Value>},
 CollectionGrant{operation_id:String,body:serde_json::Map<String,Value>},
 CollectionRevoke{operation_id:String,id:String,expected_revision:String,body:serde_json::Map<String,Value>},
 CollectionEmergency{operation_id:String,expected_revision:String,body:serde_json::Map<String,Value>},
 Summary{country_code:String},Providers{country_code:String},Quality{id:String},Preview{body:serde_json::Map<String,Value>},Compile{body:serde_json::Map<String,Value>},
 Fields{id:String},FieldReceipt{id:String,operation_id:String},
 QualityProfile{country_code:String,provider:SourceProvider},CompileRun{id:String},EteamsPreview{id:String},
 ProcessStatus{},RetainedSource{},RetainedSources{country_code:String},OsmTrial{},AcraReception{},CrossSource{id:String},
 FieldProposal{id:String,operation_id:String,expected_revision:String,body:serde_json::Map<String,Value>},
 FieldDecision{id:String,evidence_id:String,operation_id:String,expected_revision:String,body:serde_json::Map<String,Value>},
 FieldUndo{id:String,action_id:String,operation_id:String,expected_revision:String,body:serde_json::Map<String,Value>},
 Relationship{id:String},RelationshipHistory{id:String,offset:Option<u32>},RelationshipReceipt{operation_id:String},
 SourceRuns{country_code:String,provider:SourceProvider,offset:Option<u32>},SourceUsage{country_code:String,provider:SourceProvider,offset:Option<u32>},
 RelationshipReview{operation_id:String,id:String,expected_revision:String,body:serde_json::Map<String,Value>},
 RelationshipProposal{operation_id:String,expected_revision:String,body:serde_json::Map<String,Value>},
 Schema{},WorkerReceipt{operation_id:String},Receipt{operation_id:String,revocation_request_id:Option<String>},
 Publications{offset:Option<u32>},Publication{id:String},PublicationHistory{id:String},Diff{id:String},
 Authorizations{offset:Option<u32>},Authorization{id:String},AuthorizationHistory{id:String},Authority{offset:Option<u32>},
 CreatePlan{operation_id:String,body:serde_json::Map<String,Value>},
 UpdatePlan{operation_id:String,id:String,expected_revision:String,body:serde_json::Map<String,Value>},
 PlanAction{operation_id:String,id:String,expected_revision:String,action:Action},
 RunAction{operation_id:String,id:String,expected_revision:String,action:Action},
 RequestAuthorization{operation_id:String,body:serde_json::Map<String,Value>},
 AuthorizationDecision{operation_id:String,id:String,expected_revision:String,body:serde_json::Map<String,Value>},
 DraftPublication{operation_id:String,body:serde_json::Map<String,Value>},
 PublicationAction{operation_id:String,id:String,expected_revision:String,action:Action,body:serde_json::Map<String,Value>},
}
#[derive(Debug,Deserialize)]
#[serde(rename_all="snake_case")]
pub enum SourceProvider { SgAcra, Osm, Overture, GooglePlaces }
type Delivery=Option<(String,String,Value)>;
pub(crate) fn route(r:&ControlRequest)->Result<(String,Vec<(String,String)>,Delivery),Fault>{
 let mut q=vec![];let mut w=None;
 let mut write=|key:&String,id:Option<&String>,revision:Option<&String>,body:Value,worker:bool|->Result<(),Fault>{
  identifier(key)?;if let Some(id)=id{identifier(id)?;}
  if let Some(rev)=revision{let valid=if worker{rev.len()==64&&rev.bytes().all(|c|c.is_ascii_hexdigit()&&!c.is_ascii_uppercase())}else{rev.parse::<u64>().map(|n|n.to_string()==*rev).unwrap_or(false)};if !valid{return Err(fault("invalid_revision",422));}}
  if body.to_string().len()>65536{return Err(fault("request_too_large",422));}
  w=Some((key.clone(),revision.cloned().unwrap_or_default(),body));Ok(())
 };
 let path=match r {
  ControlRequest::CollectionCatalog{}=>"/v1/collection-control/catalog".into(),
  ControlRequest::BcaCollectionStatus{}=>"/v1/bca-collection".into(),
  ControlRequest::BcaCollectionSummary{}=>"/v1/bca-collection/summary".into(),
  ControlRequest::MyhijauStatus{}=>"/v1/myhijau".into(),
  ControlRequest::LeadRefresh{}=>"/v1/lead-refresh".into(),
  ControlRequest::LeadRefreshChange{operation_id,body}=>{
   let region=|k:&str| matches!(body.get(k).and_then(Value::as_str),Some("my"|"vn"|"cn"));
   let immediate=body.get("now")==Some(&Value::Bool(true))
       && (body.len()==2 || body.len()==3 && region("source"));
   let config=body.len()==2 && (body.get("settings").is_some_and(Value::is_object)
       || region("reserve") || region("unreserve"));
   if !body.get("revision").is_some_and(Value::is_u64) || !(immediate || config) {
    return Err(fault("invalid_input",422));
   }
   write(operation_id,None,None,Value::Object(body.clone()),false)?;
   "/v1/lead-refresh".into()
  },
  ControlRequest::MalaysiaLeads{}=>"/v1/malaysia-leads".into(),
  ControlRequest::VietnamLeads{}=>"/v1/vietnam".into(),
  ControlRequest::ChinaLeads{}=>"/v1/china".into(),
  ControlRequest::WorkbenchLeadTotal{}=>"/v1/experience/lead-total".into(),
  ControlRequest::LeadOverview{}=>"/v1/experience/lead-overview".into(),
  ControlRequest::CollectionRecords{section,offset}=>{
   let name=match section {
    CollectionSection::Runs=>"runs",CollectionSection::Requests=>"requests",
    CollectionSection::Events=>"events",CollectionSection::Changes=>"changes"
   };
   q.push(("section".into(),name.into()));
   q.push(("offset".into(),offset.to_string()));
   "/v1/experience/collection-records".into()
  },
  ControlRequest::EnterpriseMap{}=>"/v1/enterprise-map".into(),
  ControlRequest::MapNotebook{}=>"/v1/enterprise-map/notebook".into(),
  ControlRequest::MapPlaces{country,query}=>{
   if !matches!(country.as_str(),"cn"|"my"|"sg"|"vn"|"world") || !(2..=140).contains(&query.trim().chars().count())
       || query.chars().any(char::is_control){return Err(fault("invalid_input",422));}
   q.push(("country".into(),country.clone()));
   q.push(("q".into(),query.trim().to_string()));
   "/v1/enterprise-map/places".into()
  },
  ControlRequest::MapRoute{operation_id,start,end}=>{
   if !start.valid()||!end.valid(){return Err(fault("invalid_input",422));}
   write(operation_id,None,None,json!({"start":start,"end":end}),false)?;
   "/v1/enterprise-map/route".into()
  },
  ControlRequest::MapDestinations{id}=>{
   if !crate::map_handoff::valid_id(id){return Err(fault("invalid_input",422));}
   q.push(("id".into(),id.clone()));
   "/v1/enterprise-map/navigation".into()
  },
  ControlRequest::MapLinkReview{operation_id,profile}=>{
   if !matches!(profile.as_str(),"manual"|"trial"|"google"|"baidu"){return Err(fault("invalid_input",422));}
   write(operation_id,None,None,json!({"profile":profile}),false)?;
   "/v1/enterprise-map/navigation/review".into()
  },
  ControlRequest::MapHandoff{operation_id,id,token,site,action,delivery,confirmed}=>{
   if !crate::map_handoff::valid_id(id)||!*confirmed
      || !matches!(action.as_str(),"company"|"address"|"point"|"route")
      || !matches!(delivery.as_str(),"open"|"qr")
      || ![site,token].iter().all(|s|s.len()==64&&s.bytes().all(|c|c.is_ascii_hexdigit())) {
        return Err(fault("invalid_input",422));
   }
   write(operation_id,None,None,json!({"id":id,"token":token,"site":site,"action":action,"delivery":delivery,"confirmed":true}),false)?;
   "/v1/enterprise-map/navigation".into()
  },
  ControlRequest::MapLayer{bbox,zoom}=>{
   let [left,bottom,right,top]=*bbox;
   if !(2..=20).contains(zoom)||!bbox.iter().all(|v|v.is_finite())||left< -180.0||right>180.0||bottom< -90.0||top>90.0||left>=right||bottom>=top{return Err(fault("invalid_input",422));}
   q.push(("bbox".into(),format!("{left:.7},{bottom:.7},{right:.7},{top:.7}")));
   q.push(("zoom".into(),zoom.to_string()));
   "/v1/enterprise-map/layer".into()
  },
  ControlRequest::MapEdit{operation_id,body}=>{
   if !matches!(body.get("action").and_then(Value::as_str),Some("save"|"retry"|"notebook"|"global_open"|"global_tile"|"global_close"|"public_search"|"public_route")){return Err(fault("invalid_input",422));}
   write(operation_id,None,None,Value::Object(body.clone()),false)?;
   "/v1/enterprise-map".into()
  },
  ControlRequest::ChinaCollect{operation_id}=>{
   write(operation_id,None,None,json!({}),false)?;
   "/v1/china".into()
  },
  ControlRequest::VietnamCollect{operation_id,source}=>{
   let body=source.as_ref().map(|v|json!({"source":v})).unwrap_or_else(||json!({}));
   write(operation_id,None,None,body,false)?;
   "/v1/vietnam".into()
  },
  ControlRequest::CreamCollect{operation_id}=>{
   write(operation_id,None,None,json!({}),false)?;
   "/v1/cream".into()
  },
  ControlRequest::CidbCollect{operation_id}=>{
   write(operation_id,None,None,json!({}),false)?;
   "/v1/cidb".into()
  },
  ControlRequest::MyhijauCollect{operation_id,refresh}=>{
   write(operation_id,None,None,json!({"refresh":refresh}),false)?;
   "/v1/myhijau".into()
  },
  ControlRequest::CollectionEmergencyStatus{}=>"/v1/collection-control/emergency".into(),
  ControlRequest::AcraRetentionCleanup{operation_id}=>{
   write(operation_id,None,None,json!({}),false)?;
   "/v1/acra-candidates/retention/cleanup".into()
  },
  ControlRequest::BcaCollectionControl{operation_id,target,action}=>{
   if !matches!(action.as_str(),"pause"|"resume"|"stop"){return Err(fault("invalid_input",422));}
   write(operation_id,Some(target),None,json!({"target":target,"action":action}),false)?;
   "/v1/bca-collection".into()
  },
  ControlRequest::BcaCollectionOptions{operation_id,revision,cache_only,workheads}=>{
   write(operation_id,None,Some(revision),json!({"action":"save","revision":revision,"cache_only":cache_only,"workheads":workheads}),true)?;
   "/v1/bca-collection".into()
  },
  ControlRequest::BcaCollectionQuery{operation_id,field,value,offset,limit,execute}=>{
   if !matches!(field.as_str(),"keyword"|"workhead")||value.len()>80||*limit==0||*limit>100||*offset>1000{
    return Err(fault("invalid_input",422));
   }
   write(operation_id,None,None,json!({"action":"query","field":field,"value":value,"offset":offset,"limit":limit,"execute":execute}),false)?;
   "/v1/bca-collection".into()
  },
  ControlRequest::BcaCollectionStart{operation_id}=>{
   write(operation_id,None,None,json!({}),false)?;
   "/v1/bca-collection".into()
  },
  ControlRequest::CollectionTasks{}=>"/v1/collection-control/tasks".into(),
  ControlRequest::CollectionTask{id}=>format!("/v1/collection-control/tasks/{}",identifier(id)?),
  ControlRequest::CollectionReceipt{operation_id}=>format!("/v1/collection-control/operations/{}",identifier(operation_id)?),
  ControlRequest::CollectionCreateTask{operation_id,body}|ControlRequest::CollectionGrant{operation_id,body}=>{write(operation_id,None,None,json!(body),false)?;if matches!(r,ControlRequest::CollectionGrant{..}){"/v1/collection-control/grants".into()}else{"/v1/collection-control/tasks".into()}},
  ControlRequest::CollectionTaskAction{operation_id,id,expected_revision,action,body}=>{write(operation_id,Some(id),Some(expected_revision),json!(body),false)?;let name=match action{CollectionAction::Start=>"start",CollectionAction::AutoEnable=>"auto_enable",CollectionAction::AutoDisable=>"auto_disable",CollectionAction::Pause=>"pause",CollectionAction::Continue=>"continue",CollectionAction::Stop=>"stop"};format!("/v1/collection-control/tasks/{id}/actions/{name}")},
  ControlRequest::CollectionRevoke{operation_id,id,expected_revision,body}=>{write(operation_id,Some(id),Some(expected_revision),json!(body),false)?;format!("/v1/collection-control/grants/{id}/revoke")},
  ControlRequest::CollectionEmergency{operation_id,expected_revision,body}=>{write(operation_id,None,Some(expected_revision),json!(body),false)?;"/v1/collection-control/emergency".into()},
  ControlRequest::Summary{country_code}|ControlRequest::Providers{country_code}=>{if country_code.len()!=2||!country_code.bytes().all(|v|v.is_ascii_uppercase()){return Err(fault("invalid_country",422));}q.push(("country_code".into(),country_code.clone()));if matches!(r,ControlRequest::Summary{..}){"/v1/experience/summary".into()}else{"/v1/experience/providers".into()}},
  ControlRequest::Quality{id}=>format!("/v1/experience/quality/{}",identifier(id)?),
  ControlRequest::Fields{id}=>format!("/v1/experience/fields/{}",identifier(id)?),
  ControlRequest::CompileRun{id}=>format!("/v1/experience/compile-runs/{}",identifier(id)?),
  ControlRequest::ProcessStatus{}=>"/v1/worker/process-status".into(),
  ControlRequest::RetainedSource{}=>"/v1/experience/retained-source".into(),
  ControlRequest::OsmTrial{}=>"/v1/experience/osm-trial".into(),
  ControlRequest::AcraReception{}=>"/v1/experience/acra-reception".into(),
  ControlRequest::RetainedSources{country_code}=>{if country_code.len()!=2||!country_code.bytes().all(|v|v.is_ascii_uppercase()){return Err(fault("invalid_country",422));}q.push(("country_code".into(),country_code.clone()));"/v1/experience/retained-sources".into()},
  ControlRequest::CrossSource{id}=>format!("/v1/experience/cross-source/{}",identifier(id)?),
  ControlRequest::EteamsPreview{id}=>{identifier(id)?;w=Some((String::from("eteams-read-only"),String::new(),json!({"lead_id":id,"mapping_version":"eteams.draft.v1","mapping":{"name":"customer_name","country_code":"country_code"}})));"/v1/experience/eteams-preview".into()},
  ControlRequest::QualityProfile{country_code,provider}=>{if country_code.len()!=2||!country_code.bytes().all(|v|v.is_ascii_uppercase()){return Err(fault("invalid_country",422));}q.push(("country_code".into(),country_code.clone()));q.push(("provider".into(),match provider{SourceProvider::SgAcra=>"sg_acra",SourceProvider::Osm=>"osm",SourceProvider::Overture=>"overture",SourceProvider::GooglePlaces=>"google_places"}.into()));"/v1/experience/quality-profiles".into()},
  ControlRequest::FieldReceipt{id,operation_id}=>format!("/v1/experience/fields/{}/operations/{}",identifier(id)?,identifier(operation_id)?),
  ControlRequest::FieldProposal{id,operation_id,expected_revision,body}=>{write(operation_id,Some(id),Some(expected_revision),json!(body),true)?;format!("/v1/experience/fields/{id}/proposals")},
  ControlRequest::FieldDecision{id,evidence_id,operation_id,expected_revision,body}=>{identifier(evidence_id)?;write(operation_id,Some(id),Some(expected_revision),json!(body),true)?;format!("/v1/experience/fields/{id}/{evidence_id}/decisions")},
  ControlRequest::FieldUndo{id,action_id,operation_id,expected_revision,body}=>{identifier(action_id)?;write(operation_id,Some(id),Some(expected_revision),json!(body),true)?;format!("/v1/experience/fields/{id}/actions/{action_id}/undo")},
  ControlRequest::Relationship{id}=>format!("/v1/relationships/{}",identifier(id)?),
  ControlRequest::RelationshipHistory{id,offset}=>{page_offset(&mut q,*offset)?;q.push(("limit".into(),"100".into()));format!("/v1/relationships/{}/history",identifier(id)?)},
  ControlRequest::SourceRuns{country_code,provider,offset}|ControlRequest::SourceUsage{country_code,provider,offset}=>{
   if country_code.len()!=2||!country_code.bytes().all(|v|v.is_ascii_uppercase()){return Err(fault("invalid_country",422));}
   page_offset(&mut q,*offset)?;q.extend([("limit".into(),"100".into()),("country_code".into(),country_code.clone()),("provider".into(),match provider{SourceProvider::SgAcra=>"sg_acra",SourceProvider::Osm=>"osm",SourceProvider::Overture=>"overture",SourceProvider::GooglePlaces=>"google_places"}.into())]);
   if matches!(r,ControlRequest::SourceRuns{..}){"/v1/experience/source-runs".into()}else{"/v1/experience/source-usage".into()}
  },
  ControlRequest::RelationshipReceipt{operation_id}=>format!("/v1/experience/relationship-operations/{}",identifier(operation_id)?),
  ControlRequest::Preview{body}=>{if serde_json::to_vec(body).unwrap().len()>65536{return Err(fault("request_too_large",422));}w=Some((String::from("preview-read-only"),String::new(),json!(body)));"/v1/experience/preview".into()},
  ControlRequest::Compile{body}=>{if serde_json::to_vec(body).unwrap().len()>65536{return Err(fault("request_too_large",422));}w=Some((String::from("compile-read-only"),String::new(),json!(body)));"/v1/experience/compile".into()},
  ControlRequest::RelationshipReview{operation_id,id,expected_revision,body}=>{if expected_revision!="0"{identifier(expected_revision)?;}identifier(id)?;identifier(operation_id)?;w=Some((operation_id.clone(),expected_revision.clone(),json!(body)));format!("/v1/reviews/relationships/{id}")},
  ControlRequest::RelationshipProposal{operation_id,expected_revision,body}=>{if expected_revision!="0"{identifier(expected_revision)?;}identifier(operation_id)?;w=Some((operation_id.clone(),expected_revision.clone(),json!(body)));"/v1/experience/relationship-proposals".into()},
  ControlRequest::Schema{}=>"/v1/control-schema".into(),
  ControlRequest::WorkerReceipt{operation_id}=>format!("/v1/worker/operations/{}",identifier(operation_id)?),
  ControlRequest::Receipt{operation_id,revocation_request_id}=>{if let Some(id)=revocation_request_id{q.push(("revocation_request_id".into(),identifier(id)?.into()));}format!("/v1/control-operations/{}",identifier(operation_id)?)},
  ControlRequest::Publications{offset}|ControlRequest::Authorizations{offset}|ControlRequest::Authority{offset}=>{
   if offset.unwrap_or(0)>10000{return Err(fault("invalid_offset",422));}q.extend([("offset".into(),offset.unwrap_or(0).to_string()),("limit".into(),"100".into())]);
   if matches!(r,ControlRequest::Publications{..}){"/v1/publications".into()}else if matches!(r,ControlRequest::Authority{..}){"/v1/authorizations".into()}else{"/v1/authorization-requests".into()}
  },
  ControlRequest::Publication{id}=>format!("/v1/publications/{}",identifier(id)?),
  ControlRequest::PublicationHistory{id}=>format!("/v1/publications/{}/history",identifier(id)?),
  ControlRequest::Diff{id}=>format!("/v1/publications/{}/diff",identifier(id)?),
  ControlRequest::Authorization{id}=>format!("/v1/authorization-requests/{}",identifier(id)?),
  ControlRequest::AuthorizationHistory{id}=>format!("/v1/authorization-requests/{}/history",identifier(id)?),
  ControlRequest::CreatePlan{operation_id,body}=>{write(operation_id,None,None,json!(body),true)?;"/v1/worker/plans".into()},
  ControlRequest::UpdatePlan{operation_id,id,expected_revision,body}=>{write(operation_id,Some(id),Some(expected_revision),json!(body),true)?;format!("/v1/worker/plans/{id}")},
  ControlRequest::PlanAction{operation_id,id,expected_revision,action}|ControlRequest::RunAction{operation_id,id,expected_revision,action}=>{
   let run=matches!(r,ControlRequest::RunAction{..});let name=match (run,action){(false,Action::Enable)=>"enable",(false,Action::Pause)=>"pause",(false,Action::Trigger)=>"trigger",(true,Action::Cancel)=>"cancel",(true,Action::Resume)=>"resume",_=>return Err(fault("invalid_operation",422))};
   write(operation_id,Some(id),Some(expected_revision),json!({}),true)?;format!("/v1/worker/{}/{id}/{name}",if run{"runs"}else{"plans"})
  },
  ControlRequest::RequestAuthorization{operation_id,body}=>{write(operation_id,None,None,json!(body),false)?;"/v1/authorization-requests".into()},
  ControlRequest::AuthorizationDecision{operation_id,id,expected_revision,body}=>{write(operation_id,Some(id),Some(expected_revision),json!(body),false)?;format!("/v1/authorization-requests/{id}/decision")},
  ControlRequest::DraftPublication{operation_id,body}=>{write(operation_id,None,None,json!(body),false)?;"/v1/publications".into()},
  ControlRequest::PublicationAction{operation_id,id,expected_revision,action,body}=>{
   let name=match action{Action::Validate=>"validate",Action::Decision=>"decision",Action::Publish=>"publish",Action::Handoff=>"handoff",Action::Reconcile=>"reconcile",_=>return Err(fault("invalid_operation",422))};
   write(operation_id,Some(id),Some(expected_revision),json!(body),false)?;format!("/v1/publications/{id}/{name}")
  },
 };if w.as_ref().is_some_and(|(_,_,body)|body.to_string().len()>65536){return Err(fault("request_too_large",422));}Ok((path,q,w))
}
#[tauri::command]
pub async fn api_control(request:ControlRequest,state:tauri::State<'_,Bridge>)->Result<Value,Fault>{
 let (path,q,w)=route(&request)?;if let Some((key,_,_))=&w{if !matches!(request,ControlRequest::Preview{..}|ControlRequest::Compile{..}|ControlRequest::EteamsPreview{..}){state.reserve_control(key)?;}}
 state.isolated_health().await?;
 let mut reply=state.send(&path,&q,true,w).await?;
 if let ControlRequest::MapHandoff{operation_id,id,action,delivery,..}=&request {
   crate::map_handoff::deliver(&mut reply,operation_id,id,action,delivery)?;
 }
 Ok(reply)
}

#[cfg(test)]
mod tests {
 use super::*;
 #[test] fn maintenance_only_accepts_single_bound_sources(){
  let key="00000000-0000-4000-8000-000000000001";
  for (body,valid) in [
     (json!({"revision":0,"now":true,"source":"my"}),true),
     (json!({"revision":0,"now":true,"source":"yf"}),false),
     (json!({"revision":0,"now":true,"url":"https://example.invalid"}),false),
     (json!({"revision":0,"reserve":"cn"}),true),
     (json!({"revision":0,"unreserve":"vn"}),true),
     (json!({"revision":0,"now":true,"reserve":"my"}),false)]{
      let req=serde_json::from_value(json!({"operation":"lead_refresh_change","operation_id":key,"body":body})).unwrap();
      assert_eq!(route(&req).is_ok(),valid);
  }
 }
 #[test] fn collection_records_are_scoped_reads(){
  for section in ["runs","requests","events","changes"] {
   let req=serde_json::from_value(json!({"operation":"collection_records","section":section,"offset":500})).unwrap();
   let (path,params,write)=route(&req).unwrap();
   assert_eq!(path,"/v1/experience/collection-records");
   assert!(write.is_none());
   assert_eq!(params[0].1,section);
   assert_eq!(params[1].1,"500");
  }
  for invalid in [json!({"operation":"collection_records","section":"runs","offset":0,"actor":"x"}),
                  json!({"operation":"collection_records","section":"all","offset":0}),
                  json!({"operation":"collection_records","section":"runs","offset":-1})]{
   assert!(serde_json::from_value::<ControlRequest>(invalid).is_err());
  }
 }
 #[test] fn place_search_is_read_only_and_typed(){
  let search=|country:&str,word:&str|route(&ControlRequest::MapPlaces{country:country.into(),query:word.into()});
  let (path,query,cmd)=search("cn"," 示例酒店 ").unwrap();
  assert_eq!(path,"/v1/enterprise-map/places");
  assert_eq!(query[1].1,"示例酒店");assert!(cmd.is_none());
  assert!(search("us","test").is_err());assert!(search("sg","a").is_err());
  assert!(search("cn","t\nx").is_err());
 }
 #[test] fn enterprise_map_route_rejects_arbitrary_dispatch(){
  let key="8ce5734e-a91e-4aea-b7ac-656fd4609cc0";
  let validated=|source:Value,destination:Value|{
   let value=json!({"operation":"map_route","operation_id":key,"start":source,"end":destination});
   serde_json::from_value::<ControlRequest>(value).ok().and_then(|r|route(&r).ok())
  };
  let chosen=json!({"id":format!("cn:{key}"),"site":"b".repeat(64)});
  let pin=json!({"point":[113.48,22.2]});
  let Some((path,query,Some((_,_,body))))=validated(chosen.clone(),pin.clone()) else {panic!("missing local route")};
  assert_eq!(path,"/v1/enterprise-map/route");assert!(query.is_empty());
  assert_eq!(body["start"],chosen);assert_eq!(body["end"],pin);
  for invalid in [json!({"point":[22.3,113.2]}),json!({"point":[113.4,22.2],"url":"https://other.invalid"}),
                  json!({"id":key,"site":"unverified"}),json!({"point":[113,23],"costing":"other"})]{
   assert!(validated(invalid,pin.clone()).is_none());
  }
 }
 #[test] fn enterprise_map_is_local_and_closed(){
  let (path,query,cmd)=route(&serde_json::from_value(json!({"operation":"enterprise_map"})).unwrap()).unwrap();
  assert_eq!(path,"/v1/enterprise-map");assert!(query.is_empty()&&cmd.is_none());
  for field in ["url","path","method","actor","scope"]{
   let mut r=json!({"operation":"enterprise_map"});r[field]=json!("illegal");
   assert!(serde_json::from_value::<ControlRequest>(r).is_err());
  }
  let request=|bbox:Value|serde_json::from_value(json!({"operation":"map_layer","bbox":bbox,"zoom":13})).unwrap();
  let (p,q,w)=route(&request(json!([113,22,114,23]))).unwrap();
  assert_eq!(p,"/v1/enterprise-map/layer");assert!(w.is_none()&&q.len()==2);
  assert!(route(&request(json!([113,22,223,23]))).is_err());
  assert!(route(&serde_json::from_value(json!({"operation":"map_edit","operation_id":"bad","body":{"action":"retry"}})).unwrap()).is_err());
 }
 #[test] fn workbench_lead_total_is_read_only_and_unfiltered(){
  let (view,filters,command)=route(&serde_json::from_value(json!({"operation":"lead_overview"})).unwrap()).unwrap();
  assert_eq!(view,"/v1/experience/lead-overview");
  assert!(filters.is_empty()&&command.is_none());
  assert!(serde_json::from_value::<ControlRequest>(json!({"operation":"lead_overview","country_code":"SG"})).is_err());
  let (path,query,write)=route(&serde_json::from_value(json!({"operation":"workbench_lead_total"})).unwrap()).unwrap();
  assert_eq!(path,"/v1/experience/lead-total");
  assert!(query.is_empty()&&write.is_none());
  for field in ["url","path","method","country_code","operation_id"]{
   let mut input=json!({"operation":"workbench_lead_total"});
   input[field]=json!("override");
   assert!(serde_json::from_value::<ControlRequest>(input).is_err());
  }
 }
 #[test] fn china_directory_routes_are_closed_and_keyed(){
  let id="12345678-1234-4234-8234-123456789abc";
  let (path,query,delivery)=route(&serde_json::from_value(json!({"operation":"china_leads"})).unwrap()).unwrap();
  assert_eq!(path,"/v1/china");
  assert!(query.is_empty()&&delivery.is_none());
  let collect=json!({"operation":"china_collect","operation_id":id});
  let (path,query,delivery)=route(&serde_json::from_value(collect.clone()).unwrap()).unwrap();
  assert_eq!(path,"/v1/china");
  assert!(query.is_empty());
  assert_eq!(delivery,Some((id.to_owned(),String::new(),json!({}))));
  for key in ["url","path","body","country_code","actor","authorization","source"]{
   let mut request=collect.clone();
   request[key]=json!("override");
   assert!(serde_json::from_value::<ControlRequest>(request).is_err());
  }
  let bad=json!({"operation":"china_collect","operation_id":"bad"});
  assert!(route(&serde_json::from_value(bad).unwrap()).is_err());
 }
 #[test] fn vietnam_collect_routes_only_known_source_options(){
  let id="12345678-1234-4234-8234-123456789abc";
  let mut req=json!({"operation":"vietnam_collect","operation_id":id});
  let (_,_,delivery)=route(&serde_json::from_value(req.clone()).unwrap()).unwrap();
  assert_eq!(delivery.unwrap().2,json!({}));
  for source in ["provincial","yellow","materials","all"]{
   req["source"]=json!(source);
   let (path,q,delivery)=route(&serde_json::from_value(req.clone()).unwrap()).unwrap();
   assert_eq!(path,"/v1/vietnam");
   assert!(q.is_empty());
   let (key,_,body)=delivery.unwrap();
   assert_eq!(key,id);
   assert_eq!(body,json!({"source":source}));
  }
  req["source"]=json!("https://example.com/");
  assert!(serde_json::from_value::<ControlRequest>(req).is_err());
 }
 #[test] fn bca_only_allows_a_fixed_task_and_key(){
  let id="12345678-1234-4234-8234-123456789abc";
  let (path,_,w)=route(&ControlRequest::BcaCollectionStart{operation_id:id.into()}).unwrap();
  assert_eq!(path,"/v1/bca-collection");
  assert_eq!(w.unwrap().2,json!({}));
  assert!(route(&ControlRequest::BcaCollectionStart{operation_id:"bad".into()}).is_err());
  assert!(serde_json::from_value::<ControlRequest>(json!({"operation":"bca_collection_start","operation_id":id,"url":"test"})).is_err());
 }
 #[test] fn cleanup_only_accepts_a_fixed_endpoint_and_key(){
  let id="12345678-1234-4234-8234-123456789abc";
  let r:ControlRequest=serde_json::from_value(json!({"operation":"acra_retention_cleanup","operation_id":id})).unwrap();
  let (path,_,delivery)=route(&r).unwrap();
  assert_eq!(path,"/v1/acra-candidates/retention/cleanup");
  assert_eq!(delivery.unwrap().2,json!({}));
  assert!(serde_json::from_value::<ControlRequest>(json!({"operation":"acra_retention_cleanup","operation_id":id,"path":"other"})).is_err());
 }
 #[test] fn d18_collection_commands_are_closed_and_versioned(){
  let id="12345678-1234-4234-8234-123456789abc";
  for (op,path) in [("collection_catalog","catalog"),("collection_tasks","tasks")]{let (actual,_,delivery)=route(&serde_json::from_value(json!({"operation":op})).unwrap()).unwrap();assert_eq!(actual,format!("/v1/collection-control/{path}"));assert!(delivery.is_none());}
  for action in ["start","auto_enable","auto_disable","pause","continue","stop"]{
   let input=json!({"operation":"collection_task_action","operation_id":id,"id":id,"expected_revision":"2","action":action,"body":{"reason":"Offline controlled operation"}});
   let (path,_,delivery)=route(&serde_json::from_value(input.clone()).unwrap()).unwrap();assert_eq!(path,format!("/v1/collection-control/tasks/{id}/actions/{action}"));assert_eq!(delivery.unwrap().1,"2");
   for field in ["url","path","method","headers","actor"]{let mut bad=input.clone();bad[field]=json!("override");assert!(serde_json::from_value::<ControlRequest>(bad).is_err());}
   for value in ["*","-1","01","../grants"]{let mut bad=input.clone();bad["expected_revision"]=json!(value);assert!(route(&serde_json::from_value(bad).unwrap()).is_err());}
  }
  assert!(serde_json::from_value::<ControlRequest>(json!({"operation":"collection_task_action","operation_id":id,"id":id,"expected_revision":"1","action":"publish","body":{}})).is_err());
  for operation in ["collection_task","collection_receipt"]{let mut bad=json!({"operation":operation});bad[if operation=="collection_task"{"id"}else{"operation_id"}]=json!("../authorizations");assert!(route(&serde_json::from_value(bad).unwrap()).is_err());}
  let (_,_,delivery)=route(&serde_json::from_value(json!({"operation":"collection_emergency","operation_id":id,"expected_revision":"0","body":{"provider":"*","stopped":true,"reason":"offline shutdown"}})).unwrap()).unwrap();assert_eq!(delivery.unwrap().1,"0");
 }
 #[test] fn d12_acra_reception_is_fixed_read_only(){
  let (path,query,write)=route(&serde_json::from_value(json!({"operation":"acra_reception"})).unwrap()).unwrap();
  assert_eq!(path,"/v1/experience/acra-reception");assert!(query.is_empty());assert!(write.is_none());
  for key in ["url","path","method","capture_id","actor","grant","synthetic"]{
   let mut input=json!({"operation":"acra_reception"});input[key]=json!("override");
   assert!(serde_json::from_value::<ControlRequest>(input).is_err());
  }
 }
 #[test] fn d10_osm_trial_is_read_only_and_has_no_url_override(){
  let (path,query,write)=route(&serde_json::from_value(json!({"operation":"osm_trial"})).unwrap()).unwrap();
  assert_eq!(path,"/v1/experience/osm-trial");assert!(query.is_empty());assert!(write.is_none());
  for key in ["url","path","method","bbox","actor","grant"]{
   let mut input=json!({"operation":"osm_trial"});input[key]=json!("override");
   assert!(serde_json::from_value::<ControlRequest>(input).is_err());
  }
 }
 #[test] fn d6_fields_compile_and_diagnostics_are_closed(){
  let id="12345678-1234-4234-8234-123456789abc";
  for (op,expected) in [("fields",format!("/v1/experience/fields/{id}")),("compile_run",format!("/v1/experience/compile-runs/{id}"))]{
   let (path,_,delivery)=route(&serde_json::from_value(json!({"operation":op,"id":id})).unwrap()).unwrap();assert_eq!(path,expected);assert!(delivery.is_none());
  }
  let input=json!({"operation":"field_decision","id":id,"evidence_id":id,"operation_id":id,"expected_revision":"a".repeat(64),"body":{"action":"reject","reason":"isolated"}});
  let (path,_,delivery)=route(&serde_json::from_value(input.clone()).unwrap()).unwrap();assert_eq!(path,format!("/v1/experience/fields/{id}/{id}/decisions"));assert!(delivery.is_some());
  for field in ["id","operation_id","evidence_id"]{let mut bad=input.clone();bad[field]=json!("../authorization");assert!(route(&serde_json::from_value(bad).unwrap()).is_err());}
  for key in ["url","headers","path","actor","method"]{let mut bad=input.clone();bad[key]=json!("injection");assert!(serde_json::from_value::<ControlRequest>(bad).is_err());}
  let mut bad=input;bad["expected_revision"]=json!("*");assert!(route(&serde_json::from_value(bad).unwrap()).is_err());
  let (path,_,delivery)=route(&serde_json::from_value(json!({"operation":"process_status"})).unwrap()).unwrap();assert_eq!(path,"/v1/worker/process-status");assert!(delivery.is_none());
  assert!(serde_json::from_value::<ControlRequest>(json!({"operation":"process_status","stop":true})).is_err());
 }
 #[test] fn d5_control_reads_are_fixed_bounded_and_never_writes(){
  let id="12345678-1234-4234-8234-123456789abc";
  for (input,expected) in [
   (json!({"operation":"relationship_history","id":id,"offset":100}),format!("/v1/relationships/{id}/history")),
   (json!({"operation":"source_runs","country_code":"SG","provider":"sg_acra","offset":100}),"/v1/experience/source-runs".into()),
   (json!({"operation":"source_usage","country_code":"SG","provider":"osm","offset":100}),"/v1/experience/source-usage".into()),
  ]{
   let (path,q,w)=route(&serde_json::from_value::<ControlRequest>(input.clone()).unwrap()).unwrap();
   assert_eq!(path,expected);assert!(w.is_none());assert!(q.contains(&("offset".into(),"100".into())));assert!(q.contains(&("limit".into(),"100".into())));
   if input["operation"]!="relationship_history"{assert!(q.contains(&("country_code".into(),"SG".into())));assert!(q.contains(&("provider".into(),input["provider"].as_str().unwrap().into())));}
   let mut large=input;large["offset"]=json!(10001);assert_eq!(route(&serde_json::from_value::<ControlRequest>(large).unwrap()).unwrap_err().code,"invalid_offset");
  }
  for provider in ["sg_acra","osm","overture","google_places"]{assert!(route(&serde_json::from_value::<ControlRequest>(json!({"operation":"source_runs","country_code":"SG","provider":provider})).unwrap()).unwrap().2.is_none());}
  assert!(route(&serde_json::from_value::<ControlRequest>(json!({"operation":"relationship_history","id":id})).unwrap()).is_ok());
 }
 #[test] fn d5_control_reads_reject_scope_injection_and_dispatch_overrides(){
  for op in ["source_runs","source_usage"]{
   let base=json!({"operation":op,"country_code":"SG","provider":"osm"});
   for (key,value) in [("url",json!("http://evil")),("method",json!("DELETE")),("role",json!("admin")),("headers",json!({"Authorization":"fake"}))]{let mut input=base.clone();input[key]=value;assert!(serde_json::from_value::<ControlRequest>(input).is_err());}
   for country in ["sg","SGP","S1","SG&provider=osm"]{let mut input=base.clone();input["country_code"]=json!(country);assert_eq!(route(&serde_json::from_value::<ControlRequest>(input).unwrap()).unwrap_err().code,"invalid_country");}
   for provider in ["unknown","../source-runs","osm&country_code=US"]{let mut input=base.clone();input["provider"]=json!(provider);assert!(serde_json::from_value::<ControlRequest>(input).map(|r|route(&r).is_err()).unwrap_or(true));}
  }
  let input=json!({"operation":"relationship_history","id":"../authorizations"});assert!(route(&serde_json::from_value::<ControlRequest>(input).unwrap()).is_err());
 }
}
