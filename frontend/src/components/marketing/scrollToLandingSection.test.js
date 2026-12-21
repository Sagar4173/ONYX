import { afterEach, describe, expect, it, vi } from "vitest";
import { scrollToLandingSection } from "./scrollToLandingSection";

afterEach(() => {
  document.documentElement.classList.remove("onyx-landing-revealed");
  document.body.innerHTML = "";
  delete window.matchMedia;
});

describe("scrollToLandingSection", () => {
  it("waits for fonts and only scrolls the latest connected target", async () => {
    let finishFonts;
    const ready = new Promise((resolve) => {
      finishFonts = resolve;
    });
    const original = Object.getOwnPropertyDescriptor(document, "fonts");
    Object.defineProperty(document, "fonts", {
      configurable: true,
      value: { status: "loading", ready },
    });
    try {
      document.body.innerHTML =
        '<section id="field-manual"></section><section id="coverage"></section>';
      const first = document.getElementById("field-manual");
      const latest = document.getElementById("coverage");
      first.scrollIntoView = vi.fn();
      latest.scrollIntoView = vi.fn();
      scrollToLandingSection("field-manual");
      scrollToLandingSection("coverage");
      expect(latest.scrollIntoView).not.toHaveBeenCalled();
      finishFonts();
      await ready;
      expect(first.scrollIntoView).not.toHaveBeenCalled();
      expect(latest.scrollIntoView).toHaveBeenCalledTimes(1);
    } finally {
      if (original) Object.defineProperty(document, "fonts", original);
      else delete document.fonts;
    }
  });

  it("reveals deferred bands before smooth-scrolling to the target", () => {
    document.body.innerHTML = '<section id="coverage"></section>';
    const target = document.getElementById("coverage");
    target.scrollIntoView = vi.fn();

    expect(scrollToLandingSection("coverage")).toBe(true);
    expect(document.documentElement.classList.contains("onyx-landing-revealed")).toBe(true);
    expect(target.scrollIntoView).toHaveBeenCalledWith({ behavior: "smooth", block: "start" });
  });

  it("uses instant scrolling for reduced motion and skips missing targets", () => {
    window.matchMedia = vi.fn((query) => ({
      matches: query.includes("prefers-reduced-motion"),
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }));
    document.body.innerHTML = '<section id="field-manual"></section>';
    const target = document.getElementById("field-manual");
    target.scrollIntoView = vi.fn();

    expect(scrollToLandingSection("field-manual")).toBe(true);
    expect(target.scrollIntoView).toHaveBeenCalledWith({ behavior: "auto", block: "start" });
    expect(scrollToLandingSection("missing")).toBe(false);
  });
});
