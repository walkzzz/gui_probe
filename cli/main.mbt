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

  let wins = session.windows_json()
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
  let live = session.live_handles()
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
    "help" => usage()
    _ => {
      println("未知子命令: \{cmd}")
      usage()
    }
  }
}

