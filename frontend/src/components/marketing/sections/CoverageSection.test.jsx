import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import CoverageSection from "./CoverageSection";
import { frameworkDisclaimer } from "../landingContent";

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn());
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("CoverageSection", () => {
  it("renders every scanner, the limits, frameworks, and the disclaimer", async () => {
    fetch.mockResolvedValue({
      ok: true,
      json: async () => ({
        total_scans: 1204,
        total_vulnerabilities: 318,
        total_users: 42,
        uptime_percentage: 99.9,
      }),
    });
    render(<CoverageSection />);
    expect(
      screen.getByRole("heading", { name: "Fourteen integrations. No black boxes." })
    ).toBeInTheDocument();
    for (const name of [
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
    ]) {
      expect(screen.getByText(name)).toBeInTheDocument();
    }
    expect(
      screen.getByText("Missing scanner binaries are skipped and omitted from scanners_used.")
    ).toBeInTheDocument();
    expect(screen.getByText("OWASP Top 10")).toBeInTheDocument();
    expect(screen.getByText("CIS")).toBeInTheDocument();
    expect(screen.getByText(frameworkDisclaimer)).toBeInTheDocument();
    expect(screen.queryByText("🔍")).not.toBeInTheDocument();
    expect(await screen.findByText("1,204")).toBeInTheDocument();
    expect(screen.queryByText("Platform uptime")).not.toBeInTheDocument();
    expect(screen.queryByText("99.9%")).not.toBeInTheDocument();
  });

  it("renders an em dash for zero or missing values", async () => {
    fetch.mockResolvedValue({
      ok: true,
      json: async () => ({
        total_scans: 0,
        total_vulnerabilities: null,
        total_users: 0,
      }),
    });
    render(<CoverageSection />);
    await waitFor(() => expect(screen.getAllByText("—")).toHaveLength(3));
  });

  it("renders an em dash on failure and aborts the request on unmount", async () => {
    let signal;
    fetch.mockImplementation((url, options) => {
      signal = options.signal;
      return Promise.reject(new Error("offline"));
    });
    const { unmount } = render(<CoverageSection />);
    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(1));
    expect(screen.getAllByText("—")).toHaveLength(3);
    unmount();
    expect(signal.aborted).toBe(true);
  });
});
