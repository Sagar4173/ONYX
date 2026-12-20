import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("../../services/api", async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    githubIntegrationAPI: {
      getStatus: vi.fn(),
      connect: vi.fn(),
      getRepositories: vi.fn(),
      disconnect: vi.fn(),
    },
  };
});

const { githubIntegrationAPI } = await import("../../services/api");
const { GITHUB_SCOPE_DISCLOSURE } = await import("../../utils/githubIntegration");
const { default: GitHubRepositoryPicker } = await import("./GitHubRepositoryPicker");

const REPO_ALPHA = {
  id: "1",
  full_name: "acme/alpha",
  html_url: "https://github.com/acme/alpha",
  description: "Alpha service",
  private: true,
  default_branch: "main",
  language: "TypeScript",
  archived: false,
  updated_at: "2026-12-18T00:00:00Z",
};

const REPO_BETA = {
  id: "2",
  full_name: "acme/beta",
  html_url: "https://github.com/acme/beta",
  description: "Beta tool",
  private: false,
  default_branch: "main",
  language: "Python",
  archived: true,
  updated_at: "2026-12-18T00:00:00Z",
};

function makeIntegration(overrides = {}) {
  return {
    configured: true,
    state: "connected",
    connection: {
      login: "octocat",
      avatar_url: "https://avatars.example/octocat.png",
      scopes: ["repo"],
    },
    dependentProjects: [],
    connectMutation: { mutate: vi.fn(), isPending: false, isError: false, error: null },
    disconnectMutation: { mutate: vi.fn(), isPending: false },
    statusQuery: { refetch: vi.fn() },
    ...overrides,
  };
}

function renderPicker(integration, props = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <GitHubRepositoryPicker integration={integration} {...props} />
    </QueryClientProvider>
  );
}

describe("GitHubRepositoryPicker", () => {
  beforeEach(() => vi.clearAllMocks());

  it("hides Connect and shows only explanatory text when unconfigured", () => {
    renderPicker(makeIntegration({ configured: false, state: "unconfigured", connection: null }));
    expect(
      screen.getByText(
        "GitHub connection is not configured on this server. Enter a repository URL below."
      )
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Connect GitHub/i })).toBeNull();
    expect(githubIntegrationAPI.getRepositories).not.toHaveBeenCalled();
  });

  it("shows the scope disclosure and starts connect with the return path when disconnected", () => {
    const integration = makeIntegration({ state: "disconnected", connection: null });
    renderPicker(integration, { returnTo: "/settings?tab=api" });
    expect(screen.getByText(GITHUB_SCOPE_DISCLOSURE)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Connect GitHub" }));
    expect(integration.connectMutation.mutate).toHaveBeenCalledWith("/settings?tab=api");
    expect(githubIntegrationAPI.getRepositories).not.toHaveBeenCalled();
  });

  it("names the account, marks reconnect required, and disables browsing when reauthorization is needed", () => {
    const integration = makeIntegration({ state: "needs_reauthorization" });
    renderPicker(integration);
    expect(screen.getByText("octocat")).toBeInTheDocument();
    expect(screen.getByText("Reconnect GitHub required")).toBeInTheDocument();
    expect(screen.queryByLabelText("Search loaded repositories")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Reconnect GitHub" }));
    expect(integration.connectMutation.mutate).toHaveBeenCalledWith("/projects/new");
    expect(githubIntegrationAPI.getRepositories).not.toHaveBeenCalled();
  });

  it("lists loaded repositories with visibility, language, archived state and selects metadata only", async () => {
    githubIntegrationAPI.getRepositories.mockResolvedValue({
      items: [REPO_ALPHA, REPO_BETA],
      page: 1,
      has_more: false,
    });
    const onSelect = vi.fn();
    renderPicker(makeIntegration(), { onSelect });
    const alpha = await screen.findByRole("button", { name: /acme\/alpha/ });
    expect(alpha).toHaveTextContent("Private");
    expect(alpha).toHaveTextContent("TypeScript");
    const beta = screen.getByRole("button", { name: /acme\/beta/ });
    expect(beta).toHaveTextContent("Public");
    expect(beta).toHaveTextContent("Archived");
    fireEvent.click(alpha);
    expect(onSelect).toHaveBeenCalledWith(REPO_ALPHA);
    expect(screen.queryByText(/More repositories may be available/)).toBeNull();
  });

  it("filters only loaded pages and exposes Load more while has_more is true", async () => {
    githubIntegrationAPI.getRepositories
      .mockResolvedValueOnce({ items: [REPO_ALPHA], page: 1, has_more: true })
      .mockResolvedValueOnce({ items: [REPO_BETA], page: 2, has_more: false });
    renderPicker(makeIntegration(), { onSelect: vi.fn() });
    await screen.findByRole("button", { name: /acme\/alpha/ });
    expect(githubIntegrationAPI.getRepositories).toHaveBeenCalledTimes(1);
    expect(githubIntegrationAPI.getRepositories).toHaveBeenCalledWith(1);
    expect(
      screen.getByText("More repositories may be available. Load more to see them.")
    ).toBeInTheDocument();

    const search = screen.getByLabelText("Search loaded repositories");
    fireEvent.change(search, { target: { value: "beta" } });
    expect(screen.queryByRole("button", { name: /acme\/alpha/ })).toBeNull();
    expect(screen.getByText("No loaded repositories match your search.")).toBeInTheDocument();
    expect(githubIntegrationAPI.getRepositories).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "Load more" }));
    await screen.findByRole("button", { name: /acme\/beta/ });
    expect(githubIntegrationAPI.getRepositories).toHaveBeenLastCalledWith(2);
    expect(
      screen.queryByText("More repositories may be available. Load more to see them.")
    ).toBeNull();
  });

  it("shows safe API errors and offers reconnect on 409 without leaking details", async () => {
    githubIntegrationAPI.getRepositories.mockRejectedValueOnce({
      response: { status: 409, data: { detail: "Reconnect GitHub to continue." } },
    });
    renderPicker(makeIntegration());
    expect(await screen.findByRole("alert")).toHaveTextContent("Reconnect GitHub to continue.");
    expect(screen.getByRole("button", { name: "Reconnect GitHub" })).toBeInTheDocument();
    expect(screen.queryByText(/token/i)).toBeNull();
  });
});
