import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import LiveConsole from "./LiveConsole";

describe("LiveConsole", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    Element.prototype.scrollIntoView = vi.fn();
  });

  it("expands during a scan and shows log lines without scrolling the page", () => {
    render(
      <LiveConsole
        embedded
        liveScanData={{
          isScanActive: true,
          scanLog: [
            { timestamp: "2026-12-24T11:00:00Z", level: "SCAN", message: "Cloning repository" },
            { timestamp: "2026-12-24T11:00:02Z", level: "INFO", message: "Running bandit..." },
          ],
        }}
      />
    );

    expect(screen.getByText("Cloning repository")).toBeInTheDocument();
    expect(screen.getByText("Running bandit...")).toBeInTheDocument();
    expect(screen.getByText("2 lines")).toBeInTheDocument();
    expect(Element.prototype.scrollIntoView).not.toHaveBeenCalled();
  });

  it("starts collapsed when idle and toggles on click", () => {
    render(
      <LiveConsole
        liveScanData={{
          isScanActive: false,
          scanLog: [{ timestamp: "2026-12-24T11:00:00Z", level: "INFO", message: "Done" }],
        }}
      />
    );
    expect(screen.queryByText("Done")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Scan Console/ }));
    expect(screen.getByText("Done")).toBeInTheDocument();
  });

  it("keeps a manual collapse during an active scan", () => {
    const { rerender } = render(
      <LiveConsole
        embedded
        liveScanData={{
          isScanActive: true,
          scanLog: [
            { timestamp: "2026-12-24T11:00:00Z", level: "INFO", message: "Running bandit..." },
          ],
        }}
      />
    );
    expect(screen.getByText("Running bandit...")).toBeInTheDocument();

    const toggle = screen.getByRole("button", { name: /Scan Console/ });
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");

    rerender(
      <LiveConsole
        embedded
        liveScanData={{
          isScanActive: true,
          scanLog: [
            { timestamp: "2026-12-24T11:00:00Z", level: "INFO", message: "Running bandit..." },
            { timestamp: "2026-12-24T11:00:02Z", level: "INFO", message: "Still running..." },
          ],
        }}
      />
    );
    expect(toggle).toHaveAttribute("aria-expanded", "false");
  });

  it("shows live vs polling connection state", () => {
    const log = [
      { timestamp: "2026-12-24T11:00:00Z", level: "INFO", message: "Running bandit..." },
    ];
    const { rerender } = render(
      <LiveConsole
        embedded
        liveScanData={{
          isScanActive: true,
          connectionState: "connected",
          scanLog: log,
        }}
      />
    );
    expect(screen.getByText("Live")).toBeInTheDocument();

    rerender(
      <LiveConsole
        embedded
        liveScanData={{
          isScanActive: true,
          connectionState: "disconnected",
          scanLog: log,
        }}
      />
    );
    expect(screen.queryByText("Live")).toBeNull();
    expect(screen.getByText("Polling")).toBeInTheDocument();
    expect(screen.getByText(/polling continues/)).toBeInTheDocument();
  });

  it("filters issue lines and copies the visible log", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });

    render(
      <LiveConsole
        embedded
        liveScanData={{
          isScanActive: true,
          scanLog: [
            { timestamp: "2026-12-24T11:00:00Z", level: "INFO", message: "Cloning repository" },
            { timestamp: "2026-12-24T11:00:02Z", level: "WARN", message: "trivy skipped" },
            { timestamp: "2026-12-24T11:00:04Z", level: "ERROR", message: "scanner crashed" },
          ],
        }}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: "Issues (2)" }));
    expect(screen.queryByText("Cloning repository")).toBeNull();
    expect(screen.getByText("trivy skipped")).toBeInTheDocument();
    expect(screen.getByText("scanner crashed")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Copy" }));
    expect(writeText).toHaveBeenCalledTimes(1);
    const copied = writeText.mock.calls[0][0];
    expect(copied).toContain("trivy skipped");
    expect(copied).toContain("scanner crashed");
    expect(copied).not.toContain("Cloning repository");
    expect(await screen.findByRole("button", { name: "Copied" })).toBeInTheDocument();
  });
});
