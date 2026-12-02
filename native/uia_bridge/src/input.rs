//! 输入侧原语：ValuePattern 不可用时的键盘回退。
//!
//! 设计约束（见开发文档 §7.3「危险控件状态感知 / 输入降级」）：
//! - 键盘路径只在 Value 写入失败时启用，不默认抢焦点；
//! - 全选用 `{CTRL}a`，清空用 `{DEL}`，正文用 Unicode 直送，避免中文被输入法吞掉；
//! - 本模块不 sleep，时序由 MoonBit 侧 `wait_until` 负责。

use uiautomation::inputs::Keyboard;
use uiautomation::core::UIElement;
use uiautomation::Result;

/// 用键盘把元素内容改成 `text`。调用前会 `set_focus`。
pub fn set_text_by_keyboard(el: &UIElement, text: &str) -> Result<()> {
    el.set_focus()?;
    // 10ms 键间间隔：太快会被 WinUI3 的输入队列丢掉尾部字符。
    let kb = Keyboard::new().interval(10);
    kb.send_keys("{CTRL}a")?;
    kb.send_keys("{DEL}")?;
    if !text.is_empty() {
        kb.send_text(text)?;
    }
    Ok(())
}

/// 追加文本（不先清空），用于「在光标处继续输入」的语义。
pub fn append_text_by_keyboard(el: &UIElement, text: &str) -> Result<()> {
    el.set_focus()?;
    let kb = Keyboard::new().interval(10);
    if !text.is_empty() {
        kb.send_text(text)?;
    }
    Ok(())
}
