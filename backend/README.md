# ONYX CLI

Install once, then run `onyx scan` from the project directory you want to scan.
The local scanner needs no ONYX account, API token, database, or backend `.env`.

## Install

With Node.js and npm installed:

```sh
npm install -g onyx-platform-cli
onyx scan
```

The npm launcher installs the matching native bundle for Windows x64, Linux
x64, macOS arm64, or macOS x64. No Python, Git, or future network download is
needed after installation. If your terminal cannot find `onyx`, check that your
npm global bin directory is on PATH. Remove it with
`npm uninstall -g onyx-platform-cli`.

For a source checkout with Python 3.10+ and Git, use pipx instead:

```sh
pipx install "git+https://github.com/Sagar4173/ONYX.git#subdirectory=backend"
```

`npm` and `pipx` install the same `onyx` command.

- On Windows, `onyx hooks install` writes a portable POSIX shell hook for Git for
  Windows. If `sh` is not available in your Git installation, use `onyx scan`
  directly.

## Scan

```sh
onyx scan
onyx scan --staged
onyx scan --base origin/main
onyx scan --path ./another-project --json
onyx hooks install
```

`onyx scan` scans the current directory. `--staged` selects staged paths, but
reads their current working-tree contents. `--base` selects paths changed since
the specified Git revision. The hook uses the installed interpreter, even when
`onyx` is not on the hook's PATH. Remove it with `onyx hooks uninstall` before
uninstalling the CLI.

The base installation includes Bandit (Python) and detect-secrets. To add
coverage, run `pipx inject onyx-security-cli semgrep` on a [supported Semgrep
platform](https://semgrep.dev/docs/getting-started/) and install
[Gitleaks](https://github.com/gitleaks/gitleaks#installing) on PATH. Semgrep's
default rule pack can require network access. `onyx doctor` reports which tools
it can locate; the scan report shows which scanners actually completed.

Exit codes: `0` policy passed for the scanned scope, `1` blocking findings,
`2` scan or input error. By default critical and high findings block.
Unavailable scanners are shown as skipped; a passing result with skipped
scanners has limited coverage. Scanner errors fail the scan unless explicitly
allowed. The gate profile may temporarily move scanner ignore files and
restore them, so use a writable checkout and avoid simultaneous scans of
the same working tree.

Use `--json` for a single report on stdout, with diagnostics on stderr.
Reports include `schema_version`, `scope`, `summary`, `coverage`, and findings.
For plain text without ANSI styling, use `--no-color` or set `NO_COLOR`.

The `gate` command uses the hosted API; see [CI Gate](../docs/CI_GATE.md).
`onyx mcp` provides local scan and API tools. AI-backed fixing still requires
the configured backend checkout; use `python -m cli.onyx fix` or
`python -m cli.onyx mcp` there to enable that workflow.
