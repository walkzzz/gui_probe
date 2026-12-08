# gui-probe

[![ci](https://github.com/walkzzz/gui_probe/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/walkzzz/gui_probe/actions/workflows/ci.yml)
[![pages](https://github.com/walkzzz/gui_probe/actions/workflows/pages.yml/badge.svg?branch=master)](https://walkzzz.github.io/gui_probe/)
[![release](https://github.com/walkzzz/gui_probe/actions/workflows/release.yml/badge.svg)](https://github.com/walkzzz/gui_probe/releases)

Windows GUI 自动化测试平台。**MoonBit 负责编排与门面，Rust 负责 UIA**，两者之间只有一层平铺的 C ABI。

当前阶段：P0 已跑通（骨架 + 桥 + 记事本闭环），P1 门面初版可用。记事本是唯一的基准 SUT。

## 已验证的事实（2026-12-02，本机实测）

| 项 | 结果 |
| --- | --- |
| Rust 桥 P0 验收 | `p0check.exe` **11/11 通过**，报告见 `tests/golden/p0-report.json` |
| MoonBit 全链路 | `cli.exe doctor` **9/9 通过**（COM → 启动 → 绑定 → 采集 → 定位 → 写值 → 关闭 → 句柄归零） |
| 记事本窗口 | 类名 `Notepad`，标题 `无标题 - Notepad`，深 6 层可采到 **36** 个节点 |
| 文本输入面 | `control_type=Document`、`class_name=RichEditD2DPT`，带 `Value` pattern —— **不是经典 Edit** |
| 写值 | `gp_set_value` 直接生效，标题随即变为 `*<内容> - Notepad`（`*` 是脏标记） |
| 进程 | 一次启动出两个进程，有窗口的 owner pid ≠ 启动返回的 launcher pid，必须分两步 `launch` / `bind` |
| 草稿恢复 | WinUI3 记事本会恢复上次未保存的标签页，标题可能一开局就是脏的 —— 断言不要依赖"空文档" |

## 目录

```
gui-probe/
├── moon.mod              MoonBit 模块根（preferred_target = native）
├── shared/               纯数据契约：SessionConfig / ExploreConfig / Locator / Prop / Rect
├── core/                 UIA 门面：extern 声明 + uia_stub.c + Session / Snapshot / LocatorChain
│                         + bridge.mbt（可注入缝）/ fake.mbt（假桥+假时钟）/ replay.mbt（录制）
├── cli/                  moon 原生可执行包（doctor、tree、explore、version）
├── mcp/                  MCP 服务器（stdio + HTTP），P7
├── desktop/              桌面面板（Node 瘦后端 + 静态页），P6
├── native/uia_bridge/    Rust UIA 桥（C ABI 导出 + p0check 验收程序）
├── scripts/              构建与验收脚本 + 门禁 + 成果入库
├── tests/                samples（标注基线）、golden（验收产物）、fixtures、lint
├── docs/                 ROADMAP、SPRINT、DATASTORE、FAKE_BRIDGE（桥接缝设计）、DIFF（快照差异）、CASE（用例格式）、GEN（用例生成器）、COVER（标注基线覆盖率）、DESKTOP（桌面面板）、MCP（两种传输）、FORMS（三形态一致）、SOAK（长时稳定性）、APPS（多应用支持）、INPUT-BACKENDS（输入注入与像素判定的库选型调查）、TEST-STACK（pytest/Robot 测试栈）、TARGETS（目标档案：换产品只加 JSON）、REA-STUDY（向 REA 学的四条工程规约）、plans/cad-pages（CAD 页面测试点）
└── draft/                临时产物（不入库）
```

## 构建

MoonBit 的原生后端在 Windows 上要求 MSVC 工具链（`cl.exe` + Windows SDK），而 `cl` 通常不在 PATH 里。所以构建必须先进 vcvars 环境，这一步由脚本包好：

```powershell
# Rust 桥 + MoonBit CLI 一起构建，并把 DLL 放到 exe 旁边
scripts\moon-build.ps1

# 只跑 Rust 侧 P0 验收
scripts\p0-accept.ps1

# 跑 MoonBit 侧全链路自检
scripts\doctor.ps1
```

手工构建的等价命令：

```powershell
cargo build --manifest-path native\uia_bridge\Cargo.toml
cmd /c "call ""C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat"" >nul && moon build --target native"
Copy-Item native\uia_bridge\target\debug\uia_bridge.dll _build\native\debug\build\cli\ -Force
```

链接 `uia_bridge.dll` 靠 `cli/moon.pkg` 里的 `cc-link-flags`：

```
options(
  link: {
    "native": {
      "cc-link-flags": "/LIBPATH:C:/forGUI/gui-probe/native/uia_bridge/target/debug uia_bridge.dll.lib",
    },
  },
)
```

注意路径用正斜杠（`moon.pkg` 的字符串里反斜杠会被当转义）。

## FFI 约定

- 桥导出平铺 C 函数，返回字符串一律 `*mut c_char`，读完必须 `gp_free_string`。
- **入参**只读不释放（Rust 侧不 free），因此 MoonBit 传 `Bytes` 时由 `core/uia_stub.c` 复制成 C 串并在调用后释放副本；**出参**由 stub 拷进 `moonbit_make_bytes` 后立刻归还 Rust 侧内存。上层永远只拿到受 GC 管理的 `Bytes`。
- 句柄是 `i32`：低 20 位槽下标 + 高 11 位 generation，两者必须同时匹配，否则 `E_STALE`。
- `gp_tree` 的节点只带**模型 id**（`e0/e1/...`），不带活句柄；要动作时用 `gp_find` 拿真句柄，避免一次采集往句柄表塞几千个槽。

## 踩过的坑（写代码前先看一眼）

1. MoonBit **不支持 `/* */` 块注释**，只能用 `//`。
2. 跨包构造枚举需要 `pub(all) enum`，否则报 `Cannot create values of the read-only type`。
3. `Int` 与 `Int32` 在本工具链里是同一层类型，**没有 `to_int32()`**；需要显式转换时写 `Int32(x)`。
4. 包名 `Ref` 会和内置 `Ref[T]` 撞车，句柄类型定名 `ElemRef`。
5. MoonBit 原生包必须是 `pkgtype(kind: "executable")` 才能写 `fn main`。
6. `extern "C" fn` 的 `Bytes` 参数要加 `#borrow(...)`，否则报 `unannotated_ffi`。
7. `@utf8.decode` 带 raise，包一层 `catch` 才算干净。
8. `String::substring`/`str[:i].to_string()` 在 `--deny-warn` 下都是 deprecated；切片转 String 要 `.to_owned()`。
9. 泛型函数语法是 `fn[T] name(...)`，`fn name[T](...)` 直接解析失败；`not(x)` 也 deprecated，用 `!x`。
10. 跨包字段访问可以，但**警告是按包算的**：`shared` 里定义的 `Rect` 只在 `core` 构造，`shared` 仍报 `unused struct`。解法是把构造放进 `shared` 自己（`Rect::new`）。
11. 改过源码后直接跑 `--enable-coverage`，会撞 `counter length mismatch ... remove stale coverage outputs`。门禁里已内置 `moon coverage clean`；手工跑记得先 clean。
12. `match` 分支体要多条语句时**必须加花括号**，`=> let x = ...` 会报 `Parse error, unexpected token let`。
13. 测试文件名 `*_test.mbt` 会被当**黑盒测试**（只能引用 `@pkg.X`），要写白盒裸名必须用 `*_wbtest.mbt`。
14. 库包别在 `moon.pkg` 里配 `link`：`moon build` 会尝试给库包链一个 `core.exe`，没有 `main` 就 `LNK2019`；测试 exe 自持链接靠 `uia_stub.c` 里的 `/alternatename` 兜底（别名函数**不能 static**）。

## 探索器用法

```powershell
# 收敛后采集，输出可比对模型 + 截图，并打印节点/角色统计
_build\native\debug\build\cli\cli.exe explore draft\_p1\explore.txt

# 收窄节点上限：撞上限会自动降深度重采，并打印 capped/weak
_build\native\debug\build\cli\cli.exe explore draft\_p1\narrow.txt 20
```

输出形如：

```
nodes=45 truncated=false depth=6 capped=false weak=14
settle: stable in 234ms / 2 polls elapsed=343ms
interactive=22
  role click: 21 ...
```

`max_nodes=20` 时降深度（不截断树，保证覆盖率分母自洽）：

```
nodes=14 truncated=false depth=2 capped=true weak=4
```

- `depth` 是实际用的采集深度，`capped` 表示撞到 `max_nodes` 后降过深度。
- `weak` 是可交互但**没有 automation_id** 的目标数：记事本常态 14 个，这是用例定位稳定性的主要风险面，落用例前先看这个数。

模型 wire 是文本、每行一个节点（`e0|role|type|name|class|auto|l,t,r,b`），DFS 前序重编号，所以两次运行可直接 `diff`。等待全部走 `core/wait.mbt`（`wait_until`/`settle`），`uia_stub.c` 的 `gpw_sleep` 是唯一睡眠出口。

## 上手（先读这个）

```powershell
scripts\preflight.ps1                  # 环境体检：工具链 / 桌面会话 / 端口 / 残留 / 资产
scripts\moon-build.ps1                 # 构建
scripts\test-affected.ps1              # 按改动给出该跑哪一段（加 -Run 执行）
```

完整操作流程、红灯含义与故障速查见 [docs/OPERATIONS.md](docs/OPERATIONS.md)；
质量口径（四层模型、状态向量、缺陷分桶与严重度）见 [docs/QUALITY-CONTROL.md](docs/QUALITY-CONTROL.md)；
**每个指标能改变哪次动作**见 [docs/CONTROL-CARD.md](docs/CONTROL-CARD.md)（`status=loop` 的项由 `check-control-card.ps1` 回源码校验，写空话会被门禁拦）。

## 门禁与发版

迭代固定顺序：改代码 → `check-deny-warn` → `check-bridge` → `check-tests` → `check-coverage` → 端到端。最终由 `release-ready` 一票通过：

```powershell
scripts\release-ready.ps1              # 10 个门禁：deny-warn / version / sleep / md-links / control-card / bridge / tests / coverage / site / replay
scripts\release-ready.ps1 -WithE2E     # 再加 p0-accept + compare-models
scripts\release-ready.ps1 -WithCase    # 再加 case-accept：正向用例必须全过 + 反例必须红
scripts\release-ready.ps1 -WithGen     # 再加 gen-accept：生成的骨架必须可解析且能跑通
scripts\release-ready.ps1 -WithCover   # 再加 cover-accept：标注基线覆盖率 ≥80%
scripts\release-ready.ps1 -WithDesktop # 再加 desktop-accept：面板 UI 真点 + 后端鉴权/审计
scripts\release-ready.ps1 -WithMcp     # 再加 mcp-accept：stdio 一轮（采集→定位→动作→diff）
scripts\release-ready.ps1 -WithMcpHttp # 再加 mcp-http-accept：HTTP 一轮 + 鉴权/Origin/session 反向
scripts\release-ready.ps1 -WithSoak    # 再加 soak：后端 12 循环的 RSS/句柄采样
scripts\release-ready.ps1 -WithPaint   # 再加 paint-accept：画图采集/定位/点击/diff + MCP 一轮
scripts\release-ready.ps1 -WithForms   # 再加 compare-forms：CLI/桌面/MCP 三形态一致
scripts\release-ready.ps1 -WithIntegrations # 再加 integrations-accept：pytest/Robot + 截图交叉校验 + 计划生成
scripts\release-ready.ps1 -SkipCoverage
scripts\release-ready.ps1 -SkipSite             # 跳过页面测试（没有 node 的机器）
scripts\release-ready.ps1 -SkipReplay -SkipSite -NoStore   # 无桌面/无浏览器的 CI 用：跳过回放、页面测试与入库
```

铁律：

1. **跑覆盖率时不能并行跑任何其他 moon 命令**，否则覆盖率数据被冲掉或报 `LNK1104`。
2. 版本真值只有 `moon.mod`；`shared/version.mbt` 是生成物，用 `scripts/sync-version.ps1` 重建，`-Check` 会校验它和 `CHANGELOG.md` 里的 `[版本]` 一致。
3. 所有等待只走 `core/wait.mbt`；`check-sleep.ps1` 会发现裸 sleep。
4. 每个门禁结论都会自动写进成果库（stage=`release-ready`），退化能回溯；跑完还会刷新
   `data/store-snapshot.json`（db 的元数据快照，随仓库入库，db 本身不入库）。
5. 桥符号（`gp_*`/`gpw_*`）只许出现在 `core/uia.mbt`、`core/bridge.mbt`、`core/replay.mbt`、`core/wait.mbt`；`check-bridge.ps1` 抓的是「符号 + 括号」的真调用，错误串里的 `gp_tree` 引用不算（否则误报 29 处）。
6. `tests/golden/p0-report.json` 是**当次运行的证据**，里面带 pid / rss / 字节数这类易变字段，所以每次跑完都会 diff；判断回归看 `passed/total` 和条目名，不要拿整篇 JSON 当基准比对。

## 远程 CI/CD 与 Pages

三个工作流，各管一件事，互相不替代：

| 工作流 | 触发 | 跑什么 | 不跑什么 |
|---|---|---|---|
| `.github/workflows/ci.yml` | push master / PR / 手动 | windows-latest：装 MoonBit + MSVC + Rust → 构建桥与 CLI → `release-ready -SkipReplay -SkipSite -NoStore`（静态门禁 + 单测 + 覆盖率），上传 `coverage.txt` | `p0-accept` / `compare-models` / `replay`：都要真开记事本，托管 runner 没有交互桌面；`site` 由 `site.yml` 单独跑，不重复下载 chromium |
| `.github/workflows/pages.yml` | push master / 手动 | ubuntu：`build_site.py` 读快照渲染看板 → 发 Pages；部署完成后由 `live` job 用 Playwright 回读线上页，核对版本 / 最新状态 / 门禁计数 / 最新 run | 构建阶段不读 db；回读只验"部署是否等于仓库这一版"，结构测试由 site.yml 负责 |
| `.github/workflows/release.yml` | push tag `v*.*.*` | 从 CHANGELOG 抽该版本段落当 Release 正文，附 `data/store-snapshot.json` | 不重复跑测试（CI 已在 master 验过） |

质量看板：<https://walkzzz.github.io/gui_probe/>（门禁矩阵 + 最近运行 + 证据清单）。

**Pages 必须先手工启用一次**：Settings → Pages → Build and deployment → Source 选
**GitHub Actions**。`configure-pages` 用 `GITHUB_TOKEN` 建站点会被拒
（`Resource not accessible by integration`，建 Pages site 需要仓库 admin，token 拿不到），
所以工作流里虽然有 `enablement: true`，仍然过不去这一步；启用后再点 Re-run 即可。
命令行的等价操作（需要先 `gh auth login`）：

```powershell
gh api -X POST repos/walkzzz/gui_probe/pages -f build_type=workflow
```

本地预览看板（不需要网络）：

```powershell
python scripts\build_site.py          # -> site/index.html
start site\index.html
```

CI 与本机的差别只在"桌面项"：CI 用 `-SkipReplay` 明确跳过，并在输出里留一行
`(replay skipped by -SkipReplay...)`，不假装跑过。

## 看板页面的 Playwright 测试

看板不是"生成完看一眼"就行的静态页：它是质量证据的展示层，错了会误导人。所以用 Playwright 逐项比对，
期望值全部来自 `data/store-snapshot.json`，页面与快照不一致即失败。

```powershell
cd tests\site
npm ci                                # 首次
npx playwright install chromium       # 首次（本机已有缓存的会跳过）
npm test                              # 8 条用例，约 4 秒
```

- `serve.mjs` 先跑 `scripts/build_site.py` 重建页面、再起静态服务（`python -m http.server`，
  Windows 用 `python`，CI 用 `python3`）。构建放在服务启动之前，是因为 Playwright 先等 webServer
  就绪、后跑 globalSetup —— 反过来写在干净 checkout 上会先 404 到超时。
- 断言覆盖：标题/版本、4 个 KPI 数值、门禁矩阵的每一格（含老 run 独有门禁在最新列的 `·`）、
  运行记录行数与首行、证据清单、页脚 5 个链接的 href、390px 窄屏无横向滚动且 KPI 变 2 列。
- 全页截图落在 `tests/site/test-results/**/dashboard-full.png`；HTML 报告在
  `tests/site/playwright-report/index.html`。
- 线上检查：`SITE_URL=https://walkzzz.github.io/gui_probe/ npm test`，未设置则该条 skip。
- CI：`.github/workflows/site.yml`（ubuntu + chromium）跑整套结构测试；`pages.yml` 的 `live` job 在部署后回读线上页，
  核对版本、最近一次的状态与门禁计数。两处失败时都上传报告与截图。

## 桥接缝（可注入假桥 / 录制）

`Session` 的所有桥调用都过 `core/bridge.mbt` 的 `Bridge`（17 个操作）。生产走 `Bridge::real()`，
测试走 `Bridge::fake(trees)`，两者行为差异只来自注入的脚本：

```moonbit
let (b, st) = Bridge::fake([tree_v1, tree_v2, tree_v2])   // 前两棵不同 = 模拟抖动
let s = Session::open_with(b, cfg)
```

`FakeState` 记每次调用的 op 名，可以断言"未绑定时不许采集"这类纪律（`st.count("tree") == 0`）。
`TestClock` 换掉等待时钟后，`settle` 不真睡，"抖动 3 轮"是确定的 50ms / 2 polls。

录制（真实运行的桥轨迹，JSONL 一行一次调用）：

```powershell
cli.exe explore draft\_p1\explore_d.txt 400 draft\_p1\record_a.jsonl
# record 写入 draft\_p1\record_a.jsonl：OK（12 次调用）
```

回放：把录制喂回去当桥，严格按序匹配 `op`+`args`，不符立刻 `E_REPLAY_MISS(-99)`；
`tree` 失败后 `tree_json` 还会读 `last_error`，所以**只记首次 miss**，否则真实原因被盖掉。

```moonbit
let (rb, rst) = Bridge::replay_text(record_text)
```

回放也能自己跑（输入从录制里读，不猜）：

```powershell
cli.exe replay draft\_p1\record_a.jsonl draft\_p1\replay_a.txt
# replay 消费 12/12 行 / REPLAY_OK
# GATE_PASS replay: 12 recorded calls, wire identical (2904 bytes)
```

`scripts\replay-accept.ps1` 是这条链路的门禁：真实跑一次 explore（同时录制）→ 无记事本回放 →
要求两份 wire **逐字节相同**。这是"回放没走样"的唯一硬证据，单测里只能证到假桥等价。

格式、假桥纪律、回放匹配语义与 R1–R5 计划见 `docs/FAKE_BRIDGE.md`。
覆盖率因此从 27.4% 提到 **61.1%**（`core/session.mbt` 0→88/126、`core/explore.mbt` 0→48/55、
`core/replay.mbt` 149/248、`core/locator.mbt` 由 0 转全绿）。

## 成果库（DBX / SQLite）

跑出来的报告、模型、门禁结论、日志统一进 `data/gui_probe.db`：

```powershell
scripts\store-artifacts.ps1 -Stage p1 -Summary "explore 45 节点"
python scripts\query_store.py "SELECT stage, passed || '/' || total FROM runs"
```

该库已注册为 DBX 连接 `gui-probe store`，`.mcp.json` 指向 `~/.dbx/bin/dbx-mcp.exe`（0.4.146）。细节见 `docs/DATASTORE.md`。

## 下一步

见 `docs/ROADMAP.md`（P0–P10）与 `docs/SPRINT.md`（Sprint 0–2 的任务、DoD、Sprint 1 实时进度）。

