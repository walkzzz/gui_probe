# 用例格式（case）

用例是**纯文本**，一行一个动作或断言，随代码一起 review。没有 YAML 括号噪声，也没有
"结构体 + 镜像文件"两份真源：解析器就是唯一入口，语法错直接带行号拒绝。

## 用法

```powershell
_build\native\debug\build\cli\cli.exe case cases\notepad_type.txt draft\case-report.txt
```

- 省略报告路径时只打印到 stdout。
- 退出前会关闭被测窗口；失败不会"重试到绿"，报告里逐条写明原因。
- 当前 SUT 固定为记事本（`cli` 里 `notepad_exe()`），`case` 负责 launch → bind → 逐步执行。

## 语法

```
# 注释到行尾
case <用例名>

click  <目标>
set    <目标> text "<文本>"
wait   <毫秒>

expect exists   <目标>
expect absent   <目标>
expect attr     <目标> <字段> "<值>"
expect text     <目标> "<片段>"
expect value    <目标> "<片段>"
expect same
```

规则：

- `case` 头必须出现，且必须在第一个动作之前，否则拒。
- `expect` 必须紧跟在某个动作后，归到**上一个动作**；`expect same` 表示"这一步前后快照 diff 为空"。
- `wait` 的毫秒数必须是正整数；语义是**至少等 N 毫秒，再等稳**（等稳上限 N+800），不是裸 sleep，也不是总共只给 N。
- 字符串值用双引号，里面可以有空格；引号外的空白不参与切分。

### 目标（Target）

字段任选其一或组合：`auto=`（AutomationId）、`name=`、`cls=`（ClassName）、`ct=`（ControlType）。

**写了的字段必须全中**（AND），不是"命中任意一个"；一个都没写视为空目标，匹配所有节点。
执行时要求**唯一命中**：0 个报"未命中"，多个报"不唯一"并列出目标描述，不挑第一个。

## 断言语义

| 断言 | 判定 |
| --- | --- |
| `exists` | 至少 1 个命中 |
| `absent` | 0 个命中 |
| `attr` | 唯一命中，且字段值相等；字段限 `name / auto / cls / ct / enabled / depth` |
| `text` | 唯一或任一命中节点的 **Name** 包含片段（控件名，不是正文） |
| `value` | 唯一命中节点读 UIA **ValuePattern**，返回值包含片段（正文只能这样验） |
| `same` | 该步动作前后 `diff_models` 为空（新增/移除/改名/改坐标都算变化） |

`text` 与 `value` 的区别是本项目踩出来的：Win11 记事本的 `Document` 节点 Name 恒为
"文本编辑器"，正文变化不会进树；只能读 Value。因此文本类 SUT 的正文断言一律用 `value`。

## 执行模型

每一步固定四拍：

1. 采快照（`session.snapshot(6, true)`）；
2. 做动作（`invoke` / `set_value`；`wait` 不动界面）；
3. 等稳（`settle` 以"模型序列连续两次一致"为条件，超时即返回，不补等）；
4. 再采快照，算 `diff`，再判断言。

动作失败与断言失败都**立即停止**该用例（后续步骤的界面状态已不可信），报告保留已执行步骤。

**等稳超时 = `uncertain`**：超时前没等到"连续两次一致"，说明界面可能还在动。此时断言照做，但该步标
`UNCERTAIN`，且 `CaseReport::ok()` 判否——"不知道停没停"不能算过。动作绝不因为超时而重放。

## 报告格式

```
case "记事本输入与稳定" steps=2 passed=2 failed=0 uncertain=0
  [PASS] 1. set ct=Document text="gui-probe case ok" nodes=36->36 diff=+2/-2/~2 wait=422ms/3polls | value "gui-probe case ok" 命中; attr cls=RichEditD2DPT
  [PASS] 2. wait 800 nodes=36->36 diff=+0/-0/~0 wait=234ms/2polls
```

每步带：动作描述、节点数前后、diff 三类计数、等稳耗时与轮询次数、断言细节或失败原因。

## 已知限制

- **窗口标题变化会全量重键**：根节点没有 AutomationId，身份键退化为 `name=<标题>`；记事本一编辑标题就从
  "无标题 - Notepad" 变成 "*gui-probe case ok - Notepad"，diff 会报整棵树 +N/-N。这是身份键的已知边界，
  不是误报；要看"真正变了什么"时优先看叶子节点的 diff 或先用 `ct=`/`auto=` 锚定。
- 正文变化不进树（见上），`same` 对纯文本编辑是"看不出变化"的；正文断言必须用 `value`。
- 坐标变化一律算 `changed`，暂不做归一化（状态栏字符数、时间戳类文本的屏蔽在 Sprint 2 风险清单里）。
- 单实例 SUT（Win11 记事本会把新文档并入已有进程）：`bind` 以"launch 后**新出现的窗口**"为准，
  pid 与 hwnd 任一为新增即可，因此已有记事本开着也能跑到新开的那个窗口/标签，不会劫持旧窗口。
- `case` 的门禁是**可选**的 `scripts\case-accept.ps1`（`release-ready -WithCase` 开启）：正向用例必须
  2/2 全过，**反例用例必须 FAIL**——跑不出红的断言不算证据。它要真开记事本，因此不进 CI。
- 编辑后的 diff 仍会有少量噪声（标签页标题、状态文字这类无 automation_id 的节点会改名），
  根窗口已改为按 class 认身份，不再整棵树重键。
