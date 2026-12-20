//! Windows distinguishes the small caption icon from the taskbar icon.
//! Give the shell a native, DPI-matched HICON instead of a scaled caption bitmap.
use std::sync::Mutex;
use tauri::{WebviewWindow, WindowEvent};
use windows_sys::Win32::UI::WindowsAndMessaging::{
    DestroyIcon, GetWindowLongPtrW, LoadImageW, SendMessageW, GWLP_HINSTANCE, ICON_BIG,
    IMAGE_ICON, WM_SETICON,
};

fn pixels(scale: f64) -> i32 {
    (24.0 * scale).round().clamp(16.0, 256.0) as i32
}

struct TaskbarIcon(usize);

impl Drop for TaskbarIcon {
    fn drop(&mut self) {
        // LoadImageW without LR_SHARED returns a handle owned by this instance.
        unsafe { DestroyIcon(self.0 as _); }
    }
}

fn install(handle: usize, scale: f64) -> Option<TaskbarIcon> {
    let size = pixels(scale);
    // Both handles belong to this running executable. No file paths or external data.
    unsafe {
        let hwnd = handle as _;
        let instance = GetWindowLongPtrW(hwnd, GWLP_HINSTANCE);
        if instance == 0 {
            return None;
        }
        let resource = tauri::utils::platform::WINDOWS_APP_ICON_RESOURCE_ID;
        let icon = LoadImageW(instance as _, resource as usize as _, IMAGE_ICON, size, size, 0);
        if icon.is_null() {
            return None;
        }
        SendMessageW(hwnd, WM_SETICON, ICON_BIG as usize, icon as isize);
        Some(TaskbarIcon(icon as usize))
    }
}

pub fn attach(window: &WebviewWindow) {
    let Ok(hwnd) = window.hwnd() else { return };
    let handle = hwnd.0 as usize;
    let icon = Mutex::new(install(handle, window.scale_factor().unwrap_or(1.0)));
    window.on_window_event(move |event| match event {
        WindowEvent::ScaleFactorChanged { scale_factor, .. } => {
            if let Some(replacement) = install(handle, *scale_factor) {
                *icon.lock().unwrap() = Some(replacement);
            }
        }
        WindowEvent::Destroyed => { icon.lock().unwrap().take(); }
        _ => {}
    });
}

#[cfg(test)]
mod tests {
    use super::pixels;

    #[test]
    fn taskbar_scales_have_exact_embedded_layers() {
        let ico = include_bytes!("../icons/icon.ico");
        let count = u16::from_le_bytes([ico[4], ico[5]]) as usize;
        let sizes = ico[6..6+count*16].chunks_exact(16).map(|e| e[0] as i32).collect::<Vec<_>>();
        for (percent, size) in [(100,24),(125,30),(150,36),(175,42),(200,48),(225,54),
                                (250,60),(300,72),(350,84),(400,96)] {
            assert_eq!(pixels(percent as f64 / 100.0), size);
            assert!(sizes.contains(&size));
        }
    }
}
