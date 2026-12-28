# ONYX Project Status

- **Last verified:** 2026-12-27
- **Branch:** `master`
- **Status:** Active development; `https://onyx.ajuna.website` is live. The
  latest deployed commit is `f540744` (`Remove redundant data copies and
  generated artifacts`): CI run `52080817509` passed all 12 jobs including
  `Promote Production`, Oracle auto-deploy records `state=current` with
  `target`/`deployed` at `f540744`, live `/health` reports healthy,
  `production`, connected database, and 14/14 active/enabled/available
  scanners, and the host smoke test passed with 0 failures and 0 warnings. The
  cleanup removed redundant root/frontend runtime data and template copies plus
  generated artifacts; at `f540744` backend tests passed 2666 with 16 skipped,
  frontend passed 125 files / 752 tests, and the production build passed. The
  latest full-scan-verified release is `66eff5e`, deployed to `master` and
  `production` through CI after fixing the scheduler import cycle, project
  deletion scoping, and real-Git auto-fix pushes. A clean tracked-files-only
  full-profile local CLI self-scan at `66eff5e` passed in 370.983s with 11
  scanners used, 3 expected opt-in skips, `scanner_errors=[]`, and 0 findings.
  The final hosted all-14 production self-scan at `66eff5e` (scan
  `dc087111-fca6-481a-ab8a-d264dcb9e5b3`, report
  `6b30ba3e1d60e34705124e65`) completed in 268s with all 14 tools, 0 failed
  tools/stages, 100% stage coverage, 0 critical/high/medium/low findings, and 4
  informational OWASP ZAP Cache-Control advisories (score 100.0). Post-scan
  cleanup preserved all 17 pre-existing scan-report IDs and removed all
  temporary records. A real GitHub pull-request creation test against the live
  GitHub API succeeded locally for PR #27 and was fully cleaned up;
  GitLab/Bitbucket credentials, the hosted production SCM path, and the live
  GitHub App flow remain unverified. The earlier `b833b8a` hosted scan exposed
  a project-deletion scoping bug whose cleanup removed 5 pre-existing legacy
  scan reports; it was fixed at `b086529` and is disclosed below. Host-side
  Oracle backup, in-place restore, automatic deploy rollback, and manual
  rollback drills were verified at `b788880`; the 2026-12-27 recovery drill at
  `f540744` (stamp `20261227T082929Z`) verified an AES-256-GCM encrypted
  off-instance copy with a DPAPI-protected key, isolated scratch restore,
  scratch-only authenticated login/reports/authorization/scheduled-scan checks,
  and full cleanup, without touching production Atlas, the production backend
  volume, or existing operator accounts.

---

## Verified Metrics

| Metric | Current value |
|---|---|
| Backend tests | 2666 passing, 16 skipped locally on Windows (environment-dependent skips: Redis tests without `REDIS_TEST_URL`, symlink tests without Windows developer mode, the POSIX `gradlew` detection test, and real-tool fixture tests without external binaries on local `PATH`; CI runs the Redis tests and enforces all real-tool fixtures) |
| Frontend tests | 752 passing across 125 test files |
| License | MIT (`LICENSE`, Copyright 2025 Sagar Wavhal) |
| OpenAPI paths | 202 |
| OpenAPI operations | 230 |
| Scanner integrations | 14 canonical integrations |
| Deployment pipeline | Oracle Cloud Docker Compose with Cloudflare Tunnel and Atlas (primary); Jenkins on EC2 with systemd/nginx as a dormant fallback |

Metrics describe the repository at the verified commit, not a promise about any
externally hosted instance.

### Local CLI validation (2026-12-24)

- Windows x64: full backend suite 2454 passed, 16 skipped; targeted tool
  manager, scanner audit, MCP, and local-fix tests 280 passed, 3 skipped;
  fresh-cache `onyx scanners install --all` installed all 9 supported tools
  through the hardened archive extraction and version-stamp paths (Lynis
  correctly unsupported on Windows); `--no-install` with an empty cache skipped
  the missing tool with a reason; full local fixture scan ran all 11 non-DAST
  scanners with 0 errors; managed ZAP wrapper `-version`, Nuclei `-version`, and
  Temurin Java passed on the fresh cache; standalone bundle build and Windows
  x64 npm package launcher smoke tests passed.
- Linux x64 (Oracle): fresh-cache `onyx scanners install --all` installed all
  10 pinned tools through the hardened extraction and dependency paths and
  `scanners list --json` reported 10/10 installed; previously validated
  `scanners list --json` and `doctor --json` reported 10/10 managed tools and
  14/14 coverage; full fixture scan ran all 11 non-DAST scanners; managed Lynis
  `--host-audit` passed with 37 findings; bounded managed Nuclei+ZAP DAST
  fixture run passed in 54.5s with 406 findings (12 Nuclei, 394 ZAP) and no
  scanner errors.

### Local CLI self-scan (2026-12-27)

- A clean tracked-files-only archive of `66eff5e` (1152 files; ignored
  artifacts, credentials, and untracked `live-home.png` excluded) was scanned
  with `onyx scan --path <clean-tree> --profile full --fail-on none --json
  --no-color --no-install`. The scan passed (`status=passed`, exit code 0) in
  370.983s with 11 scanners used (`ai-app`, `bandit`, `checkov`, `codeql`,
  `dependency-governance`, `detect-secrets`, `gitleaks`, `safety`, `semgrep`,
  `sops`, and `trivy`), `scanner_errors=[]`, and 0 findings across all
  severities. The 3 skips were expected mode-aware opt-ins (`nuclei` and `zap`
  require an authorized DAST target in `live`/`full_assessment`; `lynis`
  requires `full_assessment` with `--host-audit`). Semgrep emitted non-fatal
  rule parse/timeout warnings on stderr, but structured scanner errors were
  empty.
- A clean tracked-files-only tree of `a049562` (1150 files; ignored artifacts,
  credentials, and untracked `live-home.png` excluded) was scanned with
  `onyx scan --path <clean-tree> --profile full --fail-on none --json
  --no-color --no-install`. The scan passed (`status=passed`, exit code 0) in
  329.045s with 11 scanners used (`ai-app`, `bandit`, `checkov`, `codeql`,
  `dependency-governance`, `detect-secrets`, `gitleaks`, `safety`, `semgrep`,
  `sops`, `trivy`) and `scanner_errors=[]`. The 3 skips were expected
  mode-aware opt-ins: `nuclei` and `zap` require an authorized target in
  `live`/`full_assessment`, and `lynis` requires `full_assessment` with
  `--host-audit`. Findings were 2 low (0 critical, 0 high, 0 medium, 0 info):
  CodeQL `py/cyclic-import` in
  `backend/services/scheduling/scheduler_service.py` and
  `backend/services/service_registry.py`. No other scanner reported findings;
  those 2 findings were fixed at `b086529`.
- A clean detached clone of `a93c3ba` was previously scanned with
  `onyx scan --path <clone> --profile full --fail-on none --json --no-color`.
  That scan passed in 502.398s with the same 11 scanners and
  `scanner_errors=[]`, reporting 454 low findings (Bandit 316, CodeQL 138).
  The local gate-scan default timeout was raised from 600s to 1200s at
  `a93c3ba` because full-profile CodeQL on Windows had twice exceeded the
  10-minute outer wait while its own database-creation and analysis budgets are
  600s and 900s. The hosted gate's configured timeout and the production
  `RealSecurityScanner` 600s setting are unchanged. Targeted CLI, gate, and
  scanner tests at `a93c3ba` passed 123 with 2 skipped on Windows.

### Production scan evidence

- **Final fresh scan at `66eff5e` (2026-12-27):** an authenticated hosted
  all-14 production self-scan of the production `https://onyx.ajuna.website`
  target and repository `https://github.com/Sagar4173/ONYX` (`master`) ran in
  `full_assessment` mode with `dast_authorized=true` and
  `host_audit_enabled=true` (scan
  `dc087111-fca6-481a-ab8a-d264dcb9e5b3`, report
  `6b30ba3e1d60e34705124e65`, tags `onyx production verification 66eff5e
  19a3ff07`). Report metadata lists all 14 tools in `tools_used` (`ai-app`,
  `bandit`, `checkov`, `codeql`, `dependency-governance`, `detect-secrets`,
  `gitleaks`, `lynis`, `nuclei`, `safety`, `semgrep`, `sops`, `trivy`, and
  `zap`) with `failed_tools=[]`, `failed_stages=[]`, `partial_scan=false`,
  0 failed scans, and 100% stage coverage for `sast`, `secrets`, `deps`,
  `container`, `iac`, and `dast`. The scan started at 2026-12-27T07:11:52Z and
  completed in 268.0s with 4 informational OWASP ZAP `10015` (`Re-examine
  Cache-control Directives`) findings, 0 critical, 0 high, 0 medium, 0 low,
  security score 100.0, and no scanner errors. Hashed frontend assets are
  intentionally served with `Cache-Control: public, max-age=31536000,
  immutable`, while HTML and API responses use `no-store, max-age=0`; the
  informational advisories do not identify sensitive content being cached.
  Post-scan cleanup used the fixed deletion path: all 17 pre-existing
  scan-report IDs were enumerated before the scan and all 17 remained after
  cleanup (`preexisting_report_ids_preserved=true`,
  `scan_report_count_restored=true`), the temporary project, scan report, and
  user were deleted, and 0 pending probe accounts, temporary projects, or
  temporary reports remained.
- **Prior hosted scan at `b833b8a` and cleanup incident disclosure (2026-12-27):**
  the hosted all-14 scan at the docs-only `b833b8a` release (scan
  `75a08e8b-9181-45e1-b299-8102d584aca0`, report
  `6b301c5a8f81e9d92b216823`) ran for 269.0s with all 14 tools, 0 failed
  tools/stages, and 100% stage coverage, reporting 2 low CodeQL
  `py/cyclic-import` findings in
  `backend/services/scheduling/scheduler_service.py` and
  `backend/services/service_registry.py` plus 4 informational ZAP
  Cache-Control advisories (score 98.0). Its cleanup removed one pending
  registration probe account left by the earlier `a049562` verification
  attempt. During cleanup of that temporary project, the helper called the
  buggy `DELETE /api/projects/{id}` route, which matched scan reports by
  project name and repository URL instead of project ID and therefore deleted
  5 pre-existing legacy scan reports (the route could also match webhook
  events by repository URL) in addition to the temporary report; no
  credentials, users other than the temporary verification account, or project
  records were affected. The bug was fixed at `b086529`: scan reports are
  deleted only where `ScanReport.project_id == str(project.id)`, and webhook
  events are deleted only when their `scan_report_id` is among those reports'
  `scan_id` values. Regression coverage in
  `backend/tests/test_project_delete_scope.py` verifies that same-name and
  same-repository projects retain their reports; the final `66eff5e` cleanup
  verified all 17 pre-existing reports were preserved.
- **Earlier hosted verification attempt at `a049562` (2026-12-27):** no scan
  was submitted because operator credentials and Oracle SSH were unavailable,
  and a public registration probe returned `201` with
  `status=pending_verification` and `is_email_verified=false` (confirming that
  self-registered accounts cannot log in without email verification). That
  probe left one unverified pending account, which was removed during the
  `b833b8a` cleanup above.
- **Prior baseline scan — `6f407b1` (2026-12-26):** the production `ONYX`
  project scanned `master` at `6f407b1` with all 14
  scanners (scan `4cb4a007-7c49-47bd-b098-54141d03bd9c`, report
  `6b2f518f1865747e474c21ea`). Report metadata lists all 14 tools in
  `tools_used` (`ai-app`, `bandit`, `checkov`, `codeql`,
  `dependency-governance`, `detect-secrets`, `gitleaks`, `lynis`, `nuclei`,
  `safety`, `semgrep`, `sops`, `trivy`, and `zap`), with `failed_tools=[]`,
  `failed_stages=[]`, `partial_scans=0`, `failed_scans=0`, and 100% stage
  coverage for SAST, secrets, dependency, container, IaC, and DAST. The scan
  completed in 268s.
- Total findings were 511: 0 critical, 0 high, 0 medium, 487 low, and 24 info.
  Baseline before remediation had 264 high/medium findings. By tool: Bandit
  316 low (stored under the report's legacy Semgrep scanner bucket), CodeQL
  138 low, Lynis 33 low, OWASP ZAP 20 info, and Nuclei 4 info. No other scanner
  reported findings; all 14 still ran and are recorded in the report metadata.
- The remaining low/info findings are maintainability, test-fixture, host
  suggestion, and informational results. Bandit reports 316 low findings
  (205 in test paths, 111 non-test pattern matches such as hardcoded-password
  and subprocess scans); CodeQL reports 138 low findings (23 in test paths and
  115 style/import/empty-except rules including `py/empty-except`,
  `py/unused-import`, and `py/not-named-self`); Lynis reports 33 low
  suggestions only. OWASP ZAP reports 20 informational items: 12 User Agent
  Fuzzer, 4 Cache-Control, 3 Modern Web Application, and 1 Suspicious Comments.
  Nuclei reports 4 informational HTTP Missing Security Headers items.
- The former ZAP medium CSP directive findings are resolved. The frontend CSP
  now uses `default-src 'self'`, explicit Google origins, and
  `style-src-attr 'unsafe-inline'` with no `style-src 'unsafe-inline'`;
  runtime `<style>` injection was removed and replaced with local
  implementations for notifications, diffs, PDF styling, and QR generation.
  ZAP availability is cached after a successful probe so the full-scan gate no
  longer repeats a second `-version` check under load.
- The former Lynis high/medium findings are resolved. The parser now requires
  standalone `FAIL`/`FAILED`/`ERROR` status words (so the `FAILLOG_ENAB` line is
  not misreported as a failure) and detects container context through
  `/.dockerenv` or `/run/.containerenv` when cgroup v1 is unavailable, skipping
  the container-only `klogd` warning without changing host behavior.
- Secret handling no longer uses broad suppression. The allowlist holds exact
  truncated fingerprints for checksums, placeholders, parser fixtures, and
  detection-pattern fragments built from inert test fragments; non-allowlisted
  values remain visible and are asserted by dedicated tests. No test paths are
  blanket-suppressed.

### Live deployment checks (read-only)

- Cleanup deployment and live checks on 2026-12-27 at `f540744`:
  GitHub Actions CI run `52080817509` completed successfully with all 12 jobs
  passing (including `Promote Production`); Oracle auto-deploy state recorded
  `state=current`, `target`/`deployed` at
  `f540744c10201fa4fd9468d2218fcfdd31ec12c2`, and `reason=already-deployed`.
  Host `HEAD`, `origin/production`, and `deploy/oracle/.state/deployed_commit`
  all matched `f540744c10201fa4fd9468d2218fcfdd31ec12c2`. Public
  `GET https://onyx.ajuna.website/health` returned `200` with healthy,
  `production`, the same commit, a connected database (126.2 ms), 0 issues,
  0 warnings, and 14/14 active/enabled/available scanners with 0 disabled.
  The Oracle host smoke test passed with 0 failures and 0 warnings; backend and
  frontend were healthy and cloudflared was running. Oracle auto-deploy
  promoted `f540744`; pre-cleanup verification passed backend 2666 with 16
  skipped, frontend 125 test files / 752 tests, production build, and
  `git diff --check`.
- Final live checks on 2026-12-27 at `66eff5e`:
  `GET https://onyx.ajuna.website/health` returned `200` with `healthy`,
  `production`, commit `66eff5e8e9786ae55edd37d83849568bcf60ee3e`, a connected
  database, no issues or warnings, and 14/14 active/enabled/available scanners
  with 0 disabled; `/api/scanners/health` returned `200` with overall
  `healthy`, 14/14 available/enabled, 0 disabled, and all pinned versions. The
  live root returned `200` with CSP (`default-src 'self'`, explicit Google
  origins, `style-src-attr 'unsafe-inline'`, and no `style-src
  'unsafe-inline'`), HSTS `max-age=31536000; includeSubDomains`,
  `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy:
  camera=(), microphone=(), geolocation=()`, and `Cache-Control: no-store,
  max-age=0`; hashed `/assets/index-_hORE2uZ.js` and
  `/assets/index-C1F83tOW.css` responses returned `200` with `Cache-Control:
  public, max-age=31536000, immutable`. GitHub Actions CI run `52068986953`
  passed all 12 jobs at `66eff5e` and CodeQL/Push on `master` run `52068986320`
  completed successfully. Host state recorded `HEAD`, `production`, and
  `deploy/oracle/.state/deployed_commit` all at
  `66eff5e8e9786ae55edd37d83849568bcf60ee3e`, `deployed_at_utc` at
  `2026-12-27T06:47:34Z`, and `auto_deploy_status` `state=current` with
  `target`/`deployed` at `66eff5e` (`reason=already-deployed` on the final
  reconciliation). The host Oracle smoke test passed with 0 failures and 0
  warnings. The final hosted all-14 scan and verified cleanup are recorded
  above.
- `GET https://onyx.ajuna.website/health` checked on 2026-12-27 local
  (`2026-12-26T18:58Z`) at commit `a049562` reported `healthy`, `production`, a
  connected database (126.1 ms), no issues or warnings, and 14/14
  active/enabled/available scanners with 0 disabled. `/api/scanners/health`
  reported overall `healthy`, 14/14 available, 14 enabled, 0 disabled, with the
  same pinned versions. The live root returned `200` with
  `default-src 'self'`, `style-src-attr 'unsafe-inline'` and no `style-src
  'unsafe-inline'`, plus HSTS, `X-Frame-Options: DENY`,
  `X-Content-Type-Options: nosniff`, referrer policy, permissions policy, and
  cross-origin isolation headers. Public `/api/stats/public` returned `200`
  (`total_scans=21`, `total_users=10`); `/openapi.json` returned `404` and an
  empty `/api/auth/login` request returned `422`. GitHub Actions run
  `51942035109` passed all 12 jobs at `a049562` and promoted it to
  `production`. Host-side Oracle auto-deploy state and smoke-test artifacts at
  `a049562` could not be inspected at that time because Oracle SSH connections
  timed out; subsequent verification at `b833b8a` and `66eff5e` (above)
  restored host access and completed the hosted scans.
- `GET https://onyx.ajuna.website/health` at commit `a93c3ba` reported
  `healthy`, `production`, connected database (126.17 ms), no issues or
  warnings, and 14/14 active/enabled/available scanners with 0 disabled.
  `/api/scanners/health` reported overall healthy with 14/14 available and the
  same pinned versions; the live root response carried the explicit-origin CSP
  without `style-src 'unsafe-inline'` plus HSTS, `X-Frame-Options: DENY`,
  `X-Content-Type-Options: nosniff`, referrer policy, and permissions policy.
  GitHub Actions run `51904478540` passed all 12 jobs and Oracle auto-deploy
  records `state=deployed`, `target` and `deployed` at
  `a93c3ba62eb29bcc276e847c7626f43a1c8862fc`, `reason=success`, and a
  post-deploy smoke test with 0 failures and 0 warnings.
- `GET https://onyx.ajuna.website/health` at commit `6f407b1` reported
  `healthy`, `production` environment, connected database (126.11 ms), no
  issues or warnings, and 14/14 active/enabled/available scanners with 0
  disabled. `/api/scanners/health` reported overall healthy with 14/14
  available and pinned versions: ai-app `1.0.0`, bandit `1.9.4`, checkov
  `3.4.15`, codeql `2.27.7`, dependency-governance `1.0.0`, detect-secrets
  `1.5.0`, gitleaks `8.30.1`, lynis `3.1.7`, nuclei `3.11.1`, safety `3.8.1`,
  semgrep `1.182.1`, sops `3.13.3`, trivy `0.77.0`, and zap `2.17.1`. Live
  response headers include a CSP with `default-src 'self'`, explicit Google
  origins, and `style-src-attr 'unsafe-inline'` without `style-src
  'unsafe-inline'`, plus HSTS, `X-Frame-Options: DENY`,
  `X-Content-Type-Options: nosniff`, referrer policy, and permissions policy.
  GitHub Actions run `51901665716` passed all 12 jobs, including Backend Tests,
  Real Scanner Fixtures, Docker Build, Compose Smoke Test, all four CLI package
  builds, and Promote Production. Oracle auto-deploy records
  `state=current`, `target` and `deployed` at
  `6f407b14b12a8ac3f84451f8099855ca18c2b4cc`, `previous_commit=2416521`, and a
  post-deploy smoke test with 0 failures and 0 warnings.
- `GET https://onyx.ajuna.website/health` at commit `d9d3516` reported
  `healthy`, a connected database, 14/14 active scanners, 0 disabled, and no
  issues or warnings. `GET https://onyx.ajuna.website/` returned `200` with the
  CSP, `X-Content-Type-Options`, `X-Frame-Options`, referrer, and permissions
  headers; the frontend container runs as non-root `uid=101`. GitHub Actions
  run `51812848858` passed all 12 jobs, CodeQL run `51812847392` completed
  successfully, and Oracle auto-deploy promoted `d9d3516` to `production`.
- `GET https://onyx.ajuna.website/health` at commit `01469b5` reported
  `healthy`, a connected database, running API, and the canonical 14-scanner
  inventory with **14 active and 0 disabled**. `GET
  https://onyx.ajuna.website/api/scanners/health` reported
  `overall_status=healthy`, `total_count=14`, `enabled_count=14`,
  `available_count=14`, `disabled_count=0`, with Bandit `1.9.4`, Checkov
  `3.4.15`, CodeQL `2.27.7`, detect-secrets `1.5.0`, GitLeaks `8.30.1`, Lynis
  `3.1.7`, Nuclei `3.11.1`, Safety `3.8.1`, Semgrep `1.182.1`, SOPS `3.13.3`,
  Trivy `0.77.0`, ZAP `2.17.1`, and built-ins `1.0.0`. GitHub Actions run
  `51551491754` passed all 12 jobs at `01469b5`, including `Backend Tests`,
  `Real Scanner Fixtures`, `Docker Build`, `Compose Smoke Test`, all four CLI
  package builds, and `Promote Production`; Oracle auto-deploy completed and
  the promoted commit is live on `production`.
- `GET https://onyx.ajuna.website/health` at commit `1337834` reported
  `healthy` with a connected database and the canonical 14-scanner inventory
  with **14 active and 0 disabled**. `GET https://onyx.ajuna.website/api/scanners/health`
  reported `overall_status=healthy`, `total_count=14`, `enabled_count=14`,
  `available_count=14`, `disabled_count=0`, and versions: ai-app `1.0.0`,
  bandit `1.9.4`, checkov `3.4.15`, codeql `2.27.7`,
  dependency-governance `1.0.0`, detect-secrets `1.5.0`, gitleaks `8.30.1`,
  lynis `3.1.7`, nuclei `3.11.1`, safety `3.8.1`, semgrep `1.182.1`, sops
  `3.13.3`, trivy `0.77.0`, and zap `2.17.1`. The host's persisted
  `deploy/oracle/backend.env` (mode 600) has all six optional
  `ENABLE_*=true` flags. The Oracle smoke test passed 21 checks with 0 failures
  and 0 warnings; the auto-deploy completed at 2026-12-23T19:35:54Z.
- Isolated runtime checks of the exact candidate image under the Oracle
  Compose limits (UID 10001, 4 GB memory, 2 CPUs, cap-drop ALL,
  no-new-privileges) exercised every newly enabled scanner: Checkov `3.4.15`
  returned 10 Terraform findings in 3.3s; CodeQL `2.27.7` created and analyzed
  a Python database in 18.6s with valid SARIF; Lynis `3.1.7` completed a
  non-root host audit with 35 findings in 61.2s; Nuclei `3.11.1` ran an
  allowlisted template scan in 0.1s with 10 findings; OWASP ZAP `2.17.1`
  started with the `-Xmx1024m` cap, completed an allowlisted active scan in
  28.9s, returned 10 findings, and stopped its daemon.
- GitHub Actions run `51416100778` passed all 12 jobs at `1337834`, including
  `Backend Tests`, `Real Scanner Fixtures`, `Docker Build`, `Compose Smoke
  Test`, `Deploy Assets`, `E2E Smoke Tests`, `Frontend Tests`, all four CLI
  package builds, and `Promote Production`; Oracle auto-deploy then deployed
  the promoted commit. Local targeted scanner tests passed 125/125.
- `GET https://onyx.ajuna.website/health` at commit `b788880` reported
  `healthy`, a connected database, configured AI, and the canonical 14-scanner
  inventory with 9 active scanners (`ai-app`, `bandit`, `dependency-governance`,
  `detect-secrets`, `gitleaks`, `safety`, `semgrep`, `sops`, and `trivy`) and
  5 disabled. `GET https://onyx.ajuna.website/api/scanners/health` reported
  `overall_status=healthy`, `available_count=9/14`, and Trivy `0.77.0`
  available and active. Trivy was enabled by persisting `ENABLE_TRIVY=true` in
  the host's `deploy/oracle/backend.env` (mode 600) and recreating the backend;
  the frontend and Cloudflare Tunnel connector were then restarted. The public
  smoke test passed 20/20 checks with 0 failures and 0 warnings.
- GitHub Actions run `51337769422` passed all 12 jobs at `b788880`, including
  `Real Scanner Fixtures`, `Docker Build`, `Compose Smoke Test`, `Deploy
  Assets`, and `Promote Production`; Oracle auto-deploy promoted and deployed
  the commit. `Deploy Assets` now runs Oracle shell regression tests for
  restore and rollback in addition to auto-deploy.
- Oracle recovery drills at `b788880`:
  - **Backup and restore:** a fresh host backup at stamp `20261223T131557Z`
    passed `sha256sum -c` and `gzip -t` (`backend-data-20261223T131557Z.tar.gz`
    30,319,963 bytes; `atlas-20261223T131557Z.archive.gz` 744,105 bytes).
    Public entrypoints were stopped for the drill, `restore.sh all` completed in
    76 seconds after a 40-second backup, and Atlas held 27 collections and 4
    users both before and after. The pre-restore snapshot is
    `pre-restore-20261223T131641Z.tar.gz` and the Atlas pre-restore copy is
    `atlas-pre-restore-20261223T131641Z.archive.gz`. Post-restore
    `/health` reported healthy at `b788880`, the smoke test passed 0/0, and the
    public login endpoint rejected invalid credentials with `401` while
    unauthenticated reports/schedules returned `401` and public stats returned
    `200`.
  - **Automatic deploy rollback:** deploying drill commit `a08021b` (which
    forced the post-deploy smoke test to fail) triggered automatic rollback to
    `b788880`; `/health` then reported `b788880` and the smoke test passed.
  - **Manual rollback and resume:** `rollback.sh` to `730ea06` completed in 64
    seconds, left the checkout detached at `730ea06`, and `/health` reported
    `commit=730ea06`. After clearing the failed-commit marker, auto-deploy
    fast-forwarded `production` back to `b788880`, reported healthy, and passed
    the smoke test 0/0.
  - **Host-side regression checks:** `bash -n` passed for all Oracle scripts;
    `test-restore.sh` passed 12/12 and `test-rollback.sh` passed 10/10 on the
    host. Five stale failed-drill `pre-restore-*` artifact sets were removed;
    no restore staging volumes remain.
- Oracle backup, encrypted off-instance copy, isolated scratch restore, and
  authenticated post-restore verification at `f540744` (2026-12-27):
  - **Fresh backup and encrypted off-instance copy:** backup stamp
    `20261227T082929Z` completed in 43.39s (rc 0). Host `sha256sum -c` and
    `gzip -t` passed. `backend-data-20261227T082929Z.tar.gz` was 33,060,662
    bytes (SHA-256 `bb3938b8ec3e489094d7e1349892c3f9fd2c90ff8c611019a3f3cc33f71b6fdf`)
    and `atlas-20261227T082929Z.archive.gz` was 379,766 bytes (SHA-256
    `1a06bbe85001fdb7d35cc6426fa5e901ece68be0aa75563e45e11e99ba46f159`).
    Encrypted copies were stored off-instance under
    `%USERPROFILE%\ONYX-offsite-backups\oracle\20261227T082929Z` using
    AES-256-GCM (`ONYXBK1 + 12-byte nonce + ciphertext/tag`) with
    `manifest.json` and `SHA256SUMS-20261227T082929Z`; the DPAPI CurrentUser
    key blob is at
    `%USERPROFILE%\.onyx-backup-keys\offsite-aes256gcm-v1.dpapi`. Decrypting
    to temporary plaintext staging verified both checksums, gzip integrity,
    12 backend tar members, and a 2,676,718-byte decompressed Atlas archive;
    plaintext staging was then removed.
  - **Isolated scratch restore:** `restore.sh all 20261227T082929Z` ran in an
    isolated scratch Compose project on Oracle with its own bridge network,
    backend volume, and MongoDB 8.0.40 container; production Atlas and the
    production backend volume were untouched. Both archive checks passed,
    staged backend data was non-empty, and scratch Atlas restore verification
    reported 27 collections present; restore rc 0 in 22.83s, started
    `2026-12-27T08:44:34Z`. Scratch pre-restore snapshots
    `pre-restore-20261227T084439Z.tar.gz` and
    `atlas-pre-restore-20261227T084439Z.archive.gz` were removed with the
    scratch environment. Post-restore counts were 27 collections, 9 users
    (1 admin, 8 viewer), 9 projects, 17 scan reports, 1 schedule, 0 scans,
    0 findings, 133 sessions, and 1 APScheduler job. The restored schedule was
    `burpsuit` (`0 0 1 * *`, UTC, `["sast","sca","secrets"]`, enabled,
    `last_status=success`). Manual steps included normalizing the SCP-copied
    checksum file back to LF (host checksum file SHA-256
    `ed42871f49dfdc62764321b93e16e1f193e889269726aed114c3c35cbc11b8e2`),
    using a bridge network because host iptables blocks container access to
    published ports, and using MongoDB 8.0.40 because 8.0.34 fails on the host
    kernel signature.
  - **Scratch-only authenticated and authorization checks:** two temporary
    scratch users (admin and viewer) with random in-memory passwords logged in
    `200`; `/api/auth/me` returned `200` with active roles. Unauthenticated
    `/api/auth/me`, `/api/admin/reports/all`, `/api/reports/`, and
    `/api/schedules` returned `401`; an invalid bearer token returned `401`.
    Admin `/api/admin/reports/all` returned `200` with all 17 reports, 17
    unique scan IDs, non-empty project names across 10 projects, 166 findings,
    and statuses completed 11 / failed 2 / pending 2 / running 2. Scoped
    `/api/reports/` returned 0 baseline reports for both temp accounts. Admin
    `/api/schedules` listed the restored `burpsuit` schedule; viewer schedule
    listing returned 0 entries, and viewer GET/run/toggle/DELETE on the
    restored schedule, viewer `/api/admin/reports/all`, viewer
    `/api/admin/users/all`, and viewer access to a restored project's detail
    and reports all returned `403`. A temporary scratch project and enabled
    schedule were created (`201`), the schedule's APScheduler job existed, and
    `POST /api/schedules/{id}/run` returned `200`. The scheduled scan completed
    with progress 100 and 0 findings; the schedule updated to
    `last_status=success`, and `/api/schedules/{id}/history` returned the
    completed scan. Admin scoped reports returned the single temp report with
    matching project name, scan ID, `master` branch, repository URL, and
    `["sast"]`; viewer scoped reports stayed at 0 and viewer access to the temp
    project returned `403`.
  - **Cleanup and teardown:** API cleanup deleted the temp schedule (`200`) and
    temp project (`204`); direct scratch cleanup removed both temp users and
    their 2 sessions, with no leftover temp users/sessions or APScheduler job.
    Counts returned exactly to baseline (27 collections, 9 users, 9 projects,
    17 reports, 1 schedule, 0 scans, 0 findings, 133 sessions). Scratch
    containers, volumes, network, host scratch directory
    `/opt/onyx/onyx-scratch-20261227T082929Z`, and local plaintext restore
    staging were removed; the encrypted off-instance archives and DPAPI key were
    retained. Existing production/restored operator accounts were not modified.
- `GET https://onyx.ajuna.website/health` at commit `b4b3a85` reported
  `healthy`, a connected database, configured AI, no issues or warnings, and
  the canonical 14-scanner inventory: 8 active (`ai-app`, `bandit`,
  `dependency-governance`, `detect-secrets`, `gitleaks`, `safety`, `semgrep`,
  `sops`) and 6 disabled. The image bundles Trivy `0.77.0` and reports it
  `installed: true` / `disabled` until `ENABLE_TRIVY=true` is added to the
  host's persisted `deploy/oracle/backend.env`. Checkov, CodeQL, Lynis, Nuclei,
  and ZAP are also disabled.
- GitHub Actions run `51325830677` passed all 12 jobs at `b4b3a85`, including
  the new `Real Scanner Fixtures` job enforcing installed real tools
  (`ONYX_REQUIRE_REAL_SCANNERS=1`), `Docker Build`, `Compose Smoke Test`, and
  `Promote Production`; the Oracle deploy completed and `/health` confirmed the
  commit live. The smoke test enforces a canonical 14-scanner response with at
  least one active scanner.
- Local verification at `b4b3a85`: backend 2384 passed, 15 skipped on Windows;
  frontend 108 files / 679 tests passed, lint has 0 errors, format check and
  production build succeeded. The real-tool fixture suite passed 9/9 locally
  with pinned Trivy `0.77.0`, GitLeaks `8.30.1`, SOPS `3.13.3`, Semgrep
  `1.182.1`, Bandit, detect-secrets, and built-ins on `PATH`. Shell syntax
  checks (`bash -n`) passed for the Oracle scripts; Docker image build/runtime
  verification was performed by CI and the Oracle deploy (no local Docker on
  this Windows host).
- `GET https://onyx.ajuna.website/` returned `200` through Cloudflare with HSTS,
  `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, a strict referrer
  policy, and a restrictive permissions policy.
- Public routes `/`, `/about`, `/documentation`, `/privacy`, `/terms`, `/legal`,
  `/contact`, and `/status` returned `200`; `/docs` returned `404` because the
  production deployment sets `ENABLE_DOCS=false`.
- `GET https://onyx.ajuna.website/health` at commit `66ccfba` reported healthy,
  a connected database, configured AI, no warnings, and four available
  scanners: Bandit, Semgrep, Safety, and GitLeaks. Shared state is reported as
  `disabled`, matching the single-worker Oracle deployment.
- GitHub Actions run `49889921523` passed all CI jobs at `8e31871`. CI run
  `49894541534` verified `ec22008` (the restored honest free Pricing section)
  through backend, frontend, E2E, compose, and deploy-asset jobs, but its Docker
  Build job failed on a Docker Hub token `401`; subsequent runs hit Docker Hub
  pull throttling from GitHub-hosted runners. The CI workflow now pulls service
  images and BuildKit base images through `mirror.gcr.io` while production
  Dockerfiles and deployment assets remain unchanged. CI run `49900562643`
  passed all jobs at `2cbf6fe`, and `production` fast-forwarded to that commit;
  CodeQL run `49900561720` also completed successfully. Documentation-only
  commits are promoted through the same CI path, so `/health` reports the
  current documentation commit while `2cbf6fe` remains the verified code
  release. CI run `49912314628` passed all seven jobs at `9d59d8d` (frontend
  toolchain upgrade and audit documentation) and promoted it to `production`.
  CI run `50284599914` passed all seven jobs at `66ccfba` and promoted that
  release; `/health` reports `66ccfba`.
- CI run `50285912615` passed all jobs at `1de08bd` (dependency audit and
  release verification documentation) and promoted it to `production`. CI run
  `50299233136` passed all seven jobs at `43a191a` (report PDF pagination fix)
  and promoted it; `GET https://onyx.ajuna.website/health` at `43a191a`
  reported healthy, a connected database, configured AI, four active scanners
  (Bandit, Semgrep, Safety, GitLeaks), and no issues or warnings.
- Local verification at `ec22008`: frontend lint clean, 70 test files / 485
  tests passed, production build succeeded; backend 1974 passed, 9 skipped.
- Dependency verification at `9d59d8d`: `npm audit` and
  `npm audit --omit=dev` report 0 vulnerabilities; frontend lint has 0 errors,
  70 test files / 485 tests pass, and production and Storybook builds succeed
  under Vite 6.4.6, Vitest 5.1.2, Storybook 11.0.7, and ESLint 9 flat config;
  backend 1974 passed, 9 skipped. `pip-audit -r backend/requirements.txt`
  reports only the 40 accepted-risk `filelock` 3.x advisories documented above.
- Verification at `66ccfba`: frontend lint has 0 errors and 492 tests pass;
  backend 1992 passed, 9 skipped locally.
- PDF export verification at `43a191a`: `html2pdf.js` was replaced with
  direct `html2canvas` + `jsPDF` per-page capture and A4 flow pagination so a
  long report is never rasterised into one oversized bitmap. Frontend lint has
  0 errors, formatting passes, 73 test files / 501 tests pass, the production
  build succeeds, and `npm audit --omit=dev` reports 0 vulnerabilities.
  Browser probes generated a 2-finding report (10 pages), an 80-finding report
  (50 pages), an oversized single-finding report (19 pages), and a long-line
  code report (30 pages); PDF inspection found zero blank page images, and the
  long-line code report had no overflowing pages.
- An authenticated code-scanning query returned zero open alerts on `master`
  after CodeQL run `49889920763` at `8e31871`; open-alert status at later
  commits and GitHub Dependabot alert counts require a new authenticated query
  (not yet approved). Local audits at these commits report zero frontend
  vulnerabilities and only the accepted-risk backend `filelock` advisories.
- The live public page serves the Pricing section with Hosted, Self-hosted, and
  Source options at `$0` (verified in the served JavaScript chunk), with no paid
  plans, trials, billing, or invented SLA claims.
- The encrypted off-instance backup copy and restore into an isolated scratch
  environment were verified on 2026-12-27 at `f540744` (stamp
  `20261227T082929Z`), including scratch-only authenticated login, reports,
  authorization boundaries, and a scheduled scan with temporary-account cleanup.
  Checks with real production operator credentials remain unperformed because
  those credentials are not available in this workspace. Live Atlas
  connectivity and hosted production scans are verified, but dedicated live
  Atlas persistence integration tests and live GitHub App callbacks remain
  unverified. A local `AutoFixService` live GitHub PR run passed (PR #27,
  cleaned up); GitLab and Bitbucket live MR/PR creation and hosted
  production-token SCM creation remain unverified pending credentials. The
  host's free disk space was about 11 GiB at the 2026-12-23 check (preflight
  warning below 20 GiB).

### External verification evidence

Completed host-side drill evidence is recorded here. Use
[PRODUCTION_VERIFICATION.md](PRODUCTION_VERIFICATION.md) for the remaining
operator checklist:

| Date | Commit | Drill | Result | Operator |
|---|---|---|---|---|
| 2026-12-27 | `f540744` | Oracle backup, encrypted off-instance copy, scratch restore, and scratch-only authenticated checks | Stamp `20261227T082929Z`: backup 43.39s; host checksum/gzip OK (`backend` 33,060,662 bytes `bb3938b8...`, Atlas 379,766 bytes `1a06bbe8...`); AES-256-GCM encrypted off-instance copy with DPAPI-protected key verified after temporary decryption and staging removal; isolated scratch restore 22.83s with 27 collections, 9 users (1 admin, 8 viewer), 9 projects, 17 reports, 1 schedule (`burpsuit`), 0 scans; scratch-only temp admin/viewer login 200, unauth 401, viewer boundaries 403, admin reports 17 with 166 findings, temp scheduled scan completed (progress 100, 0 findings); API/direct cleanup restored exact baseline (27 collections/9 users/9 projects/17 reports/1 schedule/0 scans/0 findings/133 sessions) and removed scratch containers, volumes, network, host scratch dir, and plaintext staging; production Atlas/volume and existing operator accounts untouched; no credentials/tokens recorded | OpenCode |
| 2026-12-27 | `f540744` | Redundant data copy cleanup, CI, Oracle deployment, and live checks | CI run `52080817509` passed all 12 jobs including `Promote Production`; Oracle auto-deploy `state=current`, `target`/`deployed` at `f540744c10201fa4fd9468d2218fcfdd31ec12c2`; live `/health` healthy, `production`, connected database (126.2 ms), 0 issues/warnings, 14/14 active/enabled/available scanners; host smoke test 0 failures/0 warnings; backend 2666 passed/16 skipped, frontend 125 files/752 tests passed, production build passed, `git diff --check` passed | OpenCode |
| 2026-12-27 | `66eff5e` | Scheduler cycle, delete-scope, and real-Git push fixes; final hosted verification | CI run `52068986953` passed all 12 jobs and CodeQL/Push run `52068986320` succeeded; Oracle promoted `66eff5e` (`deployed_at_utc=2026-12-27T06:47:34Z`), live `/health` healthy/production with Atlas connected and 14/14 scanners, host smoke test 0 failures/0 warnings; full backend suite 2666 passed/16 skipped; clean tracked-tree full CLI self-scan passed in 370.983s with 11 scanners, 3 expected opt-in skips, 0 findings, `scanner_errors=[]`; final hosted all-14 scan `dc087111-fca6-481a-ab8a-d264dcb9e5b3` / report `6b30ba3e1d60e34705124e65` completed in 268s with all 14 tools, 0 failed tools/stages, 100% stage coverage, 4 info ZAP Cache-Control advisories only (score 100.0), cleanup preserved all 17 pre-existing report IDs and removed all temp data; local live GitHub `AutoFixService` PR #27 verified and cleaned up; GitLab/Bitbucket and hosted production SCM creation unverified (no credentials/token); GitHub App live flow unverified (`GITHUB_APP_*` unset, no App registered/installed) | OpenCode |
| 2026-12-27 | `b833b8a` | Hosted all-14 scan and cleanup incident disclosure | Hosted scan `75a08e8b-9181-45e1-b299-8102d584aca0` / report `6b301c5a8f81e9d92b216823` completed in 269s with all 14 tools, 0 failed tools/stages, 100% stage coverage, 2 low CodeQL `py/cyclic-import` findings and 4 info ZAP Cache-Control advisories (score 98.0); cleanup removed 1 pending probe account but the buggy project DELETE route deleted 5 pre-existing legacy scan reports (no credentials, users other than the temp account, or projects affected); fixed at `b086529` with project-ID-scoped deletion and regression tests; final `66eff5e` cleanup preserved 17/17 pre-existing report IDs | OpenCode |
| 2026-12-27 | `a049562` | Authorized scan modes, self-scan hardening, and release verification | CI run `51942035109` passed all 12 jobs; live `/health` at `a049562` healthy, `production`, Atlas connected (126.1 ms), no issues or warnings, 14/14 active/enabled/available scanners, 0 disabled; `/api/scanners/health` healthy 14/14 with pinned versions; root `200` with hardened CSP/security headers; tracked-files-only full-profile CLI self-scan passed in 329.045s with 11 scanners, 3 expected opt-in skips, `scanner_errors=[]`, 2 low CodeQL `py/cyclic-import` findings; fresh authenticated production scan at `a049562` UNVERIFIED at that time (no operator credentials/SSH, self-registration requires email verification; later scans at `b833b8a`/`66eff5e` above) | OpenCode |
| 2026-12-26 | `a93c3ba` | Local CLI full self-scan and local timeout fix | Clean-clone `onyx scan --profile full` passed in 502.398s with 11 applicable scanners, expected opt-in skips only, `scanner_errors=[]`, 454 low findings (0 critical/high/medium); targeted CLI/gate/scanner tests 123 passed, 2 skipped; CI run `51904478540` passed all 12 jobs and Oracle auto-deploy promoted `a93c3ba` to `production` | OpenCode |
| 2026-12-26 | `6f407b1` | Full self-scan remediation and final production scan | CI run `51901665716` passed all 12 jobs; live `/health` healthy at `6f407b1`, production, Atlas connected (126.11 ms), 14/14 scanners active/available, no issues or warnings; CSP/security headers hardened; fresh scan `4cb4a007-7c49-47bd-b098-54141d03bd9c` / report `6b2f518f1865747e474c21ea` ran all 14 scanners in 268s with 0 failed tools/stages and 100% stage coverage: 511 findings (0 critical, 0 high, 0 medium, 487 low, 24 info), ZAP 20 info only, Lynis 33 low suggestions only | OpenCode |
| 2026-12-25 | `d9d3516` | Production scan hardening and fresh scan | CI run `51812848858` passed all 12 jobs and CodeQL run `51812847392` completed; live `/health` healthy with scanners active 14/14, disabled 0; frontend non-root `uid=101` with CSP/security headers; fresh scan `3a61240d-8f5a-4e7a-a53c-441b87d32c35` ran all 14 scanners (0 failed/skipped stages, 266s) and reduced non-test high/medium findings 252 -> 8 (6 ZAP CSP directives + 2 Lynis host items), with 148 test-only high/medium findings left visible | OpenCode |
| 2026-12-24 | `01469b5` | CLI scanner provisioning hardening deployed | Fresh-cache Windows/Linux 9/9 and 10/10 managed tools installed; Windows full non-DAST fixture 11/11 scanners, 0 errors; bundle/npm smoke passed; CI run `51551491754` passed all 12 jobs; live `/health` healthy with scanners active 14/14, disabled 0; `/api/scanners/health` available 14/14 with pinned versions | OpenCode |
| 2026-12-23 | `1337834` | All five remaining scanners activated in Oracle stack | Image verification 14/14 healthy; live `/health` scanners `active=14/14`, disabled 0; `/api/scanners/health` `available=14/14` with pinned versions; smoke 0 failures, 0 warnings; CI run `51416100778` passed all 12 jobs | OpenCode |
| 2026-12-23 | `b788880` | Trivy activation on persisted host config | `/health` healthy, scanners `active=9/14`, Trivy active; `/api/scanners/health` Trivy `0.77.0`; smoke 0 failures, 0 warnings | OpenCode |
| 2026-12-23 | `b788880` | In-place Oracle backup and restore | Stamp `20261223T131557Z`; checksums/gzip OK; backup 40s, restore 76s; Atlas 27 collections / 4 users before and after; post-restore smoke 0/0 and healthy `/health` | OpenCode |
| 2026-12-23 | `b788880` -> `a08021b` -> `b788880` | Automatic deploy rollback | Forced smoke-test failure triggered rollback to `b788880`; `/health` reported `b788880`; smoke passed | OpenCode |
| 2026-12-23 | `b788880` -> `730ea06` -> `b788880` | Manual rollback and resume | Rollback completed in 64s; `/health` reported `730ea06`; cleared marker and auto-deploy returned `production` to `b788880` with smoke 0/0 | OpenCode |
| 2026-12-23 | `b788880` | Oracle shell regression tests | `test-restore.sh` 12/12 and `test-rollback.sh` 10/10 on host; `bash -n` passed; CI run `51337769422` passed all 12 jobs | OpenCode |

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
- Project hard deletion is isolated to the deleted project: `ScanReport`
  records are removed only by `project_id` and `WebhookEvent` records only by
  related `scan_report_id`, and persisted APScheduler scans use the standalone
  textual entrypoint `services.scheduling.scheduled_entrypoint:run_scheduled_scan`
  to avoid a scheduler/service-registry import cycle
- Manual scans, scheduled scans, and SCM-triggered scans
- Project, webhook, and scheduled scans run the selected repository categories
  (SAST, secrets, SCA); unsupported categories are recorded and rejected instead
  of silently skipped, and the project UI only offers implemented scanners
- Advanced comprehensive/SAST/DAST/IaC scans share the repaired orchestrator
  report path and persist API-ready finding dictionaries
- PR security gate for GitHub Actions: exact base/head comparison,
  changed-files-only execution through disposable file mirrors, fail-on-new
  critical/high policy, base/head suppression trust, inline-suppression and
  repo-ignore-file hardening, scoped token transport, strict scanner failure
  handling, an idempotent API, and a stdlib CLI
- GitHub App gate: signed webhook, server-resolved PR base/head, durable
  run creation before acknowledgement, installation-token check runs, in-place
  re-evaluation with pending-event ordering, execution and publish claims, and
  fork-safe `refs/pull/{N}/head` clones
- Gate SARIF 2.1.0 export and stale-run recovery: authenticated SARIF
  download and CLI `--sarif`, interrupted queued/running reconciliation,
  unpublished-check republishing, and bounded pending re-evaluation
- Developer workflow: installable npm/pipx CLI with a default `gate` profile
  and a full 14-scanner local profile, normalized `--scanners` selection,
  explicit DAST (`--target-url`) and host-audit (`--host-audit`) opt-ins,
  per-scanner skip reasons, gate/full coverage in `onyx doctor`, changed-file
  scoping, marker-owned managed pre-commit and pre-push hooks, a stdio MCP server for local
  scans and gate/report access, and automatic pinned tool provisioning with
  SHA-256-verified release assets into a per-user cache (`onyx scanners
  list|install`, `ONYX_SCANNER_CACHE`, `--no-install` /
  `ONYX_DISABLE_TOOL_INSTALL=1`).
  Canonical scanner implementations live in `onyx_cli/scanning/scanners/` with
  backend compatibility shims.
- Fix-first workflow: `onyx fix` selects one current local finding, asks the
  bounded fix-agent for a validated patch, prints the diff by default, and only
  writes with `--apply`; the patched file is re-scanned and the original bytes
  are restored on verification failure. `--all` processes a deterministic,
  severity-ordered batch of up to `--max-fixes` findings (default 5, hard cap
  10), verifies each fix independently, restores only a failed finding's file,
  and restores the whole batch when the single post-fix test run fails.
  `--run-tests` or `--test-command` adds a bounded repository test run after
  the re-scan, with ONYX and provider credentials stripped from the child
  environment and output redacted. Also exposed as the `onyx_local_fix` MCP
  tool (single finding only).
- Local scans (gate and full profiles) quarantine repository scanner config
  (`.bandit`, `.checkov.yaml`/`.yml`, `.gitleaks.toml`, `.gitleaksignore`,
  `.semgrepignore`, `.trivyignore`, `.trivyignore.yaml`, `trivy.yaml`, `trivy-secret.yaml`, including
  nested files) only for the scan and restore it afterwards; `.sops.yaml` and
  `.sops.yml` stay in place for the SOPS scanner; changed-file mirrors are
  removed before returning
- The local CLI defaults to the four-scanner `gate` profile and supports
  `--profile full` for all 14 scanners. The npm bundle ships Bandit,
  detect-secrets, AI App Security, and Dependency Governance; missing tools for
  the other selected scanners are automatically provisioned from pinned
  upstream versions (release assets SHA-256 verified) into
  `~/.onyx/scanners/<platform-arch>/`, with isolated uv-managed Python
  environments for Python tools and tools already on PATH reused as-is. `onyx scanners list|install` inspects or pre-installs the
  managed tools; `--no-install` or `ONYX_DISABLE_TOOL_INSTALL=1` disables
  downloads and leaves missing tools skipped with reasons. DAST scanners require
  `--target-url` (Nuclei defaults to bounded low-request probes); Lynis requires
  `--host-audit` and runs on Linux/macOS only
- Parallel scanner execution with graceful degradation: a scan where some
  scanners fail but others succeed is recorded and displayed as `partial`
  (distinct from `completed` and `failed`), with failed tool names carried in
  report metadata and counted separately in analytics and admin dashboards
- 14 integrations: Semgrep, Bandit, Safety, GitLeaks, Detect-Secrets, SOPS,
  Dependency Governance, AI App Security, Trivy, ZAP, Nuclei, CodeQL, Checkov,
  Lynis
- All 14 scanner tools are bundled in the backend image at pinned versions and
  smoke-checked as UID 10001 at build time; the Oracle production stack enables
  all five optional integrations with `ENABLE_*=true` (verified live at
  `1337834`: 14/14 active and available with versions), while DAST target
  allowlists and Lynis host-audit opt-in remain enforced
- Deterministic AI App Security scanning for OWASP LLM prompt construction,
  unsafe model-output sinks, risky model loading, provider-key exposure,
  sensitive prompt logging, and MCP manifest risks; included in normal project
  scans and orchestrator SAST runs
- Deduplication, suppressions, scan history, and progress updates
- GitHub, GitLab, and Bitbucket webhook payload handling
- Repository URL credential rejection and redaction

### AI and triage

- Provider failover: Gemini, Groq, OpenRouter, Ollama; OpenAI legacy support
- Vulnerability explanation, risk assessment, and remediation guidance
- RAG chat with citations over the local knowledge corpus
- Prompt-injection screening
- Investigation and triage workflows
- Approval-gated auto-fix generation and PR/MR creation, including
  deterministic Python dependency upgrades: Safety findings for a single
  pinned `requirements.txt` package resolve the lowest OSV-reported fixed
  version and pass a one-line dependency gate; no model chooses the version.
  GitHub branch pushes reuse the cloned `origin` with URL-scoped token header
  env rather than passing GitPython's unsupported `push_url` keyword (which
  became an invalid `git push --push-url` CLI flag); verified with a real-git
  regression test and a live GitHub PR creation/cleanup run
- Optional IsolationForest anomaly detection (disabled by default)

### Reporting and compliance

- Multi-section scan reports and PDF download, with A4 flow pagination and
  per-page rasterisation so long findings reports export without blank pages
- Severity, trend, branch comparison, and remediation analytics
- SBOM generation in SPDX and CycloneDX
- Project-isolated secret history: automatic detection state, summaries, and
  trends; separate human response states (`needs_review`, `confirmed`,
  `rotated`, `false_positive`, `accepted_risk`) with curated revoke-first
  rotation guidance, bounded evidence note/reference/owner, per-record
  timelines, revision-guarded updates, and `SECRET_RESPONSE_UPDATED` audit
  events; manual detection-status edits are retired
- Per-user Jira issue integration: encrypted API tokens, strict HTTPS/public-host
  validation with redirects disabled and validated-IP pinning, bounded DNS,
  connection testing with verification metadata, and atomic idempotent
  finding-to-issue links with marker-based reconciliation and TTL cleanup,
  created only on explicit user action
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
  rollback, manual rollback, smoke tests, streaming backup/restore,
  first-admin bootstrap, and host-verified shell regression tests for restore
  and rollback
- Jenkins deployment pipeline with first-run bootstrap, frontend publishing,
  last-successful-commit tracking, and a marker-gated rollback script (retained
  as the AWS fallback)
- Reusable `deploy/` assets for systemd, nginx, production env examples,
  preflight/smoke checks, and TLS
- Grouped weekly Dependabot update PRs for pip, npm, and GitHub Actions;
  major-version upgrades stay manual
- GitHub rulesets block force-pushes and deletions on `master` and
  `production`; Dependabot alerts and security updates, secret scanning with
  push protection, private vulnerability reporting, and CodeQL default setup
  are enabled in repository settings
- API 500 responses never echo exception text; health and scanner checks report
  generic failures while logs retain scrubbed diagnostics
- Custom-rule identifiers and file patterns are constrained to their configured
  directories; repository rule testing requires `RULE_TEST_REPO_ROOT` and
  resolves requests only against enumerated directories, skipping symlinks and
  Windows junctions
- 2666 backend and 752 frontend tests, plus public and authenticated E2E flows
  covering registration, login, sidebar navigation, scans, WebSocket scan
  updates, and signed webhooks
- Optional Redis shared state for rate limits, scheduled-scan leases,
  cancellation flags, and WebSocket fan-out across backend workers

---

## Current Limitations

- The Oracle deployment is verified live through the Cloudflare Tunnel at
  `f540744` (cleanup commit; latest full-scan-verified release `66eff5e`) with
  healthy backend/frontend responses, Atlas connectivity, the canonical
  14-scanner inventory with all 14 active and available, hardened headers,
  public endpoint checks, verified final cleanup, and previously verified
  in-place backup/restore and rollback drills at `b788880`. The final fresh
  hosted all-14 production scan at `66eff5e` (2026-12-27) reported 0
  critical/high/medium/low findings and 4 informational OWASP ZAP Cache-Control
  advisories (score 100.0), with 0 failed tools/stages and 100% stage coverage.
  The earlier `b833b8a` hosted scan exposed 2 genuine low CodeQL
  `py/cyclic-import` findings, fixed at `b086529`; a cleanup call through the
  buggy project delete route during that scan removed 5 pre-existing legacy
  scan reports, and the deletion-scoping bug was fixed and regression-tested at
  `b086529`. The final `66eff5e` cleanup verified all 17 pre-existing
  scan-report IDs were preserved. The `20261227T082929Z` backup exists on the
  Oracle host and in an AES-256-GCM encrypted off-instance copy with a
  DPAPI-protected key on one operator Windows workspace; Atlas M0 has no
  managed backups, so `backup.sh` output plus an off-instance copy is the
  portable recovery path. Keep a second independent copy of the encrypted
  archives and key, and repeat key-recovery and restore drills periodically.
- The encrypted off-instance copy (stamp `20261227T082929Z`) and isolated
  scratch restore were exercised on 2026-12-27 at `f540744`, including
  scratch-only authenticated login, reports, authorization boundaries, and a
  scheduled scan with temp-account cleanup; production Atlas, the production
  backend volume, and existing operator accounts were untouched. Repeat
  post-restore checks with real production operator credentials when available,
  and add automation for periodic encrypted off-instance verification and
  scratch-restore drills.
- The EC2/Jenkins path is retained as a dormant fallback. Its rollback has not
  been exercised on the EC2 host. It restores code, services, and frontend
  assets; MongoDB Atlas data still requires a separate backup.
- Authenticated E2E runs only against a dedicated `_e2e` database with
  deterministic mock scanners; it does not exercise external repository clones
  or the production scanner binaries.
- Optional Redis state coordinates rate limits, scheduled-scan leases,
  cancellation flags, and WebSocket fan-out across backend workers. Scan
  execution and queuing remain process-local, so horizontal scan workers still
  need a queue. Each worker reconciles its APScheduler jobs with MongoDB every
  `SCHEDULE_SYNC_INTERVAL_SECONDS` (default 60), so schedule edits converge
  without a restart.
- Source checkouts need external scanner binaries on `PATH`; the backend image
  bundles all 14 scanners at pinned versions. Runtime safety controls still
  require an explicit allowlisted target URL for ZAP and Nuclei and explicit
  host-audit opt-in for Lynis.
- `pip-audit -r backend/requirements.txt` still reports 40 `filelock` 3.x
  advisories because Safety 3.8.1 caps `filelock<4.0`; its latest release and
  `main` branch still carry that cap and no fixed 3.x exists. Safety only uses
  `FileLock` (not the high-severity `ReadWriteLock` path), every advisory needs a
  local attacker beside the lock file, and the backend runs as a single non-root
  user; the accepted risk is recorded in `SECURITY.md` and should be revisited
  when Safety raises the cap.
- Compose starts Ollama only with the `local-ai` profile; pull a model before
  relying on local inference.
- ML databases/models live under the backend data volume on both deployments;
  backup retention and restore drills remain operational responsibilities.
- There is no S3/object-storage integration.
- Clone/push URLs created by older versions may still contain credentials;
  rotate affected tokens. New URLs reject embedded credentials.
- Compliance features produce mappings and reports; they do not certify an
  organization.
- No formal penetration test is included in this repository. Live GitHub PR
  creation through `AutoFixService` was verified locally against the real
  GitHub API (PR #27, fully cleaned up); live GitLab and Bitbucket MR/PR
  creation, hosted production SCM creation through stored project tokens/UI,
  and dedicated live Atlas/SCM integration tests remain unverified because no
  GitLab/Bitbucket credentials or production write-capable SCM token are
  configured.
- The final verified fresh production scan at `66eff5e` has 0 critical, 0 high,
  0 medium, and 0 low findings; 4 informational OWASP ZAP `10015`
  Cache-Control advisories remain. Hashed static assets intentionally use
  `Cache-Control: public, max-age=31536000, immutable`, while HTML and API
  responses use `no-store, max-age=0`; the advisory asks for static-asset
  cache review and does not indicate sensitive content is cached. The prior
  `6f407b1` baseline had 487 low and 24 info findings (Bandit, CodeQL, Lynis,
  ZAP, and Nuclei); the remaining 2 low CodeQL `py/cyclic-import` findings at
  `a049562`/`b833b8a` were fixed at `b086529`.
- Test paths are deliberately not blanket-suppressed, so scanner style and
  fixture findings remain visible and are triaged rather than hidden.
- The PR gate scans only changed files, using a disposable mirror of changed
  paths for each tree. The GitHub App path provides check runs;
  GitLab/Bitbucket integration does not exist.
- The v1 `/api/ci/gate` path still trusts the commit SHAs and policy supplied
  by an authenticated caller with `scan` permission; it does not resolve the
  current GitHub PR head server-side. The GitHub App path resolves the PR
  metadata from signed webhooks and uses server-held policy.
- GitHub App mode has not been verified against a live App registration,
  webhook endpoint, or test repository from this workspace. Production has
  `GITHUB_APP_ENABLED`, `GITHUB_APP_ID`, `GITHUB_APP_PRIVATE_KEY`, and
  `GITHUB_WEBHOOK_SECRET` unset, so registration/installation in GitHub and
  secure host configuration are still required. Unit tests mock the GitHub
  REST API; live installation, check-run, fork, and branch-protection behavior
  still needs a staging verification.
- A local `AutoFixService` run against the real GitHub API created, verified,
  and cleaned up PR #27 (`https://github.com/Sagar4173/ONYX/pull/27`) using a
  `git-credential-manager` token for `Sagar4173/ONYX`; the first attempt
  exposed the GitPython `push_url` bug fixed at `f734b50`. This did not exercise
  the hosted production UI/API or a stored production project token, and
  GitLab/Bitbucket creation remains unverified because no credentials are
  available locally or in production.
- GitHub App mode has no `check_run.rerequested` handling. Recovery is
  interval-based, so a crashed run can stay queued/running and a check can stay
  unpublished until the next pass. Crashes before check creation are repaired
  when recovery marks the run `error` and completes the check.
- A same-head re-evaluation can briefly leave the previous check visible until
  the background task reopens it. A same-name check owned by another App is
  failed closed rather than adopted. The re-evaluation bound is 2.
- The diff uses the base SHA from the triggering webhook. A base-branch advance
  without a pull-request event does not re-run the check until the next
  accepted event or commit; enable "Require branches to be up to date" or push
  a commit.
- Local scans fail closed when a selected scanner is unavailable unless the
  caller explicitly opts out with `--allow-incomplete`; similarly
  `--allow-scan-errors` permits a policy result despite scanner errors. Reports
  still mark incomplete coverage (`coverage.complete=false`) and list skipped
  scanners/reasons, so consumers must check coverage as well as status. Mode and
  profile opt-ins (DAST without a target, Lynis without host-audit) remain
  intentional skips. The npm standalone build and smoke test now cover `mcp`,
  `hooks`, `gate`, and fail-closed behavior; CI also runs the CLI packaging
  matrix on pull requests that touch CLI or packaging paths. The MCP server is
  dual-era, supporting modern `2026-07-28` stateless requests alongside the
  legacy `initialize` handshake through `2025-11-25`. Local `--staged` scans
  and managed hooks use exact Git object snapshots; `onyx hooks install` adds
  fast pre-commit secret scanning and a full pre-push gate by default, chains
  and restores foreign hooks, and exposes composable `onyx hooks run` commands.
- The npm CLI bundle carries four no-extra-tool scanners (Bandit,
  detect-secrets, AI App Security, Dependency Governance); missing tools for
  the other ten full-profile scanners are automatically downloaded into the
  managed cache unless disabled, with failures reported as skipped scanners
  with reasons. Semgrep's default rule pack can require network access. Safety
  3.x without an API key uses the unauthenticated `check --file` JSON path and
  reports scanner errors rather than returning a false-empty result. Full
  profile coverage is incomplete when DAST (`--target-url`) or Lynis
  (`--host-audit`) is not opted in, or when Lynis runs on Windows.
- DNS is validated before clone but not pinned for the later git resolution;
  use network egress restrictions for strong SSRF isolation.
- Secret response guidance is static. ONYX records human evidence and never
  validates, rotates, or revokes a credential.
- Secret records and trend points created before project scoping are claimed
  only when their scan ids resolve unambiguously to one project. Ambiguous or
  report-less legacy records stay hidden, and legacy trend points without a
  project id are excluded, so trend history restarts at the first scan after
  the release.

---

## Technology

| Layer | Technology |
|---|---|
| Frontend | React 18, Vite 6, Tailwind CSS 3, TanStack Query 5 |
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

Priority items, in practical order. Use
[PRODUCTION_VERIFICATION.md](PRODUCTION_VERIFICATION.md) to record evidence.

1. Keep the encrypted off-instance backup copy (`20261227T082929Z`) and
   DPAPI key replicated to a second independent location (separate cloud or
   offline media), test key recovery, and automate periodic encrypted-copy
   verification and scratch-restore drills. The current copy and key share one
   operator Windows workspace.
2. Repeat authenticated post-restore checks with real production operator
   credentials when available; scratch-only temporary-account login, reports,
   authorization boundaries, and scheduled-scan checks are now verified.
3. Keep the AWS EC2/Jenkins fallback deployable and exercise its rollback when
   that path is next used.
4. Configure GitLab and Bitbucket credentials securely (for example through git
   credential manager locally or host env in production) and run live MR/PR
   creation tests for both providers; exercise hosted production SCM creation
   through a production project token/UI.
5. Register and install a GitHub App, set `GITHUB_APP_*` values securely on the
   host, and verify webhook delivery, check runs, forks, and branch protection
   live.
6. Add dedicated live integration tests for MongoDB Atlas persistence and SCM
   providers beyond the completed hosted scans and local live GitHub PR proof.

---

## Documentation

- [Installation](INSTALLATION.md)
- [API Reference](API.md)
- [Architecture](ARCHITECTURE.md)
- [CI Security Gate](CI_GATE.md)
- [Production Verification](PRODUCTION_VERIFICATION.md)
- [Deployment](DEPLOYMENT.md)
- [User Guide](USER_GUIDE.md)
- [Security Policy](../SECURITY.md)
- [Contributing](CONTRIBUTING.md)
