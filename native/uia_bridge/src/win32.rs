//! 手写最小 Win32 FFI。
//! 为什么不用 `windows` crate：避免与 uiautomation 内部的 windows 版本耦合，
//! 且这里只需要 12 个极稳定的导出符号。全部为 `extern "system"`。

use std::ffi::c_void;

pub type HWND = isize;
pub type HANDLE = isize;

pub const COINIT_APARTMENTTHREADED: u32 = 0x2;
pub const COINIT_MULTITHREADED: u32 = 0x0;
pub const TH32CS_SNAPPROCESS: u32 = 0x00000002;

#[repr(C)]
#[derive(Default)]
pub struct StartupInfoW {
    pub cb: u32,
    pub lp_reserved: *mut u16,
    pub lp_desktop: *mut u16,
    pub lp_title: *mut u16,
    pub dw_x: u32,
    pub dw_y: u32,
    pub dw_x_size: u32,
    pub dw_y_size: u32,
    pub dw_x_count_chars: u32,
    pub dw_y_count_chars: u32,
    pub dw_fill_attribute: u32,
    pub dw_flags: u32,
    pub w_show_window: u16,
    pub cb_reserved2: u16,
    pub lp_reserved2: *mut u8,
    pub h_std_input: HANDLE,
    pub h_std_output: HANDLE,
    pub h_std_error: HANDLE,
}

#[repr(C)]
#[derive(Default)]
pub struct ProcessInformation {
    pub h_process: HANDLE,
    pub h_thread: HANDLE,
    pub dw_process_id: u32,
    pub dw_thread_id: u32,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub struct ProcessEntry32W {
    pub dw_size: u32,
    pub cnt_usage: u32,
    pub th32_process_id: u32,
    pub th32_default_heap_id: usize,
    pub th32_module_id: u32,
    pub cnt_threads: u32,
    pub th32_parent_process_id: u32,
    pub pc_pri_class_base: i32,
    pub dw_flags: u32,
    pub sz_exe_file: [u16; 260],
}

impl Default for ProcessEntry32W {
    fn default() -> Self {
        Self {
            dw_size: std::mem::size_of::<Self>() as u32,
            cnt_usage: 0,
            th32_process_id: 0,
            th32_default_heap_id: 0,
            th32_module_id: 0,
            cnt_threads: 0,
            th32_parent_process_id: 0,
            pc_pri_class_base: 0,
            dw_flags: 0,
            sz_exe_file: [0; 260],
        }
    }
}

#[repr(C)]
#[derive(Default)]
pub struct ProcessMemoryCounters {
    pub cb: u32,
    pub page_fault_count: u32,
    pub peak_working_set_size: usize,
    pub working_set_size: usize,
    pub quota_peak_paged_pool_usage: usize,
    pub quota_paged_pool_usage: usize,
    pub quota_peak_non_paged_pool_usage: usize,
    pub quota_non_paged_pool_usage: usize,
    pub pagefile_usage: usize,
    pub peak_pagefile_usage: usize,
}

#[link(name = "user32")]
extern "system" {
    pub fn EnumWindows(cb: extern "system" fn(HWND, isize) -> i32, lp: isize) -> i32;
    pub fn IsWindowVisible(h: HWND) -> i32;
    pub fn GetWindowTextW(h: HWND, buf: *mut u16, n: i32) -> i32;
    pub fn GetClassNameW(h: HWND, buf: *mut u16, n: i32) -> i32;
    pub fn GetWindowThreadProcessId(h: HWND, pid: *mut u32) -> u32;
}

#[link(name = "kernel32")]
extern "system" {
    pub fn CreateProcessW(
        app: *const u16,
        cmd: *mut u16,
        pa: *const c_void,
        ta: *const c_void,
        inherit: i32,
        flags: u32,
        env: *const c_void,
        dir: *const u16,
        si: *mut StartupInfoW,
        pi: *mut ProcessInformation,
    ) -> i32;
    pub fn CloseHandle(h: HANDLE) -> i32;
    pub fn CreateToolhelp32Snapshot(flags: u32, pid: u32) -> HANDLE;
    pub fn Process32FirstW(snap: HANDLE, pe: *mut ProcessEntry32W) -> i32;
    pub fn Process32NextW(snap: HANDLE, pe: *mut ProcessEntry32W) -> i32;
    pub fn SearchPathW(
        path: *const u16,
        file: *const u16,
        ext: *const u16,
        n: u32,
        buf: *mut u16,
        part: *mut *mut u16,
    ) -> u32;
    pub fn GetCurrentProcess() -> HANDLE;
    pub fn OpenProcess(access: u32, inherit: i32, pid: u32) -> HANDLE;
    pub fn TerminateProcess(h: HANDLE, code: u32) -> i32;
}

#[link(name = "psapi")]
extern "system" {
    pub fn GetProcessMemoryInfo(h: HANDLE, c: *mut ProcessMemoryCounters, cb: u32) -> i32;
}

#[link(name = "ole32")]
extern "system" {
    pub fn CoInitializeEx(pv: *const c_void, coinit: u32) -> i32;
    pub fn CoUninitialize();
}

pub fn wide(s: &str) -> Vec<u16> {
    s.encode_utf16().chain(std::iter::once(0)).collect()
}

pub fn from_wide(buf: &[u16]) -> String {
    let end = buf.iter().position(|&c| c == 0).unwrap_or(buf.len());
    String::from_utf16_lossy(&buf[..end])
}

pub fn window_title(h: HWND) -> String {
    let mut buf = [0u16; 512];
    let n = unsafe { GetWindowTextW(h, buf.as_mut_ptr(), buf.len() as i32) };
    if n <= 0 {
        return String::new();
    }
    from_wide(&buf[..(n as usize).min(buf.len())])
}

pub fn window_class(h: HWND) -> String {
    let mut buf = [0u16; 256];
    let n = unsafe { GetClassNameW(h, buf.as_mut_ptr(), buf.len() as i32) };
    if n <= 0 {
        return String::new();
    }
    from_wide(&buf[..(n as usize).min(buf.len())])
}

pub fn window_pid(h: HWND) -> u32 {
    let mut pid: u32 = 0;
    unsafe {
        GetWindowThreadProcessId(h, &mut pid);
    }
    pid
}

/// 用 SearchPathW 解析裸文件名（如 "notepad.exe"）；带路径则原样返回。
pub fn resolve_exe(exe: &str) -> String {
    if exe.contains('\\') || exe.contains('/') || exe.contains(':') {
        return exe.to_string();
    }
    let w = wide(exe);
    let mut buf = [0u16; 1024];
    let n = unsafe {
        SearchPathW(
            std::ptr::null(),
            w.as_ptr(),
            std::ptr::null(),
            buf.len() as u32,
            buf.as_mut_ptr(),
            std::ptr::null_mut(),
        )
    };
    if n == 0 || n as usize >= buf.len() {
        exe.to_string()
    } else {
        from_wide(&buf[..n as usize])
    }
}

pub fn current_rss_kb() -> u64 {
    let mut c = ProcessMemoryCounters::default();
    c.cb = std::mem::size_of::<ProcessMemoryCounters>() as u32;
    let ok = unsafe { GetProcessMemoryInfo(GetCurrentProcess(), &mut c, c.cb) };
    if ok == 0 {
        0
    } else {
        (c.working_set_size / 1024) as u64
    }
}
