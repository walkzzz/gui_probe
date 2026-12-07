# gui-probe Roadmap

目标：一套 MoonBit 编写的 Windows GUI 自动化测试平台，以**记事本**为唯一基准 SUT，能采集界面模型、生成并执行用例、给出可复现的差异报告。

编排原则：MoonBit 管编排/门面/用例，Rust 管 UIA 与 Win32；跨语言只有平铺 C ABI，没有第二套协议。

## 阶段总览

| 阶段 | 主题 | 关键交付 | DoD | 状态 |
| --- | --- | --- | --- | --- |
| P0 | 绑定与采集 | Rust 桥（COM/STA 线程、launch/bind、tree/find/prop、动作、句柄代数）、`p0check` 11 条验收 | 记事本 11/11 通过；报告落 `tests/golden/p0-report.json` | **完成** |
| P1 | MoonBit 门面 | `shared`（配置/DTO）、`core`（`uia.mbt` + `uia_stub.c` + `Session`/`Snapshot`/`LocatorChain`）、`cli doctor` | `cli doctor` 9/9；`moon check --target native` 零错误；DLL 链接走 `cc-link-flags` | **基本完成**（doctor 通过，门面缺写值回退与等待策略） |
| P2 | 探索器 MVP | `core/explore.mbt`：BFS + 去重 + `hide_offscreen` + 截断策略；节点分类（可点/可编辑/可选中/容器） | 记事本一次探索产出稳定模型（同版本两次采集，归一化后逐字节一致） | 未开始 |
| P3 | CLI 与用例 | `gui-probe case run/record`、YAML/MoonBit 双写用例格式、断言集（存在/属性/文本/无变化） | 3 个用例（打开输入写值、切换标签、关闭）可一条命令跑完并出 JSON 报告 | 未开始 |
| P4 | 快照与差异 | 快照归一化（删 stats/重编号 ref/相对路径/浮点 2 位/键排序）+ `act_and_diff` 原子动作 | 同一动作前后快照 diff 稳定；不可判定的动作标 `uncertain` 而非重放 | 未开始 |
| P5 | 生成器 | 从模型生成用例骨架；覆盖率按 `tests/samples/notepad_screens.md` 分母计算 | 标注基线覆盖率 ≥ 80%（排除 external） | 完成：骨架可生成/可跑通；标注基线 22/22 命中（100%），门禁 -WithCover；口径边界见 `docs/COVER.md`（内容断言未自动执行） |
| P6 | 桌面端 | `frontend`：窗口树视图、采集按钮、diff 视图；`backend` 以本地 API 暴露（Token/Origin 校验 + 审计） | 能在面板里点开记事本、采集、看 diff | 完成：Node 瘦后端 + 静态面板，Token/Origin/审计齐；Playwright 真点五步通过；见 `docs/DESKTOP.md` |
| P7 | MCP | `mcp`：stdio 优先 + Streamable HTTP；`uia_act_and_diff` 等复合 tool；只允许指向编译产物 exe | MCP 客户端能完成"采集→定位→动作→diff"一轮 | 完成：stdio 与 Streamable HTTP 两种传输各跑通一轮；6 个 tool；HTTP 只做 POST 回 JSON（不推送 SSE、不收 batch）；见 `docs/MCP.md` |
| P8 | 加固 | 危险控件状态感知、`wait.mbt` 收敛裸 sleep、lint 规则、GPU/DPI 缩放、长时稳定性 | 8 小时连续跑不掉句柄、内存增长 < 5% | 部分完成：裸 sleep/lint 门禁已有；soak 能量后端 RSS/句柄（40 循环 0.2%、句柄 -2），门禁 `-WithSoak`；**8 小时档未实跑**，危险控件与 GPU/DPI 未覆盖；见 `docs/SOAK.md` |
| P9 | 多形态一致 | 桌面端 / CLI / MCP 三形态跑同一用例集，归一化后结果一致 | `scripts/compare-forms.ps1` 三项全绿 | 完成：三形态 `+2/-3/~2` 一致；见 `docs/FORMS.md` |
| P10 | 发布 | 版本化、安装包、文档站、示例用例库 | 新机器按 README 三条命令跑通 doctor | 未开始 |
| P11 | 多应用 | 启动白名单扩到第二个应用（画图）；定位/点击从"只认 automation_id"扩到 name/control_type；MCP 用 `app` 参数复用 | 画图能跑完"启动→采集→定位→点击→diff"，CLI 与 MCP 都通过 | 完成：画图 42 节点、`image` 唯一、`OptionsButton` 点击稳定 `+2/-0/~0`；门禁 `-WithPaint`；见 `docs/APPS.md` |
| P12 | 框架衔接 | 探针 + 截图交叉校验 → 推理测试计划 → 生成 pytest/Robot 脚本；两应用案例 | pytest 与 Robot 全绿、计划覆盖可测点、跑完零残留进程 | 完成：pytest 14 passed / 1 skipped；Robot 12 passed / 2 skipped（0 failed）；`in_window==nodes`；门禁 `-WithIntegrations`；见 `docs/INTEGRATIONS.md` |
| P13 | 画图能画 | 画布坐标注入 + 像素判定；输入后端（ctypes / pyautogui / pynput）实测选型 | 同一实例画出矩形且 `changed_px>0`；三后端有对照数据；实例用完必收尾 | 完成：`tools/draw.py` 矩形 `changed=9852` / 874ms；四模式注入底层全通，pyautogui/pynput 封装层不可靠；见 `docs/INPUT-BACKENDS.md` |

## P0 已固化的实测事实（后续阶段的前提，不要推翻）

1. 记事本是**转发壳** + Store 包，类名仍叫 `Notepad`，标题 `无标题 - Notepad`。
2. 一次启动两个进程，有窗口的 owner pid ≠ launcher pid → `launch` 与 `bind` 必须两步。
3. 文本输入面是 `control_type=Document` / `class_name=RichEditD2DPT`（带 `Value`），**没有 Edit**。
4. `Value` 写入生效，标题立刻变 `*<内容> - Notepad`；`*` 是脏标记，比较标题要先剥。
5. WinUI3 记事本会**恢复上次未保存的标签页**，开局可能已是脏态 → 用例不能假设空文档。
6. 关闭窗口后常残留一个无窗口辅助进程 → 收尾必须清进程族。

## 依赖关系

```
P0 ──> P1 ──> P2 ──> P4 ──> P5 ──> P9
        │      └──> P3 ──> P6 ──> P7
        └──> P8（与 P2..P7 并行，随功能增长补规则）
```

- P2/P4 的"归一化"必须先定义，否则 P5 的覆盖率与 P9 的多形态一致都不可测。
- P6/P7 都依赖 P3 的用例执行内核，不能先做壳。

## 风险与对策

| 风险 | 影响 | 对策 |
| --- | --- | --- |
| 记事本随 Store 更新改结构 | 选择器失效 | 选择器分层（automation_id → name → 类型），基线文件版本化，跑回归时记录版本号 |
| WinUI3 虚拟化/懒加载 | 采集不全 | 采集前 `expand` 一次、采集深度上限 8、`truncated` 显式上报，不静默截断 |
| 裸 sleep 撑起等待 | 偶发不稳定 | 只允许 `wait.mbt` 出现 sleep，其余需 `// settle-allow:` 注释 |
| 一次动作不可判定 | 重复执行造成副作用 | `act_and_observe` 8 值枚举 + `uncertain`，禁止重放 |
| MSVC 环境缺失 | 无法构建 | `scripts/moon-build.ps1` 显式检测 vcvars 并给出可执行提示 |

## 时间轴（自 2026-12-02 起）

- 第 1 周：P1 收尾 + P2 探索器。
- 第 2–3 周：P3 CLI/用例 + P4 快照差异。
- 第 4 周：P5 生成器 + 覆盖率门禁。
- 第 5–6 周：P6 桌面端。
- 第 7 周：P7 MCP + P9 多形态一致。
- 第 8 周：P8 加固 + P10 发布准备。

详细拆解见 `docs/SPRINT.md`。
