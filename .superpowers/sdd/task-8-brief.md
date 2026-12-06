### Task 8: Frontend — `SecretFindingChips` + `FindingDetail` page + route

**Files:**
- Create: `frontend/src/components/reports/SecretFindingChips.jsx` · `frontend/src/pages/FindingDetail.jsx` · `frontend/src/pages/FindingDetail.test.jsx`
- Modify: `frontend/src/layouts/MainLayout.jsx` (lazy import after line 40; route after line 339)

**Interfaces:**
- Consumes: `reportsAPI.getReport` (detail route accepts **ObjectId or scan_id** — `detail.py` falls back to `ScanReport.scan_id`, so either id form works); `useLabelFinding` (Task 3); `LabelControls` (Task 4); `SeverityBadge` from `../components/reports/ReportBadges` (imports `utils` from services/api — test mock factory must include it); `Badge`/`Button`/`EmptyState`/`Skeleton` from `ui/StyleComponents`; payload fields incl. new `cvss_score` (Task 1), `code_snippet`, `remediation`, `cwe_id`, `cve_id`, `triage_label`.
- Produces: route `/report/:reportId/finding/:findingId` (lazy, inside existing `ErrorBoundary`); page layout = back-link · **header block** (SeverityBadge, scanner, `SecretFindingChips`, "Your label" Badge when labeled, CWE/CVE, `CVSS <base_score> (<vector_string>)`, `file:line`) · **body sections** (Description, Code context `<pre>`, Remediation) · **right action rail** (`LabelControls` full + "Your label is human truth for ML — AI rank stays separate." note; Phase 3 Investigate / Phase 4 Fix rail sections slot here later — no placeholder UI). Loading → `Skeleton` blocks; `isError` **or finding absent** → `EmptyState` "Finding not found" + Button "Back to report".

- [ ] **Step 1: Write the failing test** — create `frontend/src/pages/FindingDetail.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { reportsAPI, labelsAPI } from "../services/api";
import FindingDetail from "./FindingDetail";

vi.mock("../services/api", () => ({
  reportsAPI: { getReport: vi.fn() },
  labelsAPI: { setFindingLabel: vi.fn() },
  utils: { getStatusColor: () => "text-gray-400" },
}));

vi.mock("react-hot-toast", () => {
  const toastMock = Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() });
  return { default: toastMock };
});

const REPORT = {
  scan_id: "scan-1",
  status: "completed",
  project_name: "demo",
  created_at: "2026-10-17T00:00:00Z",
  scan_results: [
    {
      scanner: "semgrep",
      status: "completed",
      findings: [
        {
          id: "f-1",
          severity: "high",
          scanner: "semgrep",
          title: "SQL Injection",
          description: "User input flows into query",
          file_path: "app.py",
          line_number: 42,
          code_snippet: 'query = f"SELECT * FROM t WHERE id={uid}"',
          remediation: "Use parameterized queries",
          cwe_id: "89",
          cve_id: null,
          triage_label: null,
          cvss_score: {
            version: "3.1",
            base_score: 9.8,
            vector_string: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
          },
        },
      ],
    },
  ],
};

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/report/r1/finding/f-1"]}>
        <Routes>
          <Route path="/report/:reportId/finding/:findingId" element={<FindingDetail />} />
          <Route path="/report/:reportId" element={<div>report page</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  reportsAPI.getReport.mockResolvedValue(REPORT);
  labelsAPI.setFindingLabel.mockResolvedValue({ triage_label: "accepted" });
});

describe("FindingDetail", () => {
  it("renders the header block, body sections, and action rail", async () => {
    renderPage();
    await waitFor(() =>
      expect(screen.getByRole("heading", { name: "SQL Injection" })).toBeInTheDocument()
    );

    expect(screen.getByText("High")).toBeInTheDocument();
    expect(screen.getByText("CWE-89")).toBeInTheDocument();
    expect(screen.getByText(/CVSS 9\.8/)).toBeInTheDocument();
    expect(screen.getByText("app.py:42")).toBeInTheDocument();
    expect(screen.getByText("User input flows into query")).toBeInTheDocument();
    expect(screen.getByText('query = f"SELECT * FROM t WHERE id={uid}"')).toBeInTheDocument();
    expect(screen.getByText("Use parameterized queries")).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Triage label" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Back to report/ })).toBeInTheDocument();
  });

  it("labels the finding from the action rail", async () => {
    const user = userEvent.setup();
    renderPage();
    await waitFor(() =>
      expect(screen.getByRole("heading", { name: "SQL Injection" })).toBeInTheDocument()
    );

    await user.click(screen.getByRole("button", { name: "Label as Accept" }));
    expect(labelsAPI.setFindingLabel).toHaveBeenCalledWith("scan-1", "f-1", "accepted");
  });

  it("shows the 404 empty state when the finding is absent", async () => {
    const user = userEvent.setup();
    reportsAPI.getReport.mockResolvedValue({
      ...REPORT,
      scan_results: [{ scanner: "semgrep", status: "completed", findings: [] }],
    });
    renderPage();

    await waitFor(() => expect(screen.getByText("Finding not found")).toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: "Back to report" }));
    expect(screen.getByText("report page")).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cmd /c npm test -- src/pages/FindingDetail.test.jsx`
Expected: FAIL — module does not exist.

- [ ] **Step 3: Implement `frontend/src/components/reports/SecretFindingChips.jsx`** (extracted from `FindingCard.jsx:39-51` so the finding-route header reuses it; FindingCard swaps to it in Task 9):

```jsx
import { ExclamationTriangleIcon, InformationCircleIcon } from "@heroicons/react/24/outline";

export function SecretFindingChips({ finding }) {
  const isSecretFinding =
    finding.scanner?.toLowerCase() === "gitleaks" ||
    finding.title?.toLowerCase().includes("secret") ||
    finding.title?.toLowerCase().includes("credential");

  if (!isSecretFinding) return null;

  const isPlaceholder = finding.metadata?.is_placeholder;
  const isExampleFile = finding.metadata?.is_example_file;
  const isLikelyReal = finding.metadata?.is_likely_real !== false;

  if (!isLikelyReal) {
    return (
      <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-cyan-500/20 text-cyan-300 border border-cyan-500/30">
        <InformationCircleIcon className="h-3 w-3 mr-1" />
        {isPlaceholder ? "Placeholder Credential" : "Example File"}
      </span>
    );
  }

  if (isExampleFile) {
    return (
      <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-orange-500/20 text-orange-300 border border-orange-500/30">
        <ExclamationTriangleIcon className="h-3 w-3 mr-1" />
        Verify - May Be Real
      </span>
    );
  }

  return null;
}
```

- [ ] **Step 4: Implement `frontend/src/pages/FindingDetail.jsx`**

```jsx
import { useMemo } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeftIcon } from "@heroicons/react/24/outline";
import { reportsAPI } from "../services/api";
import { Badge, Button, EmptyState, Skeleton } from "../components/ui/StyleComponents";
import { SeverityBadge } from "../components/reports/ReportBadges";
import { SecretFindingChips } from "../components/reports/SecretFindingChips";
import { LabelControls } from "../components/triage/LabelControls";
import { useLabelFinding } from "../hooks/useLabelFinding";
import { displayLabel } from "../utils/labels";

function findFinding(report, findingId) {
  if (!report) return null;
  const pools = [];
  if (Array.isArray(report.findings)) pools.push(report.findings);
  for (const scanResult of report.scan_results ?? []) {
    if (Array.isArray(scanResult.findings)) pools.push(scanResult.findings);
  }
  for (const pool of pools) {
    const hit = pool.find((f) => f.id === findingId);
    if (hit) return hit;
  }
  return null;
}

function Section({ title, children }) {
  return (
    <section className="bg-gray-800/40 backdrop-blur-sm border border-gray-700/50 rounded-xl p-6">
      <h2 className="text-xs font-medium text-gray-400 uppercase tracking-wider mb-3">{title}</h2>
      {children}
    </section>
  );
}

export default function FindingDetail() {
  const { reportId, findingId } = useParams();
  const navigate = useNavigate();

  const { data: report, isLoading, isError } = useQuery({
    queryKey: ["report", reportId],
    queryFn: () => reportsAPI.getReport(reportId),
    retry: false,
  });

  const finding = useMemo(() => findFinding(report, findingId), [report, findingId]);
  const { labelFinding, isPending } = useLabelFinding({ reportId, scanId: report?.scan_id });

  if (isLoading) {
    return (
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-4">
        <Skeleton variant="text" className="w-32" />
        <Skeleton variant="title" />
        <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_320px] gap-6">
          <div className="space-y-4">
            <Skeleton variant="card" />
            <Skeleton variant="card" />
          </div>
          <Skeleton variant="card" />
        </div>
      </div>
    );
  }

  if (isError || !finding) {
    return (
      <div className="max-w-3xl mx-auto px-4 py-16">
        <EmptyState
          icon={<ArrowLeftIcon className="h-10 w-10" />}
          title="Finding not found"
          description="This finding is not part of the selected report."
          action={
            <Button variant="secondary" onClick={() => navigate(`/report/${reportId}`)}>
              Back to report
            </Button>
          }
        />
      </div>
    );
  }

  const cvss = finding.cvss_score;
  const location = finding.file_path
    ? `${finding.file_path}${finding.line_number ? `:${finding.line_number}` : ""}`
    : null;

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
      <Link
        to={`/report/${reportId}`}
        className="inline-flex items-center gap-1.5 text-sm text-gray-400 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 rounded"
      >
        <ArrowLeftIcon className="h-4 w-4" />
        Back to report
      </Link>

      <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_320px] gap-6 items-start">
        <div className="space-y-6">
          <div className="bg-gray-800/40 backdrop-blur-sm border border-gray-700/50 rounded-xl p-6 space-y-4">
            <div className="flex items-center gap-2 flex-wrap">
              <SeverityBadge severity={finding.severity} />
              <span className="text-sm text-gray-400">{finding.scanner}</span>
              <SecretFindingChips finding={finding} />
              {finding.triage_label && (
                <Badge variant="info">Your label: {displayLabel(finding.triage_label)}</Badge>
              )}
            </div>

            <h1 className="text-2xl font-bold text-white break-words">{finding.title}</h1>

            <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm text-gray-400">
              {finding.cwe_id && <span>CWE-{finding.cwe_id}</span>}
              {finding.cve_id && <span>{finding.cve_id}</span>}
              {cvss && (
                <span title={cvss.vector_string ?? undefined}>
                  CVSS {cvss.base_score}
                  {cvss.vector_string ? ` (${cvss.vector_string})` : ""}
                </span>
              )}
              {location && <span className="font-mono break-all">{location}</span>}
            </div>
          </div>

          <Section title="Description">
            <p className="text-sm text-gray-300 leading-relaxed whitespace-pre-line">
              {finding.description}
            </p>
          </Section>

          {finding.code_snippet && (
            <Section title="Code context">
              <pre className="bg-gray-900/70 border border-gray-700/60 rounded-lg p-4 overflow-x-auto text-xs text-gray-200">
                <code>{finding.code_snippet}</code>
              </pre>
            </Section>
          )}

          {finding.remediation && (
            <Section title="Remediation">
              <p className="text-sm text-gray-300 leading-relaxed whitespace-pre-line">
                {finding.remediation}
              </p>
            </Section>
          )}
        </div>

        <aside className="space-y-4 lg:sticky lg:top-6">
          <div className="bg-gray-800/40 backdrop-blur-sm border border-gray-700/50 rounded-xl p-4">
            <h2 className="text-sm font-semibold text-white mb-1">Triage</h2>
            <p className="text-xs text-gray-500 mb-3">
              Your label is human truth for ML — AI rank stays separate.
            </p>
            <LabelControls
              value={finding.triage_label}
              disabled={isPending}
              onChange={(label) => labelFinding({ findingId, label })}
            />
          </div>
          {/* Phase 3 (Investigate) and Phase 4 (Fix-PR) rail sections mount here later. */}
        </aside>
      </div>
    </div>
  );
}
```

- [ ] **Step 5: Wire the route in `frontend/src/layouts/MainLayout.jsx`**

(a) after line 40 (`SecretHistoryPanel` lazy import), add:

```jsx
const FindingDetail = lazy(() => import("../pages/FindingDetail"));
```

(b) after the `/report/:reportId` Route (lines 332-339), insert:

```jsx
                <Route
                  path="/report/:reportId/finding/:findingId"
                  element={
                    <ErrorBoundary>
                      <FindingDetail />
                    </ErrorBoundary>
                  }
                />
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `cmd /c npm test -- src/pages/FindingDetail.test.jsx`
Expected: PASS (3 tests).

- [ ] **Step 7: Commit**

```powershell
git add frontend/src/components/reports/SecretFindingChips.jsx frontend/src/pages/FindingDetail.jsx frontend/src/pages/FindingDetail.test.jsx frontend/src/layouts/MainLayout.jsx
git commit -m "feat: finding detail route with action rail"
```

---
