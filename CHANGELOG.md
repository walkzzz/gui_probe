# 变更记录

版本真值只有一处：`moon.mod` 的 `version`。`shared/version.mbt` 由 `scripts/sync-version.ps1` 生成，禁止手改；本文件的 `[版本]` 标题由 `scripts/sync-version.ps1 -Check` 校验。

## 版本策略（0.1.x）

- 项目处在 `0.1.x`：接口仍在成形，**允许不兼容调整**，但每次调整必须在下面留一条记录，并写清"改了什么、为什么"。
- `0.1.x` 的第三位只在"可发布"时递增：门禁（`release-ready`）全绿才允许 bump，不允许先 bump 再修。
- 同一版本号只对应一个提交；不改历史条目，新增就加新条目。
- 不预支大版本号：没有真实的破坏性变更就不写 `0.2.0`。

## [0.1.54] - 2026-12-17

P46：归因错了，账本不会自己回头——新判据只对新缺陷生效，等于没生效。

0.1.53 把"前台被自己人抢"判成 `test-infra` 之后，回头看真账本：`D-018/D-021/D-022/D-023` 四条仍写着 `kind=product`。原因是 `update_defects` 只在**同一条用例再次失败**时重判 kind——它们不再失败，也就永远不会被重新看一遍。open 数、severity 分布、`top_defects` 全在被旧结论牵着走，要挂到滚动窗口把它们淘汰为止（f 的窗口 5 轮）。

- `tools/quality.py` 新增 `reclassify_defects(ledger, now)`：每轮按**当前**判据重判存量缺陷的 kind，追加 `kind_rev`（时间 / 原判 / 依据），`kinds_seen` 里保留它曾被告成的每一种。输出 `LEDGER_RECLASSIFIED n=` 与逐条 `LEDGER_REV D-021 product→test-infra（形态=front_self，占用者=自进程）`。
- 真账本实测：`n=4` —— `D-018` 归 `no_front`、`D-021/022/023` 归 `front_self` 且指出占用者是自己人；`D-024`（`why=click_no_layer`）**原样留在产品侧**，这正是 0.1.53 定的边界：点空了可能是真点错地方，不许靠归类洗掉。再跑一次无输出（幂等）。

**第一版写错了一次，被真账本当场驳回**：初版只订正"未修"（open/reopened）的记录，理由是"`fixed` 是历史，改它等于篡改账本"。可那 4 条假缺陷在下一轮全绿时就已经被标成 `fixed` 了——按这个规则，错归因会被永久封存，功能等于没用。

改对之后的分界是：**归因是解释，不是事实**。"何时失败、失败几次、原话是什么、现在什么状态"是事实，一个字不动；"这是谁的责任"是解释，解释错了就该改，但要把原判和依据一起留下。所以 `kind_rev` 是追加而不是覆盖，`kinds_seen` 里那条 `product` 也不删。

三条边界（都是为了"不许把订正变成又一次猜"）：只订正**能定性的**（形态落在 `INFRA_BUCKETS` 才动，判不出来宁可继续错）；方向只有一个（product/unknown → infra，绝不把 infra 翻回 product——那需要人看）；`kind_locked` 不动（脚本猜不过人，也不该越过人）。

**同版：解释器的地址不是身份。** 这一版开工时整条流水线突然一起 `ADMIT_FAIL reason=python-missing`，而代码一行没动——`sandbox_runtime\bases\<hash>\python\python.exe` 这个绝对路径被写死在 6 个脚本里，平台重建运行时目录名就换了。仪器换了插头，尺子就读不出数。

- 新增 `scripts/_python.ps1`：`GP_PYTHON`（人指定的）→ PATH 上的 `python` → `bases\*` 倒序兜底；判据不是"文件存在"，而是**真能 import 需要的模块**（装不上依赖的解释器和没有解释器等价，只是失败得更晚）。
- `test-product / test-gui / check-shadow / preflight / new-target / integrations-accept / release-ready / store-artifacts` 全部改走它；失败时把每个候选与原因打出来（`tried=…`），别让人猜。
- 契约测试 3 条（`test_python_resolution.py`）：脚本里不许出现写死的运行时路径、解析器必须按"能 import"判、关键脚本必须走统一解析。

实测：`112 passed`（104 + 8 重判 + 3 解析）。

诚实边界：`LEDGER_REV` 只能订正"原话里还留着形态证据"的记录。更早的账本只有归一化后的 `signature`，若当时截断到 200 字符之外的部分正好含 `own=`，就判不出来——这类会原样留着，不会被动。

## [0.1.53] - 2026-12-14

P45：红灯归因错了——前台被我自己的终端抢走，被记成产品缺陷。

0.1.52 第一轮证据跑出 `4 failed, 25 passed`，四条消息都是同一句：

```
gpkit.gp.ProbeError: click_at 抬不起前台（管理员: Windows PowerShell 占着），拒绝盲点
```

是我在套件跑的时候在同一台机器上敲命令，把前台抢走了。采集层的判断是对的——前台不是被测程序，就不按坐标盲点，宁可红也不假绿。**错的是下一层**：质量工具把这 4 条记成 `QUALITY product=4 defects_new=4 severity major=1 minor=3`，于是我的终端变成了产品身上的一个 major 缺陷。第二轮全程不碰机器，29/29 全绿，同 4 条又被记成"不稳定用例"。

这就是"指标没有改变任何决策"的典型：读数变了，处置没变，反而往缺陷账本里灌了 4 条假账。

- 新增 `integrations/gpkit/windowmarks.py`：`SELF_WINDOW_MARKERS`（powershell/pwsh/命令提示符/windows terminal/conhost/gui-probe/probe-run…）+ `is_self_window_title()`。**采集层与度量层共用同一份特征表**，各写一份迟早对不上。空标题一律不算自己人。
- `tools/quality.py` 新增两个桶：`front_refused`（拒绝盲点，前台被别的窗口占着）与 `front_self`（占着的是我自己人）。`INFRA_BUCKETS` 是冻结集合，命中即判 `test-infra`；`click_no_layer` **故意不进**这个集合——那可能是真点错了地方，不能靠归类洗掉。
- `classify_kind()` 改成**先认形态再判归属**：先 `failure_bucket()`，落在 `INFRA_BUCKETS` 就判 infra 并写明 `形态=<bucket>（<owner>）`，再退回旧的子串匹配，最后才是 product。旧顺序是"先看关键词"，于是同一句消息的归属取决于哪个关键词先被匹配到。
- 采集层不再靠事后猜标题：`gp.py` 新增 `blocker_is_own_console()`（`GetForegroundWindow() == GetConsoleWindow()`），挡我的是不是我自己的控制台，**当时就知道**，写进异常消息 `own=1`。质量层先读 `own=`，没有这个字段的老消息才退回标题特征。**归因证据要在事发时留下，不能靠事后从文案里猜。**
- `yield_own_console()`：只在"挡我的是本进程自己的控制台"时把自己最小化（`ShowWindow(SW_MINIMIZE)`），别人的窗口一概不碰——观测者没有资格动别人的桌面。同类标题但不属于本进程的，只记 `self-title`，不动手。
- 契约测试 10 条（`test_defect_attribution.py`），真机消息原样留样：`own=` 压过标题、老消息无 `own` 退回标题、两种前台红都判 infra、`why=no_front` 同样 infra、`click_no_layer` 仍判 product、普通断言仍 product。

**同版修掉一个一直没被跑到的崩溃**：`main()` 里 `top` 一个名字两处用——第一处是"最该先看的三条产品缺陷"，第二处是"f 的形态前三"。第二处只在 **f 刚好攒够 3 轮且非零** 时才赋值，于是它把第一处覆盖成元组列表，后面 `for d in top:` 当字典用，抛 `AttributeError: 'tuple' object has no attribute 'get'`。也就是说：这条打印路径在真机上**从来没被执行过**，第一次走到就崩。0.1.52 的 f 是 `n=2/3`（未 ready），恰好绕开了它。

- 两个名字分开（`top_defects` / `fb_top`），并把这条链纳入测试：新增 `integrations/pytest/test_quality_report.py`，造一份最小账本（同判据段 3 轮、一条用例既过又挂）让 f 进入 ready 且非零，把 `main()` 跑到底，断言退出码 0。**负向验过**：把两个名字都退回 `top`，这条测试立刻红在 `quality.py:934`；改回来就绿。
- 教训记进判据第 36 条：**报告生成路径也属于"要被真跑一次"的东西**。测试只盖到计算、不盖到打印，等于把最外层那一步留给运气。

实测：`104 passed`（93 + 10 归因 + 1 报告链）。归因口径的两条真消息在测试里原样保留，改文案会红。

诚实边界：`own=` 只认"本进程自己的控制台窗口"。若抢前台的是另一个 PowerShell（不是我启动的）、或是 IDE 的集成终端、或是任何别的应用，采集层仍然只会"拒绝盲点"而不会让开，质量层只能靠标题特征判 infra——这类窗口**一律不碰**，宁可让这一轮红着等人来看。识别"谁抢的"不是探针该有的权力，说清"不是我干的"才是。

## [0.1.52] - 2026-12-12

P44：没报错，不等于跑的是我的代码。

线索是一句反复出现的噪声：从 `draft/_exp` 目录跑任何 Python，stdout 头两行永远是

```
old uniq 17  new uniq 17
old groups: [...]
```

查过四轮都记成"草稿目录噪声，来源不明"。这一版把它钉死了：那里有个草稿脚本叫 `grp.py`，而 `grp` 是标准库模块名（POSIX 组数据库）。`pathlib` 的 `_local.py` 在 Windows 上也会去 `import grp`，命中这个文件——于是**每个从这个目录启动的进程都执行了那段草稿代码**，`pages.hist` 为空时还会 `IndexError` 直接崩掉。

这类错误最难查的地方在于它**长得像工具自己的输出**：不抛错、不中断、格式还挺像。

- 改名让开（`grp.py` → `uniq_compare.py`），先把噪声消掉——但改名只是止血。
- 新增第 13 项门禁 `shadow`：`tools/check_shadow.py` + `scripts/check-shadow.ps1`。仓库里不许有与 `sys.stdlib_module_names` 同名的 `.py` 或带 `__init__.py` 的包目录；草稿区只打 `SHADOW_WARN`，不拦发版；以 `_` 开头是有意让开（`_grp.py` 不算撞）；确有正当理由必须进 `ALLOW` 并写理由。
- 三条路径都验过：正常 `SHADOW_OK` 退出 0；仓库里放一个 `tools/grp.py` → `SHADOW_FAIL n=1` 指出路径、退出 1；草稿区放 `draft/_exp/grp.py` → 只 `SHADOW_WARN`、退出 0。`draft` 从"必须失败"的那一遍里排除，否则同一处撞名会同时算失败和警告，读的人分不清该不该拦。
- 契约测试 7 条（86 → 93）：模块/包两种形态、`__init__.py` 有无的区别、`_` 前缀豁免、`ALLOW` 必须显式、缓存目录跳过。其中一条专门钉 `STDLIB` 表本身不许退化成空集——表空了这条门禁会永远绿。

**同版把一个假设验掉了**：窗口尺寸会不会也冒充页面身份？同一进程、同一文档，把窗口在 1688×989 / 1280×800 / 1100×700 / 900×620 之间来回改（4 次改尺寸、5 次快照），根页始终 **155 节点、签名 `c51e0b235145`**，唯一签名数 1。结论：尺寸只影响布局，不进控件树，因此不需要为"窗口多大"设准入条件。`index.json` 记 `rect` 只是让证据能说清当时的起点。

实测：`SHADOW_OK checked=C:\forGUI\gui-probe warn=0 allow=0`；门禁从十二项变十三项，`deny-warn / version / sleep / md-links / control-card / bridge / tests / **shadow** / evidence / preflight / coverage / site / replay`。

诚实边界：这条门禁只扫**文件名**，扫不出"同名但不在导入路径上"之外的注入方式（`PYTHONPATH`、`.pth` 文件、`sitecustomize.py` 都能干同样的事）。它拦的是本机最常见的那一种；真按恶意算，静态扫描永远不够。

## [0.1.51] - 2026-12-11

P43：同一个页面的两个状态，不是两个页面。

0.1.50 收尾时留下的那个抖：根页节点数在 155/156 之间摆，`PAGES_UNIQUE` 里的 `sig=` 也跟着在 17/18 之间跳。上一版把它记成"待查"，这一版查清了——**证据是集合差**：拿历史资产 `pages.bad/00_root_2.txt`（156 节点）减当前 `pages/00_root_*.txt`（155 节点），只多一个节点：

```
e…|Text|Text|已修改|Text||963,92,997,107
```

同时 `Text 图形 1` 的 bounds 从 `941,88,977,107` 变成 `914,88,949,107`——整个标题组左移 27px，因为它身边多了一个"已修改"。也就是说：**文档被改过之后，产品在标题栏里挂了一个状态标记**。连续 10 次快照（同一份干净文档）稳定 155 节点 / `c51e0b235145`；脏文档是 156 / `f30fcbc33f77`，加上过滤后两边都回到 `c51e0b235145`。

这不是渲染残留，是**身份口径**把"这一页此刻的状态"算进了"这一页是谁"。后果不只是数字难看：`docs/plans/*.md` 里"结构签名 N 种"跟着跳，`uniq` 时 23 时 24，读报告的人会以为是采集不稳。

- `gpkit.page.signature(text, ignore=())`：签名时跳过 `ignore` 里的节点名。**坐标本来就不进签名**（签名只取 类型+稳定标识 三元组），所以左移 27px 不需要特殊处理，真正要多做一步的只有那个文字节点。
- `Target.volatile`（默认空）：由 `targets/cad.json` 声明 `["已修改", "Modified", "未保存"]`。**产品知识留给档案**，`gpkit` 里不写产品专名——这是全工具链的既有分工。
- `tools/pages.py`：22 处签名调用统一走本地 `S()`（`signature(text, ignore=_VOLATILE)`），口径只在这里拼一次；`main()` 从档案灌值。
- `index.json` 增 `volatile` 段；`tools/testpoints.py` 从账本读，并把同一份名单作为字面量写进**生成的套件**。原因是踩过的坑：生成物跑在独立进程里，拿不到采集进程的内存状态——用模块级全局变量传口径，采集时 A、断言时 B，签名一定会对不上。**口径要随产物一起落地。**
- 采集起点也记一笔：`PAGES_BASELINE nodes=155 volatile=已修改 ignore=3`。签名已经滤掉它了，但"这一轮从脏文档出发"是事实，账本得如实写——否则同一条证据换个起点重跑就对不上。

没走的那条路：**采集前先把文档复位（新建/关闭脏文档）**。它能让起点永远干净，但它本身是一次写操作、会改 `doctabs` 的结构，等于用"改被测对象"换"少一个过滤项"。观测者不该为了好数而动手改被观测的东西。

实测：155 与 156 两份真样本，`signature` 原样算出 `c51e0b235145` / `f30fcbc33f77`，加 `ignore=["已修改"]` 后**同一个值** `c51e0b235145`。契约测试 84 → 85（不滤=两页、滤后同签名、空名单不改老行为、名单不命中不许误伤）。

诚实边界：`volatile` 是**产品知识**，工具自己认不出哪个节点是状态文字，名单错了会把真差异滤掉。所以它只允许放"状态文字"，不放控件名；并且有契约测试钉住"名单没命中时签名与不传完全一致"。当前只有 CAD 一家有真值，别的产品接入时要自己填——空列表就是老行为。

## [0.1.50] - 2026-12-11

P41：同一个键既会多算一页，也会少算一页——那它就不是"页面身份"。

上一版收尾时看到的抖动：根页节点数在 155/156 之间摆，`capture pages=24 uniq=24` 与 `uniq=23` 交替出现，`docs/plans/*.md` 里"结构签名 N 种"跟着跳。查下来不是采集坏了，是**计数口径**本身有两个方向的问题：

- 根页与"开始"标签页是同一页（`dedup` 已经指向对方），整树签名一模一样 → 同一页被数成两页；
- 同一个父页下结构相同的几个下拉（CAD 的 `rb-sm-arrow`），整树签名也一模一样 → 不同页被并成一页。

一个键两头都错，它就不该被当成身份。`gpkit.page.page_key()` 给出二级键：**有增量签名就用（父页, 增量），没有才退回整树签名**。

- `collision_report()` 按二级键归类，把重复拆成两种：组内有 `dedup` 关系的 → `expected`（本来就是同一页）；**没有任何 dedup 关系、键却完全相同** → `collide`（判据分不开两个不同的页）。
- `collide` 计入 `partial`。理由：它会让覆盖率看起来比实际更全——两页算一页，等于凭空多出一个"已验证"。少报一页是缺口，多报一页是假绿。
- 采集末尾多打一行 `PAGES_UNIQUE pages=24 key=23 sig=17 collide=0 expected=1`。三个数回答三件不同的事：采了几个入口 / 二级键分得开几页 / 整树签名分得开几页。只报一个，读的人会以为它等于"产品有几页"。
- `index.json` 增 `unique` 段；`docs/plans/*.md` 的覆盖缺口里，"N 页与其它页结构签名重复，**需要人工确认**"换成工具自己的结论——`collide` 时报出是哪几组，`expected` 时直接写"是同一页（dedup 已指向对方），不重复计覆盖"。**"需要人工确认"不是判据**，它就是缺判据。

该版实测（真账本）：`PAGES_UNIQUE pages=24 key=23 sig=17 collide=0 expected=1`；缺口里那行从"需要人工确认是否同一页"变成"1 页与别的入口是同一页（dedup 已指向对方），不重复计覆盖"。契约测试 78 → 83。

诚实边界：`collide` 在当前 CAD 上是 0，说明现有的 12 个下拉确实被增量签名分开了；这一条同样只有构造用例验过正向，"真撞车"还没在真机出现过。另外 `uniq`（PAGES_OK 里那个数）仍是旧口径，为了不打断既有日志解析没有改，两套数并存时**以 `PAGES_UNIQUE` 为准**。

P42（同版补）：前台被谁挡住，是"这次采集能不能成立"的第一个判据。

这一版在真机上连撞三次同一个症状：`capture pages=11`、`PAGES_UNOPENED n=12 buckets=no_front:12`。工具说了"抬不起前台"，但**没说是谁挡的**——第一次是 Windows 防火墙的 `server.exe` 授权弹窗，第二次是 VMware Workstation 的虚拟机窗口。两种挡法处置完全不同（前者等人点一次"允许"，后者要挪开窗口），却都只报一个 `no_front`。

- `Probe.foreground_title()`：抬前台被拒时读一次前台窗口标题，挂在诊断的 `blocked_by` 上，一路传到账本。`PAGES_UNOPENED` 多一段 `blockers=<标题>:<次数>`；不知道是谁挡的就不编，宁可不打这一段。
- `tools/tap.py` 判"能不能点"改成看**那个坐标上压着谁**（`WindowFromPoint` → 属主 pid），不再只看 `GetForegroundWindow() == hwnd`。这条是被真机逼出来的：Windows 允许一个**已最小化**的窗口继续占着前台句柄（实测 VMware 最小化后 `GetForegroundWindow` 仍是它），前台锁于是永远解不开，整轮判 `no_front`——屏幕明明是空的。
- 连抬两次仍拿不到前台就**拒绝盲点**，直接报错。原来会硬点：坐标落到压在上面的窗口上，实测点进 VMware 的虚拟机窗口，把前台彻底抢走——越点越糟。
- 连续 3 个入口 `no_front` → 采集提前收尾，打 `PAGES_BLOCKED reason=front_refused blocker="<标题>"`（退出码 7），由 `test-product.ps1` 翻成 `CAPTURE_BLOCKED` 并把旧资产放回去。理由和 0.1.49 一样：判据的作用是别把 20 分钟花在已知没意义的事上。

**同版修掉的两个账本时序 bug**（都是"同一轮被读成两轮/一次"）：

- 轮转把**当前**账本复制进 `pages.hist/`，而这次采集的"上一轮"正是它 → `precheck` 判 `structural=12` 成立、当场拒采。改法是把归档挪到**采集成功之后**：采集期间 `.bak` 承担"上一轮"，`.hist` 只放比它更早的轮次。
- 拒采回滚时采集已经建了空的 out 目录，`Move-Item .bak → pages` 于是把 `.bak` 塞进它里面（`pages/pages.bak/index.json`），"恢复"变成"埋起来"，下一轮连账本都找不到。回滚前先清掉没有 `index.json` 的 out 目录。

实测（真机）：防火墙弹窗那轮 `PAGES_UNOPENED n=12 buckets=no_front:12`；加 `blockers=` 后同一症状 3 个入口即收尾，`CAPTURE_BLOCKED target=cad reason=front_refused blocker=Ubuntu 64 位 - VMware Workstation`，整轮从 25 分钟缩到 10 分钟且**说清了是谁**。契约测试 83 → 84。

诚实边界：`blockers=` 只在真机三例上出现过（防火墙、VMware、以及一次用户前台窗口），没有稳定复现手段，因此没有对应的构造用例——这条的回归保护只有"字段在、聚合对"那一条契约测试。"连击 3 次"这个阈值是拍的：3 个不同入口同因才算结构性，2 个可能是同一面板的连带。

## [0.1.49] - 2026-12-11

P40：判决发生在动作之后，等于没有判决。

`structural` / `chronic` 是"重采没用"的结论，可它们都是**采完** 25 分钟才算出来的。判据再准，那 25 分钟也已经花掉了——反馈的延迟大于被控对象的动作周期，这个回路本来就不该叫闭环。所以这一版把判决挪到动作之前：拿**已有的**账本，在启动被测程序之前先算一次"这次再采值不值"。

- `gpkit.page.precheck_of(ledgers, window=4)`：从新到旧读账本，`ledgers[0]` 是最近一轮。已有账本里同入口同 `bucket` 已经犯过（`structural` 或 `chronic`）→ `verdict=refuse`；同入口换了原因 → `ok`（真偶发，重采有意义）；没有账本 → `unknown`（不许当"可以随便采"）。
- `tools/pages.py` 新增 `--precheck <index.json>` 与 `--force`：拒采时打 `PAGES_PRECHECK verdict=refuse`、逐条 `PRE_STRUCTURAL <入口> bucket=<原因>`、再一行 `PAGES_PRECHECK_STOP`，**以退出码 6 返回，不启动被测程序**。加 `--force` 则打 `PAGES_PRECHECK_FORCED` 放行，并写明"采完照样是同一个结论"。
- `test-product.ps1` 新增 `-ForceRecapture`，并把拒采翻译成独立结论 `CAPTURE_REFUSED reason=recapture-useless`（退出码 6），同时把旧资产挪回去。**不并进 `HARNESS_FAIL`**：那会把人引去查控件树，而该改的是档案或判据。
- `PAGES_PRECHECK` 一律转述到日志（含 `ledgers=N`）。只有一轮账本时它写的是"没得比"，不是"没复发"。

该版实测（不启动被测程序，三条路径各走一遍）：无账本 → `verdict=unknown`、放行；同因复发 → `rc=6`，`PAGES_PRECHECK_STOP` 拦在启动之前；`--force` → `PAGES_PRECHECK_FORCED` 放行（用一个不存在的 exe 让它立刻失败，证明闸门确实让开，而不必真等 25 分钟）。契约测试 73 → 78。

诚实边界：`--force` 之后"照样采完"这一段没有真跑过，只验到"闸门让开"；`precheck` 的拒绝也只由构造账本触发过，本机还没有真实的同因复发事件。它挡住的是"我知道它是老问题，还要再跑一遍"这个动作，不是"偶发"。

## [0.1.48] - 2026-12-11

P39：微分够了，缺积分——"隔一轮又犯"也是复发。

0.1.47 拿相邻两轮做差分，能回答"这次是不是又犯了同一个错"。它回答不了另一件事：这个入口是不是**反复**在犯。第 1 轮丢、第 2 轮好、第 3 轮又丢，在 0.1.47 的账上是 `new`（新问题），处置就等于"再跑一遍看看"——而它是第三次了。

- `gpkit.page.recur_window_of(cur, prevs, window=4)`：相邻两轮照旧判 `structural` / `flaky` / `new` / `gone`；更早几轮补 `chronic`（同入口、同 bucket、更早账本里也犯过）。已判 `structural` 的不再计入 `chronic`——一条病不给两份判决，否则读的人要自己决定信哪条。
- **三态不合并**：`judged=false`（没上一轮）/ `hist_judged=false`（没更早账本，输出 `chronic=? hist=0`）/ 两者都有。只给一轮账本时报 `chronic=0` 就是假绿：那个 0 是"没查过"。
- 采集加 `--hist` / `--window`；`test-product.ps1` 每轮把旧 `index.json` 留一份到 `pages.hist/`，只留最近 3 份。**这是查复发用的，不是备份**：留得越多，"窗口里犯过几次"这个数越说不清。
- `index.json` 的 `unopened_recur` 增 `chronic` / `hist_rounds` / `hist_judged` / `history`；`pages.md` 直接写处置（隔轮复发："不是新问题，改档案比再跑一次有用"）。
- 控制卡 R5 的判据与传感同步到 `chronic`。

**又撞上同一种坑**：采集读账本时只读 `unopened_detail`，而 0.1.46 之前的 `index.json` 只有人话 `unopened`——旧账本一律读成空。0.1.47 已经在 `_norm_unopened` 里处理了旧**格式**，却没处理旧**字段**，于是跨版本第一轮会看到"上轮什么问题都没有"：`gone` 判不出来，`new` 判错，比不判更糟。新增 `ledger_rows()` 统一两读，`prev` 与 `hist` 都走它。

该版实测：真账本窗口（`pages.bad8` 作上一轮，`pages.bad3` / `pages.bad` 作更早）→ `PAGES_RECUR structural=0 flaky=0 new=0 gone=1 chronic=0 hist=2`，`gone` 是 `开始 / 绘制`，和当年真丢的入口对上；旧格式没有 bucket，`chronic` 一律不判。构造账本验了判的方向（隔轮同因 → `chronic=1`；相邻不同因 + 更早同因 → `flaky` 与 `chronic` 同时成立）。契约测试 68 → 73。

诚实边界：`chronic` 的正向判决只有构造账本验过，没在真事件里出现过——本机这两轮采集 `unopened=0`，没有真丢的入口可供复发。得到第一个真的隔轮复发，才算是这条判据被真事件验过。

## [0.1.47] - 2026-12-10

P38：知道"是哪种"了，还是不知道"还犯不犯"。

0.1.46 把每个丢掉的入口归了因（`click_miss` / `click_no_layer` / `tree_collapsed` / `no_front` …），但账本只活在当轮：`index.json` 每轮被覆盖，上一轮的原因没人比。于是"这次要不要重采"仍然靠记忆，而记忆最容易给出的答案是"再跑一遍试试"——同一原因复发时，重采不改变任何输入，只花 20 分钟。

判据只有两条，且**只比同名的入口**：

- 同名 + 同 bucket → `structural`：同一个原因连着两轮，重采不会有第二种结果，去改 `targets/` 或判据；
- 同名 + 不同 bucket → `flaky`：现象一样原因不同，这才是偶发，重采有意义；
- 上轮有、这轮没有 → `gone`：自己好了，这是"偶发"最硬的证据，不能丢。

- `gpkit.page.recur_of(cur, prev)` 比两份 `unopened_detail`；`recur_summary()` 打一行 `PAGES_RECUR structural=… flaky=… new=… gone=…`。
- 采集新增 `--prev`（上一轮的 `index.json`）。`test-product.ps1` 自动传 `pages.bak/index.json`——旧资产本来就在那儿，不额外造文件。
- `index.json` 增 `unopened_recur`，并把 `prev` 路径记进去：过几轮要能回答"这个判决是拿哪份账本比的"。
- `pages.md` 直接写处置：结构性复发标"重采不会有第二种结果"，偶发标"重采一次有意义"。
- 三态不合并：`judged=false`（没给账本）/ `structural=0`（给了、确实没复发）/ `new=1`（这轮才出现）。把"没法判"印成 0 就是假绿。

契约测试 63 → 66。

**当场抓到一次自己的假绿**：写完拿真实历史账本试，`pages.bad8` 里有 1 条真丢了的人话记录，比对结果是 `gone=0`——因为 0.1.46 之前的 `unopened` 是字符串、不是 dict，被当成空读掉了。看着像"上轮很干净"，正是这一版要防的那种假绿。

- `_norm_unopened()` 读两种格式：字符串按 `"kind: label（why）"` 拆回 dict，标 `legacy=True`。
- `legacy` 只参与 `gone` 与"两轮都有"，**不参与 structural/flaky**：上轮没有 bucket，硬判"同一个原因"是编的。两边都是 `unknown` 时同样不判（`prev_legacy=N` 写在同一条判决里）。
- 复测真实 `pages.bad` / `pages.bad3` / `pages.bad8`：`gone=0` / `gone=2` / `gone=1`，与当年实际丢的入口一一对上。

契约测试 66 → 68。

**发版时又被环境打了一巴掌**：门禁 `site` 红了两次，`GATE_FAIL site: 页面用例未全绿`，可页面用例一条都没跑。原因是 `8788` 这个端口号这一段被系统保留了（`netsh int ipv4 show excludedportrange` 里 `8711–8810` 是 Hyper-V/WinNAT 抓走的动态段），`python -m http.server` 绑上去报 `WinError 10013`，Playwright 的 webServer 起不来，报告还是上一轮的。

- `check-site.ps1` 先区分两种"端口不可用"：有人 LISTEN（上一轮残留，会测到旧页面）→ 仍然失败并让人杀掉；受系统保留/绑定失败 → **换号继续**（`8811…`、`9102…` 依次试），并打一行 `site port=8811（8788 不可绑…这不是页面问题）`。
- 端口经 `SITE_PORT` 传给 `playwright.config.mjs` 与 `serve.mjs`，不再写死。
- 这一条的价值不在"修好了"，在于**它把环境事故和页面 bug 分开了**：原来两者报的是同一句话，人只能去翻 playwright 报告才发现页面测试根本没跑。

边界：`recur_of` 只看**相邻两轮**，看不出"隔一轮又犯"（需要保留多轮 `unopened_detail` 才能做，`draft/` 现在只留上一轮）。这条写在这里，不写进"已解决"。

## [0.1.46] - 2026-12-10

P37：采集丢一个入口，账本只留下一句人话。

`绘制` 这类入口偶发点不开（0.1.36 修过一轮，仍会零星出现）。发生时 `index.json` 里只有一行 `ribbon_subs: 开始 / 绘制（点了没变化：…）`，`partial=true`，24 页资产作废，只能整轮重采。连续两轮出现同样一句，也分不出**是不是同一个原因**——而"重采会不会好"完全取决于这个区别：

- 没点到（`click_miss`）：坐标/定位问题，重采大概还是错；
- 层没开（`click_no_layer`）：判据太紧或真不弹层，重采没用，该改判据；
- 树塌了（`tree_collapsed`）：WebView2 掉层，重采+抬前台能救；
- 不在前台（`no_front`）：干扰，重采必好。

同一句人话把四种事压成了一个字符串，于是每一轮都只能从零猜。

- `click_node` 把每次点击的形态记成与产品层 junit 同格式的元组（`added/removed/changed/nodes/same_sig/front/blind`），失败时连同前后节点数挂到异常的 `diag` 属性上；消息本身仍然人读得懂，不用改。
- `try_click` 返回三元组 `(ok, why, diag)`。九个调用点全部改成 `note_unopened(...)`，账本元素从 `(kind, label)` 二元组变成带字段的 dict。
- `index.json` 新增 `unopened_detail`（`kind/label/why/bucket/nodes_before/nodes_after/front/attempts`）。`unopened` 仍保留原样的人话列表——`quality.py` 的 `sensor_trust` 和 `testpoints.py` 读的是它，不动下游。
- 采集结束打一行 `PAGES_UNOPENED n=3 buckets=click_miss:2 locate_fail:1`，按原因排序而不是按入口。扫日志就能决定"重采还是改判据"。
- 归因词典 `gpkit.page.unopened_bucket()`：有形态元组只认元组，没有才退回读消息。前四个名字与 `quality.py` 的 `BUCKET_*` 同名，契约测试守住（不许账本维护两套词）。
- `test-product.ps1` 把这一行原样转出来（0 条也转）：以前采集的 stdout 只有失败时才整段回显，于是 `partial=true` 时人只看得到"采不全"，看不到原因。

边界说清楚：这一版**不承诺偶发不再发生**。它承诺的是下次真发生时，账本能立刻回答"是哪种"，以及"上一轮那个同名入口是不是同一个原因"。传感器先装，数据等真事件。

同样说清楚：本轮真实采集是 `n=0`（`partial=false`，24 页齐），所以"失败时那条记录长什么样"**没有被真事件验过**。验过的是两半各自的行为——`unopened_summary()` 对空/多原因的生成、以及 PowerShell 对 `PAGES_UNOPENED` 行的提取。不把"两半都通"说成"端到端验过"。

契约测试 60 → 63。

## [0.1.45] - 2026-12-10

P36：判据只躺在 references 里，等于没有。

0.1.33–0.1.44 加了十二个判据（f 分段、节点数不是健康判据、归因分桶、证据的三问、时长归因、能力线、产物对账）。它们全写在 `references/pitfalls.md`（现 43 条）里，而主流程 `SKILL.md` 停在 0.1.32 附近——**照主流程做的人，一个都碰不到**。坑清单是给人查的，主流程是给人照着做的；只更新前者，等于把知识存进了一个没人打开的抽屉。

- 流水线七步 → 八步。第 8 步是门禁，判据写死为"十二项全 PASS，且 evidence 行带 `cross=report+ledger+trend`"。没有这一步，产品层跑绿就等于做完了。
- 新增 §3「绿灯要能自证：四个问题、一次对账」：验的是哪版代码 / 哪个程序 / 之后动过没有 / 是不是这次跑的。前三问的答案在 `evidence.json` 自己身上，第四问必须去产物里找——这是唯一能挡"照字段手写一份"的判据。
- 发版五步与"顺序不能倒"写进主流程，并写明倒过来的后果：证据的 `sha` 指向旧 HEAD，实际跑的是"HEAD + 没入库的改动"。
- 假象清单 +5 行、症状表 +4 行：`sut_changed` / `report_mismatch` / `stale` / `f 样本不足` 怎么读；"时长涨 3 倍多半是环境""一直与基线一致可能是基线漂了"。
- 交付物加上 `evidence.json` 与 `cross=` 判据。
- 仓库副本 `docs/PROBE-PLAYBOOK.md` 同步（约定以仓库那份为准）。

`SKILL.md` 118 行，`quick_validate` 通过；references 保持一层，不新增文件。

## [0.1.44] - 2026-12-09

P35：证据能防"过期"，防不了"照字段写一份"。

0.1.40–0.1.43 把证据做得越来越严：`dirty` / `sut` / 祖先关系 / 新鲜度。全部判据读的都是 `evidence.json` 自己写的字段——它能挡"过期、不是全量、不是这个 exe、不是这个提交"，挡不住最省事的一种：照着字段手写一份 JSON，二十个字段写对，门禁就绿。

本地签名解决不了这件事：密钥和证据在同一台机器上，签名只是让伪造多打一行字。

能解决的是**对账**。一次真跑会同时留下三份互相独立的记录，由不同的程序在不同时刻写：

- junit（pytest 写）：用例条数、失败条数、文件 mtime；
- `case-runs.jsonl`（quality.py 写）：那一轮的逐用例结果、epoch；
- `quality-trend.jsonl`（quality.py 写，追加）：那一轮的 tests/pass/duration。

`check-evidence.ps1` 现在要求：证据说 29/29，这三份里必须也能找到同一时刻、同样的 29/29，且 junit 的 mtime 与证据时间差 ≤ 30 分钟。新增三个 reason：

- `no_report`：证据说跑过，报告不在；
- `report_mismatch`：用例数/失败数对不上，或不是同一次跑；
- `ledger_mismatch`：账本/趋势里没有那一轮。

账本和趋势是**跨 target 共用**的，所以不认"最后一行"，而是按"时间对得上 + 用例数对得上"去找那一次——多 target 时不会互相误伤。

这不是防伪造的终极答案（三份一起改照样能过），但它把作弊成本从"写 20 个字段"变成"同步伪造三个由不同程序产生、其中两份还是追加写的文件"。这个边界写在注释里，不假装比实际更强。

四个负例实测（全部正确红）：

```
照字段手写 passed=30 points=30   → report_mismatch（报告里只有 29 条）
字段全对、时间改成现在            → report_mismatch（报告写于 18:41，证据声称 22:27）
证据在、报告被移走               → no_report
证据与报告对得上、账本没有那一轮   → ledger_mismatch
```

真证据仍是 `EVIDENCE_OK ... cross=report+ledger+trend`。控制卡新增 T8（loop）。

## [0.1.43] - 2026-12-09

P34：基线跟着现状漂，漂到最后就是"现在这样也行"。

0.1.42 的基线取"最近 3 轮"。这能抓突变，抓不住缓慢退化：环境每轮慢 10%，每轮都在 ×2 带内，一路 `ok`——一年慢三倍，指标一直说"与基线一致"。

0.1.42 发布那一刻就撞上了：连续两轮 1758s / 1944s，两轮一致，系统合法地把"慢 3.5 倍"接受成了新基线。那个 `×0.97` 是对的，但它已经不再回答"和上个季度比慢了吗"。

解法是另立一条**不随现状动的能力线**：逐例取历史最低（不足 5 轮取最小值，够了取 20% 分位，防某轮偶然快照把线拉飞）。它回答"这机器能有多快"，不是"最近怎么样"。

- 新增 `_dur_anchor()`，返回逐例相对能力线的倍数中位数。
- 判决新增 `drift`：近轮判定 `ok`（没突变）但能力线 ≥ ×1.5 → 缓慢漂移。
- `ANCHOR` 行固定输出倍数与轮数；`drift` 且未接受时附处置选项：换条件 / 砍用例 / 明确接受。
- 接受是个**显式动作**：`--accept-slow` 写 `anchor-ack.json`（ts + 倍数）。之后不再重复喊，但倍数照打——**接受不是遗忘**。

真实账本上的判决（2 轮有逐例时长，65 → 76.3s）：

```
现在这样（×1.0）        ok    近轮×0.99  能力线×1.0   drift=False
慢慢退到 ×1.35         ok    近轮×1.33  能力线×1.35  drift=False
慢慢退到 ×1.6          ok    近轮×1.58  能力线×1.6   drift=True
突然变慢（×2.4）        env   近轮×2.37  能力线×2.4   drift=False
```

契约测试 14 → 18 条，其中一条专门钉住"能力线补不回没记过的数据"：0.1.41 之前的轮次没有逐例时长，这条线只能从有记录那天起算——补不回来的东西，不假装算得出来。

控制卡 T7 的阈值与动作同步更新（仍是 dashboard：还没有"多慢算超时"的阈值）。

## [0.1.42] - 2026-12-09

P33：一个总时长说不了"是谁慢的"。

0.1.41 那轮 29 条全过，耗时 1943.96s；上一版同一条套件 617s。同一份代码、同一台机器，`delta_dur=+1327s` 就那么进了趋势，读的人只能猜——是代码慢了，还是机器慢了。

这两件事的处置完全相反：环境变慢要等条件、重测；代码变慢要改代码。一个总时长同时装着两者，等于没有信息。

分开的办法是看**分布形状**，不是总量：

- 环境变慢是乘性的，每一例都慢差不多倍数 → 逐例相对基线的**倍数中位数**会明显抬起来；
- 代码变慢是局部的，某一例慢几十秒，中位数几乎不动，**最大倍数**独自冒尖。

判据用逐例倍数，不用 `max/median` 的 spread——spread 会被用例本身的长短差异带偏，逐例比值把"这例本来就慢"消掉了。基线取最近 3 轮带逐例时长的记录，**不按 epoch 分段**：判据段管的是"断言口径改了没"，机器快慢跟判据无关。

- `tools/quality.py` 新增 `dur_stats()`，四个判决：`env`（整轮 ≥×2）/ `fast`（整轮 ≤×0.5）/ `spike`（单例 ≥×3 且整轮没变）/ `ok`。反向也标：整轮快一倍不是"优化成功"，得先分清环境恢复还是真改快了，两轮一致才算新基线。
- 逐例时长落账（`case-runs.jsonl` 的 `case_times` + `dur` 块），下一轮才有基线。0.1.41 那轮的逐例时长从当时的 junit 里回填了，标 `backfilled=true`——是真数据，但当时没存，别让它看着像本轮新采的。
- 没有基线给 `no_base`，比值给 `None` 不给 0：0 会被读成"没变慢"。
- `delta_dur` 在 `env` 判决下带注「环境漂移，不可比」。`STATE` 新增一行 `dur 中位=… 基线轮数=… ×…`。

真实基线（0.1.41 那轮，逐例中位 81.0s）上的四种判决实测：

```
环境恢复（整轮 ×0.30）        fast   整轮×0.3
环境又慢（整轮 ×2.4）         env    整轮×2.4
代码变慢（这一例 ×4，其余不变）  spike  整轮×1.0  尖峰×4.0
真稳定（×1.02）              ok     整轮×1.02
```

契约测试新增 4 条（14 passed），其中一条专防"多一条快用例把总量压低、看着像变快了"：只算两边都有的用例的比值中位数。

控制卡新增 T7（dashboard，注明"还没设多慢算超时的阈值"——硬设一个就是拍脑袋的数字）。

## [0.1.41] - 2026-12-09

P32：证据证明不了"测的是这个程序"。

0.1.40 让证据能说清"验的是哪版仓库代码"（`sha` + `dirty`）。可真正决定这 29 条断言成不成立的不是仓库，是 `C:\Users\Administrator\AppData\Local\CAD\cad.exe` —— 而证据里关于它一个字都没有。

于是有个很干净的空子：**把 CAD 换成另一份构建，证据照样新鲜、门禁照样绿**。所有断言验的是旧程序的行为，新程序从没被测过，而仪表还举着一块"29/29"的牌子。这不是"测漏了"，是"测的东西换了没人知道"。

- `test-product.ps1` 落证据时记 `sut`：`path / size / mtime / sha256`。
- `check-evidence.ps1` 比对当前 exe 的 sha256；不一致 → `EVIDENCE_FAIL reason=sut_changed`。另外比对 `targets/<n>.json` 现在指向的 exe 是不是证据里那个——换了目录、换了文件，同样判红。
- 证据里没有 `sut` 字段（0.1.41 之前跑的）→ `reason=sut_missing`，必须重跑一次。宁可逼人重跑，也不让一份说不出"测的是谁"的绿灯过闸。

顺带补上祖先检查：`git diff sha..HEAD` 在任何两棵树之间都能算，所以一个"另一条分支上内容恰好一样"的提交也能骗过 diff——它证明的是"内容相同"，不是"这就是那条历史"。现在显式跑 `git merge-base --is-ancestor`，不是祖先就 `reason=orphan`。

控制卡新增两条 loop（7 → 9）：**T5 被测对象未更换**、**T6 证据对应确定的提交**。两条都真的能改变动作（拦发版），不是仪表盘。

负例实测（都确认会红）：
- 去掉 `sut` 字段 → `sut_missing`；
- 把 `sut.sha256` 改成全 0 → `sut_changed`（打印证据里的前 12 位和当前的对比）；
- 把 `sha` 指向 `HEAD` 的子提交（内容完全相同）→ `orphan`。第三条是特意造的：diff 为空、内容一致，只有祖先关系能拦住它。

这一版动的是 `scripts/test-product.ps1` 和 `scripts/check-evidence.ps1`，都在判据段（epoch）和过期判定的路径上——**所以它自己的证据必须重跑**。按 0.1.40 的新顺序：先提交 `7dd9b24` 之后的这一版，再跑产品层，再门禁。

## [0.1.40] - 2026-12-09

P31：一个比例说不了"该改哪层"。

0.1.39 把 f 从"被污染的 10.3%"修成"真实的 20.7%"之后，新的问题立刻出来了：**20.7% 这个数读完了不知道该动哪儿**。它可能是采集层的树塌了、可能是别的窗口抢了前台、可能是坐标点歪、也可能是产品真没反应——四种处置完全不同，可它们在账本里都只是一个 `fail`。

- 失败落账时带**形态**（`buckets` 字段，只对 fail 记）。桶名一律指向"谁该动"：`tree_collapsed`（采集层）/ `no_front`（环境抢前台）/ `click_miss`（定位）/ `click_no_layer`（SUT 或判据）/ `not_closed`（收尾）/ `page_missing`（导航）/ `instance_left`（fixture）/ `timeout`（等待）/ `assert_other`（产品）/ `unknown`（未归因）。
- 归因取**这段里最近一次失败**的形态：第一次挂的原因可能已经修了，最近一次才是现在要处理的。
- 未识别的一律落到 `assert_other`（产品），不落"工具问题"——把真缺陷归成 infra 是最坏的假绿。
- `STATE` 多一行 `f 归因`，直接给出主因桶和它的处置；`SENSOR` 判词也带主因：`f=20.7%≥10%（主因 tree_collapsed）`。
- 老账本没有形态，只能记 `unknown`。新增 `legacy_runs` 明说有几轮受影响——这不是猜不出来，是当时没存，滚动窗口淘汰后自动完整。
- 契约测试补 4 条（`test_quality_facts.py`，共 9 条）：桶判定、老格式 6 位元组仍能归因、取最近一次形态、以及"普通断言失败算产品"这条底线。

单点验证（`draft\_exp\bucket_diag.py`）：三条用例分别因树塌/窗口失焦/点空各挂一次，`f=100%` —— 按形态分解成 `no_front=1 click_miss=1 tree_collapsed=1`，每条各自指向不同的处置；同一批数据去掉 `buckets` 后只能报 `unknown=3`，并标出 `legacy_runs=4`。

**在跑验证的路上，撞到一个比归因更硬的洞：证据说自己对应某个提交，其实是拿没提交的代码跑出来的。**

`test-product.ps1` 里 `sha = git rev-parse HEAD` —— 但工作区有未提交改动时，这份绿灯验的是"HEAD + 一堆没进版本库的改动"。提交之后谁也复现不出来，而证据上端端正正写着一个干净的 sha。0.1.38 加了 `sha` 字段是为了回答"这份绿灯验的是哪版代码"，结果它回答的是"当时 HEAD 是谁"——**最像证据的假证据**。

- `test-product.ps1` 落证据时同时记 `dirty` / `dirty_files`。
- `check-evidence.ps1` 判 `dirty` → `EVIDENCE_FAIL reason=dirty`，直接拦发版。
- 发版顺序因此改了：**先提交、再跑产品层、再门禁、再 tag**。多一步，但证据终于对应一个确定的版本。

顺带把 `watch` 的粒度收窄：原来整个 `tools/` 都算"改了就要重跑"，于是改 `tools/quality.py`（只算账、不改被测行为）也会让证据过期——"改了报告格式就要重做实验"。现在精确到 `testpoints.py` / `pages.py` / `shot.py` / `tap.py`，并和 `quality.py` 的 `gate_epoch()` 保持同一份清单（两处不一致会出现"epoch 换段了但证据没 stale"这种谁都不信的组合）。

还顺手修了一个归因器的自欺：pytest 会把过长的断言消息用 `...` 截断，8 位元组被截成 `[(0, 0, 0, 1, 155, True, ...)]`，正则一个都匹配不上，明明"树动了、弹层没开"，却只能记成 `assert_other`（= 产品的锅）。现在断言自己把形态名算好写进消息（`why=click_no_layer`），截断也截不到它；规则只有一份，在 `gpkit/page.py` 的 `tries_bucket()`。

这一版改的是 `tools/quality.py`、契约测试和两个脚本，不动采集层与断言逻辑，所以判据段（epoch）不重置；但上一版提交 `c66217b` 改过 `gpkit`/`testpoints`，f 从这一轮重新开始数（n=1/3）。

## [0.1.39] - 2026-12-08

P30：修好了，指标不认——因为窗口把两段时间混成了一段。

0.1.36 修掉"收尾只发 ESC、不看结果"之后，连续 4 轮 29/29 全过，可 f 一直报 **10.3%**、`SENSOR` 一直 `trust=false`。翻账本才看清：那 3 条（`阵列 options`／`测量 options`／`绘制`）**只在 17:17 那一轮挂过**，之后四轮全过。

也就是说 10.3% 是把**修复前**的故障留在滑动窗口里算出来的。这不是缺陷没修好，是指标没有"干预点"的概念，每次修复都要等窗口自然滚过去（5 轮），期间它一直在说"你不稳"。

- 引入**判据段（epoch）**：记录最近一次改动 `integrations/products`、`integrations/gpkit`、`tools/testpoints.py`、`scripts/test-product.ps1` 的提交 sha，f 只统计同一段内的轮次。判据一改，段就换，f 从头数；缺陷没真修的话，新段里照样会挂。**不是把窗口从 5 缩到 3**——那是调参数让它好看。
- 判据段写进 `case-runs.jsonl` 每条记录（`epoch` 字段），`STATE` 行多打一行 `判据段 epoch=... 同段轮数=N`。
- **样本不足不报 0**：1 轮里"既过又挂"在数学上不可能，f 必然是 0——那不是稳，是还没测。同段少于 3 轮报 `f=0.0%(n=1/3)` 并判 `SENSOR trust=false reason=f 样本不足`。
- 修掉一个名字骗人的开关：`--no-append` 原来只关趋势文件，**用例账本照写**，一次"我就看看"的干跑会凭空多出一轮历史、把样本数算多。现在它连账本也不写。
- 单点实验（`draft\_exp\flaky_diag.py`）：段 AAA 两轮都挂、段 BBB 全过 → 在 BBB 段内 `flaky=[] rate=0`；同一条数据按旧口径（整段合并）算则是 `flaky=['c::x'] rate=100%`。这就是这次改的到底是什么。

同主题下另一个发现：**节点数当不了"树健康"的判据**。跑这一版的全量时，`test_sub_panel_opens` 有 4 条、`test_panel_opens` 2 条挂在"点不到 `rbtab-home`"，而每一次 `wait_nodes(40)` 都返回成功——事后翻快照：树里**一个 `rb-body` 都没有**，节点数反而从 155 涨到 169/214。WebView2 的 UIA 提供者被"失去前台"弄睡之后，会塌回通用控件视图，节点更多、DOM 全无。40 这个阈值在坏的方向上根本不响。

- `_tree` 判据换成结构契约：树里必须出现 identity 节点（`rb-body`），等不到就先抬前台重试（3 次）。这跟 f 的修法是同一件事——**判据要指向具体因果，不能靠数个数**。
- `click_at` 把 `tap.py` 的 `front=` 传出来：点击那一刻窗口不在前台（前台锁被拒），那一下很可能落到压在上面的终端上，树里毫无变化，和"点空了"长得一模一样。`front=False` 的那一次**不计入重试预算**，先重抬前台再点。
- 用例失败信息从 4 元组扩到 7 元组（多 `front` / `blind`），下次挂时能直接分清：点歪了 / 点到了没弹层 / 弹层被盖住 / 基线不在该在的页 / 窗口不在前台。

三轮实测（同一 epoch）：`1 failed`（`捕捉栅格设置`）→ `6 failed`（树塌，那时我正开着终端刷日志抢前台）→ `29 passed`（判据换掉之后）。`f=20.7%`、同段 3 轮、`SENSOR trust=false`。这个数不好看，但它是真的：那两轮确实不稳，原因也查到了。

如实说：本版是新区间的第 3 轮，`SENSOR` 仍然是 `trust=false`，理由从"f=10.3%（旧段残影）"变成了"f=20.7%（同段内真实不稳）"。f 从"被污染的 10.3%"变成"真实的 20.7%"，是变准了不是变坏了。要等下一段连续绿灯它才会下来——这一次不打算靠调阈值让它变绿。

## [0.1.38] - 2026-12-08

P29：门禁不看的证据，等于没有证据。

上一版收尾时提到"产品层跑不进 CI"，这次顺着往下查，发现的问题比"跑不进 CI"严重：**产品层根本不在发版路径上**。`release-ready.ps1` 十二项里没有一项碰它，所以产品层三天没跑、或者刚跑红，门禁照样 `RELEASE_READY: YES`。

而控制卡里 T2（通过率）、T3（报告新鲜度）、R1（实例残留）都标着 `status=loop`。它们的 `prove` 指向 `test-product.ps1`——那份脚本确实写着 `PRODUCT_FAIL`、也确实会 `exit 1`，只是**发版时永远不会被执行**。三张写着闭环的卡，实际是三张纸条。

问题出在检查器问错了问题：`check-control-card.ps1` 只问"这串字在不在源码里"，不问"这段代码会不会被执行"。**它验证的是卡的自洽，不是系统的自洽。**

- `check-control-card.ps1` 加一道可达性检查：`prove` 指向的脚本必须是 `release-ready.ps1` 里某条 `Invoke-Gate` 的实参。只认实参，不认注释——否则在注释里写个脚本名就能骗过去。反例实测：指向 `test-product.ps1` 的卡报 `CARD_GAP ... 不在 release-ready 的 Invoke-Gate 路径上`。
- 产品层不进门禁（一轮 15 分钟，还要真实桌面会话）。改为 `test-product.ps1` 落一份 `draft/reports/<target>-product.evidence.json`（`sha`/`ts`/`passed`/`failed`/`points`/`partial`/`leftover`），门禁新增第 5b 项 `evidence` 验它：sha 在不在本仓库、sha 之后产品代码有没有动过、`passed` 是否等于 `points`、`partial` 是否为假、`leftover` 是否为 0。**用时效代替重复执行。**
- 跑红时 `test-product.ps1` 在 `finally` 里**删掉**证据文件。留一份旧绿灯给这一轮的改动放行，比没有证据更坏。
- 证据的时间戳允许 5 分钟时钟偏差；写在未来或超过 30 天都判红（`future` / `aged`）——时间戳是唯一"自己声明"的字段，最容易骗人。
- 新增门禁第 5c 项 `preflight`。可达性检查一上线就抓出 G3：`preflight.ps1` 从来没进过任何门禁，卡上却写着 loop。它 3 秒，能把"PATH 缺 System32 / 没桌面会话 / 8788 被占 / 残留 cad 进程"开跑前就说清楚。CI 用 `-SkipPreflight`（runner 没有交互式桌面）。
- 控制卡的诚实化：loop 从 12 条降到 **7 条**（T1/T2/T3/R1/R5/G3/G4），dashboard 升到 8 条。降级的 T4/R2/R3/R4/G1 逐条写了 `because`——它们改变的是执行成本、重跑、分诊，不是发布决策。**数字变难看，是因为以前那个数字是假的。**
- 门禁从十项变十二项（`evidence`、`preflight`），`G4` 的描述同步改成"十二项全绿"。

## [0.1.37] - 2026-12-08

P28：一个黄灯连挂三轮没人动——问题不在页面，在判定词本身。

`09_search-btn` 那个"搜索命令"模态，连续三轮带着 `verdict=SUSPECT`、`body=-` 落地。每轮采集结束都亮着，每轮都没人管它。这正好撞在"警报疲劳"上：**一个没人会动的红灯，本身就是错的。**

- 单点实验才看清它：`nodes=71 in_window=39 interactive=4 flat=0`。`flat=0` 说明可见的可点节点**全都真的画出来了**；判红的唯一理由是 32 个节点落在主窗口矩形之外。而截图里模态完整、居中、就在主窗口内。
- 根因：那是一张打开即居中的模态，里面是 51 项命令列表，可见 13 项。**滚出视口的项在 UIA 树里仍然带着坐标**，所以"节点在窗外"是事实，不是缺陷。
- 判据原来是二值：`OK if out_of_window == 0 and flat <= budget else SUSPECT`。它把"滚动容器的正常形态"和"树里有、屏幕上没有的伪节点"塞进了同一个词，可这两件事的处置完全相反——**一个词盖住两种归因，红灯就失去了指向**。
- 改成三档：`SUSPECT`（可点节点纯色超预算，真可疑）/ `SCROLLED`（有节点在视口外、但可见的可点节点都画出来了，附 `reason=outside=N`）/ `OK`。`SCROLLED` 单独计数为末行 `scrolled=N`，**不进 `partial`**——它是解释，不是缺陷。
- 顺带修掉一处白等：`shot.py` 原来只要 `out_of_window > 0` 就重试两轮，可滚出视口的项重试一百次也还在外面。重试条件收窄成"纯色超预算"，因为重试只对"这一帧截错了"有意义。
- `pages.md` 的截图列现在带原因（`SCROLLED(outside=32)`），账本里的 `shot_reason` 一并落盘，不用再回头猜那个词是什么意思。
- 同一轮还逮到一处同源的省事：全量采集自采时 `绘制` 入口没打开，`unopened` 只写了一个名字，**没写为什么**。三种原因——树太薄、签名变了但不足判据、节点数与签名都没变——处置完全不同，只写名字等于把归因留给下一轮去猜。现在 `click_node` 降级时必带原因（`nodes 160→160，节点数与签名都没变`），`panels` 弹层也改成和功能区下拉同一口径判"没打开"，不再把没打开的弹层记成"与根页同签名的一页"。

## [0.1.36] - 2026-12-08

P27：同一个病，在两个层各犯了一次——这次修在套件端。

0.1.35 发出去时产品层是 26 passed / 3 failed。三条都挂在 `test_sub_panel_opens`（`阵列 options` / `测量 options` / `绘制`），失败信息是 `click → diff 全 0`：点下去了，界面什么都没变。单独跑这三条 **3/3 全过（128s）**——是全量跑时的顺序依赖。

- 根因和 0.1.33 采集端那次一模一样：**收尾只发 ESC，不看它有没有真关上**。上一版已经把这条修进 `pages.py`（`PAGES_NOT_CLOSED`），但套件模板里还留着老写法——`press_escape(1)` 之后直接点父页、比 body 就往下走。上一条留下的面板浮层会盖住下一条要点的箭头，点击落在浮层上，diff 自然是 0。
- 为什么难查：三条用例单独跑都过，`test_cad_pages.py` 那两轮一个字节都没变化（生成器输出相同），所以既不像回归、也不像新缺陷。它只在"全量、按顺序、前一条刚好留了浮层"时出现。
- 修法不是"再多发一次 ESC"——那是把同一个猜测加一层。改成**每条用例都从首页重新出发**：`_goto` 先切到别的标签页再切回首页，切页动作天然会收掉挂在当前页上的浮层，而且 `_goto` 每一步都验证功能区标题，不靠猜。
- 顺带把失败信息补全：原来是 `(ctl, nodes, tries)`，现在多带一个 `before_body`。四种情况——点歪了、点到了没弹层、弹层被盖住、**基线本身就不在该在的页上**——以前都长得像 `155 → 155`，只能靠猜；现在一眼能分开。
- 代价如实：全量从 741s 涨到 **932s**（+191s，约 +26%），因为每条 toggle 用例多了一次切页往返。换来的是不再依赖上一条用例的收尾质量。
- 结果：**29 passed / 0 failed**，`p=100.0%`，`product=0`、`defects_new=0`、`leftover=0`、`partial=false`。
- `f` 仍是 **13.8%**，`SENSOR trust=false` 照旧：f 是"近 5 轮既过又挂"的滑动窗口，这 4 条在窗口里既有过也有挂，**这一轮全绿不会立刻把它归零**。这就是它该有的样子——`p=100%` 是这一轮的观察，`f` 是这几轮的噪声水平，两者同时为真时不冲突。连续几轮干净后 f 自己会落下去。

门禁：10 项全绿，`RELEASE_READY: YES`。

## [0.1.35] - 2026-12-08

P26：把"结构相同的页面"真的分开——顺带抓到一个更贵的假绿。

0.1.34 第一次把 24 页采全，但账本里 12 个功能区下拉只产出 6 种签名：`矩形/修剪/圆角/阵列/文字` 五个共用一个（`e1d707788837`），`圆弧/测量/绘制` 三个共用另一个（`e671a4401607`）。`uniq=17` 看着还行，`suspect` 也不报（同构占比不到 60%），所以没有任何一个数会红。

- 根因：`signature()` 取 `(类型, 稳定标识)` 集合，而这类菜单项类型相同、class 也相同，只有 name 不同——name 被排除在外，结构自然一样。
- 直接给整树签名加 name 不行：窗口一变宽，功能区重排甚至溢出，父页节点整批变样，同一个下拉跨轮就认成两页。**把名字塞进整树签名，等于用一个更大的不变量换掉一个小一点的。**
- 修法：`gpkit.page.delta_signature(parent, child)`，只对"相对父页新增的那部分"签名（Counter 相减，键取 `(类型, name, class)`）。菜单项名字在增量里，窗口尺寸不在增量里。
- 单点实验（`delta_diag.py`）：12 个入口，整树签名 6 种，**增量签名 12 种全不同**，`empty_delta=0`。5 个原本撞车的下拉各自拿到了 `0b11dcb97f67 / 9048dfb9164c / cee56e04bb4a / d6d552568e55 / c268aedcad37`。
- 认页口径三处同步：`pages.py` 的 `dedup`/`uniq`、`testpoints.py` 的 `uniq`、`suspect` 统计，全部改成"有 delta 用 delta，没有才退回整树签名"。`pages.md` 的签名列加 `Δ` 前缀区分。
- 重采结果：24 页 / **23 种结构**（上一版 17），`partial=false`，`tabs 6/6`、`ribbon_subs 12/12`、`status_subs 3/3`、`panels 2/2`。剩下那一对重复是**真重复**：根页 = 首个标签页，点下去结构不变。

同轮抓到的第二个假绿（比签名更贵）：

- 现象：一轮全量采完，24 页齐、`subs 12/12`、`partial=false`，但 `tips` 从 100 掉到 34，`08_app-btn` 的 body 从"开始"变成"输出"。
- 根因：采完 6 个标签页后要"点回首页"再采状态栏/顶栏那 5 页。这段代码是"点一下、等一会儿"，**`wait_until` 的结果没人看**。那一轮点击没生效，`wait_until` 超时返回的仍是"输出"页，于是 3 个状态栏页和 2 个顶栏页全采在输出页的上下文里（节点 93/94/98 而不是 165/166/170）。
- 为什么没被发现：页数齐、签名齐、`partial=false`。截图校验只报了一个 `SUSPECT`，而 SUSPECT 平时也会出现。
- 修法两层：回首页改成"点一次、验一次 body，最多三次"，三次不成记 `PAGES_HOME_LOST` 并**不再往下采**（宁可报"未采"，也不要把输出页的下拉写成首页的下拉）；采完再加一道 `PAGES_WRONG_CTX`——页的功能区身份不是首页，就当这页没有证据。两类都计入 `partial`，`index.json` 与 `pages.md` 都留痕。**"做了这个动作"和"这个动作生效了"是两件事，中间必须有一次读数。**

第三个（便宜但同源）：

- 悬停取提示不稳定：同一页 17 个图标按钮，全量那轮 8 个取到、9 个记 `none`；上一版同一页 17/0。另起进程连做三轮对照，`17/17/0` 三轮全稳。
- 修法：取不到就重试一次，仍失败才认 `none`；重试次数单列 `retried`，末行打 `retry=N`。这个数是悬停传感的健康度，不是"产品没提示"。
- 结果：重采 `tips=102`（上一版 100），`retry=0`。

控制卡与资产：

- `R5` 扩展为 `partial/unopened/not_closed/home_lost/wrong_ctx`，`prove` 改为 `tools/pages.py@@home_lost.append`，门禁 `CARD_OK loop=12 dashboard=3`。
- 资产按顺序留档：`pages.bad5`（0.1.34 的正式资产）、`pages.bad6`（本轮采错上下文那一轮）。
- `docs/QUALITY-CONTROL.md` 补第 13/14/15 条；`docs/PROBE-PLAYBOOK.md` 假象清单补 3 条；`desktop-app-probe` 的 `pitfalls.md` 补第 32/33 条。

产品层与门禁（如实）：

- `29 passed / 0 failed` 没做到。本轮 **26 passed / 3 failed**（`test_sub_panel_opens[阵列 options]` / `[测量 options]` / `[绘制]`），`f=13.8%`，`SENSOR trust=false`。
- 三条都不是产品缺陷：`阵列` 是 `cli.exe desk-snap` 跨进程超时 40s；`测量`、`绘制` 是点击后 diff 全 0（没命中）。**单独跑这三条 3/3 全过（128s）**——是全量跑时的顺序依赖，属 `test-infra`。
- 这轮 `test_cad_pages.py` 一个字节都没变（生成器输出与 0.1.34 完全相同），所以不是本版改动引入的。
- 结论：`p=89.7%` 不能当趋势基点（`trust=false`），也不能反过来说"产品退步了"。这一条按 `test-infra` 记 `major`，写进下一格。

## [0.1.34] - 2026-12-08

P25：第一次把导航分支采全——`partial=false`，并且是我上一版亲手把搜索面板挡住的。

0.1.33 修完"关不干净"之后，`subs` 到了 12/12，只剩 `搜索命令` 一个 `unopened`。当时判断是"懒渲染、当前状态不在树里"，还把它写进了"下一格"。查下来**这个判断是错的**：它一直在顶栏 `(1249,86)-(1469,115)`，从头到尾都在树里。

- 实测：直接点它 155 → **71 节点**，新增 51 个节点（`dialog size-md palette-dlg`、`搜索命令` 输入框、`对齐 ALIGN`、`圆弧 ARC`、`打断 BREAKATPOINT` …一整张命令表）；ESC 后回到 155。先点应用菜单再点它，同样能开。
- 真因是 0.1.33 我自己加的那条判据写反了：为了保证"下拉真打开"我要求**节点数必须增加**，而这是个居中模态，打开时主树被裁掉，节点数**减少**。于是它被判定"没打开"，第二轮循环又拿那张 71 节点的模态快照去定位顶栏按钮 → `定位不到唯一控件`。这个问题是我引入的回归，不是产品的问题。
- 修法：判据从"增加"改成"**变了**"（`after.nodes != cur.nodes`），并保留"签名也变了"。悬停只改属性、节点数不动，仍然被挡；真正打开（无论变大变小）都能过。
- 顺带确认 `try_click()` 的价值：即使判据错了，它也只是把入口记成 `unopened` 并带上原因原文，没有像上一版那样让整轮 20 分钟的结果一行没落盘。**判据可以写错，但错的时候不能连带毁掉别的。**
- 实测：24 页 / 17 种结构，`tabs 6/6`、`ribbon_subs 12/12`、`status_subs 3/3`、`panels 2/2`，`unopened=[]`、`not_closed=[]`、`suspect=[]`、`partial=false`。这是这套采集第一次真正采全所有导航分支。29 个测试点（P0=6）。
- `09_search-btn` 记成 `verdict=SUSPECT`、`body=-`：它是模态对话框，本来就没有功能区身份（没有 `rb-body`）。这个 SUSPECT 是"没有可用的页面身份"，不是"采错了"。
- 前几版资产按顺序留成 `pages.bad` / `pages.bad2` / `pages.bad3` / `pages.bad4`。

## [0.1.33] - 2026-12-08

P24：把「关不干净」当成就地记下来，而不是悄悄丢掉。

0.1.32 收尾时发现「开始」页的 `绘制`、`修改` 两个面板标题点了没反应（`unopened`），而它们在上一版是能打开的。查了四轮才对上根因：不是控件坏了，是**采集自己的判据在脏状态上继续跑**。

- 根因链：每次采完一个下拉，代码都会 `press_escape` 再等"回到父页签名"，但**这个等待的结果从来没被检查**。一旦某次 ESC 没关干净（`03 椭圆 options`、`05 阵列 options` 实测 2 秒内没回去），后面的入口就都在跟一个"已经不存在的父页"比签名——采集看着还在跑，基线已经漂了。到第 11、12 个时表现成"点了没反应"。
- 独立复现：把 12 个入口按同样顺序单独点一遍（不带采集流程），**12/12 全开**；连 record 里那一步截图一起加上，仍然 12/12。所以问题不在控件、不在坐标、也不在截图，就在被丢掉的那个判据。
- 修法：`PAGES_NOT_CLOSED` 单独记一类（不是"没采到"，是"采完了环境没恢复"），写进 `index.json` 的 `not_closed` 与 `pages.md`，并计入 `partial`；再补两次 ESC，仍回不去就**承认新基线**（`page_sig` 与 `page["_snap"]` 一起更新），而不是继续拿旧签名比。修完重采：`subs=12/12`，`not_closed=[]`，`绘制` 160 节点、`修改` 163 节点都在。
- 下拉判据收紧：原来"签名变了"就算打开，但鼠标悬停改一下节点属性也会让签名变一瞬——诊断里 12 个入口有 3 个是这么被误判成 `opened=True` 的（节点数始终 155，菜单根本没出现）。现在要求**节点数必须增加**，并且点击后再等最多 1.2 秒让菜单渲染完，不再拿 0.3 秒那一刻的 hover 态当结果。
- 单个入口定位失败不再毁掉整轮：`09 搜索命令` 在当前状态下不在树里，`click_at` 抛 `ProbeError`，原来会让 20 分钟采到的 22 页**一行没落盘**（`index.json` 都没写）。现在 `try_click()` 把它降级成 `unopened` 并把原因原文记进账本（`...（click_at 定位不到唯一控件 ... TAP verdict=ERR）`），继续采下一个。
- `tools/testpoints.py` 的 `partial` 输出改为读 `index.json`（原来只看 `skipped`），并把 `not_closed` 写进覆盖说明——生成器自己说"已采全"而账本是 `partial=true`，是下游版假绿。
- 实测：23 页 / 16 种结构 / `subs 12/12`、`status 3/3`、`tabs 6/6`、`panels 1/2`（搜索命令定位不到，已点名）；28 个测试点（P0=6）。前一版资产留成 `pages.bad3`。

## [0.1.32] - 2026-12-08

P23：控制卡——把"看起来在测"和"真的能改变动作"分开。

读《钱学森工程控制论与软件工程全生命周期》后对着本项目逐条体检，最扎人的一条是：**若指标不能改变发布/修复/架构/资源决策，它只是仪表盘**。按这个标准重看 `STATE` 那一行，p / tfb / τ / f 四个数里只有 p 真的会拦发版：τ 只打印，f 只打 NOTE，`partial` 只标注。三个"有数"的指标其实是装饰。

- 新增 `docs/CONTROL-CARD.md` + `docs/control-card.json`：15 条（12 loop / 3 dashboard），每条写清目标、传感、阈值、动作、归属和 `prove`。三条 dashboard（MTTR τ / severity 阻断 / 卡自身复审）连同"为什么还不能接动作"一起写明，不留空白。
- 新增 `scripts/check-control-card.ps1` 并接入 `release-ready`（第 5 项，紧接 `md-links`）：`status=loop` 的项必须带 `prove: 文件@@字面串`，脚本回源码里查，查不到就是 `CARD_GAP` 并红。用字面匹配（`-SimpleMatch`），因为串里常含 `$Target` 这种真代码片段，正则会把 `$` 当锚点。这是这张卡不退化成一纸愿望清单的唯一机制——**先有动作，再写卡**。
- `tools/quality.py` 新增 `SENSOR trust=true|false`：f ≥ 10%、`partial=true`、`unopened>0`、`leftover>0` 任一成立，就判本轮 p **不能当趋势基点、也不能用来证明改进**。以前 `delta_rate` 算得出来就直接用，"算得出"和"能用"没分开。10% 不是推导值，是 f 一直为 0 时取的保守值（`FLAKY_ALARM_PCT`，可调）。
- `scripts/test-product.ps1` 的采集改为先 `Move-Item` 成 `pages.bak`，**采全且实例关干净才删**；`PAGES_REFUSED` / 无 `PAGES_OK` / `close` 残留三条失败路径都保留旧资产并打印恢复命令，`ADMIT_FAIL no-assets` 时提示"发现上一轮资产"。原来一句 `Remove-Item -Recurse -Force` 把旧资产清干净再开采，中途崩了两头空——运维动作也要有最小存活集合。
- `Report-Quality` 的过滤前缀加 `SENSOR`（原来只放行 `QUALITY|STATE`，新行会被吞掉，属"加了输出没人看得见"）。
- 踩坑记录：`param([string]$Card = ...)` 会让同作用域内 `$card` 的每次赋值被强制转成字符串（PowerShell 变量名不区分大小写），于是 `$card = ... | ConvertFrom-Json` 拿到的是 String、卡的 15 项全变成空字段。改名 `$CardPath` / `$cardData` 解决。
- `tools/testpoints.py` 生成的 `test_sub_panel_opens` 换掉了失败信息：原来只报 `(控件名, 155, 155, 签名)`，"点歪了 / 点到了但没弹层 / 弹层被盖住"三种情况长得一模一样。现在逐次记录点击返回的 `added / removed / changed`、节点数、签名是否变化，失败时一次看清是哪一种。
- `scripts/test-product.ps1` 输出钉成 UTF-8，并设 `PYTHONIOENCODING=utf-8`：后台重定向（`Start-Process -RedirectStandardOutput`）时 pwsh 默认按系统 OEM 码页（中文 936）写文件，事后按 UTF-8 读全是替换符——日志写了但读不回来，等于没有。
- 实测（控制卡）：真卡 `CARD_OK loop=12 dashboard=3`；三张反例卡（prove 串不存在 / loop 无 prove / prove 指向不存在的文件）分别报 `CARD_GAP id=T2|T3|R4` 并 exit 1，门禁跟着红。采集护栏：全量跑时 `pages.bak` 在采集期间存在、采全并确认 `close killed=0` 后自动删除；`ADMIT_FAIL no-assets` 分支提示可用 `.bak` 恢复。
- 本轮真正的产出是一个**假绿**，不是那 15 条卡。第一次全量报 `28 passed / 1 failed`（1210s），失败的是 `test_sub_panel_opens[测量 options]`，单跑两次都过（87s / 71s），差一步就记成 flaky 收工。回头查 `index.json` 才发现：12 个功能区下拉共用同一个签名 `6aa2fe93`、节点数全是 155/156，而 0.1.31 那份账本里它们各不相同（159–164）；翻出截图，一个菜单都没展开。`partial=false`、`unopened=[]`——**采集把"没打开"报成了"全采到"**。
- 根因：CAD 启动后自己从窗口化（`232,50,1688,989`）切成最大化（`-8,-8,1928,1040`），父页快照里算出来的相对坐标整体作废，点击照样命中"某个"控件、结构照样变化，于是被判"打开成功"。`signature()` 不看坐标，却对窗口宽度敏感（功能区溢出后结构不同），两种状态下同一页签名不同，`partial` 的判定（`signature(sub) == page_sig`）跟着失效。
- 采集器修三处：① `wait_window_stable()`——连续两次 rect 相同才拍基准快照；② `click_node()` 点击前核对 rect，不一致就重新 snap 并重算期望签名；③ 采完按父页分组做共因检查，同签名子页 ≥3 且占比 ≥60% 就报 `PAGES_SUSPECT parent=… same_sig=n/m`、写进 `index.json` 的 `suspect` 并置 `partial=true`。第三条是这次真正想留下的：**"点了有反应"不等于"点对了地方"**。
- 另修两处 tip 基线污染：`ribbon_subs` / `status_subs` 循环前先 ESC 收浮层、重新 snap 当基线。取图标 tooltip 时悬停会把气泡节点留在树里，拿悬停前的快照对照会把"tooltip 消失"读成"下拉打开了"，而外层再拿父页签名一比又不等——内外两套基线互相打脸，一批里最先采的入口就莫名进 `unopened`。
- 三次采集实测：24 页 / 13 签名 / `partial=false`（假绿）→ 19 页 / 14 签名 / `true` → **22 页 / 16 签名 / `true`**，`unopened` 只剩 `绘制`、`修改` 两个 `rb-panel-title has-more`。第三次 `suspect=[]`、`close killed=7`，状态栏三个下拉从 155 节点变成 165/166/170，证明 tip 基线修复有效。前两轮资产留成 `pages.bad` / `pages.bad2` 作证据，没删。
- 按 22 页重新生成套件：27 个测试点（P0=6）。产品层复用这份资产重跑：`26 passed / 1 failed`（1187s）。失败的是 `test_tab_reachable[rbtab-insert]`——三次点击后页面标题仍是「开始」，属已钉成 `test-infra` 的顺序依赖老问题（`_goto` 本身有 3 次重试，重试完还不行就是环境把焦点留在别处），f=6.9%，没有当产品缺陷。
- `SENSOR trust=false reason=partial=页面未采全；unopened=2` —— 这条新判据上线的第一轮就把自己这轮的数字判成不可信，并且明确说了 96.3% 不能当趋势基点。这是它该有的行为：**测量装置先自证清白，再谈被测对象**。

## [0.1.31] - 2026-12-08

P22：往生产级——先能一眼看清环境，再保证同一时间只有一个人在跑。

- 新增 `scripts/preflight.ps1`：环境体检 16 项，一次说清"这台机器能不能跑"。覆盖工具链（powershell / python + pytest / node / git / moon / cargo / msvc）、PATH 里有没有 System32（踩过的坑）、交互式桌面在不在、8788 端口、运行锁、残留进程（cad / notepad / paint / cli）、pages 资产完整性（页数 / partial / unopened）、最近一次产品报告时间、磁盘余量。每项打 `OK` / `WARN` / `FAIL`，末行 `PREFLIGHT_OK` 或 `PREFLIGHT_FAIL warn=N fail=M`，`-Quiet` 只留 WARN/FAIL。
- `scripts/test-product.ps1` 新增运行互斥：`draft/.run.lock` 记 `pid / since / task`，第二个进程直接 `PRODUCT_REFUSED reason=runner-busy` 并退出 2。持锁进程已死时自动接管并打印 `stale lock … 接管`，`finally` 里只删自己那把锁。理由：采集会清空资产目录、套件抢前台和 8788、报告互相覆盖——并发跑出来的两份结果都不可信，而且很难从日志看出是并发导致的。
- 新增 `docs/OPERATIONS.md`：第一次上手、按改动选档、新产品从零到绿、红灯怎么读（前缀 × 退出码表）、并发与锁、发版 checklist、常见故障速查。README 增加"上手（先读这个）"指向它。
- 体检不进门禁：环境缺的时候门禁各段本来就会红，再叠一遍只是噪音。`preflight` 的定位是"动手前 3 秒看清环境"，不是第五道闸。
- 实测：`preflight` 全绿 `PREFLIGHT_OK warn=0`；`-Quiet` 只输出异常项；硬塞一把活锁 → `PRODUCT_REFUSED reason=runner-busy pid=…` exit 2；死 pid 的锁 → `stale lock … 接管` 并继续（用 `-SkipCapture` + 临时移走 pages 验证到 `ADMIT_FAIL no-assets` exit 3，锁已释放，pages 已还原）。

## [0.1.30] - 2026-12-07

P21：变更影响选层——改一行文档不该等 20 分钟。

- 新增 `scripts/test-affected.ps1`：按改动文件给出该跑哪一段，`-Run` 才真跑。改文档只跑 `static`（8 秒），改生成器 `product:<n>:suite`（重生成不重采），改采集层 / 交互底层 / 产品档案才 `product:<n>:full`（必须重采）。
- 规则表是显式的（glob → 段 → 理由），`-List` 可查；**认不出就全量**，宁可多跑不可漏跑。改动清单取 `git status --porcelain`（含未跟踪），`-Base` 可指定参考点，`-Files` 可手动指定（逗号分隔）。
- 输出：`CHANGED n` 逐条列出改动与命中的理由 → `PLAN steps=…` → `PLAN_EST`（60 秒以下用秒表示，不显示"0 分钟"）→ `-Run` 时逐段 `STEP_PASS/STEP_FAIL`，末行 `AFFECTED_PASS|FAIL`。退出码 0 / 1 / 3（git 不可用）。
- 脚本自身踩到两个已记录的坑，都就地修了：① `Invoke-Step ... | Out-Null` 把函数内所有输出吞掉，`-Run` 看着像跑过其实一行没打；② `& cmd | Select-Object -First N` 会把 `$LASTEXITCODE` 取错，改成先接住输出再截断。
- 工具崩掉时不再甩栈：`&` 调用包 try/catch，报 `STEP_FAIL metric exit=127` 并以 `AFFECTED_FAIL` 退出。
- 实测：`README.md` → `static`（8 秒，四段全 PASS）；`tools/pages.py` → `product:cad:full`；`tools/testpoints.py` → `product:cad:suite`；`README.md,tools/pages.py` 混跑 → `static,product:cad:full`；未知文件 → 全量六段；`-Files` 给不存在的 python → `STEP_FAIL metric exit=127` + `AFFECTED_FAIL` exit 1。

## [0.1.29] - 2026-12-07

P20：缺陷严重度——同一份台账里，10 条轻微和 1 条阻断不该等重。

- `targets/<n>.json` 新增可选 `severity` 段：`defaults` 按层给默认（contract→blocker、generated/product→major、other→minor），`rules` 按用例名 glob 覆盖。
- `tools/quality.py`：新增 `--target`（读 `targets/<n>.json` 的 severity 段）与 `classify_severity`。规则命中顺序是"具体规则 → 层默认 → unrated"，**判不出来写 `unrated`，不编一个 minor**：严重度问的是"放过它会怎样"，那是业务判断，脚本只认得规则表。
- 输出：`QUALITY_DEFECTS … | severity: blocker=1 major=2`；`QUALITY_TOP` 只排产品侧前三条（`infra` 的红不抢在真缺陷前面）；台账里出现 `unrated` 的产品缺陷时多一行 `QUALITY_NOTE` 提示去补规则。trend 行加 `defects_open_severity`。
- `scripts/test-product.ps1`：`Report-Quality` 把 `-Target` 传下去，产品全量自动带 severity。
- `severity_locked` 与 `kind_locked` 同一套：人工钉死，脚本不再覆盖。
- CAD 规则示范：切页不通 `blocker`、下拉打不开 `major`、结构签名漂移 `minor`、`search-btn` 居中模态被裁 `minor`（已知限制，不是产品坏）。
- 实测：三条合成失败（切页 / 下拉 / 普通断言）→ `blocker=1 major=2`，`QUALITY_TOP` 首条是切页那条；同批用不存在的 target 跑 → `severity: unrated=3` + 补规则提示；D-001..003 回填成 `major`（下拉打不开）。

## [0.1.28] - 2026-12-07

P19：缺陷台账分桶——把"测试系统自己不稳"从产品缺陷里摘出去。

- `tools/quality.py`：每条缺陷带 `kind`（`product` / `test-infra` / `unclassified`）与 `kind_reason`，判据只有两条：近几轮既过又挂（flaky），或失败信息命中基础设施特征（回父页失败、定位不到唯一节点、窗口丢了、超时、残留）。都不是才判 `product`——**把真缺陷误判成工具问题是最坏的假绿**，所以宁可漏判成 product。
- 判不出来写 `unclassified`，不用 product 兜底：0.1.27 之前的旧记录没有 kind，回填时若既无 flaky 证据、消息里也没有基础设施特征，就老实写"不知道"。人工用 `kind_locked` 钉死后脚本不再覆盖。
- 算 f 提到记缺陷之前：kind 要拿 flaky 当证据，顺序反了就永远判不出"偶发"。顺带修掉 `flaky_stats` 被调用两次的隐患（第二次会把同一轮再 append 一遍，窗口和分母一起歪）。
- 输出：`QUALITY_DEFECTS open=N product=P infra=I [unclassified=U]`；有 infra 时多一行 `QUALITY_NOTE …` 说明这些不算产品缺陷；trend 行加 `defects_open_product` / `defects_open_infra` / `defects_open_unclassified` / `defects_new_product`。
- 实测：合成两条失败（一条"回父页失败"、一条"期望 12 实际 7"）→ `product=1 infra=1`；同一条用例先过一挂 → 消息是产品式的也判 `flaky` → `infra`；D-001..003 按事实钉成 `test-infra` + `kind_locked`，重跑不被覆盖。
- `docs/QUALITY-CONTROL.md`：补第六条与已知偏差（flaky 优先会把产品的间歇性 bug 判成 infra，出口是 `kind_locked`，且 flaky 仍被 `QUALITY_NOTE` 点名，只是没算进产品缺陷数）。

## [0.1.27] - 2026-12-07

P18：门禁的退出码分桶——红灯要分清"谁该负责"。

- `scripts/test-product.ps1`：退出码从"一个 `PRODUCT_FAIL` 打天下"拆成四类。`0` 通过、`1` 准出不达标（用例失败 / 残留）、`2` 用户实例在跑、`3` 准入失败（python / 档案 / exe / 页面资产缺）、`4` 测试系统自身故障（采集崩、生成器崩、报告没写、树看不懂）。判据只有一条：**重试有没有意义**——环境缺修好就过，工具崩重试无用，质量不达标只能改代码。
- 新增前置检查：`path:` 形式的被测程序不存在时直接 `ADMIT_FAIL reason=exe-missing`，不让 launch 抛栈再让人猜。
- `scripts/integrations-accept.ps1`：`-WithCad` 按码分流，`ADMIT_FAIL` / `HARNESS_FAIL` 单独报，不再把"CAD 没装"显示成"CAD 回归失败"。
- 修一个错误分支上的二次异常：步骤 3 之前 `exit` 时 `$junit` 未定义，`finally` 里 `Test-Path $junit` 在 `$ErrorActionPreference=Stop` 下抛错，把真正的失败原因盖掉。现在 `$junit` 提前声明。
- `docs/QUALITY-CONTROL.md`：补"决策层的退出码分桶"一节。
- 修 `site` 门禁的假红/假绿同一个根因：`playwright.config.mjs` 原来是 `reuseExistingServer: true`，只要 8788 上挂着上一轮没退干净的 `http.server`，浏览器测的就是**旧页面**——断言对不上像真 bug（假红），若旧页面恰巧与快照吻合就是假绿。现在改为 `reuseExistingServer: false`（每轮自己 build + 起服务），`scripts/check-site.ps1` 再补一道端口预检：8788 被占直接 `GATE_FAIL site: 端口 8788 已被 pid=… 占用`、exit 5，并给出清理命令。本轮就踩到了：残留 pid 7488 让三条 dashboard 用例连挂两轮。
- 实测：`-List` → 0、未知档案 → 3、exe 不存在 → 3、无页面资产 → 3、实例被占 → 2；`1` / `4` 为分支映射，本轮未构造真实触发。

## [0.1.26] - 2026-12-07

P17：按《测试系统理论》补观测层，并把"采集漏了"从"重复页"里拆出来。

- `tools/quality.py`：新增 `STATE` / `STATE_MISSING` 两行——状态向量 7 个分量给出可得值（p / τ / tfb / f），算不出的（cΔ / d / e）显式写 `n/a` 与原因，不用 0 冒充"健康"。逐用例结果落 `draft/reports/case-runs.jsonl`，`flaky_rate` 才有分母：近 5 轮里同一条用例既过又挂算不稳定，量的是噪声而不是缺陷。
- `tools/pages.py`：`click_node` 判据从"click_at 的 diff"改成"结构签名 / 页面标题变了"，并各重试三次。原来"只把窗口激活"的点击会被当成功，没打开的下拉随后被 `dup` 判成"与根页重复的一页"——页数好看，点其实丢了。现在算未覆盖（`partial=true`），并在 `index.json` 的 `unopened` 里点名；下拉页签名等于父页时不再 `record`。
- `scripts/test-product.ps1`：跑套件前删旧 junit/html，跑完校验报告 mtime 晚于本轮开始，否则报 `PRODUCT_FAIL stale-report`。
- 新增 `docs/QUALITY-CONTROL.md`：四层模型 / 状态向量 / 七定律与本项目的对照，写清三个"口径不存在"的分量为什么不存在。
- `docs/PROBE-PLAYBOOK.md`：假象清单补两条（"下拉采到了"实为没打开、偶发挂是顺序依赖）、症状表补两条（切页点击被吃、树还在上一页）。
- 实测：CAD 全量 `PRODUCT_PASS target=cad passed=29 pages=24 points=29 leftover=0`，24 页 / 12 个功能区下拉全部采到真内容（`unopened=0`、`partial=false`），1189.9s。

## [0.1.25] - 2026-12-07

P16：生成物里的"运行时状态"和"结构"分开，同一份代码不再每次生成一份新文档。

### 修复

- `tools/plan.py` 生成测试计划时把三类运行时状态写进了文档，于是每跑一次 integrations
  就多一份 diff：顶层窗口标题（`*soak 40 - Notepad`、`*gui-probe negative case - Notepad`）、
  状态栏字数（`7 个字符` → `23 个字符`）、以及**绝对屏幕坐标**（窗口挪 20px 就整表全变）。
  后果不只是提交噪音：看 diff 的人分不清"结构真的变了"和"这次开着别的文件"。

  三处分别改掉：

  - 顶层窗口不作为可测点。它"能被采到"本身就是绑定成功的证据，不需要再断言一次；
    控件清单里它的名字归一到 `<文档> - <应用名>`。
  - 状态栏字数 / 光标位置 / 修改状态（`N 个字符`、`行 N，列 M`、`<文档名>. 已修改。`）
    不作为测试点：它们随内容变，断言它们没有测试价值，只会让套件每轮都变。
  - 控件清单的"框"改成**相对窗口左上角**的偏移与尺寸。窗口位置不属于结构，
    布局真变了才应该变。

  还有一条更要紧的：**含文档名或状态文案的名字不能当定位器**。`gp-state-probe. 已修改。`
  这种名字下一轮就变了，照它写出来的用例只会随机挂；现在 `build_points` 的 locator 与
  `verify` 都会先排掉这类名字，退到 `automation_id` / `control_type`，再由验证决定去留。
  `inventory()` 里的"主要控件都在"也同步排掉——否则这条粗筛会随机红。

  验证方式（可重复）：同一实例写点内容、标签页变成 `<文档>. 已修改。` 之后重新采一次，
  生成的文档**一个运行时字样都不剩**；两份同结构、不同窗口位置与内容的快照，
  生成的文档逐字节一致；而 36 节点与 37 节点这两种真实不同的形态，生成的文档仍然不同
  ——噪音去掉，信号保留。

## [0.1.24] - 2026-12-07

P15：把"怎么探一个新应用"从记忆里搬到文档和工具里。

前四轮把工具修到能用，但流程只活在会话记录里：换一个人（或换一个 agent）接手，仍会从
"树里怎么只有壳窗口"重新开始。这一版把它固化成可执行、可对照的作业指导。

### 新增

- `docs/PROBE-PLAYBOOK.md`：七步流水线（每步一条判据）、五条硬规矩、假象清单、症状→首查表、
  交付物清单，附 CAD 那一轮的真实数据当对照。同源副本另装为 `desktop-app-probe` skill，
  让 agent 在动手前就能读到，不必先问人。
- 假象清单是这份文档的核心：它列的是"看起来成了、其实没成"的八种情形（树有节点但绑到输入法宿主、
  用例 PASS 但读的是上一轮报告、覆盖看着全但那是投递预算……），每一种都给了区分办法。

### 修复

- `tools/testpoints.py` 没有自己注入 `sys.path`：`python tools/testpoints.py --help` 直接
  `ModuleNotFoundError: gpkit`。而它恰恰是"新接一个产品"时第一个要看的工具。
  现在和 `tools/pages.py` 一样自带注入，免 `PYTHONPATH` 可跑。
- `cli help` 只列了 6 个通用子命令，`desk-launch` / `desk-snap` / `desk-diff` / `desk-locate` /
  `desk-click` / `desk-set` / `replay` 全都没列 —— 第一次用的人会以为没有这些能力。
  现在按"通用流程 / 任意桌面窗口"分组列出，参数与输出格式一并写清。

## [0.1.23] - 2026-12-07

P14：收尾与绑定各自收成一个判据，不再分散在每条脚本里各写一遍。

### 修复

- 实例收尾漏（发版后发现桌面还留 2 个记事本）。根因是 `taskkill /PID <launcher>` 打错了对象：
  WindowsApps 记事本的启动器和窗口进程不是同一个（实测 `gp_launch pid=25264` → `gp_close` 关的是 22480）。
  顺带的第二个洞：`launchVerified` 每次失败尝试都新开一个实例且不回收，3 次重试留 3 个进程。
- 绑定绑到输入法宿主（`InputSiteWindowClass`）：树里只有壳节点，`|Document|` 断言全挂。
  `bind_window` 原来只是把宿主窗口的排序压低，候选集里只剩宿主时仍然中招；`desk-snap` 冷启动时
  候选过滤 `new_pids.contains(pid) || !pre_hwnds.contains(hwnd)` 对新进程永远为假，只能空转到超时。
- `cli case`（`cases/p9_forms.txt`）`click auto=AddButton` 目标未命中：绑定后立刻取树，窗口才刚出现，
  只有 7 个壳节点。
- 绑定落在"标签条"壳窗口：Windows 11 记事本把标签条做成独立顶层窗口（标题就叫 `记事本`），
  真正的文档窗口叫 `无标题 - 记事本`。两个窗口同一个 pid，浅树一个 7 节点、一个 40+ 节点，
  只按 pid/标题挑一个就会挑到壳 —— 这也是 `desk-snap` 冷启动 8–16 秒、"时好时坏"的一部分原因。
- `case` 门禁是**假绿**：`cli case` 解析失败时压根不写报告，`case-accept.ps1` 拿上一轮的
  `passed=2` 蒙过判据。0.1.22 的 19/19 里这一项就是假绿。现在先删旧报告、并显式判"解析失败"。
- 用例文本按 `\n` 切行，CRLF 的 `\r` 会粘在最后一个 token 上：`expect same` 变成
  `expect same\r`，于是"未知断言"，值比较也永远不等。现在每行先 `trim()` 再解析。

### 新增

- `bind::app_window_rank` 扩成 5 元组，新增 `rank_shell`（标题里有没有 ` - ` 应用名后缀）：
  "像主窗口"这件事从此只有这一个定义，快捷键与轮询两条路都走它。「标签条壳」和「主窗口」
  同 pid、同应用名，旧的 4 元组分不出来，于是稳定选中壳（浅树 7 节点）。
  `bind_window` 增加 `skip` 参数：调用方试过、确认是壳的窗口不再参与候选。
  捷径改为"优先含 ` - ` 的窗口；只剩壳就最多等 1500ms 看主窗口出现"（记事本冷启动实测 1–2s），
  轮询分支同一条规则，等到 deadline 才退而求其次。**判据全是 Win32 字符串与窗口枚举，不碰 UIA** ——
  曾经在这里用 UIA 量树判"树长没长出来"，跨进程 UIA 在窗口未响应时会永久阻塞，
  实测把一次 `explore` 卡死 30 分钟（cli CPU 恒 0）。

- `mcp/procs.mjs`：归属判定的唯一实现（`mark` / `ours` / `killPids` / `reclaim` / `describe` / `imageOf` / `alive`）。
  刻意只用 `tasklist` / `taskkill`，不调 PowerShell —— 在 `/api/launch` 里插 PowerShell 快照会激活输入上下文，
  面板用例随即绑到 `InputSiteWindowClass`（实测），换回 tasklist 后正常，`mark` 耗时 207ms。
- `gp_close`：MCP 第 7 个工具，与 `gp_launch` 对称；`createSession` 暴露 `close()`。
- `scripts/_sut.ps1`：PowerShell 侧的唯一归属判定（`Get-SutNames` / `Get-SutSnapshot` / `Get-SutLeftover` /
  `Format-SutList` / `Clear-SutLeftover`），九个验收脚本 dot-source 它并在收尾与结尾判 `leftover=0`。
- `scripts/_sut.ps1` 的 `Clear-NotepadState`：收尾的**另一半**。收尾只关进程还不够 ——
  记事本把"未保存的标签"存进 `%LOCALAPPDATA%\Packages\Microsoft.WindowsNotepad_*\LocalState\TabState`
  与 `WindowState`，一个标签两个文件，kill 掉也不会清。跑了几百轮用例后这里积了 **462 个文件**，
  记事本启动要挨个恢复，于是冷启动 1–2s 变成 8–16s，并且会把上一轮的 `*gp-gen-1` 内容带回下一轮
  （标题带 `*`，UIA 树形态随之变化 —— 这是门禁里 `replay` 段偶发卡死的诱因）。
  现在只在**开实例之前**清（prologue），不在收尾清：收尾清会把用户自己没保存的标签一起扬了。
- `native/uia_bridge`：`is_host_window`（类名含 `inputsite` / `msctf` / `ime`）在候选里硬排除；
  `pick_app_window` + `app_window_rank` 统一"什么叫主窗口"；`gp_bind_window` 成功即记 `ctx.bound_pid`，
  经 `gp_bound_pid()` 导出，MoonBit 侧 `Session::bound_pid()` 可读。
- `cli desk-launch` 输出改为 `OK pid=<窗口pid> root=... launcher=<launcher pid>` —— 两个 pid 分开写，
  免得收尾时再猜。
- `cli/main.mbt` 的 `bind_real()`：简化为**直接一次 `session.bind`**，不重试、不加探针。
  wire 上只能有一次 `bind` —— 录制/回放要求调用序列严格一致，多一次 `tree` 探针或循环 `bind`
  都会让 `replay-accept` 的 `wire identical` 比对错位（实测两种错法：`op=tree 第 2 个参数不符`、
  `期望 op=bind，实际 op=release`）。所有等待都留在 Rust 的 `bind.rs` 里。
  `cmd_explore` / `cmd_case` / `cmd_gen` / `cmd_cover` / `cmd_desk_launch` / `cmd_desk_snap` 六处走它。
- `desktop/server.mjs`：`/api/close` + `closeOwned()` + SIGINT/SIGTERM/SIGHUP/SIGBREAK/exit 钩子；
  `/api/capture` 若 `nodes<5` 重采一次（最多 2 次）。
- `tests/site/desktop.config.mjs`：`timeout` 120s、`expect.timeout` 30s（真应用冷启动 5–12s，
  10s 默认等待会偶发红）。

### 变更

- `mcp/smoke.mjs`、`http-smoke.mjs`、`paint-smoke.mjs`、`form.mjs` 四处 finally 改调 `gp_close`，
  失败才 fallback `taskkill /T /F`。
- `mcp/http.mjs`：`DELETE`、空闲回收、SIGINT/SIGTERM 三处都走 `close()`。

### 约定

- `cli` 的 `case` / `desk-launch` / `explore` **不负责关实例**：它不知道这个实例是谁开的、该不该关。
  收尾一律由调用方按归属判据做（`scripts/_sut.ps1` 或 `mcp/procs.mjs`），工具只报 `pid` 和 `launcher`。

## [0.1.22] - 2026-12-03

P13i：图标按钮的内容靠**悬停提示**取（界面上只有一个图，名字里没有内容）。

### 新增

- `nav.icon_only`（档案字段）：类名带这个标记的按钮在界面上只画图标，采集时逐个悬停读提示。
- `gpkit/page.py`：`tooltips` / `tip_candidates` / `tip_text` / `command_of` —— 谁需要悬停、
  气泡怎么认、怎么筛残影、命令名怎么从 `删除 命令：ERASE (E)` 里拆出来。
- `gpkit/gp.py`：`hover_tip()`（先 park 到画布 → 移到目标 → 轮询到气泡）与 `_hover_xy()`；
  进程级 DPI 感知在模块导入时设定（否则 125% 缩放下 SetCursorPos 会落到别的控件上）。
- `tools/tap.py --hover`：只移动不按下，末行 `HOVER x=.. y=.. verdict=OK`。
- `tools/pages.py`：每页采完补一轮悬停，结果进 `index.json` 的 `tips`（`got` / `none` 分开记），
  `--max-tips`（默认 0 = 全部，负数 = 不取），每页报账 `candidates / got / none / skipped`。
- 页面文档与测试点文档各多一张"图标按钮"表（按钮 / 类名 / 提示文字 / 命令）。
- `integrations/pytest/test_tooltip_facts.py`（10 条纯函数契约）。

### 修复

- **图标按钮等于不存在**：CAD 有 17 个只画图标的按钮（删除/分解/偏移/图层开关/快速选择/剪贴板…），
  `name` 只有半个名字甚至为空，测试点和断言只能绕开它们。现在悬停取内容，102 次悬停全部拿到，
  0 个"无气泡"、0 个"跳过"。
- **读到上一个按钮的文案**：相邻图标只差 40px，气泡刷新有延迟，直接连悬停会把"删除 命令：ERASE"
  记到"偏移"头上（实测复现）。修法不是"取最近的"——残影可能更近（距鼠标 4px vs 42px），
  而是判定"气泡在鼠标下方且水平居中"。判据写在 `tip_text`，契约里有这条的复现用例。

P13h：补采功能区**面板标题下拉**（`绘制` / `修改`）——用户肉眼核对时指出的一整类漏采。

### 新增

- `targets/<t>.json` 的 `nav.panel_title`：面板标题按钮的类名前缀。这类控件的类名是"基础类 + 状态类"（`rb-panel-title has-more`），不以 `-arrow` 结尾，光看箭头规则永远看不见。
- `NavRules.is_panel_title()`：按前缀认，后面跟什么都算。
- `integrations/pytest/test_nav_rules.py`（5 条）：面板标题算导航而分组容器不算、名字与容器重名时仍要采到、同类同名的不拿来定位、危险名优先拦、采集顺序按位置。
- `integrations/pytest/test_tap_locate.py`（5 条）：单维度不唯一时组合维度能点到、组合也不唯一时拒绝、`automation_id` 优先级不变、零矩形不可点。

### 修复

- **一整类下拉从未被采集**：`绘制`/`修改` 是功能区面板标题（点开是一列命令：射线/正多边形/圆环/修订云线；打断/在点打断/拉长/对齐/置于顶层/置于底层），采集器两条规则叠起来必漏——`is_ribbon` 要求类名以 `-arrow` 结尾；名字唯一性按**全树**数，而 `绘制` 同时还是它所属 Group 的名字，数出来是 2，被判成"不唯一"丢掉。现改为按（类名, 名字）计数，并把面板标题并入"当前标签页的子面板"一起采。
- **共用样式类点不动**：`--class` 是精确相等，而两个面板标题的 class 完全一样、名字又与容器重名，`--class` / `--name` 各自都"不唯一"，`click_at` 三类尝试全失败、直接抛错。`tools/tap.py` 增加"类名 + 名字"组合维度（比任一单维度更严，不会把两个控件混成一个），`click_at` 按 `auto → 类名+名字 → 名字 → 类名` 顺序尝试。

### 结果

- 开始页功能区下拉 10 → 12（`ribbon_subs found=12 captured=12`），全量 **24 页 / 29 个测试点**，`partial=false`、`unopened=0`。

P13f：按 REA 的两条"报告规矩"改采集——没找到要说、没采全也要说。

### 新增

- `tools/pages.py` 覆盖账本：`index.json` 增 `coverage`（标签页 / 功能区下拉 / 状态栏下拉 / 顶栏面板各自的 `found` 与 `captured`）、`partial`、`skipped`；`pages.md` 与测试点文档顶部各打一行覆盖边界。
- `PAGES_REFUSED reason=no-nav-candidates nodes=N depth=D`（exit 2）：一条导航规则都没命中时拒绝，不再安静地只存一张根页。`test-product.ps1` 翻成 `PRODUCT_REFUSED`，`integrations-accept.ps1` 已有 `GATE_REFUSED` 通道。
- `docs/REA-STUDY.md` 重写：按"它的规矩是什么 → 我们哪一行代码因此改了"组织，含四条已落地、三条本轮新增、明确不照抄的、还欠的。

### 修复

- **"没采"被读成"没有"**：`-MaxSub 2` 一直悄悄生效，文档只写"页面数 13"，读者会以为这产品的功能区下拉就两个。现在预算照旧不判失败（投递预算不是准入），但覆盖缺口必须出现在产物里。
- **画图截图整片错位**：`tools/tap.py` 的 `bring_to_front` 无条件 `SW_RESTORE`，把最大化的画图窗口改成还原态，UIA 根框（`-8,-8,1928,1040`）与随后量到的 Win32 框（`146,160,1682,1024`）对不上，`in_window` 从 42 掉到 3、`integrations` 门禁报 `probe/screenshot disagree`。改为只在 `IsIconic` 时还原，否则 `SW_SHOW`。

P13e：读过 REA（`morluto/rea`）之后，把"这个进程/这个窗口是不是我的"和"页面事实谁说了算"两件事落成代码。

### 新增

- `docs/REA-STUDY.md`：REA 的分层（domain → provider → application → CLI/MCP）、工具按分析者的问题分形状（inspect / search / trace / compare / workflow / capture），以及照抄的四条规约、顺带修掉的问题、明确不照抄的部分。
- `integrations/gpkit/page.py`：页面事实的唯一 owner——`model_nodes` / `body_of` / `signature` / `unique_named` / `slugify` / `denied`。采集（`tools/pages.py`）、生成（`tools/testpoints.py`）、断言（生成套件）三处都改为 import 这里，不再各写一份解析。
- `integrations/gpkit/gp.py`：实例归属 API——`_claim` / `own_pids` / `_owns_pid` / `foreign_pids` / `alive_count` / `foreign_count`。身份是 (pid, 创建时间)，pid 号被系统复用给别的进程时不认。
- `integrations/pytest/test_page_facts.py`：页面事实契约 5 条（`body_of` 取档案指定的列、签名忽略坐标与文案、同名控件不进指纹、deny 是整名不是子串、slug 可做文件名）。
- `scripts/test-product.ps1 -KillForeign`：显式开关，才允许连用户自己开着的实例一起清；默认只报 `PRODUCT_REFUSED reason=instance-running pids=…`（exit 2）。

### 修复

- **收尾按名字判残留**：`close()` 之后曾按窗口标题判断"窗口还在不在"，用户自己也开着记事本时，同名窗口会被当成"本次实例没关干净"，4 条验收用例在 teardown 全部报错。现在窗口存活按 owner pid + 创建时间判——同名不同实例的窗口不算我的。
- **开跑前替用户杀进程**：产品回归此前发现目标已开就直接清掉再跑。现在先拒绝（`PRODUCT_REFUSED`，exit 2），因为单实例应用会把新启动转交给已开的那个，基线从一开始就是错的；要清必须显式 `-KillForeign`。
- **失败路径不收尾**：`test-product.ps1` 改用 `try/finally` + `Clear-Ours`，中途异常也会把本次实例收掉，残留只报自己的 pid。
- **固定 sleep 当同步**：`tools/pages.py` 里切页/开合弹层的 `time.sleep(0.2~0.6)` 换成 `wait_until(predicate, timeout)`，条件成立即走；快机器不再白等，慢机器不再随机。
- **子面板判据看"涨"**：状态栏浮层会把功能区整块换掉，节点数从 155 掉到 93，"节点变多即打开"会误杀。改成"结构签名变化 + 节点 ≥ 40"，与采页面同一把尺子。
- **门禁不认"拒绝启动"**：`integrations-accept.ps1 -WithCad` 现在识别 `PRODUCT_REFUSED` 并输出 `GATE_REFUSED`（exit 2），不再把它当成回归失败。

P13：画图的"画"能力——坐标注入 + 像素判定，并把可用输入后端查清。

### 新增

- `tools/draw.py`：读 `desk-snap` 的 raw 找到画布（`Group automation_id=image`），按当前窗口矩形平移后注入鼠标轨迹，前后截同一块画布用 `numpy` 数差异像素，输出 `DRAW changed=N verdict=OK|SUSPECT`；支持 `--shape rect|line|zigzag`、`--backend ctypes|pyautogui|pynput`。实测矩形 `changed=9852`、耗时 874ms。
- `docs/INPUT-BACKENDS.md`：输入注入与像素判定的库选型调查。结论：`ctypes` + `Pillow` + `numpy` 零第三方依赖即可完成"注入 + 判定"；`opencv` 仅在需要模板匹配/结构比对时可选；`pyautogui` / `pynput` 底层 API（`SetCursorPos` + `mouse_event`）能画，但封装层在画图 ink 上丢采样——单段直线稳定、三段以上或闭合路径基本只落一个点，步进加到 80ms 仍不稳定，故只保留为 experimental 后端。

### 修复

- **DPI 感知**：`tools/shot.py` / `tools/draw.py` 进程启动即声明 per-monitor DPI 感知。此前 UIA 报物理像素（1920×1080）、GDI 截图按逻辑像素（1536×864）走，画布框整体错位、注入只落一点。
- **`ShowWindow` 用错常量**：`9` 是 `SW_RESTORE`，会把最大化的画图窗口还原成小窗，导致截图与注入坐标错位；改 `5`（`SW_SHOW`）。

P13d：工具链通用化——把"CAD 专用"从代码里抽成一份档案，产品回归变成一条命令。

### 新增

- `targets/<name>.json` + `integrations/gpkit/target.py`：一个产品 = 一份档案（`app` / `exe_name` / `depth` / `min_nodes` / `env` / `identity` / `nav` / `deny`）。`load_target()` 读档案，`BaseNav` 规则判断标签页、功能区下拉、状态栏下拉、顶栏面板；`BASE_DENY` 与档案 `deny` 取并集；没有档案直接抛 `FileNotFoundError`——先写档案再接产品。
- `scripts/new-target.ps1`：`-Name myapp -App "path:...app.exe"` 落一份默认档案并回读校验；目标已存在则拒绝（不覆盖别人的调参）。
- `scripts/test-product.ps1`：通用产品回归入口（清旧资产 → 采页面 → 生成测试点 → 跑套件 → 残留检查），`-Target` / `-SkipCapture` / `-Exe` / `-MaxSub` / `-List`；末行 `PRODUCT_PASS target=… passed=N pages=M points=K leftover=0`。
- `tools/pages.py` 重写为档案驱动：`--target` 必填，导航分类、页面身份（`identity`）、危险名单全来自档案，点击统一走 `gpkit.click_at`。实采 CAD 13 页 / 12 种结构签名，回归 18 条全绿（596s，残留 0）。
- `integrations/pytest/test_targets.py`：档案契约 6 条（可加载、可列举、缺档案报错、deny 整名匹配、BASE_DENY 并集、面板与前缀规则），纯函数秒级。
- `docs/TARGETS.md`：档案字段表、跑法、产物三处、新增产品的四步顺序。

### 修复

- **危险名单误伤**：`deny` 曾按子串匹配，状态栏的"捕捉栅格设置""极轴追踪设置"被 `设置` 连坐，状态栏下拉一个都采不到（页面数从 13 掉到 11）。改为整名相等匹配，`deny_suffix`（`close`）单独走后缀规则。
- **启动页点击被判失败**：应用一启动就停在"开始"页，点它本来不会产生结构变化，`click_node` 曾直接报错。现在"无变化但当前标题已是目标标题"放行，只有真正没点动才报。
- **点击传错对象**：`pages.py` 把 `Path` 当成 `Snap` 传给 `click_at`，子面板采集阶段直接 `AttributeError`。页面行内保留 `Snap` 对象供点击，写 `index.json` 时剔除。
- **陈旧页面资产混入**：资产目录不清理，上一轮的状态栏截图会留在矩阵里（时间戳还是几小时前）。`test-product.ps1` 采页面段先删目录，页数以 `index.json` 为准（`-SkipCapture` 也能报对）。
- **测试点文档截图点不开**：md 在 `docs/plans/`、图在 `draft/…/pages/`，链接按相对路径生成（`../../draft/integrations/<t>/pages/x.png`）。

P13c：把上面的栈真正用到一台真产品上（CAD，Tauri + WebView2），页面 → 测试点 → 回归套件。

### 新增

- `tools/pages.py`：页面发现与采集。从控件树里找导航控件（`TabItem` / 功能区的 `rb-*-arrow` 下拉 / 状态栏 `sb-arrow` / 顶栏 `app-btn`、`search-btn`），逐页 `desk-snap` + 截图，落 `index.json`、`pages.md` 和每页 raw/model/png/overlay，末行 `PAGES_OK pages=N uniq=M`。实采 CAD 13 页（6 标签页 + 4 子面板 + 2 顶栏面板 + 根页），13 种结构签名。
- `tools/testpoints.py`：页面资产 → 测试点文档 + pytest 套件。测试点分四类：标签页可达（切页后功能区标题必须变）、页面指纹（该页唯一名字的控件都在树里）、子面板开合（节点数增加再回落）、顶栏面板开关。实生 18 个测试点（P0 6 / P1 12），落 `docs/plans/cad-pages.md` + `integrations/generated/test_cad_pages.py`。
- `scripts/test-cad.ps1`：单产品回归入口（采集 → 生成 → 跑套件 → 查残留），末行 `CAD_PASS passed=N pages=M points=K leftover=0`；换 SUT 只改 `-Exe` / `-Name`。
- `integrations/gpkit`：`click_at()`（坐标点击 + 结构变化断言 + 一次重试）、`tap_xy()`、`press_escape()`、`window_rect()`、`alive_count()`——WebView2 里标签页/下拉没有 `InvokePattern`，只能走这条路。

### 修复

- **前台锁导致"点了没反应"**：`SetForegroundWindow` 对后台进程是静默拒绝的，窗口被编辑器压住时坐标点击全落在别人身上。`tools/tap.py` 改为"ALT 键解锁 + `AttachThreadInput` + `SetForegroundWindow` + 保持 TOPMOST 直到点完"，并用 `GetForegroundWindow` 核对；截图侧复用同一份实现（不再各写一遍）。
- **`model_nodes` 丢控件**：模型行是 `id|role|type|name|class|auto|bounds`，`class` 列才是网页控件的稳定标识（`rb-lg-arrow`、`app-btn`），`auto` 列常为 `-`。此前按 `auto` 找下拉箭头，一个都找不到；`-` 也没归一成空串。现在两列都认，缺失值统一成 `""`。
- **子面板串页**：`pages.py` 曾把 `nav_candidates` 的返回值按错顺序解包（把标签页当成了下拉），点"箭头"实际在点标签页，采出来的子页全是隔壁页；已按 `tabs / ribbon / status / panels` 四类分开，状态栏下拉只在根页收一次。
- **截图校验对模态面板的已知限制**：CAD 的"搜索命令"面板是居中模态，整窗采样仍会被 `tools/shot.py` 判成 `SUSPECT`（大块纯色）。页面资产里已标注，回归用例不依赖这个 verdict，改看控件树节点数与标题。

P13b：把"测试插件清单"落成项目固定的一套栈，而不是一次性的跑测脚本。

### 新增

- `pytest.ini`：全局约定一处生效——`testpaths`（手写 + 生成）、`-ra`、`--strict-markers`、`--timeout=180 --timeout-method=thread`、`xfail_strict`、marker `gui` / `slow`。
- `integrations/requirements.txt`：pytest 9.2.0 + `pytest-timeout` / `pytest-rerunfailures` / `pytest-mock` / `pytest-cov` / `pytest-xdist` / `pytest-html` / `pytest-json-report` + `robotframework` 7.5.1 版本锁定；注释逐条写明 playwright / asyncio / django / requests-mock / hypothesis / allure 为何不引入。
- `scripts/test-gui.ps1`：pytest 统一入口（`-Plumbing` 只跑契约、`-Rerun N` 本地查 flaky、`-Parallel` 仅纯函数），一次产出 `draft/reports/{pytest.xml,pytest.html,pytest.json,coverage.xml}`，末行 `TEST_PASS passed=N`。
- `integrations/gpkit/capture.py`：门禁采集/收尾入口（`start` / `stop`），保证"开实例"和"关实例"用同一份代码。
- `integrations/pytest/test_plumbing.py`：gpkit 契约 6 条（model 解析、短行忽略、缺 cli、launch 输出不可解析、diff 未知格式、close 空操作），秒级、不需要真实例。
- `docs/TEST-STACK.md`：这套栈的目录结构、装法、命令、插件逐项取舍（用 / 不用及原因）、两条硬规矩。

### 修复

- `scripts/test-gui.ps1` 里 `& $Python @args` 把参数 splat 成了 PowerShell 自动变量 `$args`（空数组），python 实际拿到零参数进 REPL 干等——"全量入口 5 分钟无输出"的真因，不是插件慢。
- `integrations/gpkit/gp.py` 的 `launch()` 现在等到控件树长出来（`nodes > 1`，最多 8s）再返回。此前 launch 刚回就 `locate`，空树上 0 命中，表现为"同一个用例时红时绿"。
- `tools/shot.py` 纯色判据两处误报：菜单项/标签页/静态文本天生就是"底色上的文字"，加入 `FLAT_BY_DESIGN` 不参与判定；纯文字按钮（关闭标签页 / Copilot / 设置）预算由 10% 调到 40%（至少 3 个）。
- `scripts/integrations-accept.ps1`：采集改走 `gpkit.capture`，收尾不再 `taskkill` 后靠进程名扫；同时校验 pytest 插件在位，pytest 段改调 `scripts/test-gui.ps1`。

### 新增

- `tools/quality.py`：把两份方法论文档里的指标落成一个能跑的命令——`--junit`（可重复，只统计本轮报告，
  避免目录里旧 xml 混进来）、`--assets`（页面覆盖账）、`--leftover`（实例残留），输出
  `QUALITY tests= pass= fail= skip= rate= layers= dur= defects_new= defects_open= reopened= pages= partial= leftover=`，
  趋势写 `draft/reports/quality-trend.jsonl`，缺陷状态机写 `defects.json`（new / fixed / reopened）。
- `scripts/test-product.ps1` 的 `Report-Quality`：每轮在 `finally` 里记账，**失败那一轮也留数**——
  否则指标只统计"好天气"，一失败就看不见。
- `integrations/pytest/test_quality_facts.py`：6 条契约（归一化、缺陷开闭、reopened、通过率、层归属、空报告）。

### 修复

- `tools/quality.py` 的 `norm_msg` 把 `3.4s` 这类单字符数字漏掉了（原正则 `\b\d{2,}\b`），
  同一条缺陷每轮都被算成"新缺陷"，缺陷密度曲线被自己搅乱。改为 `\d+(?:\.\d+)?` → `#`。
- 门禁"实例残留"判据被上一段连坐（同类错第三次，前两次是"按标题判""替用户杀进程"）：
  `mcp` / `mcp-http` 段冒烟用 `taskkill /PID <launch 返回的 pid>` 收尾，而记事本的**窗口进程未必是那个 pid**，
  留下的 5 个 `System32\notepad.exe` 被 `integrations` 的"零残留"判据算成 pytest 没关实例。
  现在两处都改成**基线排除法**：进段前记一次 `notepad`/`mspaint` 的 pid 集合，出段后只认"这一段新冒出来的"。
  - `scripts/integrations-accept.ps1`：先补清理、再判，清不掉才 FAIL，留 `reclaimed leftover ...` 行。
  - `scripts/release-ready.ps1`：`Invoke-Gate` 前后夹同一层清理，打印 `gate-leftover reclaimed=N (...)`，
    **不判 FAIL**——它是证据行，不是判据，否则等于把"一次能过"的门禁改成偶发红。


## [0.1.21] - 2026-12-03

P12：把"能跑一轮"扩成"能被测试框架接住"——探针 × 截图交叉校验 → 推理计划 → 生成 pytest / Robot 脚本。

### 新增

- `tools/shot.py`：读 `desk-snap` 的 raw + model，截屏并画 overlay；判定"控件框是否都在窗口内"与"可点控件框内是否纯色"，末行 `SHOT_MATCH ... verdict=OK|SUSPECT`。截取范围以 UIA 根 bounds 为准，截图前临时置顶、截后取消，避免截到压在上面的终端。
- `tools/plan.py`：从控件树推理测试计划（`docs/plans/<app>.md` + plan.json），可测点分 P0/P1/P2 并标注定位置信度；`--pid` 时在真实例上逐点验证定位（automation_id → name → control_type，只接受 hits==1），未验证通过的点不生成脚本。
- `integrations/gpkit/gp.py`：pytest 与 Robot 共用的薄客户端（`Probe`），所有动作仍是"写文本 / 按属性点击"。
- `integrations/pytest/`：手写验收 5 条（采集、探针×截图一致、定位、点击、画图浮层）。
- `integrations/robot/GpProbeLibrary.py` + `apps.robot`：关键字库 9 个 + 套件 4 条。
- 生成脚本 `integrations/generated/`：pytest 10 条、Robot 10 条，全部来自真实控件树；状态相关控件在运行时不满足时 `skip` 而不是假红。
- `scripts/integrations-accept.ps1`（`-WithIntegrations`）：两应用全链路 + 两套框架 + 零残留收尾。实测 pytest 14 passed / 1 skipped，Robot 12 passed / 2 skipped / 0 failed。
- `docs/INTEGRATIONS.md`：链路、坐标基准、用法、计划推理规则、已知边界。

### 修复

- **实例收尾**：`Probe.close()` 不再只 `taskkill` launcher pid。记事本/画图都是"壳进程 + 窗口进程"，只杀壳会留下窗口；现在按窗口标题拿到持窗 pid，再兜底收掉本次 launch 之后起来的同类进程，最后按标题确认窗口已消失，仍存活则报错。
- **截图坐标基准**：UIA 根 bounds 与 Win32 `GetWindowRect` 混用会让 `in_window` 从 42 掉到 2；统一以 UIA 根框为准，超过 8px 差异输出 `frame_mismatch`。
- **空壳实例**：新建实例前几百毫秒可能只抓到 1 个节点；`Probe.snap` 与门禁都重采最多 3~4 次再判。
- 生成用例只保留 `Document/Edit` 写入与 `Button/TabItem/CheckBox/RadioButton/SplitButton` 的安全点击；MenuItem 缺 `InvokePattern`（`gp_invoke: E_GENERAL`）与关闭/最小化都不生成。

## [0.1.20] - 2026-12-02

P11 起步：把基准从"只有记事本"扩到第二个应用——本地画图（mspaint）。

### 新增

- `desk-launch` 支持应用白名单：`notepad`（缺省）/ `paint`；未知名字直接报错，不接受任意 exe 路径。
- `desk-click` 从"只认 automation_id"扩成 **automation_id > name > control_type**。
- MCP `gp_launch` 增加 `app` 参数（同白名单），`gp_click` 增加 `name` / `control_type`，协议不变。
- 画图启动校验：记事本看 `Document`，画图看 `MSPaintApp`（画图没有 Document）。
- `scripts/paint-accept.ps1` + `mcp/paint-smoke.mjs`（`-WithPaint`）：
  CLI 与 MCP 各走一遍"启动→采集→定位→点击→diff"，收尾杀进程。
- `docs/APPS.md`：支持矩阵、画图实测事实、动作能力变化、局限、再接入一个应用的步骤。

### 踩到的两个坑

- Win11 画图是 Store 应用，**System32 下没有 mspaint.exe**；真实路径是
  `%LOCALAPPDATA%\Microsoft\WindowsApps\mspaint.exe`（0 字节执行别名），
  用别名路径才能 CreateProcessW 起来。
- MCP 的 launch 原来写死"必须采到 Document"，对画图必然失败；改成按应用校验标志节点。

### 真机结果

画图：42 节点、根类 `MSPaintApp`、`image`（画布）唯一命中；
点 `OptionsButton` 弹出浮层：`42 -> 44`、`+2/-0/~0`，连跑 3 次一致；MCP 同场景通过。

### 边界

- 不画图：没有坐标点击/拖拽；画图目前只有验收脚本，没有 `case` 用例；
- `+2` 是版本相关的布局数，脚本只卡"多了、没少、没改值"；
- 只验了 Win11 自带画图，没有第三方应用、多窗口、多标签。

## [0.1.19] - 2026-12-02

P8 起步：把"跑得久"变成可量的数。常驻后端压循环，采 RSS 与句柄，超预算就红。

### 新增

- `scripts/soak.ps1`：起桌面后端 → 循环 `capture → type → capture → diff` →
  每循环采 RSS/句柄 → 中段与末段比 → 收尾必须清掉本轮 SUT 进程。
  判据：RSS 增长 < 5%，句柄变化 |delta| <= 15。
- `release-ready -WithSoak`：12 循环短档，只防"这次改动导致明显爬升"。
- `docs/SOAK.md`：量什么、为什么只量后端、阈值来源、8 小时档怎么跑、证明不了什么。

### 真机结果

40 循环约 2.5 分钟：`rss 53.3MB -> 53.4MB (0.2%)`、`handles 248.6 -> 246.4 (delta -2)`；
20 循环同量级（0.2% / delta -1）。当前路径没有按请求累积的泄漏。

### 边界

- **8 小时真跑没执行**：40 循环是按比例外推，不能替代 DoD 原文的 8 小时；
- 只压桌面后端，不支持 MCP 常驻服务的同样采样；
- 危险控件状态感知、GPU/DPI 缩放仍未做，P8 只能标"部分完成"。

## [0.1.18] - 2026-12-02

P7 收全：MCP 补上 Streamable HTTP 传输，两种传输共用同一套工具层。

### 新增

- `mcp/core.mjs`：工具定义 + 会话（pid/采集序号）+ 调用编排，stdio 与 HTTP 共用；
  `mcp/server.mjs` 变薄，只做 stdio 分帧。
- `mcp/http.mjs`：Streamable HTTP，`POST /mcp` 一条进一条出；`initialize` 发 `Mcp-Session-Id`，
  通知回 202，`DELETE /mcp` 结束会话，`GET /mcp` 405（不推送 SSE），batch 400。
  安全沿用桌面后端：只绑 127.0.0.1、`x-gp-token`（或 Bearer）、带 Origin 必须同源；
  审计写 `logs/mcp-http-audit.jsonl`。
- `mcp/http-smoke.mjs` + `scripts/mcp-http-accept.ps1`（`-WithMcpHttp`）：一轮工具调用，
  外加无 token 401 / 坏 Origin 403 / 无 session 404 / DELETE 204 四个反向用例。
- `docs/MCP.md` 改写：两种传输、HTTP 的"明确不做"、审计与冒烟。

### 真机结果

HTTP 一轮：`gp_launch nodes=37`、`gp_capture nodes=37`、`gp_locate hits=1`、
`uia_act_and_diff diff nodes=37->36 added=2 removed=3 changed=2`；会话 DELETE 204。

### 修复

- 门禁脚本写死端口（7419 / 7421）会在 Windows 动态端口保留区变化时 `listen EACCES`；
  `desktop-accept`、`compare-forms` 改成先真绑一次选空闲端口，`http-smoke` 用系统分配（`port=0`）。

### 边界

- HTTP 不做服务端推送的 SSE 长连接，也不收 batch；依赖这两点的客户端接不上；
- 两种传输都不接受任意 exe 路径、不做坐标点击。

## [0.1.17] - 2026-12-02

P7 的 stdio MCP 与 P9 的三形态一致落地：MCP 能跑完一轮，且和 CLI/桌面给出同一个 diff。

### 新增

- `mcp/server.mjs`：stdio JSON-RPC 2.0，一行一条消息。6 个 tool：
  `gp_launch / gp_capture / gp_locate / gp_click / uia_act_and_diff / gp_version`。
  复合 tool 返回 `{pid, before_nodes, after_nodes, head, wire}`。
- `cli desk-locate / desk-click`：按属性相等定位、按 automation_id 点击（不做坐标点击）。
- 桌面后端 `/api/click`，MCP `gp_click`，三条路的动作能力对齐。
- `mcp/smoke.mjs`：像真客户端一样走 initialize → tools/list → launch → capture → locate → act_and_diff。
- `scripts/mcp-accept.ps1`（`-WithMcp`）与 `scripts/compare-forms.ps1`（`-WithForms`）。
- `cases/p9_forms.txt`：P9 基准场景（先开干净标签页，再写文本）。
- `docs/MCP.md`、`docs/FORMS.md`。

### 真机结果

MCP 一轮：`gp_capture nodes=37`、`gp_locate hits=1`、`uia_act_and_diff diff nodes=37->36 added=2 removed=3 changed=2`。
三形态一致：`cli == desktop == mcp (+2/-3/~2)`。

### 边界

- P7 只落了 stdio，**Streamable HTTP 未做**（ROADMAP 里标"部分完成"）；
- MCP 不接受任意 exe 路径，也不做坐标点击，避免变成远程启动/远程控制鼠标的跳板；
- P9 只比一个场景的 diff 三元组，扩场景前不能宣称全量一致。

## [0.1.16] - 2026-12-02

P6 桌面端：能点开记事本、采集、看 diff 的本地面板，后端带鉴权与审计。

### 新增

- `cli desk-launch / desk-snap / desk-diff / desk-set`：一次调用一件事，按 pid 重新 bind，
  不长期持有 UIA 会话。snap 同时落 raw JSON 与 model 文本；diff 走 `core/diff`，不复制第二份实现。
- `desktop/server.mjs`：127.0.0.1 的 Node 瘦后端。Token（`x-gp-token`）+ Origin 白名单（仅本机同端口），
  页面由后端注入 token，跨站 GET 也拦；所有请求（含 401/403）写入 `logs/desktop-audit.jsonl`。
- `desktop/frontend/index.html`：窗口树 / 采集 / 写入 / 对比，diff 按 +/− 着色。
- `scripts/desktop-accept.ps1` + `release-ready -WithDesktop`：先验 HTTP（400/401/403/launch/capture/type/diff/audit），
  再用 Playwright 真点五个按钮。
- `docs/DESKTOP.md`：架构、接口、鉴权边界（本地面板级，非 OS 隔离）。

### 真机结果

HTTP：launch 成功、capture #1 nodes=37、type ok、capture #2 nodes=36、
`diff nodes=37->36 added=2 removed=3 changed=2`、审计 10 行；UI：1 passed（5.9s）。

### 说明

- 面板是浏览器页，不是原生窗口；安装包留给 P10。
- 单步进程模型的采集延迟约 300–600ms，适合交互不适合高频轮询。

## [0.1.15] - 2026-12-02

P5 的覆盖率口径换成"标注基线"：分母是人工标注表，不是这次采到多少节点。

### 新增

- `core/baseline.mbt`：解析 `tests/samples/notepad_screens.md` 的 S001–S006 表格。
  支持 `class_name=/control_type=/automation_id=/name=`、`name` 含/以…开头、`^\d+ …$` 数字正则；
  裸名字（`ContentTextBlock`）按 automation_id 匹配；按字段组合去重；`—` 行跳到"不可判定"。
  断言里写了 `enabled`/`可点` 的条目，命中节点必须 `enabled=true` 才算过。
- `cli cover <baseline.md> [out.txt] [snapshot.json]`：点一次 `AddButton` 开新标签页，
  等稳后采快照统计——S001 是空白页，拿脏窗口统计没有意义。
- `scripts/cover-accept.ps1` + `release-ready -WithCover`：`items>=15` 且 `coverage>=80%`。
- `docs/COVER.md`：分母来源、采样方式、口径边界。

### 真机结果

`基线条目=22 页面=6 不可判定=1`，`cover items=22 hit=22 missed=0 coverage=100.0%`。
单测 81 条（新增 3 条 baseline 单测）。

### 口径边界

分子只验**定位命中 + enabled**；md 断言列里的 `Value == "hello"`、标题变 `*hello` 这类内容断言
没有自动执行，仍靠 `cases/*.txt` 的用例。所以 100% 是"标注节点的定位覆盖率"，不是"断言全通过"。

## [0.1.14] - 2026-12-02

Sprint 3 首版：生成器把"36 个节点"变成"17 步可跑骨架"，并且由门禁证明它跑得通。

### 新增

- `core/gen.mbt`：从 Snapshot 生成用例骨架。文本面（`Document`/`Edit`）生成
  `set` + `expect value` + `expect attr`；可点节点只生成 `expect exists`（点击有副作用，不盲点）；
  易变节点（名字含"已修改/未修改/个字符"、无 `auto_id` 的 `TabItem`）跳过，不制造必红断言。
- `cli gen <out.txt> [snapshot.json]`：起干净记事本 → 等稳 → 生成 → 自检解析。
- `scripts/gen-accept.ps1`：要求 `coverage=100%`，且把骨架当用例跑通（`failed=0 uncertain=0`）；
  `release-ready -WithGen` 接入。真机 36 节点 / 17 可交互 / 17 断言 / 17 步全过。
- `docs/GEN.md`：生成规则、易变节点过滤、覆盖率口径与已知限制。

### 修正

- **DSL tokenizer 重写**：旧实现按 `"` 切段，`name="文本编辑器"` 会被切成 `name=` + 名字，
  key 的值直接丢失（生成器第一次自检就撞上）。改为字符扫描：空白分词、引号内空白保留、引号不进 token。
- `wait N` 语义改为"**至少等 N，再等稳（上限 N+800）**"。旧语义把 N 当等稳总预算，`wait 50` 配 100ms
  轮询永远凑不出两次一致，整份生成骨架被标成 `UNCERTAIN`。

### 验收

10 门禁 + `-WithCase` + `-WithGen` 全绿；单测 78 条全过；`gen-accept` 17/17 步 PASS；
覆盖率口径为**快照内可交互覆盖率**（标注基线分母尚未接入，P5 DoD 未完全达成，见 `docs/GEN.md`）。

## [0.1.13] - 2026-12-02

Sprint 2 收口：把"天然抖动"和"等稳超时"两件事从噪声变成有名字的信号。

### 新增

- `normalize_name`（`core/model.mbt`）：只屏蔽三类已知抖动——前导 `*`（已修改标记）、
  含"行/列"的状态栏文字、含 `:` 的时间串；数字折叠为 `#`，普通含数字的名字不受影响。
- `StepReport.uncertain` + `CaseReport::uncertain()`：等稳超时（超时前没连续两次一致）标
  `UNCERTAIN`，`ok()` 判否，报告头多一列 `uncertain=`；动作绝不因超时重放。
- `scripts/case-accept.ps1` + `cases/notepad_negative.txt`：正向用例必须 2/2 全过，**反例必须 FAIL**；
  `release-ready -WithCase` 接入（默认不跑，需真桌面）。
- `docs/CASE.md` 补 uncertain 语义与门禁；`docs/DIFF.md` 重写身份键与归一化规则。

### 修正

- 根窗口身份键从 `name=<标题>` 改为 `class=<ClassName>`：记事本一编辑标题就变，旧键会把整棵树
  重键成 `+36/-37`；改后同一次编辑的 diff 收到 `+2/-2/~2`（只剩标签页文字这类真实变化）。

### 验收

9 门禁 + `-WithCase` 全绿；单测 75 条全过；覆盖率 1140/1763 = 64.7%（阈值 55）；
`case-accept` 正向 2/2 PASS、反例按预期 FAIL。

## [0.1.12] - 2026-12-02

Sprint 2 第二块：用例内核落地，`case` 能真跑记事本并给出逐步证据。

### 新增

- `core/case.mbt`：用例文本 DSL 解析器。语法为一行一动作/断言，目标字段 `auto/name/cls/ct`
  以 AND 语义匹配且要求唯一命中；语法错误带行号拒绝。断言 5 类：
  `exists / absent / attr / text / value`，另有 `expect same` 表示"步内 diff 为空"。12 条解析/断言单测。
- `core/case_run.mbt`：用例执行器。每步"采快照 → 动作 → 等稳 → 再采快照 → diff → 断言"，
  动作或断言失败立即停止并保留已执行步骤；报告含节点数、diff 三类计数、等稳耗时与轮询次数。
- CLI `case <case.txt> [report.txt]`：launch → bind → 执行 → 关窗，PASS/FAIL 直出。
- `cases/notepad_type.txt`：P0 冒烟用例，真机 2/2 PASS（`set` + `expect value` + `attr` + `same`）。
- `docs/CASE.md`：语法、断言语义、执行模型、报告格式与已知限制。

### 修正

- `gp_bind_window` 的"新窗口"判定从"新 pid"扩为"新 pid **或** 新 hwnd"：Win11 记事本会把新文档并入
  已有进程（新窗口、旧 pid），旧判定会 `E_BIND_TIMEOUT`。现在开着旧记事本也能绑到新开的窗口，不劫持旧窗口。
- `parse_snapshot` 的失败信息带出 120 字符原文，避免"JSON 解析失败"只能靠猜。
- 修掉 `case_run` 里"拿模型序列字符串当 JSON 再解析"的接线错误：等稳用序列，断言另采一次树。

### 验收

默认 9 门禁全绿（`RELEASE_READY: YES`），单测 57→72 条全过，覆盖率 1080/1728 = 62.5%（阈值 55）；
真机 `cli case cases/notepad_type.txt` 2/2 PASS；成果库 runs=27 / gates=198 / artifacts=83。
`case_run` 另有 3 条假桥单测（全过、断言失败即停、动作失败原因透传），不依赖真记事本。

## [0.1.11] - 2026-12-02

Sprint 2 的地基：先让"两次快照到底差了什么"有个不会撒谎的答案。

### 新增

- `core/diff.mbt`：以"身份键"比较两次快照。身份键 = 从根到节点的路径，每段为
  `control_type|auto=<automation_id>`（没有 automation_id 时退化为 `name=<节点名>`）+ 同键兄弟序号。
  这样同级插入/删除不会把后面所有节点的 id 顺移成"假变化"。
- `ModelDiff`：`added / removed / changed` 三类，`is_empty()` 判"界面没变"，`wire()` 输出
  `+ / - / ~` 前缀的固定格式，可直接 diff。
- `docs/DIFF.md`：身份键规则、输出格式、已知限制（无 automation_id 的节点改名会表现为
  删+加；不比 z-order / 滚动 / 焦点）。
- 6 条单测覆盖：同结构为空、新增、移除、改名（有 auto_id → changed）、同级插入不牵连、
  同键兄弟靠序号区分。

### 验收

默认 9 门禁全绿（`RELEASE_READY: YES`），单测 57 条全过，覆盖率 817/1297 ≈ 63.0%（阈值 55）；
快照刷新为 runs=25 / gates=180 / artifacts=75。

## [0.1.10] - 2026-12-02

部署完不再靠人眼看：线上页面自己会被回读一遍。

### 新增

- `pages.yml` 增加 `live` job（`needs: deploy`）：部署完成后用同一套 Playwright 用例打开
  `SITE_URL`，核对版本号、最近一次运行的状态与门禁计数、最新 run 的 uid。
  页面显示 200 与标题正确还不够——"部署成功但内容是旧版本"照样会被这条抓住。
- 线上用例从"只查 200 + 标题"升级为内容对账：`expect.poll` 等 CDN 回源最多 90 秒
  （等上线，不是等页面变绿），随后逐项比对仓库快照。

### 调整

- README 的工作流表与 Playwright 段落写明两个 job 的分工：`site.yml` 管结构（本地渲染的页面），
  `pages.yml` 的 `live` 只管"线上这份是不是仓库这一版"，不重复跑结构用例。

### 验收

默认 9 门禁全绿（`RELEASE_READY: YES`）；本机带 `SITE_URL` 跑 `npm test` 为 **9 passed**；
快照刷新为 runs=24 / gates=171 / artifacts=71。

## [0.1.9] - 2026-12-02

页面测试从"单独一条工作流"升为默认发布门禁：页面对不上快照，就不许发版。

### 新增

- `scripts/check-site.ps1`：门禁脚本。找不到 node/npm 直接红（不静默跳过），依赖缺失时自动
  `npm ci`，浏览器没缓存才拉一次 chromium，然后跑 `npm test`。
- `release-ready` 默认链变成 **9 门禁**：`deny-warn / version / sleep / md-links / bridge / tests /
  coverage / site / replay`；新增 `-SkipSite` 供没有 node 的机器显式跳过，并打印一行说明。

### 调整

- `ci.yml` 改为 `-SkipReplay -SkipSite -NoStore`：页面测试由 `site.yml` 单独跑，不重复下载 chromium，
  两条流的失败含义仍然分开。
- README 的门禁清单与工作流表同步到 9 门禁 / `site` 的归属。

### 验收

默认 9 门禁全绿（`RELEASE_READY: YES`，覆盖率 61.1%，replay 12 次调用 wire 一致，site 8 条用例通过），
快照刷新为 runs=23 / gates=162 / artifacts=67；线上 <https://walkzzz.github.io/gui_probe/> 已返回 200 且内容为 0.1.8。

## [0.1.8] - 2026-12-02

给看板加一层"人眼之外"的验收：用 Playwright 打开真实渲染的页面，逐项对快照。

### 新增

- `tests/site/`：Playwright 页面测试（8 条有效用例 + 1 条可选线上检查），期望值全部来自
  `data/store-snapshot.json` 与 `moon.mod`，页面与快照不一致即失败。覆盖标题/版本、4 个 KPI、
  门禁矩阵逐格（含老 run 独有门禁在最新列应是 `·`）、运行记录行数与首行、证据清单、
  页脚 5 个链接、390px 窄屏无横向滚动且 KPI 变 2 列，并留一张全页截图。
- `.github/workflows/site.yml`：ubuntu + chromium 跑同一套用例；单独成流，页面挂掉不会把
  "门禁/单测"那条 `ci` 一起标红。

### 修复

- `tests/site/serve.mjs`：建站必须在 webServer 启动之前。Playwright 是先等 webServer 就绪、
  再跑 `globalSetup`，把 build 放在 `globalSetup` 里在干净 checkout 上会先 404 到超时——
  本机没暴露只是因为 `site/` 早就构建过。
- `build_site.py` 给三张表套 `.tw` 横向滚动容器，窄屏不再撑破页面（测试第 7 条即此回归）。

### 验收

默认 8 门禁全绿（`RELEASE_READY: YES`，覆盖率 745/1220 = 61.1%，replay 12 次调用 wire 一致），
本机 `npm test` 8 passed / 1 skipped；远端 `site` 工作流 passing。

## [0.1.7] - 2026-12-02

修 CI 的第一个真问题：链接路径不能写死某台机器的盘符。

### 修复

- `cli/moon.pkg` 的 `/LIBPATH` 从写死 `C:/forGUI/...` 改为由 `scripts/sync-link.ps1`
  在构建前按当前仓库根生成。原来的写法在 CI（`D:\a\gui_probe\gui_probe`）上必然
  `LNK1181`，这正是首次 ci 运行在 "build cli (MoonBit)" 一步失败的原因。
- `scripts/moon-build.ps1` 先 sync link 再 `moon build`，并打印一行 moon 版本，便于对版本差异。
- `ci.yml` 增加 toolchain 版本诊断步（`moon version` / `cargo --version` / `cl`），
  下次失败能直接看出是工具链还是代码。
- `pages.yml` 给 `configure-pages` 加 `enablement: true`，尝试首次自动启用 Pages；
  若仓库 token 无 admin 权限，仍需在 Settings → Pages 手工把 Source 选为 GitHub Actions。

### 验收

本机 `moon-build.ps1` 复跑通过（`Finished. moon: ran 34 tasks`），`LINK_SYNCED C:/forGUI/...`；
`release-ready` 全绿见下一次运行。

## [0.1.6] - 2026-12-02

远程 CI/CD 落地：门禁搬到 GitHub，质量看板上 Pages，打 tag 自动发版。

### 新增

- `.github/workflows/ci.yml`：windows-latest 上装 MoonBit / MSVC / Rust → 构建桥与 CLI →
  `release-ready -SkipReplay -NoStore`（静态门禁 + 单测 + 覆盖率）→ 上传 `coverage.txt`。
- `.github/workflows/pages.yml`：ubuntu 上 `scripts/build_site.py` 读 `data/store-snapshot.json`
  渲染质量看板（门禁矩阵 / 运行记录 / 证据清单）→ GitHub Pages。
- `.github/workflows/release.yml`：tag `v*.*.*` 触发，Release 正文取 CHANGELOG 对应段落，
  附 `data/store-snapshot.json`。
- `scripts/build_site.py`（纯标准库）：本地也能生成 `site/index.html` 预览；`site/` 不入库。
- `scripts/changelog_section.py`：按版本抽 CHANGELOG 段落，verify 缺失返回 1。
- `scripts/vcvars.ps1`：用 `vswhere` 找 vcvars64，替掉脚本里写死的 BuildTools 18 路径，
  本机与 CI 的 VS 布局不同也能构建。

### 变更

- `release-ready` 增加 `-SkipReplay` / `-NoStore`：无桌面环境（CI）显式跳过桌面项与入库，
  跳过会在输出里留一行说明，不假装跑过；默认行为不变。

### 验收

本机 `release-ready`（默认，含 replay）8 门禁全绿；三个 workflow 通过 PyYAML 解析；
`build_site.py` 产出 11KB 页面（最新 run 8/8 门禁、36 行表格）。
CI 侧的真实结论见仓库 Actions；Pages 需在仓库设置里把 Source 选为 GitHub Actions。

## [0.1.5] - 2026-12-02

回放从"额外验收"升级为**默认门禁**；成果库开始留可 review 的快照。

### 变更

- `scripts/release-ready.ps1`：`replay` 移到默认门禁链（第 8 项），不再只在 `-WithE2E` 里跑。
  代价是每次多开一次记事本（约 10 秒），换来"回放 wire 与真实运行逐字节相同"的固定证据；
  `-WithE2E` 现在只追加 `p0-accept` + `compare-models`。
- 门禁顺序固化：deny-warn → version → sleep → md-links → bridge → tests → coverage → **replay**。

### 新增

- `scripts/export_store.py`：把 `data/gui_probe.db` 的元数据（runs / gates / artifacts，不含
  artifact 的 content 大字段）导成 `data/store-snapshot.json`，字段序固定、可 diff。
- `release-ready` 每次入库后自动刷新该快照；db 二进制仍不入库，但"哪个版本跑过哪些门禁、
  挂了什么证据"现在能随仓库走，改动能进 code review。

### 验收

`release-ready`（默认参数，含 replay）全绿：8 门禁 0 failed；快照 `runs=19 gates=129 artifacts=51`。

## [0.1.4] - 2026-12-02

回放能自己跑了：`cli replay` 从录制里读输入，驱动一次完整会话。

### 新增

- `cli replay <record.jsonl> [out.txt]`：读录制 → 用 `Bridge::replay` 当桥 → 从录制里取 `launch`/`bind`
  的原始输入喂回调用 → 跑 `explore` → 输出 wire，打印 `replay 消费 N/M 行` 与 `REPLAY_OK` /
  `REPLAY_MISS: ...`。输入不靠猜，否则严格参数匹配第一次调用就判死。
- `core/uia.mbt` + `uia_stub.c`：`gpw_read_file` / `read_text_file`，整文件读入（失败返回空串）。
- `core/wait.mbt`：`VirtualClock`（不睡觉，时间按 sleep 推进）。回放的 settle 轮数因此确定，
  实测 `stable in 100ms / 2 polls`，不随机器快慢变化。

### 变更

- `ReplayState` 增加 `peek_op` / `peek_args` 只读访问器，供驱动使用；桥内部的校验仍只看录制本身。
- `scripts/replay-accept.ps1`（新）：真实跑一次 explore（同时录制）→ 无记事本回放 → 要求两份 wire 逐字节相同；
  已接入 `release-ready -WithE2E` 作为第 10 个门禁（默认不跑，因为会真开记事本）。
- 单测 45 → 51：解析容错（坏行/空行跳过、args 非数组按空、数字转十进制）、peek 读到头、
  字符串参数逐字比较（多一个空格即 miss）、录制器 12 个操作各落一行且引号反斜杠转义、录制桥不改应答。

### 验收

同一份真实录制（`draft/_p1/record_a.jsonl`，12 行）回放：

```
nodes=45 depth=6 capped=false weak=14
settle: stable in 100ms / 2 polls
wire 写入 draft\_p1\replay_a.txt：OK（2904 字节）
replay 消费 12/12 行
REPLAY_OK
```

回放出的 wire 与录制那次真实 `explore` 的产物**逐字节相同**（3108 字节，`identical: True`）。
`scripts/replay-accept.ps1` 复跑同口径：`GATE_PASS replay: 12 recorded calls, wire identical (2904 bytes)`；
覆盖率 60.1% → 61.1%（745/1220），单测 51 条全绿。

## [0.1.3] - 2026-12-02

回放落地 + 定位链测试 + 第 7 门禁；覆盖率 54.8% → 60.1%（0.1.4 补测后 61.1%）。

### 新增

- `core/replay.mbt` 回放侧：`Bridge::replay(lines)` / `replay_text` / `parse_replay`，
  按序匹配 `op`+`args`，不符立刻 `E_REPLAY_MISS(-99)`；脚本用尽同样判 miss，不兜底。
- `FakeState::answer_find_seq(refs)`：按序给 `find` 一串应答，用来测定位回退顺序。
- `scripts/check-bridge.ps1`（第 7 门禁）：`gp_*`/`gpw_*` 只许出现在 `core/uia.mbt`、
  `core/bridge.mbt`、`core/replay.mbt`、`core/wait.mbt`；先剥字符串字面量再匹配"符号 + 括号"，
  避免错误串里的 `"gp_tree"` 误报（第一版误报 29 处）。
- 单测 37 → 45：回放 5 条（录制→回放等价 / 两遍 wire 逐字节相同 / op 不符 / 参数不符 /
  脚本用尽）、定位链 3 条（排序与空属性 / 回退命中 / 全落空聚合）。

### 变更

- 覆盖率阈值 50% → 55%（实测 61.1%）。

### 修正

- 回放只记**首次** miss：`tree` 失败后 `tree_json` 会读 `last_error`，第二次 miss 会盖掉真实原因，
  报告里只剩"期望 op=tree，实际 op=last_error"。

## [0.1.2] - 2026-12-02

桥接缝：逻辑可注入、轨迹可录制，覆盖率 27.4% → 54.8%。

### 新增

- `core/bridge.mbt`：`Bridge` 17 操作调用面 + `Bridge::real()`；`Session::open_with` 接受注入，
  `Session::open` 行为与 0.1.1 等价（p0 11/11 复跑）。
- `core/fake.mbt`：脚本化假桥 `Bridge::fake(trees)` + `FakeState`（调用轨迹、失败注入）
  + `TestClock` 假时钟 + `fake_tree`/`fake_node` 树构造器。
- `core/replay.mbt` 录制侧：`Bridge::recording(inner)` 输出 JSONL（`op`/`args`/`ret`/`out`）。
- `cli explore <out> [max_nodes] [record.jsonl]`：真实运行同时落一份桥轨迹（实测 12 次调用）。
- 单测 20 → 37 条。
- `docs/FAKE_BRIDGE.md`：缝的位置、假桥纪律、JSONL 格式、回放匹配语义、R1–R5 计划。

### 变更

- `WaitOpts` 增加 `clock`（`WaitClock`），`wait_until`/`settle` 改走注入时钟；生产仍用 `WaitClock::real()`。
- 覆盖率阈值 25% → 50%。

## [0.1.1] - 2026-12-02

门禁脚本化 + 单测首次跑通 + 覆盖率基线。

### 新增

- `scripts/`：`check-deny-warn`、`check-tests`、`check-coverage`、`check-sleep`、`check-md-links`、
  `sync-version`、`release-ready`（串门禁一票通过）。
- `core/model_wbtest.mbt`、`core/wait_wbtest.mbt`、`shared/dto_wbtest.mbt`：20 条白盒用例。
- `CHANGELOG.md` + `shared/version.mbt`（生成物）+ `scripts/sync-version.ps1 -Check` 三方对齐。

### 修正

- 跑覆盖率前必须 `moon coverage clean`，否则改过源码后会报
  `counter length mismatch ... remove stale coverage outputs`。
- `explore` 撞 `max_nodes` 改为**降深度重采**而不是截断树（截断会让覆盖率分母悄悄变小）。

## [0.1.0] - 2026-12-02

首个可用版本：P0 闭环 + P1 探索器。

### 新增

- `native/uia_bridge`：UIA 的 C ABI 桥（19 个导出符号），专用 STA 线程 + 句柄 generation，避免跨线程 COM 与 ABA 复用。
- `gp_set_value` 双路径：ValuePattern 优先，失败退化到 `set_focus` + `{CTRL}a` + `{DEL}` + Unicode 直送（`src/input.rs`）。
- `core/wait.mbt`：`wait_until` / `settle` / `wait_note`；`gpw_sleep`/`gpw_ticks` 是全仓唯一睡眠出口。
- `core/model.mbt`：节点角色分类 + DFS 前序重编号的 wire 文本，两次采集可直接 diff。
- `core/explore.mbt`：先 `settle`（节点数 + 根类型 + 根名）再采集，返回 nodes/truncated/角色直方图。
- `cli`：`doctor`（9 步自检）、`tree`（树快照）、`explore`（模型 + 截图）、`version`。
- `scripts/`：`moon-build`、`p0-accept`、`doctor`、`compare-models`、`store-artifacts`。
- 成果库 `data/gui_probe.db`：`runs/checks/artifacts/gates/logs`，文本正文入库、二进制存哈希；
  已注册为 DBX 连接 `gui-probe store`，可经 DBX MCP 查询。

### 已知限制

- WinUI3 记事本文本区是 `Document`（`RichEditD2DPT`），不是 `Edit`；定位器优先 `control_type=document`，`edit` 仅作回退。
- 记事本会恢复上次未保存草稿，新实例可能一开局就是脏态；标题刷新滞后一次采集，故一律走 `settle`。
- 关闭窗口后会残留一个无窗口的辅助进程，验收脚本负责清理。
- 覆盖率仅统计 MoonBit 侧（`core`/`shared`/`cli`），Rust 桥不在其中。
