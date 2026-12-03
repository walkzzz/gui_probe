# paint 测试计划（自动推理）

- 控件总数：42
- 可测点：25（P0 1 / P1 21 / P2 3）
- 截图交叉校验：nodes=42 in_window=42 verdict=OK

## 控件清单

| id | 角色 | 类型 | 名称 | automation_id | 框 |
|---|---|---|---|---|---|
| e0 | box | Pane | 无标题 - 画图 |  | -8,-8,1936x1048 |
| e1 | ? | Header |  |  | 0,23,1920x1009 |
| e36 | text | Separator |  |  | 16,-5,1904x28 |
| e2 | ? | Header |  |  | 0,23,1920x1009 |
| e37 | box | MenuBar | 系统 | MenuBar | 0,0,22x22 |
| e39 | click | Button | 最小化 |  | 1779,0,47x22 |
| e40 | click | Button | 还原 |  | 1826,0,46x22 |
| e41 | click | Button | 关闭 |  | 1872,0,48x22 |
| e3 | ? | Custom |  |  | 0,23,1920x1009 |
| e38 | click | MenuItem | 系统 |  | 0,0,22x22 |
| e10 | click | Button | 撤消 |  | 267,27,32x32 |
| e11 | click | Button | 重做 |  | 307,27,32x32 |
| e12 | click | Button | 最近更新 |  | 1816,27,32x32 |
| e13 | click | Button | 登录 |  | 1852,27,32x32 |
| e14 | click | Button | 打开设置 | SettingsButton | 1884,27,32x32 |
| e15 | box | Group |  |  | 0,64,1920x109 |
| e26 | ? | Header |  | scrollViewer | 0,173,1920x821 |
| e28 | ? | Slider | 大小 |  | 16,261,32x306 |
| e29 | ? | Slider | 不透明度 |  | 16,627,32x308 |
| e30 | text | Text | 1152 × 648像素 | CanvasSizeTextBlock | 296,1006,92x16 |
| e31 | click | Button | 适应窗口大小 |  | 1568,1001,38x26 |
| e32 | edit | ComboBox | 缩放 | ZoomValuesComboBox | 1610,995,100x37 |
| e33 | click | Button | 缩小 |  | 1714,1004,32x20 |
| e34 | ? | Slider | 缩放 | ZoomSliderControl | 1750,998,130x32 |
| e35 | click | Button | 放大 |  | 1884,1004,32x20 |
| e4 | box | MenuBar |  |  | 0,23,168x40 |
| e8 | click | Button | 保存 |  | 177,27,32x32 |
| e9 | click | Button | 共享 |  | 222,27,32x32 |
| e16 | ? | Header |  | ScrollViewer | 0,64,1894x108 |
| e25 | click | Button | 工具栏选项 | OptionsButton | 1894,146,22x22 |
| e27 | box | Group | 在画布上使用 画笔 工具 | image | 384,259,1152x648 |
| e5 | click | MenuItem | 文件 |  | 4,27,48x32 |
| e6 | click | MenuItem | 编辑 |  | 60,27,48x32 |
| e7 | click | MenuItem | 查看 |  | 116,27,48x32 |
| e17 | box | Group | 选择 |  | 0,68,65x100 |
| e18 | box | Group | 图像 |  | 65,68,159x100 |
| e19 | box | Group | 工具 |  | 224,68,137x100 |
| e20 | box | Group | 画笔 |  | 361,68,65x100 |
| e21 | box | Group | 形状 |  | 426,68,289x100 |
| e22 | box | Group | 颜色 |  | 725,71,330x93 |
| e23 | box | Group | Copilot |  | 1067,68,64x100 |
| e24 | box | Group | 层 |  | 1131,68,65x100 |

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
| P1 | e40 click | click | diff.added+removed+changed>=1 | name=还原 (medium) |
| P1 | e41 click | click | diff.added+removed+changed>=1 | name=关闭 (high) |
| P1 | e5 click | click | diff.added+removed+changed>=1 | name=文件 (high) |
| P1 | e6 click | click | diff.added+removed+changed>=1 | name=编辑 (high) |
| P1 | e7 click | click | diff.added+removed+changed>=1 | name=查看 (high) |
| P1 | e8 click | click | diff.added+removed+changed>=1 | name=保存 (high) |
| P1 | e9 click | click | diff.added+removed+changed>=1 | name=共享 (high) |
| P2 | e0 group | assert_exists | children>=1 | name=无标题 - 画图 (high) |
| P2 | e15 group | assert_exists | children>=1 | control_type=Group (low) |
| P2 | e30 text_assert | assert_exists | exists | name=1152 × 648像素 (medium) |

## 覆盖缺口

- 有 33 个节点没有 automation_id，只能按 name/type 定位
- 有 1 个可测点定位脆弱（置信度 low）

## 说明

- 用例断言一律走“结构变化”或“读回值”，不做像素比对，避免换肤即挂。
- 置信度 low 的点只做存在性断言，不当作主链路证据。
