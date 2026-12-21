# API Reference

ONYX exposes a FastAPI JSON API. This document covers the current conventions
and route inventory. Request bodies, response schemas, and live examples are
authoritative in the generated OpenAPI document.

- OpenAPI UI: `/docs`
- OpenAPI JSON: `/openapi.json`
- Health: `GET /health`
- Local API base: `http://localhost:8000`
- Same-origin Docker API base: `/api`

Last generated from the application schema: **2026-12-15**

- Schema size: **187 paths / 215 operations**
- Source of truth: `app.openapi()`; `/docs` and `/openapi.json` render it live.

---

## Authentication

Most `/api` routes require a bearer token:

```http
Authorization: Bearer <access-token>
```

### Login

```http
POST /api/auth/login
Content-Type: application/json

{
  "username_or_email": "analyst@example.com",
  "password": "your-password",
  "remember_me": false,
  "two_factor_code": "123456"
}
```

`two_factor_code` is required when the account has 2FA enabled. A 2FA challenge
response uses `requires_2fa: true`; retry the login with the current code.

### Refresh

```http
POST /api/auth/refresh
Content-Type: application/json

{
  "refresh_token": "..."
}
```

Logout endpoints revoke the current session or all sessions. Refresh tokens and
access tokens are different values.

### API tokens

API tokens can be used in the same `Authorization: Bearer` header. They are
created through the user or auth token endpoints. The token value is returned
only once at creation. Expiration, active-user status, per-path read/write
scopes, and exact/CIDR IP allowlists are enforced. Tokens are limited to
data-plane endpoints (`/api/reports`, `/api/scans`, `/api/projects`,
`/api/analytics`, `/api/stats`, `/api/compliance`, `/api/ci`, and the
enterprise-security read routes); management, authentication,
token-administration, and `/api/github` routes require a normal JWT session.
Gate tokens use
`read:gate` and `write:gate`: `POST /api/ci/gate` requires `write:gate`, while
`GET /api/ci/gate/{gate_id}` and `GET /api/ci/gate/{gate_id}/sarif` accept
either scope. Grant only the scopes the integration needs, and prefer an IP
allowlist where the caller has stable egress addresses.

### Public and special routes

- `GET /`, `GET /health`, `GET /api/scanners/health`, and
  `GET /api/stats/public` are public.
- Login, registration, email verification, password reset, and SSO config/login
  routes are public.
- `POST /api/webhook/` authenticates with `WEBHOOK_SECRET`, not a user JWT.
- Manual scan routes under `/api/webhook/scan` require a user JWT.
- `/ws?token=<access-token>` is the authenticated WebSocket endpoint.
- `POST /api/contact` is the public contact form. It requires no authentication
  and is rate limited per IP.
- `/metrics` is exposed on the backend port for Prometheus. It is intentionally
  excluded from the route inventory below.

---

## Conventions

- JSON field names use `snake_case`.
- Timestamps are ISO 8601 UTC strings.
- List endpoints commonly accept `skip` and `limit`; defaults and maximums vary
  by route.
- Validation failures return HTTP 422 with FastAPI's structured `detail`.
- `POST /api/ci/gate` returns `400` for request-body validation failures
  instead of the usual `422`, so CI clients can distinguish a bad request from
  an infrastructure failure.
- Most application errors use `{"detail": "message"}`.
- Rate-limit responses return HTTP 429 and expose `Retry-After`,
  `X-RateLimit-Limit`, `X-RateLimit-Remaining`, and `X-RateLimit-Reset`.
- Request bodies are limited to 10 MB.
- File uploads (for example custom security-rule uploads) use multipart form
  data; confirm the route-specific schema in `/docs`.

Common status codes:

| Code | Meaning |
|---|---|
| 200 | Success |
| 201 | Resource created |
| 400 | Invalid request or unsupported input |
| 401 | Missing/invalid credentials |
| 403 | Authenticated but not authorized |
| 404 | Resource not found |
| 409 | Conflict or duplicate resource |
| 422 | Schema validation failure |
| 429 | Rate limit exceeded |
| 500 | Internal error |
| 503 | Dependency or authentication configuration unavailable |

---

## Permissions

| Area | Access |
|---|---|
| `/api/admin/*` | Admin |
| User/project administration | Admin or Security Manager where supported |
| Projects and reports | Owner, team member, or privileged role |
| Compliance assessments and framework summaries | Authenticated user |
| CI security gate | Project `scan` permission; API tokens need `write:gate` to create and `read:gate` or `write:gate` to poll; `force` resets also require `manage_settings` |
| GitHub App gate webhook | HMAC-SHA256 signature from the App webhook secret; no user or API token |
| GitHub App gate configuration | JWT plus project `manage_settings`; API tokens rejected |
| GitHub App installation administration | Admin JWT; API tokens rejected |
| Retention policy writes | Admin |
| Audit log query and export | Security Manager or Admin |
| Own profile, sessions, tokens | Authenticated user |
| Scan/webhook operations | Authenticated user with project access |
| Webhook ingestion | Shared secret or HMAC signature |

Role and ownership checks are enforced per route. Do not assume that a valid
token grants access to every project or report.

---

## Webhook Ingestion

`POST /api/webhook/` accepts GitHub, GitLab, Bitbucket, or a generic payload.

Authentication options:

- `x-onyx-webhook-secret: <WEBHOOK_SECRET>`
- `x-webhook-secret: <WEBHOOK_SECRET>`
- `x-hub-signature-256: sha256=<HMAC-SHA256 of raw body using WEBHOOK_SECRET>`

If `WEBHOOK_SECRET` is unset, the endpoint fails closed with HTTP 503. Requests
are limited to 20/minute. See [Webhook Setup](webhook-github-actions.md).

---

## Route Inventory

The routes below are generated from `app.openapi()`. Methods are shown only for
documented HTTP operations. `/docs` contains the full parameter and schema
details.

### Root and health

```text
GET  /
GET  /health
```

### Public contact (`/api/contact`)

```text
POST   /api/contact
```

`POST /api/contact` accepts `name`, `email`, `topic`, `message`, and an optional
`company` honeypot field. It returns `202` with a confirmation message, `422`
for invalid input, and `503` when no support inbox is configured. The route is
public and rate limited per IP.

### Authentication (`/api/auth`)

```text
POST   /api/auth/login
POST   /api/auth/register
POST   /api/auth/refresh
POST   /api/auth/logout
POST   /api/auth/logout-all
GET    /api/auth/me
PUT    /api/auth/me
POST   /api/auth/change-password
GET    /api/auth/me/sessions
DELETE /api/auth/me/sessions
DELETE /api/auth/me/sessions/{session_id}
POST   /api/auth/me/2fa/setup
POST   /api/auth/me/2fa/enable
POST   /api/auth/me/2fa/disable
GET    /api/auth/me/2fa/status
POST   /api/auth/me/avatar
GET    /api/auth/me/notifications
PUT    /api/auth/me/notifications
GET    /api/auth/api-tokens
POST   /api/auth/api-tokens
DELETE /api/auth/api-tokens/{token_id}
POST   /api/auth/request-password-reset
POST   /api/auth/reset-password
POST   /api/auth/verify-email
POST   /api/auth/resend-verification
POST   /api/auth/test-email
GET    /api/auth/sso/google/config
POST   /api/auth/sso/google
```

### Users (`/api/users`)

```text
GET    /api/users
POST   /api/users/bulk-update
GET    /api/users/export/data
GET    /api/users/statistics
GET    /api/users/me
PUT    /api/users/me
POST   /api/users/me/change-password
PUT    /api/users/me/settings
GET    /api/users/me/settings
GET    /api/users/me/activity
GET    /api/users/me/api-tokens
POST   /api/users/me/api-tokens
DELETE /api/users/me/api-tokens/{token_id}
GET    /api/users/me/sessions
DELETE /api/users/me/sessions/{session_id}
GET    /api/users/security/overview
GET    /api/users/security/suspicious-activity
GET    /api/users/{user_id}
PUT    /api/users/{user_id}
DELETE /api/users/{user_id}
PUT    /api/users/{user_id}/role
PUT    /api/users/{user_id}/status
GET    /api/users/{user_id}/activity
GET    /api/users/{user_id}/api-tokens
DELETE /api/users/{user_id}/api-tokens/{token_id}
GET    /api/users/{user_id}/sessions
DELETE /api/users/{user_id}/sessions
DELETE /api/users/{user_id}/sessions/{session_id}
```

### Projects (`/api/projects`)

```text
GET    /api/projects/
POST   /api/projects/
GET    /api/projects/templates
GET    /api/projects/templates/categories
POST   /api/projects/repository/inspect
POST   /api/projects/repository/branches
GET    /api/projects/analytics/overview
GET    /api/projects/{project_id}
PUT    /api/projects/{project_id}
DELETE /api/projects/{project_id}
GET    /api/projects/{project_id}/stats
POST   /api/projects/{project_id}/team
DELETE /api/projects/{project_id}/team/{member_user_id}
```

Project create and update accept the existing metadata fields plus
`repository` (`url`, `branch`, and optional credential fields), `custom_category`,
and write-only credential controls:

- `access_token`: new project token, encrypted at rest with `enc:v1:`; rejected
  when combined with `use_github_connection`.
- `use_github_connection`: bind the project owner's active GitHub connection;
  only the project owner may bind it, GitHub OAuth must be configured, and the
  URL must be canonical `github.com`.
- `clear_credential`: remove saved token or connection binding; cannot be
  combined with `access_token` or `use_github_connection`.

Only one credential change may be sent per request. Changing `repository.url`
clears the stored credential unless the same update supplies a valid replacement
token or connection binding. Responses never contain `access_token` or token
ciphertext; `repository.credential_source` is `none | token | github_connection`
and `repository.has_saved_token` is a boolean. `custom_category` (max 50
characters, no control characters) is returned for all projects and is only
meaningful when `category` is `other`; selecting a built-in category clears it.

`POST /api/projects/repository/inspect` (authenticated, 20/minute) accepts
`{"repository_url": "...", "access_token": null, "project_id": null}`.
`access_token` is optional, write-only, and never returned or logged.
`project_id` is optional for edit-mode inspection, requires project settings
permission, and reuses the saved project credential only when the URL is
unchanged. Embedded-credential URLs return `422` before network or git access;
invalid or blocked URLs return `400` with a safe message. The endpoint returns
`200` with one of:

- `{"status": "ready", "provider": "github" | "git", "visibility": "public" |
  "private", "credential_used": "none" | "explicit_token" | "saved_token" |
  "github_connection", "default_branch": "main" | null, "branches": [...],
  "branches_truncated": false, "repository": {...} | null,
  "category_suggestion": {...} | null}`. An empty repository returns `ready`
  with `branches: []`, `default_branch: null`, and `branches_truncated: false`.
  `credential_used` describes the accepted credential source; no token material
  is present.
- `{"status": "credential_required", "reason": "authentication_required" |
  "access_denied" | "github_reconnect_required", "provider": "github" | "git"}`
  when credentials are needed or rejected. An anonymous GitHub 404 is reported
  as generic private-or-unavailable rather than confirmed private.
- `{"status": "unreachable", "reason": "timeout" | "network" | "rate_limited" |
  "provider_unavailable"}` for safe retryable failures.

`POST /api/projects/repository/branches` remains available (authenticated,
30/minute) and uses the same credential resolver; its response includes
`default_branch`, `branches`, and `branches_truncated` for the 2,000-branch cap.

### Reports and findings (`/api/reports`)

```text
GET    /api/reports/
GET    /api/reports/analytics/overview
GET    /api/reports/project/{project_name}
GET    /api/reports/{report_id}
GET    /api/reports/{report_id}/summary
GET    /api/reports/{report_id}/download
GET    /api/reports/{report_id}/ai-analysis
POST   /api/reports/{scan_id}/auto-fix
GET    /api/reports/{scan_id}/auto-fix/{finding_id}
DELETE /api/reports/{scan_id}/auto-fix/{finding_id}
POST   /api/reports/{scan_id}/auto-fix/{finding_id}/approve
POST   /api/reports/{scan_id}/findings/{finding_id}/label
```

### Webhooks and scans (`/api/webhook`)

```text
POST   /api/webhook/
GET    /api/webhook/events
GET    /api/webhook/events/{event_id}
POST   /api/webhook/scan
GET    /api/webhook/scan/{scan_id}/status
POST   /api/webhook/scan/{scan_id}/stop
```

### CI security gate (`/api/ci`)

```text
POST   /api/ci/gate
GET    /api/ci/gate/{gate_id}
GET    /api/ci/gate/{gate_id}/sarif
```

`POST /api/ci/gate` requires `write:gate` for API tokens. A new run or a reset
terminal run returns `202` and starts background work. `200` means an existing
queued, running, passed, or failed run was reused without starting new work.
Base and head SHAs must be full 40-character lowercase hexadecimal values and
must differ. Responses include `head_repository_url` when a fork head was used.
`GET /api/ci/gate/{gate_id}` and `GET /api/ci/gate/{gate_id}/sarif` accept
`read:gate` or `write:gate`; JWT and API token callers need current project
`scan` permission. `"force": true` resets a terminal run but also requires
project `manage_settings`; queued and running runs are never reset.
Idempotency v2 includes the trigger, base repository, head SHA, policy hash,
base SHA, check name, installation ID, and head repository URL, so API and
GitHub App runs never share a key. The SARIF route returns
`application/sarif+json`, `409` for a queued or running run, and `404` for a
missing or hidden run. All three routes are rate limited. See
[CI Security Gate](CI_GATE.md) for the request body, policy, security behavior,
and CLI setup.

### GitHub App gate (`/api/github`)

```text
POST   /api/github/webhook
GET    /api/github/gate-config/{project_id}
PUT    /api/github/gate-config/{project_id}
DELETE /api/github/gate-config/{project_id}
GET    /api/github/installations
POST   /api/github/installations/sync
```

`POST /api/github/webhook` is the GitHub App webhook. It authenticates with
`X-Hub-Signature-256` (`sha256=<HMAC-SHA256 of the raw body using
GITHUB_WEBHOOK_SECRET>`), requires `X-GitHub-Event` and `X-GitHub-Delivery`,
and returns `202` with `{"status": "accepted" | "duplicate" | "ignored"}`.
A pull-request acceptance includes `gate_id`. Signature failure is `401`, malformed
headers or JSON is `400`, an oversized body is `413`, an unconfigured App is
`503`, and an unexpected processing failure is `500`. On `500` the delivery is
marked `error` so it can be redelivered manually.

Config and installation routes require a normal JWT. Config routes require
project `manage_settings`; installation routes require an admin. API tokens
are rejected. `PUT` accepts `installation_id`, optional
`repository_full_name`, `enabled`, `policy`, and `check_name`; the project
repository must be a plain `https://` URL on `GITHUB_HOST`. A repository can
belong to only one project, so a duplicate config returns `409`. Config
responses include `project_id`, `installation_id`, `repository_full_name`,
`enabled`, `policy`, `check_name`, and `updated_at`; installation responses
include `installation_id`, `account_login`, `account_type`,
`repository_selection`, `suspended`, and `updated_at`. `GET` and `DELETE`
return `404` when no config exists. `PUT` returns `400` for an invalid project
URL, a name mismatch, or a missing/suspended installation, `403` without
`manage_settings`, and `502` when GitHub fails. Installation sync returns
`{"synced": <count>}` and `502` when GitHub fails. All `/api/github` routes
return `503` when `GITHUB_APP_ENABLED=false`; the webhook also returns `503`
when the App credentials or webhook secret are missing. See
[CI Security Gate](CI_GATE.md) for App setup, permissions, branch protection,
fork behavior, and recovery.

### GitHub OAuth integration (`/api/integrations/github`)

```text
GET    /api/integrations/github/status
POST   /api/integrations/github/connect
GET    /api/integrations/github/callback
GET    /api/integrations/github/repositories
POST   /api/integrations/github/disconnect
```

This optional integration is separate from the GitHub App gate (`GITHUB_APP_*`).
It is configured only when `GITHUB_OAUTH_CLIENT_ID`,
`GITHUB_OAUTH_CLIENT_SECRET`, and `GITHUB_OAUTH_REDIRECT_URI` are all non-empty
and valid; production requires an absolute HTTPS redirect URI matching the
registered callback. Missing or partial configuration keeps status
`configured: false`; connect, repository listing, and disconnect return a safe
`503`, while the UI hides connect controls and manual URL/token entry continues
to work. `GITHUB_OAUTH_CLIENT_SECRET` and all tokens are server-only. Outbound
calls use fixed GitHub hosts, disabled redirects, bounded timeouts, and scrubbed
logs.

- `GET /api/integrations/github/status` (authenticated, 60/minute) returns
  `{"configured": bool, "state": "disconnected" | "connected" |
  "needs_reauthorization", "connection": null | {"login", "avatar_url",
  "connected_at", "scopes"}, "dependent_projects": [{"id", "name"}]}`.
  `dependent_projects` lists the caller's projects bound to this connection.
- `POST /api/integrations/github/connect` (authenticated, 10/minute) accepts
  optional `{"return_to": "/projects/new"}` and returns `{"authorize_url": ...}`.
  `return_to` defaults to `/projects/new` and must be one of `/projects/new`,
  `/settings?tab=api`, or `/project/{safeId}?tab=settings`; absolute,
  protocol-relative, backslash, and fragment values are rejected. The authorize
  URL uses a 256-bit hashed single-use state, PKCE S256, the configured redirect
  URI, and `scope=repo read:user offline_access`. The response also sets a
  short-lived `HttpOnly`, `SameSite=Lax` browser-binding cookie scoped to the
  callback path; cross-origin callers must send credentials on this request.
- `GET /api/integrations/github/callback` (no bearer authentication by design,
  30/minute) requires both the unexpired single-use state and the browser
  binding cookie set at connect time, consumes them atomically, and redirects
  to the stored relative return path with `github=connected` or
  `github=error&code=<allowlisted_code>` (`access_denied`, `state_invalid`,
  `exchange_failed`, `insufficient_scope`, `unavailable`). A missing or
  mismatched binding cookie is rejected as `state_invalid` and the cookie is
  cleared. The code is exchanged
  server-side, the GitHub `/user` identity is verified, the `repo` scope is
  required, and encrypted access/refresh tokens are stored. No raw provider
  error, code, state, or token is returned or logged.
- `GET /api/integrations/github/repositories?page=1` (authenticated, 30/minute)
  requires an active connection and returns `{"items": [...], "page": 1,
  "has_more": bool}` with 50 repositories per page. Items contain `id`,
  `full_name`, `html_url`, `description`, `private`, `default_branch`,
  `language`, `archived`, and `updated_at`; no token fields. A GitHub `401`
  triggers one refresh attempt; persistent authentication failure marks the
  connection `needs_reauthorization` and returns `409` with a safe
  reconnect-required message. Rate limiting returns `429`; unconfigured or
  unavailable upstream returns `503`; validation failures return `422`.
- `POST /api/integrations/github/disconnect` (authenticated, 5/minute) accepts
  `{"confirm": false}`. Unconfirmed disconnects return `409` with
  `{"detail": "Projects depend on this GitHub connection.", "code":
  "dependent_projects", "dependent_projects": [...]}` when projects are bound.
  With `confirm: true`, ONYX attempts remote GitHub grant revocation within a
  bounded timeout, deletes local tokens and connection material regardless, and
  returns `{"disconnected": true, "remote_revoked": bool}`. `false` tells the
  user to revoke ONYX manually in GitHub settings. Dependent projects remain
  configured and require reconnect or a project token.

Access tokens are refreshed proactively within two minutes of expiry or once
after a GitHub `401`, using an atomic refresh lease/version so concurrent
requests do not rotate the same refresh token twice. Refresh failure clears
token material and marks `needs_reauthorization` without crashing project
surfaces. OAuth tokens are only used for read operations against canonical
`github.com` and never for push, gate, or auto-fix write paths.

### Jira issue integration (`/api/integrations/jira`)

```text
GET    /api/integrations/jira
PUT    /api/integrations/jira
DELETE /api/integrations/jira
POST   /api/integrations/jira/test
GET    /api/integrations/jira/issues
POST   /api/integrations/jira/issues
```

The Jira integration is per-user. `PUT` stores a site URL, account email, and
optional API token. The token is encrypted at rest and is never returned by any
route; `GET` returns only `connected`, the site URL, email, a fixed `********`
token hint, defaults, and last-verification metadata. The site must be a public
HTTPS URL with a strict fully qualified hostname, without embedded credentials,
query, or fragment. Private, loopback, link-local, reserved, site-local,
multicast, deprecated IPv4-compatible (`::/96`), local-use NAT64
(`64:ff9b:1::/48`), 6to4, Teredo, and IPv4-mapped or NAT64-embedded private
addresses are rejected. Resolution failures are reported generically, outbound
requests do not follow redirects, and each connection is pinned to the
validated addresses, with bounded failover when the first address is
unreachable. Sending a token is optional on update and preserves the stored
token when omitted, but changing the site scheme, host, or port requires
re-entering the token. Changing the site, email, or token resets verification
metadata until `POST /test` succeeds. `DELETE` also removes the caller's stored
issue links. Connection and issue routes are rate limited (`PUT`, `DELETE`, and
`POST /test` at 10/minute; connection and issue reads at 60/minute; issue
creation at 30/minute).

`POST /test` calls Jira `/rest/api/2/myself` and returns the account identity
plus refreshed verification metadata; authentication failures return `400`,
connectivity failures return `502`, and both record a failed verification.
`POST /issues` creates one issue from a finding the caller can already access
and returns `{"issue_key", "issue_url", "created"}`. The report must be
accessible, the finding must exist, and a connection plus project key are
required. Each issue carries a deterministic `onyx-<digest>` label; before
creating, ONYX searches Jira for that label and links an existing issue instead
of filing a duplicate. The first successful call records a link; repeated calls
for the same user, scan, and finding return `created: false` with the existing
key, while a concurrent in-flight creation returns `409`. A failed request whose
outcome is unknown (timeout or connection loss after send) keeps the pending
reservation for a two-minute reconciliation window rather than immediately
allowing a retry; abandoned reservations are removed by a TTL index. Proven
pre-send failures are released immediately. Safe Jira 4xx responses are
preserved (`404` for unknown projects, `422` for invalid fields, `429` for rate
limits); other upstream failures return `502`. If Jira created the issue but the
link could not be saved, the response asks the caller to retry so the marker
reconciliation can attach it. Issue creation is always user-initiated; no scan
or remediation flow files tickets automatically.

### Scheduled scans (`/api/schedules`)

```text
GET    /api/schedules
POST   /api/schedules
GET    /api/schedules/{schedule_id}
PUT    /api/schedules/{schedule_id}
DELETE /api/schedules/{schedule_id}
PATCH  /api/schedules/{schedule_id}/toggle
POST   /api/schedules/{schedule_id}/run
GET    /api/schedules/{schedule_id}/history
```

### Secret history (`/api/secret-history`)

All routes require authentication. List, summary, trends, and response updates
are scoped to an accessible project; missing or inaccessible projects and
records return `404`.

```text
GET    /api/secret-history?project_id=...
GET    /api/secret-history/summary?project_id=...
GET    /api/secret-history/trends?project_id=...
GET    /api/secret-history/{record_id}
PATCH  /api/secret-history/{record_id}/response
```

Detection state (`active`, `resolved`, `dismissed`) is maintained by scans and
cannot be edited manually; the former `PATCH /api/secret-history/{record_id}`
endpoint is removed. A separate `SecretResponse` document records the human
decision, evidence, and timeline.

`PATCH /api/secret-history/{record_id}/response` accepts:

```json
{
  "status": "confirmed | rotated | false_positive | accepted_risk | needs_review",
  "note": "What was verified and where it was revoked (max 2000 chars)",
  "reference": "https://provider.example/audit/123 (optional, max 2048)",
  "owner": "Platform team (optional, max 200)"
}
```

Allowed transitions:

- `needs_review` → `confirmed`, `false_positive`, `accepted_risk`
- `confirmed` → `rotated`, `false_positive`, `accepted_risk`, `needs_review`
- `rotated`, `false_positive`, `accepted_risk` → `needs_review`
- repeating the current state is allowed only with new evidence

A note of at least five characters is required for `rotated`, `false_positive`,
and `accepted_risk`. Notes reject control characters and obvious credential
values. References must be absolute `http`/`https` URLs without embedded
credentials and are never fetched server-side. Writes require an admin,
security manager, or the project owner; project members can read. Each update
is revision-guarded, appends a timeline event, and writes a
`SECRET_RESPONSE_UPDATED` audit event without the note or URL contents.

### Scanners and analytics

```text
GET    /api/scanners/health
GET    /api/stats/public
GET    /api/analytics/overview
```

### AI (`/api/ai`)

```text
POST   /api/ai/chat
POST   /api/ai/chat/stream
GET    /api/ai/features
POST   /api/ai/investigate
```

### Triage (`/api/triage`)

```text
GET    /api/triage/{scan_id}
POST   /api/triage/{scan_id}
```

### ML (`/api/ml`)

```text
GET    /api/ml/status
POST   /api/ml/train
GET    /api/ml/anomalies
```

### Compliance (`/api/compliance`)

```text
GET    /api/compliance/frameworks
GET    /api/compliance/framework/{framework}/controls
GET    /api/compliance/risk-summary
GET    /api/compliance/trends
POST   /api/compliance/report
```

### Enterprise (`/api/enterprise`)

```text
GET    /api/enterprise/health
GET    /api/enterprise/audit-logs
GET    /api/enterprise/audit-logs/query
GET    /api/enterprise/audit-logs/export
GET    /api/enterprise/audit-logs/users
GET    /api/enterprise/audit-logs/user/{user_id}
GET    /api/enterprise/audit-logs/resource/{resource_type}/{resource_id}
GET    /api/enterprise/audit-logs/verify/{event_id}
POST   /api/enterprise/audit-logs/compliance-report
GET    /api/enterprise/compliance/frameworks
POST   /api/enterprise/compliance/assess
GET    /api/enterprise/compliance/assessments
POST   /api/enterprise/compliance/assessments
GET    /api/enterprise/compliance/assessments/{assessment_id}/export
GET    /api/enterprise/compliance/framework-summary
GET    /api/enterprise/compliance/project/{project_id}/assessments
GET    /api/enterprise/compliance/trend/{project_id}/{framework}
POST   /api/enterprise/compliance/report
GET    /api/enterprise/retention-policies
POST   /api/enterprise/retention/policies
PUT    /api/enterprise/retention/policies/{policy_id}
DELETE /api/enterprise/retention/policies/{policy_id}
POST   /api/enterprise/retention/policies/{policy_id}/execute
POST   /api/enterprise/retention/policies/execute-all
POST   /api/enterprise/retention/initialize-defaults
GET    /api/enterprise/retention/statistics
```

### Enterprise security (`/api/enterprise-security`)

```text
GET    /api/enterprise-security/sbom/formats
POST   /api/enterprise-security/sbom/generate
POST   /api/enterprise-security/sbom/generate/download
POST   /api/enterprise-security/scans/compare
GET    /api/enterprise-security/scans/{project_id}/branches/compare
GET    /api/enterprise-security/scans/{project_id}/compare-with-latest
GET    /api/enterprise-security/scans/{project_id}/remediation-progress
GET    /api/enterprise-security/scans/{project_id}/fix-velocity
GET    /api/enterprise-security/trends/comparison
GET    /api/enterprise-security/trends/dashboard
GET    /api/enterprise-security/trends/metrics
GET    /api/enterprise-security/trends/severity
GET    /api/enterprise-security/vulnerabilities/cve/{cve_id}
POST   /api/enterprise-security/vulnerabilities/enrich
POST   /api/enterprise-security/vulnerabilities/packages
```

### Security policies, rules, and drift (`/api/security`)

```text
GET    /api/security/baselines
POST   /api/security/baselines
POST   /api/security/drift-analysis
GET    /api/security/drift-history
POST   /api/security/full-security-analysis
GET    /api/security/policies
POST   /api/security/policies/evaluate
POST   /api/security/policies/update-from-git
GET    /api/security/policy-compliance-report
GET    /api/security/policy-violations
GET    /api/security/regression-alerts
GET    /api/security/rule-templates
GET    /api/security/rules
POST   /api/security/rules
GET    /api/security/rules/{rule_id}
POST   /api/security/rules/from-template
POST   /api/security/rules/upload
POST   /api/security/rules/validate
GET    /api/security/trends
```

### Advanced scanning (`/api/advanced-scanning`)

```text
GET    /api/advanced-scanning/config
POST   /api/advanced-scanning/scan/sast
POST   /api/advanced-scanning/scan/dast
POST   /api/advanced-scanning/scan/iac
POST   /api/advanced-scanning/scan/comprehensive
GET    /api/advanced-scanning/scan/{scan_id}/findings
GET    /api/advanced-scanning/scan/{scan_id}/summary
GET    /api/advanced-scanning/suppressions
POST   /api/advanced-scanning/suppressions
```

### Administration (`/api/admin`)

```text
GET    /api/admin/dashboard/stats
GET    /api/admin/activity/recent
GET    /api/admin/users/all
GET    /api/admin/users/{user_id}/activity
PUT    /api/admin/users/{user_id}/role
PUT    /api/admin/users/{user_id}/status
DELETE /api/admin/users/{user_id}
GET    /api/admin/projects/all
DELETE /api/admin/projects/{project_id}
GET    /api/admin/reports/all
GET    /api/admin/webhook/status
POST   /api/admin/webhook/rotate
```

---

## Examples

### Manual scan

```bash
curl -X POST http://localhost:8000/api/webhook/scan \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "repository_url": "https://github.com/example/repo.git",
    "branch": "main"
  }'
```

The response contains a `scan_id`. Poll:

```bash
curl http://localhost:8000/api/webhook/scan/$SCAN_ID/status \
  -H "Authorization: Bearer $TOKEN"
```

### Public stats

```bash
curl http://localhost:8000/api/stats/public
```

### Admin webhook status

```bash
curl http://localhost:8000/api/admin/webhook/status \
  -H "Authorization: Bearer $ADMIN_TOKEN"
```

---

## Changing the API

Route changes must update:

1. the route module under `backend/routes/`
2. the relevant tests
3. this route inventory or the generated OpenAPI reference
4. any frontend service method that calls the affected route
5. the user guide or webhook guide when behavior changes

Do not document endpoints that are not present in `app.openapi()` unless they
are intentionally excluded infrastructure routes such as `/metrics`.
