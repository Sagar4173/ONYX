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

  it("treats formerly unavailable scanners as selectable canonical integrations", () => {
    expect(normalizeProjectScanners(["zap", "lynis", "unknown"])).toEqual(["zap", "lynis"]);
  });

  it("keeps supported scanners when unsupported ones are mixed in", () => {
    expect(normalizeProjectScanners(["dependency", "dast"])).toEqual(["safety"]);
  });

  it("offers all 14 scanner integrations with prerequisite metadata", async () => {
    const { PROJECT_AVAILABLE_SCANNERS, PROJECT_SCANNER_OPTIONS } = await import("./scanTypes");
    expect(PROJECT_AVAILABLE_SCANNERS).toHaveLength(14);
    expect(PROJECT_SCANNER_OPTIONS.every((scanner) => scanner.available)).toBe(true);
    const byValue = Object.fromEntries(
      PROJECT_SCANNER_OPTIONS.map((scanner) => [scanner.value, scanner])
    );
    expect(byValue.nuclei.requires).toBe("dast");
    expect(byValue.zap.requires).toBe("dast");
    expect(byValue.lynis.requires).toBe("host_audit");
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
