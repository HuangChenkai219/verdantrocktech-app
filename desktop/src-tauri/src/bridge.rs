use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::{path::PathBuf, time::Duration, collections::HashSet, sync::Mutex};

#[derive(Debug, Serialize)]
pub struct Fault { pub status: u16, pub code: String, pub request_id: String, pub fields: Vec<String> }
pub(crate) fn fault(code:&str,status:u16)->Fault { Fault {status,code:code.into(),request_id:String::new(),fields:vec![]} }

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Connection { port:u16, token:String, expires_at:String, development_only:bool, #[serde(default)] review_writes:bool, #[serde(default)] export_writes:bool, #[serde(default)] configuration_writes:bool, #[serde(default)] control_writes:bool, #[serde(default)] synthetic_collection_writes:bool, #[serde(default)] crm_writes:bool, #[serde(default)] material_writes:bool, #[serde(default)] system_writes:bool }
pub struct Bridge { connection:Result<Connection, String>, client:reqwest::Client, dispatched:Mutex<HashSet<String>>, pub(crate) saves:Mutex<std::collections::HashMap<String,Value>> }

pub(crate) fn reserve_delivery(dispatched:&Mutex<HashSet<String>>,key:&str)->Result<(),Fault>{
    let mut keys=dispatched.lock().map_err(|_|fault("review_delivery_unavailable",503))?;
    if keys.contains(key){return Err(fault("review_result_query_required",0));}
    if keys.len()>=1000{return Err(fault("review_delivery_limit",503));}
    keys.insert(key.to_owned());Ok(())
}

#[derive(Debug, Deserialize)]
#[serde(tag="operation",rename_all="snake_case",deny_unknown_fields)]
pub enum ReadRequest {
    LeadFusion {country_code:String, mode:String, text:Option<String>, region:Option<String>, industry:Option<String>,
        status:Option<String>, min_value:Option<u8>, location_precision:Option<String>, bbox:Option<String>,
        limit:Option<u8>, offset:Option<u32>},
    LeadFusionDetail{id:String},
    FusionRelationship{candidate_id:String,place_id:String},
    FusionRelationshipOperation{candidate_id:String,place_id:String,id:String},
    FormalLeads{country_code:String,text:Option<String>,offset:Option<u32>,limit:Option<u8>,business_profiles:Option<bool>,
        converted_only:Option<bool>,map_search:Option<bool>,industry:Option<String>,ids:Option<Vec<String>>,
        stage:Option<FollowUpStage>,priority:Option<FollowUpPriority>,sort:Option<FollowUpSort>},
    FormalLead{id:String}, FormalLeadAdmission{id:String}, FormalLeadOperation{id:String},
    FormalLeadCompletionPlan{id:String,region:String,industry:String},
    FormalBatchAdmission{}, FormalBatchAdmissionOperation{id:String},
    FormalFollowups{id:String,offset:Option<u32>,limit:Option<u8>}, FormalFollowupOperation{id:String},
    FusionScoring{}, FusionScoringOperation{id:String}, FusionScoringRecomputeOperation{id:String},
    FusionScoreHistory{id:String}, FormalDestinations{},
    AcraCandidates {status:Option<AcraReviewStatus>,since:Option<String>,shard:Option<AcraShard>,offset:Option<u32>,
        batch_id:Option<String>,code:Option<String>,uen:Option<String>,name:Option<String>,product:Option<String>,
        side:Option<AcraIndustrySide>},
    AcraCandidate{id:String}, AcraCandidateReviewReceipt{id:String,operation_id:String},
    AcraBatchCatalog {}, AcraBatchStatus {}, AcraWideStatus {}, AcraBatchPreview {shards:Vec<AcraShard>,codes:Vec<String>,selection:AcraIndustrySide,records:u8},
    Health {}, Session {}, Leads {provider:Option<LeadProvider>,country_code:Option<String>,text:Option<String>,offset:Option<u32>,region:Option<String>,industry:Option<String>,review_status:Option<String>,sort_by:Option<String>,sort_order:Option<String>},
    Lead{id:String}, Evidence{id:String}, Suggestions{id:String}, Places{id:String,offset:Option<u32>}, MapPlaces{provider:MapProvider,country_code:Option<String>,offset:Option<u32>},
    RegistrationHistory{id:String,offset:Option<u32>}, ReviewCapabilities{id:String}, ReviewOperation{id:String,operation_id:String}, Reviews {offset:Option<u32>}, Relationships {offset:Option<u32>}, Plans {offset:Option<u32>}, Plan{id:String},
    History {offset:Option<u32>,plan_id:Option<String>}, Run{id:String}, WorkerAuthorization{id:String}, Logs{execution_id:Option<String>,after_id:Option<u64>}, Budget {},
    OwnerDesktopStatus {}, DesktopBudget {dimension:BudgetDimension,key:Option<String>}, RunExecutionEvidence {id:String},
    ExportCapabilities {}, Exports{offset:Option<u32>}, ExportHistory{offset:Option<u32>}, ExportDetail{id:String}, ExportAudit{id:String}, ExportOperation{operation_id:String},
}

#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all="snake_case")]
pub enum BudgetDimension { Company, Provider, Account, Dataset, Country, Region, Employee, Grant, GrantRevision, Task, Run, Plan, Usage, Operation }

#[derive(Debug, Deserialize)]
#[serde(rename_all="snake_case")]
pub enum MapProvider { Osm, Overture }
#[derive(Debug, Deserialize)]
#[serde(rename_all="snake_case")]
pub enum LeadProvider { SgAcra, Osm, Overture, All }

#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all="snake_case")]
pub enum ReviewAction { Confirm, Reject, Defer, Undo }
#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all="snake_case")]
pub enum FusionRelationshipAction { Confirm, Reject, Revoke }
#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all="snake_case")]
pub enum ReviewDimension { Industry, Production, Factory }
#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all="snake_case")]
pub enum RightsStatus { Permitted, Unknown, Denied, ContractRequired }
#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all="snake_case")]
pub enum AcraReviewStatus { Pending, EvidenceUsable, Rejected, NeedsSupplement }
#[derive(Debug, Deserialize, Serialize)]
pub enum AcraShard { A,B,C,D,E,F,G,H,I,J,K,L,M,N,O,P,Q,R,S,T,U,V,W,X,Y,Z,Others }
#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all="snake_case")]
pub enum AcraIndustrySide { Primary, Secondary, Either }
#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all="snake_case")]
pub enum AcraDecision { EvidenceUsable, Rejected, NeedsSupplement, Undo }
#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all="snake_case")]
pub enum FollowUpStage { New, Contacted, Qualifying, Waiting, Closed }
#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all="snake_case")]
pub enum FollowUpPriority { Low, Normal, High }
#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all="snake_case")]
pub enum FollowUpOutcome { InternalReview, ContactMade, NoReply, Meeting, Qualified, Closed }
#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all="snake_case")]
pub enum FollowUpSort { Newest, Priority }
#[derive(Debug, Deserialize)]
#[serde(tag="operation",rename_all="snake_case",deny_unknown_fields)]
pub enum WriteRequest { RegistrationReview { candidate_id:String, operation_id:String, expected_revision:String,
    action:ReviewAction, dimension:ReviewDimension, reason:String, evidence_url:Option<String>,
    rights_status:RightsStatus, rights_basis:String },
    FormalLeadAdmit {id:String,operation_id:String,expected_revision:String,confirmed:bool},
    FormalBatchAdmit {operation_id:String,expected_revision:String,confirmed:bool},
    FormalFollowupRecord {id:String,operation_id:String,expected_revision:String,stage:FollowUpStage,
        priority:FollowUpPriority,outcome:FollowUpOutcome,next_followup_on:Option<String>},
    FusionRelationshipReview {candidate_id:String,place_id:String,operation_id:String,expected_revision:String,
        action:FusionRelationshipAction,evidence_url:Option<String>,attested:Option<bool>},
    FusionScoringSave {operation_id:String,expected_revision:String,rules:Value},
    FusionScoringRecompute {operation_id:String,expected_revision:String},
    AcraCandidateReview { candidate_id:String,operation_id:String,expected_revision:String,decision:AcraDecision,reason:String } }

fn scoring_revision(revision:&str)->bool {
    revision.split_once('+').is_some_and(|(name,hash)|
        !name.is_empty() && name.len()<=64 && name.as_bytes()[0].is_ascii_alphanumeric()
        && name.bytes().all(|c|c.is_ascii_lowercase()||c.is_ascii_digit()||b".-".contains(&c))
        && hash.len()==12 && hash.bytes().all(|c|c.is_ascii_digit()||(b'a'..=b'f').contains(&c)))
}

fn write_payload(request:&WriteRequest)->Result<(String,String,String,Value),Fault> {
    if let WriteRequest::FusionRelationshipReview{candidate_id,place_id,operation_id,expected_revision,action,evidence_url,attested}=request {
        identifier(operation_id)?;
        let path=fusion_relationship_path(candidate_id,place_id)?;
        let confirm=matches!(action,FusionRelationshipAction::Confirm);
        let evidence_ok=if confirm { *attested==Some(true) && evidence_url.as_ref().is_some_and(|url|
            url.starts_with("https://")&&url.chars().count()<=1000&&!url.chars().any(char::is_whitespace))
        }else{attested.is_none()&&evidence_url.is_none()};
        if !evidence_ok || expected_revision.len()!=64 || !expected_revision.bytes().all(|c|c.is_ascii_digit()||(b'a'..=b'f').contains(&c)) {
            return Err(fault("invalid_input",422));
        }
        return Ok((path,operation_id.clone(),expected_revision.clone(),serde_json::json!({
            "action":action,"evidence_url":evidence_url,"attested":attested
        })));
    }
    if let WriteRequest::FusionScoringSave{operation_id,expected_revision,rules}=request {
        identifier(operation_id)?;
        if !scoring_revision(expected_revision) || !rules.is_object() || rules.to_string().len()>6000 {return Err(fault("invalid_input",422));}
        return Ok(("/v1/lead-fusion/scoring".into(),operation_id.clone(),expected_revision.clone(),rules.clone()));
    }
    if let WriteRequest::FusionScoringRecompute{operation_id,expected_revision}=request {
        identifier(operation_id)?;
        if !scoring_revision(expected_revision) {return Err(fault("invalid_input",422));}
        return Ok(("/v1/lead-fusion/scoring/recompute".into(),operation_id.clone(),expected_revision.clone(),serde_json::json!({})));
    }
    if let WriteRequest::FormalLeadAdmit{id,operation_id,expected_revision,confirmed}=request {
        identifier(id)?;identifier(operation_id)?;
        if !confirmed || expected_revision.len()!=64 || !expected_revision.bytes().all(|c|c.is_ascii_digit() || (b'a'..=b'f').contains(&c)) {
            return Err(fault("invalid_input",422));
        }
        return Ok((format!("/v1/formal-leads/{id}/admit"),operation_id.clone(),expected_revision.clone(),
            serde_json::json!({"confirmed":true})));
    }
    if let WriteRequest::FormalBatchAdmit{operation_id,expected_revision,confirmed}=request {
        identifier(operation_id)?;
        if !confirmed || expected_revision.len()!=64 || !expected_revision.bytes().all(|c|c.is_ascii_digit() || (b'a'..=b'f').contains(&c)) {
            return Err(fault("invalid_input",422));
        }
        return Ok(("/v1/formal-leads/batch-admission".into(),operation_id.clone(),expected_revision.clone(),
            serde_json::json!({"confirmed":true})));
    }
    if let WriteRequest::FormalFollowupRecord{id,operation_id,expected_revision,stage,priority,outcome,next_followup_on}=request {
        identifier(id)?;identifier(operation_id)?;
        if expected_revision.len()!=64 || !expected_revision.bytes().all(|c|c.is_ascii_digit() || (b'a'..=b'f').contains(&c)) ||
            next_followup_on.as_ref().is_some_and(|value| chrono::NaiveDate::parse_from_str(value,"%Y-%m-%d")
                .map_or(true,|date| date.format("%Y-%m-%d").to_string()!=*value)) {
            return Err(fault("invalid_input",422));
        }
        return Ok((format!("/v1/formal-leads/{id}/followups"),operation_id.clone(),expected_revision.clone(),
            serde_json::json!({"stage":stage,"priority":priority,"outcome":outcome,"next_followup_on":next_followup_on})));
    }
    let WriteRequest::RegistrationReview{candidate_id,operation_id,expected_revision,action,dimension,reason,evidence_url,rights_status,rights_basis}=request else {
        let WriteRequest::AcraCandidateReview{candidate_id,operation_id,expected_revision,decision,reason}=request else { unreachable!() };
        identifier(candidate_id)?;identifier(operation_id)?;
        if expected_revision!="0" {identifier(expected_revision)?;}
        if reason.trim().is_empty()||reason.chars().count()>1000{return Err(fault("invalid_input",422));}
        return Ok((format!("/v1/acra-candidates/{candidate_id}/review"),operation_id.clone(),expected_revision.clone(),
            serde_json::json!({"decision":decision,"reason":reason})));
    };
    identifier(candidate_id)?;identifier(operation_id)?;
    if expected_revision!="0" {identifier(expected_revision)?;}
    if reason.is_empty() || reason.chars().count()>1000 || rights_basis.chars().count()>500 || evidence_url.as_ref().is_some_and(|s|s.len()>2048) {return Err(fault("invalid_input",422));}
    Ok((format!("/v1/reviews/registrations/{candidate_id}"),operation_id.clone(),expected_revision.clone(),
        serde_json::json!({"action":action,"dimension":dimension,"reason":reason,"evidence_url":evidence_url,"rights_status":rights_status,"rights_basis":rights_basis})))
}

pub(crate) fn identifier(id:&str)->Result<&str,Fault> {
    if uuid::Uuid::parse_str(id).map(|v|v.to_string()==id).unwrap_or(false) { Ok(id) }
    else { Err(fault("invalid_identifier",422)) }
}

pub(crate) fn page_offset(query:&mut Vec<(String,String)>,offset:Option<u32>)->Result<(),Fault>{
    let offset=offset.unwrap_or(0);if offset>10000{return Err(fault("invalid_offset",422));}
    query.push(("offset".into(),offset.to_string()));Ok(())
}

fn acra_code(code:&str)->Result<&str,Fault> {
    if code.len()==5 && code.bytes().all(|c|c.is_ascii_digit()) {Ok(code)}
    else {Err(fault("invalid_input",422))}
}

fn fusion_limit(query:&mut Vec<(String,String)>,limit:Option<u8>)->Result<(),Fault>{
    let limit=limit.unwrap_or(30);
    if !(1..=100).contains(&limit) {return Err(fault("invalid_input",422));}
    query.push(("limit".into(),limit.to_string()));Ok(())
}

pub fn endpoint(request:&ReadRequest)->Result<(String,Vec<(String,String)>),Fault> {
    let mut query=vec![];
    let path=match request {
        ReadRequest::LeadFusion{country_code,mode,text,region,industry,status,min_value,location_precision,bbox,limit,offset}=>{
            if country_code!="SG" || !matches!(mode.as_str(),"map_first"|"registry_first")
                || min_value.is_some_and(|n|n>100) {return Err(fault("invalid_input",422));}
            page_offset(&mut query,*offset)?;fusion_limit(&mut query,*limit)?;
            query.push(("country_code".into(),country_code.clone()));
            query.push(("mode".into(),mode.clone()));
            for (name,value,max) in [("text",text,200),("region",region,100),("industry",industry,100),
                    ("status",status,40),("location_precision",location_precision,40),("bbox",bbox,120)] {
                if let Some(value)=value {
                    if value.chars().count()>max {return Err(fault("invalid_input",422));}
                    query.push((name.into(),value.clone()));
                }
            }
            if let Some(n)=min_value {query.push(("min_value".into(),n.to_string()));}
            "/v1/lead-fusion".into()
        },
        ReadRequest::LeadFusionDetail{id}=>format!("/v1/lead-fusion/{}",identifier(id)?),
        ReadRequest::FusionRelationship{candidate_id,place_id}=>fusion_relationship_path(candidate_id,place_id)?,
        ReadRequest::FusionRelationshipOperation{candidate_id,place_id,id}=>
            format!("{}/operations/{}",fusion_relationship_path(candidate_id,place_id)?,identifier(id)?),
        ReadRequest::FormalLeads{country_code,text,offset,limit,stage,priority,sort,business_profiles,
            converted_only,map_search,industry,ids}=>{
            if country_code!="SG" {return Err(fault("invalid_country",422));}
            if *business_profiles == Some(true) {
                let start=offset.unwrap_or(0);
                if start>i32::MAX as u32 {return Err(fault("invalid_offset",422));}
                query.push(("offset".into(),start.to_string()));
                query.push(("business_profiles".into(), "true".into()));
                if *converted_only==Some(true) {query.push(("converted_only".into(),"true".into()));}
                if *map_search==Some(true) {query.push(("map_search".into(),"true".into()));}
                if let Some(value)=industry {
                    if value.chars().count()>500 {return Err(fault("invalid_input",422));}
                    query.push(("industry".into(),value.clone()));
                }
                if let Some(list)=ids {
                    if list.is_empty() || list.len()>100 {return Err(fault("invalid_input",422));}
                    for id in list { identifier(id)?; }
                    query.push(("ids".into(),list.join(",")));
                }
            } else {
                if converted_only.is_some() || map_search.is_some() || industry.is_some() || ids.is_some() {
                    return Err(fault("invalid_input",422));
                }
                page_offset(&mut query,*offset)?;
            }
            fusion_limit(&mut query,*limit)?;
            if let Some(text)=text {
                if text.chars().count()>300 {return Err(fault("invalid_input",422));}
                query.push(("text".into(),text.clone()));
            }
            for (name,value) in [("stage",serde_json::to_value(stage).ok()),("priority",serde_json::to_value(priority).ok()),
                                 ("sort",serde_json::to_value(sort).ok())] {
                if let Some(Value::String(value))=value {query.push((name.into(),value));}
            }
            "/v1/formal-leads".into()
        },
        ReadRequest::FormalLead{id}=>format!("/v1/formal-leads/{}",identifier(id)?),
        ReadRequest::FormalLeadAdmission{id}=>format!("/v1/formal-leads/{}/admission",identifier(id)?),
        ReadRequest::FormalLeadCompletionPlan{id,region,industry}=>{
            for (name,value) in [("region",region),("industry",industry)] {
                if value.is_empty() || value.chars().count()>100 || value.chars().any(char::is_control) {
                    return Err(fault("invalid_input",422));
                }
                query.push((name.into(),value.clone()));
            }
            return Ok((format!("/v1/formal-leads/{}/admission",identifier(id)?),query));
        },
        ReadRequest::FormalLeadOperation{id}=>format!("/v1/formal-leads/operations/{}",identifier(id)?),
        ReadRequest::FormalBatchAdmission{}=>"/v1/formal-leads/batch-admission".into(),
        ReadRequest::FormalBatchAdmissionOperation{id}=>format!("/v1/formal-leads/batch-admission/operations/{}",identifier(id)?),
        ReadRequest::FormalFollowups{id,offset,limit}=>{
            page_offset(&mut query,*offset)?;fusion_limit(&mut query,*limit)?;
            format!("/v1/formal-leads/{}/followups",identifier(id)?)
        },
        ReadRequest::FormalFollowupOperation{id}=>format!("/v1/formal-leads/followup-operations/{}",identifier(id)?),
        ReadRequest::FormalDestinations{}=>"/v1/formal-leads/destinations".into(),
        ReadRequest::FusionScoring{}=>"/v1/lead-fusion/scoring".into(),
        ReadRequest::FusionScoringOperation{id}=>format!("/v1/lead-fusion/scoring/operations/{}",identifier(id)?),
        ReadRequest::FusionScoringRecomputeOperation{id}=>format!("/v1/lead-fusion/scoring/recompute/{}",identifier(id)?),
        ReadRequest::FusionScoreHistory{id}=>format!("/v1/lead-fusion/{}/score-history",identifier(id)?),
        ReadRequest::AcraCandidates{status,since,shard,offset,batch_id,code,uen,name,product,side}=>{
            page_offset(&mut query,*offset)?;
            if let Some(status)=status {query.push(("status".into(),serde_json::to_value(status).unwrap().as_str().unwrap().into()));}
            if let Some(since)=since {
                if chrono::NaiveDate::parse_from_str(since,"%Y-%m-%d").is_err(){return Err(fault("invalid_input",422));}
                query.push(("since".into(),since.clone()));
            }
            if let Some(shard)=shard {query.push(("shard".into(),format!("{shard:?}")));}
            if let Some(batch_id)=batch_id {query.push(("batch_id".into(),identifier(batch_id)?.into()));}
            if let Some(code)=code {query.push(("code".into(),acra_code(code)?.into()));}
            if let Some(uen)=uen {
                if !(9..=10).contains(&uen.len()) || !uen.bytes().all(|c| c.is_ascii_digit() || c.is_ascii_uppercase()){
                    return Err(fault("invalid_input",422));
                }
                query.push(("uen".into(),uen.clone()));
            }
            if let Some(name)=name{
                if name.chars().count()>120 || name.chars().any(char::is_control){
                    return Err(fault("invalid_input",422));
                }
                query.push(("name".into(),name.clone()));
            }
            if let Some(product)=product{
                if !matches!(product.as_str(),"超级粉煤灰"|"超级掺合料"|"管桩免压蒸掺合料"){
                    return Err(fault("invalid_input",422));
                }
                query.push(("product".into(),product.clone()));
            }
            if let Some(side)=side{
                let side=match side{
                    AcraIndustrySide::Primary=>"primary",
                    AcraIndustrySide::Secondary=>"secondary",
                    AcraIndustrySide::Either=>return Err(fault("invalid_input",422)),
                };
                query.push(("side".into(),side.into()));
            }
            "/v1/acra-candidates".into()
        },
        ReadRequest::AcraBatchCatalog{}=>"/v1/acra-batches/catalog".into(),
        ReadRequest::AcraBatchStatus{}=>"/v1/acra-batches/status".into(),
        ReadRequest::AcraWideStatus{}=>"/v1/acra-batches/wide".into(),
        ReadRequest::AcraBatchPreview{shards,codes,selection,records}=>{
            if !(1..=27).contains(&shards.len()) || !(1..=10).contains(&codes.len()) || !(1..=20).contains(records) {
                return Err(fault("invalid_input",422));
            }
            let codes=codes.iter().map(|v|acra_code(v)).collect::<Result<Vec<_>,_>>()?;
            query.push(("shards".into(),shards.iter().map(|v|format!("{v:?}")).collect::<Vec<_>>().join(",")));
            query.push(("codes".into(),codes.join(",")));
            let side=match selection {AcraIndustrySide::Primary=>"primary",AcraIndustrySide::Secondary=>"secondary",
                AcraIndustrySide::Either=>"either"};
            query.push(("match".into(),side.into()));
            query.push(("records".into(),records.to_string()));
            "/v1/acra-batches/preview".into()
        },
        ReadRequest::AcraCandidate{id}=>format!("/v1/acra-candidates/{}",identifier(id)?),
        ReadRequest::AcraCandidateReviewReceipt{id,operation_id}=>format!("/v1/acra-candidates/{}/review/{}",identifier(id)?,identifier(operation_id)?),
        ReadRequest::Health{}=>"/v1/health".into(),ReadRequest::Session{}=>"/v1/session".into(),
        ReadRequest::Leads{provider,country_code,text,offset,region,industry,review_status,sort_by,sort_order}=>{
            let offset=offset.unwrap_or(0);if offset>10000 {return Err(fault("invalid_offset",422));}
            query.extend([("limit".into(),"12".into()),("offset".into(),offset.to_string())]);
            let source=match provider {Some(LeadProvider::All)=>None,Some(LeadProvider::Osm)=>Some("osm"),Some(LeadProvider::Overture)=>Some("overture"),_=>Some("sg_acra")};
            if let Some(source)=source {query.push(("provider".into(),source.into()));}
            if let Some(country)=country_code {if country.len()!=2 || !country.bytes().all(|c|c.is_ascii_uppercase()){return Err(fault("invalid_country",422));}query.push(("country_code".into(),country.clone()));}
            if let Some(text)=text {if text.chars().count()>200{return Err(fault("invalid_text",422));}query.push(("text".into(),text.clone()));}
            for (name,value,max) in [("region",region,200),("industry",industry,120),("review_status",review_status,40)]{if let Some(value)=value{if value.chars().count()>max{return Err(fault("invalid_input",422));}if !value.is_empty(){query.push((name.into(),value.clone()));}}}
            if let Some(value)=sort_by{if !matches!(value.as_str(),"id"|"company_name"){return Err(fault("invalid_sort",422));}query.push(("sort_by".into(),value.clone()));}
            if let Some(value)=sort_order{if !matches!(value.as_str(),"asc"|"desc"){return Err(fault("invalid_sort",422));}query.push(("sort_order".into(),value.clone()));}
            "/v1/leads".into()
        },
        ReadRequest::Lead{id}=>format!("/v1/leads/{}",identifier(id)?),
        ReadRequest::Evidence{id}=>format!("/v1/leads/{}/evidence",identifier(id)?),
        ReadRequest::Suggestions{id}=>format!("/v1/leads/{}/suggestions",identifier(id)?),
        ReadRequest::Places{id,offset}=>{page_offset(&mut query,*offset)?;format!("/v1/leads/{}/places",identifier(id)?)},
        ReadRequest::MapPlaces{provider,country_code,offset}=>{page_offset(&mut query,*offset)?;if let Some(country)=country_code{if country.len()!=2||!country.bytes().all(|v|v.is_ascii_uppercase()){return Err(fault("invalid_country",422));}query.push(("country_code".into(),country.clone()));}query.push(("provider".into(),match provider{MapProvider::Osm=>"osm",MapProvider::Overture=>"overture"}.into()));"/v1/map/places".into()},
        ReadRequest::RegistrationHistory{id,offset}=>{page_offset(&mut query,*offset)?;format!("/v1/reviews/registrations/{}/history",identifier(id)?)},
        ReadRequest::ReviewCapabilities{id}=>format!("/v1/reviews/registrations/{}/capabilities",identifier(id)?),
        ReadRequest::ReviewOperation{id,operation_id}=>format!("/v1/reviews/registrations/{}/operations/{}",identifier(id)?,identifier(operation_id)?),
        ReadRequest::Reviews{offset}=>{if offset.unwrap_or(0)>10000{return Err(fault("invalid_offset",422));}query.push(("offset".into(),offset.unwrap_or(0).to_string()));"/v1/reviews".into()},ReadRequest::Relationships{offset}=>{page_offset(&mut query,*offset)?;"/v1/relationships".into()},
        ReadRequest::Plans{offset}=>{page_offset(&mut query,*offset)?;"/v1/worker/plans".into()},ReadRequest::Plan{id}=>format!("/v1/worker/plans/{}",identifier(id)?),
        ReadRequest::History{offset,plan_id}=>{page_offset(&mut query,*offset)?;if let Some(id)=plan_id{query.push(("plan_id".into(),identifier(id)?.into()));}"/v1/worker/history".into()},ReadRequest::Run{id}=>format!("/v1/worker/runs/{}",identifier(id)?),
        ReadRequest::WorkerAuthorization{id}=>{identifier(id.strip_prefix("m2_fixture_").or_else(||id.strip_prefix("m2_owner_")).ok_or_else(||fault("invalid_identifier",422))?)?;format!("/v1/worker/authorizations/{id}")},
        ReadRequest::Logs{execution_id,after_id}=>{if let Some(id)=execution_id{query.push(("execution_id".into(),identifier(id)?.into()));}query.push(("after_id".into(),after_id.unwrap_or(0).to_string()));"/v1/worker/logs".into()},
        ReadRequest::Budget{}=>"/v1/worker/budget".into(),
        ReadRequest::OwnerDesktopStatus{}=>return Ok(("/v1/owner/desktop-status".into(),query)),
        ReadRequest::DesktopBudget{dimension,key}=>{
            if let Some(value)=key {
                if value.is_empty() || value.len()>240 || !value.bytes().all(|c|c.is_ascii_alphanumeric()||b"-_.:/".contains(&c)) {return Err(fault("invalid_input",422));}
                query.push(("key".into(),value.clone()));
            } else if !matches!(dimension,BudgetDimension::Company) {return Err(fault("invalid_input",422));}
            let value=serde_json::to_value(dimension).map_err(|_|fault("invalid_input",422))?;
            query.push(("dimension".into(),value.as_str().ok_or_else(||fault("invalid_input",422))?.into()));
            return Ok(("/v1/worker/desktop-budget".into(),query));
        },
        ReadRequest::RunExecutionEvidence{id}=>return Ok((format!("/v1/worker/runs/{}/execution-evidence",identifier(id)?),query)),
        ReadRequest::ExportCapabilities{}=>"/v1/exports/capabilities".into(),
        ReadRequest::Exports{offset}|ReadRequest::ExportHistory{offset}=>{
            if offset.unwrap_or(0)>10000{return Err(fault("invalid_offset",422));}
            query.push(("offset".into(),offset.unwrap_or(0).to_string()));
            if matches!(request,ReadRequest::Exports{..}){"/v1/exports".into()}else{"/v1/exports/history".into()}
        },
        ReadRequest::ExportDetail{id}=>format!("/v1/exports/{}",identifier(id)?),
        ReadRequest::ExportAudit{id}=>format!("/v1/exports/{}/history",identifier(id)?),
        ReadRequest::ExportOperation{operation_id}=>format!("/v1/exports/operations/{}",identifier(operation_id)?),
    };
    if !query.iter().any(|(key,_)|key=="limit") && !matches!(request,ReadRequest::Leads{..}|ReadRequest::Health{}|ReadRequest::Session{}|ReadRequest::Lead{..}|ReadRequest::Evidence{..}|ReadRequest::Plan{..}|ReadRequest::Run{..}|ReadRequest::WorkerAuthorization{..}|ReadRequest::Budget{}|ReadRequest::Suggestions{..}|ReadRequest::ReviewCapabilities{..}|ReadRequest::ReviewOperation{..}|ReadRequest::ExportCapabilities{}|ReadRequest::ExportDetail{..}|ReadRequest::ExportOperation{..}) {query.push(("limit".into(),"100".into()));}
    Ok((path,query))
}

fn load_connection()->Result<Connection,String> {
    let path=PathBuf::from(std::env::var("VERDANTROCK_D13_CONFIG").map_err(|_|"connection_not_configured")?);
    let path=path.canonicalize().map_err(|_|"connection_config_unavailable")?;
    let parent=path.parent().ok_or("connection_config_invalid")?;
    if path.file_name().and_then(|v|v.to_str())!=Some("desktop-connection.json") || !parent.file_name().and_then(|v|v.to_str()).unwrap_or("").starts_with("d1_3_")
        || parent.parent().and_then(|p|p.file_name()).and_then(|v|v.to_str())!=Some("test_tmp") {return Err("isolated_config_required".into());}
    let bytes=std::fs::read(path).map_err(|_|"connection_config_unavailable")?;
    if bytes.len()>4096{return Err("connection_config_invalid".into());}
    let config:Connection=serde_json::from_slice(&bytes).map_err(|_|"connection_config_invalid")?;
    if !config.development_only || config.port<1024 || config.token.len()>256 || (!config.token.is_empty() && config.token.len()<32) {return Err("connection_config_invalid".into());}
    Ok(config)
}

impl Bridge {
    pub(crate) fn reserve_owner(&self,key:&str)->Result<(),Fault>{reserve_delivery(&self.dispatched,&format!("owner:{key}")).map_err(|e|if e.code=="review_result_query_required"{fault("owner_result_query_required",0)}else{e})}
    fn auth_token(&self)->Result<String,Fault>{
        if let Some(token)=crate::owner::preferred_bearer()?{return Ok(token);}
        Ok(self.connection.as_ref().map_err(|code|fault(code,503))?.token.clone())
    }
    pub(crate) async fn owner_transport(&self,body:Value,key:&[u8],bearer:Option<&str>,mutation:bool)->Result<Value,Fault>{
        let config=self.connection.as_ref().map_err(|code|fault(code,503))?;
        if !config.development_only{return Err(fault("isolation_required",503));}
        let bytes=serde_json::to_vec(&body).map_err(|_|fault("invalid_owner_payload",422))?;
        let signature=crate::owner::signature(key,&bytes);
        let mut request=self.client.post(format!("http://127.0.0.1:{}/v1/owner/control",config.port)).header("Content-Type","application/json").header("X-Owner-Host-Signature",signature).body(bytes);
        if let Some(token)=bearer{request=request.bearer_auth(token);}
        let mut response=request.send().await.map_err(|_|fault(if mutation{"owner_result_unknown"}else{"api_disconnected"},0))?;
        let status=response.status().as_u16();let mut bytes=Vec::new();
        while let Some(chunk)=response.chunk().await.map_err(|_|fault(if mutation{"owner_result_unknown"}else{"api_disconnected"},0))?{if bytes.len()+chunk.len()>524288{return Err(fault(if mutation{"owner_result_unknown"}else{"response_too_large"},502));}bytes.extend_from_slice(&chunk);}
        let value:Value=serde_json::from_slice(&bytes).map_err(|_|fault(if mutation{"owner_result_unknown"}else{"invalid_api_response"},502))?;
        if value["api_version"]!="lead-http.v1"||value.get("data").is_none()&&matches!(status,200|201|202){return Err(fault(if mutation{"owner_result_unknown"}else{"contract_mismatch"},502));}
        if !matches!(status,200|201|202){let code=value["error"]["code"].as_str().filter(|v|v.len()<=80&&v.bytes().all(|c|c.is_ascii_lowercase()||c.is_ascii_digit()||c==b'_')).unwrap_or("api_error");let mut error=fault(code,status);error.request_id=value["request_id"].as_str().filter(|id|id.len()<=80&&id.bytes().all(|c|c.is_ascii_alphanumeric()||c==b'-')).unwrap_or("").to_owned();return Err(error);}Ok(value)
    }
    pub fn new()->Self {Self {connection:load_connection(),dispatched:Mutex::new(HashSet::new()),saves:Mutex::new(std::collections::HashMap::new()),client:reqwest::Client::builder().no_proxy()
        .retry(reqwest::retry::never())
        .redirect(reqwest::redirect::Policy::none()).connect_timeout(Duration::from_secs(1))
        .timeout(Duration::from_secs(3)).build().expect("local HTTP client")}}
    pub(crate) async fn send(&self,path:&str,query:&[(String,String)],authenticated:bool,write:Option<(String,String,Value)>)->Result<Value,Fault> {
        let read_only = write.is_none();
        let config=self.connection.as_ref().map_err(|code|fault(code,503))?;
        let expires=chrono::DateTime::parse_from_rfc3339(&config.expires_at).map_err(|_|fault("connection_config_invalid",503))?;
        if expires<=chrono::Utc::now(){return Err(fault("development_session_expired",401));}
        let url=format!("http://127.0.0.1:{}{}",config.port,path);
        let mut request=if let Some((key,revision,body))=write {
            if path=="/v1/me/profile" || path=="/v1/auth/logout" || path=="/v1/me/sessions/revoke"
                || path.strip_prefix("/v1/notifications/").and_then(|p|p.strip_suffix("/read")).is_some_and(|id|identifier(id).is_ok()) {
                if !config.system_writes{return Err(fault("system_writes_disabled",403));}
                let request=if path=="/v1/me/profile"{self.client.put(url)}else{self.client.post(url)};
                request.header("X-Desktop-Receipt","system.v1").header("If-Match",format!("\"{revision}\""))
                    .header("Idempotency-Key",key).json(&body)
            }else if path.starts_with("/v1/material/") {
                self.ensure_material_write()?;
                let mut request=if revision.is_empty()||path.ends_with("/versions"){self.client.post(url)}else{self.client.put(url)};
                if !revision.is_empty(){request=request.header("If-Match",format!("\"{revision}\""));}
                request.header("Idempotency-Key",key).json(&body)
            }else if path.starts_with("/v1/crm/") {
                if !config.crm_writes{return Err(fault("crm_writes_disabled",403));}
                let update=["/v1/crm/customers/","/v1/crm/opportunities/"].iter().any(|prefix|path.strip_prefix(prefix).is_some_and(|id|identifier(id).is_ok()));
                let mut request=if update{self.client.put(url)}else{self.client.post(url)};
                if !revision.is_empty(){request=request.header("If-Match",format!("\"{revision}\""));}
                request.header("Idempotency-Key",key).json(&body)
            }else if path=="/v1/configurations"||path=="/v1/configurations/batch"||path.strip_prefix("/v1/configurations/").is_some_and(|id|identifier(id).is_ok()) {
                if !config.configuration_writes{return Err(fault("configuration_writes_disabled",403));}
                let mut request=if revision.is_empty(){self.client.post(url)}else{self.client.put(url).header("If-Match",format!("\"{revision}\""))};
                request=request.header("Idempotency-Key",key).json(&body);request
            }else if path.starts_with("/v1/collection-control/") || path.starts_with("/v1/experience/") || path.starts_with("/v1/reviews/relationships/") || path.starts_with("/v1/worker/") || path=="/v1/publications" || path.starts_with("/v1/publications/") || path=="/v1/authorization-requests" || path.starts_with("/v1/authorization-requests/") {
                let owner_gate = config.review_writes && path=="/v1/collection-control/emergency"
                    && body.get("provider").and_then(Value::as_str)==Some("*");
                if !(config.control_writes || owner_gate || (config.synthetic_collection_writes && path.starts_with("/v1/collection-control/"))){return Err(fault("control_writes_disabled",403));}
                let update=path.strip_prefix("/v1/worker/plans/").is_some_and(|id|identifier(id).is_ok());
                let mut request=if update{self.client.put(url)}else{self.client.post(url)};
                if !revision.is_empty(){request=request.header("If-Match",format!("\"{revision}\""));}
                request.header("Idempotency-Key",key).json(&body)
            }else if path.strip_prefix("/v1/lead-fusion/relationships/").and_then(|p|p.split_once('/'))
                .is_some_and(|(candidate,place)|identifier(candidate).is_ok()&&identifier(place).is_ok())
                || path.strip_prefix("/v1/acra-candidates/").and_then(|value|value.strip_suffix("/review"))
                .is_some_and(|id|identifier(id).is_ok()) {
                // Dedicated server-side Owner review permission, independent of legacy review/CRM flags.
                self.client.post(url).header("Idempotency-Key",key).header("If-Match",format!("{revision:?}")).json(&body)
            }else if path=="/v1/exports" {
                if !config.export_writes{return Err(fault("export_writes_disabled",403));}
                self.client.post(url).header("Idempotency-Key",key).json(&body)
            }else{
                if !config.review_writes{return Err(fault("review_writes_disabled",403));}
                self.client.post(url).header("Idempotency-Key",key).header("If-Match",format!("\"{revision}\"")).json(&body)
            }
        } else {self.client.get(url).query(query)};
        if authenticated {let token=self.auth_token()?;if !token.is_empty(){request=request.bearer_auth(token);}}
        // These local operations resolve current evidence across the registry and map stores.
        if matches!(path, "/v1/bca-collection/summary" | "/v1/bca-collection" | "/v1/worker/history" | "/v1/myhijau"
            | "/v1/collection-control/emergency" | "/v1/lead-refresh" | "/v1/cidb" | "/v1/malaysia-leads" | "/v1/cream" | "/v1/vietnam" | "/v1/china"
            | "/v1/worker/plans" | "/v1/experience/summary" | "/v1/experience/collection-records" | "/v1/lead-fusion" | "/v1/formal-leads"
            | "/v1/enterprise-map" | "/v1/enterprise-map/layer" | "/v1/enterprise-map/navigation"
            | "/v1/enterprise-map/navigation/review" | "/v1/enterprise-map/route" | "/v1/enterprise-map/places"
            | "/v1/crm/agenda" | "/v1/crm/stats" | "/v1/crm/customers" | "/v1/crm/lead-links" | "/v1/crm/lead-links/preview"
            | "/v1/crm/schema" | "/v1/crm/lead-links/status")
            || path.starts_with("/v1/worker/") || path.starts_with("/v1/experience/") || path.starts_with("/v1/acra-")
            || path.starts_with("/v1/lead-fusion/") || path.starts_with("/v1/formal-leads/")
            || path.strip_prefix("/v1/crm/customers/").is_some_and(|id| identifier(id).is_ok()) {
            let evidence_read = path.starts_with("/v1/lead-fusion") || path.starts_with("/v1/enterprise-map") ||
                (read_only && path.starts_with("/v1/formal-leads"));
            request = request.timeout(Duration::from_secs(if evidence_read {45}else{20}));
        }
        let mut response=request.send().await.map_err(|e|fault(if e.is_connect(){"api_disconnected"}else if e.is_timeout(){"api_timeout"}else{"api_disconnected"},0))?;
        let status=response.status().as_u16();
        let mut bytes=Vec::new();
        while let Some(chunk)=response.chunk().await.map_err(|e|fault(if e.is_timeout(){"api_timeout"}else{"api_disconnected"},0))? {
            let limit = if path=="/v1/enterprise-map/route" || path=="/v1/enterprise-map" ||
                (read_only && matches!(path,"/v1/malaysia-leads"|"/v1/vietnam"|"/v1/china"|"/v1/enterprise-map"|"/v1/enterprise-map/layer"))
                {8*1024*1024}else{524288};
            if bytes.len()+chunk.len()>limit{return Err(fault("response_too_large",502));}bytes.extend_from_slice(&chunk);
        }
        let value:Value=serde_json::from_slice(&bytes).map_err(|_|fault("invalid_api_response",502))?;
        if value["api_version"]!="lead-http.v1"{return Err(fault("contract_mismatch",502));}
        if !matches!(status,200|201|202) {
            let code=value["error"]["code"].as_str().unwrap_or("api_error");
            let code=if code.len()<=80 && code.bytes().all(|c|c.is_ascii_lowercase()||c.is_ascii_digit()||c==b'_'){code}else{"api_error"};
            let request_id=value["request_id"].as_str().filter(|v|uuid::Uuid::parse_str(v).is_ok()).unwrap_or("");
            let fields=value["error"]["fields"].as_array().map(|items|items.iter().filter_map(|v|v.as_str())
                .filter(|v|v.len()<=100&&v.bytes().all(|c|c.is_ascii_lowercase()||c.is_ascii_digit()||c==b'_'||c==b'.')).take(10).map(String::from).collect()).unwrap_or_default();
            return Err(Fault{status,code:code.into(),request_id:request_id.into(),fields});
        }
        if value.get("data").is_none() || value["request_id"].as_str().is_none(){return Err(fault("invalid_api_response",502));}
        Ok(value)
    }
    pub async fn read(&self,request:ReadRequest)->Result<Value,Fault> {
        let (path,query)=endpoint(&request)?;
        let health=self.isolated_health().await?;
        if matches!(request,ReadRequest::Health{}){return Ok(health);}
        let mut reply=self.send(&path,&query,true,None).await?;
        // The checked health response belongs to this same connection and read.
        if matches!(request,ReadRequest::Session{}) {
            reply["desktop_health"]=health["data"].clone();
        }
        Ok(reply)
    }
    pub(crate) async fn isolated_health(&self)->Result<Value,Fault>{
        let health=self.send("/v1/health",&[],false,None).await?;
        let d=&health["data"];
        if d["lead_contract"]!="lead-collection.v1" || d["worker_contract"]!="lead-worker.v1" || d["api_version"]!="lead-http.v1" {return Err(fault("contract_mismatch",502));}
        if d["mode"]!="development" || d["real_network_enabled"]!=false {return Err(fault("isolation_required",503));}
        Ok(health)
    }
    pub async fn write(&self,request:WriteRequest)->Result<Value,Fault>{
        let (path,key,revision,body)=write_payload(&request)?;
        // Tauri may fall back from custom-protocol IPC to postMessage during reload.
        // Even that duplicate delivery must query a receipt instead of sending POST again.
        reserve_delivery(&self.dispatched,&key)?;
        self.isolated_health().await?;
        self.send(&path,&[],true,Some((key,revision,body))).await
    }
    pub(crate) fn reserve_control(&self,key:&str)->Result<(),Fault>{
        reserve_delivery(&self.dispatched,&format!("control:{key}")).map_err(|e|if e.code=="review_result_query_required"{fault("control_result_query_required",0)}else{e})
    }
    pub(crate) fn csv_identity_fingerprint(&self)->Result<String,Fault>{
        use sha2::{Digest,Sha256};
        let c=self.connection.as_ref().map_err(|code|fault(code,503))?;
        Ok(format!("{:x}",Sha256::digest(format!("{}:{}:{}:{}:{}",c.port,c.token,c.expires_at,c.development_only,c.control_writes).as_bytes())))
    }
    pub(crate) fn ensure_csv_write(&self)->Result<(),Fault>{
        let config=self.connection.as_ref().map_err(|code|fault(code,503))?;
        if !config.control_writes{return Err(fault("control_writes_disabled",403));}
        let expires=chrono::DateTime::parse_from_rfc3339(&config.expires_at).map_err(|_|fault("connection_config_invalid",503))?;
        if expires<=chrono::Utc::now(){return Err(fault("development_session_expired",401));}Ok(())
    }
    pub(crate) async fn upload_acra_csv(&self,key:&str,metadata:&crate::acra_csv::Metadata,size:u64,sha:&str,body:reqwest::Body)->Result<Value,Fault>{
        self.ensure_csv_write()?;identifier(key)?;crate::acra_csv::checked_metadata(metadata)?;
        if size==0||size>crate::acra_csv::MAXIMUM{return Err(fault("file_size_invalid",422));}
        let config=self.connection.as_ref().map_err(|code|fault(code,503))?;
        let header=serde_json::to_string(metadata).map_err(|_|fault("invalid_csv_metadata",422))?;
        let url=format!("http://127.0.0.1:{}/v1/experience/acra-csv/receive",config.port);
        let mut response=self.client.post(url).bearer_auth(self.auth_token()?).header("Idempotency-Key",key)
            .header("Content-Type","text/csv").header("Content-Length",size).header("X-Content-SHA256",sha)
            .header("X-ACRA-CSV-Metadata",header).timeout(Duration::from_secs(150)).body(body)
            .send().await.map_err(|e|fault(if e.is_timeout(){"csv_result_unknown"}else{"api_disconnected"},0))?;
        let status=response.status().as_u16();let mut bytes=Vec::new();
        while let Some(chunk)=response.chunk().await.map_err(|_|fault("csv_result_unknown",0))?{
            if bytes.len()+chunk.len()>65536{return Err(fault("response_too_large",502));}bytes.extend_from_slice(&chunk);
        }
        let value:Value=serde_json::from_slice(&bytes).map_err(|_|fault("invalid_api_response",502))?;
        if value["api_version"]!="lead-http.v1"{return Err(fault("contract_mismatch",502));}
        if !matches!(status,200|201){let code=value["error"]["code"].as_str().filter(|v|v.len()<=80&&v.bytes().all(|c|c.is_ascii_lowercase()||c.is_ascii_digit()||c==b'_')).unwrap_or("api_error");return Err(fault(code,status));}
        if value["data"]["operation_id"]!=key||value["data"]["file_sha256"]!=sha||value["data"]["state"]!="PENDING_INDEPENDENT_SOURCE_REVIEW"{return Err(fault("csv_result_unknown",0));}
        Ok(value)
    }
    pub(crate) fn reserve_system(&self,key:&str)->Result<(),Fault>{
        reserve_delivery(&self.dispatched,&format!("system:{key}")).map_err(|e|if e.code=="review_result_query_required"{fault("system_result_query_required",0)}else{e})
    }
    pub(crate) fn reserve_export(&self,key:&str)->Result<(),Fault>{
        reserve_delivery(&self.dispatched,&format!("export:{key}")).map_err(|e|if e.code=="review_result_query_required"{fault("export_result_query_required",0)}else{e})
    }
    pub(crate) fn reserve_config(&self,key:&str)->Result<(),Fault>{
        reserve_delivery(&self.dispatched,&format!("configuration:{key}")).map_err(|e|if e.code=="review_result_query_required"{fault("configuration_result_query_required",0)}else{e})
    }
    pub(crate) fn reserve_crm(&self,key:&str)->Result<(),Fault>{
        reserve_delivery(&self.dispatched,&format!("crm:{key}")).map_err(|e|if e.code=="review_result_query_required"{fault("crm_result_query_required",0)}else{e})
    }
    pub(crate) fn ensure_material_write(&self)->Result<(),Fault>{
        let config=self.connection.as_ref().map_err(|code|fault(code,503))?;
        if !config.material_writes{return Err(fault("material_writes_disabled",403));}
        let expires=chrono::DateTime::parse_from_rfc3339(&config.expires_at).map_err(|_|fault("connection_config_invalid",503))?;
        if expires<=chrono::Utc::now(){return Err(fault("development_session_expired",401));}
        Ok(())
    }
    pub(crate) fn reserve_material(&self,key:&str)->Result<(),Fault>{
        reserve_delivery(&self.dispatched,&format!("material:{key}")).map_err(|e|if e.code=="review_result_query_required"{fault("material_result_query_required",0)}else{e})
    }
    /// Fixed audited binary endpoint. No caller-provided host, URL, method or local path.
    pub(crate) async fn download_material(&self,id:&str,revision:&str,key:&str)->Result<(Vec<u8>,String,String),Fault>{
        use sha2::{Digest,Sha256};
        identifier(id)?;identifier(revision)?;identifier(key)?;self.isolated_health().await?;
        let config=self.connection.as_ref().map_err(|code|fault(code,503))?;
        let mut response=self.client.get(format!("http://127.0.0.1:{}/v1/material/files/{id}/download",config.port))
            .query(&[("revision",revision)]).bearer_auth(self.auth_token()?).header("Idempotency-Key",key).send().await
            .map_err(|e|fault(if e.is_timeout(){"api_timeout"}else{"api_disconnected"},0))?;
        let status=response.status().as_u16();let headers=response.headers().clone();let mut bytes=vec![];
        while let Some(chunk)=response.chunk().await.map_err(|_|fault("api_timeout",0))?{
            if bytes.len()+chunk.len()>5*1024*1024{return Err(fault("response_too_large",502));}bytes.extend_from_slice(&chunk);
        }
        if status!=200{
            let value:Value=serde_json::from_slice(&bytes).map_err(|_|fault("invalid_api_response",502))?;
            let code=value["error"]["code"].as_str().filter(|v|v.len()<=80&&v.bytes().all(|c|c.is_ascii_lowercase()||c.is_ascii_digit()||c==b'_')).unwrap_or("api_error");
            return Err(Fault{status,code:code.into(),request_id:value["request_id"].as_str().filter(|v|uuid::Uuid::parse_str(v).is_ok()).unwrap_or("").into(),fields:vec![]});
        }
        let sha=format!("{:x}",Sha256::digest(&bytes));
        let mime=headers.get("content-type").and_then(|v|v.to_str().ok()).unwrap_or("").to_owned();
        let permitted=["application/pdf","application/vnd.openxmlformats-officedocument.wordprocessingml.document","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet","image/png","image/jpeg"];
        if bytes.is_empty()||!permitted.contains(&mime.as_str())||headers.get("x-file-id").and_then(|v|v.to_str().ok())!=Some(id)
            ||headers.get("x-content-revision").and_then(|v|v.to_str().ok())!=Some(revision)
            ||headers.get("x-operation-id").and_then(|v|v.to_str().ok())!=Some(key)
            ||headers.get("x-content-sha256").and_then(|v|v.to_str().ok())!=Some(sha.as_str()){
                return Err(fault("invalid_material_content",502));
        }
        Ok((bytes,sha,mime))
    }
    pub(crate) async fn download_csv(&self,id:&str,key:&str)->Result<(Vec<u8>,String),Fault>{self.download_typed_csv(id,key,false).await}
    pub(crate) async fn download_crm_csv(&self,id:&str,key:&str)->Result<(Vec<u8>,String),Fault>{self.download_typed_csv(id,key,true).await}
    async fn download_typed_csv(&self,id:&str,key:&str,crm:bool)->Result<(Vec<u8>,String),Fault>{
        use sha2::{Digest,Sha256};
        identifier(id)?;identifier(key)?;self.isolated_health().await?;
        let config=self.connection.as_ref().map_err(|code|fault(code,503))?;
        if crm&&!config.crm_writes{return Err(fault("crm_writes_disabled",403));}
        if !crm&&!config.export_writes{return Err(fault("export_writes_disabled",403));}
        let prefix=if crm{"/v1/crm/exports"}else{"/v1/exports"};
        let mut response=self.client.get(format!("http://127.0.0.1:{}{prefix}/{id}/download",config.port))
            .bearer_auth(self.auth_token()?).header("Idempotency-Key",key).send().await
            .map_err(|e|fault(if e.is_timeout(){"api_timeout"}else{"api_disconnected"},0))?;
        let status=response.status().as_u16();let headers=response.headers().clone();let mut bytes=vec![];
        while let Some(chunk)=response.chunk().await.map_err(|_|fault("api_timeout",0))?{
            if bytes.len()+chunk.len()>524288{return Err(fault("response_too_large",502));}bytes.extend_from_slice(&chunk);
        }
        if status!=200{
            let value:Value=serde_json::from_slice(&bytes).map_err(|_|fault("invalid_api_response",502))?;
            let code=value["error"]["code"].as_str().filter(|v|v.len()<=80&&v.bytes().all(|c|c.is_ascii_lowercase()||c.is_ascii_digit()||c==b'_')).unwrap_or("api_error");
            return Err(Fault{status,code:code.into(),request_id:value["request_id"].as_str().filter(|v|uuid::Uuid::parse_str(v).is_ok()).unwrap_or("").into(),fields:vec![]});
        }
        let sha=format!("{:x}",Sha256::digest(&bytes));
        if headers.get("x-export-id").and_then(|v|v.to_str().ok())!=Some(id)
            || headers.get("x-content-sha256").and_then(|v|v.to_str().ok())!=Some(sha.as_str())
            || !headers.get("content-type").and_then(|v|v.to_str().ok()).unwrap_or("").starts_with("text/csv")
            || !bytes.starts_with(&[0xef,0xbb,0xbf]) || std::str::from_utf8(&bytes).is_err(){return Err(fault("invalid_export_content",502));}
        Ok((bytes,sha))
    }
}

fn fusion_relationship_path(candidate_id:&str,place_id:&str)->Result<String,Fault>{
    Ok(format!("/v1/lead-fusion/relationships/{}/{}",identifier(candidate_id)?,identifier(place_id)?))
}

#[tauri::command]
pub async fn api_read(request:ReadRequest,state:tauri::State<'_,Bridge>)->Result<Value,Fault>{state.read(request).await}
#[tauri::command]
pub async fn api_review(request:WriteRequest,state:tauri::State<'_,Bridge>)->Result<Value,Fault>{state.write(request).await}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    #[test]
    fn daily_business_request_is_explicit_and_bounded() {
        let request = serde_json::from_value(json!({
            "operation":"formal_leads", "country_code":"SG","business_profiles":true, "limit":100
        })).unwrap();
        let (path,query)=endpoint(&request).unwrap();
        assert_eq!(path, "/v1/formal-leads");
        assert!(query.iter().any(|(key,value)| key=="business_profiles" && value=="true"));
    }
    #[test]
    fn lead_pages_do_not_override_the_requested_page_size() {
        for op in ["formal_leads","lead_fusion"] {
            let mut input=json!({"operation":op,"country_code":"SG","offset":30,"limit":30});
            if op=="lead_fusion"{input["mode"]=json!("map_first");}
            let req:ReadRequest=serde_json::from_value(input).unwrap();
            let (_,q)=endpoint(&req).unwrap();
            let limits:Vec<_>=q.iter().filter(|item|item.0=="limit").map(|item|item.1.as_str()).collect();
            assert_eq!(limits,vec!["30"]);
        }
    }
    #[test]
    fn formal_followups_use_fixed_routes_and_a_bounded_command() {
        let id="12345678-1234-4234-8234-123456789abc";
        let revision="d".repeat(64);
        let body=json!({"operation":"formal_followup_record","id":id,"operation_id":id,"expected_revision":revision,
            "stage":"waiting","priority":"high","outcome":"no_reply","next_followup_on":"2026-12-07"});
        let command=serde_json::from_value::<WriteRequest>(body.clone()).unwrap();
        let (path,key,etag,body_out)=write_payload(&command).unwrap();
        assert_eq!(path,format!("/v1/formal-leads/{id}/followups"));
        assert_eq!(key,id);assert_eq!(etag,revision);assert_eq!(body_out["outcome"],"no_reply");
        let mut invalid=body.clone();invalid["next_followup_on"]=json!("2026-02-30");
        assert!(write_payload(&serde_json::from_value::<WriteRequest>(invalid).unwrap()).is_err());
        let mut extra=body;extra["website"]=json!("https://unauthorized.invalid");
        assert!(serde_json::from_value::<WriteRequest>(extra).is_err());
        let read=serde_json::from_value::<ReadRequest>(json!({"operation":"formal_leads","country_code":"SG",
            "stage":"waiting","priority":"high","sort":"priority"})).unwrap();
        assert!(endpoint(&read).unwrap().1.contains(&("stage".into(),"waiting".into())));
        let history=serde_json::from_value::<ReadRequest>(json!({"operation":"formal_followups","id":id,"limit":10})).unwrap();
        assert_eq!(endpoint(&history).unwrap().0,format!("/v1/formal-leads/{id}/followups"));
        let receipt=serde_json::from_value::<ReadRequest>(json!({"operation":"formal_followup_operation","id":id})).unwrap();
        assert_eq!(endpoint(&receipt).unwrap().0,format!("/v1/formal-leads/followup-operations/{id}"));
    }

    #[test]
    fn formal_completion_uses_a_fixed_read_route_and_bounded_scope() {
        let id="12345678-1234-4234-8234-123456789abc";
        let body=json!({"operation":"formal_lead_completion_plan","id":id,
            "region":"sg_west_tile8","industry":"ready_mix_concrete_manufacturer"});
        let request=serde_json::from_value::<ReadRequest>(body.clone()).unwrap();
        let (path,query)=endpoint(&request).unwrap();
        assert_eq!(path,format!("/v1/formal-leads/{id}/admission"));
        assert_eq!(query,vec![("region".into(),"sg_west_tile8".into()),
                              ("industry".into(),"ready_mix_concrete_manufacturer".into())]);
        let mut invalid=body.clone();invalid["region"]=json!("a".repeat(101));
        assert!(endpoint(&serde_json::from_value::<ReadRequest>(invalid).unwrap()).is_err());
        let mut extra=body;extra["max_requests"]=json!(1);
        assert!(serde_json::from_value::<ReadRequest>(extra).is_err());
    }

    #[test]
    fn formal_batch_admission_has_fixed_routes_and_a_versioned_confirmation() {
        let id="123e4567-e89b-42d3-a456-426614174000";
        let revision="a".repeat(64);
        let body=json!({"operation":"formal_batch_admit","operation_id":id,
            "expected_revision":revision,"confirmed":true});
        let command=serde_json::from_value::<WriteRequest>(body.clone()).unwrap();
        let route="/v1/formal-leads/batch-admission";
        assert_eq!(write_payload(&command).unwrap(),(route.into(),id.into(),revision,json!({"confirmed":true})));
        let mut unconfirmed=body;
        unconfirmed["confirmed"]=json!(false);
        assert!(write_payload(&serde_json::from_value::<WriteRequest>(unconfirmed).unwrap()).is_err());
        assert_eq!(endpoint(&ReadRequest::FormalBatchAdmission{}).unwrap().0,route);
        assert_eq!(endpoint(&ReadRequest::FormalBatchAdmissionOperation{id:id.into()}).unwrap().0,
            format!("{route}/operations/{id}"));
    }
    #[test]
    fn scoring_batches_use_only_owner_loopback_paths() {
        let id="12345678-1234-4234-8234-123456789abc";
        let revision="sg-lead-score.v1+a0123456789b";
        let command=serde_json::from_value::<WriteRequest>(json!({"operation":"fusion_scoring_recompute",
            "operation_id":id,"expected_revision":revision})).unwrap();
        assert_eq!(write_payload(&command).unwrap(),("/v1/lead-fusion/scoring/recompute".into(),id.into(),revision.into(),json!({})));
        for (operation,path) in [("fusion_scoring_recompute_operation",format!("/v1/lead-fusion/scoring/recompute/{id}")),
                                 ("fusion_score_history",format!("/v1/lead-fusion/{id}/score-history"))] {
            let read=serde_json::from_value::<ReadRequest>(json!({"operation":operation,"id":id})).unwrap();
            assert_eq!(endpoint(&read).unwrap().0,path);
        }
        assert!(serde_json::from_value::<WriteRequest>(json!({"operation":"fusion_scoring_recompute",
            "operation_id":id,"expected_revision":revision,"actor":"untrusted"})).is_err());
    }
    #[test]
    fn acra_batch_and_candidate_filters_remain_bounded_to_loopback_paths() {
        let request=serde_json::from_value::<ReadRequest>(json!({
            "operation":"acra_batch_preview","shards":["A","Others"],"codes":["23951"],
            "selection":"either","records":20
        })).unwrap();
        let (path,query)=endpoint(&request).unwrap();
        assert_eq!(path,"/v1/acra-batches/preview");
        assert!(query.contains(&("shards".into(),"A,Others".into())));
        assert!(query.contains(&("match".into(),"either".into())));
        assert!(serde_json::from_value::<ReadRequest>(json!({"operation":"acra_candidates","shard":"*"})).is_err());
        let bad=serde_json::from_value::<ReadRequest>(json!({
            "operation":"acra_candidates","shard":"B","uen":"abc&offset=1"
        })).unwrap();
        assert!(endpoint(&bad).is_err());
        let search=serde_json::from_value::<ReadRequest>(json!({
            "operation":"acra_candidates","name":"Precast 50% & Supplies",
            "product":"管桩免压蒸掺合料","side":"secondary","offset":570
        })).unwrap();
        let (path,query)=endpoint(&search).unwrap();
        assert_eq!(path,"/v1/acra-candidates");
        assert!(query.contains(&("name".into(),"Precast 50% & Supplies".into())));
        assert!(query.contains(&("product".into(),"管桩免压蒸掺合料".into())));
        assert!(query.contains(&("side".into(),"secondary".into())));
    }
    #[test] fn d5_reads_use_fixed_paths_bounded_pages_and_optional_filters(){
        let id="12345678-1234-4234-8234-123456789abc";
        for (input,expected) in [
            (json!({"operation":"plans","offset":100}),"/v1/worker/plans".to_owned()),
            (json!({"operation":"history","offset":100,"plan_id":id}),"/v1/worker/history".to_owned()),
            (json!({"operation":"relationships","offset":100}),"/v1/relationships".to_owned()),
            (json!({"operation":"registration_history","id":id,"offset":100}),format!("/v1/reviews/registrations/{id}/history")),
            (json!({"operation":"places","id":id,"offset":100}),format!("/v1/leads/{id}/places")),
            (json!({"operation":"map_places","provider":"osm","offset":100}),"/v1/map/places".to_owned()),
            (json!({"operation":"map_places","provider":"overture","offset":100}),"/v1/map/places".to_owned()),
        ]{
            let (path,q)=endpoint(&serde_json::from_value::<ReadRequest>(input.clone()).unwrap()).unwrap();
            assert_eq!(path,expected);assert!(q.contains(&("offset".into(),"100".into())));assert!(q.contains(&("limit".into(),"100".into())));
            if input["operation"]=="history"{assert!(q.contains(&("plan_id".into(),id.into())));}
            if input["operation"]=="map_places"{assert!(q.contains(&("provider".into(),input["provider"].as_str().unwrap().into())));assert!(!q.iter().any(|(key,_)|key=="country_code"));}
            let mut large=input;large["offset"]=json!(10001);assert_eq!(endpoint(&serde_json::from_value::<ReadRequest>(large).unwrap()).unwrap_err().code,"invalid_offset");
        }
        for op in ["plans","history","relationships"]{
            let (_,q)=endpoint(&serde_json::from_value::<ReadRequest>(json!({"operation":op})).unwrap()).unwrap();
            assert!(q.contains(&("offset".into(),"0".into())));
        }
        for op in ["places","registration_history"]{assert!(endpoint(&serde_json::from_value::<ReadRequest>(json!({"operation":op,"id":id})).unwrap()).is_ok());}
        let authorization_id=format!("m2_fixture_{id}");
        let (path,q)=endpoint(&serde_json::from_value::<ReadRequest>(json!({"operation":"worker_authorization","id":authorization_id})).unwrap()).unwrap();
        assert_eq!(path,format!("/v1/worker/authorizations/m2_fixture_{id}"));assert!(q.is_empty());
        for invalid in [id.to_owned(),format!("other_fixture_{id}"),format!("m2_fixture_{id}/../plans"),"m2_fixture_../plans".into()]{
            assert_eq!(endpoint(&ReadRequest::WorkerAuthorization{id:invalid}).unwrap_err().code,"invalid_identifier");
        }
    }
    #[test] fn d5_read_surface_rejects_injection_identity_and_write_parameters(){
        let id="12345678-1234-4234-8234-123456789abc";
        for op in ["plans","history","relationships","registration_history","places","map_places","worker_authorization"]{
            let mut base=json!({"operation":op});
            if ["registration_history","places","worker_authorization"].contains(&op){base["id"]=json!(id);}
            if op=="map_places"{base["provider"]=json!("osm");}
            for (key,value) in [("url",json!("http://evil")),("method",json!("POST")),("role",json!("admin")),("headers",json!({"Authorization":"forged"}))]{
                let mut input=base.clone();input[key]=value;assert!(serde_json::from_value::<ReadRequest>(input).is_err());
            }
        }
        let scoped=serde_json::from_value::<ReadRequest>(json!({"operation":"map_places","provider":"osm","country_code":"SG"})).unwrap();
        assert!(endpoint(&scoped).unwrap().1.contains(&("country_code".into(),"SG".into())));
        let invalid=serde_json::from_value::<ReadRequest>(json!({"operation":"map_places","provider":"osm","country_code":"SG&country_code=US"})).unwrap();
        assert!(endpoint(&invalid).is_err());
        for provider in ["sg_acra","google_places","osm&country_code=US"]{
            let input=json!({"operation":"map_places","provider":provider});
            assert!(serde_json::from_value::<ReadRequest>(input).map(|r|endpoint(&r).is_err()).unwrap_or(true));
        }
        for input in [json!({"operation":"worker_authorization","id":"../plans"}),json!({"operation":"history","plan_id":"../plans"})]{
            assert!(endpoint(&serde_json::from_value::<ReadRequest>(input).unwrap()).is_err());
        }
    }
    #[test] fn controls_cannot_dispatch_arbitrary_methods_or_cross_domain_actions(){
        use crate::controls::{ControlRequest,route};
        assert!(serde_json::from_value::<ControlRequest>(json!({"operation":"fetch","url":"http://evil"})).is_err());
        let id="12345678-1234-4234-8234-123456789abc";
        for (op,action) in [("plan_action","handoff"),("run_action","enable"),("publication_action","trigger")]{
            let mut value=json!({"operation":op,"id":id,"operation_id":id,"expected_revision":"a".repeat(64),"action":action});
            if op=="publication_action"{value["body"]=json!({});}
            assert!(route(&serde_json::from_value::<ControlRequest>(value).unwrap()).is_err());
        }
        let r:ControlRequest=serde_json::from_value(json!({"operation":"plan_action","id":id,"operation_id":id,"expected_revision":"a".repeat(64),"action":"pause"})).unwrap();
        assert_eq!(route(&r).unwrap().0,format!("/v1/worker/plans/{id}/pause"));
    }
    #[test] fn configuration_bridge_has_no_arbitrary_urls_roles_or_business_ids(){
        use crate::configurations::{ConfigRequest,route};
        for value in [json!({"operation":"create","operation_id":"x","body":{"kind":"country","value":{}},"id":"forged"}),json!({"operation":"fetch","url":"http://evil"}),json!({"operation":"delete","id":"x"}),json!({"operation":"publish","id":"x"})]{assert!(serde_json::from_value::<ConfigRequest>(value).is_err());}
        let r:ConfigRequest=serde_json::from_value(json!({"operation":"list","kind":"region","offset":100})).unwrap();
        let (path,query,_)=route(&r).unwrap();assert_eq!(path,"/v1/configurations");assert!(query.contains(&("kind".into(),"region".into())));
        let invalid:ConfigRequest=serde_json::from_value(json!({"operation":"update","operation_id":"12345678-1234-4234-8234-123456789abc","id":"12345678-1234-4234-8234-123456789abd","expected_revision":"../x","body":{"kind":"country","value":{}}})).unwrap();assert!(route(&invalid).is_err());
    }
    #[test] fn export_reads_use_closed_operations_not_a_url(){
        let request:ReadRequest=serde_json::from_value(json!({"operation":"export_capabilities"})).unwrap();
        assert_eq!(endpoint(&request).unwrap().0,"/v1/exports/capabilities");
        assert!(serde_json::from_value::<ReadRequest>(json!({"operation":"export_capabilities","url":"http://evil"})).is_err());
    }
    #[test] fn acra_candidate_transport_is_closed_and_uses_original_review_key(){
        let id="11111111-1111-4111-8111-111111111111";
        let request:ReadRequest=serde_json::from_value(json!({"operation":"acra_candidate_review_receipt","id":id,"operation_id":id})).unwrap();
        assert_eq!(endpoint(&request).unwrap().0,format!("/v1/acra-candidates/{id}/review/{id}"));
        let mut body=json!({"operation":"acra_candidate_review","candidate_id":id,"operation_id":id,
            "expected_revision":"0","decision":"evidence_usable","reason":"existing evidence"});
        let command:WriteRequest=serde_json::from_value(body.clone()).unwrap();
        let (path,key,revision,payload)=write_payload(&command).unwrap();
        assert_eq!(path,format!("/v1/acra-candidates/{id}/review"));
        assert_eq!(key,id);assert_eq!(revision,"0");assert_eq!(payload["decision"],"evidence_usable");
        body["actor"]=json!("worker");
        assert!(serde_json::from_value::<WriteRequest>(body).is_err());
    }
    #[test] fn fusion_relationship_keeps_ids_and_owner_evidence_scope(){
        let id="11111111-1111-4111-8111-111111111111";
        let place="22222222-2222-4222-8222-222222222222";
        let mut payload=json!({"operation":"fusion_relationship_review","candidate_id":id,
            "place_id":place,"operation_id":id,"expected_revision":"b".repeat(64),"action":"confirm",
            "evidence_url":"https://example.test/site","attested":true});
        let command:WriteRequest=serde_json::from_value(payload.clone()).unwrap();
        assert_eq!(write_payload(&command).unwrap().0,format!("/v1/lead-fusion/relationships/{id}/{place}"));
        payload["actor"]=json!("forged");
        assert!(serde_json::from_value::<WriteRequest>(payload).is_err());
        let route:ReadRequest=serde_json::from_value(json!({"operation":"fusion_relationship_operation",
            "candidate_id":id,"place_id":place,"id":id})).unwrap();
        assert_eq!(endpoint(&route).unwrap().0,format!("/v1/lead-fusion/relationships/{id}/{place}/operations/{id}"));
    }
    #[test] fn ipc_fallback_cannot_dispatch_the_same_write_twice(){
        let keys=Mutex::new(HashSet::new());assert!(reserve_delivery(&keys,"operation").is_ok());
        let error=reserve_delivery(&keys,"operation").unwrap_err();assert_eq!(error.code,"review_result_query_required");assert_eq!(error.status,0);
    }
    #[test] fn review_surface_excludes_sales_actor_headers_and_arbitrary_urls(){
        let base=json!({"operation":"registration_review","candidate_id":"a","operation_id":"b","expected_revision":"0","action":"defer","dimension":"industry","reason":"review","evidence_url":null,"rights_status":"unknown","rights_basis":""});
        for (key,value) in [("dimension",json!("sales")),("actor",json!("admin")),("url",json!("http://evil")),("method",json!("DELETE"))] {
            let mut input=base.clone();input[key]=value;assert!(serde_json::from_value::<WriteRequest>(input).is_err());
        }
        let value=serde_json::from_value::<WriteRequest>(base).unwrap();assert!(write_payload(&value).is_err());
    }
    #[test] fn renderer_cannot_supply_url_method_headers_or_write_operation(){
        for input in [json!({"operation":"fetch","url":"https://example.com"}),json!({"operation":"leads","url":"http://evil"}),json!({"operation":"session","token":"fake"}),json!({"operation":"plans","method":"POST"})]{assert!(serde_json::from_value::<ReadRequest>(input).is_err());}
    }
    #[test] fn d22_worker_authorization_accepts_only_named_prefixes_and_canonical_uuids(){
        for id in ["m2_fixture_12345678-1234-4234-8234-123456789abc","m2_owner_12345678-1234-4234-8234-123456789abc"]{
            let (path,query)=endpoint(&ReadRequest::WorkerAuthorization{id:id.into()}).unwrap();
            assert_eq!(path,format!("/v1/worker/authorizations/{id}"));assert!(query.is_empty());
        }
        for id in ["12345678-1234-4234-8234-123456789abc","m2_other_12345678-1234-4234-8234-123456789abc","m2_owner_../plans","m2_owner_12345678-1234-4234-8234-123456789ABC","m2_owner_m2_fixture_12345678-1234-4234-8234-123456789abc","m2_owner_12345678-1234-4234-8234-123456789abc?actor=fixture"]{
            assert_eq!(endpoint(&ReadRequest::WorkerAuthorization{id:id.into()}).unwrap_err().code,"invalid_identifier");
        }
    }
    #[test] fn rejects_identifier_traversal_and_large_pages(){
        assert!(endpoint(&ReadRequest::Lead{id:"../worker/budget".into()}).is_err());
        assert!(endpoint(&ReadRequest::Leads{provider:None,region:None,industry:None,review_status:None,sort_by:None,sort_order:None,country_code:None,text:None,offset:Some(10001)}).is_err());
    }
    #[test] fn builds_fixed_encoded_query_without_interpreting_user_text(){
        let (path,q)=endpoint(&ReadRequest::Leads{provider:None,region:None,industry:None,review_status:None,sort_by:None,sort_order:None,country_code:Some("SG".into()),text:Some("a&provider=evil".into()),offset:Some(12)}).unwrap();
        assert_eq!(path,"/v1/leads");assert!(q.contains(&("text".into(),"a&provider=evil".into())));assert!(q.contains(&("provider".into(),"sg_acra".into())));
    }
}
