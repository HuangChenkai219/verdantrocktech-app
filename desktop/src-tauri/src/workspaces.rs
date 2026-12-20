//! Development-only workspace supervisor. No renderer-selected file, program, role or URL.
use crate::bridge::{fault, identifier, Fault};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::{collections::HashMap, fs::File, io::{Read, Write}, path::{Path, PathBuf}, process::{Command, Stdio}, sync::{LazyLock, Mutex}, time::{Duration, Instant}};

#[derive(Debug, Deserialize)]
#[serde(tag = "operation", rename_all = "snake_case", deny_unknown_fields)]
pub enum WorkspaceRequest {
    List {},
    Create { name: String, operation_id: String },
    Adopt { id: String, name: String, operation_id: String },
    Rename { id: String, name: String, operation_id: String },
    Open { id: String, operation_id: String },
    Status { id: String },
    Stop { id: String, operation_id: String },
    Receipt { operation_id: String },
    AcraRightsStatus {},
    AcraRightsApprove { country: String, local_only: bool },
    AcraRightsRevoke { revision_id: String },
    AcraObservedExecute {},
    AcraCollectionStart { shards: Vec<crate::bridge::AcraShard>, records: u8, daily: u8 },
    AcraCollectionControl { batch_id: String, operation_id: String, control: CollectionControl },
    AcraStandingApprove { operation_id: String, shards: Vec<crate::bridge::AcraShard>,
        code: Option<String>, side: Option<IndustrySide>, queries: Option<Vec<IndustryChoice>>, slots: Option<u8>, validity_days: Option<u8> },
    AcraStandingApproveSources { operation_id: String, shards: Vec<crate::bridge::AcraShard>,
        code: Option<String>, side: Option<IndustrySide>, queries: Option<Vec<IndustryChoice>> },
    AcraStandingRevoke { operation_id: String },
    WindowsLoginStartup {operation_id:String, enabled:bool},
    FormalDestinationReview {operation_id:String,shards:Vec<crate::bridge::AcraShard>,scope:DestinationScope},
    FormalProfileDestination { operation_id: String, scope: DestinationScope, evidence: ProfileDestination,
        #[serde(default)] receipt_only: bool },
    SgOsmStatus {},
    SgOsmImport {operation_id:String},
    SgOvertureStatus {},
    SgOvertureReceive {operation_id:String},
    SgOvertureBatchStatus {},
    SgOvertureBatchReview {operation_id:String},
    SgOvertureBatchRevoke {operation_id:String},
    SgWebsite {enterprise_id:String, action:WebsiteAction, operation_id:Option<String>},
    AcraStandingManual { operation_id: String, shards: Vec<crate::bridge::AcraShard>, records: u8,
        code: Option<String>, side: Option<IndustrySide>, queries: Option<Vec<IndustryChoice>> },
    AcraIdentityLookup { operation_id: String, code: String, side: IndustrySide, uen: Option<String>, legal_name: Option<String> },
    AcraWideMeasurement { operation_id: String, shard: crate::bridge::AcraShard },
    AcraWideCampaign { operation_id:String, action:WideCampaignAction },
    AcraStandingSchedule { operation_id: String, shards: Vec<crate::bridge::AcraShard>, enabled: bool,
        time: Option<String>, times: Option<Vec<String>>, timezone: String, missed: MissedSchedule,
        code: Option<String>, side: Option<IndustrySide>, queries: Option<Vec<IndustryChoice>>, #[serde(default)] background:bool,
        #[serde(default)] joint_overture:bool },
    AcraCloseUnresolved { operation_id: String, batch_id: String, execution_id: String },
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct IndustryChoice {
    code: String,
    side: IndustrySide,
}

#[derive(Debug, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum CollectionControl { Pause, Resume, Stop }

#[derive(Debug, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum WebsiteAction { Status, Collect, Receipt }

#[derive(Debug, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum MissedSchedule { Skip, Coalesce }

#[derive(Debug, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum IndustrySide { Primary, Secondary }

#[derive(Debug, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum WideCampaignAction { Review, Revoke, BackgroundEnable, BackgroundDisable }

static COMMAND_LOCK: Mutex<()> = Mutex::new(());
#[derive(Clone)]
enum OpenOutcome { Pending, Completed(Value), Failed(String) }
static OPENED: LazyLock<Mutex<HashMap<String, OpenOutcome>>> = LazyLock::new(|| Mutex::new(HashMap::new()));
fn reserve_open(keys: &Mutex<HashMap<String, OpenOutcome>>, key: &str) -> Result<(), Fault> {
    let mut keys = keys.lock().map_err(|_| fault("workspace_unavailable", 503))?;
    if keys.contains_key(key) { return Err(fault("workspace_result_query_required", 0)); }
    if keys.len() >= 1000 { return Err(fault("workspace_delivery_limit", 503)); }
    keys.insert(key.to_owned(), OpenOutcome::Pending);
    Ok(())
}
fn local_receipt(keys: &Mutex<HashMap<String, OpenOutcome>>, key: &str) -> Result<Option<Value>, Fault> {
    let keys = keys.lock().map_err(|_| fault("workspace_unavailable", 503))?;
    Ok(match keys.get(key) {
        Some(OpenOutcome::Completed(result)) => Some(json!({"operation_id":key,"action":"open","state":"completed","result":result})),
        Some(OpenOutcome::Failed(code)) => Some(json!({"operation_id":key,"action":"open","state":"failed","error":code})),
        _ => None,
    })
}
fn name(value: &str) -> Result<(), Fault> {
    if value.trim().is_empty() || value.chars().count() > 80 || value.len() > 320 || value.chars().any(|c| c.is_control() || matches!(c, '\u{2028}' | '\u{2029}' | '\u{202a}'..='\u{202e}' | '\u{2066}'..='\u{2069}')) {
        Err(fault("invalid_workspace_name", 422))
    } else { Ok(()) }
}
fn arguments(request: &WorkspaceRequest) -> Result<Vec<String>, Fault> {
    let (operation, id, display_name, key) = match request {
        WorkspaceRequest::List {} => ("list", None, None, None),
        WorkspaceRequest::Create { name, operation_id } => ("create", None, Some(name), Some(operation_id)),
        WorkspaceRequest::Adopt { id, name, operation_id } => ("adopt", Some(id), Some(name), Some(operation_id)),
        WorkspaceRequest::Rename { id, name, operation_id } => ("rename", Some(id), Some(name), Some(operation_id)),
        WorkspaceRequest::Open { id, operation_id } => ("start", Some(id), None, Some(operation_id)),
        WorkspaceRequest::Status { id } => ("status", Some(id), None, None),
        WorkspaceRequest::Stop { id, operation_id } => ("stop", Some(id), None, Some(operation_id)),
        WorkspaceRequest::Receipt { operation_id } => ("receipt", None, None, Some(operation_id)),
        _ => return Err(fault("workspace_operation_invalid", 422)),
    };
    let mut args = vec![operation.to_owned()];
    if let Some(id) = id { identifier(id)?; args.extend(["--id".into(), id.clone()]); }
    if let Some(value) = display_name { name(value)?; args.extend(["--name".into(), value.clone()]); }
    if let Some(key) = key { identifier(key)?; args.extend(["--operation-id".into(), key.clone()]); }
    Ok(args)
}
fn role(value: &str) -> Result<&str, Fault> {
    if matches!(value, "researcher" | "admin" | "sales" | "readonly") { Ok(value) }
    else { Err(fault("workspace_host_role_invalid", 503)) }
}
// std canonicalize uses the extended Win32 prefix; all security checks use the
// corresponding local disk path, rejecting network/device paths in safe_local_path.
fn canonical(path: &Path) -> Result<PathBuf, Fault> {
    let path = path.canonicalize().map_err(|_| fault("workspace_path_invalid", 503))?;
    #[cfg(windows)] {
        let text = path.to_str().ok_or_else(|| fault("workspace_path_invalid", 503))?;
        return Ok(PathBuf::from(text.strip_prefix(r"\\?\").unwrap_or(text)));
    }
    #[cfg(not(windows))] { Ok(path) }
}
fn checked_file(path: &Path) -> Result<(File, Vec<File>), Fault> {
    let parents = crate::exports::pin_parents(path).map_err(|_| fault("workspace_path_invalid", 503))?;
    let metadata = std::fs::symlink_metadata(path).map_err(|_| fault("workspace_path_invalid", 503))?;
    if !metadata.is_file() || metadata.file_type().is_symlink() { return Err(fault("workspace_path_invalid", 503)); }
    let mut options = std::fs::OpenOptions::new(); options.read(true);
    #[cfg(windows)] {
        use std::os::windows::fs::OpenOptionsExt;
        use windows_sys::Win32::Storage::FileSystem::*;
        options.share_mode(FILE_SHARE_READ).custom_flags(FILE_FLAG_OPEN_REPARSE_POINT);
    }
    let file = options.open(path).map_err(|_| fault("workspace_path_invalid", 503))?;
    #[cfg(windows)] {
        use std::os::windows::io::AsRawHandle;
        use windows_sys::Win32::Storage::FileSystem::*;
        let mut info: BY_HANDLE_FILE_INFORMATION = unsafe { std::mem::zeroed() };
        if unsafe { GetFileInformationByHandle(file.as_raw_handle() as _, &mut info) } == 0
            || info.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT != 0 || info.nNumberOfLinks != 1 {
            return Err(fault("workspace_path_invalid", 503));
        }
    }
    #[cfg(unix)] {
        use std::os::unix::fs::MetadataExt;
        if file.metadata().map_err(|_| fault("workspace_path_invalid", 503))?.nlink() != 1 { return Err(fault("workspace_path_invalid", 503)); }
    }
    if canonical(path)? != path { return Err(fault("workspace_path_invalid", 503)); }
    Ok((file, parents))
}
struct Host { root: PathBuf, python: PathBuf, script: PathBuf, role: String, _pins: Vec<(File, Vec<File>)> }
fn host() -> Result<Host, Fault> {
    if !cfg!(debug_assertions) { return Err(fault("workspace_development_only", 403)); }
    let root = PathBuf::from(std::env::var_os("VERDANTROCK_DEV_ROOT").ok_or_else(|| fault("workspace_host_unconfigured", 503))?);
    crate::exports::safe_local_path(&root).map_err(|_| fault("workspace_path_invalid", 503))?;
    if canonical(&root)? != root { return Err(fault("workspace_path_invalid", 503)); }
    let role = role(&std::env::var("VERDANTROCK_DEV_ROLE").unwrap_or_else(|_| "researcher".into()))?.to_owned();
    let python = root.join(".venv/Scripts/python.exe");
    let script = root.join("scripts/d4_workspaces.py");
    let pins = vec![checked_file(&python)?, checked_file(&script)?, checked_file(&root.join("pyproject.toml"))?];
    Ok(Host { root, python, script, role, _pins: pins })
}
fn hidden(command: &mut Command) {
    #[cfg(windows)] { use std::os::windows::process::CommandExt; command.creation_flags(0x08000000); }
    #[cfg(not(windows))] { let _ = command; }
}
fn manager(host: &Host, arguments: &[String]) -> Result<Value, Fault> {
    let mut command = Command::new(&host.python);
    command.args(["-I", "-X", "utf8"]).arg(&host.script).args(arguments).arg("--role").arg(&host.role)
        .current_dir(&host.root).stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::null());
    hidden(&mut command);
    let mut child = command.spawn().map_err(|_| fault("workspace_manager_unavailable", 503))?;
    let stdout = child.stdout.take().ok_or_else(|| fault("workspace_manager_unavailable", 503))?;
    let (sender, receiver) = std::sync::mpsc::sync_channel(1);
    std::thread::spawn(move || {
        let mut bytes = Vec::new();
        let result = stdout.take(65537).read_to_end(&mut bytes).map(|_| bytes);
        let _ = sender.send(result);
    });
    let deadline = Instant::now() + Duration::from_secs(40);
    let exit = loop {
        match child.try_wait() {
            Ok(Some(status)) => break status,
            Ok(None) if Instant::now() < deadline => std::thread::sleep(Duration::from_millis(30)),
            Ok(None) => {
                // Kill only this owned CLI helper; the independently owned API
                // supervisor is recovered through status and never killed here.
                let _ = child.kill(); let _ = child.wait(); return Err(fault("workspace_result_query_required", 0));
            }
            Err(_) => { let _ = child.kill(); let _ = child.wait(); return Err(fault("workspace_result_query_required", 0)); }
        }
    };
    let bytes = receiver.recv_timeout(Duration::from_secs(1)).map_err(|_| fault("workspace_result_query_required", 0))?
        .map_err(|_| fault("workspace_result_query_required", 0))?;
    if bytes.len() > 65536 { return Err(fault("workspace_response_too_large", 502)); }
    let response: Value = serde_json::from_slice(&bytes).map_err(|_| fault("workspace_invalid_response", 502))?;
    if !exit.success() || response["ok"] != true {
        let code = response["error"]["code"].as_str().unwrap_or("workspace_manager_failed");
        // The host may return fixed codes only. Never reflect stderr or messages.
        let code = if code.len() <= 80 && code.starts_with("workspace_") && code.bytes().all(|c| c.is_ascii_lowercase() || c == b'_') { code } else { "workspace_manager_failed" };
        return Err(fault(code, 409));
    }
    response.get("data").cloned().ok_or_else(|| fault("workspace_invalid_response", 502))
}
// Allowlist public summary keys: adding private fields in the CLI cannot leak
// a config path, runtime log, token, or credential through renderer IPC.
fn summary(data: &Value) -> Value {
    let mut result = serde_json::Map::new();
    for key in ["id", "workspace_id", "name", "state", "running", "created_at", "updated_at", "adopted", "selected", "display_name", "created", "last_used", "role", "reason", "worker_state"] {
        if let Some(value) = data.get(key) {
            if value.is_boolean() || value.is_null() || value.as_str().is_some_and(|s| s.len() <= 320 && !s.chars().any(char::is_control)) { result.insert(key.into(), value.clone()); }
        }
    }
    if let Some(modules) = data.get("modules").and_then(Value::as_array) {
        result.insert("modules".into(), json!(modules.iter().filter_map(Value::as_str).filter(|s| matches!(*s, "leads" | "worker" | "configuration" | "control" | "crm" | "material")).take(6).collect::<Vec<_>>()));
    }
    Value::Object(result)
}
fn public(data: Value) -> Value {
    if let Some(items) = data.get("items").and_then(Value::as_array) {
        let selected = data.get("selected_id").and_then(Value::as_str).filter(|s| identifier(s).is_ok());
        json!({"items":items.iter().take(200).map(summary).collect::<Vec<_>>(),"selected_id":selected})
    } else { summary(&data) }
}
fn manager_receipt(key: &str, data: Value) -> Result<Value, Fault> {
    if data["operation_id"] != key { return Err(fault("workspace_invalid_response", 502)); }
    let state = data["state"].as_str().filter(|s| matches!(*s, "pending" | "completed" | "failed"))
        .ok_or_else(|| fault("workspace_invalid_response", 502))?;
    let action = data["action"].as_str().filter(|s| matches!(*s, "create" | "adopt" | "rename" | "start" | "stop"))
        .ok_or_else(|| fault("workspace_invalid_response", 502))?;
    let mut result = json!({"operation_id":key,"state":state,"action":action});
    if state == "completed" {
        let mut public_result = public(data.get("result").cloned().ok_or_else(|| fault("workspace_invalid_response", 502))?);
        if action == "start" {
            // A durable CLI start receipt confirms the service, never a desktop
            // window launch in a different or lost native process lifetime.
            public_result["state"] = json!("service_ready_window_unconfirmed");
            public_result["window_ready"] = json!(false);
            public_result["process_spawned"] = Value::Null;
        }
        result["result"] = public_result;
    } else if state == "failed" {
        let code = data["error"].as_str().filter(|s| s.len() <= 80 && s.bytes().all(|c| c.is_ascii_lowercase() || c == b'_'))
            .unwrap_or("workspace_operation_failed");
        result["error"] = json!(code);
    }
    Ok(result)
}
fn connection(host: &Host, id: &str, value: &Value) -> Result<(PathBuf, (File, Vec<File>)), Fault> {
    identifier(id)?;
    let path = PathBuf::from(value.get("configPath").and_then(Value::as_str).ok_or_else(|| fault("workspace_config_invalid", 503))?);
    let base = host.root.join("data/test_tmp");
    let directory = format!("d1_3_{id}");
    let permitted = [base.join(&directory).join("desktop-connection.json"), base.join(format!("{directory}_{}", host.role)).join("desktop-connection.json")];
    if !permitted.contains(&path) || canonical(&path)? != path { return Err(fault("workspace_config_invalid", 503)); }
    let pins = checked_file(&path)?;
    if pins.0.metadata().map_err(|_| fault("workspace_config_invalid", 503))?.len() > 4096 { return Err(fault("workspace_config_invalid", 503)); }
    Ok((path, pins))
}
fn dispatch(request: WorkspaceRequest) -> Result<Value, Fault> {
    let args = arguments(&request)?;
    let _guard = COMMAND_LOCK.try_lock().map_err(|_| fault("workspace_busy", 409))?;
    if !cfg!(debug_assertions) { return Err(fault("workspace_development_only", 403)); }
    if let WorkspaceRequest::Receipt { operation_id } = &request {
        if let Some(result) = local_receipt(&OPENED, operation_id)? { return Ok(result); }
    }
    let host = host()?;
    if let WorkspaceRequest::Receipt { operation_id } = &request {
        return manager_receipt(operation_id, manager(&host, &args)?);
    }
    if let WorkspaceRequest::Open { id, operation_id } = &request {
        reserve_open(&OPENED, operation_id)?;
        // A restarted manager has lost its native launch cache. Check durable
        // service receipts before issuing start, so replay cannot spawn a second
        // window after an earlier native result became uncertain.
        let receipt_args = arguments(&WorkspaceRequest::Receipt { operation_id: operation_id.clone() })?;
        match manager(&host, &receipt_args) {
            Ok(receipt) => {
                if receipt["action"] != "start" || receipt.get("result").is_some_and(|result| result["id"] != *id) {
                    return Err(fault("workspace_operation_conflict", 409));
                }
                return manager_receipt(operation_id, receipt);
            },
            Err(error) if error.code == "workspace_operation_not_found" => {},
            Err(error) => return Err(error),
        }
    }
    let data = manager(&host, &args)?;
    if let WorkspaceRequest::Open { id, operation_id } = &request {
        let launched = (|| -> Result<Value, Fault> {
            let (config, _config_pin) = connection(&host, id, &data)?;
            let executable = canonical(&std::env::current_exe().map_err(|_| fault("workspace_launch_failed", 503))?)?;
            let _executable_pin = checked_file(&executable)?;
            let mut command = Command::new(executable);
            command.env("VERDANTROCK_D13_CONFIG", config).env("VERDANTROCK_DEV_ROOT", &host.root).env("VERDANTROCK_DEV_ROLE", &host.role)
                .current_dir(&host.root).stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null());
            hidden(&mut command);
            command.spawn().map_err(|_| fault("workspace_launch_failed", 503))?;
            // The manager window remains available; a successful spawn alone is not
            // proof that the new WebView is ready, so this command never exits it.
            Ok(json!({"state":"opened","workspace_id":id,"process_spawned":true,"window_ready":false}))
        })();
        let outcome = match &launched { Ok(result) => OpenOutcome::Completed(result.clone()), Err(error) => OpenOutcome::Failed(error.code.clone()) };
        OPENED.lock().map_err(|_| fault("workspace_unavailable", 503))?.insert(operation_id.clone(), outcome);
        return launched;
    }
    Ok(public(data))
}
#[derive(Debug,Deserialize)]
#[serde(rename_all="snake_case")]
pub enum DestinationScope { Lead, LeadCrm, Revoke }

#[derive(Debug, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct ProfileDestination {
    enterprise_id: String,
    evidence_id: String,
    evidence_revision: String,
    review_reference: String,
    expires_at: String,
    address_type: Option<String>,
}

fn rights_arguments(request: &WorkspaceRequest) -> Option<Result<Vec<String>, Fault>> {
    Some(match request {
        WorkspaceRequest::AcraRightsStatus {} => Ok(vec!["--preflight".into()]),
        WorkspaceRequest::AcraRightsApprove { country, local_only } => {
            if !local_only || country.len() != 2 || !country.bytes().all(|c| c.is_ascii_uppercase()) {
                return Some(Err(fault("acra_rights_local_attestation_required", 422)));
            }
            Ok(vec!["--approve".into(),"--country".into(),country.clone(),"--attest-local-only".into()])
        },
        WorkspaceRequest::AcraRightsRevoke { revision_id } => identifier(revision_id)
            .map(|_| vec!["--revoke".into(),revision_id.clone()]),
        WorkspaceRequest::AcraObservedExecute {} => Ok(vec!["--execute-observed".into()]),
        WorkspaceRequest::AcraCollectionStart { shards, records, daily } => {
            use crate::bridge::AcraShard;
            let mut args = vec!["--collection-batch".into(), "start".into(), "--collection-records".into(),
                records.to_string(), "--collection-daily".into(), daily.to_string()];
            let mut seen = std::collections::HashSet::new();
            if shards.is_empty() || !(1..=20).contains(records) || !(12..=30).contains(daily) {
                return Some(Err(fault("invalid_batch_selection", 422)));
            }
            for shard in shards {
                let name = match shard {
                    AcraShard::A => "A", AcraShard::Others => "Others",
                    _ => return Some(Err(fault("invalid_batch_selection", 422))),
                };
                if !seen.insert(name) { return Some(Err(fault("invalid_batch_selection", 422))); }
                args.extend(["--collection-shard".into(), name.into()]);
            }
            Ok(args)
        }
        WorkspaceRequest::AcraCollectionControl { batch_id, operation_id, control } => {
            let name = match control { CollectionControl::Pause=>"pause",CollectionControl::Resume=>"resume",CollectionControl::Stop=>"stop" };
            identifier(batch_id).and_then(|_|identifier(operation_id)).map(|_|vec!["--collection-batch".into(),name.into(),
                "--batch-id".into(),batch_id.clone(),"--batch-control-id".into(),operation_id.clone()])
        }
        WorkspaceRequest::AcraStandingApprove { operation_id, shards, code, side, queries, slots, validity_days } => {
            if slots.is_some_and(|value| !(1..=4).contains(&value)) || validity_days.is_some_and(|value| !(1..=90).contains(&value)) {
                return Some(Err(fault("invalid_batch_selection",422)));
            }
            automation_args("approve",operation_id,shards).and_then(|mut args| {
                industry_selection_args(&mut args,code,side,queries)?;
                if let Some(value)=slots { args.extend(["--auto-slots".into(),value.to_string()]); }
                if let Some(value)=validity_days { args.extend(["--auto-valid-days".into(),value.to_string()]); }
                Ok(args)
            })
        },
        WorkspaceRequest::AcraStandingApproveSources { operation_id, shards, code, side, queries } =>
            automation_args("approve-sources",operation_id,shards).and_then(|mut args| {
                industry_selection_args(&mut args,code,side,queries)?;
                Ok(args)
            }),
        WorkspaceRequest::AcraStandingRevoke { operation_id } => automation_args("revoke",operation_id,&[]),
        WorkspaceRequest::AcraIdentityLookup { operation_id, .. } => identifier(operation_id).map(|_|vec![
            "--identity-lookup".into(),"--automation-operation".into(),operation_id.clone()]),
        WorkspaceRequest::AcraWideMeasurement { operation_id, shard } => identifier(operation_id).map(|_|vec![
            "--wide-measurement".into(),format!("{shard:?}"),"--automation-operation".into(),operation_id.clone()]),
        WorkspaceRequest::AcraWideCampaign { operation_id, action } => identifier(operation_id).map(|_|vec![
            "--acra-wide-campaign".into(),match action{
                WideCampaignAction::Review=>"review",WideCampaignAction::Revoke=>"revoke",
                WideCampaignAction::BackgroundEnable=>"background-enable",WideCampaignAction::BackgroundDisable=>"background-disable"
            }.into(),"--automation-operation".into(),operation_id.clone()]),
        WorkspaceRequest::WindowsLoginStartup {operation_id,enabled} => identifier(operation_id).map(|_| vec![
            "--windows-login-startup".into(),if *enabled {"enable"} else {"disable"}.into()]),
        WorkspaceRequest::SgOsmStatus {}=>Ok(vec!["--sg-osm-review".into(),"status".into()]),
        WorkspaceRequest::SgOsmImport {operation_id}=>identifier(operation_id).map(|_|vec![
            "--sg-osm-review".into(),"import".into(),"--automation-operation".into(),operation_id.clone()]),
        WorkspaceRequest::SgOvertureStatus {}=>Ok(vec!["--sg-overture-review".into(),"status".into()]),
        WorkspaceRequest::SgOvertureReceive {operation_id}=>identifier(operation_id).map(|_|vec![
            "--sg-overture-review".into(),"receive".into(),"--automation-operation".into(),operation_id.clone()]),
        WorkspaceRequest::SgOvertureBatchStatus {}=>Ok(vec!["--sg-overture-review".into(),"batch-status".into()]),
        WorkspaceRequest::SgOvertureBatchReview {operation_id}|WorkspaceRequest::SgOvertureBatchRevoke {operation_id}=>identifier(operation_id).map(|_|vec![
            "--sg-overture-review".into(),if matches!(request,WorkspaceRequest::SgOvertureBatchReview {..}) {"batch-review"} else {"batch-revoke"}.into(),
            "--automation-operation".into(),operation_id.clone()]),
        WorkspaceRequest::SgWebsite{enterprise_id,action,operation_id}=>identifier(enterprise_id).and_then(|_| {
            let name = match action { WebsiteAction::Status=>"status", WebsiteAction::Collect=>"collect", WebsiteAction::Receipt=>"receipt" };
            let mut args=vec!["--sg-website-review".into(),name.into(),"--website-enterprise".into(),enterprise_id.clone()];
            match (action, operation_id) {
                (WebsiteAction::Status,None)=>{},
                (WebsiteAction::Collect|WebsiteAction::Receipt,Some(id))=>{
                    identifier(id)?;
                    args.extend(["--automation-operation".into(),id.clone()]);
                },
                _=>return Err(fault("website_collection_scope",422)),
            }
            Ok(args)
        }),
        WorkspaceRequest::FormalDestinationReview{operation_id,shards,scope}=>{
            if shards.is_empty(){return Some(Err(fault("destination_dataset_scope",422)));}
            automation_args("approve",operation_id,shards).map(|mut args| {
                args[0]="--formal-destination".into();
                args[1]=match scope {DestinationScope::Lead=>"lead",DestinationScope::LeadCrm=>"lead-crm",DestinationScope::Revoke=>"revoke"}.into();
                args
            })
        },
        WorkspaceRequest::FormalProfileDestination {operation_id, scope, receipt_only, ..} =>
            identifier(operation_id).map(|_| {
                let mut args = vec!["--formal-profile-destination".into(),
                match scope { DestinationScope::Lead => "lead", DestinationScope::LeadCrm => "lead-crm",
                    DestinationScope::Revoke => "revoke" }.into(), "--automation-operation".into(), operation_id.clone()];
                if *receipt_only { args.push("--profile-review-receipt-only".into()); }
                args
            }),
        WorkspaceRequest::AcraStandingManual { operation_id, shards, records, code, side, queries } => {
            if !(1..=20).contains(records) { return Some(Err(fault("invalid_batch_selection",422))); }
            automation_args("manual",operation_id,shards).and_then(|mut args| {
                industry_selection_args(&mut args,code,side,queries)?;
                args.extend(["--collection-records".into(),records.to_string()]);
                Ok(args)
            })
        }
        WorkspaceRequest::AcraStandingSchedule { operation_id, shards, enabled, time, times, timezone, missed, background, joint_overture, code, side, queries } => {
            let schedule = match (time,times) {
                (Some(value),None)=>std::slice::from_ref(value),
                (None,Some(values))=>values.as_slice(),
                _=>return Some(Err(fault("invalid_batch_selection",422))),
            };
            let mut seen=std::collections::HashSet::new();
            if !(1..=4).contains(&schedule.len()) || !schedule.iter().all(|value| valid_slot(value) && seen.insert(value))
                || timezone.is_empty() || timezone.len()>80 || !timezone.bytes().all(|value|value.is_ascii_alphanumeric()||b"/_+-".contains(&value)) {
                return Some(Err(fault("invalid_batch_selection",422)));
            }
            automation_args("configure",operation_id,shards).and_then(|mut args| {
                industry_selection_args(&mut args,code,side,queries)?;
                let missed=match missed { MissedSchedule::Skip=>"skip",MissedSchedule::Coalesce=>"coalesce" };
                if *enabled { args.push("--auto-enabled".into()); }
                if *background { args.push("--auto-background".into()); }
                if *joint_overture { args.push("--joint-overture".into()); }
                for value in schedule { args.extend(["--auto-time".into(),value.clone()]); }
                args.extend(["--auto-timezone".into(),timezone.clone(),"--auto-missed".into(),missed.into()]);
                Ok(args)
            })
        }
        WorkspaceRequest::AcraCloseUnresolved { operation_id, batch_id, execution_id } => {
            identifier(batch_id).and_then(|_|identifier(execution_id))
                .and_then(|_|automation_args("close-unresolved",operation_id,&[])).map(|mut args| {
                    args.extend(["--batch-id".into(),batch_id.clone(),"--automation-execution".into(),execution_id.clone()]);args
                })
        }
        _ => return None,
    })
}

fn valid_slot(value: &str) -> bool {
    let Some((hour, minute)) = value.split_once(':') else {return false;};
    hour.len()==2 && minute.len()==2 && hour.bytes().chain(minute.bytes()).all(|part|part.is_ascii_digit())
        && hour.parse::<u8>().is_ok_and(|part|part<24) && minute.parse::<u8>().is_ok_and(|part|part<60)
}

fn industry_args(args:&mut Vec<String>,code:&Option<String>,side:&Option<IndustrySide>) -> Result<(),Fault> {
    match (code,side) {
        (None,None)=>Ok(()),
        (Some(code),Some(side)) if code.len()==5 && code.bytes().all(|item|item.is_ascii_digit())=>{
            let side=match side {IndustrySide::Primary=>"primary",IndustrySide::Secondary=>"secondary"};
            args.extend(["--collection-code".into(),code.clone(),"--collection-side".into(),side.into()]);
            Ok(())
        }
        _=>Err(fault("invalid_batch_selection",422)),
    }
}

fn industry_selection_args(args: &mut Vec<String>, code: &Option<String>, side: &Option<IndustrySide>,
                           queries: &Option<Vec<IndustryChoice>>) -> Result<(), Fault> {
    let Some(queries) = queries else { return industry_args(args, code, side); };
    if code.is_some() || side.is_some() || !(1..=20).contains(&queries.len()) {
        return Err(fault("invalid_batch_selection", 422));
    }
    let mut seen = std::collections::HashSet::new();
    for item in queries {
        if item.code.len() != 5 || !item.code.bytes().all(|byte| byte.is_ascii_digit()) {
            return Err(fault("invalid_batch_selection", 422));
        }
        let side = match item.side { IndustrySide::Primary => "primary", IndustrySide::Secondary => "secondary" };
        let argument = format!("{}:{side}", item.code);
        if !seen.insert(argument.clone()) {
            return Err(fault("invalid_batch_selection", 422));
        }
        args.extend(["--collection-query".into(), argument]);
    }
    Ok(())
}

fn automation_args(action:&str,operation:&str,shards:&[crate::bridge::AcraShard]) -> Result<Vec<String>,Fault> {
    identifier(operation)?;
    if shards.len()>27 || shards.is_empty() && matches!(action,"approve"|"approve-sources"|"manual"|"configure") {
        return Err(fault("invalid_batch_selection",422));
    }
    let mut args=vec!["--acra-automation".into(),action.into(),"--automation-operation".into(),operation.into()];
    let mut seen=std::collections::HashSet::new();
    for item in shards {
        let shard=format!("{item:?}");
        if !seen.insert(shard.clone()) {return Err(fault("invalid_batch_selection",422));}
        args.extend(["--collection-shard".into(),shard]);
    }
    Ok(args)
}

fn identity_input(request: &WorkspaceRequest) -> Result<Option<Vec<u8>>, Fault> {
    let WorkspaceRequest::AcraIdentityLookup { code, side, uen, legal_name, .. } = request else { return Ok(None); };
    if code.len()!=5 || !code.bytes().all(|byte| byte.is_ascii_digit()) || uen.is_some()==legal_name.is_some()
        || uen.as_ref().is_some_and(|value| !(9..=10).contains(&value.len()) || !value.bytes().all(|byte|byte.is_ascii_uppercase()||byte.is_ascii_digit()))
        || legal_name.as_ref().is_some_and(|value| value.is_empty()||value.len()>1000||value.chars().any(char::is_control)) {
        return Err(fault("invalid_acra_identity_scope",422));
    }
    let side=match side {IndustrySide::Primary=>"primary", IndustrySide::Secondary=>"secondary"};
    let body=json!({"code":code,"side":side,"uen":uen,"legal_name":legal_name});
    Ok(Some(serde_json::to_vec(&body).map_err(|_|fault("invalid_acra_identity_scope",422))?))
}

fn rights_input(request: &WorkspaceRequest) -> Result<Option<Vec<u8>>, Fault> {
    if let WorkspaceRequest::FormalProfileDestination { evidence, .. } = request {
        identifier(&evidence.enterprise_id)?;
        if evidence.evidence_id.is_empty() || evidence.evidence_id.len() > 120
            || evidence.evidence_id.chars().any(char::is_control) || evidence.evidence_revision.len() != 64
            || !evidence.evidence_revision.bytes().all(|byte| byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte))
            || evidence.review_reference.trim().is_empty() || evidence.review_reference.chars().count() > 200
            || evidence.review_reference.chars().any(char::is_control) || evidence.expires_at.len() > 40
            || evidence.address_type.as_deref().is_some_and(|kind|
                !matches!(kind, "registered_address" | "office_address" | "operating_place" | "production_facility"))
        {
            return Err(fault("destination_field_scope",422));
        }
        return Ok(Some(serde_json::to_vec(evidence).map_err(|_|fault("destination_field_scope",422))?));
    }
    identity_input(request)
}

fn rights(args: Vec<String>, parent: isize, input: Option<Vec<u8>>) -> Result<Value, Fault> {
    if !cfg!(debug_assertions) { return Err(fault("workspace_development_only",403)); }
    let root = PathBuf::from(std::env::var_os("VERDANTROCK_ACRA_RIGHTS_ROOT")
        .ok_or_else(|| fault("acra_rights_safe_start_required",403))?);
    crate::exports::safe_local_path(&root).map_err(|_| fault("workspace_path_invalid",503))?;
    if canonical(&root)? != root { return Err(fault("workspace_path_invalid",503)); }
    let python = root.join(".venv/Scripts/python.exe");
    let script = root.join("scripts/dev_acra_c_rights.py");
    let _pins = (checked_file(&python)?,checked_file(&script)?);
    let mut command = Command::new(python);
    command.args(["-E","-s","-B","-X","utf8"]).arg(script).args(&args)
        .arg("--desktop-parent").arg(parent.to_string()).current_dir(root)
        .stdin(Stdio::null()).stderr(Stdio::null());
    hidden(&mut command);
    let output = if let Some(data)=input {
        command.stdin(Stdio::piped()).stdout(Stdio::piped());
        let mut child=command.spawn().map_err(|_|fault("acra_rights_host_unavailable",503))?;
        let mut writer=child.stdin.take().ok_or_else(||fault("acra_rights_host_unavailable",503))?;
        writer.write_all(&data).map_err(|_|fault("acra_rights_host_unavailable",503))?;
        drop(writer);
        child.wait_with_output().map_err(|_|fault("acra_rights_host_unavailable",503))?
    } else { command.output().map_err(|_| fault("acra_rights_host_unavailable",503))? };
    if !output.status.success() || output.stdout.len() > 65536 {
        return Err(fault("acra_rights_result_check_required",409));
    }
    if output.stdout.is_empty() { return Ok(json!({"state":"cancelled"})); }
    let value: Value = serde_json::from_slice(&output.stdout).map_err(|_| fault("acra_rights_result_check_required",409))?;
    if args[0] == "--preflight" {
        return Ok(json!({"state":value["rights"]["status"],"revision_id":value["rights"]["current_revision"],
            "retention":value["scope"]["proposed_retention"],"review_days":value["scope"]["proposed_review_days"],
            "columns":value["scope"]["columnNames"],"filters":value["scope"]["filters"],
            "budget":value["local_utc_day"],"blockers":value["blockers"],
            "execution_ready":value["status"]=="AWAITING_EXECUTION_APPROVAL",
            "last_execution":value["last_execution"]}));
    }
    if args[0] == "--execute-observed" {
        return Ok(json!({"state":value["state"],"execution_id":value["execution_id"],"error":value["error"]}));
    }
    if args[0] == "--collection-batch" {
        return Ok(json!({"state":value["state"],"batch":value["batch"],"error":value["error"]}));
    }
    if args[0] == "--sg-osm-review" {
        return Ok(json!({"state":value["state"],"records":value["records"],"error":value["error"]}));
    }
    if args[0] == "--sg-overture-review" {
        let last = &value["last"];
        let outcome = |row: &Value| json!({"state":row["state"],"error":row["error"],"requests":row["requests"],
            "records":row["records"],"new":row["new"],"entity_bytes":row["entity_bytes"],"elapsed_seconds":row["elapsed_seconds"]});
        let mut public = outcome(&value);
        public["release"] = value["release"].clone();
        public["published_bytes"] = value["published_bytes"].clone();
        public["last"] = if last.is_object() { outcome(last) } else { Value::Null };
        if args[1].starts_with("batch-") {
            public["committed_groups"] = value["committed_groups"].clone();
            public["remaining_groups"] = value["remaining_groups"].clone();
            public["max_requests"] = value["max_requests"].clone();
            public["expires_at"] = value["expires_at"].clone();
        }
        return Ok(public);
    }
    if args[0] == "--identity-lookup" {
        return Ok(json!({"state":value["state"],"execution_id":value["execution_id"],"records":value["records"],
            "requests":value["requests"],"error":value["error"]}));
    }
    if args[0] == "--wide-measurement" {
        return Ok(json!({"state":value["state"],"execution_id":value["execution_id"],"requests":value["requests"],
            "error":value["error"],"records":value["records"],"matches":value["matches"],"completeness":value["completeness"],
            "entity_bytes":value["entity_bytes"],"elapsed_seconds":value["elapsed_seconds"],
            "worker_peak_rss_bytes":value["worker_peak_rss_bytes"],"cost_microusd":value["cost_microusd"],
            "committed_candidates":value["committed_candidates"],"candidate_receipt_id":value["candidate_receipt_id"]}));
    }
    if args[0] == "--sg-website-review" {
        return Ok(json!({"state":value["state"],"execution_id":value["execution_id"],"requests":value["requests"],
            "fields":value["fields"],"error":value["error"]}));
    }
    if args[0] == "--formal-profile-destination" {
        return Ok(json!({"state":value["state"],"error":value["error"],
            "operation_id":value["operation_id"],"revision_id":value["revision_id"]}));
    }
    if matches!(args[0].as_str(),"--acra-automation"|"--acra-wide-campaign"|"--formal-destination") {
        return Ok(json!({"state":value["state"],"error":value["error"],"excluded":value["excluded"]}));
    }
    Ok(json!({"state":value["state"],"revision_id":value["revision_id"]}))
}

#[tauri::command]
pub async fn api_workspace(request: WorkspaceRequest, window: tauri::WebviewWindow) -> Result<Value, Fault> {
    if let Some(args) = rights_arguments(&request) {
        if window.label() != "main" { return Err(fault("acra_rights_safe_start_required",403)); }
        let args = args?;
        let input = rights_input(&request)?;
        #[cfg(windows)]
        let parent = window.hwnd().map_err(|_| fault("acra_rights_host_unavailable",503))?.0 as isize;
        #[cfg(not(windows))]
        let parent = 0;
        let data = tauri::async_runtime::spawn_blocking(move || rights(args,parent,input)).await
            .map_err(|_| fault("acra_rights_host_unavailable",503))??;
        return Ok(json!({"api_version":"lead-http.v1","request_id":"native_acra_rights","data":data}));
    }
    let data = tauri::async_runtime::spawn_blocking(move || dispatch(request)).await.map_err(|_| fault("workspace_unavailable", 503))??;
    Ok(json!({"api_version":"lead-http.v1","request_id":"native_workspace_receipt","data":data}))
}

#[cfg(test)]
mod tests {
    use super::*;
    const ID: &str = "12345678-1234-4234-8234-123456789abc";
    #[test]
    fn profile_review_binds_fixed_host_and_keeps_evidence_out_of_arguments() {
        let mut value = json!({"operation":"formal_profile_destination","scope":"lead","operation_id":ID,
            "receipt_only":true,"evidence":{"enterprise_id":ID,"evidence_id":ID,"evidence_revision":"a".repeat(64),
            "review_reference":"local evidence rights","expires_at":"2026-12-24T00:00:00+00:00","address_type":"office_address"}});
        let request: WorkspaceRequest = serde_json::from_value(value.clone()).unwrap();
        assert_eq!(rights_arguments(&request).unwrap().unwrap(), vec!["--formal-profile-destination","lead",
            "--automation-operation", ID, "--profile-review-receipt-only"]);
        let body: Value = serde_json::from_slice(&rights_input(&request).unwrap().unwrap()).unwrap();
        assert_eq!(body,value["evidence"]);
        value["evidence"]["approved"] = json!(true);
        assert!(serde_json::from_value::<WorkspaceRequest>(value.clone()).is_err());
        value["evidence"].as_object_mut().unwrap().remove("approved");
        value["evidence"]["evidence_revision"] = json!("invalid");
        assert!(rights_input(&serde_json::from_value(value).unwrap()).is_err());
    }
    #[test]
    fn rights_commands_only_emit_fixed_arguments() {
        fn parse(value:Value) -> WorkspaceRequest { serde_json::from_value(value).unwrap() }
        let request=parse(json!({"operation":"acra_rights_approve","country":"SG","local_only":true}));
        assert_eq!(rights_arguments(&request).unwrap().unwrap(),vec!["--approve","--country","SG","--attest-local-only"]);
        for (country,local_only) in [("--revoke",true),("SG",false),("sg",true)] {
            let invalid=parse(json!({"operation":"acra_rights_approve","country":country,"local_only":local_only}));
            assert!(rights_arguments(&invalid).unwrap().is_err());
        }
        let invalid=parse(json!({"operation":"acra_rights_revoke","revision_id":"../other"}));
        assert!(rights_arguments(&invalid).unwrap().is_err());
        assert!(serde_json::from_value::<WorkspaceRequest>(json!({"operation":"acra_rights_status","script":"other.py"})).is_err());
        let execute = parse(json!({"operation":"acra_observed_execute"}));
        assert_eq!(rights_arguments(&execute).unwrap().unwrap(),vec!["--execute-observed"]);
        assert!(serde_json::from_value::<WorkspaceRequest>(json!({"operation":"acra_observed_execute","approved":true})).is_err());
        let measure = parse(json!({"operation":"acra_wide_measurement","shard":"B","operation_id":ID}));
        assert_eq!(rights_arguments(&measure).unwrap().unwrap(),vec!["--wide-measurement","B","--automation-operation",ID]);
        let background = parse(json!({"operation":"acra_wide_campaign","action":"background_enable","operation_id":ID}));
        assert_eq!(rights_arguments(&background).unwrap().unwrap(),vec!["--acra-wide-campaign","background-enable","--automation-operation",ID]);
        assert!(serde_json::from_value::<WorkspaceRequest>(json!({"operation":"acra_wide_measurement","shard":"B","operation_id":ID,"approved":true})).is_err());
        let execute = parse(json!({"operation":"sg_overture_receive","operation_id":ID}));
        assert_eq!(rights_arguments(&execute).unwrap().unwrap(),vec!["--sg-overture-review","receive","--automation-operation",ID]);
        assert!(serde_json::from_value::<WorkspaceRequest>(json!({"operation":"sg_overture_receive","operation_id":ID,"url":"https://other.invalid","approved":true})).is_err());
        for (operation,action) in [("sg_overture_batch_review","batch-review"),("sg_overture_batch_revoke","batch-revoke")] {
            let batch = parse(json!({"operation":operation,"operation_id":ID}));
            assert_eq!(rights_arguments(&batch).unwrap().unwrap(),vec!["--sg-overture-review",action,"--automation-operation",ID]);
            assert!(serde_json::from_value::<WorkspaceRequest>(json!({"operation":operation,"operation_id":ID,"groups":[999]})).is_err());
        }
        let website = parse(json!({"operation":"sg_website","action":"collect","enterprise_id":ID,"operation_id":ID}));
        assert_eq!(rights_arguments(&website).unwrap().unwrap(),vec!["--sg-website-review","collect","--website-enterprise",ID,"--automation-operation",ID]);
        let missing = parse(json!({"operation":"sg_website","action":"receipt","enterprise_id":ID}));
        assert!(rights_arguments(&missing).unwrap().is_err());
        assert!(serde_json::from_value::<WorkspaceRequest>(json!({"operation":"sg_website","action":"collect",
            "enterprise_id":ID,"operation_id":ID,"url":"https://other.invalid","approved":true})).is_err());
    }
    #[test]
    fn exact_lookup_passes_identity_only_on_private_stdin() {
        let request:WorkspaceRequest=serde_json::from_value(json!({"operation":"acra_identity_lookup",
            "operation_id":ID,"code":"43904","side":"primary","uen":"202612345A"})).unwrap();
        let args=rights_arguments(&request).unwrap().unwrap();
        assert_eq!(args,vec!["--identity-lookup","--automation-operation",ID]);
        let body:Value=serde_json::from_slice(&identity_input(&request).unwrap().unwrap()).unwrap();
        assert_eq!(body["uen"],"202612345A");
        for input in [json!({"uen":"--verbose"}),json!({"uen":"202612345A","legal_name":"TEST"}),
            json!({"legal_name":"BAD\nTEXT"})] {
            let mut request=json!({"operation":"acra_identity_lookup","operation_id":ID,"code":"43904","side":"primary"});
            request.as_object_mut().unwrap().extend(input.as_object().unwrap().clone());
            assert!(identity_input(&serde_json::from_value(request).unwrap()).is_err());
        }
    }
    #[test]
    fn acra_exact_query_list_is_bounded_and_serialized_without_widening() {
        let parse = |value: Value| serde_json::from_value::<WorkspaceRequest>(value).unwrap();
        let queries = json!([{"code":"23951","side":"primary"},{"code":"23951","side":"secondary"}]);
        let request = parse(json!({"operation":"acra_standing_manual","operation_id":ID,
            "shards":["A","B"],"records":20,"queries":queries}));
        assert_eq!(rights_arguments(&request).unwrap().unwrap(), vec!["--acra-automation","manual",
            "--automation-operation",ID,"--collection-shard","A","--collection-shard","B",
            "--collection-query","23951:primary","--collection-query","23951:secondary",
            "--collection-records","20"]);
        for entries in [json!([]), json!([{"code":"--all","side":"primary"}]),
            json!([{"code":"23951","side":"primary"},{"code":"23951","side":"primary"}])] {
            let request = parse(json!({"operation":"acra_standing_approve_sources","operation_id":ID,
                "shards":["A"],"queries":entries}));
            assert!(rights_arguments(&request).unwrap().is_err());
        }
        let request = parse(json!({"operation":"acra_standing_approve","operation_id":ID,
            "shards":["A"],"code":"23951","side":"primary","queries":queries}));
        assert!(rights_arguments(&request).unwrap().is_err());
    }
    #[test]
    fn closed_workspace_commands_reject_paths_roles_programs_and_shell() {
        for value in [json!({"operation":"list","root":"C:/elsewhere"}), json!({"operation":"list","role":"admin"}), json!({"operation":"open","id":ID,"operation_id":ID,"url":"http://evil"}), json!({"operation":"execute","args":["cmd"]}), json!({"operation":"stop","id":ID,"operation_id":ID,"pid":1})] {
            assert!(serde_json::from_value::<WorkspaceRequest>(value).is_err());
        }
        let input = json!({"operation":"open","id":"../outside","operation_id":ID});
        assert!(arguments(&serde_json::from_value(input).unwrap()).is_err());
        assert!(role("root").is_err());
    }
    #[test]
    fn workspace_names_are_bounded_and_arguments_remain_literal() {
        for invalid in ["".to_owned(), " ".into(), "a\nb".into(), "a\u{2028}b".into(), "x".repeat(81)] { assert!(name(&invalid).is_err()); }
        let value = WorkspaceRequest::Create { name: "研发 & QA $(echo x)".into(), operation_id: ID.into() };
        let args = arguments(&value).unwrap(); assert_eq!(args[2], "研发 & QA $(echo x)");
    }
    #[test]
    fn public_workspace_response_does_not_reflect_private_configuration() {
        let value = public(json!({"items":[{"id":ID,"name":"Workspace","running":true,"configPath":"C:/secret","token":"secret","runtimeFile":"C:/private","apiBase":"http://secret"}],"selected_id":ID}));
        assert_eq!(value["items"][0]["id"], ID);
        for key in ["configPath", "token", "runtimeFile", "apiBase"] { assert!(value["items"][0].get(key).is_none()); }
    }
    #[test]
    fn workspace_receipts_have_fixed_arguments_and_no_renderer_path_or_role() {
        let request: WorkspaceRequest = serde_json::from_value(json!({"operation":"receipt","operation_id":ID})).unwrap();
        assert_eq!(arguments(&request).unwrap(), vec!["receipt", "--operation-id", ID]);
        for value in [json!({"operation":"receipt","operation_id":ID,"role":"admin"}), json!({"operation":"receipt","operation_id":ID,"path":"C:/secret"})] {
            assert!(serde_json::from_value::<WorkspaceRequest>(value).is_err());
        }
        let request = WorkspaceRequest::Receipt { operation_id: "../../receipt".into() };
        assert!(arguments(&request).is_err());
    }
    #[test]
    fn durable_start_receipt_confirms_only_service_and_strips_private_paths() {
        let receipt = json!({"operation_id":ID,"action":"start","state":"completed","result":{"id":ID,"state":"running","running":true,"configPath":"C:/secret","token":"private"}});
        let result = manager_receipt(ID, receipt).unwrap();
        assert_eq!(result["result"]["state"], "service_ready_window_unconfirmed");
        assert_eq!(result["result"]["window_ready"], false);
        assert!(result["result"]["process_spawned"].is_null());
        assert!(result["result"].get("configPath").is_none());
        assert!(result["result"].get("token").is_none());
        assert!(manager_receipt(ID, json!({"operation_id":"other","action":"start","state":"pending"})).is_err());
        assert!(manager_receipt(ID, json!({"operation_id":ID,"action":"shell","state":"completed","result":{}})).is_err());
    }
    #[test]
    fn native_open_receipts_preserve_spawn_evidence_and_never_redispatch() {
        let keys = Mutex::new(HashMap::new());
        reserve_open(&keys, ID).unwrap();
        assert!(local_receipt(&keys, ID).unwrap().is_none());
        assert_eq!(reserve_open(&keys, ID).unwrap_err().code, "workspace_result_query_required");
        keys.lock().unwrap().insert(ID.into(), OpenOutcome::Completed(json!({"state":"opened","workspace_id":ID,"process_spawned":true,"window_ready":false})));
        let receipt = local_receipt(&keys, ID).unwrap().unwrap();
        assert_eq!(receipt["state"], "completed");
        assert_eq!(receipt["result"]["process_spawned"], true);
        assert_eq!(receipt["result"]["window_ready"], false);
        assert!(reserve_open(&keys, ID).is_err());
        keys.lock().unwrap().insert(ID.into(), OpenOutcome::Failed("workspace_launch_failed".into()));
        assert_eq!(local_receipt(&keys, ID).unwrap().unwrap()["state"], "failed");
        assert!(reserve_open(&keys, ID).is_err());
    }
}
