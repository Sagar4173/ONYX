import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import DocumentationPage from "./DocumentationPage";
import { fieldManualIntents } from "./fieldManualData";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("DocumentationPage", () => {
  it("preserves the heading and existing content while adding anchors", () => {
    render(
      <MemoryRouter initialEntries={["/documentation"]}>
        <DocumentationPage />
      </MemoryRouter>
    );
    expect(
      screen.getByRole("heading", { level: 1, name: "ONYX Documentation" })
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Quick Start" })).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Start from the path you are on." })
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "API Endpoints" })).toBeInTheDocument();
    expect(screen.getByText("/advanced-scanning/scan/comprehensive")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Skip to content" })).toHaveAttribute(
      "href",
      "#main-content"
    );
    expect(document.getElementById("main-content")).toBeInTheDocument();
    for (const anchor of [
      "quick-start",
      "local-scan",
      "pre-push-hook",
      "pr-gate",
      "ci-gate-api",
      "local-fix",
      "mcp",
      "self-host",
    ]) {
      expect(document.getElementById(anchor)).toBeInTheDocument();
    }
  });

  it("has an element for every docsHref declared by the shared intent data", () => {
    render(
      <MemoryRouter initialEntries={["/documentation"]}>
        <DocumentationPage />
      </MemoryRouter>
    );
    const anchors = new Set(
      fieldManualIntents.flatMap((intent) =>
        intent.docsHrefs.map((link) => link.href.replace("/documentation#", ""))
      )
    );
    for (const anchor of anchors) {
      expect(document.getElementById(anchor)).toBeInTheDocument();
    }
  });

  it("scrolls to the hash target on cold navigation", async () => {
    const scrollIntoView = vi.fn();
    Element.prototype.scrollIntoView = scrollIntoView;
    render(
      <MemoryRouter initialEntries={["/documentation#local-scan"]}>
        <DocumentationPage />
      </MemoryRouter>
    );
    await waitFor(() => expect(scrollIntoView).toHaveBeenCalled());
    expect(scrollIntoView.mock.instances[0]).toBe(document.getElementById("local-scan"));
  });
});
