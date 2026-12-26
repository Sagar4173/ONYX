"""Standalone CLI import and startup contracts.

These checks run in fresh interpreters because the backend test conftest loads
server settings before normal test collection.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def test_bundled_scanner_is_found_alongside_frozen_cli(tmp_path, monkeypatch):
    from onyx_cli import tool_paths

    executable = tmp_path / "app" / "onyx.exe"
    executable.parent.mkdir()
    scanner = executable.parent / ("bandit.exe" if os.name == "nt" else "bandit")
    scanner.touch()
    scanner.chmod(0o700)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))

    assert tool_paths.bundled_tool_path("bandit") == str(scanner.resolve())


def _isolated_env() -> dict[str, str]:
    env = {
        key: value
        for key, value in os.environ.items()
        if key.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP"}
    }
    env["PYTHONPATH"] = str(BACKEND_ROOT)
    env.pop("MONGODB_URI", None)
    env.pop("SECRET_KEY", None)
    return env


def test_standalone_entrypoint_shows_help_without_server_secrets(tmp_path):
    """The installed-style command can show help before server config exists."""
    (tmp_path / "models.py").write_text("raise RuntimeError('shadowed models')\n")
    (tmp_path / "services.py").write_text("raise RuntimeError('shadowed services')\n")
    (tmp_path / "utils.py").write_text("raise RuntimeError('shadowed utils')\n")
    (tmp_path / "config.py").write_text("raise RuntimeError('shadowed config')\n")
    (tmp_path / ".env").write_text(
        "MONGODB_URI=target-env-must-not-be-loaded\n"
        "SECRET_KEY=target-env-must-not-be-loaded\n"
        "ONYX_TARGET_SENTINEL=must-not-load\n",
        encoding="utf-8",
    )

    completed = subprocess.run(
        [
            sys.executable,
            "-c",
            "import onyx_cli; raise SystemExit(onyx_cli.main([]))",
        ],
        cwd=tmp_path,
        env=_isolated_env(),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    assert "usage: onyx" in completed.stdout.lower()
    assert "scan" in completed.stdout
    assert "must-not-load" not in completed.stdout + completed.stderr


def test_scanner_core_imports_without_server_settings_or_generic_target_modules(tmp_path):
    """Importing the scan engine must not load server config or target modules."""
    (tmp_path / "models.py").write_text("raise RuntimeError('shadowed models')\n")
    (tmp_path / "services.py").write_text("raise RuntimeError('shadowed services')\n")
    (tmp_path / "utils.py").write_text("raise RuntimeError('shadowed utils')\n")
    (tmp_path / "config.py").write_text("raise RuntimeError('shadowed config')\n")
    (tmp_path / ".env").write_text("ONYX_TARGET_SENTINEL=must-not-load\n")
    script = (
        "import json, os, sys; "
        "from onyx_cli.gate_scanner import DEFAULT_GATE_SCAN_OPTIONS; "
        "print(json.dumps({'timeout': DEFAULT_GATE_SCAN_OPTIONS.timeout_seconds, "
        "'rules': DEFAULT_GATE_SCAN_OPTIONS.semgrep_rules, "
        "'server_config_loaded': 'config' in sys.modules, "
        "'server_models_loaded': 'models' in sys.modules, "
        "'target_env_loaded': 'ONYX_TARGET_SENTINEL' in os.environ}))"
    )

    completed = subprocess.run(
        [sys.executable, "-c", script],
        cwd=tmp_path,
        env=_isolated_env(),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    assert '"timeout": 1200' in completed.stdout
    assert '"rules": "p/ci"' in completed.stdout
    assert '"server_config_loaded": false' in completed.stdout
    assert '"server_models_loaded": false' in completed.stdout
    assert '"target_env_loaded": false' in completed.stdout
