import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import RepositoryBranchCombobox, {
  EMPTY_REPOSITORY_MESSAGE,
  TRUNCATED_BRANCHES_MESSAGE,
} from "./RepositoryBranchCombobox";

const BRANCHES = ["release", "main", "dev"];

describe("RepositoryBranchCombobox", () => {
  it("orders the default branch first and marks it", () => {
    render(
      <RepositoryBranchCombobox
        branches={BRANCHES}
        value="dev"
        defaultBranch="main"
        onChange={() => {}}
      />
    );
    const input = screen.getByRole("combobox", { name: "Branch" });
    fireEvent.focus(input);
    const options = screen.getAllByRole("option");
    expect(options.map((option) => option.textContent)).toEqual([
      expect.stringContaining("main"),
      "release",
      "dev",
    ]);
    expect(options[0]).toHaveTextContent("default");
    expect(options[2]).toHaveAttribute("aria-selected", "true");
  });

  it("filters loaded branches without a network request and selects by click", () => {
    const onChange = vi.fn();
    render(<RepositoryBranchCombobox branches={BRANCHES} value="main" onChange={onChange} />);
    const input = screen.getByRole("combobox", { name: "Branch" });
    fireEvent.focus(input);
    fireEvent.change(input, { target: { value: "rel" } });
    expect(screen.getAllByRole("option")).toHaveLength(1);
    fireEvent.click(screen.getByRole("option", { name: "release" }));
    expect(onChange).toHaveBeenCalledWith("release");
    expect(screen.queryByRole("listbox")).toBeNull();

    fireEvent.focus(input);
    fireEvent.change(input, { target: { value: "zzz" } });
    expect(screen.getByText("No branches match your search.")).toBeInTheDocument();
  });

  it("supports keyboard navigation, Enter selection, and Escape close", () => {
    const onChange = vi.fn();
    render(<RepositoryBranchCombobox branches={BRANCHES} value="main" onChange={onChange} />);
    const input = screen.getByRole("combobox", { name: "Branch" });
    fireEvent.focus(input);
    expect(input).toHaveAttribute("aria-expanded", "true");
    fireEvent.keyDown(input, { key: "ArrowDown" });
    expect(input.getAttribute("aria-activedescendant")).toMatch(/-option-2$/);
    fireEvent.keyDown(input, { key: "ArrowUp" });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onChange).toHaveBeenCalledWith("main");

    fireEvent.focus(input);
    fireEvent.keyDown(input, { key: "Escape" });
    expect(screen.queryByRole("listbox")).toBeNull();
    expect(input).toHaveAttribute("aria-expanded", "false");
  });

  it("shows the empty repository message and no combobox when there are no branches", () => {
    render(<RepositoryBranchCombobox branches={[]} value="" onChange={() => {}} />);
    expect(screen.getByText(EMPTY_REPOSITORY_MESSAGE)).toBeInTheDocument();
    expect(screen.queryByRole("combobox")).toBeNull();
  });

  it("shows truncation notice and allows manual branch entry only when truncated", () => {
    const onChange = vi.fn();
    const { rerender } = render(
      <RepositoryBranchCombobox branches={["main"]} value="main" onChange={onChange} />
    );
    expect(screen.queryByLabelText("Enter branch manually")).toBeNull();

    rerender(
      <RepositoryBranchCombobox branches={["main"]} value="main" onChange={onChange} truncated />
    );
    expect(screen.getByText(TRUNCATED_BRANCHES_MESSAGE)).toBeInTheDocument();
    const manual = screen.getByLabelText("Enter branch manually");
    fireEvent.change(manual, { target: { value: "release-42" } });
    fireEvent.click(screen.getByRole("button", { name: "Use branch" }));
    expect(onChange).toHaveBeenCalledWith("release-42");
  });

  it("does not open the dropdown when disabled", () => {
    render(<RepositoryBranchCombobox branches={BRANCHES} value="main" disabled />);
    const input = screen.getByRole("combobox", { name: "Branch" });
    fireEvent.focus(input);
    fireEvent.keyDown(input, { key: "ArrowDown" });
    expect(screen.queryByRole("listbox")).toBeNull();
    expect(input).toBeDisabled();
  });
});
