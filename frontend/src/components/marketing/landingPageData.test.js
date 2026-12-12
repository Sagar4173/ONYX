import { describe, expect, it } from "vitest";
import { features, scanners } from "./landingPageData";

const BACKEND_SCANNERS = [
  "Semgrep",
  "Bandit",
  "CodeQL",
  "AI App Security",
  "GitLeaks",
  "Detect Secrets",
  "SOPS",
  "Safety",
  "Dependency Governance",
  "Trivy",
  "OWASP ZAP",
  "Nuclei",
  "Checkov",
  "Lynis",
];

describe("landing page scanner inventory", () => {
  it("lists every scanner the backend orchestrator runs", () => {
    expect(scanners.map((scanner) => scanner.name)).toEqual(BACKEND_SCANNERS);
  });

  it("keeps the scanner statistic in sync with the inventory", () => {
    expect(features[1].stats).toBe(String(scanners.length));
  });

  it("uses unique scanner names and known categories", () => {
    const names = scanners.map((scanner) => scanner.name);
    expect(new Set(names).size).toBe(names.length);
    expect(new Set(scanners.map((scanner) => scanner.category))).toEqual(
      new Set(["SAST", "Secrets", "SCA", "DAST", "Container", "IaC"])
    );
  });
});
