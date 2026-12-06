# Task 1 brief — Report metadata redaction (backend)

Read first: `docs/superpowers/specs/2026-10-20-post-qa-hardening-design.md` §1 and
`docs/superpowers/plans/2026-10-20-post-qa-hardening.md` Global Constraints. This brief is the
authoritative requirements text; use its exact values.

## Problem

`GET /api/reports/{report_id}` (`routes/reports/detail.py:101`) and the JSON export
(`routes/reports/export.py:83`) return `report.metadata` verbatim. When a pending auto-fix
exists, `metadata.pending_fixes[*]` contains `patched_content` and `base_sha` — full pre-approval
patch text exposed through the general report APIs.

## Change

1. New file `backend/utils/report_metadata.py`:

```python
from typing import Any, Dict

SENSITIVE_METADATA_KEYS = ("pending_fixes",)


def redacted_report_metadata(metadata: Any) -> Dict[str, Any]:
    if not isinstance(metadata, dict):
        return {}
    return {k: v for k, v in metadata.items() if k not in SENSITIVE_METADATA_KEYS}
```

(Keep it minimal. Shallow copy. Never mutate the input. Preserve every other key/value,
including nested dicts — do not deep-copy or transform them.)

2. `routes/reports/detail.py`: import the helper and change
   `"metadata": report.metadata if report.metadata else {},` to
   `"metadata": redacted_report_metadata(report.metadata),`.
3. `routes/reports/export.py`: import the helper and change
   `"metadata": report.metadata if report.metadata else {},` to
   `"metadata": redacted_report_metadata(report.metadata),`.
4. Do not change `routes/auto_fix.py`, `fix_runner.get_fix_state`, or the PDF generator.

## Tests (TDD: write and watch fail first)

New `backend/tests/test_report_metadata_redaction.py`:

- Helper unit:
  - strips `pending_fixes` (entry containing `patched_content: "SECRET PATCH"`, `base_sha: "s"`)
    while keeping e.g. `"findings": [{"rule_id": "B608"}]`, `"triage": {"cached": True}`;
  - returns `{}` for `None`, `[]`, `"x"`;
  - does not mutate the input dict (input still contains `pending_fixes` after the call).
- Detail route (follow the TestClient pattern in `tests/test_finding_labels.py` around lines
  170–210: dependency override for `get_current_user`, patch `ScanReport.find_one`, patch
  `routes.reports.detail.get_user_project_ids` to return `[]`):
  - report metadata `{"pending_fixes": {"f-1": {"patched_content": "SECRET PATCH", "base_sha": "s"}}, "triage": {"cached": True}}`;
  - `GET /api/reports/qa-live-check-001` → 200;
  - `resp.json()["metadata"] == {"triage": {"cached": True}}`;
  - `"SECRET PATCH" not in resp.text` and `"pending_fixes" not in resp.text`.
- Export route: add to `backend/tests/test_report_export_download.py` (reuse `_make_report`,
  then set `report.metadata = {...same shape...}`):
  - `GET /api/reports/qa-live-check-001/download?format=json` → 200;
  - `data["metadata"] == {"triage": {"cached": True}}`; raw `resp.text` contains neither
    `"SECRET PATCH"` nor `"pending_fixes"`.

## Verification

- `.\\.venv\\Scripts\\python.exe -m pytest tests/test_report_metadata_redaction.py tests/test_report_export_download.py -q`
  (expect all green after the change; the two integration tests must fail before it).
- `.\\.venv\\Scripts\\python.exe -m pytest -q` (expect 759 + new tests, all green).

## Commit

One commit: `fix(hardening): redact pending fix payloads from report responses`.

## Report

Write the full report to `.superpowers/sdd/hardening-task-1-report.md` (RED evidence per test,
GREEN evidence, files changed, commit hash, full-suite count) and return only: status
(DONE/DONE_WITH_CONCERNS/BLOCKED/NEEDS_CONTEXT), commit range, one-line test summary, concerns.
