# 输入注入与像素判定：可用 Python 库调查

**问题**：画图（mspaint）的笔画不进 UIA 控件树——探针在控件层永远"看不见"画了什么。
要让平台能验证"画图真的画上了"，必须**坐标注入 + 像素判定**。这份文档回答：这条链路
用哪些 Python 库、各自能不能用、实测数据是什么。

结论先说：**驱动画图不需要任何第三方库**。`ctypes` + `Pillow` + `numpy` 就是全部依赖，
`opencv` 只在校验升级到模板匹配/结构比对时才需要；`pyautogui` / `pynput` 能装、能跑，
但在画图的 ink 层上不可靠，不能作为生产路径。

## 1. 库盘点（本机实测环境）

| 库 | 状态 | 在这条链路里的角色 | 结论 |
| --- | --- | --- | --- |
| `ctypes`（标准库） | 内置 | `SendInput` 注入鼠标、`EnumWindows` 找窗口、`GetWindowRect` 换算坐标 | **主力，零依赖** |
| `Pillow` 13.0.0 | 已装 | `ImageGrab` 截画布、`ImageDraw` 生成参考图/标注框 | **必需** |
| `numpy` 2.5.5 | 已装 | 前后帧逐像素差、统计 changed 像素与 bbox | **必需** |
| `opencv-python` 5.1.0.95 | 已装 | 模板匹配、SSIM、轮廓/形状比对 | 可选，当前未用 |
| `psutil` 7.2.2 | 已装 | 收尾校验残留进程 | 已用 |
| `pyautogui` 0.9.54 | 本轮 `pip install` | 跨平台鼠标/键盘封装 + 截图 | **画图不可靠**，仅适合交互脚本 |
| `pynput` | 本轮 `pip install` | 鼠标控制器 + 监听器 | 同上，不可靠 |
| `pywin32` | 未装 | `win32api.SendInput` / `win32gui` / `win32ui` | 与 ctypes 同底层，多一层打包，无必要 |
| `pywinauto` | 未装 | UIA/Win32 控件级操作封装 | 平台已有 Rust `uia_bridge`，重复建设 |
| `mss` | 未装 | 更快的截屏（DXGI） | 截一块画布 `ImageGrab` 已够（<40ms） |
| `pytesseract` | 未装 | OCR（需另装 tesseract 二进制） | 画图校验用不上像素 diff |
| `cairo` / `svgwrite` | 未装 | 矢量绘图 | 不需要，`ImageDraw` 够用 |

## 2. 实测：三种注入后端，同一台机器、同一画图实例

`tools/draw.py --backend <ctypes|pyautogui|pynput>`，画同一个居中空心矩形
（画布 `(384,259,1536,907)`，1152×648，内缩 40px）。

| 后端 | 耗时 | changed 像素 | 判定 | 说明 |
| --- | --- | --- | --- | --- |
| `ctypes`（SendInput + ABSOLUTE） | 874ms | 9852 | OK | 完整空心矩形，bbox 覆盖整框 |
| `pyautogui`（SetCursorPos + mouse_event） | 2864ms | 12 | SUSPECT | 只落一个点 |
| `pynput`（同上，另一套封装） | 2455ms | 12 | SUSPECT | 只落一个点 |

底层 API 本身都能画：把注入拆成四种模式单独测（同一实例、不同 y 各画一条线），
四种全部成功——`SendInput+ABSOLUTE` 3228px、`SetCursorPos+mouse_event` 3225px、
`SendInput+相对增量` 3249px、`mouse_event+ABSOLUTE` 3249px。**所以差的是封装层，不是 API。**

进一步定位（同一实例重复试验）：

- `pyautogui` / `pynput` 画**单段直线**稳定成功（3444px）；两段折线常成功（3096px）。
- **三段以上、或闭合回起点的路径**基本失败：只落按下点，或只画第一段/某一段（3–470px）。
- 把步进加到 20ms → 40ms → 80ms，失败率不降（`rect24@40ms`=12、`rect16@80ms`=4），
  说明**不是速度问题**，是封装层在高频 `WM_MOUSEMOVE` 序列下丢采样，画图 ink 认为笔画已结束。
- 按下后的起笔延迟（50ms）和步间 sleep 只是必要条件，不是充分条件。

结论：`pyautogui` / `pynput` 能当"人手级"操作的脚本库，但**不能**作为画图笔画的可靠注入源；
生产路径固定 `ctypes SendInput`。

## 3. 已经踩过、必须写进代码的两个坑

1. **DPI 感知**。Python 进程未声明 DPI 感知时，UIA 报物理像素（1920×1080），
   GDI 截图/鼠标注入按逻辑像素走（125% 缩放下是 1536×864），坐标整体错位，
   表现就是"框偏了、只落一个点"。`tools/shot.py` / `tools/draw.py` 开头必须先
   `SetProcessDpiAwarenessContext(-4)`（退回 `shlwapi.SetProcessDpiAwareness(2)` / `SetProcessDPIAware()`）。
2. **`ShowWindow(hwnd, 9)` 是 SW_RESTORE**。会把最大化的画图窗口还原成小窗，
   截图与注入坐标全部错位。要用 `SW_SHOW=5`。

## 4. 选型落地

- **注入**：`ctypes` + `SendInput`（`MOUSEEVENTF_ABSOLUTE`，坐标按虚拟屏换算到 0..65535）。
- **判定**：`Pillow` 截画布 → `numpy` 逐像素差（阈值 12/通道），输出 `changed_px` 与 bbox，
  `>0` 即 OK。要更严就上 `opencv`（模板匹配、SSIM、轮廓），当前门禁不引入。
- **参考图**：`Pillow ImageDraw` 直接画期望形状，做叠加对比；不需要 `cairo`/`svgwrite`。
- `pyautogui` / `pynput`：保留为可选后端（`--backend`），文档标记 experimental，
  依赖不进必需清单。

## 5. 复现

```powershell
# 起实例 → 采控件树 → 画矩形（三后端任选）→ 收尾杀进程
cli.exe desk-launch paint
cli.exe desk-snap <pid> draft\bench_paint.json draft\bench_paint.txt
<py> tools\draw.py --snapshot draft\bench_paint.json --pid <pid> --shape rect --backend ctypes --out draft\r_ctypes
```

`tools/draw.py` 输出：`canvas=... size=1152x648 shape=rect backend=ctypes ms=874` /
`changed_px=... bbox=...` / `DRAW changed=N verdict=OK|SUSPECT`。

每次实例用完必须收尾：`Probe.close()` 按窗口标题拿到真正持窗 pid 再杀，
门禁把 `mspaint` 进程数 0 当硬判据。
