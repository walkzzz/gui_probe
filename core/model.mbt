// core 包：界面模型（wire 格式）。
//
// 目的：让"同一次界面状态"在不同时刻、不同机器、不同采集深度下产生**可比对**的文本。
// 规则：
//   - 节点 id 一律按遍历顺序重排为 e0/e1/...，绝不复用 Rust 侧句柄编号；
//   - 每行字段固定顺序，缺值用 -，不留空位造成误判；
//   - 序列头带 nodes/truncated，覆盖率的分子分母因此可复核。

///|
/// 控件角色：决定"该不该出现在可交互覆盖率分母里"。
pub enum Role {
  Clickable
  Editable
  Container
  TextOnly
  Unknown
}

///|
pub fn Role::wire(self : Role) -> String {
  match self {
    Clickable => "click"
    Editable => "edit"
    Container => "box"
    TextOnly => "text"
    Unknown => "?"
  }
}

///|
/// 按控件类型 + 类名猜角色。宁少不多：判不准就 Unknown，不猜。
pub fn role_of(control_type : String, class_name : String) -> Role {
  match control_type {
    "Button" | "MenuItem" | "TabItem" | "ListItem" | "Hyperlink" | "SplitButton" =>
      Role::Clickable
    "Edit" | "Document" => Role::Editable
    "CheckBox" | "RadioButton" | "ToggleButton" => Role::Clickable
    "ComboBox" | "Spinner" => Role::Editable
    "Window" | "Pane" | "Group" | "Tab" | "MenuBar" | "ToolBar" | "Tree" | "DataGrid" =>
      Role::Container
    "Text" | "Image" | "TitleBar" | "ScrollBar" | "Thumb" | "Separator" =>
      Role::TextOnly
    "" =>
      if class_name == "RichEditD2DPT" {
        Role::Editable
      } else {
        Role::Unknown
      }
    _ => Role::Unknown
  }
}

///|
fn is_digit_char(c : Char) -> Bool {
  c >= '0' && c <= '9'
}

///|
/// 名字里的"天然抖动"要屏蔽，否则每次采集都报 changed：
///   - 前导 `*`：编辑器/记事本的"已修改"标记；
///   - 状态栏式 `第 N 行，第 N 列`：光标一动就变；
///   - 时间式（含 `:` 且有数字）：时钟、耗时、时间戳。
/// 只在这两类形状上把数字折叠成 `#`，普通名字（含数字但不带行列/时间形状）原样保留。
pub fn normalize_name(name : String) -> String {
  let stripped = match name.get_char(0) {
    Some('*') => name[1:].to_owned()
    _ => name
  }
  let mut has_digit = false
  for ch in stripped {
    if is_digit_char(ch) {
      has_digit = true
    }
  }
  let status_like = stripped.contains("行") && stripped.contains("列")
  let time_like = stripped.contains(":") && has_digit
  if !status_like && !time_like {
    return stripped
  }
  let sb = StringBuilder()
  let mut in_run = false
  for ch in stripped {
    if is_digit_char(ch) {
      if !in_run {
        sb.write_char('#')
        in_run = true
      }
    } else {
      in_run = false
      sb.write_char(ch)
    }
  }
  sb.to_string()
}

///|
/// 节点一行 wire：`e12|edit|Document|文本编辑器|RichEditD2DPT|-|l,t,r,b`
pub fn node_wire(n : NodeView, model_id : String) -> String {
  model_id + "|" + node_body(n)
}

///|
/// 节点内容（不含 id）：diff 只比"这个节点长什么样"，id/模型编号在两边各自重排，不能参与比较。
pub fn node_body(n : NodeView) -> String {
  let auto = if n.automation_id.is_empty() { "-" } else { n.automation_id }
  let b = n.bounds
  role_of(n.control_type, n.class_name).wire() +
  "|" +
  n.control_type +
  "|" +
  normalize_name(n.name) +
  "|" +
  n.class_name +
  "|" +
  auto +
  "|" +
  b.left.to_string() +
  "," +
  b.top.to_string() +
  "," +
  b.right.to_string() +
  "," +
  b.bottom.to_string()
}

///|
/// 生成整棵树的 wire 文本。第一行是头，其余是节点（DFS 前序，id 按序重排）。
pub fn model_wire(s : Snapshot) -> String {
  let sb = StringBuilder()
  sb.write_string("model nodes=")
  sb.write_string(s.nodes.to_string())
  sb.write_string(" truncated=")
  sb.write_string(s.truncated.to_string())
  sb.write_string("\n")
  let stack : Array[NodeView] = []
  stack.push(s.root)
  let mut seq = 0
  while stack.length() > 0 {
    match stack.pop() {
      Some(n) => {
        sb.write_string(node_wire(n, "e" + seq.to_string()))
        sb.write_string("\n")
        seq = seq + 1
        let mut k = n.children.length() - 1
        while k >= 0 {
          stack.push(n.children[k])
          k = k - 1
        }
      }
      None => ()
    }
  }
  sb.to_string()
}

///|
/// 弱节点计数：可交互（click/edit）但 automation_id 为空。
/// 这类节点只能靠 name/坐标定位，是用例稳定性的主要风险来源。
pub fn weak_count(root : NodeView) -> Int {
  let mut n = 0
  for node in root.flatten() {
    let r = role_of(node.control_type, node.class_name)
    let interactive = match r {
      Role::Clickable => true
      Role::Editable => true
      _ => false
    }
    if interactive && node.automation_id.is_empty() {
      n = n + 1
    }
  }
  n
}

///|
/// 角色直方图，按数量降序、同数量按名字升序（稳定可比）。
pub fn role_histogram(root : NodeView) -> Array[(String, Int)] {
  let counts : Map[String, Int] = Map([])
  for n in root.flatten() {
    let k = role_of(n.control_type, n.class_name).wire()
    let cur = match counts.get(k) {
      Some(v) => v
      None => 0
    }
    counts[k] = cur + 1
  }
  let out : Array[(String, Int)] = []
  for k, v in counts {
    out.push((k, v))
  }
  out.sort_by(fn(a, b) {
    if a.1 != b.1 {
      Int32(b.1 - a.1)
    } else {
      Int32(a.0.compare(b.0))
    }
  })
  out
}
