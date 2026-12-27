"""Tests for managed CLI scanner tool provisioning."""
from __future__ import annotations

import io
import json
import os
import stat
import tarfile
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from onyx_cli import cli as cli_module
from onyx_cli import scan as local_scan
from onyx_cli import scanners as scanners_command
from onyx_cli import tool_manager
from onyx_cli.gate_scanner import GateScanOutcome


class _FakeResponse(io.BytesIO):
    def __init__(self, payload: bytes):
        super().__init__(payload)
        self.headers = {"Content-Length": str(len(payload))}

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False


def _configure_cache(monkeypatch, tmp_path: Path) -> Path:
    cache = tmp_path / "cache"
    monkeypatch.setenv(tool_manager.CACHE_ENV, str(cache))
    monkeypatch.setenv(tool_manager.DISABLE_ENV, "0")
    return cache


def _write_tar(path: Path, members: dict[str, bytes]) -> None:
    with tarfile.open(path, "w:gz") as handle:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            handle.addfile(info, io.BytesIO(data))


def _write_zip(path: Path, members: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, "w") as handle:
        for name, data in members.items():
            handle.writestr(name, data)


def test_download_verifies_checksum_and_rejects_mismatch(monkeypatch, tmp_path):
    payload = b"pinned-scanner-binary"
    digest = tool_manager.hashlib.sha256(payload).hexdigest()
    asset = tool_manager.Asset(
        "https://example.test/tool.bin", digest, "raw"
    )
    monkeypatch.setattr(
        tool_manager,
        "_open_url",
        lambda request, timeout=60: _FakeResponse(payload),
    )
    destination = tmp_path / "tool.bin"
    tool_manager._download_asset(asset, destination, "tool")
    assert destination.read_bytes() == payload

    bad = tool_manager.Asset(
        "https://example.test/tool.bin", "0" * 64, "raw"
    )
    with pytest.raises(tool_manager.ToolProvisionError, match="Checksum"):
        tool_manager._download_asset(bad, destination, "tool")
    assert destination.read_bytes() == payload
    leftovers = [
        item.name
        for item in tmp_path.iterdir()
        if item.name.endswith((".part", ".tmp"))
    ]
    assert leftovers == []


def test_download_rejects_non_http_schemes_before_urlopen(monkeypatch, tmp_path):
    def fail(*_args, **_kwargs):
        raise AssertionError("urlopen must not be called for unsafe schemes")

    monkeypatch.setattr(tool_manager, "_open_url", fail)
    for url in ("file:///etc/passwd", "ftp://example.test/tool.bin"):
        asset = tool_manager.Asset(url, "f" * 64, "raw")
        with pytest.raises(tool_manager.ToolProvisionError, match="Could not download"):
            tool_manager._download_asset(asset, tmp_path / "tool", "tool")
    assert list(tmp_path.iterdir()) == []


def test_download_wraps_network_errors(monkeypatch, tmp_path):
    def fail(*_args, **_kwargs):
        raise tool_manager.urllib.error.URLError("offline")

    monkeypatch.setattr(tool_manager, "_open_url", fail)
    asset = tool_manager.Asset("https://example.test/x", "f" * 64, "raw")
    with pytest.raises(tool_manager.ToolProvisionError, match="Could not download"):
        tool_manager._download_asset(asset, tmp_path / "x", "x")
    assert list(tmp_path.iterdir()) == []


def test_download_wraps_http_and_value_errors(monkeypatch, tmp_path):
    asset = tool_manager.Asset("https://example.test/x", "f" * 64, "raw")

    def broken_http(*_args, **_kwargs):
        raise tool_manager.http.client.IncompleteRead(b"partial")

    monkeypatch.setattr(tool_manager, "_open_url", broken_http)
    with pytest.raises(tool_manager.ToolProvisionError, match="Could not download"):
        tool_manager._download_asset(asset, tmp_path / "x", "x")
    assert list(tmp_path.iterdir()) == []

    def broken_value(*_args, **_kwargs):
        raise ValueError("bad url")

    monkeypatch.setattr(tool_manager, "_open_url", broken_value)
    with pytest.raises(tool_manager.ToolProvisionError, match="Could not download"):
        tool_manager._download_asset(asset, tmp_path / "x", "x")
    assert list(tmp_path.iterdir()) == []


def test_extract_tar_rejects_path_traversal(tmp_path):
    archive = tmp_path / "bad.tar.gz"
    _write_tar(archive, {"../escaped": b"no"})
    with pytest.raises(tool_manager.ToolProvisionError, match="unsafe"):
        tool_manager._extract_tar(archive, tmp_path / "out")


def test_extract_zip_rejects_path_traversal(tmp_path):
    archive = tmp_path / "bad.zip"
    _write_zip(archive, {"../escaped": b"no"})
    with pytest.raises(tool_manager.ToolProvisionError, match="unsafe"):
        tool_manager._extract_zip(archive, tmp_path / "out")


def test_extract_tar_rejects_symlink_escape(tmp_path):
    archive = tmp_path / "link.tar.gz"
    with tarfile.open(archive, "w:gz") as handle:
        info = tarfile.TarInfo("link")
        info.type = tarfile.SYMTYPE
        info.linkname = "../outside"
        handle.addfile(info)
    with pytest.raises(tool_manager.ToolProvisionError, match="unsafe"):
        tool_manager._extract_tar(archive, tmp_path / "out")


def test_extract_tar_allows_internal_relative_symlinks(tmp_path):
    archive = tmp_path / "internal-link.tar.gz"
    with tarfile.open(archive, "w:gz") as handle:
        target = tarfile.TarInfo("top/jre/legal/java.base/LICENSE")
        payload = b"license"
        target.size = len(payload)
        handle.addfile(target, io.BytesIO(payload))
        link = tarfile.TarInfo("top/jre/legal/java.xml/LICENSE")
        link.type = tarfile.SYMTYPE
        link.linkname = "../java.base/LICENSE"
        handle.addfile(link)
    destination = tmp_path / "out"
    tool_manager._extract_tar(archive, destination)
    extracted = destination / "top/jre/legal/java.xml/LICENSE"
    assert extracted.exists()
    if os.name != "nt":
        assert extracted.is_symlink()
    assert extracted.read_bytes() == b"license"


def test_managed_binary_install_from_archive(monkeypatch, tmp_path):
    _configure_cache(monkeypatch, tmp_path)
    target = tool_manager.current_target()
    root = tool_manager.target_root(target)
    exe = "gitleaks.exe" if target.startswith("win32") else "gitleaks"
    payload = b"binary"

    def fake_download(asset, destination, label, progress=None):
        if asset.archive == "zip":
            _write_zip(destination, {exe: payload})
        else:
            _write_tar(destination, {exe: payload})

    monkeypatch.setattr(tool_manager, "_download_asset", fake_download)
    asset = tool_manager.Asset("https://example.test/a", "0" * 64, "zip")
    installed = tool_manager._install_binary(
        "gitleaks", asset, root, target, None
    )
    assert installed == root / "bin" / exe
    assert installed.read_bytes() == payload
    assert tool_manager.managed_tool_path("gitleaks") == str(installed)


def test_install_is_idempotent_without_download(monkeypatch, tmp_path):
    _configure_cache(monkeypatch, tmp_path)
    target = tool_manager.current_target()
    root = tool_manager.target_root(target)
    bin_dir = root / "bin"
    bin_dir.mkdir(parents=True)
    final = bin_dir / tool_manager._exe_name("sops", target)
    final.write_bytes(b"sops")
    tool_manager._write_stamp(root, "sops")

    def fail(*_args, **_kwargs):
        raise AssertionError("download should not run for installed tool")

    monkeypatch.setattr(tool_manager, "_download_asset", fail)
    assert tool_manager.ensure_tool("sops") == final


def test_lynis_archive_install_on_simulated_unix(monkeypatch, tmp_path):
    cache = _configure_cache(monkeypatch, tmp_path)
    monkeypatch.setattr(tool_manager, "current_target", lambda: "linux-x64")
    root = cache / "linux-x64"

    def fake_download(asset, destination, label, progress=None):
        _write_tar(
            destination,
            {"lynis-3.1.7/lynis": b"#!/bin/sh\necho lynis\n"},
        )

    monkeypatch.setattr(tool_manager, "_download_asset", fake_download)
    path = tool_manager.ensure_tool("lynis")
    assert path == root / "lynis" / "3.1.7" / "lynis"
    assert path.is_file()
    assert tool_manager.managed_tool_path("lynis") == str(path)


def test_configure_environment_exposes_managed_runtimes(monkeypatch, tmp_path):
    _configure_cache(monkeypatch, tmp_path)
    target = tool_manager.current_target()
    root = tool_manager.target_root(target)
    java_name = "java.exe" if target.startswith("win32") else "java"
    java_dir = root / "java" / tool_manager.JAVA_VERSION
    (java_dir / "bin").mkdir(parents=True)
    java_exe = java_dir / "bin" / java_name
    java_exe.write_bytes(b"")
    (root / "bin").mkdir(parents=True)
    python_name = "python.exe" if target.startswith("win32") else "python"
    python_dir = (
        root
        / "python"
        / f"cpython-{tool_manager.PYTHON_VERSION}.5-{target}-none"
    )
    python_dir.mkdir(parents=True)
    python_exe = python_dir / python_name
    python_exe.write_bytes(b"")
    tool_manager._write_stamp(root, "python")
    templates = (
        root
        / "nuclei-templates"
        / tool_manager.NUCLEI_TEMPLATES_VERSION
    )
    (templates / "http").mkdir(parents=True)
    monkeypatch.setenv("PATH", "/usr/bin")
    monkeypatch.setenv("JAVA_HOME", "/old/java")
    monkeypatch.delenv("NUCLEI_TEMPLATES_DIR", raising=False)
    tool_manager.configure_environment()
    assert os.environ["JAVA_HOME"] == str(java_dir)
    path_entries = os.environ["PATH"].split(os.pathsep)
    assert str(java_exe.parent) in path_entries
    assert str(python_exe.parent) in path_entries
    assert os.environ["NUCLEI_TEMPLATES_DIR"] == str(templates)

    monkeypatch.setenv("NUCLEI_TEMPLATES_DIR", "/custom/templates")
    tool_manager.configure_environment()
    assert os.environ["NUCLEI_TEMPLATES_DIR"] == "/custom/templates"


def test_find_zap_script_prefers_platform_launcher(monkeypatch, tmp_path):
    root = tmp_path / "root"
    zap_dir = root / "zap" / tool_manager.ZAP_VERSION
    zap_dir.mkdir(parents=True)
    (zap_dir / "zap.bat").write_text("@echo off\n", encoding="utf-8")
    (zap_dir / "zap.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    assert tool_manager._find_zap_script(root, "linux-x64") == zap_dir / "zap.sh"
    assert tool_manager._find_zap_script(root, "win32-x64") == zap_dir / "zap.bat"


def test_zap_windows_wrapper_changes_directory(monkeypatch, tmp_path):
    _configure_cache(monkeypatch, tmp_path)
    target = "win32-x64"
    root = tmp_path / "cache" / target
    zap_dir = root / "zap" / tool_manager.ZAP_VERSION
    zap_dir.mkdir(parents=True)
    (zap_dir / "zap.bat").write_text("@echo off\n", encoding="utf-8")
    wrapper = tool_manager._ensure_zap_wrapper(root, target)
    assert wrapper == root / "bin" / "zap.bat"
    content = wrapper.read_text(encoding="utf-8")
    assert "pushd" in content
    assert "call zap.bat %*" in content
    assert tool_manager._find_zap_script(root, target) == wrapper


def test_lynis_is_unsupported_on_windows(monkeypatch, tmp_path):
    _configure_cache(monkeypatch, tmp_path)
    monkeypatch.setattr(tool_manager, "current_target", lambda: "win32-x64")
    with pytest.raises(tool_manager.ToolProvisionError, match="Linux or macOS"):
        tool_manager.ensure_tool("lynis")
    row = next(
        item for item in tool_manager.tool_status() if item["tool"] == "lynis"
    )
    assert row["status"] == "unsupported"


@pytest.mark.skipif(os.name != "nt", reason="Windows wrapper behavior")
def test_python_cmd_wrapper_uses_venv_python(tmp_path):
    root = tmp_path / "root"
    venv = root / "python-tools" / "checkov" / "3.4.15" / "venv"
    scripts = venv / "Scripts"
    scripts.mkdir(parents=True)
    (scripts / "python.exe").write_bytes(b"")
    (scripts / "checkov").write_text("print('ok')\n", encoding="utf-8")
    wrapper = tool_manager._write_python_cmd_wrapper(
        "checkov", root, "win32-x64", venv
    )
    assert wrapper is not None
    content = wrapper.read_text(encoding="utf-8")
    assert str(scripts / "python.exe") in content
    assert str(scripts / "checkov") in content
    assert "%*" in content


def test_existing_tool_skips_provisioning(monkeypatch):
    calls = []
    monkeypatch.setattr(tool_manager, "install_disabled", lambda: False)
    monkeypatch.setattr(
        tool_manager,
        "_existing_tool_path",
        lambda tool: "/usr/bin/gitleaks" if tool == "gitleaks" else None,
    )
    monkeypatch.setattr(
        tool_manager,
        "ensure_tool",
        lambda tool, progress=None: calls.append(tool),
    )
    monkeypatch.setattr(tool_manager, "configure_environment", lambda: None)
    results = tool_manager.ensure_tools_for_scanners(["gitleaks"])
    assert results == {}
    assert calls == []


def test_missing_tool_is_provisioned(monkeypatch, tmp_path):
    _configure_cache(monkeypatch, tmp_path)
    calls = []
    monkeypatch.setattr(tool_manager, "_existing_tool_path", lambda tool: None)
    monkeypatch.setattr(tool_manager, "configure_environment", lambda: None)

    def fake_ensure(tool, progress=None):
        calls.append(tool)
        path = tmp_path / tool
        path.write_text("x", encoding="utf-8")
        return path

    monkeypatch.setattr(tool_manager, "ensure_tool", fake_ensure)
    results = tool_manager.ensure_tools_for_scanners(
        ["bandit", "checkov", "trivy", "semgrep"]
    )
    assert calls == ["checkov", "trivy", "semgrep"]
    assert results["checkov"] == str(tmp_path / "checkov")


def test_provisioning_is_disabled_when_requested(monkeypatch):
    monkeypatch.setenv(tool_manager.DISABLE_ENV, "1")
    called = []
    monkeypatch.setattr(
        tool_manager,
        "ensure_tool",
        lambda *args, **kwargs: called.append("called"),
    )
    assert tool_manager.ensure_tools_for_scanners(["gitleaks"]) == {}
    assert called == []


def test_failed_provisioning_warns_and_continues(monkeypatch):
    monkeypatch.setattr(tool_manager, "install_disabled", lambda: False)
    monkeypatch.setattr(tool_manager, "_existing_tool_path", lambda tool: None)
    messages = []

    def fail(tool, progress=None):
        raise tool_manager.ToolProvisionError(f"cannot fetch {tool}")

    monkeypatch.setattr(tool_manager, "ensure_tool", fail)
    monkeypatch.setattr(tool_manager, "configure_environment", lambda: None)
    results = tool_manager.ensure_tools_for_scanners(
        ["gitleaks", "trivy"], progress=messages.append
    )
    assert results == {"gitleaks": None, "trivy": None}
    assert any("cannot fetch gitleaks" in message for message in messages)
    assert any("continuing without" in message for message in messages)


def test_scanners_list_json_reports_platform_and_tools(
    monkeypatch, tmp_path, capsys
):
    _configure_cache(monkeypatch, tmp_path)
    monkeypatch.setattr(tool_manager, "current_target", lambda: "win32-x64")
    code = scanners_command.run_scanners_command(
        SimpleNamespace(scanners_command="list", json_output=True)
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["schema_version"] == 1
    rows = {row["tool"]: row for row in payload["tools"]}
    assert rows["lynis"]["status"] == "unsupported"
    assert rows["gitleaks"]["status"] == "missing"
    assert rows["gitleaks"]["version"] == "8.30.1"


def test_scanners_install_handles_aliases_and_builtins(
    monkeypatch, tmp_path, capsys
):
    _configure_cache(monkeypatch, tmp_path)
    installed = []
    monkeypatch.setattr(
        scanners_command,
        "ensure_tool",
        lambda tool, progress=None: installed.append(tool) or tmp_path / tool,
    )
    monkeypatch.setattr(scanners_command, "configure_environment", lambda: None)
    code = scanners_command.run_scanners_command(
        SimpleNamespace(
            scanners_command="install",
            names=["owasp-zap", "bandit"],
            all_tools=False,
            json_output=False,
        )
    )
    captured = capsys.readouterr()
    assert code == 0
    assert installed == ["zap"]
    assert "Built in" in captured.err
    assert "Installed zap 2.17.1" in captured.out


def test_scanners_install_unknown_returns_error(capsys):
    code = scanners_command.run_scanners_command(
        SimpleNamespace(
            scanners_command="install",
            names=["not-a-tool"],
            all_tools=False,
            json_output=False,
        )
    )
    assert code == 2
    assert "Unknown scanner/tool" in capsys.readouterr().err


def test_scanners_install_all_includes_every_provisionable_tool(
    monkeypatch, tmp_path, capsys
):
    _configure_cache(monkeypatch, tmp_path)
    monkeypatch.setattr(
        scanners_command,
        "tool_supported",
        lambda tool: tool != "lynis",
    )
    installed = []
    monkeypatch.setattr(
        scanners_command,
        "ensure_tool",
        lambda tool, progress=None: installed.append(tool) or tmp_path / tool,
    )
    monkeypatch.setattr(scanners_command, "configure_environment", lambda: None)
    code = scanners_command.run_scanners_command(
        SimpleNamespace(
            scanners_command="install",
            names=[],
            all_tools=True,
            json_output=True,
        )
    )
    captured = capsys.readouterr()
    assert code == 0
    expected = [
        tool for tool in tool_manager.PROVISIONABLE_TOOLS if tool != "lynis"
    ]
    assert installed == expected
    assert "lynis" in captured.err
    json.loads(captured.out)


def test_cli_scan_no_install_passes_auto_install_false(monkeypatch, tmp_path):
    captured = {}

    def fake_run_local_scan(**kwargs):
        captured.update(kwargs)
        return local_scan.LocalScanResult(
            status="passed", root=str(tmp_path), fail_on=["critical", "high"]
        )

    monkeypatch.setattr(local_scan, "run_local_scan", fake_run_local_scan)
    code = cli_module.main(
        ["scan", "--path", str(tmp_path), "--profile", "full", "--no-install"]
    )
    assert code == 0
    assert captured["auto_install"] is False


def test_local_scan_provisions_only_selected_eligible_scanners(
    monkeypatch, tmp_path
):
    captured = {}
    monkeypatch.setenv(tool_manager.DISABLE_ENV, "0")

    async def fake_run_gate_scan(root, **kwargs):
        return GateScanOutcome(scanners_used=[], findings=[])

    def fake_ensure(scanners, auto_install=True, progress=None, errors=None):
        captured["scanners"] = list(scanners)
        return {}

    monkeypatch.setattr(local_scan, "ensure_tools_for_scanners", fake_ensure)
    monkeypatch.setattr(local_scan, "configure_environment", lambda: None)
    monkeypatch.setattr(local_scan, "run_gate_scan", fake_run_gate_scan)

    local_scan.run_local_scan(tmp_path, profile="full")
    assert "zap" not in captured["scanners"]
    assert "nuclei" not in captured["scanners"]
    assert "lynis" not in captured["scanners"]
    assert {"semgrep", "checkov", "codeql", "safety", "trivy", "sops", "gitleaks"} <= set(
        captured["scanners"]
    )

    local_scan.run_local_scan(
        tmp_path,
        profile="full",
        target_url="https://example.com/app",
        host_audit=True,
        authorize_target=True,
    )
    assert {"zap", "nuclei", "lynis"} <= set(captured["scanners"])


def test_local_scan_auto_install_can_be_disabled(monkeypatch, tmp_path):
    monkeypatch.setenv(tool_manager.DISABLE_ENV, "0")
    called = []

    async def fake_run_gate_scan(root, **kwargs):
        return GateScanOutcome(scanners_used=[], findings=[])

    monkeypatch.setattr(
        local_scan,
        "ensure_tools_for_scanners",
        lambda *args, **kwargs: called.append(True),
    )
    monkeypatch.setattr(local_scan, "configure_environment", lambda: None)
    monkeypatch.setattr(local_scan, "run_gate_scan", fake_run_gate_scan)
    local_scan.run_local_scan(tmp_path, profile="full", auto_install=False)
    assert called == []


def test_doctor_reports_incomplete_managed_nuclei_dependencies(
    monkeypatch, tmp_path
):
    from onyx_cli import doctor

    cache = _configure_cache(monkeypatch, tmp_path)
    target = "win32-x64"
    monkeypatch.setattr(tool_manager, "current_target", lambda: target)
    monkeypatch.delenv("NUCLEI_TEMPLATES_DIR", raising=False)
    root = cache / target
    nuclei = root / "bin" / "nuclei.exe"
    nuclei.parent.mkdir(parents=True)
    nuclei.write_bytes(b"")
    tool_manager._write_stamp(root, "nuclei")

    checks = doctor.collect_doctor_checks(
        resolve_tool=lambda name: str(nuclei) if name == "nuclei" else None,
        package_version=lambda name: None,
        git_version=lambda: None,
        install_method="pipx",
    )
    nuclei_check = next(
        check for check in checks if check.name == "Nuclei"
    )
    assert nuclei_check.status == "WARN"
    assert "missing managed dependencies: nuclei-templates" in (
        nuclei_check.detail
    )

    (root / "nuclei-templates" / tool_manager.NUCLEI_TEMPLATES_VERSION / "http").mkdir(
        parents=True
    )
    checks = doctor.collect_doctor_checks(
        resolve_tool=lambda name: str(nuclei) if name == "nuclei" else None,
        package_version=lambda name: None,
        git_version=lambda: None,
        install_method="pipx",
    )
    nuclei_check = next(
        check for check in checks if check.name == "Nuclei"
    )
    assert nuclei_check.status == "PASS"


def test_extract_tar_skips_root_dot_entries(tmp_path):
    archive = tmp_path / "rooted.tar.gz"
    with tarfile.open(archive, "w:gz") as handle:
        for name in (".", "./", "./bin"):
            info = tarfile.TarInfo(name)
            info.type = tarfile.DIRTYPE
            handle.addfile(info)
        payload = b"tool-bytes"
        member = tarfile.TarInfo("./bin/tool")
        member.size = len(payload)
        handle.addfile(member, io.BytesIO(payload))
    destination = tmp_path / "out"
    tool_manager._extract_tar(archive, destination)
    assert (destination / "bin" / "tool").read_bytes() == b"tool-bytes"


def test_extract_tar_rejects_chained_symlink_escape(tmp_path):
    if os.name == "nt":
        probe_target = tmp_path / "probe-target"
        probe_target.mkdir()
        probe = tmp_path / "probe-link"
        try:
            probe.symlink_to(probe_target, target_is_directory=True)
        except (OSError, NotImplementedError):
            pytest.skip("symlink creation is unavailable")
        probe.unlink()
    archive = tmp_path / "chain.tar.gz"
    with tarfile.open(archive, "w:gz") as handle:
        first = tarfile.TarInfo("top/up")
        first.type = tarfile.SYMTYPE
        first.linkname = ".."
        handle.addfile(first)
        second = tarfile.TarInfo("escape")
        second.type = tarfile.SYMTYPE
        second.linkname = "top/up/../../outside"
        handle.addfile(second)
    with pytest.raises(
        tool_manager.ToolProvisionError, match="unsafe link"
    ):
        tool_manager._extract_tar(archive, tmp_path / "out")


def test_extract_tar_rejects_hardlink_escape_and_allows_internal(tmp_path):
    bad = tmp_path / "bad-hardlink.tar.gz"
    with tarfile.open(bad, "w:gz") as handle:
        info = tarfile.TarInfo("alias")
        info.type = tarfile.LNKTYPE
        info.linkname = "../outside"
        handle.addfile(info)
    with pytest.raises(tool_manager.ToolProvisionError, match="unsafe"):
        tool_manager._extract_tar(bad, tmp_path / "bad-out")

    good = tmp_path / "good-hardlink.tar.gz"
    with tarfile.open(good, "w:gz") as handle:
        payload = b"tool"
        target = tarfile.TarInfo("tool")
        target.size = len(payload)
        handle.addfile(target, io.BytesIO(payload))
        link = tarfile.TarInfo("alias")
        link.type = tarfile.LNKTYPE
        link.linkname = "tool"
        handle.addfile(link)
    destination = tmp_path / "good-out"
    tool_manager._extract_tar(good, destination)
    assert (destination / "tool").read_bytes() == b"tool"
    assert (destination / "alias").read_bytes() == b"tool"


def test_extract_zip_rejects_symlink_and_conflicting_entries(tmp_path):
    symlink_archive = tmp_path / "symlink.zip"
    with zipfile.ZipFile(symlink_archive, "w") as handle:
        info = zipfile.ZipInfo("link")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        handle.writestr(info, "target")
    with pytest.raises(
        tool_manager.ToolProvisionError, match="unsupported file type"
    ):
        tool_manager._extract_zip(symlink_archive, tmp_path / "out-1")

    conflict_archive = tmp_path / "conflict.zip"
    _write_zip(conflict_archive, {"tool": b"x", "tool/nested": b"y"})
    with pytest.raises(tool_manager.ToolProvisionError, match="conflicting"):
        tool_manager._extract_zip(conflict_archive, tmp_path / "out-2")

    rooted_archive = tmp_path / "rooted.zip"
    _write_zip(rooted_archive, {"./": b"", "./bin/tool": b"z"})
    destination = tmp_path / "out-3"
    tool_manager._extract_zip(rooted_archive, destination)
    assert (destination / "bin" / "tool").read_bytes() == b"z"


def test_installed_binary_requires_matching_version_stamp(
    monkeypatch, tmp_path
):
    _configure_cache(monkeypatch, tmp_path)
    target = tool_manager.current_target()
    root = tool_manager.target_root(target)
    final = root / "bin" / tool_manager._exe_name("sops", target)
    final.parent.mkdir(parents=True)
    final.write_bytes(b"old")
    assert tool_manager._installed_path("sops", root, target) is None

    stamp = root / ".versions" / "sops.version"
    stamp.parent.mkdir(parents=True)
    stamp.write_text("0.0.1", encoding="utf-8")
    assert tool_manager._installed_path("sops", root, target) is None

    downloads = []

    def fake_download(asset, destination, label, progress=None):
        downloads.append(asset)
        destination.write_bytes(b"new")

    monkeypatch.setattr(tool_manager, "_download_asset", fake_download)
    assert tool_manager.ensure_tool("sops") == final
    assert final.read_bytes() == b"new"
    assert stamp.read_text(encoding="utf-8").strip() == (
        tool_manager.TOOL_VERSIONS["sops"]
    )
    assert len(downloads) == 1
    assert tool_manager.ensure_tool("sops") == final
    assert len(downloads) == 1


def test_uv_install_stamps_and_is_idempotent(monkeypatch, tmp_path):
    cache = _configure_cache(monkeypatch, tmp_path)
    target = tool_manager.current_target()
    root = cache / target
    exe_name = tool_manager._exe_name("uv", target)
    stale = root / "bin" / exe_name
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"old")
    downloads = []

    def fake_download(asset, destination, label, progress=None):
        downloads.append(asset)
        if asset.archive == "zip":
            _write_zip(destination, {exe_name: b"uv-binary"})
        else:
            _write_tar(destination, {exe_name: b"uv-binary"})

    monkeypatch.setattr(tool_manager, "_download_asset", fake_download)
    first = tool_manager._ensure_uv(root, target, None)
    assert first == stale
    assert first.read_bytes() == b"uv-binary"
    assert (
        root / ".versions" / "uv.version"
    ).read_text(encoding="utf-8").strip() == tool_manager.UV_VERSION
    assert len(downloads) == 1

    second = tool_manager._ensure_uv(root, target, None)
    assert second == first
    assert len(downloads) == 1


def test_zap_wrapper_is_repaired_and_version_checked(
    monkeypatch, tmp_path
):
    target = "win32-x64"
    root = tmp_path / "root"
    zap_dir = root / "zap" / tool_manager.ZAP_VERSION
    zap_dir.mkdir(parents=True)
    (zap_dir / "zap.bat").write_text("@echo off\n", encoding="utf-8")
    wrapper = root / "bin" / "zap.bat"
    wrapper.parent.mkdir(parents=True)
    wrapper.write_text("@echo off\r\nold wrapper\r\n", encoding="utf-8")

    assert tool_manager._find_zap_script(root, target) == (
        zap_dir / "zap.bat"
    )
    repaired = tool_manager._ensure_zap_wrapper(root, target)
    assert repaired == wrapper
    assert wrapper.read_bytes() == (
        tool_manager._zap_wrapper_content().encode("utf-8")
    )
    assert tool_manager._find_zap_script(root, target) == wrapper

    monkeypatch.setattr(tool_manager, "ZAP_VERSION", "9.9.9")
    assert tool_manager._installed_path("zap", root, target) is None


def test_managed_tool_path_repairs_stale_zap_wrapper(
    monkeypatch, tmp_path
):
    cache = _configure_cache(monkeypatch, tmp_path)
    target = "win32-x64"
    monkeypatch.setattr(tool_manager, "current_target", lambda: target)
    root = cache / target
    zap_dir = root / "zap" / tool_manager.ZAP_VERSION
    zap_dir.mkdir(parents=True)
    (zap_dir / "zap.bat").write_text("@echo off\n", encoding="utf-8")
    wrapper = root / "bin" / "zap.bat"
    wrapper.parent.mkdir(parents=True)
    wrapper.write_text("@echo off\r\nstale\r\n", encoding="utf-8")

    resolved = tool_manager.managed_tool_path("zap")
    assert resolved == str(wrapper)
    assert wrapper.read_bytes() == (
        tool_manager._zap_wrapper_content().encode("utf-8")
    )


def test_managed_python_runtime_requires_prefix_and_stamp(
    monkeypatch, tmp_path
):
    _configure_cache(monkeypatch, tmp_path)
    target = tool_manager.current_target()
    root = tool_manager.target_root(target)
    python_name = tool_manager._exe_name("python", target)
    wrong = root / "python" / "cpython-0.0.1-wrong" / python_name
    wrong.parent.mkdir(parents=True)
    wrong.write_bytes(b"")
    assert tool_manager._find_managed_python(root, target) is None

    current_dir = (
        root / "python" / f"cpython-{tool_manager.PYTHON_VERSION}.1"
    )
    current_dir.mkdir(parents=True)
    python_exe = current_dir / python_name
    python_exe.write_bytes(b"")
    assert tool_manager._find_managed_python(root, target) == python_exe

    monkeypatch.setenv("PATH", "/usr/bin")
    tool_manager.configure_environment()
    assert str(python_exe.parent) not in os.environ["PATH"].split(
        os.pathsep
    )

    tool_manager._write_stamp(root, "python")
    tool_manager.configure_environment()
    assert str(python_exe.parent) in os.environ["PATH"].split(os.pathsep)


def test_ensure_managed_python_stamps_runtime(monkeypatch, tmp_path):
    _configure_cache(monkeypatch, tmp_path)
    target = tool_manager.current_target()
    root = tool_manager.target_root(target)
    python_name = tool_manager._exe_name("python", target)
    runtime = (
        root
        / "python"
        / f"cpython-{tool_manager.PYTHON_VERSION}.1-{target}"
        / python_name
    )
    runtime.parent.mkdir(parents=True)
    runtime.write_bytes(b"")
    fake_uv = root / "bin" / tool_manager._exe_name("uv", target)
    calls = []
    monkeypatch.setattr(
        tool_manager,
        "_ensure_uv",
        lambda root_arg, target_arg, progress: fake_uv,
    )

    def fake_run(command, **kwargs):
        calls.append(command)

    monkeypatch.setattr(tool_manager, "_run_tool_command", fake_run)
    assert tool_manager._ensure_managed_python(root, target, None) == runtime
    assert any(tool_manager.PYTHON_VERSION in part for part in calls[0])
    assert tool_manager._stamp_matches(root, "python")

    calls.clear()
    assert tool_manager._ensure_managed_python(root, target, None) == runtime
    assert calls == []


def test_windows_python_wrapper_must_match_venv(tmp_path):
    root = tmp_path / "root"
    venv = (
        root
        / "python-tools"
        / "checkov"
        / tool_manager.PYTHON_TOOLS["checkov"]
        / "venv"
    )
    scripts = venv / "Scripts"
    scripts.mkdir(parents=True)
    (scripts / "python.exe").write_bytes(b"")
    (scripts / "checkov").write_text("print('ok')\n", encoding="utf-8")
    wrapper = root / "bin" / "checkov.cmd"
    wrapper.parent.mkdir(parents=True)
    wrapper.write_text("stale wrapper", encoding="utf-8")

    assert (
        tool_manager._installed_path("checkov", root, "win32-x64")
        is None
    )
    rewritten = tool_manager._write_python_cmd_wrapper(
        "checkov", root, "win32-x64", venv
    )
    assert rewritten == wrapper
    assert (
        tool_manager._installed_path("checkov", root, "win32-x64")
        == wrapper
    )


def test_replace_with_copy_cleans_temp_on_failure(monkeypatch, tmp_path):
    source = tmp_path / "source"
    source.write_bytes(b"content")
    destination = tmp_path / "out" / "tool"

    def fail_copy(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(tool_manager.shutil, "copy2", fail_copy)
    with pytest.raises(
        tool_manager.ToolProvisionError, match="Could not install"
    ):
        tool_manager._replace_with_copy(source, destination)
    assert list(destination.parent.iterdir()) == []


def test_atomic_write_cleans_temp_on_failure(monkeypatch, tmp_path):
    target = "win32-x64"
    root = tmp_path / "root"
    zap_dir = root / "zap" / tool_manager.ZAP_VERSION
    zap_dir.mkdir(parents=True)
    (zap_dir / "zap.bat").write_text("@echo off\n", encoding="utf-8")

    def fail_replace(*_args, **_kwargs):
        raise OSError("replace failed")

    monkeypatch.setattr(tool_manager.os, "replace", fail_replace)
    with pytest.raises(
        tool_manager.ToolProvisionError, match="Could not write"
    ):
        tool_manager._ensure_zap_wrapper(root, target)
    assert list((root / "bin").iterdir()) == []


def test_failed_binary_download_leaves_no_partial_install(
    monkeypatch, tmp_path
):
    _configure_cache(monkeypatch, tmp_path)
    target = tool_manager.current_target()
    root = tool_manager.target_root(target)

    def fail_download(*_args, **_kwargs):
        raise tool_manager.ToolProvisionError("offline")

    monkeypatch.setattr(tool_manager, "_download_asset", fail_download)
    with pytest.raises(tool_manager.ToolProvisionError, match="offline"):
        tool_manager.ensure_tool("gitleaks")
    assert not (
        root / "bin" / tool_manager._exe_name("gitleaks", target)
    ).exists()
    assert not (root / ".versions" / "gitleaks.version").exists()


def test_existing_nuclei_path_installs_only_missing_templates(
    monkeypatch, tmp_path
):
    _configure_cache(monkeypatch, tmp_path)
    target = tool_manager.current_target()
    root = tool_manager.target_root(target)
    monkeypatch.delenv("NUCLEI_TEMPLATES_DIR", raising=False)
    monkeypatch.setattr(tool_manager, "install_disabled", lambda: False)
    monkeypatch.setattr(
        tool_manager,
        "_existing_tool_path",
        lambda tool: "/usr/bin/nuclei" if tool == "nuclei" else None,
    )
    monkeypatch.setattr(tool_manager, "configure_environment", lambda: None)
    templates = (
        root / "nuclei-templates" / tool_manager.NUCLEI_TEMPLATES_VERSION
    )
    calls = []

    def fake_templates(root_arg, target_arg, progress):
        calls.append("templates")
        return templates

    def unexpected_ensure(tool, progress=None):
        raise AssertionError(f"should not install {tool}")

    monkeypatch.setattr(
        tool_manager, "_install_nuclei_templates", fake_templates
    )
    monkeypatch.setattr(tool_manager, "ensure_tool", unexpected_ensure)
    errors = {}
    results = tool_manager.ensure_tools_for_scanners(
        ["nuclei"], errors=errors
    )
    assert calls == ["templates"]
    assert results == {"nuclei-templates": str(templates)}
    assert errors == {}


def test_nuclei_template_failure_is_recorded(monkeypatch, tmp_path):
    _configure_cache(monkeypatch, tmp_path)
    monkeypatch.delenv("NUCLEI_TEMPLATES_DIR", raising=False)
    monkeypatch.setattr(tool_manager, "install_disabled", lambda: False)
    monkeypatch.setattr(
        tool_manager,
        "_existing_tool_path",
        lambda tool: "/usr/bin/nuclei" if tool == "nuclei" else None,
    )
    monkeypatch.setattr(tool_manager, "configure_environment", lambda: None)

    def fail_templates(*_args, **_kwargs):
        raise tool_manager.ToolProvisionError("template offline")

    monkeypatch.setattr(
        tool_manager, "_install_nuclei_templates", fail_templates
    )
    errors = {}
    messages = []
    results = tool_manager.ensure_tools_for_scanners(
        ["nuclei"], progress=messages.append, errors=errors
    )
    assert results == {"nuclei-templates": None}
    assert errors == {"nuclei-templates": "template offline"}
    assert any("template offline" in message for message in messages)


def test_nuclei_templates_env_skips_template_provisioning(
    monkeypatch, tmp_path
):
    _configure_cache(monkeypatch, tmp_path)
    monkeypatch.setenv("NUCLEI_TEMPLATES_DIR", "/custom/templates")
    monkeypatch.setattr(tool_manager, "install_disabled", lambda: False)
    monkeypatch.setattr(
        tool_manager,
        "_existing_tool_path",
        lambda tool: "/usr/bin/nuclei" if tool == "nuclei" else None,
    )
    monkeypatch.setattr(tool_manager, "configure_environment", lambda: None)
    calls = []
    monkeypatch.setattr(
        tool_manager,
        "_install_nuclei_templates",
        lambda *args, **kwargs: calls.append("templates"),
    )
    assert tool_manager.ensure_tools_for_scanners(["nuclei"]) == {}
    assert calls == []


def test_managed_zap_without_java_is_provisioned(monkeypatch, tmp_path):
    cache = _configure_cache(monkeypatch, tmp_path)
    target = "win32-x64"
    monkeypatch.setattr(tool_manager, "current_target", lambda: target)
    root = cache / target
    zap_script = root / "zap" / tool_manager.ZAP_VERSION / "zap.bat"
    zap_script.parent.mkdir(parents=True)
    zap_script.write_text("@echo off\n", encoding="utf-8")
    monkeypatch.setattr(tool_manager, "install_disabled", lambda: False)
    monkeypatch.setattr(
        tool_manager,
        "_existing_tool_path",
        lambda tool: str(zap_script) if tool == "zap" else None,
    )
    monkeypatch.setattr(tool_manager, "configure_environment", lambda: None)
    calls = []
    monkeypatch.setattr(
        tool_manager,
        "ensure_tool",
        lambda tool, progress=None: calls.append(tool) or zap_script,
    )
    results = tool_manager.ensure_tools_for_scanners(["zap"])
    assert calls == ["zap"]
    assert results == {"zap": str(zap_script)}


def test_external_zap_without_java_is_left_alone(monkeypatch, tmp_path):
    _configure_cache(monkeypatch, tmp_path)
    monkeypatch.setattr(tool_manager, "install_disabled", lambda: False)
    external = tmp_path / "usr" / "bin" / "zap.bat"
    external.parent.mkdir(parents=True)
    external.write_text("@echo off\n", encoding="utf-8")
    monkeypatch.setattr(
        tool_manager,
        "_existing_tool_path",
        lambda tool: str(external) if tool == "zap" else None,
    )
    monkeypatch.setattr(tool_manager, "configure_environment", lambda: None)
    calls = []
    monkeypatch.setattr(
        tool_manager,
        "ensure_tool",
        lambda tool, progress=None: calls.append(tool),
    )
    assert tool_manager.ensure_tools_for_scanners(["zap"]) == {}
    assert calls == []


def test_tool_status_reports_incomplete_dependencies(
    monkeypatch, tmp_path
):
    cache = _configure_cache(monkeypatch, tmp_path)
    target = "win32-x64"
    monkeypatch.setattr(tool_manager, "current_target", lambda: target)
    root = cache / target
    nuclei = root / "bin" / "nuclei.exe"
    nuclei.parent.mkdir(parents=True)
    nuclei.write_bytes(b"")
    tool_manager._write_stamp(root, "nuclei")
    zap_dir = root / "zap" / tool_manager.ZAP_VERSION
    zap_dir.mkdir(parents=True)
    (zap_dir / "zap.bat").write_text("@echo off\n", encoding="utf-8")
    tool_manager._ensure_zap_wrapper(root, target)

    rows = {row["tool"]: row for row in tool_manager.tool_status()}
    assert rows["nuclei"]["status"] == "incomplete"
    assert rows["nuclei"]["dependencies"][0]["status"] == "missing"
    assert rows["zap"]["status"] == "incomplete"
    assert rows["zap"]["dependencies"][0]["tool"] == "java"
    assert rows["zap"]["dependencies"][0]["status"] == "missing"

    templates = (
        root / "nuclei-templates" / tool_manager.NUCLEI_TEMPLATES_VERSION
    )
    (templates / "http").mkdir(parents=True)
    java = (
        root
        / "java"
        / tool_manager.JAVA_VERSION
        / "bin"
        / "java.exe"
    )
    java.parent.mkdir(parents=True)
    java.write_bytes(b"")
    rows = {row["tool"]: row for row in tool_manager.tool_status()}
    assert rows["nuclei"]["status"] == "installed"
    assert rows["zap"]["status"] == "installed"


def test_scanners_list_shows_incomplete_dependency(
    monkeypatch, tmp_path, capsys
):
    cache = _configure_cache(monkeypatch, tmp_path)
    target = "win32-x64"
    monkeypatch.setattr(tool_manager, "current_target", lambda: target)
    root = cache / target
    nuclei = root / "bin" / "nuclei.exe"
    nuclei.parent.mkdir(parents=True)
    nuclei.write_bytes(b"")
    tool_manager._write_stamp(root, "nuclei")

    code = scanners_command.run_scanners_command(
        SimpleNamespace(scanners_command="list", json_output=True)
    )
    payload = json.loads(capsys.readouterr().out)
    row = next(item for item in payload["tools"] if item["tool"] == "nuclei")
    assert code == 0
    assert row["status"] == "incomplete"
    assert row["dependencies"] == [
        {
            "tool": "nuclei-templates",
            "version": tool_manager.NUCLEI_TEMPLATES_VERSION,
            "status": "missing",
            "path": None,
        }
    ]

    code = scanners_command.run_scanners_command(
        SimpleNamespace(scanners_command="list", json_output=False)
    )
    output = capsys.readouterr().out
    assert code == 0
    assert "incomplete" in output
    assert "missing dependencies: nuclei-templates" in output


def test_local_scan_propagates_provisioning_failure_to_skip_reasons(
    monkeypatch, tmp_path
):
    monkeypatch.setenv(tool_manager.DISABLE_ENV, "0")

    def fake_ensure(scanners, auto_install=True, progress=None, errors=None):
        if errors is not None:
            errors["trivy"] = "Could not download Trivy: Bearer supersecret"
        return {"trivy": None}

    async def fake_run_gate_scan(root, **kwargs):
        return GateScanOutcome(
            scanners_used=["bandit"],
            scanners_skipped=["trivy"],
            skip_reasons={"trivy": "not installed or not available on PATH"},
        )

    monkeypatch.setattr(local_scan, "ensure_tools_for_scanners", fake_ensure)
    monkeypatch.setattr(local_scan, "configure_environment", lambda: None)
    monkeypatch.setattr(local_scan, "run_gate_scan", fake_run_gate_scan)

    result = local_scan.run_local_scan(tmp_path, profile="full")
    reason = result.skip_reasons["trivy"]
    assert reason.startswith("could not provision trivy: ")
    assert "supersecret" not in reason
    assert "[REDACTED]" in reason


def test_local_scan_propagates_dependency_failure_to_skip_reason(
    monkeypatch, tmp_path
):
    monkeypatch.setenv(tool_manager.DISABLE_ENV, "0")

    def fake_ensure(scanners, auto_install=True, progress=None, errors=None):
        if errors is not None:
            errors["nuclei-templates"] = "template offline"
        return {"nuclei-templates": None}

    async def fake_run_gate_scan(root, **kwargs):
        return GateScanOutcome(
            scanners_used=["bandit"],
            scanners_skipped=["nuclei"],
            skip_reasons={"nuclei": "not installed or not available on PATH"},
        )

    monkeypatch.setattr(local_scan, "ensure_tools_for_scanners", fake_ensure)
    monkeypatch.setattr(local_scan, "configure_environment", lambda: None)
    monkeypatch.setattr(local_scan, "run_gate_scan", fake_run_gate_scan)

    result = local_scan.run_local_scan(
        tmp_path,
        profile="full",
        target_url="https://example.com/app",
        authorize_target=True,
    )
    assert result.skip_reasons["nuclei"].startswith(
        "could not provision nuclei-templates: "
    )
    assert "template offline" in result.skip_reasons["nuclei"]


def test_local_scan_provisions_for_scanner_mapping(monkeypatch, tmp_path):
    monkeypatch.setenv(tool_manager.DISABLE_ENV, "0")
    captured = {}

    def fake_ensure(scanners, auto_install=True, progress=None, errors=None):
        captured["scanners"] = list(scanners)
        return {}

    async def fake_run_gate_scan(root, **kwargs):
        captured["map_keys"] = list(kwargs["scanners"].keys())
        return GateScanOutcome(scanners_used=[], findings=[])

    monkeypatch.setattr(local_scan, "ensure_tools_for_scanners", fake_ensure)
    monkeypatch.setattr(local_scan, "configure_environment", lambda: None)
    monkeypatch.setattr(local_scan, "run_gate_scan", fake_run_gate_scan)

    result = local_scan.run_local_scan(
        tmp_path,
        scanners={"trivy": object(), "git-leaks": object()},
    )
    assert captured["scanners"] == ["trivy", "gitleaks"]
    assert captured["map_keys"] == ["trivy", "gitleaks"]
    assert result.status == "passed"


def test_unstamped_managed_binary_is_not_resolved_through_configured_path(
    monkeypatch, tmp_path
):
    from onyx_cli import tool_paths

    _configure_cache(monkeypatch, tmp_path)
    target = tool_manager.current_target()
    root = tool_manager.target_root(target)
    binary = root / "bin" / tool_manager._exe_name("gitleaks", target)
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b"stale")
    monkeypatch.setenv("PATH", "")

    tool_manager.configure_environment()

    assert str(root / "bin") not in os.environ["PATH"].split(os.pathsep)
    assert tool_paths.resolve_tool("gitleaks") is None

    monkeypatch.setenv("PATH", str(root / "bin"))
    assert tool_paths.resolve_tool("gitleaks") is None

    tool_manager._write_stamp(root, "gitleaks")
    resolved = tool_paths.resolve_tool("gitleaks")
    assert resolved is not None
    assert Path(resolved).resolve() == binary.resolve()
