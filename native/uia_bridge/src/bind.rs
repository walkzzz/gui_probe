//! 启动 + 绑定窗口。
//!
//! 记事本实测（Windows 11 build 26200）：`notepad.exe` 只是转发壳，一次启动产生
//! 两个进程，真正持有窗口的那个 pid 与 CreateProcess 返回的 pid 不同。
//! 所以"启动"与"绑定"必须分成两步，且绑定靠 "新出现的可见顶层窗口" 判定，
//! 不能靠 pid。

use std::cell::RefCell;
use std::collections::HashSet;
use std::thread;
use std::time::{Duration, Instant};

use uiautomation::UIElement;

use crate::sta::Ctx;
use crate::win32;

#[derive(Debug, Clone)]
pub struct WinInfo {
    pub hwnd: isize,
    pub pid: u32,
    pub title: String,
    pub class: String,
}

thread_local! {
    static WINS: RefCell<Vec<WinInfo>> = RefCell::new(Vec::new());
}

extern "system" fn enum_cb(hwnd: isize, _lp: isize) -> i32 {
    unsafe {
        if win32::IsWindowVisible(hwnd) == 0 {
            return 1;
        }
    }
    let title = win32::window_title(hwnd);
    if title.trim().is_empty() {
        return 1;
    }
    let class = win32::window_class(hwnd);
    let pid = win32::window_pid(hwnd);
    WINS.with(|w| {
        w.borrow_mut().push(WinInfo {
            hwnd,
            pid,
            title,
            class,
        })
    });
    1
}

pub fn list_visible() -> Vec<WinInfo> {
    WINS.with(|w| w.borrow_mut().clear());
    unsafe {
        win32::EnumWindows(enum_cb, 0);
    }
    WINS.with(|w| w.borrow().clone())
}

pub fn snapshot_pids() -> HashSet<u32> {
    let mut set = HashSet::new();
    unsafe {
        let snap = win32::CreateToolhelp32Snapshot(win32::TH32CS_SNAPPROCESS, 0);
        if snap == -1 {
            return set;
        }
        let mut pe = win32::ProcessEntry32W::default();
        let mut ok = win32::Process32FirstW(snap, &mut pe);
        while ok != 0 {
            set.insert(pe.th32_process_id);
            pe.dw_size = std::mem::size_of::<win32::ProcessEntry32W>() as u32;
            ok = win32::Process32NextW(snap, &mut pe);
        }
        win32::CloseHandle(snap);
    }
    set
}

/// launch 前的可见窗口快照（hwnd）。用于识别"旧进程里新开的窗口"：
/// Win11 记事本把新文档并进已有进程，pid 不会变，但 hwnd 是新的。
pub fn snapshot_hwnds() -> HashSet<isize> {
    list_visible().iter().map(|w| w.hwnd).collect()
}

pub fn launch(exe: &str, args: &[String], workdir: Option<&str>) -> Result<u32, String> {
    let full = win32::resolve_exe(exe);
    let mut cmd = format!("\"{full}\"");
    for a in args {
        cmd.push(' ');
        if a.contains(' ') {
            cmd.push('"');
            cmd.push_str(a);
            cmd.push('"');
        } else {
            cmd.push_str(a);
        }
    }
    let cmd_w = win32::wide(&cmd);
    let dir_w = workdir.map(win32::wide);

    let mut si = win32::StartupInfoW::default();
    si.cb = std::mem::size_of::<win32::StartupInfoW>() as u32;
    let mut pi = win32::ProcessInformation::default();

    let ok = unsafe {
        win32::CreateProcessW(
            std::ptr::null(),
            cmd_w.as_ptr() as *mut u16,
            std::ptr::null(),
            std::ptr::null(),
            0,
            0,
            std::ptr::null(),
            dir_w
                .as_ref()
                .map(|v| v.as_ptr())
                .unwrap_or(std::ptr::null()),
            &mut si,
            &mut pi,
        )
    };
    if ok == 0 {
        return Err(format!("CreateProcessW failed: {full}"));
    }
    unsafe {
        win32::CloseHandle(pi.h_thread);
        win32::CloseHandle(pi.h_process);
    }
    Ok(pi.dw_process_id)
}

/// 绑定：在 timeout 内找 "新出现、可见、有标题" 的顶层窗口。
/// 这里的 sleep 是有界轮询的节拍，不是"盲等"——条件与超时都在。
pub fn bind_window(
    pre_pids: &HashSet<u32>,
    pre_hwnds: &HashSet<isize>,
    launcher_pid: u32,
    timeout_ms: u64,
) -> Result<WinInfo, String> {
    let deadline = Instant::now() + Duration::from_millis(timeout_ms);
    let mut seen: Vec<WinInfo>;

    loop {
        let cur = snapshot_pids();
        let new_pids: HashSet<u32> = cur.difference(pre_pids).copied().collect();
        let wins = list_visible();
        seen = wins.clone();

        // 两种都算"launch 带来的新窗口"：新进程的窗口，或已有进程里新开的窗口（单实例 SUT）。
        let mut cands: Vec<WinInfo> = wins
            .into_iter()
            .filter(|w| new_pids.contains(&w.pid) || !pre_hwnds.contains(&w.hwnd))
            .collect();

        if !cands.is_empty() {
            // 排序：launcher 自己的窗口优先，其次标题含 notepad/记事本，再按面积
            cands.sort_by_key(|w| {
                let rank_launcher = if w.pid == launcher_pid { 0 } else { 1 };
                let rank_app = {
                    let t = w.title.to_lowercase();
                    if t.contains("notepad") || t.contains("记事本") {
                        0
                    } else {
                        1
                    }
                };
                (rank_launcher, rank_app)
            });
            return Ok(cands.remove(0));
        }

        if Instant::now() >= deadline {
            let hint = seen
                .iter()
                .map(|w| format!("{}(pid={},class={})", w.title, w.pid, w.class))
                .collect::<Vec<_>>()
                .join("; ");
            return Err(format!(
                "TIMEOUT_NO_WINDOW after {}ms (launcher_pid={}, 可见窗口: {})",
                timeout_ms, launcher_pid, hint
            ));
        }
        thread::sleep(Duration::from_millis(100));
    }
}

/// 把 hwnd 对应的窗口找成 UIA 元素：优先 pid+title 精确匹配，退化到 pid 匹配。
pub fn element_for_window(ctx: &mut Ctx, pid: u32, title: &str) -> Option<UIElement> {
    if let Ok(root) = ctx.auto.get_root_element() {
        if let Some(kids) = ctx.walker.get_children(&root) {
            let mut by_pid: Option<UIElement> = None;
            for k in kids {
                let kpid = k.get_process_id().unwrap_or(0);
                if kpid != pid {
                    continue;
                }
                let kname = k.get_name().unwrap_or_default();
                if kname == title {
                    return Some(k);
                }
                if by_pid.is_none() {
                    by_pid = Some(k);
                }
            }
            if let Some(e) = by_pid {
                return Some(e);
            }
        }
    }
    None
}
