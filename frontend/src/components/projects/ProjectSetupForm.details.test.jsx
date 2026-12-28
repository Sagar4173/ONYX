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
const { projectsAPI } = await import("../../services/api");
const { CUSTOM_CATEGORY_SELECT_VALUE } = await import("../../utils/projectCategory");
const { EMPTY_REPOSITORY_MESSAGE } = await import("./projectSetupHelpers");
const { default: ProjectSetupForm } = await import("./ProjectSetupForm");

const QUERY = "https://github.com/acme/alpha";

function makeReady(overrides = {}) {
  return {
    status: "ready",
    provider: "github",
    visibility: "public",
    credential_used: "none",
    default_branch: "main",
    branches: ["main", "release"],
    branches_truncated: false,
    repository: {
      name: "payments-service",
      full_name: "acme/payments-service",
      description: "Payments API",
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
    ...overrides,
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

async function inspectUrl(url = QUERY) {
  fireEvent.change(screen.getByLabelText("Repository URL"), { target: { value: url } });
  await waitFor(() => expect(projectsAPI.inspectRepository).toHaveBeenCalled(), {
    timeout: 2500,
  });
}

const tick = () => new Promise((resolve) => setTimeout(resolve, 20));

describe("ProjectSetupForm details and scanning", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseGitHubIntegration.mockReturnValue(makeIntegration());
    projectsAPI.getProjects.mockResolvedValue({ data: [] });
  });

  it("renders numbered sections, associated labels, sticky summary and missing requirements", () => {
    renderForm();

    expect(screen.getByRole("heading", { level: 2, name: "Scan mode" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Source" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Project details" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Scanning" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Setup Summary" })).toBeInTheDocument();
    expect(summary()).toHaveClass("xl:sticky");
    expect(summary().closest("form")).toHaveClass("xl:grid-cols-[minmax(0,1fr)_320px]");

    expect(screen.getByLabelText("Repository URL")).toBeInTheDocument();
    expect(screen.getByLabelText("Project name")).toBeInTheDocument();
    expect(screen.getByLabelText("Description")).toBeInTheDocument();
    expect(screen.getByLabelText("Category")).toBeInTheDocument();
    expect(screen.getByLabelText("Priority")).toBeInTheDocument();
    expect(screen.getByLabelText("Tags")).toBeInTheDocument();
    expect(screen.queryByLabelText("Status")).toBeNull();

    for (const scanner of ["Bandit", "AI App Security", "detect-secrets", "Safety"]) {
      expect(screen.getByRole("checkbox", { name: scanner })).toBeChecked();
    }
    for (const scanner of ["Nuclei", "OWASP ZAP", "Lynis"]) {
      expect(screen.queryByRole("checkbox", { name: scanner })).toBeNull();
    }
    expect(screen.getByRole("radio", { name: /Repository Scan/ })).toBeChecked();
    expect(screen.getByRole("button", { name: "Create project" })).toBeDisabled();
    const missing = document.getElementById("setup-missing-requirements");
    expect(missing).toHaveAttribute("aria-live", "polite");
    expect(missing).toHaveTextContent("Project name is required.");
    expect(missing).toHaveTextContent("Repository URL is required.");
    expect(missing).toHaveTextContent("Choose a category.");
    expect(within(summary()).getAllByText("Not selected").length).toBeGreaterThanOrEqual(4);
    expect(within(summary()).getByText("4 of 14 enabled")).toBeInTheDocument();

    const text = document.body.textContent;
    expect(text).not.toContain("scan_paths");
    expect(text).not.toContain("exclude_paths");
    expect(text).not.toContain("scan_schedule");
    expect(screen.queryByLabelText(/scan paths/i)).toBeNull();
    expect(screen.queryByLabelText(/exclude paths/i)).toBeNull();
    expect(screen.queryByLabelText(/scan schedule/i)).toBeNull();
  });

  it("prefills metadata only while pristine and clears pristine values when the URL is cleared", async () => {
    const readyTwo = makeReady({
      repository: {
        name: "inventory-service",
        full_name: "acme/inventory-service",
        description: "Inventory service",
        language: "Python",
        topics: [],
        is_private: false,
      },
      category_suggestion: null,
    });
    projectsAPI.inspectRepository
      .mockResolvedValueOnce(makeReady())
      .mockResolvedValueOnce(makeReady())
      .mockResolvedValueOnce(readyTwo);
    renderForm();

    await inspectUrl();
    const nameInput = screen.getByLabelText("Project name");
    const descriptionInput = screen.getByLabelText("Description");
    await waitFor(() => expect(nameInput).toHaveValue("Payments Service"));
    expect(descriptionInput).toHaveValue("Payments API");
    expect(within(summary()).getByText("acme/payments-service")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Repository URL"), { target: { value: "" } });
    await waitFor(() => expect(nameInput).toHaveValue(""));
    expect(descriptionInput).toHaveValue("");
    expect(
      within(summary()).getAllByText("Not selected", { selector: "dd" }).length
    ).toBeGreaterThanOrEqual(4);

    await inspectUrl();
    await waitFor(() => expect(nameInput).toHaveValue("Payments Service"));
    await waitFor(() => expect(descriptionInput).toHaveValue("Payments API"));

    fireEvent.change(nameInput, { target: { value: "Custom Name" } });
    fireEvent.change(descriptionInput, { target: { value: "Custom description" } });
    await inspectUrl("https://github.com/acme/inventory-service");
    await waitFor(() =>
      expect(projectsAPI.inspectRepository).toHaveBeenLastCalledWith({
        repository_url: "https://github.com/acme/inventory-service",
      })
    );
    await tick();
    await waitFor(() =>
      expect(within(summary()).getByText("acme/inventory-service")).toBeInTheDocument()
    );
    expect(nameInput).toHaveValue("Custom Name");
    expect(descriptionInput).toHaveValue("Custom description");
  });

  it("applies a category suggestion only while untouched and keeps category changes untouched by later suggestions", async () => {
    projectsAPI.inspectRepository.mockResolvedValueOnce(makeReady()).mockResolvedValueOnce(
      makeReady({
        repository: {
          name: "mobile-app",
          full_name: "acme/mobile-app",
          description: "Mobile client",
          language: "Swift",
          topics: [],
          is_private: false,
        },
        category_suggestion: {
          category: "mobile_application",
          custom_category: null,
          label: "Mobile Application",
          reason: "Suggested from Swift",
        },
      })
    );
    renderForm();

    await inspectUrl();
    const category = screen.getByLabelText("Category");
    await waitFor(() => expect(category).toHaveValue("web_application"));
    expect(within(summary()).getByText("Web Application")).toBeInTheDocument();
    expect(screen.getByText("Suggested from TypeScript and topic react")).toBeInTheDocument();

    const changeButton = screen.getByRole("button", { name: "Change" });
    fireEvent.click(changeButton);
    expect(category).toHaveFocus();

    fireEvent.change(category, { target: { value: "api_service" } });
    expect(within(summary()).getByText("API Service")).toBeInTheDocument();
    expect(screen.queryByText("Suggested from TypeScript and topic react")).toBeNull();

    await inspectUrl("https://github.com/acme/mobile-app");
    await waitFor(() => expect(within(summary()).getByText("acme/mobile-app")).toBeInTheDocument());
    expect(category).toHaveValue("api_service");
    expect(screen.queryByText("Suggested from Swift")).toBeNull();
  });

  it("leaves category unset when no suggestion is returned and does not silently choose Other", async () => {
    projectsAPI.inspectRepository.mockResolvedValue(makeReady({ category_suggestion: null }));
    renderForm();

    await inspectUrl();
    await waitFor(() =>
      expect(within(summary()).getByText("acme/payments-service")).toBeInTheDocument()
    );
    expect(screen.getByLabelText("Category")).toHaveValue("");
    expect(within(summary()).getByText("Not selected", { selector: "dd" })).toBeInTheDocument();
    expect(
      within(document.getElementById("setup-missing-requirements")).getByText("Choose a category.")
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create project" })).toBeDisabled();
  });

  it("validates custom categories, offers deduplicated suggestions, and stays mutually exclusive", async () => {
    projectsAPI.getProjects.mockResolvedValue({
      data: [
        { custom_category: "Payments" },
        { custom_category: "payments" },
        { custom_category: "Compliance" },
        { custom_category: 42 },
      ],
    });
    renderForm();

    await waitFor(() => expect(projectsAPI.getProjects).toHaveBeenCalled());
    const category = screen.getByLabelText("Category");
    fireEvent.change(category, { target: { value: CUSTOM_CATEGORY_SELECT_VALUE } });

    const customInput = screen.getByLabelText("Custom category");
    expect(customInput).not.toHaveAttribute("aria-invalid");
    await waitFor(() => {
      const options = Array.from(
        document.querySelectorAll("#custom-category-suggestions option")
      ).map((option) => option.value);
      expect(options).toEqual(["Compliance", "Payments"]);
    });

    fireEvent.blur(customInput);
    expect(document.getElementById("custom-category-error")).toHaveTextContent(
      "Enter a custom category (1-50 characters)."
    );
    expect(customInput).toHaveAttribute("aria-invalid", "true");
    expect(customInput).toHaveAttribute("aria-describedby", "custom-category-error");

    fireEvent.change(customInput, { target: { value: "Pay\u0001ments" } });
    expect(document.getElementById("custom-category-error")).toHaveTextContent(
      "Custom category must be 1-50 characters without control characters."
    );
    expect(customInput).toHaveAttribute("aria-invalid", "true");

    fireEvent.change(customInput, { target: { value: "  Payment   Gateway  " } });
    expect(summary()).toHaveTextContent("Payment Gateway");
    expect(document.getElementById("custom-category-error")).toBeNull();
    expect(customInput).not.toHaveAttribute("aria-invalid");

    fireEvent.change(category, { target: { value: "library" } });
    expect(screen.queryByLabelText("Custom category")).toBeNull();
    expect(within(summary()).getByText("Library/Package")).toBeInTheDocument();
  });

  it("handles scanner toggles, category independence and advanced scan fields", async () => {
    renderForm();

    const bandit = screen.getByRole("checkbox", { name: "Bandit" });
    const secrets = screen.getByRole("checkbox", { name: "detect-secrets" });
    const safety = screen.getByRole("checkbox", { name: "Safety" });
    fireEvent.change(screen.getByLabelText("Category"), { target: { value: "infrastructure" } });
    expect(bandit).toBeChecked();
    expect(secrets).toBeChecked();
    expect(safety).toBeChecked();
    expect(within(summary()).getByText("4 of 14 enabled")).toBeInTheDocument();

    fireEvent.click(secrets);
    expect(bandit).toBeChecked();
    expect(secrets).not.toBeChecked();
    expect(safety).toBeChecked();
    expect(within(summary()).getByText("3 of 14 enabled")).toBeInTheDocument();

    fireEvent.click(bandit);
    fireEvent.click(safety);
    // AI App Security remains checked after removing the other three defaults.
    fireEvent.click(screen.getByRole("checkbox", { name: "AI App Security" }));
    expect(within(summary()).getByText("0 of 14 enabled")).toBeInTheDocument();
    expect(
      within(document.getElementById("setup-missing-requirements")).getByText(
        "Enable at least one scanner."
      )
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("checkbox", { name: "Bandit" }));
    expect(within(summary()).getByText("1 of 14 enabled")).toBeInTheDocument();

    expect(screen.queryByLabelText("Auto-scan on push")).toBeNull();
    expect(screen.queryByLabelText("Scan timeout (minutes)")).toBeNull();
    const advanced = screen.getByRole("button", { name: /Advanced/ });
    fireEvent.click(advanced);
    expect(advanced).toHaveAttribute("aria-expanded", "true");

    const autoScan = screen.getByRole("checkbox", { name: "Auto-scan on push" });
    expect(autoScan).not.toBeChecked();
    expect(
      screen.getByText(
        "Starts a post-push cloud scan when ONYX receives a repository push webhook. It is not a pre-push gate; use onyx hooks install locally for pre-push checks."
      )
    ).toBeInTheDocument();
    const timeout = screen.getByLabelText("Scan timeout (minutes)");
    expect(timeout).toHaveValue(60);
    expect(timeout).toHaveAttribute("min", "5");
    expect(timeout).toHaveAttribute("max", "180");
    expect(
      screen.getByText("Allowed range: 5-180 minutes. Default is 60 minutes.")
    ).toBeInTheDocument();

    fireEvent.change(timeout, { target: { value: "200" } });
    expect(timeout).toHaveAttribute("aria-invalid", "true");
    expect(
      within(document.getElementById("setup-missing-requirements")).getByText(
        "Scan timeout must be between 5 and 180 minutes."
      )
    ).toBeInTheDocument();
    fireEvent.change(timeout, { target: { value: "30" } });
    expect(timeout).not.toHaveAttribute("aria-invalid");
    expect(
      within(document.getElementById("setup-missing-requirements")).queryByText(
        "Scan timeout must be between 5 and 180 minutes."
      )
    ).toBeNull();

    fireEvent.click(autoScan);
    expect(autoScan).toBeChecked();
    fireEvent.click(advanced);
    expect(screen.queryByLabelText("Auto-scan on push")).toBeNull();
  });

  it("adds and removes tag chips with duplicate protection", () => {
    renderForm();
    const tagInput = screen.getByLabelText("Tags");
    fireEvent.change(tagInput, { target: { value: "payments" } });
    fireEvent.click(screen.getByRole("button", { name: "Add tag" }));
    const tagList = screen.getByRole("list", { name: "Project tags" });
    expect(tagList).toHaveTextContent("payments");
    expect(tagInput).toHaveValue("");

    fireEvent.change(tagInput, { target: { value: "payments" } });
    fireEvent.keyDown(tagInput, { key: "Enter" });
    expect(within(tagList).getAllByRole("listitem")).toHaveLength(1);

    fireEvent.change(tagInput, { target: { value: "pci" } });
    fireEvent.keyDown(tagInput, { key: "Enter" });
    expect(within(tagList).getAllByRole("listitem")).toHaveLength(2);
    expect(tagInput).toHaveValue("");

    fireEvent.click(screen.getByRole("button", { name: "Remove tag payments" }));
    expect(screen.queryByText("payments")).toBeNull();
    expect(screen.getByText("pci")).toBeInTheDocument();
  });

  it("submits the complete create payload, invalidates queries and navigates to the project", async () => {
    projectsAPI.inspectRepository.mockResolvedValue(makeReady());
    projectsAPI.createProject.mockResolvedValue({ id: "proj-9" });
    const { invalidateSpy } = renderForm();

    await inspectUrl();
    const nameInput = screen.getByLabelText("Project name");
    await waitFor(() => expect(nameInput).toHaveValue("Payments Service"));

    fireEvent.change(screen.getByLabelText("Priority"), { target: { value: "high" } });
    fireEvent.change(screen.getByLabelText("Tags"), { target: { value: "payments" } });
    fireEvent.keyDown(screen.getByLabelText("Tags"), { key: "Enter" });

    fireEvent.focus(screen.getByRole("combobox", { name: "Branch" }));
    const releaseOption = screen.getByRole("option", { name: /release/ });
    fireEvent.click(releaseOption);
    expect(within(summary()).getByText("release")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Advanced/ }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Auto-scan on push" }));
    fireEvent.change(screen.getByLabelText("Scan timeout (minutes)"), {
      target: { value: "45" },
    });
    fireEvent.click(screen.getByRole("checkbox", { name: "Bandit" }));

    const createButton = screen.getByRole("button", { name: "Create project" });
    await waitFor(() => expect(createButton).toBeEnabled());
    fireEvent.click(createButton);

    await waitFor(() => expect(projectsAPI.createProject).toHaveBeenCalledTimes(1));
    expect(projectsAPI.createProject).toHaveBeenCalledWith({
      name: "Payments Service",
      description: "Payments API",
      category: "web_application",
      custom_category: null,
      priority: "high",
      tags: ["payments"],
      scan_config: {
        scan_mode: "repository",
        enabled_scanners: ["ai-app", "detect-secrets", "safety"],
        auto_scan_on_push: true,
        scan_timeout_minutes: 45,
        dast_target_url: null,
        dast_authorized: false,
        host_audit_enabled: false,
      },
      repository: { url: QUERY, branch: "release" },
    });
    const payload = projectsAPI.createProject.mock.calls[0][0];
    expect(payload).not.toHaveProperty("access_token");
    expect(payload).not.toHaveProperty("use_github_connection");
    expect(await screen.findByText("Project proj-9")).toBeInTheDocument();
    expect(toast.success).toHaveBeenCalledWith("Project created successfully!");
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projects"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["project"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projectAnalytics"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projectTemplates"] });
  });

  it("requires an authorized DAST target and explicit host-audit opt-in before saving", async () => {
    projectsAPI.inspectRepository.mockResolvedValue(makeReady());
    projectsAPI.createProject.mockResolvedValue({ id: "proj-advanced" });
    renderForm();

    await inspectUrl();
    await waitFor(() =>
      expect(screen.getByLabelText("Project name")).toHaveValue("Payments Service")
    );
    const createButton = screen.getByRole("button", { name: "Create project" });
    await waitFor(() => expect(createButton).toBeEnabled());
    expect(screen.queryByLabelText("Authorized target URL")).toBeNull();

    fireEvent.click(screen.getByRole("radio", { name: /Full Security Assessment/ }));
    expect(screen.getByRole("checkbox", { name: "Nuclei" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "OWASP ZAP" })).toBeChecked();
    const targetInput = screen.getByLabelText("Authorized target URL");
    expect(targetInput).toHaveAttribute("placeholder", "https://staging.yourdomain.com");
    expect(createButton).toBeDisabled();
    expect(
      within(document.getElementById("setup-missing-requirements")).getByText(
        "Enter a public http(s) web app URL for the authorized target."
      )
    ).toBeInTheDocument();
    expect(
      within(document.getElementById("dast-target-url-help")).getByText(
        /Not your GitHub repository URL/
      )
    ).toBeInTheDocument();

    fireEvent.change(targetInput, { target: { value: "ftp://staging.example.com" } });
    expect(createButton).toBeDisabled();
    fireEvent.change(targetInput, { target: { value: "https://user:secret@staging.example.com" } });
    expect(createButton).toBeDisabled();

    fireEvent.change(targetInput, { target: { value: "https://staging.example.com/app" } });
    expect(createButton).toBeDisabled();
    expect(
      within(document.getElementById("setup-missing-requirements")).getByText(
        "Confirm you own the target or have explicit permission to test it before running DAST."
      )
    ).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("checkbox", { name: "Confirm target ownership or authorization" })
    );
    await waitFor(() => expect(createButton).toBeEnabled());

    fireEvent.change(targetInput, { target: { value: "https://staging.example.com/v2" } });
    expect(createButton).toBeDisabled();
    expect(
      screen.getByRole("checkbox", { name: "Confirm target ownership or authorization" })
    ).not.toBeChecked();
    fireEvent.click(
      screen.getByRole("checkbox", { name: "Confirm target ownership or authorization" })
    );
    await waitFor(() => expect(createButton).toBeEnabled());

    fireEvent.click(screen.getByRole("checkbox", { name: "Lynis" }));
    const hostAudit = screen.getByRole("checkbox", { name: "Allow Lynis host audit" });
    expect(hostAudit).not.toBeChecked();
    expect(createButton).toBeDisabled();
    expect(
      screen.getByText(/Host-level audit permission — required because Lynis is checked/)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Lynis checks the operating system of the ONYX server/)
    ).toBeInTheDocument();
    expect(
      within(document.getElementById("setup-missing-requirements")).getByText(
        "Confirm the Lynis host-audit opt-in to run Lynis, or uncheck Lynis."
      )
    ).toBeInTheDocument();

    fireEvent.click(hostAudit);
    await waitFor(() => expect(createButton).toBeEnabled());

    // Removing Lynis clears the explicit host-audit opt-in and requires re-opting in.
    fireEvent.click(screen.getByRole("checkbox", { name: "Lynis" }));
    expect(screen.queryByRole("checkbox", { name: "Allow Lynis host audit" })).toBeNull();
    fireEvent.click(screen.getByRole("checkbox", { name: "Lynis" }));
    expect(screen.getByRole("checkbox", { name: "Allow Lynis host audit" })).not.toBeChecked();
    expect(createButton).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox", { name: "Allow Lynis host audit" }));
    await waitFor(() => expect(createButton).toBeEnabled());
    fireEvent.click(createButton);

    await waitFor(() => expect(projectsAPI.createProject).toHaveBeenCalledTimes(1));
    expect(projectsAPI.createProject.mock.calls[0][0].scan_config).toEqual({
      scan_mode: "full_assessment",
      enabled_scanners: ["bandit", "ai-app", "detect-secrets", "safety", "nuclei", "zap", "lynis"],
      auto_scan_on_push: false,
      scan_timeout_minutes: 60,
      dast_target_url: "https://staging.example.com/v2",
      dast_authorized: true,
      host_audit_enabled: true,
    });
  });

  it("shows a safe API error and stays on the form when creation fails", async () => {
    projectsAPI.inspectRepository.mockResolvedValue(makeReady());
    projectsAPI.createProject.mockRejectedValue({
      response: { data: { detail: "Project with this name already exists." } },
    });
    renderForm();

    await inspectUrl();
    await waitFor(() =>
      expect(screen.getByLabelText("Project name")).toHaveValue("Payments Service")
    );
    const createButton = screen.getByRole("button", { name: "Create project" });
    await waitFor(() => expect(createButton).toBeEnabled());
    fireEvent.click(createButton);

    expect(await screen.findByText("Project with this name already exists.")).toBeInTheDocument();
    expect(toast.error).toHaveBeenCalledWith("Project with this name already exists.");
    expect(screen.getByLabelText("Project name")).toHaveValue("Payments Service");
    await waitFor(() => expect(createButton).toBeEnabled());
    expect(screen.queryByText("Project proj-9")).toBeNull();
  });

  it("creates a live application project without repository fields", async () => {
    projectsAPI.createProject.mockResolvedValue({ id: "proj-live" });
    renderForm();

    fireEvent.click(screen.getByRole("radio", { name: /Live Application Scan/ }));
    expect(screen.queryByLabelText("Repository URL")).toBeNull();
    expect(screen.getByRole("checkbox", { name: "Nuclei" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "OWASP ZAP" })).toBeChecked();
    expect(screen.queryByRole("checkbox", { name: "Bandit" })).toBeNull();

    fireEvent.change(screen.getByLabelText("Project name"), {
      target: { value: "Live Storefront" },
    });
    fireEvent.change(screen.getByLabelText("Category"), {
      target: { value: "web_application" },
    });
    fireEvent.change(screen.getByLabelText("Authorized target URL"), {
      target: { value: "https://shop.example.com" },
    });
    const createButton = screen.getByRole("button", { name: "Create project" });
    expect(createButton).toBeDisabled();
    fireEvent.click(
      screen.getByRole("checkbox", { name: "Confirm target ownership or authorization" })
    );
    await waitFor(() => expect(createButton).toBeEnabled());
    fireEvent.click(createButton);

    await waitFor(() => expect(projectsAPI.createProject).toHaveBeenCalledTimes(1));
    const payload = projectsAPI.createProject.mock.calls[0][0];
    expect(payload).not.toHaveProperty("repository");
    expect(payload.scan_config).toEqual({
      scan_mode: "live",
      enabled_scanners: ["nuclei", "zap"],
      auto_scan_on_push: false,
      scan_timeout_minutes: 60,
      dast_target_url: "https://shop.example.com",
      dast_authorized: true,
      host_audit_enabled: false,
    });
  });

  it("blocks creation honestly for an empty repository", async () => {
    projectsAPI.inspectRepository.mockResolvedValue(
      makeReady({ branches: [], default_branch: null })
    );
    renderForm();

    await inspectUrl();
    const emptyMessages = await screen.findAllByText(EMPTY_REPOSITORY_MESSAGE);
    expect(emptyMessages.length).toBeGreaterThanOrEqual(2);
    expect(within(summary()).getByText("Not selected", { selector: "dd" })).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Branch" })).toBeNull();
    expect(screen.getByRole("button", { name: "Create project" })).toBeDisabled();
  });
});
