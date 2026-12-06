# ONYX Phase 4 — Smarter Triage — Execution Ledger

**Plan:** `docs/superpowers/plans/2026-10-09-onyx-phase4-ml-investigate.md`
**Spec:** `docs/superpowers/specs/2026-10-06-onyx-ai-native-redesign-design.md` §4.4 (triage labels + investigate), §5.1 Phase 4 row (P4), §5.2 (isolation-forest metrics honesty)
**Mode:** subagent-driven (fresh implementer + task reviewer per task; controller-implemented fallback for T4/T5 after repeated subagent-channel interruptions)

## Verification gates (Task 9 gates run at 9db6041; re-confirmed at final HEAD bbaaba1)

| Gate | Command | Result |
|---|---|---|
| Full suite | `pytest tests/ -q` | **708 passed** (Phase 3 final 658 → +50 net); re-run green at bbaaba1 after T10 fixes |
| Evals | `pytest evals/ -q -m eval` | **36 passed** (34 unchanged + 2 investigate golden), re-run green at bbaaba1 |
| Dependency gate | `git diff 0134d49..HEAD -- backend/requirements.txt` | exactly `+scikit-learn>=1.5.0   # Phase 4 IsolationForest (spec 2.4, 5.1 P4)` |
| Import smoke | `python -c "import app"` | OK (pre-existing webhook-secret warning only; no sqlite/mkdir side effects — lazy engine verified) |
| Scope/forbidden | `git diff 0134d49..HEAD --name-only` | 27 files, all backend/ in-scope (routes, services, models, tests, evals, config, app.py, requirements.txt); no `frontend/**`, no `enhanced.py`, no `test_scan_progress.py`, no `knowledge.db`, no `evals/cases.py` |

## Per-task record

| Task | Commits | Tests | Review |
|---|---|---|---|
| 1 dep + config | `5825b02` | 658→660 | clean (sklearn 1.9.1 imports on Python 3.14.7) |
| 2 triage labels | `1b66aa6` | 660→666 | clean |
| 3 labels drive ranking | `a2cb543` | 666→670 | clean |
| 4 FP heuristics + async EPSS | `db37f5c` | 670→677 | approved; controller-implemented after 2 aborted dispatches; material deviation disclosed (see below) |
| 5 agent_tools extraction | `f1425ee` | 677→681 | approved; controller-finished after aborted dispatch (alias removed, traversal-test import retargeted) |
| 6 investigate agent | `f85625a` | 681→687 | approved (6/6 targeted + 687 full re-run by reviewer) |
| 7 investigate route | `feaa51e` | 687→693 | approved (kill-switch-first order, pure 3-line rename, 26/26 + 693 re-run) |
| 8 IsolationForest + /api/ml | `9a465ea` | 693→708 | approved-with-concerns (21/21 spec; 5 Minors → this ledger); 15 targeted + 708 full + import smoke re-run |
| 9 golden evals + gates | `9db6041` (+ ledger, untracked per Phase 3 convention) | 708 / 36 evals | gates run by controller, all green |
| 10 final review + fixes | fix `bbaaba1` | 708 / 36 evals | whole-branch review "With fixes" (3 fixes) → fixes re-reviewed Approved |

Baseline: Phase 3 HEAD `0134d49`. Never pushed. Final: 10 commits, 708 tests, 36 evals.

## Disclosed deviations (user-visible or plan-verbatim departures)

1. **Task 4 (material, reviewer-verified):** plan said edit `utils/result_parser.py::_calculate_false_positive_score`, but that module is dead (broken `services.compliance_analyzer` import; zero importers; `false_positive_score` never set in live code). Heuristics implemented as `deterministic_fp_score()` in `services/triage/triage_service.py`, used in `_compute_composite_score` when `finding.false_positive_score is None` (stored value wins when present). Dead parser left untouched. Evidence: grep-verified zero importers + broken import; reviewer independently confirmed.
2. **Task 6:** fixture uses `ScanReport.model_construct` (beanie offline), repo-standard pattern (same as test_finding_labels.py).
3. **Task 8 (implementer disclosure, reviewer-verified):** sklearn 1.9.1 `IsolationForest` has no `feature_importances_`; zero-fallback branch exercised; keys still the six features; not surfaced via any endpoint (train response + dashboard SELECT omit it). Honest-metrics fields (anomaly_rate/score_mean/score_std) all real; legacy precision/recall/f1/accuracy attributes removed.

## Minor findings carried to final review (T10 triage)

From Task 7 review:
- `/api/ai/investigate` has no `@limiter` rate cap (chat routes have 30/min) — consider parity at whole-feature gate.
- Injection-block test uses mocked screen raise (brief-sanctioned; real 403 path covered by chat tests).

From Task 8 review (highest-value first):
- Offline Mongo test pins shape but not query operands (cutoff/status could silently regress) — **FIXED in bbaaba1** (operand-recording `_FieldExpr` + cutoff/status/arity assertions). Residual optional hardening: one-sided cutoff pin — a too-short-window unit-confusion bug would still slip; two-sided pin (`cutoff < now − 90d + 2min`) would close it.
- Zero-fallback `feature_importance` zeros need a one-line "unavailable not measured" comment (or None/omit).
- Degraded dashboard dict omits `total_recent_alerts` / `anomaly_detection_status` keys (client KeyError risk in the legacy-DB path the degradation exists for) — **FIXED in bbaaba1**.
- `_collect_training_data` loads complete ScanReport docs for the 90-day window (unbounded memory at production volume; brief-verbatim — projection/aggregation follow-up).
- `/status` `model_trained` / `active_model` reflect in-memory registry only; restart loses model until retrain (hydration-from-sqlite follow-up).
- `/status` `active_model` populated branch (`metrics` attribute access) has no test — shape mismatch would surface as 500 in production, not CI.
- Investigate agent no-lane path (`openai_compatible_spec` returns None) untested in investigate agent module (fix-agent has a parity test).

## Follow-ups (recorded, not blocking Phase 4 sign-off)

- Scan-pipeline anomaly auto-trigger (dashboard/manual train only in Phase 4).
- Clone-based investigate context (agent currently uses report-embedded finding+scan context only).
- Supervised FP calibration once labels accumulate (isolation-forest is unsupervised; labels API (T2-T3) is the data-collection groundwork).
- `agent_tools.py` AGENT_LANES rationale comment (T5).
- Rate-limit parity on `/api/ai/investigate` — **FIXED in bbaaba1** (30/minute, ai_chat parity).
- Two-sided cutoff assertion in test_collect_training_data_uses_mongo (optional hardening from fix re-review).
- Live prompt-guard label-vocab smoke before prod screening (carried from Phase 3).
- `asyncio.wait_for` on approve-time re-scan (carried from Phase 3).
- UX-track SSE frame contract (carried from Phase 3).
