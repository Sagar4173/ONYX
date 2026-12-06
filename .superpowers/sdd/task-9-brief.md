### Task 9: Frontend — `FindingCard` deep link + compact labels

**Files:**
- Modify: `frontend/src/components/reports/FindingCard.jsx` (props, title → `Link`, chips swap, compact row, `data-finding-card`) · `frontend/src/components/reports/ReportDetails.jsx:383` (pass `reportId`/`scanId`)
- Test: create `frontend/src/components/reports/FindingCard.test.jsx`

**Interfaces:**
- Consumes: `Link` from `react-router-dom`; `LabelControls` compact (Task 4); `useLabelFinding` (Task 3); `SecretFindingChips` (Task 8).
- Produces: `FindingCard({ finding, index, reportId, scanId, focused = false, onSelect })` — title becomes a deep link to `/report/${reportId}/finding/${finding.id}`; the two inline secret-chip blocks are replaced by `<SecretFindingChips finding={finding} />` (identical rendering); a compact `LabelControls` row renders above the description; container gains `data-finding-card`, `onMouseDown={() => onSelect?.()}` and focus-ring class when `focused` (wired by Task 11). `reportId`/`scanId` are passed from `ReportDetails` — existing callers of `FindingCard` outside `ReportDetails` are none (only `ReportDetails.jsx:383`).

- [ ] **Step 1: Write the failing test** — create `frontend/src/components/reports/FindingCard.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { labelsAPI } from "../../services/api";
import FindingCard from "./FindingCard";

vi.mock("../../services/api", () => ({
  labelsAPI: { setFindingLabel: vi.fn() },
}));

vi.mock("react-hot-toast", () => {
  const toastMock = Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() });
  return { default: toastMock };
});

const FINDING = {
  id: "f-1",
  severity: "high",
  scanner: "semgrep",
  title: "SQL Injection",
  description: "User input flows into query",
  file_path: "app.py",
  line_number: 12,
  remediation: "Use parameterized queries",
  triage_label: null,
};

function renderCard(props = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <FindingCard finding={FINDING} index={0} reportId="r1" scanId="s1" {...props} />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  labelsAPI.setFindingLabel.mockResolvedValue({ triage_label: "accepted" });
});

describe("FindingCard", () => {
  it("deep-links the title to the finding route", () => {
    renderCard();
    expect(screen.getByRole("link", { name: "SQL Injection" })).toHaveAttribute(
      "href",
      "/report/r1/finding/f-1"
    );
    expect(screen.getByText("app.py")).toBeInTheDocument();
  });

  it("labels compactly via the inline controls", async () => {
    const user = userEvent.setup();
    renderCard();
    await user.click(screen.getByRole("button", { name: "Label as Accept" }));
    expect(labelsAPI.setFindingLabel).toHaveBeenCalledWith("s1", "f-1", "accepted");
  });

  it("renders secret heuristic chips from the shared component", () => {
    renderCard({
      finding: {
        ...FINDING,
        scanner: "gitleaks",
        title: "Secret key leaked",
        metadata: { is_likely_real: false, is_placeholder: true },
      },
    });
    expect(screen.getByText("Placeholder Credential")).toBeInTheDocument();
  });

  it("marks the focused card and reports selection", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    const { container } = renderCard({ focused: true, onSelect });
    expect(container.querySelector("[data-finding-card]")).toHaveClass("ring-1");
    await user.click(screen.getByRole("heading", { name: /SQL Injection/ }));
    expect(onSelect).toHaveBeenCalled();
  });
});
```

Note: line number renders as `:12` appended inside the file-path span — do not assert on `:12` as its own text node (it is a text sibling). The title `h4` contains the `Link`; clicking the heading works because the click bubbles from the link... assert selection via `onMouseDown` — if `userEvent.click` does not trigger `onMouseDown` assertions reliably, use `fireEvent.mouseDown(screen.getByRole("link", ...))` instead.

- [ ] **Step 2: Run tests to verify they fail**

Run: `cmd /c npm test -- src/components/reports/FindingCard.test.jsx`
Expected: FAIL — title is not a link; no compact controls; no `data-finding-card`.

- [ ] **Step 3: Implement `FindingCard.jsx` changes**

(a) add imports:

```jsx
import { Link } from "react-router-dom";
import { SecretFindingChips } from "./SecretFindingChips";
import { LabelControls } from "../triage/LabelControls";
import { useLabelFinding } from "../../hooks/useLabelFinding";
```

(b) signature (line 10) becomes:

```jsx
const FindingCard = ({ finding, index, reportId, scanId, focused = false, onSelect }) => {
  const { labelFinding, isPending } = useLabelFinding({ reportId, scanId });
```

(c) on the `motion.div` root (line 20): add `data-finding-card` and `onMouseDown={() => onSelect?.()}` props, and extend `className` (line 25) with `` `${focused ? " ring-1 ring-cyan-500/50" : ""}` ``.

(d) delete the two inline chip blocks (current lines 39-51) and put `<SecretFindingChips finding={finding} />` in their place inside the chip row.

(e) title (current line 54) becomes:

```jsx
          <h4 className="text-base sm:text-lg font-semibold mb-2 break-words">
            <Link
              to={`/report/${reportId}/finding/${finding.id}`}
              className="text-white hover:text-cyan-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 rounded"
            >
              {finding.title}
            </Link>
          </h4>
```

(f) immediately after the title `h4` (before the entropy block), add the compact row:

```jsx
          <div className="mb-3" onMouseDown={(e) => e.stopPropagation()}>
            <LabelControls
              compact
              value={finding.triage_label}
              disabled={isPending}
              onChange={(label) => labelFinding({ findingId: finding.id, label })}
            />
          </div>
```

(g) `ReportDetails.jsx:383` — replace:

```jsx
< FindingCard finding={finding} index={i} />
```

with (no leading space):

```jsx
<FindingCard finding={finding} index={i} reportId={reportId} scanId={report.scan_id} />
```

- [ ] **Step 4: Run tests to verify they pass + regressions**

Run: `cmd /c npm test -- src/components/reports/`
Expected: PASS (4 FindingCard + any others in the folder).

- [ ] **Step 5: Commit**

```powershell
git add frontend/src/components/reports/FindingCard.jsx frontend/src/components/reports/ReportDetails.jsx frontend/src/components/reports/FindingCard.test.jsx
git commit -m "feat: FindingCard deep links and compact labels"
```

---
