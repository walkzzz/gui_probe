# gui-probe Sprint 计划

节奏：1 周 = 1 Sprint，每周五出可运行的增量并留一份验收记录。

## Sprint 0（已完成，2026-12-02）

目标：把"能不能用"这件事一次性证伪。结论：可用。

| # | 任务 | 结果 |
| --- | --- | --- |
| 1 | 实测记事本 SUT（进程、窗口类名、标题、输入面） | 6 条事实入档，见 README 与 `tests/samples/notepad_screens.md` |
| 2 | Rust UIA 桥最小集 | `native/uia_bridge`，17 个 C ABI 导出，STA 专用线程 + 句柄代数 |
| 3 | P0 验收程序 | `p0check.exe` **11/11** |
| 4 | MoonBit 门面 | `shared` + `core`（含 `uia_stub.c`）+ `cli doctor` **9/9** |
| 5 | 工程骨架 | 包结构、构建脚本、基线文件、README/.gitignore |
| 6 | 设计文档同步 | 两份 v1.1 已按实测修订 |

验收命令：

```powershell
scripts\p0-accept.ps1     # 11/11
scripts\moon-build.ps1
scripts\doctor.ps1        # 9/9
```

Sprint 0 遗留（明确进 Sprint 1）：

- `gp_set_value` 只有 Value pattern 一条路，没有"键盘输入"回退。
- 没有等待策略：`bind` 之后靠 600ms 硬等，未收敛到 `wait.mbt`。
- doctor 里"文本区"定位写死了 `document`/`edit` 两条链，没有走 `LocatorChain` 的完整优先级。
- 覆盖率、快照归一化、diff 都还没有代码。

## Sprint 1（第 1 周）：门面加固 + 探索器 MVP

目标：一次探索能产出**可比对**的稳定模型，并且所有等待都有出处。

| 日 | 任务 | 产出 / DoD |
| --- | --- | --- |
| D1 | `core/wait.mbt`：`wait_until(pred, timeout, interval)`；`settle()` 用"标题+节点数+焦点"三条件稳定判定 | 全仓除 `wait.mbt` 外无裸 `Thread::sleep`；lint 脚本能查出来 |
| D2 | `gp_set_value` 回退链：Value → 键盘输入（`SendInput`）；两条路都失败才返回 `E_PATTERN` | 记事本 `Document` 走 Value；模拟一个只吃键盘的控件验证回退生效 |
| D3 | `core/explore.mbt`：BFS + `auto_id` 去重 + `hide_offscreen` + `max_nodes` 截断显式上报 | 记事本一次探索节点数稳定（同版本连续两次运行，差值 0） |
| D4 | 节点分类器：`可点 / 可编辑 / 可选中 / 可展开 / 容器 / 弱（无 auto_id 的 Text）` | 36 节点全部有分类，弱节点有 `weak` 标记 |
| D5 | 模型序列化：`ModelNode` → 归一化 JSON（键排序、去 stats、ref 重编号） | 两次采集归一化后逐字节一致（diff 为空） |
| D6 | `scripts/compare-models.ps1`：跑两次探索并比对 | 脚本退出码 0/1 可判 |
| D7 | 收尾：README 补"探索器用法"，Sprint 1 验收记录 | 一页记录：命令、输出、差异结论 |

Sprint 1 DoD：

1. `moon check --target native` 零错误；`cargo build` 零错误。
2. `scripts/doctor.ps1` 仍 9/9。
3. 连续两次探索的归一化模型 diff 为空。
4. 全仓 `grep sleep` 只命中 `core/wait.mbt`。

### Sprint 1 进度（2026-12-02 实测）

| 日 | 状态 | 实证 |
| --- | --- | --- |
| D1 | 完成 | `core/wait.mbt` 落地：`now_ms/sleep_ms/wait_until/settle/wait_note`；`uia_stub.c` 的 `gpw_sleep/gpw_ticks` 是唯一睡眠出口；`explore` 实测 `stable in 234ms / 2 polls` |
| D2 | 完成（回退未单独验证） | `native/uia_bridge/src/input.rs`：Value 失败→`set_focus`+`{CTRL}a`+`{DEL}`+`send_text`；记事本仍走 Value 路径，键盘路径尚无用例触发 |
| D3 | 完成 | `core/explore.mbt`：撞 `max_nodes` 时**降深度重采**而不是截断树（实测 `explore ... 20` → `depth=2 nodes=14 capped=true`）；正常路径 `depth=6 nodes=45 capped=false` |
| D4 | 完成 | `role_of` 五类角色 + `weak_count`；实测记事本 `interactive=22 weak=14`（14 个可交互目标没有 auto_id，是用例稳定性的主要风险） |
| D5 | 完成（文本 wire，不是 JSON） | `model_wire`：DFS 前序 + `e0..en` 重编号 + 固定字段序；一次 explore 输出 2920 字节 |
| D6 | 完成 | `scripts/compare-models.ps1` 实测 `MODEL_STABLE 46 nodes`，退出码 0 |
| D7 | 完成 | README/`docs/DATASTORE.md` 已补探索器、成果库与门禁用法 |

额外落地（原计划外）：

1. **单测与门禁**：51 条 MoonBit 白盒测试全绿；`scripts/` 下 8 个默认门禁（deny-warn / version / sleep / md-links / bridge / tests / coverage / **replay**）经 `release-ready` 一票通过；`-WithE2E` 再追加 p0-accept / compare-models，实测 `RELEASE_READY: YES`。
2. **版本单一真源**：`moon.mod` → `shared/version.mbt`（生成物，禁止手改）→ `CHANGELOG.md` 的 `[版本]`，由 `sync-version.ps1 -Check` 三方对齐校验。
3. **成果库**：`scripts/store_artifacts.py` 等把报告/模型/门禁/日志写进 `data/gui_probe.db`，并注册为 DBX 连接 `gui-probe store`，DBX MCP 查询实测可用；`release-ready` 每次自动把覆盖率/报告/wire 一起入库。
4. **桥接缝**（0.1.2–0.1.4）：`core/bridge.mbt` 17 操作 + `core/fake.mbt` 假桥/假时钟 + `core/replay.mbt` 录制与回放，覆盖率 27.4% → 61.1%，阈值 55；第 7 门禁 `check-bridge.ps1` 守住「不许绕过缝」；`replay-accept` 要求回放 wire 与真实运行逐字节相同。设计见 `docs/FAKE_BRIDGE.md`。
5. **远程 CI/CD**（0.1.6–0.1.7）：`ci` 在 windows-latest 上跑静态门禁 + 单测 + 覆盖率（`-SkipReplay -NoStore`，桌面项留在真机），首次失败定位到 `cli/moon.pkg` 写死本机盘符导致 `LNK1181`，改为构建时生成后 **CI #2 通过（2m01s）**；`release` 在 tag 上自动发版（v0.1.6 / v0.1.7 两次成功）；`pages` 代码已就绪，卡在仓库未启用 Pages（`Resource not accessible by integration`），需在 Settings 把 Source 选为 GitHub Actions。
6. **质量看板与页面测试**（0.1.8–0.1.10）：`build_site.py` 读快照渲染看板并部署到 Pages
   （<https://walkzzz.github.io/gui_probe/> 已 200）；`tests/site/` 用 Playwright 逐项对快照，
   8 条结构用例 + 1 条线上用例，期望值全部来自 `data/store-snapshot.json`，本机 / Linux / CI 三处通过；
   建站必须早于 webServer 启动（Playwright 先等 webServer、后跑 globalSetup，顺序反了在干净 checkout 上必 404）；
   `site` 升为默认第 9 门禁（`-SkipSite` 显式跳过），`ci` 与 `site` / `pages.live` 分工不重复下载 chromium；
   Pages 切换 Source 后不会自动部署，需再 push 一次触发（`ab402d3` 空提交即此用）。

覆盖率基线（`moon test --enable-coverage --target native --no-parallelize` 之后 `moon coverage report -f summary`）：

```
core\session.mbt: 88/126   core\explore.mbt: 48/55    core\replay.mbt: 207/256
core\fake.mbt: 81/89      core\model.mbt: 74/78      core\snapshot.mbt: 75/107
core\uia.mbt: 24/57       shared\dto.mbt: 55/59       core\bridge.mbt: 0/24
core\locator.mbt: 全绿    cli\main.mbt: 0/269
Total: 745/1220 = 61.1%
```

阈值 55：`bridge.mbt` 的 0/24 是真桥闭包（执行即碰 COM，只能靠端到端门禁）；
`cli` 仍是 0（参数解析/打印，优先级低，靠端到端与回放验收兜住）；回放 CLI 驱动已在 0.1.4 落地并有 `replay` 门禁。

## Sprint 2（第 2–3 周）：用例内核 + 快照差异

目标：`case run` 能跑 3 个真实用例，动作前后有稳定 diff。

| 任务 | DoD |
| --- | --- |
| 用例格式定稿（MoonBit 结构 + YAML 镜像，二选一为主、另一个只做导入） | 同一用例两种表述执行结果一致 |
| `assert` 集：存在/属性相等/文本匹配/无变化/窗口标题 | 5 类各有用例覆盖 |
| `act_and_diff`：动作 + 等稳 + 采集 + diff 在**同一进程内**完成 | 单次调用返回 `{before, after, diff}`，不产生中间全树传输 |
| `Observe` 8 值枚举 + `uncertain` | 超时场景标记 `uncertain`，且不会重放动作 |
| CLI：`case run <file> --report json` | 3 个用例一条命令跑完，报告含每步耗时与快照 hash |

### Sprint 2 进度（2026-12-02 实测）

| 任务 | 状态 | 实证 |
| --- | --- | --- |
| 快照 diff（身份键） | 完成 | `core/diff.mbt`：以 `control_type + auto/name + 兄弟序号` 的路径做身份键，同级插入不牵连；8 条单测，单测总数 51→57 |
| 用例格式定稿 | 完成 | 主格式定为**文本 DSL**（一行一动作，`key=value` + 双引号字符串），解析器 `core/case.mbt`；12 条解析/断言单测，错误带行号 |
| assert 集 / `act_and_diff` / `case run` | 完成（首版） | 断言 5 类：exists / absent / attr / text / value（ValuePattern）+ same（步内 diff 为空）；`core/case_run.mbt` 同一进程内完成"采快照→动作→等稳→再采→diff"；CLI `case` 真跑 `cases/notepad_type.txt` 2/2 PASS |
| 归一化 + `uncertain` | 完成 | `normalize_name` 折叠"前导 `*` / 第 N 行第 N 列 / 时间串"；根身份键改按 class，编辑后 diff 由 +36/-37 收到 +2/-2；等稳超时标 `UNCERTAIN`，`ok()` 判否且不重放 |
| `case` 门禁 | 完成（可选） | `scripts\case-accept.ps1`：正向 2/2 PASS + 反例必须 FAIL；`release-ready -WithCase` 接入，默认不跑（需真桌面） |

Sprint 2 风险：

- diff 的"稳定"是相对的：归一化目前只覆盖三类已知抖动（前导 `*`、行/列、时间串），
  新增抖动形态必须补进 `normalize_name` 并用单测钉住，否则会以 changed 噪声出现。
- 键盘输入回退在 STA 线程里容易被输入队列串扰，需要独立线程 + `SendInput` 并校验焦点。

## Sprint 3（第 4 周）：生成器 + 覆盖率门禁（P5）

目标：从一次真实快照生成**可执行**的用例骨架，并把"生成→跑通"变成门禁。

| 任务 | DoD | 状态 |
| --- | --- | --- |
| `core/gen.mbt`：按角色生成骨架 | `Editable` 文本面生成 `set`+`value`+`attr`，`Clickable` 只 `exists`；易变节点跳过 | 完成 |
| 定位器退化 | 有 `auto` 用 `auto`；否则 `ct`+`name`；名字含引号不产生歧义 | 完成 |
| 生成器自检 | 生成文本必须能被 `parse_case` 读回 | 完成 |
| 覆盖率 | 快照内可交互覆盖率（易变节点不计入分母） | 完成（真机 17/17 = 100%） |
| 门禁 | `gen-accept`：`coverage=100%` + 骨架作为用例跑通（`failed=0 uncertain=0`） | 完成（17 步全过） |
| 标注基线覆盖率（P5 DoD） | 按 `tests/samples/notepad_screens.md` 分母 ≥80% | 完成：22/22 命中（100%），`-WithCover` 卡 80% |

Sprint 3 风险：

- 生成的是骨架：只覆盖"存在 + 文本面读写"，不生成点击/菜单/快捷键等有副作用的动作；
- 快照没出现的节点（懒加载、弹窗）不会进骨架，覆盖率只能代表"这次采到的界面"；
- `wait` 语义已修正为"至少等 N，再等稳（上限 N+800）"，否则 50ms 短等待会稳定失败。

## Sprint 4（第 5 周）：桌面端（P6）

目标：一个能在浏览器里点开记事本、采集、看 diff 的面板，后端有鉴权与审计。

| 任务 | DoD | 状态 |
| --- | --- | --- |
| 单步 `cli desk-*` | launch 打 pid；snap 落 raw+model；diff 用 core/diff；set 写文本 | 完成 |
| Node 瘦后端 | 127.0.0.1 监听；Token + Origin 校验；审计 JSONL；页面注入 token | 完成 |
| 静态面板 | 窗口树 / 采集 / 写入 / 对比；状态条给结论；diff 着色 | 完成 |
| 验收 | HTTP：401/403/400/launch/capture/diff/audit；UI：Playwright 真点五步 | 完成（1 passed，5.9s） |
| 打包成应用 | 安装包 / 独立窗口 | 未开始（P10） |

Sprint 4 风险：

- 面板是浏览器页，不是原生窗口；P6 的 DoD 只要求"能在面板里点开"，打包留给 P10；
- 后端边界只到"本地面板"级别：同用户的本机进程仍可读 token，OS 级隔离不在本期；
- 一次调用一个进程，采集延迟约 300–600ms，交互上够用但不适合高频轮询。

## Sprint 5（第 6 周）：MCP + 多形态一致（P7/P9）

目标：MCP 客户端能跑完一轮"采集→定位→动作→diff"，且与 CLI/桌面给出同一结果。

| 任务 | DoD | 状态 |
| --- | --- | --- |
| MCP stdio 服务 | initialize / tools/list / tools/call；stdout 只写协议 | 完成 |
| Tools | launch / capture / locate / click / act_and_diff / version | 完成（6 个） |
| 安全边界 | 不接受任意 exe 路径；不做坐标点击；30s 超时 | 完成 |
| 冒烟 | `mcp/smoke.mjs` 完整一轮，末行 `MCP_SMOKE_PASS` | 完成 |
| P9 归一化 | 三形态同场景 diff 三元组一致 | 完成（`+2/-3/~2`） |
| Streamable HTTP | 复用桌面后端的 Token/Origin/审计 | 完成（POST 回 JSON；不推送 SSE、不收 batch） |

Sprint 5 风险：

- MCP over stdio 的 message framing 各客户端有差异；当前按"一行一条 JSON"实现，接别人客户端前先在 smoke 里验；
- HTTP 传输没实现服务端推送与 batch，客户端若依赖 SSE 长连接会连不上；
- `uia_act_and_diff` 的动作只有写文本与点 automation_id，不含坐标点击与拖拽，别拿它当通用 RPA；
- 三形态一致只覆盖一个场景，扩大场景集之前不能宣称"全量一致"。

## Sprint 6（第 8 周）：加固与发布（P8/P10）

目标：把"跑得久"变成可量的数，而不是一句"应该没问题"。

| 任务 | DoD | 状态 |
| --- | --- | --- |
| 长时稳定性采样 | 常驻后端 RSS 增长 < 5%、句柄不累积 | 完成短档：40 循环 0.2%、句柄 -2 |
| 8 小时实跑 | `soak.ps1 -Cycles 8000` 跑一夜 | 未执行 |
| 危险控件状态感知 | 脏文档关窗弹保存框时不误判 | 未开始 |
| GPU/DPI 缩放 | 不同缩放比下采集结果一致 | 未开始 |
| 发布准备（P10） | 新机器三条命令跑通 doctor | 未开始 |
| 第二个应用（P11） | 画图能走完采集/定位/点击/diff | 完成：42 节点、`image` 唯一、`+2/-0/~0`，MCP 同过 |
| 框架衔接（P12） | pytest/Robot 能直接跑；探针×截图一致；计划可推理；零残留 | 完成：pytest 14/1 skip、Robot 12/2 skip、0 failed；`in_window==nodes`；门禁 `-WithIntegrations` |

Sprint 6 风险：

- soak 量的是 Node 后端，不覆盖 MCP 常驻服务；别把"后端没涨"当成"全平台没涨"；
- 8 小时档依赖机器不休眠，跑之前要关掉自动睡眠。
- Sprint 6：MCP + 多形态一致（P7/P9）
- Sprint 7：加固与发布（P8/P10）

## 每 Sprint 固定动作

1. 周一开：确认 DoD、列出本周唯一"必须证伪"的假设。
2. 周三中检：跑一次全链路，记录失败点，不修就写进风险。
3. 周五收：`scripts\p0-accept.ps1` + `scripts\doctor.ps1` + 本周新增验收，结果贴进 Sprint 记录。
4. 收尾清进程族：`Get-Process notepad | Stop-Process -Force`。
