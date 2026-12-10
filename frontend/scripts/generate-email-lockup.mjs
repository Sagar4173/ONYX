/**
 * Rasterise the ONYX lockup for email headers.
 *
 * Email clients strip webfonts and inline SVG, so the header needs a single
 * PNG that already contains the faceted ring, the Instrument Serif wordmark,
 * and the mono tagline. The artwork is the canonical outlined lockup
 * (public/onyx-logo.svg) — the same vector the brand uses everywhere — with the
 * tagline set in the brand mono face at the OnyxLockup spacing.
 *
 * Usage: npm run brand:email-lockup
 * Output: public/email-lockup.png (591x180, displayed at 197x60)
 */
import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const read = (relative) => fs.readFile(path.join(root, relative));

const FONT_SIZE = 54;
const WIDTH = 197;
const HEIGHT = 60;
const PANEL = "#0e1011";
const FAINT = "#8b877c";

// onyx-logo.svg: viewBox 163.96 x 56, ring 52 units tall. Setting the image
// height so the ring lands on the 0.72em cap height keeps the lockup aligned
// with OnyxLockup at any size.
const LOGO_VIEWBOX = { width: 163.96, height: 56 };
const RING_UNITS = 52;
const LOGO_HEIGHT = ((FONT_SIZE * 0.72) / RING_UNITS) * LOGO_VIEWBOX.height;
const LOGO_WIDTH = (LOGO_HEIGHT * LOGO_VIEWBOX.width) / LOGO_VIEWBOX.height;
const taglineSize = Math.max(7, FONT_SIZE * 0.125);
const taglineGap = Math.max(6, FONT_SIZE * 0.14);

const [svg, mono] = await Promise.all([
  read("public/onyx-logo.svg"),
  read(
    "node_modules/@fontsource-variable/jetbrains-mono/files/jetbrains-mono-latin-wght-normal.woff2"
  ),
]);

const html = `<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  @font-face {
    font-family: "JetBrains Mono";
    font-style: normal;
    font-weight: 400 800;
    src: url("data:font/woff2;base64,${mono.toString("base64")}") format("woff2");
  }
  html, body { margin: 0; padding: 0; }
  body { background: ${PANEL}; }
  #lockup-frame {
    width: ${WIDTH}px;
    height: ${HEIGHT}px;
    background: ${PANEL};
    display: flex;
    align-items: center;
    overflow: hidden;
  }
  #lockup {
    display: inline-flex;
    flex-direction: column;
    align-items: flex-start;
  }
  #logo {
    display: block;
    width: ${LOGO_WIDTH.toFixed(3)}px;
    height: ${LOGO_HEIGHT.toFixed(3)}px;
  }
  #tagline {
    font-family: "JetBrains Mono", "Courier New", monospace;
    font-size: ${taglineSize}px;
    line-height: 1.4;
    letter-spacing: 0.27em;
    text-transform: uppercase;
    color: ${FAINT};
    margin-top: ${(taglineGap - 3).toFixed(2)}px;
    white-space: nowrap;
  }
</style>
</head>
<body>
  <div id="lockup-frame">
    <div id="lockup" role="img" aria-label="ONYX — Security Intelligence Platform">
      <img id="logo" alt="" src="data:image/svg+xml;base64,${svg.toString("base64")}" />
      <span id="tagline">Security Intelligence Platform</span>
    </div>
  </div>
</body>
</html>`;

const browser = await chromium.launch();
try {
  const page = await browser.newPage({
    viewport: { width: 400, height: 200 },
    deviceScaleFactor: 3,
  });
  await page.setContent(html, { waitUntil: "load" });
  await page.evaluate(() => document.fonts.ready);
  await page.locator("#lockup-frame").screenshot({
    path: path.join(root, "public/email-lockup.png"),
    type: "png",
  });
  console.log(
    `wrote public/email-lockup.png (${WIDTH * 3}x${HEIGHT * 3}, lockup ${LOGO_WIDTH.toFixed(1)}x${LOGO_HEIGHT.toFixed(1)})`
  );
} finally {
  await browser.close();
}
