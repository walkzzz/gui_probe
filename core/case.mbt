// core 包：用例（case）格式与断言。
//
// 格式定稿原则：**主格式是可 review 的文本**，一行一个动作/断言，字段用 `key=value`，
// 带空格的字符串用双引号。理由：用例会进 code review，JSON/YAML 的括号噪声会淹没"这一步在干什么"。
//
// 语法（# 起注释）：
//
//   case 输入文本并断言
//   click auto=AutoDoc
//   set auto=AutoDoc text "hello world"
//   wait 3000
//   expect text auto=AutoDoc "hello world"
//   expect exists auto=AutoDoc
//   expect attr auto=AutoDoc name "文本编辑器"
//   expect absent ct=Button name "另存为"
//   expect same
//
// 动作：click / set / wait。断言：exists / absent / attr / text / same。
// `same` 需要动作前后的快照，因此在执行器里判定，不在这里。

///|
pub struct Target {
  automation_id : String
  name : String
  class_name : String
  control_type : String
}

///|
pub enum Act {
  Click(Target)
  SetText(Target, String)
  Wait(Int)
}

///|
pub enum Expect {
  Exists(Target)
  Absent(Target)
  AttrEq(Target, String, String)
  TextContains(Target, String)
  /// 读 UIA ValuePattern 的当前值做包含匹配——文本类 SUT 的正文只能这样验，
  /// 树里的 Name 是控件名（"文本编辑器"），不随内容变。
  ValueContains(Target, String)
}

///|
pub struct Step {
  act : Act
  expects : Array[Expect]
  same : Bool
}

///|
pub struct Case {
  name : String
  steps : Array[Step]
}

///|
pub fn Case::name(self : Case) -> String {
  self.name
}

///|
pub fn Case::step_count(self : Case) -> Int {
  self.steps.length()
}

// ---- 解析用的小工具 ----

///|
/// 按空白切词，双引号内的空白属于词本身。引号本身不进 token。
/// 不能用 `split("\"")` 再分段：`name="文本编辑器"` 会被切成 `name=` + 名字，
/// key 的值就丢了（这个坑真踩过）。
fn tokenize(line : String) -> Array[String] {
  let out : Array[String] = []
  let cur = StringBuilder()
  let mut in_quote = false
  for ch in line {
    if ch == '"' {
      in_quote = !in_quote
      continue
    }
    if !in_quote && (ch == ' ' || ch == '\t') {
      if !cur.to_string().is_empty() {
        out.push(cur.to_string())
        cur.reset()
      }
      continue
    }
    cur.write_char(ch)
  }
  if !cur.to_string().is_empty() {
    out.push(cur.to_string())
  }
  out
}

///|
fn kv(token : String) -> (String, String) {
  match token.split_once("=") {
    Some((k, v)) => (k.to_owned().trim().to_owned(), v.to_owned().trim().to_owned())
    None => (token.trim().to_owned(), "")
  }
}

///|
/// 从 tokens[start] 开始吃 `auto= / name= / cls= / ct=`，返回 (目标, 下一个未消费下标)。
/// 遇到不带 `=` 的 token 就停，交给调用方（`text`/字段名这类位置参数）。
fn parse_target(tokens : Array[String], start : Int) -> (Target, Int) {
  let mut auto = ""
  let mut name = ""
  let mut cls = ""
  let mut ct = ""
  let mut i = start
  while i < tokens.length() {
    let (k, v) = kv(tokens[i])
    if v.is_empty() {
      break
    }
    match k {
      "auto" => auto = v
      "name" => name = v
      "cls" => cls = v
      "ct" => ct = v
      _ => break
    }
    i = i + 1
  }
  ({ automation_id: auto, name, class_name: cls, control_type: ct }, i)
}

///|
fn join_from(tokens : Array[String], start : Int) -> String {
  let sb = StringBuilder()
  let mut i = start
  while i < tokens.length() {
    if i > start {
      sb.write_string(" ")
    }
    sb.write_string(tokens[i])
    i = i + 1
  }
  sb.to_string()
}

///|
fn parse_step(tokens : Array[String], ln : Int) -> Result[Step, String] {
  let head = tokens[0]
  match head {
    "click" => {
      let (t, _) = parse_target(tokens, 1)
      Ok({ act: Act::Click(t), expects: [], same: false })
    }
    "set" => {
      let (t, next) = parse_target(tokens, 1)
      if next >= tokens.length() {
        return Err("第 " + ln.to_string() + " 行: set 缺少 text 值")
      }
      if tokens[next] != "text" || next + 1 >= tokens.length() {
        return Err("第 " + ln.to_string() + " 行: set 需要 `text \"...\"`")
      }
      Ok({ act: Act::SetText(t, tokens[next + 1]), expects: [], same: false })
    }
    "wait" => {
      if tokens.length() < 2 {
        return Err("第 " + ln.to_string() + " 行: wait 缺少毫秒数")
      }
      match digits(tokens[1]) {
        Some(ms) => Ok({ act: Act::Wait(ms), expects: [], same: false })
        None => Err("第 " + ln.to_string() + " 行: wait 的毫秒数不是正整数")
      }
    }
    _ => Err("第 " + ln.to_string() + " 行: 未知动作 `" + head + "`")
  }
}

///|
fn digits(s : String) -> Int? {
  if s.is_empty() {
    return None
  }
  let mut v = 0
  for ch in s {
    if ch < '0' || ch > '9' {
      return None
    }
    v = v * 10 + (ch.to_int() - '0'.to_int())
  }
  Some(v)
}

///|
fn parse_expect(tokens : Array[String], ln : Int) -> Result[Expect, String] {
  if tokens.length() < 2 {
    return Err("第 " + ln.to_string() + " 行: expect 缺少类型")
  }
  match tokens[1] {
    "exists" => {
      let (t, _) = parse_target(tokens, 2)
      Ok(Expect::Exists(t))
    }
    "absent" => {
      let (t, _) = parse_target(tokens, 2)
      Ok(Expect::Absent(t))
    }
    "text" => {
      let (t, next) = parse_target(tokens, 2)
      if next >= tokens.length() {
        return Err("第 " + ln.to_string() + " 行: expect text 缺少片段")
      }
      Ok(Expect::TextContains(t, tokens[next]))
    }
    "attr" => {
      let (t, next) = parse_target(tokens, 2)
      if next + 1 >= tokens.length() {
        return Err("第 " + ln.to_string() + " 行: expect attr 需要 `<字段> \"<值>\"`")
      }
      Ok(Expect::AttrEq(t, tokens[next], tokens[next + 1]))
    }
    "value" => {
      let (t, next) = parse_target(tokens, 2)
      if next >= tokens.length() {
        return Err("第 " + ln.to_string() + " 行: expect value 缺少片段")
      }
      Ok(Expect::ValueContains(t, tokens[next]))
    }
    _ => Err("第 " + ln.to_string() + " 行: 未知断言 `" + tokens[1] + "`")
  }
}

///|
/// 解析用例文本。任何语法问题都带行号返回，不猜。
pub fn parse_case(text : String) -> Result[Case, String] {
  let steps : Array[Step] = []
  let mut name = ""
  let mut ln = 0
  for raw in text.split("\n") {
    ln = ln + 1
    // CRLF 的 `\r` 会粘在最后一个 token 上：`expect same` 变成 `expect same\r`，
    // 认不出断言、值比较也永远不等。按行去掉首尾空白（含 `\r`）再解析。
    let line = raw.trim()
    let code = match line.split_once("#") {
      Some((head, _)) => head.to_owned()
      None => line.to_owned()
    }
    let tokens = tokenize(code)
    if tokens.is_empty() {
      continue
    }
    if tokens[0] == "case" {
      if steps.length() > 0 {
        return Err("第 " + ln.to_string() + " 行: case 头必须出现在第一个动作之前")
      }
      name = join_from(tokens, 1)
      continue
    }
    if tokens[0] == "expect" {
      if steps.length() == 0 {
        return Err("第 " + ln.to_string() + " 行: expect 之前没有动作")
      }
      let last = steps.length() - 1
      if tokens.length() >= 2 && tokens[1] == "same" {
        steps[last] = { act: steps[last].act, expects: steps[last].expects, same: true }
        continue
      }
      match parse_expect(tokens, ln) {
        Ok(e) => steps[last].expects.push(e)
        Err(msg) => return Err(msg)
      }
      continue
    }
    match parse_step(tokens, ln) {
      Ok(s) => steps.push(s)
      Err(msg) => return Err(msg)
    }
  }
  if name.is_empty() {
    return Err("缺少 case 头（`case <名字>`）")
  }
  Ok({ name, steps })
}

// ---- 断言 ----

///|
pub fn Target::describe(self : Target) -> String {
  let sb = StringBuilder()
  if !self.automation_id.is_empty() {
    sb.write_string("auto=" + self.automation_id)
  }
  if !self.name.is_empty() {
    if sb.to_string().length() > 0 {
      sb.write_string(" ")
    }
    sb.write_string("name=\"" + self.name + "\"")
  }
  if !self.class_name.is_empty() {
    if sb.to_string().length() > 0 {
      sb.write_string(" ")
    }
    sb.write_string("cls=" + self.class_name)
  }
  if !self.control_type.is_empty() {
    if sb.to_string().length() > 0 {
      sb.write_string(" ")
    }
    sb.write_string("ct=" + self.control_type)
  }
  if sb.to_string().is_empty() {
    "(空目标)"
  } else {
    sb.to_string()
  }
}

///|
fn eq_or_empty(want : String, got : String) -> Bool {
  want.is_empty() || want == got
}

///|
/// 目标里写了的字段必须全中（不是"命中任意一个"），没写的字段不参与筛选。
pub fn Target::matches(self : Target, n : NodeView) -> Bool {
  eq_or_empty(self.automation_id, n.automation_id) &&
  eq_or_empty(self.name, n.name) &&
  eq_or_empty(self.class_name, n.class_name) &&
  eq_or_empty(self.control_type, n.control_type)
}

///|
pub fn Target::hits(self : Target, snap : Snapshot) -> Array[NodeView] {
  let out : Array[NodeView] = []
  for n in snap.root.flatten() {
    if self.matches(n) {
      out.push(n)
    }
  }
  out
}

///|
fn field_of(n : NodeView, field : String) -> String? {
  match field {
    "name" => Some(n.name)
    "auto" | "automation_id" => Some(n.automation_id)
    "cls" | "class" | "class_name" => Some(n.class_name)
    "ct" | "control_type" => Some(n.control_type)
    "enabled" => Some(n.enabled.to_string())
    "depth" => Some(n.depth.to_string())
    _ => None
  }
}

///|
/// 判定一条断言。成功返回人读细节（命中几个、值是什么），失败返回可直接进报告的原因。
pub fn check_expect(e : Expect, snap : Snapshot) -> Result[String, String] {
  match e {
    Expect::Exists(t) => {
      let hits = t.hits(snap)
      if hits.length() == 0 {
        Err("exists 未命中: " + t.describe())
      } else {
        Ok("exists " + t.describe() + " -> " + hits.length().to_string() + " 个")
      }
    }
    Expect::Absent(t) => {
      let hits = t.hits(snap)
      if hits.length() > 0 {
        Err("absent 期望 0 个，实际 " + hits.length().to_string() + " 个: " + t.describe())
      } else {
        Ok("absent " + t.describe())
      }
    }
    Expect::TextContains(t, frag) => {
      let hits = t.hits(snap)
      if hits.length() == 0 {
        return Err("text 未命中目标: " + t.describe())
      }
      let mut matched = false
      for n in hits {
        if n.name.contains(frag) {
          matched = true
        }
      }
      if matched {
        Ok("text " + t.describe() + " 含 \"" + frag + "\"")
      } else {
        Err("text 不含 \"" + frag + "\"（" + t.describe() + "）")
      }
    }
    Expect::ValueContains(_, _) => Err("value 断言需要读 UIA 属性，不能只看快照")
    Expect::AttrEq(t, field, want) => {
      let hits = t.hits(snap)
      if hits.length() == 0 {
        return Err("attr 未命中目标: " + t.describe())
      }
      if hits.length() > 1 {
        return Err("attr 目标不唯一（" + hits.length().to_string() + " 个）: " + t.describe())
      }
      match field_of(hits[0], field) {
        None => Err("attr 不支持的字段 `" + field + "`")
        Some(actual) =>
          if actual == want {
            Ok("attr " + field + "=" + actual)
          } else {
            Err("attr " + field + " 期望 \"" + want + "\"，实际 \"" + actual + "\"")
          }
      }
    }
  }
}
