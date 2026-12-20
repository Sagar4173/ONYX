import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("react-hot-toast", () => {
  const toast = Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() });
  return { default: toast, toast };
});

vi.mock("../../services/api", async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    projectsAPI: {
      ...actual.projectsAPI,
      getProject: vi.fn(),
      getProjectAnalytics: vi.fn(),
      deleteProject: vi.fn(),
    },
    reportsAPI: {
      ...actual.reportsAPI,
      getReports: vi.fn(),
      getScanStatus: vi.fn(),
      startScan: vi.fn(),
      stopScan: vi.fn(),
    },
  };
});

vi.mock("./ScanPipeline", () => ({ default: () => <div data-testid="scan-pipeline" /> }));
vi.mock("./LiveConsole", () => ({ default: () => <div data-testid="live-console" /> }));
vi.mock("./MetricsDashboard", () => ({
  default: () => <div data-testid="metrics-dashboard" />,
}));
vi.mock("./OverviewTab", () => ({
  default: ({ project }) => <div data-testid="overview-tab">{project.name}</div>,
}));
vi.mock("./ScanHistoryTab", () => ({
  default: () => <div data-testid="scan-history-tab" />,
}));
vi.mock("./ProjectSetupForm", () => ({
  default: ({ mode, project }) => (
    <div data-testid="project-setup-form">{`${mode}:${project?.id}`}</div>
  ),
}));

const { projectsAPI, reportsAPI } = await import("../../services/api");
const { default: ProjectDetails } = await import("./ProjectDetails");

const PROJECT = {
  id: "proj-1",
  name: "Payments Service",
  description: "Payments API",
  category: "other",
  custom_category: "Payments Core",
  priority: "high",
  status: "active",
  tags: ["pci"],
  stats: { security_score: 82, total_scans: 2 },
  repository: { url: "https://github.com/acme/payments", branch: "main" },
  scan_config: { enabled_scanners: ["sast", "secrets", "dependency"] },
};

function LocationProbe() {
  const location = useLocation();
  return <div data-testid="location">{`${location.pathname}${location.search}`}</div>;
}

function renderProjectDetails(initialEntry = "/project/proj-1") {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route
            path="/project/:projectId"
            element={
              <>
                <ProjectDetails />
                <LocationProbe />
              </>
            }
          />
          <Route
            path="/projects"
            element={
              <>
                <div data-testid="projects-route" />
                <LocationProbe />
              </>
            }
          />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("ProjectDetails settings routing and shared form", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    projectsAPI.getProject.mockResolvedValue(PROJECT);
    projectsAPI.getProjectAnalytics.mockResolvedValue({});
    reportsAPI.getReports.mockResolvedValue({ reports: [] });
  });

  it("loads the Settings tab from ?tab=settings with the shared edit form and category label", async () => {
    renderProjectDetails("/project/proj-1?tab=settings");

    expect(
      await screen.findByRole("heading", { level: 1, name: "Payments Service" })
    ).toBeInTheDocument();
    expect(await screen.findByTestId("project-setup-form")).toHaveTextContent("edit:proj-1");
    expect(screen.getByText("Payments Core")).toBeInTheDocument();
    expect(screen.queryByTestId("overview-tab")).toBeNull();
    expect(screen.getByTestId("location")).toHaveTextContent("/project/proj-1?tab=settings");
  });

  it("syncs tab clicks into the URL and removes the tab parameter for Overview", async () => {
    renderProjectDetails();

    expect(await screen.findByTestId("overview-tab")).toHaveTextContent("Payments Service");
    expect(screen.queryByTestId("project-setup-form")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Settings" }));
    expect(await screen.findByTestId("project-setup-form")).toHaveTextContent("edit:proj-1");
    expect(screen.getByTestId("location")).toHaveTextContent("/project/proj-1?tab=settings");

    fireEvent.click(screen.getByRole("button", { name: "Scan History" }));
    expect(await screen.findByTestId("scan-history-tab")).toBeInTheDocument();
    expect(screen.getByTestId("location")).toHaveTextContent("/project/proj-1?tab=scans");

    fireEvent.click(screen.getByRole("button", { name: "Overview" }));
    expect(await screen.findByTestId("overview-tab")).toBeInTheDocument();
    expect(screen.getByTestId("location")).toHaveTextContent("/project/proj-1");
    expect(screen.getByTestId("location").textContent).not.toContain("?");
  });

  it("falls back to Overview for an unknown tab parameter", async () => {
    renderProjectDetails("/project/proj-1?tab=unknown");

    expect(await screen.findByTestId("overview-tab")).toBeInTheDocument();
    expect(screen.queryByTestId("project-setup-form")).toBeNull();
  });

  it("routes the sidebar Edit Project action to Settings and Delete to confirmation", async () => {
    renderProjectDetails();

    await screen.findByTestId("overview-tab");
    fireEvent.click(screen.getByRole("button", { name: "Edit Project" }));

    expect(await screen.findByTestId("project-setup-form")).toHaveTextContent("edit:proj-1");
    expect(screen.getByTestId("location")).toHaveTextContent("/project/proj-1?tab=settings");

    fireEvent.click(screen.getByRole("button", { name: "Delete Project" }));
    const dialog = await screen.findByRole("dialog");
    expect(
      within(dialog).getByRole("heading", { level: 2, name: "Delete Project" })
    ).toBeInTheDocument();
    expect(within(dialog).getByText("Payments Service")).toBeInTheDocument();
  });

  it("opens the delete dialog from the Settings Danger Zone without a legacy edit modal", async () => {
    renderProjectDetails("/project/proj-1?tab=settings");

    await screen.findByTestId("project-setup-form");
    const dangerZoneButton = screen.getByRole("button", { name: /Danger Zone/ });
    expect(dangerZoneButton).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(dangerZoneButton);

    const deleteCopy = await screen.findByText("Delete this project");
    const dangerZone = deleteCopy.closest("div.space-y-6 > div");
    fireEvent.click(within(dangerZone).getByRole("button", { name: "Delete Project" }));

    const dialog = await screen.findByRole("dialog");
    expect(
      within(dialog).getByRole("heading", { level: 2, name: "Delete Project" })
    ).toBeInTheDocument();
    expect(screen.queryByTestId("project-setup-form")).toBeInTheDocument();
  });
});
