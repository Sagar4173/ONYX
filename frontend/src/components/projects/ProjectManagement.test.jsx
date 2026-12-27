import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("@/lib/toast", () => {
  const toast = Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() });
  return { default: toast, toast };
});

vi.mock("../../services/api", async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    projectsAPI: {
      ...actual.projectsAPI,
      getProjects: vi.fn(),
      getAnalyticsOverview: vi.fn(),
      getTemplateCategories: vi.fn(),
      deleteProject: vi.fn(),
      updateProject: vi.fn(),
    },
  };
});

const { projectsAPI } = await import("../../services/api");
const { default: ProjectManagement } = await import("./ProjectManagement");

const PROJECT = {
  id: "proj-1",
  name: "Payments Service",
  description: "Payments API",
  category: "api_service",
  custom_category: null,
  priority: "high",
  status: "active",
  security_score: 82,
  repository_url: "https://github.com/acme/payments",
  tags: ["pci"],
  vulnerability_count: { critical: 0, high: 1, medium: 2, low: 3 },
  last_scan: "2026-12-18T10:00:00Z",
};

function LocationProbe() {
  const location = useLocation();
  return <div data-testid="location">{`${location.pathname}${location.search}`}</div>;
}

function renderProjects(initialEntry = "/projects") {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route
            path="/projects"
            element={
              <>
                <ProjectManagement />
                <LocationProbe />
              </>
            }
          />
          <Route path="*" element={<LocationProbe />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("ProjectManagement navigation and cleanup", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    projectsAPI.getProjects.mockResolvedValue({
      data: {
        projects: [PROJECT],
        pagination: { page: 1, perPage: 24, total: 1, totalPages: 1 },
      },
    });
    projectsAPI.getAnalyticsOverview.mockResolvedValue({
      total_projects: 1,
      active_scans: 0,
      average_score: 82,
      total_issues: 6,
    });
    projectsAPI.getTemplateCategories.mockResolvedValue({
      categories: [
        { value: "api_service", label: "API Service" },
        { value: "other", label: "Other" },
      ],
      priorities: [{ value: "high", label: "High" }],
    });
  });

  it("routes the New Project action to the dedicated setup page", async () => {
    renderProjects();

    await screen.findByText("Payments Service");
    fireEvent.click(screen.getByRole("button", { name: "New Project" }));

    expect(screen.getByTestId("location")).toHaveTextContent("/projects/new");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("opens the setup page from the ?action=new quick action link", async () => {
    renderProjects("/projects?action=new");

    expect(await screen.findByTestId("location")).toHaveTextContent("/projects/new");
  });

  it("routes an empty-state Create Project action to the setup page", async () => {
    projectsAPI.getProjects.mockResolvedValue({
      data: {
        projects: [],
        pagination: { page: 1, perPage: 24, total: 0, totalPages: 1 },
      },
    });
    renderProjects();

    fireEvent.click(await screen.findByRole("button", { name: "Create Project" }));

    expect(screen.getByTestId("location")).toHaveTextContent("/projects/new");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("routes project cards to project details", async () => {
    renderProjects();

    fireEvent.click(await screen.findByText("Payments Service"));
    expect(screen.getByTestId("location")).toHaveTextContent("/project/proj-1");
  });

  it("routes the project card Edit action to the Settings tab", async () => {
    renderProjects();

    await screen.findByText("Payments Service");
    fireEvent.click(screen.getByRole("button", { name: "Project actions" }));
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));

    expect(screen.getByTestId("location")).toHaveTextContent("/project/proj-1?tab=settings");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("keeps the delete confirmation flow on the projects page", async () => {
    renderProjects();

    await screen.findByText("Payments Service");
    fireEvent.click(screen.getByRole("button", { name: "Project actions" }));
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));

    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("Delete Project");
    expect(dialog).toHaveTextContent("Payments Service");
    expect(screen.getByTestId("location")).toHaveTextContent("/projects");
    expect(projectsAPI.deleteProject).not.toHaveBeenCalled();
  });

  it("uses the same typed-confirmation delete dialog as project details", async () => {
    projectsAPI.deleteProject.mockResolvedValue();
    renderProjects();

    await screen.findByText("Payments Service");
    fireEvent.click(screen.getByRole("button", { name: "Project actions" }));
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));

    const dialog = await screen.findByRole("dialog");
    const nameInput = within(dialog).getByPlaceholderText("Payments Service");
    fireEvent.change(nameInput, { target: { value: "Payments Service" } });
    fireEvent.click(within(dialog).getByRole("button", { name: /Continue/ }));

    expect(within(dialog).getByText("Final Confirmation")).toBeInTheDocument();
    const finalInput = within(dialog).getByPlaceholderText("DELETE");
    fireEvent.change(finalInput, { target: { value: "DELETE" } });
    fireEvent.click(within(dialog).getByRole("button", { name: /Delete Forever/ }));

    await waitFor(() => expect(projectsAPI.deleteProject).toHaveBeenCalledWith("proj-1"));
  });

  it("renders human-readable category labels in active filter chips", async () => {
    renderProjects();

    const categorySelect = await screen.findByLabelText("Filter by category");
    fireEvent.change(categorySelect, { target: { value: "api_service" } });

    expect(await screen.findByText("Category: API Service")).toBeInTheDocument();
    expect(screen.queryByText("Category: api_service")).toBeNull();
  });
});
