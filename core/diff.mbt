// core 包：模型差异。
//
// 为什么不能直接 diff `model_wire`：wire 里的 e0/e1 是按遍历序**重排**的编号，
// 中间插进一个节点，后面所有 id 都会顺移，逐行比会报出一大片"假变化"。
//
// 所以 diff 先给每个节点算一个**身份键**：从根到自己的路径，每段用
// `control_type|auto=...`（没有 automation_id 时退化成 `name=...`）+ 同键兄弟序号。
// 身份键对"同级插入/删除"稳定，名字/坐标/可用性变化则表现为同一个键的 changed。
//
// 已知限制（本轮不做，写在这里防止误用）：
//   - 没有 automation_id 的节点靠 name 认身份，改标题会被看成"删一个 + 加一个"；
//   - 只比结构，不比 z-order、滚动位置、焦点（这些要么不可读，要么天然抖动）。

///|
pub struct DiffEntry {
  key : String
  before : String
  after : String
}

///|
pub struct ModelDiff {
  before_nodes : Int
  after_nodes : Int
  added : Array[DiffEntry]
  removed : Array[DiffEntry]
  changed : Array[DiffEntry]
}

///|
fn seg_of(n : NodeView) -> String {
  // 根窗口的身份用 class，不用标题：记事本一编辑标题就从"无标题 - Notepad"
  // 变成"*xxx - Notepad"，用标题当键会把整棵树重键成 +N/-N。
  if n.depth == 0 {
    return n.control_type + "|class=" + n.class_name
  }
  let id = if n.automation_id.is_empty() {
    "name=" + normalize_name(n.name)
  } else {
    "auto=" + n.automation_id
  }
  n.control_type + "|" + id
}

///|
fn join_key(parent : String, seg : String, ordinal : Int) -> String {
  let tail = seg + "#" + ordinal.to_string()
  if parent.is_empty() {
    tail
  } else {
    parent + "/" + tail
  }
}

///|
fn walk_keyed(
  n : NodeView,
  parent : String,
  ordinal : Int,
  out : Array[(String, String)],
) -> Unit {
  let key = join_key(parent, seg_of(n), ordinal)
  out.push((key, node_body(n)))
  walk_children(n, key, out)
}

///|
fn walk_children(n : NodeView, parent : String, out : Array[(String, String)]) -> Unit {
  let seen : Map[String, Int] = Map([])
  for c in n.children {
    let seg = seg_of(c)
    let k = match seen.get(seg) {
      Some(v) => v
      None => 0
    }
    seen[seg] = k + 1
    walk_keyed(c, parent, k, out)
  }
}

///|
/// 身份键 → 节点内容。顺序是 DFS 前序，方便人读与稳定输出。
pub fn keyed_bodies(root : NodeView) -> Array[(String, String)] {
  let out : Array[(String, String)] = []
  walk_keyed(root, "", 0, out)
  out
}

///|
/// 比较两次快照。空 diff 才叫"界面没变"。
pub fn diff_models(before : Snapshot, after : Snapshot) -> ModelDiff {
  let old : Map[String, String] = Map([])
  for kv in keyed_bodies(before.root) {
    old[kv.0] = kv.1
  }
  let new : Map[String, String] = Map([])
  for kv in keyed_bodies(after.root) {
    new[kv.0] = kv.1
  }
  let added : Array[DiffEntry] = []
  let removed : Array[DiffEntry] = []
  let changed : Array[DiffEntry] = []
  for kv in keyed_bodies(after.root) {
    match old.get(kv.0) {
      None => added.push({ key: kv.0, before: "", after: kv.1 })
      Some(prev) =>
        if prev != kv.1 {
          changed.push({ key: kv.0, before: prev, after: kv.1 })
        }
    }
  }
  for kv in keyed_bodies(before.root) {
    if new.get(kv.0) is None {
      removed.push({ key: kv.0, before: kv.1, after: "" })
    }
  }
  {
    before_nodes: before.nodes,
    after_nodes: after.nodes,
    added,
    removed,
    changed,
  }
}

///|
pub fn ModelDiff::is_empty(self : ModelDiff) -> Bool {
  self.added.length() == 0 && self.removed.length() == 0 && self.changed.length() == 0
}

///|
/// 单行头 + 每条变化一行，固定前缀（+ 新增 / - 删除 / ~ 修改），可直接 diff。
pub fn ModelDiff::wire(self : ModelDiff) -> String {
  let sb = StringBuilder()
  sb.write_string("diff nodes=")
  sb.write_string(self.before_nodes.to_string())
  sb.write_string("->")
  sb.write_string(self.after_nodes.to_string())
  sb.write_string(" added=")
  sb.write_string(self.added.length().to_string())
  sb.write_string(" removed=")
  sb.write_string(self.removed.length().to_string())
  sb.write_string(" changed=")
  sb.write_string(self.changed.length().to_string())
  sb.write_string("\n")
  for e in self.added {
    sb.write_string("+ " + e.key + " | " + e.after + "\n")
  }
  for e in self.removed {
    sb.write_string("- " + e.key + " | " + e.before + "\n")
  }
  for e in self.changed {
    sb.write_string("~ " + e.key + " | " + e.before + " -> " + e.after + "\n")
  }
  sb.to_string()
}
