"""
Base Scanner Abstract Class
============================

Defines the interface that all scanners must implement.
"""

import asyncio
import logging
import os
import signal
import subprocess
from abc import ABC, abstractmethod
from typing import Any, Dict, List

from ..base.config import ScanConfig
from ..base.exceptions import ScannerError, ScanTimeoutError
from ..base.models import Finding, ScanType, Severity

logger = logging.getLogger(__name__)


def decode_output(data: bytes | str | None) -> str:
    """Decode subprocess output without crashing on non-UTF-8 bytes."""
    if data is None:
        return ""
    if isinstance(data, str):
        return data
    return data.decode("utf-8", errors="replace")


async def _terminate_process_tree(
    process: asyncio.subprocess.Process,
    grace_period: float = 0.0,
) -> None:
    """Stop a scan subprocess and any children it may have spawned."""
    if process.returncode is not None:
        return
    pid = process.pid
    pgid = None
    if os.name != "nt":
        try:
            pgid = os.getpgid(pid)
        except ProcessLookupError:
            pgid = None
    if grace_period > 0 and os.name != "nt":
        try:
            if pgid is not None:
                os.killpg(pgid, signal.SIGTERM)
            else:
                process.terminate()
            await asyncio.wait_for(process.wait(), timeout=grace_period)
        except (asyncio.TimeoutError, ProcessLookupError):
            # Intentional fallback for this recoverable condition.
            pass
        except Exception:
            # Best-effort operation; a recoverable failure must not mask the primary result.
            _ = None
    try:
        if os.name == "nt":
            killer = await asyncio.create_subprocess_exec(
                "taskkill",
                "/F",
                "/T",
                "/PID",
                str(pid),
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await asyncio.wait_for(killer.wait(), timeout=5)
        elif pgid is not None:
            os.killpg(pgid, signal.SIGKILL)
    except Exception:
        # Best-effort operation; a recoverable failure must not mask the primary result.
        _ = None
    try:
        await asyncio.wait_for(process.wait(), timeout=5)
    except Exception:
        if process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                # Malformed or unavailable input; ignore this recoverable error and continue.
                pass
            try:
                await asyncio.wait_for(process.wait(), timeout=5)
            except Exception:
                # Best-effort operation; a recoverable failure must not mask the primary result.
                _ = None


class BaseScanner(ABC):
    """
    Abstract base class for all security scanners.
    
    All scanner implementations should inherit from this class and implement
    the abstract methods to ensure consistent behavior across scanners.
    """
    
    # Scanner metadata - override in subclasses
    SCANNER_NAME: str = "base"
    SCANNER_TYPE: ScanType = ScanType.SAST
    SUPPORTED_LANGUAGES: List[str] = []
    
    def __init__(self, config: ScanConfig = None):
        """
        Initialize the scanner with configuration.
        
        Args:
            config: Scanner configuration. If None, uses defaults.
        """
        self.config = config or ScanConfig()
        self.logger = logging.getLogger(f"{__name__}.{self.SCANNER_NAME}")
    
    @abstractmethod
    async def scan(self, target: str, scan_id: str, **kwargs) -> List[Finding]:
        """
        Perform a security scan on the target.
        
        Args:
            target: Path to repository or URL to scan
            scan_id: Unique identifier for this scan
            **kwargs: Additional scanner-specific arguments
            
        Returns:
            List of Finding objects discovered during the scan
        """
        pass
    
    @abstractmethod
    async def is_available(self) -> bool:
        """
        Check if the scanner is available and properly configured.
        
        Returns:
            True if scanner is ready to use, False otherwise
        """
        pass
    
    @abstractmethod
    async def get_version(self) -> str:
        """
        Get the version of the scanner tool.
        
        Returns:
            Version string or "unknown" if not available
        """
        pass
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Perform a health check on the scanner.
        
        Returns:
            Dictionary with health status information
        """
        try:
            is_available = await self.is_available()
            version = await self.get_version() if is_available else "N/A"
            
            return {
                "scanner": self.SCANNER_NAME,
                "type": self.SCANNER_TYPE.value,
                "available": is_available,
                "version": version,
                "status": "healthy" if is_available else "unavailable"
            }
        except Exception as e:
            return {
                "scanner": self.SCANNER_NAME,
                "type": self.SCANNER_TYPE.value,
                "available": False,
                "version": "N/A",
                "status": "error",
                "error": str(e)
            }
    
    async def run_with_timeout(
        self,
        coro,
        timeout: int = None,
        error_message: str = "Scan timed out"
    ):
        """
        Run a coroutine with a timeout.
        
        Args:
            coro: Coroutine to run
            timeout: Timeout in seconds (uses config default if None)
            error_message: Message for timeout exception
            
        Returns:
            Result of the coroutine
            
        Raises:
            ScanTimeoutError: If the operation times out
        """
        timeout = timeout or self.config.scan_timeout
        
        try:
            return await asyncio.wait_for(coro, timeout=timeout)
        except asyncio.TimeoutError:
            raise ScanTimeoutError(
                scanner_name=self.SCANNER_NAME,
                timeout_seconds=timeout,
                message=error_message
            )
    
    async def run_command(
        self,
        cmd: List[str],
        cwd: str = None,
        timeout: int = None,
        env: dict | None = None,
    ) -> tuple:
        """
        Run a command asynchronously.
        
        Args:
            cmd: Command and arguments as a list
            cwd: Working directory for the command
            timeout: Timeout in seconds
            env: Extra environment variables merged over the current process
                environment
            
        Returns:
            Tuple of (stdout, stderr, return_code)
        """
        timeout = timeout or self.config.scan_timeout

        # Scanner arguments can carry credentials. Log only the scanner name
        # and argument count; the full command is never written to logs.
        self.logger.debug(
            "Running %s command with %d arguments",
            self.SCANNER_NAME,
            len(cmd),
        )

        process_env = None
        if env:
            process_env = os.environ.copy()
            process_env.update({str(k): str(v) for k, v in env.items()})
        
        process = None
        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=cwd,
                env=process_env,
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
            
            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=timeout
            )
            
            return decode_output(stdout), decode_output(stderr), process.returncode
            
        except asyncio.TimeoutError:
            if process is not None:
                await _terminate_process_tree(process)
            raise ScanTimeoutError(
                scanner_name=self.SCANNER_NAME,
                timeout_seconds=timeout
            )
        except asyncio.CancelledError:
            if process is not None:
                await _terminate_process_tree(process)
            raise
        except OSError as exc:
            detail = getattr(exc, "strerror", None) or type(exc).__name__
            raise ScannerError(
                f"Could not start {self.SCANNER_NAME}: {detail}",
                scanner_name=self.SCANNER_NAME,
            ) from exc

    def normalize_severity(self, raw_severity: str) -> Severity:
        """
        Normalize severity string to Severity enum.
        
        Override in subclasses for scanner-specific mappings.
        
        Args:
            raw_severity: Raw severity string from scanner output
            
        Returns:
            Normalized Severity enum value
        """
        severity_map = {
            "critical": Severity.CRITICAL,
            "high": Severity.HIGH,
            "medium": Severity.MEDIUM,
            "moderate": Severity.MEDIUM,
            "low": Severity.LOW,
            "info": Severity.INFO,
            "informational": Severity.INFO,
            "warning": Severity.MEDIUM,
        }
        
        normalized = str(raw_severity or "").lower().strip()
        return severity_map.get(normalized, Severity.MEDIUM)
    
    def log_scan_start(self, target: str, scan_id: str):
        """Log the start of a scan."""
        self.logger.info("[scan] Starting %s scan [%s] on %s", self.SCANNER_NAME, scan_id, target)
    
    def log_scan_complete(self, scan_id: str, findings_count: int, duration: float):
        """Log the completion of a scan."""
        self.logger.info(
            "[scan] %s scan [%s] completed: %d findings in %.2fs",
            self.SCANNER_NAME,
            scan_id,
            findings_count,
            duration,
        )
    
    def log_scan_error(self, scan_id: str, error: Exception):
        """Log a scan error."""
        self.logger.error(
            "[scan] %s scan [%s] failed: %s",
            self.SCANNER_NAME,
            scan_id,
            error,
        )
