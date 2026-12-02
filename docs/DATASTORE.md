# 成果库（gui-probe 数据落盘）

所有"跑出来的东西"——验收报告、探索模型、门禁结论、执行日志——统一写进一个 SQLite 库：

```
C:\forGUI\gui-probe\data\gui_probe.db
```

为什么是 SQLite：这是**本地产物库**，不依赖任何服务端；同时它又能被 DBX 直接当 SQLite 连接打开，于是同一份数据既能被脚本写入，也能被 DBX MCP 用自然语言查询。

## 1. 表结构（一个 run 挂全部）

| 表 | 用途 | 关键列 |
|---|---|---|
| `runs` | 一次执行（P0 验收 / 一次 explore / 一次门禁都算一行） | `run_uid`（唯一）、`stage`、`git_commit`、`git_dirty`、`status`、`total`、`passed` |
| `checks` | 报告里的逐条结论 | `run_id`、`seq`、`name`、`passed`、`detail` |
| `artifacts` | 落盘产物 | `kind`、`path`、`bytes`、`sha256`、`content`（文本正文入库，PNG 只存哈希） |
| `gates` | 门禁结论 | `name`、`passed`、`detail` |
| `logs` | 执行日志 | `level`、`source`、`message` |

`run_uid` 幂等：同一个 uid 重复入库会先删旧 run 再插，不会产生重复行。外键 `ON DELETE CASCADE`。

## 2. 写入

```powershell
# 一条命令入库当前成果（默认带 P0 报告 + explore 产物 + 树 + 截图）
scripts\store-artifacts.ps1 -Stage p1 -Status pass -Summary "explore 收敛 45 节点"

# 带门禁与日志（name=PASS:detail / LEVEL:message）
python scripts\store_artifacts.py --db data/gui_probe.db --stage gates `
  --gate "check-deny-warn=PASS:0 warnings" `
  --gate "compare-models=PASS:两次 wire 一致" `
  --log "INFO:moon check --deny-warn 归零" `
  --report tests/golden/p0-report.json
```

`scripts\release-ready.ps1` 每次跑完都会自动入库一行（stage=`release-ready`，默认 8 条门禁结论、HEAD 提交号），并把**当次落盘成果一起入库**：`draft/_gates/coverage.txt`、`tests/golden/p0-report.json`、`draft/_p1/compare/run_a.txt`、`run_b.txt`。也就是说"发布的证据链"= 一行 run + 这些 artifact，不用再手工补。

入库之后自动调用 `scripts/export_store.py`，把元数据导成 `data/store-snapshot.json`：

```powershell
python scripts\export_store.py            # -> data/store-snapshot.json
# EXPORTED data/store-snapshot.json: runs=19 gates=129 artifacts=51
```

**为什么快照入库、db 不入库**：db 是二进制，每次跑都变，git 里既不可 diff 也徒增体积；
而"哪个版本跑过哪些门禁、挂了哪些证据（path/sha256/bytes）"恰恰是 code review 要看的东西。
所以 `.gitignore` 只挡 `data/*.db`，快照 JSON 照常提交。

## 3. 读取

直接 SQL：

```powershell
python scripts/query_store.py "SELECT run_uid, stage, passed || '/' || total FROM runs ORDER BY id DESC"
```

或者交给 DBX（见下节）：DBX 里这个连接已经注册好，直接问"最近三次运行有多少 check 失败"即可。

## 4. 接 DBX MCP

安装（已执行过，版本 0.4.146）：

```powershell
irm https://dbxio.com/install-mcp.ps1 | iex
```

产物：`C:\Users\Administrator\.dbx\bin\dbx-mcp.exe`。项目根 `.mcp.json` 已写好绝对路径（GUI 客户端不继承 shell PATH，必须写绝对路径）。

成果库已注册为 DBX 连接 `gui-probe store`（SQLite，指向 `data/gui_probe.db`），连接 id `63732b38-0898-44ca-9059-0a8b864618fc`。

不装 GUI 客户端也能用：`scripts/dbx_mcp_probe.py` 直接走 stdio JSON-RPC 跟 `dbx-mcp` 说话。

```powershell
python scripts\dbx_mcp_probe.py list-tools
python scripts\dbx_mcp_probe.py call dbx_execute_query "@draft/_dbx/q_runs.json"
```

其中参数文件写 `{"connection_name": "gui-probe store", "sql": "SELECT ..."}`。

实测结论（2026-12-02）：

- 握手 `initialize` 返回 `dbx 0.4.146`；
- 无连接时 `tools/list` 只有 3 个工具（`add/duplicate/list connection`），加完连接后变成 13 个，`dbx_execute_query`、`dbx_list_tables`、`dbx_get_schema_context` 等才出现；
- `dbx_list_tables` 对成果库返回 `runs / checks / artifacts / gates / logs / schema_meta` 六张表，说明 MCP → 库这条路是通的。

> 桌面端专属的 `dbx_open_table`、`dbx_execute_and_show` 需要 DBX 正在运行，本机未装桌面端时这两个工具调用会报错，属预期。

## 5. 注意

- `data/gui_probe.db` 是本地产物，不纳入 git（`.gitignore` 已忽略）；要长期留档就把 db 拷走或定期导出。
- 库里 `artifacts.content` 只收 ≤4MB 的文本；二进制只留路径、大小、sha256，避免库膨胀。
