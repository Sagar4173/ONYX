import { describe, expect, it } from "vitest";
import {
  complianceFrameworks,
  features,
  platformHighlights,
  pricingPlans,
  scanners,
  securityMetrics,
} from "./landingPageData";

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

describe("landing page public data", () => {
  it("offers honest free pricing tiers with no paid plans or trials", () => {
    expect(pricingPlans.map((plan) => plan.name)).toEqual(["Hosted", "Self-hosted", "Source"]);
    expect(pricingPlans.every((plan) => plan.price === "$0")).toBe(true);
    expect(pricingPlans.every((plan) => plan.action && plan.features.length > 0)).toBe(true);
    expect(JSON.stringify(pricingPlans)).not.toMatch(
      /\$29|Start Free Trial|Contact Sales|SLA guarantee/i
    );
  });

  it("aligns security metric keys with the public stats API fields", () => {
    expect(securityMetrics.map((metric) => metric.key)).toEqual([
      "scans",
      "vulnerabilities",
      "users",
      "uptime",
    ]);
  });

  it("lists the mapped frameworks and platform highlights rendered on the landing page", () => {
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
    expect(platformHighlights).toHaveLength(3);
  });
});
