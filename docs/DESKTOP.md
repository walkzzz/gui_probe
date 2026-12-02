# 桌面端（P6）

面板 = 本地 Node 瘦后端 + 一个静态页面。**UIA、快照、diff 仍然只在 MoonBit core 里**，
后端只负责鉴权、审计和把 HTTP 请求翻译成一次 `cli desk-*` 调用。这样 P9 的"多形态一致"
才有意义——面板没有第二套 diff 实现。

```
浏览器面板  ──HTTP(127.0.0.1)──>  desktop/server.mjs
                                     │ spawn: cli desk-launch / desk-snap / desk-diff / desk-set
                                     ▼
                                  MoonBit core ──> uia_bridge.dll ──> 记事本
```

## 为什么是"一次调用一件事"

UIA 会话不该被长期持有：句柄代数、STA 线程、超时都会变复杂。桌面端每一步都是独立进程：
`desk-launch` 拉起记事本并打印 pid，后续 `desk-snap` / `desk-set` / `desk-diff` 按 pid 重新 bind。
窗口活得比进程久，pid 就是最小状态。

## 后端接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 公开；返回 `ok` 与 `version`（读 `moon.mod`） |
| GET | `/api/state` | 当前 pid、采集次数 |
| POST | `/api/launch` | 起记事本，返回 `pid`；旧 pid 已死则清理 |
| POST | `/api/capture` | 采一次快照，返回 `nodes` + model 文本；只保留最近两次 |
| POST | `/api/type` | 往 Document 写文本（面板演示用） |
| POST | `/api/diff` | 用 `core/diff` 对比最近两次原始快照 |

## 鉴权与边界

- 只监听 `127.0.0.1`，不对外网卡开放；
- 每个 API 都要 `x-gp-token`，token 由启动参数 `GP_TOKEN` 给定或启动时随机生成并打印；
- 页面 HTML 由后端注入 token（同源），跨站页面拿不到；
- POST 校验 `Origin`，只接受 `http://127.0.0.1:<port>` 与 `http://localhost:<port>`；
- GET 若带 `sec-fetch-site: cross-site` 直接 403；
- 响应无 CORS 头，跨站读不到数据；
- 所有请求（含 401/403）写 `logs/desktop-audit.jsonl`，一行一个 JSON。

这些是"本地面板"级别的边界，不是"对抗本机恶意进程"：本机同用户进程本来就能读 token 与文件。
真要防本机，需要 OS 级隔离，不在 P6 范围。

## 运行

```powershell
node desktop/server.mjs                      # 控制台打印地址与 token
$env:GP_TOKEN="..." ; node desktop/server.mjs # 固定 token
```

浏览器打开打印出来的地址，点「启动记事本」→「采集」→「写入文本」→「采集」→「对比」。

## 验收

`scripts\desktop-accept.ps1`（`release-ready -WithDesktop`，桌面专用）：

1. HTTP：health / 采集前 400 / 坏 Origin 403 / 坏 token 401 / launch / capture / type / capture / diff / 审计行数；
2. UI：Playwright 真点五个按钮，断言树里出现 `|Document|`、diff 里出现 `diff nodes=` 与 `added=`。

当前真机结果：`nodes=37`、`diff nodes=37->36 added=2 removed=3 changed=2`、UI 1 passed（5.9s）。

## 还没做

- 没有编辑用例、执行用例的入口（P7 接 MCP 时一起做）；
- 没有多窗口/多标签切换，pid 只跟一个窗口；
- 没有打包成桌面应用（P10 安装包）；现在是浏览器面板。
