//! 一次性实验：确认 WinUI3 记事本的文本输入面到底支持什么。
use std::ffi::{CStr, CString};
use std::os::raw::c_char;
use std::time::{Duration, Instant};

fn cs(s: &str) -> CString {
    CString::new(s).unwrap_or_default()
}
fn take(p: *mut c_char) -> String {
    if p.is_null() {
        return "<null>".into();
    }
    let s = unsafe { CStr::from_ptr(p) }.to_string_lossy().into_owned();
    uia_bridge::cstr::gp_free_string(p);
    s
}

fn main() {
    uia_bridge::gp_init(0);
    let pid = uia_bridge::gp_launch(
        cs(r"C:\Windows\System32\notepad.exe").as_ptr(),
        cs("[]").as_ptr(),
        std::ptr::null(),
    );
    let w = uia_bridge::gp_bind_window(pid, 8000);
    println!("launcher={pid} wref=0x{w:X}");

    for kind in ["document", "edit"] {
        let q = format!(r#"{{"kind":"control_type","value":"{kind}"}}"#);
        let e = uia_bridge::gp_find(w, cs(&q).as_ptr());
        println!("\nfind {kind} -> {e}");
        if e >= 0 {
            println!("  name={:?}", take(uia_bridge::gp_get_prop(e, 1)));
            println!("  class={:?}", take(uia_bridge::gp_get_prop(e, 3)));
            println!("  ctype={:?}", take(uia_bridge::gp_get_prop(e, 4)));
            println!("  value={:?}", take(uia_bridge::gp_get_prop(e, 9)));
            let sr = uia_bridge::gp_set_value(e, cs("hello p0").as_ptr());
            println!(
                "  set_value ret={sr} err={:?}",
                if sr == 0 { String::new() } else { take(uia_bridge::gp_last_error()) }
            );
            std::thread::sleep(Duration::from_millis(600));
            println!("  value_after={:?}", take(uia_bridge::gp_get_prop(e, 9)));
            println!("  title_after={:?}", take(uia_bridge::gp_get_prop(w, 1)));
        }
    }

    // 截图留下证据
    let p = r"C:\forGUI\gui-probe\draft\_p0\probe_value.png";
    println!("\nshot ret={}", uia_bridge::gp_screenshot(w, cs(p).as_ptr()));

    // 清理
    let owner: u32 = take(uia_bridge::gp_get_prop(w, 7)).parse().unwrap_or(0);
    uia_bridge::gp_close(w);
    let deadline = Instant::now() + Duration::from_secs(5);
    while Instant::now() < deadline && uia_bridge::bind::snapshot_pids().contains(&owner) {
        std::thread::sleep(Duration::from_millis(200));
    }
    println!(
        "closed, owner pid {owner} alive={}",
        uia_bridge::bind::snapshot_pids().contains(&owner)
    );
}
