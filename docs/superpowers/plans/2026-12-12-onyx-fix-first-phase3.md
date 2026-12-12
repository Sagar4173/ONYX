# ONYX Fix-First Workflow — Phase 3 Implementation Plan

Date: 2026-12-12
Status: Completed
Scope: local fix proposals, explicit apply, and re-scan verification

## Objective

Close the loop opened by Phase 2. A developer can scan locally, select one
blocking finding, let the existing bounded fix-agent propose a patch, inspect
the diff, apply it only with an explicit flag, and trust the result only after
the gate profile re-scans the patched file.

The hosted report path already has an approval-gated fix-agent, deterministic
patch gates, and post-PR re-scan verification. This phase reuses that engine
rather than creating a second fix implementation.

## Decisions

- `onyx fix` is dry-run by default. The only write path is an explicit
  `--apply`.
- The selected finding must come from a real local `gate-v1` scan. The tool
  never accepts an arbitrary file path plus rule ID without matching it to a
  current finding.
- Only regular, UTF-8 files inside the scan root are eligible. Symlinks,
  traversal paths, non-UTF-8 files, and files larger than 1 MB are refused.
- The existing fix-agent remains the only code-generation path. Its
  deterministic `propose_patch` gates still enforce the finding-file allowlist,
  Python syntax validation, diff-size limits, and added-line secret scanning.
- `--apply` writes the complete patched file through a same-directory temporary
  file and atomic replace while preserving the original file mode.
- Verification re-runs the gate profile against the patched file. Missing
  scanners, scanner errors, or an empty scanner set fail verification closed;
  the original bytes are restored and the command reports failure.
- Verification checks whether the original `rule_id` + file combination remains.
  Line movement is ignored. Other findings in the file are reported but do not
  invalidate the original fix.
- The MCP tool `onyx_local_fix` exposes the same flow with `apply` defaulting
  to false. Its stdout remains reserved for JSON-RPC messages.

## Command surface

```bash
python -m cli.onyx fix --path . --rule-id B101 --file app.py
python -m cli.onyx fix --path . --rule-id B101 --file app.py --line 12 --apply
python -m cli.onyx fix --path . --rule-id detect-secrets --file config.py --json
```

Exit codes: `0` proposed or verified, `1` verification rejected the patch and
restored the file, `2` scan/configuration/fix-agent failure.

## Files

| File | Change |
|---|---|
| `backend/cli/local_fix.py` | Finding selection, fix-agent invocation, atomic apply, re-scan verification, rendering |
| `backend/cli/onyx.py` | Add the lazy `fix` subcommand and backend `.env` loading |
| `backend/cli/mcp.py` | Add the `onyx_local_fix` tool schema and dispatch |
| `backend/tests/test_cli_local_fix.py` | Selection, dry-run, apply, restore, verification failure, and CLI tests |
| `backend/tests/test_cli_mcp.py` | Tool listing and local fix dispatch coverage |
| `docs/CI_GATE.md` | Local fix usage, MCP tool, and limitations |
| `docs/PROJECT_STATUS.md`, `docs/ROADMAP.md` | Status after verification |
| `docs/ARCHITECTURE.md` | CLI/fix workflow description |

## Verification

- Targeted CLI and fix tests.
- Full backend suite.
- Ruff.
- Manual dry-run with a real local scan and the configured provider when one is
  available; otherwise verify the provider-missing error path.
- `git diff --check`.

## Verification evidence

- Targeted CLI, gate scanner, gate service, and gate CLI tests: 197 passed,
  2 skipped.
- Full backend suite: 1512 passed, 6 skipped; the skips are the 3 real-Redis
  tests and the 3 symlink tests that need Windows developer mode.
- Ruff: clean for every changed Python file.
- Manual live run on a disposable repository with the Groq lane
  (`openai/gpt-oss-120b`): `onyx scan` reported Bandit `B101` at `app.py:2`;
  `onyx fix` printed a validated diff without writing; `onyx fix --apply`
  wrote the patch, re-scanned the file, reported `VERIFIED`, and a follow-up
  `onyx scan` returned zero findings.
- The same live run found and fixed a Windows console issue: a
  `UnicodeEncodeError` on BOM characters during diff rendering. The scanned
  directory contained no leftover `.onyx-gate-scan-*` mirror afterward;
  scanner tests cover quarantine restore separately.
- Added hardening beyond the plan: quarantine renames are restored after every
  scan (including local full scans of a live tree), changed-file mirrors are
  discarded by CLI callers and on scanner failure, and `--apply` refuses to
  write when the target changed while the proposal was being prepared.

## Out of scope

- Creating a pull request from a local fix. The hosted auto-fix flow remains the
  PR path.
- Multi-finding or whole-repository automatic fixes.
- Hosted gate-run fix proposals; this phase is the local developer workflow.
