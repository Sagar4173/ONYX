# ONYX Development Roadmap

- **Updated:** 2026-12-15
- **Last verified release:** `7aed5b2`, deployed to `master` and `production`;
  1974 backend tests passing, 9 skipped locally on Windows; 482 frontend tests;
  187 OpenAPI paths / 215 operations; CI green and `/health` verified healthy
  at `7aed5b2`.

This roadmap describes work that is not yet complete. Implemented capabilities
are recorded in [PROJECT_STATUS.md](PROJECT_STATUS.md).

---

## Guiding Priorities

1. Correctness and security before new surface area.
2. Verified deployments before additional enterprise features.
3. Measured AI behavior before expanding autonomous actions.
4. Operational simplicity before horizontal-scale architecture.

---

## Completed

- Multi-scanner orchestration with 14 integrations
- Manual, scheduled, and webhook-triggered scans
- JWT, refresh sessions, API tokens, TOTP 2FA, Google SSO, RBAC
- AI provider failover, RAG chat, triage, investigation, and approval-gated fix
- Reports, PDF, SBOM, secret history, analytics, and compliance mappings
- Audit logging, retention, admin tooling, notifications, and monitoring
- Docker images plus local/self-hosted Compose deployment
- Compose hardening: private MongoDB/Ollama, same-origin nginx proxy, healthcheck
- GitHub Actions CI, including Oracle script/Compose/nginx validation
- Oracle Cloud primary deployment assets: Compose stack, Cloudflare Tunnel,
  preflight, deploy with automatic rollback, manual rollback, smoke test,
  streaming backup/restore, and first-admin bootstrap
- Atlas-only production database with allowlist and TLS checks
- Durable ML state under the backend data volume, with backup and staged restore
- Jenkins/EC2 pipeline retained as the dormant fallback
- Jenkins backend/frontend test stages and fail-closed health checks
- Jenkins last-successful-commit tracking and marker-gated rollback script
- Reusable EC2 host assets: systemd/nginx templates, production env examples,
  AL2023 package install, bootstrap, preflight, smoke test, and TLS scripts
- Public E2E smoke tests and authenticated registration/login/sidebar flows
- Authenticated E2E coverage for scans, WebSocket scan updates, and signed
  webhooks
- Isolated E2E database with a seeded account and deterministic mock scanners
- Optional Redis shared state for rate limits, scheduled-scan leases, shared
  scan cancellation, and WebSocket fan-out across backend workers
- Cross-worker scheduled-scan reconciliation, so schedule edits converge without
  a worker restart
- Grouped weekly Dependabot update PRs for pip, npm, and GitHub Actions;
  major-version upgrades stay manual
- Compose runtime smoke test in GitHub Actions
- Security regression fixes for credential-bearing repository URLs
- PR security gate v1: exact base/head comparison, changed-file scoping,
  suppression trust, scanner hardening, API/CLI, and ten security remediations
- Gate changed-files-only execution: scanners run against a disposable mirror
  of changed paths while base/head comparison remains exact
- GitHub App gate: signed webhook, server-resolved metadata, check runs,
  in-place re-evaluation, execution/publish claims, and fork-safe PR refs
- Gate SARIF 2.1.0 export, CLI `--sarif`, stale-run reconciliation,
  unpublished-check republishing, and bounded pending re-evaluation
- Developer workflow: installable npm/pipx CLI with default gate-profile
  scanning, a full 14-scanner local profile with normalized scanner selection,
  explicit DAST/host-audit opt-ins, per-scanner skip reasons, doctor coverage
  reporting, changed-file scoping, a managed pre-push hook, and stdio MCP tools
  for local scans, reports, and gate runs
- Fix-first developer workflow: one-finding `onyx fix` proposals from the
  bounded fix-agent, explicit `--apply`, atomic writes with restore, re-scan
  verification, optional detected or explicit repository test verification with
  a bounded timeout and credential-stripped environment, and the
  `onyx_local_fix` MCP tool
- Fix-first v2: deterministic severity-ordered `onyx fix --all` batches
  (default 5, hard cap 10) with per-finding verification, per-file restore, and
  full-batch rollback when the post-fix test run fails; approval-gated Python
  dependency-upgrade PRs that pick the lowest OSV fixed version for a pinned
  `requirements.txt` package and pass a one-line, no-model dependency gate
- Deterministic AI App Security scanner for OWASP LLM code paths and MCP
  manifests, included in project and orchestrator SAST scans
- Per-user Jira integration: encrypted tokens, SSRF-safe HTTPS/public-host
  validation with validated-IP pinning, connection testing, and atomic
  idempotent finding-to-issue links created only on explicit user action
- Project-isolated secret response workflow: automatic detection state separate
  from human decision state, curated revoke-first rotation guidance, bounded
  evidence, per-record timelines, revision-guarded writes, and audit events
- Security remediation: junction/symlink-confined rule testing, root-safe scan
  cleanup, type-only MongoDB error logging, and linear credential scrubbing;
  CodeQL reports zero open alerts
- Project scan configuration no longer exposes an unenforced fail-on-critical
  toggle; the fixed gate policy remains the only pass/fail control
- Verified live Oracle deployment at `7aed5b2`: healthy API, Atlas connected,
  four scanner binaries active, and shared state disabled

---

## Now

| Work | Priority | Why |
|---|---|---|
| Verify the Oracle primary stack | Critical | Live `/health` is healthy at `7aed5b2`; backup, restore, rollback, and live GitHub App checks remain unverified |
| Rehearse Oracle backup, restore, and rollback | Critical | Destructive recovery paths need a live host and Atlas drill |
| Copy encrypted backups off-instance | High | The Oracle volume is the only local copy; retention and scratch restore are unverified |
| Verify the GitHub App gate live | High | Unit tests mock GitHub; register a test App and exercise check, fork, and branch-protection flows |
| Live Atlas and SCM integration tests | High | Unit tests do not prove persistence or provider behavior |
| Rotate legacy SCM credentials | High | Older records may contain credentials even though new URLs reject them |
| Scanner coverage in the deployed image | High | Live health reports four active scanner binaries; install the intended set or document the minimal image |
| Keep the EC2/Jenkins fallback deployable | Medium | Only one deployment may use Atlas; exercise its rollback when the fallback is used |

### Acceptance criteria for the current priorities

- **GitHub App gate:** a test repository with branch protection shows
  `ONYX Security Gate`; a new critical/high finding fails the check; a clean PR
  passes; a fork PR is handled safely; re-evaluation and stale-run recovery
  work.
- **Oracle recovery:** backup, restore, deploy auto-rollback, and manual rollback
  are exercised on the host; `/health` and login are verified after each step.
- **Off-instance backup:** an archive is copied outside Oracle, its checksum is
  verified, and a restore into a scratch environment succeeds.
- **Live integrations:** Atlas persistence and at least one SCM provider are
  verified with real credentials, not mocks.
- **Scanner coverage:** the deployed image reports the intended scanner set, or
  the minimal image and its coverage limits are documented in the UI and docs.

---

## Next

No additional feature work is queued beyond the Now priorities.

---

## Later

| Work | Notes |
|---|---|
| SAML/OIDC beyond Google | Enterprise identity-provider support |
| Organization/multi-tenant isolation | Requires data-model and authorization work |
| Plugin API for scanners | Stable extension contract and sandboxing |
| Horizontal scan workers | Scan queue and distributed execution; shared cancellation flags and WebSocket fan-out already exist |
| Custom dashboards | User-configurable reporting widgets |
| IDE extension | Reuse the CLI/MCP contract and auth model |
| Remote MCP transport | Stdio is implemented; add an authenticated remote transport for hosted use |
| Runtime guardrails for agentic AI | Policy and tool-use checks beyond static AI App Security scanning |
| Vulnerability forecasting | Only with a measurable evaluation plan |

---

## Non-Goals for Now

- Claiming compliance certification from mapping features
- Running autonomous code changes without human approval
- Running more than one backend worker without `REDIS_URL` shared state
- Marketing comparisons based on competitor pricing that changes frequently
- Adding object storage or a scan queue without a concrete requirement and tests

---

## Known Issues

| Issue | Priority | Notes |
|---|---|---|
| Large repository timeouts | Medium | Streaming scan and resource limits needed |
| Slow PDF generation for large reports | Low | Profile before changing architecture |
| Partial cross-scanner deduplication | Low | Improve normalization rules |
| Container has no optional scanner binaries | Medium | Document or build a scanner-enabled image |
| ML state backup/restore drills | Low | State is in the backend data volume; verify restores |
| Hosted instance verification | High | Read-only DNS, TLS, health, and DB checks pass at `7aed5b2`; App callbacks and recovery remain unverified |
| GitHub App gate not live-verified | High | Register a test App, webhook endpoint, and repository; verify check runs and branch protection |
| Same-head gate re-evaluation window | Low | The prior check can remain visible briefly before the background task reopens it |
