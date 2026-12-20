import { describe, it, expect } from "vitest";
import {
  BUILT_IN_CATEGORIES,
  categoryLabelForValue,
  getCategoryLabel,
  getCustomCategorySuggestions,
  validateCustomCategory,
} from "./projectCategory";

describe("projectCategory", () => {
  it("exposes the seven built-in categories with labels", () => {
    expect(BUILT_IN_CATEGORIES.map((c) => c.value)).toEqual([
      "web_application",
      "mobile_application",
      "api_service",
      "infrastructure",
      "microservice",
      "library",
      "other",
    ]);
    expect(BUILT_IN_CATEGORIES.find((c) => c.value === "library").label).toBe("Library/Package");
  });

  it("prefers custom_category only for the other category", () => {
    expect(getCategoryLabel({ category: "other", custom_category: "Internal Tools" })).toBe(
      "Internal Tools"
    );
    expect(getCategoryLabel({ category: "web_application", custom_category: "Ignored" })).toBe(
      "Web Application"
    );
  });

  it("falls back to built-in labels and humanized unknown values", () => {
    expect(getCategoryLabel({ category: "api_service" })).toBe("API Service");
    expect(getCategoryLabel({})).toBe("Other");
    expect(categoryLabelForValue("custom_kind")).toBe("Custom kind");
  });

  it("validates and normalizes custom categories", () => {
    expect(validateCustomCategory("  Internal   Tools  ")).toEqual({
      value: "Internal Tools",
      error: null,
    });
    expect(validateCustomCategory("   ").error).toBe("Enter a custom category (1-50 characters).");
    expect(validateCustomCategory("x".repeat(51)).error).toBe(
      "Custom category must be 1-50 characters without control characters."
    );
    expect(validateCustomCategory("bad\nname").error).toBe(
      "Custom category must be 1-50 characters without control characters."
    );
    expect(validateCustomCategory("a".repeat(50)).error).toBeNull();
  });

  it("deduplicates prior custom category suggestions case-insensitively", () => {
    const projects = [
      { custom_category: "Internal Tools" },
      { custom_category: "internal tools" },
      { custom_category: "  Payments  " },
      { custom_category: "" },
      { custom_category: "bad\u0007name" },
      { custom_category: null },
    ];
    expect(getCustomCategorySuggestions(projects)).toEqual(["Internal Tools", "Payments"]);
    expect(getCustomCategorySuggestions(null)).toEqual([]);
  });
});
