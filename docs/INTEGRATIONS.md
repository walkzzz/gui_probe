# 探针 × 截图 × 计划 × 脚本：pytest 与 Robot Framework 衔接

这一层不引入新的采集逻辑，只把已有能力（`cli` 探针、`tools/shot.py`、`tools/plan.py`）包成两套框架能直接用的形状。
所有动作仍然只有两种：按属性定位后写文本、按属性定位后 Invoke；不放坐标点击。

## 链路

```
cli desk-launch/desk-snap          UIA 控件树（raw.json + model.txt）
        ↓
tools/shot.py                      截屏 + overlay，交叉校验"控件框"与"像素"
        ↓
tools/plan.py                      推理测试计划（plan.md / plan.json），并在真实例上验证定位
        ↓
integrations/*                     pytest 用例、Robot 关键字库、生成的脚本骨架
```

判定原则：控件树说"这里有 37 个控件"，截图必须证明它们都在同一张窗口截图里；可点控件框内若是整块纯色，说明视觉上根本没有这个控件，直接判 SUSPECT。

## 目录

| 路径 | 作用 |
|---|---|
| `integrations/gpkit/gp.py` | 共用客户端：`Probe` 一次调用起一个 cli 进程，pid 是唯一状态 |
| `integrations/pytest/` | 手写验收（探针/截图/定位/点击） |
| `integrations/robot/` | `GpProbeLibrary.py` 关键字库 + `apps.robot` 套件 |
| `integrations/generated/` | `tools/plan.py` 生成，勿手改 |
| `tools/shot.py` | 截图交叉校验，末行 `SHOT_MATCH ... verdict=` |
| `tools/plan.py` | 计划推理 + 脚本骨架生成 |
| `scripts/integrations-accept.ps1` | 门禁：两个应用全链路 + 两套框架 + 零残留 |

## 坐标基准（踩过的坑）

- 截取范围取 **UIA 根节点 bounds**，不用 Win32 `GetWindowRect`。画图最大化时两者都等于 `-8,-8,1928,1040`，但窗口非最大化时 UIA 与客户区/扩展边框会差几十像素，直接混用会让 `in_window` 从 42 掉到 2。
- UIA 根框与 Win32 矩形不一致超过 8px 时，`shot.py` 输出 `frame_mismatch` 提示，不静默。
- 记事本的 `desk-launch` 返回 pid 属于转发壳，真正持窗的是另一个进程，所以找窗口的顺序是：同 pid → 矩形最接近 UIA 根框的可见顶层窗口。
- 截图前临时 `HWND_TOPMOST` + `SetForegroundWindow`，截完 `HWND_NOTOPMOST`。只调 `SetForegroundWindow` 会被前台锁静默拒绝，截到的是压在上面的终端。

## pytest

```python
from gpkit.gp import Probe

def test_paint_options():
    p = Probe("paint")
    p.launch()
    try:
        before = p.snap("before")
        p.click("OptionsButton")
        after = p.snap("after")
        assert p.diff(before, after)["added"] == 2
    finally:
        p.close()
```

约定：

1. 每个用例自己 `launch`，`finally` 里 `close`；fixture 也写成 `try/finally`，启动失败同样会收尾。
2. `close()` 不是 `taskkill pid` 了事：记事本/画图都是"壳进程 + 窗口进程"，只杀 shell 会留下窗口。实现是"按窗口标题拿到持窗 pid + 本次 launch 之后起来的同类进程"一起收，最后按标题确认窗口真的没了，还活着就报错。
3. 断言只用结构变化（`diff` 的 added/removed/changed）和读回值，不做像素比对。

## Robot Framework

```robotframework
*** Settings ***
Library    GpProbeLibrary.py
Test Teardown    Close App

*** Test Cases ***
画图 工具栏选项弹出浮层
    Launch App    paint
    Capture Model
    Click Control    automation_id=OptionsButton
    Click Should Change Model
```

关键字：`Launch App`、`Close App`、`Capture Model`、`Control Count Should Be At Least`、`Locate Should Hit`、`Click Control`、`Click Should Change Model`、`Type Text`、`Window Shot Should Match`。
库里维护一份"已开实例"登记表，`Launch App` 先关掉登记表里的全部实例再起新的——上一个用例收尾失败也不会污染下一个。

## 计划推理（plan.py）

输入 raw.json + model.txt，输出：

- `docs/plans/<app>.md`：控件清单、按 P0/P1/P2 排的建议用例、覆盖缺口。
- `plan.json`：机器可读的可测点，字段 `kind / ctype / priority / target{kind,value,confidence} / action / expect / verified`。

推理规则（全部来自树本身，不猜）：

1. `Document`/编辑区 → 写唯一串再读回。
2. 可点节点 → 点击后要求 diff 至少 1 项变化。
3. 有子节点的分组 → 存在性 + 子节点数量。
4. 有名字无 automation_id → 标 `medium`；重名 → `low`；容器同 id 多实例也降级。

`--pid` 时逐点验证定位：先 automation_id，再 name，最后 control_type，只接受 **hits == 1**；验证不过的点 `verified=false`，**不生成用例**。这一步是"生成脚本"和"生成一堆必挂的假用例"的分界线。

生成的动作型用例只保留：`Document/Edit` 的写入、`Button/TabItem/CheckBox/RadioButton/SplitButton` 且 `automation_id` 唯一、且不是关闭/最小化/最大化。MenuItem 在不少应用里没有 InvokePattern（记事本的菜单就是），生成进去只会得到 `gp_invoke: E_GENERAL`。

## 门禁

```
pwsh -NoProfile -File scripts/integrations-accept.ps1
```

四段：两个应用各跑"采集 → 截图 → 计划 → 生成脚本"；pytest 手写+生成；Robot 手写+生成；最后检查 `notepad`/`mspaint` 进程数为 0。
任何一段红灯即失败，输出 `GATE_PASS integrations: pytest=.. robot=../.. plans=.. leftover=0`。

## 已知边界

- 不做坐标点击/拖拽，所以画图不能真的"画"；画图的可测点是"工具栏/浮层/缩放条"这类属性可点的控件。
- 截图校验依赖窗口可见且在前台；锁屏、远程会话断开时 `ImageGrab` 拿到的是黑屏，会判 SUSPECT。
- 计划里的 `name` 定位在应用改文案后会失效，这类点只用于 inventory 存在性断言，不进入主链路。
- 同一台机器上并发跑两个套件会互相抢焦点，门禁串行执行。
