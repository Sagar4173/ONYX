import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const css = readFileSync(resolve(process.cwd(), "src/index.css"), "utf8");
const tokens = Object.fromEntries(
  [...css.matchAll(/--onyx-([a-z-]+):\s*([^;]+);/g)].map((match) => [match[1], match[2].trim()])
);

const channel = (value) => {
  const c = value / 255;
  return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
};
const luminance = (hex) => {
  const clean = hex.replace("#", "");
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
};
const contrast = (fg, bg) => {
  const a = luminance(tokens[fg]);
  const b = luminance(tokens[bg]);
  const light = Math.max(a, b);
  const dark = Math.min(a, b);
  return (light + 0.05) / (dark + 0.05);
};

describe("ONYX palette contrast", () => {
  it("defines the approved paper tokens", () => {
    expect(tokens.paper).toBe("#ece7dc");
    expect(tokens["paper-raised"]).toBe("#f4f0e7");
    expect(tokens.ink).toBe("#141413");
    expect(tokens["ink-muted"]).toBe("#55514a");
    expect(tokens["brass-ink"]).toBe("#6f5015");
    expect(tokens["paper-jade"]).toBe("#2f6b45");
    expect(tokens["paper-crimson"]).toBe("#9c3c34");
  });

  it.each([
    ["bone", "canvas"],
    ["fog", "canvas"],
    ["bone", "surface"],
    ["fog", "surface"],
    ["brass", "canvas"],
    ["brass", "surface"],
    ["ink", "paper"],
    ["ink-muted", "paper"],
    ["ink", "paper-raised"],
    ["ink-muted", "paper-raised"],
    ["brass-ink", "paper"],
    ["paper-jade", "paper"],
    ["paper-crimson", "paper"],
  ])("keeps %s on %s at 4.5:1 or better", (fg, bg) => {
    expect(contrast(fg, bg)).toBeGreaterThanOrEqual(4.5);
  });

  it("restricts mute to large text/marks: at least 3:1 and below body contrast", () => {
    expect(contrast("mute", "canvas")).toBeGreaterThanOrEqual(3);
    expect(contrast("mute", "canvas")).toBeLessThan(4.5);
  });
});
