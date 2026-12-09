# 运行手册

这份文档回答"在这台机器上怎么把它跑起来、跑挂了怎么判断"。设计取舍看
[QUALITY-CONTROL.md](QUALITY-CONTROL.md)，采集踩坑看 [PROBE-PLAYBOOK.md](PROBE-PLAYBOOK.md)，
这里只讲操作。

## 一、第一次上手

```
pwsh -NoProfile -File scripts\preflight.ps1     # 环境体检，先看有没有 FAIL
pwsh -NoProfile -File scripts\moon-build.ps1    # 构建 cli + 放置 uia_bridge.dll
pwsh -NoProfile -File scripts\p0-accept.ps1     # 最小真机验收（记事本）
pwsh -NoProfile -File scripts\release-ready.ps1 # 十二项门禁
```

`preflight` 的 WARN 要读，它对应的正是踩过的坑：PATH 缺 System32（cmd 消失）、
8788 被上一轮占着、残留 cad 进程、pages 没有资产、`draft\.run.lock` 挂着。

四步都绿，环境就是可用的。

## 二、日常按改动选档

```
pwsh -NoProfile -File scripts\test-affected.ps1          # 只给建议
pwsh -NoProfile -File scripts\test-affected.ps1 -Run     # 按建议真跑
```

| 改了什么 | 跑什么 | 量级 |
|---|---|---|
| 文档、版本号、门禁脚本 | `static`（deny-warn / version / sleep / md-links） | 8 秒 |
| core / cli / shared / native / desktop / mcp / cases | `build` + `bridge` | 45 秒 |
| tests / pytest.ini | `contract`（tests + coverage） | 70 秒 |
| tests/site / build_site.py / store-snapshot | `site` | 15 秒 |
| tools/testpoints.py / plan.py / integrations/products/* | `product:<n>:suite`（重生成，不重采） | 20 分钟 |
| tools/pages.py / integrations/gpkit/* / targets/* | `product:<n>:full`（必须重采） | 22 分钟 |
| 认不出的文件 | 全量六段 | 24 分钟 |

**认不出就全量**是刻意的：漏跑一次得到的绿灯，比多跑十分钟贵得多。

## 三、一套新产品从零到绿

```
pwsh -NoProfile -File scripts\new-target.ps1 -Name myapp -App "path:C:\Apps\myapp.exe" -Depth 8 -MinNodes 25
pwsh -NoProfile -File scripts\test-product.ps1 -Target myapp -MaxSub 0
```

第二步内部四段：采集（`tools/pages.py`）→ 生成测试点与套件（`tools/testpoints.py`）
→ 跑套件（pytest）→ 收尾与度量（`scripts/_sut.ps1`、`tools/quality.py`）。

新增档案时要写 `severity` 段，否则台账会是一片 `unrated`（`QUALITY_NOTE` 会提示）：
切页不通给 `blocker`、功能入口打不开给 `major`、结构漂移与已知限制给 `minor`。

## 四、红灯怎么读

先看前缀，再看退出码——两者的组合直接决定"该不该重试"。

| 前缀 | 退出码 | 意思 | 该做什么 |
|---|---|---|---|
| `PRODUCT_PASS` | 0 | 通过 | — |
| `PRODUCT_FAIL` | 1 | 用例失败或收尾有残留 | 改代码，别重试 |
| `PRODUCT_REFUSED` | 2 | 用户实例在跑 / 另一个流水线在跑 | 等人，或 `-KillForeign`（会丢未保存内容） |
| `ADMIT_FAIL` | 3 | python / 档案 / exe / 页面资产缺 | 修环境后重跑 |
| `HARNESS_FAIL` | 4 | 采集崩、生成器崩、报告没写、树看不懂 | 报工具 bug，重试无用 |

`GATE_FAIL <name>: …` 是门禁十项各自的红，`GATE_PASS` 才是绿；`RELEASE_READY: YES|NO`
是总结论。任何一项没跑却说"跳过"——那就是假绿，按红了算。

质量行这样读：

```
QUALITY tests=29 pass=29 … defects_new=0 defects_open=0
STATE p=100.0% cΔ=n/a d=n/a e=n/a τ=0.07d tfb=1189.8s f=0.0%
STATE_MISSING cΔ d e（…）
SENSOR trust=true
QUALITY_DEFECTS open=3 product=2 infra=1 | severity: blocker=1 major=2
QUALITY_TOP D-003 blocker test_cad_pages::test_tab_reachable（切页不通…）
```

`n/a` 是"这个分量算不出来"，不是 0。`infra` 的红是测试系统自己的事，
别去改业务代码；`unrated` 说明 severity 规则没覆盖，先去补规则。

`SENSOR trust=false` 时，**这一轮的 p 不许当趋势基点、也不许拿来宣布改进**：
f ≥ 10%、采集 `partial=true`、有 `unopened`、有残留实例，四条中任一成立就算传感不可信。
原因写在 [CONTROL-CARD.md](CONTROL-CARD.md) 的 R4/R5——测量本身不可信时，
数字越好看越危险（0.1.32 就吃过一次：12 个下拉采成同一个页，`partial` 还说 false）。

## 五、并发

同一时间只允许一个流水线跑：`draft\.run.lock` 记 pid，第二个进程会
`PRODUCT_REFUSED reason=runner-busy` 并退出 2。并发跑出来的两份结果都不可信——
采集会清空资产目录、套件抢前台和 8788、报告互相覆盖。

持锁进程已经死了的话，下次运行会自动接管（打印 `stale lock …接管`）；
急用也可以直接删锁文件。

## 六、发版

```
# 1. moon.mod 里的版本号 + CHANGELOG 加一段
pwsh -NoProfile -File scripts\sync-version.ps1
# 2. 先提交（不 tag）：产品层证据必须对应一个确定的提交
git add -A; git commit -F draft\_commit_msg.txt
# 3. 再跑产品层——工作区此时是干净的，证据里的 dirty=false
pwsh -NoProfile -File scripts\test-product.ps1 -Target cad -MaxSub 0
# 4. 门禁必须 RELEASE_READY: YES
pwsh -NoProfile -File scripts\release-ready.ps1
# 5. 打标签推送
git tag -a v0.1.x -m "…"; git push origin master --tags
pwsh -NoProfile -File scripts\moon-build.ps1             # 重建二进制，version 要跟着变
```

**顺序不能倒。** 2 和 3 调过来，证据里就只会留下一个干净的 sha，而它验的是"那个 sha + 没提交的改动"——提交之后谁也复现不出来。`check-evidence.ps1` 现在会直接判 `EVIDENCE_FAIL reason=dirty` 拦下来。

万一 3 跑红：修完要重新 commit，再跑 3、4。
`ci.yml` / `site.yml` / `pages.yml` 会在 master 上跑；桌面相关的段在 CI 上跳过
（托管 runner 没有交互式桌面），由本机负责。

## 七、常见故障速查

| 现象 | 先看 |
|---|---|
| `cmd` / `taskkill` 报"不是命令" | PATH 缺 System32，`preflight` 会标 WARN |
| site 门禁三条全红/全绿 | 8788 被残留服务占着，测的是旧页面 |
| `GATE_FAIL site: 端口 8788 已被 pid=… 占用` | 按提示 `Stop-Process` |
| 报告有结果但内容是上一轮 | 别删旧报告就直接跑；`stale-report` 会红 |
| 门禁报残留实例 | 对比 `desk-launch` 的 `pid=` 与实例真实 pid |
| 用例单跑过、全量挂 | 顺序依赖，不是产品坏；看 PROBE-PLAYBOOK |
| 下拉"采到了"但页里没有菜单项 | 点击没打开，被存成重复页；看 `unopened` |
| `QUALITY … n/a` | 这个分量没有口径，不代表健康 |