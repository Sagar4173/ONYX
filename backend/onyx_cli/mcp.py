"""ONYX MCP server over stdio.

Implements a dual-era MCP server: modern stateless per-request metadata
(``2026-07-28``) and the legacy ``initialize`` handshake (``2024-11-05``
through ``2025-11-25``), with the ``tools`` capability over newline-delimited
JSON-RPC 2.0. Stdlib only; the gate client remains importable without backend
dependencies.
"""
from __future__ import annotations

import contextlib
import json
import os
import sys
import urllib.parse
from typing import Any, Dict, List, Optional, TextIO

from onyx_cli import __version__
from onyx_cli.cli import CliError, _request_bytes, _request_json

PROTOCOL_VERSIONS = (
    "2024-11-05",
    "2025-03-26",
    "2025-06-18",
    "2025-11-25",
)
LATEST_PROTOCOL_VERSION = PROTOCOL_VERSIONS[-1]
MODERN_PROTOCOL_VERSION = "2026-07-28"
MODERN_PROTOCOL_VERSIONS = (MODERN_PROTOCOL_VERSION,)
LATEST_MODERN_PROTOCOL_VERSION = MODERN_PROTOCOL_VERSION
UNSUPPORTED_PROTOCOL_VERSION = -32022
SERVER_NAME = "onyx"
SERVER_VERSION = __version__
SEVERITIES = ("critical", "high", "medium", "low", "info")

_META_PROTOCOL_VERSION = "io.modelcontextprotocol/protocolVersion"
_META_CLIENT_CAPABILITIES = (
    "io.modelcontextprotocol/clientCapabilities"
)
_META_SERVER_INFO = "io.modelcontextprotocol/serverInfo"

INSTRUCTIONS = (
    "ONYX is a self-hosted security platform. Use onyx_local_scan before "
    "opening a pull request, and the gate tools for server-authoritative "
    "pull-request checks. Findings include severity, rule_id, file, and line."
)


class McpError(Exception):
    def __init__(
        self,
        code: int,
        message: str,
        data: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


class ToolError(Exception):
    """A tool-level failure returned as an isError result."""


def _str_schema(description: str, default: Optional[str] = None) -> Dict[str, Any]:
    schema: Dict[str, Any] = {"type": "string", "description": description}
    if default is not None:
        schema["default"] = default
    return schema


TOOLS: List[Dict[str, Any]] = [
    {
        "name": "onyx_local_scan",
        "title": "Scan a local repository",
        "description": (
            "Run the ONYX local scanner against a repository, an authorized live "
            "target, or both (Repository, Live Application, or Full Security "
            "Assessment mode). Repository mode runs the gate profile (Semgrep, "
            "Bandit, GitLeaks, detect-secrets) by default. Live mode needs "
            "target_url plus authorize_target=true and runs only DAST scanners. "
            "Full Assessment needs a repository path, target_url, and "
            "authorize_target=true. Pass base or staged to scan only changed "
            "files. Returns findings and a pass/fail status."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": _str_schema(
                    "Directory to scan. Defaults to the server working directory.",
                    ".",
                ),
                "mode": {
                    "type": "string",
                    "enum": ["repository", "live", "full_assessment"],
                    "description": (
                        "Scan mode. Defaults to repository, or full_assessment "
                        "when target_url or host_audit is supplied."
                    ),
                },
                "profile": {
                    "type": "string",
                    "enum": ["gate", "full"],
                    "description": (
                        "Scanner profile. gate runs the fixed baseline scanners; "
                        "full enables all local scanners (Lynis requires "
                        "host_audit=true in full_assessment mode)."
                    ),
                    "default": "gate",
                },
                "target_url": _str_schema(
                    "Authorized public http(s) target URL for Live Application "
                    "Scan or Full Security Assessment DAST scanners."
                ),
                "authorize_target": {
                    "type": "boolean",
                    "description": (
                        "Confirm you own target_url or have explicit permission "
                        "to test it. Required for live and full_assessment DAST."
                    ),
                    "default": False,
                },
                "host_audit": {
                    "type": "boolean",
                    "description": (
                        "Allow the Lynis scanner to audit this host "
                        "(full_assessment opt-in)."
                    ),
                    "default": False,
                },
                "base": _str_schema(
                    "Git revision; scans files changed between it and the "
                    "working tree."
                ),
                "staged": {
                    "type": "boolean",
                    "description": "Scan exact staged index contents for commit.",
                    "default": False,
                },
                "fail_on": {
                    "type": "array",
                    "items": {"type": "string", "enum": list(SEVERITIES)},
                    "description": "Severities that make the scan fail.",
                    "default": ["critical", "high"],
                },
                "allow_scan_errors": {
                    "type": "boolean",
                    "description": "Do not fail when a scanner errors.",
                    "default": False,
                },
                "allow_incomplete": {
                    "type": "boolean",
                    "description": (
                        "Allow a pass when selected scanners are unavailable; "
                        "coverage is still reported as incomplete."
                    ),
                    "default": False,
                },
                "auto_install": {
                    "type": "boolean",
                    "description": (
                        "Download missing pinned scanner tools into the ONYX "
                        "cache on first use. Set false to use only existing "
                        "tools and skip missing scanners."
                    ),
                    "default": True,
                },
            },
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Scan a repository or authorized target",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
    },
    {
        "name": "onyx_local_fix",
        "title": "Propose a local fix",
        "description": (
            "Run the gate profile, select one finding, and ask the bounded "
            "fix-agent for a validated patch. Dry-run by default. Set apply "
            "to write the patch and re-scan the file; the original bytes are "
            "restored when verification fails. Optionally run the detected "
            "repository test command after the re-scan; tests execute "
            "repository code with ONYX and provider credentials removed. "
            "Use the CLI for a custom test command."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": _str_schema(
                    "Directory to scan. Defaults to the server working directory.",
                    ".",
                ),
                "rule_id": _str_schema(
                    "Rule ID from a local scan finding, for example B101."
                ),
                "file": _str_schema(
                    "Finding file relative to the scan root."
                ),
                "line": {
                    "type": "integer",
                    "minimum": 1,
                    "description": (
                        "Finding line when the rule matches more than once."
                    ),
                },
                "apply": {
                    "type": "boolean",
                    "description": (
                        "Write the validated patch and verify it with a re-scan."
                    ),
                    "default": False,
                },
                "base": _str_schema(
                    "Git revision; scans files changed between it and the "
                    "working tree."
                ),
                "staged": {
                    "type": "boolean",
                    "description": "Scan exact staged index contents for commit.",
                    "default": False,
                },
                "run_tests": {
                    "type": "boolean",
                    "description": (
                        "After a successful re-scan, run the detected "
                        "repository test command. Requires apply."
                    ),
                    "default": False,
                },
                "test_timeout": {
                    "type": "integer",
                    "minimum": 1,
                    "description": (
                        "Bounded seconds for the test command (default: 300)."
                    ),
                    "default": 300,
                },
                "auto_install": {
                    "type": "boolean",
                    "description": (
                        "Download missing pinned scanner tools into the ONYX "
                        "cache on first use. Set false to use only existing "
                        "tools and skip missing scanners."
                    ),
                    "default": True,
                },
            },
            "required": ["rule_id", "file"],
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Propose a local fix",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
    },
    {
        "name": "onyx_list_projects",
        "title": "List ONYX projects",
        "description": "List projects accessible to the configured API token.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 100,
                    "default": 50,
                },
                "skip": {"type": "integer", "minimum": 0, "default": 0},
            },
            "additionalProperties": False,
        },
        "annotations": {
            "title": "List ONYX projects",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "onyx_list_reports",
        "title": "List scan reports",
        "description": (
            "List scan reports accessible to the configured API token, "
            "newest first."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": _str_schema("Filter by project ID."),
                "status": {
                    "type": "string",
                    "description": "Filter by scan status.",
                    "enum": [
                        "pending",
                        "queued",
                        "running",
                        "completed",
                        "failed",
                        "cancelled",
                        "timeout",
                    ],
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 1000,
                    "default": 20,
                },
                "skip": {"type": "integer", "minimum": 0, "default": 0},
            },
            "additionalProperties": False,
        },
        "annotations": {
            "title": "List scan reports",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "onyx_get_report",
        "title": "Read a scan report",
        "description": "Read one scan report, including its findings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "report_id": _str_schema("Scan report ID."),
            },
            "required": ["report_id"],
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Read a scan report",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "onyx_create_gate",
        "title": "Create a pull-request gate",
        "description": (
            "Create an ONYX PR security gate run. The server clones both "
            "commits, scans changed files, and compares findings. Poll with "
            "onyx_get_gate."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "repository_url": _str_schema("Base repository clone URL."),
                "base_sha": _str_schema("Base commit SHA."),
                "head_sha": _str_schema("Head commit SHA."),
                "head_repository_url": _str_schema(
                    "Fork clone URL for cross-repository pull requests."
                ),
                "fail_on_new": {
                    "type": "array",
                    "items": {"type": "string", "enum": list(SEVERITIES)},
                    "description": "Severities that block the gate.",
                },
            },
            "required": ["repository_url", "base_sha", "head_sha"],
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Create a pull-request gate",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        },
    },
    {
        "name": "onyx_get_gate",
        "title": "Read a gate run",
        "description": "Read the current state and findings of a gate run.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "gate_id": _str_schema("Gate run ID."),
            },
            "required": ["gate_id"],
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Read a gate run",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "onyx_gate_sarif",
        "title": "Download gate SARIF",
        "description": (
            "Download the SARIF 2.1.0 document for a completed gate run."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "gate_id": _str_schema("Gate run ID."),
            },
            "required": ["gate_id"],
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Download gate SARIF",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
]


def _error_response(
    request_id: Any,
    code: int,
    message: str,
    data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    error: Dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": error,
    }


def _result_response(request_id: Any, result: Any) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _server_info() -> Dict[str, Any]:
    return {
        "name": SERVER_NAME,
        "title": "ONYX Security",
        "version": SERVER_VERSION,
    }


def _modern_result(
    result: Dict[str, Any],
    *,
    ttl_ms: Optional[int] = None,
    cache_scope: Optional[str] = None,
) -> Dict[str, Any]:
    modern = dict(result)
    meta = modern.get("_meta")
    meta = dict(meta) if isinstance(meta, dict) else {}
    meta[_META_SERVER_INFO] = _server_info()
    modern["_meta"] = meta
    modern["resultType"] = "complete"
    if ttl_ms is not None:
        modern["ttlMs"] = ttl_ms
    if cache_scope is not None:
        modern["cacheScope"] = cache_scope
    return modern


class McpServer:
    def __init__(
        self,
        api_url: Optional[str] = None,
        token: Optional[str] = None,
        stdin: Optional[TextIO] = None,
        stdout: Optional[TextIO] = None,
        stderr: Optional[TextIO] = None,
        local_fix=None,
    ):
        self.api_url = (api_url or os.environ.get("ONYX_API_URL") or "").rstrip("/")
        self.token = token or os.environ.get("ONYX_API_TOKEN") or ""
        self.stdin = stdin or sys.stdin
        self.stdout = stdout or sys.stdout
        self.stderr = stderr or sys.stderr
        self.local_fix = local_fix
        self.initialized = False

    # -- protocol ---------------------------------------------------------
    def serve(self) -> int:
        for line in self.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                self._write(_error_response(None, -32700, "Parse error"))
                continue
            response = self.handle(message)
            if response is not None:
                self._write(response)
        return 0

    def handle(self, message: Any) -> Any:
        if isinstance(message, list):
            if not message:
                return _error_response(None, -32600, "Invalid Request")
            responses = [
                response
                for response in (self._handle_one(item) for item in message)
                if response is not None
            ]
            return responses or None
        return self._handle_one(message)

    def _handle_one(self, message: Any) -> Optional[Dict[str, Any]]:
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return _error_response(
                message.get("id") if isinstance(message, dict) else None,
                -32600,
                "Invalid Request",
            )
        method = message.get("method")
        if not isinstance(method, str):
            return _error_response(message.get("id"), -32600, "Invalid Request")
        is_notification = "id" not in message
        request_id = message.get("id")
        params = message.get("params") or {}
        if not isinstance(params, dict):
            params = {}
        modern = self._is_modern_request(method, params)

        try:
            if modern and not is_notification:
                self._validate_modern_request(params)
            if method == "initialize":
                result = self._initialize(params)
                self.initialized = True
            elif method in ("notifications/initialized", "initialized"):
                return None
            elif modern:
                result = self._dispatch_modern(method, params)
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": self._available_tools()}
            elif method == "tools/call":
                result = self._tools_call(params)
            elif method == "resources/list":
                result = {"resources": []}
            elif method == "prompts/list":
                result = {"prompts": []}
            elif method == "logging/setLevel":
                result = {}
            else:
                if is_notification:
                    return None
                raise McpError(-32601, "Method not found")
        except McpError as exc:
            if is_notification:
                return None
            return _error_response(
                request_id, exc.code, exc.message, exc.data
            )
        except Exception as exc:  # pragma: no cover - defensive
            print(f"ONYX MCP internal error: {exc}", file=self.stderr)
            if is_notification:
                return None
            return _error_response(request_id, -32603, "Internal error")

        if is_notification:
            return None
        return _result_response(request_id, result)

    def _is_modern_request(self, method: str, params: Dict[str, Any]) -> bool:
        if method == "initialize":
            return False
        if method == "server/discover":
            return True
        meta = params.get("_meta")
        if not isinstance(meta, dict):
            return False
        return any(
            isinstance(key, str)
            and key.startswith("io.modelcontextprotocol/")
            for key in meta
        )

    def _validate_modern_request(self, params: Dict[str, Any]) -> str:
        meta = params.get("_meta")
        if not isinstance(meta, dict):
            raise McpError(
                -32602, "Invalid params: _meta object is required"
            )
        version = meta.get(_META_PROTOCOL_VERSION)
        capabilities = meta.get(_META_CLIENT_CAPABILITIES)
        if not isinstance(version, str) or not version:
            raise McpError(
                -32602,
                "Invalid params: missing required "
                f"_meta.{_META_PROTOCOL_VERSION}",
            )
        if not isinstance(capabilities, dict):
            raise McpError(
                -32602,
                "Invalid params: missing required "
                f"_meta.{_META_CLIENT_CAPABILITIES}",
            )
        if version not in MODERN_PROTOCOL_VERSIONS:
            raise McpError(
                UNSUPPORTED_PROTOCOL_VERSION,
                "Unsupported protocol version",
                {
                    "supported": list(MODERN_PROTOCOL_VERSIONS),
                    "requested": version,
                },
            )
        return version

    def _dispatch_modern(
        self, method: str, params: Dict[str, Any]
    ) -> Dict[str, Any]:
        if method == "server/discover":
            return _modern_result(
                {
                    "supportedVersions": list(
                        MODERN_PROTOCOL_VERSIONS
                    ),
                    "capabilities": {"tools": {}},
                    "instructions": INSTRUCTIONS,
                },
                ttl_ms=3600000,
                cache_scope="public",
            )
        if method == "tools/list":
            return _modern_result(
                {"tools": self._available_tools()},
                ttl_ms=0,
                cache_scope="private",
            )
        if method == "tools/call":
            return _modern_result(self._tools_call(params))
        if method == "resources/list":
            return _modern_result(
                {"resources": []},
                ttl_ms=0,
                cache_scope="private",
            )
        if method == "prompts/list":
            return _modern_result(
                {"prompts": []},
                ttl_ms=0,
                cache_scope="private",
            )
        raise McpError(-32601, "Method not found")

    def _available_tools(self) -> List[Dict[str, Any]]:
        return [
            tool
            for tool in TOOLS
            if self.local_fix is not None or tool["name"] != "onyx_local_fix"
        ]

    def _initialize(self, params: Dict[str, Any]) -> Dict[str, Any]:
        requested = params.get("protocolVersion")
        version = (
            requested
            if requested in PROTOCOL_VERSIONS
            else LATEST_PROTOCOL_VERSION
        )
        return {
            "protocolVersion": version,
            "capabilities": {"tools": {}},
            "serverInfo": {
                "name": SERVER_NAME,
                "title": "ONYX Security",
                "version": SERVER_VERSION,
            },
            "instructions": INSTRUCTIONS,
        }

    def _tools_call(self, params: Dict[str, Any]) -> Dict[str, Any]:
        name = params.get("name")
        if not isinstance(name, str) or not name:
            raise McpError(-32602, "Invalid params: tool name is required")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            raise McpError(-32602, "Invalid params: arguments must be an object")
        if name not in {tool["name"] for tool in TOOLS}:
            raise McpError(-32602, f"Unknown tool: {name}")

        try:
            with contextlib.redirect_stdout(self.stderr):
                value = self._dispatch_tool(name, arguments)
        except ToolError as exc:
            return {
                "content": [{"type": "text", "text": str(exc)}],
                "isError": True,
            }
        except CliError as exc:
            return {
                "content": [{"type": "text", "text": str(exc)}],
                "isError": True,
            }
        except Exception as exc:
            print(f"ONYX MCP tool {name} failed: {exc}", file=self.stderr)
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"Tool {name} failed unexpectedly",
                    }
                ],
                "isError": True,
            }

        text = value if isinstance(value, str) else json.dumps(value, indent=2)
        result: Dict[str, Any] = {
            "content": [{"type": "text", "text": text}],
            "isError": False,
        }
        if isinstance(value, dict):
            result["structuredContent"] = value
        return result

    def _dispatch_tool(self, name: str, arguments: Dict[str, Any]) -> Any:
        if name == "onyx_local_scan":
            return self._tool_local_scan(arguments)
        if name == "onyx_local_fix":
            return self._tool_local_fix(arguments)
        if name == "onyx_list_projects":
            return self._tool_list_projects(arguments)
        if name == "onyx_list_reports":
            return self._tool_list_reports(arguments)
        if name == "onyx_get_report":
            return self._tool_get_report(arguments)
        if name == "onyx_create_gate":
            return self._tool_create_gate(arguments)
        if name == "onyx_get_gate":
            return self._tool_get_gate(arguments)
        if name == "onyx_gate_sarif":
            return self._tool_gate_sarif(arguments)
        raise McpError(-32602, f"Unknown tool: {name}")

    # -- tools ------------------------------------------------------------
    def _tool_local_scan(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        try:
            from onyx_cli.scan import (
                LocalScanError,
                parse_fail_on,
                run_local_scan,
            )
        except ImportError as exc:
            raise ToolError(
                "Local scanning dependencies are unavailable. Reinstall the ONYX CLI."
            ) from exc

        raw_fail_on = arguments.get("fail_on")
        if isinstance(raw_fail_on, list):
            fail_on_value = (
                ",".join(str(item) for item in raw_fail_on)
                if raw_fail_on
                else "none"
            )
        elif isinstance(raw_fail_on, str):
            fail_on_value = raw_fail_on
        else:
            fail_on_value = None

        try:
            result = run_local_scan(
                path=arguments.get("path") or ".",
                base=arguments.get("base"),
                staged=bool(arguments.get("staged", False)),
                fail_on=parse_fail_on(fail_on_value),
                fail_on_scan_error=not bool(
                    arguments.get("allow_scan_errors", False)
                ),
                profile=arguments.get("profile") or "gate",
                target_url=arguments.get("target_url"),
                host_audit=bool(arguments.get("host_audit", False)),
                auto_install=bool(arguments.get("auto_install", True)),
                mode=arguments.get("mode"),
                authorize_target=bool(
                    arguments.get("authorize_target", False)
                ),
                allow_incomplete=bool(
                    arguments.get("allow_incomplete", False)
                ),
            )
        except LocalScanError as exc:
            raise ToolError(str(exc)) from exc
        payload = result.as_dict()
        payload["exit_code"] = result.exit_code
        return payload

    def _tool_local_fix(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        if self.local_fix is None:
            raise ToolError("Local fixing requires ONYX MCP from a configured backend checkout.")
        run_local_fix, LocalFixError = self.local_fix()

        rule_id = arguments.get("rule_id")
        file_path = arguments.get("file")
        if not isinstance(rule_id, str) or not rule_id.strip():
            raise ToolError("rule_id is required")
        if not isinstance(file_path, str) or not file_path.strip():
            raise ToolError("file is required")
        line = arguments.get("line")
        if line is not None:
            try:
                line = int(line)
            except (TypeError, ValueError) as exc:
                raise ToolError("line must be an integer") from exc
            if line < 1:
                raise ToolError("line must be at least 1")

        test_command = arguments.get("test_command")
        if test_command is not None:
            raise ToolError(
                "test_command is CLI-only; use run_tests or configure a "
                "test script in the repository"
            )
        test_timeout = arguments.get("test_timeout", 300)
        try:
            test_timeout = int(test_timeout)
        except (TypeError, ValueError) as exc:
            raise ToolError("test_timeout must be an integer") from exc
        if test_timeout < 1:
            raise ToolError("test_timeout must be at least 1")

        try:
            result = run_local_fix(
                path=arguments.get("path") or ".",
                rule_id=rule_id,
                file_path=file_path,
                line=line,
                apply=bool(arguments.get("apply", False)),
                base=arguments.get("base"),
                staged=bool(arguments.get("staged", False)),
                run_tests=bool(arguments.get("run_tests", False)),
                test_timeout=test_timeout,
                auto_install=bool(arguments.get("auto_install", True)),
            )
        except LocalFixError as exc:
            raise ToolError(str(exc)) from exc
        return result.as_dict()

    def _api_request(
        self,
        method: str,
        path: str,
        payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if not self.api_url:
            raise ToolError(
                "ONYX API URL is not configured. Set ONYX_API_URL or pass "
                "--api-url when starting the MCP server."
            )
        if not self.token:
            raise ToolError(
                "ONYX API token is not configured. Set ONYX_API_TOKEN or pass "
                "--token when starting the MCP server."
            )
        try:
            _, body = _request_json(
                method,
                f"{self.api_url}{path}",
                self.token,
                payload,
                timeout=60,
            )
        except CliError as exc:
            raise ToolError(str(exc)) from exc
        return body

    def _tool_list_projects(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        limit = max(1, min(int(arguments.get("limit", 50)), 100))
        skip = max(0, int(arguments.get("skip", 0)))
        return self._api_request(
            "GET", f"/api/projects/?limit={limit}&skip={skip}"
        )

    def _tool_list_reports(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        query: Dict[str, Any] = {
            "limit": arguments.get("limit", 20),
            "skip": arguments.get("skip", 0),
        }
        if arguments.get("project_id"):
            query["project_id"] = arguments["project_id"]
        if arguments.get("status"):
            query["status"] = arguments["status"]
        return self._api_request(
            "GET", f"/api/reports/?{urllib.parse.urlencode(query)}"
        )

    def _tool_get_report(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        report_id = arguments.get("report_id")
        if not report_id:
            raise ToolError("report_id is required")
        safe = urllib.parse.quote(str(report_id), safe="")
        return self._api_request("GET", f"/api/reports/{safe}")

    def _tool_create_gate(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            key: arguments[key]
            for key in (
                "repository_url",
                "base_sha",
                "head_sha",
                "head_repository_url",
            )
            if arguments.get(key)
        }
        for key in ("repository_url", "base_sha", "head_sha"):
            if not payload.get(key):
                raise ToolError(f"{key} is required")
        fail_on_new = arguments.get("fail_on_new")
        if fail_on_new:
            if not isinstance(fail_on_new, list):
                raise ToolError("fail_on_new must be an array of severities")
            payload["policy"] = {"fail_on_new": fail_on_new}
        return self._api_request("POST", "/api/ci/gate", payload)

    def _tool_get_gate(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        gate_id = arguments.get("gate_id")
        if not gate_id:
            raise ToolError("gate_id is required")
        safe = urllib.parse.quote(str(gate_id), safe="")
        return self._api_request("GET", f"/api/ci/gate/{safe}")

    def _tool_gate_sarif(self, arguments: Dict[str, Any]) -> Any:
        gate_id = arguments.get("gate_id")
        if not gate_id:
            raise ToolError("gate_id is required")
        if not self.api_url:
            raise ToolError(
                "ONYX API URL is not configured. Set ONYX_API_URL or pass "
                "--api-url when starting the MCP server."
            )
        if not self.token:
            raise ToolError(
                "ONYX API token is not configured. Set ONYX_API_TOKEN or pass "
                "--token when starting the MCP server."
            )
        safe = urllib.parse.quote(str(gate_id), safe="")
        try:
            content = _request_bytes(
                f"{self.api_url}/api/ci/gate/{safe}/sarif",
                self.token,
                timeout=60,
            )
        except CliError as exc:
            raise ToolError(str(exc)) from exc
        try:
            return json.loads(content.decode("utf-8", errors="replace"))
        except json.JSONDecodeError:
            return content.decode("utf-8", errors="replace")

    # -- io ---------------------------------------------------------------
    def _write(self, payload: Any) -> None:
        self.stdout.write(
            json.dumps(payload, separators=(",", ":"), ensure_ascii=False) + "\n"
        )
        self.stdout.flush()


def run_mcp_command(args: Any, *, local_fix=None) -> int:
    server = McpServer(
        api_url=getattr(args, "api_url", None),
        token=getattr(args, "token", None),
        local_fix=local_fix,
    )
    try:
        return server.serve()
    except KeyboardInterrupt:
        return 0
