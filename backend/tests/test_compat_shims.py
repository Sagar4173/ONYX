"""Compatibility shims must alias canonical modules instead of copying names."""
from __future__ import annotations

import importlib
from pathlib import Path

import pytest

SCANNER_SHIMS = (
    "ai_app_scanner",
    "bandit_scanner",
    "base_scanner",
    "checkov_scanner",
    "codeql_scanner",
    "dependency_governance_scanner",
    "detect_secrets_scanner",
    "gitleaks_scanner",
    "lynis_scanner",
    "nuclei_scanner",
    "safety_scanner",
    "semgrep_scanner",
    "sops_scanner",
    "trivy_scanner",
    "zap_scanner",
)

PURE_SHIMS = (
    ("services.scanning.base.config", "onyx_cli.scanning.base.config"),
    ("services.scanning.base.exceptions", "onyx_cli.scanning.base.exceptions"),
    ("services.scanning.base.models", "onyx_cli.scanning.base.models"),
    ("models.base", "onyx_cli.models"),
    ("utils.datetime_utils", "onyx_cli.datetime_utils"),
    ("utils.scrub", "onyx_cli.scrub"),
    ("utils.url_redaction", "onyx_cli.url_redaction"),
    ("cli.hooks", "onyx_cli.hooks"),
    ("services.gate.diff", "onyx_cli.gate_diff"),
    (
        "services.scanning.engine.suppression",
        "onyx_cli.scanning.engine.suppression",
    ),
    *(
        (
            f"services.scanning.scanners.{name}",
            f"onyx_cli.scanning.scanners.{name}",
        )
        for name in SCANNER_SHIMS
    ),
)

HYBRID_FILES = (
    "cli/onyx.py",
    "cli/mcp.py",
)


@pytest.mark.parametrize("shim_name,canonical_name", PURE_SHIMS)
def test_pure_compat_shims_alias_canonical_modules(shim_name, canonical_name):
    shim = importlib.import_module(shim_name)
    canonical = importlib.import_module(canonical_name)

    assert shim is canonical


def test_shim_alias_shares_mutations(monkeypatch):
    canonical = importlib.import_module("onyx_cli.scanning.base.config")
    shim = importlib.import_module("services.scanning.base.config")
    sentinel = object()

    monkeypatch.setattr(canonical, "ScanConfig", sentinel)

    assert shim.ScanConfig is sentinel


def test_cli_onyx_keeps_wrapper_overrides_and_delegates():
    wrapper = importlib.import_module("cli.onyx")
    canonical = importlib.import_module("onyx_cli.cli")

    assert wrapper.main is not canonical.main
    assert wrapper.build_parser is canonical.build_parser
    assert wrapper._run_fix is not getattr(canonical, "_run_fix", None)


def test_cli_mcp_keeps_wrapper_overrides_and_delegates():
    wrapper = importlib.import_module("cli.mcp")
    canonical = importlib.import_module("onyx_cli.mcp")

    assert wrapper.run_mcp_command is not canonical.run_mcp_command
    assert wrapper.TOOLS is canonical.TOOLS
    assert callable(wrapper._load_fix)


def test_compatibility_modules_do_not_use_wildcard_imports():
    backend = Path(__file__).resolve().parents[1]
    paths = [
        backend / "services" / "scanning" / "base" / f"{name}.py"
        for name in ("config", "exceptions", "models")
    ]
    paths.extend(
        backend / "services" / "scanning" / "scanners" / f"{name}.py"
        for name in SCANNER_SHIMS
    )
    paths.extend(
        [
            backend / "models" / "base.py",
            backend / "utils" / "datetime_utils.py",
            backend / "utils" / "scrub.py",
            backend / "utils" / "url_redaction.py",
            backend / "cli" / "hooks.py",
            backend / "services" / "gate" / "diff.py",
            backend / "services" / "scanning" / "engine" / "suppression.py",
            *[backend / relative for relative in HYBRID_FILES],
        ]
    )
    for path in paths:
        assert "import *" not in path.read_text(encoding="utf-8"), path
