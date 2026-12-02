# 变更记录

版本真值只有一处：`moon.mod` 的 `version`。`shared/version.mbt` 由 `scripts/sync-version.ps1` 生成，禁止手改；本文件的 `[版本]` 标题由 `scripts/sync-version.ps1 -Check` 校验。

## [0.2.0] - 2026-12-02

桥接缝落地：逻辑可注入、轨迹可录制，覆盖率从 27.4% 提到 54.8%。

### 新增

- `core/bridge.mbt`：`Bridge` 17 操作调用面 + `Bridge::real()`；`Session::open_with` 接受注入，
  `Session::open` 行为与 0.1.0 逐字节等价。
- `core/fake.mbt`：脚本化假桥 `Bridge::fake(trees)` + `FakeState`（调用轨迹、失败注入方法）
  + `TestClock` 假时钟（`settle` 不再真睡）+ `fake_tree`/`fake_node` 树构造器。
- `core/replay.mbt`：录制桥 `Bridge::recording(inner)`，输出 JSONL（`op`/`args`/`ret`/`out`），
  文本转义、一行一次调用。
- `cli explore <out> [max_nodes] [record.jsonl]`：真实运行可同时落一份桥调用轨迹。
- 单测 20 → 37 条：session 9 条（绑定/采集/定位/属性/动作/释放 + 纪律断言）、
  explore 5 条（收敛/降深度/抖动/角色统计/错误）、replay 3 条（行为不变/合法 JSON/转义）。
- `docs/FAKE_BRIDGE.md`：缝的位置、假桥纪律、JSONL 格式、回放匹配语义、R1–R5 计划、已知限制。

### 变更

- `WaitOpts` 增加 `clock`（`WaitClock`），`wait_until`/`settle` 改走注入时钟；生产仍用 `WaitClock::real()`。
- 覆盖率阈值 25% → 50%（`check-coverage.ps1` / `release-ready.ps1`）。

### 已知限制

- `Bridge::real()` 闭包体保持 0 覆盖（执行即碰 COM），由端到端门禁覆盖。
- 回放（`Bridge::replay`）尚未实现，格式已锁定（R3）。
- `core/locator.mbt` 未接缝，仍 0 覆盖（R4）。

## [0.1.0] - 2026-12-02

首个可用版本：P0 闭环 + P1 探索器。

### 新增

- `native/uia_bridge`：UIA 的 C ABI 桥（19 个导出符号），专用 STA 线程 + 句柄 generation，避免跨线程 COM 与 ABA 复用。
- `gp_set_value` 双路径：ValuePattern 优先，失败退化到 `set_focus` + `{CTRL}a` + `{DEL}` + Unicode 直送（`src/input.rs`）。
- `core/wait.mbt`：`wait_until` / `settle` / `wait_note`；`gpw_sleep`/`gpw_ticks` 是全仓唯一睡眠出口。
- `core/model.mbt`：节点角色分类 + DFS 前序重编号的 wire 文本，两次采集可直接 diff。
- `core/explore.mbt`：先 `settle`（节点数 + 根类型 + 根名）再采集，返回 nodes/truncated/角色直方图。
- `cli`：`doctor`（9 步自检）、`tree`（树快照）、`explore`（模型 + 截图）、`version`。
- `scripts/`：`moon-build`、`p0-accept`、`doctor`、`compare-models`、`store-artifacts`、`check-deny-warn`、`check-tests`、`check-coverage`、`check-sleep`、`check-md-links`、`sync-version`、`release-ready`。
- 成果库 `data/gui_probe.db`：`runs/checks/artifacts/gates/logs`，文本成果正文入库、二进制存哈希；已注册为 DBX 连接 `gui-probe store`，可经 DBX MCP 查询。

### 已知限制

- WinUI3 记事本文本区是 `Document`（`RichEditD2DPT`），不是 `Edit`；定位器优先 `control_type=document`，`edit` 仅作回退。
- 记事本会恢复上次未保存草稿，新实例可能一开局就是脏态；标题刷新滞后一次采集，故一律走 `settle`。
- 关闭窗口后会残留一个无窗口的辅助进程，验收脚本负责清理。
- 覆盖率仅统计 MoonBit 侧（`core`/`shared`/`cli`），Rust 桥不在其中。

[0.1.0]: https://example.invalid/gui-probe/releases/0.1.0
