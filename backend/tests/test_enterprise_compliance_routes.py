from datetime import datetime, timedelta, timezone

import pytest


class FakeCursor:
    def __init__(self, docs):
        self._docs = docs

    @staticmethod
    def _sort_key(doc):
        value = doc.get("assessed_at") or doc.get("created_at")
        if isinstance(value, str):
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return value or datetime.min.replace(tzinfo=timezone.utc)

    def sort(self, key, direction):
        return FakeCursor(
            sorted(self._docs, key=self._sort_key, reverse=direction < 0)
        )

    def limit(self, count):
        return FakeCursor(self._docs[:count])

    async def to_list(self, length=None):
        if length is None:
            return list(self._docs)
        return list(self._docs[:length])


class FakeCollection:
    def __init__(self, docs):
        self.docs = docs

    def find(self, query):
        return FakeCursor(
            [doc for doc in self.docs if self._matches(doc, query)]
        )

    @staticmethod
    def _matches(doc, query):
        if "$or" in query:
            return any(FakeCollection._matches(doc, part) for part in query["$or"])
        for key, value in query.items():
            if key == "frameworks":
                if value not in (doc.get(key) or []):
                    return False
            elif doc.get(key) != value:
                return False
        return True

    async def find_one(self, query):
        return next(
            (doc for doc in self.docs if self._matches(doc, query)),
            None,
        )


class FakeDatabase(dict):
    def __init__(self, assessments):
        super().__init__(
            {"compliance_assessments": FakeCollection(assessments)}
        )


def _assessment(framework, score, assessed_at, status="completed"):
    return {
        "frameworks": [framework],
        "framework_results": [
            {
                "framework": framework,
                "score": score,
                "passed_controls": 9 if score >= 90 else 5,
                "failed_controls": 1 if score >= 90 else 5,
                "partial_controls": 0,
                "total_controls": 10,
                "status": status,
                "recommendations": [],
            }
        ],
        "assessed_at": assessed_at,
    }


@pytest.mark.asyncio
async def test_framework_summary_reads_framework_results():
    from routes.enterprise.compliance import get_compliance_framework_summary

    now = datetime.now(timezone.utc)
    db = FakeDatabase(
        [
            _assessment("soc2", 50, now - timedelta(days=10), "partial"),
            _assessment("soc2", 90, now, "compliant"),
            _assessment("hipaa", 70, now - timedelta(days=1)),
        ]
    )

    result = await get_compliance_framework_summary(db=db)

    summaries = {item["framework"]: item for item in result["frameworks"]}
    soc2 = summaries["soc2"]
    assert soc2["score"] == 90
    assert soc2["average_score"] == 70
    assert soc2["total_assessments"] == 2
    assert soc2["status"] == "compliant"
    assert soc2["controls_passed"] == 9
    assert soc2["controls_failed"] == 1
    assert soc2["controls_total"] == 10
    assert soc2["last_assessed"] == now.isoformat()

    iso = summaries["iso_27001"]
    assert iso["status"] == "not_assessed"
    assert iso["score"] == 0
    assert iso["average_score"] == 0
    assert iso["total_assessments"] == 0
    assert iso["last_assessed"] is None


def _single_framework_assessment(framework, score, assessed_at, status="partially_compliant"):
    """Shape written by the compliance service's single-framework assessment."""
    return {
        "assessment_id": f"compliance_{framework}_1",
        "framework": framework,
        "framework_name": framework.upper(),
        "assessed_at": assessed_at,
        "overall_status": status,
        "compliance_score": score,
        "controls_assessed": 10,
        "controls_compliant": 7,
        "controls_non_compliant": 2,
        "controls_partial": 1,
    }


@pytest.mark.asyncio
async def test_framework_summary_reads_single_framework_assessments():
    from routes.enterprise.compliance import get_compliance_framework_summary

    now = datetime.now(timezone.utc)
    db = FakeDatabase(
        [
            _assessment("soc2", 50, now - timedelta(days=10), "partial"),
            _single_framework_assessment(
                "soc2", 95, now - timedelta(days=1), "compliant"
            ),
            _single_framework_assessment(
                "hipaa", 80, now - timedelta(days=2), "partially_compliant"
            ),
        ]
    )

    result = await get_compliance_framework_summary(db=db)

    summaries = {item["framework"]: item for item in result["frameworks"]}
    soc2 = summaries["soc2"]
    assert soc2["score"] == 95
    assert soc2["average_score"] == 72.5
    assert soc2["total_assessments"] == 2
    assert soc2["status"] == "compliant"
    assert soc2["controls_passed"] == 7
    assert soc2["controls_failed"] == 2
    assert soc2["controls_total"] == 10

    hipaa = summaries["hipaa"]
    assert hipaa["score"] == 80
    assert hipaa["total_assessments"] == 1
    assert hipaa["status"] == "partially_compliant"


@pytest.mark.asyncio
async def test_export_compliance_assessment_returns_stored_document():
    from fastapi import HTTPException

    from routes.enterprise.compliance import export_compliance_assessment

    now = datetime.now(timezone.utc)
    doc = _assessment("soc2", 90, now)
    doc["id"] = "assessment-1"

    result = await export_compliance_assessment(
        "assessment-1", format="json", db=FakeDatabase([doc])
    )

    assert result["success"] is True
    assert result["assessment"]["id"] == "assessment-1"
    assert result["assessment"]["framework_results"][0]["score"] == 90
    assert result["assessment"]["assessed_at"] == now.isoformat()

    with pytest.raises(HTTPException) as excinfo:
        await export_compliance_assessment(
            "missing", format="json", db=FakeDatabase([])
        )
    assert excinfo.value.status_code == 404
