"""Tests for gate-profile scanner execution."""
import os
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from config import settings
from services.gate.scanner import (
    build_gate_scan_config,
    discard_scan_mirror,
    run_gate_scan,
)
from services.scanning.base.models import Finding, Severity


class FakeScanner:
    def __init__(
        self,
        findings=None,
        error=None,
        available=True,
        availability_error=None,
    ):
        self.findings = findings or []
        self.error = error
        self.available = available
        self.availability_error = availability_error
        self.calls = []

    async def is_available(self):
        if self.availability_error:
            raise RuntimeError(self.availability_error)
        return self.available

    async def scan(self, target, scan_id, **kwargs):
        self.calls.append({"target": target, "scan_id": scan_id, "kwargs": kwargs})
        if self.error:
            raise RuntimeError(self.error)
        return list(self.findings)


def _finding(
    rule_id: str = "R1",
    file: str = "src/app.py",
    source: str = "semgrep",
    severity: Severity = Severity.HIGH,
) -> Finding:
    return Finding(
        id=f"{source}-{rule_id}",
        source=source,
        rule_id=rule_id,
        title="Test finding",
        description="Description",
        severity=severity,
        confidence="HIGH",
        location={"file": file, "line": 1},
    )


class TestGateScanConfig:
    def test_uses_gate_timeout_for_all_scanners(self):
        config = build_gate_scan_config()
        assert config.scan_timeout == settings.gate_scan_timeout_seconds
        assert config.semgrep_timeout == settings.gate_scan_timeout_seconds
        assert "node_modules" in config.sast_exclude_patterns
        assert "storybook-static" in config.sast_exclude_patterns
        assert "test-results" in config.sast_exclude_patterns
        assert ".playwright-mcp" in config.sast_exclude_patterns

    def test_gate_settings_have_safe_defaults(self):
        assert settings.gate_enabled is True
        assert settings.gate_scan_timeout_seconds > 0
        assert settings.gate_semgrep_rules


class TestRunGateScan:
    async def test_collects_findings_and_reports_scanners_used(self, tmp_path):
        first = FakeScanner(findings=[_finding("R1")])
        second = FakeScanner(findings=[_finding("R2", source="bandit")])

        outcome = await run_gate_scan(tmp_path, {"alpha": first, "beta": second})

        assert len(outcome.findings) == 2
        assert outcome.scanners_used == ["alpha", "beta"]
        assert outcome.scanner_errors == []

    async def test_skips_unavailable_scanners(self, tmp_path):
        available = FakeScanner(findings=[_finding()])
        unavailable = FakeScanner(available=False)

        outcome = await run_gate_scan(tmp_path, {"a": available, "b": unavailable})

        assert outcome.scanners_used == ["a"]
        assert unavailable.calls == []

    async def test_no_available_scanners_is_an_error(self, tmp_path):
        outcome = await run_gate_scan(
            tmp_path, {"a": FakeScanner(available=False)}
        )
        assert outcome.findings == []
        assert outcome.scanner_errors == ["No gate scanners are available"]

    async def test_availability_check_error_is_recorded(self, tmp_path):
        broken = FakeScanner(availability_error="cannot check")
        working = FakeScanner(findings=[_finding()])

        outcome = await run_gate_scan(
            tmp_path, {"broken": broken, "good": working}
        )

        assert len(outcome.findings) == 1
        assert outcome.scanners_used == ["good"]
        assert any(
            "broken" in error and "cannot check" in error
            for error in outcome.scanner_errors
        )

    async def test_scanner_error_does_not_hide_other_findings(self, tmp_path):
        failing = FakeScanner(error="boom")
        working = FakeScanner(findings=[_finding()])

        outcome = await run_gate_scan(tmp_path, {"bad": failing, "good": working})

        assert len(outcome.findings) == 1
        assert outcome.scanners_used == ["good"]
        assert any("bad: boom" in error for error in outcome.scanner_errors)

    async def test_scanner_specific_options(self, tmp_path):
        semgrep = FakeScanner()
        gitleaks = FakeScanner()
        bandit = FakeScanner()
        detect_secrets = FakeScanner()

        await run_gate_scan(
            tmp_path,
            {
                "semgrep": semgrep,
                "gitleaks": gitleaks,
                "bandit": bandit,
                "detect-secrets": detect_secrets,
            },
        )

        assert semgrep.calls[0]["kwargs"]["rules"] == settings.gate_semgrep_rules
        assert semgrep.calls[0]["kwargs"]["disable_nosem"] is True
        assert semgrep.calls[0]["kwargs"]["no_git_ignore"] is True
        assert semgrep.calls[0]["kwargs"]["strict"] is True
        assert gitleaks.calls[0]["kwargs"]["no_git"] is True
        assert gitleaks.calls[0]["kwargs"]["ignore_gitleaks_allow"] is True
        assert gitleaks.calls[0]["kwargs"]["strict"] is True
        assert bandit.calls[0]["kwargs"]["ignore_nosec"] is True
        assert bandit.calls[0]["kwargs"]["strict"] is True
        assert (
            detect_secrets.calls[0]["kwargs"]["disable_inline_allowlist"]
            is True
        )

    async def test_identical_base_suppressions_apply_to_the_head_scan(
        self, tmp_path
    ):
        base = tmp_path / "base"
        head = tmp_path / "head"
        base.mkdir()
        head.mkdir()
        suppression = (
            "suppressions:\n"
            "  - id: accept-r1\n"
            "    description: accepted\n"
            "    rule_ids:\n"
            "      - R1\n"
        )
        (base / ".security-suppressions.yaml").write_text(
            suppression, encoding="utf-8"
        )
        (head / ".security-suppressions.yaml").write_text(
            suppression, encoding="utf-8"
        )
        scanner = FakeScanner(findings=[_finding("R1"), _finding("R2")])

        outcome = await run_gate_scan(
            head, {"semgrep": scanner}, suppression_root=base
        )

        assert [finding.rule_id for finding in outcome.findings] == ["R2"]

    async def test_head_added_suppression_is_ignored(self, tmp_path):
        base = tmp_path / "base"
        head = tmp_path / "head"
        base.mkdir()
        head.mkdir()
        (base / ".security-suppressions.yaml").write_text(
            "suppressions:\n"
            "  - id: accept-r1\n"
            "    description: accepted\n"
            "    rule_ids:\n"
            "      - R1\n",
            encoding="utf-8",
        )
        (head / ".security-suppressions.yaml").write_text(
            "suppressions:\n"
            "  - id: accept-r1\n"
            "    description: accepted\n"
            "    rule_ids:\n"
            "      - R1\n"
            "  - id: accept-r2\n"
            "    description: PR-supplied\n"
            "    rule_ids:\n"
            "      - R2\n",
            encoding="utf-8",
        )
        scanner = FakeScanner(findings=[_finding("R1"), _finding("R2")])

        outcome = await run_gate_scan(
            head, {"semgrep": scanner}, suppression_root=base
        )

        assert [finding.rule_id for finding in outcome.findings] == ["R2"]

    async def test_removed_base_suppression_no_longer_applies(self, tmp_path):
        base = tmp_path / "base"
        head = tmp_path / "head"
        base.mkdir()
        head.mkdir()
        (base / ".security-suppressions.yaml").write_text(
            "suppressions:\n"
            "  - id: accept-r1\n"
            "    description: accepted\n"
            "    rule_ids:\n"
            "      - R1\n",
            encoding="utf-8",
        )
        scanner = FakeScanner(findings=[_finding("R1")])

        outcome = await run_gate_scan(
            head, {"semgrep": scanner}, suppression_root=base
        )

        assert [finding.rule_id for finding in outcome.findings] == ["R1"]

    async def test_modified_base_suppression_is_not_trusted(self, tmp_path):
        base = tmp_path / "base"
        head = tmp_path / "head"
        base.mkdir()
        head.mkdir()
        (base / ".security-suppressions.yaml").write_text(
            "suppressions:\n"
            "  - id: accept-r1\n"
            "    description: accepted\n"
            "    rule_ids:\n"
            "      - R1\n",
            encoding="utf-8",
        )
        (head / ".security-suppressions.yaml").write_text(
            "suppressions:\n"
            "  - id: accept-r1\n"
            "    description: accepted\n"
            "    rule_ids:\n"
            "      - R1\n"
            "      - R2\n",
            encoding="utf-8",
        )
        scanner = FakeScanner(findings=[_finding("R1"), _finding("R2")])

        outcome = await run_gate_scan(
            head, {"semgrep": scanner}, suppression_root=base
        )

        assert [finding.rule_id for finding in outcome.findings] == ["R1", "R2"]

    async def test_head_suppressions_are_ignored(self, tmp_path):
        base = tmp_path / "base"
        head = tmp_path / "head"
        base.mkdir()
        head.mkdir()
        (head / ".security-suppressions.yaml").write_text(
            "suppressions:\n"
            "  - id: accept-r1\n"
            "    description: PR-supplied\n"
            "    rule_ids:\n"
            "      - R1\n",
            encoding="utf-8",
        )
        scanner = FakeScanner(findings=[_finding("R1")])

        outcome = await run_gate_scan(
            head, {"semgrep": scanner}, suppression_root=base
        )

        assert [finding.rule_id for finding in outcome.findings] == ["R1"]

    async def test_quarantine_failure_aborts_the_scan(self, tmp_path, monkeypatch):
        (tmp_path / ".semgrepignore").write_text("", encoding="utf-8")
        monkeypatch.setattr(
            "services.gate.scanner.os.replace",
            MagicMock(side_effect=OSError("denied")),
        )

        with pytest.raises(RuntimeError, match="Could not quarantine"):
            await run_gate_scan(tmp_path, {"semgrep": FakeScanner()})

    async def test_empty_suppression_file_is_allowed(self, tmp_path):
        (tmp_path / ".security-suppressions.yaml").write_text(
            "", encoding="utf-8"
        )
        scanner = FakeScanner(findings=[_finding()])

        outcome = await run_gate_scan(tmp_path, {"semgrep": scanner})

        assert len(outcome.findings) == 1
        assert outcome.scanner_errors == []

    async def test_quarantines_then_restores_repo_scanner_config(self, tmp_path):
        for name in (".semgrepignore", ".gitleaks.toml", ".gitleaksignore"):
            (tmp_path / name).write_text("", encoding="utf-8")

        await run_gate_scan(tmp_path, {"semgrep": FakeScanner()})

        for name in (".semgrepignore", ".gitleaks.toml", ".gitleaksignore"):
            assert (tmp_path / name).exists()
            assert not list(
                tmp_path.glob(f".onyx-gate-quarantine-*-{name.lstrip('.')}")
            )

    async def test_restore_repo_config_keeps_dangling_symlink(self, tmp_path):
        target = tmp_path / "missing-target"
        link = tmp_path / ".semgrepignore"
        try:
            os.symlink(target, link)
        except (OSError, NotImplementedError):
            pytest.skip("symlinks are unavailable on this platform")
        assert link.is_symlink() and not link.exists()

        await run_gate_scan(tmp_path, {"semgrep": FakeScanner()})

        assert os.path.lexists(link)
        assert link.is_symlink()
        assert Path(os.readlink(link)) == target
        assert not list(tmp_path.glob(".onyx-gate-quarantine-*"))

    def test_restore_repo_config_uses_lexists_for_dangling_entries(
        self, monkeypatch, tmp_path
    ):
        from onyx_cli import gate_scanner

        original = tmp_path / ".semgrepignore"
        quarantined = tmp_path / ".onyx-gate-quarantine-abc-semgrepignore"
        calls = []

        def fake_lexists(path):
            return Path(path) == quarantined

        def fake_replace(source, destination):
            calls.append((Path(source), Path(destination)))

        monkeypatch.setattr(gate_scanner.os.path, "lexists", fake_lexists)
        monkeypatch.setattr(gate_scanner.os, "replace", fake_replace)

        gate_scanner._restore_repo_config([(original, quarantined)])

        assert calls == [(quarantined, original)]

    async def test_quarantines_full_profile_configs_without_touching_sops(
        self, tmp_path
    ):
        names = (
            ".bandit",
            ".checkov.yaml",
            ".checkov.yml",
            ".trivyignore",
            ".trivyignore.yaml",
            "trivy.yaml",
            "trivy-secret.yaml",
        )
        for name in names:
            (tmp_path / name).write_text("", encoding="utf-8")
        sops_content = "creation_rules: []\n"
        (tmp_path / ".sops.yaml").write_text(sops_content, encoding="utf-8")
        (tmp_path / ".sops.yml").write_text(sops_content, encoding="utf-8")
        observed = {}

        class ObservingScanner(FakeScanner):
            async def scan(self, target, scan_id, **kwargs):
                root = Path(target)
                observed["present"] = [
                    name for name in names if (root / name).exists()
                ]
                observed["sops_yaml"] = (root / ".sops.yaml").read_text(
                    encoding="utf-8"
                )
                observed["sops_yml"] = (root / ".sops.yml").exists()
                return await super().scan(target, scan_id, **kwargs)

        await run_gate_scan(tmp_path, {"checkov": ObservingScanner()})

        assert observed["present"] == []
        assert observed["sops_yaml"] == sops_content
        assert observed["sops_yml"] is True
        for name in names:
            assert (tmp_path / name).exists()
            assert not list(
                tmp_path.glob(f".onyx-gate-quarantine-*-{name.lstrip('.')}")
            )

    async def test_quarantines_nested_repo_scanner_config(self, tmp_path):
        nested = tmp_path / "src"
        nested.mkdir()
        names = (".semgrepignore", ".bandit")
        for name in names:
            (nested / name).write_text("", encoding="utf-8")
        observed = {}

        class ObservingScanner(FakeScanner):
            async def scan(self, target, scan_id, **kwargs):
                root = Path(target)
                observed["present"] = [
                    name for name in names if (root / "src" / name).exists()
                ]
                return await super().scan(target, scan_id, **kwargs)

        await run_gate_scan(tmp_path, {"semgrep": ObservingScanner()})

        assert observed["present"] == []
        for name in names:
            assert (nested / name).exists()
            assert not list(
                nested.glob(f".onyx-gate-quarantine-*-{name.lstrip('.')}")
            )

    async def test_does_not_mutate_ancestor_semgrepignore_for_subdir_scan(
        self, tmp_path
    ):
        (tmp_path / ".git").mkdir()
        root_ignore = tmp_path / ".semgrepignore"
        root_ignore.write_text("*.py\n", encoding="utf-8")
        middle = tmp_path / "packages"
        middle.mkdir()
        middle_ignore = middle / ".semgrepignore"
        middle_ignore.write_text("*.py\n", encoding="utf-8")
        subdir = middle / "app"
        subdir.mkdir()
        (subdir / "main.py").write_text("print('hi')\n", encoding="utf-8")
        observed = {}

        class ObservingScanner(FakeScanner):
            async def scan(self, target, scan_id, **kwargs):
                observed["repo_present"] = root_ignore.is_file()
                observed["repo_content"] = root_ignore.read_text(encoding="utf-8")
                observed["middle_present"] = middle_ignore.is_file()
                observed["quarantine_in_ancestors"] = [
                    str(path)
                    for directory in (tmp_path, middle)
                    for path in directory.glob(".onyx-gate-quarantine-*")
                ]
                return await super().scan(target, scan_id, **kwargs)

        await run_gate_scan(subdir, {"semgrep": ObservingScanner()})

        assert observed == {
            "repo_present": True,
            "repo_content": "*.py\n",
            "middle_present": True,
            "quarantine_in_ancestors": [],
        }
        assert root_ignore.is_file()
        assert middle_ignore.is_file()

    async def test_quarantines_root_config_when_scanning_changed_files_mirror(
        self, tmp_path
    ):
        (tmp_path / ".semgrepignore").write_text("", encoding="utf-8")
        (tmp_path / ".bandit").write_text("[bandit]\nskips = B101\n")
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "app.py").write_text(
            "print('changed')\n", encoding="utf-8"
        )
        observed = {}

        class ObservingScanner(FakeScanner):
            async def scan(self, target, scan_id, **kwargs):
                root = Path(target)
                observed["target_hidden"] = [
                    name
                    for name in (".semgrepignore", ".bandit")
                    if (root / name).exists()
                ]
                observed["root_hidden"] = [
                    name
                    for name in (".semgrepignore", ".bandit")
                    if (tmp_path / name).exists()
                ]
                return await super().scan(target, scan_id, **kwargs)

        outcome = await run_gate_scan(
            tmp_path,
            {"semgrep": ObservingScanner()},
            include_paths={"src/app.py"},
        )

        assert observed["target_hidden"] == []
        assert observed["root_hidden"] == []
        assert (tmp_path / ".semgrepignore").exists()
        assert (tmp_path / ".bandit").exists()
        assert Path(outcome.scan_root) != tmp_path

    async def test_repo_scanner_config_is_hidden_during_the_scan(
        self, tmp_path
    ):
        (tmp_path / ".semgrepignore").write_text("", encoding="utf-8")
        observed = {}

        class ObservingScanner(FakeScanner):
            async def scan(self, target, scan_id, **kwargs):
                observed["hidden"] = not (
                    Path(target) / ".semgrepignore"
                ).exists()
                observed["quarantined"] = list(
                    Path(target).glob(".onyx-gate-quarantine-*")
                )
                return await super().scan(target, scan_id, **kwargs)

        await run_gate_scan(tmp_path, {"semgrep": ObservingScanner()})

        assert observed["hidden"] is True
        assert observed["quarantined"] == []
        assert (tmp_path / ".semgrepignore").exists()

    def test_quarantine_moves_config_outside_scanned_tree(self, tmp_path):
        from onyx_cli import gate_scanner

        config = tmp_path / ".semgrepignore"
        config.write_text("*.py\n", encoding="utf-8")

        moved = gate_scanner._quarantine_repo_config(tmp_path)
        try:
            assert len(moved) == 1
            original, quarantined = moved[0]
            assert original == config
            assert not config.exists()
            assert quarantined.is_file()
            assert quarantined.read_text(encoding="utf-8") == "*.py\n"
            assert tmp_path.resolve() not in quarantined.resolve().parents
            assert not list(tmp_path.glob(".onyx-gate-quarantine-*"))
        finally:
            gate_scanner._restore_repo_config(moved)

        assert config.read_text(encoding="utf-8") == "*.py\n"
        assert not quarantined.exists()
        assert not quarantined.parent.exists()

    async def test_dedupes_identical_findings(self, tmp_path):
        scanner = FakeScanner(findings=[_finding(), _finding()])

        outcome = await run_gate_scan(tmp_path, {"semgrep": scanner})

        assert len(outcome.findings) == 1

    async def test_scans_only_included_paths(self, tmp_path):
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "app.py").write_text(
            "print('changed')\n", encoding="utf-8"
        )
        (tmp_path / "src" / "other.py").write_text(
            "print('unchanged')\n", encoding="utf-8"
        )
        (tmp_path / "README.md").write_text("docs\n", encoding="utf-8")
        scanner = FakeScanner(findings=[_finding()])

        outcome = await run_gate_scan(
            tmp_path,
            {"semgrep": scanner},
            include_paths={"src/app.py"},
        )

        assert outcome.scan_root is not None
        mirror = Path(outcome.scan_root)
        assert mirror.parent == tmp_path
        assert sorted(
            path.relative_to(mirror).as_posix()
            for path in mirror.rglob("*")
            if path.is_file()
        ) == ["src/app.py"]
        assert scanner.calls[0]["target"] == outcome.scan_root
        assert [finding.rule_id for finding in outcome.findings] == ["R1"]

    async def test_empty_include_paths_skip_scanners(self, tmp_path):
        scanner = FakeScanner(findings=[_finding()])

        outcome = await run_gate_scan(
            tmp_path, {"semgrep": scanner}, include_paths=set()
        )

        assert outcome.findings == []
        assert outcome.scanners_used == []
        assert outcome.scanner_errors == []
        assert outcome.scan_root is None
        assert scanner.calls == []

    async def test_missing_included_paths_skip_scanners(self, tmp_path):
        scanner = FakeScanner(findings=[_finding()])

        outcome = await run_gate_scan(
            tmp_path,
            {"semgrep": scanner},
            include_paths={"src/deleted.py"},
        )

        assert outcome.scan_root is not None
        assert scanner.calls == []
        assert outcome.findings == []
        assert outcome.scanner_errors == []

    async def test_include_paths_skip_traversal_and_symlinks(self, tmp_path):
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "app.py").write_text(
            "print('changed')\n", encoding="utf-8"
        )
        outside = tmp_path.parent / "onyx-outside.py"
        outside.write_text("secret\n", encoding="utf-8")
        link = tmp_path / "link.py"
        try:
            link.symlink_to(outside)
        except OSError:
            pytest.skip("symlinks are unavailable on this host")

        outcome = await run_gate_scan(
            tmp_path,
            {"semgrep": FakeScanner()},
            include_paths={"../onyx-outside.py", "link.py", "src/app.py"},
        )

        mirror = Path(outcome.scan_root)
        assert [
            path.relative_to(mirror).as_posix()
            for path in mirror.rglob("*")
            if path.is_file()
        ] == ["src/app.py"]

    async def test_suppressions_use_original_tree_with_a_mirror(self, tmp_path):
        base = tmp_path / "base"
        head = tmp_path / "head"
        base.mkdir()
        head.mkdir()
        suppression = (
            "suppressions:\n"
            "  - id: accept-r1\n"
            "    description: accepted\n"
            "    rule_ids:\n"
            "      - R1\n"
        )
        (base / ".security-suppressions.yaml").write_text(
            suppression, encoding="utf-8"
        )
        (head / ".security-suppressions.yaml").write_text(
            suppression, encoding="utf-8"
        )
        (head / "src").mkdir()
        (head / "src" / "app.py").write_text(
            "print('changed')\n", encoding="utf-8"
        )
        scanner = FakeScanner(findings=[_finding("R1"), _finding("R2")])

        outcome = await run_gate_scan(
            head,
            {"semgrep": scanner},
            suppression_root=base,
            include_paths={"src/app.py"},
        )

        assert [finding.rule_id for finding in outcome.findings] == ["R2"]

    async def test_quarantines_repo_config_in_the_mirror(self, tmp_path):
        (tmp_path / ".semgrepignore").write_text("", encoding="utf-8")
        scanner = FakeScanner()

        outcome = await run_gate_scan(
            tmp_path,
            {"semgrep": scanner},
            include_paths={".semgrepignore"},
        )

        mirror = Path(outcome.scan_root)
        assert scanner.calls == []
        assert (mirror / ".semgrepignore").exists()
        assert (tmp_path / ".semgrepignore").exists()
        assert not list(
            mirror.glob(".onyx-gate-quarantine-*-semgrepignore")
        )

    def test_discard_scan_mirror_only_removes_mirrors(self, tmp_path):
        project = tmp_path / "project"
        project.mkdir()
        discard_scan_mirror(project)
        assert project.exists()

        mirror = tmp_path / ".onyx-gate-scan-test"
        mirror.mkdir()
        discard_scan_mirror(str(mirror))
        assert not mirror.exists()

    async def test_snapshot_files_use_exact_bytes_without_touching_live_tree(
        self, tmp_path
    ):
        (tmp_path / ".semgrepignore").write_text("*.py\n", encoding="utf-8")
        (tmp_path / ".bandit").write_text("[bandit]\nskips = B101\n")
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "app.py").write_text(
            "print('live dirty')\n", encoding="utf-8"
        )
        observed = {}

        class ObservingScanner(FakeScanner):
            async def scan(self, target, scan_id, **kwargs):
                root = Path(target)
                observed["target"] = root
                observed["app"] = (root / "src" / "app.py").read_text(
                    encoding="utf-8"
                )
                observed["mirror_configs"] = sorted(
                    name
                    for name in (".semgrepignore", ".bandit")
                    if (root / name).exists()
                )
                observed["live_configs"] = sorted(
                    name
                    for name in (".semgrepignore", ".bandit")
                    if (tmp_path / name).exists()
                )
                return await super().scan(target, scan_id, **kwargs)

        outcome = await run_gate_scan(
            tmp_path,
            {"semgrep": ObservingScanner(findings=[_finding()])},
            snapshot_files={"src/app.py": b"print('from index')\n"},
        )
        assert observed["app"] == "print('from index')\n"
        assert observed["target"] != tmp_path
        assert observed["target"].parent != tmp_path
        assert observed["mirror_configs"] == []
        assert observed["live_configs"] == [".bandit", ".semgrepignore"]
        assert (tmp_path / ".semgrepignore").is_file()
        assert (tmp_path / ".bandit").is_file()
        assert (tmp_path / "src" / "app.py").read_text(encoding="utf-8") == (
            "print('live dirty')\n"
        )
        assert [finding.rule_id for finding in outcome.findings] == ["R1"]
        discard_scan_mirror(outcome.scan_root)
        assert not Path(outcome.scan_root).exists()

    async def test_snapshot_suppressions_ignore_live_tree_and_use_git_bytes(
        self, tmp_path
    ):
        snapshot_suppression = (
            "suppressions:\n"
            "  - id: accept-r2\n"
            "    description: snapshot\n"
            "    rule_ids:\n"
            "      - R2\n"
        ).encode("utf-8")
        (tmp_path / ".security-suppressions.yaml").write_text(
            "suppressions:\n"
            "  - id: accept-r1\n"
            "    description: live\n"
            "    rule_ids:\n"
            "      - R1\n",
            encoding="utf-8",
        )
        findings = [_finding("R1"), _finding("R2")]
        first = await run_gate_scan(
            tmp_path,
            {"semgrep": FakeScanner(findings=findings)},
            snapshot_files={"src/app.py": b"print(1)\n"},
            snapshot_suppression=snapshot_suppression,
        )
        assert [finding.rule_id for finding in first.findings] == ["R1"]
        discard_scan_mirror(first.scan_root)

        second = await run_gate_scan(
            tmp_path,
            {"semgrep": FakeScanner(findings=findings)},
            snapshot_files={"src/app.py": b"print(1)\n"},
            snapshot_suppression=None,
        )
        assert sorted(finding.rule_id for finding in second.findings) == [
            "R1",
            "R2",
        ]
        discard_scan_mirror(second.scan_root)

    async def test_empty_or_unsafe_snapshot_skips_scanners(self, tmp_path):
        scanner = FakeScanner(findings=[_finding()])
        suppression = (
            "suppressions:\n"
            "  - id: accept-r1\n"
            "    description: snapshot\n"
            "    rule_ids:\n"
            "      - R1\n"
        ).encode("utf-8")

        empty = await run_gate_scan(
            tmp_path,
            {"semgrep": scanner},
            snapshot_files={},
            snapshot_suppression=suppression,
        )
        assert empty.findings == []
        assert empty.scan_root is None
        assert scanner.calls == []

        unsafe = await run_gate_scan(
            tmp_path,
            {"semgrep": scanner},
            snapshot_files={"../escape.py": b"bad\n"},
        )
        assert unsafe.findings == []
        assert unsafe.scan_root is None
        assert scanner.calls == []
        assert not (tmp_path.parent / "escape.py").exists()

    async def test_snapshot_quarantines_snapshot_config_only_in_mirror(
        self, tmp_path
    ):
        live_content = "*.live\n"
        (tmp_path / ".semgrepignore").write_text(live_content, encoding="utf-8")
        observed = {}

        class ObservingScanner(FakeScanner):
            async def scan(self, target, scan_id, **kwargs):
                root = Path(target)
                observed["mirror_config"] = (root / ".semgrepignore").exists()
                observed["live_config"] = (tmp_path / ".semgrepignore").exists()
                return await super().scan(target, scan_id, **kwargs)

        outcome = await run_gate_scan(
            tmp_path,
            {"semgrep": ObservingScanner()},
            snapshot_files={
                ".semgrepignore": b"*.snapshot\n",
                "src/app.py": b"print(1)\n",
            },
        )
        assert observed == {"mirror_config": False, "live_config": True}
        assert (tmp_path / ".semgrepignore").read_text(
            encoding="utf-8"
        ) == live_content
        discard_scan_mirror(outcome.scan_root)
        assert not Path(outcome.scan_root).exists()
