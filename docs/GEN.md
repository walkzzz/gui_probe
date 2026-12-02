# 用例生成器（gen，P5 首版）

从**一次真实快照**生成可执行的用例骨架。它解决的是"空白页问题"：面对 36 个节点，
人不用从零写定位器；但生成的是骨架，不是回归基线——业务语义仍要人补。

## 用法

```powershell
_build\native\debug\build\cli\cli.exe gen draft\skeleton.txt draft\snapshot.txt
```

1. 起一页干净记事本 → 等稳 → 采快照（深 6 层，隐藏离屏）；
2. 按角色生成骨架，打印 `gen nodes=... coverage=...`；
3. 自检：把生成文本喂回 `parse_case`，解析不过就当场报错；
4. 可选第二参数落一份快照 wire，便于事后复核生成依据。

## 生成规则

| 节点角色 | 生成语句 | 说明 |
| --- | --- | --- |
| `Editable` 且是 `Document`/`Edit` 且 enabled | `set <目标> text "gp-gen-N"` + `expect value <目标> "gp-gen-N"` + `expect attr <目标> ct <类型>` | 只有真吃文本的控件才写；写入后立刻读回，自证生效 |
| `Editable` 但不是文本面（ComboBox/Spinner 等） | `wait 50` + `expect exists <目标>` | 语义不明，不盲写 |
| `Clickable` | `wait 50` + `expect exists <目标>` | 点击可能有副作用（弹窗/关标签），骨架只断言"在" |
| 其它 | 不生成 | 容器/纯文本不进骨架 |

定位器规则：有 `automation_id` 用 `auto=`；否则退化为 `ct=<类型> name="<名字>"`。
名字里的双引号换成单引号（DSL 不支持转义，宁可改字也不产生歧义）。

**跳过易变节点**：名字由文档内容派生的（含"已修改 / 未修改 / 个字符"）、无 `automation_id`
的 `TabItem`、以及只在悬停时出现的 `CloseButton`，一律不生成。它们在 `set` 之后必然改名，给它们生成 `exists` 就是生成一条必红的断言。

## 覆盖率口径（重要）

当前报告的是 **快照内可交互覆盖率**：

```
coverage = asserted / interactive        # interactive 已排除上面的易变节点
```

它回答"生成的骨架是否覆盖了这次采到的所有可交互节点"，**不是** ROADMAP P5 的
"标注基线覆盖率"（分母来自 `tests/samples/notepad_screens.md` 的人工标注表）。
后者需要解析标注表并与快照节点对齐，尚未接入；P5 的 DoD（≥80% 标注基线）因此**未完全达成**，
不要拿 `coverage=100%` 冒充它。

## 门禁

`scripts\gen-accept.ps1`（`release-ready -WithGen` 开启，桌面专用）：

1. 生成骨架，要求 `coverage=100%`；
2. 把骨架当用例跑一遍，要求 `failed=0 uncertain=0` 且至少 1 步 PASS。

第 2 步是关键：生成器输出如果跑不通，就只是文本。当前真机结果：36 节点 / 17 可交互 /
17 断言，骨架 17 步全过。

## 已知限制

- 只覆盖"存在 + 文本面读写"，不生成点击、菜单展开、快捷键等有副作用的动作；
- 不生成 `expect same`（骨架里每一步都在改状态，same 没有意义）；
- 快照里没出现的节点（懒加载、弹窗）不会进骨架；
- 标注基线覆盖率未接入（见上）。
