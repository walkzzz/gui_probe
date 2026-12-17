# 探测一个新桌面应用的作业指导

这份文档是 desktop-app-probe skill 的正文，同时随仓库分发：克隆本仓库就带着这份流程。
两者内容一致；若哪天不一致，**以本文件为准**。

这份指导书不解释工具参数（参数以 `--help` 为准，字段含义在 `docs/TARGETS.md`），只回答一件事：
**每一步怎么判断"真的成了"，以及没成的时候先查哪里。** 这条判断链是踩出来的，丢掉要再踩一遍。

## 0. 先定位工具栈

`GUI_PROBE_ROOT` 优先，否则默认 `C:\forGUI\gui-probe`；用 `git -C <root> rev-parse --show-toplevel` 确认。

- Python：**不再写死路径**，一律 `scripts\_python.ps1` 的 `Resolve-GpPython`（`GP_PYTHON` → PATH → `sandbox_runtime\bases\*` 倒序兜底，判据是真能 import 依赖）。
  `sandbox_runtime\bases\<hash>` 的 hash 是平台自己的目录名，重建运行时就会换——写死过一次，六条脚本同时报 `python-missing`。
  新运行时可能是裸的，缺包按报错里的 `tried=…` 补（`pytest / pytest-timeout / pytest-html / pytest-json-report / pytest-rerunfailures / pytest-mock / numpy / pillow`）。
- 构建：`scripts\moon-build.ps1`（Rust 2–3s + moon 编译 + 拷 `uia_bridge.dll`）。**改过 Rust 就必须重建**，否则跑的是旧 DLL，改了像没改。
- 动手前先读两份：`docs/TARGETS.md`（档案每个字段的作用与默认）、`docs/INPUT-BACKENDS.md`（UIA / WebView2 / 坐标点击各自的边界）。

## 1. 流水线：八步，每步一条判据

| # | 做什么 | 命令 | 通过判据（不过就不要往下走） |
|---|---|---|---|
| 0 | 自检工具链 | `scripts\moon-build.ps1 -Run doctor` | 全部 `[PASS]`，末行 OK |
| 1 | 记基线 + 清会话状态 | 见"开工前两件事" | 基线快照已取；清状态返回条数已记账 |
| 2 | 首次绑定目标 | `cli desk-launch path:<exe>` | `OK pid=<窗口pid> root=... launcher=<pid>`，两个 pid 都要记 |
| 3 | 探深度，看见业务控件 | `cli desk-snap <pid> <raw.json> <model.txt> <depth>` | model 里出现**业务控件**（按钮/输入框/树项），不是只有 Pane/Header 外壳 |
| 4 | 写档案 | `scripts\new-target.ps1 -Name <n> -App "path:<exe>"` 再手改 | `targets/<n>.json` 能被 `gpkit.target.load_target` 回读；`min_nodes` 不超过实测节点数的一半 |
| 5 | 全量采集 | `$py tools\pages.py --target <n> --max-sub 0 --out draft/integrations/<n>/pages` | `PAGES_OK pages=N keys=K sig=S`（`keys` 与 `PAGES_UNIQUE key=` 同源）；`index.json` 里 `partial=false`、`unopened=0`、`skipped={}`、`coverage` 每类都满 |
| 6 | 测试点 | `$py tools\testpoints.py --pages <上面那个目录> --app <n> --out-md docs/plans/<n>-pages.md` | 每页至少 1 条；"缺口"一节写的是"没采"，不是"不存在" |
| 7 | 套件 + 收尾 | `scripts\test-product.ps1 -Target <n> -MaxSub 0` | `EVIDENCE ... passed=N/N dirty=false sut=...`，末行 `PRODUCT_PASS ... leftover=0` |
| 8 | 门禁 | `pwsh -NoProfile -File scripts\release-ready.ps1` | 十三项全 PASS，末行 `RELEASE_READY: YES`；evidence 行带 `cross=report+ledger+trend` |

纳门禁时给 `scripts\integrations-accept.ps1` 加 `-With<Name>`；默认不开，它会独占前台十几分钟。

### 开工前两件事

```powershell
. <root>\scripts\_sut.ps1          # 归属判据的唯一实现，别自己写第二份
$base = Get-SutSnapshot            # 基线：只认本段新起的实例
$null = Clear-NotepadState         # 清"会带回下一轮"的会话状态（记事本 462 条那件事）
```

## 2. 五条硬规矩

1. **归属**：只认本段新起的实例。不按窗口标题判（会把用户的窗口算进来），不按"全系统同名进程"判（会把旧残留算进来），不替用户杀他想留的那份。收尾 = 进程关掉 **且** 状态清掉。
2. **wire 上只能有一次 `bind`**。录制/回放要求调用序列严格一致，多一次 `tree` 探针或循环 `bind`，都会让 `wire identical` 比对错位。所有等待留在 `native/uia_bridge/src/bind.rs`。
3. **等待不许靠遍历 UIA**。跨进程 UIA 在窗口未响应时会永久阻塞（表现为 cli CPU 恒 0、一次 `explore` 挂半小时）。判断"窗口就绪"只用 Win32 属性：类名、标题、窗口枚举。
4. **强证据优先**：节点数是弱证据（壳窗口 7 个节点、真页面 40+ 都可能被当成"起来了"）；强证据是**业务控件名 + 结构签名 + 页面 identity**。
5. **同类症状第二次出现，就把它变成工具里的一个判据**，不要写第三个一次性脚本。这个栈存在的理由就是这个。

## 3. 绿灯要能自证：四个问题、一次对账

产品层跑绿不是终点。一块绿灯必须能回答四件事，答不上就是假绿：

| 问题 | 判据 | 答不上时叫 |
|---|---|---|
| 验的是哪版代码？ | `sha` + `dirty=false` + 是 HEAD 的**祖先** | `dirty` / `orphan` |
| 验的是哪个程序？ | `sut.path/size/mtime/sha256` 与当前 exe 一致 | `sut_missing` / `sut_changed` |
| 验完之后又动过会改结论的东西吗？ | `git diff sha..HEAD` 命中 watch 清单 | `stale` |
| 这份绿灯是这次跑出来的吗？ | junit / `case-runs` / `trend` 里能找到同一时刻、同样的 N/N | `no_report` / `report_mismatch` / `ledger_mismatch` |

前三个答案都写在 `evidence.json` 自己身上，第四个必须去产物里找——**这是唯一能挡"照字段手写一份"的判据**。手写二十个字段很容易，同步伪造三个由不同程序产生、其中两份还是追加写的文件，很难。

三处细节：

- **祖先关系要显式查**。`git diff sha..HEAD` 在任何两棵树之间都能算，一个"另一条分支上内容恰好一样"的提交也能骗过 diff——它证明的是"内容相同"，不是"这就是那条历史"。
- **时间要和数字一起比**。只比数字的话，把昨天那份证据的字段抄一遍照样过。
- **被测对象指的是那个 exe**，不是仓库。把被测算的程序换成另一份构建，证据照样新鲜、门禁照样绿，而所有断言验的是旧程序。

**发版顺序不能倒**：bump → `sync-version.ps1` → **先提交**（不 tag）→ 跑产品层 → 门禁 → 再提交快照 → `git tag` → push → 等 100–135s 回读 Pages。

倒过来（先跑后提交）的后果：证据里 `sha` 指向旧 HEAD，实际跑的是"HEAD + 没入库的改动"，提交后谁也复现不出来，而证据上端端正正一个干净 sha。

门禁十三项：`deny-warn / version / sleep / md-links / control-card / bridge / tests / shadow / evidence / preflight / coverage / site / replay`。

`shadow` 查的是"名字劫持"：CWD 里有 `grp.py` 这种与标准库同名的文件时，`import grp` 会执行它——不报错、不中断，只把别人的输出混进你的报告。本项目的工具全是按行解析报告的，所以这一类安静的错误必须拦在发版之前。

`-SkipXxx` 只给 CI 用（没有真机证据的环境）。**被 `-SkipEvidence` 绕过去的产品层门禁，比没有门禁更危险**——它还挂着绿牌。

## 4. 假象清单（最值钱的一节）

| 看着像成了 | 实际 | 怎么区分 |
|---|---|---|
| 树有节点 | 绑到了输入法宿主 `InputSiteWindowClass` | class 里有没有 `inputsite`/`msctf`/`ime`；真页面应有 Document/业务控件 |
| 树有 7 个壳节点 | 绑到了"标签条"壳窗口（标题就叫应用名） | 主窗口标题通常含 ` - ` 应用名后缀 |
| 树突然只剩十几个节点 | WebView2 前台丢失，无障碍树塌回壳体 | 先 `tap.py --focus --pid` 抬前台，再等树长回来 |
| 用例 PASS | 上一轮的报告被当成这一轮（解析失败时没写新报告） | 跑前删旧报告；判据里显式判"解析失败"这类错误串 |
| 覆盖看着全 | `-MaxSub 2` 让"只采了一部分"也 PASS | 看 `index.json` 的 `partial` 与 `coverage`；全量用 `-MaxSub 0` |
| 进程关了 | 会话状态还在，下一轮树形态被污染 | `TabState`/`WindowState` 条数；冷启动 8–16s 就是它 |
| 点成功了 | 坐标点在遮挡窗口上 | 截图里目标区域是不是前台；先 `bring_to_front` |
| 断言全绿 | 用例根本没解析成功 | 报告里 `passed=0 failed=0` 且无失败行，比红更可疑 |
| 下拉"采到了" | 点了没打开，存成一张和父页同签名的页（标成 `dup_of`） | 看该页 `nodes` 是否等于父页；打开的下拉一定多出菜单项 |
| 一条用例偶发挂 | 顺序依赖（前一条把页面/焦点留在别处），不是产品坏了 | 单跑过、全量挂 → 先用 `-k` 缩到相邻两条复现，再查"回父页有没有验证" |
| 看板用例对着快照全红/全绿 | 8788 上挂着上一轮没退干净的静态服务，浏览器测的是旧页面 | `Get-NetTCPConnection -LocalPort 8788` 看 pid；杀掉再跑 |
| 24 页一个不少、`partial=false` | 窗口在采集途中从窗口化切成最大化，父页快照的坐标全部作废，12 个下拉点到了同一个面板标题上 | 12 个下拉的 `signature` 是否完全相同；`index.json` 的 `suspect` 有没有报 `PAGES_SUSPECT` |
| 同一批下拉，前几个进 `unopened`、后面正常 | 取 tooltip 的悬停把气泡节点留在树里，被当成"打开前"基线 | 进子页循环前先 ESC 再重新 snap 一次，内外判据共用这份基线 |
| PowerShell 里刚读进来的 JSON 变成字符串 | `param([string]$Card)` 的类型约束对同名 `$card` 生效（变量名不区分大小写） | `$x.GetType()`；参数名与内部变量分开 |
| 某几个入口"点了没反应"，单点又能开 | 上一次收浮层的等待结果没被检查，基线已经漂了 | 看 `index.json` 的 `not_closed`；把同一批入口单独按序点一遍做对照 |
| 下拉"采到了"但节点数等于父页 | 点击后 0.3 秒取样，抓到的是 hover 高亮，菜单还没渲染 | 判据要求节点数增加；`opened=True` 但 `nodes` 没涨就是这一类 |
| 整轮采集跑完却一行资产都没有 | 某个入口 `click_at` 定位不到抛了异常，`index.json` 没来得及写 | 单入口失败要降级成 `unopened`，不能让 20 分钟的结果陪葬 |
| 几条用例报"抬不起前台（…占着），拒绝盲点" | 有人在跑套件的同时在这台机器上敲命令/开窗口，把前台抢走了 | 消息里 `own=1` 是本进程自己的控制台（工具会让开）；`own=0` 或老消息看占用窗口标题。这类红归 `test-infra`，别记进产品缺陷；重跑一遍不碰机器就该全绿 |
| `quality.py` 抛 `'tuple' object has no attribute 'get'`（0.1.53 已修） | 报告里 `top` 一个名字两处用，f 一旦 ready 且非零就互相覆盖 | 已拆成 `top_defects`/`fb_top`；`test_quality_report.py` 负向验过。若重现，先看是不是有人又把名字合回去了 |
| 账本里明明是环境问题却记成产品缺陷，改完判据也不变 | `update_defects` 只在同一条用例再失败时重判 kind，那些不再失败的记录永远轮不到 | 看有没有 `LEDGER_REV D-0xx product→test-infra`；没有就说明重判没跑到（`kind_locked` 或原话里没有形态证据）。`fixed` 的也会被订正——归因是解释，不是事实 |
| 整条流水线突然 `ADMIT_FAIL reason=python-missing`（YAML 代码没动） | 平台重建了运行时，`sandbox_runtime\bases\<hash>` 换了名字 | 看报错里的 `tried=…`；设 `GP_PYTHON` 或让 `scripts\_python.ps1` 兜底扫描。脚本里不许写死运行时路径 |
| 模态对话框那个入口"点了没反应" | 打开时主树被裁（155→71），要求"节点数增加"的判据把它判成没开 | 判据用"节点数变了"（`!=`），不用"变多" |
| 某入口被判"不在树里" | 其实是判据先否了它，后续才对不上 | 不带流程单点一次做对照，再决定写不写"产品限制" |
| 页数齐、签名齐、`partial=false` | 5 个结构相同的下拉共用一个签名，实际只分得清 6 种 | 看 `keys`（页数）与 `coverage` 的比值；子页用**增量签名**（相对父页新增了什么），别用整树签名 |
| 状态栏/顶栏那几页采到了，但内容像是别的 tab | 采它们之前"回首页"点完没验，`wait_until` 超时返回的仍是上一个 tab | 回首页要点一次验一次 body；采完检查页面身份，`index.json` 的 `wrong_ctx` / `home_lost` |
| 同一页的图标按钮，今天 17 个都取到提示、明天 8 个说"没气泡" | 悬停那一次没赶上，被写成了"这个按钮没内容" | 另起进程同页连做三轮对照；取不到就重试一次，看末行 `retry=N` |
| 截图校验连轮报 `SUSPECT`，打开看却又挑不出毛病 | 页里有滚动容器，滚出视口的项在树里有坐标、屏幕上没有；`out_of_window > 0` 被当成了"树与屏幕不一致" | 看 `interactive` 与 `flat`：`flat=0` 就说明可见的可点节点都画出来了，这类应记 `SCROLLED` 并附 `outside=N`，不该叫 `SUSPECT` |
| 证据新鲜、门禁全绿 | 被测程序已经换了一份构建，断言验的是旧程序 | `sut.sha256` 前 12 位 vs 当前 `Get-FileHash`；换目录也算换 |
| 证据的数字全对 | 不是同一次跑（字段是抄的），或报告是上一轮的 | evidence 行有没有 `cross=report+ledger+trend`；junit mtime 与 `ts` 是否同一时刻 |
| 通过率 100% | 覆盖是靠"点了没崩"堆出来的，不是断言堆出来的 | `points` 与断言条数、`coverage` 比值；无断言测试只会抬高覆盖率 |
| 整轮时长涨了 3 倍 | 多半是环境变慢，不是代码变慢 | `STATE dur` 的归因（`env` / `spike` / `drift`）；别拿一个总时长当性能回归 |
| 时长一直"与基线一致" | 基线跟着现状漂了，退化被吸收成常态 | `ANCHOR 能力线 ×N` 看的是"这机器最好时多快"，不是最近几轮 |

## 5. 症状 → 先查哪里

| 症状 | 首查 | 确认方式 |
|---|---|---|
| `desk-launch` 后树只有外壳 | 绑到宿主/壳窗口 | model 里是否只有 `InputSiteWindowClass`、节点数是否 ≤8 |
| `desk-snap` 冷启动 8–16s | 会话恢复状态堆积 | 数 `LocalState\TabState` 下的 `.bin` |
| `explore` 长时间不回、cli CPU 恒 0 | 有代码在窗口未响应时遍历 UIA | 查 `bind.rs` 之外是否出现 UIA 轮询 |
| `replay-accept` 报 wire 不一致 | 录制段与回放段调用序列不一致 | 首行差异如 `期望 op=bind，实际 op=release` |
| `click auto=X 目标未命中` 且 nodes 不涨 | 树没建好就点了 | 等节点数到 `min_nodes` 再点 |
| 门禁报残留实例 | 收尾按 launcher pid 杀（打空） | 对比 `desk-launch` 的 `pid=` 与 `launcher=` |
| `ModuleNotFoundError: gpkit` | 工具没自己注入 sys.path | 直接跑工具也要能 `--help` |
| 用例超时但不报错 | 前台被抢，UIA 树塌陷 | 加 `tap.py --focus`，或把窗口保持 TOPMOST |
| `点完没到目标页：期望「注释」实际「插入」` | 切页点击被吃（只激活了窗口） | 切页判据看页面标题，不是看结构 diff；标题不对就再点，三次才算失败 |
| 某页的控件"定位不到唯一节点" | 树还在上一页，那一页压根没有这个类 | 先确认 `body` 是期望页，再谈定位 |
| `GATE_FAIL site: 端口 8788 已被 pid=… 占用` | 上一轮服务没退干净 | `Stop-Process -Id <pid> -Force` 后重跑；配置已改成不复用已有服务 |
| `PAGES_RECUR … chronic=? hist=0` | 只拿到上一轮账本，`pages.hist/` 里没有更早的 | 正常（首次跑完会留下 1 份）；连着几轮还是 0 份，去看 `pages.hist/` 是否被清掉；不要把它读成"没复发" |
| 跨版本第一轮 `gone=0` 且 `new` 变多 | 旧 `index.json` 只有 `unopened` 字符串，没有 `unopened_detail`，被读成空账本 | 0.1.48 起 `ledger_rows()` 两种字段都读；改采集侧读账本的代码时，先确认它读的是 `ledger_rows()` 而不是 `get("unopened_detail")` |
| 采集一行没采就退，退出码 6，`CAPTURE_REFUSED reason=recapture-useless` | 已有账本里同一入口同一原因已经犯过，前馈闸拒采 | 看 `PAGES_PRECHECK` 与 `PRE_STRUCTURAL` 行：那是"该改档案/判据"，不是"再跑一遍"；确要重采加 `-ForceRecapture` |
| `PAGES_PRECHECK verdict=ok ledgers=1` | 只有一轮账本，**没得比**，不是"没复发" | 连着几轮还是 1，去看 `pages.hist/` 是不是被清掉了 |
| `PAGES_OK keys=` 与 `PAGES_UNIQUE key=` 对不上（0.1.55 起不该再发生） | 两处数必须同源；对不上说明有人又加了一个口径 | 看谁在算页数：页数只能来自 `collision_report()["keys"]`，整树签名数是 `sig=`，只作诊断 |
| `PAGES_UNIQUE collide=1` | 两个不同页连增量签名都一样，判据分不开 | 会让覆盖率虚高，已计入 `partial`；去改 `delta_signature` 或 `targets/` 的导航规则，别改这个数 |
| 根页节点数在 155/156 之间摆、`sig=` 跟着跳 | 文档被改过，标题旁多挂一个 `已修改`（标题组还左移 27px）。这是**会话状态**，不是页面身份 | 0.1.51 起档案的 `volatile` 把它排除在签名外；真要看起点脏没脏，看 `PAGES_BASELINE volatile=`。若某个新产品的状态文字没被滤掉，就往 `targets/<n>.json` 的 `volatile` 里加 |
| `CAPTURE_BLOCKED reason=front_refused blocker=<窗口标题>`（退出码 7） | 有窗口压在 SUT 上面并占着前台，连续 3 个入口都点不进去 | 按 `blocker` 处置：系统授权弹窗点一次「允许」永久生效；虚拟机/用户窗口挪开或最小化。最小化不够时把那台机的窗口关掉——**最小化窗口可能继续占着前台句柄** |
| `PAGES_UNOPENED buckets=no_front:12 blockers=Ubuntu 64 位 - VMware Workstation:12` | 前台被点名了。同一症状可能是弹窗、虚拟机、或用户自己的窗口 | 看 `blockers=` 后面的标题，不用再猜；这一行来自 `WindowFromPoint` 判定，不是句柄相等 |
| 屏幕上明明没有东西挡着，却整轮 `no_front` | 前台句柄被一个**已最小化**的窗口占着（Windows 允许），`GetForegroundWindow` 拿不回来 | 0.1.50 起已改判"坐标点上压着谁"，不再看句柄；若仍出现，查 `point_belongs_to` 是否把点判到了别的进程 |
| 采集跑得很慢、每 70 秒一个下拉，但没报错 | 本机同时跑着虚拟机/编译，CPU 被抢；下拉子页**不产 png**，只能按 `.txt` 计数判断进度 | 别拿 png 数当进度（基页才产 png）；看 `at_*` / `*_settle_*` 序号增长 |
| `GATE_FAIL site: 页面用例未全绿`，可报告是旧的 | 端口根本绑不上（`WinError 10013`），webServer 没起来，测试一条没跑 | `netsh int ipv4 show excludedportrange protocol=tcp` 看 8788 是否落在保留段；0.1.47 起会自动换号并打 `site port=…`，不再把环境事故报成页面 bug |
| `EVIDENCE_FAIL reason=sut_changed` | 被测程序被升级/换了目录 | 重跑产品层；**别去改证据里的哈希**，那等于把尺子改了去凑数 |
| `reason=report_mismatch` | 证据是手写的，或报告是上一轮的 | 看 junit mtime 与 `evidence.ts` 是否同一时刻 |
| `reason=stale` | 证据之后动过 watch 清单里的路径 | `git log --oneline <sha>..HEAD -- integrations/products tools/testpoints.py` |
| `PAGES_UNOPENED n=1 buckets=click_miss:1` | 这轮丢了个入口，先别急着重采 | 看 `index.json` 的 `unopened_detail`：`front=false` → 重采必好；`nodes_after<40` → 抬前台重采；`nodes_after==nodes_before` 且 `front=true` → 改定位或判据，重采没用 |
| 同一个入口每轮都进 `unopened`，同一句人话 | 分不出偶发还是结构性 | 0.1.46 起比对 `unopened_detail[].bucket`：两轮同一个 bucket = 结构性；两轮不同 bucket 才算偶发 |
| `PAGES_RECUR structural=1` | 这个入口两轮同一个原因，**重采不会有第二种结果** | 去改 `targets/<n>.json` 或判据；重采只花时间 |
| `PAGES_RECUR judged=false` | `--prev` 没给到，复发根本没判 | 不是"没复发"；看 `test-product` 是否传了 `pages.bak/index.json` |
| `SENSOR trust=false ... f 样本不足` | 判据改动把 f 的样本段切断了 | 看 `STATE 判据段 epoch=`；同一段攒够 3 轮才有结论，别急着读 f |

降级路径（`unopened`）必须留双层记录：`why` 给人读，`bucket/nodes_before/nodes_after/front/attempts` 给下一轮工具读。同一个入口两轮出现、且 `bucket` 相同，才是结构性；两轮不同 `bucket` 才算偶发。只记人话的账本没法回答这个区别，而它决定"要不要花 20 分钟重采"。

**"还犯不犯"要看两轮**：`PAGES_RECUR` 只比同名的入口——同名同 `bucket` = `structural`（重采无用，改档案/判据），同名不同 `bucket` = `flaky`（真偶发），上轮有这轮没有 = `gone`（自己好了，是偶发最硬的证据）。`judged=false` 表示根本没比，不许读成 0。旧格式账本（字符串 `unopened`）会被读回来标 `legacy`：两轮都丢了但同因未判，`prev_legacy=N` 会写进同一条判决——**读不懂的格式不能当空**。

## 6. 交付物（缺一样就是没做完）

- `targets/<n>.json` —— 产品差异只在这份档案里
- `draft/integrations/<n>/pages/` —— 每页 `raw.json` / `model.txt` / `png` / `overlay.png` + `index.json` + `pages.md`
- `docs/plans/<n>-pages.md` —— 页面矩阵、逐页测试点、覆盖缺口、跑法
- `integrations/products/<n>/test_<n>_pages.py` —— 套件，每条用例自己收尾（`finally` 里关）
- `draft/reports/<n>-product.xml|html|evidence.json` —— 本轮报告 + 证据（带 `sut` 与 `dirty`）
- 末行 `PRODUCT_PASS ... leftover=0`，且 `Get-Process` 里没有本次新起的实例
- 门禁 `RELEASE_READY: YES`，且 evidence 行带 `cross=report+ledger+trend`

## 7. 细节在哪

- 命令、参数、产物位置：`docs/TARGETS.md`、`docs/INTEGRATIONS.md`、`docs/CASE.md`、`docs/DESKTOP.md`、`docs/MCP.md`
- 每条坑的现象 / 根因 / 做法（含三条已证伪、别再试的方案）：在 `desktop-app-probe` skill 的 `references/pitfalls.md`
- 质量口径与判据演进（每一条为什么加、加了之后改变了什么决策）：`docs/QUALITY-CONTROL.md`
- 控制卡（谁的目标、谁的传感器、什么阈值、什么动作）：`docs/CONTROL-CARD.md`
- 发版五步与"顺序不能倒"的完整版：`docs/OPERATIONS.md`
- 一次真实交付的完整时间线与数据：`docs/plans/cad-pages.md` + 本文档的"CAD 那一轮"一节
- 输入后端差异（UIA / WebView2 / 坐标点击）：`docs/INPUT-BACKENDS.md`

## 8. CAD 那一轮（拿来对照"完成"长什么样）

目标 `C:\Users\Administrator\AppData\Local\CAD\cad.exe`（Tauri + WebView2，类 AutoCAD 界面）。

- depth 从 6 试到 **14** 才穿到 DOM 层（6 只有 WebView2 壳），根页 156 节点；写进档案。
- identity 用 `rb-body`（class=`ribbon-panel`）：所有页面都有，比节点数可靠。
- `targets/cad.json` 的 `env` 必须带 `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--force-renderer-accessibility`，否则没有 DOM 层节点。
- 全量采集 24 页：`tabs 6/6`、`ribbon_subs 12/12`、`status_subs 3/3`、`panels 2/2`，`partial=false`、`unopened=0`、`skipped={}`；签名 uniq 16（两页同签名属正常）；图标按钮 tips 102 got / 0 none。
- 各页节点数：开始 156 / 插入 85 / 注释 100 / 视图 102 / 管理 89 / 输出 83；下拉页 93–161。
- 29 个测试点、套件 12 条 `TOGGLES`；回归 `PRODUCT_PASS target=cad passed=29 pages=24 points=29 leftover=0`。
- 同一套件在这台机器上的耗时随环境变过 617s → 1758s → 1944s，产品行为没变——**所以时长要带归因读**，不能当性能回归。

两个容易搞错的结构判断：

- 标签页只有 6 个（`rbtab-home|insert|annotate|view|manage|output`）。**没有"绘制""修改"标签页**——它们是功能区**面板标题** `rb-panel-title has-more`，点开是一整列命令。
- 面板里 17 个只画图标的按钮（class 带 `icon-only`）名字里没有内容，命令名与快捷键只在悬停气泡里（`删除 命令：ERASE (E)`）。