#!/usr/bin/env python3
"""Publish packed ONYX npm tarballs, platform packages before the launcher."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parents[2]


def npm_command() -> str:
    return shutil.which("npm") or ("npm.cmd" if os.name == "nt" else "npm")


def default_version() -> str:
    text = (REPO_DIR / "backend" / "onyx_cli" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__\s*=\s*"([^"]+)"', text, re.MULTILINE)
    if not match:
        raise RuntimeError("Could not find onyx_cli.__version__")
    return match.group(1)


def read_package(tarball: Path) -> dict:
    with tarfile.open(tarball, "r:gz") as archive:
        member = archive.getmember("package/package.json")
        handle = archive.extractfile(member)
        if handle is None:
            raise RuntimeError(f"Missing package.json in {tarball.name}")
        return json.loads(handle.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--packages", required=True)
    parser.add_argument("--version", default=None)
    args = parser.parse_args()
    version = args.version or default_version()
    if not os.environ.get("NPM_TOKEN") and not os.environ.get("NODE_AUTH_TOKEN"):
        raise RuntimeError("NPM_TOKEN is required to publish npm packages")

    packages = []
    for tarball in sorted(Path(args.packages).glob("*.tgz")):
        manifest = read_package(tarball)
        if manifest.get("version") != version:
            raise RuntimeError(
                f"{tarball.name} has version {manifest.get('version')!r}, expected {version!r}"
            )
        packages.append((manifest["name"] == "onyx-security-cli", tarball, manifest))
    if not any(is_main for is_main, _, _ in packages):
        raise RuntimeError("Main onyx-security-cli npm package tarball was not found")
    if len(packages) < 5:
        raise RuntimeError(f"Expected 5 npm packages, found {len(packages)}")

    for is_main, tarball, manifest in sorted(packages, key=lambda item: item[0]):
        name = manifest["name"]
        version = manifest["version"]
        existing = subprocess.run(
            [npm_command(), "view", f"{name}@{version}", "version"],
            capture_output=True,
            text=True,
        )
        if existing.returncode == 0 and version in existing.stdout:
            print(f"Already published: {name}@{version}")
            continue
        for attempt in range(3):
            published = subprocess.run(
                [npm_command(), "publish", str(tarball), "--access", "public"],
                capture_output=True,
                text=True,
            )
            if published.returncode == 0:
                print(f"Published: {name}@{version}")
                break
            output = f"{published.stdout}\n{published.stderr}"
            if "spam detection" in output and attempt < 2:
                print(
                    f"npm temporarily rejected {name}@{version} as potential spam; "
                    "retrying after 30 seconds."
                )
                time.sleep(30)
                continue
            raise RuntimeError(
                f"npm publish failed for {name}@{version}:\n{output}"
            )
        time.sleep(2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
