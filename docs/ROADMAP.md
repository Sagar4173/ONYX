# ONYX Development Roadmap

- **Updated:** 2026-12-13
- **Baseline:** `master` with 1746 backend and 460 frontend tests passing; 186
  OpenAPI paths / 214 operations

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
- Developer workflow: local gate-profile scan with changed-file scoping, a
  managed pre-push hook, and stdio MCP tools for local scans, reports, and gate
  runs
- Fix-first developer workflow: one-finding `onyx fix` proposals from the
  bounded fix-agent, explicit `--apply`, atomic writes with restore, re-scan
  verification, and the `onyx_local_fix` MCP tool
- Deterministic AI App Security scanner for OWASP LLM code paths and MCP
  manifests, included in project and orchestrator SAST scans
- Per-user Jira integration: encrypted tokens, SSRF-safe HTTPS/public-host
  validation with validated-IP pinning, connection testing, and atomic
  idempotent finding-to-issue links created only on explicit user action

---

## Now

| Work | Priority | Why |
|---|---|---|
| Verify the Oracle primary stack | Critical | Live deployment is healthy at `6cd5305`; backup, restore, rollback, and live GitHub App checks remain unverified |
| Rehearse Oracle backup, restore, and rollback | Critical | Destructive recovery paths need a live host and Atlas drill |
| Live Atlas and SCM integration tests | High | Unit tests do not prove persistence or provider behavior |
| Keep the EC2/Jenkins fallback deployable | Medium | Only one deployment may use Atlas; exercise its rollback when the fallback is used |
| Rotate legacy SCM credentials | High | Older records may contain credentials even though new URLs reject them |
| Verify the GitHub App gate live | High | Unit tests mock GitHub; register a test App and exercise check, fork, and branch-protection flows with `docs/PRODUCTION_VERIFICATION.md` |

---

## Next

| Work | Notes |
|---|---|
| Off-instance encrypted backups | The host volume is the only local copy; copy archives off Oracle and test retention |
| Optional scanner installation | Document host packages or build scanner images |

---

## Later

| Work | Notes |
|---|---|
| SAML/OIDC beyond Google | Enterprise identity-provider support |
| Organization/multi-tenant isolation | Requires data-model and authorization work |
| Plugin API for scanners | Stable extension contract and sandboxing |
| Horizontal scan workers | Scan queue and distributed execution; shared cancellation flags and WebSocket fan-out already exist |
| Custom dashboards | User-configurable reporting widgets |
| IDE extension | Reuse API and auth model |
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
| Hosted instance not independently verified | High | Verify DNS, TLS, services, and callbacks |
| GitHub App gate not live-verified | High | Register a test App, webhook endpoint, and repository; verify check runs and branch protection |
| Same-head gate re-evaluation window | Low | The prior check can remain visible briefly before the background task reopens it |
