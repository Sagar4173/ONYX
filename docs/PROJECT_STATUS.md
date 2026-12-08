# ONYX Project Status

- **Last verified:** 2026-12-08
- **Branch:** `master`
- **Status:** Active development; deployed environments exist but are not verified by
  this document.

---

## Verified Metrics

| Metric | Current value |
|---|---|
| Backend tests | 1037 passing (3 real-Redis tests skip locally without `REDIS_TEST_URL`; CI runs them against a real Redis) |
| Frontend tests | 424 passing |
| OpenAPI paths | 174 |
| OpenAPI operations | 197 |
| Scanner integrations | 13 |
| Deployment pipeline | Oracle Cloud Docker Compose with Cloudflare Tunnel and Atlas (primary); Jenkins on EC2 with systemd/nginx as a dormant fallback |

Metrics describe the repository at the verified commit, not a promise about any
externally hosted instance.

---

## Implemented

### Identity and access

- JWT access/refresh authentication and session revocation
- Registration, email verification, password reset
- bcrypt password hashing and failed-login lockout
- TOTP 2FA setup, enable, disable, and status
- Google SSO with optional domain allowlist
- Role-based access: Admin, Security Manager, Developer, Viewer
- Hashed API tokens with expiration, per-path read/write scopes, and exact/CIDR
  IP allowlists enforced at the route layer; management and auth routes remain
  JWT-only

### Projects and scanning

- Project CRUD, templates, categories, team membership, and analytics
- Manual scans, scheduled scans, and SCM-triggered scans
- Parallel scanner execution with graceful degradation
- 13 integrations: Semgrep, Bandit, Safety, GitLeaks, Detect-Secrets, SOPS,
  Dependency Governance, Trivy, ZAP, Nuclei, CodeQL, Checkov, Lynis
- Deduplication, suppressions, scan history, and progress updates
- GitHub, GitLab, and Bitbucket webhook payload handling
- Repository URL credential rejection and redaction

### AI and triage

- Provider failover: Gemini, Groq, OpenRouter, Ollama; OpenAI legacy support
- Vulnerability explanation, risk assessment, and remediation guidance
- RAG chat with citations over the local knowledge corpus
- Prompt-injection screening
- Investigation and triage workflows
- Approval-gated auto-fix generation and PR/MR creation
- Optional IsolationForest anomaly detection (disabled by default)

### Reporting and compliance

- Multi-section scan reports and PDF download
- Severity, trend, branch comparison, and remediation analytics
- SBOM generation in SPDX and CycloneDX
- Secret history, status updates, summaries, and trends
- Compliance frameworks, controls, risk summaries, trends, assessments, and
  reports, including custom identifiers

### Enterprise operations

- Admin dashboard, user/project/report administration
- Audit logging, query, export, and event-hash verification
- Retention policies and execution statistics
- Notification integrations for Slack, Teams, email, and WebSocket
- Sentry and Prometheus integration
- Fernet field encryption and URL/log scrubbing

### Delivery

- Backend and frontend Docker images
- Docker Compose for Oracle Cloud with a same-origin nginx proxy, no local
  MongoDB container, and no published host ports
- Cloudflare Tunnel connector so the only ingress is outbound from the host
- MongoDB Atlas as the sole database for both Oracle (primary) and EC2
  (fallback); the two deployments must not run against Atlas concurrently
- GitHub Actions CI for backend, frontend, public and authenticated E2E, image
  builds, Compose runtime smoke, and Oracle script/Compose/nginx validation
- Oracle operator scripts for install, preflight, deploy with automatic
  rollback, manual rollback, smoke tests, streaming backup/restore, and
  first-admin bootstrap
- Jenkins deployment pipeline with first-run bootstrap, frontend publishing,
  last-successful-commit tracking, and a marker-gated rollback script (retained
  as the AWS fallback)
- Reusable `deploy/` assets for systemd, nginx, production env examples,
  preflight/smoke checks, and TLS
- 1037 backend and 424 frontend tests, plus public and authenticated E2E flows
  covering registration, login, sidebar navigation, scans, WebSocket scan
  updates, and signed webhooks
- Optional Redis shared state for rate limits, scheduled-scan leases, and
  WebSocket fan-out across backend workers

---

## Current Limitations

- The Oracle primary deployment has not been run from this workspace, and no
  live Oracle host or Atlas cluster was available for verification. DNS and TLS
  are configured only after the tunnel is running.
- Oracle assets are shell-checked and CI-validated, but image builds, ARM64
  runtime behavior, Cloudflare Tunnel connectivity, and Atlas access have not
  been exercised. Docker was unavailable in the audit environment.
- Oracle backup, restore, and rollback scripts are implemented but have not
  been rehearsed against a live host and Atlas cluster. Atlas M0 has no managed
  backups, so `backup.sh` output is the only portable copy.
- The EC2/Jenkins path is retained as a dormant fallback. Its rollback has not
  been exercised on the EC2 host. It restores code, services, and frontend
  assets; MongoDB Atlas data still requires a separate backup.
- Authenticated E2E runs only against a dedicated `_e2e` database with
  deterministic mock scanners; it does not exercise external repository clones
  or the production scanner binaries.
- Optional Redis state coordinates rate limits, scheduled-scan leases, and
  WebSocket fan-out across backend workers. Scan execution and cancellation
  state remain process-local, so horizontal scan workers still need a queue and
  shared cancellation. Schedule CRUD updates only the worker that served the
  request; restart peers after edits until scheduler sync exists.
- Optional scanner binaries must be installed on the host or added to the
  backend image.
- Compose starts Ollama only with the `local-ai` profile; pull a model before
  relying on local inference.
- ML databases/models live under the backend data volume on both deployments;
  backup retention and restore drills remain operational responsibilities.
- There is no S3/object-storage integration.
- Clone/push URLs created by older versions may still contain credentials;
  rotate affected tokens. New URLs reject embedded credentials.
- Compliance features produce mappings and reports; they do not certify an
  organization.
- No formal penetration test or live SCM/Mongo integration test is included in
  this repository.

---

## Technology

| Layer | Technology |
|---|---|
| Frontend | React 18, Vite 5, Tailwind CSS 3, TanStack Query 5 |
| Backend | FastAPI, Python 3.13, Pydantic v2 |
| Database | MongoDB Atlas (MongoDB 7+), Beanie |
| Authentication | PyJWT, bcrypt, TOTP, Google Identity Services |
| AI | Gemini, Groq, OpenRouter, OpenAI, Ollama |
| Retrieval | SQLite FTS5 and sqlite-vec |
| Real-time | FastAPI WebSocket with optional Redis pub/sub fan-out |
| Shared state | Optional Redis 7 (rate limits, scheduler leases, WebSocket fan-out) |
| Monitoring | Sentry, Prometheus |
| Primary deployment target | Oracle Cloud, Docker Compose, Cloudflare Tunnel, MongoDB Atlas, optional Ollama profile |
| Fallback deployment | Jenkins on AWS EC2 with systemd/nginx, same Atlas cluster (not concurrent) |
| CI | GitHub Actions |

---

## Compatibility Notes

- Python 3.13 is the supported backend runtime.
- Node.js 22 is the supported frontend build runtime.
- MongoDB 7+ is required; the backend will not start without `MONGODB_URI`.
- FastAPI is pinned below 0.140 because direct route introspection relies on the
  older included-router structure. Use `app.openapi()["paths"]` for inventories.
- The frontend development server uses a hardcoded local backend URL; production
  values are build-time Vite variables.

---

## Next Work

Priority items, in practical order:

1. Deploy on Oracle using `deploy/oracle/README.md`; verify the tunnel, DNS/TLS,
   Atlas connectivity and allowlisting, scanner binaries, first-admin bootstrap,
   and both internal and public smoke checks.
2. Exercise Oracle backup, restore, deploy auto-rollback, and manual rollback on
   the host, including a failed-health deploy and a restore drill.
3. Keep the AWS EC2/Jenkins fallback deployable and exercise its rollback when
   that path is next used.
4. Add live integration tests for MongoDB Atlas and at least one SCM provider.
5. Rotate any credentials that may remain in historical repository URLs.

---

## Documentation

- [Installation](INSTALLATION.md)
- [API Reference](API.md)
- [Architecture](ARCHITECTURE.md)
- [Deployment](DEPLOYMENT.md)
- [User Guide](USER_GUIDE.md)
- [Security Policy](../SECURITY.md)
- [Contributing](CONTRIBUTING.md)
