# ONYX Phase 3 — Agentic AI + Safety — Execution Ledger

**Plan:** `docs/superpowers/plans/2026-10-08-onyx-phase3-agentic.md`
**Spec:** `docs/superpowers/specs/2026-10-06-onyx-ai-native-redesign-design.md` §4 (4.1–4.5), §5.1 Phase 3 row, §5.3 lanes
**Mode:** subagent-driven (fresh implementer + task reviewer per task, fix rounds on Important findings)

## Verification gates (Task 9, all run at HEAD 13668be)

| Gate | Command | Result |
|---|---|---|
| Full suite | `pytest tests/ -q` | **650 passed** (baseline 593 → +57 net) |
| Evals unchanged | `pytest evals/ -q -m eval` | **34 passed** (untouched) |
| Dependency gate | `git diff cce114b..HEAD -- backend/requirements.txt` | exactly `+pydantic-ai-slim[openai]>=2.54.0,<3   # Phase 3 fix-agent (spec 4.2)` |
| Import smoke | import all Phase 3 modules + `StreamEvent` | `ok` (pre-existing webhook-secret warning only) |
| Scope/forbidden | `git status --porcelain`, `git diff --stat` | only plan-listed files in commits; no `frontend/**`, `enhanced.py`, `test_scan_progress.py`, `evals/**`, `knowledge.db` |
| Config surface | `.env.example` matches | `AUTO_FIX_REQUIRES_APPROVAL`, `INJECTION_SCREEN_*` present |

## Per-task record

| Task | Commits | Tests | Review |
|---|---|---|---|
| 1 dep+config | `b753c7b` | 593→596 | clean (controller spot-checked suite + no-push) |
| 2 injection screen | `42ac57e` | 596→605 | clean |
| 3 chat route screening | `665f740` | 605→608 | clean |
| 4 deterministic gates | `df595ba` → fix `0af7f42` | 608→623 | approved after fix round |
| 5 fix-agent | `083ce0b` | 623→632 | approved (9 brief deviations audit-justified) |
| 6 fix runner + routes | `571d32d` → fix `84dcdb7` | 632→637 | approved after fix round |
| 7 re-scan verification | `96055e3` → fix `b1bdff8` | 637→642 | approved after fix round |
| 8 SSE streaming | `13668be` | 642→650 | approved |
| 9 verification gates | (no commit) | 650 / 34 evals | gates run by controller, all green |
| 10 final review + fixes | fix `0134d49` | 650→**658** / 34 evals | whole-branch review "With fixes" → both fixes re-reviewed Approved |

Baseline: Phase 2 HEAD `cce114b`. Never pushed. Final: 12 commits, 658 tests, 34 evals.

## User-approved deviations from the plan's verbatim code

1. **Task 4 gates (fail-closed rails):** hunk-position line parsing replaced prefix sniffing (`++`-prefixed lines previously bypassed diff cap + secrets scan); `_norm` switched from `lstrip("./")` to `posixpath.normpath` (`.env`==`env` and `../` traversal shapes previously passed the allowlist).
2. **Task 6 approve race:** atomic pending-claim (pop before first await into `_open_pr`, restore-on-failure key-absent-only) — concurrent double-approve previously could double-open.
3. **Task 7 remaining evidence:** `rule_id at path` strings instead of `rec.get("id")` — scanner finding dicts have no `id`, so production would have reported `[null]`.

## Design decisions (per plan Global Constraints)

- **slim not full:** `pydantic-ai-slim[openai]` (≈11 pkgs) over `pydantic-ai` (~40 incl. google-genai 1→2, logfire, otel, mcp). openai 1.x→3.26.1 upgraded with zero suite regressions (gate held).
- **Added-lines secret scan via temp file:** detect-secrets `scan_file` on a temp file containing only added lines (no `unidiff` dep).
- **Gemini excluded from fix-agent lanes** (slim has no google-genai extra); Gemini still streams in chat via already-installed google-genai 2.14.
- **Finding-text screening deferred:** prompt-guard 30 RPM free tier vs scan volume; finding text already neutralized by `_one_line`/`_safe_json` before prompts.
- **Re-scan verification synchronous in approve request** (matches existing auto-fix); coarse match = rule_id + file-path-suffix.
- Safety rails held: approval default ON, dry-run default OFF, branch prefix `onyx-auto-fix/`, no shell/network tools, gates fail closed (incl. exception→ModelRetry wrap), ≤3 LLM turns, 4000-token budget, quota pre-consume, `InvocationTracer(purpose="fix_agent")`, no auto-merge.

## Accepted gaps (known, per plan scope decisions)

- No live-provider tests (all lanes tested via fake adapters/FunctionModel).
- Private-repo verification → `verified: null` (scanner clone takes no token; token support deliberately NOT added).
- Syntax gate `.py` only (stdlib `ast`; no JS/TS parser dep).
- No per-stream token accounting (chunks carry no usage; traces record latency only).
- Agent bypasses gateway rate/circuit (on-demand low volume; shares quota + own tracer); cache unused (tool-loop nondeterminism).
- Cross-request approve race (per-request `ScanReport` loads are not DB-atomic; in-process claim only).
- `gate_failures` field remains `[]` (brief never populates it).

## Minor findings deferred to final whole-branch review (roll-up)

- **T1:** `_settings()` env-leakage fragility in config test (plan-mandated).
- **T2:** `injection_screen.py:49` non-string content can TypeError past fail-open/closed (one-line isinstance guard); coverage gaps (HTTP 500/timeout, fail-closed missing key, unknown label); worst-case ~20s screen latency (route has no wait_for budget).
- **T3:** 503 body scrubbing unasserted; 403 asserts substring not exact body; dead `_payload` helper.
- **T4:** no ordinary-removed-line test post-rewrite; `.suffix` case-sensitive (`.PY` skips syntax gate); `ast.parse` non-SyntaxError propagates (fail-closed; wrapped by Task 5).
- **T5:** `ToolCallPart` final-output shape untested; `search_repo` rglob enumerates whole tree incl. `.git`/venv; failures never traced `ok=False`; test name overstates allowlist coverage; lint noise (unused logger/json/shadowed ModelRetry).
- **T6:** generic-exception→502 scrub test lost in rework (behavior intact); `created_at` stored, no expiry policy.
- **T7:** `verified:False/None → pr_created` flow untested; sync re-scan in request path has no timeout (brief-mandated, disclosed); emoji nit; `verification_markdown` test uses id-style `"f1"`.
- **T8:** SSE dynamic error text bypasses `_scrub` in non-prod (mirrors sync 502 path); route mid-stream error branch untested; 2 gateway tests env-fragile; SSE frame separators unasserted; done-frame outside try; disconnect relies on generator-close.
