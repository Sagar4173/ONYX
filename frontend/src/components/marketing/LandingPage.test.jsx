import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import LandingPage from "./LandingPage";

const installReducedMotion = () => {
  window.matchMedia = vi.fn((query) => ({
    matches: query.includes("prefers-reduced-motion"),
    media: query,
    onchange: null,
    addListener: vi.fn(),
    removeListener: vi.fn(),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn(),
  }));
};

beforeEach(() => {
  installReducedMotion();
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        total_scans: 0,
        total_vulnerabilities: 0,
        total_users: 0,
        uptime_percentage: 0,
      }),
    })
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("LandingPage", () => {
  it("renders the approved section anchors and public actions", async () => {
    const { unmount } = render(
      <MemoryRouter initialEntries={["/"]}>
        <LandingPage />
      </MemoryRouter>
    );
    for (const id of ["top", "lens", "product", "field-manual", "coverage", "pricing", "start"]) {
      expect(document.getElementById(id)).toBeInTheDocument();
    }
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Nothing ships unseen.");
    expect(screen.getAllByRole("link", { name: "Create account" })[0]).toHaveAttribute(
      "href",
      "/register"
    );
    expect(screen.getAllByRole("link", { name: "Sign in" })[0]).toHaveAttribute("href", "/login");
    expect(screen.getAllByRole("link", { name: "Docs" })[0]).toHaveAttribute(
      "href",
      "/documentation"
    );
    expect(screen.getByRole("link", { name: "Skip to content" })).toHaveAttribute(
      "href",
      "#main-content"
    );
    await waitFor(() =>
      expect(fetch).toHaveBeenCalledWith(
        "/api/stats/public",
        expect.objectContaining({ credentials: "omit" })
      )
    );
    const signal = fetch.mock.calls[0][1].signal;
    unmount();
    expect(signal.aborted).toBe(true);
  });

  it("rewrites a legacy hash and scrolls to the mapped section", async () => {
    const scrollIntoView = vi.fn();
    Element.prototype.scrollIntoView = scrollIntoView;
    const { unmount } = render(
      <MemoryRouter initialEntries={["/#scanners"]}>
        <LandingPage />
      </MemoryRouter>
    );
    await waitFor(() => expect(scrollIntoView).toHaveBeenCalled());
    expect(scrollIntoView.mock.instances[0]).toBe(document.getElementById("coverage"));
    expect(scrollIntoView.mock.instances).not.toContain(document.getElementById("scanners"));
    expect(document.documentElement.classList.contains("onyx-landing-revealed")).toBe(true);
    unmount();
    expect(document.documentElement.classList.contains("onyx-landing-revealed")).toBe(false);
  });

  it("ignores unknown hashes", async () => {
    const scrollIntoView = vi.fn();
    Element.prototype.scrollIntoView = scrollIntoView;
    render(
      <MemoryRouter initialEntries={["/#unknown-anchor"]}>
        <LandingPage />
      </MemoryRouter>
    );
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(scrollIntoView).not.toHaveBeenCalled();
  });
});
