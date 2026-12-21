import { describe, expect, it } from "vitest";
import { complianceFrameworks, pricingPlans, scanners } from "./landingPageData";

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

const EMOJI = /\p{Extended_Pictographic}/u;

describe("landing page scanner inventory", () => {
  it("lists every scanner the backend orchestrator runs", () => {
    expect(scanners.map((scanner) => scanner.name)).toEqual(BACKEND_SCANNERS);
  });

  it("uses unique scanner names and known categories", () => {
    const names = scanners.map((scanner) => scanner.name);
    expect(new Set(names).size).toBe(names.length);
    expect(new Set(scanners.map((scanner) => scanner.category))).toEqual(
      new Set(["SAST", "Secrets", "SCA", "DAST", "Container", "IaC"])
    );
  });

  it("removes emoji icon metadata and keeps factual descriptions", () => {
    expect(scanners.every((scanner) => !("icon" in scanner))).toBe(true);
    expect(scanners.every((scanner) => scanner.description && scanner.what)).toBe(true);
    expect(JSON.stringify(scanners)).not.toMatch(EMOJI);
  });
});

describe("landing page public data", () => {
  it("offers honest free pricing tiers with no paid plans or trials", () => {
    expect(pricingPlans.map((plan) => plan.name)).toEqual(["Hosted", "Self-hosted", "Source"]);
    expect(pricingPlans.every((plan) => plan.price === "$0")).toBe(true);
    expect(pricingPlans.every((plan) => plan.action && plan.features.length > 0)).toBe(true);
    expect(JSON.stringify(pricingPlans)).not.toMatch(
      /\$29|Start Free Trial|Contact Sales|SLA guarantee/i
    );
  });

  it("lists the ten mapped frameworks without emoji metadata", () => {
    expect(complianceFrameworks.map((framework) => framework.name)).toEqual([
      "OWASP Top 10",
      "SOC 2",
      "PCI-DSS",
      "HIPAA",
      "GDPR",
      "ISO 27001",
      "NIST CSF",
      "NIST",
      "SOX",
      "CIS",
    ]);
    expect(complianceFrameworks.every((framework) => !("icon" in framework))).toBe(true);
  });
});
