"""
Safety Dependency Scanner
=========================

Python dependency vulnerability scanner using Safety.
"""

import asyncio
import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from onyx_cli.scrub import scrub_text

from ..base.config import ScanConfig
from ..base.exceptions import ScannerError
from ..base.models import Finding, ScanType, Severity, sanitize_evidence
from .base_scanner import BaseScanner
from .diagnostics import extract_failure_detail

logger = logging.getLogger(__name__)

_SAFETY_EXIT_REASONS = {
    65: "invalid authentication credentials",
    66: "too many requests",
    67: "unable to load local vulnerability database",
    68: "unable to fetch vulnerability database",
    69: "malformed vulnerability database",
    70: "invalid provided report",
    71: "invalid requirement",
    72: "email not verified",
    73: "enrollment failed",
    74: "machine identity unavailable",
    75: "enrollment failed (retryable)",
}


def _safety_exit_reason(return_code: int) -> Optional[str]:
    return _SAFETY_EXIT_REASONS.get(return_code)


def _safety_failure_detail(return_code: int, detail: str) -> str:
    reason = _safety_exit_reason(return_code)
    if not reason:
        return detail
    if not detail:
        return reason
    if reason.lower() in detail.lower():
        return detail
    return f"{reason}: {detail}"


EXCLUDED_DIRS = {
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
    ".eggs",
    "dist",
    "build",
    "vendor",
    "site-packages",
}

REQUIREMENT_FILE_NAMES = {
    "pipfile",
    "pipfile.lock",
    "poetry.lock",
    "pyproject.toml",
    "setup.py",
}


def _iter_dependency_files(root: Path) -> Iterable[Path]:
    if root.is_file():
        yield root
        return
    for current_root, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDED_DIRS)
        for name in sorted(files):
            lowered = name.lower()
            in_requirements_dir = Path(current_root).name.lower() == "requirements"
            if (
                (lowered.startswith("requirements") and lowered.endswith(".txt"))
                or (lowered.endswith("-requirements.txt") and lowered != "-requirements.txt")
                or (in_requirements_dir and lowered.endswith(".txt"))
                or lowered in REQUIREMENT_FILE_NAMES
            ):
                yield Path(current_root) / name


def _as_float(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def _extract_cvss_score(value: Any, _depth: int = 0) -> Optional[float]:
    if _depth > 6 or value is None:
        return None
    score = _as_float(value)
    if score is not None:
        return score
    if isinstance(value, dict):
        for key in (
            "base_score",
            "score",
            "cvss_score",
            "cvssv3",
            "cvss_v3",
            "cvssv2",
            "cvss_v2",
            "cvss",
            "severity",
        ):
            if key in value:
                found = _extract_cvss_score(value[key], _depth + 1)
                if found is not None:
                    return found
        for item in value.values():
            found = _extract_cvss_score(item, _depth + 1)
            if found is not None:
                return found
    if isinstance(value, (list, tuple)):
        for item in value:
            found = _extract_cvss_score(item, _depth + 1)
            if found is not None:
                return found
    return None


def severity_from_safety(vuln: Any) -> Severity:
    """Map Safety severity/CVSS data to ONYX severity without crashing."""
    if isinstance(vuln, (list, tuple)):
        return Severity.HIGH
    if not isinstance(vuln, dict):
        return Severity.HIGH

    raw_severity = vuln.get("severity")
    if isinstance(raw_severity, str):
        normalized = raw_severity.strip().lower()
        mapping = {
            "critical": Severity.CRITICAL,
            "high": Severity.HIGH,
            "medium": Severity.MEDIUM,
            "moderate": Severity.MEDIUM,
            "low": Severity.LOW,
            "info": Severity.INFO,
            "informational": Severity.INFO,
        }
        if normalized in mapping:
            return mapping[normalized]
        score = _as_float(normalized)
        if score is not None:
            raw_severity = score
    elif isinstance(raw_severity, dict):
        level = raw_severity.get("level") or raw_severity.get("severity")
        if isinstance(level, str) and level.strip().lower() in {
            "critical",
            "high",
            "medium",
            "moderate",
            "low",
            "info",
            "informational",
        }:
            return severity_from_safety({"severity": level})

    score = _extract_cvss_score(raw_severity)
    if score is None:
        score = _extract_cvss_score(vuln.get("cvss"))
    if score is None:
        score = _extract_cvss_score(vuln.get("cvss_score"))
    if score is None:
        score = _extract_cvss_score(vuln.get("cvss_v3"))
    if score is None:
        score = _extract_cvss_score(vuln.get("cvss_v2"))
    if score is not None:
        if score >= 9.0:
            return Severity.CRITICAL
        if score >= 7.0:
            return Severity.HIGH
        if score >= 4.0:
            return Severity.MEDIUM
        if score > 0:
            return Severity.LOW
    return Severity.HIGH


def _normalize_cve(value: Any) -> Optional[str]:
    if isinstance(value, (list, tuple)):
        for item in value:
            normalized = _normalize_cve(item)
            if normalized:
                return normalized
        return None
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _normalize_entry(
    vuln: Dict[str, Any],
    *,
    file_name: str = "",
    package_name: str = "",
    installed_version: str = "",
    vulnerable_spec: str = "",
) -> Dict[str, Any]:
    if isinstance(vuln, (list, tuple)):
        package = str(vuln[0]) if len(vuln) > 0 else (package_name or "unknown")
        spec = str(vuln[1]) if len(vuln) > 1 else vulnerable_spec
        installed = str(vuln[2]) if len(vuln) > 2 else (installed_version or "unknown")
        description = str(vuln[3]) if len(vuln) > 3 else "Vulnerability detected"
        vuln_id = str(vuln[4]) if len(vuln) > 4 else "UNKNOWN"
        return {
            "id": vuln_id,
            "package_name": package,
            "installed_version": installed,
            "advisory": description,
            "description": description,
            "vulnerable_spec": spec,
            "cve": None,
            "severity": None,
            "affected_versions": [],
            "safe_versions": [],
            "file": file_name,
            "raw": list(vuln),
        }

    vuln = vuln if isinstance(vuln, dict) else {}
    package = str(
        vuln.get("package_name")
        or vuln.get("name")
        or package_name
        or "unknown"
    )
    installed = str(
        vuln.get("installed_version")
        or vuln.get("version")
        or vuln.get("found")
        or installed_version
        or "unknown"
    )
    vuln_id = str(
        vuln.get("vulnerability_id")
        or vuln.get("id")
        or vuln.get("advisory_id")
        or "UNKNOWN"
    )
    description = (
        vuln.get("advisory")
        or vuln.get("description")
        or vuln.get("summary")
        or "Vulnerability detected"
    )
    affected = vuln.get("affected_versions")
    if not isinstance(affected, list):
        affected = [affected] if affected else []
    safe_versions = vuln.get("safe_versions") or vuln.get("fixed_versions") or []
    if not isinstance(safe_versions, list):
        safe_versions = [safe_versions] if safe_versions else []
    return {
        "id": vuln_id,
        "package_name": package,
        "installed_version": installed,
        "advisory": str(description),
        "description": str(description),
        "vulnerable_spec": str(
            vuln.get("vulnerable_spec")
            or vuln.get("spec")
            or vulnerable_spec
            or ""
        ),
        "cve": _normalize_cve(vuln.get("CVE") or vuln.get("cve") or vuln.get("cve_id")),
        "severity": vuln.get("severity"),
        "cvss": vuln.get("cvss") or vuln.get("cvss_score") or vuln.get("cvss_v3"),
        "affected_versions": affected,
        "safe_versions": safe_versions,
        "file": str(vuln.get("file") or vuln.get("filename") or file_name),
        "raw": vuln,
    }


def parse_safety_report_data(data: Any) -> List[Dict[str, Any]]:
    """Normalize Safety 1.x/2.x/3.x JSON report structures."""
    entries: List[Dict[str, Any]] = []

    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and "vulnerabilities" in item and not (
                "package_name" in item or "vulnerability_id" in item
            ):
                entries.extend(parse_safety_report_data(item))
            else:
                entries.append(_normalize_entry(item))
        return entries

    if not isinstance(data, dict):
        raise ValueError("Safety report is not a JSON object or list")

    files: Any = None
    if isinstance(data.get("scan_results"), dict):
        files = data["scan_results"].get("files")
    if files is None:
        files = data.get("files")

    if isinstance(files, list):
        for file_info in files:
            if not isinstance(file_info, dict):
                continue
            location = str(file_info.get("location") or file_info.get("path") or "")
            results = file_info.get("results")
            dependencies = None
            if isinstance(results, dict):
                dependencies = results.get("dependencies")
            if dependencies is None:
                dependencies = file_info.get("dependencies")
            if not isinstance(dependencies, list):
                continue
            for dep in dependencies:
                if not isinstance(dep, dict):
                    continue
                package = str(dep.get("name") or dep.get("package_name") or "unknown")
                installed = str(dep.get("found") or dep.get("version") or "")
                specifications = dep.get("specifications")
                if not isinstance(specifications, list) or not specifications:
                    specifications = [dep]
                for spec in specifications:
                    if not isinstance(spec, dict):
                        continue
                    vuln_container = spec.get("vulnerabilities")
                    known: Any = []
                    remediation: Dict[str, Any] = {}
                    if isinstance(vuln_container, dict):
                        known = vuln_container.get("known_vulnerabilities") or []
                        remediation = (
                            vuln_container.get("remediation")
                            if isinstance(vuln_container.get("remediation"), dict)
                            else {}
                        )
                    elif isinstance(vuln_container, list):
                        known = vuln_container
                    if not isinstance(known, list):
                        continue
                    spec_raw = str(spec.get("raw") or "")
                    for vuln in known:
                        if not isinstance(vuln, dict):
                            entries.append(
                                _normalize_entry(
                                    vuln,
                                    file_name=location,
                                    package_name=package,
                                    installed_version=installed,
                                    vulnerable_spec=spec_raw,
                                )
                            )
                            continue
                        if vuln.get("ignored"):
                            continue
                        normalized = _normalize_entry(
                            vuln,
                            file_name=location,
                            package_name=package,
                            installed_version=installed,
                            vulnerable_spec=spec_raw,
                        )
                        if remediation:
                            rec = remediation.get("recommended")
                            other = remediation.get("other_recommended") or []
                            safe = []
                            if rec:
                                safe.append(str(rec))
                            if isinstance(other, list):
                                safe.extend(str(v) for v in other)
                            if safe:
                                normalized["safe_versions"] = safe
                        entries.append(normalized)
        return entries

    if isinstance(data.get("vulnerabilities"), list):
        for item in data["vulnerabilities"]:
            entries.append(_normalize_entry(item))
        return entries

    if isinstance(data.get("dependencies"), list):
        for item in data["dependencies"]:
            entries.append(_normalize_entry(item))
        return entries

    # Empty, valid Safety report (e.g. no vulnerable packages).
    if "scan_results" in data or "files" in data or not data:
        return []

    raise ValueError("Unrecognized Safety report structure")


def _is_safety_report_candidate(data: Any) -> bool:
    """Return whether decoded data looks like an actual Safety JSON report."""
    if isinstance(data, dict):
        return any(
            key in data
            for key in (
                "vulnerabilities",
                "dependencies",
                "scan_results",
                "files",
                "report_meta",
                "scanned_packages",
                "affected_packages",
                "ignored_vulnerabilities",
                "remediations",
            )
        )
    if isinstance(data, list):
        entry_keys = {
            "package_name",
            "vulnerability_id",
            "advisory",
            "id",
            "vulnerabilities",
        }
        for item in data:
            if isinstance(item, dict):
                if not (set(item) & entry_keys):
                    return False
            elif isinstance(item, (list, tuple)):
                if len(item) < 3 or not all(
                    isinstance(part, str) for part in item[:3]
                ):
                    return False
            else:
                return False
        return True
    return False


def parse_safety_output(output: str) -> List[Dict[str, Any]]:
    """Parse JSON text produced by Safety into normalized vulnerability dicts."""
    cleaned = output.strip()
    if not cleaned:
        return []
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as decode_error:
        # Some Safety versions print informational banners before and after the
        # JSON report. Use raw_decode so trailing text does not reject a valid
        # report, skipping banner fragments such as `{}` or `[1, 2]`.
        decoder = json.JSONDecoder()
        last_error: Exception = decode_error
        saw_empty_list = False
        for idx, ch in enumerate(cleaned):
            if ch not in "{[":
                continue
            try:
                parsed, _end = decoder.raw_decode(cleaned, idx)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, list) and not parsed:
                # A valid legacy empty report. Keep scanning in case this was
                # a banner fragment before a populated report.
                saw_empty_list = True
                continue
            if not _is_safety_report_candidate(parsed):
                continue
            try:
                return parse_safety_report_data(parsed)
            except (TypeError, ValueError) as exc:
                last_error = exc
                continue
        if saw_empty_list:
            return []
        raise ValueError("Unrecognized Safety report structure") from last_error

    if data == [] or data == {}:
        return []
    if not _is_safety_report_candidate(data):
        raise ValueError("Unrecognized Safety report structure")
    return parse_safety_report_data(data)


class SafetyScanner(BaseScanner):
    """
    Safety dependency vulnerability scanner.

    Scans Python dependencies for known security vulnerabilities
    using the Safety database.
    """

    SCANNER_NAME = "safety"
    SCANNER_TYPE = ScanType.SCA
    SUPPORTED_FILES = ["requirements.txt", "Pipfile.lock", "poetry.lock", "setup.py"]

    def __init__(self, config: ScanConfig = None):
        super().__init__(config)
        self.safety_path = getattr(config, 'safety_path', 'safety')
        self.api_key = (
            getattr(config, 'safety_api_key', None)
            or os.environ.get("SAFETY_API_KEY")
            or None
        )
        self._major_version: Optional[int] = None

    async def scan(self, target: str, scan_id: str, **kwargs) -> List[Finding]:
        """
        Perform dependency vulnerability scan with Safety.

        Args:
            target: Path to requirements file or directory
            scan_id: Unique scan identifier
            **kwargs: Additional options
                - requirements_file: Specific requirements file to scan
                - stdin: Read from stdin (piped pip freeze output)

        Returns:
            List of vulnerability findings
        """
        self.log_scan_start(target, scan_id)
        start_time = asyncio.get_event_loop().time()
        findings: List[Finding] = []

        try:
            target_path = Path(target)
            if not target_path.exists():
                logger.warning("Safety scan target does not exist: %s", target)
                return findings

            specific_file = kwargs.get('requirements_file')
            req_files = self._find_requirements_files(target, specific_file)
            if not req_files:
                logger.info("No Python dependency files found in %s", target)
                return findings

            major = await self._detect_major_version()
            self._major_version = major
            if major >= 3 and not self.api_key:
                # Safety 3.x `scan` requires an authenticated platform session
                # (or API key) and prompts interactively without one. The
                # still-supported `check` command performs an unauthenticated
                # local vulnerability lookup and emits JSON.
                for req_file in req_files:
                    file_findings = await self._scan_requirements_file(
                        req_file,
                        scan_id,
                        len(findings),
                        major=major,
                        use_legacy_check=True,
                    )
                    findings.extend(file_findings)
            elif major >= 3:
                scan_path = target_path.resolve()
                filter_file: Optional[Path] = None
                if scan_path.is_file():
                    filter_file = scan_path
                    scan_path = scan_path.parent
                elif specific_file:
                    specific_path = Path(specific_file)
                    if not specific_path.is_absolute():
                        specific_path = scan_path / specific_path
                    if specific_path.exists() and specific_path.is_file():
                        filter_file = specific_path.resolve()
                        scan_path = specific_path.resolve().parent
                findings = await self._scan_target(
                    scan_path, scan_id, major, filter_file=filter_file
                )
            else:
                for req_file in req_files:
                    file_findings = await self._scan_requirements_file(
                        req_file, scan_id, len(findings), major=major
                    )
                    findings.extend(file_findings)

        except Exception as e:
            self.log_scan_error(scan_id, e)
            raise

        duration = asyncio.get_event_loop().time() - start_time
        self.log_scan_complete(scan_id, len(findings), duration)

        return findings

    async def scan_requirements(self, requirements_file: str, scan_id: str) -> List[Finding]:
        """Scan a specific requirements file."""
        return await self.scan(requirements_file, scan_id, requirements_file=requirements_file)

    async def is_available(self) -> bool:
        """Check if Safety is available."""
        try:
            stdout, stderr, code = await self.run_command(
                [self.safety_path, "--version"],
                timeout=30
            )
            return code == 0
        except Exception:
            return False

    async def get_version(self) -> str:
        """Get Safety version."""
        try:
            stdout, stderr, code = await self.run_command(
                [self.safety_path, "--version"],
                timeout=30
            )
            return stdout.strip() if code == 0 else "unknown"
        except Exception:
            return "unknown"

    async def _detect_major_version(self) -> int:
        try:
            stdout, stderr, code = await self.run_command(
                [self.safety_path, "--version"],
                timeout=30,
            )
        except Exception:
            return 3
        text = f"{stdout}\n{stderr}"
        match = re.search(r"(\d+)\.(\d+)", text)
        if code == 0 and match:
            return int(match.group(1))
        return 3

    def _find_requirements_files(
        self,
        target: str,
        specific_file: Optional[str] = None
    ) -> List[Path]:
        """Find all Python dependency files in target, pruning vendor dirs."""
        target_path = Path(target)
        if specific_file:
            specific_path = Path(specific_file)
            if not specific_path.is_absolute() and target_path.is_dir():
                specific_path = target_path / specific_path
            if specific_path.exists():
                return [specific_path] if specific_path.is_file() else list(
                    _iter_dependency_files(specific_path)
                )
            return []

        if target_path.is_file():
            return [target_path]
        if not target_path.is_dir():
            return []

        seen = set()
        req_files: List[Path] = []
        for path in _iter_dependency_files(target_path):
            if path.is_file() and path not in seen:
                seen.add(path)
                req_files.append(path)
        return sorted(req_files)

    async def _scan_requirements_file(
        self,
        req_file: Path,
        scan_id: str,
        start_index: int,
        major: int = 3,
        *,
        use_legacy_check: bool = False,
    ) -> List[Finding]:
        """Scan a single requirements file or project target."""
        return await self._scan_target(
            req_file,
            scan_id,
            major,
            start_index=start_index,
            use_legacy_check=use_legacy_check,
        )

    async def _scan_target(
        self,
        target: Path,
        scan_id: str,
        major: int = 3,
        *,
        start_index: int = 0,
        filter_file: Optional[Path] = None,
        use_legacy_check: bool = False,
    ) -> List[Finding]:
        cmd = self._build_command(
            str(target), major=major, use_legacy_check=use_legacy_check
        )
        # Pass an explicitly configured key through the environment, never
        # argv. A key inherited from SAFETY_API_KEY already reaches the child
        # process without copying it. Setting a key selects `safety scan`,
        # which uploads dependency metadata to Safety's cloud service.
        run_env = (
            {"SAFETY_API_KEY": self.api_key}
            if self.api_key
            and os.environ.get("SAFETY_API_KEY") != self.api_key
            else None
        )
        stdout, stderr, return_code = await self.run_command(cmd, env=run_env)

        stdout_text = stdout or ""
        stderr_text = stderr or ""
        entries: Optional[List[Dict[str, Any]]] = None
        parse_error: Optional[Exception] = None
        if stdout_text.strip():
            try:
                entries = parse_safety_output(stdout_text)
            except Exception as exc:  # JSON or schema error
                parse_error = exc

        accepted_codes = (0, 64) if major >= 3 else (0, 1, 64)
        if entries is None:
            if return_code == 0 and not stdout_text.strip() and major >= 3:
                # Valid "no output" only when Safety explicitly succeeds.
                return []
            detail = extract_failure_detail(stderr_text, stdout_text, limit=200)
            if parse_error is not None:
                detail = f"unparseable JSON output ({type(parse_error).__name__})" + (
                    f": {detail}" if detail else ""
                )
            elif not detail:
                detail = "no parseable JSON output"
            detail = _safety_failure_detail(return_code, detail)
            raise ScannerError(
                f"Safety scan failed (exit {return_code}): {detail}",
                scanner_name=self.SCANNER_NAME,
            )

        if return_code not in accepted_codes:
            detail = extract_failure_detail(stderr_text, "", limit=200)
            if not detail:
                detail = f"reported {len(entries)} finding(s) despite failure"
            detail = _safety_failure_detail(return_code, detail)
            raise ScannerError(
                f"Safety scan failed (exit {return_code}): {detail}",
                scanner_name=self.SCANNER_NAME,
            )

        findings: List[Finding] = []
        for entry in entries:
            entry_file = entry.get("file") or ""
            if filter_file is not None and entry_file:
                try:
                    candidate = Path(entry_file)
                    if not candidate.is_absolute():
                        candidate = target / candidate
                    if candidate.resolve() != filter_file.resolve():
                        continue
                except OSError:
                    # Malformed or unavailable input; ignore this recoverable error and continue.
                    pass
            finding = self._create_finding(
                entry,
                scan_id,
                start_index + len(findings),
                entry_file or str(target),
            )
            if finding:
                findings.append(finding)
        return findings

    def _build_command(
        self,
        requirements_file: str,
        major: int = 3,
        *,
        use_legacy_check: bool = False,
    ) -> List[str]:
        """Build Safety command with options for the detected major version."""
        if major >= 3:
            cmd = [self.safety_path, "--disable-optional-telemetry"]
            if not use_legacy_check:
                cmd.extend([
                    "scan",
                    "--target", requirements_file,
                    "--output", "json",
                ])
                return cmd
            cmd.extend([
                "check",
                "--file", requirements_file,
                "--json",
            ])
            return cmd

        cmd = [self.safety_path]
        cmd.extend([
            "check",
            "--file", requirements_file,
            "--json",
        ])
        return cmd

    def _parse_safety_output(
        self,
        output: str,
        scan_id: str,
        req_file: str,
        start_index: int
    ) -> List[Finding]:
        """Parse Safety JSON output."""
        findings: List[Finding] = []
        try:
            entries = parse_safety_output(output)
        except Exception as exc:
            detail = scrub_text(str(exc), limit=200) or type(exc).__name__
            raise ScannerError(
                f"Failed to parse Safety output: {detail}",
                scanner_name=self.SCANNER_NAME,
            ) from exc

        for idx, entry in enumerate(entries):
            finding = self._create_finding(
                entry,
                scan_id,
                start_index + idx,
                entry.get("file") or req_file,
            )
            if finding:
                findings.append(finding)
        return findings

    def _create_finding(
        self,
        vuln: Dict[str, Any],
        scan_id: str,
        index: int,
        req_file: str
    ) -> Optional[Finding]:
        """Create a Finding from normalized Safety vulnerability data."""
        try:
            if not isinstance(vuln, dict) or "package_name" not in vuln:
                vuln = _normalize_entry(vuln, file_name=req_file)
            package = vuln.get("package_name", "unknown")
            installed = vuln.get("installed_version", "unknown")
            vuln_id = vuln.get("id") or "UNKNOWN"
            description = vuln.get("advisory") or "Vulnerability detected"
            raw = vuln.get("raw") if isinstance(vuln.get("raw"), dict) else vuln

            finding = Finding(
                id=f"safety-{scan_id}-{index}",
                source="safety",
                rule_id=str(vuln_id),
                title=f"Vulnerable Dependency: {package}",
                description=str(description),
                severity=severity_from_safety(vuln),
                confidence="HIGH",
                location={
                    "file": vuln.get("file") or req_file,
                    "package": package,
                    "installed_version": installed,
                    "affected_versions": vuln.get("affected_versions") or [],
                    "vulnerable_spec": vuln.get("vulnerable_spec") or "",
                },
                recommendation=self._get_remediation(vuln, package),
                scan_type=ScanType.SCA,
                raw_output=sanitize_evidence(raw),
            )

            cve = vuln.get("cve")
            if cve:
                finding.cve = str(cve)
            return finding

        except Exception as e:
            logger.error(f"Failed to create finding from Safety vulnerability: {e}")
            return None

    def _determine_severity(self, vuln: Dict[str, Any]) -> Severity:
        """Determine severity from Safety vulnerability data."""
        return severity_from_safety(vuln)

    def _get_remediation(self, vuln: Dict[str, Any], package: str) -> str:
        """Get remediation advice for vulnerability."""
        if isinstance(vuln, dict):
            safe_versions = vuln.get("safe_versions", [])
            if safe_versions:
                versions = ", ".join(safe_versions) if isinstance(safe_versions, list) else safe_versions
                return f"Upgrade {package} to a safe version: {versions}"

        return f"Review and upgrade {package} to the latest secure version. Check the advisory for specific guidance."
