import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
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
const { URL_CHANGE_CREDENTIAL_WARNING } = await import("./projectSetupHelpers");
const { default: ProjectSetupForm } = await import("./ProjectSetupForm");

const QUERY = "https://github.com/acme/payments";
const NEXT_QUERY = "https://github.com/acme/billing";
const SECRET_TOKEN = "ghp_new_secret_token";

const BASE_PROJECT = {
  id: "proj-1",
  name: "Payments Service",
  description: "Payments API",
  category: "web_application",
  custom_category: null,
  priority: "high",
  status: "active",
  tags: ["pci"],
  scan_config: {
    enabled_scanners: ["bandit", "ai-app", "detect-secrets", "safety"],
    auto_scan_on_push: false,
    scan_timeout_minutes: 60,
  },
  repository: {
    url: QUERY,
    branch: "main",
    credential_source: "none",
    has_saved_token: false,
  },
};

function ready({
  visibility = "private",
  credentialUsed = "saved_token",
  branch = "main",
  branches = ["main", "release"],
  repository = {},
  categorySuggestion = null,
} = {}) {
  return {
    status: "ready",
    provider: "github",
    visibility,
    credential_used: credentialUsed,
    default_branch: branch,
    branches,
    branches_truncated: false,
    repository: {
      name: "payments",
      full_name: "acme/payments",
      description: "Payments API",
      language: "TypeScript",
      topics: ["payments"],
      is_private: visibility === "private",
      ...repository,
    },
    category_suggestion: categorySuggestion,
  };
}

function makeIntegration(overrides = {}) {
  return {
    configured: true,
    state: "connected",
    connection: { login: "octocat", avatar_url: "" },
    dependentProjects: [],
    connectMutation: { mutate: vi.fn(), isPending: false, isError: false, error: null },
    disconnectMutation: { mutate: vi.fn(), isPending: false },
    statusQuery: { refetch: vi.fn() },
    ...overrides,
  };
}

function renderEditForm(project, { onSaved = vi.fn() } = {}) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");
  const view = render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[`/project/${project.id}?tab=settings`]}>
        <Routes>
          <Route
            path="/project/:projectId"
            element={<ProjectSetupForm mode="edit" project={project} onSaved={onSaved} />}
          />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
  return { ...view, queryClient, invalidateSpy, onSaved };
}

async function waitForInspectCalls(count) {
  await waitFor(() => expect(projectsAPI.inspectRepository).toHaveBeenCalledTimes(count), {
    timeout: 2500,
  });
}

describe("ProjectSetupForm edit mode", () => {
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

  it("saves metadata-only edits with status and no repository while inspection is pending", async () => {
    projectsAPI.inspectRepository.mockReturnValue(new Promise(() => {}));
    projectsAPI.updateProject.mockResolvedValue({
      ...BASE_PROJECT,
      name: "Payments Platform",
      status: "inactive",
    });
    const { invalidateSpy, onSaved } = renderEditForm(BASE_PROJECT);

    expect(screen.getByLabelText("Status")).toHaveValue("active");
    fireEvent.change(screen.getByLabelText("Project name"), {
      target: { value: "Payments Platform" },
    });
    fireEvent.change(screen.getByLabelText("Status"), { target: { value: "inactive" } });

    const saveButton = screen.getByRole("button", { name: "Save changes" });
    expect(saveButton).toBeEnabled();
    fireEvent.click(saveButton);

    await waitFor(() => expect(projectsAPI.updateProject).toHaveBeenCalledTimes(1));
    expect(projectsAPI.updateProject).toHaveBeenCalledWith("proj-1", {
      name: "Payments Platform",
      description: "Payments API",
      category: "web_application",
      custom_category: null,
      priority: "high",
      tags: ["pci"],
      scan_config: {
        scan_mode: "repository",
        enabled_scanners: ["bandit", "ai-app", "detect-secrets", "safety"],
        auto_scan_on_push: false,
        scan_timeout_minutes: 60,
        dast_target_url: null,
        dast_authorized: false,
        host_audit_enabled: false,
      },
      status: "inactive",
    });
    const payload = projectsAPI.updateProject.mock.calls[0][1];
    expect(payload).not.toHaveProperty("repository");
    expect(payload).not.toHaveProperty("access_token");
    expect(payload).not.toHaveProperty("use_github_connection");
    expect(payload).not.toHaveProperty("clear_credential");
    await waitFor(() =>
      expect(toast.success).toHaveBeenCalledWith("Project updated successfully!")
    );
    expect(onSaved).toHaveBeenCalledWith(expect.objectContaining({ id: "proj-1" }));
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projects"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["project"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projectAnalytics"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projectTemplates"] });
  });

  it("shows saved-token actions without a token value and removes the token explicitly", async () => {
    const project = {
      ...BASE_PROJECT,
      repository: { ...BASE_PROJECT.repository, credential_source: "token", has_saved_token: true },
    };
    projectsAPI.inspectRepository.mockResolvedValue(ready());
    projectsAPI.updateProject.mockResolvedValue({
      ...project,
      repository: { ...project.repository, credential_source: "none", has_saved_token: false },
    });
    renderEditForm(project);

    await waitForInspectCalls(1);
    expect(projectsAPI.inspectRepository).toHaveBeenCalledWith({
      repository_url: QUERY,
      project_id: "proj-1",
    });
    expect(
      await screen.findByText(
        "Token saved. ONYX never shows a saved token; it is encrypted on the server."
      )
    ).toBeInTheDocument();
    expect(screen.getByText("Private", { selector: "span" })).toBeInTheDocument();
    expect(screen.getByText("Checked with saved project token")).toBeInTheDocument();
    expect(screen.queryByLabelText("Project access token")).toBeNull();
    expect(screen.getByRole("button", { name: "Keep saved token" })).toHaveAttribute(
      "aria-pressed",
      "true"
    );

    fireEvent.click(screen.getByRole("button", { name: "Remove" }));
    expect(screen.getByText("The saved token will be removed when you save.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove" })).toHaveAttribute("aria-pressed", "true");

    const saveButton = screen.getByRole("button", { name: "Save changes" });
    await waitFor(() => expect(saveButton).toBeEnabled());
    fireEvent.click(saveButton);

    await waitFor(() => expect(projectsAPI.updateProject).toHaveBeenCalledTimes(1));
    const payload = projectsAPI.updateProject.mock.calls[0][1];
    expect(payload.clear_credential).toBe(true);
    expect(payload).not.toHaveProperty("access_token");
    expect(payload).not.toHaveProperty("use_github_connection");
    expect(payload).not.toHaveProperty("repository");
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
  });

  it("replaces a saved token only after the new token is checked successfully", async () => {
    const project = {
      ...BASE_PROJECT,
      repository: { ...BASE_PROJECT.repository, credential_source: "token", has_saved_token: true },
    };
    projectsAPI.inspectRepository
      .mockResolvedValueOnce(ready())
      .mockResolvedValueOnce(ready({ credentialUsed: "explicit_token" }));
    projectsAPI.updateProject.mockResolvedValue(project);
    renderEditForm(project);

    await waitForInspectCalls(1);
    await screen.findByText(/Token saved/);
    fireEvent.click(screen.getByRole("button", { name: "Replace token" }));

    const tokenInput = screen.getByLabelText("Project access token");
    expect(tokenInput).toHaveAttribute("type", "password");
    expect(tokenInput).toHaveValue("");
    expect(
      screen.getByText("Enter a new token below, then check access before saving.")
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save changes" })).toBeDisabled();
    expect(
      within(document.getElementById("setup-missing-requirements")).getByText(
        "Enter an access token."
      )
    ).toBeInTheDocument();

    fireEvent.change(tokenInput, { target: { value: SECRET_TOKEN } });
    expect(screen.getByRole("button", { name: "Save changes" })).toBeDisabled();
    expect(
      within(document.getElementById("setup-missing-requirements")).getByText(
        "Check the access token before saving."
      )
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Check access" }));

    await waitForInspectCalls(2);
    expect(projectsAPI.inspectRepository).toHaveBeenLastCalledWith({
      repository_url: QUERY,
      project_id: "proj-1",
      access_token: SECRET_TOKEN,
    });
    expect(await screen.findByText("Checked with access token")).toBeInTheDocument();
    expect(screen.queryByLabelText("Project access token")).toBeNull();
    expect(document.body.textContent).not.toContain(SECRET_TOKEN);

    const saveButton = screen.getByRole("button", { name: "Save changes" });
    await waitFor(() => expect(saveButton).toBeEnabled());
    fireEvent.click(saveButton);

    await waitFor(() => expect(projectsAPI.updateProject).toHaveBeenCalledTimes(1));
    const payload = projectsAPI.updateProject.mock.calls[0][1];
    expect(payload.access_token).toBe(SECRET_TOKEN);
    expect(payload).not.toHaveProperty("clear_credential");
    expect(payload).not.toHaveProperty("use_github_connection");
    expect(payload).not.toHaveProperty("repository");
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
  });

  it("switches a saved-token project to the GitHub connection without duplicating controls", async () => {
    const project = {
      ...BASE_PROJECT,
      repository: { ...BASE_PROJECT.repository, credential_source: "token", has_saved_token: true },
    };
    projectsAPI.inspectRepository.mockResolvedValue(ready());
    projectsAPI.updateProject.mockResolvedValue({
      ...project,
      repository: {
        ...project.repository,
        credential_source: "github_connection",
        has_saved_token: false,
      },
    });
    renderEditForm(project);

    await waitForInspectCalls(1);
    await screen.findByText(/Token saved/);
    fireEvent.click(screen.getByRole("button", { name: "Use GitHub connection" }));

    const status = screen.getByText(
      "This project will use your GitHub connection instead of the saved token when you save."
    );
    expect(status).toHaveAttribute("role", "status");
    expect(
      screen.getAllByText(
        "This project will use your GitHub connection instead of the saved token when you save."
      )
    ).toHaveLength(1);
    expect(screen.queryByRole("button", { name: "Use GitHub connection" })).toBeNull();

    const saveButton = screen.getByRole("button", { name: "Save changes" });
    await waitFor(() => expect(saveButton).toBeEnabled());
    fireEvent.click(saveButton);

    await waitFor(() => expect(projectsAPI.updateProject).toHaveBeenCalledTimes(1));
    const payload = projectsAPI.updateProject.mock.calls[0][1];
    expect(payload.use_github_connection).toBe(true);
    expect(payload).not.toHaveProperty("access_token");
    expect(payload).not.toHaveProperty("clear_credential");
    expect(payload).not.toHaveProperty("repository");
  });

  it("shows a saved GitHub connection once and removes it with clear_credential", async () => {
    const project = {
      ...BASE_PROJECT,
      repository: {
        ...BASE_PROJECT.repository,
        credential_source: "github_connection",
        has_saved_token: false,
      },
    };
    projectsAPI.inspectRepository.mockResolvedValue(ready({ credentialUsed: "github_connection" }));
    projectsAPI.updateProject.mockResolvedValue(project);
    renderEditForm(project);

    await waitForInspectCalls(1);
    expect(
      await screen.findByText(
        "Using your GitHub connection. ONYX uses it only to read this repository."
      )
    ).toBeInTheDocument();
    expect(screen.getByText("Connected via GitHub")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Use GitHub connection" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Keep saved token" })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Remove credential" }));
    expect(
      screen.getByText(
        "The GitHub connection credential will be removed from this project when you save."
      )
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Keep connection" })).toBeInTheDocument();

    const saveButton = screen.getByRole("button", { name: "Save changes" });
    await waitFor(() => expect(saveButton).toBeEnabled());
    fireEvent.click(saveButton);

    await waitFor(() => expect(projectsAPI.updateProject).toHaveBeenCalledTimes(1));
    const payload = projectsAPI.updateProject.mock.calls[0][1];
    expect(payload.clear_credential).toBe(true);
    expect(payload).not.toHaveProperty("access_token");
    expect(payload).not.toHaveProperty("use_github_connection");
    expect(payload).not.toHaveProperty("repository");
  });

  it("warns on URL change, re-inspects project access, and sends repository-only payload", async () => {
    const project = {
      ...BASE_PROJECT,
      repository: { ...BASE_PROJECT.repository, credential_source: "token", has_saved_token: true },
    };
    projectsAPI.inspectRepository.mockResolvedValueOnce(ready()).mockResolvedValueOnce(
      ready({
        visibility: "public",
        credentialUsed: "none",
        branch: "develop",
        branches: ["develop", "main"],
        repository: {
          name: "billing",
          full_name: "acme/billing",
          description: "Billing API",
          is_private: false,
        },
      })
    );
    projectsAPI.updateProject.mockResolvedValue({
      ...project,
      repository: { url: NEXT_QUERY, branch: "develop", credential_source: "none" },
    });
    renderEditForm(project);

    await waitForInspectCalls(1);
    await screen.findByText(/Token saved/);
    expect(screen.queryByText(URL_CHANGE_CREDENTIAL_WARNING)).toBeNull();

    fireEvent.change(screen.getByLabelText("Repository URL"), {
      target: { value: NEXT_QUERY },
    });
    expect(screen.getByText(URL_CHANGE_CREDENTIAL_WARNING)).toHaveAttribute("role", "status");
    expect(screen.queryByText(/Token saved/)).toBeNull();
    expect(screen.queryByLabelText("Project access token")).toBeNull();
    expect(screen.getByText("Checking repository access...")).toBeInTheDocument();
    expect(
      within(screen.getByRole("complementary", { name: "Setup Summary" })).getByText("Checking")
    ).toBeInTheDocument();

    await waitForInspectCalls(2);
    expect(projectsAPI.inspectRepository).toHaveBeenLastCalledWith({
      repository_url: NEXT_QUERY,
      project_id: "proj-1",
    });
    const branch = await screen.findByRole("combobox", { name: "Branch" });
    await waitFor(() => expect(branch).toHaveValue("develop"));
    expect(screen.getByLabelText("Project name")).toHaveValue("Payments Service");
    expect(screen.getByLabelText("Category")).toHaveValue("web_application");
    expect(
      within(screen.getByRole("complementary", { name: "Setup Summary" })).getByText("acme/billing")
    ).toBeInTheDocument();

    const saveButton = screen.getByRole("button", { name: "Save changes" });
    await waitFor(() => expect(saveButton).toBeEnabled());
    fireEvent.click(saveButton);

    await waitFor(() => expect(projectsAPI.updateProject).toHaveBeenCalledTimes(1));
    expect(projectsAPI.updateProject).toHaveBeenCalledWith("proj-1", {
      name: "Payments Service",
      description: "Payments API",
      category: "web_application",
      custom_category: null,
      priority: "high",
      tags: ["pci"],
      scan_config: {
        scan_mode: "repository",
        enabled_scanners: ["bandit", "ai-app", "detect-secrets", "safety"],
        auto_scan_on_push: false,
        scan_timeout_minutes: 60,
        dast_target_url: null,
        dast_authorized: false,
        host_audit_enabled: false,
      },
      status: "active",
      repository: { url: NEXT_QUERY, branch: "develop" },
    });
    const payload = projectsAPI.updateProject.mock.calls[0][1];
    expect(payload).not.toHaveProperty("access_token");
    expect(payload).not.toHaveProperty("use_github_connection");
    expect(payload).not.toHaveProperty("clear_credential");
  });

  it("keeps the saved category and only applies an edit suggestion on demand", async () => {
    projectsAPI.inspectRepository.mockResolvedValue(
      ready({
        visibility: "public",
        credentialUsed: "none",
        categorySuggestion: {
          category: "api_service",
          custom_category: null,
          label: "API Service",
          reason: "Suggested from topic api",
        },
      })
    );
    projectsAPI.updateProject.mockResolvedValue({
      ...BASE_PROJECT,
      category: "api_service",
    });
    renderEditForm(BASE_PROJECT);

    await waitForInspectCalls(1);
    const category = screen.getByLabelText("Category");
    expect(await screen.findByText(/Suggested:/)).toHaveTextContent(
      "Suggested: API Service — Suggested from topic api"
    );
    expect(category).toHaveValue("web_application");

    fireEvent.click(screen.getByRole("button", { name: "Use suggestion" }));
    expect(category).toHaveValue("api_service");
    expect(screen.queryByText(/Suggested:/)).toBeNull();

    const saveButton = screen.getByRole("button", { name: "Save changes" });
    await waitFor(() => expect(saveButton).toBeEnabled());
    fireEvent.click(saveButton);

    await waitFor(() => expect(projectsAPI.updateProject).toHaveBeenCalledTimes(1));
    const payload = projectsAPI.updateProject.mock.calls[0][1];
    expect(payload.category).toBe("api_service");
    expect(payload.custom_category).toBeNull();
    expect(payload).not.toHaveProperty("repository");
  });
});
