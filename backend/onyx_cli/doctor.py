"""Read-only setup diagnostics for the ONYX CLI."""
from __future__ import annotations

import importlib.metadata
import json
import os
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

from onyx_cli import __version__
from onyx_cli.terminal import safe_text, style, supports_color, terminal_width, wrap_line
from onyx_cli.tool_paths import resolve_tool

_GITLEAKS_URL = "https://github.com/gitleaks/gitleaks#installing"

# Scanner checks displayed by ``onyx doctor``. Gate coverage tracks the four
# scanners always required by the membership gate; full coverage tracks every
# scanner available to the local scan engine.
GATE_SCANNER_CHECKS = ("Bandit", "detect-secrets", "Semgrep", "GitLeaks")
FULL_SCANNER_CHECKS = (
    "AI App Security",
    "Bandit",
    "Checkov",
    "CodeQL",
    "Dependency Governance",
    "detect-secrets",
    "GitLeaks",
    "Lynis",
    "Nuclei",
    "OWASP ZAP",
    "Safety",
    "Semgrep",
    "SOPS",
    "Trivy",
)


_INSTALL_METHODS = {"npm", "pipx", "source", "venv", "pip"}


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _is_pipx_install(
    package_file: Path, prefix: str, pipx_home: str
) -> bool:
    candidates = [package_file]
    if prefix:
        candidates.append(Path(prefix))
    if pipx_home:
        try:
            pipx_root = Path(pipx_home).expanduser().resolve()
        except OSError:
            pipx_root = None
        if pipx_root is not None and any(
            _is_relative_to(candidate.resolve(), pipx_root)
            for candidate in candidates
        ):
            return True
    for candidate in candidates:
        parts = [part.lower() for part in candidate.parts]
        if "pipx" in parts and "venvs" in parts:
            return True
    return False


def _is_source_checkout(package_file: Path) -> bool:
    package_dir = package_file.parent
    if package_dir.name != "onyx_cli":
        return False
    pyproject = package_dir.parent / "pyproject.toml"
    try:
        if not pyproject.is_file():
            return False
        return "onyx-security-cli" in pyproject.read_text(encoding="utf-8")
    except OSError:
        return False


def _is_venv_install(package_file: Path, prefix: str, base_prefix: str) -> bool:
    if prefix and base_prefix and prefix != base_prefix:
        return True
    if prefix:
        try:
            if (Path(prefix) / "pyvenv.cfg").is_file():
                return True
        except OSError:
            # Malformed or unavailable input; ignore this recoverable error and continue.
            pass
    for parent in package_file.parents:
        if parent.name not in {"site-packages", "dist-packages"}:
            continue
        for root in (parent.parent, parent.parent.parent, parent.parent.parent.parent):
            try:
                if (root / "pyvenv.cfg").is_file():
                    return True
            except OSError:
                continue
    return False


def _classify_install_method(
    package_file: Path | str,
    *,
    frozen: bool,
    prefix: str,
    base_prefix: str,
    pipx_home: str,
) -> str:
    """Classify the install layout from package path and Python prefixes."""
    if frozen:
        return "npm"
    path = Path(package_file)
    if _is_pipx_install(path, prefix, pipx_home):
        return "pipx"
    if _is_source_checkout(path):
        return "source"
    if _is_venv_install(path, prefix, base_prefix):
        return "venv"
    return "pip"


def detect_install_method() -> str:
    """Return how this CLI appears to be installed."""
    override = os.environ.get("ONYX_INSTALL_METHOD", "").strip().lower()
    if override in _INSTALL_METHODS:
        return override
    package = sys.modules.get("onyx_cli")
    package_file = os.path.abspath(
        getattr(package, "__file__", None) or __file__
    )
    return _classify_install_method(
        package_file,
        frozen=bool(getattr(sys, "frozen", False)),
        prefix=getattr(sys, "prefix", "") or "",
        base_prefix=getattr(sys, "base_prefix", "") or "",
        pipx_home=os.environ.get("PIPX_HOME", "").strip(),
    )


def _reinstall_remedy(install_method: str) -> str:
    if install_method == "npm":
        return "Reinstall ONYX: npm install -g onyx-security-cli"
    if install_method == "source":
        return "Reinstall dependencies from the ONYX backend checkout."
    if install_method == "pipx":
        return "Reinstall ONYX: pipx reinstall onyx-security-cli"
    if install_method == "venv":
        return "Reinstall ONYX in the active virtual environment with pip from the backend checkout."
    return "Reinstall ONYX with pip from the backend checkout."


def _semgrep_remedy(install_method: str) -> str:
    if install_method == "npm":
        return "Install Semgrep separately and make it available on PATH (optional)."
    if install_method == "source":
        return "Install the optional extra: pip install -e '.[semgrep]'"
    if install_method == "pipx":
        return "Install the optional extra: pipx inject onyx-security-cli semgrep"
    if install_method == "venv":
        return "Install Semgrep in the active virtual environment: python -m pip install semgrep"
    return "Install Semgrep: pip install semgrep"


def _find_tool(
    resolve_tool_fn: Callable[[str], Optional[str]],
    names: Sequence[str],
) -> Optional[tuple[str, str]]:
    for name in names:
        resolved = resolve_tool_fn(name)
        if resolved:
            return name, resolved
    return None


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
    install_method: Optional[str] = None,
) -> List[DoctorCheck]:
    method = install_method or detect_install_method()
    reinstall_remedy = _reinstall_remedy(method)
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
        checks.append(DoctorCheck("Bandit", "FAIL", detail, True, reinstall_remedy))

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
            DoctorCheck(
                "detect-secrets",
                "FAIL",
                "package not installed",
                True,
                reinstall_remedy,
            )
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
            else "not installed (gate scanner; run onyx scan to provision)"
        )
        checks.append(
            DoctorCheck("Semgrep", "WARN", detail, False, _semgrep_remedy(method))
        )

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
                "not found (gate scanner; run onyx scan to provision)",
                False,
                "Run: onyx scanners install gitleaks (or onyx scanners install "
                "--all). You can also install GitLeaks on PATH: "
                f"{_GITLEAKS_URL}",
            )
        )

    safety_path = resolve_tool("safety")
    safety_version = package_version("safety")
    if safety_path:
        detail = (
            f"{safe_text(safety_version, 40)} ({safe_text(safety_path, 300)})"
            if safety_version
            else safe_text(safety_path, 300)
        )
        checks.append(DoctorCheck("Safety", "PASS", detail, False))
    else:
        detail = (
            "package installed but executable not found"
            if safety_version
            else "not installed (optional SCA scanner)"
        )
        checks.append(
            DoctorCheck(
                "Safety",
                "WARN",
                detail,
                False,
                "Run: onyx scanners install safety (or onyx scanners install "
                "--all), or install Safety and make the executable available on PATH.",
            )
        )

    external_tools = (
        (
            "CodeQL",
            ("codeql",),
            "Run: onyx scanners install codeql (or onyx scanners install --all). "
            "You can also install the CodeQL CLI on PATH: "
            "https://codeql.github.com/docs/codeql-cli/getting-started-with-the-codeql-cli/",
        ),
        (
            "Checkov",
            ("checkov",),
            "Run: onyx scanners install checkov (or onyx scanners install --all). "
            "You can also install Checkov with pip and put it on PATH.",
        ),
        (
            "Trivy",
            ("trivy",),
            "Run: onyx scanners install trivy (or onyx scanners install --all). "
            "You can also install Trivy on PATH: "
            "https://trivy.dev/latest/getting-started/installation/",
        ),
        (
            "OWASP ZAP",
            ("zap.sh", "zap", "zap.bat", "zap.exe"),
            "Run: onyx scanners install zap (or onyx scanners install --all). "
            "You can also install ZAP on PATH "
            "(DAST scans also require --target-url).",
        ),
        (
            "Nuclei",
            ("nuclei",),
            "Run: onyx scanners install nuclei (or onyx scanners install --all). "
            "You can also install Nuclei on PATH "
            "(DAST scans also require --target-url): "
            "https://docs.projectdiscovery.io/opensource/nuclei/install",
        ),
        (
            "SOPS",
            ("sops",),
            "Run: onyx scanners install sops (or onyx scanners install --all). "
            "You can also install SOPS on PATH: https://getsops.io/docs/",
        ),
        (
            "Lynis",
            ("lynis",),
            "On Linux or macOS, run: onyx scanners install lynis "
            "(or onyx scanners install --all). Host audits also require "
            "--host-audit: https://cisofy.com/lynis/",
        ),
    )
    dependency_tools = {"Nuclei": "nuclei", "OWASP ZAP": "zap"}
    for label, tool_names, remedy in external_tools:
        found = _find_tool(resolve_tool, tool_names)
        if found:
            detail = safe_text(found[1], 300)
            tool_name = dependency_tools.get(label)
            if tool_name:
                try:
                    from onyx_cli.tool_manager import (
                        managed_dependency_warnings,
                    )

                    missing = managed_dependency_warnings(
                        tool_name, found[1]
                    )
                except Exception:
                    missing = []
                if missing:
                    detail += (
                        " (missing managed dependencies: "
                        + ", ".join(missing)
                        + ")"
                    )
                    checks.append(
                        DoctorCheck(label, "WARN", detail, False, remedy)
                    )
                    continue
            checks.append(DoctorCheck(label, "PASS", detail, False))
        else:
            note = (
                "not found (optional host audit; requires --host-audit)"
                if label == "Lynis"
                else "not found (optional external tool)"
            )
            checks.append(DoctorCheck(label, "WARN", note, False, remedy))

    checks.append(
        DoctorCheck(
            "AI App Security",
            "PASS",
            "built-in (no external tool required)",
            False,
        )
    )
    checks.append(
        DoctorCheck(
            "Dependency Governance",
            "PASS",
            "built-in (policy and manifest scanning)",
            False,
        )
    )
    return checks


def doctor_ready(checks: Sequence[DoctorCheck]) -> bool:
    return all(check.status != "FAIL" for check in checks if check.required)


def doctor_coverage(checks: Sequence[DoctorCheck]) -> Dict[str, Dict[str, object]]:
    """Summarize gate-profile and full-profile scanner availability."""
    statuses = {check.name: check.status for check in checks}

    def _summary(names: Sequence[str]) -> Dict[str, object]:
        available = [name for name in names if statuses.get(name) == "PASS"]
        missing = [name for name in names if name not in available]
        return {
            "total": len(names),
            "available": len(available),
            "missing": missing,
            "available_names": available,
        }

    gate = _summary(GATE_SCANNER_CHECKS)
    full = _summary(FULL_SCANNER_CHECKS)
    return {
        "gate": {
            "total": gate["total"],
            "available": gate["available"],
            "missing": gate["missing"],
        },
        "full": full,
    }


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
    gate_names = set(GATE_SCANNER_CHECKS)
    available = sum(
        1 for check in checks if check.name in gate_names and check.status == "PASS"
    )
    lines.append("")
    if ready:
        if available >= len(gate_names):
            lines.append("Ready. All 4 gate scanners are available.")
        else:
            lines.append(
                f"Ready (core CLI); gate coverage is incomplete: "
                f"{available} of 4 gate scanners are available."
            )
    else:
        lines.append("Not ready. Fix the FAIL items above before scanning.")

    coverage = doctor_coverage(checks)
    full = coverage["full"]
    full_line = (
        f"Full profile: {full['available']} of {full['total']} scanners available."
    )
    if full["missing"]:
        full_line += " Not available: " + ", ".join(full["missing"]) + "."
    lines.extend(wrap_line("", full_line, width))
    return "\n".join(lines)


def run_doctor_command(args) -> int:
    checks = collect_doctor_checks()
    ready = doctor_ready(checks)
    install_method = detect_install_method()
    coverage = doctor_coverage(checks)
    if getattr(args, "json_output", False):
        print(
            json.dumps(
                {
                    "schema_version": 1,
                    "ready": ready,
                    "install_method": install_method,
                    "coverage": coverage,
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
