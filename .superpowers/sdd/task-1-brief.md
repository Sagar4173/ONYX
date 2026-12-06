### Task 1: Backend — emit `cvss_score` in report detail payload

**Files:**
- Modify: `backend/routes/reports/detail.py:120-137` (`finding_data` dict, after `triage_label`)
- Test: `backend/tests/test_finding_labels.py` (`TestReportDetailExposesLabel`, import line 7)

**Interfaces:**
- Consumes: `VulnerabilityFinding.cvss_score: Optional[CVSSScore]` (`backend/models/report.py:56`; `CVSSScore` in `backend/models/base.py` = `{version, base_score, temporal_score, environmental_score, vector_string, attack_vector, ...}`).
- Produces: each detail finding payload gains `"cvss_score": {…CVSSScore fields…} | null`. Existing keys (incl. `triage_label`) unchanged. Spec §4 requires "CVSS vector" in the finding-route header — frontend Task 8 renders `cvss_score.base_score` + `cvss_score.vector_string`. The label endpoint itself is untouched (already exists at `backend/routes/finding_labels.py`, covered by `TestFindingLabelEndpoint`).

- [ ] **Step 1: Write the failing test** — in `backend/tests/test_finding_labels.py`:

Extend the import (line 7):

```python
from models.base import ScannerType, ScanStatus, SeverityLevel, CVSSScore
```

Replace class `TestReportDetailExposesLabel` with:

```python
class TestReportDetailExposesLabel:
    async def test_report_detail_includes_label(self):
        client = _setup_client()
        report = _make_report(
            finding=_make_finding(
                triage_label="accepted",
                cvss_score=CVSSScore(
                    base_score=9.8,
                    vector_string="CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
                ),
            )
        )

        with patch.object(
            ScanReport, "get", AsyncMock(return_value=report)
        ), patch(
            "routes.reports.detail.get_user_project_ids", AsyncMock(return_value=[])
        ):
            resp = client.get(f"/api/reports/{SCAN_ID}")

        assert resp.status_code == 200
        findings = resp.json()["scan_results"][0]["findings"]
        assert findings[0]["id"] == "f-1"
        assert "triage_label" in findings[0]
        assert findings[0]["triage_label"] == "accepted"
        assert findings[0]["cvss_score"]["base_score"] == 9.8
        assert findings[0]["cvss_score"]["vector_string"].startswith("CVSS:3.1")

    async def test_report_detail_cvss_null_when_absent(self):
        client = _setup_client()
        report = _make_report(finding=_make_finding())

        with patch.object(
            ScanReport, "get", AsyncMock(return_value=report)
        ), patch(
            "routes.reports.detail.get_user_project_ids", AsyncMock(return_value=[])
        ):
            resp = client.get(f"/api/reports/{SCAN_ID}")

        assert resp.status_code == 200
        findings = resp.json()["scan_results"][0]["findings"]
        assert findings[0]["cvss_score"] is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run (workdir `E:\Projects\ONYX\backend`): `& ".venv\Scripts\python.exe" -m pytest tests/test_finding_labels.py -q`
Expected: FAIL — `KeyError: 'cvss_score'` (new assertions reference a key the payload does not emit yet).

- [ ] **Step 3: Implement** — in `backend/routes/reports/detail.py`, inside `finding_data` (line 136), add one line after `"triage_label"`:

```python
                            "triage_label": getattr(finding, "triage_label", None),
                            "cvss_score": finding.cvss_score.model_dump() if getattr(finding, "cvss_score", None) else None,
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `& ".venv\Scripts\python.exe" -m pytest tests/test_finding_labels.py -q`
Expected: PASS (all — label endpoint tests untouched).

- [ ] **Step 5: Run the full backend suite for regressions**

Run: `& ".venv\Scripts\python.exe" -m pytest tests/ -q`
Expected: **714 passed** (713 baseline + 1 new test).

- [ ] **Step 6: Commit**

```powershell
git add backend/routes/reports/detail.py backend/tests/test_finding_labels.py
git commit -m "feat: expose cvss_score in report detail payload"
```

---

