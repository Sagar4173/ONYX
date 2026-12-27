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

    assert package["name"] == "onyx-security-cli"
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


def test_ci_runs_cli_packaging_for_relevant_pull_requests():
    import yaml

    workflow = yaml.safe_load(
        (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(
            encoding="utf-8"
        )
    )
    jobs = workflow["jobs"]
    changes = jobs["cli-changes"]
    assert changes["outputs"]["cli"]
    detect = next(
        step for step in changes["steps"] if step.get("id") == "detect"
    )
    for pattern in (
        "backend/onyx_cli/",
        "backend/cli/",
        "backend/packaging/",
        "npm/onyx-cli/",
        "backend/tests/test_cli",
        "backend/tests/test_gate_cli",
        "backend/tests/test_npm_packages",
    ):
        assert pattern in detect["run"]
    assert "pyproject" in detect["run"]

    cli_packages = jobs["cli-packages"]
    assert cli_packages["needs"] == "cli-changes"
    assert "push" in cli_packages["if"]
    assert "pull_request" in cli_packages["if"]
    assert "needs.cli-changes.outputs.cli" in cli_packages["if"]
    assert "github.ref == 'refs/heads/master'" in cli_packages["if"]
