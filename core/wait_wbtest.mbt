// core 包测试：等待的结果必须"可解释"——耗时、轮数、是否超时都要能进报告。

///|
test "wait_note 两种措辞" {
  inspect(wait_note(250, 2, false), content="stable in 250ms / 2 polls")
  inspect(wait_note(4000, 40, true), content="TIMEOUT after 4000ms / 40 polls")
  inspect(wait_note(0, 1, false), content="stable in 0ms / 1 polls")
}

///|
test "WaitOpts 三档参数" {
  let d = WaitOpts::default()
  inspect(d.timeout_ms, content="4000")
  inspect(d.interval_ms, content="100")
  inspect(d.stable_n, content="2")
  let f = WaitOpts::fast()
  inspect(f.timeout_ms, content="1500")
  inspect(f.interval_ms, content="50")
  let custom = WaitOpts::new(3000, 20)
  inspect(custom.timeout_ms, content="3000")
  inspect(custom.interval_ms, content="20")
}

///|
test "wait_until 首次即满足时不睡" {
  // probe 直接返回 true：应该 1 次轮询、0ms 附近返回，不能先睡一个节拍
  let out = wait_until(fn() { 1 }, fn(v) { v == 1 }, WaitOpts::fast())
  inspect(out.timed_out(), content="false")
  inspect(out.polls(), content="1")
  inspect(out.value(), content="1")
}

///|
test "wait_until 条件永不满足时报超时且带轮数" {
  let out = wait_until(fn() { 0 }, fn(v) { v == 1 }, WaitOpts::new(150, 50))
  inspect(out.timed_out(), content="true")
  inspect(out.polls() > 1, content="true")
  inspect(out.waited_ms() >= 100, content="true")
}

///|
test "wait_until 中间态会继续等到满足" {
  let mut n = 0
  let out = wait_until(
    fn() {
      n = n + 1
      n
    },
    fn(v) { v >= 3 },
    WaitOpts::new(1000, 30),
  )
  inspect(out.timed_out(), content="false")
  inspect(out.value(), content="3")
  inspect(out.polls(), content="3")
}

///|
test "settle 连续两次相同即稳定" {
  let out = settle(fn() { "same" }, WaitOpts::fast())
  inspect(out.timed_out(), content="false")
  inspect(out.value(), content="same")
  inspect(out.polls(), content="2")
}

///|
test "settle 抖动时重计连续次数" {
  let mut i = 0
  let out = settle(
    fn() {
      i = i + 1
      if i % 2 == 1 {
        "a"
      } else {
        "b"
      }
    },
    WaitOpts::new(500, 30),
  )
  // 序列 a,b,a,... 一直在抖：必须报超时，不能把抖动当稳定
  inspect(out.timed_out(), content="true")
  inspect(out.polls() > 2, content="true")
}

