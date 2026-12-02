// core 包测试：模型 wire 必须"同结构 → 同文本"，否则两次采集无法 diff。

///|
fn leaf(
  ct : String,
  name : String,
  cls : String,
  auto : String,
  depth : Int,
) -> NodeView {
  {
    id: "e_" + name,
    control_type: ct,
    name: name,
    class_name: cls,
    automation_id: auto,
    depth: depth,
    enabled: true,
    bounds: @shared.Rect::new(0, 0, 10, 10),
    children: [],
  }
}

///|
test "role_of 分类" {
  inspect(role_of("Button", "").wire(), content="click")
  inspect(role_of("MenuItem", "").wire(), content="click")
  inspect(role_of("Document", "RichEditD2DPT").wire(), content="edit")
  inspect(role_of("Edit", "").wire(), content="edit")
  inspect(role_of("Window", "").wire(), content="box")
  inspect(role_of("", "RichEditD2DPT").wire(), content="edit")
  inspect(role_of("", "SomethingElse").wire(), content="?")
  inspect(role_of("Text", "").wire(), content="text")
}

///|
test "model_wire 按遍历序重编号" {
  let child = leaf("Document", "文本编辑器", "RichEditD2DPT", "", 1)
  let root = leaf("Window", "无标题 - Notepad", "Notepad", "", 0)
  root.children.push(child)
  let snap : Snapshot = {
    nodes: 2,
    truncated: false,
    generation: 1,
    root: root,
    raw: "",
  }
  let wire = model_wire(snap)
  inspect(
    wire,
    content="model nodes=2 truncated=false\ne0|box|Window|无标题 - Notepad|Notepad|-|0,0,10,10\ne1|edit|Document|文本编辑器|RichEditD2DPT|-|0,0,10,10\n",
  )
}

///|
test "node_wire 空 automation_id 记为 -" {
  let n = leaf("Button", "确定", "Button", "", 0)
  inspect(node_wire(n, "e0"), content="e0|click|Button|确定|Button|-|0,0,10,10")
  let with_auto = leaf("Button", "确定", "Button", "OkButton", 0)
  inspect(node_wire(with_auto, "e0"), content="e0|click|Button|确定|Button|OkButton|0,0,10,10")
}

///|
test "role_histogram 数量降序 + 同类并列" {
  let b1 = leaf("Button", "b1", "", "", 1)
  let b2 = leaf("Button", "b2", "", "", 1)
  let root = leaf("Window", "w", "", "", 0)
  root.children.push(b1)
  root.children.push(b2)
  let snap : Snapshot = {
    nodes: 3,
    truncated: false,
    generation: 1,
    root: root,
    raw: "",
  }
  let hist = role_histogram(snap.root())
  inspect(hist[0].0, content="click")
  inspect(hist[0].1, content="2")
  inspect(hist[1].0, content="box")
  inspect(hist.length(), content="2")
}

///|
test "parse_bounds 容错：短数组补 0" {
  let obj = @json.parse("{\"bounds\":[1,2]}") catch {
    _ => { abort("json 解析失败") }
  }
  let r = parse_bounds(obj)
  inspect(r.left, content="1")
  inspect(r.top, content="2")
  inspect(r.right, content="0")
  inspect(r.bottom, content="0")
  // 右/下缺失补 0 后宽高为负：必须判为空，不能当成"有面积"
  inspect(r.is_empty(), content="true")
}

///|
test "parse_snapshot_json 拒绝缺 root 的 JSON" {
  let bad = @json.parse("{\"nodes\":0}") catch {
    _ => { abort("json 解析失败") }
  }
  inspect(is_err_result(parse_snapshot_json(bad)), content="true")
}

///|
fn[T, E] is_err_result(r : Result[T, E]) -> Bool {
  match r {
    Ok(_) => false
    Err(_) => true
  }
}

///|
test "weak_count 数可交互但无 auto_id 的节点" {
  // Button 有 auto_id → 不强；Button 无 auto_id → 强；Text 无 auto_id 但不可交互 → 不计
  let ok = leaf("Button", "ok", "Button", "OkButton", 1)
  let weak1 = leaf("Button", "danger", "Button", "", 1)
  let label = leaf("Text", "提示", "", "", 1)
  let doc = leaf("Document", "文本编辑器", "RichEditD2DPT", "", 1)
  let root = leaf("Window", "w", "Notepad", "MainWindow", 0)
  root.children.push(ok)
  root.children.push(weak1)
  root.children.push(label)
  root.children.push(doc)
  let snap : Snapshot = {
    nodes: 5,
    truncated: false,
    generation: 1,
    root: root,
    raw: "",
  }
  inspect(weak_count(snap.root()), content="2")
}

