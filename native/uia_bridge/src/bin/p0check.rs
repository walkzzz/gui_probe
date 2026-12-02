//! P0 验收程序：直接调 C ABI 导出函数，对记事本跑开发文档 §14.2 的 11 条。
//!
//! 用法：p0check.exe [exe_path]
//! 默认 exe = C:\Windows\System32\notepad.exe

use std::ffi::{CStr, CString};
use std::os::raw::c_char;
use std::path::PathBuf;
use std::time::{Duration, Instant};

use uia_bridge::win32;

fn cs(s: &str) -> CString {
    CString::new(s).unwrap_or_default()
}

fn take(p: *mut c_char) -> String {
    if p.is_null() {
        return String::new();
    }
    let s = unsafe { CStr::from_ptr(p) }.to_string_lossy().into_owned();
    uia_bridge::cstr::gp_free_string(p);
    s
}

struct Report {
    rows: Vec<(String, bool, String)>,
}

impl Report {
    fn new() -> Self {
        Self { rows: Vec::new() }
    }
    fn add(&mut self, name: &str, ok: bool, detail: impl Into<String>) {
        let d: String = detail.into();
        println!("[{}] {:<30} {}", if ok { "PASS" } else { "FAIL" }, name, d);
        self.rows.push((name.to_string(), ok, d));
    }
    fn passed(&self) -> usize {
        self.rows.iter().filter(|r| r.1).count()
    }
}

fn pid_exists(pid: u32) -> bool {
    uia_bridge::bind::snapshot_pids().contains(&pid)
}

fn kill(pid: u32) {
    const PROCESS_TERMINATE: u32 = 0x0001;
    unsafe {
        let h = win32::OpenProcess(PROCESS_TERMINATE, 0, pid);
        if h != 0 {
            win32::TerminateProcess(h, 1);
            win32::CloseHandle(h);
        }
    }
}

fn main() {
    let exe = std::env::args()
        .nth(1)
        .unwrap_or_else(|| r"C:\Windows\System32\notepad.exe".to_string());

    let repo = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .and_then(|p| p.parent())
        .map(|p| p.to_path_buf())
        .unwrap_or_else(|| PathBuf::from("."));
    let artifact = repo.join("draft").join("_p0");
    std::fs::create_dir_all(&artifact).ok();
    let shot_path = artifact.join("p0.png");
    let report_path = repo.join("tests").join("golden").join("p0-report.json");
    if let Some(d) = report_path.parent() {
        std::fs::create_dir_all(d).ok();
    }

    println!("gui-probe P0 验收 / exe = {exe}\n");
    let mut r = Report::new();
    let pre = uia_bridge::bind::snapshot_pids();

    // 1. COM 初始化
    let rc = uia_bridge::gp_init(0);
    let gen = uia_bridge::gp_generation();
    r.add("1 gp_init(0)==0", rc == 0, format!("ret={rc}, generation={gen}"));
    if rc != 0 {
        println!(
            "\nCOM 未起来，后续无法继续。last_error = {}",
            take(uia_bridge::gp_last_error())
        );
        dump(&r, &report_path);
        std::process::exit(2);
    }

    // 2. 桌面窗口列表
    let wins = take(uia_bridge::gp_list_windows());
    let v: serde_json::Value = serde_json::from_str(&wins).unwrap_or(serde_json::Value::Null);
    let count = v["count"].as_u64().unwrap_or(0);
    let notepad_visible = v["windows"]
        .as_array()
        .map(|a| {
            a.iter().any(|w| {
                w["title"]
                    .as_str()
                    .map(|t| t.to_lowercase().contains("notepad") || t.contains("记事本"))
                    .unwrap_or(false)
            })
        })
        .unwrap_or(false);
    r.add(
        "2 gp_list_windows 非空",
        count > 0,
        format!("count={count}, notepad_visible={notepad_visible}"),
    );

    // 3. 启动
    let pid = uia_bridge::gp_launch(cs(&exe).as_ptr(), cs("[]").as_ptr(), std::ptr::null());
    r.add("3 gp_launch>0", pid > 0, format!("launcher_pid={pid}"));
    if pid <= 0 {
        println!(
            "last_error = {}",
            take(uia_bridge::gp_last_error())
        );
        dump(&r, &report_path);
        std::process::exit(3);
    }

    // 4. 绑定窗口（关键：owner_pid 与 launcher_pid 的关系必须被显式记录）
    let wref = uia_bridge::gp_bind_window(pid, 8000);
    let mut ok4 = wref >= 0;
    let mut owner_pid = 0u32;
    let detail4;
    if ok4 {
        owner_pid = take(uia_bridge::gp_get_prop(wref, 7)).parse().unwrap_or(0);
        let hwnd: isize = take(uia_bridge::gp_get_prop(wref, 8)).parse().unwrap_or(0);
        detail4 = format!(
            "ref=0x{wref:X}, owner_pid={owner_pid}, launcher_pid={pid}, hwnd=0x{hwnd:X}, redirected={}",
            owner_pid != pid as u32
        );
        if owner_pid == 0 || hwnd == 0 {
            ok4 = false;
        }
    } else {
        detail4 = take(uia_bridge::gp_last_error());
    }
    r.add("4 gp_bind_window", ok4, detail4);
    if !ok4 {
        dump(&r, &report_path);
        std::process::exit(4);
    }

    // 5. 树快照
    let tre = take(uia_bridge::gp_tree(wref, 6, 1));
    let _ = std::fs::write(artifact.join("tree.json"), &tre);
    let tv: serde_json::Value = serde_json::from_str(&tre).unwrap_or(serde_json::Value::Null);
    let nodes = tv["nodes"].as_i64().unwrap_or(0);
    // WinUI3 记事本的输入面是 control_type=Document 的 RichEditD2DPT，不是经典 Edit。
    let text_surface = if tre.contains(r#""control_type":"Document""#) {
        "Document(RichEditD2DPT)"
    } else if tre.contains(r#""control_type":"Edit""#) {
        "Edit"
    } else {
        ""
    };
    r.add(
        "5 gp_tree 含文本输入面",
        !text_surface.is_empty() && nodes >= 20,
        format!(
            "nodes={nodes}, surface={}, truncated={}",
            if text_surface.is_empty() { "none" } else { text_surface },
            tv["truncated"]
        ),
    );

    // 6. 定位（Document 优先，回退 Edit，覆盖两版记事本）
    let mut edit = uia_bridge::gp_find(
        wref,
        cs(r#"{"kind":"control_type","value":"document"}"#).as_ptr(),
    );
    let mut how = "control_type=document";
    if edit < 0 {
        edit = uia_bridge::gp_find(
            wref,
            cs(r#"{"kind":"control_type","value":"edit"}"#).as_ptr(),
        );
        how = "control_type=edit";
    }
    r.add(
        "6 gp_find(text surface)",
        edit >= 0,
        if edit >= 0 {
            format!(
                "via={how}, ref=0x{edit:X}, class={}, ctype={}",
                take(uia_bridge::gp_get_prop(edit, 3)),
                take(uia_bridge::gp_get_prop(edit, 4))
            )
        } else {
            take(uia_bridge::gp_last_error())
        },
    );

    // 7. 写值并读回。标题是异步更新的（实测会滞后一次采集），这里轮询等它稳定。
    let mut ok7 = false;
    let detail7;
    if edit >= 0 {
        let sr = uia_bridge::gp_set_value(edit, cs("hello p0").as_ptr());
        let back = take(uia_bridge::gp_get_prop(edit, 9));
        let mut title = take(uia_bridge::gp_get_prop(wref, 1));
        let deadline = Instant::now() + Duration::from_millis(1500);
        while !title.contains("hello p0") && Instant::now() < deadline {
            std::thread::sleep(Duration::from_millis(100));
            title = take(uia_bridge::gp_get_prop(wref, 1));
        }
        ok7 = sr == 0 && back == "hello p0" && title.contains("hello p0");
        detail7 = format!("set_ret={sr}, readback={back:?}, title={title:?}");
    } else {
        detail7 = "跳过：未找到 Edit".into();
    }
    r.add("7 set_value + 读回", ok7, detail7);

    // 8. 截图
    let sp = uia_bridge::gp_screenshot(wref, cs(&shot_path.to_string_lossy()).as_ptr());
    let size = std::fs::metadata(&shot_path).map(|m| m.len()).unwrap_or(0);
    r.add(
        "8 gp_screenshot PNG",
        sp == 0 && size > 0,
        format!("ret={sp}, bytes={size}, path={}", shot_path.display()),
    );

    // 9. 关闭 + 进程族退出
    let cr = uia_bridge::gp_close(wref);
    let mut gone = false;
    let deadline = Instant::now() + Duration::from_secs(5);
    while Instant::now() < deadline {
        if !pid_exists(owner_pid) {
            gone = true;
            break;
        }
        std::thread::sleep(Duration::from_millis(200));
    }
    let family: Vec<u32> = uia_bridge::bind::snapshot_pids()
        .into_iter()
        .filter(|p| !pre.contains(p) && *p != std::process::id())
        .filter(|p| pid_exists(*p))
        .collect();
    let note = if family.is_empty() {
        "无残留".to_string()
    } else {
        format!("残留 {} 个，已清理", family.len())
    };
    for p in &family {
        kill(*p);
    }
    r.add(
        "9 gp_close + 进程族退出",
        cr == 0 && gone,
        format!("close_ret={cr}, owner_pid 消失={gone}, {note}"),
    );

    // 10. 错误可读
    let bad_ptr = uia_bridge::gp_get_prop(0x7FFF_FFFF, 1);
    let bad_is_null = bad_ptr.is_null();
    let bad_text = take(bad_ptr);
    let err = take(uia_bridge::gp_last_error());
    r.add(
        "10 失败时 last_error 可读",
        bad_is_null && !err.is_empty(),
        format!("null={bad_is_null}, prop_text={bad_text:?}, err={err:?}"),
    );

    // 11. 无泄漏
    let rss0 = win32::current_rss_kb();
    for _ in 0..300 {
        let _ = take(uia_bridge::gp_list_windows());
    }
    let rss1 = win32::current_rss_kb();
    let delta = rss1.saturating_sub(rss0);
    r.add(
        "11 300 轮无泄漏",
        delta < 20_000,
        format!("rss {rss0}KB -> {rss1}KB (+{delta}KB)"),
    );

    println!("\n结果：{}/{} 通过", r.passed(), r.rows.len());
    dump(&r, &report_path);
    std::process::exit(if r.passed() == r.rows.len() { 0 } else { 1 });
}

fn dump(r: &Report, path: &std::path::Path) {
    let rows: Vec<serde_json::Value> = r
        .rows
        .iter()
        .map(|(n, ok, d)| serde_json::json!({"check": n, "pass": ok, "detail": d}))
        .collect();
    let text = serde_json::json!({
        "schema": "p0-report/1",
        "passed": r.passed(),
        "total": r.rows.len(),
        "checks": rows,
    })
    .to_string();
    let _ = std::fs::write(path, text);
    println!("报告: {}", path.display());
}
