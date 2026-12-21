import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import ProductProofSection from "./ProductProofSection";

describe("ProductProofSection", () => {
  it("renders four real product plates with honest microcopy", () => {
    render(<ProductProofSection />);
    expect(screen.getByRole("heading", { name: "Built like an instrument." })).toBeInTheDocument();
    for (const title of [
      "Point ONYX at a repository.",
      "A finding is more than a line number.",
      "A verdict where the work happens.",
      "Security we can defend.",
    ]) {
      expect(screen.getByRole("heading", { name: title })).toBeInTheDocument();
    }
    expect(
      screen.getAllByText("Illustrative product views · sample data").length
    ).toBeGreaterThanOrEqual(4);
    expect(screen.getByText("github.com/acme/app")).toBeInTheDocument();
    expect(screen.getByText("CWE-89")).toBeInTheDocument();
    expect(screen.getByText("changed_files")).toBeInTheDocument();
    expect(screen.getByText("SHA-256 hash + scopes")).toBeInTheDocument();
    expect(screen.queryByText(/trusted by/i)).not.toBeInTheDocument();
  });
});
