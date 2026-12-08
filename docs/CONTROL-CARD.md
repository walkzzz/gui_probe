# 控制卡：本项目到底在控制什么

这张卡回答一个问题：**每个数字，究竟能改变哪一次动作。**

它来自《钱学森工程控制论与软件工程全生命周期》里那句判据——"若指标不能改变发布/修复/架构/资源决策，它只是仪表盘"。所以卡上的每一条都得能指到仓库里的一行代码；指不到的，不许写成 loop，只能老实标 dashboard。

机器可读版是 [`control-card.json`](control-card.json)，由 `scripts/check-control-card.ps1` 校验，已是 `release-ready` 的一项门禁。

## 三条判据

1. **指标能改变决策吗** —— 改不了就是仪表盘，不是控制。
2. **动作有用户效果复测吗** —— 没有就是活动量（跑了一轮，不知道有没有用）。
3. **事件学习改变制品了吗** —— 不改需求/架构/测试/手册/预算，就是复盘文档。

## 卡

| ID | 层 | 指标 → 目标 | 传感 → 阈值 | 动作 | 状态 |
|---|---|---|---|---|---|
| T1 | 技术 | 版本一致性：`moon.mod` = 所有引用 = `cli.exe` 自报 | `sync-version.ps1 -Check` → 任一处不一致 | 门禁 `version` 红，不许打 tag | loop |
| T2 | 技术 | 通过率 p：声明的用例全过 | junit → failed>0 或 passed 数对不上 | `exit 1 PRODUCT_FAIL` | loop |
| T3 | 技术 | 报告新鲜度：本轮 junit 的 mtime 晚于开跑时间 | mtime vs `tRun` → 缺失或更旧 | `exit 4 HARNESS_FAIL stale-report` | loop |
| T4 | 技术 | 选层：改哪就跑哪，且不漏层 | git diff vs 规则表 → 未命中就全量 | 输出 `PLAN` / `PLAN_EST`，`-Run` 分段执行 | loop（触发靠人） |
| R1 | 可靠性 | 实例残留：收尾后进程 0（含 WebView2 子进程） | `Get-Process` 差集 + 命令行过滤 → >0 | `exit 1 PRODUCT_FAIL leftover` | loop |
| R2 | 可靠性 | 并发互斥：同一时刻只有一条流水线在动被测程序 | `draft/.run.lock` → 锁在且 pid 活着 | `exit 2 runner-busy`，stale 锁自动接管 | loop |
| R3 | 可靠性 | 不可逆动作护栏：清空前先留一份能恢复的旧资产 | `pages.bak` 是否存在 → 采集失败 | 保留 `.bak` + 打印恢复命令，只有采全才删 | loop |
| R4 | 可靠性 | 不稳定率 f：同一条用例近 5 轮结果一致 | `case-runs.jsonl` → f ≥ 10% | `SENSOR trust=false`：本轮 p 不作趋势基点 | loop |
| R5 | 可靠性 | 覆盖边界：采到的导航分支 = 实际存在的分支，且每采完一个都回到干净父页；全局页必须在首页采 | `index.json` 的 `partial` / `unopened` / `not_closed` / `home_lost` / `wrong_ctx` → 任一非空 | `SENSOR trust=false`，测试点文档标边界 | loop |
| R6 | 可靠性 | MTTR τ：缺陷从发现到修复的天数 | `defects.json` → 无阈值 | **无** | dashboard |
| G1 | 治理 | 缺陷归因：每条失败要么算产品、要么算测试系统 | `classify_kind`（flaky + 基础设施特征）→ 判不出 | `unclassified` + `QUALITY_TOP` 只排产品侧 | loop |
| G2 | 治理 | 严重度：先看 blocker，不按出现顺序 | `targets/*.json` 的 `severity` 段 → 排序 | `QUALITY_TOP` 排序，**不影响放行** | dashboard |
| G3 | 治理 | 环境前置：16 项条件开跑前全部已知 | `preflight.ps1` → 任一 FAIL | `PREFLIGHT_FAIL → exit 1` | loop（靠人先跑） |
| G4 | 治理 | 门禁总闸：十项全绿才允许打 tag | `release-ready.ps1` → 任一非 0 | `RELEASE_READY: NO` | loop |
| O1 | 组织 | 卡本身会过期 | `reviewed` 字段 → 超 90 天 | 只报警告，不阻断 | dashboard |

12 条 loop、3 条 dashboard。这个比例本身就是结论：**治理层的指标大多还停在"看得见"，没到"管得住"**。

## 三条 dashboard 为什么还不能接动作

- **R6 MTTR τ**：单人项目，τ 更多反映"我什么时候有空"，而不是"故障多难修"。拿它设阈值只会逼自己把缺陷标成 fixed。
- **G2 severity**：能排序已经是改进（10 条 minor 和 1 条 blocker 不该等重），但**能不能放行**是另一回事。让 severity 直接阻断，等于让规则表决定发布权，而规则表是我自己写的——它出错时没有人复核。留给人看，是刻意的。
- **O1 复审**：没有第二个读卡的人，超期警告只是提醒自己。等有外部使用者再说。

## 传感可信度（SENSOR）

新加的一行输出，回答"这一轮的 p 到底能不能用"：

```
SENSOR trust=true
SENSOR trust=false reason=f=12.0%≥10%；partial=页面未采全
```

四个会让 p 失真的条件：f 过高（通过率是从噪声里挑的）、`partial`（有导航分支没采，漏掉的页面里可能就有失败）、`unopened>0`、`leftover>0`（上一轮进程没关干净，本轮可能连到旧实例）。

`trust=false` 不等于结果错，而是**这个 p 不能当趋势基点、也不能拿来证明改进**。以前这两件事没有区分，`delta_rate` 一路"算得出来"就用。

10% 这个阈值不是推导出来的：本项目历史上 f 一直是 0，取一个"明显异常但不会天天响"的保守值。要改就改 `tools/quality.py` 的 `FLAKY_ALARM_PCT`，同时改卡。

## 一条新护栏（R3）

采集前原来是 `Remove-Item pages -Recurse -Force`——一条命令把旧资产删干净，再开始采。采集中途崩了，旧资产没了、新的也没采全，手里什么都没有。

现在先整体挪成 `pages.bak`，**采全且实例关干净了才删**；失败就留着并打印恢复命令。这是 "运维动作也要有最小存活集合" 的直接落地，代价是几十 KB 磁盘和一次 Move。

## 怎么用

```powershell
pwsh -NoProfile -File scripts\check-control-card.ps1          # 全绿才有 RELEASE_READY: YES
pwsh -NoProfile -File scripts\check-control-card.ps1 -Quiet -CardPath draft\_exp\card-x.json
```

加指标的顺序是固定的：**先有动作，再写卡**。所以流程是——改代码 → 找到那段动作的特征串 → 写 `prove: 文件@@字面串` → 跑校验。反过来（先写卡再补代码）会让卡变成愿望清单，而愿望清单是校验不出来的。

`prove` 用**字面匹配**而不是正则，因为串里常含 `$Target` 这种真代码片段，正则会把 `$` 当锚点。

## 复审

卡上的 `reviewed` 超过 90 天会打 `CARD_REVIEW_STALE`。复审要问的不是"数字涨了吗"，而是：

- 这条的阈值还成立吗（系统变了，10% 还合适吗）；
- 这条例外还允许吗；
- 有没有新的 dashboard 该升级成 loop，或者反过来——某条 loop 其实早就没人看了。

架构、风险或目标变了就立即复审，不等 90 天。