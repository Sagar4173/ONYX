"""CLI commands for provisioning and inspecting managed scanner tools."""
from __future__ import annotations

import json
import sys
from typing import Any, Dict, List, Sequence

from onyx_cli.tool_manager import (
    PROVISIONABLE_TOOLS,
    SCANNER_TO_TOOL,
    TOOL_VERSIONS,
    ToolProvisionError,
    ensure_tool,
    _default_progress,
    configure_environment,
    tool_status,
    tool_supported,
)

_EXIT_OK = 0
_EXIT_ERROR = 2

_ALIASES = {
    "ai": "ai-app",
    "ai_app": "ai-app",
    "ai-app": "ai-app",
    "bandit": "bandit",
    "checkov": "checkov",
    "codeql": "codeql",
    "dependency_governance": "dependency-governance",
    "dependency-governance": "dependency-governance",
    "detect_secrets": "detect-secrets",
    "detect-secrets": "detect-secrets",
    "git_leaks": "gitleaks",
    "git-leaks": "gitleaks",
    "gitleaks": "gitleaks",
    "lynis": "lynis",
    "nuclei": "nuclei",
    "owasp_zap": "zap",
    "owasp-zap": "zap",
    "safety": "safety",
    "semgrep": "semgrep",
    "sops": "sops",
    "trivy": "trivy",
    "zap": "zap",
}

_BUILT_IN = {
    "ai-app",
    "bandit",
    "dependency-governance",
    "detect-secrets",
}


def _normalize(value: str) -> str:
    key = str(value).strip().lower().replace(" ", "-")
    if key in _ALIASES:
        return _ALIASES[key]
    if key in PROVISIONABLE_TOOLS:
        return key
    return key


def _resolve_requested(names: Sequence[str], all_tools: bool) -> List[str]:
    selected: List[str] = []
    unknown: List[str] = []
    builtins: List[str] = []
    for raw in names:
        name = _normalize(raw)
        if name in _BUILT_IN:
            if name not in builtins:
                builtins.append(name)
            continue
        tool = SCANNER_TO_TOOL.get(name, name)
        if tool not in PROVISIONABLE_TOOLS:
            unknown.append(str(raw))
            continue
        if tool not in selected:
            selected.append(tool)
    if unknown:
        raise ToolProvisionError(
            f"Unknown scanner/tool: {', '.join(unknown)}. "
            f"Available: {', '.join(PROVISIONABLE_TOOLS)}"
        )
    if all_tools:
        unsupported: List[str] = []
        for tool in PROVISIONABLE_TOOLS:
            if not tool_supported(tool):
                if tool not in selected:
                    unsupported.append(tool)
                continue
            if tool not in selected:
                selected.append(tool)
        if unsupported:
            print(
                "Not available on this platform: " + ", ".join(unsupported),
                file=sys.stderr,
            )
    if not selected and not builtins:
        raise ToolProvisionError(
            "Specify scanner tools to install (for example: onyx scanners "
            "install semgrep codeql) or pass --all."
        )
    if builtins:
        print(
            "Built in to the ONYX CLI (no download needed): "
            + ", ".join(builtins),
            file=sys.stderr,
        )
    return selected


def _print_list(json_output: bool) -> int:
    rows = tool_status()
    if json_output:
        print(json.dumps({"schema_version": 1, "tools": rows}, indent=2))
        return _EXIT_OK
    print("ONYX scanner tools")
    print(f"Cache: {rows[0]['cache']}  Target: {rows[0]['target']}")
    for row in rows:
        status = row["status"]
        line = f"{row['tool']:10s} {row['version']:14s} {status}"
        if row["path"]:
            line += f"  {row['path']}"
        if status == "incomplete":
            missing_deps = ", ".join(
                dep["tool"]
                for dep in row.get("dependencies", [])
                if dep.get("status") != "installed"
            )
            line += (
                f"  (missing dependencies: {missing_deps or 'unknown'}; "
                f"run: onyx scanners install {row['tool']})"
            )
        elif status == "unsupported":
            line += "  (not available on this platform)"
        elif status == "missing":
            line += f"  (run: onyx scanners install {row['tool']})"
        print(line)
    print(
        "\nBuilt-in scanners: ai-app, bandit, dependency-governance, "
        "detect-secrets"
    )
    return _EXIT_OK


def _install(
    names: Sequence[str],
    *,
    all_tools: bool,
    json_output: bool,
) -> int:
    try:
        selected = _resolve_requested(names, all_tools)
    except ToolProvisionError as exc:
        print(f"ONYX scanners error: {exc}", file=sys.stderr)
        return _EXIT_ERROR

    if not selected:
        if json_output:
            print(json.dumps({"schema_version": 1, "installed": []}, indent=2))
        return _EXIT_OK

    results: List[Dict[str, Any]] = []
    failures = 0
    for tool in selected:
        try:
            path = ensure_tool(tool, progress=_default_progress)
            results.append(
                {
                    "tool": tool,
                    "version": TOOL_VERSIONS[tool],
                    "status": "installed",
                    "path": str(path),
                }
            )
            if not json_output:
                print(f"Installed {tool} {TOOL_VERSIONS[tool]}: {path}")
        except ToolProvisionError as exc:
            failures += 1
            results.append(
                {
                    "tool": tool,
                    "version": TOOL_VERSIONS[tool],
                    "status": "error",
                    "error": str(exc),
                }
            )
            print(
                f"ONYX scanners error: {tool}: {exc}",
                file=sys.stderr,
            )
        except Exception as exc:  # pragma: no cover - defensive boundary
            failures += 1
            detail = getattr(exc, "strerror", None) or type(exc).__name__
            results.append(
                {
                    "tool": tool,
                    "version": TOOL_VERSIONS[tool],
                    "status": "error",
                    "error": detail,
                }
            )
            print(
                f"ONYX scanners error: {tool}: {detail}",
                file=sys.stderr,
            )

    configure_environment()
    if json_output:
        print(
            json.dumps(
                {"schema_version": 1, "installed": results},
                indent=2,
            )
        )
    elif failures == 0:
        print(f"All {len(results)} requested scanner tool(s) are ready.")
    return _EXIT_OK if failures == 0 else _EXIT_ERROR


def run_scanners_command(args: Any) -> int:
    command = getattr(args, "scanners_command", None) or "list"
    json_output = bool(getattr(args, "json_output", False))
    if command == "list":
        return _print_list(json_output)
    if command == "install":
        return _install(
            list(getattr(args, "names", []) or []),
            all_tools=bool(getattr(args, "all_tools", False)),
            json_output=json_output,
        )
    print(f"ONYX scanners error: unknown command {command}", file=sys.stderr)
    return _EXIT_ERROR
