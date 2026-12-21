# ONYX CLI Experience Implementation Plan

> **For agentic workers:** Build owns implementation and verification in this session. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver an installable, isolated `onyx` command with simple local scanning, trustworthy human and JSON results, actionable setup diagnostics, and unchanged server gate behavior.

**Architecture:** Share a namespaced scanner core between the installed CLI and the server gate. Keep server settings in the backend adapter and keep existing backend import paths available. Render human output with a small dependency-free terminal layer; keep JSON machine-readable.

**Tech Stack:** Python 3.10+, setuptools `pyproject.toml` console entry point, pipx installation, existing scanner stack (Pydantic, PyYAML, detect-secrets, Bandit), pytest.

## Global Constraints

- Preserve the existing `gate-v1` scanner set, scanner security flags, suppressions, quarantine behavior, and fail-closed incomplete-scan semantics.
- Preserve exit codes: `0` policy passed, `1` policy failed on findings, `2` invocation or incomplete/error scan.
- A local scan must not require MongoDB, server `SECRET_KEY`, API credentials, or discover/load a target repository `.env`.
- `onyx scan` defaults to the current working directory; `--path`, `--staged`, `--base`, `--fail-on`, and `--json` remain supported.
- JSON stdout contains exactly one JSON document; progress and diagnostics go to stderr.
- Scans do not apply fixes. Retain the existing scanner quarantine and changed-file mirror cleanup. `fix --apply` and test execution remain explicitly opt-in.
- Never stage or modify the four existing untracked root alert files.
- Do not change the protected Aperture design or source-first setup specs.

---

## Design Decisions

1. **Installable app, not an alias:** create a setuptools distribution under `backend/` with an `onyx` console entry point and install in an isolated pipx environment. Source checkout invocation remains backward compatible.
2. **Reuse scanner implementation:** thread immutable `GateScanOptions` into the current gate scanner. Server gate callers pass settings explicitly; local CLI uses safe defaults without importing server settings.
3. **Isolate imports:** move the shared scanner core and CLI into `onyx_cli` and leave backend compatibility imports. Scanner timeouts and rule packs are supplied by the server adapter or local CLI. Verify the built wheel from an unrelated working directory.
4. **No TUI dependency:** use accessible, linear text, optional ANSI only on interactive terminals, and honor `NO_COLOR`. No cursor control, animations, emoji-only status, or external Rich dependency.
5. **Explicit result contract:** add additive JSON schema version and visible scan scope, scanner coverage/errors, policy, counts, and duration. Distinguish a policy failure from incomplete scanner execution.
6. **No implied certainty:** say “No findings in scanned scope,” never “secure”; show missing scanners and fail closed as today.
7. **Scope boundary:** this phase makes scan installation and results excellent and makes existing subcommands visible/helpful. Remote MCP and AI fix workflows retain their existing environment/dependency needs and must report missing requirements clearly; do not pretend they are standalone offline features.

### CLI patterns used

- [GitHub CLI](https://cli.github.com/manual/gh_help_formatting) and [Cargo](https://doc.rust-lang.org/cargo/reference/external-tools.html): human output and structured output are separate interfaces; document the report version and keep diagnostics out of stdout.
- [uv](https://docs.astral.sh/uv/reference/installer/): predictable, reversible installation; users can pin a source ref and remove the application without changing system Python.
- [Snyk](https://docs.snyk.io/developer-tools/snyk-cli/commands/test) and [Trivy](https://github.com/aquasecurity/trivy/blob/main/docs/guide/configuration/others.md): findings and scanner errors need distinct exit semantics; show what policy was evaluated.
- [ripgrep](https://github.com/BurntSushi/ripgrep/blob/master/GUIDE.md), [Semgrep](https://semgrep.dev/docs/cli-reference), and [CLI Guidelines](https://clig.dev/): explain scope, show missing coverage, accept pipes and narrow terminals, and make recovery commands discoverable.

### Alternatives considered

- **Alias only (`onyx = python -m cli.onyx`):** rejected because it retains checkout/PYTHONPATH coupling, backend `.env` discovery, and generic import collision risks.
- **New independent scan engine:** rejected because it duplicates scanner policy and risks parity drift.
- **Rich/TUI framework:** rejected for phase 1 because plain, redirected, accessible output is more important than animation and an extra runtime dependency is unnecessary.
- **Publish to PyPI now:** not assumed; build and wheel-test the package, document pipx install from the repository, and leave credentialed release/publishing as a separate approval.

## Acceptance Criteria

- A built wheel installs in an empty virtual environment and `onyx --help` / `onyx scan --help` work from a directory containing hostile generic module names.
- `onyx scan` works without server secrets and does not read the target `.env`; test with hostile sentinel files and environment isolation.
- Machine output parses as one JSON document in pass, findings, and incomplete/error cases; stderr is separate.
- `NO_COLOR`, non-TTY output, narrow width, Unicode hostile filenames, and normal terminal output are covered.
- Existing backend scan, gate, fix, hooks, and MCP tests remain green; server gate uses the same explicit values as before.
- Installer docs explain supported runtime, required/external scanner coverage, upgrades/uninstall, and setup/doctor recovery.

## Implementation Tasks

### Task 1: Decouple gate scanner configuration without behavior drift

**Files:** `backend/services/gate/scanner.py`, `backend/services/gate/service.py`, `backend/cli/local_scan.py`, `backend/tests/test_gate_scanner.py`, `backend/tests/test_cli_local_scan.py`.

- [ ] Write tests proving the shared scanner module can import and run with no server secrets and default options remain 600 seconds / `p/ci`.
- [ ] Run those tests and confirm they fail because `config.settings` is imported.
- [ ] Add frozen `GateScanOptions(timeout_seconds=600, semgrep_rules="p/ci")`; pass it through scanner config, scanner kwargs, and per-scanner timeout.
- [ ] Pass server `settings` values explicitly from `services/gate/service.py`; local scan/fix use default options.
- [ ] Run targeted scanner, local scan, gate service tests.

### Task 2: Isolate the scan runtime

**Files:** `backend/onyx_cli/`, backend compatibility modules in `models/`, `services/`, `utils/`, and `cli/`, and `backend/tests/test_cli_standalone.py`.

- [ ] Add tests in fresh subprocesses that import local scan without `MONGODB_URI`, `SECRET_KEY`, or target `.env` values and do not load database/model/server modules.
- [ ] Confirm failures before implementation.
- [ ] Move shared modules behind the `onyx_cli` namespace. Keep the gate ORM model in server-only comparison code.
- [ ] Verify all documented package-level exports still resolve and existing server tests pass.

### Task 3: Package and install `onyx`

**Files:** `backend/pyproject.toml`, `backend/onyx_cli/__init__.py`, `backend/onyx_cli/__main__.py`, subprocess packaging tests (outside `backend/tests/conftest.py`).

- [ ] Add wheel-build/install smoke tests first: install local package into a clean venv, invoke generated `onyx` entry point from unrelated cwd without server secrets, and include hostile `cli.py`, `services/`, `models/`, `utils/`, and `config.py` sentinels in the cwd.
- [ ] Confirm tests fail while no project metadata/entrypoint exists.
- [ ] Add metadata for Python >=3.10, explicit safe package discovery, minimal scan dependencies, optional Semgrep extra, and `[project.scripts] onyx = "onyx_cli:main"`; exclude tests, env files, databases, logs, model weights, and frontend artifacts.
- [ ] Make bare `onyx` display concise help and success; wrapper lazily dispatches existing CLI so CI `gate` stays lightweight.
- [ ] Build wheel and inspect wheel contents for secrets/runtime artifacts; install and test on Windows and POSIX where CI is available.

### Task 4: Make the local scan terminal output clear and reliable

**Files:** `backend/cli/local_scan.py`, `backend/cli/terminal.py`, `backend/cli/onyx.py`, associated unit tests.

- [ ] Write output-contract tests first for clean scan, findings, mixed findings plus scanner errors, no scanners, redirected output, `NO_COLOR`, and terminal width.
- [ ] Confirm failures against current output.
- [ ] Implement a compact `SCAN PASSED` / `FINDINGS FOUND` / `SCAN INCOMPLETE` summary, repo/scope/coverage/policy/duration metadata, severity-grouped actionable locations, escaped control characters, optional TTY-only color/progress, and plain output fallback.
- [ ] Keep progress/diagnostics on stderr; ensure JSON stdout is exactly one schema-versioned document and preserve `--json` alias.
- [ ] Run output tests under narrow and non-TTY streams.

### Task 5: Add preflight diagnostics and install/usage documentation

**Files:** `backend/cli/onyx.py`, `backend/cli/doctor.py` or equivalent small implementation, `backend/README.md` (create if absent), `docs/CI_GATE.md`, `frontend/src/components/marketing/fieldManualData.js`, related tests.

- [ ] Define `onyx doctor` output contract tests for Python, Git, built-in scanner package, external Semgrep/Gitleaks tools, and safe recovery commands.
- [ ] Implement read-only diagnostics; do not download/install binaries or inspect/print secrets automatically.
- [ ] Update public Field Manual commands from `python -m cli.onyx scan --path .` to `onyx scan`, retaining explicit advanced examples only when needed.
- [ ] Document pipx install from the repository subdirectory, optional Semgrep, external Gitleaks installation per OS, expected `onyx doctor` output, scope, exit codes, JSON contract, shell hook, upgrade/uninstall, and limitations (Semgrep rules may need network; no unsupported offline claims).
- [ ] Run docs link/content checks and all CLI tests.

### Task 6: Full verification and independent review

**Files:** all above.

- [ ] Run full backend test suite, package wheel smoke suite, frontend tests for changed marketing copy, lint/format, build, and dependency audit.
- [ ] Review exact wheel contents and `git diff --check`; confirm four alert files remain untracked and unstaged.
- [ ] Review packaging/import isolation, environment boundaries, output semantics, and server parity against the runtime evidence.
- [ ] Fix confirmed high-impact findings and rerun relevant tests.
- [ ] Report exact PASS/FAIL/UNVERIFIED status and explicitly state PyPI publication/third-party scanner installation coverage.
