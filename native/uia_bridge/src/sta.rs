//! 专用 STA 线程 + 任务投递 + 句柄表。
//!
//! UIA 的 COM 对象必须在同一条已初始化 COM 的线程上使用，否则
//! `RPC_E_WRONG_THREAD`。因此所有导出函数都不直接碰 COM，而是把闭包
//! 投递到这条线程上执行，再把结果（纯数据，非 COM 对象）回传。

use std::collections::HashSet;
use std::sync::mpsc::{channel, sync_channel, Receiver, Sender, SyncSender};
use std::sync::OnceLock;
use std::thread;
use uiautomation::{UIAutomation, UIElement, UITreeWalker};

use crate::error;
use crate::win32;

pub const IDX_BITS: u32 = 20;
pub const IDX_MASK: u32 = (1 << IDX_BITS) - 1;
pub const GEN_MASK: u16 = 0x7FF;

pub fn pack(idx: usize, gen: u16) -> i32 {
    ((((gen & GEN_MASK) as u32) << IDX_BITS) | ((idx as u32) & IDX_MASK)) as i32
}

pub fn unpack(v: i32) -> (usize, u16) {
    let u = v as u32;
    (
        (u & IDX_MASK) as usize,
        ((u >> IDX_BITS) & (GEN_MASK as u32)) as u16,
    )
}

pub struct Ctx {
    pub auto: UIAutomation,
    pub walker: UITreeWalker,
    slots: Vec<Option<UIElement>>,
    gens: Vec<u16>,
    hwnds: Vec<isize>,
    free: Vec<usize>,
    pub cur_gen: u16,
    pub err: String,
    /// launch 之前的进程快照，用于"新出现进程"判定
    pub pre_pids: HashSet<u32>,
    /// launch 之前的可见窗口快照。Win11 记事本会把新文档并入旧进程（新 HWND、旧 PID），
    /// 只按 pid 判定会漏掉这类"同一进程新窗口"，因此窗口也给一份快照。
    pub pre_hwnds: HashSet<isize>,
    /// 最近一次 bind 选中的**窗口进程 pid**。和 launcher pid 常常不是一个：
    /// 记事本是"启动器 + 真窗口"两段式，拿 launcher pid 去 snap/locate/click，
    /// 每次都要重新猜窗口（慢 8–12s，还会猜错到输入法宿主）。
    pub bound_pid: u32,
}

impl Ctx {
    pub fn set_err(&mut self, code: i32, msg: impl Into<String>) -> Out {
        self.err = msg.into();
        Out::Int(code as i64)
    }

    pub fn alloc(&mut self, el: UIElement, hwnd: isize) -> i32 {
        self.err.clear();
        if let Some(idx) = self.free.pop() {
            self.slots[idx] = Some(el);
            self.gens[idx] = self.cur_gen;
            self.hwnds[idx] = hwnd;
            pack(idx, self.cur_gen)
        } else {
            self.slots.push(Some(el));
            self.gens.push(self.cur_gen);
            self.hwnds.push(hwnd);
            pack(self.slots.len() - 1, self.cur_gen)
        }
    }

    /// 取句柄，校验 generation。失配即 Stale —— 这正是防止"误操作到被复用的新元素"的地方。
    pub fn get(&mut self, packed: i32) -> Result<&UIElement, i32> {
        let (idx, gen) = unpack(packed);
        if idx >= self.slots.len() || (self.gens[idx] & GEN_MASK) != (gen & GEN_MASK) {
            self.err = format!(
                "STALE_HANDLE: idx={} got_gen={} cur_gen={}",
                idx, gen, self.cur_gen
            );
            return Err(error::E_STALE);
        }
        match &self.slots[idx] {
            Some(e) => Ok(e),
            None => {
                self.err = format!("STALE_HANDLE: idx={} released", idx);
                Err(error::E_STALE)
            }
        }
    }

    /// 只读取句柄（用于不需要 &mut 的遍历），同样校验 generation。
    pub fn slot(&self, packed: i32) -> Option<&UIElement> {
        let (idx, gen) = unpack(packed);
        if idx >= self.slots.len() || (self.gens[idx] & GEN_MASK) != (gen & GEN_MASK) {
            return None;
        }
        self.slots[idx].as_ref()
    }

    pub fn hwnd_of(&self, packed: i32) -> isize {
        let (idx, _) = unpack(packed);
        if idx < self.hwnds.len() {
            self.hwnds[idx]
        } else {
            0
        }
    }

    pub fn release(&mut self, packed: i32) {
        let (idx, gen) = unpack(packed);
        if idx < self.slots.len() && (self.gens[idx] & GEN_MASK) == (gen & GEN_MASK) {
            self.slots[idx] = None;
            self.hwnds[idx] = 0;
            // 保留 gens[idx]，旧票再被使用必然失配
            self.free.push(idx);
        }
    }

    pub fn live_count(&self) -> usize {
        self.slots.iter().filter(|s| s.is_some()).count()
    }
}

pub enum Out {
    Int(i64),
    Text(String),
    Unit,
}

pub struct Job {
    f: Box<dyn FnOnce(&mut Ctx) -> Out + Send>,
    tx: SyncSender<Out>,
}

static TX: OnceLock<Sender<Job>> = OnceLock::new();
static BOOTED: OnceLock<bool> = OnceLock::new();

pub fn is_booted() -> bool {
    BOOTED.get().copied().unwrap_or(false)
}

pub fn ensure_started(sta: bool) -> Result<(), String> {
    if TX.get().is_some() {
        return Ok(());
    }
    let (jtx, jrx) = channel::<Job>();
    if TX.set(jtx).is_err() {
        return Ok(());
    }
    thread::Builder::new()
        .name("uia-sta".into())
        .spawn(move || run(sta, jrx))
        .map_err(|e| format!("spawn sta thread failed: {e}"))?;
    let _ = BOOTED.set(true);
    Ok(())
}

pub fn call<F>(f: F) -> Option<Out>
where
    F: FnOnce(&mut Ctx) -> Out + Send + 'static,
{
    let tx = TX.get()?;
    let (otx, orx) = sync_channel::<Out>(1);
    if tx.send(Job { f: Box::new(f), tx: otx }).is_err() {
        error::set_boot("STA 线程已退出");
        return None;
    }
    orx.recv().ok()
}

fn run(sta: bool, rx: Receiver<Job>) {
    let coinit = if sta {
        win32::COINIT_APARTMENTTHREADED
    } else {
        win32::COINIT_MULTITHREADED
    };
    let hr = unsafe { win32::CoInitializeEx(std::ptr::null(), coinit) };
    if hr < 0 {
        drain(rx, format!("CoInitializeEx failed: {}", error::hr_text(hr)));
        return;
    }

    let auto = match UIAutomation::new_direct() {
        Ok(a) => a,
        Err(e) => {
            drain(rx, format!("UIAutomation::new_direct failed: {e}"));
            unsafe { win32::CoUninitialize() };
            return;
        }
    };
    let walker = match auto.get_control_view_walker() {
        Ok(w) => w,
        Err(e) => {
            drain(rx, format!("get_control_view_walker failed: {e}"));
            unsafe { win32::CoUninitialize() };
            return;
        }
    };

    let mut ctx = Ctx {
        auto,
        walker,
        slots: Vec::new(),
        gens: Vec::new(),
        hwnds: Vec::new(),
        free: Vec::new(),
        cur_gen: 1,
        err: String::new(),
        pre_pids: HashSet::new(),
        pre_hwnds: HashSet::new(),
        bound_pid: 0,
    };

    for job in rx {
        let out = (job.f)(&mut ctx);
        let _ = job.tx.send(out);
    }
    unsafe { win32::CoUninitialize() };
}

/// COM 起不来时不能让调用方干等：把所有投递进来的任务都回一个失败。
fn drain(rx: Receiver<Job>, msg: String) {
    error::set_boot(msg);
    for job in rx {
        let _ = job.tx.send(Out::Int(error::E_COM as i64));
    }
}
