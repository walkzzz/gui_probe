# 多应用支持（P11）

平台原来只认记事本。画图（mspaint）是第二个基准，选它是因为它换了一套 UI 栈：
`MSPaintApp` 根窗口、没有 `Document`、画布是一个 `Group`，而不是 RichEdit 文本框。
能跑通，才算证明采集/定位/动作/diff 不是给记事本定制的。

## 支持矩阵

| 应用 | 启动 | 采集 | 定位 | 动作 | 门禁 |
| --- | --- | --- | --- | --- | --- |
| 记事本（notepad） | `desk-launch` | 37 节点 | `Document` 等 | 写文本 / 点按钮 | p0/case/cover/mcp/forms |
| 画图（paint） | `desk-launch paint` | 42 节点 | `image`（画布） | 点按钮（无坐标） | `paint-accept` |

启动只认白名单 `notepad | paint`，未知名字直接报错。MCP 的 `gp_launch` 也是同一个白名单
（`app` 参数，缺省 notepad），不接受任意 exe 路径。

## 画图的实测事实

1. **System32 下没有 mspaint.exe**。它是 Store 应用，只有执行别名：
   `%LOCALAPPDATA%\Microsoft\WindowsApps\mspaint.exe`（0 字节 reparse point）。
   用别名路径直接 `CreateProcessW` 能起来；`C:\Windows\System32\mspaint.exe` 会 `E_LAUNCH`。
2. 根窗口类是 `MSPaintApp`，节点 42 个；**没有 `Document`**，所以 MCP 的 launch 校验
   从"必须采到 Document"改成"按应用校验标志节点"（画图看 `MSPaintApp`）。
3. 画布是 `Group`，`automation_id=image`，唯一命中。
4. 工具按钮只暴露了分组（`工具`/`画笔`/`形状`/`颜色`），组内的具体工具**没有**列进树；
   能稳定点到的是 `OptionsButton`（工具栏选项）。
5. 点 `OptionsButton` 会多一层"主机弹出窗口"浮层：42 → 44 节点，`+2/-0/~0`。
   连跑 3 次结果一致；第二次点同一个按钮不再变化（浮层已开）。

## 动作能力的变化

`desk-click` 从"只认 automation_id"扩成 **automation_id > name > control_type**：

```powershell
cli desk-click <pid> "OptionsButton"                 # 按 automation_id
cli desk-click <pid> "" "放大" "Button"               # 按 name + control_type
```

MCP 的 `gp_click` 同步支持 `name` / `control_type`，协议不变。

## 门禁

`scripts/paint-accept.ps1`（`release-ready -WithPaint`）：

- CLI 形态：启动 → 采集（≥40 节点且含 MSPaintApp）→ 定位 `image` 唯一 → 点 `OptionsButton`
  → 等 300ms → 再采 → diff（要求 `added>=1`、`removed=0`、`changed=0`，不锁死到 2）；
- MCP 形态：`gp_launch(app=paint)` → capture → locate → click → diff，末行 `MCP_PAINT_PASS`；
- 收尾必须杀掉本轮画图进程。

## 局限（现在还不能宣称的事）

- **不画图**：没有坐标点击/拖拽，画布上的笔触操作做不了；点的是按钮，不是画布。
- **用例格式仍是记事本形状**：`set ct=Document` 对画图无意义，画图目前只有验收脚本，没有 `case` 用例。
- `+2` 浮层是**版本相关**的：Store 更新改了工具栏布局，这个数会变；脚本只卡"多了、没少、没改值"。
- 只验了 Win11 自带画图；没有测第三方应用，也没有测多窗口/多标签。
- 定位按第一命中：同名控件（如两个"放大"）会拿到 BFS 里先遇到的那个，不保证是用户想点的那个。

## 再接入一个应用的步骤

1. `cli/main.mbt`：`app_known` 加名字、`app_exe` 给路径（Store 应用记得用 WindowsApps 别名）；
2. `mcp/core.mjs`：`gp_launch` 的白名单与 `captureMarker` 的标志节点；
3. 写 `scripts/<app>-accept.ps1`：启动 → 采集 → 定位 → 一个安全动作 → diff → 清理；
4. 接进 `release-ready`，并在本文件补一行矩阵。
