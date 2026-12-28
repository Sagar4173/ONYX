# ONYX CLI

Install once, then run `onyx scan` from the project directory you want to scan.
The local scanner needs no ONYX account, API token, database, or backend `.env`.

## Install

With Node.js and npm installed:

```sh
npm install -g onyx-security-cli
onyx scan
```

The npm launcher installs the matching native bundle for Windows x64, Linux
x64, macOS arm64, or macOS x64. The bundle includes Bandit, detect-secrets, and
the two built-in scanners; the other pinned tools are downloaded on first use
into a per-user cache (see [Managed scanner tools](#managed-scanner-tools)).
Use `--no-install` or `ONYX_DISABLE_TOOL_INSTALL=1` to disable downloads. If
your terminal cannot find `onyx`, check that your npm global bin directory is on
PATH. Remove it with `npm uninstall -g onyx-security-cli`.

For a source checkout with Python 3.10+ and Git, use pipx instead:

```sh
pipx install "git+https://github.com/Sagar4173/ONYX.git#subdirectory=backend"
```

`npm` and `pipx` install the same `onyx` command and share the managed scanner
cache. Each CLI release is also published as a GitHub Release tagged
`cli-v<version>` with standalone platform archives on the
[Releases page](https://github.com/Sagar4173/ONYX/releases).

- On Windows, `onyx hooks install` writes portable POSIX shell hooks for Git for
  Windows. If `sh` is not available in your Git installation, use `onyx scan`
  directly.
- Top-level `onyx fix` requires the configured ONYX backend checkout; npm and
  pipx installs support scan, scanners, doctor, hooks, gate, and mcp. See
  [Local fix (source checkout)](#local-fix-source-checkout) for backend setup
  and the `onyx fix` commands.

## Scan

```sh
onyx scan
onyx scan --profile full
onyx scan --mode live --target-url https://staging.example.com --authorize-target
onyx scan --mode full_assessment --profile full --target-url https://staging.example.com --authorize-target --host-audit
onyx scan --scanners bandit,trivy
onyx scan --no-install
onyx scan --staged
onyx scan --base origin/main
onyx scan --path ./another-project --json
onyx scan --path ./another-project --format sarif --output onyx.sarif
onyx scan --verbose
onyx scan --quiet
onyx scanners list
onyx hooks install
onyx hooks status
```

A project can set repeatable scan defaults in `.onyx.yaml` or `.onyx.yml` at
the scan root (override with `--config PATH`, or ignore with `--no-config`):

```yaml
profile: gate
scanners:
  - bandit
  - detect-secrets
  - semgrep
  - gitleaks
fail_on:
  - critical
  - high
```

Config keys are `profile`, `scanners`, and `fail_on`; CLI flags override config
values. Target URLs, authorization, and host-audit opt-ins are intentionally
not accepted from project config. `--config` can also point outside the scan
root.

By default a selected scanner that cannot run (for example a download failure
or `--no-install` with a missing tool) makes the scan **fail closed** with
status `error` and exit code `2`, while still reporting the results of scanners
that did run. Pass `--allow-incomplete` (or `allow_incomplete: true` in MCP) to
permit a policy pass with incomplete coverage; `coverage.complete` stays
`false`. Mode/profile opt-ins such as DAST in repository mode or Lynis without
`--host-audit` are reported as intentional skips and do not fail the scan.
If no scanner is available at all, the scan records a scanner error and exits
`2` unless `--allow-scan-errors` is set.

`onyx scan` scans the current directory in `repository` mode (static analysis
only). `--mode live` uses no repository and runs only Nuclei and OWASP ZAP
against `--target-url`; `--mode full_assessment` combines repository analysis
with authorized DAST and optional `--host-audit` Lynis checks. Live and
full-assessment modes require `--authorize-target` to attest that you own the
target or have explicit permission to test it. `--staged` scans the exact
staged index contents of paths staged for the next commit, ignoring unstaged
working-tree edits. `--base` selects paths changed since the specified Git
revision. Managed hooks use the installed interpreter, even when `onyx` is not
on the hook's PATH. Remove them with `onyx hooks uninstall` before uninstalling
the CLI.

### Managed Git hooks

```sh
onyx hooks install
onyx hooks status
onyx hooks uninstall
```

`onyx hooks install` writes both `pre-commit` and `pre-push` by default into the
repository's hooks directory, including `core.hooksPath`:

- `pre-commit` scans the exact staged index snapshot with the fast
  `detect-secrets` and `gitleaks` secret scanners.
- `pre-push` scans the exact commit snapshots being pushed with the full gate
  profile.

Use `--no-pre-commit` or `--no-pre-push` to opt out of either hook, and
`--pre-commit-scanners` to choose fast scanners (`detect-secrets`, `gitleaks`).
`--fail-on`, `--allow-scan-errors`, and `--allow-incomplete` are recorded in the
generated hooks. Installation preflights the required scanners, verifies each
selected executable runs, and provisions missing pinned tools when tool
downloads are enabled; a missing or broken scanner fails installation before
any hook is written unless `--allow-incomplete` is passed.
Hooks record the installed interpreter, so moving the installation requires
reinstalling them.

Existing foreign hooks are backed up as `<hook>.onyx-backup` and chained
instead of replaced. The pre-push wrapper buffers Git's stdin ref lines and
passes identical input to ONYX and any chained hook. `onyx hooks uninstall`
removes managed hooks and restores chained hooks. For Husky, pre-commit, or
lefthook, call `onyx hooks run pre-commit` or `onyx hooks run pre-push`
directly.

The pre-push hook validates refs and SHAs, skips branch deletions, peels
annotated tags to commits, and scans each non-deleted ref. New branches scan
paths from commits not on any remote; if the remote base commit is unavailable
locally it falls back to the full tip-tree snapshot. Multiple refs in one push
are scanned and the worst exit code wins (`2 > 1 > 0`); malformed input and
scan errors fail closed. The hosted PR gate remains the non-bypassable
server-side backstop, and `Auto-scan on push` in the hosted UI is post-push
cloud scanning rather than a pre-push gate.

### Modes, profiles, and scanner selection

- `--mode repository` (default): static repository analysis only. DAST and
  Lynis are not run; the `full` profile lists them as skipped with reasons.
- `--mode live`: no repository or `--path` is required. Only Nuclei and OWASP
  ZAP run against `--target-url`; `--authorize-target` is required.
- `--mode full_assessment`: repository analysis plus authorized DAST against
  `--target-url`; `--authorize-target` is required and `--host-audit` adds
  Lynis on Linux/macOS. Passing `--target-url` or `--host-audit` without
  `--mode` selects this mode.
- `gate` (default, also accepted as `default`): Bandit, detect-secrets, Semgrep,
  and GitLeaks. This is the same scanner set as the hosted `gate-v1` profile.
- `full`: every locally applicable scanner: AI App Security, Bandit, Checkov,
  CodeQL, Dependency Governance, detect-secrets, GitLeaks, Lynis, Nuclei,
  OWASP ZAP, Safety, Semgrep, SOPS, and Trivy.
  - OWASP ZAP and Nuclei are DAST scanners. They run only in `live` or
    `full_assessment` mode with an explicit authorized `http://` or `https://`
    target URL without embedded credentials; that URL becomes the scanner
    target allowlist. Nuclei uses bounded defaults: 21 curated low-request
    HTTP templates, a 2 requests/second rate limit, a 10-second request
    timeout, no retries, a 300-second maximum runtime, no Interactsh, and
    exclusion tags for intrusive, fuzzing, brute-force, OAST, and
    authenticated templates. ZAP runs its standard active scan against the
    allowlisted target.
  - Lynis audits the local host. It runs only in `full_assessment` with
    `--host-audit`, and is supported on Linux and macOS only.
  - In `repository` mode, the `full` profile runs the eleven static local
    scanners and lists DAST and Lynis as skipped.
- `--scanners LIST` overrides the profile defaults with a comma-separated list.
  Names are case-insensitive and common aliases normalize (`detect_secrets`,
  `dependency_governance`, `ai_app`, `owasp_zap`, `owasp-zap`). Selecting a DAST
  scanner in repository mode, using a live target without `--authorize-target`,
  or selecting `lynis` without `--host-audit`, is an input error (exit 2).

The npm bundle ships Bandit, detect-secrets, and the two built-in scanners
(AI App Security and Dependency Governance), so those four need no external
tools. The full profile's other ten scanners use the managed pinned tools
described below. If a tool is already available on PATH, ONYX uses it instead
of downloading a copy. Semgrep's default rule pack can require network access.
`onyx doctor` reports gate and full-profile coverage plus install remedies.

### Managed scanner tools

Before a scan, `onyx scan` provisions missing tools for the selected scanners
that are eligible to run (DAST only with a valid `--target-url`, Lynis only with
`--host-audit`). Tool versions are pinned and stored under
`~/.onyx/scanners/<platform-arch>/` by default; release archives and binaries
are verified against SHA-256 digests before use. Python-based tools install
into isolated uv-managed Python 3.13 virtual environments; `uv` `0.14.0` and
the Python runtime are downloaded into the cache as needed, so no system
Python, Java, or uv is required.

| Tool | Pinned version | Notes |
|---|---|---|
| Semgrep | `1.182.1` | isolated Python environment |
| Safety | `3.8.1` | isolated Python environment |
| Checkov | `3.4.15` | isolated Python environment |
| GitLeaks | `8.30.1` | native binary |
| Trivy | `0.77.0` | native binary |
| SOPS | `3.13.3` | native binary |
| Nuclei | `3.11.1` | templates `10.5.4` |
| CodeQL | `2.27.7` | native bundle |
| OWASP ZAP | `2.17.1` | Temurin JRE `21.0.13.1+2-LTS` |
| Lynis | `3.1.7` | Linux and macOS only |

Inspect or pre-install tools with:

```sh
onyx scanners list
onyx scanners list --json
onyx scanners install semgrep codeql
onyx scanners install --all
```

`list` shows the managed cache target, path, pinned version, status, and
dependency health. `onyx doctor` includes tools found on `PATH` and reports
effective gate/full coverage. `install` reuses existing installs; `--all`
installs every tool supported by the current platform and prints a stderr notice
for unsupported ones (Lynis on Windows). Both commands support `--json`.

The managed cache is not added to `PATH`; executables are resolved explicitly
only after pinned-version checks pass. Any external executable already on
`PATH` is still used as-is when no valid managed or bundled copy is present.

Set `ONYX_SCANNER_CACHE` to use a different cache root. `onyx scan --no-install`
or `ONYX_DISABLE_TOOL_INSTALL=1` (also `true`, `yes`, or `on`) disables automatic
downloads, so missing tools are skipped with reasons. The same opt-out is
available for `onyx fix --no-install` and the MCP local tools via
`"auto_install": false`. `NUCLEI_TEMPLATES_DIR` is
honored when set; otherwise ONYX points Nuclei at the managed templates.
Provisioning progress and warnings go to stderr, keeping `--json` stdout valid.
Validation of scan mode, target URL, authorization, and scanner selection runs
before any tool downloads. If a selected scanner cannot be provisioned or is
otherwise unavailable, the remaining scanners still run, the scanner is
reported as skipped, and the scan fails closed with status `error` unless
`--allow-incomplete` is passed.

Exit codes: `0` policy passed for the scanned scope, `1` blocking findings,
`2` scan or input error. By default critical and high findings block. Selected
scanners that are skipped for availability/provisioning reasons fail closed
with status `error` unless `--allow-incomplete` is passed; mode/profile
opt-ins such as DAST without `--target-url` or Lynis without `--host-audit`
remain intentional skips. Unavailable scanners are omitted from `scanners_used`
and listed with per-scanner skip reasons; coverage is incomplete when any
selected scanner was skipped, errored, or could not run. Scanner errors fail
the scan unless explicitly allowed with `--allow-scan-errors`. Local scans (gate and full profiles)
temporarily move repository scanner config files (`.bandit`, `.checkov.yaml`/
`.yml`, `.gitleaks.toml`, `.gitleaksignore`, `.semgrepignore`, `.trivyignore`,
`.trivyignore.yaml`, `trivy.yaml`, `trivy-secret.yaml`, including nested files) and restore them, so
use a writable checkout and avoid simultaneous scans of the same working tree.
`.sops.yaml` and `.sops.yml` are not moved because the SOPS scanner validates
them. Safety 3.x uses authenticated `scan` when an API key is configured and
otherwise falls back to the unauthenticated `check --file ... --json` command;
failures are reported instead of returning an empty result. An API key is read
from `SAFETY_API_KEY` (or a configured scanner option) and passed to the child
process environment, never on the command line. Setting a key enables Safety's
cloud-backed `scan`, which uploads dependency metadata to Safety's service;
leave `SAFETY_API_KEY` unset to keep local checks on the unauthenticated path.

Use `--json` (or `--format json`) for a single report on stdout, with
diagnostics on stderr. Reports include `schema_version` (1), `profile`, `scope`,
`summary`, `coverage`, findings, and per-scanner `skip_reasons` at both top
level and under `coverage`. `--format sarif` emits SARIF 2.1.0 (with rules,
locations, levels, invocation status, and ONYX coverage properties); machine
formats remain on stdout unless `--output PATH` writes them atomically to a
file. Use `--verbose` to show per-scanner progress on stderr when stderr is a
terminal; `--quiet` suppresses the initial status line and progress. For plain
text without ANSI styling, use `--no-color` or set `NO_COLOR`.

### Local fix (source checkout)

`onyx fix` is not included in npm or pipx installs. From the `backend/`
directory of an ONYX backend source checkout, with its virtual environment
active after setup (`pip install -r requirements.txt` and
`pip install -e . --no-deps`; see the
[Installation Guide](../docs/INSTALLATION.md#local-development)), run:

```sh
onyx fix
onyx fix --apply
onyx fix --apply --tests
onyx fix --rule-id B101 --file app.py --apply --tests
```

The command runs the gate profile, selects the highest-priority current finding
by default (or the one matching `--rule-id` and `--file`), and asks the local
fix agent for a validated patch. Dry runs print the diff without changing files.
`--apply` writes the patched file and re-scans it; `--tests` (alias
`--run-tests`) also runs a detected repository test command, or
`--test-command` for an explicit one. Use `--all` (optionally with
`--max-fixes N`) to fix multiple findings, and `--no-install` to avoid
downloading missing scanner tools. See
[CI Gate](../docs/CI_GATE.md#local-fix-workflow) for the full safety rules and
limits.

The `gate` command uses the hosted API; see [CI Gate](../docs/CI_GATE.md).
`onyx mcp` provides local scan and API tools over stdio when installed via npm
or pipx. It is a dual-era MCP server: modern clients use the stateless
`2026-07-28` protocol via `server/discover` and per-request `_meta` context,
while legacy clients continue to use the `initialize` handshake through
`2025-11-25`. `onyx_local_scan` supports the `gate` and `full` profiles and
repository/live/full-assessment modes, plus `allow_incomplete`. AI-backed
fixing still requires the configured backend checkout; from its `backend/`
directory after backend setup, run `onyx fix` or `onyx mcp` to enable
`onyx_local_fix`.
