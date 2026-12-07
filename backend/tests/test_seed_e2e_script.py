"""Safety guard tests for the E2E database seed script."""

import os
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "seed_e2e.py"


def run_seed(extra_env):
    env = {
        **os.environ,
        "MONGODB_URI": "mongodb://localhost:27017",
        "ENVIRONMENT": "test",
    }
    env.update(extra_env)
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )


def test_refuses_database_without_e2e_suffix():
    result = run_seed({"DATABASE_NAME": "onyx"})

    assert result.returncode == 1
    assert "must end with '_e2e'" in result.stderr


def test_refuses_production_environment():
    result = run_seed({"DATABASE_NAME": "onyx_e2e", "ENVIRONMENT": "production"})

    assert result.returncode == 1
    assert "ENVIRONMENT=production" in result.stderr
