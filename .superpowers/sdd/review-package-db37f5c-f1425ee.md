f1425ee Phase 4 T5: extract shared read-only agent tools (fix_agent refactor)
 backend/services/ai/agent_tools.py | 113 +++++++++++++++++++++++++++++++++++++
 backend/services/ai/fix_agent.py   | 111 ++++++------------------------------
 backend/tests/test_agent_tools.py  |  41 ++++++++++++++
 backend/tests/test_fix_agent.py    |   6 +-
 4 files changed, 173 insertions(+), 98 deletions(-)
diff --git a/backend/services/ai/agent_tools.py b/backend/services/ai/agent_tools.py
new file mode 100644
index 0000000..9e409c2
--- /dev/null
+++ b/backend/services/ai/agent_tools.py
@@ -0,0 +1,113 @@
+"""Shared least-privilege read-only tools for ONYX agents (spec 4.1/4.4).
+
+fix-agent and investigate-agent both register these. No shell, no network
+beyond the existing OSV/NVD service. Workspace-bound tools are only
+registered when a workspace clone exists (fix-agent); the investigate
+agent has no clone and gets intel-only tools (A7/A8).
+"""
+import re
+from pathlib import Path
+
+from pydantic_ai import ModelRetry
+
+from services.ai.chat_grounding import format_context
+from services.ai.gateway import _scrub, spec_for
+from services.ai.retrieval import retrieve
+
+AGENT_LANES = ("groq", "openrouter", "openai", "ollama")
+_SKIPPED_DIRS = {".git", "node_modules", "vendor", "__pycache__", ".venv", "venv", "dist", "build"}
+_MAX_SEARCH_HITS = 50
+_MAX_SEARCH_FILES = 2000
+
+
+def openai_compatible_spec():
+    """First configured OpenAI-compatible lane, or None."""
+    from config import settings
+    for name in settings.configured_provider_chain():
+        if name in AGENT_LANES:
+            return spec_for(name)
+    return None
+
+
+def resolve_in_workspace(workspace: Path, rel_path: str) -> Path:
+    candidate = (workspace / rel_path).resolve()
+    if not candidate.is_relative_to(workspace.resolve()):
+        raise ModelRetry(f"Path {rel_path!r} escapes the repository workspace")
+    if not candidate.is_file():
+        raise ModelRetry(f"File not found: {rel_path}")
+    return candidate
+
+
+def register_readonly_tools(agent, workspace: Path | None) -> None:
+    """Register get_cwe + get_vuln_intel always; read_file + search_repo only with a workspace."""
+
+    @agent.tool_plain
+    async def get_cwe(cwe_id: str) -> str:
+        cwe = cwe_id if cwe_id.upper().startswith("CWE-") else f"CWE-{cwe_id}"
+        try:
+            chunks = await retrieve(f"{cwe} remediation guidance")
+            text, _ = format_context(chunks, 3000)
+            return text or f"no knowledge base entries for {cwe}"
+        except Exception as e:
+            return f"knowledge lookup failed: {_scrub(e, 120)}"
+
+    @agent.tool_plain
+    async def get_vuln_intel(cve_id: str) -> str:
+        try:
+            from services.infrastructure.osv_nvd_integration import get_osv_nvd_service
+
+            svc = await get_osv_nvd_service()
+            match = await svc.query_by_cve(cve_id)
+            if not match:
+                return f"no record for {cve_id}"
+            return (
+                f"id={match.id} summary={getattr(match, 'summary', '')} "
+                f"cvss={getattr(match, 'cvss_score', None)} "
+                f"epss={getattr(match, 'epss_score', None)} "
+                f"kev={getattr(match, 'kev_listed', False)}"
+            )[:2000]
+        except Exception as e:  # intel is best-effort
+            return f"intel lookup failed: {_scrub(e, 120)}"
+
+    if workspace is None:
+        return
+
+    @agent.tool_plain
+    async def read_file(path: str, start_line: int = 1, end_line: int = 200) -> str:
+        target = resolve_in_workspace(workspace, path)
+        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
+        start = max(1, start_line)
+        end = min(len(lines), end_line)
+        if start > end:
+            raise ModelRetry(f"start_line {start} > end_line {end} (file has {len(lines)} lines)")
+        body = "\n".join(f"{i}: {lines[i - 1]}" for i in range(start, end + 1))
+        return body[:12000]
+
+    @agent.tool_plain
+    async def search_repo(pattern: str) -> str:
+        try:
+            regex = re.compile(pattern)
+        except re.error as e:
+            raise ModelRetry(f"Invalid regex: {e}")
+        hits = []
+        scanned = 0
+        for path in sorted(workspace.rglob("*")):
+            if not path.is_file() or set(path.parts) & _SKIPPED_DIRS:
+                continue
+            scanned += 1
+            if scanned > _MAX_SEARCH_FILES or len(hits) >= _MAX_SEARCH_HITS:
+                break
+            try:
+                if path.stat().st_size > 1_000_000:
+                    continue
+                for n, line in enumerate(
+                    path.read_text(encoding="utf-8", errors="replace").splitlines(), 1
+                ):
+                    if regex.search(line):
+                        rel = path.relative_to(workspace).as_posix()
+                        hits.append(f"{rel}:{n}: {line.strip()[:200]}")
+                        if len(hits) >= _MAX_SEARCH_HITS:
+                            break
+            except OSError:
+                continue
+        return "\n".join(hits) or "no matches"
diff --git a/backend/services/ai/fix_agent.py b/backend/services/ai/fix_agent.py
index 382321c..a53cb13 100644
--- a/backend/services/ai/fix_agent.py
+++ b/backend/services/ai/fix_agent.py
@@ -1,44 +1,40 @@
 """The single bounded agent loop: fix-agent (spec 4.1/4.2).
 
 Tools are least-privilege and sandboxed to the local clone: read_file,
 search_repo, get_cwe, get_vuln_intel, propose_patch. No shell. No network
 tools (intel lookups go through the existing OSV/NVD service). Every patch
 must pass the deterministic gates inside propose_patch, otherwise ModelRetry
 feeds the failures back (bounded by settings.fix_agent_max_tool_retries).
 """
 import json
 import logging
-import re
 from dataclasses import dataclass
 from pathlib import Path
 
 from pydantic import BaseModel, Field
 from pydantic_ai import Agent, ModelRetry, UsageLimits, UsageLimitExceeded
 
 from config import settings
 from models.report import VulnerabilityFinding
-from services.ai.chat_grounding import format_context
+from services.ai.agent_tools import (
+    openai_compatible_spec,
+    register_readonly_tools,
+    resolve_in_workspace,
+)
 from services.ai.fix_gates import GateReport, validate_patch
-from services.ai.gateway import _scrub, spec_for
-from services.ai.retrieval import retrieve
+from services.ai.gateway import _scrub
 from services.ai.stores import QuotaLedger
 from services.ai.trace import InvocationTracer
 
 logger = logging.getLogger(__name__)
 
-# OpenAI-compatible lanes only (slim install has no google-genai extra).
-_AGENT_LANES = ("groq", "openrouter", "openai", "ollama")
-_SKIPPED_DIRS = {".git", "node_modules", "vendor", "__pycache__", ".venv", "venv", "dist", "build"}
-_MAX_SEARCH_HITS = 50
-_MAX_SEARCH_FILES = 2000
-
 
 class FixAgentError(Exception):
     pass
 
 
 class PatchProposal(BaseModel):
     file_path: str
     line_start: int
     line_end: int
     patched_content: str  # ENTIRE new file content
@@ -53,36 +49,27 @@ class FixOutcome(BaseModel):
 @dataclass
 class FixAgentResult:
     proposal: PatchProposal
     gate_report: GateReport
     provider: str
     model: str
     usage: dict
 
 
 def _agent_spec():
-    for name in settings.configured_provider_chain():
-        if name in _AGENT_LANES:
-            return spec_for(name)
-    raise FixAgentError(
-        "No OpenAI-compatible provider configured for the fix-agent "
-        "(set GROQ_API_KEY, OPENROUTER_API_KEY, OPENAI_API_KEY, or AI_PROVIDER=ollama)"
-    )
-
-
-def _resolve_in_workspace(workspace: Path, rel_path: str) -> Path:
-    candidate = (workspace / rel_path).resolve()
-    if not candidate.is_relative_to(workspace.resolve()):
-        raise ModelRetry(f"Path {rel_path!r} escapes the repository workspace")
-    if not candidate.is_file():
-        raise ModelRetry(f"File not found: {rel_path}")
-    return candidate
+    spec = openai_compatible_spec()
+    if spec is None:
+        raise FixAgentError(
+            "No OpenAI-compatible provider configured for the fix-agent "
+            "(set GROQ_API_KEY, OPENROUTER_API_KEY, OPENAI_API_KEY, or AI_PROVIDER=ollama)"
+        )
+    return spec
 
 
 def _build_task_prompt(finding: VulnerabilityFinding, guidance: str) -> str:
     try:
         finding_json = json.dumps(finding.model_dump(mode="json"), default=str)
     except Exception:
         finding_json = finding.model_dump_json()
     return (
         "Fix the security finding below. You may only modify "
         f"{finding.file_path!r}.\n\n"
@@ -135,99 +122,33 @@ async def run_fix_agent(
     if not await QuotaLedger().try_consume(provider_name):
         raise FixAgentError(f"Daily AI quota exhausted for {provider_name}")
 
     agent = Agent(
         model,
         output_type=FixOutcome,
         instructions=_INSTRUCTIONS,
         retries={"tools": settings.fix_agent_max_tool_retries, "output": 1},
     )
 
-    candidate: dict = {}
-
-    @agent.tool_plain
-    async def read_file(path: str, start_line: int = 1, end_line: int = 200) -> str:
-        target = _resolve_in_workspace(workspace, path)
-        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
-        start = max(1, start_line)
-        end = min(len(lines), end_line)
-        if start > end:
-            raise ModelRetry(f"start_line {start} > end_line {end} (file has {len(lines)} lines)")
-        body = "\n".join(f"{i}: {lines[i - 1]}" for i in range(start, end + 1))
-        return body[:12000]
-
-    @agent.tool_plain
-    async def search_repo(pattern: str) -> str:
-        try:
-            regex = re.compile(pattern)
-        except re.error as e:
-            raise ModelRetry(f"Invalid regex: {e}")
-        hits = []
-        scanned = 0
-        for path in sorted(workspace.rglob("*")):
-            if not path.is_file() or set(path.parts) & _SKIPPED_DIRS:
-                continue
-            scanned += 1
-            if scanned > _MAX_SEARCH_FILES or len(hits) >= _MAX_SEARCH_HITS:
-                break
-            try:
-                if path.stat().st_size > 1_000_000:
-                    continue
-                for n, line in enumerate(
-                    path.read_text(encoding="utf-8", errors="replace").splitlines(), 1
-                ):
-                    if regex.search(line):
-                        rel = path.relative_to(workspace).as_posix()
-                        hits.append(f"{rel}:{n}: {line.strip()[:200]}")
-                        if len(hits) >= _MAX_SEARCH_HITS:
-                            break
-            except OSError:
-                continue
-        return "\n".join(hits) or "no matches"
-
-    @agent.tool_plain
-    async def get_cwe(cwe_id: str) -> str:
-        cwe = cwe_id if cwe_id.upper().startswith("CWE-") else f"CWE-{cwe_id}"
-        try:
-            chunks = await retrieve(f"{cwe} remediation guidance")
-            text, _ = format_context(chunks, 3000)
-            return text or f"no knowledge base entries for {cwe}"
-        except Exception as e:
-            return f"knowledge lookup failed: {_scrub(e, 120)}"
-
-    @agent.tool_plain
-    async def get_vuln_intel(cve_id: str) -> str:
-        try:
-            from services.infrastructure.osv_nvd_integration import get_osv_nvd_service
+    register_readonly_tools(agent, workspace)
 
-            svc = await get_osv_nvd_service()
-            match = await svc.query_by_cve(cve_id)
-            if not match:
-                return f"no record for {cve_id}"
-            return (
-                f"id={match.id} summary={getattr(match, 'summary', '')} "
-                f"cvss={getattr(match, 'cvss_score', None)} "
-                f"epss={getattr(match, 'epss_score', None)} "
-                f"kev={getattr(match, 'kev_listed', False)}"
-            )[:2000]
-        except Exception as e:  # intel is best-effort
-            return f"intel lookup failed: {_scrub(e, 120)}"
+    candidate: dict = {}
 
     @agent.tool_plain
     async def propose_patch(
         file_path: str,
         line_start: int,
         line_end: int,
         patched_content: str,
         rationale: str,
     ) -> str:
-        target = _resolve_in_workspace(workspace, file_path)  # traversal + existence
+        target = resolve_in_workspace(workspace, file_path)  # traversal + existence
         original = target.read_text(encoding="utf-8", errors="replace")
         n_lines = len(original.splitlines())
         if not (1 <= line_start <= line_end <= n_lines):
             raise ModelRetry(
                 f"line range {line_start}-{line_end} invalid for {file_path} ({n_lines} lines)"
             )
         try:
             report = validate_patch(
                 target_path=file_path,
                 finding_file_path=finding.file_path,
diff --git a/backend/tests/test_agent_tools.py b/backend/tests/test_agent_tools.py
new file mode 100644
index 0000000..47bcb1a
--- /dev/null
+++ b/backend/tests/test_agent_tools.py
@@ -0,0 +1,41 @@
+"""Shared read-only tool registry (Phase 4 extraction)."""
+import pytest
+from pydantic_ai import Agent, ModelRetry, ModelResponse, TextPart
+from pydantic_ai.models.function import FunctionModel
+
+from services.ai.agent_tools import register_readonly_tools, resolve_in_workspace
+
+
+def test_resolve_in_workspace_blocks_escape(tmp_path):
+    with pytest.raises(ModelRetry):
+        resolve_in_workspace(tmp_path, "../outside.txt")
+
+
+def test_resolve_in_workspace_missing_file(tmp_path):
+    with pytest.raises(ModelRetry):
+        resolve_in_workspace(tmp_path, "nope.py")
+
+
+def _registered_names(workspace):
+    """Names actually offered to the model on the first turn (public AgentInfo API)."""
+    seen = {}
+
+    def fn(messages, info):
+        seen["names"] = {tool.name for tool in info.function_tools}
+        return ModelResponse(parts=[TextPart("ok")])
+
+    agent = Agent(FunctionModel(fn), output_type=str)
+    register_readonly_tools(agent, workspace=workspace)
+    agent.run_sync("go")
+    return set(seen["names"])
+
+
+def test_registry_registers_all_four(tmp_path):
+    names = _registered_names(tmp_path)
+    assert {"read_file", "search_repo", "get_cwe", "get_vuln_intel"} <= names
+
+
+def test_registry_workspace_none_registers_intel_only(tmp_path):
+    names = _registered_names(None)
+    assert {"get_cwe", "get_vuln_intel"} <= names
+    assert "read_file" not in names and "search_repo" not in names
diff --git a/backend/tests/test_fix_agent.py b/backend/tests/test_fix_agent.py
index 9dba1c7..f94b55a 100644
--- a/backend/tests/test_fix_agent.py
+++ b/backend/tests/test_fix_agent.py
@@ -5,21 +5,21 @@ from unittest.mock import AsyncMock
 import pytest
 from pydantic_ai import ModelResponse, ModelRetry, TextPart, ToolCallPart
 from pydantic_ai.models.function import FunctionModel
 
 from models.report import ScannerType, SeverityLevel, VulnerabilityFinding
 from services.ai.fix_agent import FixAgentError, FixOutcome, PatchProposal, run_fix_agent
 
 
 @pytest.fixture(autouse=True)
 def _offline(monkeypatch):
-    monkeypatch.setattr("services.ai.fix_agent.retrieve", AsyncMock(return_value=[]))
+    monkeypatch.setattr("services.ai.agent_tools.retrieve", AsyncMock(return_value=[]))
     quota = AsyncMock()
     quota.try_consume = AsyncMock(return_value=True)
     monkeypatch.setattr("services.ai.fix_agent.QuotaLedger", lambda: quota)
 
 
 @pytest.fixture
 def workspace(tmp_path):
     (tmp_path / "app").mkdir()
     (tmp_path / "app" / "run.py").write_text(
         "import os\n\ndef run(query):\n    return os.popen(query)\n", encoding="utf-8"
@@ -93,24 +93,24 @@ async def test_retries_exhausted_raises_fix_agent_error(workspace, finding):
 
 
 async def test_wrong_file_is_rejected_by_allowlist_in_tool(workspace, finding):
     model = _scripted([_propose(file_path="other/evil.py"), _propose(), _final()])
     result = await run_fix_agent(workspace=workspace, finding=finding, model=model)
     assert result.proposal.file_path == "app/run.py"  # only the allowlisted attempt ever stored
 
 
 async def test_path_traversal_read_is_rejected(workspace, finding):
     from pydantic_ai import ModelRetry
-    from services.ai.fix_agent import _resolve_in_workspace
+    from services.ai.agent_tools import resolve_in_workspace
 
     with pytest.raises(ModelRetry):
-        _resolve_in_workspace(workspace, "../../etc/passwd")
+        resolve_in_workspace(workspace, "../../etc/passwd")
 
 
 async def test_agent_finishing_without_proposal_raises(workspace, finding):
     model = _scripted([_final("gave up")])
     with pytest.raises(FixAgentError, match="without a validated patch"):
         await run_fix_agent(workspace=workspace, finding=finding, model=model)
 
 
 async def test_no_compatible_lane_raises(workspace, finding, monkeypatch):
     from config import settings
