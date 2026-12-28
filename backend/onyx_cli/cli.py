"""ONYX developer and CI gate CLI.

The ``gate`` command is stdlib-only so it can run in any GitHub Actions runner
without installing backend dependencies. ``scan``, ``fix``, ``hooks``, and
``mcp`` are loaded lazily; ``scan`` and ``fix`` need the backend scanner
dependencies.

Entry point: ``onyx <scan|doctor|gate|fix|hooks|mcp>``.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from onyx_cli import __version__
from onyx_cli.terminal import safe_text

TERMINAL_STATUSES = {"passed", "failed", "error"}
EXIT_PASSED = 0
EXIT_FAILED = 1
EXIT_ERROR = 2
SEVERITIES = ("critical", "high", "medium", "low", "info")
SCAN_MODES = ("repository", "live", "full_assessment")


class CliError(Exception):
    """An expected CLI failure worth exit code 2."""


def _env(name: str) -> Optional[str]:
    value = os.environ.get(name)
    return value if value else None


def load_backend_env(path: Optional[str] = None) -> None:
    """Load ``backend/.env`` for commands that import backend settings.

    Existing environment variables win. Only ``scan``, ``fix``, and ``mcp``
    call this; ``gate`` stays stdlib-only so it works in a bare CI runner.
    """
    if path is None:
        path = str(Path(__file__).resolve().parent.parent / ".env")
    candidate = Path(path)
    if not candidate.is_file():
        return
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(candidate, override=False)


def _backend_checkout_root() -> Optional[Path]:
    """Return the backend checkout root when running from a source install.

    An editable install of ``backend/`` keeps the full backend beside this
    package and can run ``onyx fix`` and backend-backed ``onyx mcp``. Frozen
    and wheel installs do not contain ``cli/local_fix.py`` and stay standalone.
    """
    backend = Path(__file__).resolve().parent.parent
    if (
        (backend / "pyproject.toml").is_file()
        and (backend / "cli" / "local_fix.py").is_file()
        and (backend / "services" / "ai" / "fix_agent.py").is_file()
    ):
        return backend
    return None


def _prepare_backend(backend: Path) -> None:
    root = str(backend)
    if root not in sys.path:
        sys.path.insert(0, root)
    load_backend_env(str(backend / ".env"))


def _backend_fix_runner(backend: Path) -> Callable[[argparse.Namespace], int]:
    def run(args: argparse.Namespace) -> int:
        _prepare_backend(backend)
        try:
            from cli.local_fix import run_fix_command
        except ImportError as exc:
            detail = safe_text(str(exc), limit=300) or type(exc).__name__
            print(
                "ONYX fix requires the backend dependencies. From the backend "
                "checkout run pip install -r requirements.txt and "
                f"pip install -e . --no-deps ({detail}).",
                file=sys.stderr,
            )
            return EXIT_ERROR
        return run_fix_command(args)

    return run


def _backend_mcp_runner(backend: Path) -> Callable[[argparse.Namespace], int]:
    def run(args: argparse.Namespace) -> int:
        _prepare_backend(backend)
        from cli.mcp import run_mcp_command

        return run_mcp_command(args)

    return run


def _load_github_event() -> Dict[str, Any]:
    if _env("GITHUB_ACTIONS") != "true":
        return {}
    path = _env("GITHUB_EVENT_PATH")
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def resolve_repository(value: Optional[str]) -> Optional[str]:
    repository = value or _env("GITHUB_REPOSITORY")
    if not repository:
        return None
    if "://" in repository or repository.startswith("git@"):
        return repository
    if "/" not in repository:
        return None
    server = _env("GITHUB_SERVER_URL") or "https://github.com"
    return f"{server.rstrip('/')}/{repository}"


def resolve_head_repository(
    value: Optional[str],
    event: Dict[str, Any],
) -> Optional[str]:
    if value:
        return value
    pull_request = event.get("pull_request") or {}
    head = pull_request.get("head") or {}
    repo = head.get("repo") or {}
    return repo.get("clone_url")


def resolve_base_sha(value: Optional[str], event: Dict[str, Any]) -> Optional[str]:
    if value:
        return value
    pull_request = event.get("pull_request") or {}
    return (pull_request.get("base") or {}).get("sha")


def resolve_head_sha(value: Optional[str], event: Dict[str, Any]) -> Optional[str]:
    if value:
        return value
    pull_request = event.get("pull_request") or {}
    sha = (pull_request.get("head") or {}).get("sha")
    return sha or _env("GITHUB_SHA")


def _parse_severities(value: str) -> list[str]:
    severities = [
        item.strip().lower() for item in value.split(",") if item.strip()
    ]
    if not severities:
        raise CliError(
            f"Invalid severity value. Provide one or more of: "
            f"{', '.join(SEVERITIES)}"
        )
    invalid = [item for item in severities if item not in SEVERITIES]
    if invalid:
        raise CliError(
            f"Invalid severity value(s): {', '.join(invalid)}. "
            f"Allowed: {', '.join(SEVERITIES)}"
        )
    return list(dict.fromkeys(severities))


def build_payload(
    args: argparse.Namespace,
    event: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if event is None:
        event = _load_github_event()

    repository = resolve_repository(args.repository)
    base_sha = resolve_base_sha(args.base_sha, event)
    head_sha = resolve_head_sha(args.head_sha, event)

    if not repository:
        raise CliError(
            "Missing repository. Pass --repository or set GITHUB_REPOSITORY."
        )
    if not base_sha:
        raise CliError(
            "Missing base SHA. Pass --base-sha or run on a pull_request event."
        )
    if not head_sha:
        raise CliError("Missing head SHA. Pass --head-sha or set GITHUB_SHA.")

    payload: Dict[str, Any] = {
        "repository_url": repository,
        "base_sha": base_sha.strip().lower(),
        "head_sha": head_sha.strip().lower(),
        "force": bool(args.force),
    }

    head_repository = resolve_head_repository(args.head_repository, event)
    if head_repository and head_repository != repository:
        payload["head_repository_url"] = head_repository

    policy: Dict[str, Any] = {}
    if args.fail_on_new:
        policy["fail_on_new"] = _parse_severities(args.fail_on_new)
    if args.warn_on_new:
        policy["warn_on_new"] = _parse_severities(args.warn_on_new)
    if args.allow_scan_errors:
        policy["fail_on_scan_error"] = False
    if policy:
        payload["policy"] = policy

    return payload


def _require_http_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(str(url))
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise CliError("ONYX API URL must use http:// or https://")
    return url


def _open_url(request: urllib.request.Request, timeout: float):
    return urllib.request.build_opener().open(request, timeout=timeout)


def _request_json(
    method: str,
    url: str,
    token: Optional[str],
    payload: Optional[Dict[str, Any]] = None,
    timeout: float = 30,
) -> tuple[int, Dict[str, Any]]:
    _require_http_url(url)
    data = None
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    request = urllib.request.Request(
        url,
        data=data,
        headers=headers,
        method=method,
    )
    try:
        with _open_url(request, timeout) as response:
            body = response.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(body) if body else {}
            except json.JSONDecodeError as exc:
                raise CliError("ONYX API returned invalid JSON") from exc
            if not isinstance(parsed, dict):
                raise CliError("ONYX API returned an unexpected response")
            return response.status, parsed
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(body).get("detail", body)
        except (json.JSONDecodeError, AttributeError):
            detail = body
        raise CliError(
            f"ONYX API returned HTTP {exc.code}: "
            f"{safe_text(detail, limit=500)}"
        ) from exc
    except urllib.error.URLError as exc:
        raise CliError(f"Could not reach ONYX API: {exc.reason}") from exc
    except TimeoutError as exc:
        raise CliError(f"ONYX API request timed out: {exc}") from exc


def _request_bytes(
    url: str,
    token: Optional[str],
    timeout: float = 30,
) -> bytes:
    _require_http_url(url)
    headers = {"Accept": "application/sarif+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with _open_url(request, timeout) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(body).get("detail", body)
        except (json.JSONDecodeError, AttributeError):
            detail = body
        raise CliError(
            f"ONYX API returned HTTP {exc.code}: "
            f"{safe_text(detail, limit=500)}"
        ) from exc
    except urllib.error.URLError as exc:
        raise CliError(f"Could not reach ONYX API: {exc.reason}") from exc
    except TimeoutError as exc:
        raise CliError(f"ONYX API request timed out: {exc}") from exc


def write_sarif(path: str, content: bytes) -> None:
    """Write SARIF atomically so a failure never leaves a partial file."""
    target = os.path.abspath(path)
    directory = os.path.dirname(target) or "."
    descriptor, temporary = tempfile.mkstemp(
        prefix=".onyx-sarif-", suffix=".tmp", dir=directory
    )
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            # Malformed or unavailable input; ignore this recoverable error and continue.
            pass
        raise


def download_sarif(
    api_url: str,
    token: str,
    gate_id: str,
    timeout: float = 30,
) -> bytes:
    base = api_url.rstrip("/")
    safe_gate_id = urllib.parse.quote(gate_id, safe="")
    return _request_bytes(
        f"{base}/api/ci/gate/{safe_gate_id}/sarif", token, timeout
    )


def run_gate(
    api_url: str,
    token: str,
    payload: Dict[str, Any],
    timeout_seconds: int = 900,
    poll_interval: float = 5.0,
) -> Dict[str, Any]:
    base = api_url.rstrip("/")
    _, body = _request_json("POST", f"{base}/api/ci/gate", token, payload)
    if not isinstance(body, dict):
        raise CliError("ONYX API returned an unexpected response")
    gate_id = body.get("gate_id")
    if not gate_id:
        raise CliError("ONYX API did not return a gate_id")

    deadline = time.monotonic() + timeout_seconds
    while body.get("status") not in TERMINAL_STATUSES:
        if time.monotonic() >= deadline:
            raise CliError(
                f"Timed out after {timeout_seconds} seconds waiting for "
                f"gate {gate_id}"
            )
        time.sleep(poll_interval)
        _, body = _request_json(
            "GET", f"{base}/api/ci/gate/{gate_id}", token
        )
        if not isinstance(body, dict):
            raise CliError("ONYX API returned an unexpected response")
    return body


def exit_code_for(body: Dict[str, Any]) -> int:
    status = body.get("status")
    if status == "passed":
        return EXIT_PASSED
    if status == "failed":
        return EXIT_FAILED
    return EXIT_ERROR


def _escape_data(value: Any) -> str:
    return str(value).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _escape_property(value: Any) -> str:
    return _escape_data(value).replace(":", "%3A").replace(",", "%2C")


def emit_annotations(body: Dict[str, Any], *, stream=None) -> None:
    if _env("GITHUB_ACTIONS") != "true":
        return

    policy = body.get("policy")
    if not isinstance(policy, dict):
        policy = {}
    raw_fail_on = policy.get("fail_on_new") or []
    fail_on_new = (
        {item for item in raw_fail_on if isinstance(item, str)}
        if isinstance(raw_fail_on, list)
        else set()
    )
    findings = body.get("new_findings")
    if not isinstance(findings, list):
        findings = []
    for finding in findings:
        if not isinstance(finding, dict):
            continue
        title = _escape_property(
            safe_text(finding.get("rule_id") or "finding", limit=120)
        )
        file_path = _escape_property(
            safe_text(finding.get("file") or "", limit=500)
        )
        line = finding.get("line") or 0
        severity = finding.get("severity")
        level = (
            "error"
            if isinstance(severity, str) and severity in fail_on_new
            else "warning"
        )
        properties = f"title={title}"
        if file_path:
            properties += f",file={file_path}"
        if line:
            properties += f",line={safe_text(line, limit=20)}"
        message = _escape_data(
            safe_text(
                f"{str(finding.get('severity', '')).upper()}: "
                f"{finding.get('title', '')} ({finding.get('source', '')})",
                limit=1000,
            )
        )
        print(f"::{level} {properties}::{message}", file=stream)


def print_summary(body: Dict[str, Any]) -> None:
    summary = body.get("summary")
    if not isinstance(summary, dict):
        summary = {}
    counts = summary.get("new_by_severity")
    if not isinstance(counts, dict):
        counts = {}
    print(
        f"ONYX gate {safe_text(body.get('gate_id', '?'), limit=80)}: "
        f"{safe_text(body.get('status', 'unknown'), limit=40).upper()}"
    )
    if body.get("decision"):
        print(
            f"Decision: {safe_text(body['decision'], limit=80)} - "
            f"{safe_text(body.get('reason', ''), limit=500)}"
        )
    error_message = body.get("error_message")
    if error_message and error_message != body.get("reason"):
        print(f"Error: {safe_text(error_message, limit=1000)}")
    print(
        f"Repository: {safe_text(body.get('repository_url', ''), limit=500)}"
    )
    print(f"Base: {safe_text(body.get('base_sha', ''), limit=100)}")
    print(f"Head: {safe_text(body.get('head_sha', ''), limit=100)}")
    print(
        f"Changed files: {safe_text(summary.get('changed_files', 0), limit=40)} | "
        f"Base findings: {safe_text(summary.get('base_findings', 0), limit=40)} | "
        f"Head findings: {safe_text(summary.get('head_findings', 0), limit=40)}"
    )
    count_text = ", ".join(
        f"{severity} {safe_text(counts[severity], limit=40)}"
        for severity in SEVERITIES
        if counts.get(severity)
    )
    new_total = safe_text(summary.get("new_total", 0), limit=40)
    print(
        f"New findings: {new_total}"
        + (f" ({count_text})" if count_text else "")
    )

    findings = body.get("new_findings")
    if not isinstance(findings, list):
        findings = []
    if findings:
        print()
        for finding in findings:
            if not isinstance(finding, dict):
                continue
            location = safe_text(finding.get("file") or "?", limit=500)
            if finding.get("line"):
                location += f":{safe_text(finding['line'], limit=20)}"
            print(
                f"[{safe_text(finding.get('severity', ''), limit=20).upper()}] "
                f"{safe_text(finding.get('rule_id', ''), limit=120)} "
                f"{location} - "
                f"{safe_text(finding.get('title', ''), limit=300)}"
            )

    errors = body.get("scanner_errors")
    if not isinstance(errors, list):
        errors = []
    if errors:
        print()
        print("Scanner errors:")
        for error in errors:
            print(f"  - {safe_text(error, limit=1000)}")


def write_step_summary(body: Dict[str, Any]) -> None:
    path = _env("GITHUB_STEP_SUMMARY")
    if not path:
        return

    lines = [
        f"## ONYX Security Gate: "
        f"{safe_text(body.get('status', 'unknown'), limit=40).upper()}",
        "",
    ]
    if body.get("reason"):
        lines.extend([safe_text(body["reason"], limit=1000), ""])
    error_message = body.get("error_message")
    if error_message and error_message != body.get("reason"):
        lines.extend([safe_text(error_message, limit=1000), ""])

    summary = body.get("summary")
    if not isinstance(summary, dict):
        summary = {}
    lines.append(
        f"- Changed files: {safe_text(summary.get('changed_files', 0), limit=40)}"
    )
    lines.append(
        f"- New findings: {safe_text(summary.get('new_total', 0), limit=40)}"
    )

    findings = body.get("new_findings")
    if not isinstance(findings, list):
        findings = []
    if findings:
        lines.extend(
            [
                "",
                "| Severity | Rule | File | Line | Title |",
                "|---|---|---|---|---|",
            ]
        )
        for finding in findings:
            if not isinstance(finding, dict):
                continue
            cells = [
                safe_text(finding.get(key, ""), limit=500)
                for key in ("severity", "rule_id", "file", "line", "title")
            ]
            escaped = [cell.replace("|", "\\|").replace("\n", " ") for cell in cells]
            lines.append("| " + " | ".join(escaped) + " |")

    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    except OSError:
        # Malformed or unavailable input; ignore this recoverable error and continue.
        pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="onyx",
        description="Scan source code locally and gate pull requests.",
        epilog="Start here: onyx scan | onyx scan --staged | onyx doctor | onyx scanners list",
    )
    parser.add_argument("--version", action="version", version=f"onyx {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    gate = subparsers.add_parser(
        "gate",
        help="Create and poll a PR security gate run",
    )
    gate.add_argument("--api-url", default=_env("ONYX_API_URL"))
    gate.add_argument("--token", default=_env("ONYX_API_TOKEN"))
    gate.add_argument("--repository", default=None)
    gate.add_argument("--head-repository", default=None)
    gate.add_argument("--base-sha", default=None)
    gate.add_argument("--head-sha", default=None)
    gate.add_argument("--fail-on-new", default=None)
    gate.add_argument("--warn-on-new", default=None)
    gate.add_argument("--allow-scan-errors", action="store_true")
    gate.add_argument("--force", action="store_true")
    gate.add_argument("--json", action="store_true", dest="json_output")
    gate.add_argument("--sarif", default=None, metavar="PATH")
    gate.add_argument("--timeout", type=int, default=900)

    scan = subparsers.add_parser(
        "scan",
        help="Scan a repository, a live authorized application, or both",
    )
    scan.add_argument(
        "--mode",
        choices=SCAN_MODES,
        default=None,
        help=(
            "Scan mode: repository (static repository analysis only), live "
            "(authorized DAST target only; no repository required), or "
            "full_assessment (repository plus authorized deployment). "
            "Defaults to repository, or full_assessment when --target-url/"
            "--host-audit is supplied."
        ),
    )
    scan.add_argument(
        "--path", default=None, metavar="PATH",
        help=(
            "Directory to scan for repository/full_assessment scans "
            "(default: current directory; not used by live mode)"
        ),
    )
    scan.add_argument(
        "--profile",
        choices=("default", "gate", "full"),
        default=None,
        help=(
            "Scanner profile: gate (default; Bandit, detect-secrets, Semgrep, "
            "GitLeaks) or full (all local scanners). In live mode only DAST "
            "scanners run; Lynis requires --host-audit in full_assessment mode."
        ),
    )
    scan.add_argument(
        "--scanners",
        default=None,
        metavar="LIST",
        help="Comma-separated scanner selection (overrides profile defaults)",
    )
    scan.add_argument(
        "--target-url",
        default=None,
        metavar="URL",
        help=(
            "Explicit authorized http(s) target for Live Application Scan or "
            "Full Security Assessment DAST scanners (ZAP, Nuclei)"
        ),
    )
    scan.add_argument(
        "--authorize-target",
        action="store_true",
        help=(
            "Confirm you own --target-url or have explicit permission to test "
            "it (required for live and full_assessment DAST scans)"
        ),
    )
    scan.add_argument(
        "--host-audit",
        action="store_true",
        help="Allow the Lynis scanner to audit this host (full_assessment opt-in)",
    )
    scope = scan.add_mutually_exclusive_group()
    scope.add_argument(
        "--base",
        default=None,
        metavar="REV",
        help="Scan files changed between REV and the working tree",
    )
    scope.add_argument(
        "--staged",
        action="store_true",
        help="Scan exact staged index contents of paths staged for commit",
    )
    scan.add_argument(
        "--fail-on",
        default=None,
        metavar="SEVERITIES",
        help=(
            "Comma-separated severities that fail the scan, or 'none' "
            "(default: critical,high)"
        ),
    )
    scan.add_argument("--allow-scan-errors", action="store_true")
    scan.add_argument(
        "--allow-incomplete",
        action="store_true",
        help=(
            "Allow a pass when selected scanners are unavailable; coverage is "
            "still reported as incomplete"
        ),
    )
    scan.add_argument(
        "--no-install",
        action="store_true",
        help=(
            "Do not download missing pinned scanner tools automatically; "
            "report them as skipped instead"
        ),
    )
    scan.add_argument(
        "--format",
        choices=("text", "json", "sarif"),
        default=None,
        help=(
            "Scan report format (default: text; --json is an alias for "
            "--format json)"
        ),
    )
    scan.add_argument(
        "-o",
        "--output",
        default=None,
        metavar="PATH",
        help="Write the scan report to PATH atomically instead of stdout",
    )
    scan_config = scan.add_mutually_exclusive_group()
    scan_config.add_argument(
        "--config",
        default=None,
        metavar="PATH",
        help=(
            "Load scan options (profile, scanners, fail_on) from a YAML file; "
            "defaults to .onyx.yaml or .onyx.yml in the scan root"
        ),
    )
    scan_config.add_argument(
        "--no-config",
        action="store_true",
        help="Do not load a project scan config file",
    )
    scan.add_argument(
        "--verbose",
        action="store_true",
        help="Show per-scanner progress on stderr when stderr is a terminal",
    )
    scan.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress non-essential scan progress and status lines",
    )
    scan.add_argument(
        "--json", action="store_true", dest="json_output",
        help="Write one machine-readable scan report",
    )
    scan.add_argument("--no-color", action="store_true", help="Use plain terminal output")

    doctor = subparsers.add_parser("doctor", help="Check your local CLI and scanner setup")
    doctor.add_argument("--json", action="store_true", dest="json_output")
    doctor.add_argument("--no-color", action="store_true")

    scanners = subparsers.add_parser(
        "scanners",
        help="Inspect or download pinned local scanner tools",
    )
    scanners_subparsers = scanners.add_subparsers(
        dest="scanners_command", required=True
    )
    scanners_list = scanners_subparsers.add_parser(
        "list", help="Show managed scanner tools and cache status"
    )
    scanners_list.add_argument("--json", action="store_true", dest="json_output")
    scanners_install = scanners_subparsers.add_parser(
        "install",
        help="Download and verify pinned scanner tools for this platform",
    )
    scanners_install.add_argument(
        "names",
        nargs="*",
        metavar="TOOL",
        help=(
            "Scanner/tool names to install (semgrep, safety, checkov, gitleaks, "
            "trivy, sops, nuclei, codeql, zap, lynis)"
        ),
    )
    scanners_install.add_argument(
        "--all",
        action="store_true",
        dest="all_tools",
        help="Install every provisionable scanner tool supported on this platform",
    )
    scanners_install.add_argument("--json", action="store_true", dest="json_output")

    fix = subparsers.add_parser(
        "fix",
        help=(
            "Propose and optionally apply a fix for one local finding "
            "(source backend checkout only)"
        ),
        description=(
            "Run the gate profile and propose a fix for the highest-priority "
            "finding, or for --rule-id/--file. Dry run by default; --apply "
            "writes and re-scans, and --tests also runs repository tests."
        ),
    )
    fix.add_argument("--path", default=".", metavar="PATH")
    fix.add_argument(
        "--rule-id",
        "--rule",
        dest="rule_id",
        metavar="RULE",
        help="Target a specific rule ID (pair with --file)",
    )
    fix.add_argument(
        "--file",
        metavar="PATH",
        help="Finding file relative to the scan root",
    )
    fix.add_argument(
        "--line",
        type=int,
        default=None,
        help="Finding line when the rule matches more than once",
    )
    fix.add_argument(
        "--all",
        action="store_true",
        dest="all_findings",
        help="Fix up to --max-fixes findings from the local scan",
    )
    fix.add_argument(
        "--max-fixes",
        type=int,
        default=5,
        metavar="N",
        help="Maximum findings to fix with --all (default: 5, hard cap: 10)",
    )
    fix.add_argument(
        "--apply",
        action="store_true",
        help="Write the validated patch and re-scan it",
    )
    fix.add_argument(
        "--base",
        default=None,
        metavar="REV",
        help="Scan files changed between REV and the working tree",
    )
    fix.add_argument(
        "--staged",
        action="store_true",
        help="Scan files staged for commit",
    )
    fix.add_argument(
        "--no-install",
        action="store_true",
        help=(
            "Do not download missing pinned scanner tools automatically; "
            "report them as skipped instead"
        ),
    )
    fix.add_argument(
        "--run-tests",
        "--tests",
        dest="run_tests",
        action="store_true",
        help=(
            "After --apply and re-scan, run the detected repository test "
            "command (executes repository code)"
        ),
    )
    fix.add_argument(
        "--test-command",
        default=None,
        metavar="COMMAND",
        help=(
            "Repository test command; implies --run-tests and "
            "requires --apply"
        ),
    )
    fix.add_argument(
        "--test-timeout",
        type=int,
        default=300,
        metavar="SECONDS",
        help="Bounded time for the repository test command (default: 300)",
    )
    fix.add_argument("--json", action="store_true", dest="json_output")

    hooks = subparsers.add_parser(
        "hooks",
        help="Manage ONYX managed Git hooks",
    )
    hooks_subparsers = hooks.add_subparsers(
        dest="hooks_command", required=True
    )
    hooks_install = hooks_subparsers.add_parser(
        "install",
        help="Install managed pre-commit and pre-push hooks",
    )
    hooks_install.add_argument("--path", default=".", metavar="PATH")
    hooks_install.add_argument(
        "--fail-on",
        default="critical,high",
        metavar="SEVERITIES",
        help="Comma-separated severities that fail the scan, or 'none'",
    )
    hooks_install.add_argument("--allow-scan-errors", action="store_true")
    hooks_install.add_argument(
        "--allow-incomplete",
        action="store_true",
        help=(
            "Allow the hook scan to pass when selected scanners are "
            "unavailable; coverage is still reported as incomplete"
        ),
    )
    hooks_install.add_argument(
        "--pre-commit-scanners",
        default="detect-secrets,gitleaks",
        metavar="SCANNERS",
        help=(
            "Comma-separated fast scanners for the pre-commit hook "
            "(detect-secrets, gitleaks)"
        ),
    )
    hooks_install.add_argument(
        "--no-pre-commit",
        dest="pre_commit",
        action="store_false",
        default=True,
        help="Do not install the managed pre-commit hook",
    )
    hooks_install.add_argument(
        "--no-pre-push",
        dest="pre_push",
        action="store_false",
        default=True,
        help="Do not install the managed pre-push hook",
    )
    hooks_install.add_argument("--force", action="store_true")
    hooks_uninstall = hooks_subparsers.add_parser(
        "uninstall", help="Remove managed ONYX hooks and restore chained hooks"
    )
    hooks_uninstall.add_argument("--path", default=".", metavar="PATH")
    hooks_status = hooks_subparsers.add_parser(
        "status", help="Report whether managed hooks are installed"
    )
    hooks_status.add_argument("--path", default=".", metavar="PATH")
    hooks_run = hooks_subparsers.add_parser(
        "run",
        help="Run a hook scan (for Husky, pre-commit, or lefthook integration)",
    )
    hooks_run.add_argument(
        "hook_name",
        choices=("pre-commit", "pre-push"),
    )
    hooks_run.add_argument("--path", default=".", metavar="PATH")
    hooks_run.add_argument(
        "--fail-on",
        default="critical,high",
        metavar="SEVERITIES",
        help="Comma-separated severities that fail the scan, or 'none'",
    )
    hooks_run.add_argument("--allow-scan-errors", action="store_true")
    hooks_run.add_argument(
        "--allow-incomplete",
        action="store_true",
        help=(
            "Allow the hook scan to pass when selected scanners are "
            "unavailable; coverage is still reported as incomplete"
        ),
    )
    hooks_run.add_argument(
        "--pre-commit-scanners",
        "--scanners",
        dest="scanners",
        default="detect-secrets,gitleaks",
        metavar="SCANNERS",
        help=(
            "Fast scanners for a pre-commit run "
            "(detect-secrets, gitleaks)"
        ),
    )

    mcp = subparsers.add_parser(
        "mcp",
        help="Serve the ONYX MCP tools over stdio",
    )
    mcp.add_argument("--api-url", default=_env("ONYX_API_URL"))
    mcp.add_argument("--token", default=_env("ONYX_API_TOKEN"))
    mcp.add_argument(
        "--transport", choices=("stdio",), default="stdio"
    )

    return parser


def _run_gate_command(args: argparse.Namespace) -> int:
    try:
        payload = build_payload(args)
        if not args.api_url:
            raise CliError(
                "Missing ONYX API URL. Pass --api-url or set ONYX_API_URL."
            )
        if not args.token:
            raise CliError(
                "Missing ONYX API token. Pass --token or set ONYX_API_TOKEN."
            )
        body = run_gate(
            args.api_url,
            args.token,
            payload,
            timeout_seconds=args.timeout,
        )
    except CliError as exc:
        print(
            f"ONYX gate error: {safe_text(str(exc), limit=1000)}",
            file=sys.stderr,
        )
        return EXIT_ERROR

    if args.json_output:
        print(json.dumps(body, indent=2))
        emit_annotations(body, stream=sys.stderr)
    else:
        print_summary(body)
        emit_annotations(body)
    write_step_summary(body)

    if args.sarif:
        try:
            gate_id = body.get("gate_id")
            if not gate_id:
                raise CliError("ONYX API did not return a gate_id")
            content = download_sarif(args.api_url, args.token, str(gate_id))
            write_sarif(args.sarif, content)
        except (CliError, OSError) as exc:
            print(
                f"ONYX gate warning: could not write SARIF: "
                f"{safe_text(str(exc), limit=500)}",
                file=sys.stderr,
            )

    return exit_code_for(body)


def _configure_output(stdout=None, stderr=None) -> None:
    """Keep console output from crashing on non-encodable characters.

    Diffs and scanner messages can contain characters outside the terminal
    encoding (for example a UTF-8 BOM on Windows). Exact content remains
    available through ``--json``; human-readable output replaces those
    characters instead of raising ``UnicodeEncodeError``.
    """
    targets = (
        sys.stdout if stdout is None else stdout,
        sys.stderr if stderr is None else stderr,
    )
    for stream in targets:
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, OSError, ValueError):
            # Intentional fallback for this recoverable condition.
            pass


def main(
    argv: Optional[list[str]] = None,
    *,
    run_fix: Optional[Callable[[argparse.Namespace], int]] = None,
    run_mcp: Optional[Callable[[argparse.Namespace], int]] = None,
) -> int:
    _configure_output()
    parser = build_parser()
    if argv is None:
        argv = sys.argv[1:]
    if not argv:
        parser.print_help()
        return EXIT_PASSED
    args = parser.parse_args(argv)
    try:
        from onyx_cli.tool_manager import configure_environment

        configure_environment()
    except Exception as exc:
        # Keep the primary command result, but do not hide a broken setup.
        print(
            "ONYX warning: scanner environment setup failed: "
            f"{safe_text(str(exc), limit=300)}",
            file=sys.stderr,
        )

    backend = _backend_checkout_root()
    if run_fix is None and backend is not None:
        run_fix = _backend_fix_runner(backend)
    if run_mcp is None and backend is not None:
        run_mcp = _backend_mcp_runner(backend)

    if args.command == "gate":
        return _run_gate_command(args)
    if args.command == "scan":
        from onyx_cli.scan import run_scan_command

        return run_scan_command(args)
    if args.command == "doctor":
        from onyx_cli.doctor import run_doctor_command

        return run_doctor_command(args)
    if args.command == "scanners":
        from onyx_cli.scanners import run_scanners_command

        return run_scanners_command(args)
    if args.command == "fix":
        if run_fix:
            return run_fix(args)
        print(
            "ONYX fix requires the full ONYX backend checkout. From backend/ "
            "after setup (pip install -r requirements.txt and "
            "pip install -e . --no-deps), activate its virtual environment "
            "and run: onyx fix",
            file=sys.stderr,
        )
        return EXIT_ERROR
    if args.command == "hooks":
        from onyx_cli.hooks import run_hooks_command

        return run_hooks_command(args, source_checkout=run_fix is not None)
    if args.command == "mcp":
        if run_mcp:
            return run_mcp(args)
        from onyx_cli.mcp import run_mcp_command

        return run_mcp_command(args)

    parser.error(f"Unknown command: {args.command}")
    return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
