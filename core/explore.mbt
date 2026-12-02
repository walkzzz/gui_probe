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
/// 探索：默认深度 6。记事本实测 36 节点 / depth 6，留足余量。
pub fn Session::explore(
  self : Session,
  depth : Int,
  opts : WaitOpts,
) -> Result[ExploreResult, String] {
  let start = now_ms()
  let sig = fn() -> String {
    match self.tree_json(depth, false) {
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
  match self.snapshot(depth, false) {
    Ok(snap) => Ok({
      tree: snap,
      wire: model_wire(snap),
      settle_note: note,
      elapsed_ms: (now_ms() - start).to_int(),
      roles: role_histogram(snap.root()),
    })
    Err(e) => Err(e)
  }
}
