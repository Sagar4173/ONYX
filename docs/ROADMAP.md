# ONYX Development Roadmap

- **Updated:** 2026-12-27
- **Last verified release:** `a049562`; deployed to `master` and `production`;
  CI run `51942035109` passed all 12 jobs. The release adds repository, live,
  and full-assessment scan modes with explicit DAST target authorization,
  isolates per-task advanced scanning configuration, restricts fix/investigate
  agents to free providers, and narrows reviewed scanner-policy exclusions.
  Live `/health` reports healthy with the canonical 14-scanner inventory
  (14 active, all 14 available, 0 disabled), Atlas connected, and hardened
  security headers. A clean tracked-files-only full-profile CLI self-scan at
  `a049562` passed in 329.045s with 11 scanners, expected opt-in skips only,
  0 scanner errors, and 2 low CodeQL `py/cyclic-import` findings. Backend
  (2664 passing, 16 skipped locally on Windows) and frontend (125 test files /
  752 tests) were re-run at `a049562`. The last fresh all-14 production scan
  ran at `6f407b1` in 268s with 0 failed tools/stages and 100% stage coverage:
  511 findings (0 critical, 0 high, 0 medium, 487 low, 24 info). A fresh
  authenticated production scan at `a049562` is unverified because operator
  credentials and Oracle SSH were unavailable. Host-side Oracle backup,
  in-place restore, automatic deploy rollback, and manual rollback drills were
  verified at `b788880`.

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
  remains unverified pending operator access.

---

## Now

| Work | Priority | Why |
|---|---|---|
| Copy encrypted backups off-instance and scratch-restore | High | In-place backup/restore is verified, but the Oracle volume is still the only copy; independent copy, checksum verification there, and scratch restore are unverified |
| Verify authenticated post-restore actions | High | Restore verified `/health`, smoke tests, and unauthenticated API boundaries; successful login, reports, and scheduled scans after restore need operator credentials |
| Fresh production all-14 scan at `a049562` | High | Live `/health`, scanner health, CI, and local CLI self-scan passed; authenticated hosted scan remains unverified because operator credentials and Oracle SSH are unavailable |
| Verify the GitHub App gate live | High | Unit tests mock GitHub; register a test App and exercise check, fork, and branch-protection flows |
| Live Atlas and SCM integration tests | High | Unit tests do not prove persistence or provider behavior |
| Rotate legacy SCM credentials | High | Older records may contain credentials even though new URLs reject them |
| Keep the EC2/Jenkins fallback deployable | Medium | Only one deployment may use Atlas; exercise its rollback when the fallback is used |

### Acceptance criteria for the current priorities

- **GitHub App gate:** a test repository with branch protection shows
  `ONYX Security Gate`; a new critical/high finding fails the check; a clean PR
  passes; a fork PR is handled safely; re-evaluation and stale-run recovery
  work.
- **Oracle recovery:** backup, in-place restore, deploy auto-rollback, and
  manual rollback are exercised on the host; `/health` and smoke tests pass
  after each step. Authenticated login, reports, and scheduled-scan checks
  remain outstanding.
- **Off-instance backup:** an archive is copied outside Oracle, its checksum is
  verified on that copy, and a restore into a scratch environment succeeds.
- **Live integrations:** Atlas persistence and at least one SCM provider are
  verified with real credentials, not mocks.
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
| Hosted instance verification | Medium | Live `/health` at `a049562` is healthy with 14/14 scanners and hardened headers; last fresh all-14 production scan at `6f407b1` had 0 critical/high/medium findings; in-place restore and rollback verified at `b788880`; fresh hosted scan at `a049562`, off-instance backup, authenticated UI, and App callbacks remain unverified |
| Informational DAST findings | Low | Last fresh scan at `6f407b1` reports 20 OWASP ZAP informational items (12 User Agent Fuzzer, 4 Cache-Control, 3 Modern Web Application, 1 Suspicious Comments) and 4 Nuclei informational HTTP Missing Security Headers items; no high/medium DAST findings remain |
| Low-severity scanner findings | Low | Last fresh production scan at `6f407b1` leaves 316 Bandit low (stored under the report's legacy Semgrep bucket), 138 CodeQL low, and 33 Lynis low suggestion findings visible; the clean local CLI scan at `a049562` leaves 2 low CodeQL `py/cyclic-import` findings; test paths are not blanket-suppressed, and no critical/high/medium findings remain |
| Host-audit residual findings | Low | Lynis reports 33 low suggestions only (no failed-test, high, or medium findings); `FAILLOG_ENAB` formatting and the container-only `klogd` warning are no longer misreported |
| Oracle disk headroom | Medium | Preflight warns below 20 GiB free; images, backups, and models share the volume, so prune old images and build cache after large scanner-image upgrades |
| GitHub App gate not live-verified | High | Register a test App, webhook endpoint, and repository; verify check runs and branch protection |
| Same-head gate re-evaluation window | Low | The prior check can remain visible briefly before the background task reopens it |
