"""Path-handling regression tests for the custom rule engine."""
import json
from unittest.mock import patch

import pytest
import yaml

from services.rules.rule_engine import CustomRule, CustomRuleEngine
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


@pytest.mark.asyncio
async def test_load_rule_reads_valid_identifier(tmp_path):
    engine = _engine(tmp_path)
    rule = _rule(id="legit-rule")
    _write_rule(tmp_path / "rules", rule)

    loaded = await engine.load_rule("legit-rule")

    assert loaded is not None
    assert loaded.id == "legit-rule"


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

    results = await engine._test_rule_on_repository(_rule(), str(repo))

    assert results["files_scanned"] == 1
    assert results["repo_matches"] == 1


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
        relative_rule, str(repo)
    )

    absolute_rule = _rule(file_patterns=[str(outside / "*.py")])
    absolute_results = await engine._test_rule_on_repository(
        absolute_rule, str(repo)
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
