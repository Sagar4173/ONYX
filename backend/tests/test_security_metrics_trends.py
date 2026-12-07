import sqlite3
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from services.security.security_metrics import SecurityMetricsEngine


@pytest.mark.asyncio
async def test_risk_trend_analysis_uses_stored_vulnerability_history(tmp_path):
    vuln_db = tmp_path / "vulnerabilities.db"
    today = datetime.now(timezone.utc).date()

    with sqlite3.connect(vuln_db) as conn:
        conn.execute(
            """
            CREATE TABLE vulnerabilities (
                severity TEXT,
                discovered_date TEXT,
                resolved_date TEXT,
                created_at TEXT
            )
            """
        )
        conn.executemany(
            "INSERT INTO vulnerabilities VALUES (?, ?, ?, ?)",
            [
                ("critical", f"{today - timedelta(days=1)}T10:00:00+00:00", None, None),
                (
                    "high",
                    f"{today - timedelta(days=3)}T10:00:00+00:00",
                    f"{today - timedelta(days=1)}T12:00:00+00:00",
                    None,
                ),
                ("medium", f"{today}T09:00:00+00:00", None, None),
            ],
        )

    engine = SecurityMetricsEngine(data_dir=str(tmp_path / "metrics"))
    engine.set_components(SimpleNamespace(vuln_db_path=vuln_db), None)

    trend = await engine.generate_risk_trend_analysis(days=4)

    assert [int(value) for value in trend.new_vulnerabilities_trend.values] == [1, 0, 1, 1]
    assert [int(value) for value in trend.resolved_vulnerabilities_trend.values] == [0, 0, 1, 0]
    assert [int(value) for value in trend.critical_trend.values] == [0, 0, 1, 1]
    assert [int(value) for value in trend.high_trend.values] == [1, 1, 0, 0]
    assert [int(value) for value in trend.medium_trend.values] == [0, 0, 0, 1]
