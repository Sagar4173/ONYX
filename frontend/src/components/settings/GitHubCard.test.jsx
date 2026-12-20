import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

const { mockUseGitHubIntegration } = vi.hoisted(() => ({
  mockUseGitHubIntegration: vi.fn(),
}));

vi.mock("../../hooks/useGitHubIntegration", () => ({
  useGitHubIntegration: (...args) => mockUseGitHubIntegration(...args),
}));

vi.mock("../../services/api", () => ({
  getApiErrorMessage: (error, fallback) =>
    error?.response?.data?.detail || error?.message || fallback,
}));

vi.mock("react-hot-toast", () => {
  const toastMock = Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() });
  return { default: toastMock };
});

const { default: toast } = await import("react-hot-toast");
const { GITHUB_SCOPE_DISCLOSURE } = await import("../../utils/githubIntegration");
const { default: GitHubCard } = await import("./GitHubCard");

const CONNECTION = {
  login: "octocat",
  avatar_url: "https://avatars.githubusercontent.com/u/1",
  connected_at: "2026-12-18T10:00:00Z",
  scopes: ["repo", "read:user", "offline_access"],
};

function integration(overrides = {}) {
  return {
    state: "connected",
    connection: CONNECTION,
    dependentProjects: [{ id: "proj-1", name: "Payments Service" }],
    connectMutation: { mutate: vi.fn(), isPending: false, isError: false, error: null },
    disconnectMutation: {
      mutateAsync: vi.fn().mockResolvedValue({ disconnected: true, remote_revoked: true }),
      isPending: false,
    },
    ...overrides,
  };
}

describe("GitHubCard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows a loading status while connection status is pending", () => {
    mockUseGitHubIntegration.mockReturnValue(integration({ state: "loading" }));

    render(<GitHubCard />);

    expect(screen.getByRole("status")).toHaveTextContent("Checking GitHub connection...");
  });

  it("renders explanatory text only when GitHub OAuth is not configured", () => {
    mockUseGitHubIntegration.mockReturnValue(
      integration({ state: "unconfigured", connection: null })
    );

    render(<GitHubCard />);

    expect(
      screen.getByText(/GitHub connection is not configured on this server/)
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Connect GitHub/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /Disconnect GitHub/ })).toBeNull();
  });

  it("starts the GitHub connection with the Settings return path from the disconnected state", () => {
    const connectMutation = { mutate: vi.fn(), isPending: false, isError: false, error: null };
    mockUseGitHubIntegration.mockReturnValue(
      integration({ state: "disconnected", connection: null, connectMutation })
    );

    render(<GitHubCard returnTo="/settings?tab=api" />);

    expect(screen.getByText(GITHUB_SCOPE_DISCLOSURE)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Connect GitHub" }));

    expect(connectMutation.mutate).toHaveBeenCalledWith("/settings?tab=api");
  });

  it("shows a connect error message from the mutation", () => {
    mockUseGitHubIntegration.mockReturnValue(
      integration({
        state: "disconnected",
        connection: null,
        connectMutation: {
          mutate: vi.fn(),
          isPending: false,
          isError: true,
          error: new Error("GitHub OAuth is temporarily unavailable."),
        },
      })
    );

    render(<GitHubCard />);

    expect(screen.getByRole("alert")).toHaveTextContent("GitHub OAuth is temporarily unavailable.");
  });

  it("shows connected identity, dates, scopes, read-only note, and management link", () => {
    mockUseGitHubIntegration.mockReturnValue(integration());

    render(<GitHubCard />);

    expect(screen.getByText("octocat")).toBeInTheDocument();
    expect(
      document.querySelector('img[src="https://avatars.githubusercontent.com/u/1"]')
    ).not.toBeNull();
    expect(screen.getByText("2026-12-18")).toBeInTheDocument();
    expect(screen.getByText("repo, read:user, offline_access")).toBeInTheDocument();
    expect(
      screen.getByText(/ONYX uses this connection only to inspect and read repositories/)
    ).toBeInTheDocument();
    const manageLink = screen.getByRole("link", { name: /Manage access on GitHub/ });
    expect(manageLink).toHaveAttribute("href", "https://github.com/settings/applications");
    expect(manageLink).toHaveAttribute("target", "_blank");
    expect(manageLink).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("confirms disconnect with dependent projects and reports remote revocation success", async () => {
    const disconnectMutation = {
      mutateAsync: vi.fn().mockResolvedValue({ disconnected: true, remote_revoked: true }),
      isPending: false,
    };
    mockUseGitHubIntegration.mockReturnValue(integration({ disconnectMutation }));

    render(<GitHubCard />);
    fireEvent.click(screen.getByRole("button", { name: "Disconnect GitHub" }));

    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByRole("heading", { name: "Disconnect GitHub" })).toBeInTheDocument();
    expect(within(dialog).getByText("Payments Service")).toBeInTheDocument();
    expect(within(dialog).getByText(/These projects stay configured/)).toBeInTheDocument();
    expect(disconnectMutation.mutateAsync).not.toHaveBeenCalled();

    fireEvent.click(within(dialog).getByRole("button", { name: "Disconnect GitHub" }));

    await waitFor(() => expect(disconnectMutation.mutateAsync).toHaveBeenCalledWith(true));
    expect(
      await screen.findByText("GitHub disconnected and ONYX's access was revoked at GitHub.")
    ).toBeInTheDocument();
    expect(toast.success).toHaveBeenCalledWith("GitHub disconnected.");
  });

  it("explains manual GitHub revocation when remote revocation did not succeed", async () => {
    const disconnectMutation = {
      mutateAsync: vi.fn().mockResolvedValue({ disconnected: true, remote_revoked: false }),
      isPending: false,
    };
    mockUseGitHubIntegration.mockReturnValue(integration({ disconnectMutation }));

    render(<GitHubCard />);
    fireEvent.click(screen.getByRole("button", { name: "Disconnect GitHub" }));
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", { name: "Disconnect GitHub" })
    );

    expect(
      await screen.findByText(/ONYX could not reach GitHub to revoke its grant/)
    ).toBeInTheDocument();
    expect(screen.getByText(/remove ONYX in your GitHub settings/)).toBeInTheDocument();
    expect(toast.success).not.toHaveBeenCalled();
  });

  it("shows a disconnect failure without claiming the connection was removed", async () => {
    const disconnectMutation = {
      mutateAsync: vi.fn().mockRejectedValue(new Error("GitHub disconnect failed.")),
      isPending: false,
    };
    mockUseGitHubIntegration.mockReturnValue(integration({ disconnectMutation }));

    render(<GitHubCard />);
    fireEvent.click(screen.getByRole("button", { name: "Disconnect GitHub" }));
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", { name: "Disconnect GitHub" })
    );

    expect(await screen.findByRole("alert")).toHaveTextContent("GitHub disconnect failed.");
    expect(toast.error).toHaveBeenCalledWith("GitHub disconnect failed.");
    expect(screen.queryByText(/access was revoked at GitHub/)).toBeNull();
  });

  it("offers reconnect and disconnect when reauthorization is required and says when no projects depend on it", () => {
    const connectMutation = { mutate: vi.fn(), isPending: false, isError: false, error: null };
    mockUseGitHubIntegration.mockReturnValue(
      integration({ state: "needs_reauthorization", dependentProjects: [], connectMutation })
    );

    render(<GitHubCard />);

    expect(screen.getByText("Reconnect GitHub required")).toBeInTheDocument();
    expect(
      screen.getByText(/projects using this connection will ask for reconnection/)
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reconnect GitHub" }));
    expect(connectMutation.mutate).toHaveBeenCalledWith("/settings?tab=api");

    fireEvent.click(screen.getByRole("button", { name: "Disconnect GitHub" }));
    expect(screen.getByRole("dialog")).toHaveTextContent(
      "No projects are using this connection right now."
    );
  });
});
