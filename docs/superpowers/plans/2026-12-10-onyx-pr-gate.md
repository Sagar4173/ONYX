# ONYX PR Security Gate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a server-authoritative GitHub pull-request security gate that fails only on new critical/high findings in changed files, exposed through an asynchronous API and a stdlib-only CLI.

**Architecture:** A dedicated gate service clones the exact base and head commits, hashes both working trees to compute the changed-file set, scans both trees with a fixed fast scanner profile, compares findings by `(rule_id, normalized path)` counts, evaluates a policy, and persists a `GateRun`. Two API endpoints create and poll runs; a stdlib CLI wraps them with exit codes, GitHub annotations, and a step summary. The gate never calls the broken `ScanOrchestrator` or `EnhancedScanningWorkflow`.

**Tech Stack:** Python 3.13+ syntax, FastAPI, Pydantic v2, Beanie/MongoDB, GitPython, the existing Semgrep/Bandit/GitLeaks/detect-secrets scanner classes, pytest, stdlib-only CLI (`argparse`, `urllib`, `json`).

**Design source:** `docs/superpowers/specs/2026-12-10-onyx-pr-gate-design.md` (approved). Read it before starting. If this plan and the spec disagree, the spec wins and the plan must be corrected.

## Post-implementation security remediation

The gate was implemented with the tasks below, then passed a security review.
The code, spec sections 10.1, 11, and 14.1, and this addendum are authoritative
where earlier task snippets disagree. In particular, do not copy the Task 1,
Task 4, Task 5, or Task 6 snippets verbatim: their clone-token, suppression,
scanner-result, and route snippets predate the remediation.

Implemented security changes:

- `backend/models/gate.py`: reject identical `base_sha`/`head_sha`; add
  `head_repository_url` to `GateResponse` and map it in `GateRun.to_response`.
- `backend/services/gate/scanner.py`: quarantine `.semgrepignore`,
  `.gitleaks.toml`, and `.gitleaksignore`; pass gate-only scanner options;
  require suppression rules to exist identically in base and head; reject
  symlinked or oversized suppression files; use server-side generated-directory
  exclusions; record only successful scanners in `scanners_used`.
- `backend/services/gate/service.py`: pass `follow_redirects=False` to gate
  clones, pass the base clone as `suppression_root` for the head scan, and
  re-check current project membership on reads.
- `backend/utils/repo_clone.py`: reject non-canonical numeric and option-like
  hosts/users; require HTTPS for token clones; transport tokens through
  URL-scoped environment-based `http.extraHeader` config instead of URL
  userinfo; disable redirects when requested; set `GIT_TERMINAL_PROMPT=0` and
  clear credential helpers.
- `backend/services/scanning/scanners/bandit_scanner.py`,
  `semgrep_scanner.py`, `gitleaks_scanner.py`: add
  `--ignore-nosec`, `--disable-nosem`/`--no-git-ignore`, and
  `--ignore-gitleaks-allow`; strict exit-code/output/JSON checks for gate scans.
- `backend/services/scanning/scanners/detect_secrets_scanner.py`: optionally
  remove the inline allowlist filter; skip symlinks, non-regular files, and
  files over 5 MiB.
- `backend/services/scanning/engine/suppression.py`: add `load_data()` so the
  scanner can apply an in-memory base∩head rule set.
- `backend/utils/rate_limit.py`: honor `TRUST_PROXY_HEADERS` before using
  `X-Forwarded-For`.
- `backend/routes/ci_gate.py`: rate-limit the GET endpoint.

Verification after remediation: gate suite and full backend suite pass,
`ruff check` is clean on changed files, and OpenAPI remains at 178 paths / 201
operations. Accepted residual risks are listed in spec section 14.1; changing
them requires a new contract decision.

## Global Constraints

- Run backend commands from `E:\Projects\ONYX\backend`. The venv interpreter is `.\.venv\Scripts\python.exe` (Python 3.14 in this workspace; target syntax remains 3.13-compatible).
- Test runner: `.\.venv\Scripts\python.exe -m pytest`. `pytest.ini` sets `asyncio_mode = auto`, so async tests need no decorator.
- Lint: `.\.venv\Scripts\python.exe -m ruff check <files>`; config targets py313, line length 120, rules `E,F,W,I`.
- Pydantic v2, Beanie `>=1.30,<2`, FastAPI below `0.140`. Do not upgrade dependencies.
- The CLI is stdlib-only. Do not add a `requests`, `httpx`, or `click` dependency for it.
- Never log or return tokens, authenticated clone URLs, raw secret values, clone paths, or untruncated scanner output.
- Gate v1 scans both trees and filters findings to changed files. Do not implement changed-files-only execution in this plan.
- Do not call `ScanOrchestrator.run_scan`, `ScanOrchestrator.run_quick_scan`, `ScanOrchestrator.scan_repository`, or `EnhancedScanningWorkflow`. They have pre-existing defects documented in spec section 16.
- New API token scopes are exactly `read:gate` and `write:gate`.
- Existing scan/report behavior must keep working. Outside the new gate package, only the compatibility fixes in Task 1 and the wiring in Task 8 are allowed.
- Do not commit unless the user explicitly asks. The repository is on `master` and must stay otherwise untouched.
- Keep every new backend file importable from the `backend/` working directory (the project uses top-level imports such as `from models.gate import ...`).

## File Map

| File | Responsibility |
|---|---|
| `backend/models/gate.py` | `GateStatus`, `GateDecision`, `GatePolicy`, `GateFinding`, `GateSummary`, `GateRequest`, `GateResponse`, `GateRun` |
| `backend/services/gate/__init__.py` | Package marker |
| `backend/services/gate/policy.py` | Policy hash and decision evaluation |
| `backend/services/gate/diff.py` | Path normalization and changed-file detection |
| `backend/services/gate/matching.py` | Finding keys, dedupe, multiset comparison |
| `backend/services/gate/scanner.py` | Gate scanner profile, suppression, dedupe |
| `backend/services/gate/service.py` | Project resolution, idempotency, clone/scan orchestration, persistence |
| `backend/routes/ci_gate.py` | `POST /api/ci/gate`, `GET /api/ci/gate/{gate_id}` |
| `backend/cli/__init__.py` | Package marker |
| `backend/cli/onyx.py` | Stdlib CI CLI |
| `backend/config.py` | `gate_enabled`, `gate_scan_timeout_seconds`, `gate_semgrep_rules` |
| `backend/database.py` | Register `GateRun` with Beanie |
| `backend/app.py` | Register the gate router |
| `backend/services/auth/auth_service.py` | `/api/ci` API-token scope rule |
| `backend/routes/auth/api_tokens.py` | Allow the gate scopes at token creation |
| `backend/utils/repo_clone.py` | Optional clone token, detached-HEAD metadata fix |
| `backend/services/scanning/base/config.py` | Missing `semgrep_timeout` |
| `backend/services/scanning/scanners/bandit_scanner.py` | Correct Bandit severity/confidence flags |
| `backend/tests/test_gate_*.py` | Focused gate tests |
| `backend/.env.example` | Gate settings documentation |
| `docs/CI_GATE.md` | User-facing setup and usage |
| `docs/API.md` | Gate endpoint documentation |
| `docs/ARCHITECTURE.md` | Gate component documentation |
| `docs/PROJECT_STATUS.md` | Capability status update |

## Task Overview

| # | Task | Depends on | Primary verification |
|---|---|---|---|
| 1 | Compatibility fixes (config, Bandit, clone) | none | `pytest tests/test_gate_compat.py` |
| 2 | Gate models and policy engine | 1 | `pytest tests/test_gate_models.py tests/test_gate_policy.py` |
| 3 | Changed-file detection and finding matching | 2 | `pytest tests/test_gate_diff.py tests/test_gate_matching.py` |
| 4 | Gate scanner runner | 1, 2 | `pytest tests/test_gate_scanner.py` |
| 5 | Gate service | 2, 3, 4 | `pytest tests/test_gate_service.py` |
| 6 | API routes and token scopes | 5 | `pytest tests/test_gate_routes.py tests/test_gate_auth_scopes.py` |
| 7 | Stdlib CLI | 6 | `pytest tests/test_gate_cli.py` |
| 8 | Wiring, configuration, docs | 6, 7 | gate suite, ruff, full pytest, import smoke test |

---

## Task 1: Compatibility Fixes Required by the Gate

The gate depends on three pre-existing defects being fixed first. Each fix is small, isolated, and covered by its own test.

**Files:**
- Modify: `backend/services/scanning/base/config.py`
- Modify: `backend/services/scanning/scanners/bandit_scanner.py`
- Modify: `backend/utils/repo_clone.py`
- Create: `backend/tests/test_gate_compat.py`

- [ ] **Step 1.1: Add the missing Semgrep timeout to `ScanConfig`**

`SemgrepScanner.scan` reads `self.config.semgrep_timeout`, but `ScanConfig` does not define it. Add the field next to the other SAST settings in `backend/services/scanning/base/config.py`:

```python
    # SAST settings
    sast_languages: List[str] = None
    sast_exclude_patterns: List[str] = None
    semgrep_timeout: int = 600
```

- [ ] **Step 1.2: Fix Bandit severity and confidence flag construction**

In `backend/services/scanning/scanners/bandit_scanner.py`, replace the severity and confidence blocks in `_build_command` with repeated short flags. Bandit expects `-l`, `-ll`, `-lll` and `-i`, `-ii`, `-iii`; the current code appends stray positional arguments such as `-l l`.

```python
        # Add severity filter (Bandit accepts repeated short flags)
        severity = kwargs.get('severity', 'low')
        if severity:
            severity_map = {'low': 'l', 'medium': 'll', 'high': 'lll'}
            cmd.append(f"-{severity_map.get(severity.lower(), 'l')}")

        # Add confidence filter (Bandit accepts repeated short flags)
        confidence = kwargs.get('confidence', 'low')
        if confidence:
            confidence_map = {'low': 'i', 'medium': 'ii', 'high': 'iii'}
            cmd.append(f"-{confidence_map.get(confidence.lower(), 'i')}")
```

- [ ] **Step 1.3: Add an optional clone token and fix detached-HEAD metadata**

In `backend/utils/repo_clone.py`:

1. Change the import to include `quote`:

```python
from urllib.parse import quote, urlparse
```

2. Add this static helper to `GitRepoCloner`, directly above `clone_repository`:

```python
    @staticmethod
    def _authenticated_url(repo_url: str, token: Optional[str]) -> str:
        """Attach a token to an HTTP(S) clone URL without ever logging it."""
        if not token:
            return repo_url
        parsed = urlparse(repo_url)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
            return repo_url
        host = parsed.hostname
        if not host:
            return repo_url
        try:
            port = parsed.port
        except ValueError:
            return repo_url
        netloc = f"[{host}]" if ":" in host else host
        if port:
            netloc = f"{netloc}:{port}"
        encoded_token = quote(token, safe="")
        return parsed._replace(netloc=f"{encoded_token}@{netloc}").geturl()
```

3. Change the signature and docstring of `clone_repository`:

```python
    async def clone_repository(
        self,
        repo_url: str,
        branch: Optional[str] = None,
        commit_hash: Optional[str] = None,
        depth: int = 1,
        token: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Clone a git repository with specified branch/commit

        Args:
            repo_url: Repository URL to clone
            branch: Specific branch to clone (optional)
            commit_hash: Specific commit to checkout (optional)
            depth: Clone depth (default: 1 for shallow clone)
            token: Optional access token for HTTP(S) clones

        Returns:
            Dict containing clone information and local path
        """
```

4. After `validate_repo_url(repo_url)`, compute the URL actually passed to Git:

```python
        clone_url = self._authenticated_url(repo_url, token)
```

5. Use `clone_url` only in the clone call:

```python
                        lambda: Repo.clone_from(clone_url, clone_dir, **clone_kwargs)
```

6. Fix the detached-HEAD metadata read:

```python
                'branch': branch or (None if repo.head.is_detached else repo.active_branch.name),
```

Do not change log lines, error handling, metadata redaction, cleanup, or the convenience wrapper. The original URL continues to be used for logs and `strip_url_credentials(repo_url)`.

- [ ] **Step 1.4: Write the compatibility tests**

Create `backend/tests/test_gate_compat.py`:

```python
"""Compatibility tests for scanner and clone fixes required by the gate."""
from unittest.mock import MagicMock

from services.scanning.base.config import ScanConfig
from services.scanning.scanners.bandit_scanner import BanditScanner
from services.scanning.scanners.semgrep_scanner import SemgrepScanner
from utils.repo_clone import GitRepoCloner


class TestScanConfigSemgrepTimeout:
    def test_default_timeout(self):
        assert ScanConfig().semgrep_timeout == 600

    def test_semgrep_scanner_reads_config_timeout(self):
        scanner = SemgrepScanner(ScanConfig(semgrep_timeout=42))
        assert scanner.config.semgrep_timeout == 42


class TestBanditFlags:
    def test_medium_severity_high_confidence_uses_repeated_flags(self):
        scanner = BanditScanner(ScanConfig())
        cmd = scanner._build_command("/repo", severity="medium", confidence="high")
        assert "-ll" in cmd
        assert "-iii" in cmd
        assert "medium" not in cmd
        assert "high" not in cmd

    def test_low_defaults_emit_single_flags(self):
        scanner = BanditScanner(ScanConfig())
        cmd = scanner._build_command("/repo")
        assert cmd.count("-l") == 1
        assert cmd.count("-i") == 1


def _fake_repo(detached: bool = False) -> MagicMock:
    repo = MagicMock()
    repo.head.is_detached = detached
    repo.head.commit.hexsha = "a" * 40
    repo.head.commit.message = "test commit"
    repo.head.commit.author = "Test Author"
    repo.head.commit.committed_date = 0
    if not detached:
        repo.active_branch.name = "main"
    repo.git.rev_parse.return_value = "false"
    return repo


class TestCloneAuth:
    async def test_https_token_is_injected_only_for_the_clone(self, tmp_path, monkeypatch):
        cloner = GitRepoCloner(base_temp_dir=str(tmp_path))
        captured = {}

        def fake_clone(url, path, **kwargs):
            captured["url"] = url
            return _fake_repo()

        monkeypatch.setattr("utils.repo_clone.Repo.clone_from", fake_clone)
        metadata = await cloner.clone_repository(
            "https://github.com/acme/app.git", token="ghp_secret"
        )
        try:
            assert captured["url"] == "https://ghp_secret@github.com/acme/app.git"
            assert metadata["repository_url"] == "https://github.com/acme/app.git"
            assert "ghp_secret" not in str(metadata)
        finally:
            await cloner.cleanup_repository(metadata["local_path"])

    async def test_ssh_url_is_not_rewritten(self, tmp_path, monkeypatch):
        cloner = GitRepoCloner(base_temp_dir=str(tmp_path))
        captured = {}

        def fake_clone(url, path, **kwargs):
            captured["url"] = url
            return _fake_repo()

        monkeypatch.setattr("utils.repo_clone.Repo.clone_from", fake_clone)
        metadata = await cloner.clone_repository(
            "git@github.com:acme/app.git", token="ghp_secret"
        )
        try:
            assert captured["url"] == "git@github.com:acme/app.git"
        finally:
            await cloner.cleanup_repository(metadata["local_path"])

    async def test_detached_head_returns_none_branch(self, tmp_path, monkeypatch):
        cloner = GitRepoCloner(base_temp_dir=str(tmp_path))
        captured = {}

        def fake_clone(url, path, **kwargs):
            captured["url"] = url
            return _fake_repo(detached=True)

        monkeypatch.setattr("utils.repo_clone.Repo.clone_from", fake_clone)
        metadata = await cloner.clone_repository(
            "https://github.com/acme/app.git", commit_hash="b" * 40
        )
        try:
            assert metadata["branch"] is None
        finally:
            await cloner.cleanup_repository(metadata["local_path"])
```

- [ ] **Step 1.5: Run the compatibility tests**

```powershell
cd E:\Projects\ONYX\backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_compat.py -v
.\.venv\Scripts\python.exe -m ruff check services/scanning/base/config.py services/scanning/scanners/bandit_scanner.py utils/repo_clone.py tests/test_gate_compat.py
```

Expected: 7 tests pass; ruff reports no issues.

- [ ] **Step 1.6: Check for regressions in the existing clone tests**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_repo_clone_validation.py tests/test_credential_url_boundaries.py -v
```

Expected: all pass. If a test asserts the old Bandit flag shape, update only that assertion to the repeated-flag form.

---

## Task 2: Gate Models and Policy Engine

**Files:**
- Create: `backend/models/gate.py`
- Create: `backend/services/gate/__init__.py`
- Create: `backend/services/gate/policy.py`
- Create: `backend/tests/test_gate_models.py`
- Create: `backend/tests/test_gate_policy.py`

- [ ] **Step 2.1: Create `backend/models/gate.py`**

```python
"""API and persistence models for the ONYX PR security gate."""
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional

from beanie import Document
from pydantic import BaseModel, Field, field_validator
from pymongo import IndexModel

from models.base import SeverityLevel
from utils.datetime_utils import utc_now
from utils.url_redaction import has_embedded_credentials

GATE_PROFILE_VERSION = "gate-v1"


class GateStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"


class GateDecision(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    ERROR = "error"


DEFAULT_FAIL_ON_NEW = (SeverityLevel.CRITICAL, SeverityLevel.HIGH)
DEFAULT_WARN_ON_NEW = (SeverityLevel.MEDIUM, SeverityLevel.LOW, SeverityLevel.INFO)


class GatePolicy(BaseModel):
    """Effective gate policy. A severity in both lists is treated as failing."""
    fail_on_new: List[SeverityLevel] = Field(
        default_factory=lambda: list(DEFAULT_FAIL_ON_NEW)
    )
    warn_on_new: List[SeverityLevel] = Field(
        default_factory=lambda: list(DEFAULT_WARN_ON_NEW)
    )
    fail_on_scan_error: bool = True

    @field_validator("fail_on_new", "warn_on_new")
    @classmethod
    def _dedupe_preserving_order(cls, value: List[SeverityLevel]) -> List[SeverityLevel]:
        seen = set()
        result = []
        for severity in value:
            if severity not in seen:
                seen.add(severity)
                result.append(severity)
        return result


class GateFinding(BaseModel):
    """A finding reported by the gate, scoped to a changed file."""
    rule_id: str
    title: str
    description: str = ""
    severity: SeverityLevel
    source: str
    file: str
    line: int = Field(default=0, ge=0)


class GateSummary(BaseModel):
    new_total: int = 0
    new_by_severity: Dict[str, int] = Field(
        default_factory=lambda: {severity.value: 0 for severity in SeverityLevel}
    )
    changed_files: int = 0
    base_findings: int = 0
    head_findings: int = 0
    ignored_findings: int = 0


class GateRequest(BaseModel):
    repository_url: str
    head_repository_url: Optional[str] = None
    base_sha: str
    head_sha: str
    policy: GatePolicy = Field(default_factory=GatePolicy)
    force: bool = False

    @field_validator("repository_url", "head_repository_url")
    @classmethod
    def _validate_repository_url(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Repository URL is required")
        if has_embedded_credentials(value):
            raise ValueError("Repository URL must not embed credentials")
        return value

    @field_validator("base_sha", "head_sha")
    @classmethod
    def _validate_full_sha(cls, value: str) -> str:
        value = (value or "").strip()
        if (
            len(value) != 40
            or value != value.lower()
            or any(char not in "0123456789abcdef" for char in value)
        ):
            raise ValueError(
                "Commit SHA must be a full 40-character lowercase hexadecimal value"
            )
        return value


class GateResponse(BaseModel):
    gate_id: str
    status: GateStatus
    decision: Optional[GateDecision] = None
    reason: str = ""
    summary: GateSummary = Field(default_factory=GateSummary)
    new_findings: List[GateFinding] = Field(default_factory=list)
    policy: GatePolicy
    scanner_errors: List[str] = Field(default_factory=list)
    scanners_used: List[str] = Field(default_factory=list)
    repository_url: str
    base_sha: str
    head_sha: str
    profile_version: str
    created_at: datetime
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    reused: bool = False


class GateRun(Document):
    """Persisted gate execution."""
    gate_id: str
    project_id: str
    repository_url: str
    head_repository_url: Optional[str] = None
    base_sha: str
    head_sha: str
    profile_version: str = GATE_PROFILE_VERSION
    policy: GatePolicy = Field(default_factory=GatePolicy)
    policy_hash: str
    idempotency_key: str
    status: GateStatus = GateStatus.QUEUED
    decision: Optional[GateDecision] = None
    reason: str = ""
    new_findings: List[GateFinding] = Field(default_factory=list)
    scanner_errors: List[str] = Field(default_factory=list)
    scanners_used: List[str] = Field(default_factory=list)
    changed_files_count: int = 0
    base_findings_count: int = 0
    head_findings_count: int = 0
    ignored_findings_count: int = 0
    created_by: str
    created_at: datetime = Field(default_factory=utc_now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_seconds: Optional[float] = None
    error_message: Optional[str] = None

    class Settings:
        name = "gate_runs"
        indexes = [
            IndexModel([("gate_id", 1)], unique=True),
            IndexModel([("idempotency_key", 1)], unique=True),
            IndexModel([("repository_url", 1), ("head_sha", 1)]),
            IndexModel([("created_at", -1)]),
        ]

    def new_findings_by_severity(self) -> Dict[str, int]:
        counts = {severity.value: 0 for severity in SeverityLevel}
        for finding in self.new_findings:
            severity = finding.severity
            key = severity.value if isinstance(severity, SeverityLevel) else str(severity)
            counts[key] = counts.get(key, 0) + 1
        return counts

    def to_response(self, reused: bool = False) -> GateResponse:
        return GateResponse(
            gate_id=self.gate_id,
            status=self.status,
            decision=self.decision,
            reason=self.reason,
            summary=GateSummary(
                new_total=len(self.new_findings),
                new_by_severity=self.new_findings_by_severity(),
                changed_files=self.changed_files_count,
                base_findings=self.base_findings_count,
                head_findings=self.head_findings_count,
                ignored_findings=self.ignored_findings_count,
            ),
            new_findings=list(self.new_findings),
            policy=self.policy,
            scanner_errors=list(self.scanner_errors),
            scanners_used=list(self.scanners_used),
            repository_url=self.repository_url,
            base_sha=self.base_sha,
            head_sha=self.head_sha,
            profile_version=self.profile_version,
            created_at=self.created_at,
            completed_at=self.completed_at,
            error_message=self.error_message,
            reused=reused,
        )
```

Create `backend/services/gate/__init__.py`:

```python
"""ONYX pull-request security gate."""
```

- [ ] **Step 2.2: Create `backend/services/gate/policy.py`**

```python
"""Policy hashing and fail/pass/error evaluation for the PR gate."""
import hashlib
import json
from collections import Counter
from typing import Sequence, Tuple

from models.base import SeverityLevel
from models.gate import GateDecision, GateFinding, GatePolicy

_SEVERITY_ORDER = (
    SeverityLevel.CRITICAL,
    SeverityLevel.HIGH,
    SeverityLevel.MEDIUM,
    SeverityLevel.LOW,
    SeverityLevel.INFO,
)


def compute_policy_hash(policy: GatePolicy) -> str:
    """Return a stable hash of the security-relevant policy fields."""
    canonical = json.dumps(
        {
            "fail_on_new": sorted(severity.value for severity in policy.fail_on_new),
            "warn_on_new": sorted(severity.value for severity in policy.warn_on_new),
            "fail_on_scan_error": policy.fail_on_scan_error,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def evaluate_policy(
    new_findings: Sequence[GateFinding],
    scanner_errors: Sequence[str],
    policy: GatePolicy,
) -> Tuple[GateDecision, str]:
    """Evaluate a completed scan.

    Scan errors win over findings when the policy fails closed. A severity that
    appears in both lists fails, because ``fail_on_new`` is checked first.
    """
    if scanner_errors and policy.fail_on_scan_error:
        return (
            GateDecision.ERROR,
            f"Gate scan failed: {len(scanner_errors)} scanner error(s)",
        )

    failing_severities = set(policy.fail_on_new)
    failing = [
        finding for finding in new_findings
        if finding.severity in failing_severities
    ]
    if failing:
        counts = Counter(finding.severity.value for finding in failing)
        detail = ", ".join(
            f"{counts[severity.value]} {severity.value}"
            for severity in _SEVERITY_ORDER
            if counts.get(severity.value)
        )
        return GateDecision.FAIL, f"New blocking findings: {detail}"

    if new_findings:
        return (
            GateDecision.PASS,
            f"{len(new_findings)} new non-blocking finding(s)",
        )

    if scanner_errors:
        return (
            GateDecision.PASS,
            f"Scan completed with {len(scanner_errors)} scanner error(s)",
        )

    return GateDecision.PASS, "No new findings in changed files"
```

- [ ] **Step 2.3: Write model tests**

Create `backend/tests/test_gate_models.py`:

```python
"""Tests for gate request/response models and the GateRun document."""
import pytest
from pydantic import ValidationError

from models.base import SeverityLevel
from models.gate import (
    GateDecision,
    GateFinding,
    GatePolicy,
    GateRequest,
    GateRun,
    GateStatus,
)

SHA_A = "a" * 40
SHA_B = "b" * 40


def _request(**overrides):
    values = {
        "repository_url": "https://github.com/acme/app",
        "base_sha": SHA_A,
        "head_sha": SHA_B,
    }
    values.update(overrides)
    return GateRequest(**values)


class TestGateRequest:
    def test_accepts_a_valid_request(self):
        request = _request()
        assert request.base_sha == SHA_A
        assert request.force is False
        assert request.policy.fail_on_new == [SeverityLevel.CRITICAL, SeverityLevel.HIGH]

    def test_rejects_short_sha(self):
        with pytest.raises(ValidationError, match="40-character"):
            _request(base_sha="abc")

    def test_rejects_uppercase_sha(self):
        with pytest.raises(ValidationError, match="lowercase"):
            _request(head_sha=SHA_B.upper())

    def test_rejects_non_hex_sha(self):
        with pytest.raises(ValidationError):
            _request(head_sha="z" * 40)

    def test_rejects_embedded_credentials(self):
        with pytest.raises(ValidationError, match="must not embed credentials"):
            _request(repository_url="https://ghp_secret@github.com/acme/app")

    def test_rejects_blank_repository(self):
        with pytest.raises(ValidationError):
            _request(repository_url="   ")

    def test_policy_dedupes_severities(self):
        policy = GatePolicy(
            fail_on_new=[SeverityLevel.HIGH, SeverityLevel.HIGH, SeverityLevel.CRITICAL]
        )
        assert policy.fail_on_new == [SeverityLevel.HIGH, SeverityLevel.CRITICAL]


class TestGateRun:
    def _run(self, **overrides):
        values = {
            "gate_id": "gate-1",
            "project_id": "project-1",
            "repository_url": "https://github.com/acme/app",
            "base_sha": SHA_A,
            "head_sha": SHA_B,
            "policy_hash": "policy-hash",
            "idempotency_key": "key",
            "created_by": "user-1",
        }
        values.update(overrides)
        # Beanie 1.30 needs an initialized collection for normal construction;
        # these tests only exercise field defaults and response mapping.
        return GateRun.model_construct(**values)

    def test_defaults_are_queued(self):
        run = self._run()
        assert run.status == GateStatus.QUEUED
        assert run.decision is None
        assert run.new_findings == []

    def test_response_counts_new_findings_by_severity(self):
        run = self._run(
            new_findings=[
                GateFinding(
                    rule_id="r1", title="Critical", description="d",
                    severity=SeverityLevel.CRITICAL, source="semgrep",
                    file="a.py", line=10,
                ),
                GateFinding(
                    rule_id="r2", title="Low", description="d",
                    severity=SeverityLevel.LOW, source="bandit",
                    file="b.py", line=20,
                ),
            ],
            status=GateStatus.FAILED,
            decision=GateDecision.FAIL,
            reason="New blocking findings: 1 critical",
            changed_files_count=3,
            base_findings_count=7,
            head_findings_count=9,
            ignored_findings_count=8,
        )
        response = run.to_response(reused=True)
        assert response.reused is True
        assert response.summary.new_total == 2
        assert response.summary.new_by_severity["critical"] == 1
        assert response.summary.new_by_severity["low"] == 1
        assert response.summary.new_by_severity["high"] == 0
        assert response.summary.changed_files == 3
        assert response.status == GateStatus.FAILED
        assert response.decision == GateDecision.FAIL
```

- [ ] **Step 2.4: Write policy tests**

Create `backend/tests/test_gate_policy.py`:

```python
"""Tests for gate policy hashing and decision evaluation."""
from models.base import SeverityLevel
from models.gate import GateDecision, GateFinding, GatePolicy
from services.gate.policy import compute_policy_hash, evaluate_policy


def _finding(severity: SeverityLevel, rule_id: str = "rule") -> GateFinding:
    return GateFinding(
        rule_id=rule_id,
        title="Finding",
        description="Description",
        severity=severity,
        source="semgrep",
        file="src/app.py",
        line=1,
    )


class TestPolicyHash:
    def test_is_stable_across_order(self):
        first = GatePolicy(
            fail_on_new=[SeverityLevel.HIGH, SeverityLevel.CRITICAL],
            warn_on_new=[SeverityLevel.LOW, SeverityLevel.MEDIUM, SeverityLevel.INFO],
        )
        second = GatePolicy(
            fail_on_new=[SeverityLevel.CRITICAL, SeverityLevel.HIGH],
            warn_on_new=[SeverityLevel.INFO, SeverityLevel.LOW, SeverityLevel.MEDIUM],
        )
        assert compute_policy_hash(first) == compute_policy_hash(second)

    def test_changes_when_failure_threshold_changes(self):
        first = GatePolicy(fail_on_new=[SeverityLevel.HIGH])
        second = GatePolicy(fail_on_new=[SeverityLevel.CRITICAL])
        assert compute_policy_hash(first) != compute_policy_hash(second)


class TestEvaluatePolicy:
    def test_no_findings_passes(self):
        decision, reason = evaluate_policy([], [], GatePolicy())
        assert decision == GateDecision.PASS
        assert reason == "No new findings in changed files"

    def test_new_critical_fails_with_counts(self):
        decision, reason = evaluate_policy(
            [_finding(SeverityLevel.CRITICAL), _finding(SeverityLevel.HIGH)],
            [],
            GatePolicy(),
        )
        assert decision == GateDecision.FAIL
        assert "1 critical" in reason
        assert "1 high" in reason

    def test_new_medium_warns_but_passes(self):
        decision, reason = evaluate_policy(
            [_finding(SeverityLevel.MEDIUM)], [], GatePolicy()
        )
        assert decision == GateDecision.PASS
        assert "non-blocking" in reason

    def test_scan_error_fails_closed_by_default(self):
        decision, _ = evaluate_policy([], ["semgrep: timeout"], GatePolicy())
        assert decision == GateDecision.ERROR

    def test_scan_error_can_be_allowed(self):
        policy = GatePolicy(fail_on_scan_error=False)
        decision, _ = evaluate_policy([], ["semgrep: timeout"], policy)
        assert decision == GateDecision.PASS

    def test_fail_wins_when_severity_is_in_both_lists(self):
        policy = GatePolicy(
            fail_on_new=[SeverityLevel.HIGH],
            warn_on_new=[SeverityLevel.HIGH],
        )
        decision, _ = evaluate_policy([_finding(SeverityLevel.HIGH)], [], policy)
        assert decision == GateDecision.FAIL

    def test_custom_failure_threshold(self):
        policy = GatePolicy(fail_on_new=[SeverityLevel.MEDIUM])
        decision, _ = evaluate_policy([_finding(SeverityLevel.MEDIUM)], [], policy)
        assert decision == GateDecision.FAIL
```

- [ ] **Step 2.5: Run the model and policy tests**

```powershell
cd E:\Projects\ONYX\backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_models.py tests/test_gate_policy.py -v
.\.venv\Scripts\python.exe -m ruff check models/gate.py services/gate tests/test_gate_models.py tests/test_gate_policy.py
```

Expected: all tests pass; ruff reports no issues. If Pydantic rejects `Dict[str, int]` on Python 3.14, use `dict[str, int]`; the project already targets 3.13.

---

## Task 3: Changed-File Detection and Finding Matching

**Files:**
- Create: `backend/services/gate/diff.py`
- Create: `backend/services/gate/matching.py`
- Create: `backend/tests/test_gate_diff.py`
- Create: `backend/tests/test_gate_matching.py`

- [ ] **Step 3.1: Create `backend/services/gate/diff.py`**

```python
"""Path normalization and changed-file detection for the PR gate."""
import hashlib
import os
from pathlib import Path
from typing import Dict, Optional, Set

IGNORED_DIRECTORIES = frozenset({
    ".git",
    "node_modules",
    "vendor",
    ".venv",
    "venv",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    "dist",
    "build",
    ".next",
    "target",
})


def normalize_relative_path(value: str, root: str | Path) -> Optional[str]:
    """Normalize a scanner path to a forward-slash path relative to ``root``.

    Returns None for empty paths, traversal attempts, and paths outside the
    clone root. Absolute paths are accepted only when they resolve inside root.
    """
    if not value:
        return None

    raw = str(value).replace("\\", "/").strip()
    if not raw:
        return None

    root_path = Path(root).resolve()
    candidate = Path(raw)
    if candidate.is_absolute():
        try:
            raw = candidate.resolve().relative_to(root_path).as_posix()
        except (OSError, ValueError):
            return None

    while raw.startswith("./"):
        raw = raw[2:]
    raw = raw.lstrip("/")

    parts = [part for part in raw.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        return None
    return "/".join(parts)


def hash_tree(root: str | Path) -> Dict[str, str]:
    """Return SHA-256 hashes for every regular file under ``root``.

    Ignored directories are not walked. Symlinks are skipped so a repository
    cannot make the gate hash files outside the clone root.
    """
    root_path = Path(root)
    if not root_path.is_dir():
        return {}

    hashes: Dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root_path):
        dirnames[:] = sorted(
            name for name in dirnames if name not in IGNORED_DIRECTORIES
        )
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if path.is_symlink() or not path.is_file():
                continue
            relative = path.relative_to(root_path).as_posix()
            digest = hashlib.sha256()
            try:
                with path.open("rb") as handle:
                    for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                        digest.update(chunk)
            except OSError:
                continue
            hashes[relative] = digest.hexdigest()
    return hashes


def detect_changed_files(
    base_root: str | Path,
    head_root: str | Path,
) -> Set[str]:
    """Return paths added, deleted, or modified between two working trees."""
    base_hashes = hash_tree(base_root)
    head_hashes = hash_tree(head_root)

    changed = {
        path for path, digest in base_hashes.items()
        if head_hashes.get(path) != digest
    }
    changed.update(path for path in head_hashes if path not in base_hashes)
    return changed
```

- [ ] **Step 3.2: Create `backend/services/gate/matching.py`**

```python
"""Finding keys, deduplication, and base/head comparison for the gate."""
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Sequence, Set, Tuple

from models.base import SeverityLevel
from models.gate import GateFinding
from services.gate.diff import normalize_relative_path
from services.scanning.base.models import Finding

_SEVERITY_ORDER = {
    SeverityLevel.CRITICAL: 0,
    SeverityLevel.HIGH: 1,
    SeverityLevel.MEDIUM: 2,
    SeverityLevel.LOW: 3,
    SeverityLevel.INFO: 4,
}


@dataclass(frozen=True)
class FindingKey:
    rule_id: str
    file: str


@dataclass
class ComparisonResult:
    new_findings: List[GateFinding] = field(default_factory=list)
    existing_count: int = 0
    fixed_count: int = 0
    scoped_base_count: int = 0
    scoped_head_count: int = 0
    ignored_findings: int = 0


def finding_line(finding: Finding) -> int:
    """Read a line number from the inconsistent scanner location shapes."""
    location = finding.location or {}
    for key in ("line", "line_start", "line_number"):
        value = location.get(key)
        if value in (None, ""):
            continue
        try:
            line = int(value)
        except (TypeError, ValueError):
            continue
        if line >= 0:
            return line
    return 0


def finding_key(finding: Finding, root: str | Path) -> Optional[FindingKey]:
    """Build the gate matching key, or None when the path is unusable."""
    location = finding.location or {}
    raw_path = location.get("file") or location.get("file_path") or ""
    normalized = normalize_relative_path(str(raw_path), root)
    if not normalized:
        return None
    rule_id = (finding.rule_id or finding.title or "unknown").strip() or "unknown"
    return FindingKey(rule_id=rule_id, file=normalized)


def dedupe_findings(findings: Sequence[Finding], root: str | Path) -> List[Finding]:
    """Drop exact duplicates within one scan.

    Identity is (rule id, relative file, line, title). Findings without a usable
    path cannot be deduplicated safely and are kept.
    """
    seen = set()
    result: List[Finding] = []
    for finding in findings:
        key = finding_key(finding, root)
        if key is None:
            result.append(finding)
            continue
        dedupe_key = (
            key.rule_id,
            key.file,
            finding_line(finding),
            (finding.title or "").strip(),
        )
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        result.append(finding)
    return result


def compare_findings(
    base_findings: Sequence[Finding],
    base_root: str | Path,
    head_findings: Sequence[Finding],
    head_root: str | Path,
    changed_files: Set[str],
) -> ComparisonResult:
    """Compare scoped findings with a count-based multiset difference.

    A line shift does not create a new finding. A second instance of the same
    rule in the same file does. Head findings outside the changed-file set are
    counted as ignored; base findings outside it are not compared at all.
    """
    result = ComparisonResult()

    base_counts: Counter[FindingKey] = Counter()
    for finding in base_findings:
        key = finding_key(finding, base_root)
        if key is None or key.file not in changed_files:
            continue
        base_counts[key] += 1

    head_counts: Counter[FindingKey] = Counter()
    scoped_head: List[Tuple[FindingKey, Finding]] = []
    for finding in head_findings:
        key = finding_key(finding, head_root)
        if key is None or key.file not in changed_files:
            result.ignored_findings += 1
            continue
        head_counts[key] += 1
        scoped_head.append((key, finding))

    result.scoped_base_count = sum(base_counts.values())
    result.scoped_head_count = len(scoped_head)
    new_counts = head_counts - base_counts
    result.existing_count = sum((base_counts & head_counts).values())
    result.fixed_count = sum((base_counts - head_counts).values())

    remaining = Counter(new_counts)
    new_findings: List[GateFinding] = []
    for key, finding in scoped_head:
        if remaining.get(key, 0) <= 0:
            continue
        remaining[key] -= 1
        new_findings.append(_to_gate_finding(finding, key))

    new_findings.sort(
        key=lambda item: (
            _SEVERITY_ORDER.get(item.severity, 99),
            item.file,
            item.line,
            item.rule_id,
        )
    )
    result.new_findings = new_findings
    return result


def _to_gate_finding(finding: Finding, key: FindingKey) -> GateFinding:
    severity = finding.severity
    if not isinstance(severity, SeverityLevel):
        severity = SeverityLevel(severity)
    return GateFinding(
        rule_id=key.rule_id,
        title=(finding.title or key.rule_id)[:200],
        description=(finding.description or "")[:500],
        severity=severity,
        source=finding.source,
        file=key.file,
        line=finding_line(finding),
    )
```

- [ ] **Step 3.3: Write changed-file tests**

Create `backend/tests/test_gate_diff.py`:

```python
"""Tests for path normalization and changed-file detection."""
from pathlib import Path

from services.gate.diff import (
    detect_changed_files,
    hash_tree,
    normalize_relative_path,
)


def _write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class TestNormalizeRelativePath:
    def test_relative_path(self, tmp_path):
        assert normalize_relative_path("src/app.py", tmp_path) == "src/app.py"

    def test_backslashes_and_leading_dot_slash(self, tmp_path):
        assert normalize_relative_path(".\\src\\app.py", tmp_path) == "src/app.py"

    def test_absolute_path_inside_root(self, tmp_path):
        target = _write(tmp_path, "src/app.py", "print(1)")
        assert normalize_relative_path(str(target), tmp_path) == "src/app.py"

    def test_absolute_path_outside_root(self, tmp_path):
        outside = tmp_path.parent / "outside_onyx_gate.py"
        outside.write_text("x", encoding="utf-8")
        assert normalize_relative_path(str(outside), tmp_path) is None

    def test_rejects_traversal(self, tmp_path):
        assert normalize_relative_path("../../etc/passwd", tmp_path) is None

    def test_rejects_empty(self, tmp_path):
        assert normalize_relative_path("", tmp_path) is None


class TestHashTree:
    def test_skips_ignored_directories(self, tmp_path):
        _write(tmp_path, "src/app.py", "print(1)")
        _write(tmp_path, "node_modules/pkg/index.js", "x")
        _write(tmp_path, ".git/config", "x")
        _write(tmp_path, "target/out.bin", "x")

        hashes = hash_tree(tmp_path)
        assert "src/app.py" in hashes
        assert not any(
            path.startswith(("node_modules/", ".git/", "target/"))
            for path in hashes
        )

    def test_missing_root_returns_empty_dict(self, tmp_path):
        assert hash_tree(tmp_path / "missing") == {}


class TestDetectChangedFiles:
    def test_detects_modified_added_and_deleted(self, tmp_path):
        base = tmp_path / "base"
        head = tmp_path / "head"
        _write(base, "same.py", "same")
        _write(head, "same.py", "same")
        _write(base, "changed.py", "old")
        _write(head, "changed.py", "new")
        _write(base, "deleted.py", "gone")
        _write(head, "added.py", "new")

        assert detect_changed_files(base, head) == {
            "changed.py",
            "deleted.py",
            "added.py",
        }

    def test_identical_trees_have_no_changes(self, tmp_path):
        base = tmp_path / "base"
        head = tmp_path / "head"
        _write(base, "app.py", "same")
        _write(head, "app.py", "same")
        assert detect_changed_files(base, head) == set()
```

- [ ] **Step 3.4: Write matching tests**

Create `backend/tests/test_gate_matching.py`:

```python
"""Tests for count-based finding matching."""
from models.base import Severity
from services.gate.matching import (
    FindingKey,
    compare_findings,
    dedupe_findings,
    finding_key,
)
from services.scanning.base.models import Finding


def _finding(
    rule_id: str = "R1",
    file: str = "src/app.py",
    line: int = 10,
    severity: Severity = Severity.HIGH,
    title: str = "Test finding",
) -> Finding:
    return Finding(
        id=f"{rule_id}-{file}-{line}",
        source="semgrep",
        rule_id=rule_id,
        title=title,
        description="Description",
        severity=severity,
        confidence="HIGH",
        location={"file": file, "line": line},
    )


class TestFindingKey:
    def test_normalizes_backslashes(self, tmp_path):
        key = finding_key(_finding(file="src\\app.py"), tmp_path)
        assert key == FindingKey(rule_id="R1", file="src/app.py")

    def test_falls_back_to_title(self, tmp_path):
        key = finding_key(_finding(rule_id="", title="SQL Injection"), tmp_path)
        assert key.rule_id == "SQL Injection"

    def test_rejects_traversal(self, tmp_path):
        assert finding_key(_finding(file="../outside.py"), tmp_path) is None


class TestDedupeFindings:
    def test_drops_identical_findings(self, tmp_path):
        assert len(dedupe_findings([_finding(), _finding()], tmp_path)) == 1

    def test_keeps_different_lines(self, tmp_path):
        findings = [_finding(line=10), _finding(line=20)]
        assert len(dedupe_findings(findings, tmp_path)) == 2


class TestCompareFindings:
    def test_line_shift_is_not_new(self, tmp_path):
        result = compare_findings(
            [_finding(line=10)], tmp_path,
            [_finding(line=12)], tmp_path,
            {"src/app.py"},
        )
        assert result.new_findings == []
        assert result.existing_count == 1
        assert result.fixed_count == 0

    def test_second_instance_is_new(self, tmp_path):
        result = compare_findings(
            [_finding(line=10)], tmp_path,
            [_finding(line=10), _finding(line=20)], tmp_path,
            {"src/app.py"},
        )
        assert len(result.new_findings) == 1
        assert result.existing_count == 1

    def test_fixed_instance_is_counted(self, tmp_path):
        result = compare_findings(
            [_finding(line=10), _finding(line=20)], tmp_path,
            [_finding(line=10)], tmp_path,
            {"src/app.py"},
        )
        assert result.fixed_count == 1
        assert result.new_findings == []

    def test_findings_outside_changed_files_are_ignored(self, tmp_path):
        result = compare_findings(
            [_finding(file="other.py")], tmp_path,
            [_finding(file="other.py")], tmp_path,
            {"src/app.py"},
        )
        assert result.ignored_findings == 1
        assert result.existing_count == 0

    def test_findings_without_a_path_are_ignored(self, tmp_path):
        finding = _finding()
        finding.location = {}
        result = compare_findings([], tmp_path, [finding], tmp_path, {"src/app.py"})
        assert result.ignored_findings == 1

    def test_output_is_ordered_by_severity_then_file(self, tmp_path):
        result = compare_findings(
            [], tmp_path,
            [
                _finding(rule_id="low", severity=Severity.LOW, file="b.py"),
                _finding(rule_id="critical", severity=Severity.CRITICAL, file="a.py"),
                _finding(rule_id="high", severity=Severity.HIGH, file="c.py"),
            ],
            tmp_path,
            {"a.py", "b.py", "c.py"},
        )
        assert [finding.rule_id for finding in result.new_findings] == [
            "critical",
            "high",
            "low",
        ]

    def test_absolute_head_path_matches_relative_base(self, tmp_path):
        head_root = tmp_path / "head"
        head_root.mkdir()
        absolute = str(head_root / "src" / "app.py")
        result = compare_findings(
            [_finding(file="src\\app.py")], tmp_path,
            [_finding(file=absolute)], head_root,
            {"src/app.py"},
        )
        assert result.new_findings == []
        assert result.existing_count == 1
```

- [ ] **Step 3.5: Run the diff and matching tests**

```powershell
cd E:\Projects\ONYX\backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_diff.py tests/test_gate_matching.py -v
.\.venv\Scripts\python.exe -m ruff check services/gate/diff.py services/gate/matching.py tests/test_gate_diff.py tests/test_gate_matching.py
```

Expected: all tests pass; ruff reports no issues.

---

## Task 4: Gate Scanner Runner

**Files:**
- Modify: `backend/config.py`
- Create: `backend/services/gate/scanner.py`
- Create: `backend/tests/test_gate_scanner.py`

- [ ] **Step 4.1: Add the gate settings**

The scanner needs these settings, so add them now. In `backend/config.py`, directly after the `git_scan_timeout` field:

```python
    # PR security gate
    gate_enabled: bool = Field(default=True, env="GATE_ENABLED")
    gate_scan_timeout_seconds: int = Field(default=600, env="GATE_SCAN_TIMEOUT_SECONDS")
    gate_semgrep_rules: str = Field(default="p/ci", env="GATE_SEMGREP_RULES")
```

Do not remove or rename any existing setting.

- [ ] **Step 4.2: Create `backend/services/gate/scanner.py`**

```python
"""Gate-profile scanner execution with suppressions and deduplication."""
import asyncio
import logging
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from config import settings
from services.gate.matching import dedupe_findings
from services.scanning.base.config import ScanConfig
from services.scanning.base.models import Finding
from services.scanning.engine.suppression import SuppressionEngine
from services.scanning.scanners import (
    BanditScanner,
    DetectSecretsScanner,
    GitLeaksScanner,
    SemgrepScanner,
)
from services.scanning.scanners.base_scanner import BaseScanner
from utils.scrub import scrub_text

logger = logging.getLogger(__name__)

_AVAILABILITY_TIMEOUT_SECONDS = 30


@dataclass
class GateScanOutcome:
    findings: List[Finding] = field(default_factory=list)
    scanners_used: List[str] = field(default_factory=list)
    scanner_errors: List[str] = field(default_factory=list)


def build_gate_scan_config() -> ScanConfig:
    """Build the fixed gate profile configuration."""
    return ScanConfig(
        scan_timeout=settings.gate_scan_timeout_seconds,
        semgrep_timeout=settings.gate_scan_timeout_seconds,
    )


def build_gate_scanners() -> Dict[str, BaseScanner]:
    """Instantiate the v1 gate scanner profile."""
    config = build_gate_scan_config()
    return {
        "bandit": BanditScanner(config),
        "detect-secrets": DetectSecretsScanner(config),
        "gitleaks": GitLeaksScanner(config),
        "semgrep": SemgrepScanner(config),
    }


def _scanner_kwargs(name: str) -> Dict[str, object]:
    if name == "semgrep":
        return {"rules": settings.gate_semgrep_rules}
    if name == "gitleaks":
        return {"no_git": True}
    return {}


async def _safe_available(
    name: str,
    scanner: BaseScanner,
) -> tuple[bool, Optional[str]]:
    try:
        available = bool(
            await asyncio.wait_for(
                scanner.is_available(),
                timeout=_AVAILABILITY_TIMEOUT_SECONDS,
            )
        )
        return available, None
    except Exception as exc:
        safe_error = scrub_text(str(exc), limit=200) or type(exc).__name__
        logger.warning(
            "Gate scanner availability check failed for %s: %s",
            name,
            safe_error,
        )
        return False, f"{name}: availability check failed: {safe_error}"


async def run_gate_scan(
    root: str | Path,
    scanners: Optional[Dict[str, BaseScanner]] = None,
) -> GateScanOutcome:
    """Scan one working tree with the gate profile.

    Available scanners run concurrently. An unavailable scanner is skipped; an
    availability-check failure or a failed scan is recorded and does not hide
    findings from the other scanners. The commit's own suppression file is
    applied before deduplication.
    """
    root_path = Path(root)
    outcome = GateScanOutcome()
    scanner_map = scanners if scanners is not None else build_gate_scanners()

    availability = await asyncio.gather(
        *(_safe_available(name, scanner) for name, scanner in scanner_map.items())
    )
    available = []
    for (name, scanner), (is_available, error) in zip(
        scanner_map.items(), availability
    ):
        if error:
            outcome.scanner_errors.append(error)
        if is_available:
            available.append((name, scanner))

    if not available:
        outcome.scanner_errors.append("No gate scanners are available")
        return outcome

    scan_id = f"gate-{uuid.uuid4().hex[:12]}"

    async def _run_one(name: str, scanner: BaseScanner):
        try:
            findings = await asyncio.wait_for(
                scanner.scan(
                    str(root_path),
                    f"{scan_id}-{name}",
                    **_scanner_kwargs(name),
                ),
                timeout=settings.gate_scan_timeout_seconds,
            )
            return name, list(findings), None
        except Exception as exc:
            safe_error = scrub_text(str(exc), limit=300) or type(exc).__name__
            logger.warning("Gate scanner %s failed: %s", name, safe_error)
            return name, [], f"{name}: {safe_error}"

    results = await asyncio.gather(
        *(_run_one(name, scanner) for name, scanner in available)
    )

    findings: List[Finding] = []
    for name, scanner_findings, error in results:
        outcome.scanners_used.append(name)
        if error:
            outcome.scanner_errors.append(error)
        findings.extend(scanner_findings)

    config = build_gate_scan_config()
    suppression_path = root_path / config.suppression_file
    if suppression_path.is_file():
        engine = SuppressionEngine(str(suppression_path))
        findings = engine.apply(findings)
        logger.info(
            "Applied %d suppression rule(s) from %s",
            len(engine.rules),
            suppression_path.name,
        )

    outcome.findings = dedupe_findings(findings, root_path)
    return outcome
```

- [ ] **Step 4.3: Write the scanner runner tests**

Create `backend/tests/test_gate_scanner.py`:

```python
"""Tests for gate-profile scanner execution."""
from config import settings
from services.gate.scanner import build_gate_scan_config, run_gate_scan
from services.scanning.base.models import Finding, Severity


class FakeScanner:
    def __init__(
        self,
        findings=None,
        error=None,
        available=True,
        availability_error=None,
    ):
        self.findings = findings or []
        self.error = error
        self.available = available
        self.availability_error = availability_error
        self.calls = []

    async def is_available(self):
        if self.availability_error:
            raise RuntimeError(self.availability_error)
        return self.available

    async def scan(self, target, scan_id, **kwargs):
        self.calls.append({"target": target, "scan_id": scan_id, "kwargs": kwargs})
        if self.error:
            raise RuntimeError(self.error)
        return list(self.findings)


def _finding(
    rule_id: str = "R1",
    file: str = "src/app.py",
    source: str = "semgrep",
    severity: Severity = Severity.HIGH,
) -> Finding:
    return Finding(
        id=f"{source}-{rule_id}",
        source=source,
        rule_id=rule_id,
        title="Test finding",
        description="Description",
        severity=severity,
        confidence="HIGH",
        location={"file": file, "line": 1},
    )


class TestGateScanConfig:
    def test_uses_gate_timeout_for_all_scanners(self):
        config = build_gate_scan_config()
        assert config.scan_timeout == settings.gate_scan_timeout_seconds
        assert config.semgrep_timeout == settings.gate_scan_timeout_seconds

    def test_gate_settings_have_safe_defaults(self):
        assert settings.gate_enabled is True
        assert settings.gate_scan_timeout_seconds > 0
        assert settings.gate_semgrep_rules


class TestRunGateScan:
    async def test_collects_findings_and_reports_scanners_used(self, tmp_path):
        first = FakeScanner(findings=[_finding("R1")])
        second = FakeScanner(findings=[_finding("R2", source="bandit")])

        outcome = await run_gate_scan(tmp_path, {"alpha": first, "beta": second})

        assert len(outcome.findings) == 2
        assert outcome.scanners_used == ["alpha", "beta"]
        assert outcome.scanner_errors == []

    async def test_skips_unavailable_scanners(self, tmp_path):
        available = FakeScanner(findings=[_finding()])
        unavailable = FakeScanner(available=False)

        outcome = await run_gate_scan(tmp_path, {"a": available, "b": unavailable})

        assert outcome.scanners_used == ["a"]
        assert unavailable.calls == []

    async def test_no_available_scanners_is_an_error(self, tmp_path):
        outcome = await run_gate_scan(
            tmp_path, {"a": FakeScanner(available=False)}
        )
        assert outcome.findings == []
        assert outcome.scanner_errors == ["No gate scanners are available"]

    async def test_availability_check_error_is_recorded(self, tmp_path):
        broken = FakeScanner(availability_error="cannot check")
        working = FakeScanner(findings=[_finding()])

        outcome = await run_gate_scan(
            tmp_path, {"broken": broken, "good": working}
        )

        assert len(outcome.findings) == 1
        assert outcome.scanners_used == ["good"]
        assert any(
            "broken" in error and "cannot check" in error
            for error in outcome.scanner_errors
        )

    async def test_scanner_error_does_not_hide_other_findings(self, tmp_path):
        failing = FakeScanner(error="boom")
        working = FakeScanner(findings=[_finding()])

        outcome = await run_gate_scan(tmp_path, {"bad": failing, "good": working})

        assert len(outcome.findings) == 1
        assert outcome.scanners_used == ["bad", "good"]
        assert any("bad: boom" in error for error in outcome.scanner_errors)

    async def test_scanner_specific_options(self, tmp_path):
        semgrep = FakeScanner()
        gitleaks = FakeScanner()

        await run_gate_scan(tmp_path, {"semgrep": semgrep, "gitleaks": gitleaks})

        assert semgrep.calls[0]["kwargs"]["rules"] == settings.gate_semgrep_rules
        assert gitleaks.calls[0]["kwargs"]["no_git"] is True

    async def test_applies_suppressions_from_the_scanned_tree(self, tmp_path):
        (tmp_path / ".security-suppressions.yaml").write_text(
            "suppressions:\n"
            "  - id: accept-r1\n"
            "    description: accepted\n"
            "    rule_ids:\n"
            "      - R1\n",
            encoding="utf-8",
        )
        scanner = FakeScanner(findings=[_finding("R1"), _finding("R2")])

        outcome = await run_gate_scan(tmp_path, {"semgrep": scanner})

        assert [finding.rule_id for finding in outcome.findings] == ["R2"]

    async def test_dedupes_identical_findings(self, tmp_path):
        scanner = FakeScanner(findings=[_finding(), _finding()])

        outcome = await run_gate_scan(tmp_path, {"semgrep": scanner})

        assert len(outcome.findings) == 1
```

- [ ] **Step 4.4: Run the scanner tests**

```powershell
cd E:\Projects\ONYX\backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_scanner.py -v
.\.venv\Scripts\python.exe -m ruff check config.py services/gate/scanner.py tests/test_gate_scanner.py
```

Expected: all tests pass; ruff reports no issues. If `settings.gate_enabled` is false in the local `.env`, the defaults test fails; fix the local `.env`, not the test.

---

## Task 5: Gate Service

**Files:**
- Create: `backend/services/gate/service.py`
- Create: `backend/tests/test_gate_service.py`

- [ ] **Step 5.1: Create `backend/services/gate/service.py`**

```python
"""Project resolution, idempotency, and orchestration for the PR gate."""
import hashlib
import logging
import uuid
from typing import Optional
from urllib.parse import urlparse

from pymongo.errors import DuplicateKeyError

from models.gate import (
    GATE_PROFILE_VERSION,
    GateDecision,
    GateRequest,
    GateRun,
    GateStatus,
)
from models.project import Project
from services.gate.diff import detect_changed_files
from services.gate.matching import compare_findings
from services.gate.policy import compute_policy_hash, evaluate_policy
from services.gate.scanner import run_gate_scan
from services.infrastructure.project_service import ProjectService
from utils.datetime_utils import ensure_utc, utc_now
from utils.repo_clone import GitRepoCloner, RepoCloneError, validate_repo_url
from utils.scrub import scrub_text

logger = logging.getLogger(__name__)

PROFILE_VERSION = GATE_PROFILE_VERSION
project_service = ProjectService()


class GateError(Exception):
    """Base class for expected gate failures."""


class GateValidationError(GateError):
    """The request cannot be scanned as supplied."""


class GateProjectNotFound(GateError):
    """No ONYX project is registered for the repository."""


class GatePermissionDenied(GateError):
    """The caller does not have project scan permission."""


class GateNotFound(GateError):
    """The gate run does not exist or is not visible to the caller."""


def _normalize_scp_url(value: str) -> Optional[str]:
    """Convert ``git@host:path`` to a canonical ``ssh://`` URL.

    ``urlparse`` treats SCP-style remotes as opaque paths, which would make
    host matching and idempotency depend on how the caller spelled the URL.
    """
    if "://" in value or "@" not in value or ":" not in value:
        return None
    user, rest = value.split("@", 1)
    host, path = rest.split(":", 1)
    path = path.strip("/")
    if not user or not host or not path:
        return None
    if path.endswith(".git"):
        path = path[:-4]
    return f"ssh://{user}@{host.lower()}/{path}"


def normalize_repository_url(url: str) -> str:
    """Normalize a repository URL for storage and idempotency.

    Drops a trailing ``.git`` and trailing slash, lowercases the host, and
    removes credentials through :func:`validate_repo_url` before this point.
    """
    value = url.strip()
    scp_url = _normalize_scp_url(value)
    if scp_url is not None:
        return scp_url

    parsed = urlparse(value)
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()
    if not scheme or not host:
        return value.rstrip("/")

    host_for_url = f"[{host}]" if ":" in host else host
    netloc = host_for_url
    if parsed.port:
        netloc = f"{host_for_url}:{parsed.port}"
    if scheme == "ssh" and parsed.username and parsed.password is None:
        netloc = f"{parsed.username}@{netloc}"
    path = parsed.path.rstrip("/")
    if path.endswith(".git"):
        path = path[:-4]
    return f"{scheme}://{netloc}{path}"


def repository_url_variants(url: str) -> list[str]:
    """Return stored-URL forms that should match the same repository."""
    normalized = normalize_repository_url(url)
    variants = {
        url.strip(),
        url.strip().rstrip("/"),
        normalized,
        normalized + "/",
        normalized + ".git",
        normalized + ".git/",
    }
    parsed = urlparse(normalized)
    if parsed.scheme == "ssh" and parsed.username and parsed.hostname and not parsed.port:
        scp_form = f"{parsed.username}@{parsed.hostname}:{parsed.path.lstrip('/')}"
        variants.update({scp_form, scp_form + ".git", scp_form + "/"})
    return [variant for variant in variants if variant]


async def resolve_project(payload: GateRequest) -> Project:
    """Validate clone URLs and resolve the registered ONYX project."""
    try:
        validate_repo_url(payload.repository_url)
        if payload.head_repository_url:
            validate_repo_url(payload.head_repository_url)
    except RepoCloneError as exc:
        raise GateValidationError(str(exc)) from exc

    variants = repository_url_variants(payload.repository_url)
    project = await Project.find_one({"repository.url": {"$in": variants}})
    if project is None:
        raise GateProjectNotFound(payload.repository_url)
    return project


async def _require_scan_permission(project: Project, user_id: str) -> None:
    if not await project_service.user_has_permission(project, user_id, "scan"):
        raise GatePermissionDenied(str(project.id))


def build_idempotency_key(
    repository_url: str,
    head_sha: str,
    policy_hash: str,
) -> str:
    canonical = "|".join(
        (
            normalize_repository_url(repository_url),
            head_sha,
            PROFILE_VERSION,
            policy_hash,
        )
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _should_reset(existing: GateRun, payload: GateRequest) -> bool:
    """A queued/running run is never reset: it may be executing right now."""
    terminal = {
        GateStatus.PASSED,
        GateStatus.FAILED,
        GateStatus.ERROR,
    }
    if existing.status not in terminal:
        return False
    if payload.force:
        return True
    if existing.status == GateStatus.ERROR:
        return True
    return existing.base_sha != payload.base_sha


def _reset_run(run: GateRun, payload: GateRequest) -> None:
    run.base_sha = payload.base_sha
    run.head_repository_url = (
        normalize_repository_url(payload.head_repository_url)
        if payload.head_repository_url
        else None
    )
    run.policy = payload.policy
    run.status = GateStatus.QUEUED
    run.decision = None
    run.reason = ""
    run.new_findings = []
    run.scanner_errors = []
    run.scanners_used = []
    run.changed_files_count = 0
    run.base_findings_count = 0
    run.head_findings_count = 0
    run.ignored_findings_count = 0
    run.started_at = None
    run.completed_at = None
    run.duration_seconds = None
    run.error_message = None


async def create_or_reset_run(
    payload: GateRequest,
    user_id: str,
) -> tuple[GateRun, bool]:
    """Create a run, reuse a cached run, or reset a terminal run.

    Returns ``(run, reused)``. ``reused`` is True when the caller should return
    the existing run without starting a background execution.
    """
    project = await resolve_project(payload)
    await _require_scan_permission(project, user_id)

    policy_hash = compute_policy_hash(payload.policy)
    key = build_idempotency_key(payload.repository_url, payload.head_sha, policy_hash)

    existing = await GateRun.find_one({"idempotency_key": key})
    if existing is not None:
        if _should_reset(existing, payload):
            _reset_run(existing, payload)
            await existing.save()
            logger.info(
                "Gate run reset: gate_id=%s head_sha=%s base_sha=%s",
                existing.gate_id,
                existing.head_sha,
                existing.base_sha,
            )
            return existing, False
        logger.info(
            "Gate run reused: gate_id=%s status=%s",
            existing.gate_id,
            existing.status,
        )
        return existing, True

    run = GateRun(
        gate_id=str(uuid.uuid4()),
        project_id=str(project.id),
        repository_url=normalize_repository_url(payload.repository_url),
        head_repository_url=(
            normalize_repository_url(payload.head_repository_url)
            if payload.head_repository_url
            else None
        ),
        base_sha=payload.base_sha,
        head_sha=payload.head_sha,
        profile_version=PROFILE_VERSION,
        policy=payload.policy,
        policy_hash=policy_hash,
        idempotency_key=key,
        created_by=user_id,
    )
    try:
        await run.insert()
    except DuplicateKeyError:
        existing = await GateRun.find_one({"idempotency_key": key})
        if existing is None:
            raise
        if _should_reset(existing, payload):
            _reset_run(existing, payload)
            await existing.save()
            return existing, False
        return existing, True

    logger.info(
        "Gate run created: gate_id=%s repository=%s head_sha=%s",
        run.gate_id,
        run.repository_url,
        run.head_sha,
    )
    return run, False


async def get_run_for_user(gate_id: str, user_id: str) -> GateRun:
    """Return a visible run or raise GateNotFound.

    Visibility is the creator or a project member with ``scan`` permission.
    Missing and unauthorized runs deliberately share the same error so gate
    existence is not disclosed.
    """
    run = await GateRun.find_one({"gate_id": gate_id})
    if run is None:
        raise GateNotFound(gate_id)
    if run.created_by == user_id:
        return run

    try:
        project = await Project.get(run.project_id)
    except Exception:
        project = None
    if project is not None and await project_service.user_has_permission(
        project, user_id, "scan"
    ):
        return run
    raise GateNotFound(gate_id)


def _same_clone_origin(first: str, second: str) -> bool:
    """Return True when two URLs share scheme, host, and port."""
    first_parsed = urlparse(first)
    second_parsed = urlparse(second)
    first_host = (first_parsed.hostname or "").lower()
    second_host = (second_parsed.hostname or "").lower()
    try:
        first_port = first_parsed.port
        second_port = second_parsed.port
    except ValueError:
        return False
    return bool(first_host) and (
        first_host == second_host
        and first_parsed.scheme.lower() == second_parsed.scheme.lower()
        and first_port == second_port
    )


def _clone_token_for(
    head_url: Optional[str],
    base_url: str,
    token: Optional[str],
) -> Optional[str]:
    """Only send the project token to a head repository on the same origin."""
    if not token:
        return None
    if not head_url:
        return token
    if not _same_clone_origin(head_url, base_url):
        return None
    return token


def _status_for_decision(decision: GateDecision) -> GateStatus:
    if decision == GateDecision.PASS:
        return GateStatus.PASSED
    if decision == GateDecision.FAIL:
        return GateStatus.FAILED
    return GateStatus.ERROR


def _dedupe_errors(errors: list[str]) -> list[str]:
    return list(dict.fromkeys(errors))


async def execute_gate_run(gate_id: str) -> None:
    """Execute a persisted gate run and store its terminal state."""
    run = await GateRun.find_one({"gate_id": gate_id})
    if run is None:
        logger.error("Gate run not found for execution: %s", gate_id)
        return

    run.status = GateStatus.RUNNING
    run.started_at = utc_now()
    await run.save()
    logger.info(
        "Gate run started: gate_id=%s base_sha=%s head_sha=%s",
        run.gate_id,
        run.base_sha,
        run.head_sha,
    )

    cloner = GitRepoCloner()
    base_path: Optional[str] = None
    head_path: Optional[str] = None

    try:
        try:
            project = await Project.get(run.project_id)
        except Exception:
            project = None
        token = project.repository.access_token if project is not None else None

        base_url = run.repository_url
        head_url = run.head_repository_url or base_url

        base_clone = await cloner.clone_repository(
            base_url,
            commit_hash=run.base_sha,
            token=token,
        )
        base_path = base_clone["local_path"]

        head_clone = await cloner.clone_repository(
            head_url,
            commit_hash=run.head_sha,
            token=_clone_token_for(head_url, base_url, token),
        )
        head_path = head_clone["local_path"]

        changed_files = detect_changed_files(base_path, head_path)
        base_scan = await run_gate_scan(base_path)
        head_scan = await run_gate_scan(head_path)

        comparison = compare_findings(
            base_scan.findings,
            base_path,
            head_scan.findings,
            head_path,
            changed_files,
        )
        scanner_errors = _dedupe_errors(
            base_scan.scanner_errors + head_scan.scanner_errors
        )
        scanners_used = sorted(
            set(base_scan.scanners_used + head_scan.scanners_used)
        )

        decision, reason = evaluate_policy(
            comparison.new_findings,
            scanner_errors,
            run.policy,
        )

        run.new_findings = comparison.new_findings
        run.scanner_errors = scanner_errors
        run.scanners_used = scanners_used
        run.changed_files_count = len(changed_files)
        run.base_findings_count = len(base_scan.findings)
        run.head_findings_count = len(head_scan.findings)
        run.ignored_findings_count = comparison.ignored_findings
        run.decision = decision
        run.reason = reason
        run.status = _status_for_decision(decision)
        run.error_message = reason if decision == GateDecision.ERROR else None
    except Exception as exc:
        safe_error = scrub_text(str(exc), limit=1000) or type(exc).__name__
        logger.error("Gate run %s failed: %s", gate_id, safe_error)
        run.status = GateStatus.ERROR
        run.decision = GateDecision.ERROR
        run.reason = "Gate execution failed"
        run.error_message = safe_error
    finally:
        if base_path:
            await cloner.cleanup_repository(base_path)
        if head_path:
            await cloner.cleanup_repository(head_path)

        run.completed_at = utc_now()
        if run.started_at:
            run.duration_seconds = (
                run.completed_at - ensure_utc(run.started_at)
            ).total_seconds()
        await run.save()
        logger.info(
            "Gate run completed: gate_id=%s status=%s new_findings=%d duration=%.2fs",
            run.gate_id,
            run.status,
            len(run.new_findings),
            run.duration_seconds or 0.0,
        )
```

- [ ] **Step 5.2: Verify the module imports**

```powershell
cd E:\Projects\ONYX\backend
.\.venv\Scripts\python.exe -c "from services.gate.service import normalize_repository_url, build_idempotency_key; print(normalize_repository_url('https://GitHub.com/Acme/App.git/'))"
```

Expected: `https://github.com/Acme/App` (the path keeps its case; only the host is lowercased).

- [ ] **Step 5.3: Write the service tests**

Create `backend/tests/test_gate_service.py`:

```python
"""Tests for gate idempotency, authorization, and execution."""
from unittest.mock import AsyncMock, MagicMock

import pytest
from pymongo.errors import DuplicateKeyError

from models.base import Severity
from models.gate import GateDecision, GatePolicy, GateRequest, GateRun, GateStatus
from services.gate import service
from services.gate.scanner import GateScanOutcome
from services.scanning.base.models import Finding
from utils.repo_clone import RepoCloneError

SHA_A = "a" * 40
SHA_B = "b" * 40
SHA_C = "c" * 40


def _request(**overrides):
    values = {
        "repository_url": "https://github.com/acme/app.git",
        "base_sha": SHA_A,
        "head_sha": SHA_B,
    }
    values.update(overrides)
    return GateRequest(**values)


def _project(project_id="project-1", token="ghp_secret"):
    project = MagicMock()
    project.id = project_id
    project.repository.access_token = token
    return project


def _run(**overrides):
    values = {
        "gate_id": "gate-1",
        "project_id": "project-1",
        "repository_url": "https://github.com/acme/app",
        "base_sha": SHA_A,
        "head_sha": SHA_B,
        "policy_hash": "policy-hash",
        "idempotency_key": "key",
        "created_by": "user-1",
    }
    values.update(overrides)
    # Beanie 1.30 needs an initialized collection for normal construction.
    return GateRun.model_construct(**values)


def _finding(severity: Severity = Severity.CRITICAL, file: str = "src/app.py") -> Finding:
    return Finding(
        id=f"id-{severity.value}-{file}",
        source="semgrep",
        rule_id="R1",
        title="Test finding",
        description="Description",
        severity=severity,
        confidence="HIGH",
        location={"file": file, "line": 1},
    )


def _outcome(findings=None, errors=None, scanners=None) -> GateScanOutcome:
    return GateScanOutcome(
        findings=findings or [],
        scanners_used=scanners or ["semgrep"],
        scanner_errors=errors or [],
    )


class FakeCloner:
    def __init__(self, error_on_call=None):
        self.calls = []
        self.cleaned = []
        self.error_on_call = error_on_call

    async def clone_repository(
        self, repo_url, branch=None, commit_hash=None, depth=1, token=None
    ):
        self.calls.append(
            {
                "repo_url": repo_url,
                "commit_hash": commit_hash,
                "token": token,
            }
        )
        if self.error_on_call is not None and len(self.calls) == self.error_on_call:
            raise RepoCloneError("clone failed")
        return {"local_path": f"clone-{commit_hash[:6]}"}

    async def cleanup_repository(self, path):
        self.cleaned.append(path)
        return True


@pytest.fixture
def saved_runs(monkeypatch):
    """Patch GateRun persistence so real documents can be exercised."""
    saved = []

    async def fake_save(self):
        saved.append(self)

    async def fake_insert(self):
        saved.append(self)

    monkeypatch.setattr(GateRun, "save", fake_save)
    monkeypatch.setattr(GateRun, "insert", fake_insert)
    # Beanie 1.30 resolves a collection during normal document construction;
    # these tests do not touch MongoDB.
    monkeypatch.setattr(
        GateRun, "get_motor_collection", classmethod(lambda cls: None)
    )
    return saved


class TestUrlHelpers:
    def test_normalize_strips_git_suffix_and_trailing_slash(self):
        assert service.normalize_repository_url(
            "https://GitHub.com/Acme/App.git/"
        ) == "https://github.com/Acme/App"

    def test_normalize_preserves_the_ssh_user(self):
        assert service.normalize_repository_url(
            "ssh://git@GitHub.com/acme/app.git"
        ) == "ssh://git@github.com/acme/app"

    def test_normalize_converts_scp_style_ssh(self):
        assert service.normalize_repository_url(
            "git@GitHub.com:Acme/App.git/"
        ) == "ssh://git@github.com/Acme/App"

    def test_variants_cover_git_and_trailing_slash(self):
        variants = service.repository_url_variants("https://github.com/acme/app")
        assert "https://github.com/acme/app" in variants
        assert "https://github.com/acme/app.git" in variants
        assert "https://github.com/acme/app/" in variants

    def test_variants_include_the_scp_form_of_ssh_urls(self):
        variants = service.repository_url_variants(
            "ssh://git@github.com/acme/app.git"
        )
        assert "git@github.com:acme/app" in variants
        assert "git@github.com:acme/app.git" in variants

    def test_idempotency_key_is_stable_across_url_variants(self):
        first = service.build_idempotency_key(
            "https://github.com/acme/app", SHA_B, "policy"
        )
        second = service.build_idempotency_key(
            "https://github.com/acme/app.git/", SHA_B, "policy"
        )
        assert first == second


class TestCreateOrResetRun:
    async def _patch_lookup(self, monkeypatch, project, permission=True):
        monkeypatch.setattr(service, "validate_repo_url", MagicMock())
        monkeypatch.setattr(
            service.Project, "find_one", AsyncMock(return_value=project)
        )
        monkeypatch.setattr(
            service.project_service,
            "user_has_permission",
            AsyncMock(return_value=permission),
        )

    async def test_creates_a_new_run(self, monkeypatch, saved_runs):
        await self._patch_lookup(monkeypatch, _project())
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=None)
        )

        run, reused = await service.create_or_reset_run(_request(), "user-1")

        assert reused is False
        assert run.project_id == "project-1"
        assert run.repository_url == "https://github.com/acme/app"
        assert run.profile_version == "gate-v1"
        assert run.status == GateStatus.QUEUED
        assert len(run.policy_hash) == 64
        assert len(run.idempotency_key) == 64
        assert saved_runs == [run]

    async def test_duplicate_insert_race_returns_the_winner(
        self, monkeypatch, saved_runs
    ):
        existing = _run()
        await self._patch_lookup(monkeypatch, _project())
        monkeypatch.setattr(
            service.GateRun,
            "find_one",
            AsyncMock(side_effect=[None, existing]),
        )

        async def duplicate_insert(self):
            raise DuplicateKeyError("duplicate key")

        monkeypatch.setattr(service.GateRun, "insert", duplicate_insert)

        run, reused = await service.create_or_reset_run(_request(), "user-1")

        assert reused is True
        assert run is existing

    async def test_reuses_a_completed_run(self, monkeypatch, saved_runs):
        existing = _run(status=GateStatus.PASSED, decision=GateDecision.PASS)
        await self._patch_lookup(monkeypatch, _project())
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, reused = await service.create_or_reset_run(_request(), "user-1")

        assert reused is True
        assert run is existing
        assert saved_runs == []

    async def test_force_resets_a_failed_run(self, monkeypatch, saved_runs):
        existing = _run(
            status=GateStatus.FAILED,
            decision=GateDecision.FAIL,
            reason="New blocking findings: 1 critical",
            new_findings=[],
            completed_at=service.utc_now(),
        )
        await self._patch_lookup(monkeypatch, _project())
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, reused = await service.create_or_reset_run(
            _request(force=True), "user-1"
        )

        assert reused is False
        assert run.status == GateStatus.QUEUED
        assert run.decision is None
        assert run.reason == ""
        assert run.completed_at is None
        assert saved_runs == [existing]

    async def test_error_run_retries_automatically(self, monkeypatch, saved_runs):
        existing = _run(status=GateStatus.ERROR, decision=GateDecision.ERROR)
        await self._patch_lookup(monkeypatch, _project())
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, reused = await service.create_or_reset_run(_request(), "user-1")

        assert reused is False
        assert run.status == GateStatus.QUEUED

    async def test_retargeted_base_sha_resets_a_completed_run(
        self, monkeypatch, saved_runs
    ):
        existing = _run(status=GateStatus.PASSED, base_sha=SHA_C)
        await self._patch_lookup(monkeypatch, _project())
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, reused = await service.create_or_reset_run(_request(), "user-1")

        assert reused is False
        assert run.base_sha == SHA_A
        assert run.status == GateStatus.QUEUED

    async def test_running_run_is_not_reset_even_with_force(
        self, monkeypatch, saved_runs
    ):
        existing = _run(status=GateStatus.RUNNING)
        await self._patch_lookup(monkeypatch, _project())
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, reused = await service.create_or_reset_run(
            _request(force=True), "user-1"
        )

        assert reused is True
        assert run.status == GateStatus.RUNNING

    async def test_missing_project_raises(self, monkeypatch, saved_runs):
        await self._patch_lookup(monkeypatch, None)
        with pytest.raises(service.GateProjectNotFound):
            await service.create_or_reset_run(_request(), "user-1")

    async def test_missing_permission_raises(self, monkeypatch, saved_runs):
        await self._patch_lookup(monkeypatch, _project(), permission=False)
        with pytest.raises(service.GatePermissionDenied):
            await service.create_or_reset_run(_request(), "user-1")

    async def test_invalid_clone_url_raises_validation_error(
        self, monkeypatch, saved_runs
    ):
        monkeypatch.setattr(
            service,
            "validate_repo_url",
            MagicMock(side_effect=RepoCloneError("Repository host is not allowed")),
        )
        with pytest.raises(service.GateValidationError, match="not allowed"):
            await service.create_or_reset_run(_request(), "user-1")


class TestGetRunForUser:
    async def test_creator_can_read(self, monkeypatch):
        run = _run()
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=run)
        )
        assert await service.get_run_for_user("gate-1", "user-1") is run

    async def test_project_member_with_scan_permission_can_read(self, monkeypatch):
        run = _run()
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=run)
        )
        monkeypatch.setattr(
            service.Project, "get", AsyncMock(return_value=_project())
        )
        monkeypatch.setattr(
            service.project_service,
            "user_has_permission",
            AsyncMock(return_value=True),
        )
        assert await service.get_run_for_user("gate-1", "user-2") is run

    async def test_other_user_gets_not_found(self, monkeypatch):
        run = _run()
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=run)
        )
        monkeypatch.setattr(
            service.Project, "get", AsyncMock(return_value=_project())
        )
        monkeypatch.setattr(
            service.project_service,
            "user_has_permission",
            AsyncMock(return_value=False),
        )
        with pytest.raises(service.GateNotFound):
            await service.get_run_for_user("gate-1", "user-2")

    async def test_missing_run_gets_not_found(self, monkeypatch):
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=None)
        )
        with pytest.raises(service.GateNotFound):
            await service.get_run_for_user("gate-1", "user-1")


class TestExecuteGateRun:
    def _patch_execution(self, monkeypatch, run, cloner, scans):
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=run)
        )
        monkeypatch.setattr(
            service.Project, "get", AsyncMock(return_value=_project())
        )
        monkeypatch.setattr(service, "GitRepoCloner", lambda: cloner)
        monkeypatch.setattr(
            service,
            "detect_changed_files",
            MagicMock(return_value={"src/app.py"}),
        )
        monkeypatch.setattr(
            service, "run_gate_scan", AsyncMock(side_effect=scans)
        )

    async def test_new_critical_fails_and_cleans_up(
        self, monkeypatch, saved_runs
    ):
        run = _run()
        cloner = FakeCloner()
        self._patch_execution(
            monkeypatch,
            run,
            cloner,
            [_outcome(), _outcome(findings=[_finding()])],
        )

        await service.execute_gate_run("gate-1")

        assert run.status == GateStatus.FAILED
        assert run.decision == GateDecision.FAIL
        assert len(run.new_findings) == 1
        assert run.new_findings[0].severity == Severity.CRITICAL
        assert run.base_findings_count == 0
        assert run.head_findings_count == 1
        assert run.changed_files_count == 1
        assert run.ignored_findings_count == 0
        assert run.scanners_used == ["semgrep"]
        assert run.completed_at is not None
        assert run.duration_seconds is not None
        assert [call["token"] for call in cloner.calls] == [
            "ghp_secret",
            "ghp_secret",
        ]
        assert cloner.cleaned == ["clone-aaaaaa", "clone-bbbbbb"]
        assert saved_runs[-1] is run

    async def test_no_new_findings_passes(self, monkeypatch, saved_runs):
        run = _run()
        cloner = FakeCloner()
        self._patch_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )

        await service.execute_gate_run("gate-1")

        assert run.status == GateStatus.PASSED
        assert run.decision == GateDecision.PASS
        assert "No new findings" in run.reason

    async def test_fork_on_a_different_host_gets_no_token(
        self, monkeypatch, saved_runs
    ):
        run = _run(head_repository_url="https://gitlab.com/fork/app")
        cloner = FakeCloner()
        self._patch_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )

        await service.execute_gate_run("gate-1")

        assert cloner.calls[0]["token"] == "ghp_secret"
        assert cloner.calls[1]["token"] is None
        assert cloner.calls[1]["repo_url"] == "https://gitlab.com/fork/app"

    async def test_fork_on_the_same_host_gets_the_token(
        self, monkeypatch, saved_runs
    ):
        run = _run(head_repository_url="https://github.com/fork/app")
        cloner = FakeCloner()
        self._patch_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )

        await service.execute_gate_run("gate-1")

        assert cloner.calls[1]["token"] == "ghp_secret"

    async def test_fork_with_an_insecure_scheme_gets_no_token(
        self, monkeypatch, saved_runs
    ):
        run = _run(head_repository_url="http://github.com/fork/app")
        cloner = FakeCloner()
        self._patch_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )

        await service.execute_gate_run("gate-1")

        assert cloner.calls[1]["token"] is None

    async def test_clone_failure_records_error(self, monkeypatch, saved_runs):
        run = _run()
        cloner = FakeCloner(error_on_call=1)
        self._patch_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )

        await service.execute_gate_run("gate-1")

        assert run.status == GateStatus.ERROR
        assert run.decision == GateDecision.ERROR
        assert "clone failed" in run.error_message
        assert cloner.cleaned == []

    async def test_scanner_error_fails_closed_by_default(
        self, monkeypatch, saved_runs
    ):
        run = _run()
        cloner = FakeCloner()
        self._patch_execution(
            monkeypatch,
            run,
            cloner,
            [_outcome(), _outcome(errors=["semgrep: timeout"])],
        )

        await service.execute_gate_run("gate-1")

        assert run.status == GateStatus.ERROR
        assert run.decision == GateDecision.ERROR
        assert run.scanner_errors == ["semgrep: timeout"]
        assert "scanner error" in run.reason
        assert cloner.cleaned == ["clone-aaaaaa", "clone-bbbbbb"]

    async def test_scan_errors_can_be_allowed(self, monkeypatch, saved_runs):
        run = _run(policy=GatePolicy(fail_on_scan_error=False))
        cloner = FakeCloner()
        self._patch_execution(
            monkeypatch,
            run,
            cloner,
            [_outcome(), _outcome(errors=["semgrep: timeout"])],
        )

        await service.execute_gate_run("gate-1")

        assert run.status == GateStatus.PASSED
        assert run.decision == GateDecision.PASS
        assert run.scanner_errors == ["semgrep: timeout"]
        assert run.error_message is None

    async def test_cleanup_runs_when_scanning_raises(
        self, monkeypatch, saved_runs
    ):
        run = _run()
        cloner = FakeCloner()
        self._patch_execution(
            monkeypatch, run, cloner, [RuntimeError("scan exploded")]
        )

        await service.execute_gate_run("gate-1")

        assert run.status == GateStatus.ERROR
        assert "scan exploded" in run.error_message
        assert cloner.cleaned == ["clone-aaaaaa", "clone-bbbbbb"]
```

- [ ] **Step 5.4: Run the service tests**

```powershell
cd E:\Projects\ONYX\backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_service.py -v
.\.venv\Scripts\python.exe -m ruff check services/gate/service.py tests/test_gate_service.py
```

Expected: all tests pass; ruff reports no issues. If patching the Beanie class methods fails, patch `services.gate.service.GateRun.find_one` and the instance's `save`/`insert` through a small fake repository class instead; do not change production code to satisfy the test.

---

## Task 6: API Routes and API-Token Scopes

**Files:**
- Create: `backend/routes/ci_gate.py`
- Modify: `backend/services/auth/auth_service.py`
- Modify: `backend/routes/auth/api_tokens.py`
- Create: `backend/tests/test_gate_routes.py`
- Create: `backend/tests/test_gate_auth_scopes.py`

- [ ] **Step 6.1: Create `backend/routes/ci_gate.py`**

```python
"""PR security gate API endpoints."""
import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from config import settings
from database import require_beanie
from models.gate import GateRequest, GateResponse
from models.user import User
from routes.dependencies import get_current_user
from services.gate import service as gate_service
from utils.rate_limit import limiter

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(require_beanie)])
_background_tasks: set[asyncio.Task] = set()


def _ensure_enabled() -> None:
    if not settings.gate_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Security gate is disabled",
        )


def _start_background(coro) -> None:
    """Keep a strong reference so the task is not garbage collected."""
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)


@router.post(
    "/ci/gate",
    response_model=GateResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
@limiter.limit("10/minute")
async def create_gate_run(
    request: Request,
    response: Response,
    payload: GateRequest,
    current_user: User = Depends(get_current_user),
):
    _ensure_enabled()
    try:
        run, reused = await gate_service.create_or_reset_run(
            payload, str(current_user.id)
        )
    except gate_service.GateValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except gate_service.GatePermissionDenied as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing project scan permission",
        ) from exc
    except gate_service.GateProjectNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found for repository",
        ) from exc

    response.status_code = (
        status.HTTP_200_OK if reused else status.HTTP_202_ACCEPTED
    )
    if not reused:
        _start_background(gate_service.execute_gate_run(run.gate_id))
    return run.to_response(reused=reused)


@router.get("/ci/gate/{gate_id}", response_model=GateResponse)
async def get_gate_run(
    gate_id: str,
    current_user: User = Depends(get_current_user),
):
    _ensure_enabled()
    try:
        run = await gate_service.get_run_for_user(
            gate_id, str(current_user.id)
        )
    except gate_service.GateNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Gate run not found",
        ) from exc
    return run.to_response()
```

- [ ] **Step 6.2: Add the `/api/ci` API-token scope rule**

In `backend/services/auth/auth_service.py`, add this entry to `_API_TOKEN_SCOPE_RULES`. Place it after the `/api/compliance` entry so the data-plane grouping stays readable:

```python
    ("/api/ci", ("read:gate", "write:gate"), ("write:gate",)),
```

Reads accept either scope so a single `write:gate` token can create and poll; writes require `write:gate`.

- [ ] **Step 6.3: Allow the gate scopes when creating API tokens**

In `backend/routes/auth/api_tokens.py`, add this constant below the `logger` assignment and remove the local `allowed_scopes` list from `create_api_token`:

```python
ALLOWED_API_TOKEN_SCOPES = [
    "read:reports", "write:reports", "read:scans", "write:scans",
    "read:projects", "write:projects", "read:analytics",
    "read:gate", "write:gate",
]
```

The resulting scope check inside `create_api_token` is:

```python
    invalid_scopes = [
        scope for scope in token_data.scopes
        if scope not in ALLOWED_API_TOKEN_SCOPES
    ]
```

Do not change token storage, expiry, or IP allowlist behavior.

- [ ] **Step 6.4: Register the router and map gate body validation to 400**

In `backend/app.py`:

1. Add the import next to the other route imports (alphabetical order):

```python
from routes.ci_gate import router as ci_gate_router
```

2. Register the router next to the other `include_router` calls:

```python
app.include_router(ci_gate_router, prefix="/api")
```

3. In the existing `_validation_exception_handler`, return `400` for the gate creation path so the API contract in spec section 6.4 is honored:

```python
    if request.url.path == "/api/ci/gate":
        return JSONResponse(
            status_code=400,
            content={"detail": "Invalid gate request"},
        )
```

Keep the existing 422 behavior and secret-stripping behavior for every other path.

- [ ] **Step 6.5: Register `GateRun` with Beanie**

In `backend/database.py`, inside `init_database` where document models are imported:

```python
        from models.gate import GateRun
```

Add `GateRun` to the `document_models` list:

```python
            document_models=[
                ScanReport, WebhookEvent, ScannerHealth, User, UserSession,
                APIToken, Project, ScanSchedule, SsoNonce, GateRun,
            ]
```

- [ ] **Step 6.6: Write route tests**

Create `backend/tests/test_gate_routes.py`:

```python
"""Tests for the PR gate API routes."""
from unittest.mock import AsyncMock, MagicMock

import pytest

from database import require_beanie
from models.gate import GateDecision, GateRun, GateStatus
from routes.dependencies import get_current_user
from services.gate import service as gate_service

SHA_A = "a" * 40
SHA_B = "b" * 40


def _run(**overrides):
    values = {
        "gate_id": "gate-1",
        "project_id": "project-1",
        "repository_url": "https://github.com/acme/app",
        "base_sha": SHA_A,
        "head_sha": SHA_B,
        "policy_hash": "policy-hash",
        "idempotency_key": "key",
        "created_by": "user-1",
    }
    values.update(overrides)
    return GateRun(**values)


def _payload(**overrides):
    values = {
        "repository_url": "https://github.com/acme/app",
        "base_sha": SHA_A,
        "head_sha": SHA_B,
    }
    values.update(overrides)
    return values


@pytest.fixture
def client(test_app):
    user = MagicMock()
    user.id = "user-1"

    async def _override():
        return user

    test_app.app.dependency_overrides[get_current_user] = _override
    test_app.app.dependency_overrides[require_beanie] = lambda: None
    yield test_app
    test_app.app.dependency_overrides.clear()


def _fake_create_task(scheduled):
    def create_task(coro):
        scheduled.append(coro)
        coro.close()
        return MagicMock()

    return create_task


def test_create_returns_202_and_schedules_execution(client, monkeypatch):
    run = _run()
    execute = AsyncMock()
    scheduled = []
    monkeypatch.setattr(
        "routes.ci_gate.gate_service.create_or_reset_run",
        AsyncMock(return_value=(run, False)),
    )
    monkeypatch.setattr(
        "routes.ci_gate.gate_service.execute_gate_run", execute
    )
    monkeypatch.setattr(
        "routes.ci_gate.asyncio.create_task", _fake_create_task(scheduled)
    )

    response = client.post("/api/ci/gate", json=_payload())

    assert response.status_code == 202
    body = response.json()
    assert body["gate_id"] == "gate-1"
    assert body["status"] == "queued"
    assert body["reused"] is False
    assert len(scheduled) == 1
    execute.assert_called_once_with("gate-1")


def test_reused_run_returns_200_without_scheduling(client, monkeypatch):
    run = _run(status=GateStatus.PASSED, decision=GateDecision.PASS)
    execute = AsyncMock()
    scheduled = []
    monkeypatch.setattr(
        "routes.ci_gate.gate_service.create_or_reset_run",
        AsyncMock(return_value=(run, True)),
    )
    monkeypatch.setattr(
        "routes.ci_gate.gate_service.execute_gate_run", execute
    )
    monkeypatch.setattr(
        "routes.ci_gate.asyncio.create_task", _fake_create_task(scheduled)
    )

    response = client.post("/api/ci/gate", json=_payload())

    assert response.status_code == 200
    assert response.json()["reused"] is True
    assert scheduled == []
    execute.assert_not_called()


@pytest.mark.parametrize(
    ("error", "expected_status"),
    [
        (gate_service.GateProjectNotFound("missing"), 404),
        (gate_service.GatePermissionDenied("denied"), 403),
        (gate_service.GateValidationError("bad url"), 400),
    ],
)
def test_create_maps_expected_errors(
    client, monkeypatch, error, expected_status
):
    monkeypatch.setattr(
        "routes.ci_gate.gate_service.create_or_reset_run",
        AsyncMock(side_effect=error),
    )

    response = client.post("/api/ci/gate", json=_payload())

    assert response.status_code == expected_status


def test_create_rejects_invalid_sha_with_400(client):
    response = client.post("/api/ci/gate", json=_payload(base_sha="abc"))
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid gate request"


def test_gate_disabled_returns_503(client, monkeypatch):
    monkeypatch.setattr("routes.ci_gate.settings.gate_enabled", False)

    response = client.post("/api/ci/gate", json=_payload())

    assert response.status_code == 503


def test_database_unavailable_returns_503(test_app, monkeypatch):
    monkeypatch.setattr("database.beanie_initialized", False)
    user = MagicMock()
    user.id = "user-1"

    async def _override():
        return user

    test_app.app.dependency_overrides[get_current_user] = _override

    response = test_app.post("/api/ci/gate", json=_payload())

    assert response.status_code == 503


def test_get_returns_the_run(client, monkeypatch):
    run = _run(status=GateStatus.PASSED, decision=GateDecision.PASS)
    get_run = AsyncMock(return_value=run)
    monkeypatch.setattr(
        "routes.ci_gate.gate_service.get_run_for_user", get_run
    )

    response = client.get("/api/ci/gate/gate-1")

    assert response.status_code == 200
    assert response.json()["gate_id"] == "gate-1"
    get_run.assert_awaited_once_with("gate-1", "user-1")


def test_get_hidden_run_returns_404(client, monkeypatch):
    monkeypatch.setattr(
        "routes.ci_gate.gate_service.get_run_for_user",
        AsyncMock(side_effect=gate_service.GateNotFound("gate-1")),
    )

    response = client.get("/api/ci/gate/gate-1")

    assert response.status_code == 404
    assert response.json()["detail"] == "Gate run not found"
```

- [ ] **Step 6.7: Write API-token scope tests**

Create `backend/tests/test_gate_auth_scopes.py`:

```python
"""Tests for API-token scope rules on gate endpoints."""
from unittest.mock import MagicMock

from routes.auth.api_tokens import ALLOWED_API_TOKEN_SCOPES
from services.auth.auth_service import _allowed_api_token_scopes


def _request(path: str, method: str):
    request = MagicMock()
    request.url.path = path
    request.method = method
    return request


def test_post_gate_requires_write_scope():
    assert _allowed_api_token_scopes(
        _request("/api/ci/gate", "POST")
    ) == ("write:gate",)


def test_get_gate_accepts_read_or_write_scope():
    assert _allowed_api_token_scopes(
        _request("/api/ci/gate/gate-1", "GET")
    ) == ("read:gate", "write:gate")


def test_unrelated_paths_are_still_rejected():
    assert _allowed_api_token_scopes(_request("/api/other", "GET")) is None


def test_token_creation_allows_the_gate_scopes():
    assert "read:gate" in ALLOWED_API_TOKEN_SCOPES
    assert "write:gate" in ALLOWED_API_TOKEN_SCOPES
```

- [ ] **Step 6.8: Run the route and scope tests**

```powershell
cd E:\Projects\ONYX\backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_routes.py tests/test_gate_auth_scopes.py -v
.\.venv\Scripts\python.exe -m ruff check routes/ci_gate.py services/auth/auth_service.py routes/auth/api_tokens.py tests/test_gate_routes.py tests/test_gate_auth_scopes.py
```

Expected: all tests pass; ruff reports no issues. If the app import fails because `database.py` now imports `GateRun`, confirm `backend/models/gate.py` exists and imports cleanly.

---

## Task 7: Stdlib-Only CI CLI

**Files:**
- Create: `backend/cli/__init__.py`
- Create: `backend/cli/onyx.py`
- Create: `backend/tests/test_gate_cli.py`

- [ ] **Step 7.1: Create `backend/cli/__init__.py`**

```python
"""ONYX command-line clients."""
```

- [ ] **Step 7.2: Create `backend/cli/onyx.py`**

```python
"""ONYX CI gate CLI.

Stdlib only so it can run in any GitHub Actions runner without installing the
backend dependencies. Entry point: ``python -m cli.onyx gate``.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Dict, Optional

TERMINAL_STATUSES = {"passed", "failed", "error"}
EXIT_PASSED = 0
EXIT_FAILED = 1
EXIT_ERROR = 2
SEVERITIES = ("critical", "high", "medium", "low", "info")


class CliError(Exception):
    """An expected CLI failure worth exit code 2."""


def _env(name: str) -> Optional[str]:
    value = os.environ.get(name)
    return value if value else None


def _load_github_event() -> Dict[str, Any]:
    if _env("GITHUB_ACTIONS") != "true":
        return {}
    path = _env("GITHUB_EVENT_PATH")
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def resolve_repository(value: Optional[str]) -> Optional[str]:
    repository = value or _env("GITHUB_REPOSITORY")
    if not repository:
        return None
    if "://" in repository or repository.startswith("git@"):
        return repository
    if "/" not in repository:
        return None
    server = _env("GITHUB_SERVER_URL") or "https://github.com"
    return f"{server.rstrip('/')}/{repository}"


def resolve_head_repository(
    value: Optional[str],
    event: Dict[str, Any],
) -> Optional[str]:
    if value:
        return value
    pull_request = event.get("pull_request") or {}
    head = pull_request.get("head") or {}
    repo = head.get("repo") or {}
    return repo.get("clone_url")


def resolve_base_sha(value: Optional[str], event: Dict[str, Any]) -> Optional[str]:
    if value:
        return value
    pull_request = event.get("pull_request") or {}
    return (pull_request.get("base") or {}).get("sha")


def resolve_head_sha(value: Optional[str], event: Dict[str, Any]) -> Optional[str]:
    if value:
        return value
    pull_request = event.get("pull_request") or {}
    sha = (pull_request.get("head") or {}).get("sha")
    return sha or _env("GITHUB_SHA")


def _parse_severities(value: str) -> list[str]:
    severities = [
        item.strip().lower() for item in value.split(",") if item.strip()
    ]
    invalid = [item for item in severities if item not in SEVERITIES]
    if invalid:
        raise CliError(
            f"Invalid severity value(s): {', '.join(invalid)}. "
            f"Allowed: {', '.join(SEVERITIES)}"
        )
    return list(dict.fromkeys(severities))


def build_payload(
    args: argparse.Namespace,
    event: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if event is None:
        event = _load_github_event()

    repository = resolve_repository(args.repository)
    base_sha = resolve_base_sha(args.base_sha, event)
    head_sha = resolve_head_sha(args.head_sha, event)

    if not repository:
        raise CliError(
            "Missing repository. Pass --repository or set GITHUB_REPOSITORY."
        )
    if not base_sha:
        raise CliError(
            "Missing base SHA. Pass --base-sha or run on a pull_request event."
        )
    if not head_sha:
        raise CliError("Missing head SHA. Pass --head-sha or set GITHUB_SHA.")

    payload: Dict[str, Any] = {
        "repository_url": repository,
        "base_sha": base_sha.strip().lower(),
        "head_sha": head_sha.strip().lower(),
        "force": bool(args.force),
    }

    head_repository = resolve_head_repository(args.head_repository, event)
    if head_repository and head_repository != repository:
        payload["head_repository_url"] = head_repository

    policy: Dict[str, Any] = {}
    if args.fail_on_new:
        policy["fail_on_new"] = _parse_severities(args.fail_on_new)
    if args.warn_on_new:
        policy["warn_on_new"] = _parse_severities(args.warn_on_new)
    if args.allow_scan_errors:
        policy["fail_on_scan_error"] = False
    if policy:
        payload["policy"] = policy

    return payload


def _request_json(
    method: str,
    url: str,
    token: Optional[str],
    payload: Optional[Dict[str, Any]] = None,
    timeout: float = 30,
) -> tuple[int, Dict[str, Any]]:
    data = None
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    request = urllib.request.Request(
        url,
        data=data,
        headers=headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(body) if body else {}
            except json.JSONDecodeError as exc:
                raise CliError("ONYX API returned invalid JSON") from exc
            return response.status, parsed
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(body).get("detail", body)
        except (json.JSONDecodeError, AttributeError):
            detail = body
        raise CliError(f"ONYX API returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise CliError(f"Could not reach ONYX API: {exc.reason}") from exc
    except TimeoutError as exc:
        raise CliError(f"ONYX API request timed out: {exc}") from exc


def run_gate(
    api_url: str,
    token: str,
    payload: Dict[str, Any],
    timeout_seconds: int = 900,
    poll_interval: float = 5.0,
) -> Dict[str, Any]:
    base = api_url.rstrip("/")
    _, body = _request_json("POST", f"{base}/api/ci/gate", token, payload)
    gate_id = body.get("gate_id")
    if not gate_id:
        raise CliError("ONYX API did not return a gate_id")

    deadline = time.monotonic() + timeout_seconds
    while body.get("status") not in TERMINAL_STATUSES:
        if time.monotonic() >= deadline:
            raise CliError(
                f"Timed out after {timeout_seconds} seconds waiting for "
                f"gate {gate_id}"
            )
        time.sleep(poll_interval)
        _, body = _request_json(
            "GET", f"{base}/api/ci/gate/{gate_id}", token
        )
    return body


def exit_code_for(body: Dict[str, Any]) -> int:
    status = body.get("status")
    if status == "passed":
        return EXIT_PASSED
    if status == "failed":
        return EXIT_FAILED
    return EXIT_ERROR


def _escape_data(value: Any) -> str:
    return str(value).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _escape_property(value: Any) -> str:
    return _escape_data(value).replace(":", "%3A").replace(",", "%2C")


def emit_annotations(body: Dict[str, Any]) -> None:
    if _env("GITHUB_ACTIONS") != "true":
        return

    policy = body.get("policy") or {}
    fail_on_new = set(policy.get("fail_on_new") or [])
    for finding in body.get("new_findings") or []:
        title = _escape_property(finding.get("rule_id") or "finding")
        file_path = _escape_property(finding.get("file") or "")
        line = finding.get("line") or 0
        level = "error" if finding.get("severity") in fail_on_new else "warning"
        properties = f"title={title}"
        if file_path:
            properties += f",file={file_path}"
        if line:
            properties += f",line={line}"
        message = _escape_data(
            f"{str(finding.get('severity', '')).upper()}: "
            f"{finding.get('title', '')} ({finding.get('source', '')})"
        )
        print(f"::{level} {properties}::{message}")


def print_summary(body: Dict[str, Any]) -> None:
    summary = body.get("summary") or {}
    counts = summary.get("new_by_severity") or {}
    print(
        f"ONYX gate {body.get('gate_id', '?')}: "
        f"{str(body.get('status', 'unknown')).upper()}"
    )
    if body.get("decision"):
        print(f"Decision: {body['decision']} - {body.get('reason', '')}")
    error_message = body.get("error_message")
    if error_message and error_message != body.get("reason"):
        print(f"Error: {error_message}")
    print(f"Repository: {body.get('repository_url', '')}")
    print(f"Base: {body.get('base_sha', '')}")
    print(f"Head: {body.get('head_sha', '')}")
    print(
        f"Changed files: {summary.get('changed_files', 0)} | "
        f"Base findings: {summary.get('base_findings', 0)} | "
        f"Head findings: {summary.get('head_findings', 0)}"
    )
    count_text = ", ".join(
        f"{severity} {counts[severity]}"
        for severity in SEVERITIES
        if counts.get(severity)
    )
    new_total = summary.get("new_total", 0)
    print(
        f"New findings: {new_total}"
        + (f" ({count_text})" if count_text else "")
    )

    findings = body.get("new_findings") or []
    if findings:
        print()
        for finding in findings:
            location = finding.get("file") or "?"
            if finding.get("line"):
                location += f":{finding['line']}"
            print(
                f"[{str(finding.get('severity', '')).upper()}] "
                f"{finding.get('rule_id', '')} {location} - "
                f"{finding.get('title', '')}"
            )

    errors = body.get("scanner_errors") or []
    if errors:
        print()
        print("Scanner errors:")
        for error in errors:
            print(f"  - {error}")


def write_step_summary(body: Dict[str, Any]) -> None:
    path = _env("GITHUB_STEP_SUMMARY")
    if not path:
        return

    lines = [
        f"## ONYX Security Gate: {str(body.get('status', 'unknown')).upper()}",
        "",
    ]
    if body.get("reason"):
        lines.extend([body["reason"], ""])
    error_message = body.get("error_message")
    if error_message and error_message != body.get("reason"):
        lines.extend([error_message, ""])

    summary = body.get("summary") or {}
    lines.append(f"- Changed files: {summary.get('changed_files', 0)}")
    lines.append(f"- New findings: {summary.get('new_total', 0)}")

    findings = body.get("new_findings") or []
    if findings:
        lines.extend(
            [
                "",
                "| Severity | Rule | File | Line | Title |",
                "|---|---|---|---|---|",
            ]
        )
        for finding in findings:
            cells = [
                str(finding.get(key, ""))
                for key in ("severity", "rule_id", "file", "line", "title")
            ]
            escaped = [cell.replace("|", "\\|").replace("\n", " ") for cell in cells]
            lines.append("| " + " | ".join(escaped) + " |")

    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    except OSError:
        pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="onyx",
        description="ONYX CI security gate client",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    gate = subparsers.add_parser(
        "gate",
        help="Create and poll a PR security gate run",
    )
    gate.add_argument("--api-url", default=_env("ONYX_API_URL"))
    gate.add_argument("--token", default=_env("ONYX_API_TOKEN"))
    gate.add_argument("--repository", default=None)
    gate.add_argument("--head-repository", default=None)
    gate.add_argument("--base-sha", default=None)
    gate.add_argument("--head-sha", default=None)
    gate.add_argument("--fail-on-new", default=None)
    gate.add_argument("--warn-on-new", default=None)
    gate.add_argument("--allow-scan-errors", action="store_true")
    gate.add_argument("--force", action="store_true")
    gate.add_argument("--json", action="store_true", dest="json_output")
    gate.add_argument("--timeout", type=int, default=900)

    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        payload = build_payload(args)
        if not args.api_url:
            raise CliError(
                "Missing ONYX API URL. Pass --api-url or set ONYX_API_URL."
            )
        if not args.token:
            raise CliError(
                "Missing ONYX API token. Pass --token or set ONYX_API_TOKEN."
            )
        body = run_gate(
            args.api_url,
            args.token,
            payload,
            timeout_seconds=args.timeout,
        )
    except CliError as exc:
        print(f"ONYX gate error: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if args.json_output:
        print(json.dumps(body, indent=2))
    else:
        print_summary(body)
    emit_annotations(body)
    write_step_summary(body)
    return exit_code_for(body)


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 7.3: Verify the CLI entry point loads**

```powershell
cd E:\Projects\ONYX\backend
.\.venv\Scripts\python.exe -m cli.onyx gate --help
```

Expected: argparse help text with all flags, exit code 0. Running `python -m cli.onyx` with no subcommand exits 2, which is correct for a usage error.

- [ ] **Step 7.4: Write the CLI tests**

Create `backend/tests/test_gate_cli.py`:

```python
"""Tests for the stdlib CI gate CLI."""
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from cli import onyx as cli_onyx

SHA_A = "a" * 40
SHA_B = "b" * 40


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch):
    for name in (
        "GITHUB_ACTIONS",
        "GITHUB_EVENT_PATH",
        "GITHUB_REPOSITORY",
        "GITHUB_SERVER_URL",
        "GITHUB_SHA",
        "GITHUB_STEP_SUMMARY",
        "ONYX_API_URL",
        "ONYX_API_TOKEN",
    ):
        monkeypatch.delenv(name, raising=False)


EVENT = {
    "pull_request": {
        "base": {"sha": SHA_A},
        "head": {
            "sha": SHA_B,
            "repo": {"clone_url": "https://github.com/fork/app.git"},
        },
    }
}


def _args(**overrides):
    values = {
        "api_url": "https://onyx.example",
        "token": "token",
        "repository": None,
        "head_repository": None,
        "base_sha": None,
        "head_sha": None,
        "fail_on_new": None,
        "warn_on_new": None,
        "allow_scan_errors": False,
        "force": False,
        "json_output": False,
        "timeout": 900,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _gate_body(status="failed", severity="critical"):
    decision = {"passed": "pass", "failed": "fail", "error": "error"}.get(status)
    counts = {item: 0 for item in cli_onyx.SEVERITIES}
    counts[severity] = 1
    return {
        "gate_id": "gate-1",
        "status": status,
        "decision": decision,
        "reason": "New blocking findings: 1 critical",
        "summary": {
            "new_total": 1,
            "new_by_severity": counts,
            "changed_files": 3,
            "base_findings": 7,
            "head_findings": 8,
            "ignored_findings": 6,
        },
        "new_findings": [
            {
                "rule_id": "rules.sql-injection",
                "title": "SQL injection",
                "description": "User input reaches a SQL query.",
                "severity": severity,
                "source": "semgrep",
                "file": "src/app.py",
                "line": 10,
            }
        ],
        "policy": {
            "fail_on_new": ["critical", "high"],
            "warn_on_new": ["medium", "low", "info"],
            "fail_on_scan_error": True,
        },
        "scanner_errors": [],
        "scanners_used": ["semgrep"],
        "repository_url": "https://github.com/acme/app",
        "base_sha": SHA_A,
        "head_sha": SHA_B,
        "profile_version": "gate-v1",
        "created_at": "2026-12-10T10:00:00Z",
        "completed_at": "2026-12-10T10:00:42Z",
        "error_message": None,
        "reused": False,
    }


class TestBuildPayload:
    def test_uses_github_event_values(self, monkeypatch):
        monkeypatch.setenv("GITHUB_ACTIONS", "true")
        monkeypatch.setenv("GITHUB_REPOSITORY", "acme/app")
        monkeypatch.setenv("GITHUB_SERVER_URL", "https://github.com")

        payload = cli_onyx.build_payload(_args(), event=EVENT)

        assert payload == {
            "repository_url": "https://github.com/acme/app",
            "base_sha": SHA_A,
            "head_sha": SHA_B,
            "head_repository_url": "https://github.com/fork/app.git",
            "force": False,
        }

    def test_explicit_values_override_event(self, monkeypatch):
        monkeypatch.setenv("GITHUB_ACTIONS", "true")

        payload = cli_onyx.build_payload(
            _args(
                repository="https://github.com/acme/app",
                head_repository="https://github.com/acme/app",
                base_sha=SHA_A,
                head_sha=SHA_B,
            ),
            event=EVENT,
        )

        assert payload["base_sha"] == SHA_A
        assert payload["head_sha"] == SHA_B
        assert "head_repository_url" not in payload

    def test_policy_flags(self):
        payload = cli_onyx.build_payload(
            _args(
                repository="https://github.com/acme/app",
                base_sha=SHA_A,
                head_sha=SHA_B,
                fail_on_new=" critical, HIGH ",
                warn_on_new="info",
                allow_scan_errors=True,
                force=True,
            ),
            event={},
        )

        assert payload["policy"] == {
            "fail_on_new": ["critical", "high"],
            "warn_on_new": ["info"],
            "fail_on_scan_error": False,
        }
        assert payload["force"] is True

    def test_missing_repository_raises(self):
        with pytest.raises(cli_onyx.CliError, match="Missing repository"):
            cli_onyx.build_payload(_args(), event={})

    def test_invalid_severity_raises(self):
        with pytest.raises(cli_onyx.CliError, match="Invalid severity"):
            cli_onyx.build_payload(
                _args(
                    repository="https://github.com/acme/app",
                    base_sha=SHA_A,
                    head_sha=SHA_B,
                    fail_on_new="urgent",
                ),
                event={},
            )


class TestRunGate:
    def test_polls_until_terminal(self, monkeypatch):
        responses = [
            (202, {"gate_id": "gate-1", "status": "running"}),
            (200, {"gate_id": "gate-1", "status": "failed"}),
        ]
        calls = []

        def fake_request(method, url, token, payload=None, timeout=30):
            calls.append((method, url, payload))
            return responses.pop(0)

        monkeypatch.setattr(cli_onyx, "_request_json", fake_request)
        monkeypatch.setattr(cli_onyx.time, "sleep", lambda _: None)

        body = cli_onyx.run_gate("https://onyx.example/", "token", {"a": 1})

        assert body["status"] == "failed"
        assert calls == [
            ("POST", "https://onyx.example/api/ci/gate", {"a": 1}),
            ("GET", "https://onyx.example/api/ci/gate/gate-1", None),
        ]

    def test_times_out(self, monkeypatch):
        monkeypatch.setattr(
            cli_onyx,
            "_request_json",
            lambda *args, **kwargs: (
                202, {"gate_id": "gate-1", "status": "running"}
            ),
        )
        monkeypatch.setattr(cli_onyx.time, "sleep", lambda _: None)
        ticks = iter([0.0, 0.0, 1.0])
        monkeypatch.setattr(cli_onyx.time, "monotonic", lambda: next(ticks))

        with pytest.raises(cli_onyx.CliError, match="Timed out"):
            cli_onyx.run_gate("https://onyx.example", "token", {}, timeout_seconds=0.5)


class TestRequestJson:
    def test_network_timeout_becomes_a_cli_error(self, monkeypatch):
        def fake_urlopen(*args, **kwargs):
            raise TimeoutError("timed out")

        monkeypatch.setattr(cli_onyx.urllib.request, "urlopen", fake_urlopen)

        with pytest.raises(cli_onyx.CliError, match="timed out"):
            cli_onyx._request_json(
                "GET", "https://onyx.example/api/ci/gate/gate-1", "token"
            )


class TestOutput:
    def test_exit_codes(self):
        assert cli_onyx.exit_code_for({"status": "passed"}) == 0
        assert cli_onyx.exit_code_for({"status": "failed"}) == 1
        assert cli_onyx.exit_code_for({"status": "error"}) == 2
        assert cli_onyx.exit_code_for({"status": "running"}) == 2

    def test_annotation_escaping(self):
        assert cli_onyx._escape_data("a%b\nc") == "a%25b%0Ac"
        assert cli_onyx._escape_property("a:b,c") == "a%3Ab%2Cc"

    def test_emit_annotations_uses_error_and_warning(self, monkeypatch, capsys):
        monkeypatch.setenv("GITHUB_ACTIONS", "true")
        body = _gate_body()
        body["new_findings"].append(
            {
                "rule_id": "B101",
                "title": "Assert used",
                "description": "",
                "severity": "medium",
                "source": "bandit",
                "file": "src/other.py",
                "line": 3,
            }
        )

        cli_onyx.emit_annotations(body)

        lines = capsys.readouterr().out.splitlines()
        assert any(
            line.startswith("::error ") and "src/app.py" in line
            for line in lines
        )
        assert any(
            line.startswith("::warning ") and "src/other.py" in line
            for line in lines
        )

    def test_write_step_summary_appends(self, tmp_path, monkeypatch):
        summary = tmp_path / "summary.md"
        summary.write_text("existing\n", encoding="utf-8")
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))

        cli_onyx.write_step_summary(_gate_body())

        text = summary.read_text(encoding="utf-8")
        assert text.startswith("existing\n")
        assert "ONYX Security Gate" in text
        assert "src/app.py" in text


def _main_args(*extra):
    return [
        "gate",
        "--api-url",
        "https://onyx.example",
        "--token",
        "token",
        "--repository",
        "https://github.com/acme/app",
        "--base-sha",
        SHA_A,
        "--head-sha",
        SHA_B,
        *extra,
    ]


class TestMain:
    def test_returns_zero_for_passed(self, monkeypatch):
        monkeypatch.setattr(
            cli_onyx,
            "run_gate",
            lambda *args, **kwargs: _gate_body(status="passed", severity="medium"),
        )
        assert cli_onyx.main(_main_args()) == 0

    def test_returns_one_for_failed(self, monkeypatch):
        monkeypatch.setattr(
            cli_onyx,
            "run_gate",
            lambda *args, **kwargs: _gate_body(status="failed"),
        )
        assert cli_onyx.main(_main_args()) == 1

    def test_returns_two_on_cli_error(self, monkeypatch):
        monkeypatch.setattr(
            cli_onyx,
            "run_gate",
            MagicMock(side_effect=cli_onyx.CliError("boom")),
        )
        assert cli_onyx.main(_main_args()) == 2

    def test_missing_api_url_returns_two(self):
        code = cli_onyx.main(
            [
                "gate",
                "--repository",
                "https://github.com/acme/app",
                "--base-sha",
                SHA_A,
                "--head-sha",
                SHA_B,
            ]
        )
        assert code == 2

    def test_json_output(self, monkeypatch, capsys):
        monkeypatch.setattr(
            cli_onyx,
            "run_gate",
            lambda *args, **kwargs: _gate_body(status="failed"),
        )

        code = cli_onyx.main(_main_args("--json"))

        assert code == 1
        body = json.loads(capsys.readouterr().out)
        assert body["gate_id"] == "gate-1"
```

- [ ] **Step 7.5: Run the CLI tests**

```powershell
cd E:\Projects\ONYX\backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_cli.py -v
.\.venv\Scripts\python.exe -m ruff check cli tests/test_gate_cli.py
```

Expected: all tests pass; ruff reports no issues.

---

## Task 8: Configuration Example and Documentation

**Files:**
- Modify: `backend/.env.example`
- Create: `docs/CI_GATE.md`
- Modify: `docs/API.md`
- Modify: `docs/ARCHITECTURE.md`
- Modify: `docs/PROJECT_STATUS.md`

- [ ] **Step 8.1: Document the gate settings in `backend/.env.example`**

Insert a new section before the reserved section, and renumber the reserved section from `16` to `17`:

```dotenv
# ==============================================================================
# 16. PR SECURITY GATE
# ==============================================================================
# Server-side GitHub pull-request gate. See docs/CI_GATE.md.
GATE_ENABLED=true
# Per-scanner timeout used by the gate profile, in seconds.
GATE_SCAN_TIMEOUT_SECONDS=600
# Semgrep ruleset for the gate profile.
GATE_SEMGREP_RULES=p/ci
```

- [ ] **Step 8.2: Create `docs/CI_GATE.md`**

````markdown
# ONYX CI Security Gate

The ONYX PR security gate fails a pull request only when the change introduces
new critical or high findings in files the pull request touches. Pre-existing
findings remain visible in normal scans but do not block unrelated work.

## How it works

1. CI posts the exact `base_sha` and `head_sha` to `POST /api/ci/gate`.
2. ONYX clones both commits into separate temporary working trees.
3. ONYX hashes both trees and computes the changed-file set itself.
4. ONYX scans both trees with the fixed `gate-v1` profile: Semgrep, Bandit,
   GitLeaks (`--no-git`), and detect-secrets.
5. Findings are filtered to changed files and compared by
   `(rule_id, normalized path)` counts.
6. The policy fails on new critical/high findings, passes with warnings for
   other new findings, fails closed on clone errors, and fails closed by
   default on scanner errors.
7. The gate returns `passed`, `failed`, or `error`; the CLI maps that to exit
   codes `0`, `1`, and `2`.

The gate does not create a `ScanReport`, run AI enrichment, send notifications,
or update project statistics. It is a separate, fast, deterministic path.

## Requirements

- ONYX is reachable from the CI runner over HTTPS.
- The repository is registered as an ONYX project (`POST /api/projects` or the
  UI) and its `repository.url` matches the URL CI sends.
- The CI API token has `write:gate`; add `read:gate` only if a separate token
  will poll results.
- The ONYX host has the scanner binaries it should run. Missing scanners are
  skipped; if none are available the gate records an error, and the default
  policy fails closed.
- `GATE_ENABLED=true` (the default).

## 1. Register the repository

```bash
curl -X POST "$ONYX_API_URL/api/projects" \
  -H "Authorization: Bearer $ONYX_JWT" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "acme-app",
    "repository": {
      "url": "https://github.com/acme/app",
      "branch": "main",
      "access_token": "ghp_private_repo_token"
    }
  }'
```

The project access token is optional for public repositories. It is used only
for server-side clones and is never returned by the gate API.

## 2. Create an API token

Create a token through the ONYX UI or API with the `write:gate` scope. The token
value is shown once.

```bash
curl -X POST "$ONYX_API_URL/api/auth/api-tokens" \
  -H "Authorization: Bearer $ONYX_JWT" \
  -H "Content-Type: application/json" \
  -d '{"name": "github-actions-gate", "scopes": ["write:gate"], "expires_in_days": 90}'
```

Store the value as the `ONYX_API_TOKEN` repository secret. Store the API base
URL as `ONYX_API_URL`.

## 3. Add the GitHub Actions step

The v1 CLI is stdlib-only and runs from the ONYX backend directory. If the
workflow runs in another repository, check ONYX out into a subdirectory and pin
a tag or commit.

```yaml
name: ONYX Security Gate

on:
  pull_request:

permissions:
  contents: read

jobs:
  onyx-gate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          repository: acme/onyx
          path: onyx
          ref: ${{ vars.ONYX_CHECKOUT_REF }}

      - name: Run ONYX gate
        working-directory: onyx/backend
        env:
          ONYX_API_URL: ${{ secrets.ONYX_API_URL }}
          ONYX_API_TOKEN: ${{ secrets.ONYX_API_TOKEN }}
        run: |
          python -m cli.onyx gate \
            --repository "${{ github.event.pull_request.base.repo.clone_url }}" \
            --head-repository "${{ github.event.pull_request.head.repo.clone_url }}" \
            --base-sha "${{ github.event.pull_request.base.sha }}" \
            --head-sha "${{ github.event.pull_request.head.sha }}"
```

Set the `ONYX_CHECKOUT_REF` repository variable to a pinned ONYX tag or commit
SHA. To make the gate required, enable branch protection and require the
`onyx-gate` job. The workflow fails with exit code `1` when the gate fails.

If the workflow runs inside the ONYX repository itself, check out the repository
normally and use `working-directory: backend`.

## Policy

Default policy:

```json
{
  "fail_on_new": ["critical", "high"],
  "warn_on_new": ["medium", "low", "info"],
  "fail_on_scan_error": true
}
```

Overrides:

```bash
python -m cli.onyx gate \
  --fail-on-new critical,high,medium \
  --warn-on-new low,info \
  --allow-scan-errors \
  --repository https://github.com/acme/app \
  --base-sha "$BASE_SHA" \
  --head-sha "$HEAD_SHA"
```

- A severity in both lists fails, because failure is evaluated first.
- `--allow-scan-errors` sets `fail_on_scan_error=false`. Scanner errors remain
  visible in the response and CLI output, but the gate does not fail closed.
  It does not override clone or infrastructure failures, which always produce
  `error`.
- The gate deliberately does not use the project's `scan_config.fail_on_critical`
  flag. That flag describes whole-report behavior and would make pre-existing
  debt block every pull request.

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Gate passed |
| `1` | Gate failed: new blocking findings |
| `2` | Scan error, network failure, authentication error, timeout, or missing input |

## API

Create a run:

```bash
curl -X POST "$ONYX_API_URL/api/ci/gate" \
  -H "Authorization: Bearer $ONYX_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "repository_url": "https://github.com/acme/app",
    "base_sha": "0123456789abcdef0123456789abcdef01234567",
    "head_sha": "89abcdef0123456789abcdef0123456789abcdef"
  }'
```

`202` means a new run was created or a terminal run was reset. `200` means an
existing queued, running, passed, or failed run was reused.
Poll the returned `gate_id`:

```bash
curl "$ONYX_API_URL/api/ci/gate/$GATE_ID" \
  -H "Authorization: Bearer $ONYX_API_TOKEN"
```

Reruns are idempotent for the same repository, head SHA, profile version, and
policy. An `error` run retries automatically. A terminal run is also rescanned
when CI supplies a different base SHA, because the comparison baseline changed
(for example after retargeting the pull request). Use `"force": true` to reset
a completed `passed` or `failed` run. A queued or running run is always reused
so an in-flight scan is not reset.

## Private repositories and forks

- The base repository uses the project's `repository.access_token`.
- A forked head repository receives the token only when its scheme, host, and
  port match the base URL.
- A private fork on a different host may fail to clone; the run becomes `error`
  and the failure is visible in `error_message`.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `GATE_ENABLED` | `true` | Kill switch for both gate endpoints |
| `GATE_SCAN_TIMEOUT_SECONDS` | `600` | Per-scanner timeout |
| `GATE_SEMGREP_RULES` | `p/ci` | Semgrep ruleset for the gate profile |

## Limitations

- v1 scans both trees and filters findings by changed file. Changed-files-only
  execution is v1.1.
- Pure renames can appear as a deletion plus an addition, so a finding in a
  renamed file can be misclassified as new.
- A cross-file dataflow issue whose source changed but whose sink file did not
  is not treated as new.
- Generated and ignored directories (`.git`, `node_modules`, `vendor`, virtual
  environments, build output) are outside gate scope.
- There is no GitHub App, check-run, SARIF, or GitLab/Bitbucket integration in
  v1.
- Gate-run retention is not automated yet.
- A backend crash during a run can leave it in `running` permanently in v1.
  Queued/running runs are deliberately never reset because they may still be
  executing; stale-run recovery is a follow-up.

## Troubleshooting

| Symptom | Check |
|---|---|
| `404 Project not found` | `repository.url` on the ONYX project must match the URL CI sends (`.git` and trailing-slash variants are accepted) |
| `403 Missing project scan permission` | The token's user must own the project or be a member with the `scan` permission |
| `400 Invalid gate request` | Full 40-character lowercase SHAs and URL without embedded credentials |
| `error` with "No gate scanners are available" | Install at least one of Semgrep, Bandit, GitLeaks, or detect-secrets on the ONYX host |
| `error` cloning a private fork | The base-host guard does not send tokens to other hosts |
````

- [ ] **Step 8.3: Update `docs/API.md`**

1. In the `### API tokens` section, replace this paragraph:

```markdown
scopes, and exact/CIDR IP allowlists are enforced. Tokens are limited to
data-plane endpoints (`/api/reports`, `/api/scans`, `/api/projects`,
`/api/analytics`, `/api/stats`, `/api/compliance`, and the enterprise-security
read routes); management, authentication, and token-administration routes
require a normal JWT session. Grant only the scopes the integration needs, and
prefer an IP allowlist where the caller has stable egress addresses.
```

with:

```markdown
scopes, and exact/CIDR IP allowlists are enforced. Tokens are limited to
data-plane endpoints (`/api/reports`, `/api/scans`, `/api/projects`,
`/api/analytics`, `/api/stats`, `/api/compliance`, `/api/ci`, and the
enterprise-security read routes); management, authentication, and
token-administration routes require a normal JWT session. Gate tokens use
`read:gate` and `write:gate`: `POST /api/ci/gate` requires `write:gate`, while
`GET /api/ci/gate/{gate_id}` accepts either scope. Grant only the scopes the
integration needs, and prefer an IP allowlist where the caller has stable egress
addresses.
```

2. Add this bullet to the `## Conventions` list, after the existing validation
   bullet:

```markdown
- `POST /api/ci/gate` returns `400` for request-body validation failures
  instead of the usual `422`, so CI clients can distinguish a bad request from
  an infrastructure failure.
```

3. Add this row to the `## Permissions` table, after the scan/webhook row:

```markdown
| CI security gate | Project `scan` permission; API tokens need `write:gate` to create and `read:gate` or `write:gate` to poll |
```

4. Insert this section between `### Webhooks and scans` and
   `### Scheduled scans` in the route inventory:

````markdown
### CI security gate (`/api/ci`)

```text
POST   /api/ci/gate
GET    /api/ci/gate/{gate_id}
```

`POST /api/ci/gate` requires `write:gate` for API tokens. A new run or a reset
terminal run returns `202` and starts background work. `200` means an existing
queued, running, passed, or failed run was reused without starting new work.
`GET /api/ci/gate/{gate_id}` accepts `read:gate` or `write:gate`; JWT callers
need the project `scan` permission. See [CI Security Gate](CI_GATE.md) for the
request body, policy, and CLI setup.
````

- [ ] **Step 8.4: Update `docs/ARCHITECTURE.md`**

1. In the backend tree, add the gate files in their existing sections:

```text
│   ├── gate.py             # PR gate models and the GateRun document
```

after `│   ├── base.py             # Shared enums` in `models/`, and:

```text
│   ├── ci_gate.py          # PR gate API endpoints
```

immediately before `│   └── root modules` in `routes/`, and:

```text
│   ├── gate/               # PR gate policy, diff, matching, scanners, service
```

after `│   ├── scanning/           # Orchestrator, scanner implementations, findings`
in `services/`, and:

```text
├── cli/                    # Stdlib CI clients (`python -m cli.onyx gate`)
```

immediately before `├── knowledge/` in the backend tree.

2. Add this section after `## Scan Flow` and before `## AI Architecture`:

```markdown
## PR Security Gate

`POST /api/ci/gate` and `GET /api/ci/gate/{gate_id}` implement a separate,
asynchronous gate for GitHub pull requests. The gate:

- clones the exact requested base and head commits into separate working trees
- hashes both trees to compute the changed-file set server-side
- scans both trees with a fixed `gate-v1` profile: Semgrep, Bandit, GitLeaks
  (`--no-git`), and detect-secrets, with inline suppressions disabled and
  repository scanner ignore files quarantined
- applies only suppression rules that exist identically in both
  `.security-suppressions.yaml` files, so a pull request cannot suppress its own
  findings
- uses strict scanner result checks; a scanner that fails is recorded and
  omitted from `scanners_used`
- transports private-repository tokens through scoped environment-based git
  config over HTTPS, never in the clone URL or argv, and disables redirects
- compares findings by `(rule_id, normalized path)` counts, so a line shift is
  not a new finding but a second instance is
- fails only when new findings match the policy's `fail_on_new` severities
  (critical and high by default), and fails closed by default on scanner or
  clone errors
- persists a `GateRun` in MongoDB with a unique idempotency key

The gate does not create a `ScanReport`, run AI enrichment, send notifications,
or update project statistics. It is intentionally independent of the existing
webhook/scheduled scan path. The stdlib-only `backend/cli/onyx.py` client polls
the API, prints findings and GitHub annotations, writes a step summary when
`GITHUB_STEP_SUMMARY` is set, and maps the terminal status to exit codes 0, 1,
and 2.

See [CI_GATE.md](CI_GATE.md) for setup and usage.
```

3. In `## Data and Persistence`, include gate runs in the MongoDB sentence:

```markdown
MongoDB stores users, sessions, projects, reports, findings, schedules, audit
records, webhook events, compliance data, gate runs (`gate_runs`), and settings.
Beanie provides schema models and indexes.
```

4. In `## Authentication and Authorization`, append this sentence to the API
   token bullet:

```markdown
   The PR gate adds `read:gate` and `write:gate` scopes for `/api/ci`.
```

- [ ] **Step 8.5: Update `docs/PROJECT_STATUS.md`**

1. Add this bullet under `### Projects and scanning` after the manual/scheduled
   scan bullet:

```markdown
- PR security gate for GitHub Actions: exact base/head comparison, changed-file
  scoping, fail-on-new critical/high policy, an idempotent API, and a stdlib CLI
```

2. After the full suite in Step 8.6 passes, update the `Backend tests` row under
   `## Verified Metrics` to the exact count printed by pytest, keeping the
   existing parenthetical about the three real-Redis skips. Update
   `OpenAPI paths` to `178` and `OpenAPI operations` to `201`; if the OpenAPI
   probe prints different values, use the printed values instead. Set
   `Last verified` to the date of that successful run.

3. Add this limitation under `## Current Limitations`:

```markdown
- The PR gate scans both base and head trees and filters findings to changed
  files. Changed-files-only execution and SARIF output are deferred to v1.1;
  the gate has no GitHub App, check-run, or GitLab/Bitbucket integration yet.
```

4. Add this item to `## Next Work` as item 6, after the credential-rotation item:

```markdown
6. Extend the PR gate with changed-files-only execution, SARIF output, and a
   GitHub App check run.
```

5. Add the new document to `## Documentation`:

```markdown
- [CI Security Gate](CI_GATE.md)
```

- [ ] **Step 8.6: Run the complete verification cycle**

```powershell
cd E:\Projects\ONYX\backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_compat.py tests/test_gate_models.py tests/test_gate_policy.py tests/test_gate_diff.py tests/test_gate_matching.py tests/test_gate_scanner.py tests/test_gate_service.py tests/test_gate_routes.py tests/test_gate_auth_scopes.py tests/test_gate_cli.py -v
.\.venv\Scripts\python.exe -m ruff check models/gate.py services/gate routes/ci_gate.py cli services/auth/auth_service.py routes/auth/api_tokens.py utils/repo_clone.py services/scanning/base/config.py services/scanning/scanners/bandit_scanner.py tests/test_gate_compat.py tests/test_gate_models.py tests/test_gate_policy.py tests/test_gate_diff.py tests/test_gate_matching.py tests/test_gate_scanner.py tests/test_gate_service.py tests/test_gate_routes.py tests/test_gate_auth_scopes.py tests/test_gate_cli.py
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -c "from app import app; paths = app.openapi()['paths']; print('paths', len(paths)); print('operations', sum(len(item) for item in paths.values())); print('gate', '/api/ci/gate' in paths, '/api/ci/gate/{gate_id}' in paths)"
.\.venv\Scripts\python.exe -m cli.onyx gate --help
```

Expected:

- the gate suite passes;
- ruff reports no issues;
- the full backend suite passes with no regressions;
- the OpenAPI probe reports two new paths, 178 paths total, and 201 operations
  total, with both gate paths present;
- `python -m cli.onyx gate --help` exits 0 and lists every flag.

If the full suite count differs from the documented value, update
`docs/PROJECT_STATUS.md` with the observed number before reporting completion.
Do not mark the plan complete while any gate test or the full suite fails.

---

## Plan Complete

After Step 8.6 passes, inspect `git diff --stat` and the new files, confirm no
tokens or clone paths are present in logs or docs, and report the verification
output. Do not commit unless the user explicitly asks.
