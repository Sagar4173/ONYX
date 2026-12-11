"""Gate-profile scanner execution with suppressions and deduplication."""
import asyncio
import json
import logging
import os
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from config import settings
from services.gate.matching import dedupe_findings
from services.scanning.base.config import ScanConfig
from services.scanning.base.models import Finding
from services.scanning.engine.suppression import SuppressionEngine
from services.scanning.scanners import (
    BanditScanner,
    DetectSecretsScanner,
    GitLeaksScanner,
    SemgrepScanner,
)
from services.scanning.scanners.base_scanner import BaseScanner
from utils.scrub import scrub_text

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
    scanner_errors: List[str] = field(default_factory=list)


def build_gate_scan_config() -> ScanConfig:
    """Build the fixed gate profile configuration."""
    return ScanConfig(
        scan_timeout=settings.gate_scan_timeout_seconds,
        semgrep_timeout=settings.gate_scan_timeout_seconds,
        sast_exclude_patterns=list(_GATE_EXCLUDE_PATTERNS),
    )


def build_gate_scanners() -> Dict[str, BaseScanner]:
    """Instantiate the v1 gate scanner profile."""
    config = build_gate_scan_config()
    return {
        "bandit": BanditScanner(config),
        "detect-secrets": DetectSecretsScanner(config),
        "gitleaks": GitLeaksScanner(config),
        "semgrep": SemgrepScanner(config),
    }


def _scanner_kwargs(name: str) -> Dict[str, object]:
    if name == "semgrep":
        return {
            "rules": settings.gate_semgrep_rules,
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


def _quarantine_repo_config(root: Path) -> None:
    """Neutralize repo-supplied scanner config in the disposable clone.

    A failure here must abort the scan rather than leave an ignore file active
    that could hide findings.
    """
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
            raise RuntimeError(
                f"Could not quarantine repository scanner config {name}"
            ) from exc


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
) -> GateScanOutcome:
    """Scan one working tree with the gate profile.

    Available scanners run concurrently. An unavailable scanner is skipped; an
    availability-check failure or a failed scan is recorded and does not hide
    findings from the other scanners. Suppressions are loaded from
    ``suppression_root`` (the base commit for head scans), so a pull request
    cannot suppress its own findings. Repo-supplied scanner ignore files are
    quarantined inside the disposable clone.
    """
    root_path = Path(root)
    outcome = GateScanOutcome()
    scanner_map = scanners if scanners is not None else build_gate_scanners()
    _quarantine_repo_config(root_path)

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

    if not available:
        outcome.scanner_errors.append("No gate scanners are available")
        return outcome

    scan_id = f"gate-{uuid.uuid4().hex[:12]}"

    async def _run_one(name: str, scanner: BaseScanner):
        try:
            findings = await asyncio.wait_for(
                scanner.scan(
                    str(root_path),
                    f"{scan_id}-{name}",
                    **_scanner_kwargs(name),
                ),
                timeout=settings.gate_scan_timeout_seconds,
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

    config = build_gate_scan_config()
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

    outcome.findings = dedupe_findings(findings, root_path)
    return outcome
