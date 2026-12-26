# Production Verification Checklist

This checklist collects the evidence that cannot be produced from the
repository alone. Complete each section on the deployed host or provider
account, then record the date, commit, operator, and result in
[PROJECT_STATUS.md](PROJECT_STATUS.md).

The application code is at the commit that contains this document. Run
`git rev-parse --short HEAD` on the host and use that value in every record.

---

## 1. GitHub App pull-request gate

Configuration details are in [CI_GATE.md](CI_GATE.md#github-app-check-run-mode).

- [ ] Register a GitHub App for `https://<onyx-host>`.
- [ ] Grant **Pull requests: read**, **Checks: read and write**, and **Metadata:
      read**.
- [ ] Subscribe to pull-request and installation events.
- [ ] Set `GITHUB_APP_ENABLED=true`, `GITHUB_APP_ID`,
      `GITHUB_APP_PRIVATE_KEY`, and `GITHUB_WEBHOOK_SECRET` on the host.
- [ ] Confirm the webhook endpoint returns a successful delivery in GitHub.
- [ ] Open a pull request that adds a known vulnerable line to a test
      repository. Record the check-run name, conclusion, and run URL.
- [ ] Confirm a clean pull request gets a success conclusion.
- [ ] Open a pull request from a fork. Confirm the base repository is cloned,
      the head SHA is verified, and no token is sent to the fork host.
- [ ] Add `ONYX Security Gate` as a required check on the test branch.
- [ ] Push a vulnerable change. Confirm the merge button is blocked while the
      check fails, then confirm the merge is allowed after the fix.
- [ ] Redeliver a webhook from the App page. Confirm the duplicate is handled
      and the same run is reused.

**Evidence:** App ID, test repository, PR URLs, check-run URLs, branch-protection
screenshot or API response, and redelivery result.

---

## 2. Oracle backup and restore

Runbook: [deploy/oracle/README.md](../deploy/oracle/README.md).

- [x] Run `deploy/oracle/scripts/backup.sh` on the host. Record the stamp.
  (2026-12-23, `b788880`: stamp `20261223T131557Z`, backup 40 seconds.)
- [ ] Copy the two archives and `SHA256SUMS-<stamp>` to independent storage.
  (Pending; requires confirmation for copying application/Atlas data off the
  instance.)
- [x] On the host, run `sha256sum -c SHA256SUMS-<stamp>` and `gzip -t` on both
  archives. (Both archives OK:
  `backend-data-20261223T131557Z.tar.gz`
  `081a67424b6dd91cc172f93799b6fe251862961b441e041af8d4351c8fadfc3d`,
  `atlas-20261223T131557Z.archive.gz`
  `0e0c23be3a02fe048164f4db529cf48df00d9214bed8826fb0b41b46c1093c4d`.)
- [ ] On the off-instance copy, run `sha256sum -c SHA256SUMS-<stamp>` and
  `gzip -t` on both archives.
- [x] Restore the backend volume and Atlas in place with
  `restore.sh all <stamp>`. (Stopped frontend and cloudflared, ran
  `ONYX_RESTORE_YES=1 bash deploy/oracle/scripts/restore.sh all 20261223T131557Z`;
  backup 40s, restore 76s, drill total 138s. Atlas reported 27 collections and
  4 users before and after; pre-restore snapshots were
  `pre-restore-20261223T131641Z.tar.gz` and
  `atlas-pre-restore-20261223T131641Z.archive.gz`.)
- [ ] Restore the backend volume and Atlas into a scratch environment with
  `restore.sh all <stamp>`.
- [x] Confirm `/health`, public smoke checks, and unauthenticated API boundaries
  after restore. (`/health` healthy at `b788880`, smoke 0 failures / 0 warnings,
  invalid login `401`, unauthenticated reports and schedules `401`, public
  stats `200`.)
- [ ] Confirm authenticated login, reports, and a scheduled scan work after the
  restore. (Operator credentials were not available in this workspace.)
- [x] Record the restore duration and any manual steps. (Frontend and
  cloudflared were stopped for the drill and restarted afterward; backend and
  Atlas were restored by the script. Five stale failed-drill `pre-restore-*`
  artifact sets were removed after success; no staging volumes remain.)

**Evidence:** stamp `20261223T131557Z`; SHA-256 hashes above; host-side
verification and in-place restore at `b788880` on 2026-12-23 (OpenCode). No
off-instance copy is recorded yet.

---

## 3. Deploy auto-rollback and manual rollback

- [x] Deploy a deliberately failing post-deploy check with
  `deploy/oracle/scripts/deploy.sh` and confirm automatic rollback restores
  the previous healthy commit. (2026-12-23 at `b788880`: local drill commit
  `a08021b` forced the post-deploy smoke test to fail; `deploy.sh` reported
  `Attempting automatic rollback` and rolled back to `b788880`; `/health`
  reported `b788880` and the smoke test passed. The forced failure was in the
  smoke-test step; a healthcheck-timeout failure was not separately triggered
  on the host.)
- [x] Run `deploy/oracle/scripts/rollback.sh` to a recorded previous commit and
  confirm the service becomes healthy. (2026-12-23: rolled back from `b788880`
  to `730ea06`; rollback completed in 64 seconds, `/health` reported
  `commit=730ea06`, and the checkout was detached at the target. Trivy stayed
  active and the smoke test passed.)
- [x] Confirm the deploy state file and logs record both outcomes.
  (`deploy/oracle/.state/deployed_commit` recorded the rollback target,
  `auto_deploy_failed_commit` blocked redeploying `b788880`, and after
  `auto-deploy.sh --clear-failure` auto-deploy fast-forwarded `production` back
  to `b788880` and reported `state=deployed`, `reason=success`. The detour
  marker for the auto-rollback drill was `a08021b`; the host returned to
  `production` at `b788880` with `previous_commit=730ea06`.)
- [x] Confirm Atlas data is not restored by code rollback; document that a
  database restore is a separate action. (`rollback.sh` changes only the Git
  checkout and images/containers; Atlas restore is a separate `restore.sh`
  mode.)

**Evidence:** commits before/after `b788880` -> `a08021b` -> `b788880` (auto)
and `b788880` -> `730ea06` -> `b788880` (manual); `/health` results, smoke
tests, 64-second manual rollback, host state files, and drill logs observed on
2026-12-23 (OpenCode).

---

## 4. Live provider integration

- [ ] Run one scan against the production Atlas cluster with a real repository.
- [ ] Confirm the report, findings, metadata, and project statistics persist.
- [ ] Create a pull request through approval-gated auto-fix on GitHub, GitLab,
      and Bitbucket. Record each PR/MR URL.
- [ ] Confirm the re-scan removes the targeted finding and the approval gate
      remains required.

**Evidence:** scan IDs, report URLs, PR/MR URLs, re-scan result.

---

## 5. Scanners

The backend image bundles all 14 scanners: Bandit, Safety, Detect-Secrets,
Semgrep `1.182.1`, GitLeaks `8.30.1`, Trivy `0.77.0`, SOPS `3.13.3`, Checkov
`3.4.15`, CodeQL `2.27.7`, Lynis `3.1.7`, Nuclei `3.11.1` with templates
`v10.5.4`, OWASP ZAP `2.17.1` with headless Java 21, and the built-in AI App
Security and Dependency Governance scanners. The Oracle example
`deploy/oracle/backend.env.example` and the host's persisted
`deploy/oracle/backend.env` enable all five optional integrations with
`ENABLE_*=true`; the smoke test requires 14/14 active, available, and
version-reporting scanners.

- [x] Check `/health` and record which of Semgrep, Bandit, Safety, Gitleaks,
      Trivy, Lynis, ZAP, Nuclei, CodeQL, Checkov are available.
      (Isolated runtime check on 2026-12-23 of the exact candidate image under
      Compose limits: UID 10001, 4 GB memory, 2 CPUs, cap-drop ALL,
      no-new-privileges. `/api/scanners/health` equivalent reported
      `overall_status=healthy`, `available_count=14/14`, `enabled_count=14`,
      `disabled_count=0`: ai-app `1.0.0`, bandit `1.9.4`, checkov `3.4.15`,
      codeql `2.27.7`, dependency-governance `1.0.0`, detect-secrets `1.5.0`,
      gitleaks `8.30.1`, lynis `3.1.7`, nuclei `3.11.1`, safety `3.8.1`,
      semgrep `1.182.1`, sops `3.13.3`, trivy `0.77.0`, zap `2.17.1`.)
- [x] Install or document the scanners the deployment intends to support.
      (All five were added to `backend/Dockerfile` at pinned versions with
      build-time checksum/proof checks and documented in README, installation,
      user, team, architecture, security, and Oracle guides.)
- [x] Re-check `/health` after installation. (Verified live on 2026-12-23 at
      commit `1337834`: `https://onyx.ajuna.website/health` reported healthy
      with `active=14/14`, `enabled=14`, `disabled=0`; public
      `/api/scanners/health` reported `overall_status=healthy`,
      `available_count=14/14`, and all versions listed above; the Oracle smoke
      test passed 21 checks with 0 failures and 0 warnings. Re-verified live on
      2026-12-26 at `6f407b1`: `/health` reported `healthy`, `production`,
      connected database (126.11 ms), no issues or warnings, and 14/14
      active/enabled/available scanners; `/api/scanners/health` reported
      healthy, 14/14 available with the pinned versions above; live headers
      include the explicit-origin CSP without `style-src 'unsafe-inline'` plus
      HSTS, `X-Frame-Options`, `X-Content-Type-Options`, referrer policy, and
      permissions policy; the Oracle deploy smoke test passed with 0 failures
      and 0 warnings. Re-verified live on 2026-12-27 local
      (`2026-12-26T18:58Z`) at `a049562`: `/health` reported `healthy`,
      `production`, connected database (126.1 ms), no issues or warnings, and
      14/14 active/enabled/available scanners; `/api/scanners/health` reported
      healthy 14/14 with the pinned versions; the root response returned `200`
      with hardened headers. A fresh authenticated all-14 production scan at
      `a049562` was not completed because operator credentials and Oracle SSH
      were unavailable; the last verified fresh production scan remains
      `4cb4a007` at `6f407b1` below.)
- [x] Run one scan that exercises each newly available scanner.
      (On the exact candidate image under the limits above: Checkov scanned the
      Terraform fixture in 3.3s with 10 findings; CodeQL created and analyzed a
      Python database in 18.6s with valid SARIF and zero fixture findings;
      Lynis ran a non-root host audit in 61.2s with 35 findings; Nuclei ran an
      allowlisted template scan in 0.1s with 10 findings; ZAP started its
      daemon with `-Xmx1024m`, directed a 28.9s scan at the allowlisted local
      fixture, and returned 10 findings. A fresh production all-14-self-scan on
      2026-12-26 at `6f407b1` (scan
      `4cb4a007-7c49-47bd-b098-54141d03bd9c`, report
      `6b2f518f1865747e474c21ea`) completed in 268s with all 14 tools in report
      metadata, 0 failed tools or stages, and 100% stage coverage: 511
      findings, 0 critical, 0 high, 0 medium, 487 low, 24 info; ZAP returned
      20 info-only findings, Lynis 33 low suggestions only, Bandit 316 low
      (stored under the report's legacy Semgrep bucket), CodeQL 138 low, and
      Nuclei 4 info.)

**Evidence:** container/image verification logs and live Oracle verification on
2026-12-23 at commit `1337834`: public `/health` (14/14 active, 0 disabled),
public `/api/scanners/health` (healthy, 14/14 available with pinned versions),
Oracle smoke test 0 failures / 0 warnings, CI run `51416100778` passed all 12
jobs, and isolated runtime scan results for all five newly enabled scanners.
Re-verified live on 2026-12-26 at `6f407b1`: `/health`, `/api/scanners/health`,
security headers, fresh all-14 production scan `4cb4a007` (0
critical/high/medium findings), and CI run `51901665716` passing all 12 jobs.
Re-verified live on 2026-12-27 local (`2026-12-26T18:58Z`) at `a049562`:
`/health`, `/api/scanners/health`, security headers, and CI run
`51942035109` passing all 12 jobs. The fresh authenticated all-14 production
scan at `a049562` remains unverified (operator credentials and Oracle SSH were
unavailable; the last verified fresh production scan is `4cb4a007` at
`6f407b1`). Recorded in [PROJECT_STATUS.md](PROJECT_STATUS.md).

---

## 6. Credential rotation

- [ ] Audit project repository URLs and scan reports for embedded credentials.
- [ ] Revoke any token that may have appeared in a historical URL.
- [ ] Issue replacement tokens with least privilege.
- [ ] Update the affected project records and confirm the next scan succeeds.
- [ ] Record the rotation date without recording the secret.

**Evidence:** audit query or report, list of affected projects (no token
values), rotation date, follow-up scan result.

---

## Completion rule

An item is complete only when its evidence is recorded in
[PROJECT_STATUS.md](PROJECT_STATUS.md). A mocked test or a code review is not a
substitute for live provider evidence.
