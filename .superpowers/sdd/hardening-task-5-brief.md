# Task 5 brief — Approval in-flight and PR link polish (frontend)

Read first: spec §4 (`docs/superpowers/specs/2026-10-20-post-qa-hardening-design.md`). HEAD is
`ad8a1c3`; Tasks 1–4 are complete. Frontend only; no backend changes.

## `frontend/src/components/reports/FixReviewSection.jsx`

1. Approve button (currently `:153-155`):
   - label becomes `{isApproving ? "Approving…" : "Approve & open PR"}`
   - keep `disabled={isApproving}` (Reject is already disabled).
2. `PrCard` (`:43-61`): the link text becomes
   `{run.pr_number != null ? `PR #${run.pr_number}` : "View PR"}` — never `PR #open`.
   Keep the external-link icon and href.

## `frontend/src/components/reports/FixTriggerCard.jsx`

Propose button (`:30-40`): `disabled={!approvalRequired || fix.isApproving}`. Keep
`isLoading={fix.isProposing}` and the existing explain-mode title behavior. Optionally add a
tooltip title only while `fix.isApproving` ("Approval in progress…"); do not change labels.

## Tests — `frontend/src/components/reports/FixReviewSection.test.jsx`

- Update `"disables review actions while approval is in flight"` (`:238-260`):
  after confirming, assert the approve button is disabled and named `"Approving…"` (no longer
  "Approve & open PR"), Reject stays disabled, and the `"Propose again"` button is disabled
  for the duration; resolve and keep the final `PR #11` assertion.
- Update `"renders a hydrated opened PR without verification details"` (`:311-328`): link name
  is `"View PR"` with the same href.
- Existing `PR #9`/`PR #7`/`PR #8`/`PR #3` assertions must stay green (pr_number known).
- Add one assertion-focus check that the approve label returns after the mutation settles is
  not needed; the existing final assertions cover the transition.

## Verification

- `cmd /c "npx vitest run src/components/reports/FixReviewSection.test.jsx"` (workdir
  `frontend`).
- `cmd /c "npx prettier --write src/components/reports/FixReviewSection.jsx src/components/reports/FixTriggerCard.jsx src/components/reports/FixReviewSection.test.jsx"`
- Full frontend suite not required here (Task 6 gate).

## Commit + report

One commit: `feat(hardening): approval in-flight and PR link polish`.
Write `.superpowers/sdd/hardening-task-5-report.md`; return only status, commit range,
one-line test summary, concerns.
