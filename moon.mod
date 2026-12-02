// gui-probe 的 MoonBit 模块根。
//
// 包结构：
//   shared/  纯数据契约（配置、DTO、定位器、错误码表），不依赖 FFI
//   core/    UIA 门面：extern 声明 + 安全包装 + 会话/快照/定位
//   cli/     moon 原生可执行包（doctor / tree / find 子命令）
//
// 原生链接需要 MSVC 工具链在环境里（vcvars64），见 scripts/moon-build.ps1。

name = "forgui/gui-probe"

version = "0.1.4"

preferred_target = "native"

description = "Windows GUI 自动化测试平台：MoonBit 编排 + Rust UIA 桥"



