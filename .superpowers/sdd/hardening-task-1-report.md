# Task 1 report — Report metadata redaction (backend)

Status: DONE
Commit: `d4d0393` (`fix(hardening): redact pending fix payloads from report responses`)
Range: `3be9968..d4d0393`

## Change

- Added `backend/utils/report_metadata.py` with `SENSITIVE_METADATA_KEYS = ("pending_fixes",)`
  and `redacted_report_metadata(metadata)`: non-dict → `{}`, dict → shallow copy without
  sensitive keys. Input is never mutated; all other keys/values are preserved by reference.
- `backend/routes/reports/detail.py`: response `"metadata"` now
  `redacted_report_metadata(report.metadata)`.
- `backend/routes/reports/export.py`: JSON export `report_data["metadata"]` now
  `redacted_report_metadata(report.metadata)`.
- No changes to `routes/auto_fix.py`, `fix_runner.get_fix_state`, or the PDF generator.

## TDD evidence

### RED 1 — new tests before implementation

Command: `.\\.venv\\Scripts\\python.exe -m pytest tests/test_report_metadata_redaction.py tests/test_report_export_download.py -q`

- `tests/test_report_metadata_redaction.py`: collection error,
  `ModuleNotFoundError: No module named 'utils.report_metadata'` (all 6 planned tests red).
- Export test run separately (collection error interrupted the combined run):
  `1 failed, 5 passed` —
  `test_download_json_redacts_pending_fix_payloads` failed at
  `assert data["metadata"] == {"triage": {"cached": True}}`; actual metadata still contained
  `pending_fixes` with `patched_content: "SECRET PATCH"` / `base_sha: "s"`.

### RED 2 — helper created, routes unchanged

Command: `.\\.venv\\Scripts\\python.exe -m pytest tests/test_report_metadata_redaction.py -q`

Result: `5 passed, 1 failed`.
- Helper unit tests green (strip `pending_fixes`, non-dict → `{}`, input not mutated).
- `TestReportDetailRedactsPendingFixes::test_detail_omits_pending_fixes` failed for the
  intended reason: response metadata still included `pending_fixes` with
  `patched_content: "SECRET PATCH"`.

Harness note: the first draft of the detail test patched the global
`ScanReport.find_one` as the brief described, but the route's query expression
`ScanReport.scan_id == report_id` raises `AttributeError('scan_id')` in tests because Beanie
field expressions are only initialized by `init_beanie` at app startup. The test therefore
patches `routes.reports.detail.ScanReport` (the symbol as the route sees it) and stubs
`find_one` on it. URL, status, and all assertions match the brief.

### GREEN — targeted

Command: `.\\.venv\\Scripts\\python.exe -m pytest tests/test_report_metadata_redaction.py tests/test_report_export_download.py -q`

Result: `12 passed in 4.05s`.

### GREEN — full backend suite

Command: `.\\.venv\\Scripts\\python.exe -m pytest -q`

Result: `766 passed in 50.12s` (baseline 759 + 7 new tests).

## Tests added

`backend/tests/test_report_metadata_redaction.py` (6 tests):
- `test_strips_pending_fixes_and_preserves_other_keys`
- `test_returns_empty_dict_for_non_dict[None|list|str]` (parametrized, 3)
- `test_does_not_mutate_input`
- `test_detail_omits_pending_fixes` (GET `/api/reports/qa-live-check-001`; 200;
  metadata equals `{"triage": {"cached": True}}`; raw text contains neither `SECRET PATCH`
  nor `pending_fixes`)

`backend/tests/test_report_export_download.py` (1 new test):
- `test_download_json_redacts_pending_fix_payloads` (GET
  `/api/reports/qa-live-check-001/download?format=json`; 200; metadata equals
  `{"triage": {"cached": True}}`; raw text contains neither `SECRET PATCH` nor
  `pending_fixes`)

## Files changed

- `backend/utils/report_metadata.py` (new)
- `backend/routes/reports/detail.py`
- `backend/routes/reports/export.py`
- `backend/tests/test_report_metadata_redaction.py` (new)
- `backend/tests/test_report_export_download.py`

Commit contains exactly these 5 files. Nothing pushed. `.superpowers/` and `docs/` untouched by
the commit.

## Concerns

- None blocking. The detail test patches the route-module `ScanReport` rather than the class
  attribute directly (see harness note); production behavior is unchanged.
- Redaction is intentionally shallow per spec §1: only a top-level `pending_fixes` key is
  removed; no nested/paths variant is handled.
