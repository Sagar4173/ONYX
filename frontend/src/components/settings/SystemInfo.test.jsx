import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen } from "@testing-library/react";
import SystemInfo from "./SystemInfo";

const HEALTH = {
  status: "healthy",
  version: "1.2.3",
  build_date: "2026-12-01",
  environment: "production",
  database: { connected: true, latency_ms: 42.6 },
  scanners: {
    active: 9,
    total: 14,
    enabled: 9,
    disabled: 5,
  },
};

describe("SystemInfo", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url) => {
        const target = String(url);
        if (target.includes("/api/health")) {
          return Promise.resolve({
            ok: false,
            status: 404,
            json: () => Promise.resolve({}),
          });
        }
        if (target.endsWith("/health")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: () => Promise.resolve(HEALTH),
          });
        }
        return Promise.resolve({
          ok: false,
          status: 404,
          json: () => Promise.resolve({}),
        });
      })
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("reads /health and renders canonical scanner counts", async () => {
    render(<SystemInfo />);

    expect(await screen.findByText("9/14")).toBeInTheDocument();
    expect(screen.getByText("1.2.3")).toBeInTheDocument();
    expect(screen.getByText("2026-12-01")).toBeInTheDocument();
    expect(screen.getByText("Connected")).toBeInTheDocument();

    const requested = fetch.mock.calls.map(([url]) => String(url));
    expect(requested.some((url) => url.endsWith("/health"))).toBe(true);
    expect(requested.some((url) => url.includes("/api/health"))).toBe(false);
  });

  it("uses the canonical scanner total when /health is unreachable", async () => {
    fetch.mockRejectedValue(new Error("Failed to fetch"));

    render(<SystemInfo />);

    expect(await screen.findByText("0/14")).toBeInTheDocument();
    expect(screen.getByText("Offline")).toBeInTheDocument();
  });
});
