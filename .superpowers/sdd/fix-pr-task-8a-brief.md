# Task 8a Brief — Match fix outcomes against real metadata shape

Base commit: `e60489f` (HEAD). Workdir: `E:\Projects\ONYX\backend`. Read `.superpowers/sdd/fix-pr-constraints.md` first and follow it.

## Background (controller-verified root cause — do not re-investigate)

Real scans write `metadata["findings"]` as **raw scanner dicts** (`routes/webhook/scan_operations.py:406,499`), whose keys are:
`title, severity, scanner, description, file_path, line_number, rule_id, cwe_id, confidence, code_snippet, owasp_category` (+ enrichment adds `remediation, fix_effort, remediation_code`).
There is **no `"id"` key** — DB probe over 8 real reports: 0/87 entries have `id`.

`VulnerabilityFinding.id` is set to the raw `rule_id` during conversion (`scan_operations.py:354`), and the frontend passes that same value as `finding_id`.

But:
- `services/ai/fix_runner.py:122` (`_record_fix_outcome`) matches `entry.get("id") == finding.id`
- `services/ai/fix_runner.py:144` (`get_fix_state`) matches `entry.get("id") == finding_id`

Result on real data: PR outcomes are never persisted, and `get_fix_state` can never return `pr_created`/`verified` (awaiting_approval works fine). Unit tests missed it because fixtures fabricate `{"id": ...}` entries; the comment at `tests/test_fix_runner.py:423` claims the fixture "mirrors the raw dict copy written by process_real_scan" but it does not.

Note `verify_fix` tests already acknowledge the real shape: "real scanner shape: rule_id + file_path, no id field" (`test_fix_runner.py:377`).

## Fix (exact)

In `backend/services/ai/fix_runner.py`:

1. Add a helper next to `_path_matches` (reuse `_path_matches`; do not change its semantics):

```python
def _entry_matches_finding(entry: Dict[str, Any], finding: VulnerabilityFinding) -> bool:
    """Match a metadata.findings entry (raw scanner dict) to a finding.

    Real entries carry rule_id, not id; finding.id == rule_id on real scans.
    When both sides have a file path, it must match too so duplicate
    rule_ids on different files are disambiguated.
    """
    ident = entry.get("id") or entry.get("rule_id")
    if ident != finding.id:
        return False
    entry_path = entry.get("file_path")
    if entry_path and finding.file_path:
        return _path_matches(entry_path, finding.file_path)
    return True
```

2. `_record_fix_outcome` loop: replace
`if isinstance(entry, dict) and entry.get("id") == finding.id:` with
`if isinstance(entry, dict) and _entry_matches_finding(entry, finding):`

3. `get_fix_state` outcome loop: replace
`if isinstance(entry, dict) and entry.get("id") == finding_id:` with a match on
`entry.get("id") or entry.get("rule_id")` equal to `finding_id` (no path context available here; keep scanning until an entry with `fix_status in ("pr_created", "verified")` is found — current no-break behavior stays).

## Tests (TDD: write them first, watch the new ones fail for the right reason, then fix)

File: `backend/tests/test_fix_runner.py`. Use existing fixtures (`scan_report`, `finding`) — check `tests/conftest.py` and the top of the test file for their exact field values before writing (finding.id is `"finding-001"`).

1. NEW `test_get_fix_state_outcome_pr_created_raw_shape`: metadata.findings = one raw-shape entry
   `{"rule_id": <finding id>, "file_path": <finding file_path>, "title": "Shell injection", "fix_pr_url": "https://x/pull/3", "fix_status": "pr_created"}` → `get_fix_state` returns pr_created + url + file_path. (RED today: returns none.)
2. NEW `test_get_fix_state_raw_entry_without_status_returns_none`: same raw entry but no `fix_status`/`fix_pr_url`, no pending → status `"none"`.
3. UPDATE `test_open_pr_records_verification_and_status` (:419): change the metadata entry from `{"id": "finding-001", "title": "Shell injection"}` to the real raw shape `{"rule_id": <finding id>, "file_path": <finding file_path>, "title": "Shell injection"}`, and additionally assert the pre-existing keys survive (`entry["title"] == "Shell injection"`, `entry["rule_id"]`/`file_path` intact). Remove/replace the now-wrong comment at :423. (RED today: `changed` stays False → assertions on fix_status fail.)
4. NEW `test_record_outcome_disambiguates_duplicate_rule_id_by_path`: two entries with the same `rule_id` but `file_path` `"a.py"` and `"b.py"`; finding's file_path is `"b.py"`; call `_record_fix_outcome` directly with `verification={"verified": False}` → only the `"b.py"` entry gets `fix_status == "pr_created"` + `fix_pr_url`; the `"a.py"` entry is untouched; save awaited.
5. KEEP all existing tests passing, including the id-keyed ones (`test_get_fix_state_outcome_pr_created` :318, `test_get_fix_state_outcome_wins_over_pending` :337) — they are the back-compat coverage for the `id` fallback.
6. NEW `test_record_outcome_updates_all_matching_duplicates`: two entries, same `rule_id`, same `file_path` → both updated (documents loop semantics). Only add if it stays small.

## Verification

```
.\.venv\Scripts\python.exe -m pytest tests/test_fix_runner.py -q
.\.venv\Scripts\python.exe -m pytest tests/test_auto_fix_routes.py -q
```
Expected: all green; test_fix_runner grows from 24 to 28 tests (28/28 passing). Do NOT run the full suite (controller will).

## Commit

Single commit, message: `fix(fix-pr): match fix outcomes by rule_id with path disambiguation`

## Out of scope

Do NOT touch routes, frontend, `verify_fix`, `_path_matches`, `get_fix_state`'s pending branch, or anything else. No drive-by refactors.

## Report

Write `.superpowers/sdd/fix-pr-task-8a-report.md` with: status; exact RED evidence (new test names + failure lines before fix); what changed (file:line); commands run + results; commit hash; any surprises.
