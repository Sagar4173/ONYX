# ONYX CI Security Gate

The ONYX PR security gate fails a pull request only when the change introduces
new critical or high findings in files the pull request touches. Pre-existing
findings remain visible in normal scans but do not block unrelated work.

## How it works

1. CI posts the exact `base_sha` and `head_sha` to `POST /api/ci/gate`.
2. ONYX clones both commits into separate temporary working trees.
3. ONYX hashes both trees and computes the changed-file set itself.
4. ONYX builds a disposable mirror of the changed paths in each tree and scans
   only those files with the fixed `gate-v1` profile: Semgrep, Bandit,
   GitLeaks (`--no-git`), and detect-secrets, with inline suppressions
   disabled.
5. Findings from the two changed-file mirrors are compared by
   `(rule_id, normalized path)` counts. Suppressions must exist identically in
   base and head.
6. The policy fails on new critical/high findings, passes with warnings for
   other new findings, fails closed on clone errors, and fails closed by
   default on scanner errors.
7. The gate returns `passed`, `failed`, or `error`; the CLI maps that to exit
   codes `0`, `1`, and `2`.

The gate does not create a `ScanReport`, run AI enrichment, send notifications,
or update project statistics. It is a separate, fast, deterministic path.

## GitHub App check-run mode

`GITHUB_APP_ENABLED=true` adds a server-authoritative path. GitHub delivers
signed pull-request webhooks, ONYX resolves the pull-request metadata itself,
and ONYX reports a check run named `ONYX Security Gate` (configurable) on the
pull-request head commit. The existing `/api/ci/gate` API/CLI path stays
available and independent; the two paths share the scanner pipeline and policy
model but have separate triggers, credentials, and idempotency keys. The v2
idempotency and `force` permission changes for the API path are described below.

### Required App permissions

| Permission | Access | Purpose |
|---|---|---|
| Contents | Read | Clone the base commit and fetch `refs/pull/{N}/head` |
| Pull requests | Read | Receive pull-request webhook events |
| Checks | Read and write | Create, reopen, and complete the required check run |
| Metadata | Read | Read repository metadata (implicit for GitHub Apps) |

Subscribe the App to the `pull_request`, `installation`, and
`installation_repositories` events. No contents-write, issues, or statuses
permission is needed. The App never pushes code.

### Register and enable the App

1. In GitHub, open **Settings -> Developer settings -> GitHub Apps -> New GitHub
   App**.
2. Set the homepage to the ONYX URL. Set the webhook URL to
   `https://<onyx-host>/api/github/webhook`. Generate a random webhook secret
   (at least 32 bytes) and store it as `GITHUB_WEBHOOK_SECRET`.
3. Grant the repository permissions above and subscribe to the three events.
4. Generate a private key and download the PEM file. Put its contents in
   `GITHUB_APP_PRIVATE_KEY`; literal `\n` escapes are accepted.
5. Install the App on the account or organization that owns the repositories
   and select the repositories ONYX may scan.
6. Set `GITHUB_APP_ENABLED=true`, `GITHUB_APP_ID`, and the key/secret, then
   restart ONYX. A misconfigured App leaves `/api/github/*` at `503`; it does
   not affect the v1 gate API.
7. As an admin, call `POST /api/github/installations/sync` or wait for the
   `installation` webhook. The sync marks installations missing from GitHub as
   suspended; it never stores tokens.
8. As a project owner or a member with `manage_settings`, configure the project
   through `PUT /api/github/gate-config/{project_id}`.

Roll out in this order: deploy with `GITHUB_APP_ENABLED=false`, register the
App, install it on one test repository, configure the project, verify the check
on a test pull request without requiring it, then add it to branch protection
and expand to more repositories.

### Environment

| Variable | Default | Meaning |
|---|---|---|
| `GITHUB_APP_ENABLED` | `false` | Enables the webhook and configuration routes |
| `GITHUB_APP_ID` | unset | Numeric App ID as a string |
| `GITHUB_APP_PRIVATE_KEY` | unset | App private key PEM; `\n` escapes allowed |
| `GITHUB_WEBHOOK_SECRET` | unset | HMAC-SHA256 secret for webhook deliveries |
| `GITHUB_API_URL` | `https://api.github.com` | GitHub REST base URL; HTTPS only |
| `GITHUB_HOST` | `github.com` | Web host used to parse project repository URLs |
| `GITHUB_WEBHOOK_MAX_BYTES` | `5000000` | Maximum accepted webhook body |
| `GATE_STALE_RUN_SECONDS` | `3600` | Queue/run age before a run is treated as interrupted |
| `GATE_RECOVERY_INTERVAL_SECONDS` | `300` | Interval between recovery passes |

Recovery runs one pass in the background after startup and then every
`GATE_RECOVERY_INTERVAL_SECONDS`. Installation tokens are held in memory only
and are never persisted or returned.

### Configure a project

The project `repository.url` must be a plain `https://` URL on `GITHUB_HOST`
that identifies `owner/repo`. SSH and git-protocol URLs are rejected because
the installation token is transported only over HTTPS.

```bash
curl -X PUT "$ONYX_API_URL/api/github/gate-config/$PROJECT_ID" \
  -H "Authorization: Bearer $ONYX_JWT" \
  -H "Content-Type: application/json" \
  -d '{
    "installation_id": 12345,
    "repository_full_name": "acme/app",
    "enabled": true,
    "policy": {
      "fail_on_new": ["critical", "high"],
      "warn_on_new": ["medium", "low", "info"],
      "fail_on_scan_error": true
    },
    "check_name": "ONYX Security Gate"
  }'
```

`repository_full_name` is optional; when supplied it must match the project URL
case-insensitively, and the stored value is always lowercase. A repository can
be configured for only one project across all installations. Disabling a config
stops new events but keeps that reservation until the config is deleted.

Related routes:

```text
GET    /api/github/gate-config/{project_id}
PUT    /api/github/gate-config/{project_id}
DELETE /api/github/gate-config/{project_id}
GET    /api/github/installations
POST   /api/github/installations/sync
```

Config routes require a JWT and project `manage_settings`; installation routes
require an admin JWT. API tokens are not accepted on `/api/github/*`. A
repository-access check runs on every enabled write, so a disabled config can
always be repaired or removed even when the installation is broken.

Changing `check_name` changes the required check context. Update branch
protection to the new name; in-flight runs keep the name they were created
with. A config or policy change does not by itself re-evaluate open pull
requests. The next accepted event or new commit applies it.

### What triggers an evaluation

| Event action | Behavior |
|---|---|
| `opened`, `synchronize`, `reopened` | Run unless the pull request is a draft |
| `ready_for_review` | Run |
| `edited` with `changes.base` | Run; the base comparison changed |
| other `edited`, closed, or non-open | Ignore |
| any other event | Ignore after delivery dedupe |

A delivery is acknowledged with `202` only after the gate run is durably
stored. The webhook does not call GitHub; the background task creates or
reopens the check and scans. Webhook responses are limited to `GITHUB_WEBHOOK_MAX_BYTES`
and must carry a valid `X-Hub-Signature-256`, `X-GitHub-Event`, and
`X-GitHub-Delivery`. GitHub does not retry failed deliveries automatically.
An `error` delivery, an accepted delivery whose run is `ERROR`, and a terminal
run whose check is still unpublished are reprocessed when the delivery is
redelivered from the App's webhook page.

### Check context and re-evaluation

A check context is `(base repository, head SHA, check name)`. ONYX keeps at
most one gate run and one check per context; the run's `gate_id` is the check's
`external_id`. A base-SHA change, policy change, or installation change
re-evaluates the same run and check in place.

- A new event while the run is queued or terminal replaces the snapshot and
  queues one evaluation.
- A new event while the run is scanning is stored as a pending evaluation and
  applied after the current scan. If events keep arriving, `github_event_at`
  ordering rejects stale deliveries.
- After two re-evaluations, a further update makes the run `ERROR` and the
  check fails closed. A new event is required.
- An execution claim prevents a superseded worker from saving a stale result.
  A short-lived publish claim prevents duplicate check creation.
- A same-head re-evaluation can briefly leave the prior check visible until
  the background task reopens it. The interval is normally short but is not
  zero.

The check conclusion is `success` for a clean pass, `neutral` for non-blocking
findings or allowed scanner errors, and `failure` for blocking findings, gate
errors, a check collision, or an evaluation that cannot settle. Annotations are
capped, path-safe, and escaped.

### Branch protection

After the check appears on a test pull request:

1. Open **Settings -> Branches** and edit the protection rule for the target
   base branch.
2. Enable **Require status checks to pass before merging**.
3. Search for and require the configured check name, for example
   `ONYX Security Gate`.
4. Keep the App installed and the webhook healthy. If ONYX cannot create the
   check, the required check is missing and the pull request stays
   unmergeable, which is fail-closed.
5. Consider **Require branches to be up to date before merging** so a base
   branch advance re-evaluates the diff. A base advance alone does not send a
   pull-request event.

Do not require the old GitHub Actions job name unless the v1 API/CLI workflow
is still in use. Requiring both is safe but runs two independent gates.

### Fork pull requests

GitHub App runs always clone the base repository. The head is fetched from the
base repository's `refs/pull/{number}/head` and the fetched commit must equal
the webhook head SHA. A fork URL is never used as a clone target, and the
installation token is never sent to a fork host. This supports private forks
without granting the App access to the fork repository. If the fetched SHA does
not match, the run becomes `ERROR` and the check fails.

### Check-name collisions

ONYX resolves existing checks by `external_id == gate_id`, not by name alone.
If no matching check exists but a same-name check is owned by another App, ONYX
does not adopt or duplicate it; the run becomes `ERROR` with a collision
message. Rename ONYX's check or remove the conflicting App, then redeliver the
event.

### Publish and stale-run recovery

If a check update fails, the gate decision does not change and the publish
marker stays unset. Recovery retries the publish on its next pass. A terminal
run with no stored check ID is republished by resolving `external_id`; a run
with an active publish claim is left to the owner, and an expired claim is
reclaimed after 300 seconds.

Recovery also reconciles runs that never reached a terminal state:

- A `queued` run older than `GATE_STALE_RUN_SECONDS`, or a `running` run whose
  `started_at` is older than the threshold, becomes `error` with
  "Gate run was interrupted before completion". Partial findings, scanner
  errors, execution claims, pending evaluations, and publish claims are
  cleared.
- A GitHub App run's check is completed with a `failure` conclusion. A check
  with no stored ID is resolved by `external_id` or created.
- A terminal GitHub run with a newer pending evaluation is reopened and
  re-evaluated, bounded at two re-evaluations. At the bound it fails closed.
- A terminal GitHub run whose check is unpublished is republished. Recovery
  skips check updates while `GITHUB_APP_ENABLED=false`.

Recovery is safe with multiple workers: updates are conditional, publishing is
serialized per terminal attempt, and republishing is idempotent.

Remaining limitations: no `check_run.rerequested` support.

## Security behavior

- `base_sha` and `head_sha` must be different full commit SHAs. Identical SHAs
  are rejected with `400`.
- The head scan is not allowed to suppress its own findings. It applies only
  suppression rules that exist identically in both the base and head commits.
  Adding, broadening, or removing a suppression in the pull request does not
  hide a finding. Suppression files must be regular files (no symlinks) of at
  most 1 MB.
- Inline suppressions are disabled for the gate profile: Bandit `# nosec`,
  Semgrep `nosemgrep`, GitLeaks `gitleaks:allow`, and detect-secrets
  `pragma: allowlist secret` are reported as findings.
- Repository-controlled scanner config files (`.bandit`, `.checkov.yaml`,
  `.checkov.yml`, `.gitleaks.toml`, `.gitleaksignore`, `.semgrepignore`,
  `.trivyignore`, `.trivyignore.yaml`, `trivy.yaml`, `trivy-secret.yaml`) are renamed recursively in
  the clone, including nested configs, before scanning. Semgrep is also
  isolated from repository `.semgrepignore` files with its explicit-ignore
  environment variable and, when supported, `--x-ignore-semgrepignore-files`
  (or project-root flags), so ancestor files outside the scan tree are never
  modified. `.sops.yaml` and `.sops.yml` are intentionally left in place because
  the SOPS scanner validates them. If quarantine fails, the run becomes `error`.
- The scanner profile treats unexpected exit codes, empty output, invalid JSON,
  and Semgrep scan errors as scanner errors. A scanner that fails is recorded in
  `scanner_errors` and omitted from `scanners_used`.
- Project access tokens are sent as a URL-scoped `Authorization` header through
  environment-based git config, never in the clone URL or command line. Tokens
  require HTTPS, host credential helpers are disabled, and gate clones do not
  follow HTTP redirects.
- Repository URLs reject private/loopback hosts, octal/hex/integer/short-form
  IPv4 spellings, and option-like host or user values.
- detect-secrets skips symlinks, non-regular files, and files larger than 5 MiB.
- Both gate endpoints are rate limited. `X-Forwarded-For` is trusted only when
  `TRUST_PROXY_HEADERS=true`.

The API/CLI path validates the commits and policy that CI sends. It does not
verify that the head SHA is the current GitHub pull-request head. The GitHub App
path derives the base and head from a signed webhook and scans the PR ref.
Protect the API token and pin the workflow revision; see the residual-risk list
in the design spec.

## Requirements

- ONYX is reachable from the CI runner over HTTPS.
- The repository is registered as an ONYX project (`POST /api/projects` or the
  UI) and its `repository.url` matches the URL CI sends.
- The CI API token has `write:gate`; add `read:gate` only if a separate token
  will poll results.
- The ONYX host has all four gate scanners installed: Semgrep, Bandit,
  GitLeaks, and detect-secrets. Missing scanners are skipped and omitted from
  `scanners_used`, which reduces coverage without failing the run by itself; if
  none are available the gate records an error and the default policy fails
  closed. Install all four for a complete gate.
- Git 2.31 or newer is installed on the ONYX host. Gate clones use
  environment-based git config so access tokens never appear in URLs or process
  arguments.
- Private repositories use an `https://` URL. A project access token with an
  `http://` or `git://` URL is rejected.
- `GATE_ENABLED=true` (the default).

## 1. Register the repository

```bash
curl -X POST "$ONYX_API_URL/api/projects" \
  -H "Authorization: Bearer $ONYX_JWT" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "acme-app",
    "repository": {
      "url": "https://github.com/acme/app",
      "branch": "main",
      "access_token": "ghp_private_repo_token"
    }
  }'
```

The project access token is optional for public repositories. It is used only
for server-side clones and is never returned by the gate API.

## 2. Create an API token

Create a token through the ONYX UI or API with the `write:gate` scope. The token
value is shown once.

```bash
curl -X POST "$ONYX_API_URL/api/auth/api-tokens" \
  -H "Authorization: Bearer $ONYX_JWT" \
  -H "Content-Type: application/json" \
  -d '{"name": "github-actions-gate", "scopes": ["write:gate"], "expires_in_days": 90}'
```

Store the value as the `ONYX_API_TOKEN` repository secret. Store the API base
URL as `ONYX_API_URL`.

## 3. Add the GitHub Actions step

Install the CLI in the workflow and run `onyx gate`. In GitHub Actions the CLI
fills the repository and commit flags from `GITHUB_REPOSITORY`, the
pull-request event payload, and `GITHUB_SHA`. Outside Actions, pass
`--repository`, `--head-repository`, `--base-sha`, and `--head-sha` explicitly.

```yaml
name: ONYX Security Gate

on:
  pull_request:

permissions:
  contents: read

jobs:
  onyx-gate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/setup-node@v4
        with:
          node-version: 22
      - run: npm install -g onyx-security-cli
      - name: Run ONYX gate
        env:
          ONYX_API_URL: ${{ secrets.ONYX_API_URL }}
          ONYX_API_TOKEN: ${{ secrets.ONYX_API_TOKEN }}
        run: onyx gate
```

To make the gate required, enable branch protection and require the
`onyx-gate` job. The workflow fails with exit code `1` when the gate fails.
Workflows can pin a released CLI version with
`npm install -g onyx-security-cli@1.4.0`.

### SARIF output

Add `--sarif onyx.sarif` to the same command to download a SARIF 2.1.0 document
after the run reaches a terminal state:

```yaml
      - name: Run ONYX gate
        env:
          ONYX_API_URL: ${{ secrets.ONYX_API_URL }}
          ONYX_API_TOKEN: ${{ secrets.ONYX_API_TOKEN }}
        run: onyx gate --sarif onyx.sarif

      - name: Upload SARIF
        if: hashFiles('onyx.sarif') != ''
        uses: github/codeql-action/upload-sarif@v3
        with:
          sarif_file: onyx.sarif
```

The CLI writes the file through a temporary file and atomic replace. A download
or write failure prints a warning to stderr but keeps the gate's normal exit
code. The GitHub App itself does not upload SARIF to code scanning.

## Local developer workflow

The [installable ONYX CLI](../backend/README.md) runs the `gate-v1` scanner
profile locally without a server environment, and a full local profile for all
locally applicable scanners. The backend checkout's `onyx fix` command supports
AI-backed fixes with the configured backend environment. The `gate` client
remains stdlib-only and never loads `backend/.env`; `onyx fix` defaults to the
highest-priority finding and supports `--apply` and `--tests`.

### Local scan

```bash
onyx doctor
onyx scan
onyx scan --profile full
onyx scan --mode live --target-url https://staging.example.com --authorize-target
onyx scan --mode full_assessment --profile full --target-url https://staging.example.com --authorize-target --host-audit
onyx scan --scanners bandit,trivy
onyx scan --no-install
onyx scan --base origin/main
onyx scan --staged
onyx scanners list
onyx scanners install --all
```

- `--mode` selects `repository` (default; static repository analysis only),
  `live` (Nuclei/OWASP ZAP only against an authorized `--target-url`, no
  repository required), or `full_assessment` (repository plus authorized
  deployment). Live and full-assessment modes require `--authorize-target`.
- The default `gate` profile runs Bandit, detect-secrets, Semgrep, and GitLeaks.
  `--profile full` runs AI App Security, Bandit, Checkov, CodeQL, Dependency
  Governance, detect-secrets, GitLeaks, Lynis, Nuclei, OWASP ZAP, Safety,
  Semgrep, SOPS, and Trivy. `default` is accepted as an alias for `gate`.
- `--scanners LIST` selects a comma-separated subset and overrides the profile
  defaults. Common aliases such as `detect_secrets`, `dependency_governance`,
  `ai_app`, and `owasp_zap` are normalized; unknown names are input errors.
- Repeatable defaults may be stored in `.onyx.yaml` or `.onyx.yml` at the scan
  root (`profile`, `scanners`, `fail_on`); CLI flags override them, `--config
  PATH` selects another file, and `--no-config` ignores project config.
- DAST scanners run only in `live` or `full_assessment` mode with an explicit
  credential-free `--target-url` and `--authorize-target`; that URL becomes the
  DAST allowlist. Lynis runs only in `full_assessment` with `--host-audit`
  (Linux/macOS only). Invalid mode/scanner/target combinations are input errors
  validated before any tool download starts.
- Missing tools selected for the run are automatically downloaded from pinned
  upstream versions (release assets are SHA-256 verified) into
  `~/.onyx/scanners/<platform-arch>/` (override with `ONYX_SCANNER_CACHE`);
  tools already on PATH are used as-is. Missing tools are resolved explicitly;
  the managed cache bin directory is not added to `PATH`. `onyx
  scanners list` shows managed cache status, `onyx scanners install --all`
  pre-installs supported tools, and `--no-install` or
  `ONYX_DISABLE_TOOL_INSTALL=1` disables downloads. Provisioning progress goes
  to stderr; failed downloads leave the affected scanner skipped with a reason.
- Without `--base` or `--staged`, the selected directory is scanned in full.
- `--base REV` scans added, copied, modified, and renamed files between `REV`
  and the working tree. Deleted and untracked files are out of scope.
- `--staged` scans the exact staged index contents of paths staged for the
  next commit, ignoring unstaged working-tree edits.
- The default policy fails on `critical` and `high` findings. Use
  `--fail-on critical,high,medium`, `--fail-on none`, or
  `--allow-scan-errors` to change it.
- Missing scanner binaries are skipped with reasons and omitted from
  `scanners_used`. A selected scanner skipped because of a provisioning or
  availability failure fails the scan closed with status `error` and exit code
  `2`; pass `--allow-incomplete` to allow a policy result with incomplete
  coverage (the JSON report still marks `coverage.complete` false). Mode/profile
  opt-ins such as DAST without `--target-url` or Lynis without `--host-audit`
  are intentional skips and do not fail the scan. If no scanner is available,
  the scan records an error and exits `2` unless `--allow-scan-errors` is set.
- Nuclei DAST uses bounded defaults: 21 curated low-request HTTP templates, a
  2 requests/second rate limit, a 10-second request timeout, no retries, a
  300-second maximum runtime, no Interactsh, and intrusive/fuzzing/brute-force/
  OAST/authenticated exclusion tags. ZAP runs its standard active scan against
  the allowlisted target only.
- `--json` (or `--format json`) prints a single versioned report with `profile`,
  scope, findings, scanner coverage, and per-scanner `skip_reasons` at top
  level and under `coverage`; `--format sarif` emits SARIF 2.1.0. Diagnostics go
  to stderr. `--output PATH` writes the selected report atomically to a file
  instead of stdout. `--verbose` shows per-scanner progress on stderr only when
  stderr is a TTY; `--quiet` suppresses progress/status lines.
- Working-tree scans report the current checkout. `--staged`, the pre-commit
  hook, and the pre-push hook run against disposable exact-content snapshots,
  so unrelated unstaged edits never affect their results.

The local default command uses the same scanner profile, quarantine rules, and
suppression handling as the hosted gate, but it does not call the ONYX API and
does not require an API token. The hosted `gate-v1` profile itself remains the
fixed four-scanner set. Any local working-tree scan (gate or full profile)
quarantines repository scanner config files only for the duration of the scan
and restores them afterwards; changed-file and snapshot mirrors are removed as
part of scan cleanup. Snapshot scans never read, move, or quarantine live
working-tree config files. Use a writable checkout and avoid running multiple
working-tree scans at once.

### Local fix workflow

Run these from the `backend/` directory of the ONYX checkout with its virtual
environment active and backend setup complete (including
`pip install -e . --no-deps`), with a configured AI provider:

```bash
onyx fix
onyx fix --apply
onyx fix --apply --tests
onyx fix --apply --tests --test-command "npm test -- --runInBand"
onyx fix --json
onyx fix --all
onyx fix --all --max-fixes 3 --apply
```

Target a specific finding when needed:

```bash
onyx fix --rule-id B101 --file app.py
onyx fix --rule-id B101 --file app.py --line 12
onyx fix --rule-id B101 --file app.py --apply --tests
onyx fix --rule-id B101 --file app.py --no-install
```

The command runs the gate profile, selects the highest-priority current finding
by default (or the one matching `--rule-id` and `--file`), and asks the existing
bounded fix-agent for a validated patch. It is a dry run by default: the diff
is printed and no file is changed. `--apply` writes the complete patched file
through a same-directory temporary file and atomic replace, then re-scans that
file with the gate profile.

- The finding must match a fresh local scan. A rule ID plus file path that is
  not currently reported is refused; pass `--line` when the rule matches more
  than once in the file.
- The fix-agent needs a free OpenAI-compatible provider lane (`GROQ_API_KEY`,
  `OPENROUTER_API_KEY`, or Ollama). Paid `OPENAI_API_KEY` is never selected
  for agents, even when it is the only configured provider. Its deterministic
  patch gates still enforce the finding-file allowlist, syntax validation,
  diff-size limits, and added-line secret scanning.
- Only regular UTF-8 files inside the scan root are eligible. Symlinks,
  traversal paths, non-UTF-8 files, and files larger than 1 MB are refused.
- If the file changes while the proposal is being prepared, `--apply` refuses
  to write rather than clobbering the newer content.
- Verification fails closed when the original scanner did not run, a scanner
  errored, or the original `rule_id` and file combination is still detected.
  On any verification failure the original bytes are restored and the command
  exits nonzero.
- Verification ignores line movement and other findings in the same file. It
  proves the selected finding is gone, not that the file is free of findings.
- `--tests` (alias `--run-tests`) adds a second verification step after the
  re-scan: ONYX detects one conventional test command (`pytest`, `npm test`,
  `go test`, `cargo test`, Maven, Gradle, .NET, or a `make test` target) or
  uses `--test-command`. Detection is deterministic; polyglot repositories
  should pass an explicit command.
- Test verification requires `--apply` because it runs against the patched
  file. It executes repository code directly, without a shell, so treat the
  checkout as trusted. Arguments use simple single/double quoting; use a
  wrapper script for pipes, redirection, or variable expansion. ONYX removes
  its own and provider credential variables from the child environment, bounds
  the run with `--test-timeout` (default 300 seconds), and redacts captured
  output. If the tests fail or time out, the original bytes are restored and
  the command exits nonzero.
- Local fixes do not create a pull request. Use the hosted auto-fix flow for
  the approval-gated PR path.

#### Bulk fixes

`--all` processes a bounded batch instead of exactly one finding. `--rule-id`
and `--file` become optional filters; `--line` is single-finding only.
`--max-fixes` defaults to `5` and accepts `1`–`10`; larger values are rejected.
Selection is deterministic: severity (`critical`, `high`, `medium`, `low`,
`info`, then unknown), file path, line, and rule ID. Findings without a file or
a positive line are reported as skipped and do not consume the limit.

Each selected finding is proposed and gated independently against the current
working tree. With `--apply`, every touched file is backed up before its first
write, then re-scanned:

- A failed re-scan restores only that finding's file; the remaining findings
  are still processed.
- `--tests`/`--run-tests`/`--test-command` runs once after all fixes, not once
  per fix. A failing or timed-out test run restores every file changed by the
  batch.
- Aggregate status is `proposed` (dry run), `verified` (all applied fixes
  verified), `partial` (at least one verified and at least one failed), or
  `failed` (none verified, or the test run failed and everything was restored).
  `--json` emits the aggregate plus one result per finding and skipped counts.

Exit codes: `0` proposed or verified, `1` a fix or the test run failed and
files were restored (including `partial`), `2` scan, configuration, selection,
or fix-agent failure.

Dependency findings are not edited by `onyx fix`; they are handled by the
hosted approval-gated auto-fix flow, which upgrades a single pinned
`requirements.txt` package to the lowest OSV-reported fixed version.

### Managed Git hooks

```bash
onyx hooks install
onyx hooks status
onyx hooks uninstall
```

`install` writes both `pre-commit` and `pre-push` under the repository's hooks
directory, including a configured `core.hooksPath`. The `pre-commit` hook scans
the exact staged index snapshot with the fast `detect-secrets` and `gitleaks`
secret scanners. The `pre-push` hook scans the exact commits being pushed with
the full gate profile. Use `--no-pre-commit` or `--no-pre-push` to omit either
hook, and `--pre-commit-scanners` to restrict the pre-commit hook to other fast
scanners. `--fail-on`, `--allow-scan-errors`, and `--allow-incomplete` are
recorded in the hooks.

Installation preflights the required scanners, verifies each selected
executable runs, and provisions missing pinned tools when tool downloads are
enabled. A missing or broken scanner fails installation before any hook is
written unless `--allow-incomplete` is passed. The generated
hooks record the interpreter used for installation, so moving the installation
requires reinstalling them.

The pre-push hook reads the refs Git supplies on stdin, buffers them, and
scans each non-deleted ref's exact commit snapshot. Annotated tags are peeled to
commits. New branches scan paths from commits not on any remote; when a remote
base commit is not available locally, the hook falls back to the full tip-tree
snapshot. Multiple refs in one push are all scanned and the worst exit code
wins (`2 > 1 > 0`). Malformed ref or SHA input and scan errors fail closed.
Branch deletions are ignored.

Existing foreign hooks are backed up per hook as `<hook>.onyx-backup` and
chained instead of replaced. The pre-push wrapper replays identical buffered
stdin ref lines to the chained hook; `uninstall` removes managed hooks and
restores the backups. Use `onyx hooks run pre-commit` or
`onyx hooks run pre-push` to compose the same scans into Husky, pre-commit, or
lefthook. The hosted PR gate remains the non-bypassable server-side backstop.

### MCP server

```bash
onyx mcp
```

Installed CLI builds expose local scan and the API tools. From the `backend/`
directory of the checkout after backend setup, `onyx mcp` also includes
`onyx_local_fix`.

The server speaks newline-delimited JSON-RPC 2.0 on stdio, advertises only the
`tools` capability, and is dual-era:

- Modern clients use `2026-07-28` stateless requests with `server/discover`
  and per-request `_meta` metadata (`protocolVersion` and
  `clientCapabilities`), `resultType: "complete"` results, cache metadata on
  cacheable results, and `UnsupportedProtocolVersionError` (`-32022`) for
  unsupported versions.
- Legacy clients use the `initialize` handshake for protocol versions
  `2024-11-05` through `2025-11-25`.

Server stdout contains only MCP messages; scanner output and logs go to
stderr.

| Tool | API token | Purpose |
|---|---|---|
| `onyx_local_scan` | No | Run a local scan using the gate or full profile and repository, live, or full-assessment modes; optional `base`/`staged` scoping and `allow_incomplete` |
| `onyx_local_fix` | No | Propose one fix; `apply` writes and re-scans it (source backend checkout only) |
| `onyx_list_projects` | Yes | List accessible projects |
| `onyx_list_reports` | Yes | List accessible reports |
| `onyx_get_report` | Yes | Read one report and its findings |
| `onyx_create_gate` | Yes | Create a pull-request gate run |
| `onyx_get_gate` | Yes | Read gate state and findings |
| `onyx_gate_sarif` | Yes | Download SARIF 2.1.0 for a terminal run |

Set `ONYX_API_URL` and `ONYX_API_TOKEN` for the API tools. The token needs the
same scopes as the equivalent API call; creating a gate requires `write:gate`,
and reading gate results accepts `read:gate` or `write:gate`. The local scan
tool does not use the token, but it needs the CLI runtime and scanner binaries.
Both local tools accept `auto_install: false` to disable automatic pinned-tool
downloads and skip missing scanners instead. Tool-level failures are returned
in the MCP result with `isError: true`; malformed requests use JSON-RPC errors.

Example client configuration (use the client's secret storage for the token):

```json
{
  "mcpServers": {
    "onyx": {
      "command": "onyx",
      "args": ["mcp"],
      "env": {
        "ONYX_API_URL": "https://onyx.example.com",
        "ONYX_API_TOKEN": "onyx_pat_value"
      }
    }
  }
}
```

## Policy

Default policy:

```json
{
  "fail_on_new": ["critical", "high"],
  "warn_on_new": ["medium", "low", "info"],
  "fail_on_scan_error": true
}
```

Overrides:

```bash
onyx gate \
  --fail-on-new critical,high,medium \
  --warn-on-new low,info \
  --allow-scan-errors \
  --repository https://github.com/acme/app \
  --base-sha "$BASE_SHA" \
  --head-sha "$HEAD_SHA"
```

- A severity in both lists fails, because failure is evaluated first.
- `--allow-scan-errors` sets `fail_on_scan_error=false`. Scanner errors remain
  visible in the response and CLI output, but the gate does not fail closed.
  It does not override clone or infrastructure failures, which always produce
  `error`.
- The gate deliberately uses its own fixed policy. Project scan configuration
  has no fail-on-critical override: a project-level switch would let pre-existing
  debt or a configuration change weaken the gate.

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Gate passed |
| `1` | Gate failed: new blocking findings |
| `2` | Scan error, network failure, authentication error, timeout, or missing input |

`scan` uses the same codes: `0` passed, `1` blocking findings, and `2` a scan
or input error. `fix` uses `0` for a proposed or verified patch, `1` when
verification rejected the patch and restored the file, and `2` for scan,
configuration, selection, or fix-agent failures. `hooks status` returns `0`
when managed hooks are installed and no foreign hook is active, and `1` when
managed hooks are missing or a foreign hook is present.

## API

Create a run:

```bash
curl -X POST "$ONYX_API_URL/api/ci/gate" \
  -H "Authorization: Bearer $ONYX_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "repository_url": "https://github.com/acme/app",
    "base_sha": "0123456789abcdef0123456789abcdef01234567",
    "head_sha": "89abcdef0123456789abcdef0123456789abcdef"
  }'
```

`202` means a new run was created or a terminal run was reset. `200` means an
existing queued, running, passed, or failed run was reused.
Poll the returned `gate_id`:

```bash
curl "$ONYX_API_URL/api/ci/gate/$GATE_ID" \
  -H "Authorization: Bearer $ONYX_API_TOKEN"
```

Download the SARIF document for a terminal run:

```bash
curl "$ONYX_API_URL/api/ci/gate/$GATE_ID/sarif" \
  -H "Authorization: Bearer $ONYX_API_TOKEN" \
  -o onyx.sarif
```

The response is `application/sarif+json` with an attachment filename. A
queued or running run returns `409`; a hidden or missing run returns `404`.
`read:gate` or `write:gate` is accepted, and current project `scan` permission
is re-checked.

Reruns use idempotency v2. The key covers the trigger (`api` or `github_app`),
base repository URL, head SHA, profile version, policy hash, check name,
installation ID, base SHA, and head repository URL. An `error` run retries
automatically. A request with a different base SHA, policy, or head repository
creates a new run instead of resetting a terminal one. Use `"force": true` to
reset a terminal `passed`, `failed`, or `error` run; the caller also needs
project `manage_settings`. A queued or running run is always reused so an
in-flight scan is not reset, and an API `force` request cannot reset a GitHub
App run because the trigger is part of the key.

## Private repositories and forks

- The base repository uses the project's `repository.access_token`.
- Tokens are sent only over HTTPS as a URL-scoped `Authorization` header. They
  are never embedded in the clone URL or passed through the command line.
- A forked head repository receives the token only when its scheme, host, and
  port match the base URL.
- Gate clones set `http.followRedirects=false`, so an authenticated clone cannot
  be redirected to another host.
- A private fork on a different host may fail to clone; the run becomes `error`
  and the failure is visible in `error_message`.
- GitHub App runs do not clone a fork URL at all. The base repository is
  cloned, `refs/pull/{number}/head` is fetched, and the fetched commit must
  equal the webhook head SHA. The installation token stays on the base host.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `GATE_ENABLED` | `true` | Kill switch for both gate endpoints |
| `GATE_SCAN_TIMEOUT_SECONDS` | `600` | Per-scanner timeout |
| `GATE_SEMGREP_RULES` | `p/ci` | Semgrep ruleset for the gate profile |
| `TRUST_PROXY_HEADERS` | `false` | Trust `X-Forwarded-For` for rate-limit keys and API-token IP allowlists; enable only behind a proxy that overwrites/appends it |
| `GIT_CLONE_TIMEOUT` | existing | Clone/checkout timeout |
| `TEMP_DIR` | existing | Shared root for disposable clone directories |
| `GITHUB_APP_ENABLED` | `false` | Enables the GitHub App webhook and config routes |
| `GITHUB_APP_ID` | unset | GitHub App ID |
| `GITHUB_APP_PRIVATE_KEY` | unset | App private key PEM; `\n` escapes accepted |
| `GITHUB_WEBHOOK_SECRET` | unset | Webhook HMAC secret; unset fails closed |
| `GITHUB_API_URL` | `https://api.github.com` | GitHub REST base; HTTPS only |
| `GITHUB_HOST` | `github.com` | Host used to parse project repository URLs |
| `GITHUB_WEBHOOK_MAX_BYTES` | `5000000` | Webhook body limit |
| `GATE_STALE_RUN_SECONDS` | `3600` | Queue/run age before recovery marks a run interrupted |
| `GATE_RECOVERY_INTERVAL_SECONDS` | `300` | Recovery pass interval |

## Limitations

- The gate builds a disposable mirror of changed paths for each tree and scans
  only those files. Deleted files exist only in the base mirror; added files
  exist only in the head mirror. Repository scanner config files are
  quarantined in the mirror before scanning.
- Because scanners see only changed files, an interfile dataflow finding whose
  source file is unchanged and whose sink file changed can be missed. Bandit,
  GitLeaks, and detect-secrets are per-file; only Semgrep has interfile
  analysis, and it is limited to the mirror.
- Pure renames can appear as a deletion plus an addition, so a finding in a
  renamed file can be misclassified as new.
- A cross-file dataflow issue whose source changed but whose sink file did not
  is not treated as new.
- Generated and ignored directories (`.git`, `node_modules`, `vendor`, virtual
  environments, build output) are outside gate scope.
- In the API/CLI path, CI supplies the commit SHAs and policy. The gate
  validates their form and the commits they reference, but it does not prove
  the head SHA is the pull request's current GitHub head, and a caller with
  `scan` permission can request a weaker policy. Protect the API token, restrict
  who can hold `write:gate`, and pin the workflow revision.
- In the API/CLI path, idempotency v2 covers the trigger, base repository URL,
  head SHA, profile version, policy hash, check name, installation ID, base SHA,
  and head repository URL. A request with a different base SHA, policy, or head
  repository creates a new run instead of resetting a terminal one. A
  `"force": true` reset also requires project `manage_settings`.
- Missing scanner binaries reduce coverage. `scanners_used` shows what ran, but
  the gate does not require all four scanners.
- Local scan and MCP scanning run inside the ONYX backend environment. They
  require the backend dependencies and either `backend/.env` or equivalent
  settings; missing scanner binaries reduce local coverage in the same way.
- Local `--staged` scans and managed hooks scan exact Git object snapshots, not
  uncommitted working-tree contents. A snapshot mirror still only covers the
  staged paths or pushed commit delta, so findings in unchanged files are
  reported by a full working-tree scan rather than the hook.
- Managed hooks embed absolute paths. Reinstall them after moving the ONYX
  backend checkout or changing the Python environment.
- MCP transport is stdio only. API tools are limited by the configured token's
  scopes and project permissions.
- DNS is checked during URL validation and resolved again by git during clone.
  A hostname controlled by an attacker could rebind between the two lookups; v1
  does not pin the resolved address. Use network egress restrictions for
  strong isolation.
- Clone working trees share the configured temp root.
- GitHub App mode does not handle `check_run.rerequested`.
- Recovery repairs stale and unpublished runs, but it is interval-based. A run
  can remain queued, running, or unpublished until the next pass and the GitHub
  API is reachable.
- A config or policy change does not proactively re-evaluate open pull
  requests. The next accepted event or new commit applies it.
- The diff uses the base SHA from the triggering webhook. If the base branch
  advances without a pull-request event, the check is not re-run until the next
  accepted event or commit. Enable "Require branches to be up to date before
  merging" or push a commit.
- A same-head re-evaluation can briefly leave the previous check result
  visible until the background task reopens the check.
- The re-evaluation bound is 2. A third update during the final scan makes the
  run `ERROR` and the check fails closed; the next event is required.
- A same-name check owned by another App is not adopted or duplicated. ONYX
  fails the run with a collision error.
- A crash after run insertion or claim but before check creation can leave the
  run queued/running until recovery marks it `error` and completes the check. A
  crash after check creation but before persisting its ID is recovered by
  resolving `external_id`.
- Gate-run retention is not automated yet.
- A backend crash during a run is repaired after `GATE_STALE_RUN_SECONDS`.
  Queued and running runs are never reset before the threshold because they may
  still be executing.

## Troubleshooting

| Symptom | Check |
|---|---|
| `404 Project not found` | `repository.url` on the ONYX project must match the URL CI sends (`.git` and trailing-slash variants are accepted) |
| `403 Missing project scan permission` | The token's user must own the project or be a member with the `scan` permission |
| `400 Invalid gate request` | Full 40-character lowercase, different SHAs and a URL without embedded credentials |
| `error` with "No gate scanners are available" | Install Semgrep, Bandit, GitLeaks, and detect-secrets on the ONYX host |
| `scanners_used` is missing a scanner | That scanner is not installed or failed its availability check; install it and check `scanner_errors` |
| `error` cloning a private fork | The base-host guard does not send tokens to other hosts |
| `Repository access tokens require an HTTPS clone URL` | Change the project repository URL to `https://`; tokens are not sent over HTTP or git protocol |
| Gate stays `running` | A backend crash interrupted the run; recovery marks it `error` after `GATE_STALE_RUN_SECONDS` |
| `/api/github/*` returns `503` | Set `GITHUB_APP_ENABLED=true` and all App credentials, then restart |
| Webhook returns `401` | The `X-Hub-Signature-256` does not match `GITHUB_WEBHOOK_SECRET` for the raw body |
| Webhook returns `400` | Check `X-GitHub-Event` (`^[a-z_]{1,64}$`), `X-GitHub-Delivery`, and JSON object body |
| Required check never appears | Verify installation, project config, `Checks: write`, and the project's HTTPS GitHub URL |
| `400 Installation cannot read this repository` | Grant the App access to the repository or reinstall it with the repository selected |
| `409 Repository is already configured for another project` | Delete or repoint the other project's config; disabled configs still reserve the repository |
| Check says another App owns the name | Rename ONYX's `check_name` or remove the conflicting App, then redeliver |
| Check stays `in_progress` | A worker crashed or GitHub was unavailable; recovery completes or republishes it on the next pass |
| A redelivery says `duplicate` after an error | Redeliver from the App's **Advanced** delivery page; the error record is reprocessed |
