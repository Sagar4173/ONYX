#!/usr/bin/env python3
"""Synchronize GitHub Releases for existing cli-v* tags.

Idempotently creates missing GitHub Releases from CLI version tags. The current
package version receives freshly built standalone archives; historical tags
are backfilled with release notes linking to their npm package.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional

PACKAGING_DIR = Path(__file__).resolve().parent
BACKEND_DIR = PACKAGING_DIR.parent
TAG_PREFIX = "cli-v"


def default_version() -> str:
    text = (BACKEND_DIR / "onyx_cli" / "__init__.py").read_text(
        encoding="utf-8"
    )
    match = re.search(r'^__version__\s*=\s*"([^"]+)"', text, re.MULTILINE)
    if not match:
        raise RuntimeError("Could not find onyx_cli.__version__")
    return match.group(1)


def parse_ls_remote_tags(output: str) -> Dict[str, str]:
    tags: Dict[str, str] = {}
    peeled: Dict[str, str] = {}
    for line in output.splitlines():
        if "\t" not in line:
            continue
        sha, ref = line.split("\t", 1)
        if not ref.startswith("refs/tags/"):
            continue
        name = ref[len("refs/tags/"):]
        if not name.startswith(TAG_PREFIX):
            continue
        if name.endswith("^{}"):
            peeled[name[:-3]] = sha
        else:
            tags[name] = sha
    tags.update(peeled)
    return tags


def _version_key(version: str):
    return tuple(
        (0, int(part)) if part.isdigit() else (1, part)
        for part in re.split(r"[.\-+]", version)
        if part
    )


def _release_notes(
    version: str,
    commit_sha: str,
    assets: Iterable[Path],
) -> str:
    asset_names = sorted(path.name for path in assets)
    lines = [
        f"## ONYX CLI {version}",
        "",
        "Install from npm:",
        "",
        "```sh",
        f"npm install -g onyx-security-cli@{version}",
        "```",
        "",
        f"npm package: https://www.npmjs.com/package/onyx-security-cli/v/{version}",
        "",
        f"Release commit: `{commit_sha}`",
    ]
    if asset_names:
        lines.extend(
            [
                "",
                "Standalone archives are attached for this release:",
                "",
                *[f"- `{name}`" for name in asset_names],
                "",
                "Each archive contains the native ONYX CLI bundle with the "
                "built-in scanners; additional pinned scanner tools are "
                "provisioned on first use.",
            ]
        )
    return "\n".join(lines) + "\n"


def sync_releases(
    *,
    repo: str,
    tags: Dict[str, str],
    current_version: str,
    current_target: Optional[str],
    assets_dir: Optional[Path] = None,
    gh_command: str = "gh",
    run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> List[str]:
    assets: List[Path] = []
    if assets_dir is not None and assets_dir.is_dir():
        assets = sorted(
            path for path in assets_dir.iterdir() if path.is_file()
        )
    tag_map = dict(tags)
    current_tag = f"{TAG_PREFIX}{current_version}"
    if current_tag not in tag_map and current_target:
        tag_map[current_tag] = current_target
    created: List[str] = []
    ordered_tags = sorted(
        tag_map.items(),
        key=lambda item: (_version_key(item[0][len(TAG_PREFIX):]), item[0]),
    )
    for tag, tag_sha in ordered_tags:
        version = tag[len(TAG_PREFIX):]
        view = run(
            [gh_command, "release", "view", tag, "--repo", repo],
            capture_output=True,
            text=True,
        )
        if view.returncode == 0:
            print(f"Release already exists: {tag}")
            continue
        tag_exists = tag in tags
        is_current = version == current_version
        if not tag_exists and not (is_current and current_target):
            print(f"Skipping missing tag: {tag}")
            continue
        release_assets: List[Path] = []
        if is_current and assets:
            release_assets = assets
        commit_sha = tag_sha if tag_sha else (current_target or "")
        notes = _release_notes(version, commit_sha, release_assets)
        with tempfile.TemporaryDirectory(
            prefix="onyx-release-notes-"
        ) as temporary:
            notes_path = Path(temporary) / f"{tag}.md"
            notes_path.write_text(notes, encoding="utf-8")
            command = [
                gh_command,
                "release",
                "create",
                tag,
                "--repo",
                repo,
                "--title",
                f"ONYX CLI {version}",
                "--latest=true" if is_current else "--latest=false",
                "--notes-file",
                str(notes_path),
            ]
            if not tag_exists and is_current and current_target:
                command.extend(["--target", current_target])
            command.extend(str(path) for path in release_assets)
            completed = run(command, capture_output=True, text=True)
        if completed.returncode != 0:
            raise RuntimeError(
                f"gh release create failed for {tag}:\n"
                f"{completed.stdout}\n{completed.stderr}"
            )
        print(f"Created GitHub release: {tag}")
        created.append(tag)
    return created


def remote_cli_tags() -> Dict[str, str]:
    completed = subprocess.run(
        [
            "git",
            "ls-remote",
            "--tags",
            "origin",
            f"refs/tags/{TAG_PREFIX}*",
        ],
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"git ls-remote failed:\n{completed.stdout}\n{completed.stderr}"
        )
    return parse_ls_remote_tags(completed.stdout)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"))
    parser.add_argument("--assets-dir", default=None)
    parser.add_argument("--current-version", default=None)
    parser.add_argument(
        "--current-target-sha",
        default=os.environ.get("GITHUB_SHA"),
    )
    args = parser.parse_args()
    if not args.repo:
        raise RuntimeError("--repo or GITHUB_REPOSITORY is required")
    if not os.environ.get("GH_TOKEN") and not os.environ.get(
        "GITHUB_TOKEN"
    ):
        raise RuntimeError("GH_TOKEN or GITHUB_TOKEN is required")
    gh = shutil.which("gh") or "gh"
    tags = remote_cli_tags()
    created = sync_releases(
        repo=args.repo,
        tags=tags,
        current_version=args.current_version or default_version(),
        current_target=args.current_target_sha,
        assets_dir=Path(args.assets_dir) if args.assets_dir else None,
        gh_command=gh,
    )
    print(f"Synchronized CLI releases; created: {', '.join(created) or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
