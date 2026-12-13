# ONYX Completion Program

**Status:** 1.0 code scope complete; external verification pending

**Baseline:** `9c078df`, 1706 backend / 460 frontend tests, 186 OpenAPI paths / 214 operations, live `https://onyx.ajuna.website` healthy
**Goal:** close every known product gap with evidence, not feature counting.

## Sequencing rule

1. Verify production trust before adding surface area.
2. Finish reliability and remediation before enterprise breadth.
3. Do not add autonomous code changes without human approval and verification.
4. Every slice must be independently testable and leave the full suite green.

## Remaining workstreams

### A. Production trust (external access required)

| Item | Why it blocks completion | Evidence needed |
|---|---|---|
| Oracle backup, restore, and rollback drills | Recovery has never been exercised on the live host | Successful restore to a scratch database and a failed-health deploy rollback |
| Live GitHub App gate | Unit tests mock GitHub; branch protection is unproven | Real App installed on a test repo, check run, fork PR, failed merge |
| Live Atlas and SCM integration tests | Persistence and provider behavior are mocked | Staging run against Atlas and one real provider |
| Off-instance encrypted backups | The host volume is the only local copy | Archive copied to independent storage and restored |
| Optional scanner binaries | Only four scanners are active in production | Image or host package manifest with availability proof |
| Legacy SCM credential rotation | Older records may still contain credentials | Audit report and rotation record |

### B. Reliability and scale (code-only unless noted)

| Item | Status |
|---|---|
| Cross-worker scheduler sync | **Done** — periodic Mongo reconcile; see detailed plan |
| Scan queue and shared cancellation | **Cancel flags done** via Redis; scan queue and distributed execution remain |
| Dependency update policy | **Configured** via `.github/dependabot.yml`; grouped weekly minor/patch PRs, major upgrades manual |
| Custom dashboards | Later |

### C. Fix-first maturity

| Item | Status |
|---|---|
| Single-finding fix with re-scan | Done |
| Bitbucket PR creation | Done; auto-fix now opens GitHub, GitLab, and Bitbucket pull/merge requests |
| Bulk fixes across findings | Missing; one finding per proposal |
| Repository test execution after a fix | Missing; only the finding is re-scanned |
| Dependency upgrade PRs | Missing |
| Secret leak response (verify/revoke/rotate) | Missing; detection and history exist |

### D. Coverage

| Item | Status |
|---|---|
| 14 scanner integrations | Implemented |
| AI App Security scanner | Implemented |
| Optional scanner pack (Trivy, ZAP, Nuclei, CodeQL, Checkov, Lynis) | Not bundled; availability is deployment-specific |

### E. Enterprise and ecosystem

| Item | Status |
|---|---|
| SAML/OIDC beyond Google | Later |
| Organization and multi-tenant isolation | Later |
| Plugin API for scanners | Later |
| IDE extension | Later |

### F. AI-era guardrails

| Item | Status |
|---|---|
| Prompt construction, unsafe sink, model loading, key exposure, prompt logging, MCP manifest checks | Implemented |
| Runtime guardrails for AI-generated code and agent tool use | Not started; requires an evaluation plan |

## Exit criteria for “fully completed”

- Every item in workstream A has recorded evidence in `docs/PROJECT_STATUS.md`
  using [PRODUCTION_VERIFICATION.md](PRODUCTION_VERIFICATION.md).
- The 1.0 scope decisions below are recorded; no deferred item is presented as
  shipped.
- Full backend/frontend suites, OpenAPI inventory, lint, format, build, and live
  smoke checks pass at the release commit.

## 1.0 scope decisions

These are deliberately outside 1.0 so completion has a falsifiable meaning.

| Item | Decision | Rationale |
|---|---|---|
| Bulk fixes across findings | Post-1.0 | One reviewable proposal per finding preserves the approval and re-scan guarantee. |
| Repository test execution after a fix | Post-1.0 | Untrusted repository commands require an isolated runner with CPU, memory, and network limits; they must not run in the API container. |
| Dependency upgrade PRs for scanned repositories | Post-1.0 | Lockfile-aware resolution and provider-specific upgrade generation are a separate workflow from one-finding patch proposals. |
| Runtime guardrails for AI-generated code and agent tool use | Post-1.0 | Needs an evaluation plan and measured failure modes before enforcement. |
| Secret revocation/rotation API | Operator-run | Detection and history ship; revocation needs provider-specific credentials and an audited human action. |
| Horizontal scan queue | Post-1.0 | The supported deployment is one backend worker. Shared leases, cancellation flags, and scheduler reconciliation already cover multi-worker coordination. |
| SAML/OIDC, multi-tenant isolation, plugin API, IDE extension | Post-1.0 | Each is a separate product surface with its own security and migration work. |

## External access required from the operator

- Oracle host shell and Atlas credentials for recovery drills.
- GitHub App registration, private key, webhook secret, and a test repository.
- A real SCM project token for one live integration test.
- An object-storage destination for off-instance backups.

## Detailed plans

- [Cross-worker scheduler sync](2026-12-13-onyx-scheduler-sync.md) — done.
- Bitbucket pull-request creation for auto-fix — done, covered by
  `backend/tests/test_auto_fix_service.py`.
- Shared scan cancellation flags — done, covered by
  `backend/tests/test_scan_cancellation.py`.
- Next: execute the external drills in
  [PRODUCTION_VERIFICATION.md](../../PRODUCTION_VERIFICATION.md) and record the
  evidence in `docs/PROJECT_STATUS.md`.
