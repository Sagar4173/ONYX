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

- [ ] Run `deploy/oracle/scripts/backup.sh` on the host. Record the stamp.
- [ ] Copy the two archives and `SHA256SUMS-<stamp>` to independent storage.
- [ ] On the copy, run `sha256sum -c SHA256SUMS-<stamp>` and
      `gzip -t` on both archives.
- [ ] Restore the backend volume and Atlas into a scratch environment with
      `restore.sh all <stamp>`.
- [ ] Confirm `/health`, login, reports, and a scheduled scan work after the
      restore.
- [ ] Record the restore duration and any manual steps.

**Evidence:** backup stamp, archive hashes, off-instance destination, restore
log, post-restore `/health` and login result.

---

## 3. Deploy auto-rollback and manual rollback

- [ ] Deploy a deliberately failing health change with
      `deploy/oracle/scripts/deploy.sh` and confirm automatic rollback restores
      the previous healthy commit.
- [ ] Run `deploy/oracle/scripts/rollback.sh` to a recorded previous commit and
      confirm the service becomes healthy.
- [ ] Confirm the deploy state file and logs record both outcomes.
- [ ] Confirm Atlas data is not restored by code rollback; document that a
      database restore is a separate action.

**Evidence:** commits before/after, deploy logs, `/health` output, rollback
duration.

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

## 5. Optional scanners

- [ ] Check `/health` and record which of Semgrep, Bandit, Safety, Gitleaks,
      Trivy, Lynis, ZAP, Nuclei, CodeQL, Checkov are available.
- [ ] Install or document the scanners the deployment intends to support.
- [ ] Re-check `/health` after installation.
- [ ] Run one scan that exercises each newly available scanner.

**Evidence:** `/health` before/after, installed versions, scan IDs.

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
