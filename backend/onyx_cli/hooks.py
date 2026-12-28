"""Managed Git hooks for ONYX local scans.

Stdlib only. Generated hooks invoke the CLI with absolute interpreter/backend
paths so they work from any repository checkout. Existing foreign hooks are
backed up and chained per hook instead of being replaced.
"""
from __future__ import annotations

import importlib.util
import os
import shlex
import stat
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from onyx_cli.terminal import safe_text
from onyx_cli.tool_paths import path_tool

HOOK_NAMES = ("pre-commit", "pre-push")
HOOK_MARKERS = {
    "pre-commit": "# onyx-managed-pre-commit",
    "pre-push": "# onyx-managed-pre-push",
}
HOOK_MARKER = HOOK_MARKERS["pre-push"]
HOOK_NAME = "pre-push"
BACKUP_SUFFIX = ".onyx-backup"
SEVERITIES = ("critical", "high", "medium", "low", "info")
DEFAULT_FAIL_ON = "critical,high"
FAST_SCANNERS = ("detect-secrets", "gitleaks")
DEFAULT_PRE_COMMIT_SCANNERS = ",".join(FAST_SCANNERS)
GATE_SCANNERS = ("bandit", "detect-secrets", "gitleaks", "semgrep")
_SCANNER_ALIASES = {
    "detect-secrets": "detect-secrets",
    "detect_secrets": "detect-secrets",
    "gitleaks": "gitleaks",
    "git-leaks": "gitleaks",
    "git_leaks": "gitleaks",
    "semgrep": "semgrep",
    "bandit": "bandit",
}


class HookError(Exception):
    """An expected hook-management failure worth exit code 2."""


def _normalize_scanner_name(value: str) -> Optional[str]:
    key = str(value).strip().lower()
    if not key:
        return None
    return _SCANNER_ALIASES.get(key, key)


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    git = path_tool("git")
    if git is None:
        raise HookError("Git executable not found. Install Git and run onyx doctor.")
    try:
        return subprocess.run(
            [git, "-C", str(root), *args],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except FileNotFoundError as exc:
        raise HookError("git executable not found") from exc
    except subprocess.TimeoutExpired as exc:
        raise HookError("git command timed out") from exc


def _git_stdout(root: Path, *args: str) -> str:
    result = _git(root, *args)
    if result.returncode != 0:
        detail = (result.stderr or "").strip()[:300]
        raise HookError(f"git {' '.join(args)} failed: {detail or 'unknown error'}")
    return result.stdout.strip()


def repository_root(path: str | Path) -> Path:
    root = Path(path).resolve()
    if not root.exists():
        raise HookError(f"Path does not exist: {root}")
    result = _git(root, "rev-parse", "--is-inside-work-tree")
    if result.returncode != 0 or result.stdout.strip() != "true":
        raise HookError(f"Not inside a Git work tree: {root}")
    return Path(_git_stdout(root, "rev-parse", "--show-toplevel")).resolve()


def hooks_directory(root: Path) -> Path:
    try:
        value = _git_stdout(
            root,
            "rev-parse",
            "--path-format=absolute",
            "--git-path",
            "hooks",
        )
    except HookError:
        value = _git_stdout(root, "rev-parse", "--git-path", "hooks")
    path = Path(value)
    return path if path.is_absolute() else (root / path).resolve()


def validate_fail_on(value: str) -> str:
    cleaned = value.strip().lower()
    if cleaned == "none":
        return "none"
    severities = [item.strip() for item in cleaned.split(",") if item.strip()]
    if not severities:
        raise HookError("Invalid --fail-on value. Use severities or 'none'.")
    invalid = [item for item in severities if item not in SEVERITIES]
    if invalid:
        raise HookError(
            f"Invalid severity value(s): {', '.join(invalid)}. "
            f"Allowed: {', '.join(SEVERITIES)}"
        )
    return ",".join(dict.fromkeys(severities))


def validate_pre_commit_scanners(value: str) -> str:
    items = [item.strip() for item in str(value).split(",") if item.strip()]
    if not items:
        raise HookError(
            "Invalid --pre-commit-scanners value. Provide scanner names."
        )
    normalized: List[str] = []
    for item in items:
        name = _normalize_scanner_name(item)
        if name not in FAST_SCANNERS:
            raise HookError(
                f"Pre-commit hooks support only fast scanners: "
                f"{', '.join(FAST_SCANNERS)} (got {item!r})."
            )
        if name not in normalized:
            normalized.append(name)
    return ",".join(normalized)


def _runtime_setup(source_checkout: bool) -> tuple[List[str], str]:
    backend = Path(__file__).resolve().parent.parent.as_posix()
    python = Path(sys.executable).as_posix()
    if getattr(sys, "frozen", False):
        setup = [f"ONYX_BIN={shlex.quote(python)}"]
        runner = '"$ONYX_BIN"'
    elif source_checkout:
        setup = [
            f"ONYX_PYTHON={shlex.quote(python)}",
            f"ONYX_BACKEND={shlex.quote(backend)}",
            'export PYTHONPATH="$ONYX_BACKEND"',
        ]
        runner = '"$ONYX_PYTHON" -m cli.onyx'
    else:
        setup = [f"ONYX_PYTHON={shlex.quote(python)}"]
        runner = '"$ONYX_PYTHON" -I -m onyx_cli'
    return setup, runner


def _combine_status_lines(on_yx_var: str, backup_var: str) -> List[str]:
    return [
        f'if [ "${on_yx_var}" -ne 0 ] && [ "${backup_var}" -ne 0 ]; then',
        f'  if [ "${on_yx_var}" -eq 2 ] || [ "${backup_var}" -eq 2 ]; then',
        "    exit 2",
        "  fi",
        f'  exit "${on_yx_var}"',
        "fi",
        f'if [ "${on_yx_var}" -ne 0 ]; then',
        f'  exit "${on_yx_var}"',
        "fi",
        f'exit "${backup_var}"',
    ]


def build_hook(
    hook_name: str,
    fail_on: str = DEFAULT_FAIL_ON,
    allow_scan_errors: bool = False,
    *,
    source_checkout: bool = True,
    allow_incomplete: bool = False,
    pre_commit_scanners: str = DEFAULT_PRE_COMMIT_SCANNERS,
) -> str:
    if hook_name not in HOOK_MARKERS:
        raise HookError(f"Unknown hook: {hook_name}")
    setup, runner = _runtime_setup(source_checkout)
    flags = f"--fail-on {validate_fail_on(fail_on)}"
    if allow_scan_errors:
        flags += " --allow-scan-errors"
    if allow_incomplete:
        flags += " --allow-incomplete"
    if hook_name == "pre-commit":
        scanners = validate_pre_commit_scanners(pre_commit_scanners)
        flags += f" --pre-commit-scanners {scanners}"

    lines = [
        "#!/bin/sh",
        HOOK_MARKERS[hook_name],
        "# Generated by ONYX. Remove with `onyx hooks uninstall`.",
        "set -u",
        *setup,
        f"ONYX_FLAGS={shlex.quote(flags)}",
        'REPO_ROOT=$(git rev-parse --show-toplevel) || exit 2',
        'HOOK_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)',
        f'CHAINED_HOOK="$HOOK_DIR/{hook_name}{BACKUP_SUFFIX}"',
    ]
    if hook_name == "pre-push":
        lines.extend(
            [
                'ONYX_INPUT=$(mktemp "${TMPDIR:-/tmp}/onyx-hook.XXXXXX") || exit 2',
                "trap 'rm -f \"$ONYX_INPUT\"' 0 HUP INT TERM",
                'cat > "$ONYX_INPUT"',
            ]
        )
    lines.append("ONYX_STATUS=0")
    if hook_name == "pre-push":
        lines.append(
            f"{runner} hooks run pre-push --path \"$REPO_ROOT\" "
            '$ONYX_FLAGS < "$ONYX_INPUT" || ONYX_STATUS=$?'
        )
    else:
        lines.append(
            f"{runner} hooks run pre-commit --path \"$REPO_ROOT\" "
            "$ONYX_FLAGS || ONYX_STATUS=$?"
        )
    lines.append("BACKUP_STATUS=0")
    lines.extend(
        [
            'if [ -x "$CHAINED_HOOK" ] && [ ! -d "$CHAINED_HOOK" ]; then',
        ]
    )
    if hook_name == "pre-push":
        lines.append(
            '  "$CHAINED_HOOK" "$@" < "$ONYX_INPUT" || BACKUP_STATUS=$?'
        )
    else:
        lines.append('  "$CHAINED_HOOK" "$@" || BACKUP_STATUS=$?')
    lines.append("fi")
    lines.extend(_combine_status_lines("ONYX_STATUS", "BACKUP_STATUS"))
    lines.append("")
    return "\n".join(lines)


def build_pre_push_hook(
    fail_on: str = DEFAULT_FAIL_ON,
    allow_scan_errors: bool = False,
    *,
    source_checkout: bool = True,
    allow_incomplete: bool = False,
) -> str:
    return build_hook(
        "pre-push",
        fail_on,
        allow_scan_errors,
        source_checkout=source_checkout,
        allow_incomplete=allow_incomplete,
    )


def build_pre_commit_hook(
    fail_on: str = DEFAULT_FAIL_ON,
    allow_scan_errors: bool = False,
    *,
    source_checkout: bool = True,
    allow_incomplete: bool = False,
    pre_commit_scanners: str = DEFAULT_PRE_COMMIT_SCANNERS,
) -> str:
    return build_hook(
        "pre-commit",
        fail_on,
        allow_scan_errors,
        source_checkout=source_checkout,
        allow_incomplete=allow_incomplete,
        pre_commit_scanners=pre_commit_scanners,
    )


def _executable_works(path: str) -> bool:
    try:
        completed = subprocess.run(
            [path, "--version"],
            capture_output=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return completed.returncode == 0


def _missing_scanners(scanners: Sequence[str]) -> List[str]:
    """Return requested hook scanners whose executables/modules are unavailable."""
    from onyx_cli.tool_manager import configure_environment
    from onyx_cli.tool_paths import resolve_tool

    try:
        configure_environment()
    except Exception:
        pass
    missing: List[str] = []
    for scanner in scanners:
        name = _normalize_scanner_name(scanner) or str(scanner)
        if name == "detect-secrets":
            try:
                available = importlib.util.find_spec("detect_secrets") is not None
            except (ImportError, ValueError):
                available = False
        elif name in ("bandit", "gitleaks", "semgrep"):
            executable = resolve_tool(name)
            available = bool(executable) and _executable_works(executable)
        else:
            available = False
        if not available:
            missing.append(name)
    return missing


def preflight_hook_scanners(
    scanners: Sequence[str],
    *,
    allow_incomplete: bool = False,
    auto_install: bool = True,
) -> List[str]:
    """Check (and when allowed, provision) scanners before installing hooks."""
    unique = list(
        dict.fromkeys(
            name
            for name in (_normalize_scanner_name(item) for item in scanners)
            if name
        )
    )
    missing = _missing_scanners(unique)
    if missing and auto_install:
        try:
            from onyx_cli.tool_manager import (
                ensure_tools_for_scanners,
                install_disabled,
            )

            if not install_disabled():
                ensure_tools_for_scanners(missing, auto_install=True)
        except Exception:
            pass
        missing = _missing_scanners(unique)
    if not missing:
        return []
    detail = ", ".join(missing)
    if not allow_incomplete:
        installable = [
            name for name in missing if name in ("gitleaks", "semgrep")
        ]
        hint = (
            f" Run `onyx scanners install {', '.join(installable)}`."
            if installable
            else ""
        )
        raise HookError(
            f"Missing hook scanner(s): {detail}.{hint} "
            "Reinstall with --allow-incomplete to keep scanning without them."
        )
    return [
        f"hook scanner(s) unavailable: {detail} (allowed by --allow-incomplete)"
    ]


def _backup_path(hook_path: Path) -> Path:
    return hook_path.with_name(f"{hook_path.name}{BACKUP_SUFFIX}")


def _lexists(path: Path) -> bool:
    return os.path.lexists(str(path))


def _read_existing(path: Path) -> Optional[str]:
    if path.is_symlink():
        return None
    if not path.exists():
        return None
    if not path.is_file():
        raise HookError(f"Hook path is not a regular file: {path}")
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise HookError(f"Could not read existing hook: {exc}") from exc


def _write_hook(path: Path, content: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(
            prefix=f".{path.name}.onyx-", dir=str(path.parent)
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(temporary, stat.S_IRWXU)
            os.replace(temporary, path)
        except BaseException:
            try:
                os.unlink(temporary)
            except OSError:
                # Malformed or unavailable input; ignore this recoverable error and continue.
                pass
            raise
    except OSError as exc:
        raise HookError(f"Could not write hook: {exc}") from exc


def install_hook(
    path: str | Path = ".",
    fail_on: str = DEFAULT_FAIL_ON,
    allow_scan_errors: bool = False,
    force: bool = False,
    *,
    source_checkout: bool = True,
    allow_incomplete: bool = False,
    pre_commit: bool = True,
    pre_push: bool = True,
    pre_commit_scanners: str = DEFAULT_PRE_COMMIT_SCANNERS,
) -> Dict[str, Any]:
    root = repository_root(path)
    if not pre_commit and not pre_push:
        raise HookError(
            "At least one hook must be enabled (pre-commit or pre-push)."
        )
    validated_fail_on = validate_fail_on(fail_on)
    validated_pre_commit_scanners = validate_pre_commit_scanners(
        pre_commit_scanners
    )
    enabled = []
    if pre_commit:
        enabled.append("pre-commit")
    if pre_push:
        enabled.append("pre-push")

    required_scanners: List[str] = []
    if pre_commit:
        required_scanners.extend(validated_pre_commit_scanners.split(","))
    if pre_push:
        required_scanners.extend(GATE_SCANNERS)
    warnings = preflight_hook_scanners(
        required_scanners, allow_incomplete=allow_incomplete
    )

    hook_dir = hooks_directory(root)
    hook_results: Dict[str, Dict[str, Any]] = {}
    for hook_name in enabled:
        hook_path = hook_dir / hook_name
        backup = _backup_path(hook_path)
        content = build_hook(
            hook_name,
            validated_fail_on,
            allow_scan_errors,
            source_checkout=source_checkout,
            allow_incomplete=allow_incomplete,
            pre_commit_scanners=validated_pre_commit_scanners,
        )
        has_active = _lexists(hook_path)
        active_managed = False
        if has_active:
            existing = _read_existing(hook_path)
            active_managed = (
                existing is not None
                and HOOK_MARKERS[hook_name] in existing
            )
        backup_exists = _lexists(backup)
        replaced = has_active
        moved_original = False
        if has_active and not active_managed:
            if backup_exists:
                if not force:
                    raise HookError(
                        f"Cannot chain existing {hook_name} hook because "
                        f"backup already exists: {backup}. Remove it or "
                        "re-run with --force."
                    )
                try:
                    backup.unlink()
                except OSError as exc:
                    raise HookError(
                        f"Could not replace existing hook backup: {exc}"
                    ) from exc
                backup_exists = False
            try:
                os.replace(hook_path, backup)
            except OSError as exc:
                raise HookError(
                    f"Could not back up existing hook {hook_path}: {exc}"
                ) from exc
            moved_original = True
            backup_exists = True
        try:
            _write_hook(hook_path, content)
        except BaseException:
            if moved_original:
                try:
                    if _lexists(backup) and not _lexists(hook_path):
                        os.replace(backup, hook_path)
                except OSError:
                    pass
            raise
        hook_results[hook_name] = {
            "path": str(hook_path),
            "backup": str(backup),
            "installed": True,
            "replaced": replaced,
            "chained": bool(backup_exists),
        }

    primary = hook_results.get("pre-push") or next(
        iter(hook_results.values())
    )
    return {
        "path": primary["path"],
        "repository": str(root),
        "replaced": any(
            entry["replaced"] for entry in hook_results.values()
        ),
        "chained": any(entry["chained"] for entry in hook_results.values()),
        "hooks": hook_results,
        "warnings": warnings,
    }


def uninstall_hook(path: str | Path = ".") -> Dict[str, Any]:
    root = repository_root(path)
    hook_dir = hooks_directory(root)
    managed: Dict[str, bool] = {}
    foreign: Dict[str, bool] = {}
    for hook_name in HOOK_NAMES:
        hook_path = hook_dir / hook_name
        existing = _read_existing(hook_path)
        managed[hook_name] = (
            existing is not None and HOOK_MARKERS[hook_name] in existing
        )
        foreign[hook_name] = _lexists(hook_path) and not managed[hook_name]

    if not any(managed.values()) and any(foreign.values()):
        hook_name = next(name for name, value in foreign.items() if value)
        raise HookError(
            f"{hook_dir / hook_name} is not managed by ONYX; refusing to remove it."
        )

    hook_results: Dict[str, Dict[str, Any]] = {}
    any_removed = False
    any_restored = False
    for hook_name in HOOK_NAMES:
        hook_path = hook_dir / hook_name
        backup = _backup_path(hook_path)
        entry: Dict[str, Any] = {
            "path": str(hook_path),
            "backup": str(backup),
            "removed": False,
            "restored": False,
        }
        if managed[hook_name]:
            try:
                hook_path.unlink()
            except OSError as exc:
                raise HookError(f"Could not remove hook: {exc}") from exc
            entry["removed"] = True
            any_removed = True
            if _lexists(backup):
                try:
                    os.replace(backup, hook_path)
                except OSError as exc:
                    raise HookError(
                        f"Removed managed hook but could not restore backup "
                        f"{backup}: {exc}"
                    ) from exc
                entry["restored"] = True
                any_restored = True
        hook_results[hook_name] = entry

    return {
        "path": hook_results["pre-push"]["path"],
        "removed": any_removed,
        "restored": any_restored,
        "hooks": hook_results,
    }


def hook_status(path: str | Path = ".") -> Dict[str, Any]:
    root = repository_root(path)
    hook_dir = hooks_directory(root)
    hook_results: Dict[str, Dict[str, Any]] = {}
    any_installed = False
    any_foreign = False
    for hook_name in HOOK_NAMES:
        hook_path = hook_dir / hook_name
        existing = _read_existing(hook_path)
        installed = (
            existing is not None and HOOK_MARKERS[hook_name] in existing
        )
        foreign = _lexists(hook_path) and not installed
        backup = _backup_path(hook_path)
        chained = installed and _lexists(backup)
        hook_results[hook_name] = {
            "path": str(hook_path),
            "installed": installed,
            "foreign": foreign,
            "chained": chained,
            "backup": str(backup),
        }
        any_installed = any_installed or installed
        any_foreign = any_foreign or foreign
    return {
        "path": hook_results["pre-push"]["path"],
        "installed": any_installed,
        "foreign": any_foreign,
        "hooks": hook_results,
    }


def _fail_on_values(validated: str) -> List[str]:
    if validated == "none":
        return []
    return validated.split(",")


@dataclass(frozen=True)
class PushRef:
    local_ref: str
    local_sha: str
    remote_ref: str
    remote_sha: str


_HEX_CHARS = frozenset("0123456789abcdefABCDEF")
_REF_INVALID_CHARS = frozenset(" ~^:?*[\\")


def _validate_sha(value: str, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) not in (40, 64)
        or any(ch not in _HEX_CHARS for ch in value)
    ):
        raise HookError(f"Invalid {label} SHA in pre-push input")
    return value.lower()


def _validate_ref(value: str, label: str) -> str:
    if (
        not isinstance(value, str)
        or not value.startswith("refs/")
        or len(value) > 1024
        or any(
            ch in _REF_INVALID_CHARS
            or ord(ch) < 32
            or ord(ch) == 127
            for ch in value
        )
        or ".." in value
        or "@{" in value
        or "//" in value
        or value.endswith("/")
        or value.endswith(".lock")
    ):
        raise HookError(f"Invalid {label} ref in pre-push input")
    return value


def _is_zero_sha(value: str) -> bool:
    return bool(value) and set(value) == {"0"}


def parse_pre_push_input(text: str) -> List[PushRef]:
    """Parse and validate git's pre-push stdin ref lines."""
    refs: List[PushRef] = []
    for line_number, raw_line in enumerate(str(text).splitlines(), start=1):
        if not raw_line.strip():
            continue
        parts = raw_line.split()
        if len(parts) != 4:
            raise HookError(
                f"Malformed pre-push line {line_number}: expected 4 fields"
            )
        local_ref, local_sha, remote_ref, remote_sha = parts
        refs.append(
            PushRef(
                local_ref=_validate_ref(local_ref, "local"),
                local_sha=_validate_sha(local_sha, "local"),
                remote_ref=_validate_ref(remote_ref, "remote"),
                remote_sha=_validate_sha(remote_sha, "remote"),
            )
        )
    return refs


def _worst_exit(current: int, other: int) -> int:
    if current == 2 or other == 2:
        return 2
    if current != 0 or other != 0:
        return 1
    return 0


def run_pre_commit_hook(
    path: str | Path = ".",
    *,
    fail_on: str = DEFAULT_FAIL_ON,
    allow_scan_errors: bool = False,
    allow_incomplete: bool = False,
    scanners: str = DEFAULT_PRE_COMMIT_SCANNERS,
) -> int:
    """Scan the exact staged index snapshot with fast secret scanners."""
    root = repository_root(path)
    validated_fail_on = validate_fail_on(fail_on)
    validated_scanners = validate_pre_commit_scanners(scanners)
    from onyx_cli import scan as local_scan

    try:
        result = local_scan.run_local_scan(
            root,
            staged=True,
            fail_on=_fail_on_values(validated_fail_on),
            fail_on_scan_error=not allow_scan_errors,
            scanners=validated_scanners.split(","),
            profile="gate",
            auto_install=False,
            allow_incomplete=allow_incomplete,
        )
    except local_scan.LocalScanError as exc:
        raise HookError(str(exc)) from exc
    local_scan.print_result(result)
    return result.exit_code


def run_pre_push_hook(
    path: str | Path = ".",
    *,
    stdin: Any = None,
    fail_on: str = DEFAULT_FAIL_ON,
    allow_scan_errors: bool = False,
    allow_incomplete: bool = False,
) -> int:
    """Scan exact commit snapshots for every non-deleted ref being pushed."""
    root = repository_root(path)
    validated_fail_on = validate_fail_on(fail_on)
    stream = sys.stdin if stdin is None else stdin
    try:
        raw_input = stream.read()
    except OSError as exc:
        raise HookError(f"Could not read pre-push input: {exc}") from exc
    refs = parse_pre_push_input(raw_input)

    from onyx_cli import scan as local_scan
    from onyx_cli.git_snapshot import (
        SnapshotError,
        commit_snapshot,
        new_branch_snapshot,
        resolve_commit,
    )

    exit_code = 0
    cache: Dict[tuple, int] = {}
    for ref in refs:
        if _is_zero_sha(ref.local_sha):
            continue
        try:
            commit = resolve_commit(root, ref.local_sha)
        except SnapshotError as exc:
            raise HookError(f"Could not resolve pushed commit: {exc}") from exc

        remote_zero = _is_zero_sha(ref.remote_sha)
        base_commit: Optional[str] = None
        if not remote_zero:
            try:
                base_commit = resolve_commit(root, ref.remote_sha)
            except SnapshotError:
                base_commit = None
        snapshot_mode_key = (
            "new" if remote_zero else ("range" if base_commit else "full")
        )
        cache_key = (commit, snapshot_mode_key, base_commit)
        if cache_key in cache:
            exit_code = _worst_exit(exit_code, cache[cache_key])
            continue
        try:
            if remote_zero:
                snapshot = new_branch_snapshot(root, commit)
            elif base_commit is not None:
                snapshot = commit_snapshot(root, commit, base=base_commit)
            else:
                snapshot = commit_snapshot(root, commit)
        except SnapshotError as exc:
            raise HookError(f"Could not prepare push snapshot: {exc}") from exc
        if not snapshot.files:
            cache[cache_key] = 0
            continue
        try:
            result = local_scan.run_local_scan(
                root,
                fail_on=_fail_on_values(validated_fail_on),
                fail_on_scan_error=not allow_scan_errors,
                scanners=None,
                profile="gate",
                auto_install=False,
                allow_incomplete=allow_incomplete,
                snapshot_files=snapshot.files,
                snapshot_suppression=snapshot.suppression,
            )
        except local_scan.LocalScanError as exc:
            raise HookError(str(exc)) from exc
        local_scan.print_result(result)
        cache[cache_key] = result.exit_code
        exit_code = _worst_exit(exit_code, result.exit_code)
    return exit_code


def run_hooks_command(args: Any, *, source_checkout: bool = True) -> int:
    try:
        command = getattr(args, "hooks_command", None)
        if command == "install":
            result = install_hook(
                path=getattr(args, "path", "."),
                fail_on=getattr(args, "fail_on", DEFAULT_FAIL_ON),
                allow_scan_errors=bool(
                    getattr(args, "allow_scan_errors", False)
                ),
                force=bool(getattr(args, "force", False)),
                source_checkout=source_checkout,
                allow_incomplete=bool(
                    getattr(args, "allow_incomplete", False)
                ),
                pre_commit=bool(getattr(args, "pre_commit", True)),
                pre_push=bool(getattr(args, "pre_push", True)),
                pre_commit_scanners=getattr(
                    args,
                    "pre_commit_scanners",
                    DEFAULT_PRE_COMMIT_SCANNERS,
                ),
            )
            for warning in result.get("warnings", []):
                print(f"WARNING: {warning}", file=sys.stderr)
            for hook_name, entry in result["hooks"].items():
                action = "replaced" if entry["replaced"] else "installed"
                suffix = (
                    " (chained existing hook)"
                    if entry["chained"]
                    else ""
                )
                print(
                    f"ONYX {hook_name} hook {action}: "
                    f"{entry['path']}{suffix}"
                )
            return 0
        if command == "uninstall":
            result = uninstall_hook(path=getattr(args, "path", "."))
            printed = False
            for hook_name, entry in result["hooks"].items():
                if entry["removed"]:
                    print(
                        f"ONYX {hook_name} hook removed: {entry['path']}"
                    )
                    printed = True
                if entry["restored"]:
                    print(
                        f"Existing {hook_name} hook restored: {entry['path']}"
                    )
                    printed = True
            if not printed:
                root = repository_root(getattr(args, "path", "."))
                print(
                    f"No ONYX hooks installed at {hooks_directory(root)}"
                )
            return 0
        if command == "status":
            result = hook_status(path=getattr(args, "path", "."))
            for hook_name, entry in result["hooks"].items():
                if entry["installed"]:
                    suffix = (
                        " (chained existing hook)"
                        if entry["chained"]
                        else ""
                    )
                    print(
                        f"ONYX {hook_name} hook installed: "
                        f"{entry['path']}{suffix}"
                    )
                elif entry["foreign"]:
                    print(
                        f"Foreign {hook_name} hook is present: "
                        f"{entry['path']}"
                    )
                else:
                    print(
                        f"ONYX {hook_name} hook not installed: "
                        f"{entry['path']}"
                    )
            if result["installed"] and not result["foreign"]:
                return 0
            return 1
        if command == "run":
            hook_name = getattr(
                args, "hook_name", getattr(args, "hook", None)
            )
            fail_on = getattr(args, "fail_on", DEFAULT_FAIL_ON)
            allow_scan_errors = bool(
                getattr(args, "allow_scan_errors", False)
            )
            allow_incomplete = bool(
                getattr(args, "allow_incomplete", False)
            )
            if hook_name == "pre-commit":
                scanners = (
                    getattr(args, "scanners", None)
                    or getattr(args, "pre_commit_scanners", None)
                    or DEFAULT_PRE_COMMIT_SCANNERS
                )
                return run_pre_commit_hook(
                    path=getattr(args, "path", "."),
                    fail_on=fail_on,
                    allow_scan_errors=allow_scan_errors,
                    allow_incomplete=allow_incomplete,
                    scanners=scanners,
                )
            if hook_name == "pre-push":
                return run_pre_push_hook(
                    path=getattr(args, "path", "."),
                    fail_on=fail_on,
                    allow_scan_errors=allow_scan_errors,
                    allow_incomplete=allow_incomplete,
                )
            raise HookError("Unknown hook name")
        raise HookError("Unknown hooks command")
    except HookError as exc:
        print(f"ONYX hooks error: {safe_text(exc)}", file=sys.stderr)
        return 2
