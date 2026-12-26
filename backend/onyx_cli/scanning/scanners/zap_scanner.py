"""
OWASP ZAP DAST Scanner
======================

Dynamic Application Security Testing using OWASP Zed Attack Proxy.
Communicates with ZAP daemon via its REST API.
"""

import asyncio
import logging
import os
import re
import secrets
import socket
import subprocess
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx

from onyx_cli.scrub import scrub_text

from ..base.config import ScanConfig
from ..base.exceptions import ScannerError, TargetNotAllowedError
from ..base.models import Finding, ScanType, Severity, sanitize_evidence
from ..base.scope import is_target_allowed
from .base_scanner import BaseScanner, _terminate_process_tree

logger = logging.getLogger(__name__)

_SENSITIVE_ASSIGNMENT_RE = re.compile(
    r"(?i)([\"']?(?:password|passwd|pwd|secret|token|api[_-]?key|"
    r"authorization|auth|session|credential)[\"']?\s*[=:]\s*[\"']?)"
    r"(?:(?:Bearer|Basic)\s+)?[^\s&\"'<>]+"
)

# ZAP emits informational alerts for scanner introspection rather than
# application weaknesses. These IDs are not vulnerability findings:
# - 10104 User Agent Fuzzer: reports that responses differ by UA.
# - 10109 Modern Web Application: detects SPA/framework usage.
_ZAP_NON_FINDING_PLUGIN_IDS = frozenset({"10104", "10109"})

# 10027 Suspicious Comments flags any JavaScript comment. Minified vendor code
# legitimately carries third-party licence/attribution comments; ignore only
# evidence that contains these reviewed licence markers.
_ZAP_LICENSED_COMMENT_MARKERS = (
    "Borrows fro",  # ZAP evidence truncates the Modernizr attribution comment
    "Borrows from Modernizr",
    "@license Modernizr",
)

_ZAP_STATIC_ASSET_SUFFIXES = (
    ".js",
    ".mjs",
    ".css",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".ico",
    ".svg",
    ".webp",
    ".woff",
    ".woff2",
    ".ttf",
    ".map",
    ".webmanifest",
)


def should_skip_zap_alert(alert: Dict[str, Any]) -> bool:
    """Return True for narrowly reviewed informational ZAP observations."""
    plugin_id = str(alert.get("pluginId", "")).strip()
    if plugin_id in _ZAP_NON_FINDING_PLUGIN_IDS:
        return True
    if plugin_id == "10027":
        evidence = str(alert.get("evidence") or "")
        return any(marker in evidence for marker in _ZAP_LICENSED_COMMENT_MARKERS)
    if plugin_id == "10050":
        # Shared-cache hits are expected for public fingerprinted static
        # assets; dynamic/API responses are protected by no-store headers.
        url = str(alert.get("url") or "")
        path = urlparse(url).path.lower()
        return path.endswith(_ZAP_STATIC_ASSET_SUFFIXES)
    return False


class ZAPScanner(BaseScanner):
    """
    OWASP ZAP Dynamic Application Security Testing scanner.

    Starts ZAP in daemon mode and uses its REST API to spider,
    actively scan, and extract alerts from web application targets.
    """

    SCANNER_NAME = "zap"
    SCANNER_TYPE = ScanType.DAST

    def __init__(self, config: ScanConfig = None):
        super().__init__(config)
        self.zap_path = self.config.zap_path
        self.proxy_port = getattr(self.config, "zap_port", 0) or 0
        self.zap_process = None
        self.api_key = None
        self.poll_interval = 0.5
        # ZAP + Java can take noticeably longer to initialize on Windows.
        self.readiness_timeout = 90
        self._availability_verified = False

    async def scan(self, target: str, scan_id: str, **kwargs) -> List[Finding]:
        self.log_scan_start(target, scan_id)
        start_time = asyncio.get_event_loop().time()
        findings: List[Finding] = []

        if not self._is_target_allowed(target):
            raise TargetNotAllowedError(target, self.SCANNER_NAME)

        try:
            if not await self.is_available():
                raise ScannerError(
                    "ZAP is not available; install OWASP ZAP or configure zap_path",
                    scanner_name=self.SCANNER_NAME,
                )
            await self._start_zap_daemon()
            api_base = f"http://127.0.0.1:{self.proxy_port}/JSON"

            spider_id = await self._spider_target(api_base, target)
            if not spider_id:
                raise ScannerError(
                    "ZAP spider did not start",
                    scanner_name=self.SCANNER_NAME,
                )
            await self._wait_for_spider(api_base, spider_id)

            scan_id_zap = await self._active_scan(api_base, target)
            if scan_id_zap:
                await self._wait_for_scan(api_base, scan_id_zap)

            findings = await self._get_zap_findings(api_base, target, scan_id)

        except Exception as e:
            self.log_scan_error(scan_id, e)
            raise
        finally:
            await self._stop_zap_daemon()

        duration = asyncio.get_event_loop().time() - start_time
        self.log_scan_complete(scan_id, len(findings), duration)
        return findings

    async def is_available(self) -> bool:
        # The gate checks availability before launching every scanner, and scan()
        # repeats the check. Starting a second JVM under full scanner load can
        # exceed the probe timeout, so reuse a successful probe on this instance.
        if self._availability_verified:
            return True
        try:
            stdout, stderr, code = await self.run_command(
                [self.zap_path, "-version"],
                timeout=60
            )
            if code == 0:
                self._availability_verified = True
            return code == 0
        except Exception:
            return False

    async def get_version(self) -> str:
        try:
            stdout, stderr, code = await self.run_command(
                [self.zap_path, "-version"],
                timeout=60
            )
            return stdout.strip() if code == 0 else "unknown"
        except Exception:
            return "unknown"

    def _is_target_allowed(self, target_url: str) -> bool:
        return is_target_allowed(target_url, self.config.dast_target_allowlist)

    def _pick_free_port(self) -> int:
        if self.proxy_port:
            return int(self.proxy_port)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])

    def _build_daemon_command(self, port: int, api_key: str) -> List[str]:
        return [
            self.zap_path, "-daemon",
            "-host", "127.0.0.1",
            "-port", str(port),
            "-config", "api.disablekey=false",
            "-config", f"api.key={api_key}",
            "-config", "api.addrs.addr.name=127.0.0.1",
            "-config", "api.addrs.addr.regex=false",
        ]

    async def _wait_for_ready(self, api_base: str, timeout: Optional[int] = None):
        timeout = timeout or self.readiness_timeout
        deadline = time.monotonic() + timeout
        last_error: Optional[str] = None
        while time.monotonic() < deadline:
            if (
                self.zap_process is not None
                and getattr(self.zap_process, "returncode", None) is not None
            ):
                raise ScannerError(
                    "ZAP daemon exited before becoming ready",
                    scanner_name=self.SCANNER_NAME,
                )
            try:
                params = {"apikey": self.api_key} if self.api_key else None
                async with httpx.AsyncClient(
                    timeout=1.0, follow_redirects=False, trust_env=False
                ) as client:
                    response = await client.get(
                        f"{api_base}/core/view/version/", params=params
                    )
                    if response.status_code == 200:
                        return
                    last_error = f"HTTP {response.status_code}"
            except httpx.HTTPError as exc:
                last_error = type(exc).__name__
            await asyncio.sleep(self.poll_interval)
        raise ScannerError(
            f"ZAP daemon did not become ready within {timeout}s"
            + (f" ({last_error})" if last_error else ""),
            scanner_name=self.SCANNER_NAME,
        )

    async def _start_zap_daemon(self):
        port = self._pick_free_port()
        self.proxy_port = port
        self.api_key = secrets.token_urlsafe(24)
        cmd = self._build_daemon_command(port, self.api_key)
        try:
            self.zap_process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
                **(
                    {
                        "creationflags": getattr(
                            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
                        )
                    }
                    if os.name == "nt"
                    else {"start_new_session": True}
                ),
            )
        except OSError as exc:
            self.zap_process = None
            detail = getattr(exc, "strerror", None) or type(exc).__name__
            raise ScannerError(
                f"Could not start ZAP daemon: {detail}",
                scanner_name=self.SCANNER_NAME,
            ) from exc
        api_base = f"http://127.0.0.1:{port}/JSON"
        try:
            await self._wait_for_ready(api_base)
        except Exception:
            await self._stop_zap_daemon()
            raise
        logger.info("ZAP daemon started on loopback port %d", port)

    async def _stop_zap_daemon(self):
        process = self.zap_process
        if process is None:
            return
        self.zap_process = None
        if getattr(process, "returncode", None) is None:
            await _terminate_process_tree(process, grace_period=5)
        logger.info("ZAP daemon stopped")

    async def _api_call(
        self,
        api_base: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        timeout: float = 30,
    ) -> Dict[str, Any]:
        request_params = dict(params or {})
        if self.api_key:
            request_params["apikey"] = self.api_key
        try:
            async with httpx.AsyncClient(
                timeout=timeout, follow_redirects=False, trust_env=False
            ) as client:
                response = await client.get(
                    f"{api_base}{path}", params=request_params
                )
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            detail = scrub_text(str(exc), limit=200) or type(exc).__name__
            raise ScannerError(
                f"ZAP API call failed for {path}: {detail}",
                scanner_name=self.SCANNER_NAME,
            ) from exc
        if not isinstance(payload, dict):
            raise ScannerError(
                f"ZAP API returned an unexpected payload for {path}",
                scanner_name=self.SCANNER_NAME,
            )
        return payload

    async def _spider_target(self, api_base: str, target: str) -> Optional[str]:
        result = await self._api_call(
            api_base,
            "/spider/action/scan/",
            params={"url": target, "recurse": "true", "maxChildren": "10"},
        )
        spider_id = result.get("scan") if result else None
        if spider_id:
            logger.info("ZAP spider started: %s", spider_id)
        return spider_id

    async def _wait_for_spider(self, api_base: str, spider_id: str, max_wait: int = 120):
        for _ in range(max_wait):
            result = await self._api_call(
                api_base,
                "/spider/view/status/",
                params={"scanId": spider_id},
            )
            if result:
                status = str(result.get("status", "0"))
                logger.debug("ZAP spider status: %s%%", status)
                if status == "100":
                    logger.info("ZAP spider completed")
                    return
            await asyncio.sleep(self.poll_interval)
        logger.warning("ZAP spider timed out")

    async def _active_scan(self, api_base: str, target: str) -> Optional[str]:
        result = await self._api_call(
            api_base,
            "/ascan/action/scan/",
            params={"url": target, "recurse": "true"},
        )
        scan_id = result.get("scan") if result else None
        if scan_id:
            logger.info("ZAP active scan started: %s", scan_id)
        return scan_id

    async def _wait_for_scan(self, api_base: str, scan_id: str, max_wait: int = 600):
        for _ in range(max_wait):
            result = await self._api_call(
                api_base,
                "/ascan/view/status/",
                params={"scanId": scan_id},
            )
            if result:
                status = str(result.get("status", "0"))
                logger.debug("ZAP active scan status: %s%%", status)
                if status == "100":
                    logger.info("ZAP active scan completed")
                    return
            await asyncio.sleep(self.poll_interval)
        logger.warning("ZAP active scan timed out")

    def _redact_text(self, value: Any, limit: int = 300) -> str:
        if value is None:
            return ""
        text = scrub_text(str(value), limit=limit)
        return _SENSITIVE_ASSIGNMENT_RE.sub(r"\1[REDACTED]", text)

    def _scrub_value(self, value: Any, _depth: int = 0) -> Any:
        if _depth > 8:
            return "[TRUNCATED]"
        if isinstance(value, dict):
            return {
                str(key): self._scrub_value(item, _depth + 1)
                for key, item in value.items()
            }
        if isinstance(value, list):
            return [self._scrub_value(item, _depth + 1) for item in value]
        if isinstance(value, str):
            return self._redact_text(value, limit=500)
        return value

    async def _get_zap_findings(self, api_base: str, target: str, scan_id: str) -> List[Finding]:
        findings: List[Finding] = []
        result = await self._api_call(
            api_base,
            "/core/view/alerts/",
            params={"baseurl": target},
        )
        alerts = result.get("alerts", []) or []
        if not isinstance(alerts, list):
            raise ScannerError(
                "ZAP API returned malformed alerts payload",
                scanner_name=self.SCANNER_NAME,
            )
        skipped_policy = 0
        for idx, alert in enumerate(alerts):
            if not isinstance(alert, dict):
                continue
            if should_skip_zap_alert(alert):
                skipped_policy += 1
                continue
            finding = self._alert_to_finding(alert, scan_id, idx)
            if finding:
                findings.append(finding)

        if skipped_policy:
            logger.info(
                "Filtered %d informational ZAP policy alert(s)",
                skipped_policy,
            )
        logger.info("ZAP returned %d findings from %d alerts", len(findings), len(alerts))
        return findings

    def _alert_to_finding(self, alert: Dict[str, Any], scan_id: str, index: int) -> Optional[Finding]:
        try:
            raw_alert = sanitize_evidence(self._scrub_value(alert))
            return Finding(
                id=f"zap-{scan_id}-{index}",
                source="zap",
                rule_id=str(alert.get("pluginId", "unknown")),
                title=alert.get("name", "Unknown Alert"),
                description=self._redact_text(alert.get("description", ""), limit=500),
                severity=self._normalize_zap_severity(alert.get("risk", "Low")),
                confidence=self._confidence_from_alert(alert),
                location={
                    "url": self._redact_text(alert.get("url", ""), limit=500),
                    "param": self._redact_text(alert.get("param", ""), limit=100),
                    "evidence": self._redact_text(alert.get("evidence", "")),
                    "attack": self._redact_text(alert.get("attack", "")),
                },
                recommendation=self._redact_text(alert.get("solution", ""), limit=500),
                scan_type=ScanType.DAST,
                raw_output=raw_alert,
            )
        except Exception as e:
            logger.error("Failed to create finding from ZAP alert: %s", e)
            return None

    def _normalize_zap_severity(self, risk: Any) -> Severity:
        severity_map = {
            "3": Severity.HIGH,
            "2": Severity.MEDIUM,
            "1": Severity.LOW,
            "0": Severity.INFO,
            "high": Severity.HIGH,
            "medium": Severity.MEDIUM,
            "low": Severity.LOW,
            "informational": Severity.INFO,
            "info": Severity.INFO,
        }
        return severity_map.get(str(risk).strip().lower(), Severity.LOW)

    def _confidence_from_alert(self, alert: Dict[str, Any]) -> str:
        confidence_map = {
            "3": "High",
            "2": "Medium",
            "1": "Low",
            "0": "Low",
            "high": "High",
            "medium": "Medium",
            "low": "Low",
        }
        return confidence_map.get(
            str(alert.get("confidence", "2")).strip().lower(), "Medium"
        )
