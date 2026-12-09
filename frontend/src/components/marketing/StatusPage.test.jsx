import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import StatusPage from "./StatusPage";

const COMMIT = "0123456789abcdef0123456789abcdef01234567";

const HEALTH = {
  status: "healthy",
  version: "1.2.3",
  build_date: "2026-12-01",
  commit: COMMIT,
  environment: "production",
  services: {
    api: "running",
    database: "connected",
    scanners: "available",
    ai: "configured",
    shared_state: "disabled",
  },
  database: { connected: true, latency_ms: 42.6 },
  warnings: ["Scanner 'gitleaks' is enabled but not found in PATH"],
  issues: [],
  timestamp: "2026-12-09T09:00:00Z",
};

const renderPage = () =>
  render(
    <MemoryRouter>
      <StatusPage />
    </MemoryRouter>
  );

describe("StatusPage", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve({ ok: true, json: () => Promise.resolve(HEALTH) }))
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders the live status, commit, services, and warnings", async () => {
    renderPage();

    expect(await screen.findByText("System status")).toBeInTheDocument();
    expect((await screen.findAllByText(/healthy/i)).length).toBeGreaterThan(0);
    expect(screen.getByText("1.2.3")).toBeInTheDocument();
    expect(screen.getByText("production")).toBeInTheDocument();
    expect(screen.getByText("Database")).toBeInTheDocument();
    expect(screen.getByText(/gitleaks/i)).toBeInTheDocument();
    expect(fetch).toHaveBeenCalled();
  });

  it("links the commit to GitHub", async () => {
    renderPage();

    const link = await screen.findByRole("link", { name: /0123456/i });
    expect(link).toHaveAttribute("href", `https://github.com/Sagar4173/ONYX/commit/${COMMIT}`);
  });

  it("reports an unreachable endpoint", async () => {
    fetch.mockRejectedValueOnce(new Error("Failed to fetch"));
    renderPage();

    expect(await screen.findByRole("alert")).toHaveTextContent(/unreachable/i);
  });
});
