# ONYX Secret Response Workflow — Design Spec

**Date:** 2026-12-15

**Status:** Approved

## Problem

ONYX detects exposed secrets but gives users only three manual status controls:
`active`, `resolved`, and `dismissed`. The controls do not record who made a
decision, why, whether the credential was actually rotated, or what evidence
supports the decision. They also conflict with detection state, which is
maintained automatically by scans.

Three existing defects block a trustworthy response workflow:

1. `SecretRecord` and `SecretTrendPoint` are not registered in
   `backend/database.py` `init_beanie(...)`. Secret history writes fail inside
   the scan workflow's `try/except`, and the read endpoints fail at runtime.
2. Secret history endpoints trust `project_name`. Project names are unique only
   per owner, so any authenticated user can request another owner's secret
   records by name.
3. Repository scans use an internal detect-secrets path that drops
   `hashed_secret` and `type`. Records are keyed by scanner rule + file rather
   than by individual secret, and secret types are not readable.

## Goal

Turn secret findings into an accountable response workflow:

- confirm whether a finding is real;
- guide the user through revoking/rotating the credential;
- record evidence and an append-only timeline;
- keep detection state separate from human response state;
- enforce project-level access on every read and write.

## Non-Goals

- No live validation of leaked credentials.
- No provider API calls, token activity checks, or automatic revocation.
- No plaintext secret storage or submission.
- No Jira issue creation, email/Slack notification, file attachments, or
  cross-project response queue in v1.
- No automatic status changes based on provider state.

## Response States

| State | Meaning | Allowed next states |
|---|---|---|
| `needs_review` | Default; no human decision recorded. | `confirmed`, `false_positive`, `accepted_risk` |
| `confirmed` | A human confirmed the credential is real; remediation pending. | `rotated`, `false_positive`, `accepted_risk`, `needs_review` |
| `rotated` | The exposed credential was rotated or revoked and is no longer valid. | `needs_review` |
| `false_positive` | The finding is not a real credential. | `needs_review` |
| `accepted_risk` | The credential is real but the project formally accepts the risk. | `needs_review` |

Rules:

- `rotated` means the credential was invalidated, not that the string was
  removed from source. Detection state remains independent.
- Re-detection by a scan never changes response state automatically. It appends
  a `detected_again` system event when a previously resolved record reappears.
- Evidence is required for `rotated`, `false_positive`, and `accepted_risk`:
  a note of at least 5 characters after trimming.
- A same-state update is allowed only when at least one of note, reference, or
  owner is provided; it appends an `evidence_added` event.
- `false_positive` and `accepted_risk` may follow `confirmed` without returning
  to `needs_review`.
- Only `needs_review` can be entered from terminal states; users must confirm
  again before recording rotation.

## Data Model

### SecretRecord (extend)

Add:

- `project_id: Optional[str]` — authoritative isolation key.
- `user_id: Optional[str]` — scan owner, informational.
- `rule_id: str = ""` — scanner rule for guidance matching.
- `scanner: str = ""` — `detect-secrets`, `gitleaks`, or `sops`.

Add indexes:

- `[("project_id", 1), ("status", 1)]`
- `[("project_id", 1), ("last_seen_at", -1)]`
- `[("project_id", 1), ("secret_hash", 1), ("file_path", 1)]`

`status` remains the automatic detection state (`active`, `resolved`, and the
legacy `dismissed` value). It is no longer writable through the API.

### SecretResponse (new document)

One document per `SecretRecord`:

- `secret_record_id: str` — unique index.
- `project_id: str` — indexed with status.
- `status: SecretResponseStatus = needs_review`.
- `owner: Optional[str]` — latest rotation/risk owner snapshot.
- `note: Optional[str]` — latest evidence note.
- `reference: Optional[str]` — latest evidence URL.
- `created_at`, `updated_at`.
- `created_by: Optional[str]`, `updated_by: Optional[str]`,
  `updated_by_name: Optional[str]`.
- `revision: int = 0` — optimistic concurrency guard.
- `events: List[SecretResponseEvent]` — append-only, capped at 100 newest.

Indexes:

- unique `secret_record_id`
- `[("project_id", 1), ("status", 1)]`
- `[("project_id", 1), ("updated_at", -1)]`

### SecretResponseEvent (embedded)

- `action`: `confirmed`, `rotated`, `false_positive`, `accepted_risk`,
  `reopened`, `evidence_added`, `detected_again`
- `at: datetime`
- `actor_type`: `user` | `system`
- `actor_id: Optional[str]`
- `actor_name: str`
- `from_status: Optional[str]`, `to_status: Optional[str]`
- `note`, `reference`, `owner` snapshots for that action.

### SecretTrendPoint (extend)

Add `project_id: Optional[str]` and an index
`[("project_id", 1), ("date", -1)]`. New points are written with `project_id`.
Legacy points without it are not displayed.

### Beanie registration

`SecretRecord`, `SecretResponse`, and `SecretTrendPoint` are added to the
initialized document list. The list moves to a module-level
`DOCUMENT_MODELS` constant so a regression test can assert membership.

## API

Prefix: `/secret-history`. All routes require authentication.

### `GET /secret-history`

Query:

- `project_id` (required)
- `limit` (1–500, default 50), `offset` (default 0)
- `status` (detection state: `active`, `resolved`, `dismissed`)
- `response_status` (one of the five response states)

Returns records with detection fields, `response_status`, `response_owner`,
and a compact response summary. Records without a response document are
treated as `needs_review`.

### `GET /secret-history/summary`

Returns detection totals plus response counts. `needs_review` includes records
with no response document.

### `GET /secret-history/trends`

Returns project-scoped trend points. Legacy points without `project_id` are
excluded.

### `GET /secret-history/{record_id}`

Returns:

- `record`: list-shaped record plus project name.
- `response`: full response including events, or a synthesized
  `needs_review` object when no response exists.
- `guidance`: matched playbook plus a disclaimer.
- `can_respond`: boolean.

The route resolves the record's project and checks access. A record whose
project cannot be resolved unambiguously returns 404.

### `PATCH /secret-history/{record_id}/response`

Body:

```json
{
  "status": "confirmed",
  "note": "Confirmed with the platform team",
  "reference": "https://provider.example/audit/123",
  "owner": "Platform team"
}
```

- Validates transition, evidence requirements, text safety, and reference URL.
- Creates the response on first write; updates it otherwise.
- Uses `revision` in the update filter; a conflict returns 409.
- Appends an event, updates `updated_at`/`updated_by`, and writes one audit
  event after success.

### Removed

`PATCH /secret-history/{record_id}` (manual detection status) is removed.

## Authorization

- Read: project owner or team member (`ProjectService.user_has_access`).
- Write: project access AND (`admin` or `security_manager` role OR project
  owner).
- Missing or inaccessible project/record returns 404.
- Accessible project but insufficient role returns 403.
- `can_respond` is computed once in the detail route and returned to the UI.
  The server remains the enforcement point.

## Evidence Safety

- Note: max 2000 chars, trim, normalize CRLF, reject control characters other
  than newline/tab.
- Reference: max 2048 chars, absolute `http`/`https` URL with a host, no
  embedded credentials (reuse `utils.url_redaction.has_embedded_credentials`).
  Never fetched server-side.
- Owner: max 200 chars, collapsed whitespace, no control characters.
- A conservative secret-value guard rejects obvious credential patterns in
  note/reference/owner: AWS access key IDs, GitHub tokens, Stripe live keys,
  Slack tokens, and private-key headers.
- Note/reference/owner contents are never written to application logs.
- Audit details contain only project id, statuses, evidence-presence flags, and
  note length.
- No plaintext secret is accepted or returned; fingerprints remain truncated.

## Rotation Guidance

Static playbooks live in backend code, matched from `secret_type` and
`rule_id`:

- AWS
- GitHub
- Google Cloud
- Azure
- Stripe
- Slack
- Private keys
- Database connection strings
- JWTs
- Generic API keys (fallback)

Each playbook contains: title, summary, ordered steps (revoke/invalidate,
review provider audit logs, create replacement, deploy and verify, remove from
source/history), and an official provider documentation URL. The response
includes a disclaimer that ONYX cannot confirm whether a credential is live.

## Legacy Records

- New scans stamp `project_id`/`user_id` onto records.
- Records without `project_id` are claimed using their `scan_ids`:
  1. Collect scan reports for the requested project.
  2. Find unowned records whose `scan_ids` intersect those scans.
  3. Resolve each candidate's full set of scan ids to project ids.
  4. Claim only when all resolvable ids map to exactly the requested project.
- Claiming is bounded per request; repeated loads continue where the previous
  load stopped.
- Records whose scans are gone or ambiguous remain hidden rather than risk
  cross-tenant exposure.
- A record that is still detected is claimed naturally on its next scan.

## UI

Extend `/secret-history`:

- Project selector backed by `projectsAPI.getProjects`.
- Summary tiles for `needs_review`, `confirmed`, `rotated`, `false_positive`,
  `accepted_risk`, plus a detection line (active/resolved/total).
- Response-status filter tabs; detection toggle for active detections only.
- Table columns: type/severity, file, line, detection badge, response badge,
  seen count, last seen, review action.
- Response modal:
  - record header and metadata;
  - expandable rotation guidance;
  - evidence form (status, owner, note, reference URL) when `can_respond`;
  - read-only explanation otherwise;
  - timeline newest first;
  - warning when marked rotated but still detected;
  - API error display using `getApiErrorMessage`.
- Loading, empty, error, and mutation-pending states.
- Native project `<select>` consistent with existing ONYX form styling.

## Audit

Add `AuditEventType.SECRET_RESPONSE_UPDATED`. Each successful response write
logs one event with:

- `user_id` of the actor;
- `resource_type = "secret_record"`;
- `resource_id` = record id;
- action = response state;
- details = project id, from/to status, owner-set flag, reference-set flag,
  note length.

Audit failure is logged and does not roll back the response change.

## Testing

Backend:

- Beanie document registration guard.
- Secret identity metadata preservation from detect-secrets output.
- Playbook matching and fallback.
- Response transition matrix and evidence requirements.
- Secret-like value rejection and URL validation.
- Response event cap.
- Legacy claiming: unambiguous, ambiguous, and report-less records.
- Project isolation for list/summary/trends/detail.
- Write permission: owner, security manager, admin, developer denial.
- Retired status endpoint.
- Re-detection system event.
- Full pytest and Ruff.

Frontend:

- Helper transition/status logic.
- Modal guidance, timeline, permission gating, form submission, error display.
- Panel project selection and record loading.
- Lint, tests, production build.

Release:

- Full backend/frontend verification.
- Push `master`, confirm CI and CodeQL.
- Confirm `production` promotion and `/health` SHA.
- Report authenticated UI verification as blocked if login/host access is not
  available.

## Acceptance Criteria

- A security manager or project owner can open a secret, confirm it, record a
  rotation with note/reference/owner, and see the action in the timeline.
- A developer team member can read the workflow but cannot write a response.
- A user cannot read another project's secret history by guessing its name.
- Responses survive rescans and attach to the same secret fingerprint.
- Rotated secrets remain detection-visible until removed from source.
- Response notes/references never appear in application logs or audit details.
- Secret History models are initialized and covered by a regression test.
- Backend and frontend verification pass.

## Risks / Limitations

- No live credential validation or automatic revocation.
- No Jira or notification integration for response actions in v1.
- Accepted risk has no expiry/review date in v1.
- Legacy trend history restarts after the release scan.
- Legacy records with deleted or ambiguous scan reports stay hidden.
- Secret-like evidence detection is heuristic; the UI warning remains the
  primary control.
