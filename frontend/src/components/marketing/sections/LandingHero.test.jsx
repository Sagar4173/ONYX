import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import LandingHero from "./LandingHero";

afterEach(() => {
  vi.restoreAllMocks();
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: undefined });
});

describe("LandingHero", () => {
  it("states the promise, command, and four static product facts", () => {
    render(
      <MemoryRouter>
        <LandingHero />
      </MemoryRouter>
    );
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Nothing ships unseen.");
    expect(screen.getByText("python -m cli.onyx scan --path .")).toBeInTheDocument();
    expect(screen.getByText("From backend/ · no API token")).toBeInTheDocument();
    for (const fact of [
      "14 scanner integrations",
      "gate-v1 · changed files only",
      "SARIF 2.1.0 export",
      "Self-hostable",
    ]) {
      expect(screen.getByText(fact)).toBeInTheDocument();
    }
    expect(screen.getByRole("img", { name: /aperture lens/i })).toHaveAttribute(
      "fetchpriority",
      "high"
    );
  });

  it("copies only the fixed local scan command and links the primary action", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
    render(
      <MemoryRouter>
        <LandingHero />
      </MemoryRouter>
    );
    fireEvent.click(screen.getByRole("button", { name: "Copy hero scan command" }));
    expect(writeText).toHaveBeenCalledWith("python -m cli.onyx scan --path .");
    expect(screen.getByRole("link", { name: "Create account" })).toHaveAttribute(
      "href",
      "/register"
    );
    expect(screen.getByRole("button", { name: "Run ONYX locally" })).toBeInTheDocument();
  });
});
