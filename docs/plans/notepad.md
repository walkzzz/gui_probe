# notepad 测试计划（自动推理）

- 控件总数：36
- 可测点：26（P0 5 / P1 13 / P2 8）
- 截图交叉校验：nodes=36 in_window=36 verdict=OK

## 控件清单

| id | 角色 | 类型 | 名称 | automation_id | 框 |
|---|---|---|---|---|---|
| e0 | box | Pane | *gui-probe negative case - Notepad |  | 208,208,1440x753 |
| e1 | ? | Header |  |  | 214,283,1428x640 |
| e10 | ? | Header |  |  | 214,250,1428x33 |
| e28 | ? | Header |  |  | 214,923,1428x32 |
| e3 | ? | Header |  |  | 254,218,287x32 |
| e11 | ? | Header |  |  | 214,250,1428x33 |
| e2 | edit | Document | 文本编辑器 |  | 214,283,1428x640 |
| e29 | ? | Header |  |  | 214,923,1428x32 |
| e4 | ? | Header |  |  | 254,218,287x32 |
| e12 | box | MenuBar |  | MenuBar | 214,250,168x32 |
| e16 | click | Button | 标题 |  | 764,250,56x32 |
| e17 | click | Button | 列表 |  | 820,250,56x32 |
| e18 | click | Button | 加粗(Ctrl+B) |  | 876,250,32x32 |
| e19 | click | Button | 斜体(Ctrl+I) |  | 908,250,32x32 |
| e20 | click | Button | 删除线(Ctrl+Shift+X) |  | 940,250,32x32 |
| e21 | click | Button | 链接(Ctrl+K) |  | 972,250,32x32 |
| e22 | click | Button | 表 |  | 1004,250,56x32 |
| e23 | click | Button | 清除格式设置(Ctrl+空格) |  | 1060,250,32x32 |
| e24 | click | Button | 写作工具 | RewriteDropDownButton | 1476,250,56x32 |
| e25 | click | Button | 最近更新 | FREButton | 1536,251,30x30 |
| e26 | click | Button | 用户头像 | AvatarButton | 1570,250,30x32 |
| e27 | click | Button | 设置 | SettingsButton | 1604,250,30x32 |
| e30 | ? | Text | 行 1，
列 1 | ContentTextBlock | 230,931,64x16 |
| e31 | text | Text | 23 个字符 | ContentTextBlock | 319,931,53x16 |
| e32 | text | Text | 纯文本 | ContentTextBlock | 521,923,48x32 |
| e33 | text | Text | 缩放 | ContentTextBlock | 1271,931,33x16 |
| e34 | text | Text |  Windows (CRLF) | ContentTextBlock | 1339,931,89x16 |
| e35 | text | Text |  UTF-8 | ContentTextBlock | 1507,931,35x16 |
| e5 | box | Tab |  | Tabs | 254,218,287x32 |
| e13 | click | MenuItem | 文件 | File | 218,250,48x32 |
| e14 | click | MenuItem | 编辑 | Edit | 274,250,48x32 |
| e15 | click | MenuItem | 查看 | View | 330,250,48x32 |
| e6 | ? | List |  | TabListView | 256,218,248x32 |
| e9 | click | Button | 添加新标签页 | AddButton | 507,224,32x24 |
| e7 | click | TabItem | gui-probe negative case. 已修改。 |  | 258,218,246x32 |
| e8 | text | Text | gui-probe negative case |  | 271,226,131x15 |

## 建议用例

| 优先级 | 目标 | 动作 | 断言 | 定位 |
|---|---|---|---|---|
| P0 | e2 text | type_text | value_contains:gp-notepad-e2 | name=文本编辑器 (high) |
| P0 | e24 click | click | diff.added+removed+changed>=1 | automation_id=RewriteDropDownButton (high) |
| P0 | e25 click | click | diff.added+removed+changed>=1 | automation_id=FREButton (high) |
| P0 | e26 click | click | diff.added+removed+changed>=1 | automation_id=AvatarButton (high) |
| P0 | e27 click | click | diff.added+removed+changed>=1 | automation_id=SettingsButton (high) |
| P1 | e13 click | click | diff.added+removed+changed>=1 | automation_id=File (high) |
| P1 | e14 click | click | diff.added+removed+changed>=1 | automation_id=Edit (high) |
| P1 | e15 click | click | diff.added+removed+changed>=1 | automation_id=View (high) |
| P1 | e16 click | click | diff.added+removed+changed>=1 | name=标题 (high) |
| P1 | e17 click | click | diff.added+removed+changed>=1 | name=列表 (high) |
| P1 | e18 click | click | diff.added+removed+changed>=1 | name=加粗(Ctrl+B) (high) |
| P1 | e19 click | click | diff.added+removed+changed>=1 | name=斜体(Ctrl+I) (high) |
| P1 | e20 click | click | diff.added+removed+changed>=1 | name=删除线(Ctrl+Shift+X) (high) |
| P1 | e21 click | click | diff.added+removed+changed>=1 | name=链接(Ctrl+K) (high) |
| P1 | e22 click | click | diff.added+removed+changed>=1 | name=表 (high) |
| P1 | e23 click | click | diff.added+removed+changed>=1 | name=清除格式设置(Ctrl+空格) (high) |
| P1 | e7 click | click | diff.added+removed+changed>=1 | name=gui-probe negative case. 已修改。 (high) |
| P1 | e9 click | click | diff.added+removed+changed>=1 | automation_id=AddButton (high) |
| P2 | e0 group | assert_exists | children>=1 | control_type=Pane (high) |
| P2 | e31 text_assert | assert_exists | exists | name=23 个字符 (medium) |
| P2 | e32 text_assert | assert_exists | exists | name=纯文本 (medium) |
| P2 | e33 text_assert | assert_exists | exists | name=缩放 (medium) |
| P2 | e34 text_assert | assert_exists | exists | name= Windows (CRLF) (medium) |
| P2 | e35 text_assert | assert_exists | exists | name= UTF-8 (medium) |
| P2 | e7 group | assert_exists | children>=1 | name=gui-probe negative case. 已修改。 (high) |
| P2 | e8 text_assert | assert_exists | exists | name=gui-probe negative case (medium) |

## 覆盖缺口

- 有 19 个节点没有 automation_id，只能按 name/type 定位

## 说明

- 用例断言一律走“结构变化”或“读回值”，不做像素比对，避免换肤即挂。
- 置信度 low 的点只做存在性断言，不当作主链路证据。
