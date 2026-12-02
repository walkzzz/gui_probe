// core 包：探索。把"采集一棵树"升级为"在收敛后的界面上采集并可复核"。
//
// 关键取舍（对应开发文档 §7.2 / §7.3）：
//   - 先 settle 再采集：节点数 + 根名 + 根类型做签名，避免采到半成品树；
//   - 截断必须显式上报：撞上限时 truncated=true，覆盖率的分母据此调整；
//   - 角色直方图随结果返回，一眼看出"可交互目标有多少个"。

///|
/// 一次探索的产物。tree 是结构，wire 是对外可比对的文本，二者同源。
pub struct ExploreResult {
  tree : Snapshot
  wire : String
  settle_note : String
  elapsed_ms : Int
  roles : Array[(String, Int)]
  depth_used : Int
  capped : Bool
  weak : Int
}

///|
pub fn ExploreResult::tree(self : ExploreResult) -> Snapshot {
  self.tree
}

///|
pub fn ExploreResult::nodes(self : ExploreResult) -> Int {
  self.tree.nodes()
}

///|
pub fn ExploreResult::truncated(self : ExploreResult) -> Bool {
  self.tree.truncated()
}

///|
pub fn ExploreResult::wire(self : ExploreResult) -> String {
  self.wire
}

///|
pub fn ExploreResult::settle_note(self : ExploreResult) -> String {
  self.settle_note
}

///|
pub fn ExploreResult::elapsed_ms(self : ExploreResult) -> Int {
  self.elapsed_ms
}

///|
pub fn ExploreResult::roles(self : ExploreResult) -> Array[(String, Int)] {
  self.roles
}

///|
/// 可交互目标数（clickable + editable），覆盖率的分子候选。
pub fn ExploreResult::interactive_count(self : ExploreResult) -> Int {
  let mut n = 0
  for (role, c) in self.roles {
    if role == "click" || role == "edit" {
      n = n + c
    }
  }
  n
}

///|
pub fn ExploreResult::depth_used(self : ExploreResult) -> Int {
  self.depth_used
}

///|
/// 是否因为撞 `max_nodes` 而降了深度（true 时报告里要显式写明）。
pub fn ExploreResult::capped(self : ExploreResult) -> Bool {
  self.capped
}

///|
/// 弱节点数：可交互但没有 automation_id 的目标。这类目标只能靠名字/坐标定位，
/// 稳定性差，是"覆盖率好看但用例易碎"的主要来源，必须单独计数。
pub fn ExploreResult::weak(self : ExploreResult) -> Int {
  self.weak
}

///|
/// 探索。`max_nodes` 撞上限时**降深度重采**，而不是截断树：
/// 截断的树会让覆盖率分母悄悄变小，宁可少两层也要保证统计口径自洽。
pub fn Session::explore(
  self : Session,
  depth : Int,
  max_nodes : Int,
  opts : WaitOpts,
) -> Result[ExploreResult, String] {
  let start = now_ms()
  let mut used_depth = depth
  let mut snap = match self.snapshot(used_depth, false) {
    Ok(s) => s
    Err(e) => { return Err(e) }
  }
  // 先在稳定态下估规模，再决定要不要降深度（最多降到 2 层）。
  while snap.nodes() > max_nodes && used_depth > 2 {
    used_depth = used_depth - 1
    snap = match self.snapshot(used_depth, false) {
      Ok(s) => s
      Err(e) => { return Err(e) }
    }
  }

  // 规模定了再等稳：签名 = 节点数 + 根类型 + 根名。
  let sig = fn() -> String {
    match self.tree_json(used_depth, false) {
      Ok(t) =>
        match parse_snapshot(t) {
          Ok(s) =>
            s.nodes().to_string() +
            "|" +
            s.root().control_type +
            "|" +
            s.root().name
          Err(_) => "parse-err"
        }
      Err(_) => "err"
    }
  }
  let settled = settle(sig, opts)
  let note = wait_note(settled.waited_ms(), settled.polls(), settled.timed_out())
  snap = match self.snapshot(used_depth, false) {
    Ok(s) => s
    Err(e) => { return Err(e) }
  }
  let capped = used_depth < depth
  Ok({
    tree: snap,
    wire: model_wire(snap),
    settle_note: note,
    elapsed_ms: (now_ms() - start).to_int(),
    roles: role_histogram(snap.root()),
    depth_used: used_depth,
    capped: capped,
    weak: weak_count(snap.root()),
  })
}
