//! C 字符串跨边界：MoonBit 侧拿到指针后必须立刻 gp_free_string。

use std::ffi::{CStr, CString};
use std::os::raw::c_char;

/// 读入参。调用方保证指针有效；返回 None 表示非法。
pub unsafe fn read(p: *const c_char) -> Option<String> {
    if p.is_null() {
        return None;
    }
    let s = CStr::from_ptr(p);
    std::str::from_utf8(s.to_bytes()).ok().map(|v| v.to_owned())
}

pub fn read_or_empty(p: *const c_char) -> String {
    unsafe { read(p) }.unwrap_or_default()
}

/// 输出串。剔除 NUL，避免 CString::new 失败。
pub fn into_raw(mut s: String) -> *mut c_char {
    if s.as_bytes().contains(&0u8) {
        s = s.replace('\0', " ");
    }
    CString::new(s).map(|c| c.into_raw()).unwrap_or(std::ptr::null_mut())
}

#[no_mangle]
pub extern "C" fn gp_free_string(p: *mut c_char) {
    if p.is_null() {
        return;
    }
    unsafe {
        drop(CString::from_raw(p));
    }
}
