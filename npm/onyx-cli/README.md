# ONYX Security CLI

[![npm version](https://img.shields.io/npm/v/onyx-security-cli.svg)](https://www.npmjs.com/package/onyx-security-cli)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/Sagar4173/ONYX/blob/master/LICENSE)

ONYX Security CLI scans source code, secrets, dependencies, containers, and
authorized web applications locally. Run it from a project directory without an
ONYX account, API token, database, or backend `.env`.

## Install

Requires Node.js 18 or newer. The npm launcher installs the matching native
bundle for Windows x64, Linux x64, macOS arm64, or macOS x64:

```sh
npm install -g onyx-security-cli
onyx --version
```

If your terminal cannot find `onyx`, make sure your npm global bin directory is
on `PATH`. Uninstall with `npm uninstall -g onyx-security-cli`.

## Quick start

Run a fast default scan from your repository root:

```sh
onyx scan
```

`onyx` is strict by default: if a selected scanner cannot run, the scan fails
closed with exit code `2` instead of silently reporting partial results. Use
`--allow-incomplete` only when you intentionally want a pass with incomplete
coverage.

Common commands:

```sh
onyx doctor
onyx scan --profile full
onyx scan --staged
onyx scan --base origin/main
onyx scan --scanners bandit,trivy
onyx scan --json
onyx scan --format sarif --output onyx.sarif
onyx scan --path ./another-project
onyx scanners list
onyx scanners install --all
onyx hooks install
onyx hooks status
onyx mcp
```

`onyx scan --staged` scans the exact staged index contents, ignoring unstaged
working-tree edits.

## Git hooks

`onyx hooks install` adds both hooks by default:

- `pre-commit` scans the exact staged snapshot with the fast `detect-secrets`
  and `gitleaks` secret scanners.
- `pre-push` scans the exact commits being pushed with the full gate profile.

Use `--no-pre-commit` or `--no-pre-push` to opt out, and
`--pre-commit-scanners` to choose fast scanners. Installation preflights the
required scanners and provisions missing pinned tools when downloads are
enabled; a missing scanner fails installation unless `--allow-incomplete` is
passed. Existing foreign hooks are backed up and chained, not replaced, and
`onyx hooks uninstall` restores them. For Husky, pre-commit, or lefthook, call
`onyx hooks run pre-commit` or `onyx hooks run pre-push` directly. The hosted PR
gate remains the server-side backstop.

## Scan modes

- `repository` (default): static repository analysis only.
- `live`: runs Nuclei and OWASP ZAP against an authorized target URL with no
  repository. Requires `--mode live --target-url https://... --authorize-target`.
- `full_assessment`: combines repository analysis with authorized DAST, plus
  optional host auditing on Linux and macOS.

```sh
# Authorized live application scan
onyx scan --mode live --target-url https://staging.example.com --authorize-target

# Full security assessment with repository, DAST, and host audit
onyx scan --mode full_assessment --profile full \
  --target-url https://staging.example.com --authorize-target --host-audit
```

Live and full-assessment modes require `--authorize-target` to confirm that you
own the target or have explicit permission to test it. Targets must be public
`http://` or `https://` URLs without embedded credentials.

## Profiles and scanners

- `gate` (default): Bandit, detect-secrets, Semgrep, and GitLeaks.
- `full`: all locally applicable scanners: AI App Security, Bandit, Checkov,
  CodeQL, Dependency Governance, detect-secrets, GitLeaks, Lynis, Nuclei,
  OWASP ZAP, Safety, Semgrep, SOPS, and Trivy.

The bundle includes Bandit, detect-secrets, AI App Security, and Dependency
Governance. Missing external tools selected for a run are downloaded from
pinned upstream versions into a per-user cache (`~/.onyx/scanners/`) and
verified with SHA-256 checksums when published upstream. Tools already on
`PATH` are used as-is. Disable downloads with `--no-install` or
`ONYX_DISABLE_TOOL_INSTALL=1`; set `ONYX_SCANNER_CACHE` to change the cache
location.

## Project configuration

Add `.onyx.yaml` or `.onyx.yml` at the scan root to set repeatable defaults:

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

CLI flags override config values. Use `--config PATH` to select another config
file or `--no-config` to ignore project config.

## Output and exit codes

`--json` (or `--format json`) emits a single JSON report on stdout with
diagnostics on stderr. `--format sarif` emits SARIF 2.1.0. Use `--output PATH`
to write machine-readable output atomically to a file. `--verbose`, `--quiet`,
`--no-color`, and `NO_COLOR` control terminal output.

| Exit code | Meaning |
|---|---|
| `0` | Policy passed for the scanned scope |
| `1` | Blocking findings (critical/high by default) |
| `2` | Scan or input error, including fail-closed incomplete coverage |

## Commands

| Command | Purpose |
|---|---|
| `onyx scan` | Local repository, live application, or full-assessment scan |
| `onyx doctor` | Check CLI setup and scanner coverage |
| `onyx scanners list` | Show managed scanner cache status and versions |
| `onyx scanners install` | Pre-install pinned scanner tools |
| `onyx hooks install` | Install managed pre-commit and pre-push Git hooks |
| `onyx gate` | Create and poll a hosted ONYX PR security gate run |
| `onyx mcp` | Serve ONYX local scan and API tools over stdio via MCP |

`onyx gate` and hosted MCP API tools require an ONYX server URL and API token.
npm installs support `scan`, `scanners`, `doctor`, `hooks`, `gate`, and `mcp`.
Local AI fixing (`onyx fix`) is not included in the npm bundle; run it from an
ONYX backend checkout after backend setup (see the CLI guide linked below).

## Links

- [Repository](https://github.com/Sagar4173/ONYX)
- [CLI guide](https://github.com/Sagar4173/ONYX/blob/master/backend/README.md)
- [Installation guide](https://github.com/Sagar4173/ONYX/blob/master/docs/INSTALLATION.md)
- [CI gate guide](https://github.com/Sagar4173/ONYX/blob/master/docs/CI_GATE.md)
- [Issues](https://github.com/Sagar4173/ONYX/issues)
- [Releases and standalone archives](https://github.com/Sagar4173/ONYX/releases)

## License

MIT
