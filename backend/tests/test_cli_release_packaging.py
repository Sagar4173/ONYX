"""Tests for CLI release archives and GitHub Release synchronization."""
from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
PACKAGING_DIR = BACKEND_ROOT / "packaging"


def _version() -> str:
    text = (BACKEND_ROOT / "onyx_cli" / "__init__.py").read_text(
        encoding="utf-8"
    )
    return re.search(
        r'^__version__\s*=\s*"([^"]+)"', text, re.MULTILINE
    ).group(1)


def _load(name: str):
    spec = importlib.util.spec_from_file_location(
        f"_onyx_test_{name}", PACKAGING_DIR / name
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _bundle(root: Path, executable_name: str) -> Path:
    bundle = root / "bundle" / "onyx"
    (bundle / "nested").mkdir(parents=True)
    executable = bundle / executable_name
    executable.write_bytes(b"binary")
    executable.chmod(0o755)
    (bundle / "nested" / "data.txt").write_text(
        "data\n", encoding="utf-8"
    )
    return bundle


def test_archive_bundle_creates_versioned_windows_zip(tmp_path):
    version = _version()
    bundle = _bundle(tmp_path, "onyx.exe")
    out = tmp_path / "out"

    completed = subprocess.run(
        [
            sys.executable,
            str(PACKAGING_DIR / "archive-bundle.py"),
            "--platform",
            "win32",
            "--arch",
            "x64",
            "--bundle",
            str(bundle),
            "--out",
            str(out),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    archive = out / f"onyx-windows-x64-{version}.zip"
    assert archive.is_file()
    with zipfile.ZipFile(archive) as handle:
        names = set(handle.namelist())
    assert "onyx/onyx.exe" in names
    assert "onyx/nested/data.txt" in names


def test_archive_bundle_creates_versioned_unix_tar_gz(tmp_path):
    version = _version()
    bundle = _bundle(tmp_path, "onyx")
    out = tmp_path / "out"

    completed = subprocess.run(
        [
            sys.executable,
            str(PACKAGING_DIR / "archive-bundle.py"),
            "--platform",
            "linux",
            "--arch",
            "x64",
            "--bundle",
            str(bundle),
            "--out",
            str(out),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    archive = out / f"onyx-linux-x64-{version}.tar.gz"
    assert archive.is_file()
    with tarfile.open(archive, "r:gz") as handle:
        members = {member.name: member for member in handle.getmembers()}
    assert "onyx/onyx" in members
    assert "onyx/nested/data.txt" in members
    if os.name != "nt":
        assert members["onyx/onyx"].mode & 0o111


def test_parse_ls_remote_tags_handles_annotated_tags():
    module = _load("sync-cli-releases.py")
    output = "\n".join(
        [
            "1111111111111111111111111111111111111111\trefs/tags/cli-v1.1.0",
            "1111111111111111111111111111111111111111\trefs/tags/cli-v1.1.0^{}",
            "2222222222222222222222222222222222222222\trefs/tags/cli-v1.2.0",
            "3333333333333333333333333333333333333333\trefs/tags/other",
        ]
    )
    tags = module.parse_ls_remote_tags(output)
    assert tags == {
        "cli-v1.1.0": "1" * 40,
        "cli-v1.2.0": "2" * 40,
    }


def test_sync_releases_creates_missing_releases_and_current_assets(tmp_path):
    module = _load("sync-cli-releases.py")
    assets = tmp_path / "assets"
    assets.mkdir()
    for name in (
        "onyx-windows-x64-1.3.0.zip",
        "onyx-linux-x64-1.3.0.tar.gz",
        "onyx-darwin-arm64-1.3.0.tar.gz",
        "onyx-darwin-x64-1.3.0.tar.gz",
    ):
        (assets / name).write_bytes(b"archive")

    calls = []
    notes_seen = {}

    def fake_run(command, **kwargs):
        if command[:3] == ["gh", "release", "view"]:
            tag = command[3]
            return subprocess.CompletedProcess(
                command,
                0 if tag == "cli-v1.1.0" else 1,
                "",
                "",
            )
        if command[:3] == ["gh", "release", "create"]:
            notes_path = Path(
                command[command.index("--notes-file") + 1]
            )
            notes_seen[command[3]] = notes_path.read_text(
                encoding="utf-8"
            )
            calls.append(command)
            return subprocess.CompletedProcess(command, 0, "", "")
        raise AssertionError(command)

    created = module.sync_releases(
        repo="Sagar4173/ONYX",
        tags={
            "cli-v1.3.0": "3" * 40,
            "cli-v1.1.0": "1" * 40,
            "cli-v1.2.0": "2" * 40,
        },
        current_version="1.3.0",
        current_target="f" * 40,
        assets_dir=assets,
        gh_command="gh",
        run=fake_run,
    )

    assert created == ["cli-v1.2.0", "cli-v1.3.0"]
    assert [call[3] for call in calls] == ["cli-v1.2.0", "cli-v1.3.0"]
    old = calls[0]
    assert "--latest=false" in old
    assert "--target" not in old
    assert not any("onyx-windows" in arg for arg in old)
    current = calls[1]
    assert "--latest=true" in current
    assert "--target" not in current
    for name in (
        "onyx-windows-x64-1.3.0.zip",
        "onyx-linux-x64-1.3.0.tar.gz",
        "onyx-darwin-arm64-1.3.0.tar.gz",
        "onyx-darwin-x64-1.3.0.tar.gz",
    ):
        assert str(assets / name) in current
    assert "npm install -g onyx-security-cli@1.2.0" in notes_seen["cli-v1.2.0"]
    assert "Standalone archives" in notes_seen["cli-v1.3.0"]
    assert "3" * 40 in notes_seen["cli-v1.3.0"]


def test_sync_releases_creates_tag_for_new_current_version():
    module = _load("sync-cli-releases.py")
    calls = []

    def fake_run(command, **kwargs):
        if command[:3] == ["gh", "release", "view"]:
            return subprocess.CompletedProcess(command, 1, "", "")
        if command[:3] == ["gh", "release", "create"]:
            calls.append(command)
            return subprocess.CompletedProcess(command, 0, "", "")
        raise AssertionError(command)

    created = module.sync_releases(
        repo="Sagar4173/ONYX",
        tags={},
        current_version="1.3.0",
        current_target="a" * 40,
        assets_dir=None,
        gh_command="gh",
        run=fake_run,
    )

    assert created == ["cli-v1.3.0"]
    command = calls[0]
    assert "--target" in command
    assert command[command.index("--target") + 1] == "a" * 40
    assert "--latest=true" in command
