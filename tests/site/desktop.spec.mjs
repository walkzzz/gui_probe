import { test, expect } from "@playwright/test";

// 面板的三个动作必须真的作用在记事本上：启动 → 采集 → 写入 → 再采集 → 对比。
// 每一步都等状态条给结论，不用固定 sleep 赌时序。

test("面板：启动 → 采集 → 写入 → 再采集 → 对比", async ({ page }) => {
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));

  await page.goto("/");
  await expect(page.locator("#meta")).toContainText("后端 v");

  await page.getByRole("button", { name: "启动记事本" }).click();
  await expect(page.locator("#status")).toContainText("已启动 pid=");
  await expect(page.locator("#tree")).toContainText("已绑定窗口");

  await page.getByRole("button", { name: "采集", exact: true }).click();
  await expect(page.locator("#status")).toContainText("已采集 #1");
  await expect(page.locator("#tree")).toContainText("|Document|");
  await expect(page.locator("#tree-info")).toContainText("节点");

  page.once("dialog", (d) => d.accept("desk panel text"));
  await page.getByRole("button", { name: "写入文本" }).click();
  await expect(page.locator("#status")).toContainText("已写入");

  await page.getByRole("button", { name: "采集", exact: true }).click();
  await expect(page.locator("#status")).toContainText("已采集 #2");

  await page.getByRole("button", { name: "对比" }).click();
  await expect(page.locator("#status")).toContainText("已生成差异");
  await expect(page.locator("#diff-body")).toContainText("diff nodes=");
  await expect(page.locator("#diff-body")).toContainText("added=");
  await expect(page.locator("#diff-info")).toContainText("#1 → #2");

  expect(errors).toEqual([]);
});
