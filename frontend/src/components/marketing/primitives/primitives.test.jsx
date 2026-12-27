import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { CopyButton, COPY_FAILED_MESSAGE } from "./CopyButton";
import CodeBlock from "./CodeBlock";
import SectionIntro from "./SectionIntro";
import InstrumentFrame from "./InstrumentFrame";
import ProductPlate from "./ProductPlate";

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

describe("CopyButton", () => {
  it("copies the fixed string, confirms, and uses the contextual accessible name", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    setClipboard(writeText);
    render(<CopyButton text="python -m cli.onyx scan --path ." label="local scan command" />);
    const button = screen.getByRole("button", { name: "Copy local scan command" });
    fireEvent.click(button);
    expect(writeText).toHaveBeenCalledWith("python -m cli.onyx scan --path .");
    await waitFor(() => expect(button).toHaveAccessibleName("Copied local scan command"));
    expect(screen.getByRole("status")).toHaveTextContent("Copied");
  });

  it("handles clipboard rejection without throwing and announces the exact failure", async () => {
    setClipboard(vi.fn().mockRejectedValue(new Error("denied")));
    render(<CopyButton text="fixed" label="fixed command" />);
    fireEvent.click(screen.getByRole("button", { name: "Copy fixed command" }));
    expect(await screen.findByText(COPY_FAILED_MESSAGE)).toBeInTheDocument();
    expect(COPY_FAILED_MESSAGE).toBe("Copy failed — select the command to copy");
    expect(screen.getByRole("status")).toHaveTextContent(COPY_FAILED_MESSAGE);
  });

  it("handles a missing clipboard API", async () => {
    setClipboard(undefined);
    render(<CopyButton text="fixed" label="fixed command" />);
    fireEvent.click(screen.getByRole("button", { name: "Copy fixed command" }));
    expect(await screen.findByText(COPY_FAILED_MESSAGE)).toBeInTheDocument();
  });
});

describe("marketing primitives", () => {
  it("renders a wrapping code block with an accessible copy control", () => {
    setClipboard(vi.fn().mockResolvedValue(undefined));
    render(
      <CodeBlock
        label="Working tree scan"
        code="python -m cli.onyx scan --path ."
        note="No token."
      />
    );
    expect(screen.getByText("Working tree scan")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Copy Working tree scan" })).toBeInTheDocument();
    const code = screen.getByText("python -m cli.onyx scan --path .");
    expect(code).toBeInTheDocument();
    expect(code.closest("pre")).toHaveClass("whitespace-pre-wrap", "break-words");
    expect(code.closest("pre")).not.toHaveClass("overflow-x-auto");
    expect(screen.getByText("No token.")).toBeInTheDocument();
  });

  it("renders section intro and instrument/product plate semantics", () => {
    const { rerender } = render(
      <SectionIntro
        eyebrow="EYEBROW"
        title="Title"
        titleId="sec-title"
        intro="Intro copy"
        meta="Meta copy"
      />
    );
    expect(screen.getByRole("heading", { level: 2, name: "Title" })).toHaveAttribute(
      "id",
      "sec-title"
    );
    expect(screen.getByText("Meta copy")).toBeInTheDocument();

    rerender(
      <ProductPlate label="PLATE 01 / SOURCE" caption="Source setup">
        <div>Plate body</div>
      </ProductPlate>
    );
    expect(screen.getByText("PLATE 01 / SOURCE")).toBeInTheDocument();
    expect(screen.getByText("Plate body")).toBeInTheDocument();
    expect(screen.getByText("Illustrative product views · sample data")).toBeInTheDocument();
    expect(screen.getByRole("figure")).toBeInTheDocument();
  });

  it("renders an instrument frame label", () => {
    render(
      <InstrumentFrame label="ONYX / APERTURE / 001">
        <span>Frame body</span>
      </InstrumentFrame>
    );
    expect(screen.getByText("ONYX / APERTURE / 001")).toBeInTheDocument();
    expect(screen.getByText("Frame body")).toBeInTheDocument();
  });
});
