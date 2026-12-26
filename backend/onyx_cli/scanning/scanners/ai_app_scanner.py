"""Deterministic AI application security scanner.

Finds security problems in AI applications themselves: prompt construction,
model output handling, provider configuration, and MCP server manifests. The
scanner is pure Python and never calls a model provider.
"""

from __future__ import annotations

import ast
import asyncio
import hashlib
import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple

from ..base.config import ScanConfig
from ..base.models import Finding, ScanType, Severity
from .base_scanner import BaseScanner

logger = logging.getLogger(__name__)

_VERSION = "1.0.0"
_MAX_FILE_BYTES = 1_000_000
_MAX_FILES = 5_000
_MAX_FINDINGS = 500

_EXCLUDED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "__pycache__",
    "node_modules",
    "bower_components",
    "vendor",
    "venv",
    ".venv",
    "env",
    ".env",
    "site-packages",
    "dist",
    "build",
    "target",
    "coverage",
    ".next",
    ".nuxt",
}

_PYTHON_SUFFIXES = {".py"}
_JS_SUFFIXES = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}
_MCP_CONFIG_NAMES = {
    ".mcp.json",
    "mcp.json",
    "mcp_config.json",
    "claude_desktop_config.json",
    "mcp.yaml",
    "mcp.yml",
    ".mcp.yaml",
    ".mcp.yml",
}
_MCP_CONFIG_PATHS = {
    (".vscode", "mcp.json"),
    (".vscode", "mcp.yaml"),
    (".vscode", "mcp.yml"),
    (".cursor", "mcp.json"),
    (".cursor", "mcp.yaml"),
    (".cursor", "mcp.yml"),
}

_SHELL_COMMANDS = {
    "bash",
    "sh",
    "zsh",
    "dash",
    "ksh",
    "cmd",
    "cmd.exe",
    "powershell",
    "powershell.exe",
    "pwsh",
    "pwsh.exe",
}
_SHELL_DANGER = re.compile(
    r"(?:curl|wget)[^;\n|]*\|\s*(?:ba|z|da|k)?sh\b"
    r"|rm\s+-rf\b"
    r"|chmod\s+777\b"
    r"|:\(\)\s*\{",
    re.IGNORECASE,
)

_PACKAGE_COMMANDS = {"npx", "uvx", "pipx", "bunx", "pnpm", "yarn"}
_PACKAGE_SUBCOMMANDS = {"run", "install", "exec", "dlx"}
_URL_KEYS = {"url", "serverurl", "server_url", "endpoint", "baseurl", "base_url"}
_AUTO_APPROVE_KEYS = {
    "autoapprove",
    "auto_approve",
    "alwaysallow",
    "always_allow",
    "dangerouslyskippermissions",
    "dangerously_skip_permissions",
    "bypasspermissions",
    "bypass_permissions",
}
_BROAD_PATH_KEYS = {
    "cwd",
    "root",
    "roots",
    "path",
    "directory",
    "workingdirectory",
    "working_directory",
}
_SECRET_ENV_HINTS = (
    "token",
    "api_key",
    "apikey",
    "api-key",
    "secret",
    "password",
    "authorization",
    "bearer",
    "access_key",
    "access-token",
    "client_secret",
    "private_key",
)
_PLACEHOLDER_MARKERS = (
    "${",
    "{{",
    "<",
    "changeme",
    "example",
    "your_",
    "your-",
    "placeholder",
    "***",
)
_PROVIDER_KEY = re.compile(
    r"(?:sk-(?:ant-)?[A-Za-z0-9_-]{16,}"
    r"|gsk_[A-Za-z0-9]{20,}"
    r"|xai-[A-Za-z0-9]{20,}"
    r"|AIza[0-9A-Za-z_-]{20,}"
    r"|ghp_[A-Za-z0-9]{20,}"
    r"|github_pat_[A-Za-z0-9_]{20,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|xox[baprs]-[A-Za-z0-9-]{10,})"
)
_UNTRUSTED_NAME = re.compile(
    r"(?:request|user_?input|user_?query|query|payload|request_body"
    r"|body_params|retrieved|tool_output|tool_result|file_content"
    r"|uploaded|untrusted|webhook|form_data)",
    re.IGNORECASE,
)
_JS_MODEL_OUTPUT = re.compile(
    r"\b(?:response|completion|llmOutput|modelOutput|generated"
    r"|outputText|choices)\b",
    re.IGNORECASE,
)
_JS_UNTRUSTED = re.compile(
    r"\b(?:request|userInput|userQuery|query|payload|retrieved"
    r"|toolOutput|toolResult|fileContent|uploaded|untrusted)\b",
    re.IGNORECASE,
)
_JS_LLM_MARKERS = re.compile(
    r"(?:openai|anthropic|groq|litellm|langchain|chat\.completions"
    r"|completions\.create|messages\s*:|generateContent|\.invoke\("
    r"|\.generate\()",
    re.IGNORECASE,
)
_JS_SAFE_HTML = re.compile(
    r"(?:DOMPurify|sanitize|escapeHtml|escape\()",
    re.IGNORECASE,
)
_MODEL_OUTPUT_NAME = re.compile(
    r"(?:response|completion|llm_?output|model_?output|generated"
    r"|output_text|choices)",
    re.IGNORECASE,
)
_SENSITIVE_LOG_NAME = re.compile(
    r"(?:prompt|completion|response|llm_?output|model_?output"
    r"|generated|output_text)",
    re.IGNORECASE,
)
_LLM_CALL_MARKERS = {
    "openai",
    "anthropic",
    "groq",
    "litellm",
    "langchain",
    "llama_index",
    "ollama",
    "vertexai",
    "genai",
    "completions",
    "responses",
    "messages",
    "chat",
    "llm",
    "chain",
}
_LLM_METHOD_MARKERS = {
    "create",
    "complete",
    "completion",
    "generate",
    "invoke",
    "predict",
    "chat",
    "ask",
    "messages",
    "completions",
    "run",
    "call",
}


class AIAppScanner(BaseScanner):
    """Scan AI application code and MCP configuration for LLM-era risks."""

    SCANNER_NAME = "ai-app"
    SCANNER_TYPE = ScanType.SAST
    SUPPORTED_LANGUAGES = ["python", "javascript", "typescript", "json", "yaml"]
    VERSION = _VERSION

    def __init__(self, config: ScanConfig = None):
        super().__init__(config)
        self._seen: Set[Tuple[str, str, int]] = set()

    async def scan(self, target: str, scan_id: str, **kwargs) -> List[Finding]:
        root = Path(target)
        if not root.exists():
            raise FileNotFoundError(f"Scan target does not exist: {target}")
        return await asyncio.to_thread(self._scan_sync, root)

    async def is_available(self) -> bool:
        return True

    async def get_version(self) -> str:
        return _VERSION

    def _scan_sync(self, root: Path) -> List[Finding]:
        self._seen = set()
        findings: List[Finding] = []
        scanned = 0
        for path in self._iter_files(root):
            if len(findings) >= _MAX_FINDINGS:
                break
            relative = path.relative_to(root).as_posix()
            text = self._read_text(path)
            if text is None:
                continue
            scanned += 1
            if self._is_mcp_config(path):
                self._scan_mcp_config(relative, text, findings)
            if path.suffix in _PYTHON_SUFFIXES:
                self._scan_python(relative, text, findings)
            elif path.suffix in _JS_SUFFIXES:
                self._scan_javascript(relative, text, findings)
        self.logger.debug("AI app scanner read %s files", scanned)
        return findings

    def _iter_files(self, root: Path) -> Iterator[Path]:
        if root.is_file():
            if root.suffix in _PYTHON_SUFFIXES | _JS_SUFFIXES or (
                root.name in _MCP_CONFIG_NAMES
            ):
                yield root
            return

        count = 0
        for current, dirnames, filenames in _walk(root):
            dirnames[:] = sorted(
                name for name in dirnames if name not in _EXCLUDED_DIRS
            )
            for filename in sorted(filenames):
                if count >= _MAX_FILES:
                    return
                path = current / filename
                if path.is_symlink() or not path.is_file():
                    continue
                if not self._wanted_file(path, current, root):
                    continue
                count += 1
                yield path

    def _wanted_file(self, path: Path, current: Path, root: Path) -> bool:
        if path.suffix in _PYTHON_SUFFIXES | _JS_SUFFIXES:
            return True
        if path.name in _MCP_CONFIG_NAMES:
            return True
        try:
            relative = path.relative_to(root)
        except ValueError:
            return False
        return (
            len(relative.parts) >= 2
            and relative.parts[-2:] in _MCP_CONFIG_PATHS
        )

    def _is_mcp_config(self, path: Path) -> bool:
        if path.name in _MCP_CONFIG_NAMES:
            return True
        return any(
            path.name == name and path.parent.name == directory
            for directory, name in _MCP_CONFIG_PATHS
        )

    @staticmethod
    def _read_text(path: Path) -> Optional[str]:
        try:
            if path.stat().st_size > _MAX_FILE_BYTES:
                return None
            data = path.read_bytes()
        except OSError:
            return None
        if b"\x00" in data:
            return None
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            return None

    def _scan_python(
        self, relative: str, text: str, findings: List[Finding]
    ) -> None:
        try:
            tree = ast.parse(text)
        except SyntaxError:
            return

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            parts = _call_parts(node.func)
            if not parts:
                continue
            self._check_prompt_injection(relative, node, parts, findings)
            self._check_unsafe_output(relative, node, parts, findings)
            self._check_remote_model_load(relative, node, parts, findings)
            self._check_trust_remote_code(relative, node, findings)
            self._check_sensitive_logging(relative, node, parts, findings)
            self._check_provider_key(relative, node, parts, findings)

    def _check_prompt_injection(
        self,
        relative: str,
        node: ast.Call,
        parts: List[str],
        findings: List[Finding],
    ) -> None:
        if not _is_llm_call(parts):
            return
        for child in ast.walk(node):
            if isinstance(child, ast.JoinedStr):
                evidence = child
            elif (
                isinstance(child, ast.Call)
                and _call_parts(child.func)[-1:] == ["format"]
            ):
                evidence = child
            elif isinstance(child, ast.BinOp) and isinstance(child.op, ast.Add):
                evidence = child
            else:
                continue
            names = _names_matching(evidence, _UNTRUSTED_NAME)
            if not names:
                continue
            name = sorted(names)[0]
            self._add(
                findings,
                relative,
                evidence.lineno,
                rule_id="AI-LLM01-PROMPT-INJECTION",
                title="Untrusted input is interpolated into an LLM prompt",
                description=(
                    f"Input from '{name}' is placed directly in a prompt sent "
                    "to a model. An attacker can add instructions that "
                    "override the application's intent."
                ),
                severity=Severity.MEDIUM,
                confidence="medium",
                recommendation=(
                    "Delimit untrusted content as data, screen it with a "
                    "prompt-injection filter, and keep instructions in a "
                    "separate trusted message."
                ),
                evidence=ast.unparse(evidence)[:300],
                owasp="LLM01",
            )

    def _check_unsafe_output(
        self,
        relative: str,
        node: ast.Call,
        parts: List[str],
        findings: List[Finding],
    ) -> None:
        joined = ".".join(parts).lower()
        last = parts[-1].lower()
        is_eval = last in {"eval", "exec"} and len(parts) <= 2
        is_system = joined in {"os.system", "os.popen"} or (
            last in {"system", "popen"} and parts[0].lower() == "os"
        )
        is_shell = (
            parts[0].lower() == "subprocess"
            and last in {"run", "call", "popen", "check_output", "check_call"}
            and _keyword_true(node, "shell")
        )
        is_sql = last in {"execute", "executemany", "executescript"}
        if not (is_eval or is_system or is_shell or is_sql):
            return

        if is_sql:
            if not node.args:
                return
            names = _names_matching(node.args[0], _MODEL_OUTPUT_NAME)
            if not names:
                return
            name = sorted(names)[0]
            self._add(
                findings,
                relative,
                node.lineno,
                rule_id="AI-LLM02-UNSAFE-OUTPUT",
                title="Model output is interpolated into a SQL statement",
                description=(
                    f"Model output from '{name}' is embedded in a SQL "
                    "statement. A manipulated completion can alter the query "
                    "and read or modify data outside the intended scope."
                ),
                severity=Severity.HIGH,
                confidence="medium",
                recommendation=(
                    "Bind model output as a query parameter and never "
                    "interpolate it into SQL text."
                ),
                evidence=ast.unparse(node)[:300],
                owasp="LLM02",
                cwe="CWE-89",
            )
            return

        for arg in node.args:
            names = _names_matching(arg, _MODEL_OUTPUT_NAME)
            if not names:
                continue
            name = sorted(names)[0]
            cwe = "CWE-95" if is_eval else "CWE-78"
            self._add(
                findings,
                relative,
                node.lineno,
                rule_id="AI-LLM02-UNSAFE-OUTPUT",
                title="Model output is passed to a dangerous sink",
                description=(
                    f"Model output from '{name}' reaches a code or shell "
                    "execution sink. A manipulated completion can execute "
                    "arbitrary code on the host."
                ),
                severity=Severity.HIGH,
                confidence="medium",
                recommendation=(
                    "Treat model output as untrusted text. Parse it with a "
                    "strict schema and never pass it to eval, exec, or a "
                    "shell without an allowlist."
                ),
                evidence=ast.unparse(node)[:300],
                owasp="LLM02",
                cwe=cwe,
            )
            return

    def _check_remote_model_load(
        self,
        relative: str,
        node: ast.Call,
        parts: List[str],
        findings: List[Finding],
    ) -> None:
        joined = ".".join(parts).lower()
        if not (
            "from_pretrained" in joined
            or "load_model" in joined
            or "load_checkpoint" in joined
        ):
            return
        values = [*node.args, *(keyword.value for keyword in node.keywords)]
        for value in values:
            if not isinstance(value, ast.Constant) or not isinstance(
                value.value, str
            ):
                continue
            if not value.value.lower().startswith("http://"):
                continue
            self._add(
                findings,
                relative,
                node.lineno,
                rule_id="AI-LLM05-REMOTE-MODEL-HTTP",
                title="Model is loaded from a plaintext HTTP URL",
                description=(
                    "A model or checkpoint is downloaded over plain HTTP. "
                    "An attacker on the network can replace the weights or "
                    "code that the application loads."
                ),
                severity=Severity.MEDIUM,
                confidence="high",
                recommendation=(
                    "Load models over HTTPS from a pinned, trusted source and "
                    "verify checksums."
                ),
                evidence=value.value[:300],
                owasp="LLM05",
            )
            return

    def _check_trust_remote_code(
        self,
        relative: str,
        node: ast.Call,
        findings: List[Finding],
    ) -> None:
        for keyword in node.keywords:
            if keyword.arg != "trust_remote_code":
                continue
            if not (
                isinstance(keyword.value, ast.Constant)
                and keyword.value.value is True
            ):
                continue
            self._add(
                findings,
                relative,
                node.lineno,
                rule_id="AI-LLM05-TRUST-REMOTE-CODE",
                title="Model loading enables arbitrary remote code",
                description=(
                    "trust_remote_code=True executes Python shipped with the "
                    "model repository on the host."
                ),
                severity=Severity.HIGH,
                confidence="high",
                recommendation=(
                    "Vendor and review the model code, or load a model that "
                    "does not require remote code execution."
                ),
                evidence="trust_remote_code=True",
                owasp="LLM05",
            )
            return

    def _check_sensitive_logging(
        self,
        relative: str,
        node: ast.Call,
        parts: List[str],
        findings: List[Finding],
    ) -> None:
        if len(parts) < 2:
            return
        owner_parts = [part.lower() for part in parts[:-1]]
        method = parts[-1].lower()
        if not any(
            part in {"logger", "logging", "log"} or part.endswith("logger")
            for part in owner_parts
        ):
            return
        if method not in {"debug", "info"}:
            return
        for arg in node.args:
            names = _names_matching(arg, _SENSITIVE_LOG_NAME)
            if not names:
                continue
            name = sorted(names)[0]
            self._add(
                findings,
                relative,
                node.lineno,
                rule_id="AI-LLM06-SENSITIVE-LOGGING",
                title="Prompt or completion content is written to logs",
                description=(
                    f"'{name}' is logged at {method} level. Prompts and "
                    "completions frequently contain secrets, personal data, "
                    "or attacker-controlled content that persists in logs."
                ),
                severity=Severity.MEDIUM,
                confidence="medium",
                recommendation=(
                    "Log metadata such as token counts and model names only. "
                    "Redact or omit prompt and completion text."
                ),
                evidence=ast.unparse(node)[:300],
                owasp="LLM06",
                cwe="CWE-532",
            )
            return

    def _check_provider_key(
        self,
        relative: str,
        node: ast.Call,
        parts: List[str],
        findings: List[Finding],
    ) -> None:
        joined = ".".join(parts).lower()
        if not any(
            marker in joined
            for marker in {"openai", "anthropic", "groq", "azureopenai", "genai"}
        ):
            return
        for keyword in node.keywords:
            if keyword.arg not in {"api_key", "apikey", "token"}:
                continue
            value = keyword.value
            if not (
                isinstance(value, ast.Constant)
                and isinstance(value.value, str)
                and _PROVIDER_KEY.search(value.value)
            ):
                continue
            self._add(
                findings,
                relative,
                node.lineno,
                rule_id="AI-LLM06-HARDCODED-KEY",
                title="Provider API key is hard-coded in source",
                description=(
                    "A model provider credential is embedded in the client "
                    "constructor. Source code is copied, logged, and shared "
                    "far beyond the runtime environment."
                ),
                severity=Severity.HIGH,
                confidence="high",
                recommendation=(
                    "Load the key from the environment or a secret manager "
                    "and rotate the exposed credential."
                ),
                evidence=f"{keyword.arg}=<redacted>",
                owasp="LLM06",
                cwe="CWE-798",
            )
            return

    def _scan_javascript(
        self, relative: str, text: str, findings: List[Finding]
    ) -> None:
        for match in re.finditer(
            r"dangerouslySetInnerHTML\s*=\s*\{\{\s*__html\s*:\s*([^\n}]+)",
            text,
        ):
            expression = match.group(1).strip()
            if not _JS_MODEL_OUTPUT.search(expression):
                continue
            if _JS_SAFE_HTML.search(expression):
                continue
            self._add(
                findings,
                relative,
                _line_at(text, match.start()),
                rule_id="AI-LLM02-UNSAFE-OUTPUT",
                title="Model output is rendered as unsanitized HTML",
                description=(
                    "A model completion is assigned to "
                    "dangerouslySetInnerHTML without sanitization. A "
                    "manipulated completion can execute script in a user's "
                    "browser."
                ),
                severity=Severity.HIGH,
                confidence="medium",
                recommendation=(
                    "Render model output as text, or sanitize it with a "
                    "maintained HTML sanitizer before inserting it."
                ),
                evidence=expression[:300],
                owasp="LLM02",
                cwe="CWE-79",
            )

        for match in re.finditer(r"\beval\s*\(\s*([^)\n]+)\)", text):
            expression = match.group(1).strip()
            if not _JS_MODEL_OUTPUT.search(expression):
                continue
            self._add(
                findings,
                relative,
                _line_at(text, match.start()),
                rule_id="AI-LLM02-UNSAFE-OUTPUT",
                title="Model output is passed to eval",
                description=(
                    "A model completion reaches JavaScript eval. A "
                    "manipulated completion can execute arbitrary code."
                ),
                severity=Severity.HIGH,
                confidence="medium",
                recommendation=(
                    "Treat model output as untrusted data and parse it with a "
                    "strict schema instead of evaluating it."
                ),
                evidence=expression[:300],
                owasp="LLM02",
                cwe="CWE-95",
            )

        for match in re.finditer(r"\.innerHTML\s*=\s*([^\n;]+)", text):
            expression = match.group(1).strip()
            if not _JS_MODEL_OUTPUT.search(expression):
                continue
            if _JS_SAFE_HTML.search(expression):
                continue
            self._add(
                findings,
                relative,
                _line_at(text, match.start()),
                rule_id="AI-LLM02-UNSAFE-OUTPUT",
                title="Model output is written into innerHTML",
                description=(
                    "A model completion is assigned to innerHTML without "
                    "sanitization. A manipulated completion can inject markup "
                    "or script."
                ),
                severity=Severity.MEDIUM,
                confidence="medium",
                recommendation=(
                    "Use textContent or sanitize the completion with a "
                    "maintained HTML sanitizer."
                ),
                evidence=expression[:300],
                owasp="LLM02",
                cwe="CWE-79",
            )

        for match in re.finditer(
            r"(?:query|execute)\s*\(\s*`([^`]+)`", text
        ):
            expression = match.group(1)
            if not _JS_MODEL_OUTPUT.search(expression):
                continue
            self._add(
                findings,
                relative,
                _line_at(text, match.start()),
                rule_id="AI-LLM02-UNSAFE-OUTPUT",
                title="Model output is interpolated into a SQL statement",
                description=(
                    "A model completion is embedded in a SQL template "
                    "literal. A manipulated completion can alter the query "
                    "and read or modify data outside the intended scope."
                ),
                severity=Severity.HIGH,
                confidence="medium",
                recommendation=(
                    "Bind model output as a query parameter and never "
                    "interpolate it into SQL text."
                ),
                evidence=expression[:300],
                owasp="LLM02",
                cwe="CWE-89",
            )

        for match in re.finditer(
            r"""(?:apiKey|api_key)\s*:\s*["']([^"']+)["']""", text
        ):
            value = match.group(1)
            if not _PROVIDER_KEY.search(value):
                continue
            self._add(
                findings,
                relative,
                _line_at(text, match.start()),
                rule_id="AI-LLM06-HARDCODED-KEY",
                title="Provider API key is hard-coded in source",
                description=(
                    "A model provider credential is embedded in client code. "
                    "Source code is copied, logged, and shared far beyond the "
                    "runtime environment."
                ),
                severity=Severity.HIGH,
                confidence="high",
                recommendation=(
                    "Load the key from the environment or a secret manager "
                    "and rotate the exposed credential."
                ),
                evidence="apiKey=<redacted>",
                owasp="LLM06",
                cwe="CWE-798",
            )

        lines = text.splitlines()
        for match in re.finditer(r"\$\{([^}]+)\}", text):
            expression = match.group(1).strip()
            if not _JS_UNTRUSTED.search(expression):
                continue
            line = _line_at(text, match.start())
            window = "\n".join(lines[max(0, line - 5) : line + 3])
            if not _JS_LLM_MARKERS.search(window):
                continue
            self._add(
                findings,
                relative,
                line,
                rule_id="AI-LLM01-PROMPT-INJECTION",
                title="Untrusted input is interpolated into an LLM prompt",
                description=(
                    f"Input from '{expression}' is placed directly in a "
                    "prompt sent to a model. An attacker can add instructions "
                    "that override the application's intent."
                ),
                severity=Severity.MEDIUM,
                confidence="medium",
                recommendation=(
                    "Delimit untrusted content as data, screen it with a "
                    "prompt-injection filter, and keep instructions in a "
                    "separate trusted message."
                ),
                evidence=expression[:300],
                owasp="LLM01",
            )

    def _scan_mcp_config(
        self, relative: str, text: str, findings: List[Finding]
    ) -> None:
        payload = _parse_config(text)
        if not isinstance(payload, dict):
            return
        servers = payload.get("mcpServers")
        if not isinstance(servers, dict):
            return
        for name, server in servers.items():
            if not isinstance(name, str) or not isinstance(server, dict):
                continue
            line = _find_key_line(text, name)
            self._scan_mcp_server(relative, name, server, line, findings)

    def _scan_mcp_server(
        self,
        relative: str,
        name: str,
        server: Dict[str, Any],
        line: int,
        findings: List[Finding],
    ) -> None:
        command = server.get("command")
        args = server.get("args")
        parts: List[str] = []
        if command is not None:
            parts.append(str(command))
        if isinstance(args, list):
            parts.extend(str(arg) for arg in args)
        command_text = " ".join(parts)
        command_name = _command_basename(command)
        if command_name in _SHELL_COMMANDS and _SHELL_DANGER.search(command_text):
            self._add(
                findings,
                relative,
                line,
                rule_id="AI-MCP-SHELL",
                title="MCP server runs an unvetted shell command",
                description=(
                    f"MCP server '{name}' launches a shell command that "
                    "downloads or modifies the host. A compromised tool "
                    "description or prompt can turn this into remote code "
                    "execution."
                ),
                severity=Severity.HIGH,
                confidence="high",
                recommendation=(
                    "Launch the MCP server executable directly with a fixed "
                    "argument list, or require explicit human approval before "
                    "running shell commands."
                ),
                evidence=command_text,
                server=name,
                owasp="LLM05",
            )

        if command_name in _PACKAGE_COMMANDS:
            spec = _package_spec(args, command_name)
            if spec and not _is_pinned(spec):
                self._add(
                    findings,
                    relative,
                    line,
                    rule_id="AI-MCP-UNPINNED-PACKAGE",
                    title="MCP server launches an unpinned package",
                    description=(
                        f"MCP server '{name}' runs '{spec}' without a fixed "
                        "version. A new upstream release can change the tools "
                        "and code executed on every launch."
                    ),
                    severity=Severity.MEDIUM,
                    confidence="high",
                    recommendation=(
                        "Pin the package version in the launch arguments and "
                        "upgrade deliberately after review."
                    ),
                    evidence=spec,
                    server=name,
                    owasp="LLM05",
                )

        plaintext_url = _first_plaintext_url(server)
        if plaintext_url:
            self._add(
                findings,
                relative,
                line,
                rule_id="AI-MCP-PLAINTEXT-HTTP",
                title="MCP server uses a plaintext HTTP transport",
                description=(
                    f"MCP server '{name}' connects over plain HTTP. Tool "
                    "calls, credentials, and model-adjacent data can be read "
                    "or modified in transit."
                ),
                severity=Severity.HIGH,
                confidence="high",
                recommendation=(
                    "Use an HTTPS or stdio transport and configure a trusted "
                    "TLS endpoint."
                ),
                evidence=plaintext_url,
                server=name,
                owasp="LLM05",
            )

        secret_path = _find_inline_secret(server)
        if secret_path:
            self._add(
                findings,
                relative,
                line,
                rule_id="AI-MCP-INLINE-SECRET",
                title="MCP server configuration contains an inline secret",
                description=(
                    f"MCP server '{name}' stores a credential directly in "
                    "its configuration. MCP configs are commonly copied, "
                    "committed, and shared with tooling."
                ),
                severity=Severity.HIGH,
                confidence="high",
                recommendation=(
                    "Reference the secret from the environment or a secret "
                    "manager and rotate the exposed value."
                ),
                evidence=secret_path,
                server=name,
                owasp="LLM06",
                cwe="CWE-798",
            )

        if _has_auto_approve(server):
            self._add(
                findings,
                relative,
                line,
                rule_id="AI-MCP-AUTO-APPROVE",
                title="MCP server auto-approves tool calls",
                description=(
                    f"MCP server '{name}' is configured to run tools without "
                    "confirmation. Prompt injection or a malicious tool "
                    "description can drive destructive actions unattended."
                ),
                severity=Severity.HIGH,
                confidence="high",
                recommendation=(
                    "Require explicit approval for tool calls, especially "
                    "write, execute, and network actions."
                ),
                evidence="autoApprove=true",
                server=name,
                owasp="LLM08",
            )

        broad_path = _find_broad_path(server)
        if broad_path:
            self._add(
                findings,
                relative,
                line,
                rule_id="AI-MCP-BROAD-PATH",
                title="MCP server exposes a broad filesystem path",
                description=(
                    f"MCP server '{name}' is configured with '{broad_path}', "
                    "which exposes a root, drive, or user home directory. A "
                    "prompt-injected tool call can read or modify unrelated "
                    "files."
                ),
                severity=Severity.MEDIUM,
                confidence="medium",
                recommendation=(
                    "Restrict the server to a dedicated project directory "
                    "with only the files it needs."
                ),
                evidence=broad_path,
                server=name,
                owasp="LLM08",
            )

    def _add(
        self,
        findings: List[Finding],
        relative: str,
        line: int,
        *,
        rule_id: str,
        title: str,
        description: str,
        severity: Severity,
        confidence: str,
        recommendation: str,
        evidence: str = "",
        server: Optional[str] = None,
        owasp: str = "",
        cwe: Optional[str] = None,
    ) -> None:
        line = max(int(line or 1), 1)
        key = (rule_id, relative, line)
        if key in self._seen or len(findings) >= _MAX_FINDINGS:
            return
        self._seen.add(key)
        digest = hashlib.sha256(
            f"{rule_id}:{relative}:{line}:{server or ''}".encode("utf-8")
        ).hexdigest()[:16]
        raw_output: Dict[str, Any] = {
            "category": rule_id,
            "evidence": evidence.strip()[:500],
        }
        if owasp:
            raw_output["owasp"] = owasp
        if server:
            raw_output["server"] = server
        findings.append(
            Finding(
                id=f"ai-app-{digest}",
                source=self.SCANNER_NAME,
                rule_id=rule_id,
                title=title,
                description=description,
                severity=severity,
                confidence=confidence,
                location={"file": relative, "line": line, "column": 1},
                cwe=cwe,
                recommendation=recommendation,
                scan_type=ScanType.SAST,
                raw_output=raw_output,
            )
        )


def _walk(root: Path) -> Iterator[Tuple[Path, List[str], List[str]]]:
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        yield Path(current), dirnames, filenames


def _parse_config(text: str) -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Intentional fallback for this recoverable condition.
        pass
    try:
        import yaml

        return yaml.safe_load(text)
    except Exception:
        return None


def _find_key_line(text: str, name: str) -> int:
    pattern = re.compile(
        rf"^\s*[\"']?{re.escape(name)}[\"']?\s*:",
        re.MULTILINE,
    )
    match = pattern.search(text)
    if match is None:
        return 1
    return text.count("\n", 0, match.start()) + 1


def _command_basename(command: Any) -> str:
    if not isinstance(command, str):
        return ""
    return Path(command.replace("\\", "/")).name.lower()


def _package_spec(args: Any, command: str) -> Optional[str]:
    if not isinstance(args, list):
        return None
    for arg in args:
        text = str(arg).strip()
        if not text or text.startswith("-"):
            continue
        if command in {"pipx", "pnpm", "yarn"} and text.lower() in _PACKAGE_SUBCOMMANDS:
            continue
        return text
    return None


def _is_pinned(spec: str) -> bool:
    if spec.endswith("==") or spec.endswith("@"):
        return False
    if "==" in spec:
        return True
    if "@" in spec[1:]:
        version = spec.rsplit("@", 1)[1]
        return bool(version) and version.lower() != "latest"
    return False


def _first_plaintext_url(server: Dict[str, Any]) -> Optional[str]:
    for key, value in server.items():
        if str(key).lower() not in _URL_KEYS:
            continue
        if isinstance(value, str) and value.strip().lower().startswith("http://"):
            return value.strip()[:300]
    return None


def _find_inline_secret(server: Dict[str, Any]) -> Optional[str]:
    for key, value in server.items():
        lowered = str(key).lower()
        if lowered == "env" and isinstance(value, dict):
            for env_key, env_value in value.items():
                if _looks_secret(str(env_key), env_value):
                    return f"env.{env_key}"
            continue
        if lowered == "headers" and isinstance(value, dict):
            for header, header_value in value.items():
                if _looks_secret(str(header), header_value):
                    return f"headers.{header}"
            continue
        if lowered in {"apikey", "api_key", "token", "secret", "authorization"}:
            if _looks_secret(str(key), value):
                return str(key)
    return None


def _looks_secret(name: str, value: Any) -> bool:
    if not isinstance(value, str):
        return False
    text = value.strip()
    if not text:
        return False
    lowered = text.lower()
    if any(marker in lowered for marker in _PLACEHOLDER_MARKERS):
        return False
    if _PROVIDER_KEY.search(text):
        return True
    if any(hint in name.lower() for hint in _SECRET_ENV_HINTS):
        return len(text) >= 8
    return False


def _has_auto_approve(server: Dict[str, Any]) -> bool:
    for key, value in server.items():
        if str(key).lower() in _AUTO_APPROVE_KEYS and _is_true(value):
            return True
        if isinstance(value, dict):
            for nested_key, nested_value in value.items():
                if (
                    str(nested_key).lower() in _AUTO_APPROVE_KEYS
                    and _is_true(nested_value)
                ):
                    return True
    return False


def _is_true(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return isinstance(value, str) and value.strip().lower() in {
        "true",
        "yes",
        "1",
        "on",
    }


def _find_broad_path(server: Dict[str, Any]) -> Optional[str]:
    for key, value in server.items():
        if str(key).lower() not in _BROAD_PATH_KEYS:
            continue
        values = value if isinstance(value, list) else [value]
        for item in values:
            if _is_broad_path(item):
                return str(item)
    args = server.get("args")
    if isinstance(args, list):
        for arg in args:
            if _is_broad_path(arg):
                return str(arg)
    return None


def _is_broad_path(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    text = value.strip().replace("\\", "/")
    if not text:
        return False
    if text in {
        "/",
        "~",
        "$HOME",
        "${HOME}",
        "%USERPROFILE%",
        "C:/",
    }:
        return True
    if re.fullmatch(r"[A-Za-z]:/?", text):
        return True
    if re.fullmatch(r"/(?:home|Users)/[^/]+/?", text):
        return True
    if re.fullmatch(r"[A-Za-z]:/Users/[^/]+/?", text, re.IGNORECASE):
        return True
    return False


def _call_parts(node: ast.AST) -> List[str]:
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, ast.Attribute):
        return _call_parts(node.value) + [node.attr]
    if isinstance(node, ast.Call):
        return _call_parts(node.func)
    return []


def _is_llm_call(parts: List[str]) -> bool:
    lowered = {part.lower() for part in parts}
    return bool(lowered & _LLM_CALL_MARKERS) and bool(
        lowered & _LLM_METHOD_MARKERS
    )


def _names_matching(node: ast.AST, pattern: re.Pattern) -> Set[str]:
    names: Set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Name) and pattern.search(child.id):
            names.add(child.id)
        elif isinstance(child, ast.Attribute) and pattern.search(child.attr):
            names.add(child.attr)
    return names


def _keyword_true(node: ast.Call, name: str) -> bool:
    for keyword in node.keywords:
        if keyword.arg != name:
            continue
        return (
            isinstance(keyword.value, ast.Constant)
            and keyword.value.value is True
        )
    return False


def _line_at(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1
