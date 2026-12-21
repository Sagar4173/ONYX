import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const BASE = process.env.VERIFY_BASE_URL || "http://localhost:4173";
const OUT = process.env.VERIFY_OUT || path.join(process.env.TEMP, "onyx-aperture-verify");
fs.mkdirSync(OUT, { recursive: true });

const results = [];
const record = (name, pass, detail = "") => {
  results.push({ name, pass: Boolean(pass), detail });
  const text = typeof detail === "string" ? detail : JSON.stringify(detail);
  console.log(`${pass ? "PASS" : "FAIL"} ${name}${text ? ` :: ${text}` : ""}`);
};

const STATS = {
  total_scans: 0,
  total_vulnerabilities: 0,
  total_users: 0,
  uptime_percentage: 0,
};

const installStatsRoute = async (page) => {
  await page.route("**/api/stats/public", (route) => route.fulfill({ json: STATS }));
};

const openPage = async (browser, options = {}) => {
  const {
    viewport = { width: 1440, height: 900 },
    reducedMotion = "no-preference",
    permissions,
    initScript,
    mobile = false,
  } = options;
  const context = await browser.newContext({
    viewport,
    reducedMotion,
    isMobile: mobile,
    hasTouch: mobile,
    deviceScaleFactor: mobile ? 2 : 1,
  });
  if (permissions?.length) await context.grantPermissions(permissions, { origin: BASE });
  if (initScript) await context.addInitScript(initScript);
  const page = await context.newPage();
  await installStatsRoute(page);
  return { context, page };
};

const isInViewport = async (page, selector) =>
  page.evaluate((sel) => {
    const el = document.querySelector(sel);
    if (!el) return false;
    const r = el.getBoundingClientRect();
    return r.top < window.innerHeight && r.bottom > 0 && r.left < window.innerWidth && r.right > 0;
  }, selector);

const waitForScrollSettle = async (page) => {
  let previous = -1;
  for (let attempt = 0; attempt < 45; attempt += 1) {
    await page.waitForTimeout(100);
    const y = await page.evaluate(() => Math.round(window.scrollY));
    if (y > 0 && y === previous) return y;
    previous = y;
  }
  return page.evaluate(() => Math.round(window.scrollY));
};

const anchorHeadingPosition = (page, id) =>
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

const anchorClearOfHeader = (position) =>
  Boolean(
    position &&
    position.sectionTop >= -12 &&
    position.sectionTop <= 2 &&
    position.headingTop > position.headerBottom + 8
  );

const waitForImagesLoaded = async (page, selector) => {
  const count = await page.locator(selector).count();
  for (let index = 0; index < count; index += 1) {
    const img = page.locator(selector).nth(index);
    await img.scrollIntoViewIfNeeded();
    await img.evaluate(
      (node) =>
        new Promise((resolve) => {
          if (node.complete && node.naturalWidth > 0) {
            resolve(true);
            return;
          }
          const done = () => resolve(node.naturalWidth > 0);
          node.addEventListener("load", done, { once: true });
          node.addEventListener("error", done, { once: true });
          setTimeout(done, 3000);
        })
    );
  }
};

const lensGeometry = (page) =>
  page.evaluate(() => {
    const section = document.getElementById("lens");
    const wrapper = section?.querySelector("div.relative.mt-12");
    if (!wrapper) return null;
    const rect = wrapper.getBoundingClientRect();
    return {
      top: rect.top + window.scrollY,
      height: rect.height,
      travel: rect.height - window.innerHeight,
    };
  });

const scrollLensProgress = async (page, progress) => {
  const geo = await lensGeometry(page);
  if (!geo || geo.travel <= 0) return false;
  await page.evaluate(
    ({ top, travel, p }) =>
      window.scrollTo({ top: top + Math.max(0, travel) * p, behavior: "instant" }),
    { top: geo.top, travel: geo.travel, p: progress }
  );
  await page.waitForTimeout(120);
  return true;
};

const activeStage = (page) =>
  page.evaluate(
    () =>
      document
        .querySelector('#lens ol[aria-label="Aperture stages"] button[aria-current="step"]')
        ?.getAttribute("aria-label") ?? null
  );

const sampleCanvasPixels = async (page) => {
  const canvas = page.locator('[data-testid="aperture-live"] canvas').first();
  await canvas.waitFor({ state: "visible", timeout: 10000 }).catch(() => {});
  const buffer = await canvas.screenshot();
  const base64 = buffer.toString("base64");
  return page.evaluate(async (b64) => {
    const image = new Image();
    image.src = `data:image/png;base64,${b64}`;
    await image.decode();
    const width = image.naturalWidth;
    const height = image.naturalHeight;
    if (!width || !height) return { error: "empty screenshot", width, height };
    const probe = document.createElement("canvas");
    probe.width = width;
    probe.height = height;
    const ctx = probe.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(image, 0, 0);
    const { data } = ctx.getImageData(0, 0, width, height);
    const colors = new Set();
    let nonBackground = 0;
    let bright = 0;
    const total = width * height;
    for (let pixel = 0; pixel < total; pixel += 1) {
      const i = pixel * 4;
      const r = data[i];
      const g = data[i + 1];
      const b = data[i + 2];
      if (Math.abs(r - 11) > 6 || Math.abs(g - 12) > 6 || Math.abs(b - 13) > 6) nonBackground += 1;
      if (r + g + b > 210) bright += 1;
      if (colors.size < 6000) colors.add((r << 16) | (g << 8) | b);
    }
    return {
      width,
      height,
      sampled: total,
      nonBackground,
      nonBackgroundPct: Number(((nonBackground / total) * 100).toFixed(2)),
      bright,
      distinctColors: colors.size,
    };
  }, base64);
};

const browser = await chromium.launch({ headless: true });

try {
  // ---------------------------------------------------------------------------
  // 1. Overflow across required viewports + 200% zoom surrogate (720x450 CSS px)
  // ---------------------------------------------------------------------------
  const viewports = [
    [1440, 900],
    [1280, 720],
    [1024, 768],
    [768, 1024],
    [390, 844],
    [320, 568],
  ];
  for (const [width, height] of viewports) {
    const { context, page } = await openPage(browser, {
      viewport: { width, height },
      reducedMotion: "reduce",
    });
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    await page.getByRole("heading", { level: 1 }).waitFor();
    await page.evaluate(() => document.fonts?.ready);
    const metrics = await page.evaluate(() => ({
      innerWidth: window.innerWidth,
      docScrollWidth: document.documentElement.scrollWidth,
      bodyScrollWidth: document.body.scrollWidth,
    }));
    const overflow = Math.max(metrics.docScrollWidth, metrics.bodyScrollWidth) - metrics.innerWidth;
    record(`overflow ${width}x${height}`, overflow <= 1, { ...metrics, overflow });
    await context.close();
  }

  {
    const { context, page } = await openPage(browser, {
      viewport: { width: 720, height: 450 },
      reducedMotion: "reduce",
    });
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    await page.getByRole("heading", { level: 1 }).waitFor();
    const metrics = await page.evaluate(() => ({
      innerWidth: window.innerWidth,
      docScrollWidth: document.documentElement.scrollWidth,
      bodyScrollWidth: document.body.scrollWidth,
    }));
    const overflow = Math.max(metrics.docScrollWidth, metrics.bodyScrollWidth) - metrics.innerWidth;
    record("overflow 200% zoom surrogate 720x450", overflow <= 1, {
      ...metrics,
      overflow,
      method: "720x450 CSS px replaces 1440x900 at 200% browser zoom",
    });
    await context.close();
  }

  // ---------------------------------------------------------------------------
  // 2. Command block internal scroll at 320px (Field Manual CI intent)
  // ---------------------------------------------------------------------------
  {
    const { context, page } = await openPage(browser, {
      viewport: { width: 320, height: 568 },
      reducedMotion: "reduce",
    });
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    await page.locator("#field-manual").scrollIntoViewIfNeeded();
    await page.getByRole("tab", { name: "In my CI" }).click();
    const preInfo = await page.evaluate(() => {
      const panel = document.querySelector('[role="tabpanel"]');
      const pres = [...panel.querySelectorAll("pre")];
      return pres.map((pre) => ({
        scrollWidth: pre.scrollWidth,
        clientWidth: pre.clientWidth,
        overflowX: getComputedStyle(pre).overflowX,
        right: pre.getBoundingClientRect().right,
        viewport: window.innerWidth,
      }));
    });
    const allConstained = preInfo.every(
      (item) =>
        ["auto", "scroll"].includes(item.overflowX) &&
        item.right <= item.viewport + 1 &&
        item.scrollWidth >= item.clientWidth
    );
    record("command blocks scroll internally at 320px", allConstained, preInfo);
    await context.close();
  }

  // ---------------------------------------------------------------------------
  // 2b. Sticky aperture stage fits inside the viewport below the fixed header
  // ---------------------------------------------------------------------------
  for (const [width, height] of [
    [1440, 900],
    [1280, 720],
    [1024, 768],
    [1024, 600],
  ]) {
    const { context, page } = await openPage(browser, {
      viewport: { width, height },
      reducedMotion: "no-preference",
    });
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    await scrollLensProgress(page, 0.55);
    await page.locator('[data-testid="aperture-live"] canvas').waitFor({ timeout: 15000 });
    await scrollLensProgress(page, 0.55);
    await page.waitForTimeout(450);
    const fit = await page.evaluate(() => {
      const rect = (el) => {
        if (!el) return null;
        const r = el.getBoundingClientRect();
        return {
          top: Math.round(r.top),
          bottom: Math.round(r.bottom),
          left: Math.round(r.left),
          right: Math.round(r.right),
          width: Math.round(r.width),
          height: Math.round(r.height),
        };
      };
      const live = document.querySelector('[data-testid="aperture-live"]');
      const stage = live?.closest(".sticky");
      const frame = live?.closest(".rounded-panel");
      const figure = [...document.querySelectorAll("#lens figure")].find(
        (el) => el.getBoundingClientRect().width > 0
      );
      const buttons = document.querySelector('#lens ol[aria-label="Aperture stages"]');
      const heading = document.querySelector("#lens article h3");
      return {
        innerWidth: window.innerWidth,
        innerHeight: window.innerHeight,
        frame: rect(frame),
        figure: rect(figure),
        buttons: rect(buttons),
        heading: rect(heading),
        activeStage:
          document
            .querySelector('#lens ol[aria-label="Aperture stages"] button[aria-current="step"]')
            ?.getAttribute("aria-label") ?? null,
      };
    });
    const inBounds = (box) =>
      Boolean(box) &&
      box.top >= 70 &&
      box.bottom <= height + 1 &&
      box.left >= 0 &&
      box.right <= width + 1;
    record(
      `sticky stage fits below header at ${width}x${height}`,
      inBounds(fit.frame) &&
        inBounds(fit.figure) &&
        inBounds(fit.buttons) &&
        fit.heading &&
        fit.heading.top >= 70 &&
        fit.activeStage === "03 Evidence",
      fit
    );
    await page.screenshot({ path: path.join(OUT, `sticky-fit-${width}x${height}.png`) });
    await context.close();
  }

  // ---------------------------------------------------------------------------
  // 2c. Documentation route overflow + code blocks scroll internally
  // ---------------------------------------------------------------------------
  for (const [width, height] of [
    [1440, 900],
    [1024, 768],
    [768, 1024],
    [390, 844],
    [320, 568],
  ]) {
    const { context, page } = await openPage(browser, {
      viewport: { width, height },
      reducedMotion: "reduce",
      mobile: width < 768,
    });
    await page.goto(BASE + "/documentation", { waitUntil: "networkidle" });
    await page.getByRole("heading", { level: 1, name: "ONYX Documentation" }).waitFor();
    const docsMetrics = await page.evaluate(() => {
      const wide = [...document.querySelectorAll("main pre")].filter((pre) => {
        const r = pre.getBoundingClientRect();
        return r.width > 0 && r.right > window.innerWidth + 1;
      });
      const quickStart = document.getElementById("quick-start");
      const quickArticles = quickStart
        ? [...quickStart.querySelectorAll("article")].map((el) => {
            const r = el.getBoundingClientRect();
            return { right: Math.round(r.right), width: Math.round(r.width) };
          })
        : [];
      const anchorPre = [
        ...document.querySelectorAll("#local-scan pre, #mcp pre, #ci-gate-api pre"),
      ].map((pre) => {
        const r = pre.getBoundingClientRect();
        const style = getComputedStyle(pre);
        return {
          right: Math.round(r.right),
          overflowX: style.overflowX,
          scrollWidth: pre.scrollWidth,
          clientWidth: pre.clientWidth,
        };
      });
      return {
        innerWidth: window.innerWidth,
        docScrollWidth: document.documentElement.scrollWidth,
        bodyScrollWidth: document.body.scrollWidth,
        widePres: wide.length,
        quickStartRight: quickStart ? Math.round(quickStart.getBoundingClientRect().right) : null,
        quickArticles,
        anchorPre,
      };
    });
    const overflow =
      Math.max(docsMetrics.docScrollWidth, docsMetrics.bodyScrollWidth) - docsMetrics.innerWidth;
    record(
      `docs overflow ${width}x${height}`,
      overflow <= 1 &&
        docsMetrics.widePres === 0 &&
        docsMetrics.quickArticles.every((item) => item.right <= width + 1) &&
        docsMetrics.anchorPre.every((item) => item.right <= width + 1),
      { ...docsMetrics, overflow }
    );
    if (width === 320) {
      record(
        "docs code blocks scroll internally at 320px",
        docsMetrics.anchorPre.length > 0 &&
          docsMetrics.anchorPre.every(
            (item) => item.overflowX.includes("auto") || item.overflowX === "scroll"
          ),
        docsMetrics.anchorPre
      );
    }
    await context.close();
  }

  // ---------------------------------------------------------------------------
  // 3. Visual captures (desktop + mobile)
  // ---------------------------------------------------------------------------
  {
    const { context, page } = await openPage(browser, {
      viewport: { width: 1440, height: 900 },
      reducedMotion: "no-preference",
    });
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    await page.getByRole("heading", { level: 1 }).waitFor();
    await page.evaluate(() => document.fonts?.ready);
    await page.screenshot({ path: path.join(OUT, "desktop-1440-full.png"), fullPage: true });
    await page.screenshot({ path: path.join(OUT, "desktop-1440-hero.png") });

    for (const id of ["product", "field-manual", "coverage", "pricing"]) {
      await page.locator(`#${id}`).scrollIntoViewIfNeeded();
      await page.waitForTimeout(250);
      await page.screenshot({ path: path.join(OUT, `desktop-1440-${id}.png`) });
    }
    await page.locator("#start").scrollIntoViewIfNeeded();
    await page.waitForTimeout(250);
    await page.screenshot({ path: path.join(OUT, "desktop-1440-closing.png") });
    await page.locator("footer").scrollIntoViewIfNeeded();
    await page.waitForTimeout(250);
    await page.screenshot({ path: path.join(OUT, "desktop-1440-footer.png") });

    // Clip full section images for closer inspection.
    for (const id of ["product", "field-manual", "coverage", "pricing"]) {
      await page
        .locator(`#${id}`)
        .screenshot({ path: path.join(OUT, `desktop-1440-${id}-band.png`) });
    }
    await context.close();
  }

  {
    const { context, page } = await openPage(browser, {
      viewport: { width: 1280, height: 720 },
      reducedMotion: "no-preference",
    });
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    await page.waitForTimeout(1500);
    if (await scrollLensProgress(page, 0.15)) {
      await page.evaluate(() => window.scrollBy(0, 4));
      await page.waitForTimeout(350);
      await page.screenshot({ path: path.join(OUT, "desktop-1280-lens.png") });
    } else {
      record("1280x720 live sticky mounted", false, "no sticky wrapper");
    }
    await context.close();
  }

  {
    const { context, page } = await openPage(browser, {
      viewport: { width: 1024, height: 768 },
      reducedMotion: "no-preference",
    });
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    await page.waitForTimeout(1500);
    if (await scrollLensProgress(page, 0.15)) {
      await page.evaluate(() => window.scrollBy(0, 4));
      await page.waitForTimeout(350);
      await page.screenshot({ path: path.join(OUT, "desktop-1024-lens.png") });
    } else {
      record("1024x768 live sticky mounted", false, "no sticky wrapper");
    }
    await context.close();
  }

  {
    const { context, page } = await openPage(browser, {
      viewport: { width: 390, height: 844 },
      reducedMotion: "reduce",
      mobile: true,
    });
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    await page.getByRole("heading", { level: 1 }).waitFor();
    await page.evaluate(() => document.fonts?.ready);
    await page.screenshot({ path: path.join(OUT, "mobile-390-full.png"), fullPage: true });
    await page.screenshot({ path: path.join(OUT, "mobile-390-hero.png") });
    await page.locator("#lens").screenshot({ path: path.join(OUT, "mobile-390-lens-band.png") });
    await page
      .locator("#field-manual")
      .screenshot({ path: path.join(OUT, "mobile-390-field-manual-band.png") });
    await page
      .locator("#pricing")
      .screenshot({ path: path.join(OUT, "mobile-390-pricing-band.png") });
    await context.close();
  }

  // ---------------------------------------------------------------------------
  // 4. Qualifying desktop: live aperture, stage boundaries, pixels, single chunk
  // ---------------------------------------------------------------------------
  {
    const { context, page } = await openPage(browser, {
      viewport: { width: 1440, height: 900 },
      reducedMotion: "no-preference",
    });
    const sceneRequests = [];
    const consoleMessages = [];
    const pageErrors = [];
    page.on("request", (request) => {
      if (request.url().includes("apertureScene")) sceneRequests.push(request.url());
    });
    page.on("console", (message) => {
      consoleMessages.push({ type: message.type(), text: message.text() });
    });
    page.on("pageerror", (error) => pageErrors.push(error.message));

    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    await page.getByRole("heading", { level: 1 }).waitFor();
    await page.locator('[data-testid="aperture-live"] canvas').waitFor({ timeout: 15000 });
    record("desktop live canvas mounts", true, {
      canvases: await page.locator('[data-testid="aperture-live"] canvas').count(),
    });

    const geo = await lensGeometry(page);
    record("sticky lens wrapper present", Boolean(geo), geo);
    await scrollLensProgress(page, 0.08);
    await page.waitForTimeout(250);
    const pixels = await sampleCanvasPixels(page);
    record(
      "live canvas renders non-blank pixels",
      !pixels.error && pixels.nonBackgroundPct > 10 && pixels.distinctColors > 24,
      pixels
    );
    await page.screenshot({ path: path.join(OUT, "desktop-1440-lens-signal.png") });

    const samples = [0.05, 0.2, 0.3, 0.45, 0.55, 0.7, 0.8, 0.95];
    const stages = [];
    for (const progress of samples) {
      await scrollLensProgress(page, progress);
      stages.push({ progress, stage: await activeStage(page) });
    }
    const expected = [
      "01 Signal",
      "01 Signal",
      "02 Scan",
      "02 Scan",
      "03 Evidence",
      "03 Evidence",
      "04 Gate",
      "04 Gate",
    ];
    record(
      "stage changes only at act boundaries",
      JSON.stringify(stages.map((item) => item.stage)) === JSON.stringify(expected),
      stages
    );

    await scrollLensProgress(page, 0.6);
    await page.waitForTimeout(250);
    await page.screenshot({ path: path.join(OUT, "desktop-1440-lens-evidence.png") });
    await scrollLensProgress(page, 0.85);
    await page.waitForTimeout(250);
    await page.screenshot({ path: path.join(OUT, "desktop-1440-lens-gate.png") });
    await scrollLensProgress(page, 0.35);
    await page.waitForTimeout(250);
    await page.screenshot({ path: path.join(OUT, "desktop-1440-lens-scan.png") });

    // Stage button interaction
    await page.getByRole("button", { name: "04 Gate" }).click();
    await page.waitForTimeout(900);
    const afterClick = await activeStage(page);
    record("stage button selects its act", afterClick === "04 Gate", { afterClick });

    record(
      "aperture scene requested at most once",
      sceneRequests.length <= 1 && sceneRequests.length >= 1,
      {
        count: sceneRequests.length,
        urls: sceneRequests,
      }
    );
    const warnings = consoleMessages.filter((message) => message.type === "warning");
    const errors = consoleMessages.filter((message) => message.type === "error");
    record("desktop console clean", errors.length === 0 && warnings.length === 0, {
      warnings,
      errors,
      pageErrors,
    });
    await context.close();
  }

  // ---------------------------------------------------------------------------
  // 5. Fallback modes
  // ---------------------------------------------------------------------------
  const fallbackExpectations = async (name, options, extra = {}) => {
    const { context, page } = await openPage(browser, options);
    const sceneRequests = [];
    const warnings = [];
    const errors = [];
    const pageErrors = [];
    page.on("request", (request) => {
      if (request.url().includes("apertureScene")) sceneRequests.push(request.url());
    });
    page.on("console", (message) => {
      if (message.type() === "warning") warnings.push(message.text());
      if (message.type() === "error") errors.push(message.text());
    });
    page.on("pageerror", (error) => pageErrors.push(error.message));
    if (extra.route) await extra.route(page);
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    await page.getByRole("heading", { level: 1 }).waitFor();
    await page.waitForTimeout(extra.wait ?? 900);
    if (extra.afterGoto) await extra.afterGoto(page);
    const info = await page.evaluate(() => ({
      lensImgs: document.querySelectorAll("#lens img").length,
      lensButtons: document.querySelectorAll('#lens ol[aria-label="Aperture stages"] button')
        .length,
      canvases: document.querySelectorAll("#lens canvas").length,
      titles: [...document.querySelectorAll("#lens article h3")].map((el) => el.textContent.trim()),
      liveContainer: document.querySelectorAll('[data-testid="aperture-live"]').length,
    }));
    const titlesOk = [
      "Start with the source.",
      "Fourteen integrations. One schema.",
      "A finding keeps its receipt.",
      "Only changed code can block a merge.",
    ].every((title) => info.titles.includes(title));
    return {
      context,
      page,
      sceneRequests,
      warnings,
      errors,
      pageErrors,
      info,
      titlesOk,
      record,
      name,
    };
  };

  {
    // Reduced motion desktop
    const state = await fallbackExpectations("reduced motion", {
      viewport: { width: 1440, height: 900 },
      reducedMotion: "reduce",
    });
    record(
      "reduced motion: no scene request, 4 stills, no stage controls",
      state.sceneRequests.length === 0 &&
        state.info.lensImgs === 4 &&
        state.info.lensButtons === 0 &&
        state.info.canvases === 0 &&
        state.titlesOk,
      {
        info: state.info,
        sceneRequests: state.sceneRequests.length,
        warnings: state.warnings,
        errors: state.errors,
      }
    );
    await waitForImagesLoaded(state.page, "#lens img");
    const loaded = await state.page.evaluate(() =>
      [...document.querySelectorAll("#lens img")].every(
        (img) => img.complete && img.naturalWidth > 0
      )
    );
    record("reduced motion: all four stills load", loaded);
    await state.context.close();
  }

  {
    // Mobile
    const state = await fallbackExpectations("mobile", {
      viewport: { width: 390, height: 844 },
      reducedMotion: "no-preference",
      mobile: true,
    });
    record(
      "mobile: no scene request, 4 stills, no stage controls",
      state.sceneRequests.length === 0 &&
        state.info.lensImgs === 4 &&
        state.info.lensButtons === 0 &&
        state.info.canvases === 0 &&
        state.titlesOk,
      {
        info: state.info,
        sceneRequests: state.sceneRequests.length,
        warnings: state.warnings,
        errors: state.errors,
      }
    );
    await waitForImagesLoaded(state.page, "#lens img");
    const loaded = await state.page.evaluate(() =>
      [...document.querySelectorAll("#lens img")].every(
        (img) => img.complete && img.naturalWidth > 0
      )
    );
    record("mobile: all four stills load", loaded);
    await state.context.close();
  }

  {
    // WebGL 2 probe failure
    const state = await fallbackExpectations(
      "webgl probe failure",
      {
        viewport: { width: 1440, height: 900 },
        reducedMotion: "no-preference",
        initScript: () => {
          const original = HTMLCanvasElement.prototype.getContext;
          HTMLCanvasElement.prototype.getContext = function patched(type, ...args) {
            if (type === "webgl2" || type === "webgl" || type === "experimental-webgl") return null;
            return original.call(this, type, ...args);
          };
        },
      },
      { wait: 1400 }
    );
    record(
      "WebGL probe failure: 0 scene requests, 4 stills, no buttons",
      state.sceneRequests.length === 0 &&
        state.info.lensImgs === 4 &&
        state.info.lensButtons === 0 &&
        state.info.canvases === 0 &&
        state.titlesOk,
      {
        info: state.info,
        sceneRequests: state.sceneRequests.length,
        warnings: state.warnings,
        errors: state.errors,
      }
    );
    await waitForImagesLoaded(state.page, "#lens img");
    const loaded = await state.page.evaluate(() =>
      [...document.querySelectorAll("#lens img")].every(
        (img) => img.complete && img.naturalWidth > 0
      )
    );
    record("WebGL probe failure: stills load", loaded);
    await state.context.close();
  }

  {
    // Forced lazy import failure
    const state = await fallbackExpectations(
      "lazy import failure",
      {
        viewport: { width: 1440, height: 900 },
        reducedMotion: "no-preference",
      },
      {
        route: (page) => page.route("**/apertureScene*", (route) => route.abort()),
        wait: 2000,
      }
    );
    const appWarnings = state.warnings.filter((text) =>
      text.includes("ONYX aperture scene unavailable")
    );
    record(
      "lazy import failure: stills, four acts readable, one warning, no retry",
      state.sceneRequests.length === 1 &&
        appWarnings.length === 1 &&
        state.pageErrors.length === 0 &&
        state.info.canvases === 0 &&
        state.titlesOk &&
        state.info.lensButtons === 4,
      {
        sceneRequests: state.sceneRequests.length,
        appWarnings,
        warnings: state.warnings,
        errors: state.errors,
        pageErrors: state.pageErrors,
        info: state.info,
      }
    );
    const stillLoaded = await state.page.evaluate(() => {
      const img = document.querySelector("#lens img");
      return Boolean(img && img.complete && img.naturalWidth > 0);
    });
    // Stage buttons should still update the act and still, without new requests.
    await state.page.getByRole("button", { name: "03 Evidence" }).click();
    await state.page.waitForTimeout(500);
    const afterStage = await activeStage(state.page);
    record(
      "lazy import failure: stage controls update act and still",
      stillLoaded && afterStage === "03 Evidence" && state.sceneRequests.length === 1,
      { stillLoaded, afterStage, sceneRequests: state.sceneRequests.length }
    );
    await state.context.close();
  }

  {
    // WebGLRenderer construction failure (probe succeeds, renderer context fails)
    const state = await fallbackExpectations(
      "renderer construction failure",
      {
        viewport: { width: 1440, height: 900 },
        reducedMotion: "no-preference",
        initScript: () => {
          const original = HTMLCanvasElement.prototype.getContext;
          HTMLCanvasElement.prototype.getContext = function patched(type, ...args) {
            // Probes call getContext("webgl2") without attributes; WebGLRenderer
            // requests a context with attributes. Let probes pass so the chunk
            // loads, then fail renderer construction.
            if (type === "webgl2" && args.length > 0) return null;
            return original.call(this, type, ...args);
          };
        },
      },
      { wait: 2200 }
    );
    const appWarnings = state.warnings.filter((text) =>
      text.includes("ONYX aperture scene unavailable")
    );
    const stillLoaded = await state.page.evaluate(() => {
      const img = document.querySelector("#lens img");
      return Boolean(img && img.complete && img.naturalWidth > 0);
    });
    record(
      "renderer construction failure: still shown, one warning, no retry",
      state.sceneRequests.length === 1 &&
        appWarnings.length === 1 &&
        state.info.canvases === 0 &&
        stillLoaded &&
        state.pageErrors.length === 0,
      {
        sceneRequests: state.sceneRequests.length,
        appWarnings,
        warnings: state.warnings,
        errors: state.errors,
        pageErrors: state.pageErrors,
        info: state.info,
        stillLoaded,
      }
    );
    await state.context.close();
  }

  // ---------------------------------------------------------------------------
  // 5b. Normal-motion anchors on fresh load (deferred bands must not shift scroll)
  // ---------------------------------------------------------------------------
  {
    const { context } = await openPage(browser, {
      viewport: { width: 1440, height: 900 },
      reducedMotion: "no-preference",
    });
    const desktopResults = [];
    for (const [label, id] of [
      ["Field Manual", "field-manual"],
      ["Coverage", "coverage"],
    ]) {
      const page = await context.newPage();
      await installStatsRoute(page);
      await page.goto(BASE + "/", { waitUntil: "networkidle" });
      await page.getByRole("heading", { level: 1 }).waitFor();
      await page.locator("header nav").getByRole("link", { name: label, exact: true }).click();
      await waitForScrollSettle(page);
      desktopResults.push({ label, id, position: await anchorHeadingPosition(page, id) });
      await page.close();
    }
    const legacyPage = await context.newPage();
    await installStatsRoute(legacyPage);
    await legacyPage.goto(BASE + "/#scanners", { waitUntil: "networkidle" });
    await waitForScrollSettle(legacyPage);
    const legacy = {
      url: legacyPage.url(),
      position: await anchorHeadingPosition(legacyPage, "coverage"),
    };
    record(
      "normal-motion desktop anchors land headings clear of fixed header on fresh load",
      desktopResults.every(({ position }) => anchorClearOfHeader(position)) &&
        legacy.url.endsWith("#coverage") &&
        anchorClearOfHeader(legacy.position),
      { desktopResults, legacy }
    );
    await context.close();
  }

  {
    const { context } = await openPage(browser, {
      viewport: { width: 390, height: 844 },
      reducedMotion: "no-preference",
      mobile: true,
    });
    const mobileResults = [];
    for (const [label, id] of [
      ["Field Manual", "field-manual"],
      ["Coverage", "coverage"],
    ]) {
      const page = await context.newPage();
      await installStatsRoute(page);
      await page.goto(BASE + "/", { waitUntil: "networkidle" });
      await page.getByRole("heading", { level: 1 }).waitFor();
      await page.getByRole("button", { name: "Open navigation menu" }).click();
      await page
        .getByRole("group", { name: "Mobile navigation" })
        .getByRole("link", { name: label, exact: true })
        .click();
      await waitForScrollSettle(page);
      mobileResults.push({ label, id, position: await anchorHeadingPosition(page, id) });
      await page.close();
    }
    record(
      "normal-motion mobile anchors land headings clear of fixed header on fresh load",
      mobileResults.every(({ position }) => anchorClearOfHeader(position)),
      { mobileResults }
    );
    await context.close();
  }

  // ---------------------------------------------------------------------------
  // 6. Field Manual keyboard, copy, docs deep links, footer navigation, mobile nav
  // ---------------------------------------------------------------------------
  {
    const { context, page } = await openPage(browser, {
      viewport: { width: 1440, height: 900 },
      reducedMotion: "reduce",
      permissions: ["clipboard-read", "clipboard-write"],
    });
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    await page.locator("#field-manual").scrollIntoViewIfNeeded();

    const first = page.getByRole("tab", { name: "Before I push" });
    await first.focus();
    const initial = await page.evaluate(() => ({
      active: document.activeElement?.textContent.trim(),
      tabs: [...document.querySelectorAll('[role="tab"]')].map((tab) => ({
        label: tab.getAttribute("aria-label"),
        selected: tab.getAttribute("aria-selected"),
        tabIndex: tab.getAttribute("tabindex"),
      })),
    }));
    await page.keyboard.press("ArrowDown");
    const secondState = await page.evaluate(() => ({
      focused: document.activeElement?.getAttribute("aria-label"),
      selected: [...document.querySelectorAll('[role="tab"]')]
        .filter((tab) => tab.getAttribute("aria-selected") === "true")
        .map((tab) => tab.getAttribute("aria-label")),
      heading: document.querySelector('[role="tabpanel"] h3')?.textContent.trim(),
    }));
    await page.keyboard.press("End");
    const endState = await page.evaluate(() => ({
      focused: document.activeElement?.getAttribute("aria-label"),
      heading: document.querySelector('[role="tabpanel"] h3')?.textContent.trim(),
    }));
    await page.keyboard.press("Home");
    const homeState = await page.evaluate(() => ({
      focused: document.activeElement?.getAttribute("aria-label"),
      heading: document.querySelector('[role="tabpanel"] h3')?.textContent.trim(),
    }));
    await page.keyboard.press("ArrowUp");
    const wrapUpState = await page.evaluate(() => ({
      focused: document.activeElement?.getAttribute("aria-label"),
      heading: document.querySelector('[role="tabpanel"] h3')?.textContent.trim(),
    }));
    await page.keyboard.press("Escape");
    await page.keyboard.press("Tab");
    const tabOut = await page.evaluate(() => ({
      role: document.activeElement?.getAttribute("role"),
      label:
        document.activeElement?.getAttribute("aria-label") ||
        document.activeElement?.textContent.trim().slice(0, 60),
      tag: document.activeElement?.tagName,
    }));
    record(
      "Field Manual roving tabindex and keyboard traversal",
      initial.tabs[0].tabIndex === "0" &&
        initial.tabs.slice(1).every((tab) => tab.tabIndex === "-1") &&
        secondState.focused === "On every PR" &&
        secondState.heading === "Gate every pull request." &&
        endState.focused === "Self-host" &&
        homeState.focused === "Before I push" &&
        wrapUpState.focused === "Self-host" &&
        tabOut.role !== "tab",
      { initial, secondState, endState, homeState, wrapUpState, tabOut }
    );

    // Copy success
    await page.getByRole("tab", { name: "In my CI" }).click();
    const copyButton = page.getByRole("button", { name: "Copy Create gate run" });
    await copyButton.click();
    await page.getByRole("button", { name: "Copied Create gate run" }).waitFor({ timeout: 3000 });
    const clipboardText = await page.evaluate(() => navigator.clipboard.readText());
    const statusText = await page
      .locator('[role="tabpanel"] [role="status"]')
      .first()
      .textContent();
    record(
      "Field Manual copy succeeds and writes exact command",
      clipboardText.startsWith("curl -X POST") &&
        clipboardText.includes("/api/ci/gate") &&
        statusText.includes("Copied"),
      { clipboardText: clipboardText.slice(0, 90), statusText }
    );

    // Clipboard failure via browser permission denial
    const deniedContext = await browser.newContext({
      viewport: { width: 1440, height: 900 },
      reducedMotion: "reduce",
    });
    const deniedPage = await deniedContext.newPage();
    await installStatsRoute(deniedPage);
    const cdp = await deniedContext.newCDPSession(deniedPage);
    let denied = false;
    try {
      await cdp.send("Browser.setPermission", {
        permission: { name: "clipboard-write" },
        setting: "denied",
        origin: BASE,
      });
      denied = true;
    } catch (error) {
      record("clipboard permission denial configured", false, String(error));
    }
    await deniedPage.goto(BASE + "/", { waitUntil: "networkidle" });
    await deniedPage.locator("#field-manual").scrollIntoViewIfNeeded();
    const permissionState = await deniedPage.evaluate(async () => {
      try {
        return (await navigator.permissions.query({ name: "clipboard-write" })).state;
      } catch (error) {
        return String(error);
      }
    });
    await deniedPage.getByRole("button", { name: "Copy Working tree scan" }).click();
    await deniedPage.waitForTimeout(300);
    let failureVisible = await deniedPage
      .getByText("Copy failed — select the command to copy")
      .isVisible()
      .catch(() => false);
    let failureMethod = "Browser.setPermission denied";
    if (!failureVisible) {
      // Emulate permission denial in the clipboard API itself if Chromium allows writes anyway.
      await deniedPage.evaluate(() => {
        Object.defineProperty(navigator, "clipboard", {
          configurable: true,
          value: {
            writeText: () =>
              Promise.reject(new DOMException("Write permission denied.", "NotAllowedError")),
          },
        });
      });
      await deniedPage.getByRole("button", { name: "Copy Working tree scan" }).click();
      await deniedPage.waitForTimeout(300);
      failureVisible = await deniedPage
        .getByText("Copy failed — select the command to copy")
        .isVisible()
        .catch(() => false);
      failureMethod = "navigator.clipboard.writeText rejected with NotAllowedError";
    }
    record("Field Manual copy failure announces exact message", failureVisible, {
      permissionState,
      deniedViaCDP: denied,
      failureMethod,
    });
    await deniedContext.close();

    // Docs deep link via in-app Field Manual link
    await page.getByRole("tab", { name: "Before I push" }).click();
    await page.getByRole("link", { name: /Local scan reference/ }).click();
    await page.waitForURL("**/documentation#local-scan");
    await page.waitForTimeout(400);
    const docsState = await page.evaluate(() => ({
      h1: document.querySelector("h1")?.textContent.trim(),
      hash: location.hash,
      hasQuickStart: Boolean(document.getElementById("quick-start")),
      hasApi: Boolean(document.getElementById("ci-gate-api")),
      apiText: document.body.textContent.includes("/advanced-scanning/scan/comprehensive"),
      localScanInView: (() => {
        const el = document.getElementById("local-scan");
        if (!el) return false;
        const r = el.getBoundingClientRect();
        return r.top < window.innerHeight && r.bottom > 0;
      })(),
    }));
    record(
      "Field Manual docs link navigates and scrolls to #local-scan",
      docsState.h1 === "ONYX Documentation" &&
        docsState.hash === "#local-scan" &&
        docsState.hasQuickStart &&
        docsState.hasApi &&
        docsState.apiText &&
        docsState.localScanInView,
      docsState
    );

    // Cold deep link load
    await page.goto(BASE + "/documentation#local-scan", { waitUntil: "networkidle" });
    await page.waitForTimeout(400);
    const coldDocs = await page.evaluate(() => ({
      h1: document.querySelector("h1")?.textContent.trim(),
      localScanInView: (() => {
        const el = document.getElementById("local-scan");
        if (!el) return false;
        const r = el.getBoundingClientRect();
        return r.top < window.innerHeight && r.bottom > 0;
      })(),
      anchors: [
        "quick-start",
        "local-scan",
        "pre-push-hook",
        "pr-gate",
        "ci-gate-api",
        "local-fix",
        "mcp",
        "self-host",
      ].every((id) => Boolean(document.getElementById(id))),
    }));
    record(
      "cold /documentation#local-scan renders and scrolls",
      coldDocs.h1 === "ONYX Documentation" && coldDocs.localScanInView && coldDocs.anchors,
      coldDocs
    );

    // In-app navigation from docs home -> landing footer -> docs / field manual
    await page.locator("header").getByRole("link").first().click();
    await page.waitForURL(BASE + "/");
    await page.getByRole("heading", { level: 1 }).waitFor();
    await page.locator("footer").getByRole("link", { name: "Field Manual" }).click();
    await page.waitForURL("**/#field-manual");
    await page.waitForTimeout(350);
    const fieldManualInView = await isInViewport(page, "#field-manual");
    record("in-app footer Field Manual link scrolls to #field-manual", fieldManualInView, {
      url: page.url(),
      fieldManualInView,
    });
    await page.locator("footer").getByRole("link", { name: "Docs", exact: true }).click();
    await page.waitForURL("**/documentation");
    await page.getByRole("heading", { level: 1, name: "ONYX Documentation" }).waitFor();
    record("in-app footer Docs link navigates to documentation", true, { url: page.url() });

    await context.close();
  }

  // Mobile menu behavior
  {
    const { context, page } = await openPage(browser, {
      viewport: { width: 390, height: 844 },
      reducedMotion: "reduce",
      mobile: true,
    });
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    const trigger = page.getByRole("button", { name: "Open navigation menu" });
    await trigger.click();
    const panel = page.getByRole("group", { name: "Mobile navigation" });
    await panel.waitFor();
    const openState = await page.evaluate(() => ({
      expanded: document
        .querySelector('button[aria-controls="landing-mobile-menu"]')
        ?.getAttribute("aria-expanded"),
      links: [...document.querySelectorAll("#landing-mobile-menu a")].map((a) => ({
        text: a.textContent.trim(),
        href: a.getAttribute("href"),
      })),
    }));
    await page.screenshot({ path: path.join(OUT, "mobile-390-menu-open.png") });
    await page.keyboard.press("Escape");
    await page.waitForTimeout(150);
    const closedState = await page.evaluate(() => ({
      panel: Boolean(document.getElementById("landing-mobile-menu")),
      focused: document.activeElement?.getAttribute("aria-label"),
      expanded: document
        .querySelector('button[aria-controls="landing-mobile-menu"]')
        ?.getAttribute("aria-expanded"),
    }));
    record(
      "mobile menu opens, closes on Escape, restores trigger focus",
      openState.expanded === "true" &&
        openState.links.some(
          (link) => link.text === "Field Manual" && link.href === "#field-manual"
        ) &&
        openState.links.some((link) => link.text === "Docs" && link.href === "/documentation") &&
        !closedState.panel &&
        closedState.focused === "Open navigation menu" &&
        closedState.expanded === "false",
      { openState, closedState }
    );
    await trigger.click();
    await page
      .getByRole("group", { name: "Mobile navigation" })
      .getByRole("link", { name: "Coverage" })
      .click();
    await page.waitForTimeout(350);
    const coverageState = await page.evaluate(() => ({
      panel: Boolean(document.getElementById("landing-mobile-menu")),
      expanded: document
        .querySelector('button[aria-controls="landing-mobile-menu"]')
        ?.getAttribute("aria-expanded"),
    }));
    const coverageInView = await isInViewport(page, "#coverage");
    record(
      "mobile menu section link closes panel and scrolls",
      !coverageState.panel && coverageState.expanded === "false" && coverageInView,
      { coverageState, coverageInView }
    );
    await context.close();
  }

  // Skip link + accessibility smoke
  {
    const { context, page } = await openPage(browser, {
      viewport: { width: 1440, height: 900 },
      reducedMotion: "reduce",
    });
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    const skipBefore = await page.evaluate(() => {
      const link = document.querySelector(".skip-link");
      if (!link) return null;
      const rect = link.getBoundingClientRect();
      const style = getComputedStyle(link);
      return {
        top: Math.round(rect.top),
        bottom: Math.round(rect.bottom),
        transform: style.transform,
        focused: document.activeElement === link,
      };
    });
    record(
      "landing skip link hidden offscreen until focused",
      Boolean(skipBefore) && skipBefore.bottom <= 0 && !skipBefore.focused,
      skipBefore
    );
    await page.keyboard.press("Tab");
    const skipFocus = await page.evaluate(() => ({
      text: document.activeElement?.textContent.trim(),
      href: document.activeElement?.getAttribute("href"),
    }));
    await page.keyboard.press("Enter");
    await page.waitForTimeout(200);
    const afterSkip = await page.evaluate(() => ({
      hash: location.hash,
      activeId: document.activeElement?.id,
    }));
    record(
      "landing skip link is first tab stop and moves to main content",
      skipFocus.text === "Skip to content" &&
        skipFocus.href === "#main-content" &&
        afterSkip.hash === "#main-content" &&
        afterSkip.activeId === "main-content",
      { skipFocus, afterSkip }
    );

    const domA11y = await page.evaluate(() => {
      const sections = [...document.querySelectorAll("section")];
      const unnamedSections = sections
        .filter((section) => {
          const labelledby = section.getAttribute("aria-labelledby");
          const label = section.getAttribute("aria-label");
          if (label && label.trim()) return false;
          if (labelledby) {
            return !labelledby
              .split(/\s+/)
              .every((id) => (document.getElementById(id)?.textContent || "").trim().length > 0);
          }
          return true;
        })
        .map((section) => section.id || section.className);
      const h1s = [...document.querySelectorAll("h1")];
      const bodyText = document.body.innerText;
      const coverage = document.getElementById("coverage")?.innerText || "";
      const hasEmoji = /\p{Extended_Pictographic}/u.test(coverage);
      return {
        sectionCount: sections.length,
        unnamedSections,
        h1Count: h1s.length,
        h1Text: h1s[0]?.textContent.replace(/\s+/g, " ").trim(),
        hasEmojiInCoverage: hasEmoji,
        hasTrustedBy: /trusted by/i.test(bodyText),
      };
    });
    // Accessibility tree via CDP
    const cdp = await context.newCDPSession(page);
    await cdp.send("Accessibility.enable");
    const { nodes } = await cdp.send("Accessibility.getFullAXTree");
    const interactive = nodes.filter((node) =>
      ["button", "link", "tab"].includes(node.role?.value)
    );
    const unnamedInteractive = interactive
      .filter((node) => !(node.name?.value || "").trim())
      .map((node) => ({ role: node.role?.value, nodeId: node.nodeId }));
    const heading1Nodes = nodes.filter(
      (node) =>
        node.role?.value === "heading" &&
        node.properties?.some((p) => p.name === "level" && p.value?.value === 1)
    );
    fs.writeFileSync(
      path.join(OUT, "landing-aria-tree.json"),
      JSON.stringify(
        { interactiveCount: interactive.length, heading1Nodes: heading1Nodes.length },
        null,
        2
      )
    );
    record(
      "accessibility smoke: single H1, named sections, named controls, no coverage emoji",
      domA11y.sectionCount > 0 &&
        domA11y.unnamedSections.length === 0 &&
        domA11y.h1Count === 1 &&
        heading1Nodes.length === 1 &&
        unnamedInteractive.length === 0 &&
        !domA11y.hasEmojiInCoverage &&
        !domA11y.hasTrustedBy,
      { ...domA11y, interactiveCount: interactive.length, unnamedInteractive }
    );
    await context.close();
  }

  // Docs skip link check
  {
    const { context, page } = await openPage(browser, {
      viewport: { width: 1440, height: 900 },
      reducedMotion: "reduce",
    });
    await page.goto(BASE + "/documentation", { waitUntil: "networkidle" });
    await page.keyboard.press("Tab");
    const first = await page.evaluate(() => ({
      text: document.activeElement?.textContent.trim(),
      href: document.activeElement?.getAttribute("href"),
    }));
    await page.keyboard.press("Enter");
    await page.waitForTimeout(150);
    const after = await page.evaluate(() => ({
      hash: location.hash,
      activeId: document.activeElement?.id,
      docsH1: document.querySelector("h1")?.textContent.trim(),
    }));
    record(
      "docs skip link targets main content and docs content intact",
      first.text === "Skip to content" &&
        first.href === "#main-content" &&
        after.hash === "#main-content" &&
        after.activeId === "main-content" &&
        after.docsH1 === "ONYX Documentation",
      { first, after }
    );
    await context.close();
  }

  // ---------------------------------------------------------------------------
  // 7. Lab performance (desktop unthrottled; mobile Fast 3G + 4x CPU)
  // ---------------------------------------------------------------------------
  const perfInit = () => {
    window.__onyxPerf = { lcp: [], cls: 0, shifts: [], longTasks: [] };
    try {
      new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) {
          window.__onyxPerf.lcp.push({
            startTime: entry.startTime,
            size: entry.size,
            tag: entry.element?.tagName ?? null,
            url: entry.url ?? null,
          });
        }
      }).observe({ type: "largest-contentful-paint", buffered: true });
      new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) {
          if (!entry.hadRecentInput) {
            window.__onyxPerf.cls += entry.value;
            window.__onyxPerf.shifts.push({ value: entry.value, startTime: entry.startTime });
          }
        }
      }).observe({ type: "layout-shift", buffered: true });
      new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) {
          window.__onyxPerf.longTasks.push({
            startTime: entry.startTime,
            duration: entry.duration,
          });
        }
      }).observe({ type: "longtask", buffered: true });
    } catch (error) {
      window.__onyxPerf.error = String(error);
    }
  };

  const collectPerf = (page) =>
    page.evaluate(() => {
      const nav = performance.getEntriesByType("navigation")[0];
      const resources = performance.getEntriesByType("resource").map((entry) => ({
        name: entry.name.replace(location.origin, ""),
        initiatorType: entry.initiatorType,
        transferSize: entry.transferSize,
        encodedBodySize: entry.encodedBodySize,
        duration: Math.round(entry.duration),
      }));
      const navTransfer = nav?.transferSize ?? 0;
      const resourcesTransfer = resources.reduce((sum, item) => sum + (item.transferSize || 0), 0);
      return {
        lcp: window.__onyxPerf.lcp,
        finalLcpMs:
          window.__onyxPerf.lcp.length > 0
            ? Math.round(window.__onyxPerf.lcp[window.__onyxPerf.lcp.length - 1].startTime)
            : null,
        cls: Number(window.__onyxPerf.cls.toFixed(5)),
        shifts: window.__onyxPerf.shifts,
        longTasks: window.__onyxPerf.longTasks,
        nav: nav
          ? {
              domContentLoaded: Math.round(nav.domContentLoadedEventEnd),
              load: Math.round(nav.loadEventEnd),
              responseStart: Math.round(nav.responseStart),
              transferSize: nav.transferSize,
            }
          : null,
        totalTransferBytes: navTransfer + resourcesTransfer,
        resourceCount: resources.length,
        resources,
      };
    });

  {
    // Desktop performance
    const { context, page } = await openPage(browser, {
      viewport: { width: 1440, height: 900 },
      reducedMotion: "no-preference",
      initScript: perfInit,
    });
    await page.goto(BASE + "/", { waitUntil: "load" });
    await page.getByRole("heading", { level: 1 }).waitFor();
    await page.waitForTimeout(4500);

    // INP-style scripted interactions (click -> DOM update -> two rAFs)
    const interactionLatency = async (label, selector, condition) => {
      await page.evaluate(() => {
        window.__interactionStart = null;
        document.addEventListener(
          "click",
          () => {
            window.__interactionStart = performance.now();
          },
          { capture: true, once: true }
        );
      });
      await page.locator(selector).first().scrollIntoViewIfNeeded();
      await page.locator(selector).first().click();
      await page.waitForFunction(condition, null, { timeout: 3000 });
      const value = await page.evaluate(
        () =>
          new Promise((resolve) => {
            requestAnimationFrame(() =>
              requestAnimationFrame(() => {
                const start = window.__interactionStart ?? performance.now();
                resolve(Math.round(performance.now() - start));
              })
            );
          })
      );
      return { label, ms: value };
    };

    await page.locator("#field-manual").scrollIntoViewIfNeeded();
    const click1 = await interactionLatency(
      "Open CI intent tab",
      '[role="tab"][aria-label="In my CI"]',
      () => document.querySelector('[role="tabpanel"] h3')?.textContent.includes("Call the gate")
    );
    const click2 = await interactionLatency(
      "Open MCP intent tab",
      '[role="tab"][aria-label="With an AI agent"]',
      () => document.querySelector('[role="tabpanel"] h3')?.textContent.includes("evidence tools")
    );
    const desktopPerf = await collectPerf(page);
    fs.writeFileSync(path.join(OUT, "perf-desktop.json"), JSON.stringify(desktopPerf, null, 2));
    const interactions = [click1, click2];
    const maxInteraction = Math.max(...interactions.map((item) => item.ms ?? 0));
    record(
      "lab desktop: LCP <= 2000ms, CLS <= 0.05, interaction <= 200ms",
      desktopPerf.finalLcpMs !== null &&
        desktopPerf.finalLcpMs <= 2000 &&
        desktopPerf.cls <= 0.05 &&
        maxInteraction <= 200,
      {
        lcpMs: desktopPerf.finalLcpMs,
        lcpElement: desktopPerf.lcp[desktopPerf.lcp.length - 1],
        cls: desktopPerf.cls,
        longTasks: desktopPerf.longTasks,
        maxInteractionMs: maxInteraction,
        interactions,
        totalTransferBytes: desktopPerf.totalTransferBytes,
        resourceCount: desktopPerf.resourceCount,
        nav: desktopPerf.nav,
      }
    );
    await context.close();
  }

  {
    // Mobile performance (Fast 3G + 4x CPU)
    const { context, page } = await openPage(browser, {
      viewport: { width: 390, height: 844 },
      reducedMotion: "no-preference",
      mobile: true,
      initScript: perfInit,
    });
    const cdp = await context.newCDPSession(page);
    await cdp.send("Network.enable");
    await cdp.send("Network.emulateNetworkConditions", {
      offline: false,
      latency: 150,
      downloadThroughput: (1.6 * 1024 * 1024) / 8,
      uploadThroughput: (750 * 1024) / 8,
    });
    await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
    await page.goto(BASE + "/", { waitUntil: "load", timeout: 60000 });
    await page.getByRole("heading", { level: 1 }).waitFor({ timeout: 30000 });
    await page.waitForTimeout(3500);
    const mobilePerf = await collectPerf(page);
    fs.writeFileSync(path.join(OUT, "perf-mobile.json"), JSON.stringify(mobilePerf, null, 2));

    const mobileInteraction = await page.evaluate(
      () =>
        new Promise((resolve) => {
          const tab = [...document.querySelectorAll('[role="tab"]')].find(
            (el) => el.getAttribute("aria-label") === "In my CI"
          );
          if (!tab) {
            resolve({ error: "tab missing" });
            return;
          }
          tab.scrollIntoView({ block: "center", behavior: "instant" });
          requestAnimationFrame(() => {
            const start = performance.now();
            tab.click();
            const poll = () => {
              const heading = document.querySelector('[role="tabpanel"] h3')?.textContent || "";
              if (heading.includes("Call the gate")) {
                requestAnimationFrame(() =>
                  requestAnimationFrame(() =>
                    resolve({ ms: Math.round(performance.now() - start) })
                  )
                );
                return;
              }
              requestAnimationFrame(poll);
            };
            poll();
          });
        })
    );
    record(
      "lab mobile Fast 3G + 4x CPU: LCP <= 2500ms, CLS <= 0.05, interaction <= 200ms",
      mobilePerf.finalLcpMs !== null &&
        mobilePerf.finalLcpMs <= 2500 &&
        mobilePerf.cls <= 0.05 &&
        (mobileInteraction.ms ?? 9999) <= 200,
      {
        method:
          "CDP Network.emulateNetworkConditions 150ms RTT / 1.6Mbps down / 750kbps up + CPU 4x; 390x844 DPR2",
        lcpMs: mobilePerf.finalLcpMs,
        lcpElement: mobilePerf.lcp[mobilePerf.lcp.length - 1],
        cls: mobilePerf.cls,
        longTasks: mobilePerf.longTasks,
        interactionMs: mobileInteraction.ms,
        totalTransferBytes: mobilePerf.totalTransferBytes,
        resourceCount: mobilePerf.resourceCount,
        nav: mobilePerf.nav,
      }
    );
    await context.close();
  }
} finally {
  await browser.close();
}

fs.writeFileSync(path.join(OUT, "results.json"), JSON.stringify(results, null, 2));
const failures = results.filter((item) => !item.pass);
console.log(
  `\nSUMMARY ${results.length - failures.length}/${results.length} passed; failures: ${failures.length}`
);
for (const failure of failures)
  console.log(`FAILED: ${failure.name} :: ${JSON.stringify(failure.detail)}`);
console.log(`Artifacts: ${OUT}`);
process.exitCode = failures.length ? 1 : 0;
