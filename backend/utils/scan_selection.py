"""Map requested scanner categories to implemented repository scan stages.

Project, webhook, and scheduled scans all select categories such as ``sast``,
``secrets``, ``sca``, or ``comprehensive``. The repository scanner only
implements SAST, secrets, and dependency analysis, so this module normalizes
aliases and reports unsupported categories instead of silently claiming them.
"""

from typing import Iterable, List, Optional, Tuple

REPOSITORY_SCAN_TYPES = ("sast", "secrets", "dependency")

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


def resolve_repository_scan_types(
    scan_types: Optional[Iterable[object]],
) -> Tuple[List[str], List[str], List[str]]:
    """Resolve requested categories into executable repository stages.

    Returns ``(requested, selected, unsupported)``. When no categories are
    supplied, every implemented stage runs. Unknown categories are listed as
    unsupported and do not become executable stages.
    """
    if not scan_types:
        return [], list(REPOSITORY_SCAN_TYPES), []

    requested: List[str] = []
    selected: set[str] = set()
    unsupported: List[str] = []

    for raw in scan_types:
        name = str(getattr(raw, "value", raw)).strip().lower()
        if not name or name in requested:
            continue
        requested.append(name)

        stage = _ALIASES.get(name)
        if stage == "*":
            selected.update(REPOSITORY_SCAN_TYPES)
        elif stage:
            selected.add(stage)
        else:
            unsupported.append(name)

    ordered = [stage for stage in REPOSITORY_SCAN_TYPES if stage in selected]
    return requested, ordered, unsupported


def ensure_executable_scan_types(
    scan_types: Optional[Iterable[object]],
) -> List[str]:
    """Return a request list that always has at least one executable stage.

    Legacy project and schedule documents can contain only categories that the
    repository scanner no longer executes. Those configurations fall back to
    every implemented stage so triggers keep working instead of failing every
    run. Mixed configurations are returned unchanged so the scanner can record
    the unsupported categories in the report metadata.
    """
    requested, selected, _unsupported = resolve_repository_scan_types(scan_types)
    if not selected:
        return list(REPOSITORY_SCAN_TYPES)
    return requested or list(REPOSITORY_SCAN_TYPES)
