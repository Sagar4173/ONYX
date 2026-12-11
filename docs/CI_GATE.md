# ONYX CI Security Gate

The ONYX PR security gate fails a pull request only when the change introduces
new critical or high findings in files the pull request touches. Pre-existing
findings remain visible in normal scans but do not block unrelated work.

## How it works

1. CI posts the exact `base_sha` and `head_sha` to `POST /api/ci/gate`.
2. ONYX clones both commits into separate temporary working trees.
3. ONYX hashes both trees and computes the changed-file set itself.
4. ONYX scans both trees with the fixed `gate-v1` profile: Semgrep, Bandit,
   GitLeaks (`--no-git`), and detect-secrets, with inline suppressions
   disabled.
5. Findings are filtered to changed files and compared by
   `(rule_id, normalized path)` counts. Suppressions must exist identically in
   base and head.
6. The policy fails on new critical/high findings, passes with warnings for
   other new findings, fails closed on clone errors, and fails closed by
   default on scanner errors.
7. The gate returns `passed`, `failed`, or `error`; the CLI maps that to exit
   codes `0`, `1`, and `2`.

The gate does not create a `ScanReport`, run AI enrichment, send notifications,
or update project statistics. It is a separate, fast, deterministic path.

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
- Repository-controlled scanner ignore files (`.semgrepignore`,
  `.gitleaks.toml`, `.gitleaksignore`) are renamed in the disposable clone
  before scanning. If quarantine fails, the run becomes `error`.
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

The gate validates the commits and policy that CI sends. It does not verify that
the head SHA is the current GitHub pull-request head. Protect the API token and
pin the workflow revision; see the residual-risk list in the design spec.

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

The v1 CLI is stdlib-only and runs from the ONYX backend directory. If the
workflow runs in another repository, check ONYX out into a subdirectory and pin
a tag or commit.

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
      - uses: actions/checkout@v4
        with:
          repository: acme/onyx
          path: onyx
          ref: ${{ vars.ONYX_CHECKOUT_REF }}

      - name: Run ONYX gate
        working-directory: onyx/backend
        env:
          ONYX_API_URL: ${{ secrets.ONYX_API_URL }}
          ONYX_API_TOKEN: ${{ secrets.ONYX_API_TOKEN }}
        run: |
          python -m cli.onyx gate \
            --repository "${{ github.event.pull_request.base.repo.clone_url }}" \
            --head-repository "${{ github.event.pull_request.head.repo.clone_url }}" \
            --base-sha "${{ github.event.pull_request.base.sha }}" \
            --head-sha "${{ github.event.pull_request.head.sha }}"
```

Set the `ONYX_CHECKOUT_REF` repository variable to a pinned ONYX tag or commit
SHA. To make the gate required, enable branch protection and require the
`onyx-gate` job. The workflow fails with exit code `1` when the gate fails.

If the workflow runs inside the ONYX repository itself, check out the repository
normally and use `working-directory: backend`.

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
python -m cli.onyx gate \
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
- The gate deliberately does not use the project's `scan_config.fail_on_critical`
  flag. That flag describes whole-report behavior and would make pre-existing
  debt block every pull request.

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Gate passed |
| `1` | Gate failed: new blocking findings |
| `2` | Scan error, network failure, authentication error, timeout, or missing input |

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

Reruns are idempotent for the same repository, head SHA, profile version, and
policy. An `error` run retries automatically. A terminal run is also rescanned
when CI supplies a different base SHA, because the comparison baseline changed
(for example after retargeting the pull request). Use `"force": true` to reset
a completed `passed` or `failed` run. A queued or running run is always reused
so an in-flight scan is not reset.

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

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `GATE_ENABLED` | `true` | Kill switch for both gate endpoints |
| `GATE_SCAN_TIMEOUT_SECONDS` | `600` | Per-scanner timeout |
| `GATE_SEMGREP_RULES` | `p/ci` | Semgrep ruleset for the gate profile |
| `TRUST_PROXY_HEADERS` | `false` | Trust `X-Forwarded-For` for rate-limit keys and API-token IP allowlists; enable only behind a proxy that overwrites/appends it |
| `GIT_CLONE_TIMEOUT` | existing | Clone/checkout timeout |
| `TEMP_DIR` | existing | Shared root for disposable clone directories |

## Limitations

- v1 scans both trees and filters findings by changed file. Changed-files-only
  execution is v1.1.
- Pure renames can appear as a deletion plus an addition, so a finding in a
  renamed file can be misclassified as new.
- A cross-file dataflow issue whose source changed but whose sink file did not
  is not treated as new.
- Generated and ignored directories (`.git`, `node_modules`, `vendor`, virtual
  environments, build output) are outside gate scope.
- CI supplies the commit SHAs and policy. The gate validates their form and the
  commits they reference, but it does not prove the head SHA is the pull
  request's current GitHub head, and a caller with `scan` permission can request
  a weaker policy. Protect the API token, restrict who can hold `write:gate`,
  and pin the workflow revision.
- The idempotency key uses the base repository URL, head SHA, profile version,
  and policy hash. It excludes `base_sha` and `head_repository_url`; a terminal
  run is reset when CI supplies a different base SHA. Any project member with
  `scan` permission can force a reset.
- Missing scanner binaries reduce coverage. `scanners_used` shows what ran, but
  the gate does not require all four scanners.
- DNS is checked during URL validation and resolved again by git during clone.
  A hostname controlled by an attacker could rebind between the two lookups; v1
  does not pin the resolved address. Use network egress restrictions for
  strong isolation.
- Clone working trees share the configured temp root.
- There is no GitHub App, check-run, SARIF, or GitLab/Bitbucket integration in
  v1.
- Gate-run retention is not automated yet.
- A backend crash during a run can leave it in `running` permanently in v1.
  Queued/running runs are deliberately never reset because they may still be
  executing; stale-run recovery is a follow-up.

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
| Gate stays `running` | A backend crash interrupted the run; v1 does not reset queued/running runs automatically |
