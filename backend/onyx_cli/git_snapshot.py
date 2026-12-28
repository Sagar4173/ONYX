"""Exact Git snapshots for local scans and hooks.

Reads file bytes from Git objects (the index for staged scans and commit trees
for committed scans) so results never include uncommitted working-tree edits.
Stdlib only; scanner dependencies are not imported here.
"""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, Optional, Set, Tuple

from onyx_cli.tool_paths import path_tool

DEFAULT_SUPPRESSION_FILE = ".security-suppressions.yaml"
_REGULAR_MODES = frozenset({"100644", "100755"})


class SnapshotError(Exception):
    """A Git snapshot could not be materialized safely."""


@dataclass(frozen=True)
class GitSnapshot:
    files: Dict[str, bytes] = field(default_factory=dict)
    suppression: Optional[bytes] = None
    restricted: bool = True


def _git(
    root: Path,
    *args: str,
    input_bytes: Optional[bytes] = None,
    timeout: float = 120,
) -> subprocess.CompletedProcess[bytes]:
    git = path_tool("git")
    if git is None:
        raise SnapshotError("Git executable not found. Install Git and run onyx doctor.")
    try:
        return subprocess.run(
            [git, "-C", str(root), *args],
            input=input_bytes,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise SnapshotError("git executable not found") from exc
    except subprocess.TimeoutExpired as exc:
        raise SnapshotError("git command timed out") from exc


def _error_detail(result: subprocess.CompletedProcess[bytes]) -> str:
    raw = result.stderr or result.stdout or b""
    return raw.decode("utf-8", errors="replace").strip()[:300] or "unknown error"


def _validate_revision(rev: str) -> str:
    if not isinstance(rev, str):
        raise SnapshotError("Invalid Git revision")
    if (
        not rev
        or rev != rev.strip()
        or rev.startswith("-")
        or any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in rev)
    ):
        raise SnapshotError(f"Invalid Git revision: {rev!r}")
    return rev


def resolve_commit(root: str | Path, rev: str) -> str:
    """Resolve a revision to one full commit SHA."""
    cleaned = _validate_revision(rev)
    result = _git(
        Path(root),
        "rev-parse",
        "--verify",
        "--quiet",
        f"{cleaned}^{{commit}}",
    )
    if result.returncode != 0:
        raise SnapshotError(f"Commit not found: {cleaned}")
    value = result.stdout.decode("ascii", errors="replace").strip()
    if not value or any(ch not in "0123456789abcdef" for ch in value.lower()):
        raise SnapshotError(f"Commit not found: {cleaned}")
    return value


def _decode_path(raw: bytes) -> str:
    return os.fsdecode(raw)


def _parse_nul_paths(data: bytes) -> Set[str]:
    paths: Set[str] = set()
    for raw in data.split(b"\0"):
        if raw:
            paths.add(_decode_path(raw))
    return paths


def _parse_index_entries(root: Path) -> Dict[str, Tuple[str, str, str]]:
    result = _git(root, "ls-files", "--stage", "-z")
    if result.returncode != 0:
        raise SnapshotError(f"git ls-files failed: {_error_detail(result)}")
    entries: Dict[str, Tuple[str, str, str]] = {}
    for record in result.stdout.split(b"\0"):
        if not record:
            continue
        meta, separator, raw_path = record.partition(b"\t")
        if not separator:
            raise SnapshotError("Unexpected git index entry")
        parts = meta.decode("ascii", errors="replace").split()
        if len(parts) != 3:
            raise SnapshotError("Unexpected git index entry")
        mode, sha, stage = parts
        path = _decode_path(raw_path)
        if stage != "0":
            raise SnapshotError(
                f"Unmerged index entry for {path}; resolve conflicts first"
            )
        entries[path] = (mode, "blob", sha)
    return entries


def _tree_entries(root: Path, commit: str) -> Dict[str, Tuple[str, str, str]]:
    result = _git(root, "ls-tree", "-r", "-z", commit)
    if result.returncode != 0:
        raise SnapshotError(f"git ls-tree failed: {_error_detail(result)}")
    entries: Dict[str, Tuple[str, str, str]] = {}
    for record in result.stdout.split(b"\0"):
        if not record:
            continue
        meta, separator, raw_path = record.partition(b"\t")
        if not separator:
            raise SnapshotError("Unexpected git tree entry")
        parts = meta.decode("ascii", errors="replace").split()
        if len(parts) != 3:
            raise SnapshotError("Unexpected git tree entry")
        mode, obj_type, sha = parts
        entries[_decode_path(raw_path)] = (mode, obj_type, sha)
    return entries


def _read_blobs(root: Path, shas: Iterable[str]) -> Dict[str, bytes]:
    ordered = sorted({sha for sha in shas if sha})
    if not ordered:
        return {}
    payload = ("\n".join(ordered) + "\n").encode("ascii")
    result = _git(
        root,
        "cat-file",
        "--batch",
        input_bytes=payload,
        timeout=300,
    )
    if result.returncode != 0:
        raise SnapshotError(f"git cat-file failed: {_error_detail(result)}")
    data = result.stdout
    position = 0
    blobs: Dict[str, bytes] = {}
    for requested in ordered:
        newline = data.find(b"\n", position)
        if newline == -1:
            raise SnapshotError("Unexpected git cat-file response")
        header = data[position:newline].decode("utf-8", errors="replace")
        position = newline + 1
        parts = header.split()
        if len(parts) >= 2 and parts[1] == "missing":
            raise SnapshotError(f"Git object missing: {requested}")
        if len(parts) != 3 or parts[1] != "blob":
            raise SnapshotError("Unexpected git cat-file response")
        try:
            size = int(parts[2])
        except ValueError as exc:
            raise SnapshotError("Unexpected git cat-file response") from exc
        if size < 0 or position + size > len(data):
            raise SnapshotError("Truncated git cat-file response")
        blobs[requested] = data[position : position + size]
        position += size
        if position >= len(data) or data[position : position + 1] != b"\n":
            raise SnapshotError("Unexpected git cat-file response")
        position += 1
    return blobs


def _build_snapshot(
    root: Path,
    entries: Dict[str, Tuple[str, str, str]],
    selected_paths: Iterable[str],
    *,
    restricted: bool,
    suppression_file: str,
) -> GitSnapshot:
    file_shas: Dict[str, str] = {}
    for path in selected_paths:
        entry = entries.get(path)
        if entry is None:
            continue
        mode, obj_type, sha = entry
        if obj_type == "blob" and mode in _REGULAR_MODES:
            file_shas[path] = sha

    suppression_sha: Optional[str] = None
    suppression_entry = entries.get(suppression_file)
    if suppression_entry is not None:
        mode, obj_type, sha = suppression_entry
        if obj_type != "blob" or mode not in _REGULAR_MODES:
            raise SnapshotError(
                f"{suppression_file} must be a regular tracked file"
            )
        suppression_sha = sha

    wanted = set(file_shas.values())
    if suppression_sha is not None:
        wanted.add(suppression_sha)
    blobs = _read_blobs(root, wanted)
    files = {path: blobs[sha] for path, sha in sorted(file_shas.items())}
    suppression = blobs[suppression_sha] if suppression_sha is not None else None
    return GitSnapshot(
        files=files,
        suppression=suppression,
        restricted=restricted,
    )


def index_snapshot(
    root: str | Path,
    *,
    suppression_file: str = DEFAULT_SUPPRESSION_FILE,
) -> GitSnapshot:
    """Return exact staged index contents for added/modified/renamed paths."""
    root_path = Path(root)
    staged = _git(
        root_path,
        "diff",
        "--cached",
        "--name-only",
        "--diff-filter=ACMR",
        "-z",
        "--",
    )
    if staged.returncode != 0:
        raise SnapshotError(f"git diff --cached failed: {_error_detail(staged)}")
    selected = _parse_nul_paths(staged.stdout)
    entries = _parse_index_entries(root_path)
    return _build_snapshot(
        root_path,
        entries,
        selected,
        restricted=True,
        suppression_file=suppression_file,
    )


def commit_snapshot(
    root: str | Path,
    commit: str,
    base: Optional[str] = None,
    *,
    suppression_file: str = DEFAULT_SUPPRESSION_FILE,
) -> GitSnapshot:
    """Return an exact commit tree, optionally restricted to base..commit paths."""
    root_path = Path(root)
    head = resolve_commit(root_path, commit)
    base_sha: Optional[str] = None
    if base is not None:
        try:
            base_sha = resolve_commit(root_path, base)
        except SnapshotError as exc:
            raise SnapshotError(f"base commit not found: {base}") from exc

    entries = _tree_entries(root_path, head)
    if base_sha is not None:
        diff = _git(
            root_path,
            "diff",
            "--name-only",
            "--diff-filter=ACMR",
            "-z",
            base_sha,
            head,
            "--",
        )
        if diff.returncode != 0:
            raise SnapshotError(f"git diff failed: {_error_detail(diff)}")
        selected = _parse_nul_paths(diff.stdout)
        restricted = True
    else:
        selected = set(entries.keys())
        restricted = False
    return _build_snapshot(
        root_path,
        entries,
        selected,
        restricted=restricted,
        suppression_file=suppression_file,
    )


def new_branch_snapshot(
    root: str | Path,
    commit: str,
    *,
    suppression_file: str = DEFAULT_SUPPRESSION_FILE,
) -> GitSnapshot:
    """Return tip-tree contents for paths changed in commits not on remotes.

    Falls back to the full exact tip tree when Git cannot compute the
    not-on-remotes path set.
    """
    root_path = Path(root)
    head = resolve_commit(root_path, commit)
    log = _git(
        root_path,
        "log",
        "--format=",
        "--name-only",
        "-z",
        "--diff-filter=ACMR",
        head,
        "--not",
        "--remotes",
        "--",
    )
    if log.returncode != 0:
        return commit_snapshot(
            root_path,
            head,
            suppression_file=suppression_file,
        )
    selected = _parse_nul_paths(log.stdout)
    # A path with a newline could arrive with a leading separator depending on
    # Git formatting; names emitted by `--name-only -z` are NUL-delimited.
    selected = {path.strip("\n") for path in selected if path.strip("\n")}
    entries = _tree_entries(root_path, head)
    return _build_snapshot(
        root_path,
        entries,
        selected,
        restricted=True,
        suppression_file=suppression_file,
    )
