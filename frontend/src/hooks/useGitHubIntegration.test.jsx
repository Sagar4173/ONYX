import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, useLocation } from "react-router-dom";

vi.mock("../services/api", async (importOriginal) => {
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

const { githubIntegrationAPI } = await import("../services/api");
const { useGitHubIntegration, useGitHubCallbackNotice } = await import("./useGitHubIntegration");

function makeWrapper(initialEntries = ["/projects/new"]) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return function Wrapper({ children }) {
    return (
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={initialEntries}>{children}</MemoryRouter>
      </QueryClientProvider>
    );
  };
}

const CONNECTED = {
  configured: true,
  state: "connected",
  connection: { login: "octocat", avatar_url: "https://avatars.example/u", scopes: ["repo"] },
  dependent_projects: [{ id: "p1", name: "Web App" }],
};

describe("useGitHubIntegration", () => {
  beforeEach(() => vi.clearAllMocks());

  it("derives configured connected state and dependent projects", async () => {
    githubIntegrationAPI.getStatus.mockResolvedValue(CONNECTED);
    const { result } = renderHook(() => useGitHubIntegration(), { wrapper: makeWrapper() });
    await waitFor(() => expect(result.current.state).toBe("connected"));
    expect(result.current.configured).toBe(true);
    expect(result.current.connection.login).toBe("octocat");
    expect(result.current.dependentProjects).toEqual([{ id: "p1", name: "Web App" }]);
  });

  it("reports unconfigured status without connection data", async () => {
    githubIntegrationAPI.getStatus.mockResolvedValue({
      configured: false,
      state: "disconnected",
      connection: null,
      dependent_projects: [],
    });
    const { result } = renderHook(() => useGitHubIntegration(), { wrapper: makeWrapper() });
    await waitFor(() => expect(result.current.state).toBe("unconfigured"));
    expect(result.current.configured).toBe(false);
  });

  it("starts connect and redirects to the returned authorize URL", async () => {
    githubIntegrationAPI.getStatus.mockResolvedValue({ configured: true, state: "disconnected" });
    githubIntegrationAPI.connect.mockResolvedValue({
      authorize_url: "https://github.com/login/oauth/authorize?x=1",
    });
    const redirect = vi.fn();
    const { result } = renderHook(() => useGitHubIntegration({ redirect }), {
      wrapper: makeWrapper(),
    });
    await waitFor(() => expect(result.current.status).toBeTruthy());
    await act(async () => {
      await result.current.connectMutation.mutateAsync("/projects/new");
    });
    expect(githubIntegrationAPI.connect).toHaveBeenCalledWith("/projects/new");
    expect(redirect).toHaveBeenCalledWith("https://github.com/login/oauth/authorize?x=1");
  });

  it("disconnects with confirmation and refetches status", async () => {
    githubIntegrationAPI.getStatus.mockResolvedValue(CONNECTED);
    githubIntegrationAPI.disconnect.mockResolvedValue({
      disconnected: true,
      remote_revoked: false,
    });
    const { result } = renderHook(() => useGitHubIntegration(), { wrapper: makeWrapper() });
    await waitFor(() => expect(result.current.state).toBe("connected"));
    await act(async () => {
      await result.current.disconnectMutation.mutateAsync(true);
    });
    expect(githubIntegrationAPI.disconnect).toHaveBeenCalledWith(true);
    await waitFor(() => expect(githubIntegrationAPI.getStatus).toHaveBeenCalledTimes(2));
  });
});

describe("useGitHubCallbackNotice", () => {
  it("returns the safe notice and strips callback query params while preserving other params", async () => {
    function Harness() {
      const notice = useGitHubCallbackNotice();
      const location = useLocation();
      return (
        <div>
          <span data-testid="notice">{notice?.code || "none"}</span>
          <span data-testid="search">{location.search}</span>
        </div>
      );
    }
    githubIntegrationAPI.getStatus.mockResolvedValue({ configured: true, state: "connected" });
    const wrapper = makeWrapper(["/projects/new?github=error&code=access_denied&tab=api"]);
    const { getByTestId } = (await import("@testing-library/react")).render(<Harness />, {
      wrapper,
    });
    await waitFor(() => expect(getByTestId("notice").textContent).toBe("access_denied"));
    await waitFor(() => expect(getByTestId("search").textContent).toBe("?tab=api"));
  });
});
