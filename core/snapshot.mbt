// core 包：把 gp_tree 返回的 JSON 拍平成 MoonBit 结构，供定位/校验使用。

///|
pub struct NodeView {
  id : String
  control_type : String
  name : String
  class_name : String
  automation_id : String
  depth : Int
  enabled : Bool
  bounds : @shared.Rect
  children : Array[NodeView]
}

///|
pub struct Snapshot {
  nodes : Int
  truncated : Bool
  generation : Int
  root : NodeView
  raw : String
}

// ---- JSON 取值小工具 ----

fn j_str(j : @json.Json) -> String {
  match j {
    @json.Json::String(s) => s
    _ => ""
  }
}

fn j_int(j : @json.Json) -> Int {
  match j {
    @json.Json::Number(d, ..) => d.to_int()
    _ => 0
  }
}

fn j_bool(j : @json.Json) -> Bool {
  match j {
    @json.Json::True => true
    @json.Json::False => false
    _ => false
  }
}

fn j_get(j : @json.Json, key : String) -> @json.Json? {
  match j {
    @json.Json::Object(m) => m.get(key)
    _ => None
  }
}

fn j_arr(j : @json.Json) -> Array[@json.Json] {
  match j {
    @json.Json::Array(a) => a
    _ => []
  }
}

fn j_key_str(j : @json.Json, key : String) -> String {
  match j_get(j, key) {
    Some(x) => j_str(x)
    None => ""
  }
}

fn j_key_int(j : @json.Json, key : String) -> Int {
  match j_get(j, key) {
    Some(x) => j_int(x)
    None => 0
  }
}

fn j_key_bool(j : @json.Json, key : String) -> Bool {
  match j_get(j, key) {
    Some(x) => j_bool(x)
    None => false
  }
}

///|
/// bounds 是 [left, top, right, bottom] 四元。缺字段时退化为全 0，不抛。
pub fn parse_bounds(j : @json.Json) -> @shared.Rect {
  let arr = match j_get(j, "bounds") {
    Some(x) => j_arr(x)
    None => []
  }
  let at = fn(i : Int) -> Int {
    if i < arr.length() {
      j_int(arr[i])
    } else {
      0
    }
  }
  @shared.Rect::new(at(0), at(1), at(2), at(3))
}

///|
pub fn parse_node(j : @json.Json) -> NodeView {
  let kids = match j_get(j, "children") {
    Some(x) => j_arr(x).map(fn(child) { parse_node(child) })
    None => []
  }
  {
    id: j_key_str(j, "id"),
    control_type: j_key_str(j, "control_type"),
    name: j_key_str(j, "name"),
    class_name: j_key_str(j, "class_name"),
    automation_id: j_key_str(j, "automation_id"),
    depth: j_key_int(j, "depth"),
    enabled: j_key_bool(j, "enabled"),
    bounds: parse_bounds(j),
    children: kids,
  }
}

///|
pub fn Snapshot::nodes(self : Snapshot) -> Int {
  self.nodes
}

///|
pub fn Snapshot::truncated(self : Snapshot) -> Bool {
  self.truncated
}

///|
pub fn Snapshot::generation(self : Snapshot) -> Int {
  self.generation
}

///|
pub fn Snapshot::root(self : Snapshot) -> NodeView {
  self.root
}

///|
pub fn Snapshot::raw(self : Snapshot) -> String {
  self.raw
}

///|
/// 解析 gp_tree 的返回值。格式不符就直接 Err，不做宽容猜测。
pub fn parse_snapshot(text : String) -> Result[Snapshot, String] {
  let v = @json.parse(text) catch {
    _ => {
      // 报错要能定位：把返回体的开头带出来，否则"解析失败"只能靠猜
      let head = if text.length() > 120 { text[:120].to_owned() } else { text }
      return Err("tree JSON 解析失败: " + head)
    }
  }
  parse_snapshot_json(v)
}

///|
/// 已解析的 JSON -> Snapshot。拆出来是为了能对"坏结构"单独写单测（不用拼字符串）。
pub fn parse_snapshot_json(v : @json.Json) -> Result[Snapshot, String] {
  let root = match j_get(v, "root") {
    Some(r) => parse_node(r)
    None => { return Err("tree JSON 缺少 root") }
  }
  Ok({
    nodes: j_key_int(v, "nodes"),
    truncated: j_key_bool(v, "truncated"),
    generation: j_key_int(v, "generation"),
    root: root,
    raw: "",
  })
}

///|
pub fn Session::snapshot(
  self : Session,
  depth : Int,
  hide_offscreen : Bool,
) -> Result[Snapshot, String] {
  match self.tree_json(depth, hide_offscreen) {
    Ok(text) => parse_snapshot(text)
    Err(e) => Err(e)
  }
}

///|
/// 深度优先展开成数组，便于做覆盖统计与批量分类。
pub fn NodeView::flatten(self : NodeView) -> Array[NodeView] {
  let out : Array[NodeView] = []
  out.push(self)
  for c in self.children {
    out.append(c.flatten())
  }
  out
}

///|
/// 按模型 id 找节点（id 是采集时的模型 id，不是活句柄）。
pub fn NodeView::by_id(self : NodeView, id : String) -> NodeView? {
  if self.id == id {
    return Some(self)
  }
  for c in self.children {
    match c.by_id(id) {
      Some(n) => { return Some(n) }
      None => ()
    }
  }
  None
}

///|
/// 按控件类型找第一个节点。记事本的文本输入面是 Document（RichEditD2DPT）。
pub fn NodeView::first_of_type(self : NodeView, ct : String) -> NodeView? {
  if self.control_type == ct {
    return Some(self)
  }
  for c in self.children {
    match c.first_of_type(ct) {
      Some(n) => { return Some(n) }
      None => ()
    }
  }
  None
}

///|
pub fn NodeView::to_line(self : NodeView) -> String {
  let pad = StringBuilder()
  for _ in 0..<self.depth {
    pad.write_string("  ")
  }
  pad.to_string() +
  self.control_type +
  " id=" +
  self.id +
  " bounds=" +
  self.bounds.to_string() +
  " name=\"" +
  self.name +
  "\" class=\"" +
  self.class_name +
  "\""
}
