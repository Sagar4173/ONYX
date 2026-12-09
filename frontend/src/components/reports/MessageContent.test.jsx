import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { MessageContent } from "./MessageContent";

const CITATIONS = [
  {
    n: 1,
    header: "CWE-89: SQL Injection",
    source: "cwe",
    source_id: "CWE-89",
    cwe_id: "89",
    text: "Use parameterized queries.",
  },
  {
    n: 2,
    header: "Remediation guidance",
    source: "guidance",
    source_id: "G-2",
    cwe_id: null,
    text: "Escape output.",
  },
];

describe("MessageContent", () => {
  it("turns streaming [[n]] markers into pending chips", () => {
    render(<MessageContent text="See [[2]] now." streaming citations={null} />);
    expect(screen.getByRole("button", { name: /citation 2/i })).toBeDisabled();
  });

  it("renders hydrated chips as buttons", () => {
    const onClick = vi.fn();
    render(
      <MessageContent text="See [1] and [2]." citations={CITATIONS} onCitationClick={onClick} />
    );
    expect(screen.getAllByRole("button")).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: /CWE-89/i }));
    expect(onClick).toHaveBeenCalledWith(1, CITATIONS[0]);
  });

  it("leaves unknown [n] as plain text", () => {
    const { container } = render(<MessageContent text="See [9]." citations={CITATIONS} />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(container.textContent).toBe("See [9].");
  });

  it("shows caret while streaming", () => {
    const { container } = render(<MessageContent text="abc" streaming />);
    expect(container.querySelector('[aria-hidden="true"].animate-pulse')).toBeTruthy();
  });

  it("renders markdown headings, bold text, and lists instead of raw syntax", () => {
    const { container } = render(
      <MessageContent
        text={
          "### Executive Summary\n\n**Project:** BlogVerse\n\n1. Fix SQL injection\n2. Rotate secrets"
        }
      />
    );
    expect(screen.getByRole("heading", { level: 3, name: "Executive Summary" })).toBeTruthy();
    expect(container.textContent).not.toContain("###");
    expect(container.textContent).not.toContain("**");
    expect(container.querySelectorAll("ol > li")).toHaveLength(2);
  });

  it("renders citation chips inside formatted text", () => {
    const onClick = vi.fn();
    render(
      <MessageContent
        text={"**SQL injection** is critical [1]."}
        citations={CITATIONS}
        onCitationClick={onClick}
      />
    );
    const chip = screen.getByRole("button", { name: /CWE-89/i });
    fireEvent.click(chip);
    expect(onClick).toHaveBeenCalledWith(1, CITATIONS[0]);
    expect(screen.getByText("SQL injection").tagName).toBe("STRONG");
  });

  it("leaves bracket numbers inside code blocks untouched", () => {
    const { container } = render(
      <MessageContent text={"```js\narr[1] = value[2];\n```"} citations={CITATIONS} />
    );
    expect(container.querySelector("pre")?.textContent).toContain("arr[1] = value[2];");
    expect(screen.queryByRole("button", { name: /citation/i })).toBeNull();
  });
});
