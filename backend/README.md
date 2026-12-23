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
x64, macOS arm64, or macOS x64. No Python, Git, or future network download is
needed for the bundled scanners. If your terminal cannot find `onyx`, check that
your npm global bin directory is on PATH. Remove it with
`npm uninstall -g onyx-security-cli`.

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
onyx scan --profile full
onyx scan --profile full --target-url https://staging.example.com
onyx scan --profile full --host-audit
onyx scan --scanners bandit,trivy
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

### Profiles and scanner selection

- `gate` (default, also accepted as `default`): Bandit, detect-secrets, Semgrep,
  and GitLeaks. This is the same scanner set as the hosted `gate-v1` profile.
- `full`: every locally applicable scanner: AI App Security, Bandit, Checkov,
  CodeQL, Dependency Governance, detect-secrets, GitLeaks, Lynis, Nuclei,
  OWASP ZAP, Safety, Semgrep, SOPS, and Trivy.
  - OWASP ZAP and Nuclei are DAST scanners. They are skipped with a reason
    unless `--target-url` supplies an explicit `http://` or `https://` target
    without embedded credentials. Only that exact URL is added to the scanner
    target allowlist.
  - Lynis audits the local host. It is skipped with a reason unless
    `--host-audit` is passed.
  - Without those flags, the full profile still runs the other eleven local
    scanners and lists DAST and Lynis as skipped.
- `--scanners LIST` overrides the profile defaults with a comma-separated list.
  Names are case-insensitive and common aliases normalize (`detect_secrets`,
  `dependency_governance`, `ai_app`, `owasp_zap`, `owasp-zap`). Selecting a DAST
  scanner without `--target-url`, or `lynis` without `--host-audit`, is an
  input error (exit 2).

The npm bundle ships Bandit, detect-secrets, and the two built-in scanners
(AI App Security and Dependency Governance), so those four work without extra
tools. The full profile also uses external tools found on PATH: Semgrep,
GitLeaks, Safety, Checkov, CodeQL, Trivy, SOPS, Nuclei, OWASP ZAP, and Lynis.
For pipx installs, add Semgrep with `pipx inject onyx-security-cli semgrep` on
a [supported Semgrep platform](https://semgrep.dev/docs/getting-started/). For
npm installs, install Semgrep and the other external tools separately and make
them available on PATH. Semgrep's default rule pack can require network access.
`onyx doctor` reports gate and full-profile coverage plus install remedies.

Exit codes: `0` policy passed for the scanned scope, `1` blocking findings,
`2` scan or input error. By default critical and high findings block.
Unavailable scanners are skipped with a reason and omitted from
`scanners_used`; coverage is incomplete when any selected scanner was skipped,
errored, or could not run. Scanner errors fail the scan unless explicitly
allowed with `--allow-scan-errors`. Local scans (gate and full profiles)
temporarily move repository scanner config files (`.bandit`, `.checkov.yaml`/
`.yml`, `.gitleaks.toml`, `.gitleaksignore`, `.semgrepignore`, `.trivyignore`,
`.trivyignore.yaml`, `trivy.yaml`, `trivy-secret.yaml`, including nested files) and restore them, so
use a writable checkout and avoid simultaneous scans of the same working tree.
`.sops.yaml` and `.sops.yml` are not moved because the SOPS scanner validates
them. Safety 3.x may require authentication; when it fails, the error is
reported instead of returning an empty result.

Use `--json` for a single report on stdout, with diagnostics on stderr.
Reports include `schema_version` (1), `profile`, `scope`, `summary`, `coverage`,
findings, and per-scanner `skip_reasons` at both top level and under
`coverage`. For plain text without ANSI styling, use `--no-color` or set
`NO_COLOR`.

The `gate` command uses the hosted API; see [CI Gate](../docs/CI_GATE.md).
`onyx mcp` provides local scan and API tools. AI-backed fixing still requires
the configured backend checkout; use `python -m cli.onyx fix` or
`python -m cli.onyx mcp` there to enable that workflow.
