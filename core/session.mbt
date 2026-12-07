// core 包：会话。把一次 COM/STA 生命周期内的所有调用收在一起。
//
// 所有桥调用都走 `self.bridge`：真桥是 `Bridge::real()`，测试里换成 fake 或回放，
// 这样 session/explore 的逻辑不需要真的开记事本也能被覆盖到。

///|
pub struct Session {
  mut root : ElemRef
  mut generation : Int
  mut last_error : String
  bridge : Bridge
}

///|
/// 失败时统一在这里补错误串，方便上层直接打印。
fn explain(code : Int, ctx : String, detail : String) -> String {
  let label = UiaError::from_code(code).label()
  if detail.is_empty() {
    ctx + ": " + label
  } else {
    ctx + ": " + label + " / " + detail
  }
}

///|
/// 起会话（可注入桥）。STA（apartment=0）是默认值，记事本这类 WinUI3 应用在 STA 下更稳。
pub fn Session::open_with(
  bridge : Bridge,
  cfg : @shared.SessionConfig,
) -> Result[Session, String] {
  let code = (bridge.init)(cfg.apartment).to_int()
  if code == 0 {
    Ok({
      root: ElemRef::none(),
      generation: (bridge.generation)().to_int(),
      last_error: "",
      bridge,
    })
  } else {
    Err(explain(code, "gp_init", text_of((bridge.last_error)())))
  }
}

///|
/// 起会话（真桥）。生产代码与非测试脚本都走这里。
pub fn Session::open(cfg : @shared.SessionConfig) -> Result[Session, String] {
  Session::open_with(Bridge::real(), cfg)
}

///|
/// 只启动进程，不等窗口 —— 记事本会一次拉起两个进程，窗口属于谁必须靠 bind 判定。
pub fn Session::launch(
  self : Session,
  exe : String,
  args_json : String,
  workdir : String,
) -> Result[Int, String] {
  let code = (self.bridge.launch)(exe, args_json, workdir).to_int()
  if code > 0 {
    Ok(code)
  } else {
    self.last_error = text_of((self.bridge.last_error)())
    Err(explain(code, "gp_launch", self.last_error))
  }
}

///|
/// 绑定到“新出现、可见、有标题”的窗口，成功后 root 指向窗口元素。
pub fn Session::bind(
  self : Session,
  launcher_pid : Int,
  timeout_ms : Int,
) -> Result[Unit, String] {
  let raw = (self.bridge.bind)(launcher_pid, timeout_ms).to_int()
  if raw > 0 {
    self.root = ElemRef::from_raw(raw)
    self.generation = (self.bridge.generation)().to_int()
    Ok(())
  } else {
    self.last_error = text_of((self.bridge.last_error)())
    Err(explain(raw, "gp_bind_window", self.last_error))
  }
}

///|
/// 最近一次 bind 选中的窗口进程 pid（0 = 没绑过）。
/// 与 launcher pid 分开暴露：记事本是"启动器 + 真窗口"两段式，后续 snap/locate/click
/// 都要用窗口 pid，否则每次都得重新猜窗口（慢，而且会猜到输入法宿主上）。
pub fn Session::bound_pid(self : Session) -> Int {
  (self.bridge.bound_pid)().to_int()
}

///|
/// 采集原始树 JSON。不做解析，解析交给 snapshot.mbt。
pub fn Session::tree_json(
  self : Session,
  depth : Int,
  hide_offscreen : Bool,
) -> Result[String, String] {
  if self.root.is_none() {
    return Err("tree_json: 会话未绑定窗口")
  }
  let hide = if hide_offscreen {
    1
  } else {
    0
  }
  let code = (self.bridge.tree)(self.root.to_raw(), depth, hide)
  let text = text_of(code)
  if text.is_empty() {
    self.last_error = text_of((self.bridge.last_error)())
    Err(explain(-1, "gp_tree", self.last_error))
  } else {
    Ok(text)
  }
}

///|
/// 按定位器找元素。kind 用 shared 里的 wire 值。
pub fn Session::locate(
  self : Session,
  kind : @shared.LocatorKind,
  value : String,
) -> Result[ElemRef, String] {
  if self.root.is_none() {
    return Err("locate: 会话未绑定窗口")
  }
  let loc = @shared.Locator::new(kind, value)
  let raw = (self.bridge.find)(self.root.to_raw(), loc.to_json()).to_int()
  if raw > 0 {
    Ok(ElemRef::from_raw(raw))
  } else {
    self.last_error = text_of((self.bridge.last_error)())
    Err(explain(raw, "gp_find", self.last_error))
  }
}

///|
/// 读属性。空串表示桥返回了 null（属性不可读），此时把原因记进 last_error。
pub fn Session::prop(self : Session, r : ElemRef, p : @shared.Prop) -> String {
  let v = text_of((self.bridge.prop)(r.to_raw(), p.code()))
  if v.is_empty() {
    self.last_error = "prop " + p.code().to_string() + " 不可读（" + r.to_string() + ")"
  }
  v
}

///|
pub fn Session::invoke(self : Session, r : ElemRef) -> Result[Unit, String] {
  self.act("gp_invoke", (self.bridge.invoke)(r.to_raw()).to_int())
}

///|
pub fn Session::toggle(self : Session, r : ElemRef) -> Result[Unit, String] {
  self.act("gp_toggle", (self.bridge.toggle)(r.to_raw()).to_int())
}

///|
pub fn Session::select_item(self : Session, r : ElemRef) -> Result[Unit, String] {
  self.act("gp_select_item", (self.bridge.select_item)(r.to_raw()).to_int())
}

///|
pub fn Session::close_element(self : Session, r : ElemRef) -> Result[Unit, String] {
  self.act("gp_close", (self.bridge.close)(r.to_raw()).to_int())
}

///|
fn Session::act(self : Session, ctx : String, code : Int) -> Result[Unit, String] {
  if code == 0 {
    Ok(())
  } else {
    self.last_error = text_of((self.bridge.last_error)())
    Err(explain(code, ctx, self.last_error))
  }
}

///|
pub fn Session::set_value(
  self : Session,
  r : ElemRef,
  text : String,
) -> Result[Unit, String] {
  self.act(
    "gp_set_value",
    (self.bridge.set_value)(r.to_raw(), text).to_int(),
  )
}

///|
pub fn Session::screenshot(
  self : Session,
  r : ElemRef,
  out_path : String,
) -> Result[Unit, String] {
  self.act(
    "gp_screenshot",
    (self.bridge.screenshot)(r.to_raw(), out_path).to_int(),
  )
}

///|
/// 释放句柄。释放的是当前 root 时同步清空会话指针，避免后面误用。
pub fn Session::release(self : Session, r : ElemRef) -> Unit {
  (self.bridge.release)(r.to_raw())
  if r.equal(self.root) {
    self.root = ElemRef::none()
  }
}

///|
pub fn live_handles() -> Int {
  (Bridge::real().live_handles)().to_int()
}

///|
/// 可见顶层窗口清单（JSON）：{"count":n,"windows":[{pid,hwnd,title,class}]}
pub fn windows_json() -> String {
  text_of((Bridge::real().list_windows)())
}

///|
pub fn Session::last_error_text(self : Session) -> String {
  self.last_error
}

///|
pub fn Session::generation(self : Session) -> Int {
  self.generation
}

///|
/// 当前绑定的窗口元素。
pub fn Session::root_ref(self : Session) -> ElemRef {
  self.root
}
