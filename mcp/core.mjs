// gui-probe MCP 的工具层：stdio 与 Streamable HTTP 共用这一份。
//
// 这里只做"编排"：真正采集、定位、点击、写文本、diff 全部落到 `cli desk-*`。
// 会话状态只有 pid 与采集序号，每个 MCP 会话一份（HTTP 多会话之间不串）。
import { spawnSync } from "node:child_process";
import { readFileSync, existsSync, mkdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { mark, reclaim, describe } from "./procs.mjs";

export const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const CLI = join(ROOT, "_build", "native", "debug", "build", "cli", "cli.exe");
const BRIDGE_DIR = join(ROOT, "native", "uia_bridge", "target", "debug");
const WORK = join(ROOT, "draft", "mcp");
mkdirSync(WORK, { recursive: true });

export const VERSION = (() => {
  try {
    const m = /version\s*=\s*"([^"]+)"/.exec(readFileSync(join(ROOT, "moon.mod"), "utf8"));
    return m ? m[1] : "unknown";
  } catch {
    return "unknown";
  }
})();

export function log(...a) {
  process.stderr.write(`[mcp] ${a.join(" ")}\n`);
}

export function runCli(args) {
  if (!existsSync(CLI)) throw new Error(`cli.exe 不存在：${CLI}`);
  const r = spawnSync(CLI, args, {
    cwd: ROOT,
    env: { ...process.env, PATH: `${BRIDGE_DIR};${process.env.PATH || ""}` },
    encoding: "utf8",
    timeout: 30000,
    windowsHide: true,
  });
  return { ok: r.status === 0, out: `${r.stdout || ""}${r.stderr || ""}`.trim() };
}

function must(r) {
  if (!r.ok) throw new Error(r.out || "cli 调用失败");
  return r.out;
}

// Windows 记事本是多进程/多标签形态：launch 返回的 pid 有时是个没有 Document 的空壳，
// 真正承载文本的窗口在另一个进程里。所以 launch 必须"采到该应用的标志节点才算成功"。
// 标志：记事本 -> Document；画图 -> MSPaintApp（它没有 Document）。
function sleepSync(ms) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    /* 同步等待：MCP 是请求-响应模型，不引入异步竞态 */
  }
}

export function textResult(obj, isError) {
  return {
    content: [{ type: "text", text: typeof obj === "string" ? obj : JSON.stringify(obj) }],
    isError: !!isError,
  };
}

export const TOOLS = [
  {
    name: "gp_launch",
    description: "启动基准 SUT（记事本 / 画图）并返回 pid。只启动白名单里的系统应用，不接受任意路径。",
    inputSchema: {
      type: "object",
      properties: {
        app: { type: "string", enum: ["notepad", "paint"], description: "默认 notepad" },
      },
      additionalProperties: false,
    },
  },
  {
    name: "gp_capture",
    description: "按 pid 采集一次窗口树，返回归一化后的模型文本（model wire）。",
    inputSchema: {
      type: "object",
      properties: { pid: { type: "number", description: "gp_launch 返回的 pid" } },
      additionalProperties: false,
    },
  },
  {
    name: "gp_locate",
    description: "在快照里按 automation_id / name / control_type 相等匹配定位节点，返回命中数与第一个节点。",
    inputSchema: {
      type: "object",
      properties: {
        pid: { type: "number" },
        automation_id: { type: "string" },
        name: { type: "string" },
        control_type: { type: "string" },
      },
      additionalProperties: false,
    },
  },
  {
    name: "gp_click",
    description: "点击一个控件：automation_id 优先，其次 name，再次 control_type（不做坐标点击）。",
    inputSchema: {
      type: "object",
      properties: {
        pid: { type: "number" },
        automation_id: { type: "string" },
        name: { type: "string" },
        control_type: { type: "string" },
      },
      additionalProperties: false,
    },
  },
  {
    name: "uia_act_and_diff",
    description:
      "复合动作：采前快照 → 执行动作（写文本或点 automation_id）→ 等稳 → 采后快照 → 身份键 diff。" +
      "返回前后节点数与 diff 首行，diff 明细在 wire 字段。",
    inputSchema: {
      type: "object",
      properties: {
        pid: { type: "number" },
        text: { type: "string", description: "写入文本区的内容（二选一）" },
        click_automation_id: { type: "string", description: "要点击的 automation_id（二选一）" },
      },
      additionalProperties: false,
    },
  },
  {
    name: "gp_version",
    description: "返回 gui-probe 当前版本（读 moon.mod）。",
    inputSchema: { type: "object", properties: {}, additionalProperties: false },
  },
  {
    name: "gp_close",
    description:
      "关闭 gp_launch 在本会话里启动的实例（与 gp_launch 对称）。按归属判——启动前快照之外、"
      + "之后起来的进程；不按 launch 返回的 pid（那是启动器，记事本/画图的窗口归属另一个进程）。"
      + "返回 closed / left 摘要；left 非空说明没关掉，调用方应当当成失败处理。",
    inputSchema: {
      type: "object",
      properties: { pid: { type: "number", description: "可选；没有归属记录时按此 pid 尽力关闭" } },
      additionalProperties: false,
    },
  },
];

/// 一个会话 = 一份 pid + 采集序号。stdio 一个进程一个，HTTP 一个 session id 一个。
export function createSession() {
  const state = { pid: 0, capSeq: 0, owned: null };

  function snap(pid, tag) {
    state.capSeq += 1;
    const raw = join(WORK, `${tag}_${state.capSeq}.json`);
    const model = join(WORK, `${tag}_${state.capSeq}.txt`);
    const out = must(runCli(["desk-snap", String(pid), raw, model]));
    return { out, raw, model, text: readFileSync(model, "utf8") };
  }

  function launchOnce(app) {
    const out = must(runCli(["desk-launch", app || "notepad"]));
    const m = /pid=(\d+)/.exec(out);
    if (!m) throw new Error(`launch 未返回 pid：${out}`);
    return Number(m[1]);
  }

  // 应用名 → 进程镜像名。收尾按镜像名找归属，不按 launch 返回的 pid（那是启动器，可能立刻退出）。
  const IMAGE = { notepad: "notepad", paint: "mspaint" };

  function captureMarker(pid, app) {
    const marker = app === "paint" ? "|MSPaintApp|" : "|Document|";
    try {
      const c = snap(pid, "probe");
      return c.text.includes(marker) ? c : null;
    } catch {
      return null;
    }
  }

  /** 无论成功失败，把自己这一轮开的进程收干净。返回摘要给日志用。 */
  function reclaimOwned() {
    if (!state.owned) return "closed=0 left=0 (nothing-owned)";
    const r = reclaim(state.owned.image, state.owned.base);
    if (r.left.length > 0) log(`reclaim 未能关闭 ${r.left.join(",")}`);
    state.owned = null;
    state.pid = 0;
    return describe(r);
  }

  function launchVerified(app) {
    const image = IMAGE[app] || IMAGE.notepad;
    const base = mark(image);
    let lastPid = 0;
    for (let attempt = 0; attempt < 3; attempt++) {
      const pid = launchOnce(app);
      lastPid = pid;
      state.owned = { image, base };
      for (let i = 0; i < 5; i++) {
        sleepSync(300);
        const c = captureMarker(pid, app);
        if (c) return { pid, cap: c };
      }
      // 关键：这次尝试采不到标志节点，就把这次开的收掉再重试。
      // 以前这里是直接重开——失败两次就是两个进程，最后一个 pid 还未必是窗口进程。
      log(`launch attempt ${attempt + 1} pid=${pid} 采不到 ${app} 的标志节点，收掉后重来（${reclaimOwned()}）`);
    }
    reclaimOwned();
    throw new Error(`连续 3 次 launch 都没拿到有效的窗口（最后 pid=${lastPid}）`);
  }

  function call(name, args) {
    if (name === "gp_launch") {
      const app = typeof args.app === "string" && args.app ? args.app : "notepad";
      if (app !== "notepad" && app !== "paint") throw new Error(`不支持的应用：${app}`);
      const { pid, cap } = launchVerified(app);
      state.pid = pid;
      const nodes = (/nodes=(\d+)/.exec(cap.out) || [])[1] || "0";
      return textResult({ pid, nodes: Number(nodes) });
    }
    if (name === "gp_version") return textResult({ version: VERSION });
    if (name === "gp_close") {
      // 与 gp_launch 对称：关掉"本会话开的那一个"。没有归属记录时按 pid 尽力关（不猜进程名）。
      const summary = reclaimOwned();
      const pidArg = Number(args.pid || 0);
      if (pidArg > 0) {
        spawnSync("taskkill", ["/PID", String(pidArg), "/T", "/F"], { stdio: "ignore", windowsHide: true });
      }
      return textResult({ closed: summary });
    }

    const pid = Number(args.pid || state.pid);
    if (!pid) throw new Error("缺少 pid：先调用 gp_launch");

    if (name === "gp_capture") {
      const c = snap(pid, "cap");
      return textResult({ pid, nodes: (/nodes=(\d+)/.exec(c.out) || [])[1] || 0, model: c.text });
    }
    if (name === "gp_locate") {
      const out = must(
        runCli([
          "desk-locate",
          String(pid),
          args.automation_id || "",
          args.name || "",
          args.control_type || "",
        ]),
      );
      return textResult(out, out.startsWith("ERR"));
    }
    if (name === "gp_click") {
      const auto = typeof args.automation_id === "string" ? args.automation_id : "";
      const nm = typeof args.name === "string" ? args.name : "";
      const ct = typeof args.control_type === "string" ? args.control_type : "";
      if (!auto && !nm && !ct) throw new Error("automation_id / name / control_type 至少给一个");
      const out = must(runCli(["desk-click", String(pid), auto, nm, ct]));
      return textResult(out, out.startsWith("ERR"));
    }
    if (name === "uia_act_and_diff") {
      const text = typeof args.text === "string" ? args.text : "";
      const click = typeof args.click_automation_id === "string" ? args.click_automation_id : "";
      if (!text && !click) throw new Error("text 与 click_automation_id 至少给一个");

      const before = snap(pid, "before");
      if (click) must(runCli(["desk-click", String(pid), click]));
      if (text) must(runCli(["desk-set", String(pid), text]));
      // 动作后给界面一点时间落定；等稳在 desk-snap 内部还会再做一次
      sleepSync(400);
      const after = snap(pid, "after");
      const wire = must(runCli(["desk-diff", before.raw, after.raw]));
      const head = wire.split("\n")[0] || "";
      const beforeNodes = Number((/nodes=(\d+)/.exec(before.out) || [])[1] || 0);
      const afterNodes = Number((/nodes=(\d+)/.exec(after.out) || [])[1] || 0);
      return textResult({ pid, before_nodes: beforeNodes, after_nodes: afterNodes, head, wire });
    }
    throw new Error(`未知工具：${name}`);
  }

  return {
    call,
    get pid() { return state.pid; },
    /** 会话销毁时自动收尾（HTTP 的 DELETE / 空闲回收 / stdio 退出都走这里）。 */
    close() {
      const summary = reclaimOwned();
      if (/left=[1-9]/.test(summary)) log(`session close 未能收干净：${summary}`);
      return summary;
    },
  };
}

export function initializeResult() {
  return {
    protocolVersion: "2024-11-05",
    capabilities: { tools: {} },
    serverInfo: { name: "gui-probe", version: VERSION },
  };
}
