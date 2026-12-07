//! gui-probe 的 UIA 桥：C ABI 平铺导出。
//!
//! 约定（与开发文档 §5.1 一致）：
//! - 返回字符串的函数一律返回 `*mut c_char`，调用方读完必须 `gp_free_string`。
//! - 返回句柄的函数返回 `i32`，低 20 位是槽下标、高 11 位是 generation；
//!   两者必须同时匹配，否则 `STALE_HANDLE`。
//! - 失败返回负值，细节由 `gp_last_error()` 取。

pub mod bind;
pub mod cstr;
pub mod error;
pub mod input;
pub mod sta;
pub mod tree;
pub mod win32;

use std::os::raw::c_char;
use std::path::Path;

use serde_json::json;
use uiautomation::patterns::{
    UIInvokePattern, UISelectionItemPattern, UITogglePattern, UIValuePattern, UIWindowPattern,
};
use uiautomation::screenshots::Screenshot;
use uiautomation::UIElement;

use sta::{call, ensure_started, Ctx, Out};

fn as_i32(o: Option<Out>) -> i32 {
    match o {
        Some(Out::Int(v)) => v as i32,
        Some(_) => error::E_GENERAL,
        None => error::E_COM,
    }
}

fn as_text(o: Option<Out>) -> *mut c_char {
    match o {
        Some(Out::Text(s)) => cstr::into_raw(s),
        _ => std::ptr::null_mut(),
    }
}

fn do_invoke(el: &UIElement) -> uiautomation::Result<()> {
    el.get_pattern::<UIInvokePattern>()?.invoke()
}
fn do_toggle(el: &UIElement) -> uiautomation::Result<()> {
    el.get_pattern::<UITogglePattern>()?.toggle()
}
fn do_select(el: &UIElement) -> uiautomation::Result<()> {
    el.get_pattern::<UISelectionItemPattern>()?.select()
}
fn do_close(el: &UIElement) -> uiautomation::Result<()> {
    el.get_pattern::<UIWindowPattern>()?.close()
}

fn act_on(r: i32, label: &str, f: fn(&UIElement) -> uiautomation::Result<()>) -> i32 {
    let label = label.to_string();
    let out = call(move |ctx: &mut Ctx| {
        if ctx.slot(r).is_none() {
            return ctx.set_err(error::E_STALE, format!("{label}: stale handle"));
        }
        let el = ctx.slot(r).unwrap();
        match f(el) {
            Ok(()) => Out::Int(0),
            Err(e) => {
                ctx.err = format!("{label} failed: {e}");
                Out::Int(error::E_GENERAL as i64)
            }
        }
    });
    as_i32(out)
}

// ── 生命周期 ─────────────────────────────────────────────

#[no_mangle]
pub extern "C" fn gp_init(apartment: i32) -> i32 {
    match ensure_started(apartment == 0) {
        Ok(()) => error::E_OK,
        Err(e) => {
            error::set_boot(e);
            error::E_COM
        }
    }
}

#[no_mangle]
pub extern "C" fn gp_generation() -> i32 {
    as_i32(call(|ctx: &mut Ctx| Out::Int(ctx.cur_gen as i64)))
}

// ── 启动与绑定 ───────────────────────────────────────────

#[no_mangle]
pub extern "C" fn gp_launch(
    exe: *const c_char,
    args_json: *const c_char,
    workdir: *const c_char,
) -> i32 {
    let exe_s = cstr::read_or_empty(exe);
    if exe_s.is_empty() {
        error::set_boot("exe_path 为空");
        return error::E_BAD_ARG;
    }
    let raw_args = cstr::read_or_empty(args_json);
    let args: Vec<String> = if raw_args.trim().is_empty() {
        Vec::new()
    } else {
        serde_json::from_str(&raw_args).unwrap_or_default()
    };
    let wd = {
        let s = cstr::read_or_empty(workdir);
        if s.is_empty() {
            None
        } else {
            Some(s)
        }
    };

    let pre = bind::snapshot_pids();
    let pre_w = bind::snapshot_hwnds();
    match bind::launch(&exe_s, &args, wd.as_deref()) {
        Ok(pid) => {
            let pid_i = pid as i64;
            let _ = call(move |ctx: &mut Ctx| {
                ctx.pre_pids = pre;
                ctx.pre_hwnds = pre_w;
                Out::Int(pid_i)
            });
            pid as i32
        }
        Err(e) => {
            error::set_boot(e);
            error::E_LAUNCH
        }
    }
}

#[no_mangle]
pub extern "C" fn gp_bind_window(launcher_pid: i32, timeout_ms: i32) -> i32 {
    let t = if timeout_ms <= 0 {
        8000u64
    } else {
        timeout_ms as u64
    };
    let pid = launcher_pid as u32;
    let out = call(move |ctx: &mut Ctx| {
        let pre = ctx.pre_pids.clone();
        let pre_w = ctx.pre_hwnds.clone();
        // 一次 bind 就够：挑"主窗口而不是标签条壳"的判断已经在 bind_window 里做完
        //（纯 Win32 属性 + 最多 1.5s 等待）。wire 上不能有第二次 bind，
        // 否则录制/回放的序列会错位（实测 replay-accept 报 `期望 op=bind，实际 op=release`）。
        // 这里也不再量树：跨进程 UIA 遍历在窗口未响应时会长时间阻塞，
        // 实测把一次 explore 卡死 30 分钟。树够不够大由调用方自己的 tree 调用暴露。
        let skip: std::collections::HashSet<isize> = std::collections::HashSet::new();
        match bind::bind_window(&pre, &pre_w, pid, t, &skip) {
            Ok(w) => {
                let win_pid = w.pid;
                match bind::element_for_window(ctx, w.pid, &w.title) {
                    Some(el) => {
                        ctx.bound_pid = win_pid;
                        Out::Int(ctx.alloc(el, w.hwnd) as i64)
                    }
                    None => ctx.set_err(
                        error::E_BIND_TIMEOUT,
                        format!(
                            "窗口已出现但未取到 UIA 元素: title={} pid={} class={}",
                            w.title, w.pid, w.class
                        ),
                    ),
                }
            }
            Err(e) => ctx.set_err(error::E_BIND_TIMEOUT, e),
        }
    });
    as_i32(out)
}

/// 最近一次 bind 选中的窗口进程 pid（0 = 还没绑过）。
/// 调用方拿到它之后再用它做 snap/locate/click，就不用每次重新猜窗口——
/// 记事本的 launcher pid 与窗口 pid 常常不是一个，拿 launcher pid 去猜既慢又容易猜错。
#[no_mangle]
pub extern "C" fn gp_bound_pid() -> i32 {
    let out = call(|ctx: &mut Ctx| Out::Int(ctx.bound_pid as i64));
    as_i32(out)
}

#[no_mangle]
pub extern "C" fn gp_list_windows() -> *mut c_char {
    let out = call(|_ctx: &mut Ctx| {
        let wins = bind::list_visible();
        let arr: Vec<serde_json::Value> = wins
            .iter()
            .map(|w| {
                json!({
                    "pid": w.pid,
                    "hwnd": w.hwnd,
                    "title": w.title,
                    "class": w.class,
                })
            })
            .collect();
        Out::Text(json!({ "count": arr.len(), "windows": arr }).to_string())
    });
    as_text(out)
}

// ── 采集 ─────────────────────────────────────────────────

#[no_mangle]
pub extern "C" fn gp_tree(root: i32, depth: i32, hide_offscreen: i32) -> *mut c_char {
    let d = if depth <= 0 { 8 } else { depth };
    let hide = hide_offscreen != 0;
    let out = call(move |ctx: &mut Ctx| {
        if ctx.slot(root).is_none() {
            return ctx.set_err(error::E_STALE, "gp_tree: stale handle");
        }
        let el = ctx.slot(root).unwrap();
        let (v, stats) = tree::build_tree(&ctx.walker, el, d, hide);
        Out::Text(
            json!({
                "root": v,
                "nodes": stats.nodes,
                "truncated": stats.truncated,
                "generation": ctx.cur_gen,
            })
            .to_string(),
        )
    });
    as_text(out)
}

#[no_mangle]
pub extern "C" fn gp_find(parent: i32, locator_json: *const c_char) -> i32 {
    let raw = cstr::read_or_empty(locator_json);
    let v: serde_json::Value = match serde_json::from_str(&raw) {
        Ok(v) => v,
        Err(_) => {
            error::set_boot(format!("locator_json 解析失败: {raw}"));
            return error::E_BAD_ARG;
        }
    };
    let kind = v["kind"].as_str().unwrap_or("").to_string();
    let value = v["value"].as_str().unwrap_or("").to_string();
    if kind.is_empty() {
        error::set_boot("locator_json 缺少 kind");
        return error::E_BAD_ARG;
    }
    let out = call(move |ctx: &mut Ctx| {
        if ctx.slot(parent).is_none() {
            return ctx.set_err(error::E_STALE, "gp_find: stale parent");
        }
        let el = ctx.slot(parent).unwrap();
        match tree::find_child(&ctx.walker, el, &kind, &value, 12) {
            Some(e) => Out::Int(ctx.alloc(e, 0) as i64),
            None => ctx.set_err(
                error::E_NOT_FOUND,
                format!("未找到 kind={kind} value={value}"),
            ),
        }
    });
    as_i32(out)
}

#[no_mangle]
pub extern "C" fn gp_get_prop(r: i32, prop: i32) -> *mut c_char {
    let out = call(move |ctx: &mut Ctx| {
        if ctx.slot(r).is_none() {
            return ctx.set_err(error::E_STALE, "gp_get_prop: stale handle");
        }
        let el = ctx.slot(r).unwrap();
        match tree::prop_text(ctx, el, r, prop) {
            Ok(s) => Out::Text(s),
            Err(code) => {
                ctx.err = format!("bad prop: {prop}");
                Out::Int(code as i64)
            }
        }
    });
    as_text(out)
}

#[no_mangle]
pub extern "C" fn gp_screenshot(r: i32, out_path: *const c_char) -> i32 {
    let path = cstr::read_or_empty(out_path);
    if path.is_empty() {
        error::set_boot("out_path 为空");
        return error::E_BAD_ARG;
    }
    let out = call(move |ctx: &mut Ctx| {
        if ctx.slot(r).is_none() {
            return ctx.set_err(error::E_STALE, "gp_screenshot: stale handle");
        }
        let el = ctx.slot(r).unwrap();
        let p = Path::new(&path);
        if let Some(dir) = p.parent() {
            let _ = std::fs::create_dir_all(dir);
        }
        let shot = match Screenshot::capture_element(el) {
            Ok(s) => s,
            Err(e) => {
                ctx.err = format!("capture_element failed: {e}");
                return Out::Int(error::E_GENERAL as i64);
            }
        };
        match shot.save_png(p) {
            Ok(()) => Out::Int(0),
            Err(e) => {
                ctx.err = format!("save_png failed: {e}");
                Out::Int(error::E_GENERAL as i64)
            }
        }
    });
    as_i32(out)
}

// ── 动作 ─────────────────────────────────────────────────

#[no_mangle]
pub extern "C" fn gp_invoke(r: i32) -> i32 {
    act_on(r, "gp_invoke", do_invoke)
}

#[no_mangle]
pub extern "C" fn gp_toggle(r: i32) -> i32 {
    act_on(r, "gp_toggle", do_toggle)
}

#[no_mangle]
pub extern "C" fn gp_select_item(r: i32) -> i32 {
    act_on(r, "gp_select_item", do_select)
}

#[no_mangle]
pub extern "C" fn gp_close(r: i32) -> i32 {
    act_on(r, "gp_close", do_close)
}

#[no_mangle]
pub extern "C" fn gp_set_value(r: i32, text: *const c_char) -> i32 {
    let v = cstr::read_or_empty(text);
    let out = call(move |ctx: &mut Ctx| {
        if ctx.slot(r).is_none() {
            return ctx.set_err(error::E_STALE, "gp_set_value: stale handle");
        }
        // 顺序：ValuePattern → 键盘回退。两条都失败才报错，错误里带上两次原因。
        let mut ok = false;
        let why = {
            let el = ctx.slot(r).unwrap();
            match el.get_pattern::<UIValuePattern>() {
                Ok(p) => match p.set_value(&v) {
                    Ok(()) => {
                        ok = true;
                        String::new()
                    }
                    Err(e) => format!("value: {e}"),
                },
                Err(e) => format!("value pattern unavailable: {e}"),
            }
        };
        if ok {
            ctx.err.clear();
            return Out::Int(0);
        }
        let kb = input::set_text_by_keyboard(ctx.slot(r).unwrap(), &v);
        match kb {
            Ok(()) => {
                ctx.err = "gp_set_value: keyboard fallback used".to_string();
                Out::Int(0)
            }
            Err(e) => {
                ctx.err = format!("gp_set_value failed: {why}; keyboard: {e}");
                Out::Int(error::E_PATTERN as i64)
            }
        }
    });
    as_i32(out)
}

// ── 释放与错误 ───────────────────────────────────────────

#[no_mangle]
pub extern "C" fn gp_release(r: i32) {
    let _ = call(move |ctx: &mut Ctx| {
        ctx.release(r);
        Out::Unit
    });
}

#[no_mangle]
pub extern "C" fn gp_last_error() -> *mut c_char {
    let out = call(|ctx: &mut Ctx| Out::Text(ctx.err.clone()));
    match out {
        Some(Out::Text(s)) if !s.is_empty() => cstr::into_raw(s),
        _ => cstr::into_raw(error::boot_err()),
    }
}

/// 诊断用：句柄表里还活着几个。
#[no_mangle]
pub extern "C" fn gp_live_handles() -> i32 {
    as_i32(call(|ctx: &mut Ctx| Out::Int(ctx.live_count() as i64)))
}
