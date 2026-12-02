# 变更记录

版本真值只有一处：`moon.mod` 的 `version`。`shared/version.mbt` 由 `scripts/sync-version.ps1` 生成，禁止手改；本文件的 `[版本]` 标题由 `scripts/sync-version.ps1 -Check` 校验。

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
