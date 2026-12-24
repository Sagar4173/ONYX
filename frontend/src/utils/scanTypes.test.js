import { describe, expect, it } from "vitest";
import {
  normalizeProjectScanners,
  normalizeScheduleScanTypes,
  PROJECT_DEFAULT_SCANNERS,
  SCHEDULE_DEFAULT_SCAN_TYPES,
} from "./scanTypes";

const CORE = ["bandit", "ai-app", "detect-secrets", "safety"];

describe("normalizeProjectScanners", () => {
  it("expands legacy category selections to their core scanner integrations", () => {
    expect(normalizeProjectScanners(["sast", "secrets", "dependency"])).toEqual(CORE);
    expect(normalizeProjectScanners(["sca", "secret", "code_quality"])).toEqual(CORE);
  });

  it("preserves canonical scanner selections including extra integrations", () => {
    expect(normalizeProjectScanners(["trivy", "checkov", "gitleaks", "sops"])).toEqual([
      "gitleaks",
      "sops",
      "trivy",
      "checkov",
    ]);
    expect(PROJECT_DEFAULT_SCANNERS).toEqual(CORE);
  });

  it("expands comprehensive to the default project core", () => {
    expect(normalizeProjectScanners(["comprehensive"])).toEqual(CORE);
  });

  it("falls back to defaults when only unavailable or unknown scanners are selected", () => {
    expect(normalizeProjectScanners(["zap", "lynis", "unknown"])).toEqual(CORE);
  });

  it("keeps supported scanners when unsupported ones are mixed in", () => {
    expect(normalizeProjectScanners(["dependency", "dast"])).toEqual(["safety"]);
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
