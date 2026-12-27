"""Local fix-first workflow for ONYX.

One finding at a time: run the gate profile, hand the finding to the existing
bounded fix-agent, show the validated diff, apply it only when explicitly
requested, then re-scan the patched file before claiming the fix is verified.
An optional repository test command provides a second, regression-focused
verification step; it is opt-in because tests execute repository code.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from onyx_cli.scan import (
    LocalScanError,
    LocalScanResult,
    run_local_scan,
)
from services.gate.diff import normalize_relative_path
from services.gate.matching import finding_key
from utils.scrub import scrub_text

EXIT_PROPOSED = 0
EXIT_FAILED = 1
EXIT_ERROR = 2

BULK_FIX_DEFAULT_LIMIT = 5
BULK_FIX_MAX_LIMIT = 10
_SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}

_MAX_FIX_BYTES = 1_000_000
_MAX_TEST_OUTPUT = 4000
_DEFAULT_TEST_TIMEOUT = 300
_SCANNER_ALIASES = {
    "detect-secrets": "detect_secrets",
    "owasp-zap": "owasp_zap",
}

# Repository tests are untrusted code from the scanned project's perspective.
# Do not hand them the credentials ONYX loaded for its own provider, database,
# or service integrations.
_SECRET_ENV_PREFIXES = (
    "ONYX_",
    "OPENROUTER_",
    "MONGODB_",
    "ATLAS_",
    "JWT_",
    "ENCRYPTION_",
    "OPENAI_",
    "ANTHROPIC_",
    "GROQ_",
    "AWS_",
    "AZURE_",
    "GCP_",
)
_SECRET_ENV_SUFFIXES = (
    "_TOKEN",
    "_SECRET",
    "_PASSWORD",
    "_API_KEY",
    "_PRIVATE_KEY",
    "_CREDENTIALS",
)
_SECRET_ENV_NAMES = frozenset(
    {
        "DATABASE_URL",
        "REDIS_URL",
        "SECRET_KEY",
        "GOOGLE_APPLICATION_CREDENTIALS",
    }
)


class LocalFixError(Exception):
    """An expected local-fix failure worth exit code 2."""


@dataclass
class TestRunResult:
    """Outcome of one repository test command."""

    command: str
    passed: bool
    exit_code: Optional[int] = None
    output: str = ""
    timed_out: bool = False

    def as_dict(self) -> Dict[str, Any]:
        return {
            "command": self.command,
            "passed": self.passed,
            "exit_code": self.exit_code,
            "output": self.output,
            "timed_out": self.timed_out,
        }


@dataclass
class LocalFixResult:
    status: str
    path: str
    finding: Dict[str, Any]
    diff: str = ""
    applied: bool = False
    verified: Optional[bool] = None
    verification_error: str = ""
    remaining: List[Dict[str, Any]] = field(default_factory=list)
    model_used: str = ""
    tests: Optional[Dict[str, Any]] = None

    @property
    def exit_code(self) -> int:
        return {
            "proposed": EXIT_PROPOSED,
            "verified": EXIT_PROPOSED,
            "failed": EXIT_FAILED,
            "error": EXIT_ERROR,
        }.get(self.status, EXIT_ERROR)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "exit_code": self.exit_code,
            "path": self.path,
            "finding": dict(self.finding),
            "diff": self.diff,
            "applied": self.applied,
            "verified": self.verified,
            "verification_error": self.verification_error,
            "remaining": list(self.remaining),
            "model_used": self.model_used,
            "tests": dict(self.tests) if self.tests else None,
        }


@dataclass
class BulkLocalFixResult:
    """Aggregate outcome of a bounded bulk fix run."""

    status: str
    path: str
    max_fixes: int
    fixes: List[LocalFixResult] = field(default_factory=list)
    skipped_over_limit: int = 0
    skipped_unsupported: List[Dict[str, Any]] = field(default_factory=list)
    tests: Optional[Dict[str, Any]] = None

    @property
    def exit_code(self) -> int:
        return {
            "proposed": EXIT_PROPOSED,
            "verified": EXIT_PROPOSED,
            "partial": EXIT_FAILED,
            "failed": EXIT_FAILED,
            "error": EXIT_ERROR,
        }.get(self.status, EXIT_ERROR)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "exit_code": self.exit_code,
            "path": self.path,
            "max_fixes": self.max_fixes,
            "fixes": [fix.as_dict() for fix in self.fixes],
            "skipped_over_limit": self.skipped_over_limit,
            "skipped_unsupported": [
                {
                    "rule_id": finding.get("rule_id"),
                    "file": finding.get("file"),
                    "line": finding.get("line"),
                }
                for finding in self.skipped_unsupported
            ],
            "tests": dict(self.tests) if self.tests else None,
        }


def _normalize_file(root: Path, value: str) -> str:
    normalized = normalize_relative_path(value, root)
    if not normalized:
        raise LocalFixError(
            "Finding file must be inside the scanned directory"
        )
    return normalized


def _resolve_target(root: Path, file_path: str) -> Path:
    normalized = _normalize_file(root, file_path)
    root_resolved = root.resolve()
    target = root / normalized
    if target.is_symlink():
        raise LocalFixError("Refusing to fix a symbolic link")
    try:
        resolved = target.resolve(strict=True)
    except OSError as exc:
        raise LocalFixError(f"Finding file does not exist: {normalized}") from exc
    if not resolved.is_relative_to(root_resolved) or not resolved.is_file():
        raise LocalFixError(
            "Finding file must be a regular file inside the scanned directory"
        )
    try:
        size = resolved.stat().st_size
        raw = resolved.read_bytes()
    except OSError as exc:
        raise LocalFixError(f"Could not read {normalized}: {exc}") from exc
    if size > _MAX_FIX_BYTES:
        raise LocalFixError(
            f"Refusing to fix {normalized}: file exceeds {_MAX_FIX_BYTES} bytes"
        )
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise LocalFixError(
            f"Refusing to fix {normalized}: only UTF-8 text files are supported"
        ) from exc
    return resolved


def select_finding(
    result: LocalScanResult,
    rule_id: str,
    file_path: str,
    line: Optional[int] = None,
) -> Dict[str, Any]:
    """Pick exactly one finding from a local scan result."""
    rule = (rule_id or "").strip()
    if not rule:
        raise LocalFixError("A finding rule ID is required")
    root = Path(result.root)
    normalized = _normalize_file(root, file_path)
    candidates = [
        finding
        for finding in result.findings
        if finding.get("rule_id") == rule
        and finding.get("file") == normalized
    ]
    if not candidates:
        raise LocalFixError(
            f"No {rule} finding for {normalized} in the scan result"
        )
    if line is not None:
        exact = [
            finding
            for finding in candidates
            if int(finding.get("line") or 0) == int(line)
        ]
        if exact:
            return exact[0]
        available = sorted(
            {
                int(finding.get("line") or 0)
                for finding in candidates
            }
        )
        raise LocalFixError(
            f"No {rule} finding at {normalized}:{line}. "
            f"Available lines: {', '.join(str(value) for value in available)}"
        )
    if len(candidates) > 1:
        available = sorted(
            {
                int(finding.get("line") or 0)
                for finding in candidates
            }
        )
        raise LocalFixError(
            f"Multiple {rule} findings for {normalized}; pass --line "
            f"(available: {', '.join(str(value) for value in available)})"
        )
    return candidates[0]


def select_findings(
    result: LocalScanResult,
    rule_id: str = "",
    file_path: str = "",
    limit: int = BULK_FIX_DEFAULT_LIMIT,
):
    """Pick a bounded, deterministic batch of findings for bulk fixing.

    Returns ``(selected, skipped_unsupported, skipped_over_limit)``. Findings
    without a usable file or line are reported separately and do not consume
    the limit.
    """
    if limit < 1 or limit > BULK_FIX_MAX_LIMIT:
        raise LocalFixError(
            f"--max-fixes must be between 1 and {BULK_FIX_MAX_LIMIT}"
        )
    root = Path(result.root)
    rule = (rule_id or "").strip()
    file_filter = _normalize_file(root, file_path) if file_path else None

    candidates: List[Dict[str, Any]] = []
    unsupported: List[Dict[str, Any]] = []
    for finding in result.findings:
        if rule and finding.get("rule_id") != rule:
            continue
        raw_file = str(finding.get("file") or "")
        if file_filter and (
            not raw_file or _normalize_file(root, raw_file) != file_filter
        ):
            continue
        if not raw_file or int(finding.get("line") or 0) <= 0:
            unsupported.append(dict(finding))
            continue
        entry = dict(finding)
        entry["file"] = _normalize_file(root, raw_file)
        candidates.append(entry)

    candidates.sort(
        key=lambda finding: (
            _SEVERITY_RANK.get(
                str(finding.get("severity") or "").strip().lower(), 5
            ),
            str(finding.get("file") or ""),
            int(finding.get("line") or 0),
            str(finding.get("rule_id") or ""),
        )
    )
    if not candidates:
        if not rule and not file_filter:
            if result.findings:
                raise LocalFixError(
                    "No findings to fix; findings need a file and line"
                )
            raise LocalFixError("No findings to fix")
        raise LocalFixError("No findings matched the requested filters")
    selected = candidates[:limit]
    skipped_over_limit = max(0, len(candidates) - limit)
    return selected, unsupported, skipped_over_limit


def _to_vulnerability_finding(payload: Dict[str, Any]):
    from models.base import ScannerType, SeverityLevel
    from models.report import VulnerabilityFinding

    source = str(payload.get("source") or "")
    scanner_value = _SCANNER_ALIASES.get(source, source)
    try:
        scanner = ScannerType(scanner_value)
    except ValueError as exc:
        raise LocalFixError(
            f"Auto-fix does not support scanner {source!r}"
        ) from exc
    severity_value = str(payload.get("severity") or "medium").lower()
    try:
        severity = SeverityLevel(severity_value)
    except ValueError as exc:
        raise LocalFixError(
            f"Auto-fix does not support severity {severity_value!r}"
        ) from exc
    line = int(payload.get("line") or 0)
    file_path = str(payload.get("file") or "")
    rule_id = str(payload.get("rule_id") or "")
    return VulnerabilityFinding(
        id=f"{rule_id}:{file_path}:{line}",
        scanner=scanner,
        rule_id=rule_id,
        title=str(payload.get("title") or rule_id or "Security finding"),
        description=str(payload.get("description") or ""),
        severity=severity,
        file_path=file_path,
        line_start=line or None,
        line_end=line or None,
    )


async def _guidance_for(finding) -> str:
    try:
        from services.ai.fix_runner import _guidance_for as retrieve_guidance

        return await retrieve_guidance(finding)
    except Exception as exc:
        detail = scrub_text(str(exc), limit=200) or type(exc).__name__
        print(
            f"ONYX fix warning: remediation guidance unavailable: {detail}",
            file=sys.stderr,
        )
        return ""


async def _run_agent(root: Path, finding):
    from services.ai.fix_agent import run_fix_agent

    guidance = await _guidance_for(finding)
    return await run_fix_agent(
        workspace=root,
        finding=finding,
        guidance=guidance,
    )


def _write_atomic_bytes(path: Path, data: bytes) -> None:
    mode = stat.S_IMODE(path.stat().st_mode)
    fd, tmp_name = tempfile.mkstemp(
        dir=str(path.parent),
        prefix=f".{path.name}.onyx-",
        suffix=".tmp",
    )
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except Exception:
        try:
            tmp.unlink()
        except OSError:
            # Malformed or unavailable input; ignore this recoverable error and continue.
            pass
        raise


def _write_patch(path: Path, content: str) -> None:
    _write_atomic_bytes(path, content.encode("utf-8"))


def _restore(path: Path, original: bytes) -> bool:
    try:
        _write_atomic_bytes(path, original)
        return True
    except OSError as exc:
        print(
            f"ONYX fix warning: could not restore {path}: {exc}",
            file=sys.stderr,
        )
        return False


def _test_environment() -> Dict[str, str]:
    """Return the current environment without ONYX and provider secrets."""
    environment: Dict[str, str] = {}
    for key, value in os.environ.items():
        upper = key.upper()
        if upper in _SECRET_ENV_NAMES:
            continue
        if any(upper.startswith(prefix) for prefix in _SECRET_ENV_PREFIXES):
            continue
        if any(upper.endswith(suffix) for suffix in _SECRET_ENV_SUFFIXES):
            continue
        environment[key] = value
    return environment


def _format_test_output(stdout: Any, stderr: Any) -> str:
    parts: List[str] = []
    for value in (stdout, stderr):
        if not value:
            continue
        if isinstance(value, bytes):
            text = value.decode("utf-8", errors="replace")
        else:
            text = str(value)
        if text.strip():
            parts.append(text.rstrip())
    combined = "\n".join(parts)
    if len(combined) > _MAX_TEST_OUTPUT:
        combined = combined[-_MAX_TEST_OUTPUT:]
    return scrub_text(combined, limit=_MAX_TEST_OUTPUT)


def _kill_process_tree(process: subprocess.Popen) -> None:
    """Best-effort termination of a timed-out test process and its children."""
    if os.name == "nt":
        try:
            taskkill = os.path.join(
                os.environ.get("SystemRoot", r"C:\Windows"),
                "System32",
                "taskkill.exe",
            )
            subprocess.run(
                [taskkill, "/F", "/T", "/PID", str(process.pid)],
                capture_output=True,
                check=False,
            )
            return
        except OSError:
            # Malformed or unavailable input; ignore this recoverable error and continue.
            pass
    else:
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
            return
        except (OSError, ProcessLookupError):
            # Intentional fallback for this recoverable condition.
            pass
    try:
        process.kill()
    except OSError:
        # Malformed or unavailable input; ignore this recoverable error and continue.
        pass


def _split_test_command(command: str) -> List[str]:
    """Split a test command with simple single/double-quote handling.

    The command is executed directly, not through a shell, so operators such
    as pipes and redirection are not interpreted. Use a wrapper script when a
    repository needs shell features.
    """
    args: List[str] = []
    current: List[str] = []
    token_started = False
    quote: Optional[str] = None
    for char in command:
        if quote is not None:
            if char == quote:
                quote = None
            else:
                current.append(char)
        elif char in ("'", '"'):
            quote = char
            token_started = True
        elif char.isspace():
            if token_started or current:
                args.append("".join(current))
                current = []
                token_started = False
        else:
            current.append(char)
            token_started = True
    if quote is not None:
        raise LocalFixError("Unterminated quote in test command")
    if token_started or current:
        args.append("".join(current))
    if not args:
        raise LocalFixError("Test command is empty")
    return args


def _resolve_test_executable(token: str) -> str:
    """Resolve a command name on PATH without invoking a shell.

    Paths are left untouched so subprocess resolves them against the scan
    root; the fallback keeps the original token when lookup fails.
    """
    return shutil.which(token) or token


def _run_tests(
    root: Path,
    command: str,
    timeout: float = _DEFAULT_TEST_TIMEOUT,
) -> TestRunResult:
    """Run one repository test command with a bounded timeout.

    The command is explicit user intent and is split into arguments, then run
    directly without a shell. ONYX and provider credentials are removed from
    the child environment, and captured output is redacted before it is stored
    or printed.
    """
    try:
        args = _split_test_command(command)
    except LocalFixError as exc:
        return TestRunResult(
            command=command,
            passed=False,
            output=str(exc),
        )
    args[0] = _resolve_test_executable(args[0])

    options: Dict[str, Any] = {}
    if os.name == "nt":
        options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        options["start_new_session"] = True
    try:
        process = subprocess.Popen(
            args,
            cwd=str(root),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=_test_environment(),
            **options,
        )
    except OSError as exc:
        detail = scrub_text(
            f"Could not start the test command: {exc}",
            limit=_MAX_TEST_OUTPUT,
        )
        return TestRunResult(
            command=command,
            passed=False,
            output=detail,
        )

    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_process_tree(process)
        try:
            stdout, stderr = process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            stdout, stderr = process.communicate()
        return TestRunResult(
            command=command,
            passed=False,
            exit_code=None,
            output=_format_test_output(stdout, stderr),
            timed_out=True,
        )
    return TestRunResult(
        command=command,
        passed=process.returncode == 0,
        exit_code=process.returncode,
        output=_format_test_output(stdout, stderr),
    )


def _has_pytest_config(root: Path) -> bool:
    if (root / "pytest.ini").is_file():
        return True
    if (root / "conftest.py").is_file():
        return True
    for name in ("pyproject.toml", "tox.ini", "setup.cfg"):
        path = root / name
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "[tool.pytest" in text or "[pytest]" in text or "[tool:pytest]" in text:
            return True
    return False


def _has_python_tests_without_config(root: Path) -> bool:
    if not (root / "tests").is_dir():
        return False
    if next(root.glob("*.py"), None) is not None:
        return True
    for name in (
        "pyproject.toml",
        "setup.py",
        "setup.cfg",
        "requirements.txt",
        "Pipfile",
    ):
        if (root / name).is_file():
            return True
    return False


def _python_executable(root: Path) -> str:
    candidates = (
        (".venv", "Scripts", "python.exe"),
        ("venv", "Scripts", "python.exe"),
    ) if os.name == "nt" else (
        (".venv", "bin", "python"),
        ("venv", "bin", "python"),
    )
    for parts in candidates:
        path = root.joinpath(*parts)
        if path.is_file():
            return str(path)
    return sys.executable


def _package_test_script(root: Path) -> bool:
    path = root / "package.json"
    if not path.is_file():
        return False
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    scripts = payload.get("scripts") if isinstance(payload, dict) else None
    if not isinstance(scripts, dict):
        return False
    command = scripts.get("test")
    if not isinstance(command, str):
        return False
    normalized = command.strip().lower()
    return bool(normalized) and "no test specified" not in normalized


def detect_test_command(root: Path) -> Optional[str]:
    """Detect one conventional test command for a repository root.

    Detection is intentionally conservative and deterministic. Polyglot
    repositories should pass ``--test-command`` explicitly.
    """
    root = Path(root)
    if _has_pytest_config(root):
        return f'"{_python_executable(root)}" -m pytest -q'
    if _package_test_script(root):
        return "npm test"
    if _has_python_tests_without_config(root):
        return f'"{_python_executable(root)}" -m pytest -q'
    if (root / "go.mod").is_file():
        return "go test ./..."
    if (root / "Cargo.toml").is_file():
        return "cargo test"
    if (root / "pom.xml").is_file():
        return "mvn -q test"
    if os.name == "nt" and (root / "gradlew.bat").is_file():
        return f'"{root / "gradlew.bat"}" test'
    if (root / "gradlew").is_file():
        return f'"{root / "gradlew"}" test'
    if (root / "build.gradle").is_file() or (
        root / "build.gradle.kts"
    ).is_file():
        return "gradle test"
    try:
        if next(root.glob("*.sln"), None) or next(root.glob("*.csproj"), None):
            return "dotnet test"
    except OSError:
        # Malformed or unavailable input; ignore this recoverable error and continue.
        pass
    makefile = root / "Makefile"
    if makefile.is_file():
        try:
            text = makefile.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        if re.search(r"(?m)^test\s*:", text):
            return "make test"
    return None


def _verify_fix(root: Path, payload: Dict[str, Any]) -> tuple[bool, List[Dict[str, Any]]]:
    from services.gate.scanner import discard_scan_mirror, run_gate_scan

    file_path = str(payload.get("file") or "")
    source = str(payload.get("source") or "")
    outcome = asyncio.run(
        run_gate_scan(root, include_paths={file_path})
    )
    scan_root = Path(outcome.scan_root) if outcome.scan_root else root
    try:
        if outcome.scanner_errors:
            raise LocalFixError(
                "Re-scan failed: " + "; ".join(outcome.scanner_errors)
            )
        if source not in outcome.scanners_used:
            raise LocalFixError(
                f"Re-scan could not run the {source or 'original'} scanner"
            )
        remaining: List[Dict[str, Any]] = []
        for finding in outcome.findings:
            key = finding_key(finding, scan_root)
            if not key:
                continue
            if (
                key.rule_id != payload.get("rule_id")
                or key.file != file_path
            ):
                continue
            remaining.append(
                {
                    "rule_id": key.rule_id,
                    "file": key.file,
                    "title": (finding.title or "")[:200],
                }
            )
        return not remaining, remaining
    finally:
        discard_scan_mirror(outcome.scan_root)


def _apply_finding(
    root: Path,
    payload: Dict[str, Any],
    *,
    apply: bool,
) -> tuple["LocalFixResult", Optional[bytes]]:
    """Propose one finding against the current tree and optionally apply it.

    Returns the per-finding result and the original file bytes when the file
    was written (so callers can restore it). Raises ``LocalFixError`` for
    setup or agent failures.
    """
    finding = _to_vulnerability_finding(payload)
    target = _resolve_target(root, str(payload.get("file") or ""))
    try:
        original = target.read_bytes()
    except OSError as exc:
        raise LocalFixError(
            f"Could not read {payload.get('file')}: {exc}"
        ) from exc

    try:
        agent_result = asyncio.run(_run_agent(root, finding))
    except LocalFixError:
        raise
    except Exception as exc:
        detail = scrub_text(str(exc), limit=500) or type(exc).__name__
        raise LocalFixError(f"Fix agent failed: {detail}") from exc

    proposal = agent_result.proposal
    if _normalize_file(root, proposal.file_path) != payload.get("file"):
        raise LocalFixError(
            "Fix agent proposed a patch for a different file"
        )

    result = LocalFixResult(
        status="proposed",
        path=str(root),
        finding=payload,
        diff=agent_result.gate_report.diff,
        model_used=f"{agent_result.provider}/{agent_result.model}",
    )
    if not apply:
        return result, None

    try:
        current = target.read_bytes()
    except OSError as exc:
        raise LocalFixError(
            f"Could not re-read {payload.get('file')}: {exc}"
        ) from exc
    if current != original:
        raise LocalFixError(
            "The file changed while the fix was being prepared; "
            "re-run the scan and try again"
        )

    try:
        _write_patch(target, proposal.patched_content)
    except OSError as exc:
        if _restore(target, original):
            raise LocalFixError(
                f"Could not write the patched file: {exc}"
            ) from exc
        raise LocalFixError(
            f"Could not write the patched file and could not restore the "
            f"original: {exc}"
        ) from exc

    try:
        verified, remaining = _verify_fix(root, payload)
    except Exception as exc:
        restored = _restore(target, original)
        detail = scrub_text(str(exc), limit=500) or type(exc).__name__
        result.status = "error"
        result.applied = False
        result.verification_error = (
            detail
            if restored
            else f"{detail}; the file could not be restored"
        )
        return result, original

    result.remaining = remaining
    if verified:
        result.status = "verified"
        result.applied = True
        result.verified = True
        return result, original

    restored = _restore(target, original)
    result.status = "failed"
    result.applied = False
    result.verified = False
    state = (
        "the file was restored."
        if restored
        else "the file could not be restored."
    )
    result.verification_error = (
        "The original finding is still detected after the patch; " + state
    )
    return result, original


def run_local_fix(
    path: str | Path = ".",
    rule_id: str = "",
    file_path: str = "",
    line: Optional[int] = None,
    apply: bool = False,
    base: Optional[str] = None,
    staged: bool = False,
    run_tests: bool = False,
    test_command: Optional[str] = None,
    test_timeout: float = _DEFAULT_TEST_TIMEOUT,
    auto_install: bool = True,
) -> LocalFixResult:
    """Propose one validated fix and optionally apply it after re-scanning."""
    explicit_test_command = (test_command or "").strip()
    tests_requested = bool(run_tests or explicit_test_command)
    if tests_requested and not apply:
        raise LocalFixError("Test verification requires --apply")
    if tests_requested and test_timeout <= 0:
        raise LocalFixError("Test timeout must be greater than zero")

    raw_root = Path(path).resolve()
    if not raw_root.exists():
        raise LocalFixError(f"Path does not exist: {raw_root}")
    if not raw_root.is_dir():
        raise LocalFixError(f"Path is not a directory: {raw_root}")

    try:
        scan = run_local_scan(
            path=raw_root,
            base=base,
            staged=staged,
            fail_on=(),
            fail_on_scan_error=False,
            allow_incomplete=True,
            auto_install=auto_install,
        )
    except LocalScanError as exc:
        raise LocalFixError(str(exc)) from exc
    except Exception as exc:
        detail = scrub_text(str(exc), limit=500) or type(exc).__name__
        raise LocalFixError(f"Local scan failed: {detail}") from exc

    root = Path(scan.root)
    resolved_test_command: Optional[str] = None
    if tests_requested:
        resolved_test_command = explicit_test_command or detect_test_command(root)
        if not resolved_test_command:
            raise LocalFixError(
                "No test command was detected; pass --test-command"
            )

    rule = (rule_id or "").strip()
    file_value = (file_path or "").strip()
    if bool(rule) != bool(file_value):
        raise LocalFixError("--rule-id and --file must be used together")
    if line is not None and not rule:
        raise LocalFixError("--line requires --rule-id and --file")
    if rule:
        payload = select_finding(scan, rule, file_value, line)
    else:
        # No explicit target: pick the highest-priority current finding so
        # ``onyx fix`` works as a simple dry-run command.
        selected, _, _ = select_findings(scan, limit=1)
        payload = selected[0]
    result, original = _apply_finding(root, payload, apply=apply)
    if apply and result.status == "verified" and resolved_test_command:
        test_outcome = _run_tests(
            root, resolved_test_command, timeout=test_timeout
        )
        result.tests = test_outcome.as_dict()
        if not test_outcome.passed:
            restored = _restore(
                _resolve_target(root, payload["file"]), original or b""
            )
            result.status = "failed"
            result.applied = False
            result.verified = True
            outcome = (
                "the file was restored."
                if restored
                else "the file could not be restored."
            )
            if test_outcome.timed_out:
                result.verification_error = (
                    f"Tests timed out after {test_timeout:g}s; {outcome}"
                )
            elif test_outcome.exit_code is not None:
                result.verification_error = (
                    f"Tests failed (exit {test_outcome.exit_code}); {outcome}"
                )
            else:
                result.verification_error = (
                    "Tests failed: the test command could not be started; "
                    + outcome
                )
            return result
    return result


def run_local_fix_bulk(
    path: str | Path = ".",
    rule_id: str = "",
    file_path: str = "",
    apply: bool = False,
    base: Optional[str] = None,
    staged: bool = False,
    run_tests: bool = False,
    test_command: Optional[str] = None,
    test_timeout: float = _DEFAULT_TEST_TIMEOUT,
    limit: int = BULK_FIX_DEFAULT_LIMIT,
    auto_install: bool = True,
) -> BulkLocalFixResult:
    """Propose or apply a bounded, deterministic batch of validated fixes.

    Each finding is processed sequentially against the current tree. A failed
    fix restores only its own file; a failed repository test run restores every
    file changed by this bulk run.
    """
    explicit_test_command = (test_command or "").strip()
    tests_requested = bool(run_tests or explicit_test_command)
    if tests_requested and not apply:
        raise LocalFixError("Test verification requires --apply")
    if tests_requested and test_timeout <= 0:
        raise LocalFixError("Test timeout must be greater than zero")

    raw_root = Path(path).resolve()
    if not raw_root.exists():
        raise LocalFixError(f"Path does not exist: {raw_root}")
    if not raw_root.is_dir():
        raise LocalFixError(f"Path is not a directory: {raw_root}")

    try:
        scan = run_local_scan(
            path=raw_root,
            base=base,
            staged=staged,
            fail_on=(),
            fail_on_scan_error=False,
            allow_incomplete=True,
            auto_install=auto_install,
        )
    except LocalScanError as exc:
        raise LocalFixError(str(exc)) from exc
    except Exception as exc:
        detail = scrub_text(str(exc), limit=500) or type(exc).__name__
        raise LocalFixError(f"Local scan failed: {detail}") from exc

    root = Path(scan.root)
    resolved_test_command: Optional[str] = None
    if tests_requested:
        resolved_test_command = explicit_test_command or detect_test_command(root)
        if not resolved_test_command:
            raise LocalFixError(
                "No test command was detected; pass --test-command"
            )

    selected, unsupported, skipped_over_limit = select_findings(
        scan, rule_id, file_path, limit
    )
    result = BulkLocalFixResult(
        status="proposed",
        path=str(root),
        max_fixes=limit,
        skipped_over_limit=skipped_over_limit,
        skipped_unsupported=unsupported,
    )

    backups: Dict[str, bytes] = {}
    applied_order: List[str] = []
    for payload in selected:
        try:
            fix_result, original = _apply_finding(root, payload, apply=apply)
        except LocalFixError as exc:
            result.fixes.append(
                LocalFixResult(
                    status="error",
                    path=str(root),
                    finding=payload,
                    verification_error=str(exc),
                )
            )
            continue
        result.fixes.append(fix_result)
        if fix_result.applied and original is not None:
            backups.setdefault(fix_result.finding["file"], original)
            applied_order.append(fix_result.finding["file"])

    if resolved_test_command and applied_order:
        test_outcome = _run_tests(
            root, resolved_test_command, timeout=test_timeout
        )
        result.tests = test_outcome.as_dict()
        if not test_outcome.passed:
            unrestored: List[str] = []
            for changed in reversed(applied_order):
                if not _restore(
                    _resolve_target(root, changed), backups[changed]
                ):
                    unrestored.append(changed)
            for fix_result in result.fixes:
                if fix_result.applied:
                    fix_result.applied = False
                    fix_result.status = "failed"
                    fix_result.verified = True
                    if fix_result.finding["file"] in unrestored:
                        fix_result.verification_error = (
                            "Tests failed; the file could not be restored: "
                            f"{fix_result.finding['file']}"
                        )
                    else:
                        fix_result.verification_error = (
                            "Tests failed; bulk fixes were restored."
                        )
            result.status = "failed"
            return result

    verified = sum(
        1 for fix_result in result.fixes if fix_result.status == "verified"
    )
    proposed = sum(
        1 for fix_result in result.fixes if fix_result.status == "proposed"
    )
    failed = sum(
        1
        for fix_result in result.fixes
        if fix_result.status in ("failed", "error")
    )
    if apply:
        if failed == 0 and verified == len(result.fixes):
            result.status = "verified"
        elif verified == 0:
            result.status = "failed"
        else:
            result.status = "partial"
    elif failed == 0 and proposed == len(result.fixes):
        result.status = "proposed"
    elif proposed == 0:
        result.status = "failed"
    else:
        result.status = "partial"
    return result


def print_bulk_result(result: BulkLocalFixResult) -> None:
    print(f"ONYX local fix (bulk): {result.status.upper()}")
    print(f"Path: {result.path}")
    print(
        f"Processed: {len(result.fixes)} finding(s); "
        f"max-fixes: {result.max_fixes}"
    )
    if result.skipped_over_limit:
        print(f"Skipped over limit: {result.skipped_over_limit}")
    if result.skipped_unsupported:
        print(
            "Skipped unsupported findings: "
            + ", ".join(
                f"{finding.get('rule_id', '?')} "
                f"{finding.get('file') or '?'}"
                for finding in result.skipped_unsupported
            )
        )
    for index, fix_result in enumerate(result.fixes, start=1):
        print()
        print(f"--- Fix {index} ---")
        print_result(fix_result)
    if result.tests:
        tests = result.tests
        if tests.get("timed_out"):
            state = "timed out"
        elif tests.get("passed"):
            state = "passed"
        else:
            state = "failed"
        exit_code = tests.get("exit_code")
        suffix = f" (exit {exit_code})" if exit_code is not None else ""
        print()
        print(
            f"Tests (bulk run): {state}{suffix} - "
            f"{tests.get('command', '')}"
        )
        if not tests.get("passed") and tests.get("output"):
            print()
            print("Test output (tail):")
            print(str(tests["output"]).rstrip())


def print_result(result: LocalFixResult) -> None:
    print(f"ONYX local fix: {result.status.upper()}")
    print(f"Path: {result.path}")
    finding = result.finding
    location = finding.get("file") or "?"
    if finding.get("line"):
        location += f":{finding['line']}"
    print(
        f"Finding: {finding.get('rule_id', '')} {location} - "
        f"{finding.get('title', '')}"
    )
    if result.model_used:
        print(f"Model: {result.model_used}")
    if result.diff:
        print()
        print("Proposed diff:")
        print(result.diff.rstrip())
    if result.tests:
        tests = result.tests
        if tests.get("timed_out"):
            test_state = "timed out"
        elif tests.get("passed"):
            test_state = "passed"
        else:
            test_state = "failed"
        exit_code = tests.get("exit_code")
        exit_suffix = f" (exit {exit_code})" if exit_code is not None else ""
        print(
            f"Tests: {test_state}{exit_suffix} - "
            f"{tests.get('command', '')}"
        )
        if not tests.get("passed") and tests.get("output"):
            print()
            print("Test output (tail):")
            print(str(tests["output"]).rstrip())
    if result.status == "proposed":
        print()
        print("No files were changed. Re-run with --apply to write the patch.")
    elif result.status == "verified":
        print()
        print("Verification: passed (the original finding is gone).")
        if result.remaining:
            print(
                f"Other findings still present in this file: "
                f"{len(result.remaining)}"
            )
    elif result.status == "failed":
        print()
        print(f"Verification: failed. {result.verification_error}")
    elif result.status == "error":
        print()
        print(f"Verification: unavailable. {result.verification_error}")


def run_fix_command(args: Any) -> int:
    bulk = bool(getattr(args, "all_findings", False))
    try:
        if bulk:
            if getattr(args, "line", None) is not None:
                raise LocalFixError("--line cannot be combined with --all")
            result = run_local_fix_bulk(
                path=args.path,
                rule_id=getattr(args, "rule_id", None) or "",
                file_path=getattr(args, "file", None) or "",
                apply=bool(getattr(args, "apply", False)),
                base=getattr(args, "base", None),
                staged=bool(getattr(args, "staged", False)),
                run_tests=bool(getattr(args, "run_tests", False)),
                test_command=getattr(args, "test_command", None),
                test_timeout=getattr(
                    args, "test_timeout", _DEFAULT_TEST_TIMEOUT
                ),
                limit=getattr(
                    args, "max_fixes", BULK_FIX_DEFAULT_LIMIT
                ),
                auto_install=not bool(
                    getattr(args, "no_install", False)
                ),
            )
        else:
            result = run_local_fix(
                path=args.path,
                rule_id=getattr(args, "rule_id", None) or "",
                file_path=getattr(args, "file", None) or "",
                line=getattr(args, "line", None),
                apply=bool(getattr(args, "apply", False)),
                base=getattr(args, "base", None),
                staged=bool(getattr(args, "staged", False)),
                run_tests=bool(getattr(args, "run_tests", False)),
                test_command=getattr(args, "test_command", None),
                test_timeout=getattr(
                    args, "test_timeout", _DEFAULT_TEST_TIMEOUT
                ),
                auto_install=not bool(
                    getattr(args, "no_install", False)
                ),
            )
    except LocalFixError as exc:
        print(f"ONYX fix error: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if getattr(args, "json_output", False):
        print(json.dumps(result.as_dict(), indent=2))
    elif bulk:
        print_bulk_result(result)
    else:
        print_result(result)
    return result.exit_code


__all__ = [
    "BULK_FIX_DEFAULT_LIMIT",
    "BULK_FIX_MAX_LIMIT",
    "BulkLocalFixResult",
    "LocalFixError",
    "LocalFixResult",
    "TestRunResult",
    "detect_test_command",
    "print_bulk_result",
    "print_result",
    "run_fix_command",
    "run_local_fix",
    "run_local_fix_bulk",
    "select_finding",
    "select_findings",
]
