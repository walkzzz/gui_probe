// core 包测试：生成器的"骨架"必须可解析、可自证，且不盲点未知控件。

///|
fn gtree() -> Snapshot {
  let root = dnotepad()
  root.children.push(ddoc())
  root.children.push(dnode("Button", "添加新标签页", "Button", "AddButton", 1, (0, 0, 10, 10)))
  root.children.push(dnode("Text", "就绪", "TextBlock", "", 1, (0, 0, 10, 10)))
  dsnap(root, 4)
}

///|
test "gen：可编辑节点生成 set + value，可点节点只断言存在" {
  let (stats, text) = generate_case(gtree(), "骨架")
  inspect(stats.nodes, content="4")
  inspect(stats.interactive, content="2")
  inspect(stats.asserted, content="2")
  inspect(stats.coverage(), content="100")
  inspect(text.contains("set auto=AutoDoc text \"gp-gen-1\""), content="true")
  inspect(text.contains("expect value auto=AutoDoc \"gp-gen-1\""), content="true")
  inspect(text.contains("expect exists auto=AddButton"), content="true")
  // 纯文本节点不产用例
  inspect(text.contains("就绪"), content="false")
}

///|
test "gen：生成的文件必须能被 case 解析器读回" {
  let (_, text) = generate_case(gtree(), "骨架")
  match parse_case(text) {
    Ok(c) => {
      inspect(c.step_count(), content="2")
      inspect(c.name(), content="骨架")
    }
    Err(e) => abort("生成的骨架解析失败: " + e)
  }
}

///|
test "gen：没有可交互节点也给一条中性等待，不留空文件" {
  let (stats, text) = generate_case(dsnap(dnotepad(), 1), "空页")
  inspect(stats.steps, content="1")
  inspect(stats.coverage(), content="100")
  inspect(text.contains("wait 100"), content="true")
}
