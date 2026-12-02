# 快照 diff：身份键与已知限制

`core/diff.mbt` 负责回答一个问题：**两次快照之间，界面到底变了什么？**

## 为什么不能直接 diff wire

`model_wire` 里的 `e0/e1/...` 是按遍历序重排的编号。中间插进一个节点，后面所有编号顺移，
逐行比较会报出一大片"假变化"。同理，两次采集的节点数量、深度截断都可能不同。

## 做法：先算身份键

每个节点得到一条从根到自己的路径，每段由两部分组成：

```
<control_type>|<auto=automation_id 或 name=节点名>#<同键兄弟序号>
```

例如记事本：

```
Window|name=无标题 - Notepad#0
Window|name=无标题 - Notepad#0/Document|auto=AutoDoc#0
```

规则与理由：

- **优先用 automation_id**：它是 SUT 开发者给的稳定标识，改标题不影响身份。
- **没有 automation_id 才退化成 name**：这类节点（本项目实测 14 个）改名会被看成
  "删一个 + 加一个"，diff 会报 removed + added，而不是 changed。这是已知限制，不是 bug。
- **同键兄弟加序号**：两个同名按钮靠 `#0`/`#1` 区分；删掉第一个，第二个的键会从 `#1` 变 `#0`，
  表现为 removed + added。想让这类节点也稳定，只能要求 SUT 提供 automation_id。
- **只比结构，不比 z-order、滚动位置、焦点**：这些要么 UIA 读不到，要么天然抖动。

## 输出

`ModelDiff::wire()` 是固定格式的单行头 + 每条变化一行：

```
diff nodes=45->46 added=1 removed=0 changed=0
+ Window|name=无标题 - Notepad#0/Document|auto=AutoDoc#0 | edit|Document|文本编辑器|...
```

前缀 `+ / - / ~` 分别对应新增、删除、修改；`~` 行是 `旧内容 -> 新内容`。
`is_empty()` 为真才算"界面没变"。

## 尚未做的

- `act_and_diff`（动作 + 等稳 + 采集 + diff 在同一进程内完成）还没有接线到会话；
- 归一化规则（状态栏字符数、时间戳类文本）还没落地，目前坐标变化一律算 changed；
- `case` 用例格式与断言集尚未定义。
