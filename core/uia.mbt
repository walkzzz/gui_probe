// core 包：UIA 桥的门面。
//
// 所有跨边界调用都在这里声明；上层只看 Session/ElemRef，不碰裸指针。
//
// 字符串往返规则（开发文档 v1.1 §5.1）：
//   入参：MoonBit Bytes -> uia_stub.c 里 dup 成 C 串 -> 调 Rust -> stub 释放副本。
//         Rust 侧对入参只读不释放，因此不会出现双重释放。
//   出参：Rust 返回 C 串 -> stub 拷进 MoonBit Bytes -> 立刻 gp_free_string。
//         于是 MoonBit 侧拿到的是受 GC 管理的 Bytes，没有"忘了释放"的可能。

// ---- 纯标量入口：直连 Rust ----

extern "C" fn gp_init(apartment : Int32) -> Int32 = "gp_init"

extern "C" fn gp_generation() -> Int32 = "gp_generation"

extern "C" fn gp_bind_window(launcher_pid : Int32, timeout_ms : Int32) -> Int32 = "gp_bind_window"

extern "C" fn gp_bound_pid() -> Int32 = "gp_bound_pid"

extern "C" fn gp_release(r : Int32) -> Unit = "gp_release"

extern "C" fn gp_live_handles() -> Int32 = "gp_live_handles"

extern "C" fn gp_invoke(r : Int32) -> Int32 = "gp_invoke"

extern "C" fn gp_toggle(r : Int32) -> Int32 = "gp_toggle"

extern "C" fn gp_select_item(r : Int32) -> Int32 = "gp_select_item"

extern "C" fn gp_close(r : Int32) -> Int32 = "gp_close"

// ---- 带字符串入参：经 stub 转换 ----

#borrow(exe, args_json, workdir)
extern "C" fn gpw_launch(exe : Bytes, args_json : Bytes, workdir : Bytes) -> Int32 = "gpw_launch"

#borrow(locator_json)
extern "C" fn gpw_find(parent : Int32, locator_json : Bytes) -> Int32 = "gpw_find"

#borrow(text)
extern "C" fn gpw_set_value(r : Int32, text : Bytes) -> Int32 = "gpw_set_value"

#borrow(out_path)
extern "C" fn gpw_screenshot(r : Int32, out_path : Bytes) -> Int32 = "gpw_screenshot"

// ---- 带字符串出参：经 stub 拷贝并释放 ----

extern "C" fn gpw_list_windows() -> Bytes = "gpw_list_windows"

extern "C" fn gpw_tree(root : Int32, depth : Int32, hide_offscreen : Int32) -> Bytes = "gpw_tree"

extern "C" fn gpw_get_prop(r : Int32, prop : Int32) -> Bytes = "gpw_get_prop"

extern "C" fn gpw_last_error() -> Bytes = "gpw_last_error"

// ---- 时序原语：由 uia_stub.c 转发到 Win32 ----

extern "C" fn gpw_sleep(ms : Int32) -> Unit = "gpw_sleep"

extern "C" fn gpw_ticks() -> Int64 = "gpw_ticks"

#borrow(path, content)
extern "C" fn gpw_write_file(path : Bytes, content : Bytes) -> Int32 = "gpw_write_file"

#borrow(path)
extern "C" fn gpw_read_file(path : Bytes) -> Bytes = "gpw_read_file"

#borrow(path)
extern "C" fn gpw_mkdirp(path : Bytes) -> Int32 = "gpw_mkdirp"

///|
/// 读整个文件为字符串（UTF-8）。失败返回空串——调用方据此判"没读到"。
pub fn read_text_file(path : String) -> String {
  text_of(gpw_read_file(bytes_of(path)))
}

///|
/// 覆盖写一个 UTF-8 文本文件，父目录不存在时先建。
pub fn write_text_file(path : String, content : String) -> Bool {
  let dir = match path.rev_find("/") {
    Some(i) => path[:i].to_owned()
    None =>
      match path.rev_find("\\") {
        Some(i) => path[:i].to_owned()
        None => ""
      }
  }
  if !dir.is_empty() {
    gpw_mkdirp(bytes_of(dir)) |> ignore
  }
  gpw_write_file(bytes_of(path), bytes_of(content)).to_int() == 0
}

///|
/// 错误码表，与 native/uia_bridge/src/error.rs 一一对应。
pub enum UiaError {
  Ok
  General
  Com
  Launch
  BindTimeout
  Stale
  NotFound
  BadArg
  Pattern
  Unknown(Int)
}

///|
pub fn UiaError::from_code(code : Int) -> UiaError {
  match code {
    0 => UiaError::Ok
    -1 => UiaError::General
    -2 => UiaError::Com
    -3 => UiaError::Launch
    -4 => UiaError::BindTimeout
    -5 => UiaError::Stale
    -6 => UiaError::NotFound
    -7 => UiaError::BadArg
    -8 => UiaError::Pattern
    _ => UiaError::Unknown(code)
  }
}

///|
pub fn UiaError::label(self : UiaError) -> String {
  match self {
    Ok => "E_OK"
    General => "E_GENERAL"
    Com => "E_COM"
    Launch => "E_LAUNCH"
    BindTimeout => "E_BIND_TIMEOUT"
    Stale => "E_STALE"
    NotFound => "E_NOT_FOUND"
    BadArg => "E_BAD_ARG"
    Pattern => "E_PATTERN"
    Unknown(c) => "E_UNKNOWN(" + c.to_string() + ")"
  }
}

///|
/// 元素句柄：20 位槽下标 + 11 位 generation。
/// 名字不用 Ref，避免和 core 里内置的 Ref[T] 撞。
pub struct ElemRef {
  idx : Int
  gen : Int
}

///|
pub fn ElemRef::from_raw(raw : Int) -> ElemRef {
  { idx: raw & 0xFFFFF, gen: (raw >> 20) & 0x7FF }
}

///|
pub fn ElemRef::to_raw(self : ElemRef) -> Int {
  (self.gen << 20) | self.idx
}

///|
pub fn ElemRef::none() -> ElemRef {
  { idx: 0, gen: 0 }
}

///|
pub fn ElemRef::is_none(self : ElemRef) -> Bool {
  self.to_raw() == 0
}

///|
pub fn ElemRef::equal(self : ElemRef, other : ElemRef) -> Bool {
  self.idx == other.idx && self.gen == other.gen
}

///|
pub fn ElemRef::to_string(self : ElemRef) -> String {
  "ref(\{self.idx},\{self.gen})"
}

///|
/// Bytes -> String（UTF-8）。非法字节序列退化为空串，不让上层处理异常。
pub fn text_of(b : Bytes) -> String {
  @utf8.decode(b) catch {
    _ => ""
  }
}

///|
/// String -> Bytes（UTF-8），供 stub 侧拷贝成 C 串。
pub fn bytes_of(s : String) -> Bytes {
  @utf8.encode(s)
}



