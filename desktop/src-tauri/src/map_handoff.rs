//! The renderer cannot specify a URL. Only a fresh, authenticated response
//! for this exact single-company action may leave the local application.
use crate::bridge::{fault, identifier, Fault};
use reqwest::Url;
use serde_json::Value;
use std::collections::BTreeMap;

pub fn valid_id(id: &str) -> bool {
    match id.split_once(':') {
        Some(("cn" | "my" | "vn", value)) => identifier(value).is_ok(),
        None => identifier(id).is_ok(),
        _ => false,
    }
}

fn allowed(raw: &str, domestic: bool, action: &str, qr: bool) -> bool {
    if raw.len() > 2048 || !raw.bytes().all(|c| c.is_ascii_graphic()) || raw.contains('\\') {
        return false;
    }
    let Ok(url) = Url::parse(raw) else { return false; };
    let authority = if domestic { "https://uri.amap.com/" } else { "https://www.google.com/" };
    if !raw.starts_with(authority) || url.as_str() != raw || url.fragment().is_some() {
        return false;
    }
    let mut params = BTreeMap::new();
    for (k,v) in url.query_pairs() {
        if v.is_empty() || v.chars().any(char::is_control)
            || params.insert(k.into_owned(),v.into_owned()).is_some() {
            return false;
        }
    }
    let get=|key: &str| params.get(key).map(String::as_str).unwrap_or("");
    let only=|keys: &[&str]| params.keys().all(|k| keys.contains(&k.as_str()));
    if domestic {
        if get("src")!="VerdantRock" || get("callnative")!=if qr {"1"} else {"0"} {return false;}
        match (action,url.path()) {
            ("company"|"address","/search")=> !get("keyword").is_empty() && only(&["keyword","city","src","callnative"]),
            ("point","/marker")=>get("coordinate")=="wgs84" && coords(get("position"),true)
                && only(&["coordinate","position","src","callnative"]),
            _=>false,
        }
    } else {
        if get("api")!="1" {return false;}
        match (action,url.path()) {
            ("company"|"address","/maps/search/")=>!get("query").is_empty() && only(&["api","query"]),
            ("point","/maps/search/")=>coords(get("query"),false) && only(&["api","query"]),
            ("route","/maps/dir/")=>{
                let target=get("destination");
                let exact=coords(target,false);
                let address=[", Singapore",", Malaysia",", Vietnam"].iter()
                    .any(|suffix|target.ends_with(suffix)&&target.len()>suffix.len())
                    && !target.contains("://") && !target.contains('@');
                (exact || address) && get("travelmode")=="driving" &&
                    (!params.contains_key("dir_action") || exact && qr && get("dir_action")=="navigate")
                    && only(&["api","destination","travelmode","dir_action"])
            },
            _=>false,
        }
    }
}

fn coords(value:&str, domestic:bool)->bool{
    let Some((a,b))=value.split_once(',') else {return false;};
    let (Ok(first),Ok(second))=(a.parse::<f64>(),b.parse::<f64>()) else {return false;};
    if domestic {
        (109.4..=117.34).contains(&first) && (20.1..=25.55).contains(&second)
    } else {
        (0.8..=23.45).contains(&first) && (99.5..=119.6).contains(&second)
    }
}

fn baidu_qr(raw:&str,action:&str,amap:Option<&str>)->bool{
    if raw.len()>2048 || !raw.starts_with("https://api.map.baidu.com/") ||
        !raw.bytes().all(|b|b.is_ascii_graphic()) || raw.contains('\\') {return false;}
    let Ok(url)=Url::parse(raw) else{return false};
    if url.as_str()!=raw || url.fragment().is_some(){return false;}
    let mut p=BTreeMap::new();
    for (key,v) in url.query_pairs(){
        if v.is_empty() || v.chars().any(char::is_control) ||
            p.insert(key.into_owned(),v.into_owned()).is_some(){return false;}
    }
    let get=|k:&str|p.get(k).map(String::as_str).unwrap_or("");
    if get("src")!="webapp.VerdantRock.Visits" || get("output")!="html"{return false;}
    let matches=|key:&str,expected:&str|amap.is_none_or(|pair|
        Url::parse(pair).is_ok_and(|a|a.query_pairs().any(|(k,v)| k==key && v==expected)));
    match (action,url.path()){
        ("point","/marker")=>{
            let Some((lat,lon))=get("location").split_once(',') else{return false};
            let xy=format!("{lon},{lat}");
            p.len()==6 && get("coord_type")=="wgs84" && get("title")=="拜访目的地" &&
                get("content")=="请核对实际入口" && coords(&xy,true) && matches("position",&xy)
        }
        ("company"|"address","/place/search")=>p.len()==4 && !get("query").is_empty() &&
            !get("region").is_empty() && matches("keyword",get("query")),
        _=>false,
    }
}

pub fn deliver(reply:&mut Value, op:&str, id:&str, action:&str, delivery:&str)->Result<(),Fault>{
    let data=&mut reply["data"];
    let domestic=id.starts_with("cn:");
    let provider=if domestic {"amap"} else {"google"};
    let qr=delivery=="qr";
    let raw=data["url"].as_str().unwrap_or("");
    let primary=if domestic && qr && data["provider"]=="baidu" {
        baidu_qr(raw,action,None)
    }else{data["provider"]==provider && allowed(raw,domestic,action,qr)};
    let secondary=data.get("baidu_url").is_none_or(|item|domestic && qr && data["provider"]=="amap" &&
        item.as_str().is_some_and(|link|baidu_qr(link,action,Some(raw))));
    if !primary || !secondary || data["operation_id"]!=op || data["delivery"]!=delivery {
        return Err(fault("invalid_map_handoff",502));
    }
    if !qr {
        launch(raw)?;
        data["url"]=Value::Null;
    }
    Ok(())
}

#[cfg(windows)]
fn launch(url:&str)->Result<(),Fault>{
    use windows_sys::Win32::UI::{Shell::ShellExecuteW,WindowsAndMessaging::SW_SHOWNORMAL};
    use std::ptr::{null,null_mut};
    // Open a validated HTTPS URL with the user's default browser. No command
    // interpreter, parameters, generic shell permission or remote webview.
    let text:Vec<u16>=url.encode_utf16().chain(std::iter::once(0)).collect();
    let result=unsafe{ShellExecuteW(null_mut(),windows_sys::w!("open"),text.as_ptr(),null(),null(),SW_SHOWNORMAL)};
    if result as isize<=32 { Err(fault("browser_unavailable",503)) } else { Ok(()) }
}
#[cfg(not(windows))]
fn launch(_:&str)->Result<(),Fault>{Err(fault("browser_unavailable",503))}

#[cfg(test)]
mod tests{
    use super::*;
    #[test]
    fn baidu_only_validates_matching_domestic_qr_targets(){
        let base="https://api.map.baidu.com/marker?output=html&src=webapp.VerdantRock.Visits&location=22.200000%2C113.400000&coord_type=wgs84&title=%E6%8B%9C%E8%AE%BF%E7%9B%AE%E7%9A%84%E5%9C%B0&content=%E8%AF%B7%E6%A0%B8%E5%AF%B9%E5%AE%9E%E9%99%85%E5%85%A5%E5%8F%A3";
        let amap="https://uri.amap.com/marker?position=113.400000%2C22.200000&coordinate=wgs84&src=VerdantRock&callnative=1";
        assert!(baidu_qr(base,"point",Some(amap)));
        for bad in [base.replace("113.40","113.41"),base.replace("wgs84","gcj02"),
            base.replace("api.map.baidu.com","api.map.baidu.com.other.invalid"),format!("{base}&origin=X")]{
            assert!(!baidu_qr(&bad,"point",Some(amap)));
        }
        let mut reply=serde_json::json!({"data":{"provider":"amap","operation_id":"op","delivery":"qr",
            "url":amap,"baidu_url":base}});
        assert!(deliver(&mut reply,"op","cn:company","point","qr").is_ok());
        assert!(deliver(&mut reply,"op","vn:company","point","qr").is_err());
        assert!(deliver(&mut reply,"op","cn:company","point","open").is_err());
    }
    #[test]
    fn handoff_only_accepts_official_actions(){
        assert!(allowed("https://uri.amap.com/search?keyword=%E4%B8%AD&city=A&src=VerdantRock&callnative=1",true,"company",true));
        assert!(allowed("https://uri.amap.com/marker?position=113.123%2C22.133&coordinate=wgs84&src=VerdantRock&callnative=0",true,"point",false));
        assert!(allowed("https://www.google.com/maps/dir/?api=1&destination=1.22%2C103.8&travelmode=driving",false,"route",false));
        assert!(allowed("https://www.google.com/maps/dir/?api=1&destination=10%20Demo%20Street%20%2302%2C%20Singapore&travelmode=driving",false,"route",true));
        assert!(!allowed("https://www.google.com/maps/dir/?api=1&destination=10%20Demo%2C%20Singapore&travelmode=driving&dir_action=navigate",false,"route",true));
        for s in ["https://www.google.com@other.invalid/maps/search/?api=1&query=x",
                  "https://www.google.com/maps/search/?api=1&query=x&callback=bad",
                  "https://www.google.com/maps/search/?api=1&query=x&query=y",
                  "https://www.google.com/maps/search/?api=1&query=%00",
                  "file:///tmp/test","https://www.google.com/maps/search/?api=1&query=x#z"]{
            assert!(!allowed(s,false,"company",false))
        }
        assert!(!allowed("https://www.google.com/maps/dir/?api=1&destination=1.2,103.8&travelmode=driving&dir_action=navigate",false,"route",false));
        assert!(!allowed("https://uri.amap.com/marker?position=22.1,113.2&coordinate=wgs84&src=VerdantRock&callnative=1",true,"point",true));
    }
    #[test]
    fn scoped_ids_only(){
        assert!(valid_id("cn:0bc208ab-529e-5ac1-bc4c-99182ba5fd65"));
        assert!(!valid_id("cn:../../bad"));
        assert!(!valid_id("uk:0bc208ab-529e-5ac1-bc4c-99182ba5fd65"));
    }
}
