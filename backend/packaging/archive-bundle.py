#!/usr/bin/env python3
"""Create user-facing standalone archives from a built ONYX CLI bundle."""
from __future__ import annotations

import argparse
import os
import re
import tarfile
import tempfile
import zipfile
from pathlib import Path

PACKAGING_DIR = Path(__file__).resolve().parent
BACKEND_DIR = PACKAGING_DIR.parent
SUPPORTED = {
    ("win32", "x64"),
    ("linux", "x64"),
    ("darwin", "arm64"),
    ("darwin", "x64"),
}


def cli_version() -> str:
    text = (BACKEND_DIR / "onyx_cli" / "__init__.py").read_text(
        encoding="utf-8"
    )
    match = re.search(r'^__version__\s*=\s*"([^"]+)"', text, re.MULTILINE)
    if not match:
        raise RuntimeError("Could not find onyx_cli.__version__")
    return match.group(1)


def archive_platform_name(platform: str) -> str:
    return "windows" if platform == "win32" else platform


def create_archive(
    *,
    platform: str,
    arch: str,
    bundle: Path,
    out: Path,
    version: str | None = None,
) -> Path:
    target = (platform, arch)
    if target not in SUPPORTED:
        raise RuntimeError(f"Unsupported target: {target}")
    bundle = bundle.resolve()
    if not bundle.is_dir():
        raise RuntimeError(f"Bundle directory does not exist: {bundle}")
    executable_name = "onyx.exe" if platform == "win32" else "onyx"
    if not (bundle / executable_name).is_file():
        raise RuntimeError(
            f"Bundle is missing the {executable_name} executable."
        )
    version = version or cli_version()
    out.mkdir(parents=True, exist_ok=True)
    name = (
        f"onyx-{archive_platform_name(platform)}-{arch}-{version}"
        f"{'.zip' if platform == 'win32' else '.tar.gz'}"
    )
    archive_path = out / name
    descriptor, temporary = tempfile.mkstemp(
        prefix=f".{name}.", suffix=".tmp", dir=str(out)
    )
    os.close(descriptor)
    tmp_path = Path(temporary)
    try:
        if platform == "win32":
            with zipfile.ZipFile(
                tmp_path,
                "w",
                compression=zipfile.ZIP_DEFLATED,
                compresslevel=6,
            ) as archive:
                for current, dirs, files in os.walk(bundle):
                    dirs.sort()
                    files.sort()
                    current_path = Path(current)
                    for filename in files:
                        source = current_path / filename
                        relative = source.relative_to(bundle).as_posix()
                        archive.write(source, arcname=f"onyx/{relative}")
        else:
            with tarfile.open(tmp_path, "w:gz") as archive:
                archive.add(bundle, arcname="onyx", recursive=True)
        os.replace(tmp_path, archive_path)
    except BaseException:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise
    return archive_path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--platform", required=True)
    parser.add_argument("--arch", required=True)
    parser.add_argument("--bundle", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    archive = create_archive(
        platform=args.platform,
        arch=args.arch,
        bundle=Path(args.bundle),
        out=Path(args.out),
    )
    print(archive)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
