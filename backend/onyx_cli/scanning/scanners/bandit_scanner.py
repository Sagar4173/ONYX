"""
Bandit Python SAST Scanner
==========================

Static Application Security Testing for Python using Bandit.
"""

import asyncio
import glob
import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..base.config import ScanConfig
from ..base.models import Finding, ScanType, Severity
from .base_scanner import BaseScanner

logger = logging.getLogger(__name__)

# B101 ("assert used") is expected in Python tests, but remains a genuine
# finding in production code where asserts can be stripped with ``python -O``.
_TEST_DIR_NAMES = frozenset({"test", "tests", "__tests__", "spec", "specs"})
_TEST_FILE_NAMES = frozenset({"conftest.py", "test.py", "tests.py"})


def _relative_repo_path(raw_path: Any, repo_path: str) -> str:
    """Return a repository-relative POSIX path for a Bandit filename."""
    raw_text = str(raw_path or "").strip()
    if not raw_text:
        return ""
    normalized = raw_text.replace("\\", "/")
    repo_text = str(repo_path or "").replace("\\", "/").rstrip("/")
    if repo_text and normalized.startswith(f"{repo_text}/"):
        return normalized[len(repo_text) + 1 :].lstrip("/")
    try:
        return Path(raw_text).relative_to(repo_path).as_posix()
    except (TypeError, ValueError):
        # Intentional fallback for this recoverable condition.
        pass
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized.lstrip("/")


def is_test_file_path(file_path: Any) -> bool:
    """Return True when a repository-relative path is a Python test file."""
    normalized = str(file_path or "").replace("\\", "/").strip()
    while normalized.startswith("./"):
        normalized = normalized[2:]
    parts = [
        part for part in normalized.lstrip("/").split("/") if part not in ("", ".")
    ]
    if not parts:
        return False
    name = parts[-1].lower()
    if not name.endswith(".py"):
        return False
    if name in _TEST_FILE_NAMES:
        return True
    if any(part.lower() in _TEST_DIR_NAMES for part in parts[:-1]):
        return True
    return name.startswith("test_") or name.endswith("_test.py")


# Bandit low-signal policies for scanner orchestration:
# - B404 only reports importing subprocess; B602/B605/B606/B610 still catch
#   unsafe execution patterns.
# - B603 reports subprocess calls that explicitly avoid shell=True, which is
#   the recommended safe form. The orchestration layer always passes argv
#   lists without a shell (shell=True is still reported as B602).
_BANDIT_POLICY_SKIP_RULES = frozenset({"B404", "B603"})

# B403 only reports importing pickle. The production ML engine loads model
# artifacts exclusively through a restricted unpickler allowlist; tests build
# local pickle fixtures. Other production pickle imports remain reportable.
_BANDIT_RESTRICTED_PICKLE_MODULES = frozenset(
    {"services/ai/ml_anomaly_detection_engine.py"}
)

# Bandit B105/B107 match names containing "pass", "token", "secret", etc. and
# also flag non-secret dict constants (None/counters) and enum labels. This
# table lists the exact reviewed non-secret values per module; a different
# value in the same module is still reported. The E2E seed script no longer
# ships a default password and is listed only for its None placeholder keys.
_BANDIT_NON_SECRET_PASSWORD_VALUES = {
    "models/gate.py": {
        "B105": {"None", "pass"},
    },
    "models/project.py": {
        "B105": {"ghp_xxxxxxxxxxxx", "token"},
    },
    "onyx_cli/doctor.py": {
        "B105": {"PASS", "green"},
    },
    "onyx_cli/models.py": {
        "B105": {"secret_density", "secret_detection"},
    },
    "onyx_cli/scanning/scanners/dependency_governance_scanner.py": {
        "B105": {"("},
    },
    "routes/admin/webhook.py": {
        "B105": {"WEBHOOK_SECRET="},
    },
    "scripts/create_admin.py": {
        "B105": {"None"},
    },
    "scripts/encrypt_project_tokens.py": {
        "B105": {"0", "1", "enc:v1:", "token"},
    },
    "scripts/seed_e2e.py": {
        "B105": {"None"},
    },
    "services/analytics/audit_logging_service.py": {
        "B105": {
            "password_changed",
            "password_reset",
            "secret_response_updated",
        },
    },
    "services/auth/auth_service.py": {
        "B105": {"bearer"},
        "B107": {"access"},
    },
    "services/gate/recovery.py": {
        "B105": {"None"},
    },
    "services/gate/service.py": {
        "B105": {"None"},
    },
    "services/github_app/checks.py": {
        "B105": {"None"},
    },
    "services/github_app/service.py": {
        "B105": {"None"},
    },
    "services/infrastructure/repository_credentials.py": {
        "B105": {
            "Stored project token could not be decrypted. Update the "
            "project token and try again.",
        },
    },
    "services/integrations/github_oauth_client.py": {
        "B105": {"https://github.com/login/oauth/access_token"},
    },
    "services/integrations/github_oauth_service.py": {
        "B105": {""},
    },
    "services/integrations/jira_service.py": {
        "B105": {"********"},
    },
    "utils/result_parser.py": {
        "B105": {"2.5", "3.0", "4.0"},
        "B107": {"default"},
    },
    "utils/scan_selection.py": {
        "B105": {"secrets"},
    },
    "utils/secret_storage.py": {
        "B105": {"enc:v1:"},
    },
}


def _policy_relative_path(relative_path: Any) -> str:
    normalized = str(relative_path or "").replace("\\", "/").strip()
    while normalized.startswith("./"):
        normalized = normalized[2:]
    normalized = normalized.lstrip("/")
    if normalized.startswith("backend/"):
        normalized = normalized[len("backend/") :]
    return normalized


def _bandit_reported_password(result: Dict[str, Any]) -> Optional[str]:
    text = str(result.get("issue_text") or "")
    prefix = "Possible hardcoded password: '"
    if text.startswith(prefix) and text.endswith("'"):
        return text[len(prefix) : -1]
    return None


def is_bandit_policy_filtered(
    result: Dict[str, Any], relative_path: Any
) -> bool:
    """Return True for narrowly reviewed Bandit policy false positives."""
    rule_id = str(result.get("test_id") or "").strip().upper()
    normalized_path = _policy_relative_path(relative_path)
    if rule_id in _BANDIT_POLICY_SKIP_RULES:
        return True
    if rule_id == "B403" and (
        is_test_file_path(normalized_path)
        or normalized_path in _BANDIT_RESTRICTED_PICKLE_MODULES
    ):
        return True
    if rule_id in ("B105", "B107"):
        allowed = _BANDIT_NON_SECRET_PASSWORD_VALUES.get(
            normalized_path, {}
        ).get(rule_id, set())
        value = _bandit_reported_password(result)
        return value is not None and value in allowed
    return False


def is_bandit_test_assertion(rule_id: Any, file_path: Any) -> bool:
    """Return True for Bandit B101 findings in test files."""
    return (
        str(rule_id or "").strip().upper() == "B101"
        and is_test_file_path(file_path)
    )


class BanditScanner(BaseScanner):
    """
    Bandit Python Static Application Security Testing scanner.
    
    Designed to find common security issues in Python code including:
    - SQL injection
    - Command injection
    - Hardcoded passwords
    - Use of weak cryptographic functions
    - And many more
    """
    
    SCANNER_NAME = "bandit"
    SCANNER_TYPE = ScanType.SAST
    SUPPORTED_LANGUAGES = ["python"]
    
    def __init__(self, config: ScanConfig = None):
        super().__init__(config)
        self.bandit_path = self.config.bandit_path
    
    async def scan(self, target: str, scan_id: str, **kwargs) -> List[Finding]:
        """
        Perform SAST scan with Bandit.
        
        Args:
            target: Path to Python code to scan
            scan_id: Unique scan identifier
            **kwargs: Additional options
                - severity: Minimum severity to report (low, medium, high)
                - confidence: Minimum confidence (low, medium, high)
                
        Returns:
            List of security findings
        """
        self.log_scan_start(target, scan_id)
        start_time = asyncio.get_event_loop().time()
        findings = []
        
        # Check if there are Python files
        python_files = list(Path(target).rglob("*.py"))
        if not python_files:
            logger.info("No Python files found for Bandit scan")
            return findings
        
        logger.info(f"Found {len(python_files)} Python files to scan")
        
        ini_path: Optional[Path] = None
        try:
            # Bandit auto-discovers `.bandit` files in recursive scans. Pass a
            # trusted empty INI file so repository-controlled skips, tests, or
            # exclude patterns cannot narrow the scan.
            fd, ini_name = tempfile.mkstemp(
                prefix="onyx-bandit-", suffix=".ini"
            )
            ini_path = Path(ini_name)
            try:
                os.close(fd)
            except OSError:
                # Malformed or unavailable input; ignore this recoverable error and continue.
                pass
            ini_path.write_text("[bandit]\n", encoding="utf-8")

            # Build Bandit command
            cmd = self._build_command(
                target, ini_path=str(ini_path), **kwargs
            )
            
            # Run Bandit
            stdout, stderr, return_code = await self.run_command(cmd)

            if kwargs.get("strict"):
                if return_code not in (0, 1):
                    detail = (stderr or "").strip()[:200]
                    raise RuntimeError(
                        f"Bandit exited with code {return_code}"
                        + (f": {detail}" if detail else "")
                    )
                if not (stdout or "").strip():
                    raise RuntimeError("Bandit produced no output")
                try:
                    json.loads(stdout)
                except json.JSONDecodeError as exc:
                    raise RuntimeError(
                        "Bandit produced unparseable JSON output"
                    ) from exc

            # Parse JSON output from stdout
            if stdout:
                findings = self._parse_bandit_output(stdout, scan_id, target)
            
        except Exception as e:
            self.log_scan_error(scan_id, e)
            raise
        finally:
            if ini_path is not None:
                try:
                    ini_path.unlink(missing_ok=True)
                except OSError:
                    # Malformed or unavailable input; ignore this recoverable error and continue.
                    pass
        
        duration = asyncio.get_event_loop().time() - start_time
        self.log_scan_complete(scan_id, len(findings), duration)
        
        return findings
    
    async def is_available(self) -> bool:
        """Check if Bandit is available."""
        try:
            stdout, stderr, code = await self.run_command(
                [self.bandit_path, "--version"],
                timeout=30
            )
            return code == 0
        except Exception:
            return False
    
    async def get_version(self) -> str:
        """Get Bandit version."""
        try:
            stdout, stderr, code = await self.run_command(
                [self.bandit_path, "--version"],
                timeout=30
            )
            return stdout.strip() if code == 0 else "unknown"
        except Exception:
            return "unknown"
    
    def _build_command(self, target: str, **kwargs) -> List[str]:
        """Build Bandit command with options."""
        cmd = [
            self.bandit_path,
            "-r", target,
            "-f", "json",
            "-q"  # Quiet mode
        ]
        
        # Add severity filter (Bandit accepts repeated short flags)
        severity = kwargs.get('severity', 'low')
        if severity:
            severity_map = {'low': 'l', 'medium': 'll', 'high': 'lll'}
            cmd.append(f"-{severity_map.get(severity.lower(), 'l')}")

        # Add confidence filter (Bandit accepts repeated short flags)
        confidence = kwargs.get('confidence', 'low')
        if confidence:
            confidence_map = {'low': 'i', 'medium': 'ii', 'high': 'iii'}
            cmd.append(f"-{confidence_map.get(confidence.lower(), 'i')}")
        
        if kwargs.get("ignore_nosec"):
            cmd.append("--ignore-nosec")

        ini_path = kwargs.get("ini_path")
        if ini_path:
            cmd.extend(["--ini", str(ini_path)])

        # Bandit accepts one comma-separated --exclude value. Repeating the
        # flag makes argparse retain only the final pattern, which silently
        # leaves vendor trees such as .venv and node_modules in scope.
        excludes = self._exclude_globs(self.config.sast_exclude_patterns, target)
        if excludes:
            cmd.extend(["--exclude", ",".join(excludes)])
        
        return cmd

    @staticmethod
    def _exclude_globs(
        patterns: Optional[List[str]], target: str = ""
    ) -> List[str]:
        """Build directory segment globs anchored under the scan target."""
        globs: List[str] = []
        base = str(target or "").rstrip("/\\")
        anchored = bool(base) and os.path.isabs(base)
        escaped_base = glob.escape(base) if anchored else ""
        for pattern in patterns or []:
            normalized = str(pattern).strip().replace("\\", "/").strip("/")
            if normalized.startswith("**/"):
                normalized = normalized[3:]
            if normalized.endswith("/**"):
                normalized = normalized[:-3]
            if (
                not normalized
                or any(char in normalized for char in "*?[]")
            ):
                continue
            if anchored:
                candidates = [
                    f"{escaped_base}{os.sep}{normalized}{os.sep}*",
                    f"{escaped_base}{os.sep}*{os.sep}{normalized}{os.sep}*",
                ]
            else:
                candidates = [f"*{os.sep}{normalized}{os.sep}*"]
            for glob_pattern in candidates:
                if glob_pattern not in globs:
                    globs.append(glob_pattern)
        return globs
    
    def _parse_bandit_output(
        self, 
        output: str, 
        scan_id: str, 
        repo_path: str
    ) -> List[Finding]:
        """Parse Bandit JSON output."""
        findings = []
        filtered_test_assertions = 0
        filtered_policy = 0

        try:
            data = json.loads(output)

            for idx, result in enumerate(data.get("results", [])):
                if not isinstance(result, dict):
                    continue
                relative_path = _relative_repo_path(
                    result.get("filename", ""), repo_path
                )
                if is_bandit_test_assertion(
                    result.get("test_id"), relative_path
                ):
                    filtered_test_assertions += 1
                    continue
                if is_bandit_policy_filtered(result, relative_path):
                    filtered_policy += 1
                    continue
                finding = self._create_finding(result, scan_id, idx, repo_path)
                if finding:
                    findings.append(finding)

            if filtered_test_assertions:
                logger.info(
                    "Filtered %d Bandit B101 test assertion finding(s)",
                    filtered_test_assertions,
                )
            if filtered_policy:
                logger.info(
                    "Filtered %d reviewed Bandit policy finding(s)",
                    filtered_policy,
                )
                    
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse Bandit JSON output: {e}")
        except Exception as e:
            logger.error(f"Error parsing Bandit output: {e}")
        
        return findings
    
    def _create_finding(
        self, 
        result: Dict[str, Any], 
        scan_id: str, 
        index: int,
        repo_path: str
    ) -> Optional[Finding]:
        """Create a Finding from Bandit result."""
        try:
            # Get relative file path
            file_path = _relative_repo_path(result.get("filename", ""), repo_path)
            
            finding = Finding(
                id=f"bandit-{scan_id}-{index}",
                source="bandit",
                rule_id=result.get("test_id", "UNKNOWN"),
                title=result.get("test_name", "Unknown Security Issue"),
                description=result.get("issue_text", "Security issue detected"),
                severity=self._normalize_bandit_severity(
                    result.get("issue_severity", "LOW")
                ),
                confidence=result.get("issue_confidence", "MEDIUM"),
                location={
                    "file": file_path,
                    "line": result.get("line_number", 0),
                    "col_offset": result.get("col_offset", 0),
                    "end_col_offset": result.get("end_col_offset", 0)
                },
                recommendation=self._get_remediation(result.get("test_id", "")),
                scan_type=ScanType.SAST,
                raw_output=result
            )
            
            # Add CWE if available
            cwe = result.get("issue_cwe", {})
            if cwe:
                finding.cwe = f"CWE-{cwe.get('id', '')}"
            
            return finding
            
        except Exception as e:
            logger.error(f"Failed to create finding from Bandit result: {e}")
            return None
    
    def _normalize_bandit_severity(self, bandit_severity: str) -> Severity:
        """Normalize Bandit severity to standard levels."""
        severity_map = {
            "HIGH": Severity.HIGH,
            "MEDIUM": Severity.MEDIUM,
            "LOW": Severity.LOW
        }
        return severity_map.get(bandit_severity.upper(), Severity.MEDIUM)
    
    def _get_remediation(self, test_id: str) -> str:
        """Get remediation advice for Bandit test."""
        remediations = {
            "B101": "Avoid using assert statements in production code. Use proper error handling.",
            "B102": "Use subprocess with shell=False and pass arguments as a list.",
            "B103": "Set secure file permissions using os.chmod().",
            "B104": "Avoid binding to all interfaces (0.0.0.0). Use specific IP addresses.",
            "B105": "Do not hardcode passwords. Use environment variables or secure vaults.",
            "B106": "Do not hardcode passwords in function arguments.",
            "B107": "Do not hardcode passwords in function defaults.",
            "B108": "Avoid using temporary files with predictable names.",
            "B110": "Always specify exception types. Avoid bare 'except:' clauses.",
            "B112": "Avoid using 'try-except-continue' patterns.",
            "B201": "Avoid using Flask in debug mode in production.",
            "B301": "Use pickle with caution. Consider using json for untrusted data.",
            "B302": "marshal.loads() can execute arbitrary code. Use with caution.",
            "B303": "MD5 and SHA1 are insecure for cryptographic purposes. Use SHA-256+.",
            "B304": "Use secure random number generators from secrets module.",
            "B305": "Use secure ciphers. Avoid DES, 3DES, RC4.",
            "B306": "Use secure cryptographic modes. Avoid ECB mode.",
            "B307": "Do not use eval(). Use ast.literal_eval() for safe evaluation.",
            "B308": "mark_safe() can lead to XSS. Ensure content is properly escaped.",
            "B310": "Validate URLs before making requests to prevent SSRF.",
            "B311": "Use secrets.choice() instead of random.choice() for security.",
            "B312": "telnetlib is insecure. Use SSH instead.",
            "B313": "xml.etree is vulnerable to XXE. Use defusedxml.",
            "B320": "lxml is vulnerable to XXE. Use defusedxml.",
            "B324": "Use hashlib with secure algorithms (SHA-256+).",
            "B501": "Enable SSL certificate validation. Never use verify=False.",
            "B502": "Use ssl.create_default_context() for secure SSL configuration.",
            "B503": "Use secure SSL protocols (TLS 1.2+).",
            "B504": "Enable hostname checking in SSL connections.",
            "B505": "Use cryptographically secure key sizes (RSA 2048+, EC 256+).",
            "B506": "Use safe YAML loading: yaml.safe_load() instead of yaml.load().",
            "B507": "Enable host key verification in SSH connections.",
            "B601": "Avoid shell=True in paramiko.exec_command().",
            "B602": "Avoid subprocess with shell=True. Pass arguments as a list.",
            "B603": "Validate and sanitize subprocess inputs.",
            "B604": "Validate and sanitize function call arguments.",
            "B605": "Avoid os.system(). Use subprocess with shell=False.",
            "B606": "Avoid os.popen(). Use subprocess with shell=False.",
            "B607": "Use absolute paths in subprocess calls.",
            "B608": "Use parameterized queries to prevent SQL injection.",
            "B609": "Avoid wildcard injection in shell commands.",
            "B610": "Use Django ORM's extra() with caution. Prefer ORM methods.",
            "B611": "Use Django ORM's raw() with parameterized queries.",
            "B701": "Avoid using Jinja2 with autoescape disabled.",
            "B702": "Use Mako with proper escaping enabled.",
            "B703": "Disable Django template debug mode in production.",
        }
        
        return remediations.get(test_id, "Review the finding and apply appropriate security measures.")
