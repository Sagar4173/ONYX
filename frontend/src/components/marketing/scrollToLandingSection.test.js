import { afterEach, describe, expect, it, vi } from "vitest";
import { scrollToLandingSection } from "./scrollToLandingSection";

afterEach(() => {
  document.documentElement.classList.remove("onyx-landing-revealed");
  document.body.innerHTML = "";
  delete window.matchMedia;
});

describe("scrollToLandingSection", () => {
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
