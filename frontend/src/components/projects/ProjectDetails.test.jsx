import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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
    onboardingAPI: {
      ...actual.onboardingAPI,
      getStatus: vi.fn(),
      completeStep: vi.fn(),
      dismiss: vi.fn(),
      restart: vi.fn(),
    },
  };
});

vi.mock("./ScanPipeline", () => ({
  default: ({ activeScan, scanProgress, liveScanData }) => (
    <div
      data-testid="scan-pipeline"
      data-status={activeScan?.status || liveScanData?.activeScan?.status || ""}
      data-progress={String(scanProgress ?? liveScanData?.scanProgress ?? "")}
    >
      {activeScan?.current_scanner || liveScanData?.activeScan?.current_scanner || ""}
    </div>
  ),
}));
vi.mock("./LiveConsole", () => ({
  default: ({ liveScanData }) => (
    <div data-testid="live-console" data-connection={liveScanData?.connectionState || ""} />
  ),
}));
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

const { projectsAPI, reportsAPI, websocketService, onboardingAPI } =
  await import("../../services/api");
const { default: toast } = await import("@/lib/toast");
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
    onboardingAPI.getStatus.mockResolvedValue({ eligible: false, show_checklist: false });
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

  it("keeps reattached progress monotonic across websocket and stop updates", async () => {
    reportsAPI.getReports.mockResolvedValue({
      reports: [
        {
          id: "rep-1",
          scan_id: "scan-live-1",
          status: "running",
          progress: 45,
          project_name: "Payments Service",
          current_scanner: "Running semgrep",
          created_at: "2026-12-24T10:00:00Z",
          scan_types: ["sast"],
        },
      ],
    });
    reportsAPI.getScanStatus.mockReturnValue(new Promise(() => {}));
    reportsAPI.stopScan.mockResolvedValue({
      message: "Scan cancelled successfully",
      scan_id: "scan-live-1",
      status: "cancelled",
      progress: 62,
      error_message: "Scan cancelled by user",
      scan_state: {
        phase: "cancelled",
        progress: 62,
        message: "Scan cancelled by user",
        current_scanner: null,
        scanners: [
          {
            name: "semgrep",
            state: "skipped",
            message: "Cancelled before completion",
          },
        ],
      },
    });
    reportsAPI.startScan.mockResolvedValue({
      scan_id: "scan-live-2",
      status: "pending",
      project_name: "Payments Service",
      scan_types: ["sast"],
    });

    renderProjectDetails();

    const pipeline = await screen.findByTestId("scan-pipeline");
    await waitFor(() => expect(pipeline).toHaveAttribute("data-status", "running"));
    expect(pipeline).toHaveAttribute("data-progress", "45");

    const emitScanUpdate = (data) => {
      act(() => {
        const listeners = websocketService.listeners.get("scan_update");
        for (const listener of listeners || []) {
          listener({ type: "scan_update", data });
        }
      });
    };

    emitScanUpdate({
      scan_id: "scan-live-1",
      status: "running",
      progress: 62,
      current_scanner: "Running bandit",
      scan_state: { phase: "scanning", progress: 62, scanners: [] },
    });
    await waitFor(() => expect(pipeline).toHaveAttribute("data-progress", "62"));

    // A late, lower-progress websocket update must not move the UI backward.
    emitScanUpdate({
      scan_id: "scan-live-1",
      status: "running",
      progress: 38,
      current_scanner: "Running semgrep",
    });
    expect(pipeline).toHaveAttribute("data-progress", "62");

    fireEvent.click(screen.getByRole("button", { name: /Stop Scan/ }));
    await waitFor(() => expect(reportsAPI.stopScan).toHaveBeenCalledWith("scan-live-1"));
    await waitFor(() => expect(pipeline).toHaveAttribute("data-status", "cancelled"));
    expect(pipeline).toHaveAttribute("data-progress", "62");
    expect(toast).toHaveBeenCalledWith("Scan cancelled.", { icon: "info" });

    // A terminal scan stays visible and can still start a fresh scan.
    fireEvent.click(screen.getByRole("button", { name: /Start Scan/ }));
    await waitFor(() => expect(reportsAPI.startScan).toHaveBeenCalledTimes(1));
  });

  it("shows the onboarding next step for a new project and starts a scan from it", async () => {
    onboardingAPI.getStatus.mockResolvedValue({
      eligible: true,
      show_checklist: true,
      next_step: "run_first_scan",
      primary_project: { id: "proj-1" },
      latest_report: null,
      steps: [
        { key: "verify_email", complete: true, status: "complete" },
        { key: "create_project", complete: true, status: "complete" },
        {
          key: "run_first_scan",
          complete: false,
          status: "todo",
          action_url: "/project/proj-1",
          action_label: "Start first scan",
        },
        { key: "review_findings", complete: false, status: "todo" },
      ],
    });
    reportsAPI.startScan.mockResolvedValue({
      scan_id: "scan-onboarding-1",
      status: "pending",
      project_name: "Payments Service",
      scan_types: ["sast"],
    });
    reportsAPI.getScanStatus.mockReturnValue(new Promise(() => {}));

    renderProjectDetails();

    expect(await screen.findByText("Run your first scan")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Start first scan" }));
    await waitFor(() => expect(reportsAPI.startScan).toHaveBeenCalledTimes(1));
  });

  it("starts a live application scan with only the authorized target", async () => {
    projectsAPI.getProject.mockResolvedValue({
      ...PROJECT,
      repository: null,
      scan_config: {
        scan_mode: "live",
        enabled_scanners: ["nuclei", "zap"],
        dast_target_url: "https://shop.example.com",
        dast_authorized: true,
        host_audit_enabled: false,
      },
    });
    reportsAPI.startScan.mockResolvedValue({
      scan_id: "scan-live-mode",
      status: "pending",
      project_name: "Payments Service",
      scan_types: ["dast"],
    });
    reportsAPI.getScanStatus.mockReturnValue(new Promise(() => {}));

    renderProjectDetails();
    await screen.findByTestId("overview-tab");
    fireEvent.click(screen.getByRole("button", { name: /Start Scan/ }));

    await waitFor(() => expect(reportsAPI.startScan).toHaveBeenCalledTimes(1));
    const payload = reportsAPI.startScan.mock.calls[0][0];
    expect(payload).toMatchObject({
      scan_mode: "live",
      scan_types: ["nuclei", "zap"],
      project_id: "proj-1",
      dast_target_url: "https://shop.example.com",
      dast_authorized: true,
    });
    expect(payload).not.toHaveProperty("repository_url");
    expect(payload).not.toHaveProperty("branch");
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
