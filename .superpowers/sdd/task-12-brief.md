### Task 12: Gates — verification + visual QA doc

**Files:**
- Create: `docs/superpowers/plans/2026-10-17-ai-surfaces-ux-phase02-gates.md`
- Modify: none in `src/` (formatting only — `npx prettier --write` on every file this plan touched)

**Interfaces:**
- Consumes: all Tasks 1-11; baseline numbers — backend **713 passed**, evals **36**, frontend **220/220 (27 files)**, lint **2951 errors / 10 warnings**, build exit 0.
- Produces: recorded gate evidence + human visual-QA checklist (mirrors the Plan-1 gate doc precedent). Backend must read **714 passed** (Task 1 adds one test); frontend count = 220 baseline + new tests from Tasks 3/4/5/6/7/8/9/10/11 — record the actual number, do not hardcode.

- [ ] **Step 1: Prettier on touched files**

Run (from `frontend/`): `cmd /c npx prettier --write src/services/api.js src/utils/labels.js src/hooks/useLabelFinding.js src/hooks/useLabelFinding.test.jsx src/hooks/useTriageShortcuts.js src/hooks/useTriageShortcuts.test.jsx src/hooks/useRowSelection.js src/hooks/useRowSelection.test.jsx src/hooks/useBulkLabel.js src/hooks/useBulkLabel.test.jsx src/components/triage/LabelControls.jsx src/components/triage/ShortcutOverlay.jsx src/components/triage/LabelControls.stories.jsx src/components/ui/StyleComponents.jsx src/components/reports/SecretFindingChips.jsx src/components/reports/FindingCard.jsx src/components/reports/FindingCard.test.jsx src/components/reports/TriageDashboard.jsx src/components/reports/TriageDashboard.test.jsx src/components/reports/ReportDetails.jsx src/components/reports/ReportDetails.findings-keyboard.test.jsx src/pages/FindingDetail.jsx src/pages/FindingDetail.test.jsx src/layouts/MainLayout.jsx`

(drop any path that does not exist by then — the command must exit 0 with zero "not found" errors.)

- [ ] **Step 2: Full gate battery**

```powershell
# backend (from E:\Projects\ONYX\backend)
& ".venv\Scripts\python.exe" -m pytest tests/ -q          # expect: 714 passed
& ".venv\Scripts\python.exe" -m pytest tests/ -q -m eval  # expect: 36 passed

# frontend (from E:\Projects\ONYX\frontend)
cmd /c npm test     # expect: all suites pass (220 baseline + new)
cmd /c npm run lint # expect: <= 2951 errors / 10 warnings AND zero new warnings in touched files
cmd /c npm run build # expect: exit 0
```

If any gate fails: fix before proceeding (never record a failing gate as done). Lint delta rule: total errors must not exceed 2951 (warnings ≤ 10); additionally spot-check `cmd /c npx eslint <touched files>` reports 0 problems in files this plan created/edited.

- [ ] **Step 3: Create `docs/superpowers/plans/2026-10-17-ai-surfaces-ux-phase02-gates.md`**

Template (fill in real numbers/commands as run):

```markdown
# UX Track Plan 2 — Gates & Visual QA

Date: <date> · branch: master · commits: <task commits 1..11>

## Automated gates
| Gate | Command | Expected | Actual | Status |
|---|---|---|---|---|
| Backend unit | pytest tests/ -q | 714 passed | <n> | <ok/fail> |
| Backend evals | pytest tests/ -q -m eval | 36 passed | <n> | <ok/fail> |
| Frontend unit | npm test | all pass | <n>/<n> | <ok/fail> |
| Frontend lint | npm run lint | <= 2951 err / 10 warn | <n>/<n> | <ok/fail> |
| Frontend build | npm run build | exit 0 | exit <n> | <ok/fail> |

## Visual QA checklist (manual, dev servers up)
- [ ] /report/:reportId/finding/:findingId deep link from FindingCard title renders header, sections, action rail
- [ ] Unknown finding id → "Finding not found" EmptyState → Back to report
- [ ] Label from action rail: instant chip update, rollback toast on API failure (kill uvicorn to test)
- [ ] Triage tab: score AnimatedCounter re-ranks with layout animation on refetch; reduced-motion media emulation → instant swap, no count-up
- [ ] Triage rows: title deep links, expanded "Your label (human truth)" controls work
- [ ] Keyboard: A/F/D/U label, J/K move + scroll, ? overlay, hint strip; typing in chat/search does NOT trigger; guard toast when unfocused
- [ ] Bulk: checkbox + shift-range select, toolbar apply, 5s undo toast restores all, partial failure shows "N/M restored"
- [ ] LabelControls story renders in isolation
- [ ] Focus-visible rings on all new interactive elements
```

- [ ] **Step 4: Commit the gate doc**

```powershell
git add docs/superpowers/plans/2026-10-17-ai-surfaces-ux-phase02-gates.md
git commit -m "docs: UX Track plan 2 gates"
```

---
