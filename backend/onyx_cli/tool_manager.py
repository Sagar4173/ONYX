"""Provision pinned local scanner tools for the ONYX CLI.

The npm CLI ships a small Python runtime with the built-in scanners. External
scanner tools are downloaded on first use into a per-user cache and verified
against pinned SHA-256 digests before they are executed. Python-based tools are
installed into isolated uv-managed virtual environments so they do not conflict
with the CLI runtime.
"""
from __future__ import annotations

import hashlib
import http.client
import io
import os
import platform
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from onyx_cli import __version__

CACHE_ENV = "ONYX_SCANNER_CACHE"
DISABLE_ENV = "ONYX_DISABLE_TOOL_INSTALL"

ProgressCallback = Callable[[str], None]


class ToolProvisionError(RuntimeError):
    """Raised when a pinned scanner tool cannot be provisioned."""


@dataclass(frozen=True)
class Asset:
    url: str
    sha256: str
    archive: str  # "raw", "zip", "tar.gz"


UV_VERSION = "0.14.0"
PYTHON_VERSION = "3.13"
PYTHON_TOOLS: Dict[str, str] = {
    "semgrep": "1.182.1",
    "safety": "3.8.1",
    "checkov": "3.4.15",
}
CODEQL_VERSION = "2.27.7"
ZAP_VERSION = "2.17.1"
JAVA_VERSION = "21.0.13.1+2-LTS"
NUCLEI_VERSION = "3.11.1"
NUCLEI_TEMPLATES_VERSION = "10.5.4"
LYNIS_VERSION = "3.1.7"

PROVISIONABLE_TOOLS: Tuple[str, ...] = (
    "semgrep",
    "safety",
    "checkov",
    "gitleaks",
    "trivy",
    "sops",
    "nuclei",
    "codeql",
    "zap",
    "lynis",
)

TOOL_VERSIONS: Dict[str, str] = {
    "uv": UV_VERSION,
    "python": PYTHON_VERSION,
    "semgrep": PYTHON_TOOLS["semgrep"],
    "safety": PYTHON_TOOLS["safety"],
    "checkov": PYTHON_TOOLS["checkov"],
    "gitleaks": "8.30.1",
    "trivy": "0.77.0",
    "sops": "3.13.3",
    "nuclei": NUCLEI_VERSION,
    "nuclei-templates": NUCLEI_TEMPLATES_VERSION,
    "codeql": CODEQL_VERSION,
    "zap": ZAP_VERSION,
    "java": JAVA_VERSION,
    "lynis": LYNIS_VERSION,
}

SCANNER_TO_TOOL: Dict[str, Optional[str]] = {
    "ai-app": None,
    "bandit": None,
    "checkov": "checkov",
    "codeql": "codeql",
    "dependency-governance": None,
    "detect-secrets": None,
    "gitleaks": "gitleaks",
    "git-leaks": "gitleaks",
    "lynis": "lynis",
    "nuclei": "nuclei",
    "safety": "safety",
    "semgrep": "semgrep",
    "sops": "sops",
    "trivy": "trivy",
    "zap": "zap",
    "owasp-zap": "zap",
    "owasp_zap": "zap",
}

TOOL_DEPENDENCIES: Dict[str, Tuple[str, ...]] = {
    "nuclei": ("nuclei-templates",),
    "zap": ("java",),
}

UV_ASSETS: Dict[str, Asset] = {
    "win32-x64": Asset(
        "https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-pc-windows-msvc.zip",
        "4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f",
        "zip",
    ),
    "linux-x64": Asset(
        "https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-unknown-linux-gnu.tar.gz",
        "5ef099434875a9c9178db4c6d058b829f9b0619aaf9258ee38dec848acc216b9",
        "tar.gz",
    ),
    "linux-arm64": Asset(
        "https://github.com/astral-sh/uv/releases/download/0.14.0/uv-aarch64-unknown-linux-gnu.tar.gz",
        "8c02faed8eca1fba99194a9ee56c4795ff78d894bb28559cc2898257d7a88fef",
        "tar.gz",
    ),
    "darwin-x64": Asset(
        "https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-apple-darwin.tar.gz",
        "07fdb9ee2c47f75a690aa112499a47795d16f4d4c6003e1fb039d129a7f75f45",
        "tar.gz",
    ),
    "darwin-arm64": Asset(
        "https://github.com/astral-sh/uv/releases/download/0.14.0/uv-aarch64-apple-darwin.tar.gz",
        "9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1",
        "tar.gz",
    ),
}

BINARY_ASSETS: Dict[str, Dict[str, Asset]] = {
    "gitleaks": {
        "win32-x64": Asset(
            "https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_windows_x64.zip",
            "d29144deff3a68aa93ced33dddf84b7fdc26070add4aa0f4513094c8332afc4e",
            "zip",
        ),
        "linux-x64": Asset(
            "https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz",
            "551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb",
            "tar.gz",
        ),
        "linux-arm64": Asset(
            "https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_arm64.tar.gz",
            "e4a487ee7ccd7d3a7f7ec08657610aa3606637dab924210b3aee62570fb4b080",
            "tar.gz",
        ),
        "darwin-x64": Asset(
            "https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_darwin_x64.tar.gz",
            "dfe101a4db2255fc85120ac7f3d25e4342c3c20cf749f2c20a18081af1952709",
            "tar.gz",
        ),
        "darwin-arm64": Asset(
            "https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_darwin_arm64.tar.gz",
            "b40ab0ae55c505963e365f271a8d3846efbc170aa17f2607f13df610a9aeb6a5",
            "tar.gz",
        ),
    },
    "trivy": {
        "win32-x64": Asset(
            "https://github.com/aquasecurity/trivy/releases/download/v0.77.0/trivy_0.77.0_windows-64bit.zip",
            "a9edb7f1fa8cc1617368dc9012a949448f37e0649f3995028bf15d0915115ceb",
            "zip",
        ),
        "linux-x64": Asset(
            "https://github.com/aquasecurity/trivy/releases/download/v0.77.0/trivy_0.77.0_Linux-64bit.tar.gz",
            "c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6",
            "tar.gz",
        ),
        "linux-arm64": Asset(
            "https://github.com/aquasecurity/trivy/releases/download/v0.77.0/trivy_0.77.0_Linux-ARM64.tar.gz",
            "fd74c0251b136a68532f1cdbe38c3a52c2da1b4f11b0b81f643babfbc36ca595",
            "tar.gz",
        ),
        "darwin-x64": Asset(
            "https://github.com/aquasecurity/trivy/releases/download/v0.77.0/trivy_0.77.0_macOS-64bit.tar.gz",
            "80418b41b3371b2013a28d438f6051e0d430ba6619a71efb4bcb423b367fdfd7",
            "tar.gz",
        ),
        "darwin-arm64": Asset(
            "https://github.com/aquasecurity/trivy/releases/download/v0.77.0/trivy_0.77.0_macOS-ARM64.tar.gz",
            "83a0ed9b360e31c07b9bdfed3dadea01136f83fbe3b7f6f57112b2aa033783c5",
            "tar.gz",
        ),
    },
    "sops": {
        "win32-x64": Asset(
            "https://github.com/getsops/sops/releases/download/v3.13.3/sops-v3.13.3.amd64.exe",
            "a4a9a398858fe8b2ef72d9686d930bf7c5cece9be74ad83ac3b53cfdd70e6b1c",
            "raw",
        ),
        "linux-x64": Asset(
            "https://github.com/getsops/sops/releases/download/v3.13.3/sops-v3.13.3.linux.amd64",
            "e5bec3346a873ae91d871550f3e698c1aad962aff462a080e40f25fde17fef6b",
            "raw",
        ),
        "linux-arm64": Asset(
            "https://github.com/getsops/sops/releases/download/v3.13.3/sops-v3.13.3.linux.arm64",
            "53b0abacd38ef1b12a66d6c100956691b9cefce018d91f81e73ddf7438b94d77",
            "raw",
        ),
        "darwin-x64": Asset(
            "https://github.com/getsops/sops/releases/download/v3.13.3/sops-v3.13.3.darwin.amd64",
            "42162d5cef10b74fcf80a045a70e658d7ce6e63d6ea1be6f347e44015714468d",
            "raw",
        ),
        "darwin-arm64": Asset(
            "https://github.com/getsops/sops/releases/download/v3.13.3/sops-v3.13.3.darwin.arm64",
            "b97c0d434aab577dc40310e8d22ff9e45eef4c80638ab978daae9b4681c59286",
            "raw",
        ),
    },
    "nuclei": {
        "win32-x64": Asset(
            "https://github.com/projectdiscovery/nuclei/releases/download/v3.11.1/nuclei_3.11.1_windows_amd64.zip",
            "bb6cb9ff8939b753f6fcab06fd30a15f5bc61d8382a597871334c007a85ff9d2",
            "zip",
        ),
        "linux-x64": Asset(
            "https://github.com/projectdiscovery/nuclei/releases/download/v3.11.1/nuclei_3.11.1_linux_amd64.zip",
            "ea63d4ae232808cd7c6bc00d0142428e231fab59dae01042246097d195835ab6",
            "zip",
        ),
        "linux-arm64": Asset(
            "https://github.com/projectdiscovery/nuclei/releases/download/v3.11.1/nuclei_3.11.1_linux_arm64.zip",
            "8044e3d9768ba0a744b2872c1a87e813006f013da97ca9f50f7661a4203bec07",
            "zip",
        ),
        "darwin-x64": Asset(
            "https://github.com/projectdiscovery/nuclei/releases/download/v3.11.1/nuclei_3.11.1_macOS_amd64.zip",
            "75c47ce11e9dbd4288a1c895ed85e3c4df9f4acb8237d6d178da6dccd1628f2a",
            "zip",
        ),
        "darwin-arm64": Asset(
            "https://github.com/projectdiscovery/nuclei/releases/download/v3.11.1/nuclei_3.11.1_macOS_arm64.zip",
            "7d7e291addd1fc29a9bf8d089afe878a9799b20229cbea2fb1693fc40fd4c5f0",
            "zip",
        ),
    },
}

CODEQL_ASSETS: Dict[str, Asset] = {
    "win32-x64": Asset(
        "https://github.com/github/codeql-action/releases/download/codeql-bundle-v2.27.7/codeql-bundle-win64.tar.gz",
        "567208220678647fa65691b3b697beea6d942c3c751bb3719575a36222929c56",
        "tar.gz",
    ),
    "linux-x64": Asset(
        "https://github.com/github/codeql-action/releases/download/codeql-bundle-v2.27.7/codeql-bundle-linux64.tar.gz",
        "3305b7323394d5a0e31b1804bdb6869ecb79417d14b8a7d1ae66e5fdc347ff60",
        "tar.gz",
    ),
    "linux-arm64": Asset(
        "https://github.com/github/codeql-action/releases/download/codeql-bundle-v2.27.7/codeql-bundle-linux-arm64.tar.gz",
        "aaee40ab6b257c31016322b850a069936075b45f3819c62efca9863df5e4203f",
        "tar.gz",
    ),
    "darwin-x64": Asset(
        "https://github.com/github/codeql-action/releases/download/codeql-bundle-v2.27.7/codeql-bundle-osx64.tar.gz",
        "28d9d65c3f477c859927e6c1cc6b52ae9c8939b310876ab130e862634cdff4ad",
        "tar.gz",
    ),
    # GitHub publishes the macOS bundle as osx64; it runs on Apple Silicon
    # (Rosetta where the bundle itself is x86_64).
    "darwin-arm64": Asset(
        "https://github.com/github/codeql-action/releases/download/codeql-bundle-v2.27.7/codeql-bundle-osx64.tar.gz",
        "28d9d65c3f477c859927e6c1cc6b52ae9c8939b310876ab130e862634cdff4ad",
        "tar.gz",
    ),
}

ZAP_ASSETS: Dict[str, Asset] = {
    "win32-x64": Asset(
        "https://github.com/zaproxy/zaproxy/releases/download/v2.17.1/ZAP_2.17.1_Crossplatform.zip",
        "128968bed4afebc7bc4d6170d34d31927f69e2b52913b164450c8567eef7100e",
        "zip",
    ),
    "darwin-x64": Asset(
        "https://github.com/zaproxy/zaproxy/releases/download/v2.17.1/ZAP_2.17.1_Crossplatform.zip",
        "128968bed4afebc7bc4d6170d34d31927f69e2b52913b164450c8567eef7100e",
        "zip",
    ),
    "darwin-arm64": Asset(
        "https://github.com/zaproxy/zaproxy/releases/download/v2.17.1/ZAP_2.17.1_Crossplatform.zip",
        "128968bed4afebc7bc4d6170d34d31927f69e2b52913b164450c8567eef7100e",
        "zip",
    ),
    "linux-x64": Asset(
        "https://github.com/zaproxy/zaproxy/releases/download/v2.17.1/ZAP_2.17.1_Linux.tar.gz",
        "422ef5424c291a6ed7154894e83df3f4e6fbad511465c0ceaf0fc47b0eb24a58",
        "tar.gz",
    ),
    "linux-arm64": Asset(
        "https://github.com/zaproxy/zaproxy/releases/download/v2.17.1/ZAP_2.17.1_Linux.tar.gz",
        "422ef5424c291a6ed7154894e83df3f4e6fbad511465c0ceaf0fc47b0eb24a58",
        "tar.gz",
    ),
}

JAVA_ASSETS: Dict[str, Asset] = {
    "win32-x64": Asset(
        "https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/OpenJDK21U-jre_x64_windows_hotspot_21.0.13.1_2.zip",
        "e15ee1e54a5a3b38027a09cedfa87bc3348d7dd3ce50866dd3d9671d7fffc6c1",
        "zip",
    ),
    "linux-x64": Asset(
        "https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/OpenJDK21U-jre_x64_linux_hotspot_21.0.13.1_2.tar.gz",
        "18f44fab9065217f3ba61d0eef8a7b5f3c3713aa7293001b0d4ac10ede3850f0",
        "tar.gz",
    ),
    "linux-arm64": Asset(
        "https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/OpenJDK21U-jre_aarch64_linux_hotspot_21.0.13.1_2.tar.gz",
        "52bc58323d9266538a6361a3cf8365fc1186dd9510d7f33f623681c4aabb7e72",
        "tar.gz",
    ),
    "darwin-x64": Asset(
        "https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/OpenJDK21U-jre_x64_mac_hotspot_21.0.13.1_2.tar.gz",
        "10cee6ba4cd83fd4613a3f0bb3ef9dddd68c68d5f3ccfcc7e456707c9e1eafe0",
        "tar.gz",
    ),
    "darwin-arm64": Asset(
        "https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/OpenJDK21U-jre_aarch64_mac_hotspot_21.0.13.1_2.tar.gz",
        "848feb1906c7de79de4f8391636042193fbd46eff86e26299506c4656f62c260",
        "tar.gz",
    ),
}

NUCLEI_TEMPLATES_ASSET = Asset(
    "https://codeload.github.com/projectdiscovery/nuclei-templates/tar.gz/refs/tags/v10.5.4",
    "403b5f3f23386ff59f044f374206125f75d8f777af844c53af12e498a8dc88e2",
    "tar.gz",
)

LYNIS_ASSET = Asset(
    "https://codeload.github.com/CISOfy/lynis/tar.gz/refs/tags/3.1.7",
    "48d829d0dc2c583a3e838cc09a7190b69a3af844bcb913c7cf9c0226b04b95c5",
    "tar.gz",
)


def cache_root() -> Path:
    raw = os.environ.get(CACHE_ENV)
    if raw:
        return Path(raw).expanduser()
    return Path.home() / ".onyx" / "scanners"


def current_target() -> str:
    machine = platform.machine().lower()
    if machine in {"x86_64", "amd64"}:
        arch = "x64"
    elif machine in {"arm64", "aarch64"}:
        arch = "arm64"
    else:
        arch = machine or "unknown"
    if os.name == "nt":
        plat = "win32"
    elif sys.platform == "darwin":
        plat = "darwin"
    else:
        plat = "linux"
    return f"{plat}-{arch}"


def target_root(target: Optional[str] = None) -> Path:
    return cache_root() / (target or current_target())


def _exe_name(name: str, target: Optional[str] = None) -> str:
    if (target or current_target()).startswith("win32"):
        return f"{name}.exe"
    return name


def _is_windows(target: Optional[str] = None) -> bool:
    return (target or current_target()).startswith("win32")


def _is_supported(tool: str, target: str) -> bool:
    if tool in PYTHON_TOOLS:
        return target in UV_ASSETS
    if tool == "uv":
        return target in UV_ASSETS
    if tool in BINARY_ASSETS:
        return target in BINARY_ASSETS[tool]
    if tool == "codeql":
        return target in CODEQL_ASSETS
    if tool == "zap":
        return target in ZAP_ASSETS and target in JAVA_ASSETS
    if tool == "java":
        return target in JAVA_ASSETS
    if tool == "nuclei-templates":
        return True
    if tool == "lynis":
        return not target.startswith("win32")
    return False


def tool_supported(tool: str) -> bool:
    """Return whether a provisionable tool has a pinned build for this target."""
    return _is_supported(str(tool).strip().lower(), current_target())


def _find_file(root: Path, names: Sequence[str], max_depth: int = 5) -> Optional[Path]:
    if not root.is_dir():
        return None
    exact = {name.lower() for name in names}
    root_depth = len(root.parts)
    for current, dirs, files in os.walk(root):
        current_path = Path(current)
        if len(current_path.parts) - root_depth >= max_depth:
            dirs[:] = []
        dirs.sort()
        for filename in sorted(files):
            candidate = current_path / filename
            if filename.lower() in exact:
                return candidate
    return None


def _python_tool_executable(name: str, root: Path, target: str) -> Path:
    base = root / "python-tools" / name / PYTHON_TOOLS[name] / "venv"
    if _is_windows(target):
        exe = base / "Scripts" / f"{name}.exe"
        if exe.is_file():
            return exe
        return root / "bin" / f"{name}.cmd"
    return base / "bin" / name


def _python_wrapper_content(name: str, venv_dir: Path) -> str:
    scripts = venv_dir / "Scripts"
    return (
        "@echo off\r\n"
        f'"{scripts / "python.exe"}" "{scripts / name}" %*\r\n'
    )


def _python_wrapper_is_current(name: str, root: Path, target: str) -> bool:
    if not _is_windows(target):
        return True
    venv_dir = root / "python-tools" / name / PYTHON_TOOLS[name] / "venv"
    scripts = venv_dir / "Scripts"
    wrapper = root / "bin" / f"{name}.cmd"
    if not (scripts / "python.exe").is_file() or not (
        scripts / name
    ).is_file():
        return False
    try:
        return (
            wrapper.read_bytes()
            == _python_wrapper_content(name, venv_dir).encode("utf-8")
        )
    except OSError:
        return False


def _write_python_cmd_wrapper(
    name: str,
    root: Path,
    target: str,
    venv_dir: Path,
) -> Optional[Path]:
    if not _is_windows(target):
        return None
    scripts = venv_dir / "Scripts"
    python_exe = scripts / "python.exe"
    script = scripts / name
    if not python_exe.is_file() or not script.is_file():
        return None
    wrapper = root / "bin" / f"{name}.cmd"
    _atomic_write_bytes(
        wrapper,
        _python_wrapper_content(name, venv_dir).encode("utf-8"),
    )
    return wrapper


def _find_java_executable(root: Path, target: str) -> Optional[Path]:
    java_root = root / "java" / JAVA_VERSION
    return _find_file(
        java_root,
        (_exe_name("java", target),),
        max_depth=5,
    )


def _find_managed_python(root: Path, target: str) -> Optional[Path]:
    python_root = root / "python"
    if not python_root.is_dir():
        return None
    prefix = f"cpython-{PYTHON_VERSION}"
    for child in sorted(python_root.iterdir()):
        if not child.is_dir():
            continue
        if not (
            child.name == prefix
            or child.name.startswith(prefix + "-")
            or child.name.startswith(prefix + ".")
            or child.name.startswith(prefix + "+")
        ):
            continue
        found = _find_file(
            child,
            (_exe_name("python", target), "python3", "python"),
            max_depth=4,
        )
        if found is not None:
            return found
    return None


def _zap_wrapper_content() -> str:
    return (
        "@echo off\r\n"
        f'pushd "%~dp0..\\zap\\{ZAP_VERSION}"\r\n'
        "call zap.bat %*\r\n"
        'set "ONYX_ZAP_RC=%ERRORLEVEL%"\r\n'
        "popd\r\n"
        "exit /b %ONYX_ZAP_RC%\r\n"
    )


def _find_zap_script(root: Path, target: str) -> Optional[Path]:
    search_root = root / "zap" / ZAP_VERSION
    if _is_windows(target):
        wrapper = root / "bin" / "zap.bat"
        if wrapper.is_file():
            script = _find_file(search_root, ("zap.bat",), max_depth=4)
            try:
                current = (
                    script is not None
                    and wrapper.read_bytes()
                    == _zap_wrapper_content().encode("utf-8")
                )
            except OSError:
                current = False
            if current:
                return wrapper
        names: Sequence[str] = ("zap.bat", "zap.sh")
    else:
        names = ("zap.sh", "zap.bat")
    for name in names:
        found = _find_file(search_root, (name,), max_depth=4)
        if found is not None:
            return found
    return None


def _ensure_zap_wrapper(root: Path, target: str) -> Optional[Path]:
    """Create a Windows launcher that runs zap.bat from its install directory.

    The upstream Windows zap.bat assumes the caller's working directory is the
    ZAP installation directory. ONYX resolves scanners as absolute paths from
    arbitrary working directories, so wrap it with pushd/popd.
    """
    if not _is_windows(target):
        return _find_zap_script(root, target)
    script = _find_file(
        root / "zap" / ZAP_VERSION,
        ("zap.bat",),
        max_depth=4,
    )
    if script is None:
        return None
    bin_dir = root / "bin"
    content = _zap_wrapper_content().encode("utf-8")
    wrapper = bin_dir / "zap.bat"
    try:
        existing = wrapper.read_bytes()
    except OSError:
        existing = None
    if existing != content:
        _atomic_write_bytes(wrapper, content)
    return wrapper


def _version_stamp(root: Path, tool: str) -> Path:
    return root / ".versions" / f"{tool}.version"


def _stamp_matches(root: Path, tool: str) -> bool:
    version = TOOL_VERSIONS.get(tool)
    if not version:
        return False
    try:
        return _version_stamp(root, tool).read_text(
            encoding="utf-8"
        ).strip() == version
    except OSError:
        return False


def _atomic_write_bytes(destination: Path, content: bytes) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp: Optional[Path] = None
    try:
        fd, temp_name = tempfile.mkstemp(
            prefix=f".{destination.name}.",
            suffix=".tmp",
            dir=str(destination.parent),
        )
        temp = Path(temp_name)
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
        os.replace(temp, destination)
        temp = None
    except OSError as exc:
        raise ToolProvisionError(
            f"Could not write {destination.name}: {exc}"
        ) from exc
    finally:
        if temp is not None:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                # Malformed or unavailable input; ignore this recoverable error and continue.
                pass


def _write_stamp(root: Path, tool: str) -> None:
    version = TOOL_VERSIONS[tool]
    _atomic_write_text(_version_stamp(root, tool), version)


def _atomic_write_text(destination: Path, text: str) -> None:
    _atomic_write_bytes(destination, text.encode("utf-8"))


def _installed_path(
    tool: str,
    root: Optional[Path] = None,
    target: Optional[str] = None,
) -> Optional[Path]:
    target = target or current_target()
    root = root or target_root(target)
    if tool in BINARY_ASSETS:
        candidate = root / "bin" / _exe_name(tool, target)
        return (
            candidate
            if candidate.is_file() and _stamp_matches(root, tool)
            else None
        )
    if tool in PYTHON_TOOLS:
        candidate = _python_tool_executable(tool, root, target)
        if not candidate.is_file():
            return None
        if (
            _is_windows(target)
            and candidate.suffix.lower() != ".exe"
            and not _python_wrapper_is_current(tool, root, target)
        ):
            return None
        return candidate
    if tool == "codeql":
        candidate = _find_file(
            root / "codeql" / CODEQL_VERSION,
            (_exe_name("codeql", target),),
            max_depth=5,
        )
        return candidate
    if tool == "zap":
        return _find_zap_script(root, target)
    if tool == "java":
        return _find_java_executable(root, target)
    if tool == "uv":
        candidate = root / "bin" / _exe_name("uv", target)
        return (
            candidate
            if candidate.is_file() and _stamp_matches(root, "uv")
            else None
        )
    if tool == "lynis":
        if _is_windows(target):
            return None
        candidate = root / "lynis" / LYNIS_VERSION / "lynis"
        return candidate if candidate.is_file() else None
    if tool == "nuclei-templates":
        candidate = root / "nuclei-templates" / NUCLEI_TEMPLATES_VERSION
        if candidate.is_dir() and (candidate / "http").is_dir():
            return candidate
        return None
    return None


def managed_tool_path(name: str) -> Optional[str]:
    """Return a managed provisioned executable for a scanner/tool name."""
    lower = str(name).strip().lower()
    target = current_target()
    root = target_root(target)
    if lower in {"zap", "zap.sh", "zap.bat", "zap.exe"}:
        script = _find_zap_script(root, target)
        if script is None:
            return None
        if _is_windows(target) and lower in {"zap", "zap.bat"}:
            wrapper = _ensure_zap_wrapper(root, target)
            if wrapper is not None:
                script = wrapper
        if lower in {"zap", script.name.lower()}:
            return str(script)
        return None
    if lower == "java":
        path = _find_java_executable(root, target)
        return str(path) if path else None
    if lower == "uv":
        path = _installed_path("uv", root, target)
        return str(path) if path else None
    if lower in BINARY_ASSETS or lower in PYTHON_TOOLS or lower in {"codeql", "lynis"}:
        path = _installed_path(lower, root, target)
        return str(path) if path else None
    return None


def managed_templates_dir() -> Optional[str]:
    target = current_target()
    path = _installed_path("nuclei-templates", target_root(target), target)
    return str(path) if path else None


def managed_jdk_home() -> Optional[str]:
    target = current_target()
    java = _find_java_executable(target_root(target), target)
    if java is None:
        return None
    return str(java.parent.parent)


def configure_environment() -> None:
    """Expose managed runtime dependencies (Java, templates, Python) to scanners.

    Manage scanner executables through explicit resolution rather than by adding
    the managed ``bin`` directory to ``PATH``; otherwise stale or unstamped
    binaries in the cache could bypass pinned-version validation.
    """
    target = current_target()
    root = target_root(target)
    add_paths: List[str] = []

    if _is_windows(target) and (root / "zap" / ZAP_VERSION).is_dir():
        _ensure_zap_wrapper(root, target)
    java_exe = _find_java_executable(root, target)
    if java_exe is not None:
        java_home = java_exe.parent.parent
        os.environ["JAVA_HOME"] = str(java_home)
        java_bin = java_home / "bin"
        if java_bin.is_dir():
            add_paths.append(str(java_bin))

    templates = _installed_path("nuclei-templates", root, target)
    if templates is not None and not os.environ.get("NUCLEI_TEMPLATES_DIR"):
        os.environ["NUCLEI_TEMPLATES_DIR"] = str(templates)

    python = _find_managed_python(root, target)
    if python is not None and _stamp_matches(root, "python"):
        add_paths.append(str(python.parent))

    if add_paths:
        current = os.environ.get("PATH", "")
        existing = {
            os.path.normcase(os.path.normpath(entry))
            for entry in current.split(os.pathsep)
            if entry
        }
        ordered: List[str] = []
        for entry in add_paths:
            key = os.path.normcase(os.path.normpath(entry))
            if key not in existing:
                existing.add(key)
                ordered.append(entry)
        if ordered:
            os.environ["PATH"] = os.pathsep.join([*ordered, current])


def install_disabled() -> bool:
    value = os.environ.get(DISABLE_ENV, "").strip().lower()
    return value in {"1", "true", "yes", "on"}


def _default_progress(message: str) -> None:
    print(f"ONYX scanners: {message}", file=sys.stderr, flush=True)


def _safe_member_parts(name: str) -> Tuple[str, ...]:
    if not name or "\x00" in name:
        raise ToolProvisionError("Archive contains an unsafe path")
    normalized = name.replace("\\", "/")
    if normalized.startswith("/") or (
        len(normalized) >= 2 and normalized[1] == ":"
    ):
        raise ToolProvisionError("Archive contains an unsafe path")
    try:
        candidate = Path(name)
        if candidate.is_absolute() or candidate.drive:
            raise ToolProvisionError("Archive contains an unsafe path")
    except ValueError as exc:
        raise ToolProvisionError("Archive contains an unsafe path") from exc
    raw_parts = normalized.split("/")
    if any(part == ".." for part in raw_parts):
        raise ToolProvisionError("Archive contains an unsafe path")
    parts = tuple(part for part in raw_parts if part not in ("", "."))
    if not parts:
        raise ToolProvisionError("Archive contains an unsafe path")
    return parts


def _resolve_link_parts(
    parts: Tuple[str, ...], linkname: str
) -> Tuple[str, ...]:
    if not linkname or "\x00" in linkname:
        raise ToolProvisionError("Archive contains an unsafe link")
    normalized = linkname.replace("\\", "/")
    if normalized.startswith("/") or (
        len(normalized) >= 2 and normalized[1] == ":"
    ):
        raise ToolProvisionError("Archive contains an unsafe link")
    try:
        candidate = Path(linkname)
        if candidate.is_absolute() or candidate.drive:
            raise ToolProvisionError("Archive contains an unsafe link")
    except ValueError as exc:
        raise ToolProvisionError("Archive contains an unsafe link") from exc
    stack = list(parts[:-1])
    for component in normalized.split("/"):
        if component in ("", "."):
            continue
        if component == "..":
            if not stack:
                raise ToolProvisionError("Archive contains an unsafe link")
            stack.pop()
        else:
            stack.append(component)
    return tuple(stack)


def _ensure_safe_parents(base: Path, parts: Tuple[str, ...]) -> None:
    current = base
    for part in parts[:-1]:
        current = current / part
        if current.is_symlink():
            raise ToolProvisionError("Archive contains a path through a symlink")
        if current.exists():
            if not current.is_dir():
                raise ToolProvisionError("Archive contains conflicting entries")
            continue
        try:
            current.mkdir()
        except OSError as exc:
            raise ToolProvisionError(f"Could not extract archive: {exc}") from exc


def _apply_archive_mode(path: Path, mode: int) -> None:
    if os.name == "nt":
        return
    try:
        os.chmod(path, mode & 0o777)
    except OSError:
        # Malformed or unavailable input; ignore this recoverable error and continue.
        pass


def _validate_symlink_inside(link_path: Path, destination_root: Path) -> None:
    try:
        link_path.resolve(strict=False).relative_to(destination_root)
    except (OSError, RuntimeError, ValueError) as exc:
        raise ToolProvisionError("Archive contains an unsafe link") from exc


def _extract_tar_fileobj(source, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    destination_root = destination.resolve()
    with tarfile.open(fileobj=source, mode="r:gz") as handle:
        entries: List[Tuple[tarfile.TarInfo, Tuple[str, ...]]] = []
        symlink_paths: set[Tuple[str, ...]] = set()
        for member in handle.getmembers():
            normalized_name = member.name.replace("\\", "/")
            if member.isdir() and all(
                part in ("", ".") for part in normalized_name.split("/")
            ):
                continue
            parts = _safe_member_parts(member.name)
            if member.issym():
                _resolve_link_parts(parts, member.linkname)
                symlink_paths.add(parts)
            elif member.islnk():
                _safe_member_parts(member.linkname)
            elif not (member.isfile() or member.isdir()):
                raise ToolProvisionError("Archive contains an unsupported file type")
            entries.append((member, parts))

        # Nothing may be written through a symlink entry. Chained symlinks are
        # validated after creation so targets that resolve outside are rejected.
        for _member, parts in entries:
            for depth in range(1, len(parts)):
                if parts[:depth] in symlink_paths:
                    raise ToolProvisionError(
                        "Archive contains a path through a symlink"
                    )

        hardlink_targets: Dict[int, Tuple[str, ...]] = {}
        for index, (member, parts) in enumerate(entries):
            if not member.islnk():
                continue
            target_parts = _safe_member_parts(member.linkname)
            for depth in range(1, len(target_parts)):
                if target_parts[:depth] in symlink_paths:
                    raise ToolProvisionError("Archive contains an unsafe link")
            if target_parts in symlink_paths:
                raise ToolProvisionError("Archive contains an unsafe link")
            try:
                destination.joinpath(*target_parts).resolve().relative_to(
                    destination_root
                )
            except (OSError, ValueError) as exc:
                raise ToolProvisionError(
                    "Archive contains an unsafe link"
                ) from exc
            hardlink_targets[index] = target_parts

        # Extract regular files and directories first.
        for member, parts in entries:
            if member.isdir():
                _ensure_safe_parents(destination, parts)
                target = destination.joinpath(*parts)
                if target.is_symlink():
                    raise ToolProvisionError("Archive contains an unsafe link")
                if target.exists():
                    if not target.is_dir():
                        raise ToolProvisionError(
                            "Archive contains conflicting entries"
                        )
                else:
                    target.mkdir()
            elif member.isfile():
                _ensure_safe_parents(destination, parts)
                target = destination.joinpath(*parts)
                if target.is_symlink():
                    raise ToolProvisionError("Archive contains an unsafe link")
                if target.exists() and not target.is_file():
                    raise ToolProvisionError("Archive contains conflicting entries")
                extracted = handle.extractfile(member)
                if extracted is None:
                    raise ToolProvisionError(
                        f"Archive member {member.name} could not be read"
                    )
                with extracted, open(target, "wb") as output:
                    shutil.copyfileobj(extracted, output)
                _apply_archive_mode(target, member.mode)

        # Symlinks are created only after every regular file is written.
        for member, parts in entries:
            if not member.issym():
                continue
            _ensure_safe_parents(destination, parts)
            target = destination.joinpath(*parts)
            if target.exists() or target.is_symlink():
                raise ToolProvisionError("Archive contains conflicting entries")
            link_target = (
                member.linkname.replace("/", os.sep)
                if os.name == "nt"
                else member.linkname
            )
            try:
                os.symlink(link_target, target)
            except OSError as exc:
                if os.name == "nt":
                    resolved = destination.joinpath(
                        *_resolve_link_parts(parts, member.linkname)
                    )
                    if resolved.is_file():
                        shutil.copy2(resolved, target)
                        _apply_archive_mode(target, resolved.stat().st_mode)
                        continue
                raise ToolProvisionError(
                    f"Could not extract archive link: {exc}"
                ) from exc
            _validate_symlink_inside(target, destination_root)

        # Hardlinks may only reference already-extracted regular files.
        for index, (member, parts) in enumerate(entries):
            if not member.islnk():
                continue
            _ensure_safe_parents(destination, parts)
            source_path = destination.joinpath(*hardlink_targets[index])
            if source_path.is_symlink() or not source_path.is_file():
                raise ToolProvisionError("Archive contains an unsafe link")
            try:
                source_path.resolve().relative_to(destination_root)
            except (OSError, ValueError) as exc:
                raise ToolProvisionError(
                    "Archive contains an unsafe link"
                ) from exc
            link_path = destination.joinpath(*parts)
            if link_path.exists() or link_path.is_symlink():
                raise ToolProvisionError("Archive contains conflicting entries")
            try:
                os.link(source_path, link_path)
            except OSError:
                shutil.copy2(source_path, link_path)
                _apply_archive_mode(link_path, source_path.stat().st_mode)

        # Resolve the complete symlink graph to reject chains that escape.
        for member, parts in entries:
            if not member.issym():
                continue
            link_path = destination.joinpath(*parts)
            _validate_symlink_inside(link_path, destination_root)


def _extract_tar(archive: Path, destination: Path) -> None:
    with open(archive, "rb") as handle:
        _extract_tar_fileobj(handle, destination)


def _extract_zip(archive: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as handle:
        entries: List[Tuple[zipfile.ZipInfo, Tuple[str, ...], int, bool]] = []
        for info in handle.infolist():
            normalized = info.filename.replace("\\", "/")
            is_dir = info.is_dir() or normalized.endswith("/")
            if is_dir and all(
                part in ("", ".") for part in normalized.split("/")
            ):
                continue
            parts = _safe_member_parts(info.filename)
            mode = (info.external_attr >> 16) & 0xFFFF
            if stat.S_ISLNK(mode):
                raise ToolProvisionError("Archive contains an unsupported file type")
            entries.append((info, parts, mode, is_dir))
        for info, parts, mode, is_dir in entries:
            _ensure_safe_parents(destination, parts)
            target = destination.joinpath(*parts)
            if target.is_symlink():
                raise ToolProvisionError("Archive contains an unsafe link")
            if is_dir:
                if target.exists():
                    if not target.is_dir():
                        raise ToolProvisionError(
                            "Archive contains conflicting entries"
                        )
                else:
                    target.mkdir()
                continue
            if target.exists() and target.is_dir():
                raise ToolProvisionError("Archive contains conflicting entries")
            with handle.open(info) as source, open(target, "wb") as output:
                shutil.copyfileobj(source, output)
            if mode & 0o777:
                _apply_archive_mode(target, mode)


def _extract_archive(archive: Path, destination: Path, kind: str) -> None:
    if kind == "tar.gz":
        _extract_tar(archive, destination)
    elif kind == "zip":
        _extract_zip(archive, destination)
    else:
        raise ToolProvisionError(f"Unsupported archive type: {kind}")


_DOWNLOAD_ERRORS = (
    urllib.error.URLError,
    OSError,
    TimeoutError,
    http.client.HTTPException,
    ValueError,
)


def _validate_download_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(str(url))
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise ValueError("download URL must use http or https")
    return url


def _open_url(request: urllib.request.Request, timeout: float):
    return urllib.request.build_opener().open(request, timeout=timeout)


def _download_asset(
    asset: Asset,
    destination: Path,
    label: str,
    progress: Optional[ProgressCallback] = None,
) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    part: Optional[Path] = None
    try:
        _validate_download_url(asset.url)
        fd, temp_name = tempfile.mkstemp(
            prefix=f".{destination.name}.",
            suffix=".part",
            dir=str(destination.parent),
        )
        part = Path(temp_name)
        with os.fdopen(fd, "wb") as handle:
            request = urllib.request.Request(
                asset.url,
                headers={"User-Agent": f"onyx-cli/{__version__}"},
            )
            with _open_url(request, 60) as response:
                total_header = response.headers.get("Content-Length")
                total = (
                    int(total_header)
                    if total_header and total_header.isdigit()
                    else 0
                )
                digest = hashlib.sha256()
                downloaded = 0
                next_report = 10
                if progress:
                    progress(f"Downloading {label}...")
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    handle.write(chunk)
                    digest.update(chunk)
                    downloaded += len(chunk)
                    if progress and total:
                        percent = int(downloaded * 100 / total)
                        if percent >= next_report:
                            progress(
                                f"Downloading {label}: {min(percent, 100)}%"
                            )
                            next_report = ((percent // 10) + 1) * 10
        actual = digest.hexdigest().lower()
        if actual != asset.sha256.lower():
            raise ToolProvisionError(
                f"Checksum verification failed for {label}"
            )
        os.replace(part, destination)
        part = None
    except ToolProvisionError:
        raise
    except _DOWNLOAD_ERRORS as exc:
        detail = getattr(exc, "reason", None) or type(exc).__name__
        raise ToolProvisionError(
            f"Could not download {label}: {detail}"
        ) from exc
    finally:
        if part is not None:
            try:
                part.unlink(missing_ok=True)
            except OSError:
                # Malformed or unavailable input; ignore this recoverable error and continue.
                pass


def _chmod_executable(path: Path) -> None:
    if os.name == "nt":
        return
    try:
        mode = path.stat().st_mode
        path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    except OSError:
        # Malformed or unavailable input; ignore this recoverable error and continue.
        pass


def _replace_with_copy(source: Path, destination: Path) -> None:
    """Atomically install ``source`` at ``destination`` via a unique temp file."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp: Optional[Path] = None
    try:
        fd, temp_name = tempfile.mkstemp(
            prefix=f".{destination.name}.",
            suffix=".tmp",
            dir=str(destination.parent),
        )
        os.close(fd)
        temp = Path(temp_name)
        shutil.copy2(source, temp)
        _chmod_executable(temp)
        os.replace(temp, destination)
        temp = None
    except OSError as exc:
        raise ToolProvisionError(
            f"Could not install {destination.name}: {exc}"
        ) from exc
    finally:
        if temp is not None:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                # Malformed or unavailable input; ignore this recoverable error and continue.
                pass


def _run_tool_command(
    command: Sequence[str],
    *,
    env: Dict[str, str],
    label: str,
    cwd: Optional[Path] = None,
    timeout: int = 1800,
) -> None:
    completed = subprocess.run(
        list(command),
        env=env,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "no output").strip()
        detail = detail.splitlines()[-1][:260] if detail else "unknown error"
        raise ToolProvisionError(f"{label} failed: {detail}")


def _uv_environment(root: Path) -> Dict[str, str]:
    env = os.environ.copy()
    env["UV_CACHE_DIR"] = str(root / "uv-cache")
    env["UV_PYTHON_INSTALL_DIR"] = str(root / "python")
    env["UV_NO_PROGRESS"] = "1"
    return env


def _ensure_uv(root: Path, target: str, progress: Optional[ProgressCallback]) -> Path:
    existing = _installed_path("uv", root, target)
    if existing is not None:
        return existing
    asset = UV_ASSETS.get(target)
    if asset is None:
        raise ToolProvisionError(f"uv is not available for target {target}")
    bin_dir = root / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    final = bin_dir / _exe_name("uv", target)
    with tempfile.TemporaryDirectory(prefix="onyx-uv-") as temp_dir:
        stage = Path(temp_dir)
        archive = stage / "uv.archive"
        _download_asset(asset, archive, f"uv {UV_VERSION}", progress)
        extract_dir = stage / "extract"
        _extract_archive(archive, extract_dir, asset.archive)
        found = _find_file(
            extract_dir,
            (_exe_name("uv", target), "uv"),
            max_depth=4,
        )
        if found is None:
            raise ToolProvisionError("Downloaded uv archive did not contain uv")
        _replace_with_copy(found, final)
        _write_stamp(root, "uv")
    return final


def _ensure_managed_python(
    root: Path, target: str, progress: Optional[ProgressCallback]
) -> Path:
    uv = _ensure_uv(root, target, progress)
    python = _find_managed_python(root, target)
    if python is not None and _stamp_matches(root, "python"):
        return python
    if progress:
        progress(f"Preparing Python {PYTHON_VERSION} runtime...")
    env = _uv_environment(root)
    _run_tool_command(
        [str(uv), "python", "install", PYTHON_VERSION],
        env=env,
        label="Python runtime download",
        timeout=1800,
    )
    python = _find_managed_python(root, target)
    if python is None:
        raise ToolProvisionError("uv did not install a managed Python runtime")
    _write_stamp(root, "python")
    return python


def _install_python_tool(
    name: str,
    root: Path,
    target: str,
    progress: Optional[ProgressCallback],
) -> Path:
    existing = _installed_path(name, root, target)
    if existing is not None:
        return existing
    version = PYTHON_TOOLS[name]
    uv = _ensure_uv(root, target, progress)
    _ensure_managed_python(root, target, progress)
    tool_root = root / "python-tools" / name / version
    venv_dir = tool_root / "venv"
    if tool_root.exists():
        shutil.rmtree(tool_root, ignore_errors=True)
    tool_root.mkdir(parents=True, exist_ok=True)
    env = _uv_environment(root)
    if progress:
        progress(f"Installing {name} {version} (isolated Python environment)...")
    _run_tool_command(
        [
            str(uv),
            "venv",
            "--python",
            PYTHON_VERSION,
            "--python-preference",
            "only-managed",
            str(venv_dir),
        ],
        env=env,
        label=f"{name} virtual environment creation",
    )
    if _is_windows(target):
        venv_python = venv_dir / "Scripts" / "python.exe"
    else:
        venv_python = venv_dir / "bin" / "python"
    _run_tool_command(
        [
            str(uv),
            "pip",
            "install",
            "--python",
            str(venv_python),
            f"{name}=={version}",
        ],
        env=env,
        label=f"{name} installation",
        timeout=1800,
    )
    if _is_windows(target):
        executable = venv_dir / "Scripts" / f"{name}.exe"
        if not executable.is_file():
            wrapper = _write_python_cmd_wrapper(
                name, root, target, venv_dir
            )
            executable = (
                wrapper
                if wrapper is not None
                else root / "bin" / f"{name}.cmd"
            )
    else:
        executable = _python_tool_executable(name, root, target)
    if not executable.is_file():
        executable = _find_file(
            venv_dir,
            (_exe_name(name, target), name, f"{name}.cmd"),
            max_depth=4,
        )
    if executable is None or not executable.is_file():
        raise ToolProvisionError(f"Installed {name} executable was not found")
    _run_tool_command(
        [str(executable), "--version"],
        env=os.environ.copy(),
        label=f"{name} verification",
        timeout=120,
    )
    return executable


def _install_binary(
    name: str,
    asset: Asset,
    root: Path,
    target: str,
    progress: Optional[ProgressCallback],
) -> Path:
    existing = _installed_path(name, root, target)
    if existing is not None:
        return existing
    bin_dir = root / "bin"
    final = bin_dir / _exe_name(name, target)
    bin_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f"onyx-{name}-") as temp_dir:
        stage = Path(temp_dir)
        filename = Path(asset.url.split("?", 1)[0]).name or f"{name}.archive"
        archive = stage / filename
        _download_asset(
            asset,
            archive,
            f"{name} {TOOL_VERSIONS.get(name, '')}".strip(),
            progress,
        )
        if asset.archive == "raw":
            _replace_with_copy(archive, final)
            _write_stamp(root, name)
            return final
        extract_dir = stage / "extract"
        _extract_archive(archive, extract_dir, asset.archive)
        found = _find_file(
            extract_dir,
            (_exe_name(name, target), name),
            max_depth=4,
        )
        if found is None:
            raise ToolProvisionError(
                f"Downloaded {name} archive did not contain {name}"
            )
        _replace_with_copy(found, final)
        _write_stamp(root, name)
    return final


def _download_asset_bytes(
    asset: Asset,
    label: str,
    progress: Optional[ProgressCallback] = None,
) -> bytes:
    chunks: List[bytes] = []
    try:
        _validate_download_url(asset.url)
        request = urllib.request.Request(
            asset.url,
            headers={"User-Agent": f"onyx-cli/{__version__}"},
        )
        with _open_url(request, 60) as response:
            total_header = response.headers.get("Content-Length")
            total = (
                int(total_header)
                if total_header and total_header.isdigit()
                else 0
            )
            downloaded = 0
            next_report = 10
            if progress:
                progress(f"Downloading {label}...")
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                chunks.append(chunk)
                downloaded += len(chunk)
                if progress and total:
                    percent = int(downloaded * 100 / total)
                    if percent >= next_report:
                        progress(
                            f"Downloading {label}: {min(percent, 100)}%"
                        )
                        next_report = ((percent // 10) + 1) * 10
    except _DOWNLOAD_ERRORS as exc:
        detail = getattr(exc, "reason", None) or type(exc).__name__
        raise ToolProvisionError(
            f"Could not download {label}: {detail}"
        ) from exc
    payload = b"".join(chunks)
    if hashlib.sha256(payload).hexdigest().lower() != asset.sha256.lower():
        raise ToolProvisionError(f"Checksum verification failed for {label}")
    return payload


def _install_nuclei_templates(
    root: Path, target: str, progress: Optional[ProgressCallback]
) -> Path:
    existing = _installed_path("nuclei-templates", root, target)
    if existing is not None:
        return existing
    final_dir = root / "nuclei-templates" / NUCLEI_TEMPLATES_VERSION
    final_dir.parent.mkdir(parents=True, exist_ok=True)
    # Keep the archive in memory instead of on disk. Windows Defender flags
    # the full Nuclei template archive as a false positive when it is written
    # to disk, even though the individual templates work normally.
    payload = _download_asset_bytes(
        NUCLEI_TEMPLATES_ASSET,
        f"nuclei-templates {NUCLEI_TEMPLATES_VERSION}",
        progress,
    )
    with tempfile.TemporaryDirectory(prefix="onyx-templates-") as temp_dir:
        stage = Path(temp_dir)
        extract_dir = stage / "extract"
        _extract_tar_fileobj(io.BytesIO(payload), extract_dir)
        candidate = extract_dir
        children = [item for item in extract_dir.iterdir() if item.is_dir()]
        if len(children) == 1 and not any(
            item.is_file() for item in extract_dir.iterdir()
        ):
            candidate = children[0]
        if not (candidate / "http").is_dir():
            raise ToolProvisionError(
                "Downloaded nuclei templates did not contain the http directory"
            )
        if final_dir.exists():
            shutil.rmtree(final_dir, ignore_errors=True)
        shutil.move(str(candidate), str(final_dir))
    return final_dir


def _install_archive_tool(
    tool: str,
    asset: Asset,
    root: Path,
    target: str,
    progress: Optional[ProgressCallback],
) -> Path:
    final_dir = root / tool / TOOL_VERSIONS[tool]
    if tool == "codeql":
        path = _installed_path("codeql", root, target)
        if path is not None:
            return path
    elif tool == "zap":
        path = _installed_path("zap", root, target)
        if path is not None:
            return path
    elif tool == "java":
        path = _installed_path("java", root, target)
        if path is not None:
            return path
    if final_dir.exists():
        shutil.rmtree(final_dir, ignore_errors=True)
    final_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f"onyx-{tool}-") as temp_dir:
        stage = Path(temp_dir)
        archive = stage / "archive"
        _download_asset(
            asset,
            archive,
            f"{tool} {TOOL_VERSIONS[tool]}",
            progress,
        )
        extract_dir = stage / "extract"
        _extract_archive(archive, extract_dir, asset.archive)
        # Prefer the archive's single top-level directory as the install root.
        source = extract_dir
        entries = list(extract_dir.iterdir())
        if len(entries) == 1 and entries[0].is_dir():
            source = entries[0]
        if final_dir.exists():
            shutil.rmtree(final_dir, ignore_errors=True)
        shutil.move(str(source), str(final_dir))
    if tool == "codeql":
        exe = _find_file(
            final_dir,
            (_exe_name("codeql", target),),
            max_depth=5,
        )
        if exe is None:
            raise ToolProvisionError("CodeQL archive did not contain codeql")
        _chmod_executable(exe)
        return exe
    if tool == "java":
        java = _find_file(
            final_dir,
            (_exe_name("java", target),),
            max_depth=5,
        )
        if java is None:
            raise ToolProvisionError("Java archive did not contain java")
        _chmod_executable(java)
        return java
    zap = _find_zap_script(root, target)
    if zap is None:
        raise ToolProvisionError("ZAP archive did not contain zap.sh/zap.bat")
    _chmod_executable(zap)
    if os.name != "nt":
        for script in final_dir.rglob("*.sh"):
            _chmod_executable(script)
    return zap


def _install_lynis(
    root: Path, target: str, progress: Optional[ProgressCallback]
) -> Path:
    if _is_windows(target):
        raise ToolProvisionError(
            "Lynis host audit requires Linux or macOS; Windows is not supported"
        )
    existing = _installed_path("lynis", root, target)
    if existing is not None:
        return existing
    final_dir = root / "lynis" / LYNIS_VERSION
    if final_dir.exists():
        shutil.rmtree(final_dir, ignore_errors=True)
    final_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="onyx-lynis-") as temp_dir:
        stage = Path(temp_dir)
        archive = stage / "lynis.tar.gz"
        _download_asset(
            LYNIS_ASSET,
            archive,
            f"lynis {LYNIS_VERSION}",
            progress,
        )
        extract_dir = stage / "extract"
        _extract_archive(archive, extract_dir, "tar.gz")
        source = extract_dir
        entries = list(extract_dir.iterdir())
        if len(entries) == 1 and entries[0].is_dir():
            source = entries[0]
        if not (source / "lynis").is_file():
            raise ToolProvisionError("Lynis archive did not contain lynis")
        shutil.move(str(source), str(final_dir))
    exe = final_dir / "lynis"
    _chmod_executable(exe)
    return exe


def ensure_tool(
    tool: str,
    *,
    progress: Optional[ProgressCallback] = None,
) -> Path:
    """Ensure a pinned provisionable tool is installed and return its path."""
    tool = tool.strip().lower()
    target = current_target()
    root = target_root(target)
    if tool not in PROVISIONABLE_TOOLS:
        raise ToolProvisionError(f"Unknown provisionable tool: {tool}")
    if not _is_supported(tool, target):
        if tool == "lynis" and _is_windows(target):
            raise ToolProvisionError(
                "Lynis host audit requires Linux or macOS; Windows is not supported"
            )
        raise ToolProvisionError(f"{tool} is not available for platform {target}")
    if tool in PYTHON_TOOLS:
        return _install_python_tool(tool, root, target, progress)
    if tool in BINARY_ASSETS:
        if tool == "nuclei":
            _install_nuclei_templates(root, target, progress)
        asset = BINARY_ASSETS[tool].get(target)
        if asset is None:
            raise ToolProvisionError(
                f"{tool} is not available for platform {target}"
            )
        return _install_binary(tool, asset, root, target, progress)
    if tool == "codeql":
        _ensure_managed_python(root, target, progress)
        asset = CODEQL_ASSETS.get(target)
        if asset is None:
            raise ToolProvisionError(
                f"CodeQL is not available for platform {target}"
            )
        return _install_archive_tool("codeql", asset, root, target, progress)
    if tool == "zap":
        java_asset = JAVA_ASSETS.get(target)
        if java_asset is None:
            raise ToolProvisionError(
                f"Java is not available for platform {target}"
            )
        _install_archive_tool("java", java_asset, root, target, progress)
        zap_asset = ZAP_ASSETS.get(target)
        if zap_asset is None:
            raise ToolProvisionError(
                f"ZAP is not available for platform {target}"
            )
        script = _install_archive_tool("zap", zap_asset, root, target, progress)
        if _is_windows(target):
            wrapper = _ensure_zap_wrapper(root, target)
            if wrapper is not None:
                return wrapper
        return script
    if tool == "lynis":
        return _install_lynis(root, target, progress)
    raise ToolProvisionError(f"Unknown provisionable tool: {tool}")


def ensure_tools(
    tools: Sequence[str],
    *,
    strict: bool = True,
    progress: Optional[ProgressCallback] = None,
    continue_on_error: bool = False,
) -> Dict[str, Optional[str]]:
    """Install requested tools, returning tool path or error reason."""
    results: Dict[str, Optional[str]] = {}
    for tool in dict.fromkeys(str(item).strip().lower() for item in tools):
        if not tool:
            continue
        if not _is_supported(tool, current_target()):
            reason = (
                "Lynis host audit requires Linux or macOS; Windows is not supported"
                if tool == "lynis" and _is_windows()
                else f"{tool} is not available for platform {current_target()}"
            )
            results[tool] = None
            if strict and not continue_on_error:
                raise ToolProvisionError(reason)
            if progress:
                progress(f"WARNING: {reason}")
            continue
        try:
            path = ensure_tool(tool, progress=progress)
            results[tool] = str(path)
        except ToolProvisionError as exc:
            results[tool] = None
            if strict and not continue_on_error:
                raise
            if progress:
                progress(f"WARNING: {exc}")
        except Exception as exc:  # pragma: no cover - defensive boundary
            results[tool] = None
            detail = getattr(exc, "strerror", None) or type(exc).__name__
            message = f"could not provision {tool}: {detail}"
            if strict and not continue_on_error:
                raise ToolProvisionError(message) from exc
            if progress:
                progress(f"WARNING: {message}")
    configure_environment()
    return results


def _existing_tool_path(tool: str) -> Optional[str]:
    from onyx_cli.tool_paths import resolve_tool

    if tool == "zap":
        for name in ("zap.sh", "zap", "zap.bat", "zap.exe"):
            found = resolve_tool(name)
            if found:
                return found
        return None
    if tool == "lynis":
        return resolve_tool("lynis")
    return resolve_tool(tool)


def _path_is_managed(path: Optional[str], root: Path) -> bool:
    if not path:
        return False
    try:
        Path(path).resolve().relative_to(root.resolve())
        return True
    except (OSError, ValueError):
        return False


def is_managed_cache_path(path: Optional[str]) -> bool:
    """Return whether *path* is inside the current ONYX managed cache root."""
    if not path:
        return False
    try:
        target = current_target()
        return _path_is_managed(path, target_root(target))
    except OSError:
        return False


def managed_dependency_warnings(
    tool: str, path: Optional[str]
) -> List[str]:
    """Return missing managed runtime dependencies for a resolved tool path.

    External tools resolved outside the ONYX cache manage their own runtime
    dependencies, so this only reports cached installs that are incomplete.
    """
    normalized = str(tool).strip().lower()
    if not path or normalized not in TOOL_DEPENDENCIES:
        return []
    target = current_target()
    root = target_root(target)
    if not _path_is_managed(path, root):
        return []
    if normalized == "nuclei" and os.environ.get("NUCLEI_TEMPLATES_DIR"):
        return []
    missing: List[str] = []
    for dependency in _dependency_status(normalized, root, target):
        if dependency["status"] != "installed":
            missing.append(str(dependency["tool"]))
    return missing


def _dependency_status(
    tool: str, root: Path, target: str
) -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    if tool == "nuclei":
        templates = _installed_path("nuclei-templates", root, target)
        rows.append(
            {
                "tool": "nuclei-templates",
                "version": NUCLEI_TEMPLATES_VERSION,
                "status": "installed" if templates else "missing",
                "path": str(templates) if templates else None,
            }
        )
    elif tool == "zap":
        java = _find_java_executable(root, target)
        rows.append(
            {
                "tool": "java",
                "version": JAVA_VERSION,
                "status": "installed" if java else "missing",
                "path": str(java) if java else None,
            }
        )
    return rows


def ensure_tools_for_scanners(
    scanners: Iterable[str],
    *,
    auto_install: bool = True,
    progress: Optional[ProgressCallback] = None,
    errors: Optional[Dict[str, str]] = None,
) -> Dict[str, Optional[str]]:
    """Provision missing tools needed by the selected local scan scanners."""
    if not auto_install or install_disabled():
        return {}
    report = progress or _default_progress
    target = current_target()
    root = target_root(target)
    tools: List[str] = []
    for scanner in scanners:
        key = str(scanner).strip().lower()
        tool = SCANNER_TO_TOOL.get(key)
        if tool is None:
            continue
        if tool not in tools:
            tools.append(tool)
    if not tools:
        configure_environment()
        return {}

    existing_paths: Dict[str, Optional[str]] = {}
    missing: List[str] = []
    for tool in tools:
        existing = _existing_tool_path(tool)
        existing_paths[tool] = existing
        if tool == "nuclei":
            templates_ready = bool(
                os.environ.get("NUCLEI_TEMPLATES_DIR")
            ) or _installed_path("nuclei-templates", root, target) is not None
            if existing is None or not templates_ready:
                missing.append(tool)
        elif tool == "zap":
            java_ready = (
                not _path_is_managed(existing, root)
                or _find_java_executable(root, target) is not None
            )
            if existing is None or not java_ready:
                missing.append(tool)
        elif existing is None:
            missing.append(tool)
    if not missing:
        configure_environment()
        return {}

    results: Dict[str, Optional[str]] = {}
    for tool in missing:
        if tool == "nuclei" and existing_paths.get("nuclei") is not None:
            # The Nuclei executable exists (often on PATH), but the bounded
            # defaults require the pinned managed template set.
            try:
                templates = _install_nuclei_templates(root, target, report)
                results["nuclei-templates"] = str(templates)
            except ToolProvisionError as exc:
                message = str(exc) or "could not install nuclei-templates"
                results["nuclei-templates"] = None
                if errors is not None:
                    errors["nuclei-templates"] = message
                report(
                    f"WARNING: {message}; continuing without nuclei-templates"
                )
            except Exception as exc:  # pragma: no cover - defensive boundary
                detail = getattr(exc, "strerror", None) or type(exc).__name__
                results["nuclei-templates"] = None
                if errors is not None:
                    errors["nuclei-templates"] = detail
                report(
                    "WARNING: could not provision nuclei-templates: "
                    f"{detail}"
                )
            continue
        try:
            path = ensure_tool(tool, progress=report)
            results[tool] = str(path)
        except ToolProvisionError as exc:
            message = str(exc) or f"could not provision {tool}"
            results[tool] = None
            if errors is not None:
                errors[tool] = message
            report(f"WARNING: {message}; continuing without {tool}")
        except Exception as exc:  # pragma: no cover - defensive boundary
            detail = getattr(exc, "strerror", None) or type(exc).__name__
            results[tool] = None
            if errors is not None:
                errors[tool] = detail
            report(f"WARNING: could not provision {tool}: {detail}")
    configure_environment()
    return results


def tool_status() -> List[Dict[str, object]]:
    target = current_target()
    root = target_root(target)
    rows: List[Dict[str, object]] = []
    for tool in PROVISIONABLE_TOOLS:
        supported = _is_supported(tool, target)
        path = _installed_path(tool, root, target) if supported else None
        dependencies = _dependency_status(tool, root, target)
        if not supported:
            status = "unsupported"
        elif path is None:
            status = "missing"
        elif any(dep["status"] != "installed" for dep in dependencies):
            status = "incomplete"
        else:
            status = "installed"
        rows.append(
            {
                "tool": tool,
                "version": TOOL_VERSIONS[tool],
                "status": status,
                "path": str(path) if path else None,
                "target": target,
                "cache": str(root),
                "dependencies": dependencies,
            }
        )
    return rows
