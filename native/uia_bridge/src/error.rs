//! 错误码与错误文本。
//! 约定：导出函数失败返回负值，细节进 `Ctx.err`（由 gp_last_error 取）。

use std::cell::RefCell;

pub const E_OK: i32 = 0;
pub const E_GENERAL: i32 = -1;
pub const E_COM: i32 = -2;
pub const E_LAUNCH: i32 = -3;
pub const E_BIND_TIMEOUT: i32 = -4;
pub const E_STALE: i32 = -5;
pub const E_NOT_FOUND: i32 = -6;
pub const E_BAD_ARG: i32 = -7;
pub const E_PATTERN: i32 = -8;

thread_local! {
    static BOOT_ERR: RefCell<String> = RefCell::new(String::new());
}

pub fn set_boot(msg: impl Into<String>) {
    BOOT_ERR.with(|c| *c.borrow_mut() = msg.into());
}

pub fn boot_err() -> String {
    BOOT_ERR.with(|c| c.borrow().clone())
}

pub fn hr_text(code: i32) -> String {
    format!("HRESULT 0x{:08X}", code as u32)
}
