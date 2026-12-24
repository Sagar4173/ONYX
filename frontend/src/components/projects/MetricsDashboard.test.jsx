import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";

vi.mock("./MetricCard", () => ({
  default: ({ label, value }) => (
    <div>
      {label}:{String(value)}
    </div>
  ),
}));

import MetricsDashboard from "./MetricsDashboard";

describe("MetricsDashboard", () => {
  it("does not add an optimistic extra scan or fake a zero score", () => {
    render(
      <MetricsDashboard
        stats={{ total_scans: 3 }}
        totalVulns={4}
        securityScore={null}
        scanCompleted
        lastScanDate={null}
      />
    );

    expect(screen.getByText("Total Scans:3")).toBeInTheDocument();
    expect(screen.getByText("Security Score:—")).toBeInTheDocument();
    expect(screen.getByText("Last Scan:Just now")).toBeInTheDocument();
  });

  it("renders the real security score when one exists", () => {
    render(
      <MetricsDashboard
        stats={{ total_scans: 2 }}
        totalVulns={0}
        securityScore={82}
        scanCompleted={false}
        lastScanDate={null}
      />
    );
    expect(screen.getByText("Security Score:82")).toBeInTheDocument();
  });
});
