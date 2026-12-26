import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useParams } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { mockUseGitHubIntegration } = vi.hoisted(() => ({
  mockUseGitHubIntegration: vi.fn(),
}));

vi.mock("../../hooks/useGitHubIntegration", () => ({
  useGitHubIntegration: (...args) => mockUseGitHubIntegration(...args),
  useGitHubCallbackNotice: () => null,
}));

vi.mock("@/lib/toast", () => {
  const toast = Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() });
  return { default: toast };
});

vi.mock("../../services/api", async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    projectsAPI: {
      ...actual.projectsAPI,
      inspectRepository: vi.fn(),
      createProject: vi.fn(),
      getProjects: vi.fn(),
      updateProject: vi.fn(),
    },
    githubIntegrationAPI: {
      getStatus: vi.fn(),
      connect: vi.fn(),
      getRepositories: vi.fn(),
      disconnect: vi.fn(),
    },
  };
});

const { default: toast } = await import("@/lib/toast");
const { projectsAPI, githubIntegrationAPI } = await import("../../services/api");
const { INVALID_CREDENTIAL_COPY } = await import("../../hooks/useRepositoryInspection");
const { default: ProjectSetupForm } = await import("./ProjectSetupForm");

const QUERY = "https://github.com/acme/alpha";

const READY_PUBLIC = {
  status: "ready",
  provider: "github",
  visibility: "public",
  credential_used: "none",
  default_branch: "main",
  branches: ["main", "release"],
  branches_truncated: false,
  repository: {
    name: "alpha",
    full_name: "acme/alpha",
    description: "Alpha service",
    language: "TypeScript",
    topics: ["react"],
    is_private: false,
  },
  category_suggestion: {
    category: "web_application",
    custom_category: null,
    label: "Web Application",
    reason: "Suggested from TypeScript and topic react",
  },
};

function makeReady(overrides = {}) {
  return {
    ...READY_PUBLIC,
    ...overrides,
    repository: { ...READY_PUBLIC.repository, ...(overrides.repository || {}) },
    category_suggestion:
      "category_suggestion" in overrides
        ? overrides.category_suggestion
        : READY_PUBLIC.category_suggestion,
  };
}

function makeIntegration(overrides = {}) {
  return {
    configured: false,
    state: "unconfigured",
    connection: null,
    dependentProjects: [],
    connectMutation: { mutate: vi.fn(), isPending: false, isError: false, error: null },
    disconnectMutation: { mutate: vi.fn(), isPending: false },
    statusQuery: { refetch: vi.fn() },
    ...overrides,
  };
}

function ProjectDestination() {
  const { projectId } = useParams();
  return <h1>Project {projectId}</h1>;
}

function renderForm() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");
  const view = render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/projects/new"]}>
        <Routes>
          <Route path="/projects/new" element={<ProjectSetupForm mode="create" />} />
          <Route path="/project/:projectId" element={<ProjectDestination />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
  return { ...view, queryClient, invalidateSpy };
}

function summary() {
  return screen.getByRole("complementary", { name: "Setup Summary" });
}

async function waitForInspectCalls(count) {
  await waitFor(() => expect(projectsAPI.inspectRepository).toHaveBeenCalledTimes(count), {
    timeout: 2500,
  });
}

describe("ProjectSetupForm source step", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseGitHubIntegration.mockReturnValue(makeIntegration());
    projectsAPI.getProjects.mockResolvedValue({ data: [] });
    githubIntegrationAPI.getRepositories.mockResolvedValue({
      items: [],
      page: 1,
      has_more: false,
    });
  });

  it("hides Connect when unconfigured and inspects a manually entered URL after debounce", async () => {
    projectsAPI.inspectRepository.mockResolvedValue(makeReady());
    renderForm();

    expect(
      screen.getByText(
        "GitHub connection is not configured on this server. Enter a repository URL below."
      )
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Connect GitHub/i })).toBeNull();

    const urlInput = screen.getByLabelText("Repository URL");
    fireEvent.change(urlInput, { target: { value: "https://github.com/acme/alp" } });
    fireEvent.change(urlInput, { target: { value: QUERY } });

    expect(projectsAPI.inspectRepository).not.toHaveBeenCalled();
    expect(screen.getByText("Checking repository access...")).toBeInTheDocument();
    expect(within(summary()).getByText("Checking")).toBeInTheDocument();

    await waitForInspectCalls(1);
    expect(projectsAPI.inspectRepository).toHaveBeenCalledWith({ repository_url: QUERY });
    await waitFor(() => expect(within(summary()).getByText("acme/alpha")).toBeInTheDocument());
    expect(screen.getByText("Public", { selector: "span" })).toBeInTheDocument();
    expect(within(summary()).getByText("Public")).toBeInTheDocument();
    expect(within(summary()).getByText("main")).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Branch" })).toHaveValue("main");
  });

  it("shows the password token field only when credentials are required and verifies one token", async () => {
    projectsAPI.inspectRepository
      .mockResolvedValueOnce({
        status: "credential_required",
        reason: "authentication_required",
        provider: "github",
      })
      .mockResolvedValueOnce(
        makeReady({
          visibility: "private",
          credential_used: "explicit_token",
          repository: { is_private: true },
        })
      );
    projectsAPI.createProject.mockResolvedValue({ id: "proj-1", name: "Alpha" });
    const { invalidateSpy } = renderForm();

    fireEvent.change(screen.getByLabelText("Repository URL"), { target: { value: QUERY } });
    expect(
      await screen.findByText(
        "This repository is private or unavailable. Enter an access token to check access."
      )
    ).toBeInTheDocument();
    expect(within(summary()).getByText("Token required")).toBeInTheDocument();

    const tokenInput = screen.getByLabelText("Project access token");
    expect(tokenInput).toHaveAttribute("type", "password");
    expect(tokenInput).toHaveAttribute("autocomplete", "off");
    expect(
      screen.getByText(/fine-grained token with read access to repository contents/)
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create project" })).toBeDisabled();

    fireEvent.change(tokenInput, { target: { value: "ghp_test_secret" } });
    fireEvent.click(screen.getByRole("button", { name: "Check access" }));

    await waitForInspectCalls(2);
    expect(projectsAPI.inspectRepository).toHaveBeenLastCalledWith({
      repository_url: QUERY,
      access_token: "ghp_test_secret",
    });
    await waitFor(() => expect(within(summary()).getByText("Private")).toBeInTheDocument());
    expect(screen.getByText("Checked with access token")).toBeInTheDocument();
    expect(screen.queryByLabelText("Project access token")).toBeNull();
    expect(screen.getByLabelText("Project name")).toHaveValue("Alpha");
    expect(screen.getByLabelText("Category")).toHaveValue("web_application");

    const createButton = screen.getByRole("button", { name: "Create project" });
    await waitFor(() => expect(createButton).toBeEnabled());
    fireEvent.click(createButton);

    await waitFor(() => expect(projectsAPI.createProject).toHaveBeenCalledTimes(1));
    expect(projectsAPI.createProject).toHaveBeenCalledWith({
      name: "Alpha",
      description: "Alpha service",
      category: "web_application",
      custom_category: null,
      priority: "medium",
      tags: [],
      scan_config: {
        scan_mode: "repository",
        enabled_scanners: ["bandit", "ai-app", "detect-secrets", "safety"],
        auto_scan_on_push: false,
        scan_timeout_minutes: 60,
        dast_target_url: null,
        dast_authorized: false,
        host_audit_enabled: false,
      },
      repository: { url: QUERY, branch: "main" },
      access_token: "ghp_test_secret",
    });
    expect(await screen.findByText("Project proj-1")).toBeInTheDocument();
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
    expect(JSON.stringify(projectsAPI.createProject.mock.calls)).not.toContain(
      'ghp_test_secret","'
    );
    expect(toast.success).toHaveBeenCalledWith("Project created successfully!");
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projects"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["project"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projectAnalytics"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projectTemplates"] });
  });

  it("reports rejected tokens with actionable copy without echoing the token", async () => {
    projectsAPI.inspectRepository
      .mockResolvedValueOnce({
        status: "credential_required",
        reason: "authentication_required",
        provider: "github",
      })
      .mockResolvedValueOnce({
        status: "credential_required",
        reason: "access_denied",
        provider: "github",
      });
    renderForm();

    fireEvent.change(screen.getByLabelText("Repository URL"), { target: { value: QUERY } });
    const tokenInput = await screen.findByLabelText("Project access token");
    fireEvent.change(tokenInput, { target: { value: "ghp_bad_secret" } });
    fireEvent.click(screen.getByRole("button", { name: "Check access" }));

    await waitForInspectCalls(2);
    expect(await screen.findByText(INVALID_CREDENTIAL_COPY)).toBeInTheDocument();
    expect(screen.getByText(INVALID_CREDENTIAL_COPY)).toHaveAttribute("role", "alert");
    expect(document.body.textContent).not.toContain("ghp_bad_secret");
    expect(screen.getByRole("button", { name: "Create project" })).toBeDisabled();
  });

  it("uses generic token helper copy for non-GitHub hosts", async () => {
    const gitlabUrl = "https://gitlab.com/acme/alpha";
    projectsAPI.inspectRepository.mockResolvedValue({
      status: "credential_required",
      reason: "authentication_required",
      provider: "git",
    });
    renderForm();

    fireEvent.change(screen.getByLabelText("Repository URL"), { target: { value: gitlabUrl } });
    expect(
      await screen.findByText(
        "Enter an access token that can read this repository. ONYX encrypts saved tokens."
      )
    ).toBeInTheDocument();
    expect(screen.queryByText(/fine-grained token/)).toBeNull();
  });

  it("shows safe unreachable copy and retries on demand", async () => {
    projectsAPI.inspectRepository
      .mockResolvedValueOnce({ status: "unreachable", reason: "rate_limited" })
      .mockResolvedValueOnce(makeReady());
    renderForm();

    fireEvent.change(screen.getByLabelText("Repository URL"), { target: { value: QUERY } });
    expect(
      await screen.findByText("GitHub rate limit reached. Wait a moment and try again.")
    ).toBeInTheDocument();
    expect(within(summary()).getByText("Unreachable")).toBeInTheDocument();
    expect(screen.queryByLabelText("Project access token")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitForInspectCalls(2);
    await waitFor(() => expect(within(summary()).getByText("acme/alpha")).toBeInTheDocument());
    expect(within(summary()).getByText("Public")).toBeInTheDocument();
  });

  it("reports an expired GitHub connection with reconnect action and token field", async () => {
    const integration = makeIntegration({
      configured: true,
      state: "connected",
      connection: { login: "octocat", avatar_url: "" },
    });
    mockUseGitHubIntegration.mockReturnValue(integration);
    projectsAPI.inspectRepository.mockResolvedValue({
      status: "credential_required",
      reason: "github_reconnect_required",
      provider: "github",
    });
    renderForm();

    fireEvent.change(screen.getByLabelText("Repository URL"), { target: { value: QUERY } });
    expect(
      await screen.findByText(
        "GitHub must be reconnected or a project access token supplied to access this repository."
      )
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Project access token")).toBeInTheDocument();
    const reconnect = screen.getAllByRole("button", { name: "Reconnect GitHub" })[0];
    fireEvent.click(reconnect);
    expect(integration.connectMutation.mutate).toHaveBeenCalledWith("/projects/new");
  });

  it("fills the URL from the connected picker and creates with the GitHub connection", async () => {
    const integration = makeIntegration({
      configured: true,
      state: "connected",
      connection: { login: "octocat", avatar_url: "" },
    });
    mockUseGitHubIntegration.mockReturnValue(integration);
    githubIntegrationAPI.getRepositories.mockResolvedValue({
      items: [
        {
          id: "1",
          full_name: "acme/alpha",
          html_url: QUERY,
          description: "Alpha service",
          private: true,
          language: "TypeScript",
        },
      ],
      page: 1,
      has_more: false,
    });
    projectsAPI.inspectRepository.mockResolvedValue(
      makeReady({
        visibility: "private",
        credential_used: "github_connection",
        repository: { is_private: true },
      })
    );
    projectsAPI.createProject.mockResolvedValue({ id: "proj-2" });
    renderForm();

    fireEvent.click(screen.getByLabelText("Search loaded repositories"));
    const repoOption = await screen.findByRole("option", { name: /acme\/alpha/ });
    fireEvent.click(repoOption);
    expect(screen.getByLabelText("Repository URL")).toHaveValue(QUERY);
    expect(screen.queryByRole("listbox")).toBeNull();

    await waitForInspectCalls(1);
    expect(projectsAPI.inspectRepository).toHaveBeenCalledWith({ repository_url: QUERY });
    expect(await screen.findByText("Connected via GitHub")).toBeInTheDocument();
    expect(within(summary()).getByText("Private")).toBeInTheDocument();
    expect(screen.queryByLabelText("Project access token")).toBeNull();

    const createButton = screen.getByRole("button", { name: "Create project" });
    await waitFor(() => expect(createButton).toBeEnabled());
    fireEvent.click(createButton);

    await waitFor(() => expect(projectsAPI.createProject).toHaveBeenCalledTimes(1));
    const payload = projectsAPI.createProject.mock.calls[0][0];
    expect(payload.repository).toEqual({ url: QUERY, branch: "main" });
    expect(payload.use_github_connection).toBe(true);
    expect(payload).not.toHaveProperty("access_token");
  });

  it("clears the transient token, prior result, branch and metadata when the URL changes", async () => {
    const urlTwo = "https://github.com/acme/beta";
    const urlThree = "https://github.com/acme/gamma";
    projectsAPI.inspectRepository
      .mockResolvedValueOnce({
        status: "credential_required",
        reason: "authentication_required",
        provider: "github",
      })
      .mockResolvedValueOnce(makeReady())
      .mockResolvedValueOnce(makeReady());
    renderForm();

    fireEvent.change(screen.getByLabelText("Repository URL"), { target: { value: QUERY } });
    const tokenInput = await screen.findByLabelText("Project access token");
    fireEvent.change(tokenInput, { target: { value: "ghp_transient" } });

    fireEvent.change(screen.getByLabelText("Repository URL"), { target: { value: urlTwo } });
    expect(screen.queryByLabelText("Project access token")).toBeNull();
    expect(screen.getByText("Checking repository access...")).toBeInTheDocument();
    expect(within(summary()).getByText("Checking")).toBeInTheDocument();

    await waitForInspectCalls(2);
    expect(projectsAPI.inspectRepository).toHaveBeenLastCalledWith({ repository_url: urlTwo });
    await waitFor(() => expect(within(summary()).getByText("acme/alpha")).toBeInTheDocument());
    expect(screen.getByLabelText("Project name")).toHaveValue("Alpha");
    expect(within(summary()).getByText("main")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Repository URL"), { target: { value: urlThree } });
    expect(screen.getByLabelText("Project name")).toHaveValue("");
    expect(screen.getByLabelText("Description")).toHaveValue("");
    expect(within(summary()).getAllByText("Not selected").length).toBeGreaterThanOrEqual(2);

    await waitForInspectCalls(3);
    expect(projectsAPI.inspectRepository).toHaveBeenLastCalledWith({ repository_url: urlThree });
    for (const [payload] of projectsAPI.inspectRepository.mock.calls) {
      expect(payload).not.toHaveProperty("access_token");
      expect(payload).not.toHaveProperty("project_id");
    }
  });
});
