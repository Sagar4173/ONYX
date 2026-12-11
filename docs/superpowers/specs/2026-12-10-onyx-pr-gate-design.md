# ONYX PR Security Gate — Design Spec

Date: 2026-12-10
Status: approved for implementation planning (user approved the v1 design summary)
Scope: v1, GitHub pull requests, gate API + CLI first

## 1. Context

ONYX already scans repositories through manual scans, scheduled scans, and SCM
webhooks. Those flows create a `ScanReport`, run scanners asynchronously, store
findings, and notify the UI. They do not answer the question a reviewer asks on
every pull request:

> Did this change introduce a security issue that should block the merge?

The current webhook flow is fire-and-forget. It cannot return a pass/fail
result to CI, it scans the whole repository without a base/head comparison, and
there is no CLI. `ScanConfiguration.fail_on_critical` exists in the project
model but is not enforced anywhere. The repository clone helper has no access
token parameter, so private repositories cannot be scanned reliably.

The first prevention-oriented product step is a PR security gate that fails
only on **new** critical/high findings introduced by the pull request. Existing
debt remains visible in reports but does not block unrelated pull requests.

## 2. Goals

- Provide a server-authoritative gate for GitHub pull requests.
- Compare the exact `base_sha` and `head_sha` supplied by CI.
- Fail only new critical/high findings in files changed by the PR.
- Pass with warnings for new medium/low/info findings.
- Fail closed on clone/infrastructure failures and, by default, on scanner
  failures.
- Expose an asynchronous, idempotent gate API with polling.
- Ship a stdlib-only CLI with exit codes, JSON/text output, GitHub annotations,
  and a GitHub step summary.
- Support private repositories through the project's existing
  `repository.access_token`.
- Keep existing scan/report behavior intact.

## 3. Non-goals

- GitHub App, check runs, and branch-protection integration (v2).
- GitLab, Bitbucket, Azure DevOps (v2+).
- Changed-files-only scanner execution (v1.1; v1 scans both trees and filters
  findings by changed file).
- SCA/dependency, DAST, container, IaC, or CodeQL scanners in the gate profile.
- Blocking on pre-existing findings.
- Auto-fix from gate results.
- A gate history UI.
- SARIF export (v1.1).
- Local/pre-push scanning and MCP integration (future).
- Replacing the existing webhook/scheduled scan workflows.

## 4. Users and flows

**Security engineer (setup):**

1. Registers the repository as an ONYX project with a project access token for
   private repositories.
2. Creates an API token with `write:gate` (and optionally `read:gate`).
3. Adds the gate step to the repository's GitHub Actions workflow.

**Developer (pull request):**

1. Opens or updates a PR.
2. CI runs `python -m cli.onyx gate` with the PR base and head SHAs.
3. The CLI creates a gate run and polls until it reaches a terminal state.
4. The CLI prints new findings and GitHub annotations.
5. Exit code 0 passes, 1 blocks, 2 reports an infrastructure/scan error.

**Reviewer (rerun):**

- Rerunning CI for the same head SHA, profile version, and policy returns the
  cached result.
- Pushing a new commit creates a new run because `head_sha` changes.
- An `error` run is retried automatically; a passed or failed run can be
  rescanned with `force` when an operator deliberately wants a fresh result for
  the same SHA.

## 5. Architecture

```text
GitHub Actions
  └─ onyx CLI
       ├─ POST /api/ci/gate
       │    ├─ auth: JWT or API token (`write:gate`)
       │    ├─ resolve project by repository URL
       │    ├─ require project `scan` permission
       │    ├─ create or reuse GateRun (idempotency key)
       │    └─ start background task
       │         ├─ clone base @ base_sha
       │         ├─ clone head @ head_sha (optional fork URL)
       │         ├─ compute changed files by content hash
       │         ├─ scan both working trees (gate profile)
       │         ├─ compare findings by (rule_id, path) counts
       │         ├─ evaluate policy
       │         └─ persist terminal GateRun
       └─ GET /api/ci/gate/{gate_id} until terminal
```

The gate is a separate service path. It does not create a `ScanReport`, run AI
enrichment, send notifications, or update project statistics in v1. This keeps
the gate fast, deterministic, and independent of the existing scan workflow.

### Components

| Component | Responsibility |
|---|---|
| `backend/models/gate.py` | Gate request/response models, policy, `GateRun` document |
| `backend/services/gate/diff.py` | Path normalization and changed-file detection |
| `backend/services/gate/matching.py` | Finding normalization, keys, base/head comparison |
| `backend/services/gate/policy.py` | Fail/pass/error decision from new findings |
| `backend/services/gate/scanner.py` | Gate-profile scanner execution and suppressions |
| `backend/services/gate/service.py` | Persistence, idempotency, orchestration, clone/cleanup |
| `backend/routes/ci_gate.py` | `POST /api/ci/gate`, `GET /api/ci/gate/{gate_id}` |
| `backend/cli/onyx.py` | CI CLI, polling, output, annotations, exit codes |

## 6. API contract

### 6.1 `POST /api/ci/gate`

Request:

```json
{
  "repository_url": "https://github.com/acme/app",
  "head_repository_url": "https://github.com/fork/app",
  "base_sha": "0123456789abcdef0123456789abcdef01234567",
  "head_sha": "89abcdef0123456789abcdef0123456789abcdef",
  "policy": {
    "fail_on_new": ["critical", "high"],
    "warn_on_new": ["medium", "low", "info"],
    "fail_on_scan_error": true
  },
  "force": false
}
```

- `repository_url` is required and must pass the existing
  `validate_repo_url` host/credential checks.
- `head_repository_url` is optional. It supports fork PR heads on the same host
  (for example, a fork on GitHub). A token is only attached to the head clone
  when its host matches the base repository host.
- `base_sha` and `head_sha` must be full 40-character lowercase hexadecimal
  commit SHAs. Short SHAs and branch names are rejected. They must also differ;
  identical SHAs would produce an empty diff and are rejected with `400`.
- `policy` is optional. Omitted fields use server defaults.
- `force` is optional and defaults to `false`. When true, an existing terminal
  run for the same idempotency key is reset and executed again; queued or
  running runs are still reused.

Response status:

- `202 Accepted` when a new run is created or an existing terminal run is
  reset and scheduled for execution.
- `200 OK` when an existing queued, running, passed, or failed run is reused
  without scheduling new work.

Response body (`GateResponse`):

```json
{
  "gate_id": "5f0c6a2e-7f43-4a2c-9f8f-2a3c1d4e5f60",
  "status": "failed",
  "decision": "fail",
  "reason": "New blocking findings: 1 critical, 1 high",
  "summary": {
    "new_total": 2,
    "new_by_severity": {
      "critical": 1,
      "high": 1,
      "medium": 0,
      "low": 0,
      "info": 0
    },
    "changed_files": 4,
    "base_findings": 18,
    "head_findings": 20,
    "ignored_findings": 18
  },
  "new_findings": [
    {
      "rule_id": "rules.sql-injection",
      "title": "SQL injection",
      "description": "User input reaches a SQL query.",
      "severity": "critical",
      "source": "semgrep",
      "file": "src/db.py",
      "line": 42
    }
  ],
  "policy": {
    "fail_on_new": ["critical", "high"],
    "warn_on_new": ["medium", "low", "info"],
    "fail_on_scan_error": true
  },
  "scanner_errors": [],
  "scanners_used": ["bandit", "detect-secrets", "gitleaks", "semgrep"],
  "repository_url": "https://github.com/acme/app",
  "head_repository_url": "https://github.com/fork/app",
  "base_sha": "0123456789abcdef0123456789abcdef01234567",
  "head_sha": "89abcdef0123456789abcdef0123456789abcdef",
  "profile_version": "gate-v1",
  "created_at": "2026-12-10T10:00:00Z",
  "completed_at": "2026-12-10T10:00:42Z",
  "error_message": null,
  "reused": false
}
```

`status` values:

| Status | Meaning |
|---|---|
| `queued` | Persisted, task not started yet |
| `running` | Clone/scan in progress |
| `passed` | Policy pass |
| `failed` | Policy fail |
| `error` | Clone/scan/infrastructure failure |

`decision` values: `pass`, `fail`, `error`, or `null` while queued/running.

### 6.2 `GET /api/ci/gate/{gate_id}`

Returns the same `GateResponse`, including `head_repository_url` when the run
used a fork head. The caller must currently hold `scan` permission on the
project; project membership is re-checked on every read, so a removed member
loses access even if they created the run. If the project was deleted, the
creator can still read the historical run. Other callers receive `404` so gate
existence is not disclosed.

### 6.3 Authentication and scopes

- JWT or API token authentication through the existing
  `get_current_user` dependency.
- `POST /api/ci/gate` requires `write:gate` for API tokens.
- `GET /api/ci/gate/{gate_id}` accepts `read:gate` or `write:gate`, so a
  single write token can create and poll a run.
- JWT users are authorized by project permission (`scan`).
- API tokens are still bound to a user; project membership is checked after
  token authentication.
- The create endpoint is limited to 10 requests/minute and the read endpoint to
  60 requests/minute per client IP. `X-Forwarded-For` is honored only when
  `TRUST_PROXY_HEADERS=true`, because the header is attacker-controlled when no
  trusted proxy overwrites it.

### 6.4 Error responses

| Status | Condition |
|---|---|
| `400` | Invalid repository URL, embedded credentials, invalid SHA, or identical base/head SHAs |
| `401` | Missing or invalid credentials |
| `403` | Missing API scope or missing project `scan` permission |
| `404` | Project not registered for the repository, or gate not visible |
| `503` | Gate disabled by configuration, or database unavailable |
| `500` | Unexpected server failure; Starlette's default response is plain text and exposes no internals |

Handled failures raised as `HTTPException` use FastAPI's standard
`{"detail": "..."}` body. With debug disabled (the production default), an
unhandled exception produces Starlette's default plain-text `500` response,
which includes no traceback or internal detail.

## 7. Policy semantics

Default policy:

```python
GatePolicy(
    fail_on_new=[SeverityLevel.CRITICAL, SeverityLevel.HIGH],
    warn_on_new=[SeverityLevel.MEDIUM, SeverityLevel.LOW, SeverityLevel.INFO],
    fail_on_scan_error=True,
)
```

Rules:

1. Clone, repository-access, and other infrastructure failures always produce
   the `error` decision, regardless of `fail_on_scan_error`.
2. If any scanner error occurred and `fail_on_scan_error` is true, the decision
   is `error` regardless of findings.
3. If any new finding's severity is in `fail_on_new`, the decision is `fail`.
   `fail_on_new` wins over `warn_on_new` when a severity is in both lists.
4. Otherwise the decision is `pass`. New `warn_on_new` findings are reported
   in `new_findings` and in the CLI output as warnings.
5. `fail_on_scan_error=false` lets the gate pass despite scanner errors only,
   with the errors still visible in `scanner_errors` and the reason text. It
   does not override infrastructure failures.

The gate does **not** use `Project.scan_config.fail_on_critical` in v1. That
field describes a different, whole-report behavior and mapping it to the gate
would make pre-existing critical debt block every PR. It remains unused and is
recorded as a follow-up in section 16.

## 8. Changed-file scoping

The server computes the changed-file set itself; clients cannot supply or
narrow it.

1. Clone `base_sha` and `head_sha` into separate working trees.
2. Walk both trees and hash every regular file (SHA-256), skipping ignored
   directories: `.git`, `node_modules`, `vendor`, `.venv`, `venv`,
   `__pycache__`, `.mypy_cache`, `.pytest_cache`, `dist`, `build`, `.next`,
   and `target`.
3. A path is changed when it exists in only one tree or its content hash
   differs.
4. Normalize every finding path relative to its clone root, using forward
   slashes and no leading `./`.
5. Keep only findings whose normalized path is in the changed-file set.
6. Findings with no usable path are counted as `ignored_findings` and do not
   block.
7. `ignored_findings` counts head findings only: findings excluded because
   their file is not in the changed-file set or has no usable path. Base
   findings outside the changed-file set are not compared and are not counted.

This is provider-independent and avoids trusting a client-supplied diff. It
also works when the base commit is not an ancestor of the head commit.

**Known limitations:**

- A finding is scoped by the file it points at. A cross-file dataflow issue
  whose source changed but whose sink file is unchanged is not treated as new.
- Pure renames appear as a deletion plus an addition. A finding in a renamed
  file can be misclassified as new. Rename detection is deferred.
- Generated or ignored directories are outside gate scope.
- Whole-tree hashing is linear in repository size; v1 accepts this cost.

## 9. Finding matching

The existing `services/scanning/utils/comparison.py` fingerprint includes the
line number and is too fragile for a PR gate. The gate uses a count-based
multiset comparison instead.

Finding key:

```text
(rule_id, normalized_relative_path)
```

`rule_id` falls back to the finding title when a scanner reports no rule ID.
Line number, column, and title are not part of the key.

Algorithm:

1. Build a `Counter` of keys for scoped base findings and scoped head findings.
2. `new_counts = head_counts - base_counts` (positive counts only).
3. `existing_count = sum((base_counts & head_counts).values())`.
4. `fixed_count = sum((base_counts - head_counts).values())`.
5. Walk scoped head findings in deterministic order and emit a finding as new
   while its key has a positive remaining count.

Consequences:

- A line shift does not create a new finding.
- A second instance of the same rule in the same file does create a new
  finding (count increases).
- Fixing one instance while adding another is represented correctly.
- A finding that moves to a different file can be reported as a new finding in
  the destination file and a fixed finding in the source file.

Ordering for output: severity (critical first), file, line, rule ID.

## 10. Gate scan profile

Profile version: `gate-v1`.

Scanners:

| Scanner | Purpose | Options |
|---|---|---|
| Semgrep | Multi-language SAST | `rules` from `GATE_SEMGREP_RULES` (default `p/ci`), `--disable-nosem`, `--no-git-ignore` |
| Bandit | Python SAST | default low severity/confidence, `--ignore-nosec` |
| GitLeaks | Secret detection | `--no-git` to scan the checked-out tree, not history; `--ignore-gitleaks-allow` |
| detect-secrets | Secret detection | inline `allowlist secret` filter disabled; symlinks, non-regular files, and files over 5 MiB skipped |

Execution:

- Run both base and head scans in the same gate run. No baseline cache in v1.
- Run available scanners concurrently within a commit and sequentially across
  commits to limit host load.
- Skip scanners whose `is_available()` returns false. `scanners_used` lists only
  scanners that completed successfully, so reduced coverage is visible.
- Record each scanner exception, including a failed `is_available()` check, as
  a `scanner_errors` entry and continue with the other scanners.
- If no scanner is available, record an error; the default policy then fails
  closed.
- Gate-profile scans use strict result handling: unexpected exit codes, empty
  output, unparseable JSON, and Semgrep-reported scan errors become scanner
  errors instead of silent zero-finding results.
- Repository-supplied scanner configuration is quarantined inside the
  disposable clone before scanning: `.semgrepignore`, `.gitleaks.toml`, and
  `.gitleaksignore` are renamed to random in-clone names so a pull request
  cannot narrow the profile. A quarantine failure aborts the scan and makes the
  run an infrastructure `error`.
- Generated-directory exclusions (`.git`, `node_modules`, `vendor`, virtual
  environments, caches, `dist`, `build`, `.next`, `target`) are server-side
  values in the gate scan config, not repository-controlled ignore files.
- Suppressions come from `.security-suppressions.yaml` in the base commit. The
  head scan applies only rules that are byte-for-byte equivalent after YAML
  normalization in both commits. A pull request therefore cannot add, broaden,
  or remove a suppression to hide a finding. Suppression files must be regular
  files (no symlinks) and are capped at 1 MB.
- Deduplicate identical findings within a scan by
  `(rule_id, file, line, title)`.

### 10.1 Security deviations from the original v1 text

The original approved spec allowed each commit to apply its own suppression
file and did not define inline-suppression behavior. The security review found
that both rules let a pull request suppress its own findings. The implemented
deviations are:

1. Head suppressions must also exist identically in the base commit.
2. Inline suppressions are disabled for the gate profile: Bandit
   `--ignore-nosec`, Semgrep `--disable-nosem`, GitLeaks
   `--ignore-gitleaks-allow`, and detect-secrets inline allowlist removal.
3. Scanner ignore files committed in the repository are quarantined.
4. Identical `base_sha` and `head_sha` values are rejected.
5. Clone tokens are no longer placed in URLs; see section 11.
6. Gate clones disable HTTP redirects and reject non-canonical numeric hosts.
7. The read endpoint re-checks current project membership and is rate limited.

These deviations tighten the gate and do not change the request/response
contract except for the additional `head_repository_url` response field.

Scanner compatibility fixes required by this profile:

- `ScanConfig.semgrep_timeout` is currently missing, while
  `SemgrepScanner.scan` reads it. Add a default timeout.
- `BanditScanner._build_command` currently appends `-l l` / `-i l`, which adds
  stray positional arguments. Use Bandit's repeated short flags:
  `-l`, `-ll`, `-lll` and `-i`, `-ii`, `-iii`.
- `GitRepoCloner.clone_repository` reads `repo.active_branch.name` after a
  detached checkout of `commit_hash`, which raises. Use
  `repo.head.is_detached` and return `branch=None` for detached HEAD.

These are pre-existing defects that the gate would otherwise hit. Fixing them
is in scope because the gate depends on the affected code paths.

## 11. Clone and private-repository support

`GitRepoCloner.clone_repository` gains an optional `token` parameter:

```python
async def clone_repository(
    self,
    repo_url: str,
    branch: Optional[str] = None,
    commit_hash: Optional[str] = None,
    depth: int = 1,
    token: Optional[str] = None,
    follow_redirects: bool = True,
) -> Dict[str, Any]:
```

- Validate the original URL first (existing SSRF and credential checks).
- Tokens are never placed in the clone URL, process arguments, or metadata.
  For HTTPS URLs the token is sent as a URL-scoped
  `http.https://<host>[:port]/.extraHeader = Authorization: Basic <token:>`
  entry through git's environment-based config (`GIT_CONFIG_COUNT`,
  `GIT_CONFIG_KEY_n`, `GIT_CONFIG_VALUE_n`). The clone URL stays clean.
- A configured token requires an `https` URL. `http` and `git` URLs with a
  token are rejected, and `credential.helper` is reset so host credential
  helpers cannot replay it. SSH and scp-style URLs are left unchanged because
  they authenticate with keys.
- Gate clones pass `follow_redirects=False`, which sets
  `http.followRedirects=false`. Credentials therefore cannot be replayed to a
  redirect target. The default remains `True` for non-gate callers.
- `GIT_TERMINAL_PROMPT=0` prevents an interactive credential prompt from
  hanging a server-side clone.
- Never log the environment or an authenticated URL. Logs and errors use the
  original URL through `scrub_text`, which redacts userinfo and known token
  shapes.
- Returned metadata and API responses use `strip_url_credentials`.
- The token comes from the project's `repository.access_token`.
- For a fork head URL, attach the token only when the head scheme, host, and
  port match the base URL. This prevents sending the project token to an
  arbitrary host or over a downgraded scheme.
- Clone failures clean up partial directories and surface a scrubbed error.
- Environment-based git config requires Git 2.31 or newer on the ONYX host.

Private forks on a different host may fail unless the project token has access.
That failure produces a gate `error` and is documented as a v1 limitation.

## 12. Data model

`GateRun` (Beanie document, collection `gate_runs`):

| Field | Type | Notes |
|---|---|---|
| `gate_id` | str | UUID, unique index |
| `project_id` | str | Resolved ONYX project ID; used for read authorization |
| `repository_url` | str | Normalized base URL |
| `head_repository_url` | str? | Optional fork head |
| `base_sha` | str | Full SHA |
| `head_sha` | str | Full SHA |
| `profile_version` | str | `gate-v1` |
| `policy` | GatePolicy | Effective policy |
| `policy_hash` | str | Stable hash of canonical policy JSON |
| `idempotency_key` | str | Unique index |
| `status` | GateStatus | queued/running/passed/failed/error |
| `decision` | GateDecision? | pass/fail/error/null |
| `reason` | str | Human-readable decision reason |
| `new_findings` | list[GateFinding] | New findings in changed files |
| `scanner_errors` | list[str] | Scrubbed scanner error strings |
| `scanners_used` | list[str] | Scanners that ran |
| `changed_files_count` | int | Changed-file count |
| `base_findings_count` | int | Total findings in base scan |
| `head_findings_count` | int | Total findings in head scan |
| `ignored_findings_count` | int | Findings outside changed files |
| `created_by` | str | User ID |
| `created_at` | datetime | UTC |
| `started_at` | datetime? | UTC |
| `completed_at` | datetime? | UTC |
| `duration_seconds` | float? | Observed duration |
| `error_message` | str? | Scrubbed terminal error |

Indexes:

- `gate_id` unique
- `idempotency_key` unique
- `(repository_url, head_sha)` non-unique for history queries
- `created_at` descending

No TTL in v1. Gate-run retention/cleanup is a follow-up. The collection is
created by the existing Beanie initialization after adding `GateRun` to
`document_models`.

Idempotency key:

```text
sha256(normalized_repository_url | head_sha | profile_version | policy_hash)
```

The head SHA is globally unique per commit, so the key is stable across
runners and API instances.

A queued or running run is always reused; it may be executing right now, so a
request must not reset it. For a terminal run, a different `base_sha` than the
request resets and rescans it even when `force` is false: the same head commit
can be retargeted to a different base branch, and the comparison baseline would
otherwise be stale. An existing terminal `error` run is also reset and retried
automatically; `passed`/`failed` runs are reused unless `force` is set.

## 13. CLI

Command (v1):

```bash
python -m cli.onyx gate \
  --api-url "$ONYX_API_URL" \
  --repository "$GITHUB_REPOSITORY" \
  --base-sha "${{ github.event.pull_request.base.sha }}" \
  --head-sha "${{ github.event.pull_request.head.sha }}"
```

Arguments and environment:

| Flag | Env fallback | Meaning |
|---|---|---|
| `--api-url` | `ONYX_API_URL` | ONYX base URL |
| `--token` | `ONYX_API_TOKEN` | API token |
| `--repository` | `GITHUB_REPOSITORY` | Base repository URL or `owner/repo` |
| `--head-repository` | GitHub event `head.repo.clone_url` | Fork head repository |
| `--base-sha` | GitHub event `pull_request.base.sha` | Base commit |
| `--head-sha` | GitHub event `pull_request.head.sha` or `GITHUB_SHA` | Head commit |
| `--fail-on-new` | policy default | Comma-separated severities |
| `--warn-on-new` | policy default | Comma-separated severities |
| `--allow-scan-errors` | `false` | Set `fail_on_scan_error=false` |
| `--force` | `false` | Reset and rerun an existing terminal gate |
| `--json` | `false` | Emit the full JSON response |
| `--timeout` | `900` | Polling timeout in seconds |

GitHub context detection:

- Only active when `GITHUB_ACTIONS=true`.
- Repository URL is built from `GITHUB_SERVER_URL` + `GITHUB_REPOSITORY` when
  the value is `owner/repo`.
- `GITHUB_EVENT_PATH` is parsed as JSON for base/head SHAs and the fork clone
  URL.
- `GITHUB_STEP_SUMMARY` is appended with a Markdown summary when set.

Exit codes:

| Code | Condition |
|---|---|
| `0` | `status == "passed"` |
| `1` | `status == "failed"` |
| `2` | `status == "error"`, network failure, missing input, timeout, or auth error |

Output:

- Default: human-readable summary with repository, SHAs, changed files, new
  findings by severity, and each new finding with severity/rule/file/line.
- `--json`: the raw `GateResponse` JSON.
- GitHub Actions: `::error` annotations for new findings whose severity is in
  `fail_on_new`, `::warning` for other new findings, and a step summary table.

The CLI is stdlib-only (`argparse`, `json`, `urllib`, `time`, `os`, `sys`).
Packaging as a pip console script is deferred; `python -m cli.onyx` is the v1
entry point.

## 14. Security considerations

| Risk | Control |
|---|---|
| SSRF via repository URLs | `validate_repo_url` host/IP checks on base and head URLs; octal/hex/integer/short-form IPv4 and option-like hosts rejected; gate clones disable HTTP redirects |
| Token leakage to arbitrary hosts | Token sent only to the exact HTTPS host/port as a scoped `http.extraHeader`; fork token only when scheme, host, and port match; redirects disabled |
| Token leakage in URLs or process arguments | Clone URL stays clean; token travels through environment-based git config, never argv; `GIT_TERMINAL_PROMPT=0`; no host credential helper |
| Token leakage in logs/errors | Never log the clone environment; `scrub_text` on errors; `strip_url_credentials` in metadata/responses |
| Credentials embedded in request URLs | `has_embedded_credentials` model validator plus `validate_repo_url` |
| PR suppresses its own findings | Head scan uses only suppression rules that exist identically in base and head; repo ignore files quarantined; inline `nosec`/`nosemgrep`/`gitleaks:allow`/detect-secrets allowlists disabled |
| Scanner failure hides findings | Strict exit-code, empty-output, JSON, and Semgrep-error checks; failed scanners are omitted from `scanners_used` and recorded in `scanner_errors` |
| Path traversal in clone paths | Existing sanitized clone directory names and containment check |
| Finding path traversal | Normalizer rejects `..` and paths outside the clone root |
| Symlink or special-file scanning | detect-secrets skips symlinks, non-regular files, and files over 5 MiB; suppression files reject symlinks |
| Untrusted scanner output | Findings are data only; descriptions are truncated; no shell interpolation of finding fields |
| Scanner execution on untrusted code | Semgrep/Bandit are static; Gitleaks/detect-secrets use regex; no repository code is executed |
| Expensive scans / abuse | Authentication, project `scan` permission, create/read rate limits, scanner timeout, suppression size cap, `GATE_ENABLED` kill switch |
| Secret material in API output | Scanner secret values are masked by the existing scanners; raw output is not exposed by the gate response |
| Duplicate runs | Unique idempotency key; duplicate-key race returns the existing run |
| Unauthorized gate reads | Current project `scan` permission re-checked on every read; otherwise 404 |
| Spoofed client IP | `X-Forwarded-For` honored only when `TRUST_PROXY_HEADERS=true`; rightmost entry used |

### 14.1 Accepted residual risks (v1 contract)

These are deliberate v1 limitations. Changing them requires a new design
decision because they alter the approved request contract:

1. The caller supplies `repository_url`, `base_sha`, `head_sha`, and `policy`.
   The gate proves that the supplied commits have the configured properties; it
   does not prove that the head SHA is the pull request's current GitHub head or
   that the caller is GitHub itself. Protect CI secrets and pin the workflow
   revision.
2. The policy is caller-supplied, so a caller with `scan` permission can submit
   a weaker policy. Deployments that need an enforced policy should validate
   requests at the CI layer until server-side policy storage is added.
3. The idempotency key is `(repository_url, head_sha, profile_version,
   policy_hash)`; it excludes `base_sha` and `head_repository_url`. A terminal
   run is reset when CI supplies a different base SHA. Queued/running runs are
   always reused. Any project member with `scan` permission can request a
   forced reset.
4. Scanner availability is operational: missing scanner binaries are skipped,
   and `scanners_used` reports the reduced coverage. The gate does not require
   all four scanners to be installed.
5. DNS is resolved during URL validation and again during clone. A
   DNS-rebinding attacker who controls the hostname could change the answer
   between the two lookups. Redirects are disabled, but v1 does not pin the
   resolved address or enforce network egress policy.
6. Generated and ignored directories remain outside gate scope by design.
7. Clone working trees share the configured temp root. Directory names are
   sanitized and contained, but v1 does not add per-run OS users or mount
   isolation.
8. `error_message` is visible to the run creator and current project members.
   It is scrubbed and length-limited but can include scanner or clone context.

The gate response intentionally excludes repository access tokens, clone
paths, raw scanner output, and full scanner descriptions beyond a truncated
preview.

## 15. Observability

- Log at `INFO`: gate created, reused, started, completed, status, counts,
  duration, repository URL (without credentials), base/head SHAs.
- Log at `WARNING`: scanner unavailable, scanner error, gate policy error.
- Log at `ERROR`: clone failure, unexpected gate failure, with `scrub_text`.
- Never log tokens, authenticated URLs, raw secret values, or full finding raw
  output.
- Metrics and tracing are a follow-up; v1 uses structured log messages.

## 16. Discovered pre-existing defects (out of scope, must not be forgotten)

Static inspection and a runtime check found defects in the existing scan
engine that are independent of this gate:

1. `ScanOrchestrator.run_scan` constructs
   `services.scanning.base.models.ScanResult`, a Pydantic model that requires
   `scanner` and `duration_seconds`, with fields (`metrics`, `start_time`,
   `end_time`, `scanners_used`) that the model does not define and without the
   required fields. A runtime call raises `pydantic.ValidationError`. This
   affects scheduled scans and `ScanWorkflow`.
2. `EnhancedScanningWorkflow._execute_security_scans` calls
   `ScanOrchestrator.scan_repository`, which does not exist. The surrounding
   `except` block logs "Security scans failed" and returns a failed scan
   result, so webhook scans can complete with zero findings.
3. `ScanOrchestrator` creates `SuppressionEngine()` without a config path, so a
   repository's `.security-suppressions.yaml` is not loaded by that path.
4. `Project.scan_config.fail_on_critical` is stored but never enforced.
5. There is no SARIF export, local/pre-push scanner, MCP server, or GitHub App.

The gate plan fixes only the scanner/ clone compatibility issues it directly
depends on (Semgrep timeout, Bandit flags, detached-HEAD metadata). A separate
"scan engine repair" plan is recommended before relying on webhook or
scheduled scans in production. The gate itself is independently testable and
does not use the broken orchestrator.

## 17. Verification strategy

Unit tests:

- Path normalization and changed-file detection (modified, added, deleted,
  unchanged, ignored directories, traversal).
- Finding key and count-based matching (line shifts, duplicate counts, fixed,
  ignored, unscoped, deterministic order).
- Policy evaluation (default fail/pass, scan error, allow-scan-errors, custom
  severities, fail-over-warn precedence).
- Clone token transport (URL stays clean, scoped `extraHeader`, HTTP token
  rejection, redirect disabling), host canonicalization, detached-HEAD
  metadata, and clone failure cleanup.
- Gate scanner runner (multiple scanners, unavailable scanner,
  availability-check failure, scanner error, no scanners, suppression
  intersection, head-only/modified/removed suppression, repo config
  quarantine, strict scanner flags and exit codes, detect-secrets symlink and
  inline-allowlist behavior).
- Gate service (create/reuse/force, idempotency, happy path, clone error,
  scan error, cleanup, response mapping, base suppression wiring, current
  membership re-check).
- Routes (auth, project missing, permission denied, new run, reused run,
  identical SHA rejection, creator read, unauthorized read, gate disabled,
  `head_repository_url` response).
- Rate limiter (forwarded-header trust on/off).
- CLI (payload construction, GitHub context, polling, exit codes, annotation
  escaping, text output, step summary).

Integration/verification:

- Full backend `pytest`.
- `ruff check` on changed backend files.
- Manual API smoke test with a real local repository and mocked scanners (or
  a controlled test remote).
- Security review of token handling, SSRF boundaries, and API authorization.

## 18. Rollout and compatibility

- `GATE_ENABLED` defaults to `true`; deployment can disable the endpoints
  without removing the code.
- New configuration:
  - `GATE_SCAN_TIMEOUT_SECONDS` (default `600`)
  - `GATE_SEMGREP_RULES` (default `p/ci`)
- Existing database documents are unaffected. Beanie creates the
  `gate_runs` collection and indexes on startup.
- Existing API tokens need the new scopes; users create a new token with
  `write:gate` (and optionally `read:gate`).
- The clone helper's `token` parameter is optional, so existing callers keep
  working. A caller that supplies a token with an `http` or `git` URL now
  receives `RepoCloneError`; use HTTPS for authenticated clones. Gate clones
  pass `follow_redirects=False`.
- Git 2.31+ is required on the ONYX host for environment-based clone config.
- Gate-profile suppressions are now base∩head rather than per-commit; update
  any operator guidance that expected a pull request's new suppression file to
  take effect before merge.
- Scanner fixes improve existing behavior; they do not change the public API.
  The gate response gains `head_repository_url`.
- Documentation: new `docs/CI_GATE.md`; updates to `docs/API.md`,
  `docs/ARCHITECTURE.md`, `docs/PROJECT_STATUS.md`, and `backend/.env.example`.

## 19. Future work

- v1.1: scan only changed files, SARIF output, baseline scan cache reuse.
- GitHub App with `contents:read`, `pull_requests:read`, `checks:write`,
  `metadata:read`, and a required "ONYX Security Gate" check.
- SCA/dependency findings mapped to changed manifests.
- IaC and container gate profiles.
- Gate history and UI.
- Auto-fix suggestions attached to gate failures.
- GitLab/Bitbucket/Azure DevOps providers.
- Local/pre-push CLI using the same gate profile without the API.
- MCP server for IDE/agent integration.
- Gate-run retention policy and cleanup.
- Stale `running` gate-run recovery after a backend crash.
- Fix the pre-existing scan-engine defects in section 16.
