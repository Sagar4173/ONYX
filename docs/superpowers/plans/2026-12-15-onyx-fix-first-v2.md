# Fix-First v2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add bounded bulk local fixes to `onyx fix` and approval-gated Python dependency-upgrade PRs to backend auto-fix.

**Architecture:** Extend the existing single-finding local pipeline with a deterministic selection/aggregation layer; add a deterministic dependency-upgrade path that parses `requirements.txt`, resolves fixed versions via the existing OSV service, and reuses the pending-proposal/approval/PR flow.

**Tech Stack:** Python 3.14, argparse CLI, pydantic, pytest, existing OSV/NVD service, GitPython, existing SCM services.

## Global Constraints

- No new Python or npm dependencies.
- Bulk cap: default 5, hard maximum 10; values above the cap are rejected.
- Only `requirements.txt` dependency upgrades; no lockfiles, ranges, markers, or other ecosystems.
- Approval remains required by default; `AUTO_FIX_DRY_RUN` and token resolution semantics do not change.
- MCP exposes no bulk or dependency-write tools.
- Each task ends with its focused tests green; final release requires full suites, Ruff, frontend lint/test/build, CI, CodeQL, and `/health`.

---

### Task 1: Bulk selection and CLI flags

**Files:**
- Modify: `backend/cli/local_fix.py`
- Modify: `backend/cli/onyx.py` (fix parser at ~line 483)
- Test: `backend/tests/test_cli_local_fix.py`

**Interfaces:**
- Produces:
  - `BULK_FIX_DEFAULT_LIMIT = 5`
  - `BULK_FIX_MAX_LIMIT = 10`
  - `select_findings(result: LocalScanResult, rule_id: str = "", file_path: str = "", limit: int = BULK_FIX_DEFAULT_LIMIT) -> tuple[list[dict], list[dict], int]`
  - Returns `(selected, skipped_unsupported, skipped_over_limit)`; selection order is severity rank, file, line, rule ID.

- [ ] **Step 1: Write failing tests**

```python
def test_bulk_selection_orders_by_severity_and_caps(repo):
    findings = [
        _payload(rule_id="B1", file="b.py", line=2, severity="low"),
        _payload(rule_id="B2", file="a.py", line=3, severity="critical"),
        _payload(rule_id="B3", file="a.py", line=1, severity="high"),
    ]
    selected, unsupported, over = local_fix.select_findings(
        _scan_result(repo, findings), limit=2
    )
    assert [f["rule_id"] for f in selected] == ["B2", "B3"]
    assert over == 1
    assert unsupported == []

def test_bulk_selection_skips_findings_without_file_or_line(repo):
    findings = [_payload(file="", line=1), _payload(file="a.py", line=0)]
    selected, unsupported, over = local_fix.select_findings(
        _scan_result(repo, findings)
    )
    assert selected == []
    assert len(unsupported) == 2

def test_bulk_selection_rejects_limit_above_hard_cap(repo):
    with pytest.raises(local_fix.LocalFixError, match="hard cap"):
        local_fix.select_findings(_scan_result(repo), limit=11)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_cli_local_fix.py -q`
Expected: FAIL because `select_findings` does not exist.

- [ ] **Step 3: Implement selection**

Add severity-rank table (`critical=0` ... `info=4`, missing=`5`), validate limit `1..10`, normalize file paths through `_normalize_file`, and reject findings without a positive line or file as `skipped_unsupported`. Add `--all` (`action="store_true"`) and `--max-fixes` (`type=int, default=5`) to the `fix` parser; make `--rule-id`/`--file` optional with parser-level validation requiring them when `--all` is absent.

- [ ] **Step 4: Run tests and Ruff**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_cli_local_fix.py -q; .\.venv\Scripts\python.exe -m ruff check cli tests/test_cli_local_fix.py`
Expected: PASS and no lint errors.

- [ ] **Step 5: Commit**

```bash
git add backend/cli/local_fix.py backend/cli/onyx.py backend/tests/test_cli_local_fix.py
git commit -m "feat(cli): select bounded bulk fix candidates"
```

### Task 2: Bulk execution, aggregation, and rollback

**Files:**
- Modify: `backend/cli/local_fix.py`
- Test: `backend/tests/test_cli_local_fix.py`

**Interfaces:**
- Produces:
  - `run_local_fix_bulk(path=".", rule_id="", file_path="", apply=False, base=None, staged=False, run_tests=False, test_command=None, test_timeout=300, limit=5) -> BulkLocalFixResult`
  - `BulkLocalFixResult` fields: `status`, `path`, `max_fixes`, `fixes: list[LocalFixResult]`, `skipped_over_limit`, `skipped_unsupported: list[dict]`, `tests: dict | None`.
  - `print_bulk_result(result)` and `run_fix_command` dispatch when `args.all` is true.

Execution rules: scan once; if `--apply`, back up every touched file before its first write; each finding uses fresh file content; failed verification restores only that file and continues; tests run once after all fixes and restore **every** backup on failure/timeout; aggregate status per spec section 4.4.

- [ ] **Step 1: Write failing tests**

```python
def test_bulk_dry_run_returns_every_proposal_without_writing(repo, monkeypatch):
    ...patch scan with two findings and agent returning per-file patches...
    result = local_fix.run_local_fix_bulk(path=repo, limit=2)
    assert result.status == "proposed"
    assert len(result.fixes) == 2
    assert (repo / "a.py").read_text() == "unsafe = 1\n"

def test_bulk_failed_verification_restores_only_that_file(repo, monkeypatch):
    ...two findings, first verifies, second fails re-scan...
    result = local_fix.run_local_fix_bulk(path=repo, apply=True, limit=2)
    assert result.status == "partial"
    assert first file has patched content
    assert second file has original content

def test_bulk_test_failure_restores_all_applied_files(repo, monkeypatch):
    ...two verifications pass, _run_tests returns failed...
    result = local_fix.run_local_fix_bulk(path=repo, apply=True, run_tests=True, limit=2)
    assert result.status == "failed"
    assert both files have original content
    assert result.tests["passed"] is False
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_cli_local_fix.py -q`
Expected: FAIL because bulk runner does not exist.

- [ ] **Step 3: Implement the bulk runner**

Refactor the single-fix body into a private helper that runs one selected finding against the current tree and returns a `LocalFixResult`, then loop it in `run_local_fix_bulk`. Keep `run_local_fix` behavior unchanged for existing callers. Add JSON serialization for bulk results and text output listing each fix plus skipped counts.

- [ ] **Step 4: Run focused tests and Ruff**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_cli_local_fix.py -q; .\.venv\Scripts\python.exe -m ruff check cli tests/test_cli_local_fix.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/cli/local_fix.py backend/tests/test_cli_local_fix.py
git commit -m "feat(cli): run bounded bulk fixes with per-fix verification"
```

### Task 3: Preserve dependency metadata on findings

**Files:**
- Modify: `backend/routes/webhook/scan_operations.py` (finding conversion ~line 525)
- Modify: `backend/services/ai/fix_runner.py` (add `finding_dependency_info` helper)
- Test: `backend/tests/test_mock_scanner.py`, `backend/tests/test_fix_runner.py`

**Interfaces:**
- Produces: `finding_dependency_info(scan_report: ScanReport, finding: VulnerabilityFinding) -> dict | None` returning `{package_name, vulnerable_spec, cve_id, file_path, rule_id}` when the finding is a dependency finding.
- Conversion copies present keys (`package_name`, `vulnerable_spec`, `cve_id`) into `VulnerabilityFinding.metadata`.

- [ ] **Step 1: Write failing tests**

```python
def test_dependency_fields_are_preserved_in_finding_metadata(monkeypatch):
    ...run the mock/real conversion path with a Safety finding...
    assert finding.metadata["package_name"] == "django"
    assert finding.metadata["vulnerable_spec"] == "<4.2.14"

def test_finding_dependency_info_detects_rule_and_metadata(scan_report, finding):
    finding.metadata = {"package_name": "django", "vulnerable_spec": "<4.2.14"}
    info = finding_dependency_info(scan_report, finding)
    assert info["package_name"] == "django"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_fix_runner.py tests/test_mock_scanner.py -q`
Expected: FAIL on the new assertions.

- [ ] **Step 3: Implement metadata propagation and detection**

Build the metadata dict from non-empty finding fields, retain the raw metadata lookup as a fallback, and treat `rule_id.startswith("VULN_DEP_")` as dependency evidence.

- [ ] **Step 4: Run tests and Ruff**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_fix_runner.py tests/test_mock_scanner.py -q; .\.venv\Scripts\python.exe -m ruff check routes services/ai tests`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/routes/webhook/scan_operations.py backend/services/ai/fix_runner.py backend/tests
git commit -m "feat(auto-fix): identify dependency findings from scan metadata"
```

### Task 4: Requirements parsing and OSV version resolution

**Files:**
- Create: `backend/services/ai/dependency_upgrade.py`
- Test: `backend/tests/test_dependency_upgrade.py`

**Interfaces:**
- Produces:
  - `DependencyUpgradeError(Exception)`
  - `parse_pinned_requirement(content: str, package_name: str) -> ParsedRequirement` with `line_index`, `requirement`, `name`, `extras`, `version`.
  - `resolve_fixed_version(package_name: str, current_version: str, lookup=None) -> ResolvedUpgrade` with `version`, `advisory_ids`.
  - `render_upgraded_requirement(content: str, parsed: ParsedRequirement, new_version: str) -> str`
- `lookup` defaults to the OSV service adapter; tests inject a fake lookup returning fixed versions.

- [ ] **Step 1: Write failing tests**

```python
def test_parse_supported_requirement_forms():
    parsed = parse_pinned_requirement("django[argon2]==4.2.0  # web\n", "django")
    assert parsed.version == "4.2.0"
    assert parsed.extras == "argon2"

@pytest.mark.parametrize("line", [
    "django>=4.2\n", "django==4.2 ; python_version<'3.12'\n",
    "-r base.txt\n", "django @ https://example.com/x.whl\n",
])
def test_reject_unsupported_requirements(line):
    with pytest.raises(DependencyUpgradeError):
        parse_pinned_requirement(line, "django")

def test_resolve_picks_lowest_fixed_version_above_current():
    result = resolve_fixed_version("django", "4.2.0", lookup=fake_lookup(["4.2.14", "4.2.9"]))
    assert result.version == "4.2.9"

def test_resolve_fails_closed_without_fixed_versions():
    with pytest.raises(DependencyUpgradeError, match="no fixed version"):
        resolve_fixed_version("django", "4.2.0", lookup=fake_lookup([]))
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_dependency_upgrade.py -q`
Expected: FAIL because the module does not exist.

- [ ] **Step 3: Implement parsing, lookup adapter, and rendering**

Use `packaging.version.Version` (already available through existing dependencies) for comparisons. The OSV adapter calls `get_osv_nvd_service().query_osv(PackageQuery(name=..., version=..., ecosystem=Ecosystem.PYPI))`, collects `fixed_versions` and advisory IDs, and maps any exception to `DependencyUpgradeError`. Preserve extras and inline comments; never change the package name.

- [ ] **Step 4: Run tests and Ruff**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_dependency_upgrade.py -q; .\.venv\Scripts\python.exe -m ruff check services/ai tests/test_dependency_upgrade.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/services/ai/dependency_upgrade.py backend/tests/test_dependency_upgrade.py
git commit -m "feat(auto-fix): resolve pinned dependency upgrades via OSV"
```

### Task 5: Deterministic dependency patch gate

**Files:**
- Modify: `backend/services/ai/dependency_upgrade.py`
- Test: `backend/tests/test_dependency_upgrade.py`

**Interfaces:**
- Produces: `validate_dependency_patch(*, target_path: str, finding_file_path: str, original: str, patched: str, max_diff_lines: int) -> GateReport` (reuse `GateReport`/`GateFailure` from `fix_gates`).

Rules: target basename must be `requirements.txt`; exactly one changed line; same name and extras; `==` operator; strictly greater version; change count within `max_diff_lines`; added line restricted to requirement-safe characters; no secret-like added content (reuse `_secret_failures`).

- [ ] **Step 1: Write failing tests**

```python
def test_gate_accepts_single_package_bump():
    report = validate_dependency_patch(
        target_path="requirements.txt", finding_file_path="requirements.txt",
        original="django==4.2.0\n", patched="django==4.2.14\n", max_diff_lines=5,
    )
    assert report.passed

@pytest.mark.parametrize("patched", [
    "django==4.2.0\nflask==3.0.0\n",
    "django==4.1.0\n",
    "django>=4.2.14\n",
    "flask==4.2.14\n",
])
def test_gate_rejects_invalid_bumps(patched):
    report = validate_dependency_patch(...)
    assert not report.passed
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_dependency_upgrade.py -q`
Expected: FAIL because the gate is missing.

- [ ] **Step 3: Implement the gate**

Return a `GateReport` with `diff`, `added_lines`, and `removed_lines`, mirroring `fix_gates.validate_patch` output so the pending payload and UI keep the same shape.

- [ ] **Step 4: Run tests and Ruff**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_dependency_upgrade.py -q; .\.venv\Scripts\python.exe -m ruff check services/ai tests/test_dependency_upgrade.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/services/ai/dependency_upgrade.py backend/tests/test_dependency_upgrade.py
git commit -m "feat(auto-fix): gate dependency upgrades deterministically"
```

### Task 6: Dependency propose/approve integration

**Files:**
- Modify: `backend/services/ai/fix_runner.py`
- Modify: `backend/services/scm/auto_fix_service.py` (dependency PR title support)
- Test: `backend/tests/test_fix_runner.py`

**Interfaces:**
- `propose_fix` calls `_propose_dependency_fix(scan_report, finding, info)` when `finding_dependency_info` returns data.
- Pending payload gains `kind` (`"code"` or `"dependency"`), `package_name`, `old_version`, `new_version`, `advisory_ids`.
- `_open_pr` accepts `title`/`body_extra`; dependency titles use `Upgrade <package> to <version>`.

- [ ] **Step 1: Write failing tests**

```python
@pytest.mark.asyncio
async def test_propose_dependency_fix_stores_deterministic_pending(scan_report, dependency_finding, monkeypatch):
    ...finding metadata package_name=django; clone fixture has requirements.txt...
    monkeypatch.setattr(fix_runner, "resolve_fixed_version", lambda *a, **k: ResolvedUpgrade("4.2.14", ["GHSA-x"]))
    result = await propose_fix(scan_report, dependency_finding.id)
    assert result.status == "awaiting_approval"
    assert "django==4.2.14" in pending["patched_content"]

@pytest.mark.asyncio
async def test_propose_dependency_fix_rejects_unpinned(scan_report, dependency_finding, monkeypatch):
    ...requirements.txt has django>=4.2...
    with pytest.raises(AutoFixError, match="pinned"):
        await propose_fix(scan_report, dependency_finding.id)

@pytest.mark.asyncio
async def test_approve_dependency_fix_opens_pr_and_records_verification(...):
    ...assert _create_pr called with upgrade title and verification markdown...
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_fix_runner.py -q`
Expected: FAIL because dependency routing is absent.

- [ ] **Step 3: Implement routing and PR metadata**

Keep the code-agent path unchanged. For dependency findings: clone, read the manifest, parse, resolve, render, gate, store pending (or dry-run), and return `FixRunResult` with `model_used="osv/requirements"`. Approval stays generic; pass the stored dependency fields into `_open_pr` so the title and body are accurate. Verification remains the existing re-scan; unknown results stay `pr_created`.

- [ ] **Step 4: Run focused suites and Ruff**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_fix_runner.py tests/test_auto_fix_routes.py tests/test_auto_fix_authz.py tests/test_dependency_upgrade.py -q; .\.venv\Scripts\python.exe -m ruff check services routes tests`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/services/ai/fix_runner.py backend/services/scm/auto_fix_service.py backend/tests/test_fix_runner.py
git commit -m "feat(auto-fix): open approval-gated dependency upgrade PRs"
```

### Task 7: CLI/API documentation

**Files:**
- Modify: `README.md`, `docs/TOOLS.md` (or the CLI reference that documents `onyx fix`), `docs/PROJECT_STATUS.md`, `docs/ROADMAP.md`

**Interfaces:** none.

- [ ] **Step 1: Document bulk flags and dependency scope**

Add `--all`, `--max-fixes`, selection ordering, rollback semantics, Python-only dependency upgrades, approval behavior, and explicit non-goals.

- [ ] **Step 2: Update roadmap status**

Move Fix-first v2 from "Next" to implemented, leaving live-provider verification gaps honest.

- [ ] **Step 3: Verify docs links and wording**

Run: `git diff --check` and re-read the changed sections.
Expected: no whitespace errors or stale claims.

- [ ] **Step 4: Commit**

```bash
git add README.md docs
git commit -m "docs: describe fix-first v2 capabilities and limits"
```

### Task 8: Full verification and release

**Files:** none (verification + status docs).

- [ ] **Step 1: Run the full backend suite**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest -q`
Expected: all tests pass; record pass/skip counts.

- [ ] **Step 2: Run Ruff**

Run: `cd backend; .\.venv\Scripts\python.exe -m ruff check .`
Expected: clean.

- [ ] **Step 3: Run frontend checks**

Run: `cd frontend; npm run lint; npm test; npm run build`
Expected: clean, tests pass, production build succeeds.

- [ ] **Step 4: Update verified counts and release docs**

Update test counts and release evidence in `docs/PROJECT_STATUS.md` and `docs/ROADMAP.md`; leave external drills unverified.

- [ ] **Step 5: Commit, push, verify CI/CodeQL/health**

Push `master`, confirm CI and CodeQL success for the release SHA, confirm `production` fast-forwards, and verify `/health` reports the exact SHA.

## Self-Review

- Spec coverage: bulk CLI (Tasks 1–2), metadata/detection (Task 3), OSV/parsing (Task 4), gate (Task 5), PR flow (Task 6), docs and verification (Tasks 7–8).
- No placeholders: every task names exact files, interfaces, tests, commands, and commit messages.
- Type consistency: `ParsedRequirement`, `ResolvedUpgrade`, `finding_dependency_info`, and `GateReport` names are used consistently across tasks.
