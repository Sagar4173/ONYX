"""
CodeQL SAST Scanner
===================

Static Application Security Testing using GitHub CodeQL.
"""

import asyncio
import json
import logging
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import unquote, urlparse

from onyx_cli.scrub import scrub_text

from ..base.config import ScanConfig
from ..base.exceptions import ScannerError
from ..base.models import Finding, ScanType, Severity, sanitize_evidence
from .base_scanner import BaseScanner
from .diagnostics import extract_failure_detail

logger = logging.getLogger(__name__)

_MIN_CODEQL_RAM_MB = 2048
_DEFAULT_CODEQL_RAM_MB = 3072
# cgroup "unlimited" values are usually near 2^63 bytes.
_UNLIMITED_CGROUP_BYTES = 1 << 50
_CGROUP_MEMORY_FILES = (
    Path("/sys/fs/cgroup/memory.max"),
    Path("/sys/fs/cgroup/memory/memory.limit_in_bytes"),
)
_CODEQL_EXIT_HINTS = {
    32: "no source code was found",
    33: "query evaluation timed out",
    98: "query evaluation was canceled",
    99: "ran out of memory",
    100: "fatal internal error",
}


def _detect_container_memory_mb() -> Optional[int]:
    """Read the container/cgroup memory limit when one is configured."""
    for path in _CGROUP_MEMORY_FILES:
        try:
            raw = path.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeError):
            continue
        if not raw or raw == "max":
            continue
        try:
            limit_bytes = int(raw)
        except ValueError:
            continue
        if limit_bytes <= 0 or limit_bytes >= _UNLIMITED_CGROUP_BYTES:
            continue
        return max(1, limit_bytes // (1024 * 1024))
    return None


def _resolve_codeql_ram_mb(total_memory_mb: Optional[int] = None) -> int:
    """Choose an explicit CodeQL memory budget for the current container.

    CodeQL 2.27's security-and-quality suite needs more than the CLI's
    2048 MB minimum: in the 4 GB backend container ``--ram=2048`` leaves only
    a 692 MiB query-evaluator heap and exits 99 under load, while a cold
    3072 MB run succeeds with about a 2.9 GB peak. Reserve at least 1 GB (or
    25% for larger containers) for the API process and sibling scanners that
    run concurrently in the same container.
    """
    override = os.environ.get("ONYX_CODEQL_RAM_MB", "").strip()
    if override:
        try:
            parsed = int(override)
        except ValueError:
            parsed = 0
        if parsed > 0:
            return max(_MIN_CODEQL_RAM_MB, parsed)

    total = (
        total_memory_mb
        if total_memory_mb is not None
        else _detect_container_memory_mb()
    )
    if not total or total <= 0:
        return _DEFAULT_CODEQL_RAM_MB
    budget = min((total * 3) // 4, total - 1024)
    return max(_MIN_CODEQL_RAM_MB, int(budget))


def _codeql_failure_detail(code: int, stderr: Any, stdout: Any) -> str:
    detail = extract_failure_detail(stderr, stdout, limit=200)
    if code == 99:
        if not detail:
            return _CODEQL_EXIT_HINTS[99]
        if "out of memory" not in detail.lower():
            return f"ran out of memory: {detail}"
        return detail
    if detail:
        return detail
    return _CODEQL_EXIT_HINTS.get(code, "no output")


_EXCLUDED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "site-packages",
    "__pycache__",
    ".tox",
    ".nox",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "dist",
    "build",
    "coverage",
    "htmlcov",
    "test-results",
    "playwright-report",
    "storybook-static",
    "vendor",
    "target",
    ".next",
    ".nuxt",
    ".cache",
    ".vite",
    ".playwright-mcp",
    ".superpowers",
    "uploads",
    "scan-results",
    "security-reports",
    "temp",
}


class CodeQLScanner(BaseScanner):
    """
    GitHub CodeQL Static Application Security Testing scanner.

    Performs deep semantic code analysis to find security vulnerabilities.
    """

    SCANNER_NAME = "codeql"
    SCANNER_TYPE = ScanType.SAST
    SUPPORTED_LANGUAGES = ["python", "javascript", "java", "csharp", "cpp", "go"]

    def __init__(self, config: ScanConfig = None):
        super().__init__(config)
        self.codeql_path = self.config.codeql_path

    async def scan(self, target: str, scan_id: str, **kwargs) -> List[Finding]:
        """Perform SAST scan with CodeQL."""
        self.log_scan_start(target, scan_id)
        start_time = asyncio.get_event_loop().time()
        findings: List[Finding] = []
        db_path: Optional[str] = None

        try:
            languages = kwargs.get('languages') or self._detect_languages(target)
            if not languages:
                logger.info("No supported languages detected for CodeQL")
                return findings

            db_path = await self._create_database(target, languages, scan_id)

            for language in languages:
                lang_findings = await self._analyze_database(
                    db_path,
                    language,
                    scan_id,
                    query_suite=kwargs.get("query_suite"),
                    source_root=target,
                )
                findings.extend(lang_findings)

        except Exception as e:
            self.log_scan_error(scan_id, e)
            raise
        finally:
            if db_path:
                await self._cleanup_database(db_path)

        duration = asyncio.get_event_loop().time() - start_time
        self.log_scan_complete(scan_id, len(findings), duration)
        return findings

    async def is_available(self) -> bool:
        """Check if CodeQL is available."""
        try:
            stdout, stderr, code = await self.run_command(
                [self.codeql_path, "version"],
                timeout=30
            )
            return code == 0
        except Exception:
            return False

    async def get_version(self) -> str:
        """Get CodeQL version."""
        try:
            stdout, stderr, code = await self.run_command(
                [self.codeql_path, "version"],
                timeout=30
            )
            return stdout.strip() if code == 0 else "unknown"
        except Exception:
            return "unknown"

    def _detect_languages(self, repo_path: str) -> List[str]:
        """Detect supported languages in repository, skipping vendor dirs."""
        language_patterns = {
            "python": {".py"},
            "javascript": {".js", ".jsx", ".ts", ".tsx"},
            "java": {".java"},
            "csharp": {".cs"},
            "cpp": {".cpp", ".c", ".cc", ".cxx", ".h", ".hpp"},
            "go": {".go"},
        }
        extension_map: Dict[str, str] = {}
        for language, extensions in language_patterns.items():
            for ext in extensions:
                extension_map[ext] = language

        allowed = set(self.config.sast_languages or [])
        detected = set()
        root = Path(repo_path)
        if not root.is_dir():
            return []

        for current_root, dirs, files in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d not in _EXCLUDED_DIRS)
            for name in files:
                language = extension_map.get(Path(name).suffix.lower())
                if language and language in allowed:
                    detected.add(language)

        return [lang for lang in language_patterns if lang in detected]

    async def _create_database(
        self,
        repo_path: str,
        languages: List[str],
        scan_id: str
    ) -> str:
        """Create CodeQL databases, raising on failure and cleaning partials."""
        db_path = tempfile.mkdtemp(prefix=f"codeql-{scan_id}-")
        ram_mb = _resolve_codeql_ram_mb()

        try:
            for language in languages:
                lang_db_path = Path(db_path) / language
                cmd = [
                    self.codeql_path,
                    "database", "create",
                    str(lang_db_path),
                    "--language", language,
                    "--source-root", repo_path,
                    "--overwrite",
                    "--ram", str(ram_mb),
                ]
                logger.info("Creating CodeQL database for %s", language)
                try:
                    stdout, stderr, code = await self.run_command(cmd, timeout=600)
                except Exception as exc:
                    detail = scrub_text(str(exc), limit=240) or type(exc).__name__
                    raise ScannerError(
                        f"CodeQL database creation failed for {language}: {detail}",
                        scanner_name=self.SCANNER_NAME,
                    ) from exc
                if code != 0:
                    detail = _codeql_failure_detail(code, stderr, stdout)
                    raise ScannerError(
                        f"CodeQL database creation failed for {language} "
                        f"(exit {code}): {detail}",
                        scanner_name=self.SCANNER_NAME,
                    )
            return db_path
        except BaseException:
            await self._cleanup_database(db_path)
            raise

    def _build_query_suite(self, language: str, query_suite: Optional[str] = None) -> str:
        if query_suite:
            return query_suite
        return (
            f"codeql/{language}-queries:codeql-suites/"
            f"{language}-security-and-quality.qls"
        )

    async def _analyze_database(
        self,
        db_path: str,
        language: str,
        scan_id: str,
        query_suite: Optional[str] = None,
        source_root: Optional[str] = None,
    ) -> List[Finding]:
        """Analyze a CodeQL database and parse its SARIF output."""
        findings: List[Finding] = []
        lang_db_path = Path(db_path) / language

        if not lang_db_path.exists():
            raise ScannerError(
                f"CodeQL database not found for {language}",
                scanner_name=self.SCANNER_NAME,
            )

        output_file = Path(db_path) / f"{language}-results.sarif"
        cmd = [
            self.codeql_path,
            "database", "analyze",
            str(lang_db_path),
            self._build_query_suite(language, query_suite),
            "--format", "sarif-latest",
            "--output", str(output_file),
            "--ram", str(_resolve_codeql_ram_mb()),
        ]

        try:
            stdout, stderr, code = await self.run_command(cmd, timeout=900)
        except Exception as exc:
            detail = scrub_text(str(exc), limit=240) or type(exc).__name__
            raise ScannerError(
                f"CodeQL analysis failed for {language}: {detail}",
                scanner_name=self.SCANNER_NAME,
            ) from exc

        if code != 0:
            detail = _codeql_failure_detail(code, stderr, stdout)
            raise ScannerError(
                f"CodeQL analysis failed for {language} (exit {code}): {detail}",
                scanner_name=self.SCANNER_NAME,
            )
        if not output_file.is_file():
            raise ScannerError(
                f"CodeQL analysis produced no SARIF output for {language}",
                scanner_name=self.SCANNER_NAME,
            )

        findings = self._parse_sarif_output(
            str(output_file), scan_id, language, source_root=source_root
        )
        return findings

    def _parse_sarif_output(
        self,
        output_file: str,
        scan_id: str,
        language: str,
        source_root: Optional[str] = None,
    ) -> List[Finding]:
        """Parse CodeQL SARIF output."""
        findings: List[Finding] = []
        try:
            with open(output_file, 'r', encoding='utf-8') as f:
                sarif_data = json.load(f)
        except (OSError, json.JSONDecodeError) as exc:
            detail = scrub_text(str(exc), limit=200) or type(exc).__name__
            raise ScannerError(
                f"Failed to parse CodeQL SARIF output: {detail}",
                scanner_name=self.SCANNER_NAME,
            ) from exc

        if not isinstance(sarif_data, dict):
            raise ScannerError(
                "Failed to parse CodeQL SARIF output: root is not an object",
                scanner_name=self.SCANNER_NAME,
            )

        for run in sarif_data.get("runs", []) or []:
            if not isinstance(run, dict):
                continue
            for result in run.get("results", []) or []:
                if not isinstance(result, dict):
                    continue
                finding = self._create_finding_from_sarif(
                    result,
                    run,
                    scan_id,
                    language,
                    len(findings),
                    source_root=source_root,
                )
                if finding:
                    findings.append(finding)
        return findings

    def _normalize_sarif_uri(
        self, uri: str, source_root: Optional[str] = None
    ) -> str:
        if not uri:
            return ""
        normalized = str(uri).strip()
        if normalized.lower().startswith("file://"):
            parsed = urlparse(normalized)
            raw_path = parsed.path or ""
            if parsed.netloc and parsed.netloc.lower() not in ("", "localhost"):
                raw_path = f"//{parsed.netloc}{raw_path}"
            normalized = unquote(raw_path)
            if (
                os.name == "nt"
                and len(normalized) > 2
                and normalized[0] == "/"
                and normalized[2] == ":"
            ):
                normalized = normalized[1:]
        else:
            normalized = unquote(normalized)

        if source_root:
            try:
                root = Path(source_root).resolve()
                candidate = Path(normalized)
                if not candidate.is_absolute():
                    candidate = root / candidate
                candidate = candidate.resolve()
                try:
                    return candidate.relative_to(root).as_posix()
                except ValueError:
                    # CodeQL may report absolute paths; still return them
                    # relative to the scan root if they share a drive layout.
                    try:
                        return Path(os.path.relpath(candidate, root)).as_posix()
                    except ValueError:
                        return normalized
            except OSError:
                return normalized
        return normalized

    def _create_finding_from_sarif(
        self,
        result: Dict[str, Any],
        run: Dict[str, Any],
        scan_id: str,
        language: str,
        index: int,
        source_root: Optional[str] = None,
    ) -> Optional[Finding]:
        """Create Finding from SARIF result."""
        try:
            rule_id = result.get("ruleId", "unknown")
            rule_info = self._get_rule_info(run, rule_id)

            location: Dict[str, Any] = {}
            for loc in result.get("locations", []) or []:
                if not isinstance(loc, dict):
                    continue
                physical = loc.get("physicalLocation", {}) or {}
                artifact = physical.get("artifactLocation", {}) or {}
                region = physical.get("region", {}) or {}
                location = {
                    "file": self._normalize_sarif_uri(
                        artifact.get("uri", ""), source_root
                    ),
                    "line": region.get("startLine", 0),
                    "column": region.get("startColumn", 0),
                    "end_line": region.get("endLine"),
                    "end_column": region.get("endColumn")
                }
                break

            finding = Finding(
                id=f"codeql-{scan_id}-{index}",
                source="codeql",
                rule_id=rule_id,
                title=rule_info.get("name", rule_id),
                description=(result.get("message") or {}).get("text", ""),
                severity=self._normalize_codeql_severity(
                    ((rule_info.get("defaultConfiguration") or {}).get("level", "warning"))
                ),
                confidence="HIGH",
                location=location,
                recommendation=(rule_info.get("help") or {}).get("text", ""),
                scan_type=ScanType.SAST,
                raw_output=sanitize_evidence(result)
            )

            tags = (rule_info.get("properties") or {}).get("tags", []) or []
            for tag in tags:
                if isinstance(tag, str) and tag.startswith("external/cwe/cwe-"):
                    finding.cwe = tag.replace("external/cwe/", "").upper()
                    break

            return finding

        except Exception as e:
            logger.error(f"Failed to create finding from SARIF: {e}")
            return None

    def _get_rule_info(self, run: Dict[str, Any], rule_id: str) -> Dict:
        """Get rule information from SARIF run."""
        tool = (run.get("tool") or {}).get("driver", {}) or {}
        rules = tool.get("rules", []) or []

        for rule in rules:
            if isinstance(rule, dict) and rule.get("id") == rule_id:
                return rule
        return {}

    def _normalize_codeql_severity(self, level: str) -> Severity:
        """Normalize CodeQL severity level."""
        severity_map = {
            "error": Severity.HIGH,
            "warning": Severity.MEDIUM,
            "note": Severity.LOW,
            "none": Severity.INFO
        }
        return severity_map.get(str(level).lower(), Severity.MEDIUM)

    async def _cleanup_database(self, db_path: str):
        """Clean up CodeQL database."""
        try:
            shutil.rmtree(db_path, ignore_errors=True)
        except Exception as e:
            logger.error(f"Error cleaning up CodeQL database: {e}")
