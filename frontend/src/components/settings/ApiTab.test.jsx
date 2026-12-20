import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";

vi.mock("./GitHubCard", () => ({
  default: () => <div data-testid="github-card" />,
}));

vi.mock("./JiraCard", () => ({
  default: () => <div data-testid="jira-card" />,
}));

const { default: ApiTab } = await import("./ApiTab");

describe("ApiTab GitHub integration wiring", () => {
  it("renders the GitHub card between Jira and Rate Limiting in API & Integration", () => {
    render(<ApiTab user={{ role: "user" }} />);

    expect(screen.getByRole("heading", { name: "API & Integration" })).toBeInTheDocument();
    expect(screen.getByText("Webhook Integration")).toBeInTheDocument();
    const jira = screen.getByTestId("jira-card");
    const github = screen.getByTestId("github-card");
    const rateLimiting = screen.getByText("Rate Limiting");

    expect(jira.compareDocumentPosition(github) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(
      github.compareDocumentPosition(rateLimiting) & Node.DOCUMENT_POSITION_FOLLOWING
    ).toBeTruthy();
    expect(screen.queryByText("Secret")).toBeNull();
  });
});
