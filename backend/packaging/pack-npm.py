#!/usr/bin/env python3
"""Pack a built ONYX bundle into its platform-specific npm package."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

PACKAGING_DIR = Path(__file__).resolve().parent
BACKEND_DIR = PACKAGING_DIR.parent
REPO_DIR = BACKEND_DIR.parent
MAIN_PACKAGE = REPO_DIR / "npm" / "onyx-cli" / "package.json"
SUPPORTED = {
    ("win32", "x64"),
    ("linux", "x64"),
    ("darwin", "arm64"),
    ("darwin", "x64"),
}
PLATFORM_DISPLAY = {"win32": "Windows", "darwin": "macOS", "linux": "Linux"}
REPOSITORY_URL = "https://github.com/Sagar4173/ONYX"
PACKAGE_KEYWORDS = [
    "onyx",
    "security",
    "scanner",
    "sast",
    "secret-scanning",
    "dependency-scanning",
    "dast",
    "devsecops",
    "ci",
    "gate",
    "mcp",
]


def platform_readme(name: str, display: str, arch: str) -> str:
    return (
        f"# {name}\n\n"
        f"Native ONYX CLI bundle for {display} {arch}.\n\n"
        "This package is installed automatically as an optional dependency of\n"
        "[`onyx-security-cli`](https://www.npmjs.com/package/onyx-security-cli).\n"
        "Install the CLI through the main package:\n\n"
        "```sh\n"
        "npm install -g onyx-security-cli\n"
        "onyx --version\n"
        "```\n\n"
        "See the [ONYX CLI README]"
        f"({REPOSITORY_URL}/blob/master/npm/onyx-cli/README.md) for usage,\n"
        "supported commands, and configuration.\n\n"
        "## License\n\n"
        "MIT\n"
    )


def platform_package_json(
    name: str, version: str, platform: str, arch: str
) -> dict:
    if (platform, arch) not in SUPPORTED:
        raise RuntimeError(f"Unsupported target: {(platform, arch)}")
    display = PLATFORM_DISPLAY[platform]
    return {
        "name": name,
        "version": version,
        "description": f"Native ONYX CLI binary for {display} {arch}",
        "license": "MIT",
        "os": [platform],
        "cpu": [arch],
        "files": ["bin", "LICENSE", "README.md"],
        "engines": {"node": ">=18"},
        "keywords": [*PACKAGE_KEYWORDS, platform, arch],
        "repository": {
            "type": "git",
            "url": f"git+{REPOSITORY_URL}.git",
        },
        "homepage": f"{REPOSITORY_URL}#readme",
        "bugs": {"url": f"{REPOSITORY_URL}/issues"},
    }


def cli_version() -> str:
    text = (BACKEND_DIR / "onyx_cli" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__\s*=\s*"([^"]+)"', text, re.MULTILINE)
    if not match:
        raise RuntimeError("Could not find onyx_cli.__version__")
    return match.group(1)


def npm_command() -> str:
    return shutil.which("npm") or ("npm.cmd" if os.name == "nt" else "npm")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--platform", required=True)
    parser.add_argument("--arch", required=True)
    parser.add_argument("--bundle", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    target = (args.platform, args.arch)
    if target not in SUPPORTED:
        raise RuntimeError(f"Unsupported target: {target}")
    bundle = Path(args.bundle).resolve()
    if not bundle.is_dir():
        raise RuntimeError(f"Bundle directory does not exist: {bundle}")
    binary = bundle / ("onyx.exe" if args.platform == "win32" else "onyx")
    bandit = bundle / ("bandit.exe" if args.platform == "win32" else "bandit")
    if not binary.is_file() or not bandit.is_file():
        raise RuntimeError("Bundle is missing the onyx or bandit executable.")

    version = cli_version()
    main_package = json.loads(MAIN_PACKAGE.read_text(encoding="utf-8"))
    if main_package.get("version") != version:
        raise RuntimeError(
            f"npm launcher version {main_package.get('version')!r} does not match CLI {version!r}"
        )
    name = f"onyx-cli-{args.platform}-{args.arch}"
    if args.platform == "win32":
        name = f"onyx-cli-windows-{args.arch}"
    if main_package.get("optionalDependencies", {}).get(name) != version:
        raise RuntimeError(f"npm launcher does not declare {name}@{version}")

    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="onyx-npm-pack-"))
    try:
        package_dir = stage / "node_modules" / name
        package_dir.mkdir(parents=True)
        shutil.copytree(bundle, package_dir / "bin", symlinks=False)
        shutil.copy2(REPO_DIR / "LICENSE", package_dir / "LICENSE")
        display = PLATFORM_DISPLAY[args.platform]
        package_json = platform_package_json(
            name, version, args.platform, args.arch
        )
        (package_dir / "package.json").write_text(
            json.dumps(package_json, indent=2) + "\n", encoding="utf-8"
        )
        (package_dir / "README.md").write_text(
            platform_readme(name, display, args.arch), encoding="utf-8"
        )
        completed = subprocess.run(
            [npm_command(), "pack", "--pack-destination", str(out)],
            cwd=package_dir,
            capture_output=True,
            text=True,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"npm pack failed: {completed.stdout}\n{completed.stderr}"
            )

        # Exercise the JavaScript launcher against this platform package.
        fixture = stage / "fixture"
        fixture.mkdir()
        (fixture / "hello.py").write_text('print("Hello from ONYX")\n', encoding="utf-8")
        node = shutil.which("node")
        if not node:
            raise RuntimeError("Node.js is required to test the npm launcher")
        node_target = subprocess.run(
            [node, "-p", "process.platform + '-' + process.arch"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        expected_target = f"{args.platform}-{args.arch}"
        if node_target != expected_target:
            raise RuntimeError(
                f"Node reports {node_target}, expected {expected_target} for the launcher test."
            )
        env = os.environ.copy()
        env["NODE_PATH"] = str(stage / "node_modules")
        env["PATH"] = str(stage / "empty-bin")
        env["ONYX_DISABLE_TOOL_INSTALL"] = "1"
        env["ONYX_SCANNER_CACHE"] = str(stage / "empty-scanner-cache")
        (stage / "empty-bin").mkdir()
        launcher = REPO_DIR / "npm" / "onyx-cli" / "bin" / "onyx.js"
        version_result = subprocess.run(
            [node, str(launcher), "--version"],
            cwd=fixture,
            env=env,
            capture_output=True,
            text=True,
        )
        if version_result.returncode != 0 or version_result.stdout.strip() != f"onyx {version}":
            raise RuntimeError(
                f"Launcher --version failed: {version_result.stdout}\n{version_result.stderr}"
            )
        scan_result = subprocess.run(
            [node, str(launcher), "scan", "--json"],
            cwd=fixture,
            env=env,
            capture_output=True,
            text=True,
        )
        if (
            scan_result.returncode != 2
            or '"status": "error"' not in scan_result.stdout
        ):
            raise RuntimeError(
                "Launcher strict scan should fail closed: "
                f"{scan_result.stdout}\n{scan_result.stderr}"
            )
        allowed_result = subprocess.run(
            [
                node,
                str(launcher),
                "scan",
                "--json",
                "--allow-incomplete",
            ],
            cwd=fixture,
            env=env,
            capture_output=True,
            text=True,
        )
        if (
            allowed_result.returncode != 0
            or '"status": "passed"' not in allowed_result.stdout
        ):
            raise RuntimeError(
                f"Launcher scan failed: {allowed_result.stdout}\n{allowed_result.stderr}"
            )
        print(completed.stdout.strip())
        print(f"Launcher verified for {name}@{version}")
        return 0
    finally:
        shutil.rmtree(stage, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
