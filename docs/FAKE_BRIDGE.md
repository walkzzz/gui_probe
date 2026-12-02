# 可注入假桥 / 录制回放（设计）

> 目标：让 `session` / `explore` / `locator` / `cli` 这些"必须开记事本才跑得动"的逻辑，
> 在没有 COM、没有桌面会话、没有真实窗口的情况下也能被测到，并且**测的是真逻辑，
> 不是另一份实现**。

现状对照（本轮实测）：

| | 之前 | 现在 |
| --- | --- | --- |
| 单测条数 | 20 | 45 |
| 覆盖率 | 188/723 = 27.4% | 745/1220 = 61.1% |
| `core/session.mbt` | 0/128 | 88/126 |
| `core/explore.mbt` | 0/55 | 48/55 |
| `core/replay.mbt` | — | 149/248 |
| `core/locator.mbt` | 0/27 | 全绿（经 fake 驱动回退） |

## 1. 问题不是"没测试"，是"没有缝"

之前的代码里 `Session` 的每个方法直接调 `gp_*` / `gpw_*` 这类 extern。要测 `bind` 的失败路径，
就必须真的让 `gp_bind_window` 失败；要测 `explore` 的"界面抖动三轮才稳"，就必须真的让记事本抖三轮。
**没有缝 = 逻辑无法被驱动**，写多少断言都没用。

正确的切法是把"桥"从"逻辑"里挪出去：逻辑只依赖一份**可替换的调用面**，
真桥只是其中一种实现。

## 2. 缝的位置：`core/bridge.mbt` 的 17 个操作

只切 `Session` 真正用到的那一层（不是 19 个 FFI 全切，`gpw_write_file`/`gpw_mkdirp` 属于文件 IO，
暂时留在 `uia.mbt`）：

| 操作 | 真桥转发 | 谁在用 |
| --- | --- | --- |
| `init` | `gp_init` | `Session::open_with` |
| `generation` | `gp_generation` | `open_with` / `bind` |
| `launch` | `gpw_launch` | `Session::launch` |
| `bind` | `gp_bind_window` | `Session::bind` |
| `tree` | `gpw_tree` | `tree_json` → `snapshot` → `explore` |
| `find` | `gpw_find` | `Session::locate` |
| `prop` | `gpw_get_prop` | `Session::prop` |
| `last_error` | `gpw_last_error` | 所有失败分支 |
| `invoke`/`toggle`/`select_item`/`close` | 同名 `gp_*` | `Session::act` 四兄弟 |
| `set_value` | `gpw_set_value` | `Session::set_value`（含键盘回退的真实实现） |
| `screenshot` | `gpw_screenshot` | `Session::screenshot` |
| `release` | `gp_release` | `Session::release` |
| `live_handles` | `gp_live_handles` | 泄漏核对 |
| `list_windows` | `gpw_list_windows` | `windows_json` |

实现形态是**函数字段的 struct**，不是 trait：

```moonbit
pub struct Bridge {
  init : (Int32) -> Int32
  generation : () -> Int32
  ...
}
pub fn Bridge::real() -> Bridge { { init: fn(a) { gp_init(a) }, ... } }
pub fn Session::open_with(bridge : Bridge, cfg : SessionConfig) -> Result[Session, String]
pub fn Session::open(cfg : SessionConfig) -> Result[Session, String]   // = open_with(Bridge::real(), cfg)
```

为什么不用 trait：native 目标上 trait 派发是间接调用，桥调用本来每次都跨 FFI 已经够贵；
函数字段在 real/fake 各自实现里能内联，也不引入 vtable。**生产路径零变化**——
`Session::open` 传的就是 `Bridge::real()`，行为与改造前逐字节等价（p0 11/11 复跑证明）。

## 3. 假桥（`core/fake.mbt`）：脚本化应答，不猜 UIA 语义

```moonbit
let (b, st) = Bridge::fake([tree_v1, tree_v2, tree_v2])
let s = Session::open_with(b, cfg)
```

- `tree` 按调用次序依次返回脚本里的树，**用尽后一直返回最后一棵**——这正好模拟"界面稳定下来"；
  要模拟抖动就给前几棵不同的树。
- `FakeState` 记录每次调用的 op 名，测试可以断言"有没有绕路"，例如
  `st.count("tree") == 0`（未绑定时不许采集）、`st.count("generation") == 2`（bind 会刷新代次）。
- 失败注入都走方法而不是直接改字段：`fail_tree()` / `answer_prop("")` / `answer_find(0)` /
  `fail_set_value(-5)` / `set_last_error("...")`。

**纪律**：假桥的脚本必须来自真实轨迹（见 §4），不许凭空发明 UI 形状。理由很实际——
发明出来的树会让测试通过、让真实运行失败，那种绿是最贵的。

配套的**假时钟**（`TestClock`）：`WaitClock` 的这一层让 `settle` 不用真睡，
"抖动 3 轮才稳"能被断言成确定的 50ms / 2 polls，超时路径也不用等 4 秒。

## 4. 录制（`core/replay.mbt`，已落地）：JSONL 一行一次调用

```moonbit
let (b, rec) = Bridge::recording(Bridge::real())
// ...跑完一次真实 explore...
write_text_file("draft/_p1/record_a.jsonl", rec.text())
```

实测产物（`explore` 一次，12 行）：

```json
{"op":"init","args":[0],"ret":0,"out":""}
{"op":"generation","args":[],"ret":1,"out":""}
{"op":"launch","args":["C:\\Windows\\System32\\notepad.exe","[]",""],"ret":6372,"out":""}
{"op":"bind","args":[6372,4000],"ret":1048576,"out":""}
{"op":"tree","args":[1048576,6,0],"ret":0,"out":"{\"nodes\":45,\"truncated\":false,...}"}
```

字段语义：

| 字段 | 含义 |
| --- | --- |
| `op` | 桥操作名，与 §2 表一一对应 |
| `args` | 只记**能影响应答**的参数（句柄、深度、定位器、文本） |
| `ret` | 返回码；`tree`/`prop`/`last_error`/`list_windows` 恒为 0，内容在 `out` |
| `out` | 返回的文本/JSON。二进制（截图）只记参数不记内容，避免 base64 污染 diff |

命令行入口：

```powershell
cli.exe explore draft\_p1\explore_d.txt 400 draft\_p1\record_a.jsonl
# record 写入 draft\_p1\record_a.jsonl：OK（12 次调用）
```

录制桥是**包装器**：转调 inner，所以行为与真桥一致（有测试守着"录制不改变行为"）。
两个硬约束也都有测试：每行必须是合法 JSON；文本里的引号/换行必须转义，
否则一次 `set_value("a\"b\nc")` 就能把"一行一次调用"劈成两行。

## 5. 回放（已实现）

回放就是把 §4 的 JSONL 喂回去当桥：

```moonbit
pub fn Bridge::replay(lines : Array[ReplayLine]) -> (Bridge, ReplayState)
pub fn Bridge::replay_text(text : String) -> (Bridge, ReplayState)
```

匹配策略与失败语义（先定死，避免实现时随手放宽）：

1. **按序匹配**，不按 op 建索引：桥调用是有因果顺序的，乱序回放等于假装没这回事。
2. 每次调用校验 `op` 与 `args`；不一致立刻返回 `E_REPLAY_MISS(-99)` 并把
   "期望 op=X args=... 实际 op=Y args=..." 写进 `last_error`。
3. 回放**不允许**静默兜底（不许"找不到就给个空树"）：miss 必须是红色失败，
   否则回放会变成一台制造假绿绿的机器。
4. 脚本用尽后，若还有调用 → 也是 `E_REPLAY_MISS`，并且报告里要写"脚本覆盖不足"，
   提示补录。
5. **只记首次 miss**。这条是实测踩出来的：`tree` 回放失败后 `tree_json` 会去读
   `last_error`，第二次 miss 若覆盖第一次，报告里就只剩"期望 op=tree，实际 op=last_error"，
   真实原因（参数不符）被盖掉。

回放的用途有三，按价值排序：

- **回归**：改 `explore` 的收敛算法后，用同一份录制重跑，wire 必须逐字节一致；
- **性能剖析**：桥耗时全部归零，剩下的 `elapsed_ms` 就是纯逻辑开销；
- **故障复现**：现场录到的"某次 bind 失败"，可以回放成固定用例。

## 6. 分层与门禁

允许直接引 `gp_*` / `gpw_*` 的文件只有四个：`core/uia.mbt`（extern 声明）、
`core/bridge.mbt`（真桥转发）、`core/replay.mbt`（录制/回放包装）、`core/wait.mbt`
（`WaitClock::real()` 是唯一睡眠/取时刻出口）。这条纪律已经脚本化成第 7 门禁：

```powershell
scripts\check-bridge.ps1        # GATE_PASS bridge: 21 file(s) scanned, no bypass
```

实现细节：先剥掉字符串字面量再匹配"符号 + 括号"。因为错误串里会写 `"gp_tree"`、
测试里会断言 `e.contains("gp_tree")`，纯按符号名匹配会误报 29 处。故意在 `cli/main.mbt`
插一行 `gpw_ticks()` 后门禁报 FAIL 并指出行号，说明它抓的是真调用而不是提及。

`sleep` 纪律不变：`gpw_sleep` 只在 `core/wait.mbt` 的 `WaitClock::real()` 里出现，
`check-sleep.ps1` 继续守着。

覆盖率阈值从 25 提到 **55**（实测 61.1%）。低于 55 说明新代码没接缝就合进去了。

## 7. 覆盖率账（实测）

```
core\session.mbt   88/126      core\explore.mbt   48/55     core\replay.mbt  149/248
core\fake.mbt      71/89       core\model.mbt     74/78     core\snapshot.mbt 75/107
core\uia.mbt       24/54       shared\dto.mbt     55/59     core\bridge.mbt   0/24
core\locator.mbt   全绿        cli\main.mbt        0/192
Total: 745/1220 = 61.1%
```

`bridge.mbt` 的 0/24 是**故意的**：那 24 行全是真桥闭包体，执行就等于碰 COM，
只能由 `p0-accept` / `compare-models` 这类端到端门禁覆盖。不为凑数字去调真桥。

## 8. 分阶段计划

| 阶段 | 内容 | 验收标准 |
| --- | --- | --- |
| R1 已完成 | `Bridge` 缝 + `Session::open_with` + 17 操作真桥 | p0 11/11 不变；session 9 条假桥测试全绿 |
| R2 已完成 | 假桥 + 假时钟 + 录制（JSONL）+ CLI `record` 参数 | 真实运行产出 12 行合法 JSONL |
| R3 已完成 | `Bridge::replay` + miss 语义 | 录制→回放等价；两遍 wire 逐字节相同；op/参数/用尽三类 miss 各自变红 |
| R3.1 已完成 | `cli replay <record> <out>` 驱动 + `replay-accept.ps1` | 12/12 行消费、`REPLAY_OK`、回放 wire 与真实运行逐字节相同（2904 字节） |
| R4 已完成 | 定位链回退（`LocatorChain::resolve` 本来就经 `Session::locate`，无需新缝，只缺测试） | `locator.mbt` 全绿；顺序断言 3 条 |
| R5 已完成 | 第 7 门禁 `check-bridge.ps1` + 阈值 55 固化 | 故意违规被抓住并报行号；`release-ready` 8→9 门禁 |

## 9. 已知限制（不粉饰）

1. `Bridge::real()` 的闭包体永远是 0 覆盖，这是设计选择，不是遗漏。
2. 假桥不模拟 UIA 的**语义错误**（比如"控件被禁用时 Invoke 会抛 ElementNotEnabled"），
   只模拟返回码。这类语义要等真实录制里出现过，才值得编码进脚本。
3. 录制目前只覆盖 `Session` 层，不含 `p0check.rs` 的直连调用；后者仍是端到端门禁的领地。
4. `cli/main.mbt` 仍是 0 覆盖：它的价值主要在"参数解析 + 打印格式"，优先级低于 R3/R4。
5. 回放的驱动必须"按录制喂输入"：`cli replay` 先 `peek_op`/`peek_args`，把录制里的
   launch/bind 参数原样传回会话。想省这一步就只能给 launch/bind 开"只校验 op"的白名单，
   那等于给严格性开口子，不做。
