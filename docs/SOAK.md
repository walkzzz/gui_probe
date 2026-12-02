# 长时稳定性（P8）

P8 的 DoD 是"8 小时连续跑不掉句柄、内存增长 < 5%"。8 小时不能靠一次手测拍脑袋，
所以先把**可量的东西**固化成脚本：常驻后端的 RSS 与句柄，每次循环采一次，中段与末段比。

## 量什么、为什么只量后端

CLI 每次调用都是"起进程 → 干活 → 退出"，泄漏会随进程一起消失，量它没有意义。
真正活得久、并且每个请求都在里面 spawn 子进程的是**桌面后端**（`desktop/server.mjs`），
MCP 服务同理。所以 soak 把后端压住，循环发 `capture → type → capture → diff`。

## 判据

- 跳过前 5 个循环（JIT / GC 预热），取 `5..9` 的平均当基线，末 5 个循环的平均当终点；
- 内存增长 `(end - base) / base < 5%`；
- 句柄变化 `|delta| <= 15`；
- 收尾后本轮启动的记事本进程必须消失（不允许把 SUT 留在后台）。

不达标打 `GATE_FAIL soak`，退出码非 0，可以直接挂门禁。

## 跑

```powershell
scripts/soak.ps1 -Cycles 20    # 冒烟式，约 1 分钟
scripts/soak.ps1 -Cycles 40    # 常规，约 2.5 分钟
scripts/soak.ps1 -Cycles 8000  # 8 小时档（单循环约 3.5s，按机器实际速度折算）
```

门禁用短档：`release-ready -WithSoak`（12 个循环），只防"这次改了代码导致明显爬升"，
不替代 8 小时实跑。

## 已量到的数

40 循环（2026-12-02，真机）：

```
rss 53.3MB -> 53.4MB (0.2%)
handles 248.6 -> 246.4 (delta -2)
slowest cycle 6053ms
```

20 循环单独跑是 `53.7MB -> 53.8MB (0.2%)` / `delta -1`，和 40 循环同量级。
结论：当前这条路径上没有按请求累积的泄漏；波动主要是 GC，不是增长趋势。

## 这个脚本证明不了的事

- **8 小时真跑没执行**：40 循环是"按比例外推"，不能替代 DoD 原文的 8 小时；
  真要签收，用 `-Cycles 8000` 跑一夜，并把输出存档到 `data/`。
- 只压桌面后端一条路径；MCP stdio / HTTP 常驻服务还没做同样的采样。
- 没覆盖 GPU/DPI 缩放、危险控件（脏文档关窗弹保存框）的状态感知——这些仍在 P8 的待办里。
- 句柄阈值 15 是经验值，不是从 8 小时数据里回归出来的。

## 怎么把 8 小时档跑实

```powershell
# 夜里跑，输出落盘；第二天看末行是不是 GATE_PASS
pwsh -NoProfile -File scripts/soak.ps1 -Cycles 8000 *> draft\soak_8h.txt
Select-String -Path draft\soak_8h.txt -Pattern "GATE_(PASS|FAIL)|rss|handles"
```
