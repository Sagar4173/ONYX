"""Route-level checks that upstream exception text stays out of responses."""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.mark.asyncio
async def test_full_security_analysis_hides_upstream_errors():
    from routes.security import combined

    fake_collection = MagicMock()
    fake_collection.find_one = AsyncMock(return_value={"report_id": "scan-1"})

    with (
        patch.object(combined, "scan_reports_collection", fake_collection),
        patch.object(combined, "ScanReport", return_value=MagicMock()),
        patch.object(
            combined.baseline_service,
            "compare_with_baseline",
            AsyncMock(side_effect=RuntimeError("mongodb://user:secret@host")),
        ),
        patch.object(
            combined.policy_service,
            "evaluate_all_policies",
            AsyncMock(side_effect=RuntimeError("secret policy failure")),
        ),
        patch.object(
            combined.baseline_service,
            "create_baseline",
            AsyncMock(side_effect=RuntimeError("secret baseline failure")),
        ),
    ):
        result = await combined.full_security_analysis(
            scan_report_id="scan-1",
            repository_url="https://github.com/onyx-e2e/demo-app",
            current_user=MagicMock(),
            create_baseline=True,
        )

    assert result["drift_analysis"] == {"error": "Drift analysis failed"}
    assert result["policy_evaluation"] == {"error": "Policy evaluation failed"}
    assert result["new_baseline"] == {"error": "Baseline creation failed"}
    assert "secret" not in str(result)


@pytest.mark.asyncio
async def test_email_configuration_test_hides_exception_text():
    from models.user import UserRole
    from routes.auth import email_verification

    admin = MagicMock(role=UserRole.ADMIN, email="admin@example.com")
    with patch(
        "services.notifications.service.email_service.test_connection",
        new_callable=AsyncMock,
        side_effect=RuntimeError("smtp://user:super-secret@mail.example.com"),
    ):
        result = await email_verification.test_email_configuration(
            current_user=admin
        )

    assert result["success"] is False
    assert result["message"] == "Email test failed"
    assert "super-secret" not in str(result)
