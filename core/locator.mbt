// core 包：定位优先级。
//
// 开发文档 v1.1 §5.2 的顺序：automation_id → name(+class) → control_type → text。
// 上层只给"我知道什么"，这里负责排出尝试顺序。

///|
pub struct LocatorChain {
  tries : Array[@shared.Locator]
}

///|
/// 从尽可能稳定的属性开始排。
pub fn LocatorChain::build(
  automation_id : String,
  name : String,
  class_name : String,
  control_type : String,
) -> LocatorChain {
  let tries = []
  if !automation_id.is_empty() {
    tries.push(
      @shared.Locator::new(@shared.LocatorKind::AutomationId, automation_id),
    )
  }
  if !name.is_empty() {
    tries.push(@shared.Locator::new(@shared.LocatorKind::Name, name))
  }
  if !class_name.is_empty() {
    tries.push(@shared.Locator::new(@shared.LocatorKind::ClassName, class_name))
  }
  if !control_type.is_empty() {
    tries.push(
      @shared.Locator::new(@shared.LocatorKind::ControlType, control_type),
    )
  }
  { tries: tries }
}

///|
pub fn LocatorChain::length(self : LocatorChain) -> Int {
  self.tries.length()
}

///|
/// 依次尝试，返回第一个命中的元素。失败时带回最后一轮的错误串。
pub fn LocatorChain::resolve(
  self : LocatorChain,
  session : Session,
) -> Result[ElemRef, String] {
  let last = StringBuilder()
  for loc in self.tries {
    match session.locate(loc.kind, loc.value) {
      Ok(r) => { return Ok(r) }
      Err(e) => last.write_string(e + "; ")
    }
  }
  Err("全部定位器未命中: " + last.to_string())
}
