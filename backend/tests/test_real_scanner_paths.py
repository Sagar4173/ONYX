"""Clone-path safety tests for the real scanner."""
from pathlib import Path
from unittest.mock import patch

import pytest

from services.scanning.scanners.real_scanner import RealSecurityScanner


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
