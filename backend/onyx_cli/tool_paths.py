"""Resolve scanner executables without relying on the target repository PATH."""
from __future__ import annotations

import os
import sys
import sysconfig
from pathlib import Path
from typing import Optional

_WINDOWS_EXTENSIONS = (".exe", ".cmd", ".bat")


def _executable_names(name: str) -> tuple[str, ...]:
    if os.name == "nt":
        lower = name.lower()
        if lower.endswith(_WINDOWS_EXTENSIONS):
            return (name,)
        return tuple(name + ext for ext in _WINDOWS_EXTENSIONS)
    return (name,)


def _is_executable_file(path: Path) -> bool:
    try:
        if not path.is_file():
            return False
        if os.name == "nt":
            return True
        return os.access(path, os.X_OK)
    except OSError:
        return False


def bundled_tool_path(name: str) -> Optional[str]:
    """Return an executable installed in this application environment."""
    scripts = (
        Path(sys.executable).resolve().parent
        if getattr(sys, "frozen", False)
        else sysconfig.get_path("scripts")
    )
    if not scripts:
        return None
    root = Path(scripts)
    for filename in _executable_names(name):
        candidate = root / filename
        if _is_executable_file(candidate):
            return str(candidate.resolve())
    return None


def _iter_path_tools(name: str):
    """Yield executables from absolute PATH entries, never the working directory."""
    search_path = os.environ.get("PATH", "")
    entries = search_path.split(os.pathsep)
    for entry in entries:
        if not entry or not os.path.isabs(entry):
            continue
        root = Path(entry)
        for filename in _executable_names(name):
            candidate = root / filename
            if _is_executable_file(candidate):
                yield str(candidate.resolve())


def path_tool(name: str) -> Optional[str]:
    """Return an executable from absolute PATH entries, never the working directory."""
    return next(_iter_path_tools(name), None)


def resolve_tool(name: str) -> Optional[str]:
    """Prefer bundled executables, then managed tools, then absolute PATH entries.

    A path that lives inside the ONYX managed cache is only accepted when the
    pinned resolution logic recognizes it; this prevents stale or unstamped
    cache binaries from bypassing version checks when the cache happens to be
    on PATH.
    """
    bundled = bundled_tool_path(name)
    if bundled:
        return bundled
    try:
        from onyx_cli.tool_manager import (
            is_managed_cache_path,
            managed_tool_path,
        )

        managed = managed_tool_path(name)
        if managed:
            return managed
    except Exception:
        # Best-effort operation; a recoverable failure must not mask the primary result.
        managed_cache_check = None
    else:
        managed_cache_check = is_managed_cache_path

    for candidate in _iter_path_tools(name):
        if managed_cache_check is not None:
            try:
                if managed_cache_check(candidate):
                    continue
            except Exception:
                pass
        return candidate
    return None


def unavailable_tool_path(name: str) -> str:
    """Return an absolute non-existent path so scanners never search the target cwd."""
    scripts = sysconfig.get_path("scripts") or Path.home()
    return str(Path(scripts) / f"__onyx_missing_{name}__")
