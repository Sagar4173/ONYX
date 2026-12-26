"""
Lynis Infrastructure Auditor
============================

Infrastructure auditing and security scanning using Lynis.
Lynis audits the local host, so it only runs with explicit opt-in.
"""

import asyncio
import logging
import os
import re
import socket
import tempfile
from pathlib import Path
from typing import List, Optional

from onyx_cli.scrub import scrub_text

from ..base.config import ScanConfig
from ..base.exceptions import ScannerError
from ..base.models import Finding, ScanType, Severity
from .base_scanner import BaseScanner

logger = logging.getLogger(__name__)


def _container_marker_present() -> bool:
    """Detect Docker/Podman container environments that Lynis may miss.

    Lynis 3.x only checks cgroup v1 paths for "docker". Docker hosts using
    cgroup v2 do not include that fragment, so Lynis reports it is not in a
    container even though Docker creates the standard marker files.
    """
    return Path("/.dockerenv").exists() or Path("/run/.containerenv").exists()


# Host-only Lynis probes that cannot be meaningfully remediated from inside an
# application container. The container shares the host kernel and does not own
# boot, PAM/OS accounts, partition layout, host audit daemons, or host package
# managers; those controls belong to the host image/deployment instead.
_CONTAINER_HOST_ONLY_TESTS = frozenset(
    {
        "BOOT-5180",  # host runlevel/services
        "KRNL-5788",  # /boot/vmlinuz
        "KRNL-5820",  # host core dump limits
        "KRNL-6000",  # host sysctl profile
        "AUTH-9228",  # host password file pwck
        "AUTH-9230",  # host login.defs hashing rounds
        "AUTH-9262",  # host PAM password strength module
        "AUTH-9286",  # host password age
        "AUTH-9328",  # host login.defs umask
        "FILE-6310",  # host /home /var partition layout
        "USB-1000",  # host USB storage drivers
        "STRG-1846",  # host firewire storage drivers
        "NAME-4028",  # host DNS domain
        "PKGS-7370",  # host debsums package verification
        "PKGS-7394",  # host apt-show-versions
        "PKGS-7398",  # host package audit tool
        "PKGS-7420",  # host automatic upgrades
        "NETW-3200",  # host kernel protocols
        "LOGG-2130",  # host syslog daemon
        "BANN-7126",  # host /etc/issue banner
        "BANN-7130",  # host /etc/issue.net banner
        "ACCT-9622",  # host process accounting
        "ACCT-9626",  # host sysstat
        "ACCT-9628",  # host auditd
        "FINT-4350",  # host file-integrity tool
        "TOOL-5002",  # host configuration-management tooling
        "HRDN-7230",  # host malware scanner
    }
)

_LYNIS_TEST_ID_RE = re.compile(r"\[test:([^\]]+)\]")


class LynisScanner(BaseScanner):
    """
    Lynis infrastructure security auditor.

    Runs Lynis to audit local host security and parses its output
    for warnings, suggestions, and failed tests. Running Lynis is a host
    audit, not a repository scan, and therefore requires explicit opt-in.
    """

    SCANNER_NAME = "lynis"
    SCANNER_TYPE = ScanType.IAC

    def __init__(self, config: ScanConfig = None):
        super().__init__(config)
        self.lynis_path = getattr(config, "lynis_path", "lynis")

    async def scan(self, target: str, scan_id: str, **kwargs) -> List[Finding]:
        self.log_scan_start(target, scan_id)
        start_time = asyncio.get_event_loop().time()
        findings: List[Finding] = []
        log_path = None
        dat_path = None

        host_audit = kwargs.get(
            "host_audit", getattr(self.config, "lynis_host_audit", False)
        )
        try:
            if not host_audit:
                raise ScannerError(
                    "Lynis performs a host audit and requires explicit opt-in "
                    "(pass host_audit=True or set lynis_host_audit=True)",
                    scanner_name=self.SCANNER_NAME,
                )
            if not await self.is_available():
                raise ScannerError(
                    "Lynis executable is not available",
                    scanner_name=self.SCANNER_NAME,
                )

            log_fd, log_path = tempfile.mkstemp(prefix="onyx-lynis-", suffix=".log")
            os.close(log_fd)
            dat_fd, dat_path = tempfile.mkstemp(prefix="onyx-lynis-", suffix=".dat")
            os.close(dat_fd)

            cmd = [
                self.lynis_path, "audit", "system",
                "--quick",
                "--no-colors",
                "--log-file", log_path,
                "--report-file", dat_path,
            ]
            run_cwd = self._install_dir()
            if run_cwd:
                cmd.insert(4, "--usecwd")

            stdout, stderr, return_code = await self.run_command(
                cmd, cwd=run_cwd, timeout=600
            )
            if return_code not in (0, 1):
                detail = scrub_text(stderr or stdout or "no output", limit=240)
                raise ScannerError(
                    f"Lynis audit failed (exit {return_code}): {detail}",
                    scanner_name=self.SCANNER_NAME,
                )

            findings = self._parse_lynis_output(log_path, scan_id)
            if not findings:
                findings = self._parse_lynis_stdout(stdout or "", scan_id)

        except Exception as e:
            self.log_scan_error(scan_id, e)
            raise
        finally:
            for temp_path in (log_path, dat_path):
                if temp_path:
                    try:
                        Path(temp_path).unlink(missing_ok=True)
                    except OSError:
                        # Malformed or unavailable input; ignore this recoverable error and continue.
                        pass

        duration = asyncio.get_event_loop().time() - start_time
        self.log_scan_complete(scan_id, len(findings), duration)
        return findings

    def _install_dir(self) -> Optional[str]:
        """Return the Lynis install root for self-contained, non-system copies.

        Lynis resolves include/ and db/ from fixed system paths or the current
        working directory. Managed CLI installs live in the user cache, so run
        them from their install directory with --usecwd.
        """
        candidate = Path(self.lynis_path).expanduser()
        if not candidate.is_absolute():
            return None
        try:
            resolved = candidate.resolve()
        except OSError:
            return None
        root = resolved.parent
        if (root / "include").is_dir() and (root / "db").is_dir():
            return str(root)
        return None

    async def is_available(self) -> bool:
        try:
            run_cwd = self._install_dir()
            cmd = [self.lynis_path, "--version"]
            if run_cwd:
                cmd.append("--usecwd")
            stdout, stderr, code = await self.run_command(cmd, cwd=run_cwd, timeout=30)
            return code == 0
        except Exception:
            return False

    async def get_version(self) -> str:
        try:
            run_cwd = self._install_dir()
            cmd = [self.lynis_path, "--version"]
            if run_cwd:
                cmd.append("--usecwd")
            stdout, stderr, code = await self.run_command(cmd, cwd=run_cwd, timeout=30)
            if code == 0:
                for line in stdout.split('\n'):
                    stripped = line.strip()
                    if 'version' in stripped.lower():
                        return stripped
                for line in stdout.split('\n'):
                    stripped = line.strip()
                    if stripped:
                        return stripped
            return "unknown"
        except Exception:
            return "unknown"

    def _parse_lynis_output(self, log_path: str, scan_id: str) -> List[Finding]:
        findings = []
        try:
            with open(log_path, 'r', errors='ignore') as f:
                content = f.read()
            findings = self._extract_findings_from_log(content, scan_id)
        except FileNotFoundError:
            logger.debug("Lynis log file not found at %s", log_path)
        except Exception as e:
            logger.error("Error parsing Lynis output: %s", e)
        return findings

    def _parse_lynis_stdout(self, stdout: str, scan_id: str) -> List[Finding]:
        return self._extract_findings_from_log(stdout, scan_id)

    def _extract_findings_from_log(self, content: str, scan_id: str) -> List[Finding]:
        findings = []
        lines = content.split('\n')
        warning_index = 0
        suggestion_index = 0
        test_index = 0
        host = socket.gethostname()
        in_container = (
            "running in container (" in content or _container_marker_present()
        )

        timestamp = r'(?:\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\]|\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})'

        for line_no, line in enumerate(lines, 1):
            line_stripped = line.strip()

            warning_match = re.match(
                rf'^{timestamp}\s+Warning:\s+(.+)$',
                line_stripped
            )
            if warning_match:
                warning_message = warning_match.group(1)
                # Lynis checks for klogd without accounting for containers,
                # which share the host kernel log daemon and cannot see it
                # from the container PID namespace. The host's logging stack
                # is outside this scanner's visibility; skip only this
                # container-inapplicable probe.
                if in_container and "[test:LOGG-2138]" in warning_message:
                    continue
                finding = Finding(
                    id=f"lynis-{scan_id}-warn-{warning_index}",
                    source="lynis",
                    rule_id=f"LYN-WARN-{warning_index}",
                    title=f"Lynis Warning: {warning_message[:80]}",
                    description=warning_message,
                    severity=Severity.MEDIUM,
                    confidence="Medium",
                    location={
                        "log_type": "warning",
                        "host": host,
                        "line": line_no,
                    },
                    recommendation="Review Lynis warning and apply recommended hardening",
                    scan_type=ScanType.IAC,
                    raw_output={"type": "warning", "message": warning_message}
                )
                findings.append(finding)
                warning_index += 1
                continue

            suggestion_match = re.match(
                rf'^{timestamp}\s+Suggestion:\s+(.+)$',
                line_stripped
            )
            if suggestion_match:
                suggestion_message = suggestion_match.group(1)
                test_id_match = _LYNIS_TEST_ID_RE.search(suggestion_message)
                if (
                    in_container
                    and test_id_match
                    and test_id_match.group(1) in _CONTAINER_HOST_ONLY_TESTS
                ):
                    continue
                finding = Finding(
                    id=f"lynis-{scan_id}-sug-{suggestion_index}",
                    source="lynis",
                    rule_id=f"LYN-SUG-{suggestion_index}",
                    title=f"Lynis Suggestion: {suggestion_message[:80]}",
                    description=suggestion_message,
                    severity=Severity.LOW,
                    confidence="Medium",
                    location={
                        "log_type": "suggestion",
                        "host": host,
                        "line": line_no,
                    },
                    recommendation=suggestion_message,
                    scan_type=ScanType.IAC,
                    raw_output={"type": "suggestion", "message": suggestion_message}
                )
                findings.append(finding)
                suggestion_index += 1
                continue

            test_match = re.match(
                rf'^{timestamp}\s+Test:\s+(.+)$',
                line_stripped
            )
            if test_match and re.search(
                r'\b(?:FAIL|FAILED|ERROR)\b', line_stripped
            ):
                finding = Finding(
                    id=f"lynis-{scan_id}-test-{test_index}",
                    source="lynis",
                    rule_id=f"LYN-TEST-{test_index}",
                    title=f"Lynis Failed Test: {test_match.group(1)[:80]}",
                    description=test_match.group(1),
                    severity=Severity.HIGH,
                    confidence="High",
                    location={
                        "log_type": "failed_test",
                        "host": host,
                        "line": line_no,
                    },
                    recommendation="Investigate and remediate the failed security test",
                    scan_type=ScanType.IAC,
                    raw_output={"type": "failed_test", "message": test_match.group(1)}
                )
                findings.append(finding)
                test_index += 1

        return findings
