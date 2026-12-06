# Task 12 Report — Gates: verification + visual-QA doc

**Status: DONE** (2 commits; all automated gates green)

## Step 1 — Prettier

Path check: brief list had two wrong paths; corrected before running.
- `src/hooks/useBulkLabel.js` → actual file is `src/hooks/useBulkLabel.jsx` (used)
- `src/components/triage/LabelControls.stories.jsx` → actual file is `src/stories/LabelControls.stories.jsx` (used)
- Added 4 plan-touched files omitted from the brief list (brief says "every file this plan touched"): `LabelControls.test.jsx`, `ShortcutOverlay.test.jsx`, `AnimatedCounter.test.jsx`, `labelsAPI.test.js`

Command (from `frontend/`, exit 0, zero "not found"):
`cmd /c npx prettier --write` on all 28 files (24 brief-listed-with-corrections + 4 touched extras).

Changed files (4, formatting only): `src/services/api.js`, `src/components/reports/TriageDashboard.jsx`, `src/components/reports/ReportDetails.jsx`, `src/layouts/MainLayout.jsx`. All other files reported "unchanged". Diff inspected — pure prettier reflow, no semantic changes.

→ Formatting commit: **dcc1f42 `style: prettier pass on plan-2 files`** (4 files, +134/−51)

## Step 2 — Gate battery (all from real runs)

### Backend (workdir `E:\Projects\ONYX\backend`)

`& ".venv\Scripts\python.exe" -m pytest tests/ -q` → **714 passed in 33.36s**, exit 0

`& ".venv\Scripts\python.exe" -m pytest tests/ -q -m eval` → **714 deselected / 0 selected, exit 5** — brief's command selects nothing; eval goldens live in `backend/evals/` and `pytest.ini` `testpaths = tests` excludes them.

`& ".venv\Scripts\python.exe" -m pytest evals/ -q -m eval` → **36 passed in 3.25s**, exit 0 (project-standard command per Plan-1 gates doc + Phases 1–4 plans; matches expected 36)

### Frontend (workdir `E:\Projects\ONYX\frontend`)

`cmd /c npm test` → **Test Files 39 passed (39) · Tests 263 passed (263)**, exit 0 (27.18s)

`cmd /c npm run lint` → **✖ 2917 problems (2907 errors, 10 warnings)**, exit 1 (count-based gate; problems present → nonzero exit is normal)
- Gate baseline: 2951 err / 10 warn → current 2907/10 = **Δ −44 errors / 0 new warnings** (both numbers recorded in doc). The user's expected 2945 dropped further because the prettier pass fixed ~38 prettier/prettier errors.
- Spot-check `cmd /c npx eslint <28 touched files>` → **0 errors, 1 warning**: `TriageDashboard.jsx:223` unused `result`. Verified pre-existing via `git show e4cffcc^:...TriageDashboard.jsx` (present before the plan; part of the 10-warning baseline). Not a new warning; left alone per Task 12's "Modify: none in src/ (formatting only)".

`cmd /c npm run build` → **exit 0** (pre-existing chunk-size + Vite CJS-deprecation warnings only)

## Step 3 — Doc

Created `docs/superpowers/plans/2026-10-17-ai-surfaces-ux-phase02-gates.md` per the brief's template:
- Date 2026-10-18, branch master, all 12 task SHAs + formatting commit listed
- Automated-gates table filled with real Actual/Status from the runs above; notes document the eval-command correction, both lint numbers, prettier corrections/additions, build warnings
- Visual QA checklist: all 9 items UNCHECKED (for the human)

## Step 4 — Doc commit

**3af3c0b `docs: UX Track plan 2 gates`** (1 file, 33 insertions). Only that file staged; nothing under `.superpowers/` staged.

## Files changed

- dcc1f42: frontend/src/services/api.js, frontend/src/components/reports/TriageDashboard.jsx, frontend/src/components/reports/ReportDetails.jsx, frontend/src/layouts/MainLayout.jsx
- 3af3c0b: docs/superpowers/plans/2026-10-17-ai-surfaces-ux-phase02-gates.md (create)
- This report: .superpowers/sdd/task-12-report.md (untracked, not committed)

## Concerns

1. Brief typo: `pytest tests/ -q -m eval` cannot work (0 selected); used `pytest evals/ -q -m eval` per project convention — recorded in doc.
2. Pre-existing unused-var warning in `TriageDashboard.jsx:223` blocks a literal "0 eslint problems" spot-check; it predates the plan and is inside the 10-warning baseline — left unfixed (would violate "none in src/").
3. Working tree still has unrelated pre-existing changes (backend/frontend `.env.example`, lots of untracked `.superpowers/` artifacts) — untouched, not staged.

## Fix: final-review findings

### What changed

**Finding 1 (Important) — checkbox focus defeated triage shortcuts.**
`frontend/src/hooks/useTriageShortcuts.js`: the input-branch guard suppressed ALL `<input>` targets as typing context, so after clicking a bulk-selection checkbox in TriageDashboard the focused checkbox swallowed every keydown and J/K/A/F/D/U/? were dead until blur. Added module-scope allow-list `NON_TEXT_INPUT_TYPES = new Set(["checkbox", "radio", "button", "submit"])` and changed the guard to `suppressForInput = tag === "input" && !NON_TEXT_INPUT_TYPES.has(target.type)` — only known non-text input types bypass suppression, so exotic input types stay suppressed (safer direction per brief). TEXTAREA/SELECT/contentEditable suppression unchanged.

**Finding 2 (Minor) — shortcuts fired behind the help dialog.**
- `TriageDashboard.jsx:202` — `enabled: !!data` → `enabled: !!data && !helpOpen`
- `ReportDetails.jsx:131` — `enabled: activeTab === "findings" && !!report` → `enabled: activeTab === "findings" && !!report && !helpOpen`

Each file's existing condition preserved; only the `&& !helpOpen` conjunct added. `helpOpen` state already existed in both files (declared well above the hook call).

### RED/GREEN evidence (TDD)

RED — tests added first, run from `E:\Projects\ONYX\frontend` via `cmd /c npm test -- src/hooks/useTriageShortcuts.test.jsx`:

```
 ❯ src/hooks/useTriageShortcuts.test.jsx (6 tests | 1 failed) 29ms
     × fires shortcuts while a checkbox input has focus 6ms
 Test Files  1 failed (1)
      Tests  1 failed | 5 passed (6)
 FAIL  src/hooks/useTriageShortcuts.test.jsx > useTriageShortcuts > fires shortcuts while a checkbox input has focus
 AssertionError: expected "vi.fn()" to be called with arguments: [ 'accepted' ]
 Number of calls: 0
 ❯ src/hooks/useTriageShortcuts.test.jsx:56:21
```

(new checkbox test FAILED as required; new `<input type="text">` suppression test passed pre-fix, guarding the text-input case)

GREEN — same command after the hook fix:

```
 Test Files  1 passed (1)
      Tests  6 passed (6)
```

New tests: `fires shortcuts while a checkbox input has focus` (regression guard, Finding 1) and `suppresses keys on a text input` (explicit `<input type="text">` non-firing guard; the pre-existing test used an untyped input). Existing typing/modifier/disabled/mapping/help tests all stayed green. No component tests added (Finding 2 is caller-side gating).

### Full suite + lint (before committing, workdir `E:\Projects\ONYX\frontend`)

- `cmd /c npm test` → **Test Files 39 passed (39) · Tests 265 passed (265)** (263 baseline + 2 new), exit 0
- `cmd /c npm run lint` → **✖ 2917 problems (2907 errors, 10 warnings)** — identical to baseline 2907/10 (Δ 0/0); touched files clean (hook/test/ReportDetails 0 problems; TriageDashboard only the pre-existing unused-`result` warning already inside the 10-warning baseline). An intermediate run showed +2 prettier errors from my hook formatting; fixed with `eslint --fix` on the hook and re-ran both gates green.

### Commit

**382b6dab2b24ff2633a5061d565879c70a816dd9 `fix: triage shortcuts survive checkbox focus and pause behind help overlay`**
4 files changed, 26 insertions(+), 3 deletions(-) — exactly the 4 allowed files staged; nothing under `.superpowers/` staged.
