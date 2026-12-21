import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import LandingNavbar from "./LandingNavbar";

const renderNavbar = () =>
  render(
    <MemoryRouter>
      <LandingNavbar />
    </MemoryRouter>
  );

describe("LandingNavbar", () => {
  it("opens the mobile panel and closes it on Escape with focus restored", () => {
    renderNavbar();
    const trigger = screen.getByRole("button", { name: "Open navigation menu" });
    fireEvent.click(trigger);
    expect(trigger).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("group", { name: "Mobile navigation" })).toBeInTheDocument();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(trigger).toHaveAttribute("aria-expanded", "false");
    expect(trigger).toHaveFocus();
  });

  it("closes the panel and scrolls when a section link is selected", () => {
    const scrollIntoView = vi.fn();
    Element.prototype.scrollIntoView = scrollIntoView;
    document.body.innerHTML = '<div id="product"></div>';
    renderNavbar();
    fireEvent.click(screen.getByRole("button", { name: "Open navigation menu" }));
    const panel = screen.getByRole("group", { name: "Mobile navigation" });
    fireEvent.click(within(panel).getByRole("link", { name: "Product" }));
    expect(scrollIntoView).toHaveBeenCalled();
    expect(screen.queryByRole("group", { name: "Mobile navigation" })).not.toBeInTheDocument();
  });

  it("keeps the required desktop destinations and actions", () => {
    renderNavbar();
    for (const name of ["The Lens", "Product", "Field Manual", "Coverage", "Docs"]) {
      expect(screen.getAllByRole("link", { name }).length).toBeGreaterThan(0);
    }
    expect(screen.getAllByRole("link", { name: "Sign in" })[0]).toHaveAttribute("href", "/login");
    expect(screen.getAllByRole("link", { name: "Create account" })[0]).toHaveAttribute(
      "href",
      "/register"
    );
  });
});
