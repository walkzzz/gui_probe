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
| T2 | 技术 | 通过率 p：声明的用例全过，且是**全量** | `evidence.json` → `failed>0` 或 `passed != points` | `EVIDENCE_FAIL reason=failed/coverage` → 门禁 `evidence` 红 | loop |
| T3 | 技术 | 证据新鲜：这盏绿灯验的就是这一版代码 | `evidence.sha` 与 `git diff --name-only sha..HEAD` 命中产品路径（收窄到四个改变行为的 tools 文件） | `EVIDENCE_FAIL reason=stale`，先重跑产品层 | loop |
| T4 | 技术 | 选层：改哪就跑哪，且不漏层 | git diff vs 规则表 → 未命中就全量 | 输出 `PLAN` / `PLAN_EST`，`-Run` 分段执行 | dashboard |
| T5 | 技术 | 被测对象未更换：证据记的 exe 指纹 = 现在这个 exe | `evidence.sut.sha256` vs 当前 `Get-FileHash`；`evidence.sut.path` vs `targets/<n>.json` | `EVIDENCE_FAIL reason=sut_changed` → 门禁红，旧结论不适用 | loop |
| T6 | 技术 | 证据对应确定的提交：`dirty=false` 且 sha 是 HEAD 的祖先 | `evidence.dirty` / `evidence.sha` + `merge-base --is-ancestor` | `EVIDENCE_FAIL reason=dirty/orphan` → 门禁红，先提交再跑 | loop |
| T7 | 技术 | 时长可比性：整轮变慢（环境）、单点变慢（代码）、缓慢漂移（现状把基线拖走）三者分开 | junit 逐例 `time` → 近轮倍数中位/最大 + 历史能力线（逐例最低）倍数 | `STATE dur` 标归因；能力线 ≥×1.5 且无突变 → 要求人显式决定 | dashboard（还没设"多慢算超时"的阈值） |
| T8 | 技术 | 证据与产物对账：证据说的每件事，都得在产物里找到同一份记录 | `evidence.json` ↔ junit 用例数/失败数/mtime ↔ `case-runs` 那一轮 ↔ `trend` 那一行 | `EVIDENCE_FAIL reason=no_report/report_mismatch/ledger_mismatch` → 门禁红 | loop |
| R1 | 可靠性 | 实例残留：收尾后进程 0（含 WebView2 子进程） | `evidence.leftover` → >0 | `EVIDENCE_FAIL reason=leftover` → 门禁红 | loop |
| R2 | 可靠性 | 并发互斥：同一时刻只有一条流水线在动被测程序 | `draft/.run.lock` → 锁在且 pid 活着 | `exit 2 runner-busy`，stale 锁自动接管 | dashboard |
| R3 | 可靠性 | 不可逆动作护栏：清空前先留一份能恢复的旧资产 | `pages.bak` 是否存在 → 采集失败 | 保留 `.bak` + 打印恢复命令，只有采全才删 | dashboard |
| R4 | 可靠性 | 不稳定率 f：**同一判据段内**同一条用例近 5 轮结果一致；f 按失败形态分解（`tree_collapsed`/`no_front`/`click_miss`/…） | `case-runs.jsonl` 同 epoch 段 → f ≥ 10%，或同段轮数 < 3（样本不足） | `SENSOR trust=false`：本轮 p 不作趋势基点，判词带主因桶 | dashboard |
| R5 | 可靠性 | 覆盖边界：采到的导航分支 = 实际存在的分支；全局页必须在首页采；**同一个入口不连着两轮丢在同一个原因上，也不许在窗口里反复丢同一个原因** | `index.json` 五类 + `unopened_recur`（相邻两轮：structural/flaky/gone）+ `unopened_recur.chronic`（更早账本里同入口同 bucket）+ `unique`（二级键：父页+增量签名，拆 expected/collide）→ 聚合进 `evidence.partial` | 采集前 `PAGES_PRECHECK verdict=refuse` → `CAPTURE_REFUSED`（退出码 6），判决在动作之前，越过须 `-ForceRecapture` 并留痕；`unique.collide` 非空 → `partial`（判据分不开两页，覆盖率会虚高）；`EVIDENCE_FAIL reason=partial` → 门禁红；`structural`/`chronic` 时把动作从"重采"改到"改档案/判据"，并写明这不是新问题 | loop |
| R6 | 可靠性 | MTTR τ：缺陷从发现到修复的天数 | `defects.json` → 无阈值 | **无** | dashboard |
| G1 | 治理 | 缺陷归因：每条失败要么算产品、要么算测试系统 | `classify_kind` → 判不出 | `unclassified` + `QUALITY_TOP` 只排产品侧 | dashboard |
| G2 | 治理 | 严重度：先看 blocker，不按出现顺序 | `targets/*.json` 的 `severity` 段 → 排序 | `QUALITY_TOP` 排序，**不影响放行** | dashboard |
| G3 | 治理 | 环境前置：开跑前条件全部已知 | `preflight.ps1` → 任一 FAIL | `PREFLIGHT_FAIL` → 门禁 `preflight` 红 | loop |
| G4 | 治理 | 门禁总闸：十三项全绿才允许打 tag | `release-ready.ps1` → 任一非 0 | `RELEASE_READY: NO` | loop |
| O1 | 组织 | 卡本身会过期 | `reviewed` 字段 → 超 90 天 | 只报警告，不阻断 | dashboard |

7 条 loop、8 条 dashboard。这个比例是 0.1.38 之后才诚实的：在此之前是 12/3，但那 12 条里有 5 条的动作根本不在发版路径上（见下一节）。**数字变难看，是因为以前那个数字是假的。**

## 一条卡怎么才算 loop（0.1.38）

`check-control-card.ps1` 原来只做一件事：在 `prove` 指的文件里找到那串字。这挡得住"卡上写空话"，挡不住更坏的一种：

> 动作确实写在代码里，但那段代码从来不在发版路径上。

当时的实情就是这样：T2 / T3 / R1 的 `prove` 都指向 `test-product.ps1`，而 `test-product.ps1` 不在 `release-ready.ps1` 的任何一条 `Invoke-Gate` 路径上。于是产品层三天没跑、或者刚跑红，门禁照样 `RELEASE_READY: YES`——三张写着 loop 的卡，实际只是三张纸条。

现在的判据多一步：**这张卡的 `prove` 指向的脚本，必须是 `release-ready.ps1` 里某条 `Invoke-Gate` 的实参**。不是就在注释里提过、不是"某天会有人手动跑"，是每次发版都会被执行。查不到就 `CARD_GAP ... 不在 release-ready 的 Invoke-Gate 路径上`，门禁红。

只认 `Invoke-Gate` 的实参，不认注释和提示文字——否则在注释里写一句脚本名就能骗过这一关。这条检查上线时立刻抓出 G3（`preflight.ps1` 从未进过门禁），于是 G3 和 preflight 一起补上了。

配套的两件事：

- 产品层不进门禁（一轮 15 分钟，还要真实桌面会话），改由 `scripts/check-evidence.ps1` 验它留下的证据：`sha` 是不是这一版、`passed == points` 是不是全量、`partial` 是否为假、`leftover` 是否为 0。**用时效代替重复执行。**
- 跑红时 `test-product.ps1` 会**删掉**上一轮的证据文件。留着旧绿证据比没有证据更坏——门禁会拿它给这一轮的改动放行。

## 八条 dashboard 为什么还不能接动作

- **T4 选层**：它决定这次跑哪几层，改变的是执行成本，不是发不发布。而且 `test-affected.ps1` 不在门禁路径上。
- **R2 并发互斥**：它影响的是"这次结果能不能用"，触发的是重跑，不是否决发版。
- **R3 资产护栏**：保护的是采集结果，效果已经由 R5 + `evidence.partial` 在闸门里体现。护栏本身是执行动作。
- **R4 不稳定率 f**：滞后指标（近 5 轮既有过也有挂），`p=100%` 时仍可能 ≥10%。拿它否决发版，会让"刚修好"的那一轮也发不出去——而它想抓的正是这种噪声。0.1.39 起它只在同一判据段内统计，跨过一次修复不再把旧故障记到新账上。
- **R6 MTTR τ**：单人项目，τ 更多反映"我什么时候有空"，而不是"故障多难修"。拿它设阈值只会逼自己把缺陷标成 fixed。
- **G1 归因**：用于分诊（谁去修），不用于决定发不发布。
- **G2 severity**：能排序已经是改进，但**能不能放行**是另一回事。让 severity 直接阻断，等于让规则表决定发布权，而规则表是我自己写的——它出错时没有人复核。留给人看，是刻意的。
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

字面匹配之外，0.1.38 起还要过一道可达性检查：`prove` 指向的脚本必须是 `release-ready.ps1` 里某条 `Invoke-Gate` 的实参。理由见上一节——"动作写在代码里"和"动作会在发版时执行"是两件事，而只有后者算闭环。

所以有两条诚实的出路：要么把这个脚本接进门禁（像 `preflight` 那样），要么把这张卡降成 dashboard 并写清 `because`。**第三条路——保持 loop 但让脚本待在门禁外——现在会被校验直接拦下。**

## 复审

卡上的 `reviewed` 超过 90 天会打 `CARD_REVIEW_STALE`。复审要问的不是"数字涨了吗"，而是：

- 这条的阈值还成立吗（系统变了，10% 还合适吗）；
- 这条例外还允许吗；
- 有没有新的 dashboard 该升级成 loop，或者反过来——某条 loop 其实早就没人看了。

架构、风险或目标变了就立即复审，不等 90 天。