### Task 7: Hydrated render coverage (section + finding page)

**Files:**
- Test: `frontend/src/components/reports/FixReviewSection.test.jsx`
- Test: `frontend/src/pages/FindingDetail.test.jsx`

**Interfaces:**
- Consumes: Task 6 hook behavior; existing components (`FixReviewSection`, `FixTriggerCard`, `VerifiedBadge`, `PrCard` â€” all null-safe for missing `verification`/`pr_number`/`branch`; `FixReviewSection.jsx:135` guards `Array.isArray(run.gate_failures)`, `:174-179` PR branch, `VerifiedBadge.jsx:6` `verification?.total_findings`).
- Produces: regression coverage that a reload-style hydrate renders the review UI with no propose call.

- [ ] **Step 1: Update FixReviewSection test mocks**

In `frontend/src/components/reports/FixReviewSection.test.jsx` replace the mock factory (lines 6-10) with:

```js
vi.mock("../../services/aiClient", () => ({
  autoFixPropose: vi.fn(),
  autoFixApprove: vi.fn(),
  autoFixGetState: vi.fn(),
  autoFixDiscard: vi.fn(),
  getAIFeatures: vi.fn(),
}));
```

Replace the import (line 21) with:

```js
import { autoFixPropose, autoFixApprove, autoFixGetState, getAIFeatures } from "../../services/aiClient";
```

Replace `beforeEach` (lines 54-57) with:

```js
beforeEach(() => {
  vi.clearAllMocks();
  getAIFeatures.mockResolvedValue({ auto_fix_requires_approval: true });
  autoFixGetState.mockResolvedValue({ status: "none", finding_id: "f-1" });
});
```

- [ ] **Step 2: Add the hydrated render tests**

Append inside the `describe("fix-PR flow", ...)` block of `FixReviewSection.test.jsx`:

```js
  it("renders a hydrated pending proposal with review actions and no propose call", async () => {
    autoFixGetState.mockResolvedValue({
      status: "awaiting_approval",
      finding_id: "f-1",
      file_path: "src/app.py",
      diff: "@@ -1,1 +1,1 @@\n-old line\n+new line",
      model_used: "groq/openai/gpt-oss-120b",
      created_at: "2026-10-19T00:00:00Z",
    });
    renderHarness();

    await screen.findByText("Fix-PR review");
    expect(screen.getByTestId("rdv").textContent).toContain("new line");
    expect(screen.getByRole("button", { name: /Approve & open PR/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reject" })).toBeInTheDocument();
    expect(autoFixPropose).not.toHaveBeenCalled();
  });

  it("renders a hydrated opened PR without verification details", async () => {
    autoFixGetState.mockResolvedValue({
      status: "verified",
      finding_id: "f-1",
      file_path: "src/app.py",
      pr_url: "https://x/pull/7",
    });
    renderHarness();

    await screen.findByText("Fix-PR review");
    expect(screen.getByRole("link", { name: /PR #open/ })).toHaveAttribute(
      "href",
      "https://x/pull/7"
    );
    expect(screen.getByText(/re-scan no longer detects/)).toBeInTheDocument();
    expect(screen.queryByText("Verification could not run")).toBeNull();
    expect(autoFixPropose).not.toHaveBeenCalled();
  });
```

- [ ] **Step 3: Update FindingDetail test mocks**

In `frontend/src/pages/FindingDetail.test.jsx` add to the mock factory (after `autoFixApprove: vi.fn(),` at line 25):

```js
    autoFixGetState: vi.fn(),
    autoFixDiscard: vi.fn(),
```

Update the import (line 7):

```js
import {
  getAIFeatures,
  runInvestigate,
  autoFixPropose,
  autoFixApprove,
  autoFixGetState,
} from "@services/aiClient";
```

Add to `beforeEach` (after line 115 `autoFixPropose.mockResolvedValue(FIX_AWAITING);`):

```js
  autoFixGetState.mockResolvedValue({ status: "none", finding_id: "f-1" });
```

- [ ] **Step 4: Add the reload integration test**

Append inside the `describe("FindingDetail", ...)` block:

```js
  it("re-hydrates a persisted pending proposal on load", async () => {
    autoFixGetState.mockResolvedValue({
      status: "awaiting_approval",
      finding_id: "f-1",
      file_path: "app.py",
      diff: "@@ -1,1 +1,1 @@\n-old\n+new",
      model_used: "groq/openai/gpt-oss-120b",
      created_at: "2026-10-19T00:00:00Z",
    });
    renderPage();

    await screen.findByText("Fix-PR review");
    expect(screen.getByRole("button", { name: /Approve & open PR/ })).toBeInTheDocument();
    expect(autoFixPropose).not.toHaveBeenCalled();
  });
```

- [ ] **Step 5: Run both test files**

Run (workdir `frontend`): `cmd /c "npx vitest run src/components/reports/FixReviewSection.test.jsx src/pages/FindingDetail.test.jsx"`

Expected: FAIL first (before Step 2/4 code is present the tests don't exist yet â€” add tests first, run to see failure due to `autoFixGetState` not being wired â†’ actually these are pure test additions; run after adding to confirm they FAIL before Task 6 hook changes only if Task 6 not yet done. Since Task 6 is a prerequisite and already done, expect all to PASS; if they fail, fix mock defaults).

- [ ] **Step 6: Prettier + commit**

```powershell
cmd /c "npx prettier --write src/components/reports/FixReviewSection.test.jsx src/pages/FindingDetail.test.jsx"
git add frontend/src/components/reports/FixReviewSection.test.jsx frontend/src/pages/FindingDetail.test.jsx
git commit -m "test(fix-pr): hydrated render coverage for review section and finding page"
```

---


