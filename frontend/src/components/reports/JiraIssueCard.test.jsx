import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import toast from "react-hot-toast";
import { jiraAPI } from "../../services/api";
import { JiraIssueCard } from "./JiraIssueCard";

vi.mock("../../services/api", () => ({
  jiraAPI: {
    getConnection: vi.fn(),
    getIssues: vi.fn(),
    createIssue: vi.fn(),
  },
  getApiErrorMessage: (error, fallback) =>
    error?.response?.data?.detail || error?.message || fallback,
}));

vi.mock("react-hot-toast", () => {
  const toastMock = Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() });
  return { default: toastMock };
});

const CONNECTED = {
  connected: true,
  site_url: "https://acme.atlassian.net",
  email: "security@example.com",
  token_hint: "********",
  default_project_key: "SEC",
  default_issue_type: "Task",
};

function renderCard() {
  return render(
    <MemoryRouter>
      <JiraIssueCard scanId="scan-1" findingId="finding-1" />
    </MemoryRouter>
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("JiraIssueCard", () => {
  it("links to settings when Jira is not connected", async () => {
    jiraAPI.getConnection.mockResolvedValue({ connected: false });
    jiraAPI.getIssues.mockResolvedValue({ issues: [] });

    renderCard();

    const link = await screen.findByRole("link", { name: "Connect Jira in Settings" });
    expect(link).toHaveAttribute("href", "/settings?tab=api");
    expect(screen.queryByRole("button", { name: "Create Jira issue" })).not.toBeInTheDocument();
  });

  it("creates an issue with the default project and shows the key", async () => {
    jiraAPI.getConnection.mockResolvedValue(CONNECTED);
    jiraAPI.getIssues.mockResolvedValue({ issues: [] });
    jiraAPI.createIssue.mockResolvedValue({
      issue_key: "SEC-9",
      issue_url: "https://acme.atlassian.net/browse/SEC-9",
      created: true,
    });
    const user = userEvent.setup();

    renderCard();

    await user.click(await screen.findByRole("button", { name: "Create Jira issue" }));

    await waitFor(() =>
      expect(jiraAPI.createIssue).toHaveBeenCalledWith({
        scan_id: "scan-1",
        finding_id: "finding-1",
        project_key: "SEC",
        issue_type: "Task",
      })
    );
    const link = await screen.findByRole("link", { name: /SEC-9/ });
    expect(link).toHaveAttribute("href", "https://acme.atlassian.net/browse/SEC-9");
    expect(screen.queryByRole("button", { name: "Create Jira issue" })).not.toBeInTheDocument();
  });

  it("shows an existing issue without offering a duplicate create action", async () => {
    jiraAPI.getConnection.mockResolvedValue(CONNECTED);
    jiraAPI.getIssues.mockResolvedValue({
      issues: [
        {
          issue_key: "SEC-4",
          issue_url: "https://acme.atlassian.net/browse/SEC-4",
          project_key: "SEC",
        },
      ],
    });

    renderCard();

    const link = await screen.findByRole("link", { name: /SEC-4/ });
    expect(link).toHaveAttribute("href", "https://acme.atlassian.net/browse/SEC-4");
    expect(screen.queryByRole("button", { name: "Create Jira issue" })).not.toBeInTheDocument();
  });

  it("reports an already-linked issue without claiming it was created", async () => {
    jiraAPI.getConnection.mockResolvedValue(CONNECTED);
    jiraAPI.getIssues.mockResolvedValue({ issues: [] });
    jiraAPI.createIssue.mockResolvedValue({
      issue_key: "SEC-9",
      issue_url: "https://acme.atlassian.net/browse/SEC-9",
      created: false,
    });
    const user = userEvent.setup();

    renderCard();

    await user.click(await screen.findByRole("button", { name: "Create Jira issue" }));

    const link = await screen.findByRole("link", { name: /SEC-9/ });
    expect(link).toHaveAttribute("href", "https://acme.atlassian.net/browse/SEC-9");
    expect(toast).toHaveBeenCalledWith("Already linked as SEC-9");
    expect(toast.success).not.toHaveBeenCalledWith("Created SEC-9");
  });

  it("shows a failure and keeps the form available", async () => {
    jiraAPI.getConnection.mockResolvedValue(CONNECTED);
    jiraAPI.getIssues.mockResolvedValue({ issues: [] });
    jiraAPI.createIssue.mockRejectedValue(new Error("Jira request timed out"));
    const user = userEvent.setup();

    renderCard();

    await user.click(await screen.findByRole("button", { name: "Create Jira issue" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Jira request timed out");
    expect(screen.getByRole("button", { name: "Create Jira issue" })).toBeInTheDocument();
  });

  it("keeps the create form when only the linked-issue list fails", async () => {
    jiraAPI.getConnection.mockResolvedValue(CONNECTED);
    jiraAPI.getIssues.mockRejectedValue(new Error("Issues temporarily unavailable"));

    renderCard();

    expect(await screen.findByText("Issues temporarily unavailable")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create Jira issue" })).toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: "Connect Jira in Settings" })
    ).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });

  it("does not treat a connection lookup failure as disconnected", async () => {
    jiraAPI.getConnection.mockRejectedValueOnce(new Error("Status unavailable"));
    jiraAPI.getIssues.mockResolvedValue({ issues: [] });
    const user = userEvent.setup();

    renderCard();

    expect(await screen.findByRole("alert")).toHaveTextContent("Status unavailable");
    expect(
      screen.queryByRole("link", { name: "Connect Jira in Settings" })
    ).not.toBeInTheDocument();

    jiraAPI.getConnection.mockResolvedValue(CONNECTED);
    await user.click(screen.getByRole("button", { name: "Retry Jira status" }));

    expect(await screen.findByRole("button", { name: "Create Jira issue" })).toBeInTheDocument();
  });
});
