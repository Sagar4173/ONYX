# ONYX GitHub App Gate 2B Implementation Plan

Status: Completed

**Goal:** Complete the accepted 2B scope from
`docs/superpowers/specs/2026-12-11-onyx-github-app-gate-design.md`:
SARIF 2.1.0 export and stale-run reconciliation.

**Scope:** SARIF builder, authenticated download endpoint, CLI `--sarif`,
stale queued/running recovery, terminal unpublished-check republishing, and
pending-evaluation recovery. Changed-files-only execution and `fail_on_critical`
wiring remain out of scope for 2B.

## Tasks

1. Add `backend/services/gate/sarif.py`.
   - Build SARIF 2.1.0 from a `GateRun`.
   - One rule per unique `rule_id`; levels error/warning/note.
   - Relative-path locations, line fallback to 1, SHA-256 fingerprints.
   - Scanner errors become warning notifications.
2. Add `GET /api/ci/gate/{gate_id}/sarif` to `backend/routes/ci_gate.py`.
   - Reuse `get_run_for_user` and existing `read:gate`/`write:gate` scopes.
   - 404 for hidden runs, 409 for queued/running, 60/minute.
   - `application/sarif+json` plus attachment filename.
3. Add `--sarif PATH` to `backend/cli/onyx.py`.
   - Download after a terminal poll; write via temp file plus `os.replace`.
   - Download/write failure warns on stderr without changing the gate exit code.
4. Add `backend/services/gate/recovery.py`.
   - Reconcile stale queued/running runs to `ERROR` with conditional updates.
   - Republish terminal GitHub runs whose check is unpublished or pending.
   - Apply newer pending evaluations; bound at two; fail closed at the bound.
   - Skip GitHub check updates when `GITHUB_APP_ENABLED=false`.
5. Start the recovery loop from `backend/app.py`.
   - Immediate pass after startup; repeat every
     `GATE_RECOVERY_INTERVAL_SECONDS`; cancel on shutdown.
6. Update `docs/CI_GATE.md`, `docs/API.md`, `docs/ARCHITECTURE.md`,
   `docs/PROJECT_STATUS.md`, and `docs/ROADMAP.md`.
7. Verify with targeted suites, the full backend suite, Ruff, and an OpenAPI
   inventory check.

## Acceptance

- [x] SARIF document shape, rules, levels, locations, and fingerprints pass.
- [x] SARIF route auth, 404, and 409 behavior pass.
- [x] CLI writes a complete SARIF file atomically.
- [x] Stale runs become terminal errors and clear claims.
- [x] Terminal unpublished GitHub checks are republished.
- [x] Pending evaluations are applied or fail closed at the bound.
- [x] Recovery loop starts and stops without delaying readiness.
- [x] Full backend suite, Ruff, and OpenAPI inventory pass.

## Verification

- Targeted gate suites: 35 passing.
- Full backend suite: 1391 passing, 4 skipped.
- Ruff: clean.
- OpenAPI: 183 paths / 208 operations.
- Live 2A routes confirmed at `https://onyx.ajuna.website`
  (`/api/ci/gate` and `/api/github` return `401`; webhook returns `503`
  until the App is configured).
