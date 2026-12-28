"""Static npm package contracts for the cross-platform launcher."""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
PACKAGING_DIR = BACKEND_ROOT / "packaging"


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


def test_npm_launcher_publishes_readme_and_registry_metadata():
    package_dir = REPO_ROOT / "npm" / "onyx-cli"
    package = json.loads((package_dir / "package.json").read_text(encoding="utf-8"))
    readme_path = package_dir / "README.md"
    assert readme_path.is_file()
    readme = readme_path.read_text(encoding="utf-8")
    assert "onyx-security-cli" in readme
    assert "onyx scan" in readme
    assert "README.md" in package["files"]
    assert package["description"]
    assert package["license"] == "MIT"
    assert isinstance(package["keywords"], list) and package["keywords"]
    assert all(isinstance(keyword, str) and keyword for keyword in package["keywords"])
    assert package["repository"] == {
        "type": "git",
        "url": "git+https://github.com/Sagar4173/ONYX.git",
        "directory": "npm/onyx-cli",
    }
    assert package["homepage"] == "https://github.com/Sagar4173/ONYX#readme"
    assert package["bugs"] == {"url": "https://github.com/Sagar4173/ONYX/issues"}


def test_platform_npm_package_includes_readme_and_registry_metadata():
    spec = importlib.util.spec_from_file_location(
        "_onyx_test_pack_npm", PACKAGING_DIR / "pack-npm.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)

    version = _version()
    manifest = module.platform_package_json(
        "onyx-cli-linux-x64", version, "linux", "x64"
    )
    assert manifest["name"] == "onyx-cli-linux-x64"
    assert manifest["version"] == version
    assert manifest["os"] == ["linux"]
    assert manifest["cpu"] == ["x64"]
    assert "README.md" in manifest["files"]
    assert manifest["license"] == "MIT"
    assert manifest["keywords"]
    assert manifest["repository"]["url"] == "git+https://github.com/Sagar4173/ONYX.git"
    assert manifest["homepage"] == "https://github.com/Sagar4173/ONYX#readme"
    assert manifest["bugs"]["url"] == "https://github.com/Sagar4173/ONYX/issues"

    readme = module.platform_readme("onyx-cli-linux-x64", "Linux", "x64")
    assert "onyx-cli-linux-x64" in readme
    assert "onyx-security-cli" in readme
    assert "MIT" in readme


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


def test_ci_smoke_tests_published_npm_package_before_promotion():
    import yaml

    workflow = yaml.safe_load(
        (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(
            encoding="utf-8"
        )
    )
    steps = workflow["jobs"]["promote-production"]["steps"]
    names = [step.get("name") for step in steps]
    publish_index = names.index("Publish npm packages")
    smoke_index = names.index("Smoke-test published npm package")
    promote_index = names.index("Fast-forward the production branch")
    assert publish_index < smoke_index < promote_index
    script = steps[smoke_index]["run"]
    assert "onyx-security-cli@${version}" in script
    assert "hooks run pre-commit" in script
    assert "synthetic secret" in script


def test_ci_builds_release_archives_and_syncs_github_releases():
    import yaml

    workflow = yaml.safe_load(
        (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(
            encoding="utf-8"
        )
    )
    jobs = workflow["jobs"]
    cli_steps = jobs["cli-packages"]["steps"]
    build = next(
        step
        for step in cli_steps
        if step.get("name") == "Build, smoke-test, and pack native CLI"
    )
    assert "archive-bundle.py" in build["run"]
    uploads = [
        step
        for step in cli_steps
        if str(step.get("uses", "")).startswith("actions/upload-artifact@")
    ]
    assert any(
        step["with"]["name"]
        == "cli-archive-${{ matrix.platform }}-${{ matrix.arch }}"
        and "cli-archives" in step["with"]["path"]
        for step in uploads
    )

    promote_steps = jobs["promote-production"]["steps"]
    downloads = [
        step
        for step in promote_steps
        if str(step.get("uses", "")).startswith("actions/download-artifact@")
    ]
    assert any(
        step["with"].get("pattern") == "cli-archive-*"
        and "cli-archives" in step["with"].get("path", "")
        for step in downloads
    )
    sync_index = next(
        index
        for index, step in enumerate(promote_steps)
        if step.get("name") == "Synchronize GitHub CLI releases"
    )
    promote_index = next(
        index
        for index, step in enumerate(promote_steps)
        if step.get("name") == "Fast-forward the production branch"
    )
    assert sync_index > promote_index
    sync = promote_steps[sync_index]
    assert "sync-cli-releases.py" in sync["run"]
    assert "GH_TOKEN" in sync["env"]
    assert "GITHUB_REPOSITORY" in sync["env"]
