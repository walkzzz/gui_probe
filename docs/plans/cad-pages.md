# cad 页面测试点（控件树 + 截图推导）

- 页面数：11（结构签名 10 种）
- 标签页 5 / 子面板 3 / 顶栏面板 2
- 测试点：15（P0 5 / P1 10）
- 覆盖：标签页 5/6、功能区下拉 1/12、状态栏下拉 2/3、顶栏面板 2/2；点了没反应 等 13 个：`开始 / 矩形 options（点了没变化：矩形 options（nodes 155→155，节点数与签名都没变））`、`开始 / 修剪 options（点了没变化：修剪 options（nodes 155→155，节点数与签名都没变））`、`开始 / 椭圆 options（点了没变化：椭圆 options（nodes 155→155，节点数与签名都没变））`；浮层没关干净：`开始 / 文字 options`（采到了但环境没恢复，判据基线可能已漂移）

## 页面矩阵

| 页面 | 入口控件 | 功能区 | 节点 | 结构签名 | 截图 |
|---|---|---|---|---|---|
| 根页面 | `-` | 开始 | 155 | `c51e0b235145` | ![00_root.png](../../draft/integrations/cad/pages/00_root.png) |
| 开始 | `rbtab-home` | 开始 | 155 | `c51e0b235145` | ![01_rbtab-home.png](../../draft/integrations/cad/pages/01_rbtab-home.png) |
| 开始 / 文字 options | `rb-lg-arrow` | 开始 | 157 | `Δ50f7e12d0d59` | ![01_rbtab-home_s8.png](../../draft/integrations/cad/pages/01_rbtab-home_s8.png) |
| 注释 | `rbtab-annotate` | 注释 | 102 | `Δb034fbb0cd33` | ![03_rbtab-annotate.png](../../draft/integrations/cad/pages/03_rbtab-annotate.png) |
| 视图 | `rbtab-view` | 视图 | 102 | `Δ2d9c7f163532` | ![04_rbtab-view.png](../../draft/integrations/cad/pages/04_rbtab-view.png) |
| 管理 | `rbtab-manage` | 管理 | 89 | `Δ9237f1ed8bc1` | ![05_rbtab-manage.png](../../draft/integrations/cad/pages/05_rbtab-manage.png) |
| 输出 | `rbtab-output` | 输出 | 83 | `Δab9563213c00` | ![06_rbtab-output.png](../../draft/integrations/cad/pages/06_rbtab-output.png) |
| 状态栏 / 极轴追踪设置 | `sb-arrow` | 开始 | 166 | `Δaf09390e0d13` | ![s02_status2.png](../../draft/integrations/cad/pages/s02_status2.png) |
| 状态栏 / 对象捕捉设置 | `sb-arrow` | 开始 | 170 | `Δ623a9e725354` | ![s03_status3.png](../../draft/integrations/cad/pages/s03_status3.png) |
| 应用菜单 | `app-btn` | 开始 | 175 | `Δ2e47d7504e4a` | ![08_app-btn.png](../../draft/integrations/cad/pages/08_app-btn.png) |
| 搜索命令 | `search-btn` | - | 71 | `Δ18d21eaa0c11` | ![09_search-btn.png](../../draft/integrations/cad/pages/09_search-btn.png) |

## 测试点

| 优先级 | 测试点 | 页面 | 动作 | 断言 | 依据 |
|---|---|---|---|---|---|
| P0 | `tab-rbtab-home` | 开始 | 点标签页 rbtab-home | 功能区标题变成「开始」，结构 diff>=1 | 标签页是该页的唯一入口，155 个节点证明页面确实展开了 |
| P1 | `inv-rbtab-home` | 开始 | 逐一点位查询 | 每个控件命中数 >=1 | 这一页有 103 个名字唯一的可交互控件，取前 6 个当页面指纹 |
| P0 | `tab-rbtab-annotate` | 注释 | 点标签页 rbtab-annotate | 功能区标题变成「注释」，结构 diff>=1 | 标签页是该页的唯一入口，102 个节点证明页面确实展开了 |
| P1 | `inv-rbtab-annotate` | 注释 | 逐一点位查询 | 每个控件命中数 >=1 | 这一页有 57 个名字唯一的可交互控件，取前 6 个当页面指纹 |
| P0 | `tab-rbtab-view` | 视图 | 点标签页 rbtab-view | 功能区标题变成「视图」，结构 diff>=1 | 标签页是该页的唯一入口，102 个节点证明页面确实展开了 |
| P1 | `inv-rbtab-view` | 视图 | 逐一点位查询 | 每个控件命中数 >=1 | 这一页有 49 个名字唯一的可交互控件，取前 6 个当页面指纹 |
| P0 | `tab-rbtab-manage` | 管理 | 点标签页 rbtab-manage | 功能区标题变成「管理」，结构 diff>=1 | 标签页是该页的唯一入口，89 个节点证明页面确实展开了 |
| P1 | `inv-rbtab-manage` | 管理 | 逐一点位查询 | 每个控件命中数 >=1 | 这一页有 47 个名字唯一的可交互控件，取前 6 个当页面指纹 |
| P0 | `tab-rbtab-output` | 输出 | 点标签页 rbtab-output | 功能区标题变成「输出」，结构 diff>=1 | 标签页是该页的唯一入口，83 个节点证明页面确实展开了 |
| P1 | `inv-rbtab-output` | 输出 | 逐一点位查询 | 每个控件命中数 >=1 | 这一页有 44 个名字唯一的可交互控件，取前 6 个当页面指纹 |
| P1 | `sub-01_rbtab-home_s8` | 开始 / 文字 options | 在「开始」里点开下拉「文字 options」 | 节点数增加（弹层出现）；再点一次回落 | 下拉子面板是网页控件，没有 InvokePattern，必须走坐标点击并核对结构变化 |
| P1 | `sub-s02_status2` | 状态栏 / 极轴追踪设置 | 在「根页面」里点开下拉「极轴追踪设置」 | 节点数增加（弹层出现）；再点一次回落 | 下拉子面板是网页控件，没有 InvokePattern，必须走坐标点击并核对结构变化 |
| P1 | `sub-s03_status3` | 状态栏 / 对象捕捉设置 | 在「根页面」里点开下拉「对象捕捉设置」 | 节点数增加（弹层出现）；再点一次回落 | 下拉子面板是网页控件，没有 InvokePattern，必须走坐标点击并核对结构变化 |
| P1 | `panel-08_app-btn` | 应用菜单 | 点开顶栏 应用菜单 | 节点数变化 >=1，关闭后回落 | 顶栏面板是全局入口，不随标签页变 |
| P1 | `panel-09_search-btn` | 搜索命令 | 点开顶栏 搜索命令 | 节点数变化 >=1，关闭后回落 | 顶栏面板是全局入口，不随标签页变 |

## 图标按钮（悬停提示取到的内容）

- 取到提示 42 个、悬停无气泡 43 个。按钮在界面上只有一个图标，这里的内容是鼠标悬停读出来的，不是从图标猜的。

| 页面 | 按钮 | 类名 | 提示文字 | 命令 |
|---|---|---|---|---|
| s02_status2 | 解冻全部图层 | `rb-sm icon-only` | 解冻全部图层 命令：LAYTHW | `LAYTHW` |
| s02_status2 | 解锁图层 | `rb-sm icon-only` | 解锁图层 命令：LAYULK | `LAYULK` |
| s02_status2 | 快速选择 | `rb-sm icon-only` | 快速选择 命令：QSELECT | `QSELECT` |
| s02_status2 | 全选 | `rb-sm icon-only` | 全选 Ctrl+A 命令：SELECTALL | `SELECTALL` |
| s02_status2 | 选择相似 | `rb-sm icon-only` | 选择相似 命令：SELECTSIMILAR | `SELECTSIMILAR` |
| s02_status2 | 剪切 | `rb-sm icon-only` | 剪切 Ctrl+X 命令：CUTCLIP | `CUTCLIP` |
| s02_status2 | 复制到剪贴板 | `rb-sm icon-only` | 复制到剪贴板 Ctrl+C 命令：COPYCLIP | `COPYCLIP` |
| s02_status2 | 带基点复制 | `rb-sm icon-only` | 带基点复制 Ctrl+Shift+C 命令：COPYBASE | `COPYBASE` |
| s03_status3 | 删除 | `rb-sm icon-only` | 删除 命令：ERASE (E) | `ERASE` |
| s03_status3 | 分解 | `rb-sm icon-only` | 分解 命令：EXPLODE (X) | `EXPLODE` |
| s03_status3 | 偏移 | `rb-sm icon-only` | 偏移 命令：OFFSET (O) | `OFFSET` |
| s03_status3 | 关闭图层 | `rb-sm icon-only` | 关闭图层 命令：LAYOFF | `LAYOFF` |
| s03_status3 | 隔离图层 | `rb-sm icon-only` | 隔离图层 命令：LAYISO | `LAYISO` |
| s03_status3 | 冻结图层 | `rb-sm icon-only` | 冻结图层 命令：LAYFRZ | `LAYFRZ` |
| s03_status3 | 锁定图层 | `rb-sm icon-only` | 锁定图层 命令：LAYLCK | `LAYLCK` |
| s03_status3 | 打开全部图层 | `rb-sm icon-only` | 打开全部图层 命令：LAYON | `LAYON` |
| s03_status3 | 取消隔离 | `rb-sm icon-only` | 取消隔离 命令：LAYUNISO | `LAYUNISO` |
| s03_status3 | 解冻全部图层 | `rb-sm icon-only` | 解冻全部图层 命令：LAYTHW | `LAYTHW` |
| s03_status3 | 解锁图层 | `rb-sm icon-only` | 解锁图层 命令：LAYULK | `LAYULK` |
| s03_status3 | 快速选择 | `rb-sm icon-only` | 快速选择 命令：QSELECT | `QSELECT` |
| s03_status3 | 全选 | `rb-sm icon-only` | 全选 Ctrl+A 命令：SELECTALL | `SELECTALL` |
| s03_status3 | 选择相似 | `rb-sm icon-only` | 选择相似 命令：SELECTSIMILAR | `SELECTSIMILAR` |
| s03_status3 | 剪切 | `rb-sm icon-only` | 剪切 Ctrl+X 命令：CUTCLIP | `CUTCLIP` |
| s03_status3 | 复制到剪贴板 | `rb-sm icon-only` | 复制到剪贴板 Ctrl+C 命令：COPYCLIP | `COPYCLIP` |
| s03_status3 | 带基点复制 | `rb-sm icon-only` | 带基点复制 Ctrl+Shift+C 命令：COPYBASE | `COPYBASE` |
| 08_app-btn | 删除 | `rb-sm icon-only` | 删除 命令：ERASE (E) | `ERASE` |
| 08_app-btn | 分解 | `rb-sm icon-only` | 分解 命令：EXPLODE (X) | `EXPLODE` |
| 08_app-btn | 偏移 | `rb-sm icon-only` | 偏移 命令：OFFSET (O) | `OFFSET` |
| 08_app-btn | 关闭图层 | `rb-sm icon-only` | 关闭图层 命令：LAYOFF | `LAYOFF` |
| 08_app-btn | 隔离图层 | `rb-sm icon-only` | 隔离图层 命令：LAYISO | `LAYISO` |
| 08_app-btn | 冻结图层 | `rb-sm icon-only` | 冻结图层 命令：LAYFRZ | `LAYFRZ` |
| 08_app-btn | 锁定图层 | `rb-sm icon-only` | 锁定图层 命令：LAYLCK | `LAYLCK` |
| 08_app-btn | 打开全部图层 | `rb-sm icon-only` | 打开全部图层 命令：LAYON | `LAYON` |
| 08_app-btn | 取消隔离 | `rb-sm icon-only` | 取消隔离 命令：LAYUNISO | `LAYUNISO` |
| 08_app-btn | 解冻全部图层 | `rb-sm icon-only` | 解冻全部图层 命令：LAYTHW | `LAYTHW` |
| 08_app-btn | 解锁图层 | `rb-sm icon-only` | 解锁图层 命令：LAYULK | `LAYULK` |
| 08_app-btn | 快速选择 | `rb-sm icon-only` | 快速选择 命令：QSELECT | `QSELECT` |
| 08_app-btn | 全选 | `rb-sm icon-only` | 全选 Ctrl+A 命令：SELECTALL | `SELECTALL` |
| 08_app-btn | 选择相似 | `rb-sm icon-only` | 选择相似 命令：SELECTSIMILAR | `SELECTSIMILAR` |
| 08_app-btn | 剪切 | `rb-sm icon-only` | 剪切 Ctrl+X 命令：CUTCLIP | `CUTCLIP` |
| 08_app-btn | 复制到剪贴板 | `rb-sm icon-only` | 复制到剪贴板 Ctrl+C 命令：COPYCLIP | `COPYCLIP` |
| 08_app-btn | 带基点复制 | `rb-sm icon-only` | 带基点复制 Ctrl+Shift+C 命令：COPYBASE | `COPYBASE` |
| 00_root | 删除 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 00_root | 分解 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 00_root | 偏移 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 00_root | 关闭图层 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 00_root | 隔离图层 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 00_root | 冻结图层 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 00_root | 锁定图层 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 00_root | 打开全部图层 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 00_root | 取消隔离 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 00_root | 解冻全部图层 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 00_root | 解锁图层 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 00_root | 快速选择 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 00_root | 全选 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 00_root | 选择相似 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 00_root | 剪切 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 00_root | 复制到剪贴板 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 00_root | 带基点复制 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 01_rbtab-home | 删除 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 01_rbtab-home | 分解 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 01_rbtab-home | 偏移 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 01_rbtab-home | 关闭图层 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 01_rbtab-home | 隔离图层 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 01_rbtab-home | 冻结图层 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 01_rbtab-home | 锁定图层 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 01_rbtab-home | 打开全部图层 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 01_rbtab-home | 取消隔离 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 01_rbtab-home | 解冻全部图层 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 01_rbtab-home | 解锁图层 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 01_rbtab-home | 快速选择 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 01_rbtab-home | 全选 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 01_rbtab-home | 选择相似 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 01_rbtab-home | 剪切 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 01_rbtab-home | 复制到剪贴板 | `rb-sm icon-only` | — 悬停无气泡 | - |
| 01_rbtab-home | 带基点复制 | `rb-sm icon-only` | — 悬停无气泡 | - |
| s02_status2 | 删除 | `rb-sm icon-only` | — 悬停无气泡 | - |
| s02_status2 | 分解 | `rb-sm icon-only` | — 悬停无气泡 | - |
| s02_status2 | 偏移 | `rb-sm icon-only` | — 悬停无气泡 | - |
| s02_status2 | 关闭图层 | `rb-sm icon-only` | — 悬停无气泡 | - |
| s02_status2 | 隔离图层 | `rb-sm icon-only` | — 悬停无气泡 | - |
| s02_status2 | 冻结图层 | `rb-sm icon-only` | — 悬停无气泡 | - |
| s02_status2 | 锁定图层 | `rb-sm icon-only` | — 悬停无气泡 | - |
| s02_status2 | 打开全部图层 | `rb-sm icon-only` | — 悬停无气泡 | - |
| s02_status2 | 取消隔离 | `rb-sm icon-only` | — 悬停无气泡 | - |

## 覆盖缺口

- 1 页与别的入口是同一页（dedup 已指向对方），不重复计覆盖
- 对话框（新建图形/打开/保存）不在自动用例里：会弹系统窗口，挡住后续用例的窗口绑定
- 画布（Document）只有坐标没有语义，几何正确性要靠 tools/draw.py 的像素 diff 单独验

## 怎么跑

- 建档（换产品只写 JSON）：`scripts/new-target.ps1 -Name <app> -App "path:<SUT>.exe" -Depth 14`
- 全链路：`scripts/test-product.ps1 -Target <app>`（采页面→本文档→套件→残留检查）
- 只跑套件：`scripts/test-product.ps1 -Target <app> -SkipCapture`

每个用例自己拉实例、自己关实例：套件级 fixture 负责 launch/close；收尾按实例身份（pid + 创建时间）判，跑完要求本次实例进程数为 0。
