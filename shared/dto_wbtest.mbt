// shared 包测试：wire 值必须和 Rust 桥的编号严格一致，改一个就要改两处。

///|
test "Prop 编号与 Rust 桥对齐" {
  inspect(Prop::Name.code(), content="1")
  inspect(Prop::AutomationId.code(), content="2")
  inspect(Prop::ClassName.code(), content="3")
  inspect(Prop::ControlType.code(), content="4")
  inspect(Prop::IsEnabled.code(), content="5")
  inspect(Prop::Bounds.code(), content="6")
  inspect(Prop::ProcessId.code(), content="7")
  inspect(Prop::NativeWindowHandle.code(), content="8")
  inspect(Prop::Value.code(), content="9")
}

///|
test "LocatorKind wire 字符串" {
  inspect(LocatorKind::Name.wire(), content="name")
  inspect(LocatorKind::AutomationId.wire(), content="automation_id")
  inspect(LocatorKind::ClassName.wire(), content="class_name")
  inspect(LocatorKind::ControlType.wire(), content="control_type")
  inspect(LocatorKind::Text.wire(), content="text")
}

///|
test "Locator::to_json 转义引号" {
  let l = Locator::new(LocatorKind::Name, "a\"b\\c")
  inspect(
    l.to_json(),
    content="{\"kind\":\"name\",\"value\":\"a\\\"b\\\\c\"}",
  )
}

///|
test "Rect 宽高与空判定" {
  let r = Rect::new(10, 20, 110, 60)
  inspect(r.width(), content="100")
  inspect(r.height(), content="40")
  inspect(r.is_empty(), content="false")
  let zero = Rect::new(5, 5, 5, 5)
  inspect(zero.is_empty(), content="true")
  inspect(zero.to_string(), content="[5,5,5,5]")
  let inverted = Rect::new(10, 10, 5, 5)
  inspect(inverted.is_empty(), content="true")
}

///|
test "SessionConfig 默认值" {
  let cfg = SessionConfig::default()
  inspect(cfg.apartment, content="0")
  inspect(cfg.bind_timeout_ms, content="8000")
  inspect(cfg.max_depth, content="8")
  inspect(cfg.hide_offscreen, content="true")
}

///|
test "ExploreConfig::to_core 只透传深度" {
  let ec = ExploreConfig::default()
  inspect(ec.max_nodes, content="2000")
  let sc = ec.to_core()
  inspect(sc.max_depth, content="8")
  inspect(sc.apartment, content="0")
  let tight : ExploreConfig = { max_nodes: 10, max_depth: 3, batch_size: 16, include_external: false }
  inspect(tight.to_core().max_depth, content="3")
}

