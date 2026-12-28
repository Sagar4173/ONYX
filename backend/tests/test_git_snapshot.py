"""Tests for exact Git snapshots used by local scans and hooks."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from onyx_cli import git_snapshot
from onyx_cli.git_snapshot import (
    GitSnapshot,
    SnapshotError,
    commit_snapshot,
    index_snapshot,
    new_branch_snapshot,
    resolve_commit,
)


@pytest.fixture(autouse=True)
def _isolate_git_discovery(monkeypatch, tmp_path):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))


def _git(root: Path, *args: str, input_text: str | None = None):
    git = shutil.which("git") or "git"
    return subprocess.run(
        [git, "-C", str(root), *args],
        input=input_text,
        capture_output=True,
        text=True,
        check=False,
    )


def _run_git(root: Path, *args: str) -> str:
    result = _git(root, *args)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def _init_repo(root: Path) -> None:
    if shutil.which("git") is None:
        pytest.skip("git is unavailable on this host")
    _run_git(root, "init", "-q")
    _run_git(root, "config", "user.name", "ONYX Test")
    _run_git(root, "config", "user.email", "onyx-test@example.com")


def _commit(root: Path, message: str = "commit") -> str:
    _run_git(root, "add", "-A")
    _run_git(root, "commit", "-q", "-m", message)
    return _run_git(root, "rev-parse", "HEAD")


class TestIndexSnapshot:
    def test_reads_exact_staged_blobs_not_working_tree(self, tmp_path):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        (tmp_path / "c.py").write_text("c = 1\n", encoding="utf-8")
        _commit(tmp_path)
        (tmp_path / "a.py").write_text("a = 2\n", encoding="utf-8")
        _run_git(tmp_path, "add", "a.py")
        # Unstaged edit after staging must not be used.
        (tmp_path / "a.py").write_text("a = 999\n", encoding="utf-8")
        (tmp_path / "b.py").write_text("b = staged\n", encoding="utf-8")
        _run_git(tmp_path, "add", "b.py")
        (tmp_path / "b.py").write_text("b = dirty\n", encoding="utf-8")
        (tmp_path / "c.py").unlink()
        _run_git(tmp_path, "add", "c.py")

        snapshot = index_snapshot(tmp_path)

        assert isinstance(snapshot, GitSnapshot)
        assert snapshot.files == {
            "a.py": b"a = 2\n",
            "b.py": b"b = staged\n",
        }
        assert snapshot.restricted is True

    def test_handles_unborn_head_and_binary_content(self, tmp_path):
        _init_repo(tmp_path)
        (tmp_path / "blob.bin").write_bytes(b"\x00\xffstaged\x01")
        _run_git(tmp_path, "add", "blob.bin")

        snapshot = index_snapshot(tmp_path)

        assert snapshot.files == {"blob.bin": b"\x00\xffstaged\x01"}

    def test_reads_suppression_file_from_index_not_working_tree(self, tmp_path):
        _init_repo(tmp_path)
        suppression = ".security-suppressions.yaml"
        (tmp_path / suppression).write_text(
            "suppressions:\n  - rule_id: old\n", encoding="utf-8"
        )
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        _commit(tmp_path)
        (tmp_path / "a.py").write_text("a = 2\n", encoding="utf-8")
        _run_git(tmp_path, "add", "a.py")
        (tmp_path / suppression).write_text(
            "suppressions:\n  - rule_id: dirty\n", encoding="utf-8"
        )

        snapshot = index_snapshot(tmp_path)

        assert snapshot.files == {"a.py": b"a = 2\n"}
        assert snapshot.suppression == b"suppressions:\n  - rule_id: old\n"

    def test_ignores_symlink_entries(self, tmp_path):
        _init_repo(tmp_path)
        try:
            (tmp_path / "target.py").write_text("x = 1\n", encoding="utf-8")
            (tmp_path / "link.py").symlink_to("target.py")
        except OSError:
            pytest.skip("symlinks are unavailable on this platform")
        _run_git(tmp_path, "add", "target.py", "link.py")

        snapshot = index_snapshot(tmp_path)

        assert snapshot.files == {"target.py": b"x = 1\n"}


class TestCommitSnapshot:
    def test_full_snapshot_uses_commit_tree_not_working_tree(self, tmp_path):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("one\n", encoding="utf-8")
        (tmp_path / "keep.py").write_text("keep\n", encoding="utf-8")
        _commit(tmp_path, "c1")
        (tmp_path / "a.py").write_text("two\n", encoding="utf-8")
        (tmp_path / "c.py").write_text("new\n", encoding="utf-8")
        (tmp_path / "keep.py").unlink()
        _commit(tmp_path, "c2")
        (tmp_path / "a.py").write_text("dirty\n", encoding="utf-8")
        (tmp_path / "untracked.py").write_text("dirty\n", encoding="utf-8")

        snapshot = commit_snapshot(tmp_path, "HEAD")

        assert snapshot.files == {"a.py": b"two\n", "c.py": b"new\n"}
        assert snapshot.restricted is False

    def test_range_snapshot_uses_changed_paths_from_tip_tree(self, tmp_path):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("one\n", encoding="utf-8")
        (tmp_path / "b.py").write_text("base\n", encoding="utf-8")
        base = _commit(tmp_path, "c1")
        (tmp_path / "a.py").write_text("two\n", encoding="utf-8")
        (tmp_path / "c.py").write_text("new\n", encoding="utf-8")
        (tmp_path / "b.py").unlink()
        _commit(tmp_path, "c2")
        (tmp_path / "a.py").write_text("dirty\n", encoding="utf-8")

        snapshot = commit_snapshot(tmp_path, "HEAD", base=base)

        assert snapshot.files == {"a.py": b"two\n", "c.py": b"new\n"}
        assert snapshot.restricted is True

    def test_uses_committed_suppression_file_not_dirty_working_tree(
        self, tmp_path
    ):
        _init_repo(tmp_path)
        (tmp_path / ".security-suppressions.yaml").write_text(
            "suppressions:\n  - rule_id: keep\n", encoding="utf-8"
        )
        (tmp_path / "a.py").write_text("one\n", encoding="utf-8")
        _commit(tmp_path)
        (tmp_path / ".security-suppressions.yaml").write_text(
            "suppressions: []\n", encoding="utf-8"
        )
        (tmp_path / "a.py").write_text("two\n", encoding="utf-8")
        _run_git(tmp_path, "add", "a.py")

        snapshot = commit_snapshot(tmp_path, "HEAD")

        assert snapshot.suppression == b"suppressions:\n  - rule_id: keep\n"

    def test_missing_base_raises_snapshot_error(self, tmp_path):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("one\n", encoding="utf-8")
        _commit(tmp_path)

        with pytest.raises(SnapshotError, match="base"):
            commit_snapshot(tmp_path, "HEAD", base="0" * 40)

    def test_resolve_commit_rejects_option_like_revision(self, tmp_path):
        _init_repo(tmp_path)
        with pytest.raises(SnapshotError):
            resolve_commit(tmp_path, "--help")

    def test_resolve_commit_returns_full_sha(self, tmp_path):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("one\n", encoding="utf-8")
        sha = _commit(tmp_path)

        assert resolve_commit(tmp_path, "HEAD") == sha


class TestNewBranchSnapshot:
    def test_uses_commits_not_on_remotes_and_tip_tree_contents(self, tmp_path):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("base\n", encoding="utf-8")
        (tmp_path / "b.py").write_text("unchanged\n", encoding="utf-8")
        base = _commit(tmp_path, "c1")
        _run_git(tmp_path, "update-ref", "refs/remotes/origin/main", base)
        (tmp_path / "a.py").write_text("branch\n", encoding="utf-8")
        (tmp_path / "new.py").write_text("new\n", encoding="utf-8")
        _commit(tmp_path, "c2")
        (tmp_path / "a.py").write_text("dirty\n", encoding="utf-8")

        snapshot = new_branch_snapshot(tmp_path, "HEAD")

        assert snapshot.files == {
            "a.py": b"branch\n",
            "new.py": b"new\n",
        }
        assert snapshot.restricted is True

    def test_new_branch_with_no_new_commits_is_empty(self, tmp_path):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("base\n", encoding="utf-8")
        head = _commit(tmp_path, "c1")
        _run_git(tmp_path, "update-ref", "refs/remotes/origin/main", head)

        snapshot = new_branch_snapshot(tmp_path, "HEAD")

        assert snapshot.files == {}
        assert snapshot.restricted is True
