// shared 包：跨层共享的纯数据契约，不含任何 FFI 调用。
//
// 依赖方向固定为 core → shared，shared 不反向依赖 core（开发文档 v1.1 §6.2）。

///|
/// 会话级配置。apartment = 0 表示 STA（推荐，记事本等 WinUI3 应用更稳）。
pub struct SessionConfig {
  apartment : Int
  bind_timeout_ms : Int
  max_depth : Int
  hide_offscreen : Bool
}

///|
pub fn SessionConfig::default() -> SessionConfig {
  {
    apartment: 0,
    bind_timeout_ms: 8000,
    max_depth: 8,
    hide_offscreen: true,
  }
}

///|
/// 探索/采集配置。放在 shared，避免 core 与上层互相引用。
pub struct ExploreConfig {
  max_nodes : Int
  max_depth : Int
  batch_size : Int
  include_external : Bool
}

///|
pub fn ExploreConfig::default() -> ExploreConfig {
  { max_nodes: 2000, max_depth: 8, batch_size: 64, include_external: false }
}

///|
/// 探索配置收敛成会话配置（单向 to_core，不反向）。
pub fn ExploreConfig::to_core(self : ExploreConfig) -> SessionConfig {
  {
    apartment: 0,
    bind_timeout_ms: 8000,
    max_depth: self.max_depth,
    hide_offscreen: true,
  }
}
