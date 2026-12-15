"""Deterministic Python dependency upgrades for auto-fix.

ONYX only upgrades packages that are pinned with ``==`` in a
``requirements.txt`` file. Fixed versions come from OSV; no model chooses a
version. Unsupported requirement forms fail closed.
"""
from __future__ import annotations

import asyncio
import difflib
import posixpath
import re
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Dict, List, Optional, Tuple

from packaging.version import InvalidVersion, Version

from services.ai.fix_gates import GateFailure, GateReport, _secret_failures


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


def validate_dependency_patch(
    *,
    target_path: str,
    finding_file_path: str,
    original: str,
    patched: str,
    max_diff_lines: int,
) -> GateReport:
    """Validate a one-line pinned-version bump before it is stored."""
    failures: List[GateFailure] = []
    target_norm = posixpath.normpath(target_path.replace("\\", "/"))
    finding_norm = posixpath.normpath(
        finding_file_path.replace("\\", "/")
    )
    if target_norm != finding_norm:
        failures.append(
            GateFailure(
                "allowlist",
                f"patch targets {target_path!r}; finding is at "
                f"{finding_file_path!r}",
            )
        )
    if posixpath.basename(target_norm) != "requirements.txt":
        failures.append(
            GateFailure(
                "manifest",
                "only requirements.txt dependency upgrades are supported",
            )
        )

    diff_list = list(
        difflib.unified_diff(
            original.splitlines(),
            patched.splitlines(),
            fromfile=target_path,
            tofile=target_path,
            lineterm="",
        )
    )
    added: List[str] = []
    removed: List[str] = []
    in_hunk = False
    for line in diff_list:
        if not in_hunk:
            if line.startswith("@@"):
                in_hunk = True
            continue
        if line.startswith("+"):
            added.append(line[1:])
        elif line.startswith("-"):
            removed.append(line[1:])

    if len(added) != 1 or len(removed) != 1:
        failures.append(
            GateFailure(
                "single_line",
                f"expected exactly one changed line, got "
                f"{len(added)} addition(s) and {len(removed)} removal(s)",
            )
        )
    if len(added) + len(removed) > max_diff_lines:
        failures.append(
            GateFailure(
                "diff_size",
                f"{len(added) + len(removed)} changed lines exceeds cap of "
                f"{max_diff_lines}",
            )
        )

    if len(added) == 1 and len(removed) == 1:
        old_match = _SIMPLE_REQUIREMENT.match(removed[0].strip())
        new_match = _SIMPLE_REQUIREMENT.match(added[0].strip())
        if not old_match or not new_match:
            failures.append(
                GateFailure(
                    "requirement",
                    "both the old and new lines must be simple pinned "
                    "requirements",
                )
            )
        else:
            if old_match.group("name") != new_match.group("name"):
                failures.append(
                    GateFailure(
                        "package", "the package name must not change"
                    )
                )
            if (old_match.group("extras") or "") != (
                new_match.group("extras") or ""
            ):
                failures.append(
                    GateFailure("extras", "extras must not change")
                )
            try:
                old_version = Version(old_match.group("version"))
                new_version = Version(new_match.group("version"))
            except InvalidVersion:
                failures.append(
                    GateFailure(
                        "version", "versions must be valid PEP 440 versions"
                    )
                )
            else:
                if new_version <= old_version:
                    failures.append(
                        GateFailure(
                            "version",
                            f"new version {new_version} must be greater than "
                            f"{old_version}",
                        )
                    )

    failures.extend(_secret_failures(added, target_path))
    diff_text = "\n".join(diff_list)
    if diff_text and not diff_text.endswith("\n"):
        diff_text += "\n"
    return GateReport(
        passed=not failures,
        failures=failures,
        diff=diff_text,
        added_lines=len(added),
        removed_lines=len(removed),
    )
