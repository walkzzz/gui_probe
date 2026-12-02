# 标注基线覆盖率（cover）

这份口径对应 ROADMAP P5 的 DoD：**分母是人工标注过的节点，不是"这次采到多少个节点"**。

## 分母从哪来

`tests/samples/notepad_screens.md` 的 S001–S006 表格（`external` 段落排除）。解析规则：

- 只认 `## S0xx` 段落里的三列表格，逐行取「节点 / 定位 / 断言」；
- 定位串里的反引号片段转成匹配条件：`class_name=`、`control_type=`、`automation_id=`、`name=`；
- 散文写法也要认：`` `name` 含 `X` `` → contains，`` `name` 以 `X` 开头 `` → prefix，
  `` 正则 `^\d+ 个字符$` `` → 数字段；
- 裸名字（`` `ContentTextBlock` * 6 ``）按 **automation_id** 匹配——标注里它指的就是这个 id，
  不是 control_type（那些节点实际是 TextBlock，按 ct 匹配会全红）；
- 多定位串一行（`automation_id=Tabs` → `automation_id=TabListView`）取最后一个，命中列表本身；
- 去重按字段组合（ct/cls/auto/名字比较方式/名字/enabled），同一节点跨页面只算一次；
- `—`（如"进程族"）不可判定，直接跳过并在启动时报 `不可判定=N`。

## 采样

`cli cover <baseline.md> [out.txt] [snapshot.json]`：

1. 起记事本 → 绑窗口；
2. **点一次 `AddButton` 开新标签页**。S001 是"空白页（新建）"，拿脏窗口统计出来的数没有意义；
3. 等稳 → 采快照（深 6 层、隐藏离屏）；
4. 解析 md → 对每个条目找同时满足所有条件的节点。

分子 = 定位命中，**且**断言里写了 `enabled`/`可点` 的条目要求命中节点 `enabled=true`。

## 当前结果（0.1.15）

```
基线条目=22 页面=6 不可判定=1
cover items=22 hit=22 missed=0 coverage=100.0%
```

DoD 是 ≥80%，门禁 `scripts\cover-accept.ps1` 按 80% 卡，并要求解析出 ≥15 条（防解析静默失败）。

## 口径边界（别把 100% 读多）

- **只验定位与 enabled**。md 断言列里的 `Value == "hello"`、标题变 `*hello`、`0 个字符` 这类
  **内容断言没有自动执行**——它们要靠 `cases/*.txt` 的用例去跑，不在这条覆盖率的分子里。
  所以这里是"标注节点的定位覆盖率"，不是"标注断言全通过"。
- 一次采样只反映**当前这一页**（新标签）。S002 的脏态、S003 的菜单展开态要靠用例构造，
  不在这份统计里；命中的是"这些节点在当前界面上存在"。
- 解析器只认 md 的现有写法。新增标注请沿用同样句式，否则会掉进 `不可判定`。

## 门禁

`scripts\cover-accept.ps1`（`release-ready -WithCover`，桌面专用）：

- `items >= 15`；
- `coverage >= 80.0%`；
- 打印 `GATE_PASS cover: 22/22 annotated locators hit (100.0%), missed=0`。
