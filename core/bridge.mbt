// core 包：桥接缝（seam）。所有 COM/UIA 调用都必须从这里过一手。
//
// 为什么不是 trait：native 目标的 trait 动态派发会带来额外分配与 vtable 间接，
// 而这里只需要"换一套实现"，用函数字段的 struct 更直接，也能让 fake 与 real
// 在编译期各自内联。
//
// 纪律：只有本文件允许直接引用 gp_* 之外的桥符号（除 uia.mbt 的 extern 声明）。

///|
/// 17 个操作 = session 真正用到的全部桥面。加操作必须同时更新 fake 与 replay 格式。
pub struct Bridge {
  init : (Int32) -> Int32
  generation : () -> Int32
  launch : (String, String, String) -> Int32
  bind : (Int32, Int32) -> Int32
  /// 最近一次 bind 选中的窗口进程 pid。launcher pid 与窗口 pid 常常不是一个，
  /// 上层要用"窗口 pid"去做后续 snap/locate/click，否则每次都得重新猜窗口。
  bound_pid : () -> Int32
  tree : (Int32, Int32, Int32) -> Bytes
  find : (Int32, String) -> Int32
  prop : (Int32, Int32) -> Bytes
  last_error : () -> Bytes
  invoke : (Int32) -> Int32
  toggle : (Int32) -> Int32
  select_item : (Int32) -> Int32
  close : (Int32) -> Int32
  set_value : (Int32, String) -> Int32
  screenshot : (Int32, String) -> Int32
  release : (Int32) -> Unit
  live_handles : () -> Int32
  list_windows : () -> Bytes
}

///|
/// 真桥：逐字转发到 extern。真实运行时唯一允许走上层的地方。
pub fn Bridge::real() -> Bridge {
  {
    init: fn(apartment) { gp_init(apartment) },
    generation: fn() { gp_generation() },
    launch: fn(exe, args, wd) {
      gpw_launch(bytes_of(exe), bytes_of(args), bytes_of(wd))
    },
    bind: fn(pid, timeout) { gp_bind_window(pid, timeout) },
    bound_pid: fn() { gp_bound_pid() },
    tree: fn(root, depth, hide) { gpw_tree(root, depth, hide) },
    find: fn(root, locator_json) { gpw_find(root, bytes_of(locator_json)) },
    prop: fn(r, code) { gpw_get_prop(r, code) },
    last_error: fn() { gpw_last_error() },
    invoke: fn(r) { gp_invoke(r) },
    toggle: fn(r) { gp_toggle(r) },
    select_item: fn(r) { gp_select_item(r) },
    close: fn(r) { gp_close(r) },
    set_value: fn(r, text) { gpw_set_value(r, bytes_of(text)) },
    screenshot: fn(r, path) { gpw_screenshot(r, bytes_of(path)) },
    release: fn(r) { gp_release(r) },
    live_handles: fn() { gp_live_handles() },
    list_windows: fn() { gpw_list_windows() },
  }
}
