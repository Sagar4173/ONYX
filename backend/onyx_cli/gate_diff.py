"""Path normalization and changed-file detection for the PR gate."""
import hashlib
import os
from pathlib import Path
from typing import Dict, Optional, Set

IGNORED_DIRECTORIES = frozenset({
    ".git",
    "node_modules",
    "vendor",
    ".venv",
    "venv",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    "dist",
    "build",
    ".next",
    "target",
})


def normalize_relative_path(value: str, root: str | Path) -> Optional[str]:
    """Normalize a scanner path to a forward-slash path relative to ``root``.

    Returns None for empty paths, traversal attempts, and paths outside the
    clone root. Absolute paths are accepted only when they resolve inside root.
    """
    if not value:
        return None

    raw = str(value).replace("\\", "/").strip()
    if not raw:
        return None

    root_path = Path(root).resolve()
    candidate = Path(raw)
    if candidate.is_absolute():
        try:
            raw = candidate.resolve().relative_to(root_path).as_posix()
        except (OSError, ValueError):
            return None

    while raw.startswith("./"):
        raw = raw[2:]
    raw = raw.lstrip("/")

    parts = [part for part in raw.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        return None
    return "/".join(parts)


def hash_tree(root: str | Path) -> Dict[str, str]:
    """Return SHA-256 hashes for every regular file under ``root``.

    Ignored directories are not walked. Symlinks are skipped so a repository
    cannot make the gate hash files outside the clone root.
    """
    root_path = Path(root)
    if not root_path.is_dir():
        return {}

    hashes: Dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root_path):
        dirnames[:] = sorted(
            name for name in dirnames if name not in IGNORED_DIRECTORIES
        )
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if path.is_symlink() or not path.is_file():
                continue
            relative = path.relative_to(root_path).as_posix()
            digest = hashlib.sha256()
            try:
                with path.open("rb") as handle:
                    for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                        digest.update(chunk)
            except OSError:
                continue
            hashes[relative] = digest.hexdigest()
    return hashes


def detect_changed_files(
    base_root: str | Path,
    head_root: str | Path,
) -> Set[str]:
    """Return paths added, deleted, or modified between two working trees."""
    base_hashes = hash_tree(base_root)
    head_hashes = hash_tree(head_root)

    changed = {
        path for path, digest in base_hashes.items()
        if head_hashes.get(path) != digest
    }
    changed.update(path for path in head_hashes if path not in base_hashes)
    return changed
