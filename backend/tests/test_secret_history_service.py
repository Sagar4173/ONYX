"""Project isolation, legacy claiming, and response joins for secret history."""
from tests.secret_fixtures import synthetic

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from models.base import ScannerType
from models.secret_history import SecretResponseStatus
from services.scanning.secrets import secret_history_service as module
from services.scanning.secrets.secret_history_service import SecretHistoryService


def _finding(**overrides):
    data = {
        "id": "finding-1",
        "file_path": "config.py",
        "rule_id": "SECRET_AWS",
        "line_start": 3,
        "severity": SimpleNamespace(value="high"),
        "metadata": {
            "hashed_secret": synthetic("hash-", "1"),
            "secret_type": synthetic("AWS", " Access Key"),
        },
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def _report(findings, project_id="project-1"):
    return SimpleNamespace(
        project_id=project_id,
        project_name="repo",
        scan_id="scan-1",
        user_id="user-1",
        scan_results=[
            SimpleNamespace(scanner=ScannerType.DETECT_SECRETS, findings=findings)
        ],
    )


@pytest.fixture
def service():
    return SecretHistoryService()


async def test_update_from_scan_preserves_identity_and_project(service):
    service._upsert_secret = AsyncMock()
    service._resolve_unseen_secrets = AsyncMock()
    service._record_trend_point = AsyncMock()

    await service.update_from_scan(_report([_finding()]))

    secret, project_id, project_name, user_id = service._upsert_secret.await_args.args
    assert secret["secret_hash"] == synthetic("hash-", "1")
    assert secret["secret_type"] == synthetic("AWS", " Access Key")
    assert secret["rule_id"] == "SECRET_AWS"
    assert secret["line_number"] == 3
    assert secret["scanner"] == "detect_secrets"
    assert secret["scan_id"] == "scan-1"
    assert project_id == "project-1"
    assert project_name == "repo"
    assert user_id == "user-1"
    service._resolve_unseen_secrets.assert_awaited_once()
    service._record_trend_point.assert_awaited_once_with("project-1", "repo")


async def test_update_from_scan_falls_back_to_rule_identity_without_hash(service):
    service._upsert_secret = AsyncMock()
    service._resolve_unseen_secrets = AsyncMock()
    service._record_trend_point = AsyncMock()

    await service.update_from_scan(
        _report([_finding(metadata={}, rule_id="SECRET_GENERIC")])
    )

    secret = service._upsert_secret.await_args.args[0]
    assert secret["secret_hash"] == synthetic("finding-", "1")
    assert secret["secret_type"] == synthetic("SECRET_", "GENERIC")


async def test_update_from_scan_ignores_non_secret_scanners(service):
    service._upsert_secret = AsyncMock()
    service._resolve_unseen_secrets = AsyncMock()
    service._record_trend_point = AsyncMock()
    report = _report([_finding()])
    report.scan_results[0].scanner = ScannerType.SEMGREP

    await service.update_from_scan(report)

    service._upsert_secret.assert_not_awaited()
    service._resolve_unseen_secrets.assert_awaited_once_with("project-1", "scan-1")


async def test_update_from_scan_skips_report_without_secrets_stage(service):
    service._upsert_secret = AsyncMock()
    service._resolve_unseen_secrets = AsyncMock()
    service._record_trend_point = AsyncMock()
    report = _report([_finding()])
    report.metadata = {"scan_types": ["sast", "dependency"]}

    await service.update_from_scan(report)

    service._upsert_secret.assert_not_awaited()
    service._resolve_unseen_secrets.assert_not_awaited()
    service._record_trend_point.assert_not_awaited()


async def test_update_from_scan_skips_failed_secrets_stage(service):
    service._upsert_secret = AsyncMock()
    service._resolve_unseen_secrets = AsyncMock()
    service._record_trend_point = AsyncMock()
    report = _report([])
    report.metadata = {
        "scan_types": ["secrets"],
        "failed_stages": ["secrets"],
    }

    await service.update_from_scan(report)

    service._upsert_secret.assert_not_awaited()
    service._resolve_unseen_secrets.assert_not_awaited()
    service._record_trend_point.assert_not_awaited()


async def test_update_from_scan_records_trend_when_no_secrets_found(service):
    service._upsert_secret = AsyncMock()
    service._resolve_unseen_secrets = AsyncMock()
    service._record_trend_point = AsyncMock()
    report = _report([])

    await service.update_from_scan(report)

    service._upsert_secret.assert_not_awaited()
    service._resolve_unseen_secrets.assert_awaited_once_with("project-1", "scan-1")
    service._record_trend_point.assert_awaited_once_with("project-1", "repo")


def _candidate(**overrides):
    data = {
        "id": "record-1",
        "project_id": None,
        "user_id": None,
        "scan_ids": ["scan-1"],
        "save": AsyncMock(),
    }
    data.update(overrides)
    return SimpleNamespace(**data)


class _CandidateQuery:
    def __init__(self, candidates):
        self.candidates = candidates

    def limit(self, _limit):
        return self

    async def to_list(self):
        return self.candidates


class _SortField:
    def __neg__(self):
        return self


def _patch_model(monkeypatch, name, find):
    fake = type(
        "FakeModel",
        (),
        {
            "project_id": "project_id",
            "scan_ids": "scan_ids",
            "status": "status",
            "id": "id",
            "last_seen_at": _SortField(),
            "date": _SortField(),
            "find": staticmethod(find),
        },
    )
    monkeypatch.setattr(module, name, fake)


async def test_legacy_record_matches_project_requires_unambiguous_scans(service):
    record = SimpleNamespace(scan_ids=["scan-1"])
    service._scan_report_map = AsyncMock(
        return_value={"scan-1": {"project_id": "project-2"}}
    )
    assert await service._legacy_record_matches_project(record, "project-1") is False

    service._scan_report_map = AsyncMock(
        return_value={"scan-1": {"project_id": "project-1"}}
    )
    assert await service._legacy_record_matches_project(record, "project-1") is True

    empty = SimpleNamespace(scan_ids=[])
    assert await service._legacy_record_matches_project(empty, "project-1") is False


async def test_claim_legacy_record_when_unambiguous(service, monkeypatch):
    candidate = _candidate()
    _patch_model(
        monkeypatch, "SecretRecord", lambda *args: _CandidateQuery([candidate])
    )
    service._project_scan_ids = AsyncMock(return_value={"scan-1"})
    service._scan_report_map = AsyncMock(
        return_value={"scan-1": {"project_id": "project-1", "user_id": "user-1"}}
    )
    project = SimpleNamespace(id="project-1", owner_id="owner-1")

    claimed = await service.claim_legacy_records(project)

    assert claimed == 1
    assert candidate.project_id == "project-1"
    assert candidate.user_id == "user-1"
    candidate.save.assert_awaited_once()


async def test_claim_legacy_record_skips_cross_project_ambiguity(service, monkeypatch):
    candidate = _candidate(scan_ids=["scan-1", "scan-2"])
    _patch_model(
        monkeypatch, "SecretRecord", lambda *args: _CandidateQuery([candidate])
    )
    service._project_scan_ids = AsyncMock(return_value={"scan-1"})
    service._scan_report_map = AsyncMock(
        return_value={
            "scan-1": {"project_id": "project-1", "user_id": "user-1"},
            "scan-2": {"project_id": "project-2", "user_id": "user-2"},
        }
    )
    project = SimpleNamespace(id="project-1", owner_id="owner-1")

    claimed = await service.claim_legacy_records(project)

    assert claimed == 0
    assert candidate.project_id is None
    candidate.save.assert_not_awaited()


async def test_claim_legacy_record_skips_missing_reports(service, monkeypatch):
    candidate = _candidate(scan_ids=["scan-gone"])
    _patch_model(
        monkeypatch, "SecretRecord", lambda *args: _CandidateQuery([candidate])
    )
    service._project_scan_ids = AsyncMock(return_value={"scan-1"})
    service._scan_report_map = AsyncMock(return_value={})
    project = SimpleNamespace(id="project-1", owner_id="owner-1")

    claimed = await service.claim_legacy_records(project)

    assert claimed == 0
    candidate.save.assert_not_awaited()


async def test_resolve_record_project_rejects_ambiguity(service, monkeypatch):
    record = SimpleNamespace(
        project_id=None,
        scan_ids=["scan-1", "scan-2"],
        save=AsyncMock(),
    )
    service._scan_report_map = AsyncMock(
        return_value={
            "scan-1": {"project_id": "project-1"},
            "scan-2": {"project_id": "project-2"},
        }
    )

    resolved = await service.resolve_record_project(record)

    assert resolved is None
    record.save.assert_not_awaited()


class _FakeQuery:
    def __init__(self, records):
        self.records = records

    def find(self, *args):
        return self

    async def count(self):
        return len(self.records)

    def sort(self, *args):
        return self

    def skip(self, _offset):
        return self

    def limit(self, _limit):
        return self

    async def to_list(self):
        return self.records


def _record(**overrides):
    data = {
        "id": synthetic("64b7f1a2", "c3d4e5f6", "a7b8c9d0"),
        "secret_hash": synthetic("abcdef01", "23456789", "abcdef"),
        "file_path": "config.py",
        "secret_type": synthetic("AWS", " Access Key"),
        "rule_id": "SECRET_AWS",
        "scanner": "detect_secrets",
        "line_number": 3,
        "severity": "high",
        "project_id": "project-1",
        "project_name": "repo",
        "first_seen_at": datetime.now(timezone.utc),
        "last_seen_at": datetime.now(timezone.utc),
        "resolved_at": None,
        "appearance_count": 2,
        "status": "active",
    }
    data.update(overrides)
    return SimpleNamespace(**data)




async def test_get_secret_history_joins_responses(service, monkeypatch):
    record = _record()
    _patch_model(
        monkeypatch, "SecretRecord", lambda *args: _FakeQuery([record])
    )
    service.claim_legacy_records = AsyncMock(return_value=0)
    service.response_service.get_for_records = AsyncMock(
        return_value={
            synthetic("64b7f1a2", "c3d4e5f6", "a7b8c9d0"): SimpleNamespace(
                status=SecretResponseStatus.CONFIRMED,
                owner="Platform team",
                updated_at=datetime.now(timezone.utc),
                revision=2,
            )
        }
    )
    project = SimpleNamespace(id="project-1")

    result = await service.get_secret_history(project)

    assert result["total"] == 1
    serialized = result["records"][0]
    assert serialized["response_status"] == "confirmed"
    assert serialized["response_owner"] == "Platform team"
    assert serialized["response_revision"] == 2
    assert serialized["secret_hash"].endswith("...")
    assert serialized["project_id"] == "project-1"


async def test_get_secret_history_defaults_missing_response_to_needs_review(
    service, monkeypatch
):
    record = _record()
    _patch_model(
        monkeypatch, "SecretRecord", lambda *args: _FakeQuery([record])
    )
    service.claim_legacy_records = AsyncMock(return_value=0)
    service.response_service.get_for_records = AsyncMock(return_value={})
    project = SimpleNamespace(id="project-1")

    result = await service.get_secret_history(project)

    assert result["records"][0]["response_status"] == "needs_review"
    assert result["records"][0]["response_owner"] is None


async def test_get_summary_counts_unanswered_as_needs_review(service, monkeypatch):
    counts = iter([5, 3, 1, 1])

    class CountQuery:
        async def count(self):
            return next(counts)

    _patch_model(monkeypatch, "SecretRecord", lambda *args: CountQuery())
    service.claim_legacy_records = AsyncMock(return_value=0)
    service.response_service.get_for_project = AsyncMock(
        return_value=[
            SimpleNamespace(
                secret_record_id=synthetic('a'), status=SecretResponseStatus.CONFIRMED
            ),
            SimpleNamespace(
                secret_record_id=synthetic('b'), status=SecretResponseStatus.ROTATED
            ),
        ]
    )
    project = SimpleNamespace(id="project-1")

    summary = await service.get_summary(project)

    assert summary["total"] == 5
    assert summary["active"] == 3
    assert summary["resolved"] == 1
    assert summary["dismissed"] == 1
    assert summary["responses"] == {
        "needs_review": 3,
        "confirmed": 1,
        "rotated": 1,
        "false_positive": 0,
        "accepted_risk": 0,
    }


async def test_get_trends_returns_project_points_in_order(service, monkeypatch):
    day_one = datetime(2026, 12, 14, tzinfo=timezone.utc)
    day_two = datetime(2026, 12, 15, tzinfo=timezone.utc)

    class FakeQuery:
        def sort(self, *args):
            return self

        def limit(self, _limit):
            return self

        async def to_list(self):
            return [
                SimpleNamespace(date=day_two, total_active=4),
                SimpleNamespace(date=day_one, total_active=2),
            ]

    _patch_model(monkeypatch, "SecretTrendPoint", lambda *args: FakeQuery())
    project = SimpleNamespace(id="project-1")

    trends = await service.get_trends(project)

    assert [point["date"] for point in trends] == [
        day_one.isoformat(),
        day_two.isoformat(),
    ]
    assert trends[0]["new_secrets"] == 0
    assert trends[1]["new_secrets"] == 2
    assert trends[0]["resolved_secrets"] == 0
