# 测试栈模板（pytest + Robot Framework）

这一套是 gui-probe 的**固定测试骨架**：装哪些插件、放哪里、怎么跑、报告落在哪，
全部写死在这四个文件里，不再逐轮临时试脚本。

| 文件 | 作用 |
| --- | --- |
| `pytest.ini` | 全局约定：测试路径、硬超时 180s、marker 定义、xfail 严格 |
| `integrations/requirements.txt` | 依赖清单（版本锁定），`pip install -r` 一条命令装齐 |
| `scripts/test-gui.ps1` | 统一入口：超时 / 覆盖率 / HTML / JSON / JUnit 报告一次出 |
| `integrations/pytest/conftest.py` | 夹具与两条铁律：每个用例一个干净实例、结束必关；禁止并行 |

## 目录

```
gui-probe/
├─ pytest.ini                     # 全局配置（门禁与本地都读这一份）
├─ integrations/
│  ├─ requirements.txt            # 测试栈依赖清单
│  ├─ gpkit/gp.py                 # pytest 与 Robot 共用的薄客户端
│  ├─ pytest/
│  │  ├─ conftest.py              # probe / paint_probe 夹具，close() 收尾
│  │  ├─ test_apps.py             # 手写验收 5 条（真实例）
│  │  ├─ test_plumbing.py         # gpkit 契约 6 条（纯函数，秒级）
│  │  └─ test_targets.py          # 目标档案契约 6 条（纯函数，秒级）
│  ├─ robot/
│  │  ├─ GpProbeLibrary.py        # 自定义关键字库（RF 最强扩展点）
│  │  └─ apps.robot               # 手写套件 4 条
│  ├─ generated/                  # plan.py 生成的骨架，不手改
│  └─ products/<target>/          # test-product 生成的产品回归套件，不进 testpaths
├─ targets/<name>.json            # 一个产品一份档案：启动/深度/env/导航/identity/deny
├─ scripts/
│  ├─ test-gui.ps1                # pytest 统一入口
│  ├─ test-product.ps1            # 产品回归全链路（采集→测试点→套件→残留）
│  └─ integrations-accept.ps1     # 门禁：探针→截图→计划→pytest→Robot→零残留
└─ draft/reports/                 # 报告产物（不入库）
   ├─ pytest.html / pytest.xml / pytest.json
   └─ coverage.xml
```

## 装

```powershell
<python> -m pip install -r integrations/requirements.txt
```

## 跑

```powershell
scripts\test-gui.ps1                                  # 手写验收 + 生成骨架（默认）
scripts\test-gui.ps1 -Plumbing                        # 只跑 gpkit 契约，不起实例
scripts\test-gui.ps1 -Rerun 2                         # 本地排查 flaky，失败重跑 2 次
scripts\test-gui.ps1 -Parallel                        # 仅纯函数用例允许并行
scripts\test-product.ps1 -Target cad                  # 产品回归全链路（约 15 分钟，独占前台）
scripts\integrations-accept.ps1                       # 门禁全链路（含 Robot 与零残留断言）
scripts\integrations-accept.ps1 -WithCad               # 门禁里再加一条产品回归
```

## 插件取舍（对应"高频插件清单"）

**用**：

| 插件 | 为什么在这个项目里真的需要 |
| --- | --- |
| `pytest-timeout` | 坐标注入/等窗口可能卡死；180s 硬熔断，门禁不被拖住 |
| `pytest-xdist` | 只给纯函数用例提速；GUI 用例被 conftest 硬拦（抢同一个前台窗口） |
| `pytest-rerunfailures` | 本地排查 flaky 用；**门禁不开**——重跑会把真 bug 洗成绿 |
| `pytest-mock` | mock `cli` 输出、故障注入（`test_plumbing.py` 已在用） |
| `pytest-cov` | 覆盖 `integrations/gpkit`；`tools/*.py` 是子进程跑的，不计入覆盖 |
| `pytest-html` / `pytest-json-report` / `junitxml` | 人看 HTML、CI 读 JSON、门禁读 JUnit |

**不用**（清单里有，但本项目场景不成立）：

| 插件 | 不用的原因 |
| --- | --- |
| `pytest-playwright` | SUT 是 Windows 桌面程序；前端另有 Playwright 直跑，不经 pytest |
| `pytest-asyncio` / `pytest-httpx` / `responses` / `requests-mock` | 没有 async 用例；HTTP 面是 MCP，用 CLI 与页面验证 |
| `pytest-django` / `pytest-flask` | 不是 Web 应用 |
| `pytest-randomly` / `pytest-dependency` / `pytest-order` | GUI 用例依赖实例与顺序，随机化只会制造假红 |
| `allure-pytest` | 需要 Allure CLI + Java；HTML + JSON 已够门禁与排查 |
| `hypothesis` | 输入是"坐标 + 控件树"，属性基测试收益低于维护成本 |
| `pytest-bdd` | 已有 Robot 承担关键字/表格驱动的角色，不叠加第二套 DSL |

Robot Framework 侧同理：`BuiltIn` / `OperatingSystem` / `Process` / `Collections` / `String` /
`DateTime` 直接用；Web 与 API 库（`Browser`、`SeleniumLibrary`、`RequestsLibrary`）不装，
因为 SUT 不是 Web；Windows GUI 用**自定义 Python 关键字库** `GpProbeLibrary.py` 包 `gpkit`，
不引 `AutoItLibrary`（UIA 已由 Rust 桥负责，再叠 AutoIt 是多一套驱动）。

## 两条铁律（写进 conftest，不是口头约定）

1. **每个用例一个实例，结束必关**。`probe` / `paint_probe` 夹具 `yield` 后无条件 `close()`；
   `Probe.close()` 按窗口标题拿真正持窗 pid，再兜底收本次 launch 之后的同类进程，
   最后按标题确认窗口消失，仍存活直接报错。门禁另查 `notepad`/`mspaint` 进程数为 0。
2. **禁止并行**。`pytest_configure` 检测到 `PYTEST_XDIST_WORKER` 即 `UsageError`，
   把"用 -n 跑 GUI 用例"从"概率性假红"变成"立刻报错"。

## 报告约定

- `draft/reports/pytest.html`：人看，自带用例耗时与环境信息。
- `draft/reports/pytest.json`：CI/脚本机读，字段稳定。
- `draft/reports/pytest.xml`：JUnit，门禁与外部 CI 都能直接吞。
- `draft/reports/coverage.xml`：`integrations/gpkit` 行覆盖，低于阈值由 `release-ready` 的 coverage 门禁判。

