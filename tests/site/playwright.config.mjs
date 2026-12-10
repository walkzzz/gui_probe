import { defineConfig } from "@playwright/test";

// Windows 上是 python，GitHub 的 ubuntu runner 只有 python3
const PY = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");

// 端口由 scripts/check-site.ps1 选好后传进来。写死 8788 会撞上 Windows 的动态保留段
// （netsh int ipv4 show excludedportrange 里 8711-8810 就是这种），那时 bind 报
// WinError 10013 —— 看起来像"页面坏了"，其实是这个端口号这段时间不属于任何人。
const PORT = process.env.SITE_PORT || "8788";

// 看板页面测试：跑在本地静态服务上，测的是 scripts/build_site.py 的真实产物。
// 断言全部以 data/store-snapshot.json 为期望值 —— 页面和快照不一致才叫 bug，
// 而不是"页面长这样所以断言长这样"。
export default defineConfig({
  testDir: ".",
  testMatch: ["dashboard.spec.mjs"],
  timeout: 30_000,
  expect: { timeout: 5_000 },
  fullyParallel: false,
  retries: 0,
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: {
    command: `node serve.mjs`,
    url: `http://127.0.0.1:${PORT}/index.html`,
    // 绝不复用已有服务：上一轮崩掉时留下的静态服务会让这里测到旧页面，
    // 而"旧页面"和"真页面"的断言差异看起来跟真 bug 一模一样（甚至可能假通过）。
    // 门禁要的是"当前仓库构建出的页面"，每次自己起。
    reuseExistingServer: false,
    timeout: 20_000,
  },
});
