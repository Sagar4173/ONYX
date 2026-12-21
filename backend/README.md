# ONYX CLI

Install once, then run `onyx scan` from the project directory you want to scan.
The local scanner needs no ONYX account, API token, database, or backend `.env`.

## Install on Windows x64

In PowerShell:

```powershell
irm https://onyx.ajuna.website/install.ps1 | iex
```

This installs ONYX for your Windows account and adds it to PATH. A basic local
scan needs no separate Python, Git, or pipx installation. You can
[inspect the installer](https://onyx.ajuna.website/install.ps1) before running
it. If your IDE was already open, restart it to pick up the PATH change.

## Install from source (other platforms or development)

With Python 3.10 or newer, Git, and [pipx](https://pipx.pypa.io/stable/installation/)
installed:

```sh
pipx install "git+https://github.com/Sagar4173/ONYX.git#subdirectory=backend"
onyx doctor
```

For a checked-out copy, run `pipx install ./backend` from the checkout root.
If your terminal cannot find `onyx`, run `pipx ensurepath` and reopen it.
Use `pipx upgrade onyx-security-cli` to update and
`pipx uninstall onyx-security-cli` to remove it. Pin the Git URL to a trusted
commit with `@<commit>` before `#subdirectory=backend` for repeatable CI setup.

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
