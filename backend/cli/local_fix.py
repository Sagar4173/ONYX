"""Local fix-first workflow for ONYX.

One finding at a time: run the gate profile, hand the finding to the existing
bounded fix-agent, show the validated diff, apply it only when explicitly
requested, then re-scan the patched file before claiming the fix is verified.
"""
from __future__ import annotations

import asyncio
import json
import os
import stat
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from cli.local_scan import (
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

_MAX_FIX_BYTES = 1_000_000
_SCANNER_ALIASES = {
    "detect-secrets": "detect_secrets",
    "owasp-zap": "owasp_zap",
}


class LocalFixError(Exception):
    """An expected local-fix failure worth exit code 2."""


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
            pass
        raise


def _write_patch(path: Path, content: str) -> None:
    _write_atomic_bytes(path, content.encode("utf-8"))


def _restore(path: Path, original: bytes) -> None:
    try:
        _write_atomic_bytes(path, original)
    except OSError as exc:
        print(
            f"ONYX fix warning: could not restore {path}: {exc}",
            file=sys.stderr,
        )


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


def run_local_fix(
    path: str | Path = ".",
    rule_id: str = "",
    file_path: str = "",
    line: Optional[int] = None,
    apply: bool = False,
    base: Optional[str] = None,
    staged: bool = False,
) -> LocalFixResult:
    """Propose one validated fix and optionally apply it after re-scanning."""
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
        )
    except LocalScanError as exc:
        raise LocalFixError(str(exc)) from exc
    except Exception as exc:
        detail = scrub_text(str(exc), limit=500) or type(exc).__name__
        raise LocalFixError(f"Local scan failed: {detail}") from exc

    root = Path(scan.root)
    payload = select_finding(scan, rule_id, file_path, line)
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
        return result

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
        _restore(target, original)
        raise LocalFixError(f"Could not write the patched file: {exc}") from exc

    try:
        verified, remaining = _verify_fix(root, payload)
    except Exception as exc:
        _restore(target, original)
        detail = scrub_text(str(exc), limit=500) or type(exc).__name__
        result.status = "error"
        result.applied = False
        result.verification_error = detail
        return result

    result.remaining = remaining
    if verified:
        result.status = "verified"
        result.applied = True
        result.verified = True
        return result

    _restore(target, original)
    result.status = "failed"
    result.applied = False
    result.verified = False
    result.verification_error = (
        "The original finding is still detected after the patch; "
        "the file was restored."
    )
    return result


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
    try:
        result = run_local_fix(
            path=args.path,
            rule_id=args.rule_id,
            file_path=args.file,
            line=getattr(args, "line", None),
            apply=bool(getattr(args, "apply", False)),
            base=getattr(args, "base", None),
            staged=bool(getattr(args, "staged", False)),
        )
    except LocalFixError as exc:
        print(f"ONYX fix error: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if getattr(args, "json_output", False):
        print(json.dumps(result.as_dict(), indent=2))
    else:
        print_result(result)
    return result.exit_code


__all__ = [
    "LocalFixError",
    "LocalFixResult",
    "print_result",
    "run_fix_command",
    "run_local_fix",
    "select_finding",
]
