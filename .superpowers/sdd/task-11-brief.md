### Task 11: Frontend — `ReportDetails` findings tab: keyboard triage + focus cursor

**Files:**
- Modify: `frontend/src/components/reports/ReportDetails.jsx` (state, keyboard wiring, card props, hint strip/overlay in the findings branch)
- Test: create `frontend/src/components/reports/ReportDetails.findings-keyboard.test.jsx`

**Interfaces:**
- Consumes: `useLabelFinding`, `useTriageShortcuts`, `ShortcutOverlay`, `KeyboardHintStrip` — Tasks 3/6; `focused`/`onSelect` props added to `FindingCard` in Task 9; `toast` from react-hot-toast.
- Produces: findings tab becomes keyboard-driven — `focusIndex` state (mouse selection sets it, J/K move within `filteredFindings`), A/F/D/U label the focused finding (guarded by `toast.error("No finding focused — press J first")` when `focusIndex === null`), `?` opens the overlay, all enabled only when `activeTab === "findings" && !!report` (no keys leak into chat/SLA tabs); focused card scrolls into view via `document.querySelectorAll("[data-finding-card]")[focusIndex].scrollIntoView({block:"nearest"})`; keyboard shortcuts are suppressed while typing because `useTriageShortcuts` (Task 6) already guards `INPUT`/`TEXTAREA`/`SELECT`/`contentEditable`.

- [ ] **Step 1: Write the failing test** — create `frontend/src/components/reports/ReportDetails.findings-keyboard.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { reportsAPI, labelsAPI, utils } from "../../services/api";
import ReportDetails from "./ReportDetails";

vi.mock("../../services/api", () => ({
  reportsAPI: { getReport: vi.fn() },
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

vi.mock("../../layouts", () => ({
  PageContainer: ({ children }) => <div>{children}</div>,
  PageHeader: ({ children }) => <div>{children}</div>,
  LoadingState: () => <div>loading</div>,
  ErrorState: ({ message }) => <div>{message}</div>,
}));

vi.mock("../../components/ai/ParticleBackground", () => ({ default: () => null }));
vi.mock("../../components/dashboard/ComplianceMapping", () => ({ default: () => null }));
vi.mock("../../components/reports/ReportCharts", () => ({ default: () => null }));
vi.mock("../../components/reports/ReportExport", () => ({ default: () => null }));
vi.mock("../../components/reports/ReportBadges", () => ({
  SeverityBadge: ({ severity }) => <span>{severity}</span>,
  StatusBadge: ({ status }) => <span>{status}</span>,
}));
vi.mock("../../components/scanner/SecretDetectionSummary", () => ({ default: () => null }));
vi.mock("../../components/scanner/ScannerResultCard", () => ({ default: () => null }));
vi.mock("../../components/scanner/ScanComparison", () => ({ default: () => null }));
vi.mock("../../components/reports/TriageDashboard", () => ({ default: () => null }));
vi.mock("../../components/reports/AISection", () => ({ default: () => null }));
vi.mock("../../components/reports/AIChatPanel", () => ({ default: () => null }));
vi.mock("../../components/slack/SlackShareModal", () => ({ default: () => null }));
vi.mock("../../utils/pdfReportGenerator", () => ({ generatePdfReport: vi.fn() }));

const FINDING = (id, title) => ({
  id,
  severity: "high",
  scanner: "semgrep",
  title,
  description: "desc",
  file_path: `${title}.py`,
  line_number: 1,
  remediation: "fix it",
  triage_label: null,
});

const REPORT = {
  scan_id: "s1",
  status: "completed",
  project_name: "demo",
  created_at: "2026-10-17T00:00:00Z",
  scan_results: [
    { scanner: "semgrep", status: "completed", findings: [FINDING("f-1", "SQL Injection"), FINDING("f-2", "Weak hash")] },
  ],
};

function renderReport() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/report/r1"]}>
        <Routes>
          <Route path="/report/:reportId" element={<ReportDetails />} />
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

async function openFindingsTab(user) {
  renderReport();
  await waitFor(() => expect(reportsAPI.getReport).toHaveBeenCalled());
  await user.click(screen.getByRole("tab", { name: /findings/i }));
  await waitFor(() => expect(screen.getByText("SQL Injection")).toBeInTheDocument());
}

describe("ReportDetails findings keyboard", () => {
  it("deep-links titles and shows the hint strip", async () => {
    const user = (await import("@testing-library/user-event")).default.setup();
    await openFindingsTab(user);
    expect(screen.getByRole("link", { name: "SQL Injection" })).toHaveAttribute(
      "href",
      "/report/r1/finding/f-1"
    );
    expect(screen.getByText(/Press .* to see shortcuts/i)).toBeInTheDocument();
  });

  it("refuses to label with no focus, then labels after J", async () => {
    const user = (await import("@testing-library/user-event")).default.setup();
    await openFindingsTab(user);

    fireEvent.keyDown(document, { key: "a" });
    expect(toast.error).toHaveBeenCalledWith("No finding focused — press J first");
    expect(labelsAPI.setFindingLabel).not.toHaveBeenCalled();

    fireEvent.keyDown(document, { key: "j" });
    fireEvent.keyDown(document, { key: "a" });
    expect(labelsAPI.setFindingLabel).toHaveBeenCalledWith("s1", "f-1", "accepted");
  });

  it("opens the shortcut overlay on ?", async () => {
    const user = (await import("@testing-library/user-event")).default.setup();
    await openFindingsTab(user);
    fireEvent.keyDown(document, { key: "?" });
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText("Triage shortcuts")).toBeInTheDocument();
  });
});
```

Notes for the implementer:
- The exact tab accessible name comes from `TABS` (`ReportDetails.jsx:38-40`); adjust the regex to the real label if `/findings/i` misses.
- If `ReportDetails` renders additional child components not mocked above (or imports modules the factory omits), the test fails on import — extend the `vi.mock` list by reading the file's import block first; keep every mock entry in the factory (a partially specified factory drops unspecified exports and breaks `StatusBadge` consumers).
- `ActiveTab` click: if the tab is a `<button role="tab">` without pointer handlers under jsdom, use `fireEvent.click` instead of `user.click`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `cmd /c npm test -- src/components/reports/ReportDetails.findings-keyboard.test.jsx`
Expected: FAIL — no deep links/hint/keyboard handling yet (Task 9 already landed links, so the first test may pass after Task 9; the guard test is the true-red one — confirm at least tests 2-3 fail).

- [ ] **Step 3: Implement `ReportDetails.jsx` changes**

(a) imports — add to the existing head (line 5 has `{ reportsAPI, utils }`):

```jsx
import { Link } from "react-router-dom";
import toast from "react-hot-toast";
import { useLabelFinding } from "../../hooks/useLabelFinding";
import { useTriageShortcuts } from "../../hooks/useTriageShortcuts";
import { ShortcutOverlay, KeyboardHintStrip } from "../triage/ShortcutOverlay";
```

(b) inside the component (after `activeTab` state, line 62) add:

```jsx
  const [focusIndex, setFocusIndex] = useState(null);
  const [helpOpen, setHelpOpen] = useState(false);
  const { labelFinding, isPending: labelPending } = useLabelFinding({
    reportId,
    scanId: report?.scan_id,
  });
```

`report` must be declared before this point — if the `useQuery` for the report sits below line 62, place this block after the query declaration instead (ordering rule: hooks stay unconditional and before any early return).

(c) after `filteredFindings` (line 133) add:

```jsx
  const moveFocus = (delta) => {
    setFocusIndex((prev) => {
      const last = filteredFindings.length - 1;
      if (last < 0) return null;
      if (prev === null || prev === undefined) return delta > 0 ? 0 : last;
      return Math.min(Math.max(prev + delta, 0), last);
    });
  };

  useTriageShortcuts({
    enabled: activeTab === "findings" && !!report,
    onLabel: (label) => {
      if (focusIndex === null || !filteredFindings[focusIndex]) {
        toast.error("No finding focused — press J first");
        return;
      }
      const target = filteredFindings[focusIndex];
      labelFinding({ findingId: target.id, label });
    },
    onMove: moveFocus,
    onToggleHelp: () => setHelpOpen((open) => !open),
  });

  useEffect(() => {
    if (focusIndex === null || activeTab !== "findings") return;
    const card = document.querySelectorAll("[data-finding-card]")[focusIndex];
    card?.scrollIntoView?.({ block: "nearest" });
  }, [focusIndex, activeTab]);
```

Also add `useEffect` to the `react` import (line 1).

(d) card mapping inside the findings branch (line ~383, post-Task-9 shape) — add the four new props (`reportId`/`scanId` were added in Task 9; add `focused`/`onSelect`):

```jsx
{filteredFindings.map((finding, i) => (
  <FindingCard
    key={finding.id}
    finding={finding}
    index={i}
    reportId={reportId}
    scanId={report.scan_id}
    focused={focusIndex === i}
    onSelect={() => setFocusIndex(i)}
  />
))}
```

(keep whatever wrapper/key aliasing exists in the current file — only add the two new props to the existing element.)

(e) at the end of the findings branch (just before the branch's closing tag, after the card list / empty state), render:

```jsx
<KeyboardHintStrip />
<ShortcutOverlay isOpen={helpOpen} onClose={() => setHelpOpen(false)} />
```

- [ ] **Step 4: Run tests to verify they pass + regressions**

Run: `cmd /c npm test -- src/components/reports/`
Expected: PASS — all `ReportDetails`/`FindingCard`/`TriageDashboard` suites green.

- [ ] **Step 5: Commit**

```powershell
git add frontend/src/components/reports/ReportDetails.jsx frontend/src/components/reports/ReportDetails.findings-keyboard.test.jsx
git commit -m "feat: findings tab keyboard triage and focus cursor"
```

---
