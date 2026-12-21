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

const settleScroll = async (page) => {
  let previous = -1;
  for (let attempt = 0; attempt < 40; attempt += 1) {
    await page.waitForTimeout(100);
    const y = await page.evaluate(() => Math.round(window.scrollY));
    if (y > 0 && y === previous) return y;
    previous = y;
  }
  return page.evaluate(() => Math.round(window.scrollY));
};

const anchorPosition = (page, id) =>
  page.evaluate((sectionId) => {
    const section = document.getElementById(sectionId);
    const heading = section?.querySelector("h1, h2");
    const header = document.querySelector("header");
    if (!section || !heading || !header) return null;
    return {
      sectionTop: Math.round(section.getBoundingClientRect().top),
      headingTop: Math.round(heading.getBoundingClientRect().top),
      headerBottom: Math.round(header.getBoundingClientRect().bottom),
    };
  }, id);

test("normal-motion anchors land headings clear of the fixed header", async ({ browser }) => {
  const expectClearAnchor = async (page, id) => {
    const position = await anchorPosition(page, id);
    expect(position.sectionTop).toBeGreaterThanOrEqual(-12);
    expect(position.sectionTop).toBeLessThanOrEqual(2);
    expect(position.headingTop).toBeGreaterThan(position.headerBottom + 8);
  };

  const desktop = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    reducedMotion: "no-preference",
  });
  for (const [label, id] of [
    ["Field Manual", "field-manual"],
    ["Coverage", "coverage"],
  ]) {
    const page = await desktop.newPage();
    await page.route("**/api/stats/public", (route) => route.fulfill({ json: statsPayload }));
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Nothing ships unseen.");
    await page.locator("header nav").getByRole("link", { name: label, exact: true }).click();
    await settleScroll(page);
    await expectClearAnchor(page, id);
    await page.close();
  }

  const legacyPage = await desktop.newPage();
  await legacyPage.route("**/api/stats/public", (route) => route.fulfill({ json: statsPayload }));
  await legacyPage.goto("/#scanners");
  await settleScroll(legacyPage);
  expect(legacyPage.url()).toContain("#coverage");
  await expectClearAnchor(legacyPage, "coverage");
  await legacyPage.close();
  await desktop.close();

  const mobile = await browser.newContext({
    viewport: { width: 390, height: 844 },
    isMobile: true,
    hasTouch: true,
    reducedMotion: "no-preference",
  });
  for (const [label, id] of [
    ["Field Manual", "field-manual"],
    ["Coverage", "coverage"],
  ]) {
    const mobilePage = await mobile.newPage();
    await mobilePage.route("**/api/stats/public", (route) => route.fulfill({ json: statsPayload }));
    await mobilePage.goto("/");
    await expect(mobilePage.getByRole("heading", { level: 1 })).toContainText(
      "Nothing ships unseen."
    );
    await mobilePage.getByRole("button", { name: "Open navigation menu" }).click();
    await mobilePage
      .getByRole("group", { name: "Mobile navigation" })
      .getByRole("link", { name: label, exact: true })
      .click();
    await settleScroll(mobilePage);
    await expectClearAnchor(mobilePage, id);
    await mobilePage.close();
  }
  await mobile.close();
});
