//! 树采集、属性读取、定位匹配。
//!
//! 所有遍历函数只吃 `&UITreeWalker`，不吃 `&mut Ctx` —— 否则"从 ctx 借出元素、
//! 又用 ctx 遍历"会直接撞上借用检查。

use serde_json::{json, Value};
use uiautomation::patterns::{
    UIExpandCollapsePattern, UIInvokePattern, UISelectionItemPattern, UITogglePattern,
    UIValuePattern, UIWindowPattern,
};
use uiautomation::types::ControlType;
use uiautomation::{UIElement, UITreeWalker};

use crate::error;
use crate::sta::Ctx;

pub const MAX_NODES: i32 = 2000;

pub fn ct_name(ct: ControlType) -> &'static str {
    match ct as i32 {
        50000 => "Button",
        50001 => "Calendar",
        50002 => "CheckBox",
        50003 => "ComboBox",
        50004 => "Edit",
        50005 => "Hyperlink",
        50006 => "Image",
        50007 => "ListItem",
        50008 => "List",
        50009 => "Menu",
        50010 => "MenuBar",
        50011 => "MenuItem",
        50012 => "ProgressBar",
        50013 => "RadioButton",
        50014 => "ScrollBar",
        50015 => "Slider",
        50016 => "Spinner",
        50017 => "StatusBar",
        50018 => "Tab",
        50019 => "TabItem",
        50020 => "Text",
        50021 => "ToolBar",
        50022 => "ToolTip",
        50023 => "Tree",
        50024 => "TreeItem",
        50025 => "Custom",
        50026 => "Group",
        50027 => "Thumb",
        50028 => "DataGrid",
        50029 => "DataItem",
        50030 => "Document",
        50031 => "SplitButton",
        50032 => "Pane",
        50033 => "Header",
        50034 => "HeaderItem",
        50035 => "Table",
        50036 => "TitleBar",
        50037 => "Separator",
        _ => "Unknown",
    }
}

pub fn probe_patterns(el: &UIElement) -> Vec<&'static str> {
    let mut v = Vec::new();
    macro_rules! probe {
        ($t:ty, $name:literal) => {
            if el.get_pattern::<$t>().is_ok() {
                v.push($name);
            }
        };
    }
    probe!(UIInvokePattern, "Invoke");
    probe!(UIValuePattern, "Value");
    probe!(UITogglePattern, "Toggle");
    probe!(UISelectionItemPattern, "SelectionItem");
    probe!(UIExpandCollapsePattern, "ExpandCollapse");
    probe!(UIWindowPattern, "Window");
    v
}

pub fn element_value(el: &UIElement) -> String {
    match el.get_pattern::<UIValuePattern>() {
        Ok(p) => p.get_value().unwrap_or_default(),
        Err(_) => String::new(),
    }
}

pub fn node_json(el: &UIElement, id: &str, depth: i32) -> Value {
    let name = el.get_name().unwrap_or_default();
    let aid = el.get_automation_id().unwrap_or_default();
    let class = el.get_classname().unwrap_or_default();
    let ct = el
        .get_control_type()
        .map(ct_name)
        .unwrap_or("Unknown")
        .to_string();
    let enabled = el.is_enabled().unwrap_or(false);
    let (l, t, r, b) = match el.get_bounding_rectangle() {
        Ok(x) => (x.get_left(), x.get_top(), x.get_right(), x.get_bottom()),
        Err(_) => (0, 0, 0, 0),
    };
    let offscreen = (r - l) <= 0 || (b - t) <= 0;
    json!({
        "id": id,
        "name": name,
        "automation_id": aid,
        "class_name": class,
        "control_type": ct,
        "enabled": enabled,
        "offscreen": offscreen,
        "bounds": [l, t, r, b],
        "depth": depth,
        "patterns": probe_patterns(el),
    })
}

pub struct TreeStats {
    pub nodes: i32,
    pub truncated: bool,
}

pub fn build_tree(
    walker: &UITreeWalker,
    root: &UIElement,
    max_depth: i32,
    hide_offscreen: bool,
) -> (Value, TreeStats) {
    let mut counter = 0i32;
    let mut truncated = false;
    let v = walk(
        walker,
        root,
        0,
        max_depth,
        hide_offscreen,
        &mut counter,
        &mut truncated,
    );
    (
        v,
        TreeStats {
            nodes: counter,
            truncated,
        },
    )
}

fn walk(
    walker: &UITreeWalker,
    el: &UIElement,
    depth: i32,
    max_depth: i32,
    hide_offscreen: bool,
    counter: &mut i32,
    truncated: &mut bool,
) -> Value {
    *counter += 1;
    let id = format!("e{}", *counter - 1);
    let mut node = node_json(el, &id, depth);

    if depth >= max_depth {
        node["children_truncated"] = json!(true);
        return node;
    }
    if *counter >= MAX_NODES {
        *truncated = true;
        node["children_truncated"] = json!(true);
        return node;
    }

    let kids = match walker.get_children(el) {
        Some(k) => k,
        None => return node,
    };

    let mut children: Vec<Value> = Vec::new();
    for k in kids {
        if *counter >= MAX_NODES {
            *truncated = true;
            break;
        }
        if hide_offscreen {
            let off = k
                .get_bounding_rectangle()
                .map(|x| {
                    (x.get_right() - x.get_left()) <= 0 || (x.get_bottom() - x.get_top()) <= 0
                })
                .unwrap_or(true);
            if off {
                continue;
            }
        }
        children.push(walk(
            walker,
            &k,
            depth + 1,
            max_depth,
            hide_offscreen,
            counter,
            truncated,
        ));
    }
    if !children.is_empty() {
        node["children"] = Value::Array(children);
    }
    if *truncated {
        node["children_truncated"] = json!(true);
    }
    node
}

/// 属性读取。prop: 1 Name / 2 AutomationId / 3 ClassName / 4 ControlType /
/// 5 IsEnabled / 6 Bounds / 7 ProcessId / 8 NativeWindowHandle / 9 Value
pub fn prop_text(ctx: &Ctx, el: &UIElement, packed: i32, prop: i32) -> Result<String, i32> {
    let out = match prop {
        1 => el.get_name().unwrap_or_default(),
        2 => el.get_automation_id().unwrap_or_default(),
        3 => el.get_classname().unwrap_or_default(),
        4 => el
            .get_control_type()
            .map(|c| ct_name(c).to_string())
            .unwrap_or_default(),
        5 => el.is_enabled().unwrap_or(false).to_string(),
        6 => match el.get_bounding_rectangle() {
            Ok(x) => format!(
                "{},{},{},{}",
                x.get_left(),
                x.get_top(),
                x.get_right(),
                x.get_bottom()
            ),
            Err(_) => String::new(),
        },
        7 => el.get_process_id().unwrap_or(0).to_string(),
        8 => ctx.hwnd_of(packed).to_string(),
        9 => element_value(el),
        _ => return Err(error::E_BAD_ARG),
    };
    Ok(out)
}

pub fn matches(el: &UIElement, kind: &str, value: &str) -> bool {
    match kind {
        "automation_id" => el.get_automation_id().unwrap_or_default() == value,
        "name" | "name_exact" => el.get_name().unwrap_or_default() == value,
        "name_contains" => el.get_name().unwrap_or_default().contains(value),
        "name_prefix" => el.get_name().unwrap_or_default().starts_with(value),
        "class" | "classname" => el.get_classname().unwrap_or_default() == value,
        "control_type" => el
            .get_control_type()
            .map(|c| ct_name(c).eq_ignore_ascii_case(value))
            .unwrap_or(false),
        _ => false,
    }
}

/// 在 parent 的子树里 BFS 找第一个匹配（不含 parent 自身）。
pub fn find_child(
    walker: &UITreeWalker,
    parent: &UIElement,
    kind: &str,
    value: &str,
    max_depth: i32,
) -> Option<UIElement> {
    let first = walker.get_children(parent)?;
    let mut queue: Vec<(UIElement, i32)> = first.into_iter().map(|e| (e, 1)).collect();

    while !queue.is_empty() {
        let (el, d) = queue.remove(0);
        if matches(&el, kind, value) {
            return Some(el);
        }
        if d >= max_depth {
            continue;
        }
        if let Some(kids) = walker.get_children(&el) {
            for k in kids {
                queue.push((k, d + 1));
            }
        }
        if queue.len() > 4000 {
            break;
        }
    }
    None
}
