# 快照 diff：身份键、归一化与已知限制

`core/diff.mbt` 负责回答一个问题：**两次快照之间，界面到底变了什么？**

## 为什么不能直接 diff wire

`model_wire` 里的 `e0/e1/...` 是按遍历序重排的编号。中间插进一个节点，后面所有编号顺移，
逐行比较会报出一大片"假变化"。同理，两次采集的节点数量、深度截断都可能不同。

## 做法：先算身份键

每个节点得到一条从根到自己的路径，每段由两部分组成：

```
<control_type>|<身份>#<同键兄弟序号>
```

`<身份>` 的取法（按优先级）：

| 节点 | 身份 | 理由 |
| --- | --- | --- |
| 根（`depth == 0`） | `class=<ClassName>` | 窗口标题会随文档内容变（`无标题 - Notepad` → `*xxx - Notepad`），用标题当键会把整棵树重键 |
| 有 `automation_id` | `auto=<automation_id>` | SUT 给的稳定标识，改名不影响身份 |
| 没有 `automation_id` | `name=<normalize_name(名字)>` | 只能靠名字认；先做归一化，避免状态栏/时间戳把同一个节点拆成两半 |

例如记事本：

```
Window|class=Notepad#0
Window|class=Notepad#0/Document|name=文本编辑器#0
```

## 名字归一化（`core/model.mbt` 的 `normalize_name`）

只处理**已知会抖的形状**，不做全局数字屏蔽：

- 前导 `*`：编辑器/记事本的"已修改"标记，直接去掉；
- 含 `行` 且含 `列`（状态栏式，如 `第 1 行，第 3 列`）：数字折叠成 `#`；
- 含 `:` 且有数字（时间/耗时式，如 `12:00:01`）：数字折叠成 `#`。

归一化同时用于 `node_body`（比较内容）与身份键，所以"只有光标移动"的采集不会报 changed。
普通名字里带数字（如 `Tab 2`）原样保留，不会被误伤。

## 输出

`ModelDiff::wire()` 是固定格式的单行头 + 每条变化一行：

```
diff nodes=45->46 added=1 removed=0 changed=0
+ Window|class=Notepad#0/Document|name=文本编辑器#0 | edit|Document|文本编辑器|...
```

前缀 `+ / - / ~` 分别对应新增、删除、修改；`~` 行是 `旧内容 -> 新内容`。
`is_empty()` 为真才算"界面没变"。

## 尚未做的

- 只比结构，不比 z-order、滚动位置、焦点——这些要么 UIA 读不到，要么天然抖动；
- 坐标变化一律算 changed（位置类抖动还没归一化）；
- 无 `automation_id` 的节点改名仍表现为 removed + added（身份键的固有边界）；
- 同键兄弟靠序号，删第一个会让后面的序号顺移（同上，需 SUT 提供 automation_id）。
