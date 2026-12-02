# 记事本标注基线（notepad_screens）

基准 SUT：`C:\Windows\System32\notepad.exe`（转发壳），实际是 `Microsoft.WindowsNotepad 11.2609.11.0`（WinUI3）。
本机实测：Windows 11 专业版 build 26200，深 6 层采集到 36 个节点。

这份文件是**覆盖率的分母来源**：只有在这里被标注过的节点，才计入覆盖率分子/分母；标为 `external` 的页面整体排除。

## 全局约定

- 窗口选择器：`class_name = Notepad`，`name` 以 ` - Notepad` 结尾（标题前可能有 `*` 脏标记，比较时先去掉 `*` 并按开发文档 §7.3 做应用名归一 `<APP>`）。
- 文本输入面：`control_type = Document` + `class_name = RichEditD2DPT`，带 `Value` pattern。**不要**找 `Edit`，WinUI3 记事本没有。
- 状态栏文本全部是无 `automation_id` 的 `ContentTextBlock`，只能按顺序 + 文本正则定位，稳定性低于其他控件，标注时单独标 `weak`。

## S001 空白页（新建）

| 节点 | 定位 | 断言 |
| --- | --- | --- |
| 窗口 | `class_name=Notepad` | 存在；标题归一后为 `无标题 - <APP>` |
| 标签栏 | `automation_id=Tabs` → `automation_id=TabListView` | 存在，至少 1 个 TabItem |
| 当前标签 | `control_type=TabItem`，`name` 含 `未修改` | 存在 |
| 新建按钮 | `automation_id=AddButton`，`name=添加新标签页` | 存在且 enabled |
| 关闭标签 | `automation_id=CloseButton`，`name=关闭标签页` | 存在且 enabled |
| 文本区 | `control_type=Document` | 存在；`Value` 为空串 |
| 状态栏 | `ContentTextBlock` * 6（行/列、字符数、格式、缩放、换行符、编码） | 至少 4 个可读；`0 个字符` 命中 |

## S002 输入文本（脏态）

| 节点 | 定位 | 断言 |
| --- | --- | --- |
| 文本区 | `control_type=Document` | `set_value("hello")` 后 `Value == "hello"` |
| 窗口标题 | `class_name=Notepad` | 600ms 内变为 `*hello - <APP>`（`*` = 脏标记） |
| 状态栏字符数 | `ContentTextBlock`，正则 `^\d+ 个字符$` | 变为 `5 个字符` |
| 关闭标签 | `automation_id=CloseButton` | 仍 enabled（脏态不改变可点性，但点击会弹确认） |

## S003 菜单栏（文件/编辑/查看）

| 节点 | 定位 | 断言 |
| --- | --- | --- |
| 菜单栏 | `automation_id=MenuBar` | 存在，3 个 MenuItem |
| 文件 | `automation_id=File`，`name=文件` | 有 `Invoke` + `ExpandCollapse` |
| 编辑 | `automation_id=Edit`，`name=编辑` | 同上（注意：`automation_id` 叫 Edit，但控件类型是 MenuItem，不要按名字混淆） |
| 查看 | `automation_id=View`，`name=查看` | 同上 |

## S004 格式工具条

| 节点 | 定位 | 断言 |
| --- | --- | --- |
| 加粗 | `control_type=Button`，`name` 以 `加粗` 开头 | 有 `Toggle` pattern |
| 斜体 | `name` 以 `斜体` 开头 | 有 `Toggle` |
| 删除线 | `name` 以 `删除线` 开头 | 有 `Toggle` |
| 表 | `name=表` | 有 `Invoke` + `ExpandCollapse` |
| 标题 | `name=标题` | 有 `Invoke` + `ExpandCollapse` |

## S005 AI 侧栏与账户

| 节点 | 定位 | 断言 |
| --- | --- | --- |
| 写作工具 | `automation_id=RewriteDropDownButton` | 存在 |
| 最近更新 | `automation_id=FREButton` | 存在 |
| 头像 | `automation_id=AvatarButton` | 存在 |
| 设置 | `automation_id=SettingsButton` | 存在 |

## S006 关闭流程

| 节点 | 定位 | 断言 |
| --- | --- | --- |
| 窗口 | `class_name=Notepad` | `gp_close` 后窗口消失（`IsWindowVisible` 或进程退出） |
| 进程族 | — | 有窗口的 owner pid 退出；可能残留一个无窗口的辅助进程，需显式清理 |

## external 页面（不计入覆盖率分母）

- **E001 系统文件对话框**（另存为 / 打开）：来自 `comdlg32`/`shell32`，窗口不属于记事本进程族，UIA 归属不可靠 → external。
- **E002 AI 面板内嵌 WebView**（写作工具展开后的建议卡片）：内容在 `WebView2` 里异步加载，节点数不稳定 → external。

## 覆盖率算法

- 分母 = S001–S006 中标注过的节点条目数（去重按"页面 + 定位串"）。
- 分子 = 一次完整采集里，被 locator 成功命中且属性比对通过的条目数。
- `external` 页面整体排除；同一节点在多个页面出现只算一次。
- 采集必须带 `hide_offscreen=true`，`offscreen` 节点不计入分母。
