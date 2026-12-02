# 多形态一致（P9）

同一件事有三种做法：CLI 用例、桌面面板、MCP tool。如果三者对同一场景给出不同 diff，
说明某一层在"自己做一套"，那么 P9 就没过。

## 基准场景

`cases/p9_forms.txt`：

```
click auto=AddButton      # 开一个干净标签页
wait 200
set ct=Document name="文本编辑器" text "p9 form"
expect value ...
```

**为什么先点 AddButton**：三种形态如果从不同起点出发（一个有旧标签、一个空白），
比的就不是实现差异而是起点差异。开新标签页把三者拉到同一个起点。

## 归一化

只比身份键 diff 的三元组：

```
+added / -removed / ~changed
```

不比节点总数与耗时：进程启动、等稳轮询次数本来就会抖；节点总数受窗口遗留标签影响。
三元组相同，说明"同一动作对同一界面产生的语义变化"被判成同一件事。

## 三条路

| 形态 | 路径 | 取值 |
| --- | --- | --- |
| CLI | `cli case cases/p9_forms.txt` | 报告第 3 步 `diff=+2/-3/~2` |
| 桌面 | HTTP `launch → click AddButton → capture → type → capture → diff` | `diff nodes=39->38 added=2 removed=3 changed=2` |
| MCP | `gp_launch → gp_click AddButton → gp_capture → uia_act_and_diff` | `FORM mcp ... added=2 removed=3 changed=2` |

三条路底层都是同一套 `core/diff` 与 `desk-*`，所以一致是"结构上应该一致"，
脚本是为了防止有人以后在某一层偷偷加一套 diff。

## 当前结果

```
  cli     added=2 removed=3 changed=2
  desktop added=2 removed=3 changed=2
  mcp     added=2 removed=3 changed=2
GATE_PASS forms: cli == desktop == mcp (+2/-3/~2)
```

门禁：`scripts/compare-forms.ps1`（`release-ready -WithForms`，桌面专用，约 15s）。

## 边界

- 只比一个场景（写文本 + 标签改名），不覆盖点击菜单、弹窗等分支；
- 比对的是 diff 形状，不是断言集合；用例断言仍由 `case` 门禁保证；
- 三形态共用 `core/diff` 是设计选择，不是巧合——如果哪天 MCP 直连 Rust 桥算 diff，这里会立刻红。
