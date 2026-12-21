import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import QuickStartSection from "./QuickStartSection";
import { COPY_FAILED_MESSAGE } from "../primitives";

const setClipboard = (writeText) => {
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: writeText === undefined ? undefined : { writeText },
  });
};

afterEach(() => {
  vi.restoreAllMocks();
  setClipboard(undefined);
});

describe("QuickStartSection", () => {
  it("renders the six shared intents with primary commands and docs anchors", () => {
    render(
      <MemoryRouter>
        <QuickStartSection />
      </MemoryRouter>
    );
    const section = document.getElementById("quick-start");
    expect(section).toHaveClass("onyx-paper");
    expect(
      screen.getByRole("heading", { name: "Start from the path you are on." })
    ).toBeInTheDocument();
    for (const label of [
      "Before I push",
      "On every PR",
      "In my CI",
      "Fix locally",
      "With an AI agent",
      "Self-host",
    ]) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }
    expect(screen.getByRole("button", { name: "Copy Install ONYX once" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Local scan setup/ })).toHaveAttribute(
      "href",
      "/documentation#local-scan"
    );
  });

  it("copies the install command and announces success", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    setClipboard(writeText);
    render(
      <MemoryRouter>
        <QuickStartSection />
      </MemoryRouter>
    );
    fireEvent.click(screen.getByRole("button", { name: "Copy Install ONYX once" }));
    expect(writeText).toHaveBeenCalledWith("irm https://onyx.ajuna.website/install.ps1 | iex");
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Copied Install ONYX once" })).toBeInTheDocument()
    );
  });

  it("announces the exact failure copy", async () => {
    setClipboard(vi.fn().mockRejectedValue(new Error("denied")));
    render(
      <MemoryRouter>
        <QuickStartSection />
      </MemoryRouter>
    );
    fireEvent.click(screen.getByRole("button", { name: "Copy Install ONYX once" }));
    expect(await screen.findByText(COPY_FAILED_MESSAGE)).toBeInTheDocument();
  });
});
