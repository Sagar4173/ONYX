"""Static npm package contracts for the cross-platform launcher."""
from __future__ import annotations

import json
import re
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent


def _version():
    text = (BACKEND_ROOT / "onyx_cli" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'^__version__\s*=\s*"([^"]+)"', text, re.MULTILINE).group(1)


def test_npm_launcher_targets_match_the_cli_version():
    package = json.loads(
        (REPO_ROOT / "npm" / "onyx-cli" / "package.json").read_text(encoding="utf-8")
    )
    version = _version()

    assert package["name"] == "onyx-platform-cli"
    assert package["version"] == version
    assert package["bin"] == {"onyx": "bin/onyx.js"}
    assert package["optionalDependencies"] == {
        "onyx-cli-darwin-arm64": version,
        "onyx-cli-darwin-x64": version,
        "onyx-cli-linux-x64": version,
        "onyx-cli-windows-x64": version,
    }


def test_npm_launcher_package_has_no_install_lifecycle_script():
    package = json.loads(
        (REPO_ROOT / "npm" / "onyx-cli" / "package.json").read_text(encoding="utf-8")
    )

    assert "scripts" not in package
    assert (REPO_ROOT / "npm" / "onyx-cli" / "bin" / "onyx.js").is_file()
    assert (REPO_ROOT / "npm" / "onyx-cli" / "LICENSE").is_file()
