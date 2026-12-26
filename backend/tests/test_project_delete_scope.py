from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import services.infrastructure.project_service as project_service_module
from services.infrastructure.project_service import ProjectService


class _QueryField:
    def __init__(self, name):
        self.name = name

    def __eq__(self, other):
        return ("eq", self.name, other)


class _FakeQuery:
    def __init__(self, store, filt):
        self.store = store
        self.filt = filt

    def _matches(self, item):
        op, field, value = self.filt
        if op == "eq":
            return getattr(item, field) == value
        if op == "in":
            return getattr(item, field) in value
        raise AssertionError(f"unexpected filter {self.filt!r}")

    async def to_list(self):
        return [item for item in self.store if self._matches(item)]

    async def delete(self):
        matched = [item for item in self.store if self._matches(item)]
        self.store[:] = [item for item in self.store if not self._matches(item)]
        return SimpleNamespace(deleted_count=len(matched))


def _fake_model(store, query_field):
    class _FakeModel:
        @classmethod
        def find(cls, filt):
            return _FakeQuery(store, filt)

    setattr(_FakeModel, query_field, _QueryField(query_field))
    return _FakeModel


@pytest.mark.asyncio
async def test_delete_project_scopes_reports_and_events_to_project_id(monkeypatch):
    repository_url = "https://github.com/acme/shared"
    reports = [
        SimpleNamespace(
            project_id="project-1",
            scan_id="scan-1",
            project_name="Shared",
            git_metadata=SimpleNamespace(repository_url=repository_url),
        ),
        SimpleNamespace(
            project_id="project-2",
            scan_id="scan-2",
            project_name="Shared",
            git_metadata=SimpleNamespace(repository_url=repository_url),
        ),
    ]
    events = [
        SimpleNamespace(scan_report_id="scan-1"),
        SimpleNamespace(scan_report_id="scan-2"),
    ]

    monkeypatch.setattr(
        project_service_module, "ScanReport", _fake_model(reports, "project_id")
    )
    monkeypatch.setattr(
        project_service_module, "WebhookEvent", _fake_model(events, "scan_report_id")
    )
    monkeypatch.setattr(
        project_service_module,
        "In",
        lambda field, values: ("in", field.name, list(values)),
    )

    project = SimpleNamespace(
        id="project-1",
        name="Shared",
        owner_id="owner-1",
        repository=SimpleNamespace(url=repository_url),
        delete=AsyncMock(),
    )
    service = ProjectService()
    monkeypatch.setattr(
        service, "get_project_by_id", AsyncMock(return_value=project)
    )

    assert await service.delete_project("project-1", "owner-1") is True
    project.delete.assert_awaited_once()
    assert [report.scan_id for report in reports] == ["scan-2"]
    assert [event.scan_report_id for event in events] == ["scan-2"]
