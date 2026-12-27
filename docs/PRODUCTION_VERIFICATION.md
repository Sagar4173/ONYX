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

**Evidence:** Not yet completed live. On 2026-12-27 production has
`GITHUB_APP_ENABLED`, `GITHUB_APP_ID`, `GITHUB_APP_PRIVATE_KEY`, and
`GITHUB_WEBHOOK_SECRET` unset, and no App is registered or installed; all
checklist items above remain pending user-side GitHub App creation/installation
and secure host configuration. Unit tests mock the GitHub REST API only.

---

## 2. Oracle backup and restore

Runbook: [deploy/oracle/README.md](../deploy/oracle/README.md).

- [x] Run `deploy/oracle/scripts/backup.sh` on the host. Record the stamp.
  (2026-12-27 at `f540744`: stamp `20261227T082929Z`, backup 43.39 seconds,
  rc 0. Earlier 2026-12-23 at `b788880`: stamp `20261223T131557Z`, backup 40
  seconds.)
- [x] Copy the two archives and `SHA256SUMS-<stamp>` to independent storage.
  (2026-12-27: encrypted the archives with AES-256-GCM
  (`ONYXBK1 + 12-byte nonce + ciphertext/tag`) and copied them off-instance
  with `manifest.json` and `SHA256SUMS-20261227T082929Z` under
  `%USERPROFILE%\ONYX-offsite-backups\oracle\20261227T082929Z`; the Windows
  DPAPI CurrentUser key blob is stored outside the backup directory at
  `%USERPROFILE%\.onyx-backup-keys\offsite-aes256gcm-v1.dpapi`. Temporary
  pre-encryption plaintext staging was removed.)
- [x] On the host, run `sha256sum -c SHA256SUMS-<stamp>` and `gzip -t` on both
  archives. (2026-12-27 at `f540744`: both archives and gzip integrity OK.
  `backend-data-20261227T082929Z.tar.gz` 33,060,662 bytes, SHA-256
  `bb3938b8ec3e489094d7e1349892c3f9fd2c90ff8c611019a3f3cc33f71b6fdf`;
  `atlas-20261227T082929Z.archive.gz` 379,766 bytes, SHA-256
  `1a06bbe85001fdb7d35cc6426fa5e901ece68be0aa75563e45e11e99ba46f159`.
  Earlier 2026-12-23 at `b788880`:
  `backend-data-20261223T131557Z.tar.gz`
  `081a67424b6dd91cc172f93799b6fe251862961b441e041af8d4351c8fadfc3d`
  and `atlas-20261223T131557Z.archive.gz`
  `0e0c23be3a02fe048164f4db529cf48df00d9214bed8826fb0b41b46c1093c4d`.)
- [x] On the off-instance copy, run `sha256sum -c SHA256SUMS-<stamp>` and
  `gzip -t` on both archives. (2026-12-27: decrypted the two `.enc` files into
  temporary plaintext staging using the DPAPI key; both archive SHA-256
  checksums and `gzip -t` passed, the backend tar contained 12 members, and
  the Atlas archive decompressed to 2,676,718 bytes. Plaintext staging was
  removed afterward; the encrypted archives, manifest, checksum file, and key
  were retained.)
- [x] Restore the backend volume and Atlas in place with
  `restore.sh all <stamp>`. (Stopped frontend and cloudflared, ran
  `ONYX_RESTORE_YES=1 bash deploy/oracle/scripts/restore.sh all 20261223T131557Z`;
  backup 40s, restore 76s, drill total 138s. Atlas reported 27 collections and
  4 users before and after; pre-restore snapshots were
  `pre-restore-20261223T131641Z.tar.gz` and
  `atlas-pre-restore-20261223T131641Z.archive.gz`.)
- [x] Restore the backend volume and Atlas into a scratch environment with
  `restore.sh all <stamp>`. (2026-12-27 at `f540744`: ran
  `restore.sh all 20261227T082929Z` in an isolated scratch Compose project on
  Oracle with its own bridge network, backend volume, and MongoDB 8.0.40
  container; production Atlas and the production backend volume were
  untouched. Both archive checksums and integrity checks passed, staged backend
  data was non-empty, and the scratch Atlas restore verified 27 collections.
  Restore rc 0 in 22.83 seconds, started `2026-12-27T08:44:34Z`; scratch
  pre-restore snapshots were `pre-restore-20261227T084439Z.tar.gz` and
  `atlas-pre-restore-20261227T084439Z.archive.gz` and were removed with the
  scratch environment. Restored scratch data held 27 collections, 9 users
  (1 admin, 8 viewer), 9 projects, 17 scan reports, 1 schedule, and 0 scans.
  One manual step: normalized the SCP-copied
  `SHA256SUMS-20261227T082929Z` back to LF line endings before restore because
  the host checksum file is LF; the normalized file matched the host checksum
  file SHA-256
  `ed42871f49dfdc62764321b93e16e1f193e889269726aed114c3c35cbc11b8e2`.)
- [x] Confirm `/health`, public smoke checks, and unauthenticated API boundaries
  after restore. (2026-12-23 at `b788880`: `/health` healthy, smoke 0
  failures / 0 warnings, invalid login `401`, unauthenticated reports and
  schedules `401`, public stats `200`. 2026-12-27 in scratch at `f540744`:
  `/health` returned `200` healthy/production/connected with the deployed
  commit; unauthenticated `/api/auth/me`, `/api/admin/reports/all`,
  `/api/reports/`, and `/api/schedules` returned `401`, and an invalid bearer
  token returned `401`.)
- [x] Confirm authenticated login, reports, and a scheduled scan work after the
  restore. (2026-12-27 at `f540744`, scratch-only temporary admin and viewer
  accounts with random in-memory passwords: both logged in `200` and
  `/api/auth/me` returned active `admin`/`viewer` roles. Admin
  `/api/admin/reports/all` returned `200` with total 17, 17 unique scan IDs and
  non-empty project names (10 unique projects), 166 findings, and statuses
  completed 11 / failed 2 / pending 2 / running 2. Scoped `/api/reports/`
  returned 0 baseline reports for both temporary accounts. Admin
  `/api/schedules` returned the restored enabled `burpsuit` schedule
  (`0 0 1 * *`, UTC, `["sast","sca","secrets"]`, `last_status=success`), while
  the viewer schedule list was empty and viewer GET/run/toggle/DELETE on that
  schedule, viewer admin report/user endpoints, and viewer restored project
  detail/reports all returned `403`. A temporary scratch project and enabled
  schedule were created (`201`), the schedule's APScheduler job was present,
  and `POST /api/schedules/{id}/run` returned `200`. The scheduled scan
  completed with progress 100 and 0 findings; the schedule updated to
  `last_status=success` and `/history` returned the completed scan. Admin
  scoped reports showed the single temp report with matching project name,
  scan ID, `master` branch, repository URL, and `["sast"]`; viewer scoped
  reports stayed at 0 and viewer access to the temp project returned `403`.
  Cleanup deleted the temp schedule (`200`), temp project (`204`), and temp
  users/sessions (2 users, 2 sessions), left no leftover job/users/sessions,
  and restored exact baseline counts: 27 collections, 9 users, 9 projects,
  17 reports, 1 schedule, 0 scans, 0 findings, 133 sessions. Existing
  production/restored operator accounts were not modified.)
- [x] Record the restore duration and any manual steps. (2026-12-27: backup
  43.39 seconds, scratch restore 22.83 seconds. Manual steps were normalizing
  the checksum file line endings, using a scratch bridge network because host
  iptables blocks container access to published ports, using MongoDB `8.0.40`
  because `8.0.34` does not start on the host kernel signature, and inserting
  bcrypt-hashed scratch-only temporary users before cleanup. Scratch
  containers, volumes, network, host scratch directory, and local plaintext
  restore staging were removed afterward. Earlier 2026-12-23: frontend and
  cloudflared were stopped for the drill and restarted afterward; backend and
  Atlas were restored by the script. Five stale failed-drill `pre-restore-*`
  artifact sets were removed after success; no staging volumes remain.)

**Evidence:** stamp `20261227T082929Z` at deployed commit `f540744`
(2026-12-27): host backup and gzip verification, AES-256-GCM encrypted
off-instance copy verified after decryption and plaintext staging removal,
isolated scratch restore, scratch-only authenticated login/report/authorization
and scheduled-scan checks, exact cleanup to baseline, and teardown of scratch
resources. Sanitized evidence was captured locally; no credentials or tokens
were recorded. Earlier stamp `20261223T131557Z` in-place restore at `b788880`
(2026-12-23) is recorded above.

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

- [x] Run one scan against the production Atlas cluster with a real repository.
      (2026-12-27 at `66eff5e`: hosted all-14 `full_assessment` scan
      `dc087111-fca6-481a-ab8a-d264dcb9e5b3` / report
      `6b30ba3e1d60e34705124e65` cloned
      `https://github.com/Sagar4173/ONYX` (`master`) through the production
      backend connected to Atlas, with 14/14 tools, 0 failed tools/stages, 100%
      stage coverage, and 4 informational ZAP Cache-Control findings only.)
- [ ] Confirm the report, findings, metadata, and project statistics persist.
      (Report, findings, tool metadata, stage coverage, and tags were persisted
      and read back through the API at `66eff5e`; project statistics were not
      separately checked, and the temporary project/report were removed during
      verified cleanup that preserved all 17 pre-existing scan-report IDs.)
- [ ] Create a pull request through approval-gated auto-fix on GitHub, GitLab,
      and Bitbucket. Record each PR/MR URL. (GitHub verified locally against
      the real API on 2026-12-26/27: PR #27
      `https://github.com/Sagar4173/ONYX/pull/27` from `AutoFixService` was
      created, verified, closed, and its branch deleted. This did not exercise
      the hosted production UI/API or a stored production token. GitLab and
      Bitbucket remain unverified because no credentials are configured locally
      or in production. The first GitHub attempt exposed and fixed the
      GitPython `push_url` bug at `f734b50`.)
- [ ] Confirm the re-scan removes the targeted finding and the approval gate
      remains required. (Not exercised live; approval-gate behavior is covered
      by unit tests.)

**Evidence:** Hosted scan `dc087111-fca6-481a-ab8a-d264dcb9e5b3` / report
`6b30ba3e1d60e34705124e65` at `66eff5e`; live GitHub PR #27
`https://github.com/Sagar4173/ONYX/pull/27` (local `AutoFixService` run; PR
closed, branch deleted, queued workflow run cancelled); GitLab/Bitbucket,
hosted production SCM creation, and post-fix approval re-scan remain unverified
pending credentials/production write token.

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
      `a049562` was not completed at that time because operator credentials and
      Oracle SSH were unavailable; subsequent hosted verification at `b833b8a`
      and `66eff5e` restored host access and completed the scans. Re-verified
      live on 2026-12-27 at `66eff5e`: `/health` reported `healthy`,
      `production`, connected database, no issues or warnings, and 14/14
      active/enabled/available scanners; `/api/scanners/health` returned
      healthy 14/14 with pinned versions; the root returned `200` with CSP,
      HSTS, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`,
      referrer policy, permissions policy, and `Cache-Control: no-store,
      max-age=0`. The final hosted all-14 scan at `66eff5e` (scan
      `dc087111-fca6-481a-ab8a-d264dcb9e5b3`, report
      `6b30ba3e1d60e34705124e65`) ran in 268s with all 14 tools, 0 failed
      tools/stages, 100% stage coverage, 0 critical/high/medium/low findings,
      and 4 informational OWASP ZAP `10015` Cache-Control advisories (score
      100.0); cleanup preserved all 17 pre-existing report IDs. The earlier
      `b833b8a` hosted scan (`75a08e8b-9181-45e1-b299-8102d584aca0` / report
      `6b301c5a8f81e9d92b216823`) ran all 14 tools in 269s and reported 2 low
      CodeQL `py/cyclic-import` findings (fixed at `b086529`) plus 4
      informational ZAP advisories.)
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
      Nuclei 4 info. The final hosted all-14 scan at `66eff5e` (2026-12-27)
      exercised all 14 tools with `failed_tools=[]`, `failed_stages=[]`, 100%
      stage coverage, and 4 informational ZAP Cache-Control advisories only.
      A clean tracked-files-only full-profile CLI self-scan at `66eff5e` also
      passed in 370.983s with 11 applicable scanners, 3 expected opt-in skips,
      `scanner_errors=[]`, and 0 findings.)

**Evidence:** container/image verification logs and live Oracle verification on
2026-12-23 at commit `1337834`: public `/health` (14/14 active, 0 disabled),
public `/api/scanners/health` (healthy, 14/14 available with pinned versions),
Oracle smoke test 0 failures / 0 warnings, CI run `51416100778` passed all 12
jobs, and isolated runtime scan results for all five newly enabled scanners.
Re-verified live on 2026-12-26 at `6f407b1`: `/health`, `/api/scanners/health`,
security headers, fresh all-14 production scan `4cb4a007` (511 findings; 0
critical/high/medium, 487 low, 24 info), and CI run `51901665716` passing all
12 jobs. Re-verified live on 2026-12-27 at `66eff5e`: host
`HEAD=production=deployed_commit=66eff5e8e9786ae55edd37d83849568bcf60ee3e`
(`deployed_at_utc=2026-12-27T06:47:34Z`), host smoke test 0 failures / 0
warnings, `/health` healthy/production with Atlas connected and 14/14
active/enabled/available scanners, `/api/scanners/health` healthy 14/14 with
pinned versions, hardened headers, CI run `52068986953` passing all 12 jobs,
CodeQL/Push run `52068986320` success, clean local full-profile CLI scan with 0
findings in 370.983s, final hosted scan
`dc087111-fca6-481a-ab8a-d264dcb9e5b3` (268s, all 14 tools, 0 failed
tools/stages, 100% stage coverage, 4 informational ZAP Cache-Control findings
only, score 100.0, cleanup preserving 17/17 pre-existing report IDs), and the
disclosed `b833b8a` cleanup incident (5 pre-existing legacy reports deleted by
the buggy delete route; fixed at `b086529` with regression tests). GitLab and
Bitbucket live MR/PR creation and the live GitHub App flow remain pending
credentials/App registration. Recorded in [PROJECT_STATUS.md](PROJECT_STATUS.md).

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
