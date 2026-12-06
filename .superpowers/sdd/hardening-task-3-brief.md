# Task 3 brief — Atomic outcome write + approval claim

Read first: spec §2 (`docs/superpowers/specs/2026-10-20-post-qa-hardening-design.md`) and
`backend/services/ai/fix_runner.py` as it stands after Tasks 2 (`c25f17c`) and the controller
amendment (`7b1a648`). Requirements below are exact; do not rename helper
`_release_claim` or change exception copies.

## A. `_record_fix_outcome` — single atomic array-filtered update

Replace the whole-document `save()` implementation with:

```python
async def _record_fix_outcome(
    scan_report: ScanReport, finding: VulnerabilityFinding, *, pr_url: str, verification: Dict[str, Any]
) -> None:
```
- Keep the early return when `metadata.get("findings")` is not a list.
- `ident = {"$or": [{"e.id": finding.id}, {"e.rule_id": finding.id}]}`
- When `finding.file_path` is truthy:
  `path = {"$or": [{"e.file_path": {"$exists": False}}, {"e.file_path": None},
                   {"e.file_path": {"$in": [finding.file_path, _norm_path(finding.file_path)]}}]}`
  and `array_filter = {"$and": [ident, path]}`; otherwise `array_filter = ident`.
- One call:
  `ScanReport.get_motor_collection().update_one({"_id": getattr(scan_report, "id", None)},
  {"$set": {"metadata.findings.$[e].fix_status": status,
            "metadata.findings.$[e].fix_pr_url": pr_url}},
  array_filters=[array_filter])`
  where `status = "verified" if verification.get("verified") else "pr_created"`.
- Mirror the same entries in memory with the existing `_entry_matches_finding` loop (keep
  pre-existing keys), but **no `scan_report.save()`**. Do not branch the mirror on
  `matched_count` (the in-memory object is not the DB row under test).

## B. `approve_fix` — claim the pending map before any await into clone/PR

Rewrite the beginning of `approve_fix` (keep the dry-run guard first):

```python
for attempt in range(_MAX_CAS_ATTEMPTS):
    source = scan_report if attempt == 0 else await _refresh_report(scan_report)
    metadata = source.metadata if isinstance(source.metadata, dict) else {}
    pending_map = metadata.get(PENDING_FIXES)
    pending = pending_map.get(finding_id) if isinstance(pending_map, dict) else None
    if not isinstance(pending, dict):
        raise AutoFixError(
            f"No pending fix for finding {finding_id} — it may already have been approved"
        )
    if not _claim_is_stale(pending):
        raise AutoFixError("Approval already in progress for this fix")
    original = dict(pending_map)
    marked = {
        **original,
        finding_id: {**pending, "_approving": True, "_approving_at": time.time()},
    }
    if await _cas_pending_map(scan_report, original, marked):
        scan_report.metadata = {**metadata, PENDING_FIXES: marked}
        break
else:
    raise AutoFixError(
        f"No pending fix for finding {finding_id} — it may already have been approved"
    )
```

Add helper:

```python
async def _release_claim(scan_report: ScanReport, marked: dict, original: dict) -> None:
```
- `if await _cas_pending_map(scan_report, marked, original):` mirror
  `scan_report.metadata = {**metadata, PENDING_FIXES: original}`.
- Single attempt; on CAS miss leave state untouched (never clobber a newer write).

Flow after the claim:
1. Wrap everything from `_find_finding` through `_open_pr` and the success-removal in a
   `try/except BaseException`; on exception, `await _release_claim(scan_report, marked,
   original)` (guard that await in `try/except Exception: logger.exception(...)` so
   cancellation still re-raises) and re-raise. Keep the existing `finally` clone cleanup.
2. Success: after `_open_pr(...)` returns, remove the entry with one CAS:
   `remaining = {k: v for k, v in marked.items() if k != finding_id}`;
   `if await _cas_pending_map(scan_report, marked, remaining):` mirror — set `PENDING_FIXES`
   when non-empty, else pop the key — then `return result`.
3. **Delete `await scan_report.save()`** entirely.

## C. Tests — `backend/tests/test_fix_runner.py` (TDD; record RED for the right reason first)

The module-level autouse `_cas_pending_map` mock (True) stays. Add an `outcome_collection`
fixture returning `_fake_collection()`, and for every test that reaches `_record_fix_outcome`
patch `ScanReport.get_motor_collection` to return it.

Update existing record-outcome tests (currently assert `save.assert_awaited()`):
- assert `update_one` awaited once, filter `{"_id": ...}`, `$set` keys
  `metadata.findings.$[e].fix_status` / `.fix_pr_url`, and `array_filters` as a kwarg;
- assert `scan_report.save.assert_not_awaited()`;
- keep in-memory mirror assertions (all five tests).
- Add: `test_record_outcome_adds_path_filter` — duplicate-rule test asserts the path clause
  contains `$in: ["b.py", "b.py"]` (or the exact list) and `{"$exists": False}`/`None` arms.
- Add: `test_record_outcome_without_file_path_uses_ident_only` — `finding.file_path = ""`
  → `array_filters == [ident]` (no `$and`).
- Add: `test_record_outcome_no_findings_list_skips_db` — metadata without `findings`
  → `update_one` not awaited, `save` not awaited.

Approve tests:
- `test_approve_success_pushes_and_clears_pending`: keep behavior assertions; add
  `scan_report.save.assert_not_awaited()`; with a recording CAS mock assert the first call is
  `(original, marked)` (marked entry has `_approving` True) and the final call is
  `(marked, {})`; pending key removed.
- `test_approve_without_pending_raises`: `match="No pending fix"` stays.
- New `test_approve_fresh_claim_raises_in_progress`: metadata pending entry with
  `_approving: True`, `_approving_at: time.time()` → `AutoFixError` matching
  "Approval already in progress"; CAS not called.
- New `test_approve_stale_claim_is_reclaimed`: `_approving_at: time.time() - 901` → approves
  normally (pending cleared, PR created).
- New `test_approve_claim_cas_exhaustion_raises_race`: CAS `return_value=False`
  → `AutoFixError` matching "No pending fix"; `_open_pr` patched and not awaited.
- `test_approve_rejects_path_changed_since_propose_and_restores_pending`: must still pass;
  assert the restore CAS used `(marked, original)` and the restored entry equals the original
  payload (no `_approving`/`_approving_at` keys).
- New `test_approve_release_never_clobbers_newer_map`: fail after claim (path changed) with
  `_cas_pending_map` `side_effect=[True, False]` → entry restored to the in-memory **marked**
  state is acceptable (release CAS missed), exception raised, no crash. Assert the release call
  expected the marked map.
- `test_concurrent_approve_claims_pending_before_open_pr`: the loser now hits the fresh marker
  copy — assert `"Approval already in progress" in str(losses[0])`; `_gated_open_pr` now sees
  the claimed entry (`pending_at_open_pr == [True]`); exactly one win; final map empty.

## D. Verification

- `.\\.venv\\Scripts\\python.exe -m pytest tests/test_fix_runner.py tests/test_auto_fix_routes.py -q`
- `.\\.venv\\Scripts\\python.exe -m pytest -q`
- No frontend changes in this task.
- Expected full backend: 776 + new tests (report exact number).

## E. Commit + report

One commit: `fix(hardening): atomic outcome write and approval claim`.
Write `.superpowers/sdd/hardening-task-3-report.md`; return only status, commit range,
one-line test summary, concerns.
