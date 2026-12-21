import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import EvidenceFlowSection from "./EvidenceFlowSection";

const setViewport = (width, height) => {
  Object.defineProperty(window, "innerWidth", { configurable: true, value: width });
  Object.defineProperty(window, "innerHeight", { configurable: true, value: height });
};

const setMatchMedia = (matches) => {
  window.matchMedia = vi.fn((query) => ({
    matches,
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
  setViewport(1440, 900);
  setMatchMedia(false);
  vi.spyOn(window, "scrollTo").mockImplementation(() => {});
});

afterEach(() => {
  vi.restoreAllMocks();
});

const acts = [
  "Start with the source.",
  "Fourteen integrations. One schema.",
  "A finding keeps its receipt.",
  "Only changed code can block a merge.",
];

describe("EvidenceFlowSection", () => {
  it("renders four stacked stills and no stage controls when motion is reduced", () => {
    setMatchMedia(true);
    render(<EvidenceFlowSection probe={() => true} loadScene={() => new Promise(() => {})} />);
    for (const title of acts) expect(screen.getByText(title)).toBeInTheDocument();
    expect(screen.getAllByRole("img")).toHaveLength(4);
    expect(screen.queryByTestId("aperture-live")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /01 Signal/ })).not.toBeInTheDocument();
  });

  it("renders four stacked stills on a small viewport", () => {
    setViewport(390, 844);
    render(<EvidenceFlowSection probe={() => true} loadScene={() => new Promise(() => {})} />);
    expect(screen.getAllByRole("img")).toHaveLength(4);
    expect(screen.queryByRole("button", { name: /02 Scan/ })).not.toBeInTheDocument();
  });

  it("keeps all act copy in the DOM and marks the active stage in sticky mode", async () => {
    render(<EvidenceFlowSection probe={() => true} loadScene={() => new Promise(() => {})} />);
    await waitFor(() => expect(screen.getByTestId("aperture-live")).toBeInTheDocument());
    for (const title of acts) expect(screen.getByText(title)).toBeInTheDocument();
    const first = screen.getByRole("button", { name: "01 Signal" });
    const third = screen.getByRole("button", { name: "03 Evidence" });
    expect(first).toHaveAttribute("aria-current", "step");
    fireEvent.click(third);
    expect(third).toHaveAttribute("aria-current", "step");
    expect(first).not.toHaveAttribute("aria-current");
    expect(window.scrollTo).toHaveBeenCalled();
    expect(screen.getByText("APERTURE / EVIDENCE")).toBeInTheDocument();
  });

  it("falls back to the stacked layout when WebGL 2 is unavailable", () => {
    render(<EvidenceFlowSection probe={() => false} loadScene={() => new Promise(() => {})} />);
    expect(screen.getAllByRole("img")).toHaveLength(4);
    expect(screen.queryByTestId("aperture-live")).not.toBeInTheDocument();
  });
});
