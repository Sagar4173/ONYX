"""Clone-path safety and scan-selection tests for the real scanner."""
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from git import GitCommandError

from services.scanning.scanners.real_scanner import RealSecurityScanner
from utils.scan_selection import (
    ensure_executable_scan_types,
    resolve_repository_scan_types,
)


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/owner/repo.git",
        "https://github.com/owner/",
        "https://github.com/owner/..\\..\\evil",
    ],
)
async def test_clone_path_stays_inside_temp_dir(tmp_path, url):
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))

    with patch("services.scanning.scanners.real_scanner.Repo.clone_from"):
        clone_path = await scanner._clone_repository(url, "main")

    assert Path(clone_path).parent == tmp_path
    assert Path(clone_path).name.startswith("onyx_repo_")
    assert Path(clone_path).resolve() != tmp_path.resolve()
    assert Path(clone_path).is_dir()


async def test_failed_clone_removes_temp_dir(tmp_path):
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))

    with patch(
        "services.scanning.scanners.real_scanner.Repo.clone_from",
        side_effect=RuntimeError("clone failed"),
    ):
        with pytest.raises(RuntimeError):
            await scanner._clone_repository("https://github.com/owner/repo.git", "main")

    assert list(tmp_path.iterdir()) == []


async def test_clone_retries_with_detected_default_branch(tmp_path):
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))
    missing_branch = GitCommandError(
        "git clone",
        128,
        stderr="fatal: Remote branch main not found in upstream origin",
    )

    with (
        patch(
            "services.scanning.scanners.real_scanner.Repo.clone_from",
            side_effect=[missing_branch, None],
        ) as clone,
        patch(
            "services.scanning.scanners.real_scanner.list_remote_branches",
            return_value={"default_branch": "master", "branches": ["master"]},
        ) as lookup,
    ):
        clone_path = await scanner._clone_repository(
            "https://github.com/lirantal/daloradius", "main"
        )

    assert Path(clone_path).parent == tmp_path
    assert Path(clone_path).is_dir()
    lookup.assert_called_once_with("https://github.com/lirantal/daloradius", None)
    assert clone.call_args_list[1].kwargs["branch"] == "master"
    assert clone.call_args_list[1].kwargs["depth"] == 1


async def test_clone_does_not_fallback_for_other_git_errors(tmp_path):
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))
    auth_error = GitCommandError(
        "git clone",
        128,
        stderr="fatal: Authentication failed for repository",
    )

    with (
        patch(
            "services.scanning.scanners.real_scanner.Repo.clone_from",
            side_effect=auth_error,
        ),
        patch(
            "services.scanning.scanners.real_scanner.list_remote_branches"
        ) as lookup,
    ):
        with pytest.raises(GitCommandError):
            await scanner._clone_repository("https://github.com/owner/repo.git", "main")

    lookup.assert_not_called()
    assert list(tmp_path.iterdir()) == []


async def test_cleanup_removes_clone_inside_temp_dir(tmp_path):
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))
    clone = tmp_path / "onyx_repo_test"
    clone.mkdir()
    (clone / "file.txt").write_text("x", encoding="utf-8")

    await scanner._cleanup(str(clone))

    assert not clone.exists()


async def test_cleanup_refuses_paths_outside_temp_dir(tmp_path, caplog):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    sibling = tmp_path / "allowed-evil"
    sibling.mkdir()
    for directory in (outside, sibling):
        (directory / "keep.txt").write_text("keep", encoding="utf-8")

    scanner = RealSecurityScanner(temp_dir=str(allowed))

    with caplog.at_level("WARNING"):
        await scanner._cleanup(str(outside))
        await scanner._cleanup(str(sibling))

    assert (outside / "keep.txt").exists()
    assert (sibling / "keep.txt").exists()
    assert "outside the scan temp directory" in caplog.text


async def test_cleanup_removes_clone_after_cwd_change(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    scanner = RealSecurityScanner(temp_dir="scan_tmp")
    clone = Path(scanner.temp_dir) / "onyx_repo_test"
    clone.mkdir(parents=True)
    (clone / "file.txt").write_text("x", encoding="utf-8")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    await scanner._cleanup(str(clone))

    assert not clone.exists()


def test_resolve_repository_scan_types_handles_aliases():
    requested, selected, unsupported = resolve_repository_scan_types(
        ["sast", "sca", "container"]
    )

    assert requested == ["sast", "sca", "container"]
    assert selected == ["sast", "dependency"]
    assert unsupported == ["container"]


def test_resolve_repository_scan_types_defaults_to_every_stage():
    assert resolve_repository_scan_types(None) == (
        [],
        ["sast", "secrets", "dependency"],
        [],
    )
    assert resolve_repository_scan_types(["comprehensive"]) == (
        ["comprehensive"],
        ["sast", "secrets", "dependency"],
        [],
    )


def test_resolve_repository_scan_types_accepts_supported_aliases():
    requested, selected, unsupported = resolve_repository_scan_types(
        ["code_quality", "ai_app", "secret", "dependencies"]
    )

    assert requested == ["code_quality", "ai_app", "secret", "dependencies"]
    assert selected == ["sast", "secrets", "dependency"]
    assert unsupported == []


def test_ensure_executable_scan_types_keeps_mixed_and_legacy_configs_running():
    assert ensure_executable_scan_types(["container"]) == [
        "sast",
        "secrets",
        "dependency",
    ]
    assert ensure_executable_scan_types(["container", "sast"]) == [
        "container",
        "sast",
    ]
    assert ensure_executable_scan_types(None) == [
        "sast",
        "secrets",
        "dependency",
    ]


async def test_scan_repository_runs_only_requested_stages(tmp_path):
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))

    with (
        patch.object(
            scanner, "_clone_repository", AsyncMock(return_value=str(tmp_path))
        ),
        patch.object(scanner, "_cleanup", AsyncMock()),
        patch.object(
            scanner, "_run_sast_scan", AsyncMock(return_value=[])
        ) as sast,
        patch.object(
            scanner, "_run_secrets_scan", AsyncMock(return_value=[])
        ) as secrets,
        patch.object(
            scanner, "_run_dependency_scan", AsyncMock(return_value=[])
        ) as dependency,
        patch.object(
            scanner, "_run_code_quality_scan", AsyncMock(return_value=[])
        ) as quality,
        patch.object(
            scanner, "_run_ai_app_scan", AsyncMock(return_value=[])
        ) as ai_app,
        patch.object(scanner, "_get_repo_metadata", AsyncMock(return_value={})),
        patch.object(scanner, "_count_files", return_value={}),
    ):
        result = await scanner.scan_repository(
            "https://github.com/owner/repo.git",
            "main",
            scan_types=["secrets"],
        )

    sast.assert_not_awaited()
    quality.assert_not_awaited()
    ai_app.assert_not_awaited()
    dependency.assert_not_awaited()
    secrets.assert_awaited_once()
    assert result["scan_metadata"]["scan_types"] == ["secrets"]
    assert result["scan_metadata"]["requested_scan_types"] == ["secrets"]
    assert result["scan_metadata"]["unsupported_scan_types"] == []
    assert result["scan_metadata"]["tools_used"] == ["detect-secrets"]


async def test_sast_stage_includes_code_quality_and_ai_app_checks(tmp_path):
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))

    with (
        patch.object(
            scanner, "_clone_repository", AsyncMock(return_value=str(tmp_path))
        ),
        patch.object(scanner, "_cleanup", AsyncMock()),
        patch.object(
            scanner, "_run_sast_scan", AsyncMock(return_value=[])
        ) as sast,
        patch.object(scanner, "_run_secrets_scan", AsyncMock(return_value=[])),
        patch.object(scanner, "_run_dependency_scan", AsyncMock(return_value=[])),
        patch.object(
            scanner, "_run_code_quality_scan", AsyncMock(return_value=[])
        ) as quality,
        patch.object(
            scanner, "_run_ai_app_scan", AsyncMock(return_value=[])
        ) as ai_app,
        patch.object(scanner, "_get_repo_metadata", AsyncMock(return_value={})),
        patch.object(scanner, "_count_files", return_value={}),
    ):
        result = await scanner.scan_repository(
            "https://github.com/owner/repo.git",
            "main",
            scan_types=["sast"],
        )

    sast.assert_awaited_once()
    quality.assert_awaited_once()
    ai_app.assert_awaited_once()
    assert result["scan_metadata"]["scan_types"] == ["sast"]
    assert result["scan_metadata"]["tools_used"] == ["bandit", "custom", "ai-app"]


async def test_scan_repository_rejects_unsupported_stages(tmp_path):
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))

    with patch.object(scanner, "_clone_repository", AsyncMock()) as clone:
        with pytest.raises(ValueError, match="not supported by the repository"):
            await scanner.scan_repository(
                "https://github.com/owner/repo.git",
                "main",
                scan_types=["container", "dast"],
            )

    clone.assert_not_awaited()
