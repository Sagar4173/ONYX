# ONYX Developer Workflow — Phase 2 Implementation Plan

Date: 2026-12-12
Status: Completed
Scope: local scan, managed git hooks, and an MCP stdio server

## Objective

Extend the existing stdlib CI gate client into a developer-workflow surface
without changing the gate API contract:

1. `onyx scan` runs the fixed `gate-v1` scanner profile against a local
   directory, optionally scoped to changed files.
2. `onyx hooks install|uninstall|status` manages a marker-owned `pre-push`
   hook that runs the local scan against the refs being pushed.
3. `onyx mcp` serves the Model Context Protocol over stdio, exposing local
   scanning and read/run gate tools to IDE agents.

## Decisions

- `cli/onyx.py` remains stdlib-only at import time. Backend scanner imports are
  lazy so the CI `gate` command still runs without backend dependencies.
- Local scans use `services.gate.scanner.run_gate_scan`, so findings, scanner
  hardening, quarantine behavior, and suppressions match the hosted gate.
- Changed-file mode uses `git diff --name-only --diff-filter=ACMR`:
  `--base REV` compares a revision with the working tree, `--staged` compares
  the index with `HEAD`. Untracked files are not scanned because they cannot be
  pushed.
- Local scans fail closed on scanner errors by default and fail on
  `critical,high` findings by default; both are configurable.
- The pre-push hook is marker-owned (`# onyx-managed-pre-push`). Installation
  refuses to overwrite a foreign hook unless `--force` is passed. Uninstall
  refuses to remove a foreign hook.
- The MCP server uses newline-delimited JSON-RPC 2.0 on stdio, implements the
  legacy `initialize` handshake (versions `2024-11-05` through `2025-11-25`),
  and advertises only the `tools` capability. Unknown modern
  `server/discover` probes return method-not-found so modern clients fall back
  to `initialize` as the specification requires.
- MCP API tools use `ONYX_API_URL` / `ONYX_API_TOKEN`; local scanning and hook
  management do not require the API.
- MCP tool failures are returned as `isError: true` tool results so the model
  can self-correct; protocol failures use JSON-RPC errors.

## Tools exposed by `onyx mcp`

| Tool | Source | Purpose |
|---|---|---|
| `onyx_local_scan` | local | Run the gate profile on a directory; optional `base`/`staged` scoping |
| `onyx_list_projects` | API | List accessible projects |
| `onyx_list_reports` | API | List accessible scan reports |
| `onyx_get_report` | API | Read one scan report |
| `onyx_create_gate` | API | Create a PR gate run |
| `onyx_get_gate` | API | Poll a gate run |
| `onyx_gate_sarif` | API | Download SARIF 2.1.0 for a gate run |

## Files

| File | Change |
|---|---|
| `backend/cli/onyx.py` | Dispatch gate/scan/hooks/mcp subcommands; keep gate logic unchanged |
| `backend/cli/local_scan.py` | Git change discovery, gate-profile local scan, result rendering |
| `backend/cli/hooks.py` | Managed pre-push install/uninstall/status |
| `backend/cli/mcp.py` | Stdio JSON-RPC server, tool schemas, API/local dispatch |
| `backend/tests/test_cli_local_scan.py` | Change discovery, policy, rendering, CLI dispatch |
| `backend/tests/test_cli_hooks.py` | Install/status/uninstall, ownership, force, hooksPath |
| `backend/tests/test_cli_mcp.py` | Handshake, tools/list, tools/call, stdio framing, errors |
| `docs/CI_GATE.md` | Developer-workflow usage and limitations |
| `docs/PROJECT_STATUS.md`, `docs/ROADMAP.md` | Status after verification |

## Verification

- Targeted CLI tests.
- Full backend suite (expected count grows by the new tests).
- Ruff.
- Manual stdio smoke test: initialize, tools/list, one local scan.
- `git diff --check`.

## Verification evidence

- Targeted CLI suite: 95 passed (`test_cli_local_scan.py`,
  `test_cli_hooks.py`, `test_cli_mcp.py`, `test_gate_cli.py`).
- Full backend suite: 1475 passed, 5 skipped.
- Ruff: clean.
- Manual stdio smoke: initialize and `onyx_local_scan` returned only JSON-RPC
  lines on stdout; scanner logs went to stderr; the scan found 3 findings with
  Bandit and detect-secrets.
- Manual hook smoke: install, status, uninstall, and status-after-uninstall
  returned the expected codes in a disposable repository.
- `git diff --check`: clean.

## Out of scope

- Publishing an npm/PyPI package for the CLI.
- Hosted MCP transports (SSE/HTTP); stdio only.
- Autonomous fixes (Phase 3) and AI-app scanners (Phase 4).
