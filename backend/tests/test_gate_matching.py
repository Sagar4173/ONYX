"""Tests for count-based finding matching."""
from models.base import Severity
from services.gate.matching import (
    FindingKey,
    compare_findings,
    dedupe_findings,
    finding_key,
)
from services.scanning.base.models import Finding


def _finding(
    rule_id: str = "R1",
    file: str = "src/app.py",
    line: int = 10,
    severity: Severity = Severity.HIGH,
    title: str = "Test finding",
) -> Finding:
    return Finding(
        id=f"{rule_id}-{file}-{line}",
        source="semgrep",
        rule_id=rule_id,
        title=title,
        description="Description",
        severity=severity,
        confidence="HIGH",
        location={"file": file, "line": line},
    )


class TestFindingKey:
    def test_normalizes_backslashes(self, tmp_path):
        key = finding_key(_finding(file="src\\app.py"), tmp_path)
        assert key == FindingKey(rule_id="R1", file="src/app.py")

    def test_falls_back_to_title(self, tmp_path):
        key = finding_key(_finding(rule_id="", title="SQL Injection"), tmp_path)
        assert key.rule_id == "SQL Injection"

    def test_rejects_traversal(self, tmp_path):
        assert finding_key(_finding(file="../outside.py"), tmp_path) is None


class TestDedupeFindings:
    def test_drops_identical_findings(self, tmp_path):
        assert len(dedupe_findings([_finding(), _finding()], tmp_path)) == 1

    def test_keeps_different_lines(self, tmp_path):
        findings = [_finding(line=10), _finding(line=20)]
        assert len(dedupe_findings(findings, tmp_path)) == 2


class TestCompareFindings:
    def test_line_shift_is_not_new(self, tmp_path):
        result = compare_findings(
            [_finding(line=10)], tmp_path,
            [_finding(line=12)], tmp_path,
            {"src/app.py"},
        )
        assert result.new_findings == []
        assert result.existing_count == 1
        assert result.fixed_count == 0

    def test_second_instance_is_new(self, tmp_path):
        result = compare_findings(
            [_finding(line=10)], tmp_path,
            [_finding(line=10), _finding(line=20)], tmp_path,
            {"src/app.py"},
        )
        assert len(result.new_findings) == 1
        assert result.existing_count == 1

    def test_fixed_instance_is_counted(self, tmp_path):
        result = compare_findings(
            [_finding(line=10), _finding(line=20)], tmp_path,
            [_finding(line=10)], tmp_path,
            {"src/app.py"},
        )
        assert result.fixed_count == 1
        assert result.new_findings == []

    def test_findings_outside_changed_files_are_ignored(self, tmp_path):
        result = compare_findings(
            [_finding(file="other.py")], tmp_path,
            [_finding(file="other.py")], tmp_path,
            {"src/app.py"},
        )
        assert result.ignored_findings == 1
        assert result.existing_count == 0

    def test_findings_without_a_path_are_ignored(self, tmp_path):
        finding = _finding()
        finding.location = {}
        result = compare_findings([], tmp_path, [finding], tmp_path, {"src/app.py"})
        assert result.ignored_findings == 1

    def test_output_is_ordered_by_severity_then_file(self, tmp_path):
        result = compare_findings(
            [], tmp_path,
            [
                _finding(rule_id="low", severity=Severity.LOW, file="b.py"),
                _finding(rule_id="critical", severity=Severity.CRITICAL, file="a.py"),
                _finding(rule_id="high", severity=Severity.HIGH, file="c.py"),
            ],
            tmp_path,
            {"a.py", "b.py", "c.py"},
        )
        assert [finding.rule_id for finding in result.new_findings] == [
            "critical",
            "high",
            "low",
        ]

    def test_absolute_head_path_matches_relative_base(self, tmp_path):
        head_root = tmp_path / "head"
        head_root.mkdir()
        absolute = str(head_root / "src" / "app.py")
        result = compare_findings(
            [_finding(file="src\\app.py")], tmp_path,
            [_finding(file=absolute)], head_root,
            {"src/app.py"},
        )
        assert result.new_findings == []
        assert result.existing_count == 1
