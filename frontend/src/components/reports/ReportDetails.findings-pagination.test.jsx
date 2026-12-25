import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import ReportDetails from "./ReportDetails";

vi.mock("../../services/api", () => ({
  reportsAPI: {
    getReport: vi.fn(),
    getFindings: vi.fn(),
    getAIAnalysis: vi.fn(),
  },
  onboardingAPI: {
    getStatus: vi.fn().mockResolvedValue({ eligible: false, show_checklist: false }),
    completeStep: vi.fn(),
    dismiss: vi.fn(),
    restart: vi.fn(),
  },
  labelsAPI: { setFindingLabel: vi.fn() },
  triageAPI: { getTriage: vi.fn(), rescoreTriage: vi.fn() },
  enterpriseAPI: {},
  utils: { formatDate: (d) => String(d ?? ""), getStatusColor: () => "text-gray-400" },
  API_BASE_URL: "",
  websocketService: { connect: vi.fn(), disconnect: vi.fn() },
}));

vi.mock("react-hot-toast", () => {
  const toastMock = Object.assign(vi.fn(), {
    success: vi.fn(),
    error: vi.fn(),
    dismiss: vi.fn(),
  });
  return { default: toastMock };
});

const { reportsAPI, onboardingAPI } = await import("../../services/api");

vi.mock("../../layouts", () => ({
  PageContainer: ({ children }) => <div>{children}</div>,
  PageHeader: ({ children }) => <div>{children}</div>,
  LoadingState: () => <div>loading</div>,
  ErrorState: ({ message }) => <div>{message}</div>,
}));

vi.mock("../../components/projects/ParticleBackground", () => ({ default: () => null }));
vi.mock("../../components/reports/ComplianceMapping", () => ({ ComplianceMapping: () => null }));
vi.mock("../../components/reports/ReportCharts", () => ({ ReportCharts: () => null }));
vi.mock("../../components/reports/ReportExport", () => ({ ExportDropdown: () => null }));
vi.mock("../../components/reports/ReportBadges", () => ({
  SeverityBadge: ({ severity }) => <span>{severity}</span>,
  StatusBadge: ({ status }) => <span>{status}</span>,
}));
vi.mock("../../components/reports/SecretDetectionSummary", () => ({ default: () => null }));
vi.mock("../../components/reports/ScannerResultCard", () => ({ default: () => null }));
vi.mock("../../components/security/ScanComparison", () => ({ default: () => null }));
vi.mock("../../components/reports/TriageDashboard", () => ({ default: () => null }));
vi.mock("../../components/reports/AISection", () => ({ default: () => null }));
vi.mock("../../components/reports/AIChatPanel", () => ({ default: () => null }));
vi.mock("../../components/reports/FindingCard", () => ({
  default: ({ finding }) => <div data-testid="finding-card">{finding.title}</div>,
}));
vi.mock("../../utils/pdfReportGenerator", () => ({
  generateViewPDF: vi.fn(),
  generatePdfReport: vi.fn(),
}));

const REPORT = {
  id: "r1",
  scan_id: "s1",
  status: "completed",
  project_name: "demo",
  created_at: "2026-10-17T00:00:00Z",
  total_findings: 30,
  summary: { total_findings: 30 },
  scan_results: [{ scanner: "semgrep", status: "completed", findings: [] }],
};

function renderReport() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/report/r1"]}>
        <Routes>
          <Route path="/report/:reportId" element={<ReportDetails />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("ReportDetails findings pagination", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    onboardingAPI.getStatus.mockResolvedValue({ eligible: false, show_checklist: false });
    onboardingAPI.completeStep.mockResolvedValue({ completed: true });
    reportsAPI.getReport.mockResolvedValue(REPORT);
    reportsAPI.getAIAnalysis.mockResolvedValue(null);
    reportsAPI.getFindings.mockImplementation((_reportId, params) =>
      Promise.resolve({
        total: params.severity ? 10 : 30,
        offset: params.offset,
        limit: params.limit,
        has_more: params.offset + params.limit < (params.severity ? 10 : 30),
        findings: [
          {
            id: `f-${params.offset}`,
            severity: params.severity || "high",
            scanner: "semgrep",
            title: `Finding at ${params.offset}`,
            description: "desc",
            file_path: "app.py",
            line_number: 1,
          },
        ],
      })
    );
  });

  it("shows the accurate total badge and loads pages/filters from the server", async () => {
    const user = userEvent.setup();
    renderReport();

    await waitFor(() => expect(reportsAPI.getReport).toHaveBeenCalled());
    const findingsTab = await screen.findByRole("button", { name: /findings/i });
    expect(findingsTab).toHaveTextContent("30");

    await user.click(findingsTab);
    await waitFor(() =>
      expect(reportsAPI.getFindings).toHaveBeenCalledWith(
        "r1",
        expect.objectContaining({ limit: 25, offset: 0 })
      )
    );
    expect(await screen.findByText("Finding at 0")).toBeInTheDocument();
    expect(screen.getByText("Showing 1–25 of 30")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() =>
      expect(reportsAPI.getFindings).toHaveBeenCalledWith(
        "r1",
        expect.objectContaining({ offset: 25 })
      )
    );

    await user.click(screen.getByRole("button", { name: "High" }));
    await waitFor(() =>
      expect(reportsAPI.getFindings).toHaveBeenCalledWith(
        "r1",
        expect.objectContaining({ severity: "high", offset: 0 })
      )
    );
  });

  it("records the first report review once to finish onboarding", async () => {
    onboardingAPI.getStatus.mockResolvedValue({
      eligible: true,
      show_checklist: true,
      next_step: "review_findings",
      steps: [{ key: "review_findings", complete: false, status: "todo" }],
    });
    onboardingAPI.completeStep.mockResolvedValue({
      eligible: true,
      completed: true,
      show_checklist: false,
      next_step: null,
    });
    renderReport();

    await waitFor(() => expect(onboardingAPI.completeStep).toHaveBeenCalledWith("review_findings"));
    expect(onboardingAPI.completeStep).toHaveBeenCalledTimes(1);
  });
});
