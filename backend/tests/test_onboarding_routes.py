"""Tests for guided onboarding status, persistence, and actions."""
from tests.secret_fixtures import synthetic
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from config import settings
from routes.onboarding import (
    build_onboarding_status,
    complete_onboarding_step,
    dismiss_onboarding,
    get_onboarding_status,
    restart_onboarding,
)
from routes.users.profile import update_current_user_settings
from utils.onboarding_state import (
    new_onboarding_state,
    read_onboarding_state,
    write_onboarding_state,
)


class _FakeCollection:
    def __init__(self, *, counts=None, find_one_results=None):
        self._counts = list(counts or [])
        self._find_one_results = list(find_one_results or [])
        self.count_filters = []
        self.find_one_calls = []

    async def count_documents(self, query):
        self.count_filters.append(query)
        return self._counts.pop(0)

    async def find_one(self, query, **kwargs):
        self.find_one_calls.append((query, kwargs))
        if not self._find_one_results:
            return None
        return self._find_one_results.pop(0)


@contextmanager
def _collections(
    *,
    projects=None,
    reports=None,
    schedules=None,
    accessible_project_ids=None,
):
    projects = projects or _FakeCollection(counts=[0, 0])
    reports = reports or _FakeCollection(counts=[0])
    schedules = schedules or _FakeCollection(counts=[0])
    with (
        patch(
            "routes.onboarding.get_user_project_ids",
            AsyncMock(return_value=accessible_project_ids or []),
        ),
        patch(
            "routes.onboarding.Project.get_motor_collection",
            return_value=projects,
        ),
        patch(
            "routes.onboarding.ScanReport.get_motor_collection",
            return_value=reports,
        ),
        patch(
            "routes.onboarding.ScanSchedule.get_motor_collection",
            return_value=schedules,
        ),
    ):
        yield projects, reports, schedules


def _user(*, verified=True, settings_data=None):
    user = SimpleNamespace(
        id="user-1",
        is_email_verified=verified,
        settings=settings_data if settings_data is not None else {},
        updated_at=None,
        save=AsyncMock(),
    )
    return user


def _record(**overrides):
    state = new_onboarding_state()
    state.update(overrides)
    return state


def _settings_with_record(**overrides):
    return {"onboarding": _record(**overrides), "security": {"theme": "dark"}}


def _project_doc():
    return {
        "_id": "p1",
        "name": "Alpha",
        "repository": {
            "url": synthetic("https://", "user:", "secret", "@github.com/acme/alpha.git"),
            "branch": "main",
        },
        "scan_config": {
            "enabled_scanners": ["bandit", "detect-secrets"],
            "dast_target_url": synthetic("https://", "user:", "pass", "@dast.example.com/app?token=", "secret"),
        },
        "stats": {"total_scans": 0},
    }


def _report_doc(status="completed", report_id="r1", project_id="p1"):
    return {
        "_id": report_id,
        "scan_id": f"scan-{report_id}",
        "status": status,
        "project_id": project_id,
        "project_name": "Alpha",
        "total_findings": 2,
        "findings_by_severity": {"high": 2},
        "created_at": "2026-12-25T10:00:00+00:00",
        "metadata": {"scan_state": {"phase": "completed", "progress": 100}},
    }


class TestOnboardingStatus:
    @pytest.mark.asyncio
    async def test_fresh_user_sees_guide_and_verify_step(self):
        user = _user()
        with _collections():
            status = await build_onboarding_status(user)

        assert status["eligible"] is True
        assert status["show_checklist"] is True
        assert status["should_show_welcome"] is True
        assert status["completed"] is False
        assert status["next_step"] == "create_project"
        assert status["completion"] == {"completed": 1, "total": 4, "percent": 25}
        verify = status["steps"][0]
        assert verify["key"] == "verify_email"
        assert verify["complete"] is True
        create = status["steps"][1]
        assert create["action_url"] == "/projects/new"
        assert create["action_label"] == "Create project"
        assert status["started_at"] is None

    @pytest.mark.asyncio
    async def test_unverified_user_is_prompted_to_verify_first(self):
        user = _user(verified=False)
        with (
            patch.object(settings, "require_email_verification", True),
            _collections(),
        ):
            status = await build_onboarding_status(user)

        assert status["next_step"] == "verify_email"
        assert status["steps"][0]["complete"] is False
        assert "verification banner" in status["steps"][0]["description"]

    @pytest.mark.asyncio
    async def test_verification_step_auto_completes_when_verification_disabled(self):
        user = _user(verified=False)
        with (
            patch.object(settings, "require_email_verification", False),
            _collections(),
        ):
            status = await build_onboarding_status(user)

        assert status["steps"][0]["complete"] is True
        assert status["next_step"] == "create_project"

    @pytest.mark.asyncio
    async def test_legacy_populated_account_is_not_interrupted(self):
        projects = _FakeCollection(counts=[1, 0], find_one_results=[_project_doc()])
        report = _report_doc()
        reports = _FakeCollection(
            counts=[1], find_one_results=[report, report]
        )
        user = _user()
        with _collections(
            projects=projects,
            reports=reports,
            accessible_project_ids=["p1"],
        ):
            status = await build_onboarding_status(user)

        assert status["eligible"] is False
        assert status["completed"] is True
        assert status["show_checklist"] is False
        assert status["completion"]["percent"] == 100
        assert status["started_at"] is None
        assert status["primary_project"]["id"] == "p1"
        assert "secret" not in status["primary_project"]["repository_url"]
        assert (
            status["primary_project"]["dast_target_url"]
            == "https://dast.example.com/app?token=[REDACTED]"
        )
        assert "scan_state" not in status["latest_report"]

    @pytest.mark.asyncio
    async def test_new_account_with_project_record_stays_eligible(self):
        projects = _FakeCollection(counts=[1, 0], find_one_results=[_project_doc()])
        reports = _FakeCollection(counts=[0])
        user = _user(settings_data=_settings_with_record())
        with _collections(
            projects=projects,
            reports=reports,
            accessible_project_ids=["p1"],
        ):
            status = await build_onboarding_status(user)

        assert status["eligible"] is True
        assert status["show_checklist"] is True
        assert status["next_step"] == "run_first_scan"
        create, run = status["steps"][1], status["steps"][2]
        assert create["complete"] is True
        assert create["action_url"] == "/project/p1"
        assert run["complete"] is False
        assert run["action_url"] == "/project/p1"
        assert run["action_label"] == "Start first scan"

    @pytest.mark.asyncio
    async def test_running_scan_marks_run_step_in_progress(self):
        projects = _FakeCollection(counts=[1, 0], find_one_results=[_project_doc()])
        latest = _report_doc(status="running")
        reports = _FakeCollection(counts=[1], find_one_results=[latest, None])
        user = _user(settings_data=_settings_with_record())
        with _collections(
            projects=projects,
            reports=reports,
            accessible_project_ids=["p1"],
        ):
            status = await build_onboarding_status(user)

        run = status["steps"][2]
        assert run["complete"] is False
        assert run["status"] == "in_progress"
        assert run["action_label"] == "Watch live scan"
        assert status["next_step"] == "run_first_scan"
        assert status["latest_report"]["status"] == "running"

    @pytest.mark.asyncio
    async def test_failed_first_scan_keeps_run_step_incomplete(self):
        projects = _FakeCollection(counts=[1, 0], find_one_results=[_project_doc()])
        failed = _report_doc(status="failed")
        reports = _FakeCollection(counts=[1], find_one_results=[failed, None])
        user = _user(settings_data=_settings_with_record())
        with _collections(
            projects=projects,
            reports=reports,
            accessible_project_ids=["p1"],
        ):
            status = await build_onboarding_status(user)

        run = status["steps"][2]
        assert run["complete"] is False
        assert run["status"] == "attention"
        assert run["action_label"] == "Open project to retry"
        review = status["steps"][3]
        assert review["action_url"] is None
        assert status["next_step"] == "run_first_scan"

    @pytest.mark.asyncio
    async def test_completed_scan_points_next_step_at_report_review(self):
        projects = _FakeCollection(counts=[1, 0], find_one_results=[_project_doc()])
        completed = _report_doc(status="completed")
        reports = _FakeCollection(
            counts=[1], find_one_results=[completed, completed]
        )
        user = _user(settings_data=_settings_with_record())
        with _collections(
            projects=projects,
            reports=reports,
            accessible_project_ids=["p1"],
        ):
            status = await build_onboarding_status(user)

        run, review = status["steps"][2], status["steps"][3]
        assert run["complete"] is True
        assert run["status"] == "complete"
        assert review["complete"] is False
        assert review["action_url"] == "/report/r1"
        assert review["action_label"] == "Review findings"
        assert status["next_step"] == "review_findings"
        assert status["latest_completed_report"]["id"] == "r1"

    @pytest.mark.asyncio
    async def test_optional_automation_step_is_derived_not_required(self):
        projects = _FakeCollection(counts=[1, 1], find_one_results=[_project_doc()])
        completed = _report_doc()
        reports = _FakeCollection(
            counts=[1], find_one_results=[completed, completed]
        )
        user = _user(settings_data=_settings_with_record())
        with _collections(
            projects=projects,
            reports=reports,
            accessible_project_ids=["p1"],
        ):
            status = await build_onboarding_status(user)

        automation = status["optional_steps"][0]
        assert automation["key"] == "automation"
        assert automation["complete"] is True
        assert automation["action_url"] == "/project/p1?tab=settings"
        assert status["counts"]["auto_scan_projects"] == 1
        # Required steps remain independent of the optional automation step.
        assert status["next_step"] == "review_findings"


class TestOnboardingActions:
    @pytest.mark.asyncio
    async def test_get_status_persists_record_for_blank_legacy_account(self):
        user = _user()
        with _collections(
            projects=_FakeCollection(counts=[0, 0, 0, 0]),
            reports=_FakeCollection(counts=[0, 0]),
            schedules=_FakeCollection(counts=[0, 0]),
        ):
            status = await get_onboarding_status(user)

        assert status["show_checklist"] is True
        assert status["started_at"] is not None
        assert user.settings["onboarding"]["version"] == 1
        user.save.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_review_step_completion_persists_and_completes_onboarding(self):
        projects = _FakeCollection(counts=[1, 0], find_one_results=[_project_doc()])
        completed = _report_doc()
        reports = _FakeCollection(
            counts=[1], find_one_results=[completed, completed]
        )
        user = _user(settings_data=_settings_with_record())
        with _collections(
            projects=projects,
            reports=reports,
            accessible_project_ids=["p1"],
        ):
            status = await complete_onboarding_step("review_findings", user)

        assert status["completed"] is True
        assert status["show_checklist"] is False
        assert status["next_step"] is None
        assert status["completion"] == {"completed": 4, "total": 4, "percent": 100}
        assert status["completed_at"] is not None
        stored = user.settings["onboarding"]
        assert stored["completed"] is True
        assert stored["completed_steps"] == ["review_findings"]
        assert stored["completed_at"] is not None
        assert user.settings["security"] == {"theme": "dark"}
        assert user.save.await_count == 2

    @pytest.mark.asyncio
    async def test_completing_review_step_early_does_not_fake_completion(self):
        projects = _FakeCollection(counts=[1, 0], find_one_results=[_project_doc()])
        user = _user(settings_data=_settings_with_record())
        with _collections(
            projects=projects,
            reports=_FakeCollection(counts=[0]),
            accessible_project_ids=["p1"],
        ):
            status = await complete_onboarding_step("review_findings", user)

        assert status["completed"] is False
        assert status["steps"][3]["complete"] is True
        assert status["next_step"] == "run_first_scan"
        assert user.settings["onboarding"]["completed"] is False

    @pytest.mark.asyncio
    async def test_unknown_step_returns_404_without_saving(self):
        user = _user(settings_data=_settings_with_record())
        with pytest.raises(HTTPException) as exc_info:
            await complete_onboarding_step("automation", user)

        assert exc_info.value.status_code == 404
        user.save.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_dismiss_and_restart_round_trip(self):
        user = _user(settings_data=_settings_with_record())
        with _collections():
            dismissed = await dismiss_onboarding(user)

        assert dismissed["dismissed"] is True
        assert dismissed["show_checklist"] is False
        assert dismissed["next_step"] is None
        assert dismissed["dismissed_at"] is not None

        with _collections():
            restarted = await restart_onboarding(user)

        assert restarted["dismissed"] is False
        assert restarted["show_checklist"] is True
        assert restarted["completed"] is False
        assert user.settings["onboarding"]["dismissed"] is False
        assert user.settings["onboarding"]["completed_steps"] == []

    def test_state_sanitizes_malformed_and_unknown_steps(self):
        user = SimpleNamespace(
            settings={
                "security": {"theme": "dark"},
                "onboarding": {
                    "completed": "yes",
                    "dismissed": True,
                    "completed_steps": [
                        "review_findings",
                        "review_findings",
                        "automation",
                        123,
                    ],
                },
            }
        )

        state, has_record = read_onboarding_state(user)

        assert has_record is True
        assert state["completed"] is False
        assert state["dismissed"] is True
        assert state["completed_steps"] == ["review_findings"]

        write_onboarding_state(user, {"completed_steps": ["automation"]})
        assert user.settings["security"] == {"theme": "dark"}
        assert user.settings["onboarding"]["completed_steps"] == []

    @pytest.mark.asyncio
    async def test_saving_preferences_preserves_onboarding_progress(self):
        onboarding = _record(completed=True, completed_steps=["review_findings"])
        user = SimpleNamespace(
            settings={"onboarding": onboarding, "security": {"old": True}},
            save=AsyncMock(),
        )

        result = await update_current_user_settings(
            {"security": {"session_timeout": 15}}, user
        )

        assert result["status"] == "saved"
        assert user.settings["onboarding"] == onboarding
        assert user.settings["security"] == {"session_timeout": 15}
        user.save.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_saving_preferences_cannot_inject_onboarding_state(self):
        user = SimpleNamespace(settings={}, save=AsyncMock())

        await update_current_user_settings(
            {"onboarding": {"completed": True}, "security": {"session_timeout": 15}},
            user,
        )

        assert "onboarding" not in user.settings
        assert user.settings["security"] == {"session_timeout": 15}

    def test_onboarding_routes_are_mounted(self):
        from app import app

        paths = app.openapi()["paths"]
        assert "/api/onboarding/status" in paths
        assert "/api/onboarding/dismiss" in paths
        assert "/api/onboarding/restart" in paths
