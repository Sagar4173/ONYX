import { describe, expect, it } from "vitest";
import {
  LEGACY_HASH_MAP,
  aggregateFields,
  apertureActs,
  frameworkDisclaimer,
  heroFacts,
  honestLimits,
  mapLegacyHash,
  productPlates,
  scannerCategories,
} from "./landingContent";

describe("landing content", () => {
  it("maps only the approved legacy hashes", () => {
    expect(LEGACY_HASH_MAP).toEqual({
      features: "product",
      scanners: "coverage",
      integrations: "product",
      "why-onyx": "coverage",
      contact: "start",
    });
    expect(mapLegacyHash("#features")).toBe("product");
    expect(mapLegacyHash("#contact")).toBe("start");
    expect(mapLegacyHash("#pricing")).toBeNull();
    expect(mapLegacyHash("#unknown")).toBeNull();
  });

  it("defines four aperture acts with the approved stages and plates", () => {
    expect(apertureActs.map((act) => act.stage)).toEqual(["SIGNAL", "SCAN", "EVIDENCE", "GATE"]);
    expect(apertureActs.map((act) => act.plate)).toEqual(["source", "scan", "evidence", "gate"]);
    expect(apertureActs.map((act) => act.title)).toEqual([
      "Start with the source.",
      "Fourteen integrations. One schema.",
      "A finding keeps its receipt.",
      "Only changed code can block a merge.",
    ]);
    expect(apertureActs.every((act) => act.copy.split(". ").length >= 2)).toBe(true);
  });

  it("keeps product proof, limits, and aggregate fields honest and complete", () => {
    expect(productPlates).toHaveLength(4);
    expect(productPlates.map((plate) => plate.id)).toEqual([
      "source-first",
      "evidence-attached",
      "gate-workflow",
      "safe-defaults",
    ]);
    expect(honestLimits).toHaveLength(4);
    expect(honestLimits.join(" ")).toMatch(/skipped/i);
    expect(honestLimits.join(" ")).toMatch(/deterministic risk\/security scores/i);
    expect(aggregateFields.map((field) => field.key)).toEqual([
      "total_scans",
      "total_vulnerabilities",
      "total_users",
      "uptime_percentage",
    ]);
    expect(frameworkDisclaimer).toBe(
      "Mapped controls support your own review and reporting. They are not a certification, audit opinion, or compliance guarantee."
    );
    expect(heroFacts).toHaveLength(4);
    expect(scannerCategories).toEqual(["SAST", "Secrets", "SCA", "Container", "DAST", "IaC"]);
  });
});
