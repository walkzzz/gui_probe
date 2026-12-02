// cli 包：命令行入口。当前只有 doctor —— 用来证明"MoonBit 编排 + Rust 桥"整条链路通。
//
// 用法（在有 vcvars 的环境里）：
//   scripts\moon-build.ps1            # 构建
//   scripts\moon-build.ps1 -Run doctor

///|
fn usage() -> Unit {
  println("gui-probe cli")
  println("  doctor   自检：COM → 启动记事本 → 绑定窗口 → 采集 → 定位 → 写值读回 → 关闭")
  println("  tree     采集当前记事本窗口的树并打印前若干行")
  println("  explore  收敛后采集并输出可比对模型（参数：输出文件路径）")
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
  match session.bind(pid, cfg.bind_timeout_ms) {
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
    "help" => usage()
    _ => {
      println("未知子命令: \{cmd}")
      usage()
    }
  }
}


