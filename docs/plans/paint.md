# paint 测试计划（自动推理）

- 控件总数：42
- 可测点：24（P0 1 / P1 21 / P2 2）
- 截图交叉校验：nodes=42 in_window=42 verdict=OK

## 控件清单

框是**相对窗口左上角**的偏移与尺寸（不是屏幕坐标）：窗口挪个位置不算结构变化，
只有布局真变了这里才会变。

| id | 角色 | 类型 | 名称 | automation_id | 框 |
|---|---|---|---|---|---|
| e0 | box | Pane | <文档> - 画图 |  | 0,0,1936x1048 |
| e1 | ? | Header |  |  | 8,31,1920x1009 |
| e36 | text | Separator |  |  | 24,3,1904x28 |
| e2 | ? | Header |  |  | 8,31,1920x1009 |
| e37 | box | MenuBar | 系统 | MenuBar | 8,8,22x22 |
| e39 | click | Button | 最小化 |  | 1787,8,47x22 |
| e40 | click | Button | 还原 |  | 1834,8,46x22 |
| e41 | click | Button | 关闭 |  | 1880,8,48x22 |
| e3 | ? | Custom |  |  | 8,31,1920x1009 |
| e38 | click | MenuItem | 系统 |  | 8,8,22x22 |
| e10 | click | Button | 撤消 |  | 275,35,32x32 |
| e11 | click | Button | 重做 |  | 315,35,32x32 |
| e12 | click | Button | 最近更新 |  | 1824,35,32x32 |
| e13 | click | Button | 登录 |  | 1860,35,32x32 |
| e14 | click | Button | 打开设置 | SettingsButton | 1892,35,32x32 |
| e15 | box | Group |  |  | 8,72,1920x109 |
| e26 | ? | Header |  | scrollViewer | 8,181,1920x821 |
| e28 | ? | Slider | 大小 |  | 24,269,32x306 |
| e29 | ? | Slider | 不透明度 |  | 24,635,32x308 |
| e30 | text | Text | 1152 × 648像素 | CanvasSizeTextBlock | 304,1014,92x16 |
| e31 | click | Button | 适应窗口大小 |  | 1576,1009,38x26 |
| e32 | edit | ComboBox | 缩放 | ZoomValuesComboBox | 1618,1003,100x37 |
| e33 | click | Button | 缩小 |  | 1722,1012,32x20 |
| e34 | ? | Slider | 缩放 | ZoomSliderControl | 1758,1006,130x32 |
| e35 | click | Button | 放大 |  | 1892,1012,32x20 |
| e4 | box | MenuBar |  |  | 8,31,168x40 |
| e8 | click | Button | 保存 |  | 185,35,32x32 |
| e9 | click | Button | 共享 |  | 230,35,32x32 |
| e16 | ? | Header |  | ScrollViewer | 8,72,1894x108 |
| e25 | click | Button | 工具栏选项 | OptionsButton | 1902,154,22x22 |
| e27 | box | Group | 在画布上使用 画笔 工具 | image | 392,267,1152x648 |
| e5 | click | MenuItem | 文件 |  | 12,35,48x32 |
| e6 | click | MenuItem | 编辑 |  | 68,35,48x32 |
| e7 | click | MenuItem | 查看 |  | 124,35,48x32 |
| e17 | box | Group | 选择 |  | 8,76,65x100 |
| e18 | box | Group | 图像 |  | 73,76,159x100 |
| e19 | box | Group | 工具 |  | 232,76,137x100 |
| e20 | box | Group | 画笔 |  | 369,76,65x100 |
| e21 | box | Group | 形状 |  | 434,76,289x100 |
| e22 | box | Group | 颜色 |  | 733,79,330x93 |
| e23 | box | Group | Copilot |  | 1075,76,64x100 |
| e24 | box | Group | 层 |  | 1139,76,65x100 |

## 建议用例

| 优先级 | 目标 | 动作 | 断言 | 定位 |
|---|---|---|---|---|
| P0 | e32 text | type_text | value_contains:gp-paint-e32 | control_type=Document (high) |
| P1 | e10 click | click | diff.added+removed+changed>=1 | name=撤消 (high) |
| P1 | e11 click | click | diff.added+removed+changed>=1 | name=重做 (high) |
| P1 | e12 click | click | diff.added+removed+changed>=1 | name=最近更新 (high) |
| P1 | e13 click | click | diff.added+removed+changed>=1 | name=登录 (high) |
| P1 | e14 click | click | diff.added+removed+changed>=1 | automation_id=SettingsButton (high) |
| P1 | e25 click | click | diff.added+removed+changed>=1 | automation_id=OptionsButton (high) |
| P1 | e28 click | click | diff.added+removed+changed>=1 | name=大小 (high) |
| P1 | e29 click | click | diff.added+removed+changed>=1 | name=不透明度 (high) |
| P1 | e31 click | click | diff.added+removed+changed>=1 | name=适应窗口大小 (high) |
| P1 | e33 click | click | diff.added+removed+changed>=1 | name=缩小 (high) |
| P1 | e34 click | click | diff.added+removed+changed>=1 | automation_id=ZoomSliderControl (high) |
| P1 | e35 click | click | diff.added+removed+changed>=1 | name=放大 (high) |
| P1 | e38 click | click | diff.added+removed+changed>=1 | name=系统 (medium) |
| P1 | e39 click | click | diff.added+removed+changed>=1 | name=最小化 (high) |
| P1 | e40 click | click | diff.added+removed+changed>=1 | name=还原 (high) |
| P1 | e41 click | click | diff.added+removed+changed>=1 | name=关闭 (high) |
| P1 | e5 click | click | diff.added+removed+changed>=1 | name=文件 (high) |
| P1 | e6 click | click | diff.added+removed+changed>=1 | name=编辑 (high) |
| P1 | e7 click | click | diff.added+removed+changed>=1 | name=查看 (high) |
| P1 | e8 click | click | diff.added+removed+changed>=1 | name=保存 (high) |
| P1 | e9 click | click | diff.added+removed+changed>=1 | name=共享 (high) |
| P2 | e15 group | assert_exists | children>=1 | control_type=Group (low) |
| P2 | e30 text_assert | assert_exists | exists | name=1152 × 648像素 (medium) |

## 覆盖缺口

- 有 33 个节点没有 automation_id，只能按 name/type 定位
- 有 1 个可测点定位脆弱（置信度 low）

## 说明

- 用例断言一律走“结构变化”或“读回值”，不做像素比对，避免换肤即挂。
- 置信度 low 的点只做存在性断言，不当作主链路证据。
