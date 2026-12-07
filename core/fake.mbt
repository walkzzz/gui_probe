// core 包：假桥。让 session/explore/locator 的逻辑在没有 COM、没有记事本的情况下可测。
//
// 用法（测试里）：
//   let (b, st) = Bridge::fake([tree_v1, tree_v2, tree_v2])   // 按调用次数依次吐树
//   let s = Session::open_with(b, @shared.SessionConfig::default())
//   ignore(s.bind(4242, 1000))
//   ...断言 st.calls / 结果
//
// 设计取舍：假桥是"脚本化应答"，不是"模拟实现"。它不猜测 UIA 语义，只按脚本回放，
// 因此假桥能覆盖的路径必须由真实运行产生过的行为来决定（见 docs/FAKE_BRIDGE.md）。

///|
/// 假桥的可观测状态：每条桥调用都会记一条 `op` 名，测试据此断言"逻辑有没有绕路"。
/// `fail_at` 是"第 N 次调用 op 时失败"的注入点，N 从 1 计，0 表示不注入。
pub struct FakeState {
  mut tree_idx : Int
  calls_log : Array[String]
  mut last_err : String
  mut prop_value : String
  mut find_ref : Int
  mut find_seq : Array[Int]
  mut set_value_code : Int
  mut tree_code_override : Int
  launched_pid : Int
  bound_ref : Int
}

///|
pub fn FakeState::calls(self : FakeState) -> Array[String] {
  self.calls_log
}

///|
/// 让下一次 `tree` 返回空（模拟桥失败，验证 `E_TREE` 路径）。
pub fn FakeState::fail_tree(self : FakeState) -> Unit {
  self.tree_code_override = -7
}

///|
/// 让 `prop` 返回给定值（空串即"不可读"，验证 last_error 路径）。
pub fn FakeState::answer_prop(self : FakeState, value : String) -> Unit {
  self.prop_value = value
}

///|
/// 让 `find` 返回某个句柄（0 表示找不到）。
pub fn FakeState::answer_find(self : FakeState, raw : Int) -> Unit {
  self.find_ref = raw
}

///|
/// 让 `set_value` 失败（模拟 Value 不可写，走键盘回退的场景）。
pub fn FakeState::fail_set_value(self : FakeState, code : Int) -> Unit {
  self.set_value_code = code
}

///|
/// 预设桥最后错误串，验证错误信息透传。
pub fn FakeState::set_last_error(self : FakeState, msg : String) -> Unit {
  self.last_err = msg
}

///|
/// 是否调用过某个桥操作（例如断言失败路径没有偷偷再读一次树）。
pub fn FakeState::called(self : FakeState, op : String) -> Bool {
  for c in self.calls_log {
    if c == op {
      return true
    }
  }
  false
}

///|
pub fn FakeState::count(self : FakeState, op : String) -> Int {
  let mut n = 0
  for c in self.calls_log {
    if c == op {
      n = n + 1
    }
  }
  n
}

///|
/// 构造假桥 + 状态。`trees` 按 `tree` 调用顺序依次返回，用尽后一直返回最后一棵
/// （正好模拟"界面稳定下来"）；要模拟抖动就给前几棵不同的树。
pub fn Bridge::fake(trees : Array[String]) -> (Bridge, FakeState) {
  let st : FakeState = {
    tree_idx: 0,
    calls_log: [],
    last_err: "",
    prop_value: "",
    find_ref: 0,
    find_seq: [],
    set_value_code: 0,
    tree_code_override: 0,
    launched_pid: 4242,
    bound_ref: 0x100000,
  }
  let pick = fn() -> String {
    if trees.is_empty() {
      return ""
    }
    let i = if st.tree_idx < trees.length() {
      st.tree_idx
    } else {
      trees.length() - 1
    }
    st.tree_idx = st.tree_idx + 1
    trees[i]
  }
  let b : Bridge = {
    init: fn(apartment) {
      ignore(apartment)
      st.calls_log.push("init")
      0
    },
    generation: fn() {
      st.calls_log.push("generation")
      1
    },
    launch: fn(exe, args, wd) {
      ignore((exe, args, wd))
      st.calls_log.push("launch")
      st.launched_pid
    },
    bind: fn(pid, timeout) {
      ignore((pid, timeout))
      st.calls_log.push("bind")
      st.bound_ref
    },
    bound_pid: fn() {
      // 假桥里"窗口 pid"就等于 launch 的 pid：真实世界那两者会分叉，那是桥的事，
      // 上面的用例不该因为这一点改写法。
      st.calls_log.push("bound_pid")
      st.launched_pid
    },
    tree: fn(root, depth, hide) {
      ignore((root, depth, hide))
      st.calls_log.push("tree")
      if st.tree_code_override != 0 {
        return Bytes::make(0, b'\x00')
      }
      bytes_of(pick())
    },
    find: fn(root, locator_json) {
      ignore((root, locator_json))
      st.calls_log.push("find")
      if !st.find_seq.is_empty() {
        let v = st.find_seq[0]
        st.find_seq = st.find_seq[1:].to_owned()
        return v
      }
      st.find_ref
    },
    prop: fn(r, code) {
      ignore((r, code))
      st.calls_log.push("prop")
      bytes_of(st.prop_value)
    },
    last_error: fn() {
      st.calls_log.push("last_error")
      bytes_of(st.last_err)
    },
    invoke: fn(r) {
      ignore(r)
      st.calls_log.push("invoke")
      0
    },
    toggle: fn(r) {
      ignore(r)
      st.calls_log.push("toggle")
      0
    },
    select_item: fn(r) {
      ignore(r)
      st.calls_log.push("select_item")
      0
    },
    close: fn(r) {
      ignore(r)
      st.calls_log.push("close")
      0
    },
    set_value: fn(r, text) {
      ignore((r, text))
      st.calls_log.push("set_value")
      st.set_value_code
    },
    screenshot: fn(r, path) {
      ignore((r, path))
      st.calls_log.push("screenshot")
      0
    },
    release: fn(r) {
      ignore(r)
      st.calls_log.push("release")
    },
    live_handles: fn() {
      st.calls_log.push("live_handles")
      0
    },
    list_windows: fn() {
      st.calls_log.push("list_windows")
      bytes_of("{\"count\":0,\"windows\":[]}")
    },
  }
  (b, st)
}

///|
/// 测试用假时钟：时间只在 sleep 时前进，所以"抖动 3 轮才稳"是确定的毫秒数，
/// 也能把超时路径跑到而不真的等 4 秒。
pub struct TestClock {
  mut t : Int64
}

///|
pub fn TestClock::new() -> TestClock {
  { t: 0L }
}

///|
pub fn TestClock::now_ms(self : TestClock) -> Int64 {
  self.t
}

///|
pub fn TestClock::clock(self : TestClock) -> WaitClock {
  {
    now: fn() { self.t },
    sleep_ms: fn(ms) { self.t = self.t + ms.to_int64() },
  }
}

///|
/// 一棵最小树：窗口 + 若干子节点，`nodes` 与 `children.length()+1` 保持一致。
pub fn fake_tree(root_name : String, children_json : Array[String]) -> String {
  let body = StringBuilder()
  body.write_string("{\"nodes\":")
  body.write_string((children_json.length() + 1).to_string())
  body.write_string(",\"truncated\":false,\"generation\":1,\"root\":")
  body.write_string("{\"id\":\"n0\",\"control_type\":\"Window\",\"name\":\"")
  body.write_string(root_name)
  body.write_string("\",\"class_name\":\"Notepad\",\"automation_id\":\"MainWindow\",")
  body.write_string("\"depth\":0,\"enabled\":true,\"bounds\":[100,100,900,700],\"children\":[")
  let mut i = 0
  for c in children_json {
    if i > 0 {
      body.write_string(",")
    }
    body.write_string(c)
    i = i + 1
  }
  body.write_string("]}}")
  body.to_string()
}

///|
/// 一个叶子节点。id 必须唯一，否则模型重编号会误导断言。
pub fn fake_node(
  id : String,
  control_type : String,
  name : String,
  class_name : String,
  automation_id : String,
  depth : Int,
) -> String {
  "{\"id\":\"" +
  id +
  "\",\"control_type\":\"" +
  control_type +
  "\",\"name\":\"" +
  name +
  "\",\"class_name\":\"" +
  class_name +
  "\",\"automation_id\":\"" +
  automation_id +
  "\",\"depth\":" +
  depth.to_string() +
  ",\"enabled\":true,\"bounds\":[10,10,120,40],\"children\":[]}"
}





///|
/// 按次序给 `find` 一串应答：用来测"第一个定位器落空、第二个命中"这种回退顺序。
pub fn FakeState::answer_find_seq(self : FakeState, refs : Array[Int]) -> Unit {
  self.find_seq = refs
}


