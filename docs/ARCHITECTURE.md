# Architecture & Design

## Overview

ONYX is a modular monolith: one FastAPI application with domain route packages,
service modules, a React SPA, MongoDB, and one or more AI providers. The primary
production deployment runs the frontend and backend as containers on Oracle
Cloud behind a Cloudflare Tunnel, with MongoDB Atlas as the managed database.
The EC2/Jenkins path is a dormant fallback. The root `docker-compose.yml` is the
local/self-hosted alternative and includes a MongoDB container.

The backend is asynchronous but is not fully stateless. Scan execution state
stays process-local. The WebSocket connection manager, scheduler, rate limiter,
and scan cancellation flags can use optional Redis-backed shared state
(`REDIS_URL`) for multiple workers; without Redis they remain process-local and
the deployment should run one worker.

---

## System Architecture

```text
                       Browser (React 18 + Vite)
                       SPA routes, Axios API client
                       WebSocket /ws?token=...
                                  |
                       Cloudflare edge (TLS)
                                  |
                       cloudflared (outbound tunnel)
                                  |
                       nginx (static SPA, internal HTTP)
                       /api /ws /health /docs /redoc
                                  |
                       FastAPI application
                       JWT/API-token auth, CORS, rate limits
                       OpenAPI at /docs, /redoc, /openapi.json
                       (disabled in Oracle production via ENABLE_DOCS=false)
                                  |
        +-----------------+-------+-------+------------------+
        |                 |               |                  |
   Scan engine       AI services      Reporting          Enterprise
   orchestrator      providers, RAG,  compliance,         audit, RBAC,
   14 scanner        agents, ML       SBOM, PDF           retention
   integrations           |               |                  |
        |                 |               |                  |
        +-----------------+-------+-------+------------------+
                                  |
                          MongoDB Atlas (production)
                          Beanie models (MongoDB 7+)

   Optional: Ollama, cloud AI APIs, Slack/Teams/SMTP, SCM APIs,
             Sentry, Prometheus
```

---

## Technology

| Layer | Technology |
|---|---|
| Frontend | React 18, Vite 6, Tailwind CSS, TanStack Query, React Router |
| Backend | FastAPI, Python 3.13, Pydantic v2, Beanie |
| Database | MongoDB Atlas (MongoDB 7+) |
| Authentication | JWT (PyJWT), bcrypt, TOTP, Google ID tokens |
| AI | Gemini, Groq, OpenRouter, OpenAI, Ollama |
| AI retrieval | SQLite corpus with sqlite-vec vectors and FTS5 |
| Real-time | Native FastAPI WebSocket |
| Monitoring | Sentry, Prometheus |
| Deployment | Oracle Cloud + Docker Compose + Cloudflare Tunnel (primary); Jenkins/EC2 (fallback) |

---

## Backend Structure

```text
backend/
├── app.py                  # App composition, lifespan, middleware, WebSocket
├── config.py               # Pydantic settings and provider selection
├── database.py             # MongoDB and Beanie initialization
├── main.py                 # Development Uvicorn runner
├── models/                 # Beanie documents and Pydantic schemas
│   ├── base.py             # Shared enums
│   ├── gate.py             # PR gate models and the GateRun document
│   ├── project.py
│   ├── report.py
│   ├── schedule.py
│   ├── secret_history.py
│   ├── triage.py
│   └── user.py
├── routes/
│   ├── auth/               # Login, sessions, 2FA, SSO, API tokens
│   ├── users/              # Profiles, admin user management, security views
│   ├── projects/           # Projects, templates, team membership
│   ├── reports/            # Reports, analytics, downloads, AI analysis
│   ├── webhook/            # Ingest, scan operations, processor
│   ├── admin/              # Dashboard, users, reports, webhook config
│   ├── security/           # Policies, rules, baselines, drift
│   ├── advanced_scanning/  # SAST/DAST/IaC/comprehensive workflows
│   ├── compliance/
│   ├── enterprise/         # Audit, compliance, retention
│   ├── enterprise_security/# SBOM, trends, comparisons, CVE enrichment
│   ├── ci_gate.py          # PR gate API endpoints
│   └── root modules        # AI, ML, schedules, integrations, triage, analytics, stats
├── services/
│   ├── ai/                 # Providers, gateway, RAG, agents, ML, enrichment
│   ├── scanning/           # Orchestrator, scanner implementations, findings
│   ├── gate/               # PR gate policy, diff, matching, scanners, SARIF, recovery
│   ├── compliance/
│   ├── notifications/
│   ├── infrastructure/     # Encryption and monitoring
│   ├── integrations/       # Jira URL guard, client, services
│   ├── scheduling/
│   ├── scm/
│   ├── auth/
│   ├── analytics/
│   ├── rules/
│   ├── security/
│   └── triage/
├── cli/                    # CLI clients (`gate`, `scan`, `fix`, `hooks`, `mcp`)
├── knowledge/              # RAG corpus and ingestion instructions
├── data/                   # SQLite knowledge DB and runtime artifacts
├── tests/                  # Pytest suite (1974 verified tests)
└── Dockerfile
```

The standalone `onyx_cli/` package owns the installable CLI, local scan
reporting, doctor diagnostics, hooks, MCP stdio server, and the canonical
scanner implementations; `services/scanning/scanners/` re-exports those
implementations for backend compatibility.

All application routers are mounted with the `/api` prefix in `app.py`; health,
WebSocket, OpenAPI, and metrics live outside that prefix.

---

## Frontend Structure

```text
frontend/src/
├── App.jsx                 # Error boundary, QueryClient, AuthProvider, Router
├── components/
│   ├── auth/
│   ├── admin/
│   ├── compliance/
│   ├── reports/
│   ├── schedules/
│   ├── security/
│   ├── triage/
│   ├── users/
│   └── ui/
├── layouts/
│   ├── MainLayout.jsx
│   ├── Sidebar.jsx
│   └── Header.jsx
├── pages/
├── services/api.js         # Axios client and domain API methods
├── styles/
└── hooks/
```

The development server connects directly to `http://127.0.0.1:8000/api`.
Production builds use `VITE_API_URL` or default to same-origin `/api`. The nginx
container proxies API, WebSocket, health, and documentation paths so the SPA
and API share an origin.

Frontend application routes include login and registration, dashboard,
projects and project detail, reports and finding detail, compliance, analytics,
scheduled scans, secret history, settings, user administration, audit logs,
retention policies, general admin, and ML administration. Authenticated unknown
routes render the 404 page; unauthenticated unknown routes redirect to the
landing page.

---

## Scan Flow

```text
Manual scan request or SCM webhook
  -> validate repository URL and authentication
  -> create ScanReport / WebhookEvent in MongoDB
  -> dispatch background scan work
  -> scanner orchestrator runs available scanners in parallel
  -> normalize findings and deduplicate
  -> persist findings and update progress
  -> post-scan AI enrichment and triage
  -> compliance and secret-history updates
  -> WebSocket and notification delivery
  -> report/trend/SBOM queries
```

Manual scan requests, schedules, and SCM webhooks all select repository scan
categories. The repository runner executes the supported SAST, secrets, and SCA
stages that were requested and records unsupported categories as skipped instead
of claiming them. The broader orchestrator (advanced comprehensive/SAST/DAST/IaC
routes) exposes the additional integrations below. Missing optional binaries
degrade the scan instead of crashing the application. Current integrations:

| Category | Integrations |
|---|---|
| SAST | Semgrep, Bandit, CodeQL, AI App Security |
| DAST | OWASP ZAP, Nuclei |
| Secrets | GitLeaks, Detect-Secrets, SOPS |
| SCA | Safety, Dependency Governance |
| IaC | Checkov |
| Infrastructure | Lynis |
| Container | Trivy |

The built-in AI App Security scanner (`ai-app`) needs no external binary. It
checks Python and JavaScript/TypeScript for prompt-injection paths, unsafe
model-output sinks, risky model loading, leaked provider keys, and sensitive
prompt logging. It also audits MCP manifests for shell execution, unpinned
packages, plaintext HTTP transports, inline secrets, auto-approval, and broad
filesystem roots. Normal project scans and the orchestrator's SAST set include
it; the CI gate keeps its fixed four-scanner profile.

### Secret history and response

Secret detections and human responses are separate documents:

- `SecretRecord` is the per-project detection identity (hashed fingerprint,
  type, rule, file, line, severity, appearance count, automatic status).
  Completed repository scans that run the secrets stage upsert it; a scan whose
  secrets stage fails leaves detection state unchanged. The manual
  detection-status endpoint was removed.
- `SecretResponse` holds the accountable decision: response state, latest
  evidence note/reference/owner, revision, and an embedded timeline capped at
  100 events. Re-detection appends a system event but never changes the response
  state.
- `SecretTrendPoint` stores per-project daily totals. Legacy points without a
  `project_id` are excluded, so trend history restarts at the first scan after
  the project-scoping release.

Every read and write is project-scoped. Project members can read; admins,
security managers with access, and the project owner can change the response.
Missing or inaccessible projects and records return `404`. Legacy records are
claimed only when their scan ids resolve unambiguously to the requested
project.

Response guidance is a curated static playbook per provider with revoke-first
steps and official documentation links. ONYX never validates, rotates, or
revokes the credential. Notes are normalized and reject control characters and
obvious credential values; reference URLs must be `http`/`https` without
embedded credentials and are never fetched server-side. Updates are
revision-guarded, append a timeline event, and write a
`SECRET_RESPONSE_UPDATED` audit event without the note or URL contents.

---

## PR Security Gate

`POST /api/ci/gate`, `GET /api/ci/gate/{gate_id}`, and
`GET /api/ci/gate/{gate_id}/sarif` implement a separate, asynchronous gate for
GitHub pull requests. The gate:

- clones the exact requested base and head commits into separate working trees
- hashes both trees to compute the changed-file set server-side
- builds a disposable mirror of the changed paths and scans only those files
  with a fixed `gate-v1` profile: Semgrep, Bandit, GitLeaks
  (`--no-git`), and detect-secrets, with inline suppressions disabled and
  repository scanner config files (`.bandit`, `.checkov.yaml`/`.yml`, `.gitleaks.toml`,
  `.gitleaksignore`, `.semgrepignore`, `.trivyignore`, `.trivyignore.yaml`, `trivy.yaml`, `trivy-secret.yaml`,
  including nested files) quarantined for the duration of the scan; `.sops.yaml`/`.sops.yml`
  remain available to the SOPS scanner
- applies only suppression rules that exist identically in both
  `.security-suppressions.yaml` files, so a pull request cannot suppress its own
  findings
- uses strict scanner result checks; a scanner that fails is recorded and
  omitted from `scanners_used`
- transports private-repository tokens through scoped environment-based git
  config over HTTPS, never in the clone URL or argv, and disables redirects
- compares findings by `(rule_id, normalized path)` counts, so a line shift is
  not a new finding but a second instance is
- fails only when new findings match the policy's `fail_on_new` severities
  (critical and high by default), and fails closed by default on scanner or
  clone errors
- persists a `GateRun` in MongoDB with a unique idempotency key

The gate does not create a `ScanReport`, run AI enrichment, send notifications,
or update project statistics. It is intentionally independent of the existing
webhook/scheduled scan path. The stdlib-only `backend/cli/onyx.py gate` client
polls the API, prints findings and GitHub annotations, writes a step summary
when `GITHUB_STEP_SUMMARY` is set, optionally downloads a SARIF document with
`--sarif`, and maps the terminal status to exit codes 0, 1, and 2. The same CLI
exposes `scan`, `fix` (one-finding validated fix proposals with explicit apply
and re-scan verification), `hooks` (managed pre-commit and pre-push hooks plus
composable hook runners), `mcp` (stdio Model Context Protocol server), and
`doctor` for developer workflows.

The installable CLI lives in `backend/onyx_cli/`. Canonical scanner
implementations for all 14 integrations are in
`onyx_cli/scanning/scanners/`; the server modules under
`services/scanning/scanners/` are compatibility shims except for
`RealSecurityScanner`, which remains the project/webhook scan path. Local
`onyx scan` defaults to `--mode repository` (static analysis only) with the
`gate` profile (Bandit, detect-secrets, Semgrep, GitLeaks). `--profile full`
adds the other local scanners. `--mode live` requires no repository and runs
only Nuclei and OWASP ZAP against `--target-url`; `--mode full_assessment`
combines the repository with the authorized deployment and optional
`--host-audit` Lynis checks. Live and full-assessment DAST runs require
`--authorize-target`. External tool paths are resolved explicitly and missing
tools produce skipped entries with reasons rather than empty results. Tools resolve in order: bundled executables, managed cache, then
absolute PATH entries. Before scanning, missing tools for eligible selected
scanners are provisioned into a per-user cache (`ONYX_SCANNER_CACHE`, default
`~/.onyx/scanners/<platform-arch>`) from pinned upstream versions; release
assets are SHA-256 verified before use. Python tools run in isolated uv-managed
Python 3.13 virtual environments, and `onyx scanners list|install` exposes cache
status and pre-installation.
`--no-install` or `ONYX_DISABLE_TOOL_INSTALL=1` disables downloads; provisioning
failures degrade to skipped scanners with reasons. Reports expose `profile` and
per-scanner `skip_reasons` in text and JSON, and `onyx doctor` summarizes gate
and full-profile coverage.

The scan orchestrator also accepts normalized `enabled_scanners` and
`disabled_scanners` configuration, with disabled taking precedence, and records
skip reasons for disabled, not-enabled, unavailable, and missing-DAST-target
scanners in both `run_scan` and `scan_repository` results.

`onyx fix` reuses the hosted fix-agent rather than a second code-generation
path. It selects a finding from a fresh local scan, runs the bounded agent
against the scan root, and rejects a proposal for any other file. `--apply`
writes the complete file through a same-directory temporary file and atomic
replace, then re-scans the patched file with the gate profile. Verification
fails closed when the original scanner did not run or errored, and any failure
restores the original bytes. The CLI also refuses symlinks, traversal paths,
non-UTF-8 files, files over 1 MB, and races where the file changed after the
proposal was prepared. The `onyx_local_fix` MCP tool exposes the same flow.

`GET /api/ci/gate/{gate_id}/sarif` builds a SARIF 2.1.0 document from a terminal
run. Each unique `rule_id` becomes a rule; critical/high findings map to
`error`, medium to `warning`, and low/info to `note`. Locations use normalized
relative paths, a non-positive line becomes line 1, and each result carries a
deterministic SHA-256 `onyxFinding/v1` fingerprint so repeated runs track the
same finding. Unsafe paths and scanner errors are not emitted as fabricated
locations; scanner errors become invocation notifications.

### GitHub App path

`POST /api/github/webhook` adds a server-authoritative path when
`GITHUB_APP_ENABLED=true`:

1. GitHub signs a `pull_request` delivery with the App webhook secret. The
   route verifies HMAC-SHA256 over the raw body, deduplicates the delivery,
   validates every field, and resolves the enabled `GitHubGateConfig` from
   `(installation_id, repository_full_name)`.
2. ONYX persists a `GateRun` with `trigger="github_app"`, the server-held
   policy, and a snapshot of the base SHA, installation, PR number, head SHA,
   and event time, then returns `202`. The webhook does not call GitHub.
3. A background task claims the run (`QUEUED -> RUNNING` with an
   `execution_token`), creates or reopens the check run keyed by
   `external_id=gate_id`, and scans the PR.
4. The check is completed from the terminal run through a short-lived publish
   claim. Publishing resolves a missing check ID by `external_id`, completes
   duplicate checks with the same ID, and never adopts a same-name check owned
   by another App.
5. A newer event for the same `(base repository, head SHA, check name)` is
   applied in place: immediately when queued or terminal, or as a pending
   evaluation after the running scan. Execution and publish tokens stop a
   superseded task from saving or publishing. After two re-evaluations the run
   fails closed.

GitHub App runs clone the base repository and fetch
`refs/pull/{number}/head`, then verify the fetched commit against the webhook
head SHA. They never clone an arbitrary fork URL. Installation tokens are held
in memory, used only over HTTPS, and never persisted.

The API/CLI path remains available and independent; idempotency v2 and the
`force` permission requirement apply to it. Idempotency v2 includes the
trigger, so an API run cannot satisfy a GitHub required check. The GitHub App
path does not create `ScanReport` rows or run AI enrichment.

A recovery loop starts with the application and runs every
`GATE_RECOVERY_INTERVAL_SECONDS`. It marks queued/running runs older than
`GATE_STALE_RUN_SECONDS` as `error`, clears execution and publish claims, and
completes the GitHub check as failed. It also republishes terminal GitHub runs
whose check is unpublished and applies pending evaluations that arrived during
a run, bounded at two re-evaluations, failing closed at the bound. Every update
is conditional and republishing is serialized per attempt, so recovery is safe
with multiple workers. When `GITHUB_APP_ENABLED=false`, only local run state is
reconciled.

See [CI_GATE.md](CI_GATE.md) for setup and usage.

---

## AI Architecture

`AI_PROVIDER=auto` walks `AI_PROVIDER_CHAIN` in order. The default is
`gemini,groq,openrouter,ollama`; providers without usable credentials are
skipped. OpenAI remains available as an explicit/legacy provider.

AI capabilities are split into:

- provider adapters and a failover gateway
- prompt-injection screening
- RAG retrieval over a local CWE/knowledge corpus
- vulnerability explanation, remediation, and chat with citations
- investigation and triage agents
- auto-fix generation behind explicit approval gates
- optional IsolationForest anomaly detection

Model output is untrusted. Structured outputs are validated before use, and
auto-fix actions require approval before code changes or SCM submissions.

---

## Data and Persistence

MongoDB stores users, sessions, projects, reports, findings, schedules, audit
records, webhook events, compliance data, gate runs (`gate_runs`), secret
detections, responses, and trend points (`secret_history`, `secret_responses`,
`secret_trends`), per-user Jira connections with encrypted tokens
(`jira_connections`), Jira issue links (`jira_issue_links`), and settings.
Beanie provides schema models and indexes.

The knowledge corpus is stored in `backend/data/knowledge.db` (SQLite with
vectors and FTS5). ML anomaly state and model artifacts also live under
`backend/data/` (`ML_ANOMALY_DB_PATH` and `ML_MODELS_PATH`).

The Oracle Compose stack persists `/app/data` in the
`onyx-oracle_backend_data` volume. MongoDB is Atlas and is not containerized.
The root `docker-compose.yml` remains the local/self-hosted alternative and
includes a MongoDB container.

Redis is optional. When `REDIS_URL` is set, it backs shared rate-limit
counters, scheduler leases, and WebSocket pub/sub fan-out; unset keeps the
original in-process behavior. There is no S3/object-storage integration in the
current codebase.

---

## Authentication and Authorization

- JWT access and refresh tokens; refresh rotates the session response.
- API tokens are SHA-256 hashed at rest. Expiration, active-user status,
  per-path/method scopes, and exact/CIDR IP allowlists are enforced. Tokens are
  restricted to data-plane endpoints; management and authentication routes
  accept JWT sessions only. The PR gate adds `read:gate` and `write:gate` scopes
  for `/api/ci`.
- Roles: Admin, Security Manager, Developer, Viewer.
- Route dependencies enforce authentication; administrative routes require
  admin access; project/report access checks ownership or team membership.
- TOTP 2FA, Google SSO, lockout, session listing, and session revocation are
  implemented.
- WebSocket connections require a token.

---

## Jira Integration

The Jira path is deliberately narrow and user-driven:

```text
Settings (React) or finding card
  -> authenticated /api/integrations/jira route (JWT, current user)
  -> JiraConnectionService (per-user document)
  -> JiraClient (HTTPS only, public-host guard, redirects disabled)
  -> Jira REST API v2 /myself or /issue
  -> JiraIssueLink (unique per user + scan + finding)
```

- `JiraConnection` stores `user_id`, site URL, email, Fernet-encrypted API
  token, optional project/issue defaults, and verification metadata. The token
  is never serialized in a response or written to logs.
- `normalize_jira_site` and `ensure_public_jira_host` reject non-HTTPS schemes,
  embedded credentials, query/fragment tricks, unsafe path segments, internal
  names, and any DNS resolution that includes a non-global address. DNS is
  checked immediately before each request, and the httpx client does not follow
  redirects.
- `JiraIssueService` resolves findings from both `findings` and nested
  `scan_results[*].findings`. It builds a capped plain-text description with
  severity, scanner, rule, location, identifiers, repository metadata,
  remediation, and references.
- Issue creation first resolves the report through
  `get_accessible_scan_report`, so ownership or project membership is required.
  A user can only read or write their own connection and links.
- A unique index on `(user_id, provider, scan_id, finding_id)` makes retries
  idempotent. The route returns the existing key with `created: false` rather
  than creating a second issue.
- Connection saves, disconnects, and issue creations emit audit events.

No scanner, triage, SOAR, or auto-fix path calls Jira. A ticket exists only
because a signed-in user explicitly requested one.

---

## Security Boundaries

- In the Oracle deployment, cloudflared is the only public ingress and no host
  ports are published. Cloudflare terminates TLS, and nginx proxies to the
  internal backend. The root Compose alternative listens on HTTP only; terminate
  TLS with an upstream proxy or an additional nginx server block.
- Atlas access is restricted by a network allowlist; Ollama stays on a private
  network and is never published.
- Webhook ingestion authenticates with a shared secret or HMAC and fails closed
  when `WEBHOOK_SECRET` is absent.
- Sensitive fields are encrypted with Fernet; `SECRET_KEY` signs JWTs and
  derives that encryption key, so rotation requires a data migration.
- User-supplied Jira sites must be public HTTPS endpoints. Outbound requests
  reject private, loopback, link-local, and reserved resolutions, do not follow
  redirects, and never include the token in logs or error messages. Jira access
  is scoped to the connection owner and to reports the user can already access.
- URLs are redacted before storage/exposure, but operators should rotate any
  credential that may have been stored by older versions.
- Audit hashes provide tamper evidence, not tamper-proof storage.

See [SECURITY.md](../SECURITY.md) for the deployment checklist and limitations.

---

## Scalability and Operational Constraints

- Async I/O supports concurrent scans and API requests. Scan execution remains
  process-local. Rate limits, scheduled-scan leases, cancellation flags, and
  WebSocket delivery become shared when `REDIS_URL` is configured.
- The default deployment runs one backend worker. With `REDIS_URL`, workers
  share rate-limit counters, scheduled-scan leases, cancellation flags, and
  notifications over Redis pub/sub. Scan execution and queuing remain
  process-local. Each worker reconciles its APScheduler jobs with MongoDB every
  `SCHEDULE_SYNC_INTERVAL_SECONDS` (default 60), so schedule CRUD converges
  without a restart.
- MongoDB indexes support common report, project, and user queries.
- Scans are resource-intensive. Container and host memory should be sized for
  the selected scanners and AI model.
- External scanners and AI providers are optional at runtime: the backend
  image bundles all 14 scanners at pinned versions, while deployment flags and
  safe opt-ins (target allowlist for DAST, host-audit opt-in for Lynis) control
  exposure. Degraded mode must remain usable when a provider or scanner is
  unavailable.
- The Oracle scripts record the last successful commit. Rollback rebuilds code
  and images but does not restore Atlas data or the backend volume. Jenkins
  does the same on EC2. Keep database and volume backups before upgrades.

---

## Deployment View

The primary production path is Oracle Cloud Always Free: the `deploy/oracle/`
Compose stack (frontend nginx, backend, cloudflared, optional Ollama) with
MongoDB Atlas. Cloudflare Tunnel provides public HTTPS without opening inbound
ports. The EC2/Jenkins systemd/nginx path in `deploy/` is the dormant fallback.
The root `docker-compose.yml` is the local/self-hosted alternative with a
MongoDB container.

See [DEPLOYMENT.md](DEPLOYMENT.md) for both paths.
