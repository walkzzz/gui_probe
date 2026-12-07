// 实例收尾的**唯一**实现：谁开的、怎么关，只在这里判。
//
// 为什么不能 taskkill launch 返回的 pid：
//   Windows 记事本（含 WindowsApps 打包版）是"启动器 + 真窗口进程"两段式，CreateProcess
//   拿到的 pid 常常立刻就退了，承载窗口的是另一个进程。于是 `taskkill /PID <launcher>`
//   什么都杀不到，窗口还开着，后面的"零残留"判据就把账算到了别人头上。
//   实测证据：gp_launch pid=25264 → gp_close 关掉的是 22480。
//
// 判据是**归属**，不是 pid：启动前记一次快照（`mark`），启动后只认快照里没有的（`ours`），
// 收尾只关这些（`reclaim`）；关不掉的照实报出来，不假装成功。
//
// 这里刻意**只用 tasklist / taskkill**，不调 PowerShell：
//   实测 `desktop/server.mjs` 的 /api/launch 里插一次 PowerShell 快照，面板用例就会
//   绑到 InputSiteWindowClass（输入法宿主）上——起 PowerShell 会激活输入上下文，
//   UIA 那边选窗口就选歪了。tasklist 是纯控制台程序，没有这个副作用，也快得多。
import { spawnSync } from "node:child_process";

const CSV = /^"([^"]+)","(\d+)"/;

function run(exe, args) {
  const r = spawnSync(exe, args, { encoding: "utf8", timeout: 15000, windowsHide: true });
  return `${r.stdout || ""}`;
}

/** 应用名 → 进程名（不含 .exe）。记事本打包版的镜像名是 Notepad.exe，tasklist 过滤器不区分大小写。 */
export function imageOf(app) {
  return String(app || "").replace(/\.exe$/i, "");
}

function list(image) {
  const out = run("tasklist", ["/FI", `IMAGENAME eq ${imageOf(image)}.exe`, "/FO", "CSV", "/NH"]);
  const pids = [];
  for (const line of out.split(/\r?\n/)) {
    const m = CSV.exec(line.trim());
    if (m) pids.push(Number(m[2]));
  }
  return pids.filter((n) => Number.isFinite(n) && n > 0);
}

/**
 * 启动前打点。
 * @returns {{image:string, at:number, pids:Set<number>}}
 */
export function mark(appOrImage) {
  const image = imageOf(appOrImage);
  return { image, at: Date.now(), pids: new Set(list(image)) };
}

/** 快照之后属于"我们这一轮"的进程：只认 pid 差集，不猜 pid、不看标题。 */
export function ours(appOrImage, base) {
  if (!base) return [];
  return list(appOrImage).filter((pid) => !base.pids.has(pid));
}

export function alive(pid) {
  const out = run("tasklist", ["/FI", `PID eq ${pid}`, "/FO", "CSV", "/NH"]);
  return out.split(/\r?\n/).some((line) => {
    const m = CSV.exec(line.trim());
    return m && Number(m[2]) === Number(pid);
  });
}

/** 关闭若干 pid，返回仍然活着的。 */
export function killPids(pids) {
  const targets = [...new Set(pids.filter((n) => Number.isFinite(n) && n > 0))];
  for (const pid of targets) {
    // /T 连子进程一起：打包应用常常挂一层 host。
    spawnSync("taskkill", ["/PID", String(pid), "/T", "/F"], { stdio: "ignore", windowsHide: true });
  }
  let left = targets.filter((p) => alive(p));
  if (left.length > 0) {
    for (const pid of left) {
      spawnSync("taskkill", ["/PID", String(pid), "/F"], { stdio: "ignore", windowsHide: true });
    }
    left = targets.filter((p) => alive(p));
  }
  return left;
}

/**
 * 收掉"这一轮开的"。关不掉的照实返回，由调用方决定是否 FAIL。
 * @returns {{closed:number[], left:number[], seen:number[]}}
 */
export function reclaim(appOrImage, base) {
  const targets = ours(appOrImage, base);
  if (targets.length === 0) return { closed: [], left: [], seen: [] };
  const left = killPids(targets);
  const closed = targets.filter((p) => !left.includes(p));
  return { closed, left, seen: targets };
}

/** 给日志/断言用的一行摘要。 */
export function describe(r) {
  const fmt = (a) => (a.length ? a.join(",") : "-");
  return `closed=${r.closed.length} left=${r.left.length} (closed=${fmt(r.closed)} left=${fmt(r.left)})`;
}