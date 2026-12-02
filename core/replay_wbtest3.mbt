// core 包白盒测试：录制/回放的外围边界。
//
// 前一组测试证"同一条轨迹走两遍等价"，这一组证"轨迹坏了、读到头了、格式歪了"
// 的时候不许装作正常——严格匹配的价值全靠这些边角。

///|
test "parse_replay：坏行跳过，空行不算一条" {
  let text =
    "{\"op\":\"init\",\"args\":[0],\"ret\":0,\"out\":\"\"}\n" +
    "\n" +
    "这不是 JSON\n" +
    "{\"args\":[0],\"ret\":0}\n" +
    "{\"op\":\"generation\",\"args\":[],\"ret\":1,\"out\":\"\"}\n"
  let lines = parse_replay(text)
  inspect(lines.length(), content="2")
}

///|
test "parse_replay：args 非数组按空处理，数字统一成十进制文本" {
  let lines = parse_replay(
    "{\"op\":\"bind\",\"args\":[4242,1000],\"ret\":0,\"out\":\"\"}\n" +
    "{\"op\":\"tree\",\"args\":\"oops\",\"ret\":0,\"out\":\"\"}\n" +
    "{\"op\":\"find\",\"args\":[1048576,\"{\\\"name\\\":\\\"File\\\"}\"],\"ret\":8388609,\"out\":\"\"}\n",
  )
  inspect(lines.length(), content="3")
  let (rb, rst) = Bridge::replay(lines)
  inspect((rb.bind)(4242, 1000), content="0")
  ignore((rb.tree)(1048576, 6, 0))
  // tree 那一行 args 是字符串，回放时按"参数个数不符"判 miss
  inspect(rst.miss().contains("参数个数不符"), content="true")
}

///|
test "peek：先看下一行再喂参数，读到头就返回空" {
  let lines = parse_replay(
    "{\"op\":\"launch\",\"args\":[\"C:\\\\notepad.exe\",\"\",\"\"],\"ret\":777,\"out\":\"\"}\n",
  )
  let (_rb, rst) = Bridge::replay(lines)
  inspect(rst.peek_op(), content="launch")
  inspect(rst.peek_args().length(), content="3")
  inspect(rst.peek_args()[0], content="C:\\notepad.exe")
  inspect(rst.consumed(), content="0")
  // 把这一行消费掉（严格匹配通过）
  let (rb2, rst2) = Bridge::replay(lines)
  inspect((rb2.launch)("C:\\notepad.exe", "", ""), content="777")
  inspect(rst2.consumed(), content="1")
  inspect(rst2.peek_op(), content="")
  inspect(rst2.peek_args().length(), content="0")
  inspect(rst2.miss(), content="")
}

///|
test "回放：字符串参数按原文比较，多一个空格也算 miss" {
  let lines = parse_replay(
    "{\"op\":\"set_value\",\"args\":[1048576,\"你好\"],\"ret\":0,\"out\":\"\"}\n",
  )
  let (rb, rst) = Bridge::replay(lines)
  inspect((rb.set_value)(1048576, "你好"), content="0")
  inspect(rst.consumed(), content="1")
  let (rb2, rst2) = Bridge::replay(lines)
  inspect((rb2.set_value)(1048576, "你好 "), content="-99")
  inspect(rst2.miss().contains("第 2 个参数不符"), content="true")
}

///|
test "录制器：每个操作都落一行，字符串参数带转义" {
  let (inner, _fs) = Bridge::fake([fake_tree("x", [])])
  let (rb, rec) = Bridge::recording(inner)
  let _ = (rb.init)(0)
  let _ = (rb.generation)()
  let _ = (rb.launch)("C:\\a b\\n.exe", "--x", "")
  let _ = (rb.bind)(4242, 1000)
  let _ = (rb.find)(1048576, "{\"name\":\"文件\"}")
  let _ = (rb.invoke)(1048579)
  let _ = (rb.toggle)(1048579)
  let _ = (rb.select_item)(1048579)
  let _ = (rb.set_value)(1048579, "a\"b")
  let _ = (rb.close)(1048579)
  (rb.release)(1048579)
  let _ = (rb.live_handles)()
  let lines = rec.lines()
  inspect(lines.length(), content="12")
  // 反斜杠与引号必须转义，否则行不是合法 JSON
  inspect(lines[2].contains("\"C:\\\\a b\\\\n.exe\""), content="true")
  inspect(lines[8].contains("a\\\"b"), content="true")
  // 录制文本是 JSONL：N 条 = N 行
  let text = rec.text()
  let parsed = parse_replay(text)
  inspect(parsed.length(), content="12")
}

///|
test "录制器：录制桥的行为与内层一致（不改应答）" {
  let tree = fake_tree("无标题 - Notepad", [
    fake_node("n1", "Button", "文件", "Button", "File", 1),
  ])
  let (inner, _fs) = Bridge::fake([tree])
  let (rb, _rec) = Bridge::recording(inner)
  let s = match Session::open_with(rb, @shared.SessionConfig::default()) {
    Ok(s) => s
    Err(_) => panic()
  }
  ignore(s.bind(4242, 1000))
  let got = match s.tree_json(6, false) {
    Ok(t) => t
    Err(_) => panic()
  }
  inspect(got, content=tree)
}


