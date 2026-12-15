import { describe, expect, it } from "vitest";
import {
  normalizeProjectScanners,
  normalizeScheduleScanTypes,
  PROJECT_DEFAULT_SCANNERS,
  SCHEDULE_DEFAULT_SCAN_TYPES,
} from "./scanTypes";

describe("normalizeProjectScanners", () => {
  it("canonicalizes supported aliases instead of dropping them", () => {
    expect(normalizeProjectScanners(["sca", "secret", "code_quality"])).toEqual([
      "sast",
      "secrets",
      "dependency",
    ]);
  });

  it("expands comprehensive to every project stage", () => {
    expect(normalizeProjectScanners(["comprehensive"])).toEqual(["sast", "secrets", "dependency"]);
  });

  it("falls back to the default stages when no supported scanner remains", () => {
    expect(normalizeProjectScanners(["container", "iac"])).toEqual(PROJECT_DEFAULT_SCANNERS);
  });

  it("keeps supported scanners when unsupported ones are mixed in", () => {
    expect(normalizeProjectScanners(["dependency", "dast"])).toEqual(["dependency"]);
  });
});

describe("normalizeScheduleScanTypes", () => {
  it("canonicalizes dependency aliases to sca", () => {
    expect(normalizeScheduleScanTypes(["dependencies", "secret"])).toEqual(["sca", "secrets"]);
  });

  it("keeps comprehensive as a schedule category", () => {
    expect(normalizeScheduleScanTypes(["comprehensive"])).toEqual(["comprehensive"]);
  });

  it("falls back to the default schedule categories", () => {
    expect(normalizeScheduleScanTypes(["container"])).toEqual(SCHEDULE_DEFAULT_SCAN_TYPES);
  });
});
