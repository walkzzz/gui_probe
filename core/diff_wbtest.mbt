// core 包测试：diff 的身份键要"同级插入/删除不牵连别的节点"，改名/改坐标只报 changed。

///|
fn dnode(
  ct : String,
  name : String,
  cls : String,
  auto : String,
  depth : Int,
  box : (Int, Int, Int, Int),
) -> NodeView {
  let (l, t, r, b) = box
  {
    id: "raw_" + name,
    control_type: ct,
    name: name,
    class_name: cls,
    automation_id: auto,
    depth: depth,
    enabled: true,
    bounds: @shared.Rect::new(l, t, r, b),
    children: [],
  }
}

///|
fn dsnap(root : NodeView, nodes : Int) -> Snapshot {
  { nodes: nodes, truncated: false, generation: 1, root, raw: "" }
}

///|
fn dnotepad() -> NodeView {
  dnode("Window", "无标题 - Notepad", "Notepad", "", 0, (0, 0, 400, 300))
}

///|
fn ddoc() -> NodeView {
  dnode("Document", "文本编辑器", "RichEditD2DPT", "AutoDoc", 1, (0, 30, 400, 280))
}

///|
test "diff：同结构同内容为空" {
  let a = dnotepad()
  a.children.push(ddoc())
  let b = dnotepad()
  b.children.push(ddoc())
  let d = diff_models(dsnap(a, 2), dsnap(b, 2))
  inspect(d.is_empty(), content="true")
  inspect(d.wire(), content="diff nodes=2->2 added=0 removed=0 changed=0\n")
}

///|
test "diff：新增子节点只报一条 added" {
  let before = dnotepad()
  let after = dnotepad()
  after.children.push(ddoc())
  let d = diff_models(dsnap(before, 1), dsnap(after, 2))
  inspect(d.is_empty(), content="false")
  inspect(
    d.wire(),
    content="diff nodes=1->2 added=1 removed=0 changed=0\n+ Window|class=Notepad#0/Document|auto=AutoDoc#0 | edit|Document|文本编辑器|RichEditD2DPT|AutoDoc|0,30,400,280\n",
  )
}

///|
test "diff：移除子节点只报一条 removed" {
  let before = dnotepad()
  before.children.push(ddoc())
  let after = dnotepad()
  let d = diff_models(dsnap(before, 2), dsnap(after, 1))
  inspect(d.added.length(), content="0")
  inspect(d.removed.length(), content="1")
  inspect(
    d.removed[0].key,
    content="Window|class=Notepad#0/Document|auto=AutoDoc#0",
  )
}

///|
test "diff：有 automation_id 的节点改名只报 changed" {
  let before = dnotepad()
  before.children.push(ddoc())
  let after = dnotepad()
  let renamed = dnode("Document", "正文", "RichEditD2DPT", "AutoDoc", 1, (0, 30, 400, 280))
  after.children.push(renamed)
  let d = diff_models(dsnap(before, 2), dsnap(after, 2))
  inspect(d.added.length() + d.removed.length(), content="0")
  inspect(d.changed.length(), content="1")
  inspect(d.changed[0].key, content="Window|class=Notepad#0/Document|auto=AutoDoc#0")
  inspect(
    d.changed[0].before.contains("文本编辑器"),
    content="true",
  )
  inspect(d.changed[0].after.contains("正文"), content="true")
}

///|
test "diff：同级插入别的节点，不牵连原有节点的身份键" {
  let before = dnotepad()
  before.children.push(dnode("Button", "确定", "Button", "Ok", 1, (0, 0, 10, 10)))
  let after = dnotepad()
  after.children.push(dnode("Text", "就绪", "Static", "Status", 1, (0, 0, 10, 10)))
  after.children.push(dnode("Button", "确定", "Button", "Ok", 1, (0, 0, 10, 10)))
  after.children.push(ddoc())
  let d = diff_models(dsnap(before, 2), dsnap(after, 4))
  inspect(d.removed.length(), content="0")
  inspect(d.changed.length(), content="0")
  inspect(d.added.length(), content="2")
  inspect(d.added[0].key, content="Window|class=Notepad#0/Text|auto=Status#0")
  inspect(d.added[1].key, content="Window|class=Notepad#0/Document|auto=AutoDoc#0")
}

///|
test "diff：同键兄弟靠序号区分，删一个不换别人的键" {
  let before = dnotepad()
  before.children.push(dnode("Button", "确定", "Button", "", 1, (0, 0, 10, 10)))
  before.children.push(dnode("Button", "取消", "Button", "", 1, (10, 0, 20, 10)))
  let after = dnotepad()
  after.children.push(dnode("Button", "确定", "Button", "", 1, (0, 0, 10, 10)))
  let d = diff_models(dsnap(before, 3), dsnap(after, 2))
  // 没有 automation_id 时身份键退化成 name，改名/删除只能表现为 key 变化
  inspect(d.removed.length(), content="1")
  inspect(
    d.removed[0].key,
    content="Window|class=Notepad#0/Button|name=取消#0",
  )
  inspect(d.added.length(), content="0")
}

///|
test "diff：根标题变了只报 changed，不重键整棵树" {
  let before = dnotepad()
  before.children.push(ddoc())
  let after = dnode("Window", "*hello - Notepad", "Notepad", "", 0, (0, 0, 400, 300))
  after.children.push(ddoc())
  let d = diff_models(dsnap(before, 2), dsnap(after, 2))
  inspect(d.added.length(), content="0")
  inspect(d.removed.length(), content="0")
  inspect(d.changed.length(), content="1")
}

///|
test "diff：状态栏 / 时间戳类名字的数字折叠后不报变化" {
  let before = dnotepad()
  before.children.push(dnode("StatusBar", "第 1 行，第 3 列", "StatusBar", "", 1, (0, 280, 400, 300)))
  before.children.push(dnode("Text", "时间 12:00:01", "TextBlock", "", 1, (0, 0, 100, 20)))
  let after = dnotepad()
  after.children.push(dnode("StatusBar", "第 2 行，第 9 列", "StatusBar", "", 1, (0, 280, 400, 300)))
  after.children.push(dnode("Text", "时间 12:00:37", "TextBlock", "", 1, (0, 0, 100, 20)))
  let d = diff_models(dsnap(before, 3), dsnap(after, 3))
  inspect(d.is_empty(), content="true")
}
