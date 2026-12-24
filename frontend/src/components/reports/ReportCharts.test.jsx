import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { ReportCharts } from "./ReportCharts";

vi.mock("framer-motion", () => ({
  motion: {
    div: ({ children, ...props }) => <div {...props}>{children}</div>,
  },
}));

describe("ReportCharts total findings", () => {
  it("falls back to the report summary when the top-level total is absent", () => {
    render(
      <ReportCharts
        report={{
          summary: {
            total_findings: 42,
            findings_by_severity: { high: 5, medium: 37 },
          },
        }}
      />
    );

    expect(screen.getByText("Total findings")).toBeInTheDocument();
    expect(screen.getByText("42")).toBeInTheDocument();
    expect(screen.getByText("5")).toBeInTheDocument();
    expect(screen.getByText("37")).toBeInTheDocument();
  });

  it("prefers the top-level total when present", () => {
    render(
      <ReportCharts
        report={{
          total_findings: 42,
          findings_by_severity: { high: 5, medium: 37 },
          summary: { total_findings: 0, findings_by_severity: {} },
        }}
      />
    );
    expect(screen.getByText("42")).toBeInTheDocument();
  });
});
