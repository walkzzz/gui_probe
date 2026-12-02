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

