# ONYX Secret Response Workflow Implementation Plan

> **For agentic workers:** Execute this plan task-by-task. Each task ends with an independently testable deliverable. Do not commit, push, or release until the user explicitly approves those actions.

**Goal:** Add an accountable, project-isolated secret response workflow to Secret History with confirmation, rotation guidance, evidence, timeline, and audit.

**Architecture:** Separate human response state (`SecretResponse`) from automatic detection state (`SecretRecord`). Extend the existing `/secret-history` API and UI, enforce project membership on every endpoint, preserve per-secret fingerprints from detect-secrets, and claim legacy records through their scan ids.

**Tech Stack:** FastAPI, Beanie/MongoDB, Pydantic v2, pytest, React, TanStack Query, Tailwind, Vitest/Testing Library.

## Global Constraints

- Never store, accept, return, or log plaintext secret values.
- Never fetch user-supplied evidence URLs server-side.
- Detection status is automatic; only response state is human-writable.
- All secret-history reads/writes require project access; inaccessible resources return 404.
- No commits, pushes, or production promotion without explicit user approval.
- Do not commit `code-scanning-alerts.csv` or `codeql-open-alerts*.json`.
- Preserve existing ONYX styling, auth, audit, and route registration patterns.

---

### Task 1: Models and Beanie registration

**Files:**
- Modify: `backend/models/secret_history.py`
- Modify: `backend/database.py`
- Create: `backend/tests/test_secret_models.py`

**Interfaces:**
- `SecretResponseStatus` enum with five values.
- `SecretResponse` document with `secret_record_id`, `project_id`, `status`, `owner`, `note`, `reference`, `created_at`, `updated_at`, `created_by`, `updated_by`, `updated_by_name`, `revision`, `events`.
- `SecretResponseEvent` embedded model.
- `SecretRecord` gains `project_id`, `user_id`, `rule_id`, `scanner`.
- `SecretTrendPoint` gains `project_id`.
- `database.DOCUMENT_MODELS` tuple includes all three secret models.

**Steps:**
- [x] Write failing tests asserting the three secret models are in `DOCUMENT_MODELS`, `SecretResponseStatus` values, default response status, event cap constant, and indexes.
- [x] Run `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_secret_models.py -q` and confirm failure.
- [x] Implement the models and module-level `DOCUMENT_MODELS` in `database.py`.
- [x] Run the test and the full backend suite.
- [x] Run Ruff on changed files.

### Task 2: Preserve per-secret identity from detect-secrets

**Files:**
- Modify: `backend/services/scanning/scanners/real_scanner.py`
- Modify: `backend/routes/webhook/scan_operations.py`
- Modify: `backend/services/scanning/secrets/secret_history_service.py`
- Create: `backend/tests/test_secret_identity.py`

**Interfaces:**
- Real scanner secret finding dicts include `secret_type`, `hashed_secret`, `is_secret`, `is_verified`.
- `_finding_metadata` preserves `hashed_secret`, `secret_type`, `is_secret`, `is_verified` in addition to dependency fields.
- Secret history prefers `metadata["hashed_secret"]`, then `metadata["secret_type"]`, then `rule_id`.

**Steps:**
- [x] Write failing tests for `_finding_metadata` preservation and real-scanner mapping from a sample detect-secrets JSON structure.
- [x] Run the tests and confirm failure.
- [x] Implement the mapping and allowlist changes.
- [x] Run targeted tests and the full backend suite.
- [x] Verify no raw secret value enters metadata.

### Task 3: Rotation playbooks

**Files:**
- Create: `backend/services/scanning/secrets/secret_playbooks.py`
- Create: `backend/tests/test_secret_playbooks.py`

**Interfaces:**
- `PLAYBOOKS: dict[str, dict]`
- `get_playbook(secret_type: str, rule_id: str) -> dict`
- Each playbook: `id`, `title`, `summary`, `steps` (list of `{title, body}`), `provider_url`.

**Steps:**
- [x] Write failing tests for AWS, GitHub, Google, Azure, Stripe, Slack, private key, database, JWT, and generic fallback mapping.
- [x] Implement the playbooks with revoke-first guidance and official docs URLs.
- [x] Assert every playbook has at least four steps and a non-empty HTTPS provider URL.
- [x] Run tests and Ruff.

### Task 4: Secret response service

**Files:**
- Create: `backend/services/scanning/secrets/secret_response_service.py`
- Create: `backend/tests/test_secret_response_service.py`

**Interfaces:**
- `ALLOWED_TRANSITIONS`
- `validate_evidence(status, note, reference, owner) -> None`
- `SecretResponseService.get_for_record(record_id)`
- `SecretResponseService.get_for_records(record_ids) -> dict[str, SecretResponse]`
- `SecretResponseService.get_for_project(project_id) -> list[SecretResponse]`
- `SecretResponseService.record_response(record, project, user, status, note, reference, owner) -> SecretResponse`
- `SecretResponseService.append_system_event(record_id, action, note) -> None`
- `SecretResponseService.serialize(doc, include_events=False) -> dict`
- `SecretResponseService.default_payload(record_id) -> dict`

**Validation rules:**
- Transition matrix from the spec.
- Required note for terminal states.
- Same-state requires at least one evidence field.
- Note/reference/owner sanitization and length limits.
- URL scheme/host and embedded-credential rejection.
- Secret-like value guard.
- Event cap 100 using `$push` + `$slice`.
- 409 on revision conflict or duplicate creation.

**Steps:**
- [x] Write failing tests for valid/invalid transitions, required evidence, same-state evidence, sanitization, URL rejection, secret-like rejection, serialization, and event cap.
- [x] Implement the service using `find_one_and_update` with `revision` and atomic `$push`.
- [x] Run targeted tests and Ruff.

### Task 5: Project-scoped secret history and legacy claiming

**Files:**
- Modify: `backend/services/scanning/secrets/secret_history_service.py`
- Create: `backend/tests/test_secret_history_service.py`

**Interfaces:**
- `update_from_scan(scan_report)` writes `project_id`/`user_id` on upsert and skips unsafe legacy resolution when `project_id` is absent.
- `claim_legacy_records(project, limit=500) -> int`
- `get_secret_history(project, limit, offset, status, response_status)` joins responses and treats missing responses as `needs_review`.
- `get_summary(project)` returns detection and response counts.
- `get_trends(project, limit)` filters by `project_id`.
- `get_record(record_id)` returns the record.
- `resolve_record_project(record)` returns the owning project or `None`.

**Legacy claim rules:**
- Candidate records have no `project_id` and scan ids intersecting the project's scans.
- Resolve all candidate scan ids to project ids.
- Claim only when exactly one project id resolves and it matches.
- Leave ambiguous/report-less records unclaimed.
- Bound work per call.

**Steps:**
- [x] Write failing tests for project-scoped upsert, legacy claim success, cross-project ambiguity, missing reports, response joins, summary counts, and trend filtering.
- [x] Implement the service changes.
- [x] Run targeted tests and Ruff.

### Task 6: Secret history routes, permissions, audit

**Files:**
- Modify: `backend/routes/secret_history.py`
- Modify: `backend/services/analytics/audit_logging_service.py`
- Create: `backend/tests/test_secret_history_routes.py`

**Interfaces:**
- `GET /api/secret-history`
- `GET /api/secret-history/summary`
- `GET /api/secret-history/trends`
- `GET /api/secret-history/{record_id}`
- `PATCH /api/secret-history/{record_id}/response`
- Removed: `PATCH /api/secret-history/{record_id}`
- Helpers: `_get_accessible_project(project_id, user)`, `_get_accessible_record(record_id, user)`, `_can_respond(user, project)`, `_audit_response(...)`.

**Permission rules:**
- Read: `ProjectService.user_has_access`.
- Write: access AND (admin/security_manager OR project owner).
- 404 for missing/inaccessible; 403 for insufficient role.
- Audit after success, fail-soft, no evidence contents.

**Steps:**
- [x] Write failing route tests using dependency overrides and monkeypatched helpers for isolation, permissions, detail payload, response patch, 404/403 paths, and retired PATCH.
- [x] Implement the routes and audit event type.
- [x] Run route tests and the full backend suite.
- [x] Run Ruff.

### Task 7: Frontend API and helpers

**Files:**
- Modify: `frontend/src/services/api.js`
- Create: `frontend/src/components/security/secretResponseHelpers.js`
- Create: `frontend/src/components/security/secretResponseHelpers.test.js`

**Interfaces:**
- `secretHistoryAPI.list(projectId, { limit, offset, status, responseStatus })`
- `secretHistoryAPI.summary(projectId)`
- `secretHistoryAPI.trends(projectId, limit)`
- `secretHistoryAPI.getRecord(recordId)`
- `secretHistoryAPI.updateResponse(recordId, payload)`
- Helpers: `RESPONSE_STATUSES`, `responseStatusMeta`, `nextResponseStatuses`, `requiresNote`, `formatDetectionStatus`, `formatEventTime`, `eventLabel`.

**Steps:**
- [x] Write failing helper tests.
- [x] Implement helper logic and API methods; remove `updateStatus`.
- [x] Run frontend tests for the new helper file.

### Task 8: Secret response modal

**Files:**
- Create: `frontend/src/components/security/SecretResponseModal.jsx`
- Create: `frontend/src/components/security/SecretResponseModal.test.jsx`

**Interfaces:**
- Props: `isOpen`, `onClose`, `detail`, `isLoading`, `error`, `canRespond`, `onSubmit`, `isPending`.
- `onSubmit({ status, note, reference, owner })`.
- Uses `Modal` from `ui/StyleComponents` with `size="xl"`.

**Content:**
- Header metadata and detection/response badges.
- Rotated-but-still-detected warning.
- Guidance `<details>` with numbered steps and provider link.
- Evidence form with allowed transitions, note/reference/owner fields, client validation, API error display.
- Timeline newest first, with actor, action, time, note, reference, owner.
- Read-only explanation when `canRespond` is false.

**Steps:**
- [x] Write failing tests for guidance rendering, read-only mode, form submission payload, required-note validation, timeline rendering, and error display.
- [x] Implement the modal.
- [x] Run targeted frontend tests and lint.

### Task 9: Secret History panel

**Files:**
- Modify: `frontend/src/components/security/SecretHistoryPanel.jsx`
- Create: `frontend/src/components/security/SecretHistoryPanel.test.jsx`

**Interfaces:**
- Loads accessible projects with `projectsAPI.getProjects({ limit: 100 })`.
- Project select replaces free-text input.
- Queries keyed by `projectId`, response filter, detection filter, and page.
- Opens `SecretResponseModal` from a row action.
- Detail query enabled only while the modal is open.
- Mutation invalidates list, summary, and detail queries.
- Handles loading, empty, error, and no-projects states.

**Steps:**
- [x] Write failing tests for project loading, record rendering, opening the modal, and hiding the form when `can_respond` is false.
- [x] Implement the panel rewrite.
- [x] Run targeted tests, full frontend tests, lint, and build.

### Task 10: Documentation, verification, release gate

**Files:**
- Modify: `docs/ROADMAP.md`
- Modify: `docs/PROJECT_STATUS.md`
- Modify: `docs/API.md`
- Modify: `docs/USER_GUIDE.md`
- Modify: `docs/ARCHITECTURE.md`
- Modify: `docs/PRODUCTION_VERIFICATION.md` (if verification evidence changes)

**Steps:**
- [x] Document the workflow, states, permissions, API, legacy behavior, and limitations.
- [x] Run `backend\.venv\Scripts\python.exe -m pytest -q`.
- [x] Run `backend\.venv\Scripts\python.exe -m ruff check .`.
- [x] Run `npm run lint`, `npm test`, and `npm run build` from `frontend`.
- [x] Inspect the final diff for secret leakage, cross-project queries, leftover manual status controls, and untracked evidence files.
- [x] Report verification evidence and blocked live checks.
- [x] Ask for explicit approval before commit, push, or release. (Approved by user on 2026-12-15.)
