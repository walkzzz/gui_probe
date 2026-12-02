import { defineConfig } from "@playwright/test";

// Windows 上是 python，GitHub 的 ubuntu runner 只有 python3
const PY = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");

// 看板页面测试：跑在本地静态服务上，测的是 scripts/build_site.py 的真实产物。
// 断言全部以 data/store-snapshot.json 为期望值 —— 页面和快照不一致才叫 bug，
// 而不是"页面长这样所以断言长这样"。
export default defineConfig({
  testDir: ".",
  globalSetup: "./global-setup.mjs",
  timeout: 30_000,
  expect: { timeout: 5_000 },
  fullyParallel: false,
  retries: 0,
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  use: {
    baseURL: "http://127.0.0.1:8788",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: {
    command: `${PY} -m http.server 8788 --bind 127.0.0.1 --directory ../../site`,
    url: "http://127.0.0.1:8788/index.html",
    reuseExistingServer: true,
    timeout: 20_000,
  },
});
