import { describe, expect, it } from "vitest";

import {
  eventLabel,
  formatDetectionStatus,
  formatEventTime,
  nextResponseStatuses,
  requiresNote,
  responseStatusMeta,
} from "./secretResponseHelpers";

describe("secret response helpers", () => {
  it("maps every response state to display metadata", () => {
    expect(responseStatusMeta("needs_review").label).toBe("Needs review");
    expect(responseStatusMeta("rotated").label).toBe("Rotated / revoked");
    expect(responseStatusMeta("unknown").label).toBe("Needs review");
  });

  it("enforces the transition matrix", () => {
    expect(nextResponseStatuses("needs_review")).toEqual([
      "confirmed",
      "false_positive",
      "accepted_risk",
    ]);
    expect(nextResponseStatuses("confirmed")).toContain("rotated");
    expect(nextResponseStatuses("rotated")).toEqual(["needs_review"]);
    expect(nextResponseStatuses("false_positive")).toEqual(["needs_review"]);
    expect(nextResponseStatuses("accepted_risk")).toEqual(["needs_review"]);
  });

  it("requires evidence notes for resolved decisions", () => {
    expect(requiresNote("rotated")).toBe(true);
    expect(requiresNote("false_positive")).toBe(true);
    expect(requiresNote("accepted_risk")).toBe(true);
    expect(requiresNote("confirmed")).toBe(false);
    expect(requiresNote("needs_review")).toBe(false);
  });

  it("formats detection states and timeline events", () => {
    expect(formatDetectionStatus("active")).toBe("Active");
    expect(formatDetectionStatus("resolved")).toBe("Resolved");
    expect(formatDetectionStatus("dismissed")).toBe("Dismissed");
    expect(eventLabel("detected_again")).toBe("Detected again");
    expect(eventLabel("evidence_added")).toBe("Evidence added");
    expect(eventLabel("unknown_action")).toBe("unknown_action");
  });

  it("formats timeline timestamps defensively", () => {
    expect(formatEventTime(null)).toBe("—");
    expect(formatEventTime("not-a-date")).toBe("—");
    expect(formatEventTime("2026-12-15T10:00:00Z")).not.toBe("—");
  });
});
