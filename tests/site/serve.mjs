import { execFileSync, spawn } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

// Playwright 会先等 webServer 起来，再跑 globalSetup —— 顺序在它那边是反的。
// 所以"构建站点"必须发生在服务启动之前，放在 globalSetup 里在干净的 checkout 上
// 会先 404 到最后超时（本机只是因为 site/ 早就构建过才没暴露）。
// 这里把两件事串起来：先 build_site.py，再用 python 起静态服务，进程随 Playwright 一起退出。

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..", "..");
const site = path.join(root, "site");
const PORT = process.env.SITE_PORT || process.env.PORT || "8788";

// Windows 上是 python，GitHub 的 ubuntu runner 只有 python3
const PY = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");

execFileSync(
  PY,
  [path.join(root, "scripts", "build_site.py"), "--root", root, "--out", site],
  { stdio: "inherit", cwd: root },
);

const server = spawn(
  PY,
  ["-m", "http.server", PORT, "--bind", "127.0.0.1", "--directory", site],
  { stdio: "inherit" },
);

for (const sig of ["SIGINT", "SIGTERM"]) {
  process.on(sig, () => {
    server.kill(sig);
    process.exit(0);
  });
}

server.on("exit", (code) => process.exit(code ?? 0));
