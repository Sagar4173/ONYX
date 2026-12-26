"""Path-handling regression tests for the custom rule engine."""
import json
import os
import subprocess
from unittest.mock import patch

import pytest
import yaml

from config import settings
from services.rules.rule_engine import (
    CustomRule,
    CustomRuleEngine,
    _safe_member_path,
)
from services.rules.rule_security import AllowedLanguage, AllowedRuleType, SeverityLevel


def _engine(tmp_path) -> CustomRuleEngine:
    return CustomRuleEngine(
        rules_directory=str(tmp_path / "rules"),
        templates_directory=str(tmp_path / "templates"),
    )


def _rule(**overrides) -> CustomRule:
    data = {
        "id": "safe-rule",
        "name": "Safe test rule",
        "description": "A rule used to exercise path handling safely.",
        "message": "Match found",
        "type": AllowedRuleType.REGEX,
        "severity": SeverityLevel.HIGH,
        "pattern": r"secret",
        "languages": [AllowedLanguage.PYTHON],
        "file_patterns": ["*.py"],
        "author": "tester",
        "test_cases": [{"content": "secret", "expected_matches": 1}],
        "category": "test",
    }
    data.update(overrides)
    return CustomRule(**data)


def _write_rule(directory, rule: CustomRule) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    payload = json.loads(rule.json())
    (directory / f"{rule.id}.yaml").write_text(
        yaml.safe_dump(payload), encoding="utf-8"
    )


def test_safe_member_path_stays_inside_base(tmp_path):
    assert _safe_member_path(tmp_path, "../evil", ".yaml") is None
    assert _safe_member_path(tmp_path, "nested/evil", ".yaml") is None
    assert _safe_member_path(tmp_path, "..\\evil", ".yaml") is None
    assert _safe_member_path(tmp_path, "UPPER", ".yaml") is None

    member = _safe_member_path(tmp_path, "good-rule", ".yaml")

    assert member == (tmp_path / "good-rule.yaml").resolve()


@pytest.mark.asyncio
async def test_load_rule_reads_valid_identifier(tmp_path):
    engine = _engine(tmp_path)
    rule = _rule(id="legit-rule")
    _write_rule(tmp_path / "rules", rule)

    loaded = await engine.load_rule("legit-rule")

    assert loaded is not None
    assert loaded.id == "legit-rule"


@pytest.mark.asyncio
async def test_load_rule_rejects_symlink_outside_rules_directory(tmp_path):
    engine = _engine(tmp_path)
    outside = tmp_path / "outside"
    _write_rule(outside, _rule())
    engine.rules_directory.mkdir(parents=True, exist_ok=True)
    link = engine.rules_directory / "safe-rule.yaml"
    try:
        link.symlink_to(outside / "safe-rule.yaml")
    except OSError:
        pytest.skip("symlink creation is unavailable")

    assert await engine.load_rule("safe-rule") is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "rule_id",
    [
        "../../etc/passwd",
        "../rules/legit-rule",
        "..\\..\\windows\\system32\\config",
        "/etc/passwd",
        "C:\\Windows\\win.ini",
        "UPPERCASE",
        "",
    ],
)
async def test_load_rule_rejects_unsafe_identifiers(tmp_path, rule_id):
    engine = _engine(tmp_path)
    _write_rule(tmp_path / "rules", _rule(id="legit-rule"))

    assert await engine.load_rule(rule_id) is None


@pytest.mark.asyncio
async def test_load_template_rejects_traversal(tmp_path):
    engine = _engine(tmp_path)
    outside = tmp_path / "outside-template.yaml"
    outside.write_text(
        yaml.safe_dump(
            {
                "template_id": "outside",
                "name": "Outside template",
                "description": "Template stored outside the template directory.",
                "category": "test",
                "type": "regex",
                "template_content": {"pattern": "secret"},
            }
        ),
        encoding="utf-8",
    )

    assert await engine.load_template("../outside-template") is None


@pytest.mark.asyncio
async def test_load_template_reads_bundled_template(tmp_path):
    engine = _engine(tmp_path)

    template = await engine.load_template("sql_injection_template")

    assert template is not None
    assert template.template_id == "sql_injection_template"


@pytest.mark.asyncio
async def test_rule_test_scans_files_inside_repository(tmp_path):
    engine = _engine(tmp_path)
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "inside.py").write_text("secret\n", encoding="utf-8")

    results = await engine._test_rule_on_repository(_rule(), repo)

    assert results["files_scanned"] == 1
    assert results["repo_matches"] == 1


@pytest.mark.asyncio
async def test_rule_test_supports_recursive_patterns(tmp_path):
    engine = _engine(tmp_path)
    repo = tmp_path / "repo"
    nested = repo / "pkg"
    nested.mkdir(parents=True)
    (nested / "deep.py").write_text("secret\n", encoding="utf-8")

    results = await engine._test_rule_on_repository(
        _rule(file_patterns=["**/*.py"]), repo
    )

    assert results["files_scanned"] == 1
    assert results["repo_matches"] == 1


def test_resolve_test_repository_requires_configured_root(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "rule_test_repo_root", "")
    engine = _engine(tmp_path)
    repo = tmp_path / "repo"
    repo.mkdir()

    assert engine._resolve_test_repository(str(repo)) is None


def test_resolve_test_repository_only_inside_root(tmp_path, monkeypatch):
    root = tmp_path / "allowed"
    repo = root / "repo"
    repo.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    monkeypatch.setattr(settings, "rule_test_repo_root", str(root))

    engine = _engine(tmp_path)

    assert engine._resolve_test_repository(str(repo)) == repo.resolve()
    assert engine._resolve_test_repository("repo") == repo.resolve()
    assert engine._resolve_test_repository(str(outside)) is None


def test_resolve_test_repository_normalizes_redundant_segments(tmp_path, monkeypatch):
    root = tmp_path / "allowed"
    repo = root / "repo"
    nested = root / "nested"
    repo.mkdir(parents=True)
    nested.mkdir()
    monkeypatch.setattr(settings, "rule_test_repo_root", str(root))

    engine = _engine(tmp_path)

    assert engine._resolve_test_repository("./repo") == repo.resolve()
    assert engine._resolve_test_repository("nested/../repo") == repo.resolve()
    assert engine._resolve_test_repository(str(root)) == root.resolve()
    assert engine._resolve_test_repository("../outside") is None
    assert engine._resolve_test_repository("nested/../../outside") is None


@pytest.mark.skipif(os.name != "nt", reason="Windows paths are case-insensitive")
def test_resolve_test_repository_matches_case_insensitively(tmp_path, monkeypatch):
    root = tmp_path / "allowed"
    repo = root / "repo"
    repo.mkdir(parents=True)
    monkeypatch.setattr(settings, "rule_test_repo_root", str(root))

    engine = _engine(tmp_path)

    assert engine._resolve_test_repository("REPO") == repo.resolve()


def test_resolve_test_repository_ignores_symlinked_directory(
    tmp_path, monkeypatch
):
    root = tmp_path / "allowed"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    link = root / "linked"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlink creation is unavailable")
    monkeypatch.setattr(settings, "rule_test_repo_root", str(root))

    engine = _engine(tmp_path)

    assert engine._resolve_test_repository("linked") is None


@pytest.mark.skipif(os.name != "nt", reason="Windows junctions are Windows-only")
def test_resolve_test_repository_rejects_junction_escape(tmp_path, monkeypatch):
    root = tmp_path / "allowed"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "leak.py").write_text("secret\n", encoding="utf-8")
    junction = root / "linked"
    cmd_exe = os.path.join(
        os.environ.get("SystemRoot", r"C:\Windows"), "System32", "cmd.exe"
    )
    result = subprocess.run(
        [cmd_exe, "/c", "mklink", "/J", str(junction), str(outside)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        pytest.skip("junction creation is unavailable")
    monkeypatch.setattr(settings, "rule_test_repo_root", str(root))

    engine = _engine(tmp_path)
    try:
        assert engine._resolve_test_repository("linked") is None
        assert engine._resolve_test_repository("linked/leak.py") is None
    finally:
        os.rmdir(junction)


@pytest.mark.asyncio
async def test_rule_test_ignores_patterns_that_escape_repository(tmp_path):
    engine = _engine(tmp_path)
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "inside.py").write_text("secret\n", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "leak.py").write_text("secret\n", encoding="utf-8")

    relative_rule = _rule(file_patterns=["../outside/*.py"])
    relative_results = await engine._test_rule_on_repository(
        relative_rule, repo
    )

    absolute_rule = _rule(file_patterns=[str(outside / "*.py")])
    absolute_results = await engine._test_rule_on_repository(
        absolute_rule, repo
    )

    assert relative_results["files_scanned"] == 0
    assert absolute_results["files_scanned"] == 0


@pytest.mark.asyncio
async def test_rule_test_requires_allowlisted_repository_root(tmp_path):
    engine = _engine(tmp_path)
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    (allowed / "sample.py").write_text("secret\n", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "sample.py").write_text("secret\n", encoding="utf-8")
    rule = _rule()

    with patch(
        "services.rules.rule_engine.settings.rule_test_repo_root",
        str(allowed),
    ):
        rejected = await engine.test_rule_in_sandbox(rule, str(outside))
        accepted = await engine.test_rule_in_sandbox(rule, str(allowed))

    assert any("RULE_TEST_REPO_ROOT" in warning for warning in rejected["warnings"])
    assert not any(
        "RULE_TEST_REPO_ROOT" in warning for warning in accepted["warnings"]
    )
