import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import ApertureStill, { APERTURE_STILLS } from "./ApertureStill";

describe("ApertureStill", () => {
  it("renders the committed still for each approved stage with dimensions", () => {
    for (const stage of ["signal", "scan", "evidence", "gate"]) {
      const { unmount } = render(<ApertureStill stage={stage} />);
      const image = screen.getByRole("img", { name: APERTURE_STILLS[stage].alt });
      expect(image).toHaveAttribute("width", "1200");
      expect(image).toHaveAttribute("height", "1200");
      expect(image).toHaveAttribute("loading", "lazy");
      expect(image).toHaveAttribute("decoding", "async");
      unmount();
    }
  });

  it("loads the hero poster eagerly with high fetch priority", () => {
    render(<ApertureStill stage="hero" priority />);
    const image = screen.getByRole("img", { name: APERTURE_STILLS.hero.alt });
    expect(image).toHaveAttribute("loading", "eager");
    expect(image).toHaveAttribute("fetchpriority", "high");
    expect(image).toHaveAttribute("decoding", "sync");
  });
});
