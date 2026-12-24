import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import PricingSection from "./PricingSection";
import ClosingCtaSection from "./ClosingCtaSection";
import LandingFooter from "./LandingFooter";

const LocationProbe = () => {
  const location = useLocation();
  return <span data-testid="location">{location.pathname}</span>;
};

afterEach(() => {
  vi.restoreAllMocks();
});

describe("pricing, closing CTA, and footer", () => {
  it("keeps three honest $0 plans and their destinations", () => {
    render(
      <MemoryRouter>
        <PricingSection />
        <LocationProbe />
      </MemoryRouter>
    );
    expect(
      screen.getByRole("heading", { name: "Free to use. No paid tiers." })
    ).toBeInTheDocument();
    for (const plan of ["Hosted", "Self-hosted", "Source"]) {
      expect(screen.getByRole("heading", { name: plan })).toBeInTheDocument();
    }
    expect(screen.getAllByText("$0")).toHaveLength(3);
    fireEvent.click(screen.getByRole("button", { name: "Read the docs" }));
    expect(screen.getByTestId("location")).toHaveTextContent("/documentation");
  });

  it("renders the closing CTA and scrolls to the field manual", () => {
    const scrollIntoView = vi.fn();
    Element.prototype.scrollIntoView = scrollIntoView;
    document.body.innerHTML = '<div id="field-manual"></div>';
    render(
      <MemoryRouter>
        <ClosingCtaSection />
      </MemoryRouter>
    );
    expect(screen.getByRole("img", { name: "ONYX" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Make every merge provable." })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Create account" })).toHaveAttribute(
      "href",
      "/register"
    );
    expect(screen.getByRole("link", { name: "Read the docs" })).toHaveAttribute(
      "href",
      "/documentation"
    );
    fireEvent.click(screen.getByRole("button", { name: "Run ONYX locally" }));
    expect(scrollIntoView).toHaveBeenCalled();
  });

  it("renders the refined footer with new anchors and canonical GitHub", () => {
    render(
      <MemoryRouter>
        <LandingFooter />
      </MemoryRouter>
    );
    expect(
      screen.getByText("Security intelligence with its evidence attached.")
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "The Lens" })).toHaveAttribute("href", "/#lens");
    expect(screen.getByRole("link", { name: "Field Manual" })).toHaveAttribute(
      "href",
      "/#field-manual"
    );
    expect(screen.getByRole("link", { name: "Local scan" })).toHaveAttribute(
      "href",
      "/documentation#local-scan"
    );
    const github = screen.getByRole("link", { name: "GitHub repository" });
    expect(github).toHaveAttribute("href", "https://github.com/Sagar4173/ONYX");
    expect(github).toHaveAttribute("target", "_blank");
    expect(github).toHaveAttribute("rel", "noopener noreferrer");
  });
});
