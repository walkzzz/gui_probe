// core 包白盒测试：回放（R3）与定位链（R4）。
//
// 回放测试的写法是"先录一遍，再回放一遍，断言两者等价"——这样格式与匹配语义
// 是同一份事实在互相校验，而不是我另写一套期望值。

///|
fn record_once(tree : String) -> String {
  let (fakeb, _fs) = Bridge::fake([tree])
  let (recb, rec) = Bridge::recording(fakeb)
  let s = match Session::open_with(recb, @shared.SessionConfig::default()) {
    Ok(s) => s
    Err(_) => panic()
  }
  ignore(s.bind(4242, 1000))
  ignore(s.tree_json(6, false))
  rec.text()
}

///|
test "录制 -> 回放：同一条调用序列得到同一棵树" {
  let tree = fake_tree("无标题 - Notepad", [
    fake_node("n1", "Button", "文件", "Button", "File", 1),
  ])
  let text = record_once(tree)
  let (rb, rst) = Bridge::replay_text(text)
  let s = match Session::open_with(rb, @shared.SessionConfig::default()) {
    Ok(s) => s
    Err(e) => { inspect(e, content=""); panic() }
  }
  match s.bind(4242, 1000) {
    Ok(_) => ()
    Err(e) => { inspect(e, content=""); panic() }
  }
  let got = match s.tree_json(6, false) {
    Ok(t) => t
    Err(e) => { inspect(e, content=""); panic() }
  }
  inspect(got, content=tree)
  inspect(rst.miss(), content="")
  inspect(rst.consumed(), content="5")
  inspect(rst.total(), content="5")
}

///|
test "回放是确定性的：跑两遍 wire 逐字节相同" {
  let tree = fake_tree("无标题 - Notepad", [
    fake_node("n1", "Button", "文件", "Button", "File", 1),
    fake_node("n2", "Document", "文本编辑器", "RichEditD2DPT", "", 1),
  ])
  let text = record_once(tree)
  let run = fn() -> String {
    let (rb, _rst) = Bridge::replay_text(text)
    let s = match Session::open_with(rb, @shared.SessionConfig::default()) {
      Ok(s) => s
      Err(_) => panic()
    }
    ignore(s.bind(4242, 1000))
    let snap = match s.snapshot(6, false) {
      Ok(x) => x
      Err(_) => panic()
    }
    model_wire(snap)
  }
  let a = run()
  let b = run()
  inspect(a == b, content="true")
  inspect(a.contains("RichEditD2DPT"), content="true")
}

///|
test "回放 miss：op 不符要立刻失败且原因写清" {
  let tree = fake_tree("x", [])
  let text = record_once(tree)
  // 把 tree 那一行改成 tree2：位置不变，op 变了
  let broken = text.replace(old="{\"op\":\"tree\"", new="{\"op\":\"tree2\"")
  let (rb, rst) = Bridge::replay_text(broken)
  let s = match Session::open_with(rb, @shared.SessionConfig::default()) {
    Ok(s) => s
    Err(_) => panic()
  }
  ignore(s.bind(4242, 1000))
  match s.tree_json(6, false) {
    Ok(_) => panic()
    Err(e) => inspect(e.contains("gp_tree"), content="true")
  }
  inspect(rst.miss().contains("期望 op=tree2"), content="true")
}

///|
test "回放 miss：参数不符不放过（深度 6 改成 5）" {
  let tree = fake_tree("x", [])
  let text = record_once(tree)
  let broken = text.replace(old="\"args\":[1048576,6,0]", new="\"args\":[1048576,5,0]")
  let (rb, rst) = Bridge::replay_text(broken)
  let s = match Session::open_with(rb, @shared.SessionConfig::default()) {
    Ok(s) => s
    Err(_) => panic()
  }
  ignore(s.bind(4242, 1000))
  match s.tree_json(6, false) {
    Ok(_) => panic()
    Err(_) => ()
  }
  inspect(rst.miss().contains("第 2 个参数不符"), content="true")
}

///|
test "回放 miss：脚本用尽也算失败，不许兜底" {
  let lines = parse_replay(
    "{\"op\":\"init\",\"args\":[0],\"ret\":0,\"out\":\"\"}\n" +
    "{\"op\":\"generation\",\"args\":[],\"ret\":1,\"out\":\"\"}\n",
  )
  let (rb, rst) = Bridge::replay(lines)
  let s = match Session::open_with(rb, @shared.SessionConfig::default()) {
    Ok(s) => s
    Err(_) => panic()
  }
  match s.bind(4242, 1000) {
    Ok(_) => panic()
    Err(e) => inspect(e.contains("E_REPLAY_MISS") || e.contains("gp_bind"), content="true")
  }
  inspect(rst.miss().contains("脚本已用尽"), content="true")
}

///|
test "定位链按稳定性排序，空属性不占位" {
  let chain = LocatorChain::build("File", "文件", "", "Button")
  inspect(chain.length(), content="3")
  let chain2 = LocatorChain::build("", "", "", "")
  inspect(chain2.length(), content="0")
}

///|
test "定位链回退：第一个落空、第二个命中，只试两次" {
  let (s, st) = fake_session_for_locator()
  st.answer_find_seq([0, 0x100003])
  st.set_last_error("automation_id 未命中")
  let chain = LocatorChain::build("Nope", "文件", "", "")
  let hit = match chain.resolve(s) {
    Ok(r) => r
    Err(e) => { inspect(e, content=""); panic() }
  }
  inspect(hit.to_raw(), content="1048579")
  inspect(st.count("find"), content="2")
}

///|
test "定位链全落空时把每一轮错误都带回来" {
  let (s, st) = fake_session_for_locator()
  st.answer_find_seq([0, 0, 0])
  st.set_last_error("找不到")
  let chain = LocatorChain::build("A", "B", "C", "")
  match chain.resolve(s) {
    Ok(_) => panic()
    Err(e) => {
      inspect(e.contains("全部定位器未命中"), content="true")
      inspect(e.contains("gp_find"), content="true")
    }
  }
  inspect(st.count("find"), content="3")
}

///|
fn fake_session_for_locator() -> (Session, FakeState) {
  let (b, st) = Bridge::fake([fake_tree("x", [])])
  let s = match Session::open_with(b, @shared.SessionConfig::default()) {
    Ok(s) => s
    Err(_) => panic()
  }
  ignore(s.bind(4242, 1000))
  (s, st)
}




