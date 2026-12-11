"""Tests for path normalization and changed-file detection."""
from pathlib import Path

from services.gate.diff import (
    detect_changed_files,
    hash_tree,
    normalize_relative_path,
)


def _write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class TestNormalizeRelativePath:
    def test_relative_path(self, tmp_path):
        assert normalize_relative_path("src/app.py", tmp_path) == "src/app.py"

    def test_backslashes_and_leading_dot_slash(self, tmp_path):
        assert normalize_relative_path(".\\src\\app.py", tmp_path) == "src/app.py"

    def test_absolute_path_inside_root(self, tmp_path):
        target = _write(tmp_path, "src/app.py", "print(1)")
        assert normalize_relative_path(str(target), tmp_path) == "src/app.py"

    def test_absolute_path_outside_root(self, tmp_path):
        outside = tmp_path.parent / "outside_onyx_gate.py"
        outside.write_text("x", encoding="utf-8")
        assert normalize_relative_path(str(outside), tmp_path) is None

    def test_rejects_traversal(self, tmp_path):
        assert normalize_relative_path("../../etc/passwd", tmp_path) is None

    def test_rejects_empty(self, tmp_path):
        assert normalize_relative_path("", tmp_path) is None


class TestHashTree:
    def test_skips_ignored_directories(self, tmp_path):
        _write(tmp_path, "src/app.py", "print(1)")
        _write(tmp_path, "node_modules/pkg/index.js", "x")
        _write(tmp_path, ".git/config", "x")
        _write(tmp_path, "target/out.bin", "x")

        hashes = hash_tree(tmp_path)
        assert "src/app.py" in hashes
        assert not any(
            path.startswith(("node_modules/", ".git/", "target/"))
            for path in hashes
        )

    def test_missing_root_returns_empty_dict(self, tmp_path):
        assert hash_tree(tmp_path / "missing") == {}


class TestDetectChangedFiles:
    def test_detects_modified_added_and_deleted(self, tmp_path):
        base = tmp_path / "base"
        head = tmp_path / "head"
        _write(base, "same.py", "same")
        _write(head, "same.py", "same")
        _write(base, "changed.py", "old")
        _write(head, "changed.py", "new")
        _write(base, "deleted.py", "gone")
        _write(head, "added.py", "new")

        assert detect_changed_files(base, head) == {
            "changed.py",
            "deleted.py",
            "added.py",
        }

    def test_identical_trees_have_no_changes(self, tmp_path):
        base = tmp_path / "base"
        head = tmp_path / "head"
        _write(base, "app.py", "same")
        _write(head, "app.py", "same")
        assert detect_changed_files(base, head) == set()
