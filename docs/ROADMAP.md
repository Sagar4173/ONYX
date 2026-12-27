# ONYX Development Roadmap

- **Updated:** 2026-12-27
- **Last verified release:** `66eff5e` (full-scan verification); deployed to
  `master` and `production`, with CI run `52068986953` passing all 12 jobs and
  CodeQL/Push run `52068986320` succeeding. The latest deployed commit is
  `f540744` (`Remove redundant data copies and generated artifacts`): CI run
  `52080817509` passed all 12 jobs including `Promote Production`, live
  `/health` reports healthy at `f540744` with Atlas connected and the canonical
  14-scanner inventory (14 active, all 14 available, 0 disabled), hardened
  security headers, and host smoke test 0 failures/0 warnings; backend 2666
  passed/16 skipped, frontend 125 files/752 tests passed, and the production
  build passed. The `66eff5e` release fixes the scheduler module import cycle
  with a textual APScheduler entrypoint, scopes project hard deletion to
  project ID and related scan IDs, and fixes real-Git auto-fix pushes that
  previously passed an invalid GitPython `push_url` option. Live `/health` at
  `66eff5e` reported healthy with the canonical 14-scanner inventory (14
  active, all 14 available, 0 disabled), Atlas connected, and hardened security
  headers. A clean tracked-files-only full-profile CLI self-scan at `66eff5e`
  passed in 370.983s with 11 scanners, 3 expected opt-in skips, 0 scanner
  errors, and 0 findings. The final hosted all-14 production scan at `66eff5e`
  (scan `dc087111-fca6-481a-ab8a-d264dcb9e5b3`, report
  `6b30ba3e1d60e34705124e65`) completed in 268s with 0 failed tools/stages,
  100% stage coverage, 0 critical/high/medium/low findings, and 4 informational
  ZAP Cache-Control advisories (score 100.0); cleanup preserved all 17
  pre-existing scan-report IDs and removed all temporary records. A local live
  GitHub `AutoFixService` test created, verified, and cleaned up PR #27;
  GitLab/Bitbucket credentials, hosted production SCM creation, and the live
  GitHub App flow remain unverified. Host-side Oracle backup, in-place restore,
  automatic deploy rollback, and manual rollback drills were verified at
  `b788880`; the 2026-12-27 drill at `f540744` (stamp `20261227T082929Z`)
  extended this with an AES-256-GCM encrypted off-instance copy and
  DPAPI-protected key, isolated scratch restore, and scratch-only authenticated
  login/report/authorization/scheduled-scan checks with exact cleanup (details
  in [PROJECT_STATUS.md](PROJECT_STATUS.md)). The earlier `b833b8a` hosted
  scan's cleanup also exposed a deletion-scoping incident (5 pre-existing
  legacy scan reports removed) that was fixed at `b086529` and disclosed in
  [PROJECT_STATUS.md](PROJECT_STATUS.md).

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
- Canonical 14-scanner health in `/health` (`scanners`) and
  `/api/scanners/health`, frontend SystemInfo on `/health`, and a
  checksum-verified container image bundling Semgrep `1.182.1`, GitLeaks
  `8.30.1`, Trivy `0.77.0`, SOPS `3.13.3`, Checkov `3.4.15`, CodeQL `2.27.7`,
  Lynis `3.1.7`, Nuclei `3.11.1` with templates `v10.5.4`, and OWASP ZAP
  `2.17.1` with headless Java 21 alongside Bandit, Safety, detect-secrets, and
  built-ins; image proof step checks bundled CLIs as UID 10001; real-tool
  fixture tests with required-tool CI enforcement plus Trivy config and Windows
  Semgrep exclusion fixes
- Verified live Oracle deployment at `b788880`: healthy API, Atlas connected,
  canonical 14-scanner inventory with 9 active scanners including Trivy
  `0.77.0` enabled via persisted `ENABLE_TRIVY=true`, and shared state disabled
- Activated all five remaining scanners in the Oracle production stack at
  `1337834`: pinned Checkov `3.4.15`, CodeQL `2.27.7`, Lynis `3.1.7`, Nuclei
  `3.11.1` with templates `v10.5.4`, and OWASP ZAP `2.17.1` with headless Java
  21 are bundled in the backend image, smoke-checked as UID 10001, and enabled
  in the host's persisted `deploy/oracle/backend.env`. Live `/health` reports
  14/14 active and `/api/scanners/health` reports 14/14 available with versions;
  the 21-check Oracle smoke test passed with 0 failures and 0 warnings; CI run
  `51416100778` passed all 12 jobs. Isolated runtime scans on the image
  exercised Checkov (10 findings, 3.3s), CodeQL (valid SARIF, 18.6s), Lynis
  (35 findings, 61.2s), Nuclei (10 findings, 0.1s), and ZAP (10 findings,
  28.9s under the `-Xmx1024m` cap)
- Verified host-side Oracle recovery at `b788880`: checksum-verified backup at
  stamp `20261223T131557Z`, in-place restore of the backend volume and Atlas
  (27 collections and 4 users before and after; 76-second restore), automatic
  deploy rollback from failing drill commit `a08021b`, manual rollback to
  `730ea06` with `/health` reporting the target commit, and auto-deploy resume
  to `b788880`; `restore.sh` database export/verification and `rollback.sh`
  commit metadata fixes are covered by host-run shell regression tests
- Production scan hardening at `d9d3516`: pinned GitHub Actions to full commit
  SHAs, added Dependabot cooldowns, hardened URL opens, ML artifact loading, log
  sanitization, and dynamic SQL parameters, replaced broad secret noise with
  exact false-positive fingerprints, and added non-root frontend nginx with CSP
  and security headers. Fresh production scan
  `3a61240d-8f5a-4e7a-a53c-441b87d32c35` ran all 14 scanners in 266s with 0
  failed/skipped stages: 708 findings (0 critical, 123 high, 33 medium, 526 low,
  26 info); overall high/medium fell from 264 baseline findings (262 groups) to
  156 (152 groups), non-test high/medium fell from 252 to 8, and the 148
  test-only high/medium findings remain visible rather than suppressed
- Full self-scan remediation and final production verification at `6f407b1`:
  OAuth log redaction, finite-score validation, semver-gated dependency
  blocklist, log-value sanitization, restricted unpickler, URL scheme
  validation, exact truncated secret fingerprints, parameterized SQL, full-SHA
  GitHub Actions pins, Dependabot cooldown, non-root frontend nginx,
  explicit-origin CSP with `style-src-attr 'unsafe-inline'` and local
  replacements that removed runtime `<style>` injection and remote assets,
  scanner traversal exclusions, anchored Bandit/GitLeaks excludes, standalone
  Lynis status parsing with Docker container-marker detection, fixture-built
  secret fragments, cached ZAP availability, and a 1200-second local full-scan
  gate timeout. Fresh production scan
  `4cb4a007-7c49-47bd-b098-54141d03bd9c` / report
  `6b2f518f1865747e474c21ea` ran all 14 scanners in 268s with 0 failed
  tools/stages and 100% stage coverage: 511 findings (0 critical, 0 high,
  0 medium, 487 low, 24 info), down from 264 baseline high/medium findings;
  ZAP 20 info only and Lynis 33 low suggestions only. A clean-clone local
  full-profile CLI self-scan at `a93c3ba` passed in 502.398s with 11 applicable
  scanners, expected opt-in skips only, 0 scanner errors, and 454 low findings
  (Bandit 316, CodeQL 138); targeted CLI/gate/scanner tests 123 passed, 2
  skipped at `a93c3ba`. Backend 2614 passed, 16 skipped and frontend 125 test
  files / 748 tests passed at `6f407b1`.
- Authorized scan modes and self-scan hardening at `a049562`: shared
  repository/live/full-assessment modes across CLI, MCP, frontend, and backend;
  live scans run no repository scanners, and DAST/host-audit selections require
  an explicit, target-bound authorization attestation that is invalidated when
  the target changes. Advanced scanning uses request-scoped validated tuning
  and per-task orchestrator copies with an allowlist limited to the task
  target instead of mutating singleton state. Fix/investigate agents exclude
  paid OpenAI lanes and use free providers. Production nginx adds hardening and
  cache policies; the backend image protects `/etc/cron.daily`; reviewed
  Bandit/ZAP/Lynis exclusions are narrowly scoped, and container-only Lynis
  host checks are skipped when container context is confirmed. Backend 2664
  passed with 16 skipped and frontend 125 files / 752 tests passed. A clean
  tracked-files-only full-profile CLI self-scan passed in 329.045s with 11
  scanners, 3 expected opt-in skips, 0 scanner errors, and 2 low CodeQL
  `py/cyclic-import` findings. Scheduler scan-type adaptation to each
  project's effective mode, E2E credential removal, and local PDF XML escaping
  are covered by tests. CI run `51942035109` passed all 12 jobs and the release
  is live at `/health`; a fresh authenticated production scan at `a049562`
  was unverified at that time pending operator access, and was completed in
  subsequent hosted scans recorded below.
- Scheduler cycle, project-deletion scoping, and real-Git push fixes at
  `b086529`-`66eff5e`: APScheduler jobs use the standalone textual entrypoint
  `services.scheduling.scheduled_entrypoint:run_scheduled_scan`; project hard
  deletion removes `ScanReport` records only by `project_id` and `WebhookEvent`
  records only by related `scan_report_id`, with regression coverage for
  same-name/same-repository projects; auto-fix pushes reuse the cloned `origin`
  with URL-scoped token header env instead of GitPython's invalid `push_url`
  keyword, covered by a real-git regression test. The `b833b8a` hosted scan
  exposed 2 low CodeQL `py/cyclic-import` findings and its cleanup call through
  the buggy project delete route deleted 5 pre-existing legacy scan reports
  (disclosed in `PROJECT_STATUS.md`; no credentials, users other than the
  temporary verification account, or projects were affected). The final hosted
  all-14 scan at `66eff5e` (scan
  `dc087111-fca6-481a-ab8a-d264dcb9e5b3`, report
  `6b30ba3e1d60e34705124e65`) ran in 268s with all 14 tools, 0 failed
  tools/stages, 100% stage coverage, 0 critical/high/medium/low findings, and 4
  informational OWASP ZAP Cache-Control advisories (score 100.0); cleanup
  preserved all 17 pre-existing report IDs. A clean tracked-files-only
  full-profile CLI self-scan at `66eff5e` passed in 370.983s with 11 scanners,
  3 expected opt-in skips, 0 findings, and `scanner_errors=[]`. Full backend
  suite passed 2666 with 16 skipped locally; CI run `52068986953` passed all 12
  jobs and Oracle promoted `66eff5e`. A local `AutoFixService` run created,
  verified, and cleaned up real GitHub PR #27; GitLab/Bitbucket live creation,
  hosted production SCM creation, and the live GitHub App flow remain blocked
  on credentials/App configuration.
- Redundant-data cleanup and Oracle recovery extension at `f540744`
  (2026-12-27): removed redundant root/frontend runtime data and template
  copies plus generated artifacts; backend 2666 passed/16 skipped, frontend
  125 files/752 tests passed, production build passed, and CI run `52080817509`
  passed all 12 jobs including `Promote Production`. Oracle auto-deploy records
  `state=current` at `f540744`, live `/health` is healthy/production with Atlas
  connected and 14/14 scanners active/enabled/available, and the host smoke test
  passed 0/0. Fresh backup stamp `20261227T082929Z` completed in 43.39s with
  host checksum/gzip verification; AES-256-GCM encrypted archives were copied
  off-instance with a DPAPI-protected key, verified off-instance after
  temporary plaintext decryption, and staging was removed. Isolated scratch
  restore completed in 22.83s with 27 collections and restored 9 users / 9
  projects / 17 reports / 1 schedule (`burpsuit`). Scratch-only temporary
  admin/viewer accounts verified authenticated login and reports, `401`
  unauthenticated and `403` viewer authorization boundaries, and a triggered
  scheduled scan completed (progress 100, 0 findings); cleanup restored exact
  baseline counts (27 collections / 9 users / 9 projects / 17 reports / 1
  schedule / 0 scans / 0 findings / 133 sessions) and removed scratch
  containers, volumes, network, host scratch directory, and local plaintext
  staging. Production Atlas, production backend volume, and existing operator
  accounts were untouched.

---

## Now

| Work | Priority | Why |
|---|---|---|
| Store encrypted backups at a second off-instance location | High | The 2026-12-27 drill verified an AES-256-GCM encrypted off-instance copy, DPAPI-protected key, off-copy checksum verification, and isolated scratch restore, but the copy and key currently share one operator Windows workspace; replicate them to a separate cloud/offline location and test key recovery |
| Automate periodic encrypted backup and restore drills | Medium | Backup, encrypted off-instance verification, scratch restore, and scratch-only authenticated checks passed once (stamp `20261227T082929Z`); no scheduled automation or retention/rotation verification exists yet |
| Verify post-restore actions with production operator accounts | Medium | Scratch-only temporary accounts verified login, reports, authorization boundaries, and a scheduled scan after restore; real production operator credentials remain unavailable in this workspace |
| Exercise GitLab and Bitbucket live MR/PR creation | High | GitHub PR creation is locally verified against the real API; GitLab/Bitbucket have no credentials configured locally or in production, so MR/PR creation is unverified |
| Exercise hosted production SCM creation | High | The live GitHub proof used local `AutoFixService` and a local credential-manager token, not the hosted production UI/API or stored production project token |
| Verify the GitHub App gate live | High | Production `GITHUB_APP_*` values are unset and no App is registered/installed; register a test App and exercise check, fork, and branch-protection flows |
| Live Atlas and SCM integration tests | High | Hosted scans use live Atlas and local GitHub PR creation passed, but dedicated provider integration tests across GitLab/Bitbucket and production-stored tokens remain missing |
| Rotate legacy SCM credentials | High | Older records may contain credentials even though new URLs reject them |
| Keep the EC2/Jenkins fallback deployable | Medium | Only one deployment may use Atlas; exercise its rollback when the fallback is used |

### Acceptance criteria for the current priorities

- **GitHub App gate:** a test repository with branch protection shows
  `ONYX Security Gate`; a new critical/high finding fails the check; a clean PR
  passes; a fork PR is handled safely; re-evaluation and stale-run recovery
  work.
- **Oracle recovery:** backup, in-place restore, deploy auto-rollback, and
  manual rollback are exercised on the host; `/health` and smoke tests pass
  after each step. Isolated scratch restore and scratch-only authenticated
  login, reports, authorization boundaries, and scheduled-scan checks passed
  at `f540744` (2026-12-27) with temporary-account cleanup; repeat with real
  production operator credentials when available.
- **Off-instance backup:** an AES-256-GCM encrypted copy with a DPAPI-protected
  key is copied outside Oracle, verified on that copy, and restored into a
  scratch environment at `f540744` (stamp `20261227T082929Z`). Next: replicate
  the encrypted copy and key to a second independent location and automate
  periodic verification and restore drills.
- **Live integrations:** hosted production scans persist through live Atlas
  (final hosted all-14 scan verified at `66eff5e`), and GitHub PR creation is
  verified against the real API via local `AutoFixService` (PR #27, closed and
  branch deleted). GitLab/Bitbucket MR/PR creation, hosted production SCM
  creation through stored tokens, and the live GitHub App flow remain
  unverified pending credentials/App registration.
- **Scanner coverage:** the deployed image bundles all 14 scanners at pinned
  versions and the image proof step executes them as UID 10001; the Oracle
  stack enables all five optional integrations in `deploy/oracle/backend.env`,
  `/health` and `/api/scanners/health` report 14/14 active/available with
  versions, and ZAP/Nuclei target allowlists and Lynis host-audit opt-in remain
  enforced.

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
| MCP 2026-07-28 protocol | Add the stateless `server/discover` + per-request `_meta` era while retaining the legacy `initialize` handshake |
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
| ML state backup/restore drills | Low | State is in the backend data volume; verify restores |
| Hosted instance verification | Medium | Live `/health` at `f540744` is healthy with 14/14 scanners and hardened headers; final hosted all-14 scan at `66eff5e` ran in 268s with 0 failed tools/stages, 100% stage coverage, 0 critical/high/medium/low findings, 4 info ZAP Cache-Control advisories only (score 100.0), and cleanup preserved 17/17 pre-existing report IDs; in-place restore and rollback verified at `b788880`; AES-256-GCM encrypted off-instance copy, isolated scratch restore, and scratch-only authenticated post-restore checks verified at `f540744`; live App callbacks and production-operator-credential post-restore checks remain unverified |
| Off-instance backup redundancy | Medium | AES-256-GCM encrypted backup and DPAPI key from stamp `20261227T082929Z` currently reside on one operator Windows workspace; replicate to a second independent location and test key recovery and periodic restore drills |
| Informational DAST findings | Low | Final hosted scan at `66eff5e` reports 4 OWASP ZAP informational `10015` Cache-Control advisories only; hashed static assets intentionally use `public, max-age=31536000, immutable` while HTML/API responses use `no-store, max-age=0`; no high/medium/low DAST findings remain |
| Low-severity scanner findings | Low | Final hosted scan and clean local CLI scan at `66eff5e` report no low findings; the remaining 2 low CodeQL `py/cyclic-import` findings at `a049562`/`b833b8a` were fixed at `b086529`; test paths are not blanket-suppressed, and no critical/high/medium/low findings remain |
| Host-audit residual findings | Low | Lynis reported 33 low suggestions only at the `6f407b1` baseline (no failed-test, high, or medium findings); `FAILLOG_ENAB` formatting and the container-only `klogd` warning are no longer misreported; final `66eff5e` hosted scan reported no Lynis findings |
| SCM provider live coverage gaps | High | GitHub PR creation verified against the real API locally via `AutoFixService` (PR #27, cleaned up); GitLab/Bitbucket MR/PR creation and hosted production SCM creation through stored tokens remain unverified (no credentials/production write token) |
| Legacy scan-report deletion incident | Resolved | The buggy project DELETE route called during `b833b8a` scan cleanup deleted 5 pre-existing legacy scan reports; fixed at `b086529` with project-ID-scoped report deletion and scan-ID-scoped webhook deletion plus regression tests; final `66eff5e` cleanup preserved all 17 pre-existing report IDs |
| Oracle disk headroom | Medium | Preflight warns below 20 GiB free; images, backups, and models share the volume, so prune old images and build cache after large scanner-image upgrades |
| GitHub App gate not live-verified | High | Production `GITHUB_APP_ENABLED`, `GITHUB_APP_ID`, `GITHUB_APP_PRIVATE_KEY`, and `GITHUB_WEBHOOK_SECRET` are unset and no App is registered/installed; register a test App, set values securely on the host, and verify check runs and branch protection |
| Same-head gate re-evaluation window | Low | The prior check can remain visible briefly before the background task reopens it |
