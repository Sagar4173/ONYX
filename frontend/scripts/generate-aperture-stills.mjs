import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { chromium } from "playwright";
import { createServer } from "vite";

const root = resolve(import.meta.dirname, "..");
const output = resolve(root, "src/assets/marketing/aperture");
const jobs = [
  ["hero-poster.webp", {}],
  [
    "signal.webp",
    {
      stageIndex: 0,
      stage: "signal",
      openness: 0.08,
      focus: 0,
      sweep: 0,
      ringTurns: 0,
      seal: 0,
      codeVisibility: 0,
      nodeIntensity: 0,
    },
  ],
  [
    "scan.webp",
    {
      stageIndex: 1,
      stage: "scan",
      openness: 0.65,
      focus: 0.5,
      sweep: 1,
      ringTurns: 0.25,
      seal: 0,
      codeVisibility: 0.7,
      nodeIntensity: 0.7,
    },
  ],
  ["evidence.webp", {}],
  [
    "gate.webp",
    {
      stageIndex: 3,
      stage: "gate",
      openness: 0.45,
      focus: 1,
      sweep: 1,
      ringTurns: 0.75,
      seal: 1,
      codeVisibility: 0.45,
      nodeIntensity: 0.45,
    },
  ],
];

mkdirSync(output, { recursive: true });
const server = await createServer({
  root,
  logLevel: "error",
  server: { port: 4317, strictPort: true },
});
await server.listen();
const browser = await chromium.launch({
  args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
});
try {
  const page = await browser.newPage({
    viewport: { width: 1200, height: 1200 },
    deviceScaleFactor: 1,
  });
  await page.goto("http://127.0.0.1:4317/scripts/aperture-generator.html", {
    waitUntil: "networkidle",
  });
  await page.waitForFunction(() => window.__apertureReady === true, null, { timeout: 30000 });
  for (const [file, state] of jobs) {
    const dataUrl = await page.evaluate((nextState) => window.__renderAperture(nextState), state);
    if (!dataUrl.startsWith("data:image/webp;base64,")) {
      throw new Error(`No WebP produced for ${file}`);
    }
    const buffer = Buffer.from(dataUrl.split(",")[1], "base64");
    const limit = file === "hero-poster.webp" ? 120 * 1024 : 110 * 1024;
    if (buffer.length > limit) {
      throw new Error(`${file} is ${buffer.length} bytes; budget is ${limit}`);
    }
    writeFileSync(resolve(output, file), buffer);
    console.log(`${file}: ${buffer.length} bytes`);
  }
} finally {
  await browser.close();
  await server.close();
}
