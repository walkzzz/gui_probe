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
/// 输入法/文本服务宿主窗口：长得像顶层窗口，但不是应用窗口。
fn is_host_window(w: &WinInfo) -> bool {
    let cls = w.class.to_lowercase();
    cls.contains("inputsite") || cls.contains("msctf") || cls.contains("ime")
}

/// "像应用主窗口"的程度排序（越小越像）。只有一个定义，launch 的候选排序和"已存在就用"
/// 的捷径都走它——否则两处规则会漂移，一边排除了输入法宿主、另一边又选中它。
///
/// - 输入法宿主（InputSiteWindowClass / MSCTFIME）不是应用窗口：WindowsApps 记事本冷启动时
///   进程里先出现它，旧逻辑会选中它，于是树里只有 1 个节点，用例报"没有 Document"。
/// - 空标题的窗口通常不是主窗口。
/// - 标题像目标应用的优先。
/// - 最后才看"是不是 launcher 自己的窗口"。
fn app_window_rank(w: &WinInfo, launcher_pid: u32) -> (u8, u8, u8, u8, u8) {
    let rank_ime = if is_host_window(w) { 1 } else { 0 };
    let rank_title = if w.title.trim().is_empty() { 1 } else { 0 };
    let t = w.title.to_lowercase();
    let rank_app = if t.contains("notepad") || t.contains("记事本") {
        0
    } else {
        1
    };
    // "标签条"型壳窗口：标题里没有 ` - ` 分隔的应用名后缀，就是应用名本身。
    // 记事本把标签条做成独立顶层窗口（标题 `记事本`，浅树 7 节点），主窗口叫
    // `无标题 - 记事本`（40+ 节点）。两者 pid 相同，只看 pid/标题分不出来 ——
    // 实测这条不分会稳定选到壳，`cli case` 的 Document 断言就永远挂。
    let rank_shell = if w.title.contains(" - ") { 0 } else { 1 };
    let rank_launcher = if w.pid == launcher_pid { 0 } else { 1 };
    (rank_ime, rank_title, rank_app, rank_shell, rank_launcher)
}

pub fn bind_window(
    pre_pids: &HashSet<u32>,
    pre_hwnds: &HashSet<isize>,
    launcher_pid: u32,
    timeout_ms: u64,
    skip: &HashSet<isize>,
) -> Result<WinInfo, String> {
    let deadline = Instant::now() + Duration::from_millis(timeout_ms);
    let mut seen: Vec<WinInfo>;

    // 先走一条"已经起来就别等"的捷径。
    // 为什么：desk-snap / desk-locate / desk-click 每次都新起一个 cli 进程，pre_* 快照是
    // 这个进程刚启动时的样子，所以窗口早就存在、永远不是"新窗口" —— 旧逻辑要一路轮询到
    // 超时（实测 desk-snap 冷启动 8–12s），而且中途候选集变化还可能选到输入法宿主。
    // 调用者既然明确给了 pid，这个 pid 已经有像样的顶层窗口就直接用，不必等。
    //
    // 但"有顶层窗口"不等于"是主窗口"：Windows 11 记事本把标签条做成独立顶层窗口，
    // 标题就叫 `记事本`，浅树只有 7 个壳节点；主窗口叫 `无标题 - 记事本`。
    // 所以这里优先"标题带 ` - ` 应用名后缀"的那个；只有壳时最多等 1.5s 看主窗口是否出现
    // （记事本冷启动实测 1–2s）。判断全是 Win32 属性，不碰 UIA ——
    // 曾经用 UIA 量树来判，结果在窗口未响应时把一次 explore 卡死 30 分钟。
    // `skip` 是调用方已经试过、确认是壳的窗口，别再选它。
    let shortcut_deadline = Instant::now() + Duration::from_millis(1500);
    loop {
        let mut mine: Vec<WinInfo> = list_visible()
            .into_iter()
            .filter(|w| w.pid == launcher_pid && !skip.contains(&w.hwnd) && !is_host_window(w))
            .collect();
        if !mine.is_empty() {
            let has_suffix = mine.iter().any(|w| w.title.contains(" - "));
            if has_suffix {
                mine.retain(|w| w.title.contains(" - "));
            } else if Instant::now() < shortcut_deadline {
                thread::sleep(Duration::from_millis(100));
                continue;
            }
            mine.sort_by_key(|w| app_window_rank(w, launcher_pid));
            return Ok(mine.remove(0));
        }
        if Instant::now() >= shortcut_deadline {
            break;
        }
        thread::sleep(Duration::from_millis(100));
    }

    loop {
        let cur = snapshot_pids();
        let new_pids: HashSet<u32> = cur.difference(pre_pids).copied().collect();
        let wins = list_visible();
        seen = wins.clone();

        // 两种都算"launch 带来的新窗口"：新进程的窗口，或已有进程里新开的窗口（单实例 SUT）。
        // 输入法宿主（InputSiteWindowClass / MSCTFIME）一律不当候选：它不是应用窗口，
        // 选中它只会采到 1 个节点。以前靠排序把它压低，但候选集里只剩它时仍会中招。
        let mut cands: Vec<WinInfo> = wins
            .into_iter()
            .filter(|w| !is_host_window(w))
            .filter(|w| new_pids.contains(&w.pid) || !pre_hwnds.contains(&w.hwnd))
            .filter(|w| !skip.contains(&w.hwnd))
            .collect();

        if !cands.is_empty() {
            // 和捷径同一条规则：优先"标题带 ` - ` 应用名后缀"的主窗口；只有壳（标签条）
            // 时继续等主窗口出现，等不到再退而求其次。纯 Win32 属性，不碰 UIA。
            let has_suffix = cands.iter().any(|w| w.title.contains(" - "));
            if has_suffix {
                cands.retain(|w| w.title.contains(" - "));
                let launcher = launcher_pid;
                cands.sort_by_key(|w| app_window_rank(w, launcher));
                return Ok(cands.remove(0));
            }
            if Instant::now() >= deadline {
                let launcher = launcher_pid;
                cands.sort_by_key(|w| app_window_rank(w, launcher));
                return Ok(cands.remove(0));
            }
            thread::sleep(Duration::from_millis(100));
            continue;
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
