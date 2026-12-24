import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import ScanPipeline from "./ScanPipeline";

const runningScan = {
  scan_id: "scan-1",
  status: "running",
  progress: 62,
  current_scanner: "Running semgrep",
  scan_types: ["bandit", "semgrep", "trivy"],
  scan_state: {
    phase: "scanning",
    progress: 62,
    message: "bandit completed: 2 finding(s)",
    current_scanner: "Running semgrep",
    scanners: [
      {
        name: "bandit",
        state: "completed",
        findings: 2,
        message: "bandit completed: 2 finding(s)",
      },
      { name: "semgrep", state: "running", message: "Running semgrep..." },
      {
        name: "trivy",
        state: "skipped",
        message: "not installed or not available on PATH",
      },
    ],
  },
};

describe("ScanPipeline", () => {
  it("renders explicit scanner states, counts, and the active scanner", () => {
    render(
      <ScanPipeline activeScan={runningScan} scanProgress={62} projectName="Payments Service" />
    );

    expect(screen.getByText("62%")).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "62");
    expect(screen.getByText("1 complete")).toBeInTheDocument();
    expect(screen.getByText(/1 running/)).toBeInTheDocument();
    expect(screen.getByText(/1 skipped/)).toBeInTheDocument();
    expect(screen.getByText("bandit")).toBeInTheDocument();
    expect(screen.getByText("Completed · 2")).toBeInTheDocument();
    expect(screen.getByText("semgrep")).toBeInTheDocument();
    expect(screen.getByText("trivy")).toBeInTheDocument();
    expect(screen.getByText("not installed or not available on PATH")).toBeInTheDocument();
    expect(screen.getByText("Running semgrep")).toBeInTheDocument();
    expect(screen.getByLabelText("Scan: active")).toBeInTheDocument();
    expect(screen.getByLabelText("Initialize: complete")).toBeInTheDocument();
    expect(screen.getByLabelText("Clone: complete")).toBeInTheDocument();
  });

  it("uses the highest observed progress so updates never look backward", () => {
    render(
      <ScanPipeline
        activeScan={{
          ...runningScan,
          progress: 45,
          scan_state: { ...runningScan.scan_state, progress: 40 },
        }}
        scanProgress={62}
      />
    );

    expect(screen.getByText("62%")).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "62");
  });

  it("shows a partial completion summary with failed scanner details", () => {
    render(
      <ScanPipeline
        activeScan={{
          scan_id: "scan-2",
          status: "partial",
          progress: 100,
          scan_state: {
            phase: "partial",
            progress: 100,
            message: "Scan partially completed for Payments Service",
            scanners: [
              { name: "bandit", state: "completed", findings: 1 },
              {
                name: "semgrep",
                state: "failed",
                error: "semgrep crashed",
                message: "semgrep failed: semgrep crashed",
              },
            ],
          },
        }}
        projectName="Payments Service"
      />
    );

    expect(screen.getByText("100%")).toBeInTheDocument();
    expect(screen.getByText("Partial scan")).toBeInTheDocument();
    expect(screen.getByText("Scan partially completed for Payments Service")).toBeInTheDocument();
    expect(screen.getByText("semgrep crashed")).toBeInTheDocument();
    expect(screen.getByLabelText("Scan: partial")).toBeInTheDocument();
    expect(screen.getByLabelText("Report: complete")).toBeInTheDocument();
  });

  it("labels legacy cancelled scans and preserves the last progress", () => {
    render(
      <ScanPipeline
        activeScan={{
          scan_id: "scan-3",
          status: "failed",
          is_cancelled: true,
          error_message: "Scan cancelled by user",
          progress: 45,
        }}
      />
    );

    expect(screen.getAllByText("Cancelled").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("Scan cancelled by user")).toBeInTheDocument();
    expect(screen.getByText("45%")).toBeInTheDocument();
    expect(screen.getByLabelText("Scan: cancelled")).toBeInTheDocument();
    expect(screen.getByLabelText("Report: skipped")).toBeInTheDocument();
  });

  it("falls back to progress-based stages for older reports", () => {
    render(
      <ScanPipeline
        activeScan={{
          scan_id: "scan-4",
          status: "running",
          progress: 12,
          current_scanner: "Cloning repository",
          scan_types: ["sast", "secrets"],
        }}
      />
    );

    expect(screen.getByText("12%")).toBeInTheDocument();
    expect(screen.getByLabelText("Initialize: complete")).toBeInTheDocument();
    expect(screen.getByLabelText("Clone: active")).toBeInTheDocument();
    expect(screen.getByText("Cloning repository")).toBeInTheDocument();
    expect(screen.getByText("sast")).toBeInTheDocument();
    expect(screen.getByText("secrets")).toBeInTheDocument();
  });
});
