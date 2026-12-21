"""Read-only setup diagnostics for the ONYX CLI."""
from __future__ import annotations

import importlib.metadata
import json
import subprocess
import sys
from dataclasses import asdict, dataclass
from typing import Callable, List, Optional, Sequence

from onyx_cli import __version__
from onyx_cli.terminal import safe_text, style, supports_color, terminal_width, wrap_line
from onyx_cli.tool_paths import resolve_tool

_REINSTALL_REMEDY = "Reinstall ONYX: pipx reinstall onyx-security-cli"
_SEMGREP_REMEDY = "Install the optional extra: pipx inject onyx-security-cli semgrep"
_GITLEAKS_URL = "https://github.com/gitleaks/gitleaks#installing"


@dataclass(frozen=True)
class DoctorCheck:
    name: str
    status: str
    detail: str
    required: bool
    remedy: Optional[str] = None


def _package_version(name: str) -> Optional[str]:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None
    except Exception:
        return None


def _git_version() -> Optional[str]:
    from onyx_cli.tool_paths import path_tool

    executable = path_tool("git")
    if not executable:
        return None
    try:
        completed = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if completed.returncode != 0:
        return None
    return safe_text(completed.stdout.strip(), limit=120) or None


def collect_doctor_checks(
    *,
    resolve_tool: Callable[[str], Optional[str]] = resolve_tool,
    package_version: Callable[[str], Optional[str]] = _package_version,
    git_version: Callable[[], Optional[str]] = _git_version,
    python_version: Sequence[int] = sys.version_info[:3],
) -> List[DoctorCheck]:
    checks: List[DoctorCheck] = []

    py = tuple(python_version)
    py_text = ".".join(str(part) for part in py)
    if py >= (3, 10):
        checks.append(
            DoctorCheck("Python", "PASS", f"{py_text} (requires >= 3.10)", True)
        )
    else:
        checks.append(
            DoctorCheck(
                "Python",
                "FAIL",
                f"{py_text} (requires >= 3.10)",
                True,
                "Install Python 3.10 or newer and reinstall ONYX.",
            )
        )

    checks.append(
        DoctorCheck("ONYX CLI", "PASS", f"{__version__} (onyx_cli)", True)
    )

    git = git_version()
    if git:
        checks.append(DoctorCheck("Git", "PASS", git, False))
    else:
        checks.append(
            DoctorCheck(
                "Git",
                "WARN",
                "git executable not found",
                False,
                "Install Git and reopen your terminal (needed for hooks and --staged/--base).",
            )
        )

    bandit_version = package_version("bandit")
    bandit_path = resolve_tool("bandit")
    if bandit_version and bandit_path:
        checks.append(
            DoctorCheck(
                "Bandit",
                "PASS",
                f"{safe_text(bandit_version, 40)} ({safe_text(bandit_path, 300)})",
                True,
            )
        )
    else:
        detail = (
            "package installed but executable not found"
            if bandit_version
            else "package not installed"
        )
        checks.append(DoctorCheck("Bandit", "FAIL", detail, True, _REINSTALL_REMEDY))

    secrets_version = package_version("detect-secrets")
    if secrets_version:
        checks.append(
            DoctorCheck(
                "detect-secrets",
                "PASS",
                safe_text(secrets_version, 40),
                True,
            )
        )
    else:
        checks.append(
            DoctorCheck("detect-secrets", "FAIL", "package not installed", True, _REINSTALL_REMEDY)
        )

    semgrep_path = resolve_tool("semgrep")
    semgrep_version = package_version("semgrep")
    if semgrep_path:
        detail = (
            f"{safe_text(semgrep_version, 40)} ({safe_text(semgrep_path, 300)})"
            if semgrep_version
            else safe_text(semgrep_path, 300)
        )
        checks.append(DoctorCheck("Semgrep", "PASS", detail, False))
    else:
        detail = (
            "package installed but executable not found"
            if semgrep_version
            else "not installed (optional)"
        )
        checks.append(DoctorCheck("Semgrep", "WARN", detail, False, _SEMGREP_REMEDY))

    gitleaks_path = resolve_tool("gitleaks")
    if gitleaks_path:
        checks.append(
            DoctorCheck("GitLeaks", "PASS", safe_text(gitleaks_path, 300), False)
        )
    else:
        checks.append(
            DoctorCheck(
                "GitLeaks",
                "WARN",
                "not found (optional external tool)",
                False,
                f"Install GitLeaks and make it available on PATH: {_GITLEAKS_URL}",
            )
        )
    return checks


def doctor_ready(checks: Sequence[DoctorCheck]) -> bool:
    return all(check.status != "FAIL" for check in checks if check.required)


def format_doctor_report(
    checks: Sequence[DoctorCheck],
    *,
    ready: bool,
    color: bool = False,
    width: int = 80,
) -> str:
    width = max(32, width)
    lines: List[str] = ["onyx doctor", ""]
    for check in checks:
        status_text = {"PASS": "PASS", "WARN": "WARN", "FAIL": "FAIL"}.get(
            check.status, "WARN"
        )
        status_label = (
            style(
                status_text.ljust(5),
                {"PASS": "green", "WARN": "yellow", "FAIL": "red"}.get(
                    status_text, "yellow"
                ),
                color=color,
            )
            if color
            else status_text.ljust(5)
        )
        prefix = f"  {status_label} {check.name.ljust(16)}"
        lines.extend(wrap_line(prefix, safe_text(check.detail, limit=1000), width))
        if check.remedy and status_text != "PASS":
            remedy_prefix = f"  {'Try'.ljust(5)} {' '.ljust(16)}"
            lines.extend(
                wrap_line(
                    remedy_prefix,
                    safe_text(check.remedy, limit=1000),
                    width,
                )
            )
    gate_names = {"Bandit", "detect-secrets", "Semgrep", "GitLeaks"}
    available = sum(
        1 for check in checks if check.name in gate_names and check.status == "PASS"
    )
    lines.append("")
    if ready:
        if available >= len(gate_names):
            lines.append("Ready. All 4 gate scanners are available.")
        else:
            lines.append(
                f"Ready. {available} of 4 gate scanners are available; optional coverage is incomplete."
            )
    else:
        lines.append("Not ready. Fix the FAIL items above before scanning.")
    return "\n".join(lines)


def run_doctor_command(args) -> int:
    checks = collect_doctor_checks()
    ready = doctor_ready(checks)
    if getattr(args, "json_output", False):
        print(
            json.dumps(
                {
                    "schema_version": 1,
                    "ready": ready,
                    "checks": [asdict(check) for check in checks],
                },
                indent=2,
            )
        )
    else:
        print(
            format_doctor_report(
                checks,
                ready=ready,
                color=supports_color(no_color=getattr(args, "no_color", False)),
                width=terminal_width(),
            )
        )
    return 0 if ready else 2
