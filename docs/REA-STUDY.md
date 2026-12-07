# REA 方法论：读完之后真正改了我们代码的那些规矩

对象：[morluto/rea](https://github.com/morluto/rea)（MIT，`Reverse Engineer Anything`）。它把逆向做成
"agent 能调、结论带证据、边界写清楚"的流水线。我们做的是 GUI 自动化测试，问题形状几乎同构：
**看见一个东西 → 反复戳 → 得出可复现的结论 → 说清结论适用到哪为止**。

这份文档只记两件事：它的规矩是什么；我们哪一行代码因此改了。

---

## 一、它的结构（照抄的是这个，不是领域代码）

```
domain（语义与契约）
   ↑
provider（Ghidra / IDA / Frida / X11 …）
   ↑
application（共享工作流：谁都能调的用例）
   ↑
CLI 与 MCP（两个薄壳，不许各自实现一遍判定）
```

工具面按**分析者的问题**分形状，不按上游命令分：

| 形状 | 回答什么 | 我们的对应 |
|---|---|---|
| `inspect` | 一个对象的事实 | `desk-snap` / `Probe.snap` |
| `search` / `list` | 候选有哪些 | `nav_candidates` / `pages.py` 发现导航 |
| `trace` | 关系与路径 | `_goto` 的"先切走再切回"路径 |
| `compare` | 成对差异 | `diff`：期望页 vs 实测页 |
| `workflow` | 反复出现的组合 | `testpoints.py`（页 → 测试点 → 套件） |
| `observe` / `capture` | 运行时行为 + 生命周期 + 收尾 | `pages.py` 采集 + `Probe.close()` |

一句话：**工具按问题命名，不按实现分层命名**。我们的 `pages.py` 只做 capture，不顺手判页面好坏；
判页面好坏的是 `gpkit.page.signature` 与套件里的断言。

---

## 二、四条已落地的规矩（每条都能指到代码）

### 1. 开跑前拒绝，而不是替用户杀进程

> "Before writing anything the command refuses to start if a window of the application is
> already open" — 因为单实例应用会把新启动**转交**给已在跑的那份，基线根本不是本次创建的。

原来我们是 `Get-Process cad | Stop-Process -Force`：既可能杀掉用户没存的图，又让"launch 成功"变成假象。

现在（`scripts/test-product.ps1`）：

```
已存在实例 → PRODUCT_REFUSED reason=instance-running pids=…   exit 2
强制才加 -KillForeign（明说未保存内容会丢）
```

### 2. 收尾按"归属"判，不按"名字像"判

> "a PID and executable path alone do not establish ownership after exit or reuse"

- 身份 = `(pid, create_time)`，`_claim()` 登记当时的子孙（WebView2 渲染进程也在这棵树上）。
- `own_pids()` 只认身份命中或父链能追到已登记 pid 的进程；pid 号被复用则不认。
- `alive_count()` = "本次实例还活着几个"，不是"系统里有几个 cad.exe"。**用户自己开着的实例不该把我们的用例判红。**
- `close()` 两轮 terminate → kill → 再等，仍残留就抛错并报 pid，不静默成功。

**这一步我们犯过两次同类错**：第二次是 `close()` 用窗口标题判"窗口还在不在"——用户自己也开着记事本，
同名窗口被当成"没关干净"，4 条验收在 teardown 集体报错。修法与进程一致：窗口的 owner pid 必须在登记表里，
且创建时间对得上。**归属与有效性是两件事**：窗口在不在 ≠ 窗口是不是我的。

### 3. 边界事实只解析一次

> "Give each interpretation and resource a clear owner. Consumers must use that owner's parsed
> facts rather than reinterpret raw source."

同一件事原先写了三份：采集时判"这页是谁"、生成测试点时判一遍、生成套件里再判一遍。一份漂了就是
"页采对了、套件认不出来"这种没法追的偏差。

`integrations/gpkit/page.py` 是唯一 owner：`body_of` / `signature` / `unique_named` / `slugify` / `denied`。
采集、生成、断言三处全部 import。**契约测试** `integrations/pytest/test_page_facts.py` 5 条钉住口径：
签名只看结构（类型 + 稳定标识），不看坐标和文案；`deny` 是整名相等，不做子串。

### 4. 准入上限 vs 投递预算

> "Admission limits … refuse or stop work. Delivery budgets size inline output for the consumer,
> never refuse, and keep the complete result retrievable."

- 准入：`min_nodes`、超时、单实例 —— 不满足就拒绝或停。
- 预算：`--max-sub`、每页列 6 个控件 —— 只决定输出多少，**绝不因此判失败**。

两类混在一起就会出现"为了少输出而少测"的假绿。

---

## 三、这一轮新吸收的三条（0.1.22 P13f）

### 5. "没找到"必须说出来，不能返回空的成功

> "A workflow that finds none of its inputs says so and names what it did find, as counts,
> instead of returning an empty success."

`tools/pages.py` 以前在导航规则一条都没命中时，会安静地只存一张根页 —— 下游看到的是"这个产品只有一个页面"。
现在：

```
PAGES_REFUSED reason=no-nav-candidates nodes=155 depth=14 target=cad
```

`test-product.ps1` 把它翻成 `PRODUCT_REFUSED reason=no-nav-candidates`（exit 2）：**这是没看懂树，不是产品只有一页**，
该去调 `depth` / `nav` 规则，而不是收货一份假完整的资产。

### 6. 发现 / 已查 / 已存 三个数分开记

> "if ten applicable records are discovered, eight are examined, and five are returned, the five
> returned records do not establish complete coverage of the ten."

`index.json` 新增 `coverage`（每类导航 `found` / `captured`）+ `partial` + `skipped`，
`pages.md` 与测试点文档顶部各有一行：

```
覆盖：标签页 6/6、功能区下拉 4/12、状态栏下拉 2/4、顶栏面板 2/2
     （功能区下拉 少 8：未采集，属未验证覆盖，不等于不存在）
```

以前 `-MaxSub 2` 是悄悄生效的：文档写"页面数 13"，读者会以为这产品的下拉就这么多。
现在**预算仍然不判失败**，但覆盖边界必须出现在产物里。

### 7. 固定 sleep 不是同步

> REA 的驱动等**事件**（`window_open` / `checkpoint`），不等固定时长。

`tools/pages.py` 的 `time.sleep(0.2~0.6)` 全部换成 `wait_until(predicate, timeout)`：轮询粒度就是重新取一次树，
条件成立即走。实测总时长 506s → 496s，页数与签名不变——说明原来那批 sleep 里确实有白等；
更重要的是慢机器上不再随机假红。

---

## 四、顺带修掉的（照抄之后才暴露）

| 现象 | 真因 | 处置 |
|---|---|---|
| 页面数 13→11，状态栏下拉全丢 | `deny` 子串匹配，`设置` 命中"捕捉栅格设置" | 整名相等 + `deny_suffix`，补 6 条档案契约 |
| 点完"没变化"被判失败 | 启动即停在"开始"页，点自己本来无变化 | 无变化但标题已是目标标题 → 放行 |
| 子面板阶段 `AttributeError` | 把 `Path` 当 `Snap` 传进 `click_at` | 行内留 `Snap`，写 `index.json` 时剔除 |
| 子面板偶发"打不开" | 状态栏浮层整块替换功能区，节点 155→93 | 判据改"签名变化 + 节点 ≥ 40"，不看涨跌 |
| 画图截图整片错位（`probe/screenshot disagree`） | `bring_to_front` 无条件 `SW_RESTORE`，把最大化窗口改成还原态，UIA 框与 Win32 框对不上 | 只在 `IsIconic` 时还原，否则 `SW_SHOW` |
| 门禁把"拒绝启动"算成失败 | 只认 `PRODUCT_PASS` | 识别 `PRODUCT_REFUSED` → `GATE_REFUSED`（exit 2），与回归失败区分 |

---

## 五、明确不照抄的

- **不引入 MCP 外壳**：现在是"脚本 + pytest"，调用方是人（和 agent 走命令行）。等出现第二个调用方再加薄壳，
  否则两套语义会各自演化。
- **不引入 Evidence 账本 / 快照哈希体系**：REA 服务"结论要能被复核"的取证场景；我们的产物已是每页
  raw + model + png + 签名，加账本只增加维护面。
- **不做 Linux/X11**：平台能力差异，不是设计差异。
- **不做 provider 方言层**：我们只有一个 provider（Windows UIA），没有"同一操作多种引擎"的问题。

---

## 六、还欠的

- **`likely` 之外的失败分类**：REA 把"请求本身不合法"与"合法请求但目标解析不到"分开（`invalid_request` vs
  目标问题），恢复建议完全不同。我们现在只有 `ProbeError` 一种异常，文案里写清下一步，但机器分不开。
- **事件流**：`Probe` 是"调用 → 返回"，没有中间事件。要覆盖"加载中/忙碌态"时再引。
- **收尾重试的可证明性**：`close()` 抛错后没有"再试一次并证明已释放"的能力，目前靠人看日志。
