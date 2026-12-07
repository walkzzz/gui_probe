# 质量控制：理论落在本项目的哪一格

按《测试系统理论》的四层模型与状态向量，把**本项目已有的机制、缺的口子、下一步**对上号。
这里不复述理论，只记"现在站在哪一格、凭什么这么说"。判断依据都指向仓库里能跑的东西。

## 四层

| 层 | 本项目对应 | 现状 | 缺口 |
|---|---|---|---|
| L1 规范 | `docs/PROBE-PLAYBOOK.md`（七步流水线 + 判据）、`targets/*.json`（导航规则）、`docs/plans/*.md`（测试点） | 有 | 准入（能不能开跑）与准出（能不能放行）没分桶，`test-product.ps1` 只有一个 `PRODUCT_FAIL` |
| L2 观测 | `tools/quality.py`：通过率 / 时长 / 分层比例 / 缺陷台账 / 趋势 / **不稳定率 f** / **MTTR τ** | 有 | 变更覆盖率 cΔ、缺陷密度 d、逃逸率 e 无口径——`STATE_MISSING` 显式写出来，不用 0 冒充 |
| L3 决策 | `scripts/release-ready.ps1`（17 项）、`test-product.ps1` 的 `PRODUCT_PASS/FAIL` | 有 | 只有"阻断"没有"告警"档。定律 L4：门禁强度超过团队成熟度会被绕过 |
| L4 进化 | `draft/reports/defects.json`（open / fixed / reopened）+ 回归套件 + CHANGELOG | 部分 | "缺陷 → 用例"没有强制校验；缺陷台账不区分"产品缺陷"和"测试自身不稳" |

## 状态向量 S(t) = (p, cΔ, d, e, τ, tfb, f)

| 分量 | 本项目口径 | 现状 |
|---|---|---|
| p 通过率 | JUnit 里 pass / total | 有 |
| cΔ 变更覆盖率 | 需要行级覆盖 × git diff | **没有**（UI 用例只有页面级资产，没有行级覆盖） |
| d 缺陷密度 | 每千行缺陷 | **没有**（MoonBit + Rust + Python + PowerShell 混装，没有统一代码量口径） |
| e 逃逸率 | 线上缺陷 / 总缺陷 | **没有**（没有线上信号源） |
| τ MTTR | `defects.json` 的 `fixed_at - first_seen` | 有（`mttr_days`） |
| tfb 反馈时长 | 一轮套件耗时 | 有（`duration_s`），CAD 全量 ≈ 1190s |
| f 不稳定率 | 近 5 轮里同一条用例既过又挂 | 有（`flaky_rate` / `flaky_cases`，逐用例历史落 `case-runs.jsonl`） |

三个"没有"不是懒，是**口径不存在**：硬凑出来的 cΔ 用页面数当分子会骗人，不如在 `STATE_MISSING` 里写清楚，让读报告的人知道"这一格未验证"。

## 七条定律里，这个项目真踩过的

- **L1 反馈延迟**：CAD 全量 1190s（约 20 分钟），远超"快环"要求。已在做分层（契约秒级 / 产品分钟级），但产品层自己就 20 分钟，改一行 UI 逻辑要等 20 分钟才知道有没有砸。
- **L4 门禁适配**：`case` 门禁曾读上一轮报告，解析失败时照样"通过"——门禁看着在，实际空转。已修，且这一版又加了一条：跑套件前先删旧报告，跑完校验报告时间戳晚于本轮开始。
- **L5 信噪比**：同一条用例单跑过、全量挂（实测 3 条），如果直接进缺陷台账，就是 3 条假缺陷把真红灯淹掉。这是 `f` 分量的由来——它量的是"噪声"，不是"缺陷"。
- **L7 闭环增值**：0.1.23 修的收尾/绑定判据、0.1.25 修的生成物污染，都是从实测缺陷回到规则。PROBE-PLAYBOOK 的"八种假象"就是这份复利。

## 这一版补的三件事

1. **观测**：`quality.py` 增 `STATE` / `STATE_MISSING` 两行与 `flaky_rate`、`mttr_days`；逐用例结果落 `case-runs.jsonl`，f 才有分母。
2. **采集不假绿**：`pages.py` 里"点了没反应"不再记成"与根页重复的一页"——那会把漏采抹平成"重复"，页数还好看。现在算未覆盖（`partial=true`），并在 `index.json` 的 `unopened` 里点名。
3. **门禁不吃旧账**：`test-product.ps1` 跑 pytest 前删旧 junit/html，跑完校验 mtime；报告没更新就是 `PRODUCT_FAIL stale-report`。

## 下一格

- 准入/准出分桶（`ADMIT_*` / `EXIT_*`），把"环境没准备好"和"质量不达标"分开——现在两者都叫 `PRODUCT_FAIL`，处置完全不同。
- 缺陷台账加 `kind`（product / test-infra），f 高的用例不进产品缺陷统计。
- 变更影响选层（`scripts/test-affected.ps1`）：改 `tools/*.py` 不必跑 20 分钟的 UI 全量。