// core 包：用例生成器（P5）。
//
// 生成的是**骨架**，不是回归基线：它从一次真实快照里挑出可交互节点，给每个节点
// 配一条"能自己证明自己"的断言，让人在此基础上补业务语义。
// 纪律：只生成确定能执行的语句；定位器按 auto → ct+name 退化；不猜、不点未知控件。

///|
pub struct GenStats {
  nodes : Int
  interactive : Int
  asserted : Int
  steps : Int
}

///|
pub fn GenStats::coverage(self : GenStats) -> Int {
  if self.interactive == 0 {
    100
  } else {
    self.asserted * 100 / self.interactive
  }
}

///|
fn gen_target(n : NodeView) -> String {
  if !n.automation_id.is_empty() {
    "auto=" + n.automation_id
  } else {
    // 名字里可能有引号，DSL 不支持转义，统一换成单引号，宁可改字也不产生歧义
    "ct=" + n.control_type + " name=\"" + n.name.replace(old="\"", new="'") + "\""
  }
}

///|
/// 只有"真吃文本"的控件才生成 set：Document/Edit。ComboBox、Spinner 这类
/// 虽然能写值，但语义各不一样，盲写容易把界面带到别的状态，先只断言存在。
fn can_type(n : NodeView) -> Bool {
  (n.control_type == "Document" || n.control_type == "Edit") && n.enabled
}

///|
/// 名字本身由文档内容派生（"xxx. 已修改。"、字符数）或无 auto_id 的标签页，
/// 会在 set 之后改名：给它们生成 exists 等于生成一条必红的断言。骨架直接跳过，
/// 不把不稳定节点算进可覆盖分母。
fn volatile_node(n : NodeView) -> Bool {
  n.name.contains("已修改") ||
  n.name.contains("未修改") ||
  n.name.contains("个字符") ||
  // 标签页关闭按钮只在悬停/可关闭的标签上出现，换个实例就没了：
  // 给它生成 exists 就是生成一条必红断言。
  n.automation_id == "CloseButton" ||
  (n.control_type == "TabItem" && n.automation_id.is_empty())
}

///|
/// 生成用例文本。`title` 用作 case 头，调用方负责加"自动生成"标注。
pub fn generate_case(snap : Snapshot, title : String) -> (GenStats, String) {
  let sb = StringBuilder()
  sb.write_string("# 由 gui-probe gen 从一次真实快照生成：可执行骨架，不是回归基线。\n")
  sb.write_string("# 复核重点：定位器是否唯一、断言是否表达了业务意图。\n")
  sb.write_string("case " + title + "\n\n")
  let mut nodes = 0
  let mut interactive = 0
  let mut asserted = 0
  let mut steps = 0
  let mut typed = 0
  for n in snap.root.flatten() {
    nodes = nodes + 1
    if volatile_node(n) {
      continue
    }
    let role = role_of(n.control_type, n.class_name)
    match role {
      Role::Editable => {
        interactive = interactive + 1
        if can_type(n) {
          typed = typed + 1
          let marker = "gp-gen-" + typed.to_string()
          sb.write_string("set " + gen_target(n) + " text \"" + marker + "\"\n")
          sb.write_string("expect value " + gen_target(n) + " \"" + marker + "\"\n")
          sb.write_string("expect attr " + gen_target(n) + " ct " + n.control_type + "\n\n")
          asserted = asserted + 1
          steps = steps + 1
        } else {
          // 能写但语义不明：只断言存在，不盲写
          sb.write_string("wait 50\n")
          sb.write_string("expect exists " + gen_target(n) + "\n\n")
          asserted = asserted + 1
          steps = steps + 1
        }
      }
      Role::Clickable => {
        interactive = interactive + 1
        // 点击有副作用（可能弹窗/关标签），骨架只断言"在"，把点击留给人工补
        sb.write_string("wait 50\n")
        sb.write_string("expect exists " + gen_target(n) + "\n\n")
        asserted = asserted + 1
        steps = steps + 1
      }
      _ => ()
    }
  }
  if steps == 0 {
    // 没有任何可交互节点也要产出可解析的文件：给一条中性的等待
    sb.write_string("wait 100\n")
    steps = 1
  }
  let stats : GenStats = { nodes, interactive, asserted, steps }
  (stats, sb.to_string())
}

///|
pub fn GenStats::wire(self : GenStats) -> String {
  "gen nodes=" +
  self.nodes.to_string() +
  " interactive=" +
  self.interactive.to_string() +
  " asserted=" +
  self.asserted.to_string() +
  " steps=" +
  self.steps.to_string() +
  " coverage=" +
  self.coverage().to_string() +
  "%"
}
