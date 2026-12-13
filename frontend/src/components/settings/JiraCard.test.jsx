import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { jiraAPI } from "../../services/api";
import JiraCard from "./JiraCard";

vi.mock("../../services/api", () => ({
  jiraAPI: {
    getConnection: vi.fn(),
    saveConnection: vi.fn(),
    deleteConnection: vi.fn(),
    testConnection: vi.fn(),
  },
  getApiErrorMessage: (error, fallback) =>
    error?.response?.data?.detail || error?.message || fallback,
}));

vi.mock("react-hot-toast", () => {
  const toastMock = Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() });
  return { default: toastMock };
});

const SITE = "https://acme.atlassian.net";
const EMAIL = "security@example.com";

const CONNECTED = {
  connected: true,
  site_url: SITE,
  email: EMAIL,
  token_hint: "********",
  default_project_key: "SEC",
  default_issue_type: "Task",
  last_verified_at: null,
  last_verified_status: null,
};

beforeEach(() => {
  vi.clearAllMocks();
  window.confirm = vi.fn().mockReturnValue(true);
});

describe("JiraCard", () => {
  it("renders the disconnected state and saves a new connection", { timeout: 15000 }, async () => {
    jiraAPI.getConnection.mockResolvedValue({ connected: false });
    jiraAPI.saveConnection.mockResolvedValue(CONNECTED);
    const user = userEvent.setup();

    render(<JiraCard />);

    expect(await screen.findByText(/Not connected/)).toBeInTheDocument();

    await user.type(screen.getByLabelText("Jira site URL"), SITE);
    await user.type(screen.getByLabelText("Account email"), EMAIL);
    await user.type(screen.getByLabelText("API token"), "super-secret-token");
    const projectKey = screen.getByLabelText("Default project key");
    await user.clear(projectKey);
    await user.type(projectKey, "SEC");

    await user.click(screen.getByRole("button", { name: "Save connection" }));

    await waitFor(() =>
      expect(jiraAPI.saveConnection).toHaveBeenCalledWith({
        site_url: SITE,
        email: EMAIL,
        api_token: "super-secret-token",
        default_project_key: "SEC",
        default_issue_type: "Task",
      })
    );
    expect(await screen.findByText("Jira connection saved.")).toBeInTheDocument();
  });

  it("syncs the form with the normalized saved connection", { timeout: 15000 }, async () => {
    jiraAPI.getConnection.mockResolvedValue({ connected: false });
    jiraAPI.saveConnection.mockResolvedValue(CONNECTED);
    const user = userEvent.setup();

    render(<JiraCard />);
    await screen.findByText(/Not connected/);

    await user.type(screen.getByLabelText("Jira site URL"), `${SITE}/`);
    await user.type(screen.getByLabelText("Account email"), EMAIL);
    await user.type(screen.getByLabelText("API token"), "super-secret-token");

    await user.click(screen.getByRole("button", { name: "Save connection" }));

    expect(await screen.findByDisplayValue(SITE)).toBeInTheDocument();
    expect(screen.getByLabelText("Jira site URL")).toHaveValue(SITE);
    expect(screen.getByRole("button", { name: "Test connection" })).toBeEnabled();
  });

  it("shows the connected site and a masked token without exposing a token", async () => {
    jiraAPI.getConnection.mockResolvedValue(CONNECTED);

    render(<JiraCard />);

    expect(await screen.findByDisplayValue(SITE)).toBeInTheDocument();
    expect(screen.getByText(/API token: \*{8}/)).toBeInTheDocument();
    expect(document.body.textContent).not.toContain("super-secret-token");
  });

  it("reports a successful connection test", async () => {
    jiraAPI.getConnection.mockResolvedValue(CONNECTED);
    jiraAPI.testConnection.mockResolvedValue({
      account_id: "acc-1",
      display_name: "Security Bot",
      email: EMAIL,
      site_url: SITE,
      last_verified_at: "2026-12-12T09:30:00+00:00",
      last_verified_status: "ok",
    });
    const user = userEvent.setup();

    render(<JiraCard />);
    await screen.findByDisplayValue(SITE);

    await user.click(screen.getByRole("button", { name: "Test connection" }));

    expect(await screen.findByText("Connected as Security Bot.")).toBeInTheDocument();
    expect(await screen.findByText(/Last verified:/)).toBeInTheDocument();
  });

  it("reports a failed connection test", async () => {
    jiraAPI.getConnection.mockResolvedValue(CONNECTED);
    jiraAPI.testConnection.mockRejectedValue(new Error("Jira rejected the credentials"));
    const user = userEvent.setup();

    render(<JiraCard />);
    await screen.findByDisplayValue(SITE);

    await user.click(screen.getByRole("button", { name: "Test connection" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Jira rejected the credentials");
  });

  it("disconnects after confirmation", async () => {
    jiraAPI.getConnection.mockResolvedValue(CONNECTED);
    jiraAPI.deleteConnection.mockResolvedValue();
    const user = userEvent.setup();

    render(<JiraCard />);
    await screen.findByDisplayValue(SITE);

    await user.click(screen.getByRole("button", { name: "Disconnect" }));

    expect(window.confirm).toHaveBeenCalled();
    await waitFor(() => expect(jiraAPI.deleteConnection).toHaveBeenCalledTimes(1));
    expect(await screen.findByText(/Not connected/)).toBeInTheDocument();
  });

  it("does not disconnect when confirmation is cancelled", async () => {
    jiraAPI.getConnection.mockResolvedValue(CONNECTED);
    window.confirm.mockReturnValue(false);
    const user = userEvent.setup();

    render(<JiraCard />);
    await screen.findByDisplayValue(SITE);

    await user.click(screen.getByRole("button", { name: "Disconnect" }));

    expect(jiraAPI.deleteConnection).not.toHaveBeenCalled();
  });

  it("requires saving edits before testing the saved connection", async () => {
    jiraAPI.getConnection.mockResolvedValue(CONNECTED);
    const user = userEvent.setup();

    render(<JiraCard />);
    const siteInput = await screen.findByDisplayValue(SITE);
    const testButton = screen.getByRole("button", { name: "Test connection" });
    expect(testButton).toBeEnabled();

    await user.clear(siteInput);
    await user.type(siteInput, "https://new.example.com");

    expect(testButton).toBeDisabled();
    expect(testButton).toHaveAttribute("title", "Save your changes before testing the connection");
  });

  it("disables disconnect while a connection test is in flight", { timeout: 15000 }, async () => {
    jiraAPI.getConnection.mockResolvedValue(CONNECTED);
    let resolveTest;
    jiraAPI.testConnection.mockReturnValue(
      new Promise((resolve) => {
        resolveTest = resolve;
      })
    );
    const user = userEvent.setup();

    render(<JiraCard />);
    await screen.findByDisplayValue(SITE);

    await user.click(screen.getByRole("button", { name: "Test connection" }));

    const disconnect = screen.getByRole("button", { name: "Disconnect" });
    expect(disconnect).toBeDisabled();
    expect(screen.getByRole("button", { name: "Save connection" })).toBeDisabled();

    resolveTest({
      display_name: "Security Bot",
      email: EMAIL,
      site_url: SITE,
      last_verified_at: "2026-12-12T09:30:00+00:00",
      last_verified_status: "ok",
    });

    expect(await screen.findByText("Connected as Security Bot.")).toBeInTheDocument();
    expect(disconnect).toBeEnabled();
  });

  it("rejects an empty form without calling the API", async () => {
    jiraAPI.getConnection.mockResolvedValue({ connected: false });
    const user = userEvent.setup();

    render(<JiraCard />);
    await screen.findByText(/Not connected/);

    await user.click(screen.getByRole("button", { name: "Save connection" }));

    expect(jiraAPI.saveConnection).not.toHaveBeenCalled();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Site URL and account email are required."
    );
  });

  it("requires a token the first time", { timeout: 15000 }, async () => {
    jiraAPI.getConnection.mockResolvedValue({ connected: false });
    const user = userEvent.setup();

    render(<JiraCard />);
    await screen.findByText(/Not connected/);

    await user.type(screen.getByLabelText("Jira site URL"), SITE);
    await user.type(screen.getByLabelText("Account email"), EMAIL);
    await user.click(screen.getByRole("button", { name: "Save connection" }));

    expect(jiraAPI.saveConnection).not.toHaveBeenCalled();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "An API token is required to connect."
    );
  });
});
