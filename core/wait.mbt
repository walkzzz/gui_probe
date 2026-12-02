// core 包：唯一允许"睡"的模块。
//
// 规矩（开发文档 v1.1 §7.3 / dev-workflow sleep lint）：
//   1) 除本文件外，任何模块不得直接 sleep，也不得调用 gpw_sleep；
//   2) 等待必须是"条件 + 超时 + 退避"三件套，禁止裸等；
//   3) 返回值要带 waited_ms / polls，方便把等待写进报告而不是靠猜。

///|
/// 单调毫秒时钟（GetTickCount64），只用于算超时，不做绝对时间语义。
pub fn now_ms() -> Int64 {
  gpw_ticks()
}

///|
/// 睡眠。只给本文件的轮询用，其它模块请调 `wait_until` / `settle`。
fn sleep_ms(ms : Int) -> Unit {
  gpw_sleep(Int32(ms))
}

///|
/// 等待参数。默认 4s 超时、100ms 节拍 —— 记事本标题异步刷新实测在 1s 量级。
pub struct WaitOpts {
  timeout_ms : Int
  interval_ms : Int
  stable_n : Int
}

///|
pub fn WaitOpts::new(timeout_ms : Int, interval_ms : Int) -> WaitOpts {
  { timeout_ms: timeout_ms, interval_ms: interval_ms, stable_n: 2 }
}

///|
pub fn WaitOpts::default() -> WaitOpts {
  { timeout_ms: 4000, interval_ms: 100, stable_n: 2 }
}

///|
pub fn WaitOpts::fast() -> WaitOpts {
  { timeout_ms: 1500, interval_ms: 50, stable_n: 2 }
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
  let start = now_ms()
  let mut polls = 1
  let mut v = probe()
  while !done(v) && (now_ms() - start).to_int() < opts.timeout_ms {
    sleep_ms(opts.interval_ms)
    v = probe()
    polls = polls + 1
  }
  {
    value: v,
    waited_ms: (now_ms() - start).to_int(),
    polls: polls,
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
  let start = now_ms()
  let mut polls = 1
  let mut prev = signature()
  let mut same = 1
  let mut last = prev
  while same < opts.stable_n && (now_ms() - start).to_int() < opts.timeout_ms {
    sleep_ms(opts.interval_ms)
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
    waited_ms: (now_ms() - start).to_int(),
    polls: polls,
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
