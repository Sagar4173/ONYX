"""Deterministic Python dependency upgrades for auto-fix.

ONYX only upgrades packages that are pinned with ``==`` in a
``requirements.txt`` file. Fixed versions come from OSV; no model chooses a
version. Unsupported requirement forms fail closed.
"""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Dict, List, Optional, Tuple

from packaging.version import InvalidVersion, Version


class DependencyUpgradeError(Exception):
    """An expected dependency-upgrade failure."""


@dataclass
class ParsedRequirement:
    line_index: int
    line: str
    name: str
    extras: str
    version: str
    version_span: Tuple[int, int]


@dataclass
class ResolvedUpgrade:
    version: str
    advisory_ids: List[str] = field(default_factory=list)


OSV_LOOKUP_TIMEOUT_SECONDS = 20.0

_SIMPLE_REQUIREMENT = re.compile(
    r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)"
    r"(?:\s*(?P<extras>\[[^\]]*\]))?"
    r"\s*==\s*"
    r"(?P<version>[A-Za-z0-9][A-Za-z0-9.+!_-]*)"
    r"\s*(?:#.*)?$"
)
_LEADING_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")
_EGG_NAME = re.compile(r"[#&]egg=([A-Za-z0-9._-]+)")


def _normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", str(name or "").strip()).lower()


def parse_pinned_requirement(
    content: str, package_name: str
) -> ParsedRequirement:
    """Locate a single ``name==version`` line for ``package_name``."""
    target = _normalize(package_name)
    if not target:
        raise DependencyUpgradeError("A package name is required")

    matches: List[Tuple[int, str, re.Match]] = []
    for index, raw in enumerate(content.splitlines(keepends=True)):
        body = raw.rstrip("\r\n")
        stripped = body.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = _SIMPLE_REQUIREMENT.match(stripped)
        if match and _normalize(match.group("name")) == target:
            matches.append((index, body, match))
            continue
        if _references_package(stripped, target):
            raise DependencyUpgradeError(
                f"{package_name!r} must be pinned with '==' in "
                "requirements.txt; ranges, markers, URLs, and editable "
                "installs are not supported"
            )

    if not matches:
        raise DependencyUpgradeError(
            f"{package_name!r} was not found as a pinned requirement"
        )
    if len(matches) > 1:
        raise DependencyUpgradeError(
            f"{package_name!r} appears on more than one line; narrow the "
            "manifest to one pinned requirement before upgrading"
        )

    index, body, match = matches[0]
    leading = len(body) - len(body.lstrip())
    start, end = match.span("version")
    return ParsedRequirement(
        line_index=index,
        line=body,
        name=match.group("name"),
        extras=match.group("extras") or "",
        version=match.group("version"),
        version_span=(start + leading, end + leading),
    )


def _references_package(stripped: str, target: str) -> bool:
    name_match = _LEADING_NAME.match(stripped)
    if name_match and _normalize(name_match.group(1)) == target:
        return True
    egg = _EGG_NAME.search(stripped)
    return bool(egg and _normalize(egg.group(1)) == target)


def render_upgraded_requirement(
    content: str, parsed: ParsedRequirement, new_version: str
) -> str:
    """Replace only the parsed version, preserving spacing and newlines."""
    try:
        version = Version(str(new_version))
    except InvalidVersion as exc:
        raise DependencyUpgradeError(
            f"Invalid upgrade version {new_version!r}"
        ) from exc
    lines = content.splitlines(keepends=True)
    if parsed.line_index >= len(lines):
        raise DependencyUpgradeError("The manifest changed while upgrading")
    original = lines[parsed.line_index]
    body = original.rstrip("\r\n")
    newline = original[len(body):]
    start, end = parsed.version_span
    lines[parsed.line_index] = body[:start] + str(version) + body[end:] + newline
    return "".join(lines)


async def _lookup_osv(
    package_name: str, version: str
) -> List[Dict[str, object]]:
    from services.infrastructure.osv_nvd_integration import (
        Ecosystem,
        PackageQuery,
        get_osv_nvd_service,
    )

    service = await get_osv_nvd_service()
    matches = await asyncio.wait_for(
        service.query_osv(
            PackageQuery(
                name=package_name, version=version, ecosystem=Ecosystem.PYPI
            )
        ),
        timeout=OSV_LOOKUP_TIMEOUT_SECONDS,
    )
    return [
        {"id": match.id, "fixed_versions": list(match.fixed_versions)}
        for match in matches
    ]


Lookup = Callable[[str, str], Awaitable[List[Dict[str, object]]]]


async def resolve_fixed_version(
    package_name: str,
    current_version: str,
    lookup: Optional[Lookup] = None,
) -> ResolvedUpgrade:
    """Pick the lowest OSV fixed version above the pinned version."""
    try:
        current = Version(str(current_version))
    except InvalidVersion as exc:
        raise DependencyUpgradeError(
            f"invalid version {current_version!r} for {package_name!r}"
        ) from exc

    lookup = lookup or _lookup_osv
    try:
        advisories = await lookup(package_name, str(current_version))
    except DependencyUpgradeError:
        raise
    except Exception as exc:
        raise DependencyUpgradeError(
            f"OSV lookup failed for {package_name!r}: {exc}"
        ) from exc

    candidates: List[Version] = []
    advisory_ids: List[str] = []
    for advisory in advisories or []:
        if not isinstance(advisory, dict):
            continue
        advisory_id = str(advisory.get("id") or "")
        if advisory_id:
            advisory_ids.append(advisory_id)
        for fixed in advisory.get("fixed_versions") or []:
            try:
                parsed = Version(str(fixed))
            except InvalidVersion:
                continue
            if parsed > current:
                candidates.append(parsed)

    if not candidates:
        raise DependencyUpgradeError(
            f"no fixed version is available from OSV for "
            f"{package_name}=={current_version}"
        )
    return ResolvedUpgrade(
        version=str(min(candidates)),
        advisory_ids=sorted(set(advisory_ids)),
    )
