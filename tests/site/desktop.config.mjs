import { defineConfig } from "@playwright/test";

// 桌面面板的 UI 测试：Playwright 自己拉起 Node 后端，页面里的 token 由后端注入。
// 测的是"点按钮能不能真的开记事本、采集、看 diff"，不是 DOM 快照。
export default defineConfig({
  testDir: ".",
  testMatch: ["desktop.spec.mjs"],
  timeout: 120_000,
  // 启动/采集是真的开一个记事本并走 UIA：冷启动实测 5–12s，10s 的默认等待会偶发红。
  // 这里给足时间——它测的是"能不能真的开起来"，不是"开多快"。
  expect: { timeout: 30_000 },
  fullyParallel: false,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: "http://127.0.0.1:7420",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: {
    command: "node ../../desktop/server.mjs",
    url: "http://127.0.0.1:7420/api/health",
    reuseExistingServer: false,
    timeout: 30_000,
    env: { GP_PORT: "7420", GP_TOKEN: "ui-test-token" },
  },
});

