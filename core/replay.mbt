// core 包：录制回放的"录制"侧。把一次真实运行的桥调用序列落成 JSONL。
//
// 为什么要录：真实运行的桥应答是"事实来源"，fake 的脚本必须从事实里抄，
// 而不是拍脑袋编。录下来的 JSONL 同时是：
//   1) 新 fake 场景的素材（挑几行改造即可）；
//   2) 回归证据（同一次交互的桥面轨迹可 diff）；
//   3) 未来 replay 的输入（格式在 docs/FAKE_BRIDGE.md §3 已锁定）。

///|
/// 录制器：包在真桥外面，逐条记录 op + 参数摘要 + 返回值。
pub struct Recorder {
  lines : Array[String]
}

///|
pub fn Recorder::new() -> Recorder {
  { lines: [] }
}

///|
pub fn Recorder::lines(self : Recorder) -> Array[String] {
  self.lines
}

///|
pub fn Recorder::count(self : Recorder) -> Int {
  self.lines.length()
}

///|
/// JSONL：一行一次调用。`args` 只记"能影响应答的部分"，`ret` 记返回码，
/// `out` 记返回的文本/JSON（二进制只记长度，不塞 base64 污染 diff）。
pub fn Recorder::record(
  self : Recorder,
  op : String,
  args : String,
  ret : Int,
  out : String,
) -> Unit {
  let line = StringBuilder()
  line.write_string("{\"op\":\"")
  line.write_string(op)
  line.write_string("\",\"args\":")
  line.write_string(args)
  line.write_string(",\"ret\":")
  line.write_string(ret.to_string())
  line.write_string(",\"out\":\"")
  line.write_string(@shared.escape_json(out))
  line.write_string("\"}")
  self.lines.push(line.to_string())
}

///|
pub fn Recorder::text(self : Recorder) -> String {
  let b = StringBuilder()
  for l in self.lines {
    b.write_string(l)
    b.write_string("\n")
  }
  b.to_string()
}

///|
fn arg_i(n : Int) -> String {
  n.to_string()
}

///|
fn arg_s(s : String) -> String {
  "\"" + @shared.escape_json(s) + "\""
}

///|
/// 包一层录制。返回 (录制用桥, 录制器)：录制桥转调 inner，所以行为与真桥一致。
pub fn Bridge::recording(inner : Bridge) -> (Bridge, Recorder) {
  let rec = Recorder::new()
  let b : Bridge = {
    init: fn(apartment) {
      let r = (inner.init)(apartment)
      rec.record("init", "[" + arg_i(apartment.to_int()) + "]", r.to_int(), "")
      r
    },
    generation: fn() {
      let r = (inner.generation)()
      rec.record("generation", "[]", r.to_int(), "")
      r
    },
    launch: fn(exe, args, wd) {
      let r = (inner.launch)(exe, args, wd)
      rec.record(
        "launch",
        "[" + arg_s(exe) + "," + arg_s(args) + "," + arg_s(wd) + "]",
        r.to_int(),
        "",
      )
      r
    },
    bind: fn(pid, timeout) {
      let r = (inner.bind)(pid, timeout)
      rec.record("bind", "[" + arg_i(pid) + "," + arg_i(timeout) + "]", r.to_int(), "")
      r
    },
    bound_pid: fn() {
      // 只读查询，不进录制格式：回放时"窗口 pid 是几"由回放桥自己给（见 :400 那份）。
      (inner.bound_pid)()
    },
    tree: fn(root, depth, hide) {
      let out = (inner.tree)(root, depth, hide)
      let text = text_of(out)
      rec.record(
        "tree",
        "[" + arg_i(root) + "," + arg_i(depth) + "," + arg_i(hide) + "]",
        0,
        text,
      )
      out
    },
    find: fn(root, locator_json) {
      let r = (inner.find)(root, locator_json)
      rec.record(
        "find",
        "[" + arg_i(root) + "," + arg_s(locator_json) + "]",
        r.to_int(),
        "",
      )
      r
    },
    prop: fn(ref_raw, code) {
      let out = (inner.prop)(ref_raw, code)
      rec.record(
        "prop",
        "[" + arg_i(ref_raw) + "," + arg_i(code) + "]",
        0,
        text_of(out),
      )
      out
    },
    last_error: fn() {
      let out = (inner.last_error)()
      rec.record("last_error", "[]", 0, text_of(out))
      out
    },
    invoke: fn(ref_raw) {
      let r = (inner.invoke)(ref_raw)
      rec.record("invoke", "[" + arg_i(ref_raw) + "]", r.to_int(), "")
      r
    },
    toggle: fn(ref_raw) {
      let r = (inner.toggle)(ref_raw)
      rec.record("toggle", "[" + arg_i(ref_raw) + "]", r.to_int(), "")
      r
    },
    select_item: fn(ref_raw) {
      let r = (inner.select_item)(ref_raw)
      rec.record("select_item", "[" + arg_i(ref_raw) + "]", r.to_int(), "")
      r
    },
    close: fn(ref_raw) {
      let r = (inner.close)(ref_raw)
      rec.record("close", "[" + arg_i(ref_raw) + "]", r.to_int(), "")
      r
    },
    set_value: fn(ref_raw, text) {
      let r = (inner.set_value)(ref_raw, text)
      rec.record(
        "set_value",
        "[" + arg_i(ref_raw) + "," + arg_s(text) + "]",
        r.to_int(),
        "",
      )
      r
    },
    screenshot: fn(ref_raw, path) {
      let r = (inner.screenshot)(ref_raw, path)
      rec.record(
        "screenshot",
        "[" + arg_i(ref_raw) + "," + arg_s(path) + "]",
        r.to_int(),
        "",
      )
      r
    },
    release: fn(ref_raw) {
      (inner.release)(ref_raw)
      rec.record("release", "[" + arg_i(ref_raw) + "]", 0, "")
    },
    live_handles: fn() {
      let r = (inner.live_handles)()
      rec.record("live_handles", "[]", r.to_int(), "")
      r
    },
    list_windows: fn() {
      let out = (inner.list_windows)()
      rec.record("list_windows", "[]", 0, text_of(out))
      out
    },
  }
  (b, rec)
}


// ---- 回放（R3）----
//
// 语义先定死，不许实现时放宽（见 docs/FAKE_BRIDGE.md §5）：
//   1) 按序匹配，不按 op 建索引；
//   2) op 或 args 不符 -> 立刻 E_REPLAY_MISS(-99)，把期望/实际写进 last_error；
//   3) 不允许静默兜底（不许"找不到就给个空树"）；
//   4) 脚本用尽还有调用 -> 同样是 miss，报告里要写"脚本覆盖不足"。

///|
pub let e_replay_miss : Int = -99

///|
/// 一行录制，解析后的形态。args 统一成字符串比较：数字转十进制文本，字符串原样。
pub struct ReplayLine {
  op : String
  args : Array[String]
  ret : Int
  out : String
}

///|
/// 回放状态：当前读到第几行、第一次 miss 的原因。
pub struct ReplayState {
  lines : Array[ReplayLine]
  mut idx : Int
  mut miss : String
}

///|
pub fn ReplayState::miss(self : ReplayState) -> String {
  self.miss
}

///|
/// 只记第一次 miss：后续调用（例如 tree 失败后去读 last_error）不许把真实原因盖掉。
fn ReplayState::set_miss(self : ReplayState, msg : String) -> Unit {
  if self.miss.is_empty() {
    self.miss = msg
  }
}

///|
pub fn ReplayState::consumed(self : ReplayState) -> Int {
  self.idx
}

///|
/// 下一行要什么 op（空串表示脚本已用尽）。驱动用：先问 op，再拿 args 喂调用。
pub fn ReplayState::peek_op(self : ReplayState) -> String {
  if self.idx >= self.lines.length() {
    ""
  } else {
    self.lines[self.idx].op
  }
}

///|
/// 下一行的参数（未校验）。驱动用，回放桥内部的校验不依赖它。
pub fn ReplayState::peek_args(self : ReplayState) -> Array[String] {
  if self.idx >= self.lines.length() {
    []
  } else {
    self.lines[self.idx].args
  }
}

///|
pub fn ReplayState::total(self : ReplayState) -> Int {
  self.lines.length()
}

///|
fn j_arg_text(j : @json.Json) -> String {
  match j {
    @json.Json::String(s) => s
    @json.Json::Number(d, ..) => d.to_int().to_string()
    @json.Json::True => "true"
    @json.Json::False => "false"
    _ => ""
  }
}

///|
fn parse_replay_line(line : String) -> ReplayLine? {
  let v = @json.parse(line) catch {
    _ => { return None }
  }
  let op = match v {
    @json.Json::Object(m) =>
      match m.get("op") {
        Some(@json.Json::String(s)) => s
        _ => ""
      }
    _ => ""
  }
  if op.is_empty() {
    return None
  }
  let args = match v {
    @json.Json::Object(m) =>
      match m.get("args") {
        Some(@json.Json::Array(a)) => a.map(fn(x) { j_arg_text(x) })
        _ => []
      }
    _ => []
  }
  let ret = match v {
    @json.Json::Object(m) =>
      match m.get("ret") {
        Some(@json.Json::Number(d, ..)) => d.to_int()
        _ => 0
      }
    _ => 0
  }
  let out = match v {
    @json.Json::Object(m) =>
      match m.get("out") {
        Some(@json.Json::String(s)) => s
        _ => ""
      }
    _ => ""
  }
  Some({ op, args, ret, out })
}

///|
/// JSONL 文本 -> 行数组。空行跳过（末尾换行不算一行）。
pub fn parse_replay(text : String) -> Array[ReplayLine] {
  let out : Array[ReplayLine] = []
  for raw in text.split("\n") {
    if !raw.trim().is_empty() {
      match parse_replay_line(raw.to_owned()) {
        Some(l) => out.push(l)
        None => ()
      }
    }
  }
  out
}

///|
/// 把一次录制的 JSONL 变成桥。所有应答都来自录制，逻辑层的代码路径与真实运行完全一致。
pub fn Bridge::replay(lines : Array[ReplayLine]) -> (Bridge, ReplayState) {
  let st : ReplayState = { lines, idx: 0, miss: "" }
  let take = fn(op : String, want : Array[String]) -> ReplayLine? {
    if st.idx >= st.lines.length() {
      st.set_miss(
        "replay miss: 脚本已用尽（" +
        st.idx.to_string() +
        "/" +
        st.lines.length().to_string() +
        "），调用 op=" +
        op,
      )
      return None
    }
    let line = st.lines[st.idx]
    if line.op != op {
      st.set_miss("replay miss: 期望 op=" + line.op + "，实际 op=" + op)
      return None
    }
    if line.args.length() != want.length() {
      st.set_miss(
        "replay miss: op=" + op + " 参数个数不符（录制 " +
        line.args.length().to_string() +
        "，实际 " +
        want.length().to_string() +
        "）",
      )
      return None
    }
    let mut i = 0
    for w in want {
      if line.args[i] != w {
        st.set_miss(
          "replay miss: op=" + op + " 第 " +
          (i + 1).to_string() +
          " 个参数不符（录制 " +
          line.args[i] +
          "，实际 " +
          w +
          "）",
        )
        return None
      }
      i = i + 1
    }
    st.idx = st.idx + 1
    Some(line)
  }
  let answer_i = fn(op : String, want : Array[String]) -> Int32 {
    match take(op, want) {
      Some(l) => Int32(l.ret)
      None => Int32(e_replay_miss)
    }
  }
  let answer_b = fn(op : String, want : Array[String]) -> Bytes {
    match take(op, want) {
      Some(l) => bytes_of(l.out)
      None => Bytes::make(0, b'\x00')
    }
  }
  let b : Bridge = {
    init: fn(apartment) { answer_i("init", [apartment.to_int().to_string()]) },
    generation: fn() { answer_i("generation", []) },
    launch: fn(exe, args, wd) { answer_i("launch", [exe, args, wd]) },
    bind: fn(pid, timeout) {
      answer_i("bind", [pid.to_string(), timeout.to_string()])
    },
    bound_pid: fn() {
      // 回放里没有真实进程，返回 0 = "不知道"；调用方按 launcher pid 回落。
      // 不能在这里 answer_i 去消费录制——录制里没有这一条，会把后面的序号全错位。
      0
    },
    tree: fn(root, depth, hide) {
      answer_b("tree", [
        root.to_string(),
        depth.to_string(),
        hide.to_string(),
      ])
    },
    find: fn(root, locator_json) {
      answer_i("find", [root.to_string(), locator_json])
    },
    prop: fn(ref_raw, code) {
      answer_b("prop", [ref_raw.to_string(), code.to_string()])
    },
    last_error: fn() { answer_b("last_error", []) },
    invoke: fn(ref_raw) { answer_i("invoke", [ref_raw.to_string()]) },
    toggle: fn(ref_raw) { answer_i("toggle", [ref_raw.to_string()]) },
    select_item: fn(ref_raw) {
      answer_i("select_item", [ref_raw.to_string()])
    },
    close: fn(ref_raw) { answer_i("close", [ref_raw.to_string()]) },
    set_value: fn(ref_raw, text) {
      answer_i("set_value", [ref_raw.to_string(), text])
    },
    screenshot: fn(ref_raw, path) {
      answer_i("screenshot", [ref_raw.to_string(), path])
    },
    release: fn(ref_raw) {
      ignore(take("release", [ref_raw.to_string()]))
    },
    live_handles: fn() { answer_i("live_handles", []) },
    list_windows: fn() { answer_b("list_windows", []) },
  }
  (b, st)
}

///|
/// 便捷入口：直接吃 JSONL 文本。
pub fn Bridge::replay_text(text : String) -> (Bridge, ReplayState) {
  Bridge::replay(parse_replay(text))
}


