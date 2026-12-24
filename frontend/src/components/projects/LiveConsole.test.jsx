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
});
