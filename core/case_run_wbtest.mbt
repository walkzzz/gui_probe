// core 包测试：case_run 的执行语义。用假桥把"动作/等稳/快照/diff/断言"的接线钉住，
// 不依赖真记事本，也不靠 sleep 计时。

///|
fn cfake(
  trees : Array[String],
  prop : String,
) -> (Session, FakeState) {
  let (b, st) = Bridge::fake(trees)
  st.answer_find(0x200000)
  st.answer_prop(prop)
  let cfg = @shared.SessionConfig::default()
  let s = match Session::open_with(b, cfg) {
    Ok(s) => s
    Err(e) => abort("假桥建会话失败: " + e)
  }
  match s.bind(4242, 2000) {
    Ok(_) => ()
    Err(e) => abort("假桥 bind 失败: " + e)
  }
  (s, st)
}

///|
fn ctree(doc : String) -> String {
  fake_tree("无标题 - Notepad", [fake_node("n1", "Document", doc, "RichEditD2DPT", "", 1)])
}

///|
fn copts() -> WaitOpts {
  WaitOpts::fast().with_clock(TestClock::new().clock())
}

///|
test "case run：动作 + value 断言 + same 全过" {
  let (s, st) = cfake([ctree("文本编辑器")], "gui-probe case ok")
  let c = cparse("case ok\nset ct=Document text \"gui-probe case ok\"\nexpect value ct=Document \"case ok\"\nexpect attr ct=Document cls RichEditD2DPT\nwait 200\nexpect same\n")
  match run_case(s, c, copts()) {
    Ok(r) => {
      inspect(r.ok(), content="true")
      inspect(r.passed(), content="2")
      inspect(st.count("set_value"), content="1")
    }
    Err(e) => abort("执行失败: " + e)
  }
}

///|
test "case run：断言失败即停，后续动作不再执行" {
  let (s, st) = cfake([ctree("文本编辑器")], "")
  let c = cparse("case 停\nset ct=Document text \"x\"\nexpect absent ct=Document\nset ct=Document text \"y\"\n")
  match run_case(s, c, copts()) {
    Ok(r) => {
      inspect(r.ok(), content="false")
      inspect(r.failed, content="1")
      // 第二步的 set 不该发生：界面状态已不可信
      inspect(st.count("set_value"), content="1")
      inspect(r.steps.length(), content="1")
    }
    Err(e) => abort("执行失败: " + e)
  }
}

///|
test "case run：动作失败进报告，原因原样带出" {
  let (s, st) = cfake([ctree("文本编辑器")], "")
  st.fail_set_value(-5)
  st.set_last_error("gp_set_value: E_PATTERN 写不进去")
  let c = cparse("case 坏\nset ct=Document text \"x\"\n")
  match run_case(s, c, copts()) {
    Ok(r) => {
      inspect(r.ok(), content="false")
      inspect(r.steps[0].ok, content="false")
      inspect(r.steps[0].detail.contains("动作失败"), content="true")
    }
    Err(e) => abort("执行失败: " + e)
  }
}

///|
test "case run：等稳超时标 uncertain，结论不算过且不重放动作" {
  let (s, st) = cfake([ctree("文本编辑器")], "x")
  let c = cparse("case 超时\nset ct=Document text \"x\"\nexpect exists ct=Document\n")
  // timeout=0：一次探测都不等，确定性地不给"连续两次一致"的机会
  let opts = { timeout_ms: 0, interval_ms: 10, stable_n: 2, clock: TestClock::new().clock() }
  match run_case(s, c, opts) {
    Ok(r) => {
      inspect(r.steps[0].uncertain, content="true")
      inspect(r.ok(), content="false")
      inspect(r.uncertain(), content="1")
      inspect(r.text().contains("UNCERTAIN"), content="true")
      inspect(st.count("set_value"), content="1")
    }
    Err(e) => abort("执行失败: " + e)
  }
}
