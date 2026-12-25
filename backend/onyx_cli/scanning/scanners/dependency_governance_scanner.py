"""
Dependency Governance Scanner
=============================

Scans project dependencies against governance policies including:
- Blocklist of known malicious/deprecated packages
- Disallowed license patterns
- Vulnerable version ranges
"""

import asyncio
import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from ..base.config import ScanConfig
from ..base.models import Finding, ScanType, Severity
from .base_scanner import BaseScanner

logger = logging.getLogger(__name__)

_EXCLUDED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    ".tox",
    ".nox",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".cache",
    "dist",
    "build",
    "vendor",
    "target",
    "coverage",
    ".next",
    ".nuxt",
    ".terraform",
    "bower_components",
    "site-packages",
    ".eggs",
}

KNOWN_MALICIOUS_OR_DEPRECATED = {
    "event-stream": {
        "type": "malicious",
        "description": "Compromised package that injected malicious code targeting cryptocurrency wallets",
        "advisory": "CVE-2018-16487",
    },
    "colors.js": {
        "type": "malicious",
        "description": "Package was deliberately broken by the author to cause infinite loops and corrupt output",
        "advisory": "https://github.com/Marak/colors.js/issues/285",
    },
    "faker.js": {
        "type": "malicious",
        "description": "Package was deliberately broken by the author, deleting all source code",
        "advisory": "https://github.com/Marak/Faker.js/issues/1046",
    },
    "node-ipc": {
        "type": "malicious",
        "description": "Package contained destructive malware that deleted files in protest of geopolitical events",
        "advisory": "CVE-2022-23812",
    },
    "coa": {
        "type": "malicious",
        "description": "Package was compromised with malicious code before being deprecated",
        "advisory": "CVE-2021-44906",
    },
    "rc": {
        "type": "malicious",
        "description": "Package was compromised via dependency confusion with malicious code added",
        "advisory": "CVE-2022-21225",
    },
    "ua-parser-js": {
        "type": "malicious",
        "description": "Package was compromised with malicious code that installed trojans and cryptominers",
        "advisory": "CVE-2022-25927",
    },
    "flatmap-stream": {
        "type": "malicious",
        "description": "Malicious package injected into event-stream dependency chain targeting cryptocurrency wallets",
        "advisory": "CVE-2018-16487",
    },
    "left-pad": {
        "type": "deprecated",
        "description": "Package was removed from npm registry causing widespread build failures",
        "advisory": "https://blog.npmjs.org/post/141577284765/kik-left-pad-and-npm",
    },
    "lodash": {
        "type": "vulnerable",
        "description": "Contains multiple prototype pollution vulnerabilities in older versions; use lodash@4.17.21+",
        "advisory": "CVE-2021-23337",
    },
    "minimist": {
        "type": "vulnerable",
        "description": "Contains prototype pollution vulnerability in versions below 1.2.6",
        "advisory": "CVE-2021-44906",
    },
    "node-fetch": {
        "type": "vulnerable",
        "description": "Contains URL request smuggling vulnerability in versions below 2.6.7 and 3.1.1",
        "advisory": "CVE-2022-0235",
    },
    "axios": {
        "type": "vulnerable",
        "description": "Contains server-side request forgery vulnerability in versions below 0.21.2",
        "advisory": "CVE-2021-3749",
    },
    "djongo": {
        "type": "malicious",
        "description": "Package with known SQL injection vulnerabilities; no longer maintained",
        "advisory": "CVE-2022-3730",
    },
    "moment": {
        "type": "deprecated",
        "description": "Legacy date library; no longer actively maintained with security fixes",
        "advisory": "https://momentjs.com/docs/",
    },
    "gulp": {
        "type": "deprecated",
        "description": "Legacy build system; no longer actively maintained",
        "advisory": "https://github.com/gulpjs/gulp",
    },
    "bower": {
        "type": "deprecated",
        "description": "Package manager that has been officially deprecated",
        "advisory": "https://bower.io/",
    },
    "jquery": {
        "type": "vulnerable",
        "description": "Older versions contain multiple XSS vulnerabilities; use jquery@3.5.0+",
        "advisory": "CVE-2020-11023",
    },
    "debug": {
        "type": "vulnerable",
        "description": "Contains regular expression denial of service (ReDoS) vulnerability in versions below 3.1.0",
        "advisory": "CVE-2017-16137",
    },
}

DISALLOWED_LICENSES = [
    "GPL-3.0-only",
    "GPL-3.0-or-later",
    "AGPL-3.0-only",
    "AGPL-3.0-or-later",
    "CC-BY-NC-4.0",
    "BUSL-1.1",
    "SSPL-1.0",
]

_DISALLOWED_BY_LOWER = {lic.lower(): lic for lic in DISALLOWED_LICENSES}

VULNERABLE_VERSION_RANGES: Dict[str, List[str]] = {
    "lodash": ["<4.17.21"],
    "minimist": ["<1.2.6"],
    "node-fetch": ["<2.6.7", "<3.1.1"],
    "axios": ["<0.21.2"],
    "jquery": ["<3.5.0"],
    "debug": ["<3.1.0"],
    "ansi-html": ["<0.0.8"],
    "nth-check": ["<2.0.1"],
    "glob-parent": ["<5.1.2"],
    "json5": ["<2.2.2"],
    "ua-parser-js": ["<0.7.30", "<1.0.1"],
    "semver-regex": ["<3.1.4"],
    "tmpl": ["<1.0.5"],
    "set-value": ["<4.1.0"],
    "browserslist": ["<4.16.5"],
    "ws": ["<7.4.6", "<6.2.2"],
    "cookiejar": ["<2.1.4"],
    "path-parse": ["<1.0.7"],
    "async": ["<2.6.4", "<3.2.2"],
    "toml": ["<3.0.0"],
    "simple-git": ["<3.15.0"],
}

PACKAGE_NAME_MATCHERS: Dict[str, List[str]] = {
    "event-stream": ["event-stream", "eventstream"],
    "colors.js": ["colors.js", "colors"],
    "faker.js": ["faker.js", "faker"],
    "lodash": ["lodash"],
    "moment": ["moment"],
    "jquery": ["jquery"],
}


def _normalize_version(value: Any) -> str:
    """Return a concrete version from simple pins/ranges, else an empty string."""
    if value is None:
        return ""
    text = str(value).strip()
    if not text:
        return ""
    if text.startswith((">", "<", "*", "||")):
        return ""
    text = text.lstrip("=^~vV ")
    match = re.match(r"^(\d+(?:\.\d+)*(?:-[0-9A-Za-z][0-9A-Za-z.-]*)?)", text)
    if not match:
        return ""
    remainder = text[match.end():]
    if remainder.startswith((".x", ".X", ".*")):
        return ""
    return match.group(1)


def _parse_version(version: str) -> Optional[Tuple[Tuple[int, ...], str]]:
    cleaned = str(version or "").strip().lstrip("vV=").strip()
    if not cleaned:
        return None
    match = re.match(r"^(\d+(?:\.\d+)*)(.*)$", cleaned)
    if not match:
        return None
    release = tuple(int(part) for part in match.group(1).split("."))
    suffix = match.group(2).strip()
    pre = ""
    if suffix and not suffix.startswith("+"):
        pre = suffix.lstrip("-._")
    return release, pre


def _compare_versions(left: str, right: str) -> Optional[int]:
    parsed_left = _parse_version(left)
    parsed_right = _parse_version(right)
    if parsed_left is None or parsed_right is None:
        return None
    left_release, left_pre = parsed_left
    right_release, right_pre = parsed_right
    width = max(len(left_release), len(right_release))
    left_padded = left_release + (0,) * (width - len(left_release))
    right_padded = right_release + (0,) * (width - len(right_release))
    if left_padded != right_padded:
        return -1 if left_padded < right_padded else 1
    if not left_pre and not right_pre:
        return 0
    if not left_pre:
        return 1
    if not right_pre:
        return -1

    def _tokens(value: str) -> List[Any]:
        return [
            int(tok) if tok.isdigit() else tok.lower()
            for tok in re.split(r"[.\-+]", value)
            if tok
        ]

    left_tokens = _tokens(left_pre)
    right_tokens = _tokens(right_pre)
    # Mixed numeric/string comparisons are not meaningful; compare as strings.
    if any(isinstance(t, int) for t in left_tokens + right_tokens) and not all(
        isinstance(t, int) for t in left_tokens + right_tokens
    ):
        left_tokens = [str(t) for t in left_tokens]
        right_tokens = [str(t) for t in right_tokens]
    width = max(len(left_tokens), len(right_tokens))
    for idx in range(width):
        left_tok = left_tokens[idx] if idx < len(left_tokens) else None
        right_tok = right_tokens[idx] if idx < len(right_tokens) else None
        if left_tok == right_tok:
            continue
        if left_tok is None:
            return -1
        if right_tok is None:
            return 1
        return -1 if left_tok < right_tok else 1
    return 0


def _parse_requirement_spec(text: str) -> Optional[Tuple[str, str]]:
    """Parse a PEP 508-style requirement into ``(name, concrete_version)``."""
    line = re.split(r"\s+#", str(text).strip(), maxsplit=1)[0].strip()
    if not line or line.startswith(("#", "-")):
        return None
    if line.startswith(("git+", "http://", "https://", "file:")):
        return None
    main = line.split(";", 1)[0].strip()
    match = re.match(
        r"^([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]*\])?\s*(.*)$",
        main,
    )
    if not match:
        return None
    name = match.group(1)
    rest = match.group(2).strip()
    version = ""
    pin = re.search(r"(?:===|==|~=)\s*([0-9][0-9A-Za-z.*+!-]*)", rest)
    if pin:
        version = _normalize_version(pin.group(1))
    elif rest.startswith(("^", "~")) and not rest.startswith("~="):
        version = _normalize_version(rest[1:])
    elif re.fullmatch(r"[0-9][0-9A-Za-z.+!-]*", rest):
        version = _normalize_version(rest)
    return name, version


class DependencyGovernanceScanner(BaseScanner):
    """
    Dependency governance scanner.

    Scans project dependencies for:
    - Known malicious or deprecated packages
    - Disallowed license patterns
    - Vulnerable version ranges
    """

    SCANNER_NAME = "dependency-governance"
    SCANNER_TYPE = ScanType.SCA
    SUPPORTED_FILES = [
        "requirements.txt", "Pipfile", "pyproject.toml",
        "package.json", "package-lock.json", "yarn.lock",
    ]

    def __init__(self, config: ScanConfig = None):
        super().__init__(config)

    async def scan(self, target: str, scan_id: str, **kwargs) -> List[Finding]:
        self.log_scan_start(target, scan_id)
        start_time = asyncio.get_event_loop().time()
        findings = []
        target_path = Path(target)

        try:
            dep_files = self._find_dependency_files(target_path)
            for dep_file in dep_files:
                file_findings = await self._scan_dependency_file(dep_file, scan_id, target_path)
                findings.extend(file_findings)

        except Exception as e:
            self.log_scan_error(scan_id, e)
            raise

        duration = asyncio.get_event_loop().time() - start_time
        self.log_scan_complete(scan_id, len(findings), duration)
        return findings

    async def is_available(self) -> bool:
        return True

    async def get_version(self) -> str:
        return "1.0.0"

    def _find_dependency_files(self, target_path: Path) -> List[Path]:
        if target_path.is_file():
            return [target_path]
        if not target_path.is_dir():
            return []
        dep_files: List[Path] = []
        for current_root, dirs, files in os.walk(target_path):
            dirs[:] = sorted(
                d for d in dirs if d.lower() not in _EXCLUDED_DIRS
            )
            for name in sorted(files):
                lowered = name.lower()
                if name in self.SUPPORTED_FILES:
                    dep_files.append(Path(current_root) / name)
                elif lowered.endswith(".txt") and (
                    lowered.startswith("requirements")
                    or (
                        lowered.endswith("-requirements.txt")
                        and lowered != "-requirements.txt"
                    )
                ):
                    dep_files.append(Path(current_root) / name)
        return dep_files

    async def _scan_dependency_file(
        self, dep_file: Path, scan_id: str, target_path: Path,
    ) -> List[Finding]:
        findings = []
        try:
            rel_path = str(dep_file.relative_to(target_path)) if target_path else str(dep_file)
        except ValueError:
            rel_path = str(dep_file)
        rel_path = rel_path.replace("\\", "/")

        try:
            content = dep_file.read_text(encoding="utf-8", errors="ignore")
        except Exception as e:
            logger.warning(f"Cannot read {dep_file}: {e}")
            return findings

        file_name = dep_file.name

        if file_name == "package.json":
            findings.extend(self._scan_package_json(content, scan_id, rel_path))
        elif file_name in ("requirements.txt", "Pipfile") or (
            file_name.lower().startswith("requirements") and file_name.lower().endswith(".txt")
        ) or file_name.lower().endswith("-requirements.txt"):
            if file_name == "Pipfile":
                findings.extend(self._scan_pipfile(content, scan_id, rel_path))
            else:
                findings.extend(self._scan_requirements(content, scan_id, rel_path))
        elif file_name == "pyproject.toml":
            findings.extend(self._scan_pyproject_toml(content, scan_id, rel_path))
        elif file_name in ("package-lock.json", "yarn.lock"):
            findings.extend(self._scan_lockfile(content, scan_id, rel_path, file_name))

        return findings

    @staticmethod
    def _slug(value: Any) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", str(value).lower()).strip("-")
        return slug or "finding"

    def _scan_package_json(self, content: str, scan_id: str, rel_path: str) -> List[Finding]:
        findings = []
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            logger.warning(f"Invalid JSON in {rel_path}")
            return findings
        if not isinstance(data, dict):
            return findings

        dep_sections = [
            ("dependencies", "production"),
            ("devDependencies", "dev"),
            ("peerDependencies", "peer"),
            ("optionalDependencies", "optional"),
        ]

        for section, dep_type in dep_sections:
            deps = data.get(section, {})
            if not isinstance(deps, dict):
                continue
            for pkg_name, pkg_version in deps.items():
                pkg_version = str(pkg_version) if not isinstance(pkg_version, str) else pkg_version
                findings.extend(self._check_package(pkg_name, pkg_version, scan_id, rel_path, dep_type))

        package_name = str(data.get("name") or "")
        for lic in self._extract_licenses(data.get("license")) + self._extract_licenses(data.get("licenses")):
            license_findings = self._check_license(
                lic, scan_id, rel_path, "package.json", package_name=package_name
            )
            findings.extend(license_findings)

        return findings

    @staticmethod
    def _extract_licenses(value: Any) -> List[str]:
        if value is None:
            return []
        if isinstance(value, str):
            return [value] if value.strip() else []
        if isinstance(value, dict):
            extracted = value.get("type") or value.get("name") or value.get("license")
            return [str(extracted)] if extracted else []
        if isinstance(value, list):
            results: List[str] = []
            for item in value:
                results.extend(DependencyGovernanceScanner._extract_licenses(item))
            return results
        return []

    def _scan_requirements(self, content: str, scan_id: str, rel_path: str) -> List[Finding]:
        findings: List[Finding] = []
        for line in content.splitlines():
            parsed = _parse_requirement_spec(line)
            if not parsed:
                continue
            pkg_name, pkg_version = parsed
            findings.extend(
                self._check_package(pkg_name, pkg_version, scan_id, rel_path, "pip")
            )
        return findings

    def _scan_pipfile(self, content: str, scan_id: str, rel_path: str) -> List[Finding]:
        findings: List[Finding] = []
        try:
            import tomllib
            data = tomllib.loads(content)
        except Exception:
            return self._scan_requirements(content, scan_id, rel_path)
        if not isinstance(data, dict):
            return findings
        for section in ("packages", "dev-packages"):
            deps = data.get(section)
            if not isinstance(deps, dict):
                continue
            for pkg_name, spec in deps.items():
                if isinstance(spec, dict):
                    raw_version = str(spec.get("version") or "")
                elif isinstance(spec, str):
                    raw_version = spec
                else:
                    raw_version = ""
                findings.extend(
                    self._check_package(
                        str(pkg_name),
                        _normalize_version(raw_version),
                        scan_id,
                        rel_path,
                        "pip",
                    )
                )
        return findings

    def _scan_pyproject_toml(self, content: str, scan_id: str, rel_path: str) -> List[Finding]:
        findings: List[Finding] = []
        data: Any = None
        try:
            import tomllib
            data = tomllib.loads(content)
        except Exception:
            data = None

        if isinstance(data, dict):
            project = data.get("project")
            if isinstance(project, dict):
                specs: List[str] = []
                raw_deps = project.get("dependencies")
                if isinstance(raw_deps, list):
                    specs.extend(str(s) for s in raw_deps if isinstance(s, str))
                optional = project.get("optional-dependencies")
                if isinstance(optional, dict):
                    for group in optional.values():
                        if isinstance(group, list):
                            specs.extend(str(s) for s in group if isinstance(s, str))
                for spec in specs:
                    parsed = _parse_requirement_spec(spec)
                    if not parsed:
                        continue
                    pkg_name, pkg_version = parsed
                    findings.extend(
                        self._check_package(pkg_name, pkg_version, scan_id, rel_path, "pip")
                    )

            tool = data.get("tool")
            poetry = tool.get("poetry") if isinstance(tool, dict) else None
            if isinstance(poetry, dict):
                groups: List[Any] = [
                    poetry.get("dependencies"),
                    poetry.get("dev-dependencies"),
                ]
                poetry_groups = poetry.get("group")
                if isinstance(poetry_groups, dict):
                    for group in poetry_groups.values():
                        if isinstance(group, dict):
                            groups.append(group.get("dependencies"))
                for group in groups:
                    if not isinstance(group, dict):
                        continue
                    for pkg_name, spec in group.items():
                        if str(pkg_name).lower() == "python":
                            continue
                        if isinstance(spec, dict):
                            raw_version = str(spec.get("version") or "")
                        elif isinstance(spec, str):
                            raw_version = spec
                        else:
                            raw_version = ""
                        findings.extend(
                            self._check_package(
                                str(pkg_name),
                                _normalize_version(raw_version),
                                scan_id,
                                rel_path,
                                "poetry",
                            )
                        )
            return findings

        # Fallback for environments without tomllib: parse line-oriented TOML.
        section = ""
        collecting_project_deps = False
        for raw_line in content.splitlines():
            stripped = raw_line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith("[") and stripped.endswith("]"):
                section = stripped.strip("[]").strip()
                collecting_project_deps = False
                continue
            if section == "project":
                if "dependencies" in stripped and "=" in stripped:
                    rhs = stripped.split("=", 1)[1].strip()
                    if rhs.startswith("["):
                        collecting_project_deps = "]" not in rhs
                        for quoted in re.findall(r"""["']([^"']+)["']""", rhs):
                            parsed = _parse_requirement_spec(quoted)
                            if parsed:
                                findings.extend(
                                    self._check_package(
                                        parsed[0], parsed[1], scan_id, rel_path, "pip"
                                    )
                                )
                    continue
                if collecting_project_deps:
                    for quoted in re.findall(r"""["']([^"']+)["']""", stripped):
                        parsed = _parse_requirement_spec(quoted)
                        if parsed:
                            findings.extend(
                                self._check_package(
                                    parsed[0], parsed[1], scan_id, rel_path, "pip"
                                )
                            )
                    if "]" in stripped:
                        collecting_project_deps = False
                    continue
            if section == "tool.poetry.dependencies" or (
                section.startswith("tool.poetry") and "dependencies" in section
            ):
                if "=" in stripped:
                    key, value = stripped.split("=", 1)
                    pkg_name = key.strip().strip('"').strip("'")
                    if pkg_name.lower() != "python":
                        raw_version = value.strip().strip('"').strip("'")
                        findings.extend(
                            self._check_package(
                                pkg_name,
                                _normalize_version(raw_version),
                                scan_id,
                                rel_path,
                                "poetry",
                            )
                        )
        return findings

    @staticmethod
    def _npm_package_from_path(key: str) -> str:
        key = str(key).strip()
        if not key:
            return ""
        if "node_modules/" in key:
            tail = key.rsplit("node_modules/", 1)[1]
            if tail.startswith("@"):
                parts = tail.split("/")
                return "/".join(parts[:2]) if len(parts) >= 2 else tail
            return tail.split("/", 1)[0]
        return ""

    def _scan_lockfile(self, content: str, scan_id: str, rel_path: str, file_name: str) -> List[Finding]:
        findings: List[Finding] = []
        seen_packages = set()
        seen_licenses = set()

        def _record(
            pkg_name: str,
            pkg_version: str,
            license_value: Any = None,
            dep_type: str = "npm",
        ) -> None:
            if not pkg_name:
                return
            normalized = _normalize_version(pkg_version)
            key = (pkg_name.lower(), normalized)
            if key not in seen_packages:
                seen_packages.add(key)
                findings.extend(
                    self._check_package(
                        pkg_name, normalized, scan_id, rel_path, dep_type
                    )
                )
            for lic in self._extract_licenses(license_value):
                license_key = (pkg_name.lower(), lic.strip().lower())
                if license_key in seen_licenses:
                    continue
                seen_licenses.add(license_key)
                findings.extend(
                    self._check_license(
                        lic, scan_id, rel_path, dep_type, package_name=pkg_name
                    )
                )

        if file_name == "package-lock.json":
            try:
                data = json.loads(content)
            except json.JSONDecodeError:
                logger.warning(f"Invalid JSON in {rel_path}")
                return findings
            if not isinstance(data, dict):
                return findings

            packages = data.get("packages")
            if isinstance(packages, dict):
                for pkg_path, pkg_info in packages.items():
                    if not isinstance(pkg_info, dict):
                        continue
                    pkg_name = self._npm_package_from_path(str(pkg_path))
                    if not pkg_name:
                        continue
                    _record(
                        pkg_name,
                        str(pkg_info.get("version") or ""),
                        pkg_info.get("license"),
                    )
                return findings

            dependencies = data.get("dependencies")
            if isinstance(dependencies, dict):
                def _walk_dependencies(deps: Dict[str, Any]) -> None:
                    for pkg_name, pkg_info in deps.items():
                        if not isinstance(pkg_info, dict):
                            continue
                        _record(
                            str(pkg_name),
                            str(pkg_info.get("version") or ""),
                            pkg_info.get("license"),
                        )
                        nested = pkg_info.get("dependencies")
                        if isinstance(nested, dict):
                            _walk_dependencies(nested)
                _walk_dependencies(dependencies)
            return findings

        # yarn.lock (v1 and Berry)
        current_name = ""
        current_version = ""
        for raw_line in content.splitlines():
            line = raw_line.rstrip()
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if not line[0].isspace():
                if current_name:
                    _record(current_name, current_version)
                header = line[:-1] if line.endswith(":") else line
                first_selector = header.split(",", 1)[0].strip().strip('"').strip("'")
                if first_selector.startswith("@"):
                    rest = first_selector[1:]
                    current_name = "@" + rest.split("@", 1)[0] if "@" in rest else first_selector
                else:
                    current_name = first_selector.split("@", 1)[0]
                current_version = ""
                continue
            stripped = line.strip()
            version_match = re.match(
                r"""^version[:\s]+["']?([^"'\s]+)["']?""", stripped
            )
            if version_match:
                current_version = version_match.group(1)
        if current_name:
            _record(current_name, current_version)
        return findings

    def _check_package(
        self, pkg_name: str, pkg_version: str, scan_id: str,
        rel_path: str, dep_type: str,
    ) -> List[Finding]:
        findings = []
        pkg_lower = str(pkg_name).lower().strip()
        normalized_version = _normalize_version(pkg_version)
        file_slug = self._slug(rel_path)
        dep_slug = self._slug(dep_type)

        matched_pkg = self._match_blocklist_package(pkg_lower)
        if matched_pkg:
            info = KNOWN_MALICIOUS_OR_DEPRECATED[matched_pkg]
            if info["type"] == "vulnerable" and normalized_version:
                vulnerable_ranges = VULNERABLE_VERSION_RANGES.get(matched_pkg, [])
                if not any(
                    self._is_version_in_range(normalized_version, version_range)
                    for version_range in vulnerable_ranges
                ):
                    matched_pkg = None
        if matched_pkg:
            info = KNOWN_MALICIOUS_OR_DEPRECATED[matched_pkg]
            severity = self._blocklist_severity(info["type"])
            findings.append(Finding(
                id=(
                    f"dep-gov-{scan_id}-blocklist-"
                    f"{self._slug(matched_pkg)}-{file_slug}-{dep_slug}"
                ),
                source="dependency-governance",
                rule_id=f"BLOCKLIST-{info['type'].upper()}-{matched_pkg}",
                title=f"{info['type'].title()} Package: {pkg_name}",
                description=f"{info['description']} (Type: {info['type']}, Advisory: {info['advisory']})",
                severity=severity,
                confidence="HIGH",
                location={
                    "file": rel_path,
                    "package": pkg_name,
                    "version": normalized_version,
                    "dependency_type": dep_type,
                },
                recommendation=f"Replace {pkg_name} with a maintained and secure alternative. "
                              f"See advisory: {info['advisory']}",
                scan_type=ScanType.SCA,
            ))

        vuln_ranges = VULNERABLE_VERSION_RANGES.get(pkg_lower, [])
        for vuln_range in vuln_ranges:
            if self._is_version_in_range(normalized_version, vuln_range):
                findings.append(Finding(
                    id=(
                        f"dep-gov-{scan_id}-vuln-range-"
                        f"{self._slug(pkg_lower)}-{self._slug(vuln_range)}-"
                        f"{file_slug}-{dep_slug}"
                    ),
                    source="dependency-governance",
                    rule_id=f"VULN-RANGE-{pkg_lower}",
                    title=f"Vulnerable Version: {pkg_name}@{normalized_version}",
                    description=f"The package {pkg_name}@{normalized_version} matches a known vulnerable "
                                f"version range ({vuln_range}). Update to a patched version.",
                    severity=Severity.HIGH,
                    confidence="HIGH",
                    location={
                        "file": rel_path,
                        "package": pkg_name,
                        "version": normalized_version,
                        "dependency_type": dep_type,
                    },
                    recommendation=f"Upgrade {pkg_name} to a version outside the vulnerable range {vuln_range}.",
                    scan_type=ScanType.SCA,
                ))

        return findings

    @staticmethod
    def _evaluate_license_expression(license_str: str) -> Tuple[bool, List[str]]:
        tokens = re.findall(r"\(|\)|[^\s()]+", license_str.strip())
        if not tokens:
            return True, []

        position = 0

        def parse_or() -> Tuple[Any, int]:
            nonlocal position
            nodes = [parse_and()]
            while position < len(tokens) and tokens[position].upper() == "OR":
                position += 1
                nodes.append(parse_and())
            return ("or", nodes) if len(nodes) > 1 else nodes[0]

        def parse_and() -> Tuple[Any, int]:
            nonlocal position
            nodes = [parse_atom()]
            while position < len(tokens) and tokens[position].upper() == "AND":
                position += 1
                nodes.append(parse_atom())
            return ("and", nodes) if len(nodes) > 1 else nodes[0]

        def parse_atom() -> Any:
            nonlocal position
            if position >= len(tokens):
                return ("id", "")
            token = tokens[position]
            if token == "(":
                position += 1
                node = parse_or()
                if position < len(tokens) and tokens[position] == ")":
                    position += 1
                return node
            position += 1
            identifier = token
            if position < len(tokens) and tokens[position].upper() == "WITH":
                position += 1
                if position < len(tokens) and tokens[position] != ")":
                    position += 1
            return ("id", identifier)

        tree = parse_or()

        def evaluate(node: Any) -> Tuple[bool, set]:
            kind = node[0]
            if kind == "id":
                identifier = node[1]
                lowered = identifier.lower()
                canonical = _DISALLOWED_BY_LOWER.get(lowered)
                if canonical:
                    return False, {canonical}
                return True, set()
            if kind == "or":
                allowed_any = False
                bad = set()
                for child in node[1]:
                    allowed, child_bad = evaluate(child)
                    if allowed:
                        allowed_any = True
                    else:
                        bad |= child_bad
                if allowed_any:
                    return True, set()
                return False, bad
            all_allowed = True
            bad = set()
            for child in node[1]:
                allowed, child_bad = evaluate(child)
                if not allowed:
                    all_allowed = False
                    bad |= child_bad
            return (True, set()) if all_allowed else (False, bad)

        allowed, disallowed = evaluate(tree)
        return allowed, sorted(disallowed)

    def _check_license(
        self, license_str: str, scan_id: str, rel_path: str, dep_type: str,
        package_name: str = "",
    ) -> List[Finding]:
        if not isinstance(license_str, str):
            return []
        allowed, disallowed = self._evaluate_license_expression(license_str)
        if allowed or not disallowed:
            return []
        findings = []
        file_slug = self._slug(rel_path)
        pkg_slug = self._slug(package_name) if package_name else "root"
        for disallowed_license in disallowed:
            findings.append(Finding(
                id=(
                    f"dep-gov-{scan_id}-license-"
                    f"{self._slug(disallowed_license)}-{file_slug}-{pkg_slug}"
                ),
                source="dependency-governance",
                rule_id=f"DISALLOWED-LICENSE-{disallowed_license}",
                title=f"Disallowed License: {disallowed_license}",
                description=f"The package at {rel_path} uses the {disallowed_license} license which is "
                            f"disallowed by governance policy.",
                severity=Severity.MEDIUM,
                confidence="HIGH",
                location={
                    "file": rel_path,
                    "license": disallowed_license,
                    **({"package": package_name} if package_name else {}),
                    "dependency_type": dep_type,
                },
                recommendation="Replace this dependency with an alternative that uses a permissive "
                              "license (MIT, Apache-2.0, BSD, ISC, etc.) or seek legal approval.",
                scan_type=ScanType.SCA,
            ))
        return findings

    def _match_blocklist_package(self, pkg_name: str) -> Optional[str]:
        for canonical, matchers in PACKAGE_NAME_MATCHERS.items():
            for matcher in matchers:
                if matcher.lower() == pkg_name:
                    return canonical
        if pkg_name in KNOWN_MALICIOUS_OR_DEPRECATED:
            return pkg_name
        return None

    def _blocklist_severity(self, block_type: str) -> Severity:
        if block_type == "malicious":
            return Severity.CRITICAL
        elif block_type == "vulnerable":
            return Severity.HIGH
        return Severity.MEDIUM

    def _is_version_in_range(self, version: str, version_range: str) -> bool:
        if not version or not version_range:
            return False
        match = re.match(r"^\s*(<=|>=|==|!=|<|>)\s*(.+?)\s*$", str(version_range))
        if not match:
            return False
        operator, boundary = match.group(1), match.group(2)
        tested = _normalize_version(version) or str(version).strip()
        comparison = _compare_versions(tested, boundary)
        if comparison is None:
            return False
        if operator == "<":
            return comparison < 0
        if operator == "<=":
            return comparison <= 0
        if operator == ">":
            return comparison > 0
        if operator == ">=":
            return comparison >= 0
        if operator == "==":
            return comparison == 0
        if operator == "!=":
            return comparison != 0
        return False
