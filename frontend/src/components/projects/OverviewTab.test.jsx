import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import OverviewTab from "./OverviewTab";

const PROJECT = {
  id: "p1",
  name: "Payments",
  status: "active",
  priority: "high",
  category: "other",
  custom_category: "Payments Core",
  created_at: "2026-10-01T00:00:00Z",
  repository: { url: "https://github.com/acme/payments", branch: "main" },
  stats: {
    sast_coverage: 0,
    secrets_coverage: 0,
    deps_coverage: 0,
    container_coverage: 0,
    iac_coverage: 0,
    dast_coverage: 0,
  },
};

describe("OverviewTab attack surface radar", () => {
  it("plots real per-stage coverage from stats", () => {
    render(
      <MemoryRouter>
        <OverviewTab
          project={PROJECT}
          stats={{
            ...PROJECT.stats,
            sast_coverage: 100,
            secrets_coverage: 50,
            deps_coverage: 75,
          }}
          vulnCounts={{ critical: 0, high: 0, medium: 0, low: 0 }}
        />
      </MemoryRouter>
    );

    expect(screen.getByText("latest scan coverage")).toBeInTheDocument();
    expect(screen.getByText("100%")).toBeInTheDocument();
    expect(screen.getByText("75%")).toBeInTheDocument();
    expect(screen.getByText("50%")).toBeInTheDocument();
    expect(screen.getAllByText("0%").length).toBeGreaterThanOrEqual(1);
  });
});
