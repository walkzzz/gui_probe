// core 包白盒测试：会话逻辑在假桥上跑，不开记事本、不碰 COM。
//
// 覆盖目标：绑定/采集/定位/属性/动作/释放的正常与失败路径，以及"未绑定就不许采集"
// 这类纪律性约束（断言的是桥调用次数，而不是返回值——返回值可能碰巧对）。

///|
fn fake_session(trees : Array[String]) -> (Session, FakeState) {
  let (b, st) = Bridge::fake(trees)
  let cfg = @shared.SessionConfig::default()
  let s = match Session::open_with(b, cfg) {
    Ok(s) => s
    Err(_) => panic()
  }
  (s, st)
}

///|
test "open_with 成功时 generation 来自桥且 root 为空" {
  let (s, st) = fake_session([])
  inspect(s.generation(), content="1")
  inspect(s.root_ref().is_none(), content="true")
  inspect(st.calls().length(), content="2")
  inspect(st.calls()[0], content="init")
  inspect(st.calls()[1], content="generation")
}

///|
test "open_with 失败时错误串带桥的 last_error" {
  let (b, st) = Bridge::fake([])
  // init 失败要靠改桥实现，这里用 set_last_error + 直接构造一个只失败 init 的桥
  let bad : Bridge = {
    init: fn(_) { -3 },
    generation: b.generation,
    launch: b.launch,
    bind: b.bind,
    bound_pid: b.bound_pid,
    tree: b.tree,
    find: b.find,
    prop: b.prop,
    last_error: b.last_error,
    invoke: b.invoke,
    toggle: b.toggle,
    select_item: b.select_item,
    close: b.close,
    set_value: b.set_value,
    screenshot: b.screenshot,
    release: b.release,
    live_handles: b.live_handles,
    list_windows: b.list_windows,
  }
  st.set_last_error("COM 初始化失败")
  match Session::open_with(bad, @shared.SessionConfig::default()) {
    Ok(_) => panic()
    Err(e) => inspect(e.contains("COM 初始化失败"), content="true")
  }
}

///|
test "未绑定时 tree_json 直接 Err 且不打扰桥" {
  let (s, st) = fake_session([])
  match s.tree_json(6, false) {
    Ok(_) => panic()
    Err(e) => inspect(e, content="tree_json: 会话未绑定窗口")
  }
  inspect(st.count("tree"), content="0")
}

///|
test "bind 成功后 root 指向桥给的句柄" {
  let (s, st) = fake_session([fake_tree("无标题 - Notepad", [])])
  match s.bind(4242, 1000) {
    Ok(_) => ()
    Err(e) => { inspect(e, content="") }
  }
  inspect(s.root_ref().to_raw(), content="1048576")
  inspect(st.called("bind"), content="true")
  // bind 会刷新 generation
  inspect(st.count("generation"), content="2")
}

///|
test "tree 空返回走 E_TREE 并把桥错误写进 last_error" {
  let (s, st) = fake_session([fake_tree("x", [])])
  ignore(s.bind(4242, 1000))
  st.set_last_error("tree 超时")
  st.fail_tree()
  match s.tree_json(6, false) {
    Ok(_) => panic()
    Err(e) => {
      inspect(e.contains("gp_tree"), content="true")
      inspect(e.contains("tree 超时"), content="true")
    }
  }
}

///|
test "prop 读到空串时判定不可读" {
  let (s, _st) = fake_session([fake_tree("x", [])])
  ignore(s.bind(4242, 1000))
  let v = s.prop(ElemRef::from_raw(0x100001), @shared.Prop::Name)
  inspect(v, content="")
  inspect(s.last_error_text().contains("不可读"), content="true")
}

///|
test "set_value 失败时把桥错误透传" {
  let (s, st) = fake_session([fake_tree("x", [])])
  ignore(s.bind(4242, 1000))
  st.set_last_error("Value 不可写")
  st.fail_set_value(-5)
  match s.set_value(ElemRef::from_raw(0x100001), "hi") {
    Ok(_) => panic()
    Err(e) => inspect(e.contains("Value 不可写"), content="true")
  }
}

///|
test "locate 命中与未命中两条路径" {
  let (s, st) = fake_session([fake_tree("x", [])])
  ignore(s.bind(4242, 1000))
  st.answer_find(0x100002)
  match s.locate(@shared.LocatorKind::AutomationId, "Tabs") {
    Ok(r) => inspect(r.to_raw(), content="1048578")
    Err(_) => panic()
  }
  st.answer_find(0)
  st.set_last_error("找不到 Tabs")
  match s.locate(@shared.LocatorKind::AutomationId, "Nope") {
    Ok(_) => panic()
    Err(e) => inspect(e.contains("找不到 Tabs"), content="true")
  }
}

///|
test "release 当前 root 后会话不再认为自己绑定着窗口" {
  let (s, st) = fake_session([fake_tree("x", [])])
  ignore(s.bind(4242, 1000))
  let root = s.root_ref()
  s.release(root)
  inspect(s.root_ref().is_none(), content="true")
  inspect(st.count("release"), content="1")
}
