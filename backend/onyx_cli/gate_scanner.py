"""Gate-profile scanner execution with suppressions and deduplication."""
import asyncio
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

from onyx_cli.gate_diff import normalize_relative_path
from onyx_cli.finding_keys import dedupe_findings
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

# Repository-controlled scanner configuration must not narrow the gate profile.
# Files are renamed inside the disposable clone before scanning; a renamed file
# is inert to the scanner that would otherwise load it.
_QUARANTINE_FILES = (".semgrepignore", ".gitleaks.toml", ".gitleaksignore")

# Keep scanner traversal aligned with gate change scoping. These are server-side
# exclusions, not values a pull request can edit.
_GATE_EXCLUDE_PATTERNS = (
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
)


@dataclass
class GateScanOutcome:
    findings: List[Finding] = field(default_factory=list)
    scanners_used: List[str] = field(default_factory=list)
    scanners_skipped: List[str] = field(default_factory=list)
    scanner_errors: List[str] = field(default_factory=list)
    scan_root: Optional[str] = None


@dataclass(frozen=True)
class GateScanOptions:
    """Runtime options for the gate scanner profile.

    Explicit options keep local CLI scans independent of server settings while
    the hosted gate can still supply its configured timeout and rule pack.
    """

    timeout_seconds: int = 600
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


def _quarantine_repo_config(root: Path) -> List[Tuple[Path, Path]]:
    """Neutralize repo-supplied scanner config for the duration of the scan.

    A failure here must abort the scan rather than leave an ignore file active
    that could hide findings. Already-moved files are restored before raising.
    Returns the moved pairs so the caller can restore them afterwards; the gate
    service scans disposable clones, but local CLI scans run on a live tree.
    """
    moved: List[Tuple[Path, Path]] = []
    for name in _QUARANTINE_FILES:
        path = root / name
        if not (path.is_file() or path.is_symlink()):
            continue
        target = (
            root
            / f".onyx-gate-quarantine-{uuid.uuid4().hex}-{name.lstrip('.')}"
        )
        try:
            os.replace(path, target)
        except OSError as exc:
            _restore_repo_config(moved)
            raise RuntimeError(
                f"Could not quarantine repository scanner config {name}"
            ) from exc
        moved.append((path, target))
    return moved


def _restore_repo_config(moved: List[Tuple[Path, Path]]) -> None:
    """Undo quarantine renames. Best effort: a failed restore is logged."""
    for original, quarantined in reversed(moved):
        try:
            if quarantined.exists() and not original.exists():
                os.replace(quarantined, original)
        except OSError as exc:
            safe_error = scrub_text(str(exc), limit=200) or type(exc).__name__
            logger.warning(
                "Could not restore repository scanner config %s: %s",
                original.name,
                safe_error,
            )


def _load_suppression_rules(path: Path) -> List[Dict[str, Any]]:
    """Read raw suppression rules from a clone without following symlinks."""
    if path.is_symlink():
        raise ValueError("Suppression file must not be a symlink")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError("Suppression file must contain a mapping")
    rules = data.get("suppressions", data.get("rules", [])) or []
    if not isinstance(rules, list):
        raise ValueError("Suppression rules must be a list")
    return [rule for rule in rules if isinstance(rule, dict)]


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
    containing only those files. An empty set skips scanning entirely. The
    returned outcome records the mirror in ``scan_root`` so callers can
    normalize findings against the same root.
    """
    root_path = Path(root)
    outcome = GateScanOutcome()

    scan_path = root_path
    if include_paths is not None:
        if not include_paths:
            return outcome
        scan_path = _materialize_changed_files(root_path, include_paths)
        outcome.scan_root = str(scan_path)

    scanner_map = (
        scanners if scanners is not None else build_gate_scanners(options)
    )
    try:
        moved = _quarantine_repo_config(scan_path)
        try:
            return await _scan_tree(
                root_path=root_path,
                scan_path=scan_path,
                outcome=outcome,
                scanner_map=scanner_map,
                suppression_root=suppression_root,
                include_paths=include_paths,
                options=options,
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
) -> GateScanOutcome:
    """Run the available scanners against one prepared tree."""
    if include_paths is not None and not any(
        path.is_file()
        and not path.is_symlink()
        and not path.name.startswith(".onyx-gate-quarantine-")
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

    if not available:
        outcome.scanner_errors.append("No gate scanners are available")
        return outcome

    scan_id = f"gate-{uuid.uuid4().hex[:12]}"

    async def _run_one(name: str, scanner: BaseScanner):
        try:
            findings = await asyncio.wait_for(
                scanner.scan(
                    str(scan_path),
                    f"{scan_id}-{name}",
                    **_scanner_kwargs(name, options),
                ),
                timeout=options.timeout_seconds,
            )
            return name, list(findings), None
        except Exception as exc:
            safe_error = scrub_text(str(exc), limit=300) or type(exc).__name__
            logger.warning("Gate scanner %s failed: %s", name, safe_error)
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
    base_root = Path(suppression_root) if suppression_root else root_path
    base_suppression = base_root / config.suppression_file
    head_suppression = root_path / config.suppression_file
    try:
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
                base_suppression.name,
            )
    except Exception as exc:
        safe_error = scrub_text(str(exc), limit=200) or type(exc).__name__
        logger.warning("Suppression engine failed: %s", safe_error)
        outcome.scanner_errors.append(
            f"Suppression engine failed: {safe_error}"
        )

    outcome.findings = dedupe_findings(findings, scan_path)
    return outcome
