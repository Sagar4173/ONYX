# Post-QA Hardening — Implementation Plan

Spec: `docs/superpowers/specs/2026-10-20-post-qa-hardening-design.md`
Execution: subagent-driven (implementer per task, task review, final whole-branch review).

## Global Constraints

- Repo: `E:\Projects\ONYX`, branch `master`, HEAD starts at `fcc4472`. Nothing pushed unless asked.
- PowerShell 5.1. Backend tests: workdir `backend`, `.\\.venv\\Scripts\\python.exe -m pytest <files> -q`.
  Frontend: workdir `frontend`, `cmd /c "npx vitest run <files>"`; lint `cmd /c "npm run lint"`;
  build `cmd /c "npm run build"`; `cmd /c "npx prettier --write <files>"` before committing frontend files.
- TDD mandatory: write the failing test, run it, see it fail for the stated reason, then implement.
  No production code before a failing test. Preserve all unrelated behavior.
- Do not touch `.superpowers/`, `docs/` (controller owns docs), or unrelated files.
- Commit messages: `fix(hardening): …` (Tasks 1–3), `feat(hardening): …` (Tasks 4–5),
  `chore(hardening): …` (Task 6). One commit per task unless a task requires a test+impl split
  already stated in its brief; never push.
- Backend baseline: 759 passed. Frontend baseline: 406 passed (58 files). Lint baseline: 0 err / 10 warn.
- Known pre-existing LSP noise (pydantic mock constructor, fastapi.testclient import) is not a finding.

## Task 1 — Report metadata redaction (backend)

Spec §1. Add `backend/utils/report_metadata.py::redacted_report_metadata`, apply in
`routes/reports/detail.py` and `routes/reports/export.py`. Tests: helper unit + detail route +
JSON download. Full detail in `.superpowers/sdd/hardening-task-1-brief.md`.
Verification: new tests, `pytest tests/test_report_metadata_redaction.py tests/test_report_export_download.py -q`.

## Task 2 — Atomic pending-map writes + discard conflict (backend)

Spec §2 (pending map + discard + 409 + client regex). Add `_cas_pending_map`,
`_refresh_report`, `_MAX_CAS_ATTEMPTS`, `FixConflictError`, `APPROVAL_CLAIM_TTL_SECONDS`,
`_claim_is_stale`; rewrite `_store_pending`/`discard_pending`; map 409 in
`routes/auto_fix.py`; extend `classifyFixError`. Full detail in
`.superpowers/sdd/hardening-task-2-brief.md`.
Verification: `pytest tests/test_fix_runner.py tests/test_auto_fix_routes.py -q`; frontend
`useFixRun.test.jsx`.

## Task 3 — Atomic outcome write + approval claim (backend)

Spec §2 (outcome arrayFilters, claim marker, restore). Rewrite `_record_fix_outcome`;
rework `approve_fix` claim/restore; drop final `save()`. Full detail in
`.superpowers/sdd/hardening-task-3-brief.md`.
Verification: `pytest tests/test_fix_runner.py tests/test_auto_fix_routes.py -q`.

## Task 4 — Read-side path disambiguation (backend + frontend plumbing)

Spec §3. `get_fix_state(..., file_path=None)`, route query param, aiClient param,
`useFixRun({scanId, findingId, filePath})` with `filePath ?? null` in the query key,
`FindingDetail` passes `finding?.file_path`. Full detail in
`.superpowers/sdd/hardening-task-4-brief.md`.
Verification: `pytest tests/test_fix_runner.py tests/test_auto_fix_routes.py -q`;
`npx vitest run src/services/aiClient.test.js src/hooks/useFixRun.test.jsx src/components/reports/FixReviewSection.test.jsx`.

## Task 5 — UX polish (frontend)

Spec §4. Approving label/disabled (already disabled), "Propose again" gating,
`PrCard` "View PR" copy, tests updated. Full detail in
`.superpowers/sdd/hardening-task-5-brief.md`.
Verification: `npx vitest run src/components/reports/FixReviewSection.test.jsx`.

## Task 6 — Infra, gates, reviews, ledger

- `backend/.dockerignore`: add `.env`, `.env.*`, `!.env.example`.
- Prettier on all touched frontend files; full backend suite; full frontend suite; lint; build.
- Gates doc `docs/superpowers/plans/2026-10-20-post-qa-hardening-gates.md` (commit `docs: …`).
- Security review (metadata redaction + concurrency changes) and final whole-branch review
  over `fcc4472..HEAD`; resolve blocking findings; ledger update; concise user summary.

## Completion criteria

All new tests green, baselines grown only as expected, no unrelated diffs, doc record accurate,
final review verdict recorded, ledger updated, nothing pushed.
