#!/usr/bin/env python3
"""Build and smoke-test the standalone ONYX bundle on the current platform."""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PACKAGING_DIR = Path(__file__).resolve().parent
BACKEND_DIR = PACKAGING_DIR.parent
REPO_DIR = BACKEND_DIR.parent


def cli_version() -> str:
    text = (BACKEND_DIR / "onyx_cli" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__\s*=\s*"([^"]+)"', text, re.MULTILINE)
    if not match:
        raise RuntimeError("Could not find onyx_cli.__version__")
    return match.group(1)


def executable_name(name: str) -> str:
    return f"{name}.exe" if os.name == "nt" else name


def run_checked(command: list[str], **kwargs) -> subprocess.CompletedProcess:
    completed = subprocess.run(command, capture_output=True, text=True, **kwargs)
    if completed.returncode != 0:
        raise RuntimeError(
            f"Command failed ({completed.returncode}): {' '.join(command)}\n"
            f"{completed.stdout}\n{completed.stderr}"
        )
    return completed


def run_scan(
    executable: Path,
    fixture: Path,
    empty_bin: Path,
    *args: str,
    input_text: str | None = None,
    path: str | None = None,
) -> tuple[int, str, str]:
    env = {
        "PATH": path if path is not None else str(empty_bin),
        "HOME": str(fixture.parent),
        "TMPDIR": str(fixture.parent),
        "TEMP": str(fixture.parent),
        "TMP": str(fixture.parent),
        "ONYX_SCANNER_CACHE": str(fixture.parent / "empty-scanner-cache"),
        "SystemRoot": os.environ.get("SystemRoot", ""),
        "LANG": "C.UTF-8",
        "ONYX_DISABLE_TOOL_INSTALL": "1",
    }
    completed = subprocess.run(
        [str(executable), *args],
        cwd=fixture,
        env=env,
        input=input_text,
        capture_output=True,
        text=True,
        timeout=90,
    )
    return completed.returncode, completed.stdout, completed.stderr


def smoke_test(bundle: Path, scratch: Path, version: str) -> None:
    executable = bundle / executable_name("onyx")
    fixture = scratch / "scan fixture"
    fixture.mkdir()
    empty_bin = scratch / "empty-bin"
    empty_bin.mkdir()

    code, stdout, stderr = run_scan(executable, fixture, empty_bin, "--version")
    if code != 0 or stdout.strip() != f"onyx {version}":
        raise RuntimeError(f"Unexpected --version result: {code} {stdout!r} {stderr!r}")

    code, stdout, stderr = run_scan(
        executable, fixture, empty_bin, "scanners", "list", "--json"
    )
    if code != 0:
        raise RuntimeError(
            f"Bundled scanners list failed: {code} {stderr} {stdout}"
        )
    tools = json.loads(stdout).get("tools", [])
    tool_names = {item.get("tool") for item in tools}
    if len(tools) != 10 or "codeql" not in tool_names:
        raise RuntimeError(f"Bundled scanners list incomplete: {tools}")

    (fixture / "hello.py").write_text('print("Hello from ONYX")\n', encoding="utf-8")
    code, stdout, stderr = run_scan(
        executable, fixture, empty_bin, "scan", "--json"
    )
    report = json.loads(stdout)
    if code != 2 or report.get("status") != "error":
        raise RuntimeError(
            f"Strict gate scan with missing scanners should fail closed: "
            f"{code} {stderr} {stdout}"
        )
    if report.get("coverage", {}).get("complete") is not False:
        raise RuntimeError(f"Strict gate scan did not mark coverage incomplete: {report}")

    code, stdout, stderr = run_scan(
        executable,
        fixture,
        empty_bin,
        "scan",
        "--json",
        "--allow-incomplete",
    )
    report = json.loads(stdout)
    if code != 0 or report.get("status") != "passed":
        raise RuntimeError(f"Benign bundled scan failed: {code} {stderr} {stdout}")
    used = report.get("scanners_used", [])
    if "bandit" not in used or "detect-secrets" not in used:
        raise RuntimeError(f"Built-in scanners did not run: {used}")

    code, stdout, stderr = run_scan(
        executable,
        fixture,
        empty_bin,
        "scan",
        "--profile",
        "full",
        "--fail-on",
        "none",
        "--json",
    )
    report = json.loads(stdout)
    if code != 2 or report.get("status") != "error":
        raise RuntimeError(
            f"Strict full profile with missing scanners should fail closed: "
            f"{code} {stderr} {stdout}"
        )

    code, stdout, stderr = run_scan(
        executable,
        fixture,
        empty_bin,
        "scan",
        "--profile",
        "full",
        "--fail-on",
        "none",
        "--json",
        "--allow-incomplete",
    )
    report = json.loads(stdout)
    full_used = report.get("scanners_used", [])
    skip_reasons = report.get("skip_reasons", {})
    expected_builtin = {
        "ai-app",
        "bandit",
        "dependency-governance",
        "detect-secrets",
    }
    if code != 0 or report.get("profile") != "full":
        raise RuntimeError(f"Full profile failed: {code} {stderr} {stdout}")
    if not expected_builtin.issubset(set(full_used)):
        raise RuntimeError(f"Bundled full-profile scanners missing: {full_used}")
    if "--target-url" not in skip_reasons.get("zap", ""):
        raise RuntimeError(f"Expected ZAP target URL skip reason: {skip_reasons}")
    if "--host-audit" not in skip_reasons.get("lynis", ""):
        raise RuntimeError(f"Expected Lynis host-audit skip reason: {skip_reasons}")

    (fixture / "hello.py").write_text("assert 1 == 1\n", encoding="utf-8")
    (fixture / "fixture-secret.py").write_text(
        'API_KEY = "9f8e7d6c5b4a3210fedcba9876543210"\n', encoding="utf-8"
    )
    code, stdout, stderr = run_scan(
        executable,
        fixture,
        empty_bin,
        "scan",
        "--fail-on",
        "low",
        "--json",
        "--allow-incomplete",
    )
    report = json.loads(stdout)
    findings = report.get("findings", [])
    rules = {finding.get("rule_id") for finding in findings}
    sources = {finding.get("source") for finding in findings}
    if code != 1 or "B101" not in rules or "detect-secrets" not in sources:
        raise RuntimeError(
            f"Fixture findings were incomplete: {code} {stderr} {stdout}"
        )

    code, stdout, stderr = run_scan(
        executable, fixture, empty_bin, "gate"
    )
    if code != 2 or "ONYX gate error" not in stderr:
        raise RuntimeError(
            f"Bundled gate command failed: {code} {stderr} {stdout}"
        )

    mcp_input = "\n".join(
        [
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {"protocolVersion": "2025-11-25"},
                }
            ),
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "method": "notifications/initialized",
                }
            ),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
        ]
    ) + "\n"
    code, stdout, stderr = run_scan(
        executable, fixture, empty_bin, "mcp", input_text=mcp_input
    )
    if code != 0:
        raise RuntimeError(f"Bundled MCP server failed: {code} {stderr} {stdout}")
    mcp_responses = [
        json.loads(line) for line in stdout.splitlines() if line.strip()
    ]
    if len(mcp_responses) != 2:
        raise RuntimeError(f"Unexpected MCP responses: {mcp_responses}")
    if "onyx_local_scan" not in {
        tool["name"] for tool in mcp_responses[1]["result"]["tools"]
    }:
        raise RuntimeError(f"Bundled MCP tools incomplete: {mcp_responses}")

    modern_meta = {
        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientInfo": {
            "name": "bundle-smoke",
            "version": version,
        },
        "io.modelcontextprotocol/clientCapabilities": {},
    }
    modern_input = "\n".join(
        [
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "server/discover",
                    "params": {"_meta": modern_meta},
                }
            ),
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/list",
                    "params": {"_meta": modern_meta},
                }
            ),
        ]
    ) + "\n"
    code, stdout, stderr = run_scan(
        executable, fixture, empty_bin, "mcp", input_text=modern_input
    )
    if code != 0:
        raise RuntimeError(
            f"Bundled modern MCP server failed: {code} {stderr} {stdout}"
        )
    modern_responses = [
        json.loads(line) for line in stdout.splitlines() if line.strip()
    ]
    if len(modern_responses) != 2:
        raise RuntimeError(
            f"Unexpected modern MCP responses: {modern_responses}"
        )
    discover_result = modern_responses[0]["result"]
    if (
        discover_result.get("resultType") != "complete"
        or "2026-07-28" not in discover_result.get("supportedVersions", [])
        or discover_result.get("capabilities", {}).get("tools") is None
    ):
        raise RuntimeError(
            f"Bundled modern MCP discover incomplete: {modern_responses}"
        )
    if (
        modern_responses[1]["result"].get("resultType") != "complete"
        or "onyx_local_scan"
        not in {
            tool["name"] for tool in modern_responses[1]["result"]["tools"]
        }
    ):
        raise RuntimeError(
            f"Bundled modern MCP tools incomplete: {modern_responses}"
        )

    git = shutil.which("git")
    if not git:
        raise RuntimeError("Git is required for the bundled hooks smoke test")
    hook_repo = scratch / "hook repo"
    hook_repo.mkdir()
    subprocess.run(
        [git, "-C", str(hook_repo), "init", "-q"],
        capture_output=True,
        text=True,
        check=True,
    )
    hook_path = hook_repo / ".git" / "hooks" / "pre-push"
    pre_commit_path = hook_repo / ".git" / "hooks" / "pre-commit"
    bundled_path = os.pathsep.join(
        [str(Path(git).resolve().parent), os.environ.get("PATH", "")]
    )
    code, stdout, stderr = run_scan(
        executable,
        fixture,
        empty_bin,
        "hooks",
        "install",
        "--path",
        str(hook_repo),
        "--allow-incomplete",
        path=bundled_path,
    )
    if code != 0 or not hook_path.is_file() or not pre_commit_path.is_file():
        raise RuntimeError(
            f"Bundled hooks install failed: {code} {stderr} {stdout}"
        )
    hook_content = hook_path.read_text(encoding="utf-8")
    pre_commit_content = pre_commit_path.read_text(encoding="utf-8")
    if (
        "# onyx-managed-pre-push" not in hook_content
        or "hooks run pre-push" not in hook_content
        or "# onyx-managed-pre-commit" not in pre_commit_content
        or "hooks run pre-commit" not in pre_commit_content
    ):
        raise RuntimeError(
            "Bundled hook content unexpected: "
            f"{hook_content} {pre_commit_content}"
        )
    code, stdout, stderr = run_scan(
        executable,
        fixture,
        empty_bin,
        "hooks",
        "status",
        "--path",
        str(hook_repo),
        path=bundled_path,
    )
    if (
        code != 0
        or "pre-commit" not in stdout
        or "pre-push" not in stdout
        or "installed" not in stdout
    ):
        raise RuntimeError(
            f"Bundled hooks status failed: {code} {stderr} {stdout}"
        )
    code, stdout, stderr = run_scan(
        executable,
        fixture,
        empty_bin,
        "hooks",
        "uninstall",
        "--path",
        str(hook_repo),
        path=bundled_path,
    )
    if code != 0 or hook_path.exists() or pre_commit_path.exists():
        raise RuntimeError(
            f"Bundled hooks uninstall failed: {code} {stderr} {stdout}"
        )


def current_arch() -> str:
    machine = platform.machine().lower()
    if machine in {"x86_64", "amd64"}:
        return "x64"
    if machine in {"arm64", "aarch64"}:
        return "arm64"
    raise RuntimeError(f"Unsupported build architecture: {machine}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--arch", default=None)
    args = parser.parse_args()
    actual_arch = current_arch()
    if args.arch and args.arch != actual_arch:
        raise RuntimeError(
            f"Requested architecture {args.arch}, but this interpreter runs on {actual_arch}."
        )

    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    destination = output_dir / "onyx"
    if destination.exists():
        raise RuntimeError(f"Output already exists: {destination}")

    version = cli_version()
    scratch = Path(tempfile.mkdtemp(prefix="onyx-bundle-build-"))
    try:
        dist = scratch / "dist"
        work = scratch / "work"
        spec = scratch / "spec"
        spec.mkdir()
        run_checked(
            [
                sys.executable,
                "-m",
                "PyInstaller",
                "--onedir",
                "--console",
                "--name",
                "onyx",
                "--noupx",
                "--workpath",
                str(work),
                "--distpath",
                str(dist),
                "--specpath",
                str(spec),
                "--paths",
                str(BACKEND_DIR),
                "--collect-all",
                "bandit",
                "--collect-all",
                "detect_secrets",
                "--copy-metadata",
                "bandit",
                "--copy-metadata",
                "detect-secrets",
                str(PACKAGING_DIR / "entry.py"),
            ],
            cwd=str(REPO_DIR),
        )
        built = dist / "onyx"
        shutil.copytree(built, destination, symlinks=True)
        executable = destination / executable_name("onyx")
        bandit = destination / executable_name("bandit")
        shutil.copy2(executable, bandit)
        shutil.copy2(REPO_DIR / "LICENSE", destination / "LICENSE")
        smoke_test(destination, scratch, version)
        print(f"Built standalone onyx {version} bundle at {destination}")
        return 0
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
