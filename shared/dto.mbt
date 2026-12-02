// shared 包：定位器、属性号、树节点等 DTO。

///|
/// 定位器种类。wire 值与 Rust 桥 `gp_find` 的 kind 字符串一一对应。
pub(all) enum LocatorKind {
  Name
  AutomationId
  ClassName
  ControlType
  Text
}

///|
pub fn LocatorKind::wire(self : LocatorKind) -> String {
  match self {
    Name => "name"
    AutomationId => "automation_id"
    ClassName => "class_name"
    ControlType => "control_type"
    Text => "text"
  }
}

///|
/// 属性号。与 Rust 桥 `gp_get_prop` 的 prop 编号严格对齐。
pub(all) enum Prop {
  Name
  AutomationId
  ClassName
  ControlType
  IsEnabled
  Bounds
  ProcessId
  NativeWindowHandle
  Value
}

///|
pub fn Prop::code(self : Prop) -> Int {
  match self {
    Name => 1
    AutomationId => 2
    ClassName => 3
    ControlType => 4
    IsEnabled => 5
    Bounds => 6
    ProcessId => 7
    NativeWindowHandle => 8
    Value => 9
  }
}

///|
pub struct Locator {
  kind : LocatorKind
  value : String
}

///|
pub fn Locator::new(kind : LocatorKind, value : String) -> Locator {
  { kind: kind, value: value }
}

///|
pub fn Locator::to_json(self : Locator) -> String {
  "{\"kind\":\"" +
  self.kind.wire() +
  "\",\"value\":\"" +
  escape_json(self.value) +
  "\"}"
}

///|
/// 最小 JSON 字符串转义，只覆盖定位器里可能出现的字符。
pub fn escape_json(s : String) -> String {
  let sb = StringBuilder()
  for ch in s {
    match ch {
      '"' => sb.write_string("\\\"")
      '\\' => sb.write_string("\\\\")
      '\n' => sb.write_string("\\n")
      '\r' => sb.write_string("\\r")
      '\t' => sb.write_string("\\t")
      _ => sb.write_char(ch)
    }
  }
  sb.to_string()
}

///|
/// 元素矩形（像素，屏幕绝对坐标）。
pub struct Rect {
  left : Int
  top : Int
  right : Int
  bottom : Int
}

///|
pub fn Rect::new(left : Int, top : Int, right : Int, bottom : Int) -> Rect {
  { left: left, top: top, right: right, bottom: bottom }
}

///|
pub fn Rect::is_empty(self : Rect) -> Bool {
  self.width() <= 0 || self.height() <= 0
}

///|
pub fn Rect::width(self : Rect) -> Int {
  self.right - self.left
}

///|
pub fn Rect::height(self : Rect) -> Int {
  self.bottom - self.top
}

///|
pub fn Rect::to_string(self : Rect) -> String {
  let sb = StringBuilder()
  sb.write_char('[')
  sb.write_string(self.left.to_string())
  sb.write_char(',')
  sb.write_string(self.top.to_string())
  sb.write_char(',')
  sb.write_string(self.right.to_string())
  sb.write_char(',')
  sb.write_string(self.bottom.to_string())
  sb.write_char(']')
  sb.to_string()
}
