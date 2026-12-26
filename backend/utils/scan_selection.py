"""Map requested scanner categories to implemented repository scan stages.

Project, webhook, and scheduled scans all select categories such as ``sast``,
``secrets``, ``sca``, or ``comprehensive``, or individual scanner names from the
canonical inventory. Legacy category aliases map to repository stages; canonical
scanner names map to their stage category. Unknown categories are reported as
unsupported instead of silently claiming coverage.
"""

from enum import Enum
from typing import Iterable, List, Optional, Tuple


class ScanMode(str, Enum):
    """Supported project scan modes.

    - REPOSITORY: repository static analysis only.
    - LIVE: authorized live web application scan (DAST only), no repository.
    - FULL_ASSESSMENT: repository static analysis plus authorized deployment
      testing (DAST and optional host audit).
    """

    REPOSITORY = "repository"
    LIVE = "live"
    FULL_ASSESSMENT = "full_assessment"


SCAN_MODE_LABELS = {
    ScanMode.REPOSITORY: "Repository Scan",
    ScanMode.LIVE: "Live Application Scan",
    ScanMode.FULL_ASSESSMENT: "Full Security Assessment",
}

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

# Canonical 14-scanner inventory now selectable in project scans.
PROJECT_SCANNER_NAMES = (
    "ai-app",
    "bandit",
    "checkov",
    "codeql",
    "dependency-governance",
    "detect-secrets",
    "gitleaks",
    "lynis",
    "nuclei",
    "safety",
    "semgrep",
    "sops",
    "trivy",
    "zap",
)

DAST_SCANNER_NAMES = ("nuclei", "zap")
HOST_AUDIT_SCANNER_NAMES = ("lynis",)
STATIC_SCANNER_NAMES = tuple(
    name
    for name in PROJECT_SCANNER_NAMES
    if name not in DAST_SCANNER_NAMES and name not in HOST_AUDIT_SCANNER_NAMES
)


def normalize_scan_mode(value: object) -> ScanMode:
    """Normalize a mode value or raise a clear validation error."""
    raw = str(getattr(value, "value", value) or "").strip().lower()
    aliases = {
        "repo": ScanMode.REPOSITORY,
        "repository": ScanMode.REPOSITORY,
        "live": ScanMode.LIVE,
        "live_application": ScanMode.LIVE,
        "full": ScanMode.FULL_ASSESSMENT,
        "full_assessment": ScanMode.FULL_ASSESSMENT,
        "assessment": ScanMode.FULL_ASSESSMENT,
    }
    mode = aliases.get(raw)
    if mode is None:
        raise ValueError(
            "Unsupported scan mode. Use repository, live, or full_assessment."
        )
    return mode


def default_scanners_for_mode(mode: ScanMode) -> List[str]:
    """Return canonical scanner names used when a mode omits selection."""
    if mode == ScanMode.LIVE:
        return list(DAST_SCANNER_NAMES)
    if mode == ScanMode.FULL_ASSESSMENT:
        return [*STATIC_SCANNER_NAMES, *DAST_SCANNER_NAMES]
    return list(REPOSITORY_SCAN_TYPES)


def infer_scan_mode(
    explicit_mode: object,
    *,
    repository_present: bool,
    enabled_scanners: Optional[Iterable[object]] = None,
    dast_target_url: Optional[str] = None,
    host_audit_enabled: bool = False,
) -> ScanMode:
    """Resolve an explicit mode or infer one for legacy payloads/documents."""
    if explicit_mode is not None and str(getattr(explicit_mode, "value", explicit_mode)).strip():
        return normalize_scan_mode(explicit_mode)
    names = {
        str(getattr(raw, "value", raw)).strip().lower()
        for raw in (enabled_scanners or [])
        if str(getattr(raw, "value", raw)).strip()
    }
    uses_dast = bool(dast_target_url) or bool(
        names.intersection(DAST_SCANNER_NAMES) | names.intersection({"dast"})
    )
    uses_host_audit = bool(host_audit_enabled) or bool(
        names.intersection(HOST_AUDIT_SCANNER_NAMES)
    )
    if not repository_present:
        return ScanMode.LIVE
    if uses_dast or uses_host_audit:
        return ScanMode.FULL_ASSESSMENT
    return ScanMode.REPOSITORY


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
