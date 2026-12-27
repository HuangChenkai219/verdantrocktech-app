//! Fixed CRM operations, independent of collection commands and credentials.
use serde::Deserialize;
use serde_json::{Value,json,Map};
use crate::bridge::{Bridge,Fault,fault,identifier};

#[derive(Debug,Deserialize)]
#[serde(tag="operation",rename_all="snake_case",deny_unknown_fields)]
pub enum CrmRequest {
 Schema{},Employees{},ActiveLinks{},
 CustomerBatch{operation_id:String,body:Map<String,Value>},
 RecycleBin{country_code:String,text:Option<String>,offset:Option<u32>},
 Customers{country_code:String,text:Option<String>,offset:Option<u32>,industry:Option<String>,status:Option<String>,owner_id:Option<String>},Customer{id:String},CustomerHistory{id:String},
 Followups{country_code:String,customer_id:Option<String>,offset:Option<u32>},
 Agenda{country_code:Option<String>,customer_id:Option<String>,site_id:Option<String>,bucket:String,offset:Option<u32>,limit:Option<u8>},
 ChangeFollowup{operation_id:String,id:String,expected_revision:String,body:Map<String,Value>},
 Opportunities{country_code:String,customer_id:Option<String>,offset:Option<u32>},Opportunity{id:String},OpportunityHistory{id:String},
 Stats{country_code:String},Exports{country_code:String,offset:Option<u32>},Export{id:String},ExportHistory{id:String},Receipt{operation_id:String},
 Links{lead_id:Option<String>,customer_id:Option<String>},LeadPreview{body:Map<String,Value>},
 CreateCustomer{operation_id:String,body:Map<String,Value>},UpdateCustomer{operation_id:String,id:String,expected_revision:String,body:Map<String,Value>},
 CreateFollowup{operation_id:String,body:Map<String,Value>},CreateOpportunity{operation_id:String,body:Map<String,Value>},
 UpdateOpportunity{operation_id:String,id:String,expected_revision:String,body:Map<String,Value>},
 CreateExport{operation_id:String,body:Map<String,Value>},
 LinkLead{operation_id:String,expected_revision:String,body:Map<String,Value>},
 Unlink{operation_id:String,id:String,expected_revision:String,body:Map<String,Value>},
 SaveExport{operation_id:String,id:String},SaveStatus{operation_id:String},
}
type Delivery=Option<(String,String,Value)>;
fn lead_key(value:&str)->Result<&str,Fault>{
 match value.split_once(':'){
  Some(("cn"|"my"|"vn",id))=>{identifier(id)?;Ok(value)},
  Some(_)=>Err(fault("invalid_identifier",422)),
  None=>identifier(value),
 }
}

pub(crate) fn route(r:&CrmRequest)->Result<(String,Vec<(String,String)>,Delivery),Fault>{
 let mut query=vec![];let mut delivery=None;
 let mut command=|key:&String,revision:&str,body:&Map<String,Value>|->Result<(),Fault>{
  identifier(key)?;if revision!="0"&&!revision.is_empty(){identifier(revision)?;}
  if json!(body).to_string().len()>65536{return Err(fault("request_too_large",422));}
  delivery=Some((key.clone(),revision.to_string(),json!(body)));Ok(())
 };
 let path=match r {
  CrmRequest::Agenda{country_code,customer_id,site_id,bucket,offset,limit}=>{
   let size=limit.unwrap_or(40);
   let start=offset.unwrap_or(0);
   if !matches!(bucket.as_str(),"pending"|"today"|"upcoming"|"overdue"|"due"|"history")
     || !(1..=100).contains(&size) || start>i32::MAX as u32 {
    return Err(fault("invalid_input",422));
   }
   if let Some(cc)=country_code {
    if cc.len()!=2||!cc.bytes().all(|v|v.is_ascii_uppercase()){return Err(fault("invalid_input",422));}
    query.push(("country_code".into(),cc.clone()));
   }
   for (key,id) in [("customer_id",customer_id),("site_id",site_id)] {
    if let Some(id)=id {query.push((key.into(),identifier(id)?.into()));}
   }
   query.extend([("bucket".into(),bucket.clone()),("offset".into(),start.to_string()),("limit".into(),size.to_string())]);
   "/v1/crm/agenda".into()
  },
  CrmRequest::ChangeFollowup{operation_id,id,expected_revision,body}=>{
   identifier(id)?;identifier(expected_revision)?;
   command(operation_id,expected_revision,body)?;
   format!("/v1/crm/followups/{id}/change")
  },
  CrmRequest::Schema{}=>"/v1/crm/schema".into(),CrmRequest::Employees{}=>"/v1/crm/employees".into(),
  CrmRequest::CustomerBatch{operation_id,body}=>{
   if !matches!(body.get("action").and_then(Value::as_str),Some("assign"|"recycle"|"restore")) ||
      body.get("confirmed")!=Some(&Value::Bool(true)) ||
      !body.get("items").and_then(Value::as_array).is_some_and(|items|(1..=100).contains(&items.len())){
      return Err(fault("invalid_input",422));
   }
   command(operation_id,"",body)?;
   "/v1/crm/customer-batches".into()
  },
  CrmRequest::RecycleBin{country_code,text,offset}=>{
   if country_code=="ALL"{page_scope(&mut query,country_code,*offset)?;}
   else{scope(&mut query,country_code,*offset)?;}
   if let Some(t)=text{
    if t.chars().count()>200{return Err(fault("invalid_input",422));}
    query.push(("text".into(),t.clone()));
   }
   "/v1/crm/recycle-bin".into()
  },
  CrmRequest::Customers{country_code,text,offset,industry,status,owner_id}=>{
   if country_code=="ALL"{page_scope(&mut query,country_code,*offset)?;}
   else{scope(&mut query,country_code,*offset)?;}if let Some(t)=text{if t.chars().count()>200{return Err(fault("invalid_input",422));}query.push(("text".into(),t.clone()));}if let Some(v)=industry{if v.chars().count()>150{return Err(fault("invalid_input",422));}query.push(("industry".into(),v.clone()));}if let Some(v)=status{if !["prospect","active","inactive"].contains(&v.as_str()){return Err(fault("invalid_input",422));}query.push(("status".into(),v.clone()));}if let Some(v)=owner_id{query.push(("owner_id".into(),identifier(v)?.into()));}"/v1/crm/customers".into()},
  CrmRequest::Followups{country_code,customer_id,offset}|CrmRequest::Opportunities{country_code,customer_id,offset}=>{
   scope(&mut query,country_code,*offset)?;if let Some(id)=customer_id{query.push(("customer_id".into(),identifier(id)?.into()));}
   if matches!(r,CrmRequest::Followups{..}){"/v1/crm/followups".into()}else{"/v1/crm/opportunities".into()}
  },
  CrmRequest::Exports{country_code,offset}=>{scope(&mut query,country_code,*offset)?;"/v1/crm/exports".into()},
  CrmRequest::Stats{country_code}=>{scope(&mut query,country_code,None)?;query.retain(|(k,_)|k=="country_code");"/v1/crm/stats".into()},
  CrmRequest::Customer{id}=>format!("/v1/crm/customers/{}",identifier(id)?),
  CrmRequest::CustomerHistory{id}=>format!("/v1/crm/customers/{}/history",identifier(id)?),
  CrmRequest::Opportunity{id}=>format!("/v1/crm/opportunities/{}",identifier(id)?),
  CrmRequest::OpportunityHistory{id}=>format!("/v1/crm/opportunities/{}/history",identifier(id)?),
  CrmRequest::Export{id}=>format!("/v1/crm/exports/{}",identifier(id)?),
  CrmRequest::ExportHistory{id}=>format!("/v1/crm/exports/{}/history",identifier(id)?),
  CrmRequest::Receipt{operation_id}=>format!("/v1/crm/operations/{}",identifier(operation_id)?),
  CrmRequest::ActiveLinks{}=>"/v1/crm/lead-links/status".into(),
  CrmRequest::Links{lead_id,customer_id}=>{if let Some(id)=lead_id{query.push(("lead_id".into(),lead_key(id)?.into()));}if let Some(id)=customer_id{query.push(("customer_id".into(),identifier(id)?.into()));}if query.is_empty(){return Err(fault("link_scope_required",422));}"/v1/crm/lead-links".into()},
  CrmRequest::LeadPreview{body}=>{if body.keys().any(|k|k!="lead_id"){return Err(fault("invalid_input",422));}lead_key(body.get("lead_id").and_then(|v|v.as_str()).unwrap_or(""))?;delivery=Some(("preview-read-only".into(),String::new(),json!(body)));"/v1/crm/lead-links/preview".into()},
  CrmRequest::CreateCustomer{operation_id,body}=>{command(operation_id,"",body)?;"/v1/crm/customers".into()},
  CrmRequest::UpdateCustomer{operation_id,id,expected_revision,body}=>{identifier(id)?;command(operation_id,expected_revision,body)?;format!("/v1/crm/customers/{id}")},
  CrmRequest::CreateFollowup{operation_id,body}=>{command(operation_id,"",body)?;"/v1/crm/followups".into()},
  CrmRequest::CreateOpportunity{operation_id,body}=>{command(operation_id,"",body)?;"/v1/crm/opportunities".into()},
  CrmRequest::UpdateOpportunity{operation_id,id,expected_revision,body}=>{identifier(id)?;command(operation_id,expected_revision,body)?;format!("/v1/crm/opportunities/{id}")},
  CrmRequest::CreateExport{operation_id,body}=>{command(operation_id,"",body)?;"/v1/crm/exports".into()},
  CrmRequest::LinkLead{operation_id,expected_revision,body}=>{lead_key(body.get("lead_id").and_then(|v|v.as_str()).unwrap_or(""))?;command(operation_id,expected_revision,body)?;"/v1/crm/lead-links".into()},
  CrmRequest::Unlink{operation_id,id,expected_revision,body}=>{identifier(id)?;command(operation_id,expected_revision,body)?;format!("/v1/crm/lead-links/{id}/unlink")},
  _=>return Err(fault("invalid_operation",422)),
 };Ok((path,query,delivery))
}
fn scope(q:&mut Vec<(String,String)>,country:&str,offset:Option<u32>)->Result<(),Fault>{
 if country.len()!=2||!country.bytes().all(|v|v.is_ascii_uppercase()){return Err(fault("invalid_input",422));}
 page_scope(q,country,offset)
}
fn page_scope(q:&mut Vec<(String,String)>,country:&str,offset:Option<u32>)->Result<(),Fault>{
 if offset.unwrap_or(0)>10000{return Err(fault("invalid_input",422));}
 q.extend([("country_code".into(),country.into()),("offset".into(),offset.unwrap_or(0).to_string()),("limit".into(),"100".into())]);Ok(())
}
#[tauri::command]
pub async fn api_crm(request:CrmRequest,window:tauri::WebviewWindow,state:tauri::State<'_,Bridge>)->Result<Value,Fault>{
 match request {
  CrmRequest::SaveStatus{operation_id}=>{identifier(&operation_id)?;let result=state.saves.lock().map_err(|_|fault("save_status_unavailable",503))?.get(&operation_id).cloned().unwrap_or(json!({"state":"not_found"}));Ok(json!({"api_version":"lead-http.v1","request_id":"native_crm_save","data":result}))},
  CrmRequest::SaveExport{operation_id,id}=>{
   identifier(&operation_id)?;identifier(&id)?;state.reserve_crm(&operation_id)?;state.isolated_health().await?;
   let job=state.send(&format!("/v1/crm/exports/{id}"),&[],true,None).await?;
   if job["data"]["value"]["status"]!="completed"{return Err(fault("export_not_ready",409));}
   #[cfg(windows)] let owner=window.hwnd().map_err(|_|fault("save_dialog_failed",503))?.0 as usize;
   #[cfg(not(windows))] let owner={let _=window;0usize};
   let name=id.clone();let path=tauri::async_runtime::spawn_blocking(move||crate::exports::choose_path(&name,owner)).await.map_err(|_|fault("save_dialog_failed",503))??;
   let result=if let Some(path)=path{let (bytes,sha)=state.download_crm_csv(&id,&operation_id).await?;if job["data"]["value"]["sha256"].as_str()!=Some(sha.as_str()){return Err(fault("export_changed",409));}let size=bytes.len();let file_name=path.file_name().unwrap_or_default().to_string_lossy().into_owned();let expected=sha.clone();tauri::async_runtime::spawn_blocking(move||crate::exports::write_new(&path,&bytes,&expected)).await.map_err(|_|fault("save_write_failed",503))??;json!({"state":"saved","export_id":id,"operation_id":operation_id,"sha256":sha,"bytes":size,"file_name":file_name})}else{json!({"state":"cancelled","export_id":id,"operation_id":operation_id})};
   state.saves.lock().map_err(|_|fault("save_status_unavailable",503))?.insert(operation_id,result.clone());Ok(json!({"api_version":"lead-http.v1","request_id":"native_crm_save","data":result}))
  },
  other=>{let (path,q,w)=route(&other)?;if let Some((key,_,_))=&w{if !matches!(other,CrmRequest::LeadPreview{..}){state.reserve_crm(key)?;}}state.isolated_health().await?;state.send(&path,&q,true,w).await}
 }
}
#[cfg(test)] mod tests {
 use super::*;
 #[test] fn preserve_scoped_lead_keys(){
  let id="00000000-0000-4000-8000-000000000001";
  for cc in ["cn","my","vn"]{
   let key=format!("{cc}:{id}");
   let (_,params,_)=route(&CrmRequest::Links{lead_id:Some(key.clone()),customer_id:None}).unwrap();
   assert_eq!(params[0].1,key);
   assert!(identifier(&key).is_err());
  }
  for bad in ["sg:","zz:","cn:../","vn:cn:"]{assert!(lead_key(&format!("{bad}{id}")).is_err());}
 }
 #[test] fn all_countries_is_only_a_customer_list_filter(){
  let listing=|country:&str,offset:u32|CrmRequest::Customers{
   country_code:country.into(),text:None,offset:Some(offset),industry:None,status:None,owner_id:None};
  let (path,params,write)=route(&listing("ALL",100)).unwrap();
  assert_eq!(path,"/v1/crm/customers");
  assert!(write.is_none() && params.contains(&("country_code".into(),"ALL".into())));
  assert!(params.contains(&("offset".into(),"100".into())));
  assert!(route(&listing("ALL",10001)).is_err());
  assert!(route(&listing("ALL&x=1",0)).is_err());
  assert!(route(&CrmRequest::Stats{country_code:"ALL".into()}).is_err());
  assert!(route(&CrmRequest::Exports{country_code:"ALL".into(),offset:None}).is_err());
 }
 #[test] fn crm_is_closed_and_bounded(){
  for v in [json!({"operation":"fetch","url":"http://evil"}),json!({"operation":"save_export","operation_id":"x","id":"y","path":"C:/x"}),json!({"operation":"customer","id":"x","role":"admin"})]{assert!(serde_json::from_value::<CrmRequest>(v).is_err());}
  assert!(route(&CrmRequest::Stats{country_code:"SG&evil=1".into()}).is_err());assert!(route(&CrmRequest::Customer{id:"../x".into()}).is_err());
 }
 #[test] fn crm_updates_only_named_resource_and_precondition(){
  let id="00000000-0000-4000-8000-000000000001".to_string();let r=CrmRequest::UpdateCustomer{operation_id:id.clone(),id:id.clone(),expected_revision:id.clone(),body:Map::new()};let (path,_,w)=route(&r).unwrap();assert_eq!(path,format!("/v1/crm/customers/{id}"));assert_eq!(w.unwrap().1,id);
 }
 #[test] fn crm_daily_routes_are_scoped_and_revision_bound(){
  let id="00000000-0000-4000-8000-000000000001";
  let read=|bucket:&str|serde_json::from_value::<CrmRequest>(json!({
   "operation":"agenda","country_code":"CN","bucket":bucket,"customer_id":id,"site_id":id,"offset":120})).unwrap();
  let (path,q,w)=route(&read("today")).unwrap();
  assert_eq!(path,"/v1/crm/agenda");assert!(w.is_none());
  assert!(q.contains(&("country_code".into(),"CN".into())) && q.contains(&("offset".into(),"120".into())));
  assert!(route(&read("other")).is_err());
  let write=serde_json::from_value::<CrmRequest>(json!({"operation":"change_followup","id":id,
   "operation_id":id,"expected_revision":id,"body":{"action":"complete","result":"fixture"}})).unwrap();
  let (path,_,pending)=route(&write).unwrap();
  assert_eq!(path,format!("/v1/crm/followups/{id}/change"));assert_eq!(pending.unwrap().1,id);
 }
}
