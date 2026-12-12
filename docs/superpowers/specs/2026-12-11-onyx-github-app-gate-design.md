# ONYX GitHub App Gate — Design Spec

- **Date:** 2026-12-11
- **Status:** Approved
- **Scope:** Phase 1 close-out (2A and 2B)
- **Builds on:** `docs/superpowers/specs/2026-12-10-onyx-pr-gate-design.md` (approved v1 gate)

---

## 1. Summary

ONYX v1 ships a CLI- and API-driven pull-request gate. CI supplies the
repository URL, base/head SHAs, and policy. The gate validates and scans them,
but it cannot prove that the supplied head SHA is the current GitHub pull
request, and any caller with `scan` permission can supply a weaker policy.

This spec makes the gate authoritative for GitHub pull requests:

- A GitHub App receives signed webhook events.
- ONYX resolves the PR, base SHA, head SHA, repository, and installation
  server-side from the webhook payload.
- ONYX stores the policy server-side per project.
- ONYX creates an `ONYX Security Gate` check run and posts the result; branch
  protection makes that check required.
- ONYX clones the base repository and fetches `refs/pull/{number}/head`, so
  private-fork PRs do not require cloning an arbitrary fork.
- The existing `/api/ci/gate` API and CLI remain available for non-GitHub CI.

Phase 2A delivers the App, webhook, check runs, config API, and clone changes.
Phase 2B adds SARIF export and stale-run reconciliation.

---

## 2. Goals

1. A signed GitHub webhook is the only way to start an authoritative GitHub
   gate run.
2. The caller cannot choose the PR head SHA or lower the server policy for a
   GitHub run.
3. Every `(repository, PR head SHA, check name)` has exactly one check context;
   an accepted event that changes the base, policy, or installation
   re-evaluates that same check run in place.
4. Check conclusions fail only on new critical/high findings in changed files,
   following the existing v1 policy semantics.
5. Check output identifies the gate run, changed-file count, scanner coverage,
   and up to 50 actionable annotations.
6. Private repositories clone with a cached GitHub App installation token, not
   a stored personal access token.
7. Existing API/CLI gate behavior remains available and is not silently changed
   beyond the documented idempotency and `force` changes.
8. SARIF 2.1.0 export is available for completed runs (2B).
9. Stale queued/running runs are marked as errors after a configured threshold,
   and their check runs are completed as failures (2B).

---

## 3. Non-goals

- GitLab, Bitbucket, Azure DevOps, or Gitea.
- GitHub Enterprise Server in 2A. The `GITHUB_API_URL` and `GITHUB_HOST`
  settings reserve the shape, but only GitHub.com is validated and tested.
- A gate history UI, dashboard, or check-run settings UI.
- Uploading SARIF to GitHub code scanning from the App. The App permissions do
  not include `security_events`; CI can upload the downloaded SARIF with the
  standard GitHub action.
- Auto-fix, bulk fixes, or tests after fix.
- Changed-files-only scanner execution. The gate still scans both trees and
  filters findings to changed files.
- Multi-tenant organization isolation and per-org App installations.
- Replacing the existing push/scheduled scan webhooks.
- Handling GitHub check re-run requests (`check_run.rerequested`,
  `check_suite.rerequested`) or the "Re-run" button in this phase.

---

## 4. Current State and Gaps

The v1 gate is implemented in:

- `backend/models/gate.py`
- `backend/services/gate/policy.py`
- `backend/services/gate/diff.py`
- `backend/services/gate/matching.py`
- `backend/services/gate/scanner.py`
- `backend/services/gate/service.py`
- `backend/routes/ci_gate.py`
- `backend/cli/onyx.py`

Current gaps relevant to this spec:

1. `GateRequest` requires the caller to supply `repository_url`, `base_sha`,
   `head_sha`, and `policy`.
2. The caller must already have project `scan` permission; there is no system
   actor for webhook-triggered runs.
3. `GateRun` has no trigger, installation, PR, or check-run fields.
4. Clone tokens come from `Project.repository.access_token`, not an App
   installation token.
5. There is no GitHub API client, App JWT, webhook signature verification, or
   check-run lifecycle.
6. Idempotency excludes `base_sha` and `head_repository_url` (accepted v1
   residual risk).
7. `force` can reset a run with only `scan` permission (accepted v1 residual
   risk).
8. No SARIF export and no stale-running recovery.

---

## 5. Architecture

```text
GitHub
  │  signed pull_request / installation webhook
  ▼
POST /api/github/webhook
  │  verify HMAC, dedupe delivery, resolve config
  │  create/reuse/re-evaluate GateRun, return 202
  ▼
background evaluation loop
  │  claim run with an execution token
  │  reopen or create check run (in_progress)
  ▼
GateService.execute_gate_run
  │  installation token → clone base + fetch pull/N/head
  │  scan, compare, evaluate
  │  save only if the execution token is still current
  ▼
pending newer event?
  ├─ yes, within bound → reset in place and loop (check stays in_progress)
  └─ no → checks.publish_check_result
        │  PATCH check run (success | neutral | failure)
        ▼
      GitHub
```

The existing CLI/API path is unchanged:

```text
CI runner → POST /api/ci/gate → GateService → poll GET /api/ci/gate/{id}
```

### 5.1 Components

| Component | Responsibility |
|---|---|
| `models/github_app.py` | Installation, gate config, webhook delivery documents and request/response models. |
| `services/github_app/client.py` | App JWT, installation-token cache, GitHub REST calls, retries, error normalization. |
| `services/github_app/checks.py` | Check-run payload construction, conclusion mapping, summary/annotation rendering, publish calls. |
| `services/github_app/service.py` | Webhook validation, config resolution, run creation/re-evaluation, background evaluation loop, pending events. |
| `routes/github_app.py` | Webhook endpoint, project gate-config API, admin installation listing/sync. |
| `services/gate/service.py` | System run creation, execution claims, installation-token resolution, PR-ref clone, conditional terminal saves. |
| `models/gate.py` | New trigger, installation, PR, check-run, and idempotency-version fields. |
| `utils/repo_clone.py` | `fetch_ref` support for `refs/pull/{number}/head`. |
| `services/gate/sarif.py` | SARIF 2.1.0 document builder (2B). |
| `services/gate/recovery.py` | Stale-run reconciliation (2B). |

### 5.2 Principles

- The webhook payload is untrusted input. Verify the signature, validate every
  field, and never use a payload URL as a clone URL. Clone URLs come from the
  project record.
- The GitHub App installation is the authorization boundary. Once a config is
  matched, the installation token is the credential; no ONYX user is required.
- The webhook persists the run and returns `202` before calling GitHub. The
  background evaluation task creates or reopens the check before scanning. If
  GitHub cannot create the check, the run becomes `ERROR` and the missing
  required check blocks merge; the gate never scans invisibly.
- A GitHub check context is `(repository, head SHA, check name)` and has at
  most one gate run and one check run. Re-evaluation reuses both; it never
  creates a second check with the same name on the same commit.
- Policy, base SHA, installation, and event time are snapshotted on the run. A
  newer event for the same check context re-evaluates in place: immediately
  when the run is queued or terminal, or after the current scan when the run is
  running. The check stays `in_progress` while an evaluation is unstable.
- A task that loses its execution claim discards its result. Conditional
  `execution_token` writes prevent a superseded scan or publish from
  overwriting a newer evaluation.
- A short-lived publish claim serializes check creation and completion for a
  terminal attempt, so duplicate-event tasks, manual redeliveries, and
  multi-worker recovery cannot create a second check.
- A check conclusion is fail-closed: gate errors, missing checks, and an
  evaluation that cannot settle after repeated updates are `failure`, not
  `success`.
- Suppressions are resolved from the base tree, never the PR head, so a pull
  request cannot suppress its own findings.

---

## 6. Data Model

All new documents live in `backend/models/github_app.py` and are registered in
`backend/database.py`.

### 6.1 GitHubInstallation

```python
class GitHubInstallation(Document):
    installation_id: int
    account_login: str
    account_type: str                 # "User" | "Organization"
    repository_selection: str         # "all" | "selected"
    suspended_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
```

Indexes:

- unique `installation_id`

The document stores metadata only. No installation token is persisted.

### 6.2 GitHubGateConfig

```python
class GitHubGateConfig(Document):
    project_id: str
    installation_id: int
    repository_full_name: str         # "owner/repo"
    enabled: bool = True
    policy: GatePolicy
    check_name: str = "ONYX Security Gate"
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    created_at: datetime
    updated_at: datetime
```

Indexes:

- unique `project_id`
- unique `repository_full_name`
- non-unique `installation_id` for admin and sync lookups

`repository_full_name` is stored in canonical lowercase `owner/repo` form and
queried with an exact match, never a case-insensitive regex. GitHub repository
names are case-insensitive.

A repository may be configured for at most one project, regardless of
installation. The unique index enforces this across projects and installations;
a disabled config continues to hold the repository until it is deleted. This
prevents two projects from re-evaluating the same check context with different
policies or token sources.

The repository URL is derived from the project at run time. It is not stored
separately, so a project URL change cannot leave a stale clone target in the
gate config.

`check_name` validation:

- stripped, 1–100 characters
- no control characters
- defaults to `ONYX Security Gate`

### 6.3 GitHubWebhookDelivery

```python
class GitHubWebhookDelivery(Document):
    delivery_id: str
    event: str
    action: Optional[str] = None
    status: str                       # "accepted" | "ignored" | "error"
    gate_id: Optional[str] = None
    attempts: int = 1
    received_at: datetime
```

Indexes:

- unique `delivery_id`
- TTL on `received_at`, 7 days

The delivery record is inserted after signature validation and before gate-run
creation. `gate_id` links it to the run once the run exists. An `error` status,
or an accepted run whose check is still unpublished, allows a manual GitHub
redelivery to reprocess the event; other accepted and ignored duplicates are
ignored. GitHub does not automatically redeliver failed deliveries, so this
record is a dedupe and audit aid, not a retry mechanism.

### 6.4 GateRun additions

`backend/models/gate.py` gains:

```python
class GitHubPendingEvaluation(BaseModel):
    """A newer event recorded while a GitHub evaluation is running."""
    base_sha: str
    policy: GatePolicy
    installation_id: int
    pr_number: int
    event_at: datetime
```

`GateRun` gains:

```python
trigger: str = "api"                          # "api" | "github_app"
policy_source: str = "request"                # "request" | "server"
idempotency_version: int = 1                  # new runs use 2
github_installation_id: Optional[int] = None
github_check_run_id: Optional[int] = None
github_check_name: Optional[str] = None
github_check_published_at: Optional[datetime] = None
github_pr_number: Optional[int] = None
github_repository_full_name: Optional[str] = None
github_event_at: Optional[datetime] = None
github_pending: Optional[GitHubPendingEvaluation] = None
github_reevaluation_count: int = 0
execution_token: Optional[str] = None         # internal, never returned
github_publish_token: Optional[str] = None    # internal, never returned
github_publish_claimed_at: Optional[datetime] = None
```

`execution_token` is set when a background task claims a queued run. It is
cleared on a terminal save or reset and is never exposed in `GateResponse` or
logs. `github_publish_token` and `github_publish_claimed_at` serialize check
creation/completion for one terminal attempt across duplicate-event tasks and
multi-worker recovery.

Indexes:

- `(github_repository_full_name, github_pr_number)`
- unique partial
  `(github_repository_full_name, head_sha, github_check_name)` where
  `trigger == "github_app"`: one check context per repository, commit, and
  check name
- `github_check_run_id` (non-unique)
- `(trigger, github_check_published_at, completed_at)` for recovery
- `(status, created_at)` and `(status, started_at)` for reconciliation

The check-context index is the single-flight guarantee. A base, policy, or
installation change updates the existing GitHub run in place; it must not
insert a second run for the same context. `github_repository_full_name` is the
base repository that owns the check (the repository branch protection targets),
stored canonical lowercase; it is not the fork head repository.
`github_repository_full_name` and `github_check_name` are always set for
`trigger="github_app"`.

`GateResponse` gains read-only fields:

```python
trigger: str = "api"
policy_source: str = "request"
github_pr_number: Optional[int] = None
github_check_run_id: Optional[int] = None
```

`to_response()` maps them. Existing API callers see `trigger="api"` and
`policy_source="request"`.

### 6.5 Request/response models

```python
class GitHubGateConfigRequest(BaseModel):
    installation_id: int
    repository_full_name: Optional[str] = None
    enabled: bool = True
    policy: GatePolicy = Field(default_factory=GatePolicy)
    check_name: str = "ONYX Security Gate"


class GitHubGateConfigResponse(BaseModel):
    project_id: str
    installation_id: int
    repository_full_name: str
    enabled: bool
    policy: GatePolicy
    check_name: str
    updated_at: datetime


class GitHubInstallationResponse(BaseModel):
    installation_id: int
    account_login: str
    account_type: str
    repository_selection: str
    suspended: bool
    updated_at: datetime
```

No model returns a token, private key, or webhook secret.

---

## 7. Settings

Add to `backend/config.py`:

```python
github_app_enabled: bool = Field(default=False, env="GITHUB_APP_ENABLED")
github_app_id: Optional[str] = Field(default=None, env="GITHUB_APP_ID")
github_app_private_key: Optional[str] = Field(
    default=None, env="GITHUB_APP_PRIVATE_KEY"
)
github_webhook_secret: Optional[str] = Field(
    default=None, env="GITHUB_WEBHOOK_SECRET"
)
github_api_url: str = Field(
    default="https://api.github.com", env="GITHUB_API_URL"
)
github_host: str = Field(default="github.com", env="GITHUB_HOST")
github_webhook_max_bytes: int = Field(
    default=5_000_000, env="GITHUB_WEBHOOK_MAX_BYTES"
)
gate_stale_run_seconds: int = Field(
    default=3600, env="GATE_STALE_RUN_SECONDS"
)
gate_recovery_interval_seconds: int = Field(
    default=300, env="GATE_RECOVERY_INTERVAL_SECONDS"
)
```

Rules:

- `GITHUB_APP_ENABLED=false` makes `/api/github/*` return `503` and leaves the
  existing gate API/CLI untouched.
- The private key may contain literal `\n` escapes; the client normalizes them
  to newlines before parsing.
- `GITHUB_API_URL` must be `https://`; `GITHUB_HOST` is the web host used to
  parse project repository URLs (`github.com` by default).
- Configuration errors are logged without printing the key or secret.

`backend/requirements.txt`: change `PyJWT>=2.8.0` to
`PyJWT[crypto]>=2.8.0` so RS256 signing has an explicit `cryptography`
dependency rather than relying on a transitive install.

---

## 8. GitHub App Client

`backend/services/github_app/client.py`

### 8.1 App JWT

```python
now = int(time.time())
claims = {"iat": now - 60, "exp": now + 540, "iss": str(settings.github_app_id)}
token = jwt.encode(claims, private_key, algorithm="RS256")
```

- `exp - iat` is 10 minutes, the GitHub maximum.
- The private key is read at call time. A missing/invalid key raises
  `GitHubAppConfigError`.
- The JWT is never logged.

### 8.2 Installation token cache

```python
async def get_installation_token(installation_id: int) -> str:
    """Return a cached token or exchange the App JWT for a new one."""
```

- Cache key: `installation_id`.
- Cached value: `(token, expires_at_epoch)`.
- Refresh when fewer than 60 seconds remain.
- One `asyncio.Lock` per client instance protects the cache; concurrent callers
  wait for one refresh.
- Exchange: `POST {api_url}/app/installations/{id}/access_tokens` with the App
  JWT.
- Parse `expires_at` (ISO 8601, `Z` suffix) and cache until 60 seconds before
  expiry.
- Tokens are held in memory only. They are never persisted, returned, logged,
  or included in errors.
- On App uninstall or suspension, the exchange returns 404/403; the caller
  raises `GitHubAppError` and the gate run becomes `error`.
- The cache entry is invalidated immediately on an `installation` `deleted` or
  `suspended` webhook, and on a 401/403/404 from the token exchange, so a
  queued run cannot keep using a token after access is revoked.

### 8.3 REST helper

```python
async def _request(
    method: str,
    path: str,
    *,
    token: str,
    json: Optional[dict] = None,
) -> dict:
```

- `httpx.AsyncClient(timeout=10.0, follow_redirects=False)`.
- Headers:
  - `Authorization: Bearer <token>`
  - `Accept: application/vnd.github+json`
  - `X-GitHub-Api-Version: 2022-11-28`
  - `User-Agent: onyx-security-gate`
- Retry up to 3 attempts on:
  - network errors (`httpx.TransportError`)
  - HTTP 429, honoring `Retry-After` (integer seconds or HTTP-date) up to 5
    seconds
  - HTTP 403 when `Retry-After` is present or `X-RateLimit-Remaining` is `0`,
    indicating a rate limit rather than an authorization failure
  - HTTP 5xx
- Do not retry other 4xx responses.
- A 401 response using an installation token invalidates that token in the
  cache; the high-level operation retries once with a fresh token.
- On failure, raise `GitHubAppError(status_code, safe_message)`. `safe_message`
  is the GitHub `message` field, scrubbed and truncated to 300 characters. It
  never includes headers or request bodies.
- Log method, path, status, and attempt count only.

### 8.4 Operations

| Method | GitHub endpoint | Purpose |
|---|---|---|
| `get_installation(id)` | `GET /app/installations/{id}` | Validate installation and suspension. |
| `list_installations()` | `GET /app/installations?per_page=100` | Admin sync; paginate up to 10 pages, aborting if more remain. |
| `get_repository(full_name, installation_id)` | `GET /repos/{full_name}` | Verify the installation can read the repo. |
| `create_check_run(...)` | `POST /repos/{full_name}/check-runs` | Start the check. |
| `update_check_run(...)` | `PATCH /repos/{full_name}/check-runs/{id}` | Complete the check or reopen it for a re-run. |
| `list_check_runs(ref, check_name)` | `GET /repos/{full_name}/commits/{ref}/check-runs` | Recovery lookup by `external_id`, paginated (2A/2B). |

`list_check_runs` requests `per_page=100` and `filter=all`. If more than 5 pages
remain, it raises `GitHubAppError` instead of returning a partial list; the
caller fails the run closed rather than creating a possible duplicate check.

`get_installation` and `list_installations` authenticate with the App JWT.
Repository and check-run operations authenticate with a cached installation
token.

`create_check_run` body:

```json
{
  "name": "<check_name>",
  "head_sha": "<40-char sha>",
  "status": "in_progress",
  "external_id": "<gate_id>",
  "output": {
    "title": "ONYX Security Gate is running",
    "summary": "Scanning the pull request for new critical/high findings."
  }
}
```

`details_url` is omitted in 2A. There is no gate UI yet; a broken link is worse
than no link. It can be added when a UI route exists.

Reopening an existing check for a re-run uses `PATCH` with:

```json
{
  "status": "in_progress",
  "output": {
    "title": "ONYX Security Gate is running",
    "summary": "Re-running the security gate."
  }
}
```

No `conclusion` or `completed_at` is sent when reopening.

`update_check_run` body:

```json
{
  "status": "completed",
  "conclusion": "success | neutral | failure",
  "completed_at": "<UTC ISO 8601 with Z>",
  "output": {
    "title": "<short result>",
    "summary": "<markdown summary>",
    "annotations": []
  }
}
```

---

## 9. Webhook

`POST /api/github/webhook`

### 9.1 Route contract

| Condition | Status | Body |
|---|---|---|
| App disabled or missing secret/key/id | `503` | `{"detail": "GitHub App integration is not configured"}` |
| Body larger than `GITHUB_WEBHOOK_MAX_BYTES` | `413` | `{"detail": "Webhook payload too large"}` |
| Missing/invalid `X-Hub-Signature-256` | `401` | `{"detail": "Invalid webhook signature"}` |
| Missing/malformed `X-GitHub-Event` or `X-GitHub-Delivery` | `400` | `{"detail": "Invalid GitHub webhook headers"}` |
| Invalid JSON body or non-object payload | `400` | `{"detail": "Invalid webhook payload"}` |
| Duplicate delivery | `202` | `{"status": "duplicate"}` |
| Event accepted and gate run persisted | `202` | `{"status": "accepted", "gate_id": "..."}` |
| Event ignored | `202` | `{"status": "ignored"}` |
| Unexpected error before the gate run is persisted | `500` | `{"detail": "Webhook processing failed"}` |

The route has `Depends(require_beanie)` and a `300/minute` rate limit. It does
not use `get_current_user`; the HMAC signature is the authentication.

GitHub expects a 2xx response within 10 seconds and does not automatically
redeliver failed deliveries. The route therefore does only the fast,
crash-safe work synchronously: signature verification, dedupe, request
validation, config resolution, and durable gate-run creation. Check-run
creation and scanning run after the response in a background task. If GitHub
API calls fail, the required check is missing, which keeps the pull request
unmergeable (fail-closed). An operator can redeliver the event manually; a
delivery marked `error`, or an accepted delivery whose check is still
unpublished, is reprocessed by the duplicate handler.

### 9.2 Signature verification

- Read the raw body once.
- Require `X-Hub-Signature-256` in the form `sha256=<hex>`.
- Compute `HMAC-SHA256(GITHUB_WEBHOOK_SECRET, raw_body)`.
- Compare with `hmac.compare_digest`.
- If `GITHUB_WEBHOOK_SECRET` is unset, return `503`; never accept unsigned
  events.
- Do not support the legacy SHA-1 header.
- Require `X-GitHub-Event` to match `^[a-z_]{1,64}$` and
  `X-GitHub-Delivery` to match `^[A-Za-z0-9-]{1,64}$`.
- Parse JSON only after signature verification. Require a JSON object; reject
  arrays, scalars, invalid JSON, and payloads over the size cap.

### 9.3 Delivery dedupe

1. Validate the signature and parse headers.
2. Insert `GitHubWebhookDelivery(delivery_id, event, action, status="accepted")`.
3. On `DuplicateKeyError`, load the existing record:
   - `status == "error"`, `status == "accepted"` with `gate_id is None`
     (crash before run creation), `gate_id` points to an `ERROR` run, or
     `gate_id` points to a terminal GitHub run whose
     `github_check_published_at` is `None`: atomically reset the record to
     `status="accepted"` and increment `attempts`, then continue processing.
     This is the manual redelivery path, including recovery from a crash that
     left an accepted delivery linked to a run that later became `ERROR` or
     whose check was never published. Reprocessing is safe: the check-context
     natural key, event ordering, and the atomic `QUEUED → RUNNING` claim
     prevent duplicate checks.
   - otherwise: return `202 {"status": "duplicate"}` without side effects.
4. For ignored events, set `status="ignored"` and return `202`.
5. If processing fails before a gate run is persisted, set `status="error"` and
   return `500`. GitHub will not retry automatically, but the event can be
   redelivered from the App's webhook page.
6. If a step after run insertion fails, set the delivery to `error` before
   returning `500`, so a manual redelivery can recover.
7. After the gate run is persisted or matched, store `gate_id` on the delivery,
   schedule `start_github_gate` only when `create_github_run` returned
   `should_start=True`, and return `202`.
8. If background check resolution fails, mark the run `ERROR` and the delivery
   `status="error"` so a manual redelivery can retry.

Every non-`ping` event, including installation events, inserts a delivery
record so that redeliveries are deduplicated. Installation events do not create
gate runs.

### 9.4 Events

| Event | Action | Behavior |
|---|---|---|
| `ping` | — | `202 {"status": "ignored"}`; no delivery record required. |
| `installation` | `created` | Upsert `GitHubInstallation`. |
| `installation` | `deleted` | Delete installation, disable its gate configs, and invalidate its cached token. |
| `installation` | `suspended` | Set `suspended_at` and invalidate its cached token. |
| `installation` | `unsuspended` | Clear `suspended_at`. |
| `installation` | other | Ignore. |
| `installation_repositories` | `removed` | Disable configs for removed repos. |
| `installation_repositories` | `added` | Ignore; config validation covers access. |
| `pull_request` | `opened` | Run unless `pull_request.draft`. |
| `pull_request` | `synchronize` | Run unless `pull_request.draft`. |
| `pull_request` | `reopened` | Run unless `pull_request.draft`. |
| `pull_request` | `ready_for_review` | Run. |
| `pull_request` | `edited` | Run only when `changes.base` is present. |
| `pull_request` | other | Ignore. |
| any other event | — | Ignore. |

A `pull_request` event is ignored when:

- `pull_request.state != "open"`.
- `pull_request.draft` is true and the action is not `ready_for_review`.
- Any required SHA, repo name, installation ID, PR number, or
  `pull_request.updated_at` is missing or malformed.

Installation events are validated for an integer `installation.id`, a non-empty
account login and type, and a repository selection of `all` or `selected`.
Malformed installation payloads are ignored. If a `pull_request` event arrives
before the installation record exists (out-of-order delivery), it is ignored;
the installation event or the admin sync creates the record for later events.

### 9.5 Config resolution

Given the payload:

```text
installation.id
repository.full_name
pull_request.number
pull_request.base.sha
pull_request.base.repo.full_name
pull_request.head.sha
pull_request.head.repo.full_name
pull_request.updated_at
```

1. Validate `installation.id` is an integer, the PR number is positive, repo
   full names match `owner/repo`, and SHAs are 40 lowercase hex. Require
   `repository.full_name` to equal `pull_request.base.repo.full_name`
   case-insensitively, and require `pull_request.head.repo.full_name`.
2. Parse `pull_request.updated_at` as an ISO 8601 timestamp with a timezone,
   normalize it to UTC, and reject a missing, naive, or malformed value. It is
   the event-ordering token used by 10.2.
3. Reject `base_sha == head_sha`.
4. Find `GitHubGateConfig` where:
   - `installation_id == payload.installation.id`
   - `repository_full_name == pull_request.base.repo.full_name.lower()`
     (exact match against the canonical stored value)
   - `enabled == True`
5. If no config, return `202 {"status": "ignored"}`. Do not reveal whether the
   repo exists in ONYX.
6. Load the project by `config.project_id`. If it is missing, disable the
   config and ignore the event.
7. Derive `project_full_name` from `Project.repository.url` and require it to
   match `config.repository_full_name`. Also require the project URL to be
   `https://` on `settings.github_host`. If either check fails, disable the
   config, log a warning, and ignore the event.
8. Load the `GitHubInstallation` record. If it is missing or `suspended_at` is
   set, ignore the event. Do not call GitHub synchronously; the installation
   webhook or admin sync populates the record.

The clone URL is captured from `Project.repository.url` when the run is created
and stored on the run. The webhook's `clone_url` values are never used for
cloning.

---

## 10. Gate Run Creation

### 10.1 System actor

Add to `backend/services/gate/service.py`:

```python
async def create_github_run(
    *,
    project: Project,
    config: GitHubGateConfig,
    base_sha: str,
    head_sha: str,
    pr_number: int,
    repository_full_name: str,
    installation_id: int,
    event_at: datetime,
) -> tuple[GateRun, bool]:
```

`event_at` is the webhook's `pull_request.updated_at`, parsed and normalized to
UTC by the webhook. It orders events for the same pull request; it is not the
server's receipt time.

This function:

- Builds a `GateRequest` internally with:
  - `repository_url = project.repository.url`
  - `head_repository_url = None` (the PR-ref clone uses the base repo)
  - `base_sha`, `head_sha`
  - `policy = config.policy`
  - `force = False`
- Uses `created_by = "system:github-app"`.
- Sets `trigger="github_app"`, `policy_source="server"`,
  `idempotency_version=2`, `github_installation_id=installation_id`,
  `github_pr_number=pr_number`,
  `github_repository_full_name=repository_full_name`,
  `github_check_name=config.check_name`, `github_event_at=event_at`,
  `github_check_run_id=None`, `github_check_published_at=None`,
  `github_pending=None`, and `github_reevaluation_count=0`. The check name is
  snapshotted on the run so a config change cannot rename an in-flight check.
- Looks up the existing run by the check-context natural key (10.2), not by the
  idempotency key alone.
- Creates, reuses, resets, or records a pending re-evaluation as defined in
  10.2, then returns `(run, should_start)`.
- Returns `should_start=True` for a new run, a reset run, a `QUEUED` run, or a
  terminal run whose check is unpublished or whose pending evaluation has not
  been applied. It returns `False` for a terminal run whose check is published,
  a `RUNNING` run, or a `RUNNING` run that recorded a pending re-evaluation.
- Does not call `_require_scan_permission`; the installation config is the
  authorization.

For an existing GitHub run, the idempotency key is computed with the run's
captured `repository_url`, not a freshly loaded project URL. A project URL
spelling change that still resolves to the same configured repository does not
create a new evaluation. The webhook config resolution in 9.5 already rejects a
project URL that points at a different repository or host.

`GateRequest` remains the public API model. The internal payload is constructed
only after webhook validation.

### 10.2 Check-context identity and re-evaluation

A GitHub check context is the tuple
`(repository_full_name, head_sha, check_name)`. At most one gate run may own a
check context, enforced by the unique partial index in 6.4. The natural-key
lookup is scoped to `trigger="github_app"`. The run's `gate_id` is the check's
`external_id`, so a re-evaluation reuses the same check run and gate ID.

The run stores the inputs of its current evaluation: `base_sha`, `policy`,
`policy_hash`, `github_installation_id`, `github_pr_number`, and
`github_event_at`. A new event for the same check context is handled by
comparing those inputs and the event time:

1. **Stale event.** An event is stale when `run.github_event_at` is set and
   `event_at < run.github_event_at`, or when `run.github_pending` exists and
   `pending.event_at > event_at`. A stale event never changes the run's
   inputs. If the run is `QUEUED`, return it with `should_start=True`; the task
   scans the already-recorded inputs, and duplicate scheduling is harmless. If
   the run is a terminal GitHub run whose `github_check_published_at` is
   `None` or whose `github_pending` is set, return it with `should_start=True`
   so the terminal handler republishes the current result or applies the
   pending evaluation; otherwise return the run without starting. A missing
   `github_event_at` is treated as no ordering and processed. Equal timestamps
   are processed; the latest arrival wins because GitHub timestamps have
   one-second granularity.
2. **Same evaluation inputs.** If the computed idempotency key equals the
   run's key:
   - If the run is terminal and `github_pending` is set with an event time not
     newer than this event, clear the pending snapshot in a conditional update
     scoped to the terminal attempt before continuing; the newer arrival wins
     and the pending evaluation is stale. Do not clear a pending event that is
     newer than this event; step 1 already returned for that case.
   - `PASSED`/`FAILED`: if `github_check_published_at` is `None`, return the run
     with `should_start=True` so a republish-only pass completes or creates the
     check from the stored result. Publishing resolves a missing check ID by
     `external_id`. If the marker is set, return the run without starting. This
     is a duplicate event for a completed check.
   - `QUEUED`: return the run and schedule the start task. The atomic claim
     makes duplicate scheduling harmless.
   - `RUNNING`: return the run without scheduling. A task owns it; if a newer
     pending evaluation exists, that task applies it.
   - `ERROR`: reset the run to `QUEUED` using the same field clearing as step 5
     but keep the stored evaluation inputs, advance `github_event_at` to this
     event's timestamp, preserve the check ID and check name, and schedule. Make
     the reset conditional on the observed `ERROR` status and `completed_at`, so
     two concurrent recoveries cannot clobber each other. This is the
     error-recovery path. A published `ERROR` check is `failure`, so
     re-evaluation can only improve or reaffirm the result.
3. **Different inputs, run is `QUEUED`.** Atomically update the run in place
   with the new `base_sha`, `policy`, `policy_hash`,
   `github_installation_id`, `github_pr_number`, `idempotency_key`, and
   `github_event_at`. Clear `github_pending`, `github_check_published_at`,
   `github_publish_token`, `github_publish_claimed_at`, `started_at`,
   `completed_at`, `duration_seconds`, and `execution_token`, and set
   `created_at = utc_now()` so recovery measures the new queue attempt. Do
   not reset `github_reevaluation_count`; the scan has not run yet and a burst
   bound already consumed must not be reset by re-queueing. Preserve
   `github_check_run_id` and `github_check_name`. The run has not started, so
   replacing its snapshot is safe. Schedule the start task.
4. **Different inputs, run is `RUNNING`.** The in-flight scan must not be
   mutated. Atomically set `github_pending` to a `GitHubPendingEvaluation`
   containing the new base SHA, policy, installation ID, PR number, and event
   time, but only when no pending evaluation exists or the existing pending
   event is not newer (older or equal, so the latest arrival wins at
   one-second granularity). Do not schedule another task; the owning task
   applies the pending evaluation after its current scan. The webhook still
   returns `202`.
   If the conditional update does not match because the run just finished or
   was reset, reload it and re-apply steps 1-5 once as in step 6.
5. **Different inputs, run is terminal (`PASSED`, `FAILED`, or `ERROR`).**
   Atomically reset the run to `QUEUED` in place:
   - replace `base_sha`, `policy`, `policy_hash`, installation ID, PR number,
     idempotency key, and `github_event_at`;
   - clear decision, reason, findings, scanner errors/usage, counts, timing
     fields, `error_message`, `github_check_published_at`, `github_pending`,
     `github_publish_token`, and `github_publish_claimed_at`;
   - set `created_at = utc_now()`, `github_reevaluation_count = 0`, and
     `execution_token = None`;
   - preserve `github_check_run_id` and `github_check_name`.
   The reset is conditional on the current status and, for a completed run, on
   its `completed_at` and key, so a concurrent reset or terminal save cannot be
   overwritten. Schedule the start task.
6. **Conditional-update failure.** If an update in steps 2-5 matches no
   document because another event or task changed the run, reload by natural
   key and re-apply steps 1-5 once with the same event. A newer
   `github_event_at` on the reloaded run makes this event stale and is handled
   by step 1. If the second update still does not match, reload and return the
   run with `should_start=True` when it is `QUEUED`; otherwise return it without
   starting. Duplicate scheduling is harmless because of the atomic claim, and
   a concurrent owner remains authoritative. Never fall back to an insert after
   the natural key was found.
7. **No existing run.** Insert a `QUEUED` run with `github_check_run_id=None`.
   On `DuplicateKeyError`, reload by the natural key and re-apply steps 1-5
   once. If the duplicate key is not explained by the natural key, log an error
   and fail the delivery rather than attributing a result to the wrong check.

All `event_at` comparisons normalize both values with `ensure_utc`; MongoDB
returns naive datetimes after a BSON round-trip even when the value was stored
with a timezone.

The new-run path uses a normal document insert, which is made single-flight by
the natural-key unique index. The conditional updates use `find_one_and_update`
(or the equivalent Beanie/Motor call), not a full-document `save()`, so a
webhook and a background task can race without overwriting each other. A reset
never touches the check run itself; the background task reopens the check
before scanning.

When a pending evaluation is applied after a scan, the run keeps the same gate
ID, check ID, and check name. The check is not completed for the superseded
attempt; it remains `in_progress` and is reopened by the next loop iteration.

The re-evaluation count is bounded at 2. A burst of base or policy changes
cannot keep a check `in_progress` indefinitely. If a newer pending event remains
after the bound, the run is set to `ERROR` with a scrubbed reason and the check
is completed as `failure`; a new event is required to re-evaluate. This is
fail-closed and never reports a superseded evaluation as success.

### 10.3 Idempotency v2

```python
IDEMPOTENCY_VERSION = 2

def build_idempotency_key(
    repository_url: str,
    base_sha: str,
    head_sha: str,
    head_repository_url: Optional[str],
    policy_hash: str,
    trigger: str = "api",
    check_name: str = "",
    installation_id: Optional[int] = None,
) -> str:
    canonical = json.dumps(
        {
            "version": IDEMPOTENCY_VERSION,
            "trigger": trigger,
            "check_name": check_name,
            "repository_url": normalize_repository_url(repository_url),
            "base_sha": base_sha,
            "head_sha": head_sha,
            "head_repository_url": (
                normalize_repository_url(head_repository_url)
                if head_repository_url
                else ""
            ),
            "profile_version": PROFILE_VERSION,
            "policy_hash": policy_hash,
            "installation_id": installation_id,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
```

- New runs store `idempotency_version=2`.
- Existing documents default to `1` and remain readable.
- After deployment, a request for a commit scanned under v1 creates a new v2
  run; old runs remain readable but are not reused.
- **API runs** use the v2 key as their identity. A new base SHA, policy, or
  head repository creates a new run. Callers that change `base_sha` get a new
  run; they do not mutate the old one. This preserves history and removes the
  v1 base-SHA reset.
- **GitHub runs** use the natural key in 10.2 as their identity. The v2 key
  identifies the evaluation inputs. A changed key means re-evaluate the same
  check in place, not a new run. The key is updated on the run when the new
  inputs are applied.
- The trigger is part of the key. An API-created run can never satisfy a
  GitHub required check, and a GitHub run can never be reused by an API
  caller.
- The GitHub check name is part of both the key and the natural key. Renaming
  the check produces a new run and a new check context. This is intentional:
  branch protection requires the new name, and the old check name is retired.
- `installation_id` is included for GitHub runs so an App reinstall or
  installation change re-evaluates the same check with the new token source.
  It is `null` for API runs.

`_should_reset` remains for the API path:

- Queued/running API runs are never reset.
- `force=True` resets a terminal API run only when the caller has
  `manage_settings`.
- A terminal `ERROR` API run may be reset by a new API request.
- A terminal `PASSED`/`FAILED` API run is reused when the v2 key matches. A
  different base or policy creates a new run, so the v1 base-SHA reset
  condition is removed.
- Every reset sets `created_at = utc_now()` and clears timing fields,
  `execution_token`, `github_publish_token`, `github_publish_claimed_at`, and
  any GitHub pending snapshot, so stale reconciliation measures the new attempt
  rather than the original run.

GitHub runs do not call `create_or_reset_run`; they use `create_github_run` and
the rules in 10.2.

### 10.4 Force restriction

In `create_or_reset_run`:

```python
if payload.force and not await project_service.user_has_permission(
    project, user_id, "manage_settings"
):
    raise GatePermissionDenied(str(project.id))
```

The route maps `GatePermissionDenied` to `403`. The detail changes from
"Missing project scan permission" to "Missing required project permission" so
both scan and manage-settings failures are accurate.

### 10.5 Check-run lifecycle order

The webhook handler runs synchronously and must finish inside GitHub's
10-second delivery window. It does not call the GitHub API.

Webhook handler:

1. Validate the config and payload, including `pull_request.updated_at`.
2. Call `create_github_run` (10.1). It computes the idempotency key, performs
   the natural-key lookup, insert, stale-event check, and the
   reuse/reset/pending decision, and returns `(run, should_start)`.
3. Store `gate_id` on the delivery.
4. If `should_start`, schedule `start_github_gate(gate_id, delivery_id)` as a
   background task with a strong reference.
5. Return `202` with `gate_id` (or `202 {"status": "duplicate"}` when the
   delivery was deduplicated earlier).

The route does not create or update the check synchronously. A missing check
blocks merge.

Background evaluation task:

```python
async def start_github_gate(
    gate_id: str, delivery_id: Optional[str] = None
) -> None:
```

1. Attempt to claim the run: conditional update from `QUEUED` to `RUNNING`,
   setting `execution_token = uuid4()` and `started_at = utc_now()`, only when
   the current status is `QUEUED`. If a document is claimed, continue to
   step 2. If no document matches, reload the run. If it is terminal, continue
   at step 7 to apply a pending evaluation or publish the terminal result; this
   is the republish/recovery path for duplicate events, redeliveries, and a
   task that lost the claim to a faster one. Otherwise, another task owns or
   will claim the run; return.
2. Resolve the check run:
   - If `run.github_check_run_id` is set, PATCH it back to `in_progress` with
     the re-run summary, using `run.github_check_name`. If GitHub returns
     `404`, clear the ID and continue.
   - Otherwise, list check runs for `run.head_sha` with `filter=all` and
     `check_name=run.github_check_name`, paginating up to 5 pages and matching
     `external_id == run.gate_id`. If one or more match, PATCH each of them to
     `in_progress`, persist the first ID, and log a warning when more than one
     matches; the residual duplicate case must not leave a stale completed check.
   - Otherwise, create the check as `in_progress`.
   - Never create a second check run with the same name for the same SHA while
     an existing check is reusable. If no matching check exists and a
     same-name check with a different `external_id` exists, fail the run
     instead of creating a duplicate context. Duplicate check names can block
     merges ambiguously.
3. On a non-404 check failure, atomically set the run to `ERROR` only if it is
   still `RUNNING` with this `execution_token`; if `delivery_id` is set, mark
   the delivery `error`; return without scanning. The terminal error save sets
   `decision=ERROR`, a scrubbed reason and error message, `completed_at`, and
   clears `execution_token`, `github_pending`, `github_check_published_at`,
   `github_publish_token`, and `github_publish_claimed_at`, while preserving
   `github_check_run_id` and `github_check_name`. If the run changed owners,
   leave it to the new owner. A recovery-scheduled task has no delivery; the
   run error is enough for the next recovery pass.
4. Persist the resolved `github_check_run_id` and clear
   `github_check_published_at` with a conditional update matching
   `(gate_id, status=RUNNING, execution_token)`. If the update fails because
   the run changed owners, return; the new owner manages the check. If it
   fails because of a database error and the run is still ours, complete the
   check as `failure`, apply the same terminal error save, and return without
   scanning. If that save also fails, log the error and leave the run to
   recovery; do not scan.
5. Run the scan via `execute_gate_run(gate_id, execution_token=token)`. It
   reloads the run and returns immediately unless it is still `RUNNING` with
   that token, preserves the claimed `started_at`, saves the terminal state
   only if the execution token is still current, clears `execution_token`,
   `github_publish_token`, and `github_publish_claimed_at` on that terminal
   save, and never publishes the check itself. If the token is no longer
   current, the result is discarded.
6. Reload the run. If it is not terminal, another actor reset or replaced it;
   return without publishing. The reset that changed it scheduled a new task,
   or 2B recovery handles it.
7. If `run.github_pending` is set:
   - If the pending event is not newer than `run.github_event_at`, clear the
     stale pending snapshot with a conditional update scoped to the terminal
     attempt and the stale snapshot read (`event_at` and inputs), then continue
     to step 8. A stale pending event must not regress the current result. If
     the update does not match because a newer pending event arrived, reload and
     apply the newer snapshot instead of clearing it.
   - If `run.github_reevaluation_count < 2`, atomically reset the run to
     `QUEUED` with the pending inputs, set
     `github_reevaluation_count = run.github_reevaluation_count + 1`, clear the
     pending snapshot and execution token, and continue the loop without
     publishing the superseded result. The check remains `in_progress`. The
     reset uses the field clearing in 10.2 step 5 except that it preserves and
     increments the re-evaluation count, recomputes `policy_hash` and
     `idempotency_key` from the pending inputs, and sets
     `created_at = utc_now()`. It is conditional on the run still being the
     terminal attempt just read (`completed_at` and status) and on the stored
     pending event matching the snapshot read. If the pending snapshot changed
     because a newer event arrived, reload and apply the newest pending event
     instead of clearing it. If the update does not match because the run is no
     longer the terminal attempt, reload and return; a new task or recovery owns
     it.
   - Otherwise, apply the same terminal error field updates as step 3 with a
     scrubbed re-evaluation-limit reason, conditional on the run still being
     the same terminal attempt, then publish a `failure` conclusion for the
     updated terminal attempt. Set `status`/`decision` to `ERROR`, a scrubbed
     reason and error message, and `completed_at = utc_now()`; clear the
     pending snapshot, findings, scanner errors/usage, counts, publish marker,
     publish claims, and execution token. Publish, then return. If the update
     does not match because the run is no longer the terminal attempt, reload
     and return without publishing. The ONYX decision becomes `ERROR`; a new
     event is required to re-evaluate. This is fail-closed.
8. If `run.github_check_published_at` is not `None`, return. Otherwise, call
   `publish_check_result(run)`. The function atomically claims publishing for
   the terminal attempt, publishes the result, and sets
   `github_check_published_at` on success with a conditional update. A
   transient failure is logged and left for a duplicate event, a manual
   redelivery, or 2B recovery. The gate result is unchanged.

Steps 1-8 run in a loop. A pending reset continues at step 1. A task that loses
the execution claim discards its own scan result; a terminal run is published
from the current stored result by whichever task reaches step 8.

Consequences:

- Only one task can create or reopen a check for a check context at a time.
  Concurrent duplicate events see `QUEUED`/`RUNNING` and return or record a
  pending evaluation. The unique check-context index prevents a second run.
- A base or policy change for the same head SHA resets the same run and reuses
  the same check. It never creates a second check with the same name.
- An event that arrives during a scan is applied by the owning task before the
  check is completed, up to the re-evaluation bound. The check stays
  `in_progress` while the evaluation is unstable, so merges remain blocked.
- A task that loses its execution claim because recovery or a reset replaced
  the run discards its terminal save and never publishes a stale result. This
  is enforced by the `execution_token` conditional updates.
- The unique `idempotency_key` index is global, but the natural key and trigger
  keep API and GitHub runs distinct. Updating a GitHub run's key during
  re-evaluation cannot collide with an API run; an unexpected collision is
  retried once and then fails the delivery.
- A crash after the claim but before check creation leaves the run `RUNNING`.
  2B reconciliation marks it `ERROR` and completes the check as failure. Until
  then, the missing check blocks merge.
- A crash after check creation but before persisting the ID can leave an
  in-progress check. A later start attempt finds it by `external_id` and reuses
  it; 2B recovery completes it as `failure` if no attempt follows.
- A publish failure leaves the gate result and the publish marker unchanged.
  A duplicate event, a manual redelivery, or 2B recovery retries the publish
  without re-scanning when the check context inputs are unchanged.
- GitHub does not retry failed deliveries. The gate does not depend on retries:
  absence of a successful required check blocks merge.

---

## 11. Clone Strategy

### 11.1 Base clone

```python
token = await github_app_client.get_installation_token(installation_id)
base_clone = await cloner.clone_repository(
    run.repository_url,
    commit_hash=run.base_sha,
    token=token,
    follow_redirects=False,
)
```

For `trigger == "github_app"`, `execute_gate_run` reloads the installation
record and resolves the token from the run's installation; it never uses
`Project.repository.access_token`. API runs keep the existing project-token
path. If the installation record is missing or suspended, or the installation
token cannot be obtained, the run fails before any clone is attempted.

Clone `run.repository_url` (captured from the project when the run was created),
not a freshly loaded project URL. Before sending an installation token,
re-verify that `run.repository_url` is HTTPS on `settings.github_host`; if it is
not, fail the run without cloning. This prevents a project URL edit between the
webhook and execution from redirecting the token.

### 11.2 PR head clone

Add `fetch_ref: Optional[str] = None` to `GitRepoCloner.clone_repository`.

After the initial clone:

```python
if fetch_ref:
    repo.git.fetch("--depth=1", "--no-tags", "origin", fetch_ref, env=clone_env)
    repo.git.checkout("FETCH_HEAD")
elif commit_hash:
    repo.git.checkout(commit_hash)
```

`fetch_ref` reuses the initial clone's `clone_env`, so the installation token is
never written to `.git/config` or a remote URL. Like the existing checkout, the
fetch and checkout run in the executor under `git_clone_timeout`. `fetch_ref`
is validated against `^[A-Za-z0-9._/-]{1,255}$`, must not start with `-`, and
must not contain `..`; it is always constructed server-side from the validated
PR number and is never taken directly from the webhook.

For GitHub App runs:

```python
head_clone = await cloner.clone_repository(
    run.repository_url,
    fetch_ref=f"pull/{run.github_pr_number}/head",
    token=token,
    follow_redirects=False,
)
if head_clone["commit_hash"] != run.head_sha:
    raise RepoCloneError("PR head ref does not match the webhook SHA")
```

Why:

- GitHub exposes `refs/pull/{number}/head` on the base repository, including for
  fork PRs.
- The installation token is scoped to the base repository, so no token is sent
  to an arbitrary fork host.
- The exact webhook SHA is verified after checkout. A force-push race between
  the webhook and the fetch fails closed.
- The existing API path continues to clone `head_repository_url` directly.

### 11.3 Clone metadata

`clone_repository` returns the detached-head branch as `None` and the checked
out commit hash. The gate service verifies the head hash before scanning.

---

## 12. Check-Run Result

`backend/services/github_app/checks.py`:

```python
async def publish_check_result(run: GateRun) -> None:
```

Called by `start_github_gate` after a terminal save with no pending
re-evaluation, and by 2B recovery. It is never called by the API path or from
`execute_gate_run` itself, so a superseded scan cannot publish.

Publishing is serialized per terminal attempt so two tasks or recovery workers
cannot both create a check for the same gate run:

1. Generate `publish_token = str(uuid.uuid4())`.
2. Atomically claim publishing with `find_one_and_update`. The filter matches
   `gate_id`, `trigger="github_app"`, a terminal `status`, the terminal
   `completed_at` supplied by the caller, `github_check_published_at is None`,
   and either no `github_publish_token`, no `github_publish_claimed_at`, or
   `github_publish_claimed_at < utc_now() - 300 seconds`. Set
   `github_publish_token` and `github_publish_claimed_at`. If no document
   matches, another publisher owns the attempt or the result is already
   published; return. The claim returned by the update is the run used below.
3. Resolve the check run:
   - If `run.github_check_run_id` is set, PATCH it to `completed` with the
     result. If GitHub returns `404`, clear the ID in the claimed document and
     continue to lookup.
   - Otherwise, list checks for `run.head_sha` with `filter=all` and
     `check_name=run.github_check_name`, paginating up to 5 pages. Reuse the
     check whose `external_id == run.gate_id`. If more than one check matches
     the same `external_id` (the residual duplicate-creation case), update all
     of them with the same result and log a warning; do not create another.
   - If no check matches `external_id` and a same-name check with a different
     `external_id` exists, do not adopt it and do not create a duplicate.
     Atomically set `status`/`decision` to `ERROR` with a scrubbed collision
     reason, conditional on the publish token and terminal `completed_at`,
     preserve `completed_at`, clear `github_check_run_id`, findings, scanner
     errors/usage, counts, and the claim fields. The marker stays unset;
     recovery retries the collision check on each pass and logs a warning until
     the operator resolves the conflicting check context. It never creates a
     duplicate.
   - If no check exists, create it with `status="completed"` and the final
     conclusion in one request. This recovers a run that crashed before check
     creation without leaving a second in-progress check. When a check is
     created `in_progress` first, persist its ID with a conditional update
     matching the publish token before completing it, so an expired claim can
     find it by `external_id` instead of creating another.
4. On success, atomically set `github_check_published_at`, persist any newly
   discovered or created `github_check_run_id`, and clear the publish claim in
   one update matching `gate_id` and `github_publish_token`. If no document
   matches, the run was reset while publishing; the new evaluation owns the
   check and reopens it.
5. On a transient failure, clear the publish claim with a conditional update
   matching `gate_id` and `github_publish_token`, leaving the marker unset so a
   retry can claim again. If the process crashes, the claim expires after 300
   seconds.

`external_id` is always `run.gate_id`. The check name is the snapshotted
`run.github_check_name`.

### 12.1 Conclusion mapping

| Gate decision | New findings | Conclusion | Title |
|---|---|---|---|
| `PASS` | none, no scanner errors | `success` | No new findings |
| `PASS` | medium/low/info or non-blocking scanner errors | `neutral` | N non-blocking finding(s) |
| `FAIL` | critical/high | `failure` | N new blocking finding(s) |
| `ERROR` | — | `failure` | ONYX gate could not complete |

`neutral` is accepted by GitHub required checks while still surfacing warnings
and non-blocking scanner errors.

### 12.2 Summary

Markdown, built from run fields only:

```markdown
## ONYX Security Gate: FAIL

New blocking findings: 2 (critical: 1, high: 1)
Other new findings: 3
Changed files: 12
Base findings: 40; head findings: 43; ignored: 2
Scanners: bandit, detect-secrets, gitleaks, semgrep
Scanner errors: 1

Gate ID: `...`
```

Rules:

- Escape `<`, `>`, and `&` in finding titles/descriptions, and neutralize
  Markdown control characters in any finding or scanner text included in the
  summary. Never render raw HTML.
- Truncate the summary to 60,000 characters.
- Include scanner errors only as counts and scrubbed one-line messages, capped
  at 5.
- Include the gate ID for support.
- Do not include file contents, secret values, tokens, or clone paths.

### 12.3 Annotations

- Only `run.new_findings`.
- Maximum 50 annotations per update.
- If more than 50, summarize "showing first 50 of N".
- `annotation_level`:
  - critical/high → `failure`
  - medium → `warning`
  - low/info → `notice`
- `path`: finding `file`, normalized relative path. Skip and log annotations
  whose path is absolute, contains `..`, or contains backslashes; an invalid
  path does not fail the gate.
- `start_line`/`end_line`: `max(finding.line, 1)`. End line equals start line.
- `title`: `rule_id` or finding title, truncated to 255 characters.
- `message`: `rule_id: title` plus a truncated description, max 1,000
  characters.
- `raw_details`: omitted.

### 12.4 Publish failure and ordering

- Publish only after the terminal save and the pending check in 10.5.
- Retry inside the client (3 attempts).
- If GitHub rejects a completed update with `422` because of an annotation,
  retry once without annotations, preserve the summary and conclusion, and log
  a warning. A malformed annotation must not leave the check in progress.
- On failure, log method/path/status only and clear the publish claim so a
  retry can claim again.
- Do not change the gate decision or status on a transient publish failure.
- The publish claim is scoped to the terminal `completed_at`. It prevents two
  duplicate-event tasks or recovery workers from both creating the check.
- On success, set `github_check_published_at` and persist the check ID with a
  conditional update that matches `gate_id` and `github_publish_token`. Do not
  replace the whole document, so a concurrent reset to `QUEUED` is not
  overwritten.
- A concurrent reset between the claim and the GitHub PATCH can briefly
  complete the check for a superseded attempt; the new task reopens it. The
  window is transient, and the check is blocked while the new evaluation is in
  progress.
- Recovery (2B) republishes terminal GitHub runs whose
  `github_check_published_at` is still unset, including runs with no check ID.
  The ONYX result remains authoritative.

---

## 13. Config API

`backend/routes/github_app.py`

All routes require `Depends(require_beanie)` and `Depends(get_current_user)`.
They return `503` when `GITHUB_APP_ENABLED=false`. They are JWT-only in
practice: the API-token path allowlist does not include `/api/github`, so API
tokens are rejected. Add tests to lock this in.

### 13.1 GET /api/github/gate-config/{project_id}

- Requires project `manage_settings`.
- Returns `GitHubGateConfigResponse` or `404`.
- Does not return tokens or secrets.

### 13.2 PUT /api/github/gate-config/{project_id}

Body: `GitHubGateConfigRequest`.

Validation:

1. Project exists.
2. `Project.repository.url` is an `https://` URL on `settings.github_host` and
   parses to a `repository_full_name`. SSH URLs are rejected because the
   installation token is transported only over HTTPS.
3. If `repository_full_name` is supplied, it matches the derived value
   case-insensitively; otherwise the derived value is used. The stored value is
   always lowercased.
4. `installation_id` exists, is not suspended, and the installation token can
   read the repository (`get_repository`). When `enabled=false`, skip the
   installation and repository-access checks so a broken installation can
   always be disabled.
5. `check_name` is valid.
6. No other project owns `repository_full_name`. The unique index is
   authoritative; a `DuplicateKeyError` returns `409`.
7. Upsert the config, set `created_by` on insert and `updated_by`/`updated_at`
   on every write.

Returns `200` with `GitHubGateConfigResponse`.

Changing `check_name` changes the required check context on GitHub. The
operator must update branch protection to match. Because the check name is part
of the natural key, a later webhook creates a new run and a new check under the
new name; the old check is not renamed or reused. In-flight runs keep their
snapshotted check name.

A config write does not proactively re-evaluate existing runs. The next
accepted event for a pull request re-evaluates its check with the new policy,
base, or installation. A new commit always re-evaluates on its new head SHA.
Disabling a config stops new events but does not cancel a run that is already
queued or running, and it does not free the repository for another project;
delete the config to release it.

Errors:

| Condition | Status |
|---|---|
| Project missing | `404` |
| Missing `manage_settings` | `403` |
| Project URL is not a GitHub repo | `400` |
| Project URL is not HTTPS | `400` |
| Repository name mismatch | `400` |
| Installation not found/suspended | `400` |
| Installation cannot read repo | `400` |
| Repository already configured for another project | `409` |
| GitHub API unavailable or returned an unexpected error | `502` |

### 13.3 DELETE /api/github/gate-config/{project_id}

- Requires `manage_settings`.
- Deletes the config.
- Returns `204`.
- The GitHub App installation and historical gate runs are unaffected.

### 13.4 GET /api/github/installations

- Admin-only (`require_admin`).
- Lists `GitHubInstallation` documents.
- Returns `GitHubInstallationResponse` items.

### 13.5 POST /api/github/installations/sync

- Admin-only.
- Calls `list_installations()` and upserts metadata.
- If any page fails or the page cap is exceeded, return `502` and make no
  changes, including no suspensions.
- After a complete successful listing, installations absent from GitHub's list
  are marked suspended, not deleted, so a transient omission does not destroy
  configuration history. Cached tokens for newly suspended installations are
  invalidated.
- Returns `{"synced": N}`.
- Does not store tokens.

### 13.6 Rate limits

- Webhook: `300/minute`.
- Config reads/writes: `30/minute`.
- Installation sync: `5/minute`.

---

## 14. SARIF Export (2B)

### 14.1 Endpoint

`GET /api/ci/gate/{gate_id}/sarif`

- Requires `read:gate` or `write:gate` for API tokens, or a JWT.
- Re-checks current project `scan` permission, as the existing read route does.
- Returns `200 application/sarif+json` with
  `Content-Disposition: attachment; filename="onyx-<gate_id>.sarif"`.
- `404` if the run is missing or not visible.
- `409` if the run is queued/running.
- Rate limit: `60/minute`.

### 14.2 Document

```json
{
  "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
  "version": "2.1.0",
  "runs": [
    {
      "tool": {
        "driver": {
          "name": "ONYX",
          "rules": []
        }
      },
      "automationDetails": {"id": "<gate_id>"},
      "invocations": [
        {
          "executionSuccessful": true,
          "toolExecutionNotifications": []
        }
      ],
      "results": []
    }
  ]
}
```

- `results` contains only `run.new_findings`.
- One rule per unique `rule_id`, with `id`, `name`, `shortDescription`,
  `fullDescription`, and `properties.tags = ["security"]`.
- Result level: critical/high → `error`; medium → `warning`; low/info → `note`.
- Location URI: normalized relative path; `region.startLine = max(line, 1)`.
- Result message: `<rule_id>: <title>`, truncated to 1,000 characters.
- `partialFingerprints`: `onyxFinding/v1 = sha256(rule_id + "\0" + path)`.
- Scanner errors become `toolExecutionNotifications` with level `warning`.
- `executionSuccessful` is true for `PASS`/`FAIL`, false for `ERROR`.

### 14.3 CLI

Add `--sarif PATH` to `python -m cli.onyx gate`.

- After the poll reaches a terminal state, fetch the SARIF endpoint and write
  the bytes to `PATH`.
- If `--output json` is also set, print the gate JSON as before.
- A SARIF download failure exits with the gate's normal exit code but prints a
  warning to stderr. The SARIF file is not partially written; write to a
  temporary file and replace.

---

## 15. Stale-Run Reconciliation (2B)

`backend/services/gate/recovery.py`

```python
async def reconcile_stale_gate_runs() -> int:
```

1. Compute `cutoff = utc_now() - timedelta(seconds=settings.gate_stale_run_seconds)`.
2. Reconcile interrupted runs where:
   - `status == "queued"` and `created_at < cutoff`, or
   - `status == "running"` and `started_at < cutoff`
   - a missing `started_at` falls back to `created_at`.
   - Process at most 100 runs per pass and log when more remain.
3. For each run, atomically update only if it is still queued/running:

```python
from pymongo import ReturnDocument

from models.gate import GateDecision, GateStatus

updated = await GateRun.get_motor_collection().find_one_and_update(
    {"gate_id": run.gate_id, "status": {"$in": ["queued", "running"]}},
    {
        "$set": {
            "status": GateStatus.ERROR.value,
            "decision": GateDecision.ERROR.value,
            "reason": "Gate run was interrupted before completion",
            "error_message": "Gate run timed out or the worker stopped",
            "new_findings": [],
            "scanner_errors": [],
            "scanners_used": [],
            "changed_files_count": 0,
            "base_findings_count": 0,
            "head_findings_count": 0,
            "ignored_findings_count": 0,
            "duration_seconds": None,
            "completed_at": utc_now(),
            "execution_token": None,
            "github_pending": None,
            "github_check_published_at": None,
            "github_publish_token": None,
            "github_publish_claimed_at": None,
        }
    },
    return_document=ReturnDocument.AFTER,
)
if updated is None:
    continue
```

4. This update is the complete set of changed fields. It clears any partial
   result so the error response cannot show stale findings from an earlier
   attempt.
5. If the run is a GitHub run, call `publish_check_result(updated)` to publish a
   `failure` conclusion with the interruption summary. It resolves or creates
   the check, including when `github_check_run_id` is missing, claims publishing
   per terminal attempt, and sets `github_check_published_at` on success. A
   publish failure is logged and retried on the next pass. The claim is scoped
   to the recovery `completed_at`; if a new event reset the run, the claim does
   not match and recovery skips it.
6. Republish terminal GitHub runs whose check is not confirmed complete, or
   apply a newer pending evaluation that arrived after publishing:
   - `trigger == "github_app"`
   - `status` in `passed`/`failed`/`error`
   - `github_check_published_at` is `None` or `github_pending` is set
   - `ensure_utc(completed_at) < utc_now() - timedelta(seconds=300)`
   - Include runs with no `github_check_run_id`; `publish_check_result`
     resolves by `external_id` or creates the completed check.
   - If `github_pending` is set but not newer than `github_event_at`, clear the
     stale snapshot conditionally on the terminal attempt and the snapshot read,
     and skip the run. If the clear does not match because a newer pending event
     arrived, skip the run; the next pass applies the newer snapshot.
   - If a terminal run has a newer `github_pending` and
     `github_reevaluation_count < 2`, reset it to `QUEUED` with the pending
     inputs, set `github_reevaluation_count` to the observed value plus one,
     clear the pending snapshot, set `created_at = utc_now()`, and schedule
     `start_github_gate` without a delivery ID instead of publishing the
     superseded result. Use the same field clearing as 10.2 step 5 except that
     it preserves and increments the re-evaluation count, and make the reset
     conditional on the terminal attempt (`status` and `completed_at`) and the
     pending snapshot read, so a newer pending event is not lost. If the reset does not match,
     reload and skip the run for this pass; do not schedule a duplicate task.
     If the re-evaluation bound is reached, apply the same terminal `ERROR` save
     and publish failure: condition on the terminal attempt and pending
     snapshot, clear the pending snapshot, findings, scanner errors/usage,
     counts, publish marker, publish claims, and execution token, and set
     `completed_at = utc_now()`. If that update does not match, skip the run.
   - Otherwise, if `github_check_published_at` is `None`, republish the terminal
     result. The terminal result is authoritative.
   - Process at most 100 per pass. Recreate the result payload from the stored
     run and call `publish_check_result`; set `github_check_published_at` on
     success. A run claimed by another publisher is skipped; failures are
     logged and retried.
7. Return the number of reconciled and republished runs.

Startup runs one pass as a background task after `init_database()` and
`ServiceRegistry.initialize()`, so it does not delay readiness. A background
loop then runs every `GATE_RECOVERY_INTERVAL_SECONDS` (default 300). Both the
startup pass and each loop iteration are wrapped in try/except so a recovery
failure is logged and does not prevent startup or stop the loop. The loop is
cancelled during shutdown. Skip GitHub check updates when
`GITHUB_APP_ENABLED=false`. Multi-worker startups are safe because updates are
conditional, the publish claim serializes check creation, and republishing a
check result is idempotent.

`GATE_STALE_RUN_SECONDS` default is 3600 and is applied to queue age for
`queued` runs and to run age for `running` runs. It must exceed the gate scan
timeout (600 seconds) with room for cloning and check creation.
`GATE_RECOVERY_INTERVAL_SECONDS` must be positive and is independent of the
stale threshold.

---

## 16. Security

### 16.1 Threat model

| Threat | Control |
|---|---|
| Forged webhook starts a scan | HMAC-SHA256 over the raw body; fail closed without a secret. |
| Replayed webhook creates duplicate work | `X-GitHub-Delivery` unique record with 7-day TTL; the check-context natural key; `pull_request.updated_at` ordering rejects stale replays. |
| Concurrent duplicate events create two checks | Unique check-context index, unique idempotency key, an atomic `QUEUED → RUNNING` claim, and a per-attempt publish claim; only one task creates or reopens a check. |
| Two publishers race to create a missing check | The per-attempt publish claim serializes check creation and completion; a check created before its ID is persisted is found by `external_id` after the claim expires. |
| Out-of-order event regresses a newer result | `github_event_at` and `github_pending.event_at` ordering; older events are ignored; equal timestamps use arrival order. |
| A superseded scan publishes a stale result | `execution_token` conditional terminal saves; a task that loses the claim discards its result and does not publish. |
| A base, policy, or installation change creates a second check | The check-context natural key re-evaluates the existing run in place; the unique partial index rejects a second run. |
| A same-name check from another app is adopted or duplicated | Checks are matched by `external_id == gate_id`; when no ONYX check exists, a foreign same-name check fails the run instead of being adopted or duplicated. A coexisting foreign check remains an operator-visible ambiguity. |
| GitHub does not retry failed deliveries | The route persists the run and returns 202 before calling GitHub; a missing required check blocks merge; `error` deliveries and accepted deliveries whose run is `ERROR` or whose check is unpublished are reprocessed on manual redelivery. |
| Caller forges a PASS with arbitrary SHAs | GitHub runs only come from signed webhooks; SHAs are taken from the payload and the PR ref is verified after fetch. The idempotency key includes the trigger, so API runs cannot satisfy a GitHub check. |
| Caller weakens policy | GitHub runs use `GitHubGateConfig.policy`; config API requires JWT + `manage_settings`. |
| Token sent to an attacker host | Clone URL comes from the run's captured project URL, not a freshly loaded project or the webhook; fork URLs are never cloned; the host is re-verified before using an installation token; redirects disabled. |
| Installation token leakage | Tokens are memory-only, never persisted/logged/returned; App JWT is short-lived. |
| Private key leakage | Env-only; never logged or returned; errors scrub. |
| API token configures the gate | `/api/github` is not in the API-token path allowlist; tests enforce rejection. |
| Check-run summary injection | HTML escape finding text; fixed Markdown structure; length caps. |
| Duplicate check names block merges ambiguously | One run per `(repository, head SHA, check name)`; reuse by ID or `external_id`; a publish claim serializes check creation; never create a second check with the same name for the same gate run. |
| Path traversal in annotations | Reject `..`, absolute paths, and backslashes; use normalized gate paths. |
| SSRF via webhook URLs | Never clone webhook `clone_url`; use the project URL and existing `validate_repo_url` checks. |
| Oversized/expensive webhooks | 5 MB body cap; 300/minute rate limit; GitHub API timeouts and retries. |
| Stale check left in progress | Periodic reconciliation marks interrupted runs `ERROR`, clears `execution_token`, `github_pending`, and publish claims, and fails their checks; terminal runs with an unpublished result are republished. |

### 16.2 Explicit decisions

- The App uses a separate `GITHUB_WEBHOOK_SECRET`; it does not reuse the legacy
  `WEBHOOK_SECRET`.
- The App is opt-in via `GITHUB_APP_ENABLED`. When disabled, the webhook and
  config routes return `503`; the existing gate API/CLI is unaffected.
- The gate config is a separate document, not a field on `Project`, so existing
  project APIs and responses do not change.
- The legacy `Project.scan_config.fail_on_critical` remains a legacy scan
  setting. It is not used by the GitHub gate; the server policy is
  authoritative. This is documented rather than silently reinterpreted.
- The App does not upload SARIF to GitHub code scanning in this phase; the
  download endpoint and CLI flag are provided for CI upload.

### 16.3 Residual risks

1. GitHub Enterprise Server is not supported or tested in 2A/2B.
2. A GitHub API outage after a gate completes can leave a check in progress
   until the next reconciliation pass succeeds. Repeated failures leave the
   check in progress for the duration of the outage.
3. The GitHub App installation token has read access to every repository the
   installation selected. Least privilege is enforced by the installation
   selection, not by ONYX.
4. The webhook dedupe window is 7 days. A replay after that window is ignored
   if its `pull_request.updated_at` is older than the run's `github_event_at`;
   an equal or newer replay re-evaluates the same check context. It cannot
   create a second check because of the natural-key unique index.
5. A check-run update failure does not change the gate decision. The marker
   remains unset, and a duplicate event, manual redelivery, or 2B recovery
   retries publishing. Operators may need to inspect ONYX for the authoritative
   result.
6. Clone working trees still share the configured temp root.
7. The App has no per-project webhook secret; a single App secret covers all
   installations.
8. GitHub does not automatically redeliver failed deliveries. A failed
   signature or pre-run validation needs a manual redelivery or a new event. A
   missing required check blocks merge, which is fail-closed but can require
   operator action.
9. In 2A, a crash after the run is inserted or claimed but before check
   creation leaves the run `QUEUED`/`RUNNING` with no check until 2B
   reconciliation or a new pull-request event. A crash between check creation
   and persisting its ID can leave an in-progress check until a later start
   attempt reuses it or 2B recovery completes it. A crash after a terminal save
   but before publishing leaves the marker unset; a duplicate event, manual
   redelivery, or 2B republishes.
10. Check re-run requests from GitHub (`check_run.rerequested`) are not handled
    in 2A/2B, and there is no ONYX re-run endpoint in this phase. A new commit,
    a same-head pull-request event (reopened, ready_for_review, or an edit that
    changes the base), or a manual redelivery of an `error` or an unpublished
    accepted delivery re-evaluates the same check. An API `force` request does
    not reset a GitHub run because the trigger is part of the idempotency key.
11. The diff uses the base SHA from the triggering webhook. A later advance of
    the base branch does not send a pull-request event, so the check is not
    re-run until the pull request receives another accepted event or a new
    commit. Enable "Require branches to be up to date before merging" in branch
    protection, or push a new commit, to force re-evaluation after the base
    advances.
12. A config or policy change does not proactively re-evaluate open pull
    requests. The next accepted event for a pull request applies the new
    policy; a new commit applies it on a new head SHA.
13. Two open pull requests that point at the same head SHA share one check
    context. The latest evaluation's base and policy are authoritative. This is
    inherent to GitHub's per-commit check model and is rare because pull
    requests normally have distinct head commits.
14. A re-evaluation that cannot reopen a previously passing check during a
    GitHub API outage can leave the old passing check in place until recovery
    succeeds. New commits are unaffected because they have no prior check. For
    the same reason, a same-head re-evaluation (retarget, policy change, or
    recovery) leaves the previous result visible until the background task
    reopens the check; the interval is normally brief but is not zero. Branch
    protection should not rely on the prior result for a changed base.
15. The re-evaluation bound is 2. If a third update arrives during the final
    scan, the run becomes `ERROR` and the check fails; the next event is
    required. This is fail-closed but can require operator action.
16. A same-name check owned by another GitHub App is an unresolvable context
    collision. ONYX fails the run rather than adopting or duplicating the
    check; the operator must rename ONYX's check or remove the other check.
17. A publish claim expires after 300 seconds. A worker that stalls longer than
    that and resumes after another worker has claimed and found no check can
    still create a second same-name check. This requires a stall longer than
    the claim window at the narrow lookup-to-create point. If ONYX later sees
    multiple checks with the same `external_id`, it completes all of them with
    the same result and logs a warning. Branch-protection behavior for
    duplicate same-name checks is outside ONYX's control; operators should
    treat it as a configuration incident.
18. Branch protection identifies required checks by name. A same-name check
    from another app can make the requirement ambiguous, or satisfy it
    depending on GitHub's matching. ONYX refuses to adopt or duplicate another
    app's check context. Operators must remove the conflicting check and,
    where available, require the ONYX App's check specifically.

---

## 17. Error Handling

- Webhook errors return the codes in section 9.1 and never include stack traces,
  tokens, clone paths, or GitHub response bodies.
- Gate execution errors are stored in `error_message` with `scrub_text` and
  capped at 1,000 characters, as in v1.
- A check-context collision with another app's check stores a scrubbed reason
  and logs the check name and SHA only; it does not include the other app's
  data.
- A re-evaluation-limit error stores the scrubbed reason and does not include
  the pending policy or event payload.
- Check-run summaries include a scrubbed, short error reason.
- Config API errors are specific enough to fix setup but do not reveal other
  projects or installations.
- All new log statements use method/path/status or gate IDs, never headers,
  bodies, JWTs, installation tokens, or private keys.

---

## 18. Testing

### 18.1 Unit tests

`backend/tests/test_github_app_client.py`

- App JWT claims (`iss`, `iat`, `exp`) and RS256 signing with a test key.
- Missing/invalid private key raises a config error.
- Installation token cache hits, expiry refresh, and concurrent refresh.
- Installation deletion/suspension invalidates the cached token; a token
  exchange 403/404 also invalidates it.
- Retries on 429/5xx/network errors; no retry on 400/404.
- A 403 rate-limit response retries; a 403 authorization failure does not.
- A 401 with an installation token invalidates the cached token and retries
  once.
- Check-run create/update payloads and annotation limits.
- Error messages do not include tokens or keys.

`backend/tests/test_github_webhook.py`

- Valid signature accepted; missing/invalid signature rejected.
- App disabled/missing secret returns 503.
- Oversized body returns 413.
- Duplicate delivery returns 202 and does not create a second run.
- A manual redelivery of an `error` delivery is reprocessed; a delivery with
  `accepted` and no `gate_id` is reprocessed after a crash; an accepted
  delivery whose run is `ERROR` is retried and reopens the same check; an
  accepted delivery whose terminal GitHub run has no publish marker is
  reprocessed and republished without re-scanning; `accepted` with a
  published non-error run and `ignored` duplicates are not.
- Event matrix: opened, synchronize, reopened, ready_for_review, edited with
  base change, edited without base change, draft, closed, unknown.
- Missing/malformed SHA, repo, PR number, installation ID, or
  `pull_request.updated_at` ignored.
- Unknown config returns 202 ignored.
- Config/project URL mismatch disables the config and ignores.
- The webhook response does not call the GitHub API.
- A background check-run creation failure marks the run `ERROR` and the
  delivery `error` without scanning.
- Concurrent events for the same check context start at most one executing
  evaluation; duplicate tasks lose the atomic claim.
- An event with an older `updated_at` does not reset a newer run.
- A retarget (`edited` with a base change) or a policy change re-evaluates the
  same run and check in place; no second check is created.
- An event during `RUNNING` records the newest pending evaluation; an older
  pending event does not replace a newer one.
- A reset that consumes a pending snapshot does not clear a newer snapshot that
  arrived after it was read; the newer event is applied next.
- A stale pending snapshot on a terminal run is cleared, not applied; a newer
  pending snapshot is applied before publishing.
- A check-name change creates a new run and check context; the old check is
  untouched.
- Two PRs that share a head SHA share one check context; the newer event is
  authoritative.

`backend/tests/test_github_gate_config.py`

- GET/PUT/DELETE permissions: owner, `manage_settings` member, `scan`-only
  member, unrelated user.
- API token rejected on `/api/github` routes.
- Repository full-name derivation for HTTPS project URLs; SSH and SCP-style
  URLs are rejected with `400`.
- A repository already configured for another project returns `409`, including
  when the request uses a different installation ID.
- Installation validation and repo-access failure; disabling a config skips
  those checks.
- Installation sync marks missing installations suspended and invalidates their
  cached tokens.
- Check-name validation.
- No secrets in responses.

`backend/tests/test_gate_github_service.py`

- System run creation sets trigger/policy source/version and GitHub fields.
- Idempotency v2 changes with `base_sha`, `head_repository_url`, and
  `installation_id`; API base changes create a new run.
- Natural-key lookup, insert, duplicate-key reload, and unexpected key
  collision.
- A conditional update that loses a concurrent race reloads and retries once;
  no duplicate run or schedule is created.
- GitHub re-evaluation in place preserves the gate ID and check ID, clears the
  old result and publish marker, and resets `created_at`.
- A `QUEUED` run replaces its snapshot in place; a terminal run resets; a
  `RUNNING` run records a pending evaluation.
- An older event is ignored; a newer pending event replaces an older one.
- The re-evaluation loop applies pending inputs, bounds at two, and marks the
  run `ERROR` with a failure check when it cannot settle.
- An execution claim is atomic; a loser discards its terminal save and never
  publishes.
- A republish-only task for a terminal unpublished run does not scan, resolves
  the check by ID or `external_id`, and sets the publish marker.
- `execute_gate_run` preserves the claimed `started_at`.
- Installation-token resolution for GitHub runs; project token for API runs.
- A missing or suspended installation fails a GitHub run before cloning.
- A GitHub run whose captured repository URL is not HTTPS on `settings.github_host`
  fails without cloning or exposing the token.
- PR-ref clone path verifies the head SHA and fails closed on mismatch.
- `fetch_ref` validation rejects option-like and traversal values.
- An `ERROR` run reset by redelivery reopens its existing check by ID.
- A missing check ID is recovered by `external_id` and reused before creating a
  new check; a 404 reopening a stale ID falls back to lookup/create.
- A same-name check with a different `external_id` is not adopted or
  duplicated; when no matching check exists, the run fails closed, clears the
  previous result, and leaves the publish marker unset.
- A publish claim serializes concurrent publishers; an expired claim can be
  reclaimed; a publish failure clears the claim.
- Multiple checks with the same `external_id` are all reopened and completed
  with the same result; no new check is created.
- Check conclusion mapping and annotation truncation.
- A `422` annotation rejection retries without annotations and publishes the
  conclusion; the check is not left in progress.
- Publish failure does not change the run and leaves the publish marker unset.
- Successful publish sets `github_check_published_at` only for the current
  terminal attempt; a concurrent reset is not overwritten.
- API `force` still requires `manage_settings`; queued/running API runs are
  never reset.

`backend/tests/test_gate_sarif.py` (2B)

- SARIF 2.1.0 shape, rules, levels, locations, fingerprints.
- Empty findings produce valid empty results.
- Scanner errors become notifications.
- Endpoint auth and 409 for non-terminal runs.
- CLI `--sarif` writes a complete file.

`backend/tests/test_gate_recovery.py` (2B)

- Stale queued/running runs become errors and clear `execution_token`,
  `github_pending`, and publish-claim fields.
- A concurrently completed run is not overwritten.
- GitHub check runs receive a failure conclusion.
- A missing check ID is recovered by `external_id` and persisted.
- Terminal GitHub runs with unpublished checks are republished, including runs
  with no check ID.
- A terminal run with a newer pending evaluation is reset and re-evaluated,
  not published with the superseded result; at the bound it fails closed.
- A terminal run with a stale pending snapshot has it cleared without
  regressing the result.
- A pending snapshot replaced during a recovery reset is preserved and applied
  by the next pass or task.
- A run reset by a new event between reconciliation and publish is skipped.
- An active publish claim is skipped; an expired claim is reclaimed.
- A same-name check with a different `external_id` is not duplicated.
- A publish failure leaves `github_check_published_at` unset and is retried on
  the next pass.
- Non-stale runs are untouched.

### 18.2 Route tests

- Webhook route with `TestClient`, raw body, and computed signature.
- A duplicate delivery whose linked terminal GitHub run is unpublished
  schedules a republish task; a published duplicate returns `duplicate`.
- Config routes with overridden `get_current_user` and mocked Beanie.
- OpenAPI includes the new paths and `GateResponse` fields.

### 18.3 Regression

- Full backend suite.
- Existing gate suite.
- Ruff on every changed file.
- OpenAPI inventory updated intentionally; no unrelated path or operation
  changes.

### 18.4 Manual verification

Before calling 2A complete:

1. Register a development GitHub App against a test repository.
2. Open a PR with no new critical/high findings; verify `success`.
3. Add a critical finding; verify `failure` and annotations.
4. Push a synchronize event; verify a second check run for the new SHA.
5. Redeliver the same webhook; verify no duplicate run.
6. Test a fork PR; verify the base-repo PR-ref clone and SHA verification.
7. Require the check in branch protection; verify merge is blocked on failure
   and while the check is missing.
8. Verify an API-created run for the same SHAs does not satisfy the required
   check.
9. Force a gate error, redeliver the triggering event, and verify the same
   check run is reopened; only one check with that name exists on the SHA.
10. Retarget a passing PR to another base branch; verify the same check run
    becomes `in_progress` and completes with the new diff, and only one check
    with that name exists on the SHA.
11. Change the server policy, then trigger a same-head event (reopened or
    ready_for_review); verify the same check re-evaluates with the new policy.
12. Redeliver an old webhook after a newer commit; verify the old event does
    not overwrite the newer check.
13. Send a duplicate event while a scan is running; verify the check remains
    `in_progress`, the latest event is applied, and no second check appears.
14. Verify an invalid signature is rejected and not logged with secrets.

If no live App can be registered, record the limitation and rely on mocked
tests; do not claim live verification.

---

## 19. Documentation and Rollout

- `docs/CI_GATE.md`: GitHub App setup, permissions, webhook URL, environment,
  config API, branch protection, re-evaluation, base-branch freshness, fork
  behavior, check-name collisions, publish recovery, and troubleshooting.
- `docs/API.md`: new routes, request/response models, status codes, and scopes.
- `docs/ARCHITECTURE.md`: webhook → check-run flow and the existing API path.
- `docs/PROJECT_STATUS.md`: App integration and remaining limitations.
- `docs/ROADMAP.md`: Phase 1 close-out status after 2A/2B.
- `backend/.env.example`: App settings with comments; no real values.
- Spec and implementation plan under `docs/superpowers/`.

Rollout order:

1. Deploy the code with `GITHUB_APP_ENABLED=false`.
2. Register the App and set secrets.
3. Install the App on one test repository.
4. Configure the project gate config.
5. Verify check runs on test pull requests without requiring them.
6. Add the check to branch protection for the target branches.
7. Roll out to additional repositories.

---

## 20. Acceptance Criteria

### 2A

- [ ] A valid signed `pull_request` webhook creates exactly one check run and
      one gate run, with the check resolved in the background.
- [ ] The webhook responds `202` without calling the GitHub API and only after
      the gate run is durably persisted.
- [ ] Invalid/missing signatures are rejected; unsigned events never start a
      run.
- [ ] Duplicate deliveries do not create duplicate runs or checks; concurrent
      events for the same check context start at most one executing
      evaluation.
- [ ] A background check-run creation failure marks the run `ERROR` and the
      delivery `error`; a manual redelivery recovers.
- [ ] GitHub runs use the stored server policy; no caller-supplied policy is
      accepted.
- [ ] An API-created run cannot satisfy the GitHub required check (trigger is
      part of the idempotency key).
- [ ] One GitHub run and check context exists per `(repository, head SHA, check
      name)`; a base, policy, or installation change re-evaluates the same
      check in place.
- [ ] A stale or out-of-order event does not overwrite a newer evaluation.
- [ ] A task that loses its execution claim does not save or publish a stale
      result.
- [ ] Publishing is serialized by a per-attempt claim; concurrent duplicate
      tasks and recovery workers do not create a second check.
- [ ] A terminal run whose check is unpublished is republished on a duplicate
      event or manual redelivery without re-scanning.
- [ ] An event during a running scan is applied before completion, or the run
      fails closed after the re-evaluation bound; the check never reports a
      superseded evaluation as success.
- [ ] Re-running an errored GitHub run reuses its check run; no duplicate
      check context is created for the same gate run.
- [ ] A same-name check owned by another app is never adopted or duplicated;
      when ONYX has no matching check, the run fails with a clear collision
      error.
- [ ] Fork PRs clone the base repository and verify `refs/pull/{N}/head`
      against the webhook SHA.
- [ ] Check conclusions are `success` (clean), `neutral` (non-blocking
      findings or scanner errors), `failure` (blocking findings or gate error).
- [ ] Annotations are capped, path-safe, and escaped.
- [ ] Config API requires JWT + `manage_settings`; API tokens are rejected.
- [ ] Existing API/CLI gate tests still pass; idempotency v2 and force
      restrictions are documented.
- [ ] Full backend suite, Ruff, and OpenAPI checks pass.

### 2B

- [ ] `GET /api/ci/gate/{gate_id}/sarif` returns valid SARIF 2.1.0.
- [ ] CLI `--sarif` writes the document atomically.
- [ ] Stale runs are reconciled periodically, clear execution, pending, and
      publish-claim state, and their checks are completed.
- [ ] Terminal GitHub runs with unpublished check results are republished,
      including runs with no stored check ID; an active publish claim is
      skipped and an expired one is reclaimed.
- [ ] Full suite, Ruff, and OpenAPI checks pass.

---

## 21. File Map

### New files

| Path | Purpose |
|---|---|
| `backend/models/github_app.py` | Installation, config, delivery, request/response models. |
| `backend/services/github_app/__init__.py` | Package exports. |
| `backend/services/github_app/client.py` | App JWT, token cache, GitHub REST operations. |
| `backend/services/github_app/checks.py` | Check-run payloads, conclusion mapping, summary/annotation rendering, check resolution, publish claim, publishing. |
| `backend/services/github_app/service.py` | Webhook processing, config resolution, run creation/re-evaluation, background evaluation loop, pending events. |
| `backend/routes/github_app.py` | Webhook, config, and installation routes. |
| `backend/services/gate/sarif.py` | SARIF builder (2B). |
| `backend/services/gate/recovery.py` | Stale-run reconciliation (2B). |
| `backend/tests/test_github_app_client.py` | Client tests. |
| `backend/tests/test_github_webhook.py` | Webhook tests. |
| `backend/tests/test_github_gate_config.py` | Config API tests. |
| `backend/tests/test_gate_github_service.py` | System run/clone/publish tests. |
| `backend/tests/test_gate_sarif.py` | SARIF tests (2B). |
| `backend/tests/test_gate_recovery.py` | Recovery tests (2B). |

### Modified files

| Path | Change |
|---|---|
| `backend/models/gate.py` | `GitHubPendingEvaluation`, event/pending/execution/publish-claim fields, trigger/policy source, response fields, indexes. |
| `backend/services/gate/service.py` | System run creation, idempotency v2, execution claims, conditional terminal saves, force check, token resolution, PR-ref clone. |
| `backend/services/gate/scanner.py` | No change expected; confirm no regression. |
| `backend/utils/repo_clone.py` | `fetch_ref` support. |
| `backend/routes/ci_gate.py` | Add SARIF route (2B); update permission detail text if needed. |
| `backend/config.py` | GitHub App and stale-run settings. |
| `backend/database.py` | Register new documents. |
| `backend/app.py` | Register router; start-of-life recovery hook (2B). |
| `backend/requirements.txt` | `PyJWT[crypto]`. |
| `backend/cli/onyx.py` | `--sarif` (2B). |
| `backend/.env.example` | App settings. |
| `docs/CI_GATE.md` | App setup and behavior. |
| `docs/API.md` | New routes. |
| `docs/ARCHITECTURE.md` | App flow. |
| `docs/PROJECT_STATUS.md` | Status and limitations. |
| `docs/ROADMAP.md` | Phase 1 close-out status. |
