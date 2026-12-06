### Task 10: Frontend — `TriageDashboard` integration (labels, keyboard, bulk, motion)

**Files:**
- Modify: `frontend/src/components/reports/TriageDashboard.jsx`
- Test: create `frontend/src/components/reports/TriageDashboard.test.jsx`

**Interfaces:**
- Consumes: `useLabelFinding`, `useRowSelection`, `useBulkLabel`, `useTriageShortcuts`, `ShortcutOverlay`, `KeyboardHintStrip`, `LabelControls`, `AnimatedCounter`, `Badge` (StyleComponents), `LABEL_OPTIONS`/`displayLabel` — Tasks 3-7.
- Produces: `TriageDashboard({ scanId, reportId = scanId })` — `reportId` powers deep links (Task 11's `ReportDetails` passes it; defaulting to `scanId` keeps links valid because the detail route accepts scan_id). Row = checkbox + AI rank `#N` (sr-only "AI rank") + `ScoreBadge` (`AnimatedCounter decimals=1`, sr-only "AI score", `title="AI score — rank #N"`) + priority chip + **title deep link** + "Your label: X" `Badge` + SLA + chevron `button` (`aria-expanded`, `aria-label`); the row header is a `div` (never nested interactive elements) — chevron button and row-level `onClick` (ignoring `a/button/input/label` targets) toggle expand and set the keyboard cursor; expanded block gains `LabelControls` full under **"Your label (human truth)"**; list rows are `motion.div layout` so refetch-driven rank changes animate (globally disabled under `MotionConfig reducedMotion="user"` from plan 1); `useTriageShortcuts` drives `cursorId` (J/K move + guarded `scrollIntoView`, A/F/D/U apply to cursor, `toast.error("No row focused — press J first")` when none); bulk toolbar appears at `count > 0` ("N selected" + three `LABEL_OPTIONS` buttons + Clear) → `applyLabels([...selectedIds], value)` then `selection.clear()`; footer `KeyboardHintStrip` + `ShortcutOverlay`.

- [ ] **Step 1: Write the failing test** — create `frontend/src/components/reports/TriageDashboard.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { triageAPI, labelsAPI } from "../../services/api";
import TriageDashboard from "./TriageDashboard";

vi.mock("../../services/api", () => ({
  triageAPI: { getTriage: vi.fn(), rescoreTriage: vi.fn() },
  labelsAPI: { setFindingLabel: vi.fn() },
}));

vi.mock("react-hot-toast", () => {
  const toastMock = Object.assign(vi.fn(), {
    success: vi.fn(),
    error: vi.fn(),
    dismiss: vi.fn(),
  });
  return { default: toastMock };
});

const TRIAGE = {
  total_findings: 3,
  priority_counts: { immediate: 1, high: 1, medium: 1, low: 0, informational: 0 },
  executive_summary: "Top risks focus on auth.",
  ranked_findings: [
    {
      finding_id: "f-1",
      title: "SQL Injection",
      file_path: "app.py",
      composite_score: 91.2,
      priority: "immediate",
      sla_deadline: "2026-10-20",
      triage_label: null,
      score_breakdown: {
        severity: 9, cvss: 8, exploitability: 7, business_impact: 6,
        compliance_risk: 5, epss: 4, false_positive_adjustment: 0,
      },
      ai_triage_summary: "Internet-facing sink.",
    },
    {
      finding_id: "f-2",
      title: "Hardcoded key",
      file_path: "config.py",
      composite_score: 74.5,
      priority: "high",
      triage_label: null,
      score_breakdown: {
        severity: 7, cvss: 6, exploitability: 5, business_impact: 5,
        compliance_risk: 4, epss: 3, false_positive_adjustment: 0,
      },
    },
    {
      finding_id: "f-3",
      title: "Weak hash",
      file_path: "util.py",
      composite_score: 52.1,
      priority: "medium",
      triage_label: null,
      score_breakdown: {
        severity: 5, cvss: 4, exploitability: 4, business_impact: 3,
        compliance_risk: 3, epss: 2, false_positive_adjustment: 0,
      },
    },
  ],
};

function renderDashboard() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <TriageDashboard scanId="s1" reportId="r1" />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  triageAPI.getTriage.mockResolvedValue(TRIAGE);
  labelsAPI.setFindingLabel.mockResolvedValue({ triage_label: "accepted" });
});

describe("TriageDashboard", () => {
  it("renders ranked rows with deep links and labels from the expanded rail", async () => {
    const user = userEvent.setup();
    renderDashboard();
    await waitFor(() => expect(screen.getByText("SQL Injection")).toBeInTheDocument());

    expect(screen.getByRole("link", { name: "SQL Injection" })).toHaveAttribute(
      "href",
      "/report/r1/finding/f-1"
    );

    await user.click(
      screen.getByRole("button", { name: "Expand details for SQL Injection" })
    );
    await user.click(await screen.findByRole("button", { name: "Label as Accept" }));
    expect(labelsAPI.setFindingLabel).toHaveBeenCalledWith("s1", "f-1", "accepted");
  });

  it("labels the keyboard cursor and warns when nothing is focused", async () => {
    renderDashboard();
    await waitFor(() => expect(screen.getByText("SQL Injection")).toBeInTheDocument());

    fireEvent.keyDown(document, { key: "a" });
    expect(toast.error).toHaveBeenCalledWith("No row focused — press J first");
    expect(labelsAPI.setFindingLabel).not.toHaveBeenCalled();

    fireEvent.keyDown(document, { key: "j" });
    fireEvent.keyDown(document, { key: "a" });
    expect(labelsAPI.setFindingLabel).toHaveBeenCalledWith("s1", "f-1", "accepted");
  });

  it("opens the shortcut overlay on ?", async () => {
    renderDashboard();
    await waitFor(() => expect(screen.getByText("SQL Injection")).toBeInTheDocument());
    fireEvent.keyDown(document, { key: "?" });
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText("Triage shortcuts")).toBeInTheDocument();
  });

  it("bulk-labels selected rows from the toolbar", async () => {
    const user = userEvent.setup();
    renderDashboard();
    await waitFor(() => expect(screen.getByText("SQL Injection")).toBeInTheDocument());

    await user.click(screen.getByRole("checkbox", { name: "Select SQL Injection" }));
    await user.click(screen.getByRole("checkbox", { name: "Select Hardcoded key" }));
    expect(screen.getByText("2 selected")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "False positive" }));
    expect(labelsAPI.setFindingLabel).toHaveBeenCalledTimes(2);
    expect(labelsAPI.setFindingLabel).toHaveBeenCalledWith("s1", "f-1", "false_positive");
    expect(labelsAPI.setFindingLabel).toHaveBeenCalledWith("s1", "f-2", "false_positive");
    await waitFor(() => expect(screen.queryByText("2 selected")).toBeNull());
  });
});
```

Caution: the bulk toolbar's "False positive" button and (if expanded) rail controls could collide by name — the toolbar test never expands a row, so `getByRole("button", { name: "False positive" })` is unique there. In test 1, scope the rail click with `await screen.findByRole(...)` after expansion.

- [ ] **Step 2: Run tests to verify they fail**

Run: `cmd /c npm test -- src/components/reports/TriageDashboard.test.jsx`
Expected: FAIL — current component has no `reportId` links, no checkboxes, no keyboard/label wiring.

- [ ] **Step 3: Implement `TriageDashboard.jsx` changes**

(a) imports — merge into the existing head (currently lines 1-4: `useState`, `useQuery`, `triageAPI`, `toast`):

```jsx
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { useQuery } from "@tanstack/react-query";
import { triageAPI } from "../../services/api";
import toast from "react-hot-toast";
import { Badge, AnimatedCounter } from "../ui/StyleComponents";
import { LabelControls } from "../triage/LabelControls";
import { ShortcutOverlay, KeyboardHintStrip } from "../triage/ShortcutOverlay";
import { useLabelFinding } from "../../hooks/useLabelFinding";
import { useRowSelection } from "../../hooks/useRowSelection";
import { useBulkLabel } from "../../hooks/useBulkLabel";
import { useTriageShortcuts } from "../../hooks/useTriageShortcuts";
import { LABEL_OPTIONS, displayLabel } from "../../utils/labels";
```

(b) replace `ScoreBadge` (lines 29-35):

```jsx
function ScoreBadge({ score, rank }) {
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border ${getScoreColor(score)}`}
      title={`AI score — rank #${rank}`}
    >
      <AnimatedCounter value={score} decimals={1} />
      <span className="sr-only">AI score</span>
    </span>
  );
}
```

(c) component signature + new state/hooks — replace line 123 and insert after the existing state block (lines 124-132), keeping `context`/`rescoreLoading` and the existing `useQuery` (lines 134-138) intact:

```jsx
export default function TriageDashboard({ scanId, reportId = scanId }) {
  const [expandedId, setExpandedId] = useState(null);
  const [cursorId, setCursorId] = useState(null);
  const [helpOpen, setHelpOpen] = useState(false);
  const [showContext, setShowContext] = useState(false);
  const [context, setContext] = useState({
    asset_criticality: "medium",
    data_classification: "internal",
    exposure_level: "internal_network",
    compliance_frameworks: [],
  });
  const [rescoreLoading, setRescoreLoading] = useState(false);

  const selection = useRowSelection();
  const { labelFinding, isPending: labelPending } = useLabelFinding({ reportId, scanId });
  const { applyLabels } = useBulkLabel({ reportId, scanId });

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["triage", scanId, context],
    queryFn: () => triageAPI.getTriage(scanId),
    enabled: !!scanId,
  });
```

(d) after the query, before `handleRescore`, add:

```jsx
  const findings = data?.ranked_findings ?? [];
  const orderedIds = findings.map((f) => f.finding_id);

  const moveCursor = (delta) => {
    if (!orderedIds.length) return;
    setCursorId((prev) => {
      const idx = prev && orderedIds.includes(prev) ? orderedIds.indexOf(prev) : -1;
      const base = idx === -1 ? (delta > 0 ? -1 : orderedIds.length) : idx;
      const next = Math.min(Math.max(base + delta, 0), orderedIds.length - 1);
      return orderedIds[next];
    });
  };

  useTriageShortcuts({
    enabled: !!data,
    onLabel: (label) => {
      if (!cursorId) {
        toast.error("No row focused — press J first");
        return;
      }
      labelFinding({ findingId: cursorId, label });
    },
    onMove: moveCursor,
    onToggleHelp: () => setHelpOpen((open) => !open),
  });

  useEffect(() => {
    if (!cursorId) return;
    const row = document.getElementById(`triage-row-${cursorId}`);
    row?.scrollIntoView?.({ block: "nearest" });
  }, [cursorId]);
```

(e) replace the ranked-findings list block (current lines 220-275: from `{/* Ranked findings list */}` through the closing of the `space-y-2` div) with:

```jsx
          {/* Ranked findings list */}
          {findings.length === 0 ? (
            <p className="text-gray-500 text-center py-8">No findings to display.</p>
          ) : (
            <div className="space-y-2">
              {selection.count > 0 && (
                <div
                  role="group"
                  aria-label="Bulk label actions"
                  className="flex flex-wrap items-center gap-3 p-3 bg-gray-800/60 border border-gray-700/60 rounded-lg"
                >
                  <span className="text-sm text-gray-300">{selection.count} selected</span>
                  {LABEL_OPTIONS.map((option) => (
                    <button
                      key={option.value}
                      type="button"
                      className="px-3 py-1.5 rounded-lg border border-gray-600/60 bg-gray-800/60 text-sm text-gray-300 hover:text-white hover:border-gray-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500"
                      onClick={async () => {
                        await applyLabels([...selection.selectedIds], option.value);
                        selection.clear();
                      }}
                    >
                      {option.label}
                    </button>
                  ))}
                  <button
                    type="button"
                    className="px-3 py-1.5 text-sm text-gray-400 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 rounded-lg"
                    onClick={selection.clear}
                  >
                    Clear
                  </button>
                </div>
              )}

              {findings.map((f, idx) => {
                const pc = PRIORITY_COLORS[f.priority.toLowerCase()] || PRIORITY_COLORS.informational;
                const isExpanded = expandedId === f.finding_id;
                const isCursor = cursorId === f.finding_id;
                return (
                  <motion.div
                    layout
                    key={f.finding_id}
                    id={`triage-row-${f.finding_id}`}
                    onClick={(e) => {
                      if (e.target.closest("a, button, input, label")) return;
                      setExpandedId(isExpanded ? null : f.finding_id);
                      setCursorId(f.finding_id);
                    }}
                    className={`bg-gray-800/30 border rounded-lg overflow-hidden transition-colors hover:border-gray-600/50 ${
                      isCursor ? "border-cyan-500/50 ring-1 ring-cyan-500/40" : "border-gray-700/50"
                    }`}
                  >
                    <div className="flex items-center gap-3 p-3">
                      <input
                        type="checkbox"
                        aria-label={`Select ${f.title}`}
                        checked={selection.isSelected(f.finding_id)}
                        onClick={(e) => {
                          e.stopPropagation();
                          selection.toggle(f.finding_id, { shift: e.shiftKey, orderedIds });
                        }}
                        className="rounded border-gray-600 bg-gray-800 focus-visible:ring-2 focus-visible:ring-cyan-500"
                      />

                      <span className="text-xs text-gray-500 w-5 shrink-0">
                        #{idx + 1}
                        <span className="sr-only"> AI rank</span>
                      </span>

                      <ScoreBadge score={f.composite_score} rank={idx + 1} />

                      <span
                        className={`px-1.5 py-0.5 rounded text-xs font-medium border shrink-0 ${pc.bg} ${pc.text} ${pc.border}`}
                      >
                        {f.priority}
                      </span>

                      <div className="flex-1 min-w-0">
                        <p className="text-sm text-white truncate">
                          <Link
                            to={`/report/${reportId}/finding/${f.finding_id}`}
                            className="hover:text-cyan-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 rounded"
                            onClick={(e) => e.stopPropagation()}
                          >
                            {f.title}
                          </Link>
                        </p>
                        <p className="text-xs text-gray-500 truncate">{f.file_path}</p>
                      </div>

                      {f.triage_label && (
                        <Badge variant="info" className="shrink-0">
                          Your label: {displayLabel(f.triage_label)}
                        </Badge>
                      )}

                      {f.sla_deadline && (
                        <span className="text-xs text-gray-500 shrink-0">SLA: {f.sla_deadline}</span>
                      )}

                      <button
                        type="button"
                        aria-expanded={isExpanded}
                        aria-label={`${isExpanded ? "Collapse" : "Expand"} details for ${f.title}`}
                        onClick={() => {
                          setExpandedId(isExpanded ? null : f.finding_id);
                          setCursorId(f.finding_id);
                        }}
                        className="p-1 rounded hover:bg-gray-700/60 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 shrink-0"
                      >
                        <svg
                          className={`w-4 h-4 text-gray-500 transition-transform ${isExpanded ? "rotate-180" : ""}`}
                          fill="none"
                          viewBox="0 0 24 24"
                          stroke="currentColor"
                        >
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                        </svg>
                      </button>
                    </div>

                    {isExpanded && (
                      <div className="px-3 pb-3 space-y-3 border-t border-gray-700/50 pt-3">
                        <div className="space-y-1">
                          <h5 className="text-xs font-medium text-gray-400 uppercase">Score Breakdown</h5>
                          <BreakdownBar label="Severity" value={f.score_breakdown.severity} color="bg-red-500" />
                          <BreakdownBar label="CVSS" value={f.score_breakdown.cvss} color="bg-purple-500" />
                          <BreakdownBar label="Exploitability" value={f.score_breakdown.exploitability} color="bg-orange-500" />
                          <BreakdownBar label="Business Impact" value={f.score_breakdown.business_impact} color="bg-blue-500" />
                          <BreakdownBar label="Compliance Risk" value={f.score_breakdown.compliance_risk} color="bg-green-500" />
                          <BreakdownBar label="EPSS" value={f.score_breakdown.epss} color="bg-pink-500" />
                          <BreakdownBar label="FP Adjustment" value={f.score_breakdown.false_positive_adjustment * 100} max={100} color="bg-gray-500" />
                        </div>
                        {f.ai_triage_summary && (
                          <div>
                            <h5 className="text-xs font-medium text-gray-400 uppercase mb-1">AI Triage Summary</h5>
                            <p className="text-sm text-gray-300 leading-relaxed">{f.ai_triage_summary}</p>
                          </div>
                        )}
                        <div>
                          <h5 className="text-xs font-medium text-gray-400 uppercase mb-2">
                            Your label (human truth)
                          </h5>
                          <LabelControls
                            value={f.triage_label}
                            disabled={labelPending}
                            onChange={(label) => labelFinding({ findingId: f.finding_id, label })}
                          />
                        </div>
                      </div>
                    )}
                  </motion.div>
                );
              })}
            </div>
          )}
```

Checkbox note: **only** the `onClick` handler shown above (no `onChange` — React warns on controlled checkboxes without `onChange` only if `readOnly` is absent; if the warning surfaces in tests, add `readOnly` alongside `checked`). The handler reads `e.shiftKey` for range-select and `stopPropagation` prevents the row's expand handler from firing.

(f) render the overlay + hint strip just before the component root's closing `</div>` (after the business-context sidebar block, before line 294's close):

```jsx
      <ShortcutOverlay isOpen={helpOpen} onClose={() => setHelpOpen(false)} />
      <KeyboardHintStrip />
```

- [ ] **Step 4: Wire `reportId` in `ReportDetails.jsx`** — the triage tab render (currently `<TriageDashboard scanId={report.scan_id} />`, around line 411) becomes:

```jsx
<TriageDashboard scanId={report.scan_id} reportId={reportId} />
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cmd /c npm test -- src/components/reports/TriageDashboard.test.jsx`
Expected: PASS (4 tests).

- [ ] **Step 6: Commit**

```powershell
git add frontend/src/components/reports/TriageDashboard.jsx frontend/src/components/reports/TriageDashboard.test.jsx frontend/src/components/reports/ReportDetails.jsx
git commit -m "feat: triage rows integrate labels keyboard bulk and motion"
```

---
