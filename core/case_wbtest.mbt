// core 包测试：用例文本解析与断言判定。
// 解析要"错就带行号"，断言要"目标里写了的字段全中"，这两条是 case run 可信的前提。

///|
fn cparse(text : String) -> Case {
  match parse_case(text) {
    Ok(c) => c
    Err(e) => abort("用例应解析成功: " + e)
  }
}

///|
test "case 解析：动作序列与断言挂载" {
  let c = cparse(
    "case 输入文本\nclick auto=AutoDoc\nset auto=AutoDoc text \"hello world\"\nwait 300\nexpect text auto=AutoDoc \"hello world\"\nexpect same\n",
  )
  inspect(c.name(), content="输入文本")
  inspect(c.step_count(), content="3")
}

///|
test "case 解析：带空格的值不被切成两个 token" {
  let c = cparse("case 空格\nset auto=AutoDoc text \"hello world\"\nexpect text auto=AutoDoc \"hello world\"\n")
  // 一步 set、一条断言：切碎了就会变成"未知动作 hello"
  inspect(c.step_count(), content="1")
  match c.steps[0].act {
    Act::SetText(_, v) => inspect(v, content="hello world")
    _ => abort("第一个动作应是 set")
  }
}

///|
test "case 解析：expect 必须跟在动作后且带行号报错" {
  match parse_case("case 坏\nexpect exists auto=AutoDoc\n") {
    Ok(_) => abort("应报错")
    Err(e) => inspect(e.contains("第 2 行"), content="true")
  }
}

///|
test "case 解析：行号按原始文本计，注释不吞行" {
  match parse_case("case 坏\n# 注释\n\nclick auto=AutoDoc\nexpect text auto=AutoDoc\n") {
    Ok(_) => abort("应报错")
    Err(e) => inspect(e.contains("第 5 行"), content="true")
  }
}

///|
test "case 解析：缺 case 头直接拒" {
  match parse_case("click auto=AutoDoc\n") {
    Ok(_) => abort("应报错")
    Err(e) => inspect(e.contains("case 头"), content="true")
  }
}

///|
test "case 解析：set 缺 text 字样拒" {
  match parse_case("case x\nset auto=AutoDoc \"abc\"\n") {
    Ok(_) => abort("应报错")
    Err(e) => inspect(e.contains("set 需要"), content="true")
  }
}

///|
test "target 匹配：写了的字段必须全中" {
  let t : Target = { automation_id: "", name: "文本编辑器", class_name: "", control_type: "Button" }
  inspect(t.matches(ddoc()), content="false")
  let t2 : Target = { automation_id: "", name: "文本编辑器", class_name: "RichEditD2DPT", control_type: "Document" }
  inspect(t2.matches(ddoc()), content="true")
}

///|
fn cok(r : Result[String, String]) -> Bool {
  match r {
    Ok(_) => true
    Err(_) => false
  }
}

///|
fn csnap() -> Snapshot {
  let root = dnotepad()
  root.children.push(ddoc())
  dsnap(root, 2)
}

///|
test "断言：exists / absent 按有无命中判" {
  let snap = csnap()
  let exists : Expect = Expect::Exists({ automation_id: "AutoDoc", name: "", class_name: "", control_type: "" })
  inspect(check_expect(exists, snap).unwrap().contains("1 个"), content="true")
  let absent : Expect = Expect::Absent({ automation_id: "", name: "另存为", class_name: "", control_type: "" })
  inspect(cok(check_expect(absent, snap)), content="true")
}

///|
test "断言：attr 唯一命中才比对，值不符要能读出实际值" {
  let snap = csnap()
  let t : Target = { automation_id: "", name: "文本编辑器", class_name: "", control_type: "" }
  inspect(cok(check_expect(Expect::AttrEq(t, "ct", "Document"), snap)), content="true")
  let bad = check_expect(Expect::AttrEq(t, "ct", "Button"), snap)
  inspect(!cok(bad), content="true")
  match bad {
    Ok(_) => ()
    Err(e) => inspect(e.contains("Document"), content="true")
  }
}

///|
test "断言：attr 目标不唯一要拒，不挑第一个" {
  let root = dnotepad()
  root.children.push(ddoc())
  root.children.push(ddoc())
  let snap = dsnap(root, 3)
  let t : Target = { automation_id: "", name: "", class_name: "", control_type: "Document" }
  match check_expect(Expect::AttrEq(t, "name", "文本编辑器"), snap) {
    Ok(_) => abort("两个命中应判不唯一")
    Err(e) => inspect(e.contains("不唯一"), content="true")
  }
}

///|
test "断言：text 是包含匹配，片段不存在要报出来" {
  let snap = csnap()
  let t : Target = { automation_id: "AutoDoc", name: "", class_name: "", control_type: "" }
  inspect(cok(check_expect(Expect::TextContains(t, "文本"), snap)), content="true")
  match check_expect(Expect::TextContains(t, "world"), snap) {
    Ok(_) => abort("应失败")
    Err(e) => inspect(e.contains("world"), content="true")
  }
}

///|
test "case 解析：value 断言与树断言分开存" {
  let c = cparse("case v\nset ct=Document text \"abc\"\nexpect value ct=Document \"abc\"\n")
  inspect(c.steps[0].expects.length(), content="1")
  match c.steps[0].expects[0] {
    Expect::ValueContains(_, frag) => inspect(frag, content="abc")
    _ => abort("应是 value 断言")
  }
}
