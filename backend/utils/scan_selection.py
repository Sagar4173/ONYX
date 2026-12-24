"""Map requested scanner categories to implemented repository scan stages.

Project, webhook, and scheduled scans all select categories such as ``sast``,
``secrets``, ``sca``, or ``comprehensive``, or individual scanner names from the
canonical inventory. Legacy category aliases map to repository stages; canonical
scanner names map to their stage category. Unknown categories are reported as
unsupported instead of silently claiming coverage.
"""

from typing import Iterable, List, Optional, Tuple

REPOSITORY_SCAN_TYPES = ("sast", "secrets", "dependency")
ALL_STAGE_TYPES = ("sast", "secrets", "dependency", "container", "iac", "dast")

# Canonical 14-scanner inventory and the stage used for coverage reporting.
CANONICAL_SCANNER_CATEGORIES = {
    "ai-app": "sast",
    "bandit": "sast",
    "codeql": "sast",
    "semgrep": "sast",
    "detect-secrets": "secrets",
    "gitleaks": "secrets",
    "sops": "secrets",
    "dependency-governance": "dependency",
    "safety": "dependency",
    "trivy": "container",
    "checkov": "iac",
    "lynis": "iac",
    "nuclei": "dast",
    "zap": "dast",
}

# Scanners that can run against a repository without an additional host or
# network target. DAST (ZAP/Nuclei) needs an allowlisted target URL and Lynis
# needs an explicit host-audit opt-in, so they are surfaced as unavailable in
# project repository scans rather than silently skipped.
PROJECT_SCANNER_NAMES = (
    "ai-app",
    "bandit",
    "codeql",
    "semgrep",
    "detect-secrets",
    "gitleaks",
    "sops",
    "dependency-governance",
    "safety",
    "trivy",
    "checkov",
)

LEGACY_CATEGORY_TO_SCANNERS = {
    "sast": ("bandit", "ai-app"),
    "secrets": ("detect-secrets",),
    "dependency": ("safety",),
    "comprehensive": ("bandit", "ai-app", "detect-secrets", "safety"),
}

_ALIASES = {
    "sast": "sast",
    "code_quality": "sast",
    "ai_app": "sast",
    "secrets": "secrets",
    "secret": "secrets",
    "dependency": "dependency",
    "dependencies": "dependency",
    "sca": "dependency",
    "comprehensive": "*",
}


def _normalize(raw: object) -> str:
    return str(getattr(raw, "value", raw)).strip().lower()


def resolve_repository_scan_types(
    scan_types: Optional[Iterable[object]],
) -> Tuple[List[str], List[str], List[str]]:
    """Resolve requested selectors into executable repository stages.

    Returns ``(requested, selected, unsupported)``. When no selectors are
    supplied, every legacy implemented stage runs. Canonical scanner names map
    to their stage category so coverage and status remain backwards compatible.
    """
    if not scan_types:
        return [], list(REPOSITORY_SCAN_TYPES), []

    requested: List[str] = []
    selected: set[str] = set()
    unsupported: List[str] = []

    for raw in scan_types:
        name = _normalize(raw)
        if not name or name in requested:
            continue
        requested.append(name)

        if name in _ALIASES:
            stage = _ALIASES[name]
            if stage == "*":
                selected.update(REPOSITORY_SCAN_TYPES)
            else:
                selected.add(stage)
        elif name in PROJECT_SCANNER_NAMES:
            selected.add(CANONICAL_SCANNER_CATEGORIES[name])
        else:
            unsupported.append(name)

    ordered = [stage for stage in ALL_STAGE_TYPES if stage in selected]
    return requested, ordered, unsupported


def resolve_canonical_scanner_selection(
    selectors: Optional[Iterable[object]],
) -> Tuple[List[str], List[str]]:
    """Expand categories/canonical scanner names into project scanner names."""
    if not selectors:
        return list(PROJECT_SCANNER_NAMES), []

    selected: List[str] = []
    unsupported: List[str] = []
    for raw in selectors:
        name = _normalize(raw)
        if not name:
            continue
        if name in PROJECT_SCANNER_NAMES:
            if name not in selected:
                selected.append(name)
        elif name in LEGACY_CATEGORY_TO_SCANNERS:
            for scanner in LEGACY_CATEGORY_TO_SCANNERS[name]:
                if scanner not in selected:
                    selected.append(scanner)
        else:
            if name not in unsupported:
                unsupported.append(name)
    return selected, unsupported


def has_canonical_scanner_selection(scan_types: Optional[Iterable[object]]) -> bool:
    if not scan_types:
        return False
    for raw in scan_types:
        if _normalize(raw) in PROJECT_SCANNER_NAMES:
            return True
    return False


def ensure_executable_scan_types(
    scan_types: Optional[Iterable[object]],
) -> List[str]:
    """Return a request list that always has at least one executable stage.

    Legacy project and schedule documents can contain only categories that the
    repository scanner does not execute. Those configurations fall back to
    every legacy stage so triggers keep working instead of failing every run.
    Mixed configurations are returned unchanged so the scanner can record the
    unsupported categories in the report metadata.
    """
    requested, selected, _unsupported = resolve_repository_scan_types(scan_types)
    if not selected:
        return list(REPOSITORY_SCAN_TYPES)
    return requested or list(REPOSITORY_SCAN_TYPES)
