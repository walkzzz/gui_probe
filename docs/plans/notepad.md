# notepad 测试计划（自动推理）

- 控件总数：37
- 可测点：24（P0 5 / P1 14 / P2 5）
- 截图交叉校验：nodes=37 in_window=37 verdict=OK

## 控件清单

框是**相对窗口左上角**的偏移与尺寸（不是屏幕坐标）：窗口挪个位置不算结构变化，
只有布局真变了这里才会变。

| id | 角色 | 类型 | 名称 | automation_id | 框 |
|---|---|---|---|---|---|
| e0 | box | Pane | <文档> - Notepad |  | 0,0,1440x753 |
| e1 | ? | Header |  |  | 6,75,1428x640 |
| e11 | ? | Header |  |  | 6,42,1428x33 |
| e29 | ? | Header |  |  | 6,715,1428x32 |
| e3 | ? | Header |  |  | 46,10,287x32 |
| e12 | ? | Header |  |  | 6,42,1428x33 |
| e2 | edit | Document | 文本编辑器 |  | 6,75,1428x640 |
| e30 | ? | Header |  |  | 6,715,1428x32 |
| e4 | ? | Header |  |  | 46,10,287x32 |
| e13 | box | MenuBar |  | MenuBar | 6,42,168x32 |
| e17 | click | Button | 标题 |  | 556,42,56x32 |
| e18 | click | Button | 列表 |  | 612,42,56x32 |
| e19 | click | Button | 加粗(Ctrl+B) |  | 668,42,32x32 |
| e20 | click | Button | 斜体(Ctrl+I) |  | 700,42,32x32 |
| e21 | click | Button | 删除线(Ctrl+Shift+X) |  | 732,42,32x32 |
| e22 | click | Button | 链接(Ctrl+K) |  | 764,42,32x32 |
| e23 | click | Button | 表 |  | 796,42,56x32 |
| e24 | click | Button | 清除格式设置(Ctrl+空格) |  | 852,42,32x32 |
| e25 | click | Button | 写作工具 | RewriteDropDownButton | 1268,42,56x32 |
| e26 | click | Button | 最近更新 | FREButton | 1328,43,30x30 |
| e27 | click | Button | 用户头像 | AvatarButton | 1362,42,30x32 |
| e28 | click | Button | 设置 | SettingsButton | 1396,42,30x32 |
| e31 | ? | Text | 行 1，
列 1 | ContentTextBlock | 22,723,64x16 |
| e32 | text | Text | <运行时状态> | ContentTextBlock | 111,723,46x16 |
| e33 | text | Text | 纯文本 | ContentTextBlock | 313,715,48x32 |
| e34 | text | Text | 缩放 | ContentTextBlock | 1063,723,33x16 |
| e35 | text | Text | Windows (CRLF) | ContentTextBlock | 1131,723,89x16 |
| e36 | text | Text | UTF-8 | ContentTextBlock | 1299,723,35x16 |
| e5 | box | Tab |  | Tabs | 46,10,287x32 |
| e10 | click | Button | 添加新标签页 | AddButton | 299,16,32x24 |
| e14 | click | MenuItem | 文件 | File | 10,42,48x32 |
| e15 | click | MenuItem | 编辑 | Edit | 66,42,48x32 |
| e16 | click | MenuItem | 查看 | View | 122,42,48x32 |
| e6 | ? | List |  | TabListView | 48,10,248x32 |
| e7 | click | TabItem | <运行时状态> |  | 50,10,246x32 |
| e8 | text | Text | <文档> |  | 63,18,36x15 |
| e9 | click | Button | 关闭标签页 | CloseButton | 255,14,32x24 |

## 建议用例

| 优先级 | 目标 | 动作 | 断言 | 定位 |
|---|---|---|---|---|
| P0 | e2 text | type_text | value_contains:gp-notepad-e2 | name=文本编辑器 (high) |
| P0 | e25 click | click | diff.added+removed+changed>=1 | automation_id=RewriteDropDownButton (high) |
| P0 | e26 click | click | diff.added+removed+changed>=1 | automation_id=FREButton (high) |
| P0 | e27 click | click | diff.added+removed+changed>=1 | automation_id=AvatarButton (high) |
| P0 | e28 click | click | diff.added+removed+changed>=1 | automation_id=SettingsButton (high) |
| P1 | e10 click | click | diff.added+removed+changed>=1 | automation_id=AddButton (high) |
| P1 | e14 click | click | diff.added+removed+changed>=1 | automation_id=File (high) |
| P1 | e15 click | click | diff.added+removed+changed>=1 | automation_id=Edit (high) |
| P1 | e16 click | click | diff.added+removed+changed>=1 | automation_id=View (high) |
| P1 | e17 click | click | diff.added+removed+changed>=1 | name=标题 (high) |
| P1 | e18 click | click | diff.added+removed+changed>=1 | name=列表 (high) |
| P1 | e19 click | click | diff.added+removed+changed>=1 | name=加粗(Ctrl+B) (high) |
| P1 | e20 click | click | diff.added+removed+changed>=1 | name=斜体(Ctrl+I) (high) |
| P1 | e21 click | click | diff.added+removed+changed>=1 | name=删除线(Ctrl+Shift+X) (high) |
| P1 | e22 click | click | diff.added+removed+changed>=1 | name=链接(Ctrl+K) (high) |
| P1 | e23 click | click | diff.added+removed+changed>=1 | name=表 (high) |
| P1 | e24 click | click | diff.added+removed+changed>=1 | name=清除格式设置(Ctrl+空格) (high) |
| P1 | e7 click | click | diff.added+removed+changed>=1 | control_type=TabItem (high) |
| P1 | e9 click | click | diff.added+removed+changed>=1 | automation_id=CloseButton (high) |
| P2 | e33 text_assert | assert_exists | exists | name=纯文本 (medium) |
| P2 | e34 text_assert | assert_exists | exists | name=缩放 (medium) |
| P2 | e35 text_assert | assert_exists | exists | name=Windows (CRLF) (medium) |
| P2 | e36 text_assert | assert_exists | exists | name=UTF-8 (medium) |
| P2 | e7 group | assert_exists | children>=1 | control_type=TabItem (high) |

## 覆盖缺口

- 有 19 个节点没有 automation_id，只能按 name/type 定位

## 说明

- 用例断言一律走“结构变化”或“读回值”，不做像素比对，避免换肤即挂。
- 置信度 low 的点只做存在性断言，不当作主链路证据。
