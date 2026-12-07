# 目标档案（targets/*.json）

工具链本身不认识任何具体产品。换一个被测应用，只加一份档案：

```json
{
  "name": "cad",
  "app": "path:C:\\Users\\Administrator\\AppData\\Local\\CAD\\cad.exe",
  "exe_name": "cad.exe",
  "depth": 14,
  "min_nodes": 40,
  "env": { "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": "--force-renderer-accessibility" },
  "identity": { "class": "rb-body" },
  "nav": {
    "tab_type": "TabItem",
    "sub_suffix": "-arrow",
    "ribbon_prefix": "rb-",
    "status_prefix": "sb-",
    "panels": ["app-btn", "search-btn"],
    "panel_title": "rb-panel-title",
    "deny_suffix": "close"
  },
  "deny": ["账户", "设置", "帮助", "Account", "Settings", "Help"]
}
```

## 字段含义

| 字段 | 作用 | 不填的默认 |
|---|---|---|
| `app` | `desk-launch` 的启动目标，`notepad` / `paint` / `path:<绝对路径>.exe` | 必填 |
| `exe_name` | 收尾按这个进程名判残留 | 取 `app` 的文件名 |
| `depth` | `desk-snap` 的控件树深度。WebView2 要 14 才看得到 DOM 层 | 6 |
| `min_nodes` | 判定"无障碍树建好了"的最小节点数，采集/等待都用它 | 25 |
| `env` | launch 前注入的环境变量（WebView2 必须开强制可访问性） | 空 |
| `identity` | "这一页是谁"的判据：`{"class": "rb-body"}` 或 `{"auto": "..."}` | 空（退回节点数） |
| `nav.tab_type` | 标签页的控件类型 | `TabItem` |
| `nav.sub_suffix` | 下拉箭头的类名后缀 | `-arrow` |
| `nav.ribbon_prefix` | 功能区下拉的类名前缀（随标签页变） | `rb-` |
| `nav.status_prefix` | 状态栏下拉的类名前缀（每页都有，只采一次） | `sb-` |
| `nav.panels` | 顶栏面板的类名（应用菜单、命令搜索这类全局入口） | 空 |
| `nav.panel_title` | 功能区**面板标题**按钮的类名前缀（点开是一整列命令，如 `绘制`/`修改`）。类名常是"基础类 + 状态类"（`rb-panel-title has-more`），所以只按前缀认，后面跟什么都算 | 空（不采） |
| `nav.icon_only` | 类名里带这个标记的按钮，界面上只画图标。采集时会**悬停**读它的提示文字（`删除 命令：ERASE (E)`），因为它的内容不在名字里 | 空（不悬停） |
| `deny` | 这个产品上额外要躲开的 **控件名**（整名相等才拦） | 空 |
| `nav.deny_suffix` | 名字以它结尾的也算危险（默认 `close`） | `close` |

基础危险名单（关闭/退出/保存/打开/新建/打印/导出/登录/卸载/更新）在 `gpkit/target.py` 的 `BASE_DENY`，档案里的 `deny` 是并集，不是替换。

危险名一律按**整名相等**判定，不做子串：状态栏上"捕捉栅格设置"只是展开一个浮层，被 `设置` 子串命中就永远采不到；真会弹系统窗口的是名字正好叫"设置"的控件。`deny_suffix`（默认 `close`）走另一条规则：类名/标识以它结尾的一律跳过，用来挡标题栏关闭按钮。

## 一份档案怎么跑起来

```powershell
# 全链路：采页面（含子面板）→ 生成测试点 → 跑套件 → 查残留
scripts/test-product.ps1 -Target cad

# 只跑套件
scripts/test-product.ps1 -Target cad -SkipCapture

# 门禁里带上产品回归（默认不开，会独占前台约 15 分钟）
scripts/integrations-accept.ps1 -WithCad
```

跑之前目标应用**不要开着**：单实例应用会把新启动转交给已在跑的那份，采到的基线就不是本次创建的。
脚本发现已在跑会直接拒绝，不替你杀：

```
PRODUCT_REFUSED reason=instance-running pids=1234            （exit 2）
```

确认可以丢掉那份实例（未保存内容会一起没）再加 `-KillForeign`；门禁里则会输出 `GATE_REFUSED`（exit 2），
与"回归失败"区分开。

产物固定三处，文件名跟目标走：

- `draft/integrations/<target>/pages/` 页面资产（raw / model / png / overlay / index.json / pages.md）
- `docs/plans/<target>-pages.md` 测试点文档
- `integrations/products/<target>/test_<target>_pages.py` 套件（不进 `pytest.ini` 的 testpaths，不会被框架门禁误收）
- `draft/reports/<target>-product.xml|html` 报告

`-MaxSub` 是**投递预算**，不是准入条件：`-MaxSub 2` 不判失败，但 `index.json` 会写
`coverage`（每类导航 `found` / `captured`）、`partial: true` 和 `skipped`，页面文档与测试点文档顶部同步打印：

```
覆盖：标签页 6/6、功能区下拉 2/10、状态栏下拉 2/3、顶栏面板 2/2
     （功能区下拉 少 8、状态栏下拉 少 1：未采集，属未验证覆盖，不等于不存在）
```

要全量就 `-MaxSub 0`。**看到"少 N"时不要当成"产品只有这些"**——那是没采，不是没有。

## 图标按钮：内容只能悬停拿到

界面上只画一个图标的按钮（CAD 里类名带 `icon-only`，共 17 个：删除/分解/偏移/图层开关/剪贴板…），
无障碍树里的 name 只有半个名字或为空，**真正的命令名和快捷键只在悬停气泡里**：

```
hover 删除 → ToolTip 'tooltip show' → 删除 命令：ERASE (E)
```

采集时对每页的候选逐个悬停，结果写进 `index.json` 的 `tips`（`got` / `none` 分开记），
页面文档与测试点文档各有一张"图标按钮"表。两条必须注意的实现细节：

- **残影**：相邻图标只差 40px，气泡刷新有延迟，直接连悬停会读到上一个按钮的文案。
  所以每次都先把鼠标 park 到画布空白，再移过去；判据是"气泡在鼠标**下方**且水平居中"，
  不是"离谁近"——实测残影可能比新气泡更近（距鼠标 4px vs 42px）。
- **没有气泡**：有的控件就是不弹。记 `state=none`，不用按钮名假装成提示。

预算 `--max-tips`（默认 0 = 全部），每页报账 `candidates / got / none / skipped`。

## 新增一个产品的顺序

1. 先 `desk-launch` 手动起一次，确认能拿到控件树（WebView2 记得带 `--force-renderer-accessibility`）。
2. 写 `targets/<name>.json`，`depth` 从 6 往上试到能看见业务控件为止。
3. `scripts/test-product.ps1 -Target <name>`，页面采集失败会直接报"点了没变化 / 没到目标页"，不会静默存错页。
4. 测试点文档里 review 一遍"覆盖缺口"，再决定要不要把这些点转成手写用例。
