import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { test, expect } from "@playwright/test";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..", "..");

const snap = JSON.parse(
  fs.readFileSync(path.join(root, "data", "store-snapshot.json"), "utf8"),
);
const version = /version\s*=\s*"([^"]+)"/.exec(
  fs.readFileSync(path.join(root, "moon.mod"), "utf8"),
)[1];

const runs = snap.runs;
const latest = runs[runs.length - 1];
const gatesOf = (id) => snap.gates.filter((g) => g.run_id === id);
const latestGates = gatesOf(latest.id);
const passed = latestGates.filter((g) => g.passed).length;
const recent = runs.slice(-8);
const latestArts = snap.artifacts.filter((a) => a.run_id === latest.id);

// 门禁名顺序：与 build_site.py 一致（最近 8 次，从新到旧收集，去重）
const gateNames = [];
for (const r of [...recent].reverse()) {
  for (const g of gatesOf(r.id)) if (!gateNames.includes(g.name)) gateNames.push(g.name);
}

function expectedCell(runId, name) {
  const g = gatesOf(runId).find((x) => x.name === name);
  if (!g) return "·";
  return g.passed ? "✓" : "✗";
}

test.describe("gui-probe 质量看板", () => {
  test("首屏加载无报错，标题与版本正确", async ({ page }) => {
    const errors = [];
    page.on("console", (m) => {
      if (m.type() === "error") errors.push(m.text());
    });
    page.on("pageerror", (e) => errors.push(String(e)));

    const resp = await page.goto("/index.html");
    expect(resp?.status()).toBe(200);

    await expect(page).toHaveTitle("gui-probe 质量看板");
    await expect(page.locator("h1")).toHaveText("gui-probe 质量看板");
    await expect(page.locator(".sub")).toContainText("版本");
    await expect(page.locator(".sub")).toContainText(version);
    expect(errors, `控制台报错：${errors.join(" | ")}`).toEqual([]);
  });

  test("四个 KPI 与快照一致", async ({ page }) => {
    await page.goto("/index.html");
    const values = page.locator(".kpi .v");
    await expect(values).toHaveCount(4);
    const texts = (await values.allTextContents()).map((t) => t.trim());
    expect(texts[0]).toBe(latest.status === "pass" ? "PASS" : "FAIL");
    expect(texts[1]).toBe(`${passed}/${latestGates.length}`);
    expect(texts[2]).toBe(String(runs.length));
    expect(texts[3]).toBe(String(snap.artifacts.length));

    // 状态色跟着状态走，不许出现"FAIL 显示成绿色"
    await expect(values.first()).toHaveClass(latest.status === "pass" ? /pass/ : /fail/);
  });

  test("门禁矩阵：行列与 ✓/✗ 全部对得上快照", async ({ page }) => {
    await page.goto("/index.html");
    const table = page.locator("table").nth(0);
    const rows = table.locator("tr");
    await expect(rows).toHaveCount(gateNames.length + 1);

    const head = rows.nth(0).locator("th");
    await expect(head).toHaveCount(recent.length + 1);
    await expect(head.nth(0)).toHaveText("门禁");

    for (let i = 0; i < gateNames.length; i++) {
      const row = rows.nth(i + 1);
      await expect(row.locator("th")).toHaveText(gateNames[i]);
      for (let c = 0; c < recent.length; c++) {
        await expect(row.locator("td").nth(c)).toHaveText(
          expectedCell(recent[c].id, gateNames[i]),
        );
      }
    }

    // 矩阵的行来自最近 8 次的并集，老 run 独有的门禁在最新列里应是 "·" 而不是 ✗；
    // 上面逐格比对已经把这一点覆盖了，这里只补一条"最新一次自己没失败"。
    if (latest.status === "pass") {
      expect(latestGates.every((g) => g.passed)).toBe(true);
    }
  });

  test("运行记录：最多 20 行，首行是最新一次", async ({ page }) => {
    await page.goto("/index.html");
    const rows = page.locator("table").nth(1).locator("tr:has(td)");
    await expect(rows).toHaveCount(Math.min(20, runs.length));

    const first = (await rows.nth(0).locator("td").allTextContents()).map((t) => t.trim());
    expect(first[0]).toBe(latest.run_uid);
    expect(first[1]).toBe(latest.status);
    expect(first[2]).toBe(`${passed}/${latestGates.length}`);
    await expect(rows.nth(0).locator("td").nth(1)).toHaveClass(
      latest.status === "pass" ? /pass/ : /fail/,
    );
  });

  test("证据清单与快照一致（最新一次运行）", async ({ page }) => {
    await page.goto("/index.html");
    const rows = page.locator("table").nth(2).locator("tr:has(td)");
    if (latestArts.length === 0) {
      await expect(rows).toHaveCount(1);
      await expect(rows.nth(0)).toContainText("无");
      return;
    }
    await expect(rows).toHaveCount(latestArts.length);
    const first = (await rows.nth(0).locator("td").allTextContents()).map((t) => t.trim());
    expect(first[0]).toBe(latestArts[0].kind);
    expect(first[1]).toBe(latestArts[0].path);
    expect(first[2]).toBe(String(latestArts[0].bytes));
  });

  test("页脚链接指向仓库与文档，不是死链", async ({ page }) => {
    await page.goto("/index.html");
    const links = page.locator(".foot a");
    await expect(links).toHaveCount(5);
    const hrefs = await links.evaluateAll((els) => els.map((e) => e.href));
    for (const h of hrefs) {
      expect(h.startsWith("https://github.com/walkzzz/gui_probe")).toBe(true);
    }
    const byText = async (t) => (await links.filter({ hasText: t }).getAttribute("href")) ?? "";
    expect(await byText("仓库")).toBe("https://github.com/walkzzz/gui_probe");
    expect(await byText("假桥设计")).toBe(
      "https://github.com/walkzzz/gui_probe/blob/master/docs/FAKE_BRIDGE.md",
    );
    expect(await byText("Sprint")).toBe(
      "https://github.com/walkzzz/gui_probe/blob/master/docs/SPRINT.md",
    );
    expect(await byText("成果库")).toBe(
      "https://github.com/walkzzz/gui_probe/blob/master/docs/DATASTORE.md",
    );
    expect(await byText("CI 运行历史")).toBe("https://github.com/walkzzz/gui_probe/actions");
  });

  test("窄屏（390px）不出现横向滚动，KPI 变 2 列", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/index.html");
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth,
    );
    expect(overflow).toBeLessThanOrEqual(1);
    const cols = await page
      .locator(".kpis")
      .evaluate((el) => getComputedStyle(el).gridTemplateColumns.trim().split(/\s+/).length);
    expect(cols).toBe(2);
  });

  test("留档：全页截图", async ({ page }, testInfo) => {
    await page.goto("/index.html");
    const file = testInfo.outputPath("dashboard-full.png");
    await page.screenshot({ path: file, fullPage: true });
    await testInfo.attach("dashboard", { path: file, contentType: "image/png" });
  });

  test("线上 Pages：部署产物与仓库快照一致", async ({ page }) => {
    const site = process.env.SITE_URL;
    test.skip(!site, "未设置 SITE_URL，跳过线上检查");

    // 刚部署完 CDN 可能还在回源，给它 90 秒；这是"等上线"，不是"等页面变绿"
    await expect
      .poll(async () => (await page.goto(site, { waitUntil: "domcontentloaded" }))?.status(), {
        timeout: 90_000,
        intervals: [2_000, 5_000],
      })
      .toBe(200);

    await expect(page).toHaveTitle("gui-probe 质量看板");
    // 只查"这份部署是不是仓库这一版"：版本、最新一次的状态与门禁计数
    await expect(page.locator(".sub")).toContainText(version);
    const values = page.locator(".kpi .v");
    await expect(values.nth(0)).toHaveText(latest.status === "pass" ? "PASS" : "FAIL");
    await expect(values.nth(1)).toHaveText(`${passed}/${latestGates.length}`);
    await expect(page.locator("table").nth(1).locator("tr").nth(1)).toContainText(latest.run_uid);
  });
});
