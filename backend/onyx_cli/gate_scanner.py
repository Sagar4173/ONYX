"""Gate-profile scanner execution with suppressions and deduplication."""
import asyncio
import errno
import inspect
import json
import logging
import os
import shutil
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import yaml

from onyx_cli.finding_keys import dedupe_findings
from onyx_cli.gate_diff import normalize_relative_path
from onyx_cli.scanning.base.config import ScanConfig
from onyx_cli.scanning.base.models import Finding
from onyx_cli.scanning.engine.suppression import SuppressionEngine
from onyx_cli.scanning.scanners.bandit_scanner import BanditScanner
from onyx_cli.scanning.scanners.base_scanner import BaseScanner
from onyx_cli.scanning.scanners.detect_secrets_scanner import DetectSecretsScanner
from onyx_cli.scanning.scanners.gitleaks_scanner import GitLeaksScanner
from onyx_cli.scanning.scanners.semgrep_scanner import SemgrepScanner
from onyx_cli.scrub import scrub_text

logger = logging.getLogger(__name__)

_AVAILABILITY_TIMEOUT_SECONDS = 30
_SUPPRESSION_TIMEOUT_SECONDS = 30
_MAX_SUPPRESSION_BYTES = 1_000_000

# Repository-controlled scanner configuration must not narrow any profile.
# Files are moved out of the scanned trees into a temporary quarantine directory
# before scanning and restored afterwards; a missing config file is inert to
# the scanner that would otherwise load it. `.sops.yaml`/`.sops.yml` are
# intentionally not quarantined because the SOPS scanner validates them.
_QUARANTINE_FILES = (
    ".bandit",
    ".checkov.yaml",
    ".checkov.yml",
    ".gitleaks.toml",
    ".gitleaksignore",
    ".semgrepignore",
    ".trivyignore",
    ".trivyignore.yaml",
    "trivy-secret.yaml",
    "trivy.yaml",
)
_QUARANTINE_DIR_PREFIX = "onyx-gate-quarantine-"

# Keep scanner traversal aligned with gate change scoping. These are server-side
# exclusions, not values a pull request can edit.
GATE_EXCLUDE_PATTERNS = (
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "site-packages",
    "vendor",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    ".nox",
    ".cache",
    ".vite",
    "dist",
    "build",
    "coverage",
    "htmlcov",
    "test-results",
    "playwright-report",
    "storybook-static",
    ".next",
    ".nuxt",
    "target",
    ".playwright-mcp",
    ".superpowers",
    "uploads",
    "scan-results",
    "security-reports",
    "temp",
)
_GATE_EXCLUDE_PATTERNS = GATE_EXCLUDE_PATTERNS


@dataclass
class GateScanOutcome:
    findings: List[Finding] = field(default_factory=list)
    scanners_used: List[str] = field(default_factory=list)
    scanners_skipped: List[str] = field(default_factory=list)
    scanner_errors: List[str] = field(default_factory=list)
    scan_root: Optional[str] = None
    skip_reasons: Dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class GateScanOptions:
    """Runtime options for the gate scanner profile.

    Explicit options keep local CLI scans independent of server settings while
    the hosted gate can still supply its configured timeout and rule pack.
    """

    # Full-profile local scans include CodeQL, whose database creation and
    # analysis budgets (600s + 900s) exceed a 10-minute outer wait on Windows.
    timeout_seconds: int = 1200
    semgrep_rules: str = "p/ci"
    bandit_path: str = "bandit"
    semgrep_path: str = "semgrep"
    gitleaks_path: str = "gitleaks"


DEFAULT_GATE_SCAN_OPTIONS = GateScanOptions()


def build_gate_scan_config(
    options: GateScanOptions = DEFAULT_GATE_SCAN_OPTIONS,
) -> ScanConfig:
    """Build the fixed gate profile configuration."""
    return ScanConfig(
        scan_timeout=options.timeout_seconds,
        semgrep_timeout=options.timeout_seconds,
        sast_exclude_patterns=list(_GATE_EXCLUDE_PATTERNS),
        bandit_path=options.bandit_path,
        semgrep_path=options.semgrep_path,
        gitleaks_path=options.gitleaks_path,
    )


def build_gate_scanners(
    options: GateScanOptions = DEFAULT_GATE_SCAN_OPTIONS,
) -> Dict[str, BaseScanner]:
    """Instantiate the v1 gate scanner profile."""
    config = build_gate_scan_config(options)
    return {
        "bandit": BanditScanner(config),
        "detect-secrets": DetectSecretsScanner(config),
        "gitleaks": GitLeaksScanner(config),
        "semgrep": SemgrepScanner(config),
    }


def _scanner_kwargs(
    name: str,
    options: GateScanOptions = DEFAULT_GATE_SCAN_OPTIONS,
) -> Dict[str, object]:
    if name == "semgrep":
        return {
            "rules": options.semgrep_rules,
            "disable_nosem": True,
            "no_git_ignore": True,
            "strict": True,
        }
    if name == "gitleaks":
        return {
            "no_git": True,
            "ignore_gitleaks_allow": True,
            "strict": True,
        }
    if name == "bandit":
        return {"ignore_nosec": True, "strict": True}
    if name == "detect-secrets":
        return {"disable_inline_allowlist": True}
    return {}


def _is_cross_device_error(exc: OSError) -> bool:
    return (
        getattr(exc, "errno", None) == getattr(errno, "EXDEV", 18)
        or getattr(exc, "winerror", None) == 17
    )


def _move_to_quarantine(source: Path, destination: Path) -> None:
    """Move a config file or symlink to the quarantine directory."""
    try:
        os.replace(source, destination)
        return
    except OSError as exc:
        if not _is_cross_device_error(exc):
            raise
    if source.is_symlink():
        link_target = os.readlink(source)
        try:
            os.symlink(
                link_target,
                destination,
                target_is_directory=source.is_dir(),
            )
        except OSError:
            os.symlink(link_target, destination)
        try:
            os.unlink(source)
        except OSError:
            try:
                os.unlink(destination)
            except OSError:
                # Malformed or unavailable input; ignore this recoverable error and continue.
                pass
            raise
        return
    shutil.copy2(source, destination)
    try:
        os.unlink(source)
    except OSError:
        try:
            destination.unlink()
        except OSError:
            # Malformed or unavailable input; ignore this recoverable error and continue.
            pass
        raise


def _restore_from_quarantine(quarantined: Path, original: Path) -> None:
    """Restore one quarantined config file or symlink."""
    try:
        os.replace(quarantined, original)
        return
    except OSError as exc:
        if not _is_cross_device_error(exc):
            raise
    if quarantined.is_symlink():
        link_target = os.readlink(quarantined)
        try:
            os.symlink(
                link_target,
                original,
                target_is_directory=quarantined.is_dir(),
            )
        except OSError:
            os.symlink(link_target, original)
        quarantine_removed = quarantined
        os.unlink(quarantine_removed)
        return
    shutil.copy2(quarantined, original)
    quarantined.unlink()


def _cleanup_quarantine_directory(directory: Path) -> None:
    if not directory.name.startswith(_QUARANTINE_DIR_PREFIX):
        return
    try:
        directory.rmdir()
    except OSError:
        # Malformed or unavailable input; ignore this recoverable error and continue.
        pass


def _quarantine_repo_config(
    root: Path, skip: Optional[Path] = None
) -> List[Tuple[Path, Path]]:
    """Neutralize repo-supplied scanner config for the duration of the scan.

    Scanner config can live at the repository root or in nested directories
    (for example Semgrep v2 reads every `.semgrepignore` and Bandit discovers
    nested `.bandit` files). Walk the tree without following directory
    symlinks and skip the optional disposable mirror, which is quarantined
    separately. Files are moved outside the scanned tree into a temporary
    quarantine directory, so scanners cannot read the renamed content and no
    quarantine artifacts remain inside the repository. A failure here must
    abort the scan rather than leave an ignore file active that could hide
    findings. Already-moved files are restored before raising. Returns the
    moved pairs so the caller can restore them afterwards; the gate service
    scans disposable clones, but local CLI scans run on a live tree.
    """
    moved: List[Tuple[Path, Path]] = []
    quarantine_dir = Path(
        tempfile.mkdtemp(prefix=_QUARANTINE_DIR_PREFIX)
    )
    skip_resolved = skip.resolve() if skip is not None else None
    try:
        for current, dirs, _files in os.walk(
            root, topdown=True, followlinks=False
        ):
            current_path = Path(current)
            dirs[:] = [
                directory
                for directory in dirs
                if directory not in GATE_EXCLUDE_PATTERNS
                and (
                    skip_resolved is None
                    or (current_path / directory).resolve() != skip_resolved
                )
            ]
            for name in _QUARANTINE_FILES:
                path = current_path / name
                if not (path.is_file() or path.is_symlink()):
                    continue
                target = quarantine_dir / (
                    f"{uuid.uuid4().hex}-{name.lstrip('.')}"
                )
                try:
                    _move_to_quarantine(path, target)
                except OSError as exc:
                    relative = path.relative_to(root).as_posix()
                    raise RuntimeError(
                        "Could not quarantine repository scanner config "
                        f"{relative}"
                    ) from exc
                moved.append((path, target))
    except BaseException:
        _restore_repo_config(moved)
        _cleanup_quarantine_directory(quarantine_dir)
        raise
    return moved


def _restore_repo_config(moved: List[Tuple[Path, Path]]) -> None:
    """Undo quarantine moves. Best effort: a failed restore is logged."""
    for original, quarantined in reversed(moved):
        try:
            if os.path.lexists(quarantined) and not os.path.lexists(original):
                _restore_from_quarantine(quarantined, original)
        except OSError as exc:
            safe_error = scrub_text(str(exc), limit=200) or type(exc).__name__
            logger.warning(
                "Could not restore repository scanner config %s: %s",
                original.name,
                safe_error,
            )
    for directory in {
        quarantined.parent
        for _, quarantined in moved
        if quarantined.parent.name.startswith(_QUARANTINE_DIR_PREFIX)
    }:
        _cleanup_quarantine_directory(directory)


def _parse_suppression_text(text: str) -> List[Dict[str, Any]]:
    data = yaml.safe_load(text) or {}
    if not isinstance(data, dict):
        raise ValueError("Suppression file must contain a mapping")
    rules = data.get("suppressions", data.get("rules", [])) or []
    if not isinstance(rules, list):
        raise ValueError("Suppression rules must be a list")
    return [rule for rule in rules if isinstance(rule, dict)]


def _load_suppression_rules(path: Path) -> List[Dict[str, Any]]:
    """Read raw suppression rules from a clone without following symlinks."""
    if path.is_symlink():
        raise ValueError("Suppression file must not be a symlink")
    return _parse_suppression_text(path.read_text(encoding="utf-8"))


def _load_snapshot_suppression_rules(data: bytes) -> List[Dict[str, Any]]:
    if len(data) > _MAX_SUPPRESSION_BYTES:
        raise ValueError("Suppression file is too large")
    return _parse_suppression_text(data.decode("utf-8"))


def _rule_key(rule: Dict[str, Any]) -> str:
    return json.dumps(rule, sort_keys=True, separators=(",", ":"), default=str)


def _intersect_suppression_rules(
    base_rules: List[Dict[str, Any]],
    head_rules: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Keep only rules that the base and head commits declare identically.

    A pull request therefore cannot add a suppression, broaden one, or remove a
    base suppression while adding a matching finding: in each case the rule no
    longer applies to the head scan.
    """
    head_keys = {_rule_key(rule) for rule in head_rules}
    return [rule for rule in base_rules if _rule_key(rule) in head_keys]


def _apply_suppressions(
    rules: List[Dict[str, Any]],
    findings: List[Finding],
) -> tuple[List[Finding], int]:
    engine = SuppressionEngine()
    engine.load_data({"suppressions": rules})
    return engine.apply(findings), len(engine.rules)


def _materialize_changed_files(root: Path, changed_files: Set[str]) -> Path:
    """Build a disposable tree containing only changed regular files.

    Paths are preserved so scanner results still match repository-relative
    paths. Hardlinks keep the mirror cheap; a copy is used when links are not
    supported. Symlinks and unsafe paths are never mirrored.
    """
    scan_root = Path(
        tempfile.mkdtemp(prefix=".onyx-gate-scan-", dir=str(root))
    )
    try:
        for value in sorted(changed_files):
            relative = normalize_relative_path(value, root)
            if not relative:
                continue
            source = root / relative
            if source.is_symlink() or not source.is_file():
                continue
            target = scan_root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(source, target)
            except OSError:
                shutil.copy2(source, target)
    except BaseException:
        shutil.rmtree(scan_root, ignore_errors=True)
        raise
    return scan_root


def _materialize_snapshot_files(
    root: Path, snapshot_files: Dict[str, bytes]
) -> Optional[Path]:
    """Build a disposable tree from exact Git object bytes.

    The mirror lives outside the live repository so snapshot scans never
    quarantine, hardlink, or otherwise touch the working tree. Unsafe paths
    are skipped. Returns ``None`` when no safe regular path remains.
    """
    prepared: List[Tuple[str, bytes]] = []
    for value, content in sorted(snapshot_files.items()):
        relative = normalize_relative_path(value, root)
        if not relative:
            continue
        if not isinstance(content, (bytes, bytearray)):
            raise TypeError("Snapshot file contents must be bytes")
        prepared.append((relative, bytes(content)))
    if not prepared:
        return None
    scan_root = Path(tempfile.mkdtemp(prefix=".onyx-gate-scan-"))
    try:
        for relative, content in prepared:
            target = scan_root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
    except BaseException:
        shutil.rmtree(scan_root, ignore_errors=True)
        raise
    return scan_root


def discard_scan_mirror(scan_root: Optional[str | Path]) -> None:
    """Remove a changed-file mirror created by :func:`run_gate_scan`.

    Callers that pass ``include_paths`` own the mirror and must discard it
    after normalizing findings against ``outcome.scan_root``.
    """
    if not scan_root:
        return
    path = Path(scan_root)
    if not path.name.startswith(".onyx-gate-scan-"):
        return
    shutil.rmtree(path, ignore_errors=True)


async def _safe_available(
    name: str,
    scanner: BaseScanner,
) -> tuple[bool, Optional[str]]:
    try:
        available = bool(
            await asyncio.wait_for(
                scanner.is_available(),
                timeout=_AVAILABILITY_TIMEOUT_SECONDS,
            )
        )
        return available, None
    except Exception as exc:
        safe_error = scrub_text(str(exc), limit=200) or type(exc).__name__
        logger.warning(
            "Gate scanner availability check failed for %s: %s",
            name,
            safe_error,
        )
        return False, f"{name}: availability check failed: {safe_error}"


async def run_gate_scan(
    root: str | Path,
    scanners: Optional[Dict[str, BaseScanner]] = None,
    suppression_root: str | Path | None = None,
    include_paths: Optional[Set[str]] = None,
    options: GateScanOptions = DEFAULT_GATE_SCAN_OPTIONS,
    scanner_targets: Optional[Dict[str, str]] = None,
    progress_callback=None,
    snapshot_files: Optional[Dict[str, bytes]] = None,
    snapshot_suppression: Optional[bytes] = None,
) -> GateScanOutcome:
    """Scan one working tree with the gate profile.

    Available scanners run concurrently. An unavailable scanner is skipped; an
    availability-check failure or a failed scan is recorded and does not hide
    findings from the other scanners. Suppressions are loaded from
    ``suppression_root`` (the base commit for head scans), so a pull request
    cannot suppress its own findings. Repo-supplied scanner ignore files are
    quarantined for the duration of the scan; they are restored afterwards so
    local scans never mutate the working tree.

    When ``include_paths`` is provided, scanners run against a disposable tree
    containing only those files. An empty set skips scanning entirely. When
    ``snapshot_files`` is provided, scanners run against a disposable mirror
    built from those exact bytes outside the live repository. Snapshot scans
    never read, move, or quarantine live repository files; ``snapshot_suppression``
    is the only suppression source in snapshot mode. The returned outcome
    records the mirror in ``scan_root`` so callers can normalize findings
    against the same root. ``scanner_targets`` lets a caller route individual
    scanners (for example DAST scanners) to a different target such as an
    explicitly allowed URL.
    """
    root_path = Path(root)
    outcome = GateScanOutcome()

    snapshot_mode = snapshot_files is not None
    if snapshot_mode and include_paths is not None:
        raise ValueError("include_paths cannot be combined with snapshot_files")

    scan_path = root_path
    if snapshot_mode:
        materialized = _materialize_snapshot_files(
            root_path, snapshot_files or {}
        )
        if materialized is None:
            return outcome
        scan_path = materialized
        outcome.scan_root = str(scan_path)
    elif include_paths is not None:
        if not include_paths:
            return outcome
        scan_path = _materialize_changed_files(root_path, include_paths)
        outcome.scan_root = str(scan_path)

    scanner_map = (
        scanners if scanners is not None else build_gate_scanners(options)
    )
    try:
        moved: List[Tuple[Path, Path]] = []
        try:
            if snapshot_mode:
                moved.extend(_quarantine_repo_config(scan_path))
            else:
                moved.extend(
                    _quarantine_repo_config(
                        root_path,
                        skip=scan_path if scan_path != root_path else None,
                    )
                )
                if scan_path != root_path:
                    moved.extend(_quarantine_repo_config(scan_path))
        except BaseException:
            _restore_repo_config(moved)
            raise
        try:
            return await _scan_tree(
                root_path=root_path,
                scan_path=scan_path,
                outcome=outcome,
                scanner_map=scanner_map,
                suppression_root=suppression_root,
                include_paths=include_paths,
                options=options,
                scanner_targets=scanner_targets,
                progress_callback=progress_callback,
                snapshot_mode=snapshot_mode,
                snapshot_suppression=snapshot_suppression,
            )
        finally:
            _restore_repo_config(moved)
    except BaseException:
        discard_scan_mirror(outcome.scan_root)
        raise


async def _scan_tree(
    *,
    root_path: Path,
    scan_path: Path,
    outcome: GateScanOutcome,
    scanner_map: Dict[str, BaseScanner],
    suppression_root: str | Path | None,
    include_paths: Optional[Set[str]],
    options: GateScanOptions = DEFAULT_GATE_SCAN_OPTIONS,
    scanner_targets: Optional[Dict[str, str]] = None,
    progress_callback=None,
    snapshot_mode: bool = False,
    snapshot_suppression: Optional[bytes] = None,
) -> GateScanOutcome:
    """Run the available scanners against one prepared tree."""
    if (include_paths is not None or snapshot_mode) and not any(
        path.is_file() and not path.is_symlink()
        for path in scan_path.rglob("*")
    ):
        return outcome

    availability = await asyncio.gather(
        *(_safe_available(name, scanner) for name, scanner in scanner_map.items())
    )
    available = []
    for (name, scanner), (is_available, error) in zip(
        scanner_map.items(), availability
    ):
        if error:
            outcome.scanner_errors.append(error)
        if is_available:
            available.append((name, scanner))
        elif not error:
            outcome.scanners_skipped.append(name)
            outcome.skip_reasons[name] = "not installed or not available on PATH"

    if not available:
        outcome.scanner_errors.append("No gate scanners are available")

    scan_id = f"gate-{uuid.uuid4().hex[:12]}"
    targets = scanner_targets or {}

    async def emit_progress(payload: Dict[str, Any]) -> None:
        if progress_callback is None:
            return
        try:
            result = progress_callback(payload)
            if inspect.isawaitable(result):
                await result
        except Exception:
            logger.debug("Gate scanner progress callback failed")

    plan_entries: List[Dict[str, Any]] = []
    for (name, _scanner), (is_available, error) in zip(
        scanner_map.items(), availability
    ):
        if error:
            plan_entries.append(
                {"name": name, "state": "failed", "message": error}
            )
        elif is_available:
            plan_entries.append(
                {"name": name, "state": "pending", "message": "Queued"}
            )
        else:
            plan_entries.append(
                {
                    "name": name,
                    "state": "skipped",
                    "message": outcome.skip_reasons.get(name)
                    or "not installed or not available on PATH",
                }
            )

    await emit_progress(
        {
            "event": "scanner_plan",
            "scanners": plan_entries,
            "progress": 20,
            "message": (
                f"Prepared {len(available)} of {len(scanner_map)} scanner(s)"
            ),
            "current_scanner": "Preparing scanners",
            "level": "INFO",
        }
    )

    if not available:
        return outcome

    total_available = len(available)
    completed_count = 0
    progress_lock = asyncio.Lock()

    def _scan_progress() -> int:
        return 20 + int(round(50 * completed_count / max(total_available, 1)))

    async def emit_tool_event(
        event_type: str,
        name: str,
        *,
        message: str,
        current_scanner: str,
        level: str = "SCAN",
        findings: Optional[int] = None,
        error: Optional[str] = None,
        count_completion: bool = False,
    ) -> None:
        nonlocal completed_count
        async with progress_lock:
            if count_completion:
                completed_count = min(total_available, completed_count + 1)
            payload: Dict[str, Any] = {
                "event": event_type,
                "tool": name,
                "progress": _scan_progress(),
                "message": message,
                "current_scanner": current_scanner,
                "level": level,
            }
            if findings is not None:
                payload["findings"] = findings
            if error:
                payload["error"] = error
            await emit_progress(payload)

    async def _run_one(name: str, scanner: BaseScanner):
        await emit_tool_event(
            "tool_started",
            name,
            message=f"Running {name}...",
            current_scanner=f"Running {name}",
        )
        try:
            findings = await asyncio.wait_for(
                scanner.scan(
                    targets.get(name, str(scan_path)),
                    f"{scan_id}-{name}",
                    **_scanner_kwargs(name, options),
                ),
                timeout=options.timeout_seconds,
            )
            await emit_tool_event(
                "tool_completed",
                name,
                message=f"{name} completed: {len(findings)} finding(s)",
                current_scanner=f"{name} completed",
                findings=len(findings),
                count_completion=True,
            )
            return name, list(findings), None
        except Exception as exc:
            safe_error = scrub_text(str(exc), limit=300) or type(exc).__name__
            logger.warning("Gate scanner %s failed: %s", name, safe_error)
            await emit_tool_event(
                "tool_failed",
                name,
                message=f"{name} failed: {safe_error}",
                current_scanner=f"{name} failed",
                level="WARN",
                error=safe_error,
                count_completion=True,
            )
            return name, [], f"{name}: {safe_error}"

    results = await asyncio.gather(
        *(_run_one(name, scanner) for name, scanner in available)
    )

    findings: List[Finding] = []
    for name, scanner_findings, error in results:
        if error:
            outcome.scanner_errors.append(error)
            continue
        outcome.scanners_used.append(name)
        findings.extend(scanner_findings)

    config = build_gate_scan_config(options)
    try:
        if snapshot_mode:
            rules = (
                _load_snapshot_suppression_rules(snapshot_suppression)
                if snapshot_suppression is not None
                else []
            )
            suppression_label = config.suppression_file
        else:
            base_root = Path(suppression_root) if suppression_root else root_path
            base_suppression = base_root / config.suppression_file
            head_suppression = root_path / config.suppression_file
            for suppression_path in (base_suppression, head_suppression):
                if suppression_path.is_symlink():
                    raise ValueError("Suppression file must not be a symlink")
                if suppression_path.is_file() and (
                    suppression_path.stat().st_size > _MAX_SUPPRESSION_BYTES
                ):
                    raise ValueError("Suppression file is too large")

            base_rules = (
                _load_suppression_rules(base_suppression)
                if base_suppression.is_file()
                else []
            )
            if suppression_root:
                head_rules = (
                    _load_suppression_rules(head_suppression)
                    if head_suppression.is_file()
                    else []
                )
                rules = _intersect_suppression_rules(base_rules, head_rules)
            else:
                rules = base_rules
            suppression_label = base_suppression.name

        if rules:
            findings, rule_count = await asyncio.wait_for(
                asyncio.to_thread(
                    _apply_suppressions,
                    rules,
                    findings,
                ),
                timeout=_SUPPRESSION_TIMEOUT_SECONDS,
            )
            logger.info(
                "Applied %d suppression rule(s) from %s",
                rule_count,
                suppression_label,
            )
    except Exception as exc:
        safe_error = scrub_text(str(exc), limit=200) or type(exc).__name__
        logger.warning("Suppression engine failed: %s", safe_error)
        outcome.scanner_errors.append(
            f"Suppression engine failed: {safe_error}"
        )

    outcome.findings = dedupe_findings(findings, scan_path)
    return outcome
