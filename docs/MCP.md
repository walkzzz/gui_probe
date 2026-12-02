# MCP 服务（P7）

MCP 是第三个"形态"：客户端不该学 CLI 参数，也不该嵌 UIA。`mcp/core.mjs` 只做编排，
真正采集/定位/点击/写文本/diff 全部落到 `cli desk-*`；两种传输共用同一份工具层。

```
MCP 客户端 ──stdio 或 HTTP──> mcp/{server,http}.mjs ──spawn──> cli desk-*
```

## 传输

| 传输 | 文件 | 默认地址 | 状态 |
| --- | --- | --- | --- |
| stdio | `mcp/server.mjs` | — | 完成：一行一条 JSON-RPC 2.0，stdout 只写协议 |
| Streamable HTTP | `mcp/http.mjs` | `http://127.0.0.1:7431/mcp` | 完成"POST 一条、回一条"部分 |

HTTP 侧的边界（不是漏做，是明确不做）：

- **不支持服务端主动推送的 SSE 流**：`GET /mcp` 返回 405，只给 `POST`/`DELETE`；
- **不支持 batch**：一次 POST 只能带一个 JSON-RPC 消息；
- 每个 `initialize` 开一个 session（`Mcp-Session-Id`），会话之间 pid 不共享，空闲 10 分钟回收。

## Tools

| tool | 作用 |
| --- | --- |
| `gp_launch` | 启动基准 SUT（记事本），返回 pid |
| `gp_capture` | 按 pid 采一次树，返回 model wire |
| `gp_locate` | 按 automation_id / name / control_type 相等匹配，返回命中数 |
| `gp_click` | 点一个 automation_id 唯一的控件（不做坐标点击） |
| `uia_act_and_diff` | 复合：采前快照 → 动作（写文本或点击）→ 等稳 → 采后快照 → diff |
| `gp_version` | 读 `moon.mod` 的版本 |

`uia_act_and_diff` 返回 `{pid, before_nodes, after_nodes, head, wire}`，
`head` 是 `diff nodes=37->36 added=2 removed=3 changed=2`，明细在 `wire`。

## 安全边界

- **不接受任意可执行路径**：`gp_launch` 只起仓库基准的记事本，工具参数里没有 exe 入参。
- 动作只有"写文本"和"点 automation_id"，不做坐标点击（坐标点击等于远程控制鼠标）。
- 每次工具调用 30s 超时；进程退出即释放句柄。

HTTP 传输沿用桌面后端口径：

- 只绑 `127.0.0.1`，不对外；
- 必须带 `x-gp-token`（或 `Authorization: Bearer`）；没有 → 401；
- 带了 `Origin` 就必须是 `http://127.0.0.1:<port>` 或 `http://localhost:<port>`，否则 403；
  不带 `Origin` 的放行（MCP 客户端不是浏览器），但 token 仍然要；
- 没有 / 过期 `Mcp-Session-Id` → 404；
- 所有请求写 `logs/mcp-http-audit.jsonl`（method/path/origin/session/status/note）。

## 冒烟

```powershell
node mcp/smoke.mjs       # stdio：末行 MCP_SMOKE_PASS
node mcp/http-smoke.mjs  # HTTP：末行 MCP_HTTP_SMOKE_PASS
```

真机结果（两种传输同一套断言）：

```
OK gp_launch pid=27500 nodes=37
OK gp_capture nodes=37
OK gp_locate OK hits=1 first=e2|Document|文本编辑器
OK uia_act_and_diff diff nodes=37->36 added=2 removed=3 changed=2
```

HTTP 冒烟额外验反向用例：无 token 401、坏 Origin 403、无 session 404、DELETE 会话 204。

门禁：`scripts/mcp-accept.ps1`（`-WithMcp`）、`scripts/mcp-http-accept.ps1`（`-WithMcpHttp`）。
只"能列 tools"不算过，必须真出 diff。

## 一个实测坑

Windows 记事本是多进程/多标签形态，`desk-launch` 返回的 pid 有时是个没有 `Document` 的空壳。
`gp_launch` 因此改成"采到 `Document` 才算启动成功"（最多 3 次），否则冒烟会偶发红。

## 客户端接入

- stdio：命令 `node <repo>\mcp\server.mjs`，cwd 为仓库根；
- HTTP：先启动 `node <repo>\mcp\http.mjs`（打印 `MCP_HTTP_READY url=... token=...`），
  客户端把 token 放进 `x-gp-token` 或 `Authorization: Bearer`。
