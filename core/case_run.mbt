// core 包：用例执行器。
//
// 每一步固定四拍：**采快照 → 做动作 → 等稳 → 再采快照**，然后判断言与 diff。
// 不静默兜底：动作失败、目标不唯一、断言不成立，都会带着原因进报告并以非零退出。

///|
pub struct StepReport {
  index : Int
  action : String
  ok : Bool
  detail : String
  waited_ms : Int
  polls : Int
  nodes_before : Int
  nodes_after : Int
  added : Int
  removed : Int
  changed : Int
  /// 等稳超时：界面在超时前没连续两次一致。此时断言结果不可信，但动作**绝不重放**。
  uncertain : Bool
}

///|
pub struct CaseReport {
  name : String
  steps : Array[StepReport]
  failed : Int
}

///|
pub fn CaseReport::passed(self : CaseReport) -> Int {
  self.steps.length() - self.failed
}

///|
pub fn CaseReport::uncertain(self : CaseReport) -> Int {
  let mut n = 0
  for s in self.steps {
    if s.uncertain {
      n = n + 1
    }
  }
  n
}

///|
/// 严格口径：有失败或有"不确定"都不算过——不确定等于"不知道界面停没停"。
pub fn CaseReport::ok(self : CaseReport) -> Bool {
  self.failed == 0 && self.uncertain() == 0
}

///|
fn action_label(a : Act) -> String {
  match a {
    Act::Click(t) => "click " + t.describe()
    Act::SetText(t, text) => "set " + t.describe() + " text=\"" + text + "\""
    Act::Wait(ms) => "wait " + ms.to_string()
  }
}

///|
fn resolve_target(
  session : Session,
  snap : Snapshot,
  t : Target,
) -> Result[ElemRef, String] {
  let hits = t.hits(snap)
  if hits.length() == 0 {
    return Err("目标未命中: " + t.describe())
  }
  if hits.length() > 1 {
    return Err(
      "目标不唯一（" +
      hits.length().to_string() +
      " 个），请补 auto= 或 cls=: " +
      t.describe(),
    )
  }
  let n = hits[0]
  LocatorChain::build(n.automation_id, n.name, n.class_name, n.control_type).resolve(session)
}

///|
/// 等稳只看"模型序列"是否连续两次一致，不看时间；返回值给报告做证据。
fn settle_after(session : Session, opts : WaitOpts) -> (Int, Int, Bool) {
  let out = settle(fn() {
    match session.snapshot(6, true) {
      Ok(s) => model_wire(s)
      Err(_) => ""
    }
  }, opts)
  (out.waited_ms, out.polls, out.timed_out)
}

///|
/// 读 ValuePattern 做包含匹配。命中必须唯一，读不到值就报错，不猜。
pub fn check_value(
  session : Session,
  snap : Snapshot,
  t : Target,
  frag : String,
) -> Result[String, String] {
  let hits = t.hits(snap)
  if hits.length() == 0 {
    return Err("value 未命中目标: " + t.describe())
  }
  if hits.length() > 1 {
    return Err("value 目标不唯一（" + hits.length().to_string() + " 个）: " + t.describe())
  }
  match resolve_target(session, snap, t) {
    Err(e) => Err(e)
    Ok(r) => {
      // 读不到时 prop 返回空串并记 last_error；这里空串判失败，别当成"值就是空"
      let v = session.prop(r, @shared.Prop::Value)
      if v.is_empty() {
        Err("读 Value 为空或不可读: " + t.describe())
      } else if v.contains(frag) {
        Ok("value \"" + frag + "\" 命中")
      } else {
        Err("value 不含 \"" + frag + "\"，实际 \"" + v + "\"")
      }
    }
  }
}

///|
/// 跑一条用例。返回报告（失败也返回，报告里逐条写明原因）。
pub fn run_case(
  session : Session,
  c : Case,
  opts : WaitOpts,
) -> Result[CaseReport, String] {
  let steps : Array[StepReport] = []
  let mut failed = 0
  let mut stop = false
  for idx, step in c.steps {
    if stop {
      continue
    }
    let before = match session.snapshot(6, true) {
      Ok(s) => s
      Err(e) => return Err("第 " + (idx + 1).to_string() + " 步采快照失败: " + e)
    }
    let act_result : Result[Unit, String] = match step.act {
      Act::Click(t) =>
        match resolve_target(session, before, t) {
          Ok(r) => session.invoke(r)
          Err(e) => Err(e)
        }
      Act::SetText(t, text) =>
        match resolve_target(session, before, t) {
          Ok(r) => session.set_value(r, text)
          Err(e) => Err(e)
        }
      Act::Wait(_) => Ok(())
    }
    // 即使动作失败也走一遍等稳：界面可能已经动了一半，报告要能看出"动到哪"
    let (waited_ms, polls, timed_out) = if step.act is Act::Wait(ms) {
      // `wait N` 的语义是"至少等 N，再等稳"，不是"总共只给 N"：
      // 短等待（50ms）配上 100ms 轮询永远凑不出两次一致，会被误判成不确定。
      let sub = { timeout_ms: ms + 800, interval_ms: 100, stable_n: 2, clock: WaitClock::real() }
      settle_after(session, sub)
    } else {
      settle_after(session, opts)
    }
    // 等稳用的是模型序列；断言要的树必须再采一次，别拿序列字符串去当 JSON 解析
    let after = match session.snapshot(6, true) {
      Ok(s) => s
      Err(e) => return Err("第 " + (idx + 1).to_string() + " 步采快照失败: " + e)
    }
    let d = diff_models(before, after)
    let mut ok = true
    let mut detail = ""
    match act_result {
      Err(e) => {
        ok = false
        detail = "动作失败: " + e
      }
      Ok(_) => {
        for e in step.expects {
          let res = match e {
            Expect::ValueContains(t, frag) => check_value(session, after, t, frag)
            _ => check_expect(e, after)
          }
          match res {
            Ok(msg) => {
              if !detail.is_empty() {
                detail = detail + "; "
              }
              detail = detail + msg
            }
            Err(msg) => {
              ok = false
              if !detail.is_empty() {
                detail = detail + "; "
              }
              detail = detail + "FAIL " + msg
            }
          }
        }
        if step.same && !d.is_empty() {
          ok = false
          detail = detail + "FAIL expect same: +" + d.added.length().to_string() +
            " -" + d.removed.length().to_string() + " ~" + d.changed.length().to_string()
        }
      }
    }
    if timed_out && detail.is_empty() {
      detail = "等稳超时：界面可能仍在变化，断言结果不可信"
    }
    if !ok {
      failed = failed + 1
      stop = true
    }
    steps.push({
      index: idx + 1,
      action: action_label(step.act),
      ok,
      detail,
      waited_ms,
      polls,
      nodes_before: before.nodes,
      nodes_after: after.nodes,
      added: d.added.length(),
      removed: d.removed.length(),
      changed: d.changed.length(),
      uncertain: timed_out,
    })
  }
  Ok({ name: c.name, steps, failed })
}

///|
/// 人读摘要：每步一行，失败的那步把原因带出来。
pub fn CaseReport::text(self : CaseReport) -> String {
  let sb = StringBuilder()
  sb.write_string("case \"" + self.name + "\" steps=" + self.steps.length().to_string())
  sb.write_string(
    " passed=" + self.passed().to_string() + " failed=" + self.failed.to_string() +
    " uncertain=" + self.uncertain().to_string() + "\n",
  )
  for s in self.steps {
    let mark = if s.ok {
      if s.uncertain { "UNCERTAIN" } else { "PASS" }
    } else {
      "FAIL"
    }
    sb.write_string(
      "  [" + mark + "] " + s.index.to_string() + ". " + s.action +
      " nodes=" + s.nodes_before.to_string() + "->" + s.nodes_after.to_string() +
      " diff=+" + s.added.to_string() + "/-" + s.removed.to_string() + "/~" + s.changed.to_string() +
      " wait=" + s.waited_ms.to_string() + "ms/" + s.polls.to_string() + "polls",
    )
    if !s.detail.is_empty() {
      sb.write_string(" | " + s.detail)
    }
    sb.write_string("\n")
  }
  sb.to_string()
}
