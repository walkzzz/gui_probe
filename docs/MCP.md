# MCP 服务（P7，stdio）

MCP 是第三个"形态"：客户端不该学 CLI 参数，也不该嵌 UIA。`mcp/server.mjs` 用 **stdio JSON-RPC**
把 tool 调用翻译成 `cli desk-*`，每次调用仍是独立进程，状态只有 pid。

```
MCP 客户端 ──stdio(一行一条 JSON-RPC)──> mcp/server.mjs ──spawn──> cli desk-*
```

## 传输

- 已实现：stdio，一行一条 JSON-RPC 2.0；stdout 只写协议消息，日志走 stderr。
- 未实现：Streamable HTTP。P7 的行内写的是"stdio 优先 + Streamable HTTP"，目前只落了前半。
  加分点：HTTP 版应复用 `desktop/server.mjs` 的 Token/Origin/审计，不要另起一套。

## Tools

| tool | 作用 |
| --- | --- |
| `gp_launch` | 启动基准 SUT（记事本），返回 pid |
| `gp_capture` | 按 pid 采一次树，返回 model wire |
| `gp_locate` | 按 automation_id / name / control_type 相等匹配，返回命中数 |
| `gp_click` | 点一个 automation_id 唯一的控件（不做坐标点击） |
| `uia_act_and_diff` | 复合：采前快照 → 动作（写文本或点击）→ 等稳 → 采后快照 → diff |
| `gp_version` | 读 `moon.mod` 的版本 |

`uia_act_and_diff` 的返回是 JSON 文本：`{pid, before_nodes, after_nodes, head, wire}`，
`head` 是 `diff nodes=37->36 added=2 removed=3 changed=2`，明细在 `wire`。

## 安全边界

- **不接受任意可执行路径**：`gp_launch` 只起仓库基准的记事本，工具参数里没有 exe 入参。
  这与 ROADMAP 的"只允许指向编译产物 exe"一致——MCP 不能变成"远程启动任意程序"的跳板。
- 动作只有"写文本"和"点 automation_id"两种，不做坐标点击（坐标点击等于远程控制鼠标）。
- 每次调用 30s 超时；进程退出即释放句柄。

## 冒烟

```powershell
node mcp/smoke.mjs     # 走完整一轮，末行 MCP_SMOKE_PASS
```

当前真机输出：

```
OK initialize (0.1.16)
OK tools/list (5 tools)        # 0.1.17 起 6 个
OK gp_launch pid=29016
OK gp_capture nodes=37
OK gp_locate OK hits=1 first=e2|Document|文本编辑器
OK uia_act_and_diff diff nodes=37->36 added=2 removed=3 changed=2
```

门禁：`scripts/mcp-accept.ps1`（`release-ready -WithMcp`）。只"能列 tools"不算过，必须真出 diff。

## 客户端接入

MCP 客户端配置里把命令指向 `node <repo>\mcp\server.mjs`，cwd 为仓库根即可；
它是长驻进程，stdin 关闭即退出。
