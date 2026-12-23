#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use tauri::Manager;
use tauri_plugin_window_state::StateFlags;
mod bridge;
mod exports;
mod configurations;
mod controls;
mod map_handoff;
mod crm;
mod material;
mod system;
mod workspaces;
mod acra_csv;
mod owner;
#[cfg(windows)]
mod taskbar;

fn main() {
    let result = tauri::Builder::default()
        .manage(bridge::Bridge::new())
        .invoke_handler(tauri::generate_handler![bridge::api_read,bridge::api_review,exports::api_export,configurations::api_config,controls::api_control,crm::api_crm,material::api_material,system::api_system,workspaces::api_workspace,acra_csv::api_acra_csv,owner::api_owner])
        .plugin(tauri_plugin_window_state::Builder::default()
            .with_state_flags(StateFlags::SIZE | StateFlags::POSITION | StateFlags::MAXIMIZED)
            .build())
        .on_window_event(|window, event| {
            if window.label() == "main" && matches!(event, tauri::WindowEvent::Destroyed) {
                window.app_handle().exit(0);
            }
        })
        .setup(|app| {
            let window = tauri::WebviewWindowBuilder::from_config(app, &app.config().app.windows[0])?
                .on_navigation(|url| {
                    let packaged = (url.scheme() == "http" && url.host_str() == Some("tauri.localhost"))
                        || (url.scheme() == "tauri" && url.host_str() == Some("localhost"));
                    let dev = cfg!(debug_assertions) && url.scheme() == "http"
                        && url.host_str() == Some("127.0.0.1") && url.port() == Some(1420);
                    packaged || dev
                })
                .on_new_window(|_, _| tauri::webview::NewWindowResponse::Deny)
                .build()?;
            #[cfg(windows)]
            taskbar::attach(&window);
            Ok(())
        })
        .run(tauri::generate_context!());
    if let Err(error) = result {
        // Startup diagnostics only. Never include the runtime connection configuration or token.
        let path = std::env::temp_dir().join("verdantrock-d1-startup.log");
        let _ = std::fs::write(path, format!("D1_STARTUP_FAILED: {error}\n"));
        eprintln!("D1_STARTUP_FAILED: {error}");
        #[cfg(target_os = "windows")]
        unsafe {
            #[link(name = "user32")]
            extern "system" { fn MessageBoxW(hwnd: *mut std::ffi::c_void, text: *const u16, title: *const u16, flags: u32) -> i32; }
            let text: Vec<u16> = "桌面启动失败（D1_STARTUP_FAILED）。请检查 WebView2；诊断见临时目录 verdantrock-d1-startup.log。\0".encode_utf16().collect();
            let title: Vec<u16> = "绿磐科技 D1\0".encode_utf16().collect();
            MessageBoxW(std::ptr::null_mut(), text.as_ptr(), title.as_ptr(), 0x10);
        }
        std::process::exit(1);
    }
}
