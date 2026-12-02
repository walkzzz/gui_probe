// core 包白盒测试：探索逻辑在"假桥 + 假时钟"上跑。
//
// 这里验证的全是纯逻辑：收敛判定、撞上限降深度、角色/弱节点统计、错误透传。
// 真实记事本的采集由 p0-accept / compare-models 兜底，两者分工不重叠。

///|
fn explore_session(trees : Array[String]) -> (Session, FakeState) {
  let (b, st) = Bridge::fake(trees)
  let s = match Session::open_with(b, @shared.SessionConfig::default()) {
    Ok(s) => s
    Err(_) => panic()
  }
  ignore(s.bind(4242, 1000))
  (s, st)
}

///|
fn fast_opts(clock : WaitClock) -> WaitOpts {
  WaitOpts::new(600, 50).with_clock(clock)
}

///|
test "稳定树：一次采集就收敛，depth_used 等于请求深度" {
  let tree = fake_tree("无标题 - Notepad", [
    fake_node("n1", "Button", "文件", "Button", "File", 1),
    fake_node("n2", "Text", "提示", "", "", 1),
  ])
  let (s, _st) = explore_session([tree])
  let tc = TestClock::new()
  let r = match s.explore(4, 400, fast_opts(tc.clock())) {
    Ok(r) => r
    Err(e) => { inspect(e, content=""); panic() }
  }
  inspect(r.depth_used(), content="4")
  inspect(r.capped(), content="false")
  inspect(r.nodes(), content="3")
  inspect(r.wire().contains("e1"), content="true")
  // 两次采集一致才叫收敛：第一次探 + 一次确认
  inspect(r.settle_note(), content="stable in 50ms / 2 polls")
}

///|
test "撞 max_nodes 降深度而不是截断树" {
  let tree = fake_tree("无标题 - Notepad", [
    fake_node("n1", "Button", "文件", "Button", "File", 1),
    fake_node("n2", "Button", "编辑", "Button", "Edit", 1),
  ])
  let (s, _st) = explore_session([tree])
  let tc = TestClock::new()
  let r = match s.explore(6, 2, fast_opts(tc.clock())) {
    Ok(r) => r
    Err(e) => { inspect(e, content=""); panic() }
  }
  inspect(r.depth_used(), content="2")
  inspect(r.capped(), content="true")
  // 树本身没被砍：节点数仍是 3
  inspect(r.nodes(), content="3")
  inspect(r.truncated(), content="false")
}

///|
test "界面抖动时 settle 会多轮，最终取稳定那棵" {
  let two = fake_tree("无标题 - Notepad", [
    fake_node("n1", "Button", "文件", "Button", "File", 1),
  ])
  let three = fake_tree("无标题 - Notepad", [
    fake_node("n1", "Button", "文件", "Button", "File", 1),
    fake_node("n2", "Document", "文本编辑器", "RichEditD2DPT", "", 1),
  ])
  // 第一次快照看到 2 节点，settle 首次看到 3 节点，再采一次仍 3 → 稳定
  let (s, st) = explore_session([two, three, three])
  let tc = TestClock::new()
  let r = match s.explore(4, 400, fast_opts(tc.clock())) {
    Ok(r) => r
    Err(e) => { inspect(e, content=""); panic() }
  }
  inspect(r.nodes(), content="3")
  inspect(r.settle_note().contains("2 polls"), content="true")
  // 采集次数 = 初次快照 + settle 两次签名 + 最终取树
  inspect(st.count("tree"), content="4")
}

///|
test "角色统计与 weak 计数（可交互但无 auto_id）" {
  let tree = fake_tree("无标题 - Notepad", [
    fake_node("n1", "Button", "文件", "Button", "File", 1),
    fake_node("n2", "Button", "危险按钮", "Button", "", 1),
    fake_node("n3", "Text", "提示", "", "", 1),
    fake_node("n4", "Document", "文本编辑器", "RichEditD2DPT", "", 1),
  ])
  let (s, _st) = explore_session([tree])
  let tc = TestClock::new()
  let r = match s.explore(4, 400, fast_opts(tc.clock())) {
    Ok(r) => r
    Err(e) => { inspect(e, content=""); panic() }
  }
  // click=2 edit=1 text=1
  inspect(r.interactive_count(), content="3")
  inspect(r.weak(), content="2")
}

///|
test "探索失败时错误串带回树采集的原因" {
  let (s, st) = explore_session([])
  st.set_last_error("桥已断开")
  st.fail_tree()
  let tc = TestClock::new()
  match s.explore(4, 400, fast_opts(tc.clock())) {
    Ok(_) => panic()
    Err(e) => inspect(e.contains("gp_tree"), content="true")
  }
}

