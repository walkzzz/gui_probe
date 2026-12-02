// core 包：唯一允许"睡"的模块。
//
// 规矩（开发文档 v1.1 §7.3 / dev-workflow sleep lint）：
//   1) 除本文件外，任何模块不得直接 sleep，也不得调用 gpw_sleep；
//   2) 等待必须是"条件 + 超时 + 退避"三件套，禁止裸等；
//   3) 返回值要带 waited_ms / polls，方便把等待写进报告而不是靠猜。

///|
/// 等待用的时钟。测试里换成假时钟，`settle` 就不用真的睡：回放/假桥能立刻跑完
/// 一个"界面抖动 3 轮才稳定"的场景，且耗时断言是确定的。
pub struct WaitClock {
  now : () -> Int64
  sleep_ms : (Int) -> Unit
}

///|
/// 真时钟：GetTickCount64 + Win32 Sleep。
pub fn WaitClock::real() -> WaitClock {
  { now: fn() { gpw_ticks() }, sleep_ms: fn(ms) { gpw_sleep(Int32(ms)) } }
}

///|
/// 回放用虚拟时钟：不睡觉，时间只在 sleep 时按请求的毫秒前进。
/// 这样"同一份录制跑几轮 settle"是确定的，回放不会被机器快慢改变轮数。
pub struct VirtualClock {
  mut t : Int64
}

///|
pub fn VirtualClock::new() -> VirtualClock {
  { t: 0L }
}

///|
pub fn VirtualClock::clock(self : VirtualClock) -> WaitClock {
  {
    now: fn() { self.t },
    sleep_ms: fn(ms) { self.t = self.t + ms.to_int64() },
  }
}

///|
/// 单调毫秒时钟（GetTickCount64），只用于算超时，不做绝对时间语义。
pub fn now_ms() -> Int64 {
  gpw_ticks()
}

///|
/// 等待参数。默认 4s 超时、100ms 节拍 —— 记事本标题异步刷新实测在 1s 量级。
pub struct WaitOpts {
  timeout_ms : Int
  interval_ms : Int
  stable_n : Int
  clock : WaitClock
}

///|
pub fn WaitOpts::new(timeout_ms : Int, interval_ms : Int) -> WaitOpts {
  { timeout_ms, interval_ms, stable_n: 2, clock: WaitClock::real() }
}

///|
/// 换时钟：只影响本 opts 的轮询，全局睡眠出口仍然是 `gpw_sleep`。
pub fn WaitOpts::with_clock(self : WaitOpts, clock : WaitClock) -> WaitOpts {
  { timeout_ms: self.timeout_ms, interval_ms: self.interval_ms, stable_n: self.stable_n, clock }
}

///|
pub fn WaitOpts::default() -> WaitOpts {
  { timeout_ms: 4000, interval_ms: 100, stable_n: 2, clock: WaitClock::real() }
}

///|
pub fn WaitOpts::fast() -> WaitOpts {
  { timeout_ms: 1500, interval_ms: 50, stable_n: 2, clock: WaitClock::real() }
}

///|
/// 一次等待的结果。`timed_out=true` 表示条件在超时前没满足，调用方必须据此降级。
pub struct WaitOutcome[T] {
  value : T
  waited_ms : Int
  polls : Int
  timed_out : Bool
}

///|
pub fn[T] WaitOutcome::value(self : WaitOutcome[T]) -> T {
  self.value
}

///|
pub fn[T] WaitOutcome::waited_ms(self : WaitOutcome[T]) -> Int {
  self.waited_ms
}

///|
pub fn[T] WaitOutcome::polls(self : WaitOutcome[T]) -> Int {
  self.polls
}

///|
pub fn[T] WaitOutcome::timed_out(self : WaitOutcome[T]) -> Bool {
  self.timed_out
}

///|
/// 条件轮询：先探一次再等，条件满足立刻返回，不浪费一个节拍。
pub fn[T] wait_until(
  probe : () -> T,
  done : (T) -> Bool,
  opts : WaitOpts,
) -> WaitOutcome[T] {
  let start = (opts.clock.now)()
  let mut polls = 1
  let mut v = probe()
  while !done(v) && ((opts.clock.now)() - start).to_int() < opts.timeout_ms {
    (opts.clock.sleep_ms)(opts.interval_ms)
    v = probe()
    polls = polls + 1
  }
  {
    value: v,
    waited_ms: ((opts.clock.now)() - start).to_int(),
    polls,
    timed_out: !done(v),
  }
}

///|
/// 稳定判定：连续 `stable_n` 次采集到的签名一致，才认为界面已经收敛。
/// 比"等固定毫秒"可靠：慢机器多等几轮，快机器立刻返回。
pub fn settle(
  signature : () -> String,
  opts : WaitOpts,
) -> WaitOutcome[String] {
  let start = (opts.clock.now)()
  let mut polls = 1
  let mut prev = signature()
  let mut same = 1
  let mut last = prev
  while same < opts.stable_n && ((opts.clock.now)() - start).to_int() < opts.timeout_ms {
    (opts.clock.sleep_ms)(opts.interval_ms)
    last = signature()
    polls = polls + 1
    if last == prev {
      same = same + 1
    } else {
      same = 1
      prev = last
    }
  }
  {
    value: last,
    waited_ms: ((opts.clock.now)() - start).to_int(),
    polls,
    timed_out: same < opts.stable_n,
  }
}

///|
/// 给等待结果做一行人读摘要，统一报告口径。
pub fn wait_note(waited_ms : Int, polls : Int, timed_out : Bool) -> String {
  if timed_out {
    "TIMEOUT after " + waited_ms.to_string() + "ms / " + polls.to_string() + " polls"
  } else {
    "stable in " + waited_ms.to_string() + "ms / " + polls.to_string() + " polls"
  }
}
