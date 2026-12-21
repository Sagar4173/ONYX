import { expect, test } from "@playwright/test";

const statsPayload = {
  total_scans: 0,
  total_vulnerabilities: 0,
  total_users: 0,
  uptime_percentage: 0,
};

test.beforeEach(async ({ page }) => {
  await page.route("**/api/stats/public", (route) => route.fulfill({ json: statsPayload }));
});

test("desktop landing shows anchors, field manual tabs, and docs deep link", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Nothing ships unseen.");
  await expect(page.locator('img[fetchpriority="high"]')).toBeVisible();
  for (const id of ["lens", "product", "field-manual", "coverage", "pricing", "start"]) {
    await expect(page.locator(`#${id}`)).toHaveCount(1);
  }
  await page.getByRole("tab", { name: "In my CI" }).click();
  await expect(page.getByText(/\/api\/ci\/gate/).first()).toBeVisible();
  await page.goto("/documentation#local-scan");
  await expect(page.locator("#local-scan")).toBeInViewport();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("ONYX Documentation");
});

test("mobile renders stills without stage controls", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Nothing ships unseen.");
  await expect(page.getByRole("button", { name: /01 Signal/ })).toHaveCount(0);
  await expect(page.locator("#lens img")).toHaveCount(4);
});

test("reduced motion never requests the live aperture scene", async ({ browser }) => {
  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    reducedMotion: "reduce",
  });
  const page = await context.newPage();
  const sceneRequests = [];
  page.on("request", (request) => {
    if (request.url().includes("apertureScene")) sceneRequests.push(request.url());
  });
  await page.route("**/api/stats/public", (route) => route.fulfill({ json: statsPayload }));
  await page.goto("/");
  await expect(page.locator("#lens img")).toHaveCount(4);
  await page.waitForTimeout(500);
  expect(sceneRequests).toEqual([]);
  await context.close();
});
