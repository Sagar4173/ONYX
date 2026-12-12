# ONYX AI App Security — Phase 4 Implementation Plan

Date: 2026-12-12
Status: Completed
Scope: deterministic OWASP LLM Top 10 and MCP configuration scanning

## Objective

Ship the approved AI-native spec's "AI App Security" phase: a new scanner that
finds security problems in AI applications themselves, so ONYX covers LLM and
MCP code in addition to traditional application code. The scanner is
deterministic, always available, runs locally without network access, and feeds
the existing finding, report, triage, and AI-explanation pipeline.

Source: `docs/superpowers/specs/2026-10-06-onyx-ai-native-redesign-design.md`
§5.1 Phase 5 ("OWASP LLM Top 10 rules + MCP manifest audit + prompt-injection
checks as a new scanner type reusing the AI explanation/report pipeline").

## Product behavior

- A project scan runs the AI app scanner alongside the existing scanners when
  the project's scan configuration enables it; it is enabled by default for
  code scans because it needs no external binary.
- Findings identify the file and line, map to the relevant OWASP LLM/MCP rule,
  carry a remediation description, and appear in reports, triage, SARIF, and
  the local gate profile when that profile includes the scanner.
- The scanner never calls an LLM provider. Model-based explanation remains the
  existing post-scan enrichment path.

## Rule families

All rules are conservative, deterministic checks with fixture-based tests. A
rule does not report unless it can point at a concrete file location.

### LLM01 — Prompt injection

- Untrusted request/query data interpolated into a prompt passed to a known LLM
  client in the same expression (f-string, `.format`, concatenation).
- Prompt/system-prompt builders that place untrusted input before the
  instruction block without a delimiter/screening boundary.

### LLM02 — Insecure output handling

- Model response values passed to `eval`, `exec`, `os.system`, shell-enabled
  subprocess calls, raw SQL string construction, `dangerouslySetInnerHTML`, or
  `innerHTML`.

### LLM05 — Supply chain

- `trust_remote_code=True` and equivalent remote-code model loads.
- Model loads from plaintext HTTP or unpinned remote identifiers.
- MCP servers launched through unpinned `npx`/`uvx`/`pipx` package specs.

### LLM06 — Sensitive information disclosure

- Prompt or completion content written to logs at info/debug level.
- Provider API keys or bearer tokens embedded in client constructor arguments.

### LLM07/08 — Insecure tool design and excessive agency

- MCP client configuration that auto-approves tool calls without confirmation.
- Tool/server definitions with unrestricted shell commands, broad filesystem
  roots (`/`, drive roots, home directories), or secret-bearing environment
  values.
- Destructive tools registered without an approval/confirmation gate.

### MCP manifest audit

Recognize common MCP configuration files (`.mcp.json`, `mcp.json`,
`claude_desktop_config.json`, `.vscode/mcp.json`, and equivalents) and audit
each `mcpServers` entry for shell execution, unpinned packages, plaintext HTTP
transports, broad paths, inline secrets, and auto-approval.

### Prompt-injection checks

- Detect code that feeds retrieved documents, tool output, or file contents
  into a prompt without delimiting them as data.
- Do not scan arbitrary prose for "suspicious" instructions; that produces
  unusable noise and is out of scope.

## Decisions

- One scanner type (`ai_app`) with internal rule IDs grouped by OWASP category,
  not ten separate scanner classes.
- No new runtime dependency and no network access.
- File discovery follows the existing scanner exclusions (VCS, dependencies,
  build output, virtual environments) and refuses symlinks outside the target.
- Size and count limits bound runtime; binary and non-UTF-8 files are skipped.
- Severity starts conservative: configuration and dangerous-sink findings are
  high/medium; speculative patterns are not reported.
- The scanner is deterministic and idempotent: stable rule IDs, stable finding
  fingerprints, no timestamps in findings.

## Integration points

The repository has two scan execution paths. Both must run the scanner:

1. **Normal project scans** use
   `services/scanning/scanners/real_scanner.py` (`RealSecurityScanner`), not the
   orchestrator. Add the deterministic scan to `scan_repository` and map the raw
   `ai-app` label in `routes/webhook/scan_operations.py`; otherwise findings are
   mislabeled as `gitleaks`.
2. **Orchestrator scans** use the hardcoded registry in
   `services/scanning/engine/orchestrator.py`. Register the scanner under
   `ScanType.SAST` so quick, full, scheduled, and workflow scans include it.

Required changes:

- `models/base.py`: add `ScannerType.AI_APP = "ai-app"` (one new enum value, no
  new `ScanType`).
- `services/scanning/scanners/ai_app_scanner.py`: new `BaseScanner`
  implementation with no external binary and `is_available() == True`.
- `services/scanning/scanners/__init__.py`: import and export the class.
- `services/scanning/engine/orchestrator.py`: register it under SAST.
- `services/scanning/scanners/real_scanner.py`: run it against the clone and
  merge raw findings; update `tools_used`/`scan_types` metadata.
- `routes/webhook/scan_operations.py`: map `ai-app` to `ScannerType.AI_APP` and
  normalize the existing raw labels (`Bandit-SAST`, `Safety-SCA`) so new and
  existing findings keep correct scanner attribution.
- `frontend/src/components/marketing/landingPageData.js` and its exact-list
  test: add the scanner and change the derived count from 13 to 14.
- `frontend/src/components/analytics/ScanTypeDistribution.jsx`: include
  `ai-app` in the SAST aggregation map.
- Documentation counts: `README.md`, `docs/PROJECT_STATUS.md`,
  `docs/ARCHITECTURE.md`, `docs/TEAM_GUIDE.md` (13 to 14).
- The CI gate profile stays on its fixed four scanners in this phase; the AI
  app scanner is an ordinary repository scan capability, not a new gate policy.
  This avoids changing merge-blocking behavior without a separate policy
  decision. Local `onyx scan` therefore does not report AI-app findings yet.
- SARIF export already serializes any `GateRun` findings; AI-app findings join
  it when they come through a gate run. No SARIF-specific code is required.

## Verification

- Unit tests for every rule family, including negative fixtures.
- Orchestrator/report integration tests proving findings persist and are
  visible through the API.
- Local scan and gate-profile tests if the scanner is included there.
- Full backend suite; Ruff; `git diff --check`.
- Documentation and scanner-count updates.

## Out of scope

- LLM-based semantic analysis of AI applications.
- Runtime probing of live MCP servers or model endpoints.
- Training-data poisoning detection (LLM03) and model-theft detection (LLM10),
  which require inventory and runtime data ONYX does not have.
- Autonomous fixes for AI-app findings in this phase.

## Outcome

Implemented as one deterministic `ai-app` scanner under `ScanType.SAST`, with no
external binary, no network access, and no provider calls.

Rules shipped:

- `AI-LLM01-PROMPT-INJECTION` for untrusted request/query/tool/file values
  interpolated into a call to a known LLM client.
- `AI-LLM02-UNSAFE-OUTPUT` for model output reaching `eval`, `exec`,
  `os.system`, shell-enabled subprocess calls, SQL interpolation, `innerHTML`,
  or unsanitized `dangerouslySetInnerHTML`.
- `AI-LLM05-TRUST-REMOTE-CODE`, `AI-LLM05-REMOTE-MODEL-HTTP`,
  `AI-MCP-SHELL`, `AI-MCP-UNPINNED-PACKAGE`, and `AI-MCP-PLAINTEXT-HTTP` for
  supply-chain and transport risks.
- `AI-LLM06-SENSITIVE-LOGGING`, `AI-LLM06-HARDCODED-KEY`, and
  `AI-MCP-INLINE-SECRET` for credential and prompt-data exposure.
- `AI-MCP-AUTO-APPROVE` and `AI-MCP-BROAD-PATH` for excessive agency and broad
  filesystem exposure.

Discovery is bounded at 5,000 files and 1 MB per file, skips binaries,
non-UTF-8 content, symlinks, and dependency/build directories, and produces
stable findings keyed by rule, path, and line.

Integration completed:

- `ScannerType.AI_APP = "ai-app"`; scanner exported and registered in the
  orchestrator SAST set.
- `RealSecurityScanner` runs it during normal project scans and records it in
  `scan_types`/`tools_used`.
- Webhook report assembly maps `ai-app` to `ScannerType.AI_APP` and normalizes
  the pre-existing `Bandit-SAST`, `Safety-SCA`, and `detect-secrets` labels.
- Landing-page inventory, auth modal copy, analytics aggregation, and all
  scanner-count documentation now report 14 integrations.
- The `gate-v1` profile intentionally remains four scanners.

Verification:

- `tests/test_ai_app_scanner.py`: 35 passing.
- `tests/test_ai_app_scanner_integration.py`: 4 passing.
- Full backend suite: 1551 passed, 6 skipped.
- Full frontend suite: 442 passed (a first full run exposed one pre-existing
  route-test flake; the isolated file and a clean full rerun both passed).
- Ruff clean; `git diff --check` clean.

The working tree has not been committed or pushed for this phase.
