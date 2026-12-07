// cli 包：命令行入口。当前只有 doctor —— 用来证明"MoonBit 编排 + Rust 桥"整条链路通。
//
// 用法（在有 vcvars 的环境里）：
//   scripts\moon-build.ps1            # 构建
//   scripts\moon-build.ps1 -Run doctor

///|
fn usage() -> Unit {
  println("gui-probe cli")
  println("")
  println("  通用流程")
  println("  doctor   自检：COM → 启动记事本 → 绑定窗口 → 采集 → 定位 → 写值读回 → 关闭")
  println("  explore  收敛后采集并输出可比对模型（参数：输出文件路径 [max_nodes] [record.jsonl]）")
  println("  tree     采集当前记事本窗口的树并打印前若干行")
  println("  gen      从真实快照生成用例骨架（参数：输出路径 [snapshot.json]）")
  println("  case     跑用例文件（参数：用例路径 [报告路径]）")
  println("  cover    按标注基线算覆盖率（参数：基线 md [报告路径] [snapshot.json]）")
  println("  replay   回放录制的 wire（参数：record.jsonl [out.txt]）")
  println("")
  println("  任意桌面窗口（pid 由 desk-launch 给）")
  println("  desk-launch <app|path:...>                  启动并绑定，输出 OK pid=<窗口pid> root=... launcher=<pid>")
  println("  desk-snap   <pid> <raw.json> <model.txt> [depth]   采树；WebView2 用 12+")
  println("  desk-diff   <before.json> <after.json>      两次快照的结构差异")
  println("  desk-locate <pid> [auto] [name] [ct]        找控件并打印坐标/边界")
  println("  desk-click  <pid> <auto|name|ct> [name] [ct] 点控件（走坐标，不依赖 Invoke）")
  println("  desk-set    <pid> <text>                    向焦点输入框写文本")
  println("")
  println("  version  打印版本（来自 moon.mod，单一真源）")
  println("  help     本帮助")
}

///|
/// 一步一报，失败处立刻停，错误串带错误码。
fn step(idx : Int, name : String, ok : Bool, detail : String) -> Unit {
  let mark = if ok { "PASS" } else { "FAIL" }
  println("[\{mark}] \{idx} \{name}  \{detail}")
}

///|
fn cmd_doctor(exe_path : String) -> Unit {
  let cfg = @shared.SessionConfig::default()
  let session = match @core.Session::open(cfg) {
    Ok(s) => s
    Err(e) => {
      step(1, "gp_init(STA)", false, e)
      return
    }
  }
  step(1, "gp_init(STA)", true, "generation=\{session.generation()}")

  let wins = @core.windows_json()
  step(2, "gp_list_windows", wins.length() > 0, "bytes=\{wins.length()}")

  let pid = match session.launch(exe_path, "[]", "") {
    Ok(p) => {
      step(3, "gp_launch", true, "launcher_pid=\{p}")
      p
    }
    Err(e) => {
      step(3, "gp_launch", false, e)
      return
    }
  }

  match session.bind(pid, cfg.bind_timeout_ms) {
    Ok(_) => step(4, "gp_bind_window", true, "root=\{session.root_ref().to_string()}")
    Err(e) => {
      step(4, "gp_bind_window", false, e)
      return
    }
  }

  let snap = match session.snapshot(cfg.max_depth, cfg.hide_offscreen) {
    Ok(s) => s
    Err(e) => {
      step(5, "gp_tree", false, e)
      return
    }
  }
  let surface = match snap.root.first_of_type("Document") {
    Some(n) => n.control_type + "/" + n.class_name
    None => match snap.root.first_of_type("Edit") {
      Some(n) => n.control_type + "/" + n.class_name
      None => "none"
    }
  }
  step(
    5,
    "gp_tree",
    snap.nodes > 20,
    "nodes=\{snap.nodes} truncated=\{snap.truncated} surface=\{surface}",
  )

  let editor = match @core.LocatorChain::build("", "", "", "document").resolve(session) {
    Ok(r) => r
    Err(_) => match @core.LocatorChain::build("", "", "", "edit").resolve(session) {
      Ok(r) => r
      Err(e) => {
        step(6, "gp_find(text surface)", false, e)
        return
      }
    }
  }
  step(
    6,
    "gp_find(text surface)",
    true,
    "ref=\{editor.to_string()} class=\{session.prop(editor, @shared.Prop::ClassName)}",
  )

  match session.set_value(editor, "hello moonbit") {
    Ok(_) => {
      let back = session.prop(editor, @shared.Prop::Value)
      let title = session.prop(session.root_ref(), @shared.Prop::Name)
      step(7, "set_value + 读回", back == "hello moonbit", "value=\{back} title=\{title}")
    }
    Err(e) => step(7, "set_value", false, e)
  }

  match session.close_element(session.root_ref()) {
    Ok(_) => step(8, "gp_close", true, "窗口已关闭")
    Err(e) => step(8, "gp_close", false, e)
  }

  session.release(editor)
  session.release(session.root_ref())
  let live = @core.live_handles()
  step(9, "句柄回收", live == 0, "剩 \{live} 个未释放")
  println("doctor 结束。")
}

///|
fn notepad_exe() -> String {
  "C:\\Windows\\System32\\notepad.exe"
}

///|
/// 目标解析：内置 SUT（notepad / paint），或 `path:<盘符绝对路径>.exe`。
/// 显式路径不是"放开白名单"——必须由调用方给出确定的 exe，
/// 拼错或不存在由 launch 阶段报错，不会悄悄换成别的程序。
fn resolve_target(app : String) -> Result[String, String] {
  if app.has_prefix("path:") {
    let p = app[5:].to_owned()
    if p.length() < 5 || !p.has_suffix(".exe") || !p.contains(":\\") {
      return Err("路径模式要 path:<盘符绝对路径>.exe，收到 \{p}")
    }
    return Ok(p)
  }
  if app == "paint" {
    return Ok(paint_exe())
  }
  if app == "notepad" {
    return Ok(notepad_exe())
  }
  Err("未知应用 \{app}（可用 notepad / paint / path:<绝对路径>.exe）")
}

///|
///|
/// Win11 的画图是 Store 应用，System32 下没有 mspaint.exe，只有 WindowsApps 里的执行别名。
/// 用别名路径能直接 CreateProcessW 起来（实测可行）；没有别名时给出可读错误。
fn paint_exe() -> String {
  let base = match @env.get_env_var("LOCALAPPDATA") {
    Some(p) => p
    None => "C:\\Users\\Public"
  }
  base + "\\Microsoft\\WindowsApps\\mspaint.exe"
}

///|
fn cmd_tree() -> Unit {
  let cfg = @shared.SessionConfig::default()
  let session = match @core.Session::open(cfg) {
    Ok(s) => s
    Err(e) => {
      println(e)
      return
    }
  }
  let pid = match session.launch(notepad_exe(), "[]", "") {
    Ok(p) => p
    Err(e) => {
      println(e)
      return
    }
  }
  match session.bind(pid, cfg.bind_timeout_ms) {
    Ok(_) => ()
    Err(e) => {
      println(e)
      return
    }
  }
  match session.snapshot(6, true) {
    Ok(snap) => {
      for n in snap.root.flatten() {
        println(n.to_line())
      }
      println("nodes=\{snap.nodes}")
    }
    Err(e) => println(e)
  }
}

///|
/// explore：探索 → 收敛 → 输出 wire（可直接 diff 两次运行）。
/// `max_nodes` 省略时用 400；撞上限会自动降深度并把 capped=true 打出来。
/// `record_path` 非空时把桥调用序列录成 JSONL（回放素材 + 轨迹证据）。
fn cmd_explore(out_path : String, max_nodes : Int, record_path : String) -> Unit {
  let cfg = @shared.SessionConfig::default()
  let mut rec : @core.Recorder? = None
  let session = if record_path.is_empty() {
    match @core.Session::open(cfg) {
      Ok(s) => s
      Err(e) => {
        println("open 失败: \{e}")
        return
      }
    }
  } else {
    let (b, r) = @core.Bridge::recording(@core.Bridge::real())
    rec = Some(r)
    match @core.Session::open_with(b, cfg) {
      Ok(s) => s
      Err(e) => {
        println("open 失败: \{e}")
        return
      }
    }
  }
  let pid = match session.launch(notepad_exe(), "[]", "") {
    Ok(p) => p
    Err(e) => {
      println("launch 失败: \{e}")
      return
    }
  }
  match bind_real(session, pid, cfg.bind_timeout_ms) {
    Ok(_) => ()
    Err(e) => {
      println("bind 失败: \{e}")
      return
    }
  }
  match session.explore(6, max_nodes, @core.WaitOpts::default()) {
    Ok(r) => {
      println("nodes=\{r.nodes()} truncated=\{r.truncated()} depth=\{r.depth_used()} capped=\{r.capped()} weak=\{r.weak()}")
      println("settle: \{r.settle_note()} elapsed=\{r.elapsed_ms()}ms")
      println("interactive=\{r.interactive_count()}")
      for (role, n) in r.roles() {
        println("  role \{role}: \{n}")
      }
      let written = @core.write_text_file(out_path, r.wire())
      println("wire 写入 \{out_path}：\{if written { "OK" } else { "FAIL" }}（\{r.wire().length()} 字节）")
      // 顺手截图，探索报告要和图一起看
      let shot = out_path + ".png"
      match session.screenshot(session.root_ref(), shot) {
        Ok(_) => println("截图 \{shot}")
        Err(e) => println("截图失败: \{e}")
      }
      match session.close_element(session.root_ref()) {
        Ok(_) => ()
        Err(e) => println("close 失败: \{e}")
      }
      session.release(session.root_ref())
      println("live_handles=\{@core.live_handles()}")
      match rec {
        Some(r) => {
          let ok = @core.write_text_file(record_path, r.text())
          println("record 写入 \{record_path}：\{if ok { "OK" } else { "FAIL" }}（\{r.count()} 次调用）")
        }
        None => ()
      }
    }
    Err(e) => println("explore 失败: \{e}")
  }
}

///|
/// replay：把一份录制当桥重跑一次探索，输出 wire。
/// 输入（launch/bind 的参数）从录制里读，不做猜测：回放要严格，就得喂同样的输入。
fn cmd_replay(record_path : String, out_path : String) -> Unit {
  let text = @core.read_text_file(record_path)
  let lines = @core.parse_replay(text)
  if lines.is_empty() {
    println("record 读不到或没有有效行: \{record_path}")
    return
  }
  let (b, rst) = @core.Bridge::replay(lines)
  let cfg = @shared.SessionConfig::default()
  let session = match @core.Session::open_with(b, cfg) {
    Ok(s) => s
    Err(e) => {
      println("回放 open 失败: \{e}（\{rst.miss()}）")
      return
    }
  }
  // init + generation 已被 open 消费；launch/bind 的输入必须与录制一致
  if rst.peek_op() == "launch" {
    let a = rst.peek_args()
    if a.length() >= 3 {
      match session.launch(a[0], a[1], a[2]) {
        Ok(_) => ()
        Err(e) => println("回放 launch 失败: \{e}（\{rst.miss()}）")
      }
    }
  }
  if rst.peek_op() == "bind" {
    let a = rst.peek_args()
    if a.length() >= 2 {
      match session.bind(digits_to_int(a[0], 0), digits_to_int(a[1], 1000)) {
        Ok(_) => ()
        Err(e) => println("回放 bind 失败: \{e}（\{rst.miss()}）")
      }
    }
  }
  // 虚拟时钟：settle 的轮数是确定的，不会被机器快慢改变
  let clock = @core.VirtualClock::new()
  let opts = @core.WaitOpts::default().with_clock(clock.clock())
  match session.explore(6, 400, opts) {
    Ok(r) => {
      println("nodes=\{r.nodes()} depth=\{r.depth_used()} capped=\{r.capped()} weak=\{r.weak()}")
      println("settle: \{r.settle_note()}")
      let written = @core.write_text_file(out_path, r.wire())
      println("wire 写入 \{out_path}：\{if written { "OK" } else { "FAIL" }}（\{r.wire().length()} 字节）")
    }
    Err(e) => println("回放 explore 失败: \{e}（\{rst.miss()}）")
  }
  // 与录制同序收尾：截图/关闭/释放/句柄计数
  match rst.peek_op() {
    "screenshot" => {
      let a = rst.peek_args()
      ignore(session.screenshot(session.root_ref(), if a.length() >= 2 { a[1] } else { "" }))
    }
    _ => ()
  }
  match rst.peek_op() {
    "close" => ignore(session.close_element(session.root_ref()))
    _ => ()
  }
  session.release(session.root_ref())
  ignore(@core.live_handles())
  println("replay 消费 \{rst.consumed()}/\{rst.total()} 行")
  if rst.miss().is_empty() {
    println("REPLAY_OK")
  } else {
    println("REPLAY_MISS: \{rst.miss()}")
  }
}

///|
/// 十进制字符串 -> 非负整数。非法/为空时返回 deflt（不为命令行引入 strconv 依赖）。
fn digits_to_int(s : String, deflt : Int) -> Int {
  if s.is_empty() {
    return deflt
  }
  let mut v = 0
  for ch in s {
    if ch < '0' || ch > '9' {
      return deflt
    }
    v = v * 10 + (ch.to_int() - '0'.to_int())
  }
  if v <= 0 {
    deflt
  } else {
    v
  }
}


///|
/// case：解析用例文本 → 起记事本 → 逐步动作/等稳/快照/diff → 断言 → 报告。
/// 用例失败不写兜底：报告里 FAIL 原因原样打印，退出前把窗口关掉。
fn cmd_case(case_path : String, report_path : String) -> Unit {
  let text = @core.read_text_file(case_path)
  if text.is_empty() {
    println("case 读不到或为空: \{case_path}")
    return
  }
  let c = match @core.parse_case(text) {
    Ok(c) => c
    Err(e) => {
      println("case 解析失败: \{e}")
      return
    }
  }
  println("case \"\{c.name()}\" steps=\{c.step_count()}")
  let cfg = @shared.SessionConfig::default()
  let session = match @core.Session::open(cfg) {
    Ok(s) => s
    Err(e) => {
      println("open 失败: \{e}")
      return
    }
  }
  let pid = match session.launch(notepad_exe(), "[]", "") {
    Ok(p) => p
    Err(e) => {
      println("launch 失败: \{e}")
      return
    }
  }
  match bind_real(session, pid, cfg.bind_timeout_ms) {
    Ok(_) => ()
    Err(e) => {
      println("bind 失败: \{e}")
      return
    }
  }
  match @core.run_case(session, c, @core.WaitOpts::default()) {
    Ok(r) => {
      let body = r.text()
      println(body)
      if !report_path.is_empty() {
        let ok = @core.write_text_file(report_path, body)
        println("报告写入 \{report_path}：\{if ok { "OK" } else { "FAIL" }}")
      }
      if r.ok() {
        println("case 结果: PASS")
      } else {
        println("case 结果: FAIL（\{r.failed.to_string()} 步失败）")
      }
    }
    Err(e) => println("case 执行失败: \{e}")
  }
  ignore(session.close_element(session.root_ref()))
  session.release(session.root_ref())
}


///|
/// gen：起一页干净记事本 → 采快照 → 生成用例骨架。
/// 骨架里的每个可交互节点都配了断言，覆盖率直接可算；生成后可用 `case` 自证可执行。
fn cmd_gen(out_path : String, snap_path : String) -> Unit {
  let cfg = @shared.SessionConfig::default()
  let session = match @core.Session::open(cfg) {
    Ok(s) => s
    Err(e) => {
      println("open 失败: \{e}")
      return
    }
  }
  let pid = match session.launch(notepad_exe(), "[]", "") {
    Ok(p) => p
    Err(e) => {
      println("launch 失败: \{e}")
      return
    }
  }
  match bind_real(session, pid, cfg.bind_timeout_ms) {
    Ok(_) => ()
    Err(e) => {
      println("bind 失败: \{e}")
      return
    }
  }
  // 生成前先等稳：拿到的必须是停下来的界面，否则骨架里会混进过渡态节点
  let settle_out = @core.settle(fn() {
    match session.snapshot(6, true) {
      Ok(s) => @core.model_wire(s)
      Err(_) => ""
    }
  }, @core.WaitOpts::fast())
  if settle_out.timed_out {
    println("警告: 生成前等稳超时（\{settle_out.waited_ms}ms），骨架可能含过渡态")
  }
  match session.snapshot(6, true) {
    Ok(snap) => {
      let (stats, text) = @core.generate_case(snap, "记事本结构骨架（自动生成）")
      let ok = @core.write_text_file(out_path, text)
      println("骨架写入 \{out_path}：\{if ok { "OK" } else { "FAIL" }}")
      println(stats.wire())
      if !snap_path.is_empty() {
        let raw_ok = @core.write_text_file(snap_path, @core.model_wire(snap))
        println("快照写入 \{snap_path}：\{if raw_ok { "OK" } else { "FAIL" }}")
      }
      // 自检：生成的文件必须能被本项目的解析器读回
      match @core.parse_case(text) {
        Ok(c) => println("自检: 解析通过，steps=\{c.step_count()}")
        Err(e) => println("自检失败: \{e}")
      }
    }
    Err(e) => println("采快照失败: \{e}")
  }
  ignore(session.close_element(session.root_ref()))
  session.release(session.root_ref())
}

///|
/// cover：按 `tests/samples/notepad_screens.md` 的标注分母算覆盖率。
/// 先开一个新标签页——S001 是"空白页（新建）"，拿脏窗口统计出来的数没有意义。
fn cmd_cover(baseline_path : String, out_path : String, snap_path : String) -> Unit {
  let md = @core.read_text_file(baseline_path)
  if md.is_empty() {
    println("基线读不到或为空: \{baseline_path}")
    return
  }
  let baseline = @core.parse_baseline(md)
  println(
    "基线条目=\{baseline.items.length()} 页面=\{baseline.pages} 不可判定=\{baseline.skipped.length()}",
  )
  let cfg = @shared.SessionConfig::default()
  let session = match @core.Session::open(cfg) {
    Ok(s) => s
    Err(e) => {
      println("open 失败: \{e}")
      return
    }
  }
  let pid = match session.launch(notepad_exe(), "[]", "") {
    Ok(p) => p
    Err(e) => {
      println("launch 失败: \{e}")
      return
    }
  }
  match bind_real(session, pid, cfg.bind_timeout_ms) {
    Ok(_) => ()
    Err(e) => {
      println("bind 失败: \{e}")
      return
    }
  }
  match session.locate(@shared.LocatorKind::AutomationId, "AddButton") {
    Ok(r) =>
      match session.invoke(r) {
        Ok(_) => println("新建标签页: 已点击")
        Err(e) => println("新建标签页失败: \{e}（按当前界面统计）")
      }
    Err(e) => println("找不到 AddButton: \{e}（按当前界面统计）")
  }
  let settle_out = @core.settle(fn() {
    match session.snapshot(6, true) {
      Ok(s) => @core.model_wire(s)
      Err(_) => ""
    }
  }, @core.WaitOpts::fast())
  if settle_out.timed_out {
    println("警告: 统计前等稳超时（\{settle_out.waited_ms}ms）")
  }
  match session.snapshot(6, true) {
    Ok(snap) => {
      let st = @core.evaluate(baseline, snap)
      let body = st.wire() + "\n"
      let ok = @core.write_text_file(out_path, body)
      println("报告写入 \{out_path}：\{if ok { "OK" } else { "FAIL" }}")
      if !snap_path.is_empty() {
        let raw_ok = @core.write_text_file(snap_path, @core.model_wire(snap))
        println("快照写入 \{snap_path}：\{if raw_ok { "OK" } else { "FAIL" }}")
      }
      println(st.wire())
      for m in st.misses {
        println("  " + m)
      }
      session.release(session.root_ref())
    }
    Err(e) => println("采快照失败: \{e}")
  }
}

///|
/// 桌面端后端用的单步命令：一次调用只做一件事，进程退出后窗口仍活着。
/// 面板（Node 瘦后端）靠 pid 反复 bind，不长期持有 UIA 会话。
///|
/// 绑定到"树里确实有内容"的窗口，而不是"有个窗口了"就返回。
///
/// 为什么要多看一眼：记事本冷启动时先冒出的是输入法宿主/空壳窗口，绑上它树里只有
/// 个位数节点。实测 `cli case` 因此报"目标未命中: auto=AddButton"（树 7 个节点）。
/// 绑错就重绑，最多三次；三次都还是空壳，就把最后一次的错原样交出去。
/// 绑定真窗口。重试在 `gp_bind_window` 内部（Rust 侧），这里**只发一次 bind**：
/// 录制/回放要求 wire 序列与业务调用严格一致，多一次 bind 就会让
/// `replay-accept` 的字节比对错位（实测 `期望 op=bind，实际 op=release`）。
/// "窗口还没长出应用控件"由 Rust 侧的 `pick_bound_element` 负责等。
fn bind_real(session : @core.Session, pid : Int, timeout : Int) -> Result[Unit, String] {
  session.bind(pid, timeout)
}

fn cmd_desk_launch(app : String) -> Unit {
  let exe = match resolve_target(app) {
    Ok(p) => p
    Err(e) => {
      println("ERR launch: \{e}")
      return
    }
  }
  let cfg = @shared.SessionConfig::default()
  let session = match @core.Session::open(cfg) {
    Ok(s) => s
    Err(e) => {
      println("ERR open: \{e}")
      return
    }
  }
  let pid = match session.launch(exe, "[]", "") {
    Ok(p) => p
    Err(e) => {
      println("ERR launch: \{e}")
      return
    }
  }
  match bind_real(session, pid, cfg.bind_timeout_ms) {
    Ok(_) => {
      // 输出**窗口进程 pid**，不是 launcher pid。两者常常不是一个（记事本两段式启动），
      // 拿 launcher pid 去做后续 snap/locate/click 会每次重新猜窗口：慢（8–12s），
      // 而且会猜到输入法宿主上（树里只剩 1 个节点）。launcher 一并打出来，便于排查。
      let win = session.bound_pid()
      let shown = if win > 0 { win } else { pid }
      println(
        "OK pid=\{shown.to_string()} root=\{session.root_ref().to_string()} launcher=\{pid.to_string()}",
      )
    }
    Err(e) => println("ERR bind: \{e}")
  }
  session.release(session.root_ref())
}

///|
/// 采一次快照，同时落两份：raw JSON（可再解析）与 model wire（给人看）。
fn cmd_desk_snap(pid : Int, raw_path : String, model_path : String, depth : Int) -> Unit {
  let cfg = @shared.SessionConfig::default()
  let session = match @core.Session::open(cfg) {
    Ok(s) => s
    Err(e) => {
      println("ERR open: \{e}")
      return
    }
  }
  match bind_real(session, pid, cfg.bind_timeout_ms) {
    Ok(_) => ()
    Err(e) => {
      println("ERR bind: \{e}")
      return
    }
  }
  let _ = @core.settle(fn() {
    match session.tree_json(depth, true) {
      Ok(j) => j
      Err(_) => ""
    }
  }, @core.WaitOpts::fast())
  match session.tree_json(depth, true) {
    Ok(raw) => {
      let w1 = @core.write_text_file(raw_path, raw)
      match @core.parse_snapshot(raw) {
        Ok(snap) => {
          let model = @core.model_wire(snap)
          let w2 = @core.write_text_file(model_path, model)
          println(
            "OK nodes=\{snap.nodes.to_string()} raw=\{if w1 { "1" } else { "0" }} model=\{if w2 { "1" } else { "0" }}",
          )
        }
        Err(e) => println("ERR parse: \{e}")
      }
    }
    Err(e) => println("ERR tree: \{e}")
  }
  session.release(session.root_ref())
}

///|
/// 两份 raw 快照做身份键 diff。diff 逻辑在 core，后端不复制一份。
fn cmd_desk_diff(before_path : String, after_path : String) -> Unit {
  let a = @core.read_text_file(before_path)
  let b = @core.read_text_file(after_path)
  if a.is_empty() || b.is_empty() {
    println("ERR diff: 快照读不到（\{before_path} / \{after_path}）")
    return
  }
  let before = match @core.parse_snapshot(a) {
    Ok(s) => s
    Err(e) => {
      println("ERR before: \{e}")
      return
    }
  }
  let after = match @core.parse_snapshot(b) {
    Ok(s) => s
    Err(e) => {
      println("ERR after: \{e}")
      return
    }
  }
  println(@core.diff_models(before, after).wire())
}

///|
/// 往当前文本面写一段字，仅用于面板演示"采集→改→再采集→看 diff"。
fn cmd_desk_set(pid : Int, text : String) -> Unit {
  let cfg = @shared.SessionConfig::default()
  let session = match @core.Session::open(cfg) {
    Ok(s) => s
    Err(e) => {
      println("ERR open: \{e}")
      return
    }
  }
  match session.bind(pid, cfg.bind_timeout_ms) {
    Ok(_) => ()
    Err(e) => {
      println("ERR bind: \{e}")
      return
    }
  }
  match session.locate(@shared.LocatorKind::ControlType, "Document") {
    Ok(r) =>
      match session.set_value(r, text) {
        Ok(_) => println("OK set")
        Err(e) => println("ERR set: \{e}")
      }
    Err(e) => println("ERR locate: \{e}")
  }
  session.release(session.root_ref())
}

///|
/// 在快照里按属性找节点，给 MCP 的 locate 用。只做相等匹配，不做模糊猜测。
fn cmd_desk_locate(pid : Int, auto : String, name : String, ct : String) -> Unit {
  let cfg = @shared.SessionConfig::default()
  let session = match @core.Session::open(cfg) {
    Ok(s) => s
    Err(e) => {
      println("ERR open: \{e}")
      return
    }
  }
  match session.bind(pid, cfg.bind_timeout_ms) {
    Ok(_) => ()
    Err(e) => {
      println("ERR bind: \{e}")
      return
    }
  }
  match session.snapshot(6, true) {
    Ok(snap) => {
      let mut hits = 0
      let mut first = ""
      for n in snap.root.flatten() {
        let a_ok = auto.is_empty() || n.automation_id == auto
        let n_ok = name.is_empty() || @core.normalize_name(n.name) == name
        let c_ok = ct.is_empty() || n.control_type == ct
        if a_ok && n_ok && c_ok {
          hits = hits + 1
          if first.is_empty() {
            first = n.id + "|" + n.control_type + "|" + n.name
          }
        }
      }
      if hits == 0 {
        println("ERR locate: 0 命中（auto=\{auto} name=\{name} ct=\{ct}）")
      } else {
        println("OK hits=\{hits} first=\{first}")
      }
    }
    Err(e) => println("ERR tree: \{e}")
  }
  session.release(session.root_ref())
}

///|
/// 点一个 automation_id 唯一的控件。MCP 的 click 动作走这里，不认位置。
fn cmd_desk_click(pid : Int, auto : String, name : String, ct : String) -> Unit {
  let cfg = @shared.SessionConfig::default()
  let session = match @core.Session::open(cfg) {
    Ok(s) => s
    Err(e) => {
      println("ERR open: \{e}")
      return
    }
  }
  match session.bind(pid, cfg.bind_timeout_ms) {
    Ok(_) => ()
    Err(e) => {
      println("ERR bind: \{e}")
      return
    }
  }
  let kind = if !auto.is_empty() {
    @shared.LocatorKind::AutomationId
  } else if !name.is_empty() {
    @shared.LocatorKind::Name
  } else {
    @shared.LocatorKind::ControlType
  }
  let value = if !auto.is_empty() {
    auto
  } else if !name.is_empty() {
    name
  } else {
    ct
  }
  let how = if !auto.is_empty() {
    "auto"
  } else if !name.is_empty() {
    "name"
  } else {
    "ct"
  }
  match session.locate(kind, value) {
    Ok(r) =>
      match session.invoke(r) {
        Ok(_) => println("OK click how=\{how} value=\{value}")
        Err(e) => println("ERR click: \{e}")
      }
    Err(e) => println("ERR locate: \{e}")
  }
  session.release(session.root_ref())
}

///|
fn main {
  let argv = @env.args()
  let cmd = if argv.length() > 1 {
    argv[1]
  } else {
    "doctor"
  }
  match cmd {
    "doctor" => cmd_doctor(notepad_exe())
    "tree" => cmd_tree()
    "version" => println("gui-probe \{@shared.version}")
    "explore" => {
      let out = if argv.length() > 2 {
        argv[2]
      } else {
        "draft/explore.txt"
      }
      let max_nodes = if argv.length() > 3 {
        digits_to_int(argv[3], 400)
      } else {
        400
      }
      let record = if argv.length() > 4 {
        argv[4]
      } else {
        ""
      }
      cmd_explore(out, max_nodes, record)
    }
    "replay" => {
      if argv.length() < 3 {
        println("用法: cli replay <record.jsonl> [out.txt]")
        return
      }
      let out = if argv.length() > 3 {
        argv[3]
      } else {
        "draft/replay.txt"
      }
      cmd_replay(argv[2], out)
    }
    "gen" => {
      if argv.length() < 3 {
        println("用法: cli gen <out.txt> [snapshot.json]")
        return
      }
      let snap_path = if argv.length() > 3 {
        argv[3]
      } else {
        ""
      }
      cmd_gen(argv[2], snap_path)
    }
    "desk-launch" => {
      let app = if argv.length() > 2 { argv[2] } else { "notepad" }
      cmd_desk_launch(app)
    }
    "desk-snap" => {
      if argv.length() < 5 {
        println("用法: cli desk-snap <pid> <raw.json> <model.txt> [depth]")
        return
      }
      // depth 可调：默认 6 够桌面控件；WebView2/Tauri 应用要 12+ 才穿到 DOM 层。
      let depth = if argv.length() > 5 { digits_to_int(argv[5], 6) } else { 6 }
      let depth = if depth < 1 { 1 } else if depth > 24 { 24 } else { depth }
      cmd_desk_snap(digits_to_int(argv[2], 0), argv[3], argv[4], depth)
    }
    "desk-diff" => {
      if argv.length() < 4 {
        println("用法: cli desk-diff <before.json> <after.json>")
        return
      }
      cmd_desk_diff(argv[2], argv[3])
    }
    "desk-set" => {
      if argv.length() < 4 {
        println("用法: cli desk-set <pid> <text>")
        return
      }
      cmd_desk_set(digits_to_int(argv[2], 0), argv[3])
    }
    "desk-locate" => {
      if argv.length() < 3 {
        println("用法: cli desk-locate <pid> [auto] [name] [ct]")
        return
      }
      let auto = if argv.length() > 3 { argv[3] } else { "" }
      let name = if argv.length() > 4 { argv[4] } else { "" }
      let ct = if argv.length() > 5 { argv[5] } else { "" }
      cmd_desk_locate(digits_to_int(argv[2], 0), auto, name, ct)
    }
    "desk-click" => {
      if argv.length() < 4 {
        println("用法: cli desk-click <pid> <auto|name|ct> [name] [ct]")
        return
      }
      let auto = argv[3]
      let name = if argv.length() > 4 { argv[4] } else { "" }
      let ct = if argv.length() > 5 { argv[5] } else { "" }
      cmd_desk_click(digits_to_int(argv[2], 0), auto, name, ct)
    }
    "cover" => {
      if argv.length() < 3 {
        println("用法: cli cover <baseline.md> [out.txt] [snapshot.json]")
        return
      }
      let out = if argv.length() > 3 {
        argv[3]
      } else {
        "draft/cover.txt"
      }
      let snap_path = if argv.length() > 4 {
        argv[4]
      } else {
        ""
      }
      cmd_cover(argv[2], out, snap_path)
    }
    "case" => {
      if argv.length() < 3 {
        println("用法: cli case <case.txt> [report.txt]")
        return
      }
      let report = if argv.length() > 3 {
        argv[3]
      } else {
        ""
      }
      cmd_case(argv[2], report)
    }
    "help" => usage()
    _ => {
      println("未知子命令: \{cmd}")
      usage()
    }
  }
}


