import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import FieldManualSection from "./FieldManualSection";
import { COPY_FAILED_MESSAGE } from "../primitives";

const setClipboard = (writeText) => {
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: writeText === undefined ? undefined : { writeText },
  });
};

const renderSection = () =>
  render(
    <MemoryRouter>
      <FieldManualSection />
    </MemoryRouter>
  );

beforeEach(() => {
  setClipboard(vi.fn().mockResolvedValue(undefined));
});

afterEach(() => {
  vi.restoreAllMocks();
  setClipboard(undefined);
});

describe("FieldManualSection", () => {
  it("renders the six intents with roving tabindex and keyboard navigation", () => {
    renderSection();
    const labels = [
      "Before I push",
      "On every PR",
      "In my CI",
      "Fix locally",
      "With an AI agent",
      "Self-host",
    ];
    for (const label of labels) {
      expect(screen.getByRole("tab", { name: label })).toBeInTheDocument();
    }
    const first = screen.getByRole("tab", { name: "Before I push" });
    expect(first).toHaveAttribute("aria-selected", "true");
    expect(first).toHaveAttribute("tabindex", "0");

    fireEvent.keyDown(first, { key: "ArrowDown" });
    const second = screen.getByRole("tab", { name: "On every PR" });
    expect(second).toHaveAttribute("aria-selected", "true");
    expect(second).toHaveFocus();
    expect(first).toHaveAttribute("tabindex", "-1");

    fireEvent.keyDown(second, { key: "End" });
    const last = screen.getByRole("tab", { name: "Self-host" });
    expect(last).toHaveAttribute("aria-selected", "true");
    expect(last).toHaveFocus();

    fireEvent.keyDown(last, { key: "Home" });
    expect(screen.getByRole("tab", { name: "Before I push" })).toHaveFocus();

    fireEvent.keyDown(screen.getByRole("tab", { name: "Before I push" }), {
      key: "ArrowUp",
    });
    expect(screen.getByRole("tab", { name: "Self-host" })).toHaveFocus();

    fireEvent.keyDown(screen.getByRole("tab", { name: "Self-host" }), { key: "Escape" });
    expect(screen.getByRole("tab", { name: "Self-host" })).toHaveFocus();
  });

  it("shows the selected intent commands and reference links", () => {
    renderSection();
    fireEvent.click(screen.getByRole("tab", { name: "In my CI" }));
    expect(screen.getByRole("heading", { name: "Call the gate from any CI." })).toBeInTheDocument();
    expect(screen.getAllByText(/\/api\/ci\/gate/).length).toBeGreaterThan(0);
    const link = screen.getByRole("link", { name: "CI gate API reference" });
    expect(link).toHaveAttribute("href", "/documentation#ci-gate-api");
  });

  it("puts a copyable install command before the first local scan", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    setClipboard(writeText);
    renderSection();

    const copyButtons = screen.getAllByRole("button", { name: /^Copy / });
    expect(copyButtons[0]).toHaveAccessibleName("Copy Install ONYX once");
    expect(copyButtons[1]).toHaveAccessibleName("Copy Working tree scan");
    fireEvent.click(copyButtons[0]);

    expect(writeText).toHaveBeenCalledWith("irm https://onyx.ajuna.website/install.ps1 | iex");
    expect(
      await screen.findByRole("button", { name: "Copied Install ONYX once" })
    ).toBeInTheDocument();
  });

  it("copies only the fixed command and announces success", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    setClipboard(writeText);
    renderSection();
    fireEvent.click(screen.getByRole("button", { name: "Copy Working tree scan" }));
    expect(writeText).toHaveBeenCalledWith("onyx scan");
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Copied Working tree scan" })).toBeInTheDocument()
    );
  });

  it("announces the exact failure copy when the clipboard rejects", async () => {
    setClipboard(vi.fn().mockRejectedValue(new Error("denied")));
    renderSection();
    fireEvent.click(screen.getByRole("button", { name: "Copy Working tree scan" }));
    expect(await screen.findByText(COPY_FAILED_MESSAGE)).toBeInTheDocument();
  });
});
