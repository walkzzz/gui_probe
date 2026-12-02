// core 包白盒测试：录制侧。录制桥必须"行为不变 + 轨迹完整"，两者缺一都算错。

///|
fn json_field_ok(line : String, op : String) -> Bool {
  let v = @json.parse(line) catch {
    _ => { return false }
  }
  match v {
    @json.Json::Object(m) =>
      match m.get("op") {
        Some(@json.Json::String(s)) => s == op
        _ => false
      }
    _ => false
  }
}

///|
test "录制桥不改变行为，且每次调用都留痕" {
  let tree = fake_tree("无标题 - Notepad", [
    fake_node("n1", "Button", "文件", "Button", "File", 1),
  ])
  let (fakeb, _fs) = Bridge::fake([tree])
  let (b, rec) = Bridge::recording(fakeb)
  let s = match Session::open_with(b, @shared.SessionConfig::default()) {
    Ok(s) => s
    Err(_) => panic()
  }
  ignore(s.bind(4242, 1000))
  let js = match s.tree_json(6, false) {
    Ok(t) => t
    Err(_) => panic()
  }
  // 行为不变
  inspect(js.contains("Notepad"), content="true")
  // 轨迹完整：init/generation/bind/generation/tree
  inspect(rec.count(), content="5")
  inspect(rec.lines()[0].contains("\"op\":\"init\""), content="true")
  inspect(rec.lines()[4].contains("\"op\":\"tree\""), content="true")
}

///|
test "每条录制行都是合法 JSON，op 与调用一致" {
  let (fakeb, _fs) = Bridge::fake([fake_tree("x", [])])
  let (b, rec) = Bridge::recording(fakeb)
  let s = match Session::open_with(b, @shared.SessionConfig::default()) {
    Ok(s) => s
    Err(_) => panic()
  }
  ignore(s.bind(7, 500))
  ignore(s.invoke(ElemRef::from_raw(0x100001)))
  let ops = ["init", "generation", "bind", "generation", "invoke"]
  inspect(rec.count(), content="5")
  let mut i = 0
  for op in ops {
    inspect(json_field_ok(rec.lines()[i], op), content="true")
    i = i + 1
  }
}

///|
test "录制文本里的引号与换行被转义，不破坏 JSONL 一行一调用的结构" {
  let (fakeb, _fs) = Bridge::fake([fake_tree("x", [])])
  let (b, rec) = Bridge::recording(fakeb)
  let s = match Session::open_with(b, @shared.SessionConfig::default()) {
    Ok(s) => s
    Err(_) => panic()
  }
  ignore(s.bind(1, 1))
  ignore(s.set_value(ElemRef::from_raw(0x100001), "a\"b\nc"))
  let setv = rec.lines()[4]
  inspect(json_field_ok(setv, "set_value"), content="true")
  // 换行必须被转成 \n 字面量，否则一行会被劈成两行
  inspect(setv.contains("a\\\"b\\nc"), content="true")
  inspect(rec.text().split("\n").count() >= 5, content="true")
}

