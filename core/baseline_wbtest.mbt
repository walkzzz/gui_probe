// 基线覆盖率：解析 + 命中的最小闭环。用 fake 快照，不碰真机。

fn base_snap() -> Snapshot {
  let json = fake_tree("无标题 - Notepad", [
    fake_node("n1", "Document", "文本编辑器", "RichEditD2DPT", "", 1),
    fake_node("n2", "TabItem", "无标题. 未修改。", "ListViewItem", "", 1),
    fake_node("n3", "Button", "添加新标签页", "Button", "AddButton", 1),
    fake_node("n4", "TextBlock", "0 个字符", "TextBlock", "ContentTextBlock", 1),
  ])
  parse_snapshot(json).unwrap()
}

test "baseline: 解析条目、去重、跳过不可判定行" {
  let md =
    "## S001 空白页\n" +
    "\n" +
    "| 节点 | 定位 | 断言 |\n" +
    "| --- | --- | --- |\n" +
    "| 窗口 | `class_name=Notepad` | 存在 |\n" +
    "| 文本区 | `control_type=Document` | 存在 |\n" +
    "| 当前标签 | `control_type=TabItem`，`name` 含 `未修改` | 存在 |\n" +
    "| 新建按钮 | `automation_id=AddButton`，`name=添加新标签页` | 存在 |\n" +
    "| 字符数 | `ContentTextBlock`，正则 `^\\d+ 个字符$` | 5 个字符 |\n" +
    "| 窗口 | `class_name=Notepad` | 重复行，应去重 |\n" +
    "\n" +
    "## S006 关闭流程\n" +
    "\n" +
    "| 节点 | 定位 | 断言 |\n" +
    "| --- | --- | --- |\n" +
    "| 进程族 | — | 退出 |\n"
  let b = parse_baseline(md)
  inspect(b.pages, content="2")
  inspect(b.items.length(), content="5")
  inspect(b.skipped.length(), content="1")
}

test "baseline: 全部命中时 coverage=100.0%" {
  let md =
    "## S001 空白页\n" +
    "| 节点 | 定位 | 断言 |\n" +
    "| --- | --- | --- |\n" +
    "| 窗口 | `class_name=Notepad` | 存在 |\n" +
    "| 文本区 | `control_type=Document` | 存在 |\n" +
    "| 当前标签 | `control_type=TabItem`，`name` 含 `未修改` | 存在 |\n" +
    "| 新建按钮 | `automation_id=AddButton`，`name=添加新标签页` | 存在 |\n" +
    "| 字符数 | `ContentTextBlock`，正则 `^\\d+ 个字符$` | 5 个字符 |\n"
  let st = evaluate(parse_baseline(md), base_snap())
  inspect(st.total, content="5")
  inspect(st.hit, content="5")
  inspect(st.coverage_text(), content="100.0%")
  for m in st.misses {
    println(m)
  }
}

test "baseline: 名字前缀与正则不匹配都要算漏" {
  let md =
    "## S004 格式工具条\n" +
    "| 节点 | 定位 | 断言 |\n" +
    "| --- | --- | --- |\n" +
    "| 加粗 | `control_type=Button`，`name` 以 `加粗` 开头 | 有 Toggle |\n" +
    "| 字符数 | `ContentTextBlock`，正则 `^\\d+ 个字符$` | 5 个字符 |\n"
  let st = evaluate(parse_baseline(md), base_snap())
  inspect(st.total, content="2")
  inspect(st.hit, content="1")
  inspect(st.coverage_text(), content="50.0%")
  inspect(st.misses.length(), content="1")
}
