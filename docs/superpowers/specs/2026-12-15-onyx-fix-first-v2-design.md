# ONYX Fix-First v2 — Design Spec

- **Date:** 2026-12-15
- **Status:** Approved
- **Scope:** Bounded bulk local fixes and Python dependency-upgrade PRs
- **Builds on:** Fix-first developer workflow (`backend/cli/local_fix.py`),
  auto-fix PR runner (`backend/services/ai/fix_runner.py`), and the
  OSV/NVD integration (`backend/services/infrastructure/osv_nvd_integration.py`)

---

## 1. Summary

Fix-first v1 proposes and optionally applies exactly one validated patch for one
local finding, and opens one approval-gated PR for one backend finding. v2 adds
two capabilities without weakening either guarantee:

1. **Bounded bulk local fixes.** `onyx fix --all` processes a deterministic,
   severity-ordered, capped set of findings. Every fix still passes the existing
   single-file gates, requires `--apply` to write, and is re-scanned
   individually. A failed fix never corrupts the tree, and a failed test run
   restores every bulk-applied file.
2. **Python dependency-upgrade PRs.** Backend auto-fix detects Safety
   dependency findings, resolves a fixed version from OSV, validates a
   one-line `requirements.txt` bump with deterministic gates, and reuses the
   existing pending-proposal, approval, PR, and verification flow. No AI model
   chooses versions.

---

## 2. Goals

1. A developer can fix up to a hard-capped number of findings in one command.
2. Selection and ordering are deterministic and reported, including skipped
   findings beyond the cap.
3. Each applied fix is independently re-scanned; a failed verification restores
   only its own file.
4. If repository tests are requested, they run once after all fixes, and a test
   failure restores every file changed by the bulk run.
5. `onyx fix` without `--all` keeps its current behavior and flags.
6. The MCP `onyx_local_fix` tool remains single-finding; no new remote write
   surface is exposed.
7. A dependency finding produces an approval-gated PR that upgrades exactly one
   pinned package to a fixed version reported by OSV.
8. Unsupported manifests, unpinned requirements, complex requirement lines, and
   missing fix information fail closed with actionable errors.
9. Auto-fix verification never claims success when the re-scan could not run.

## 3. Non-goals

- npm, Maven, Go modules, Cargo, or other ecosystem upgrades.
- Lockfile generation or transitive dependency resolution.
- Bulk backend/API fix approval in the web UI.
- Automatic merging of upgrade PRs.
- Running repository code in the API container.
- Revoking or rotating secrets.

---

## 4. Bulk local fixes

### 4.1 CLI surface

`onyx fix` gains:

| Flag | Behavior |
|---|---|
| `--all` | Process multiple findings from the local scan |
| `--max-fixes N` | Cap selected findings; default `5`, hard cap `10` |
| `--rule-id` | Optional filter in bulk mode (still required without `--all`) |
| `--file` | Optional filter in bulk mode (still required without `--all`) |
| `--line` | Single-finding mode only; rejected with `--all` |

`--apply`, `--base`, `--staged`, `--run-tests`, `--test-command`,
`--test-timeout`, and `--json` keep their current meaning. `--all` requires at
least one finding after filtering. `--max-fixes` must be `>= 1`; values above
the hard cap are rejected, not silently clamped.

### 4.2 Selection and ordering

Findings are filtered by `--rule-id` and `--file` when present, then sorted by:

1. severity: critical, high, medium, low, info;
2. file path;
3. line number;
4. rule ID.

The first `--max-fixes` entries run. The remainder are reported as
`skipped_over_limit`. Findings without a usable file path or line are reported
as `skipped_unsupported` and do not consume the cap.

### 4.3 Execution

Bulk mode runs findings sequentially in the same process:

1. Run the local scan once at the start.
2. Select and order the findings.
3. For each selected finding:
   - Re-read the file and run the bounded fix agent against the current tree.
   - Require the proposal to target the finding's file and pass the existing
     deterministic gates.
   - Without `--apply`, record the proposal and continue; nothing is written.
   - With `--apply`, verify the file is unchanged since the agent read it,
     write atomically, re-scan that file, and record `verified` or `failed`.
   - On verification failure, restore that file only.
   - On agent/gate failure, record `error` for that finding and continue.
4. After the loop, if fixes were applied and tests were requested, run the
   detected or explicit test command once.
5. If tests fail or time out, restore every file changed by this bulk run and
   mark the run `failed_tests`.

A later fix for the same file sees the earlier applied change because the agent
reads the current working tree.

### 4.4 Results and exit codes

JSON output contains an object with `status`, `path`, `max_fixes`, `fixes[]`,
`skipped_over_limit`, `skipped_unsupported`, and optional `tests`. Each
`fixes[]` entry matches the existing single-fix result shape plus `index` and
`selection` metadata.

Aggregate status:

| Status | Meaning | Exit |
|---|---|---|
| `proposed` | Every selected finding produced a proposal; nothing written | 0 |
| `verified` | Every applied fix verified (and tests passed when requested) | 0 |
| `partial` | At least one fix verified, at least one failed/errored | 1 |
| `failed` | No fix verified, or tests failed and all fixes were restored | 1 |
| `error` | The scan, selection, or run setup failed before processing | 2 |

### 4.5 Security boundaries

- The fix agent remains single-file and gate-bound; bulk mode does not widen its
  allowlist.
- Bulk mode never runs without a fresh scan.
- Tests still run without ONYX/provider credentials and only on explicit
  `--run-tests`/`--test-command` with `--apply`.
- No bulk endpoint is added to the API or MCP.

---

## 5. Python dependency-upgrade PRs

### 5.1 Detection

`propose_fix` treats a finding as a dependency finding when any of these hold:

- `finding.rule_id` starts with `VULN_DEP_`;
- the matching raw `metadata.findings` entry has a non-empty `package_name`;
- `finding.metadata` carries `package_name`.

During report construction, dependency fields (`package_name`,
`vulnerable_spec`, `cve_id`) are copied into `VulnerabilityFinding.metadata` so
API consumers do not need the raw metadata list.

### 5.2 Manifest support

Only Python `requirements.txt` files are supported.

- The finding's `file_path` must name `requirements.txt` (root or nested).
- The package must appear on exactly one line as a simple requirement:
  `name`, `name[extras]`, `name==version`, or `name[extras]==version`,
  optionally followed by a comment.
- Unpinned or range requirements, environment markers, `-r` includes, editable
  installs, URLs, and duplicate package lines are rejected with an actionable
  error. ONYX never guesses an installed version.

### 5.3 Version resolution

1. Parse the pinned version from the manifest.
2. Query the existing OSV integration with `PackageQuery(name, version,
   Ecosystem.PYPI)`.
3. Collect fixed versions from all matching advisories.
4. Choose the lowest fixed version greater than the pinned version; if no
   advisory reports a fixed version, fail closed with “no fixed version is
   available from OSV”.
5. Bound the OSV call with a timeout and treat any error as an auto-fix error
   (never fall back to a model-chosen version).

### 5.4 Patch validation

A deterministic dependency gate validates the proposed change before it can be
stored:

- the target is a regular `requirements.txt` inside the clone;
- exactly one line differs from the original;
- the package and extras are unchanged;
- the operator remains `==`;
- the new version is strictly greater than the old version;
- the diff touches no other file and stays under the configured diff bound;
- the inserted text contains only conservative requirement characters.

### 5.5 Propose, approve, verify

- `propose_fix` routes dependency findings to the deterministic upgrade path and
  returns the same `FixRunResult` shape. `model_used` is `osv/requirements`.
- The pending payload stores `kind: "dependency"`, `file_path`,
  `patched_content`, `base_sha`, the unified diff, package, and versions.
- `approve_fix` remains generic: it re-checks the finding path and base SHA,
  writes the stored content, commits, pushes, opens the PR through the existing
  SCM service, and records the outcome.
- Verification re-runs the existing repository scan. If Safety is unavailable
  or the scan fails, the result records `verified: null` with the error; the PR
  is labeled `pr_created`, never `verified`.
- `AUTO_FIX_DRY_RUN`, `AUTO_FIX_REQUIRES_APPROVAL`, token resolution, and
  repository/project URL matching are unchanged.

### 5.6 PR content

The PR title uses the existing auto-fix prefix plus
`Upgrade <package> to <version>`. The body states the advisory IDs, old and new
versions, the single changed file, the deterministic gate result, and the
verification section. No token or advisory URL credentials are included.

---

## 6. Error handling

- Bulk: agent, gate, write, and verification failures are captured per finding;
  only setup failures abort the run with exit code 2.
- Dependency: detection, parse, resolution, and gate failures map to
  `AutoFixError` and HTTP 400 via the existing route; unexpected failures remain
  HTTP 502 with a generic message and server-side logs.
- No error path writes partial files; restores are atomic best-effort with a
  warning when a restore fails.

## 7. Testing

Backend:

- bulk selection/order/cap/filtering and skipped categories;
- dry-run collects proposals without writes;
- apply verifies and restores only the failed file;
- test failure/timeout restores all applied files;
- aggregate exit codes and JSON shape;
- dependency detection from rule ID and metadata;
- manifest parsing accepts supported forms and rejects unsupported forms;
- fixed-version selection picks the lowest safe version and fails closed;
- dependency patch gate rejects multi-line/name/operator/downgrade changes;
- propose/approve dependency flow with mocked clone, OSV, and SCM calls;
- metadata propagation into `VulnerabilityFinding`.

Frontend: no changes.

Full verification: backend pytest, Ruff, frontend lint/test/build, then a release
commit with CI, CodeQL, production promotion, and `/health` evidence.

## 8. Rollout and documentation

- Update `README.md`, `docs/TOOLS.md` (or the CLI reference), `docs/ROADMAP.md`,
  and `docs/PROJECT_STATUS.md` to describe v2 capabilities and the Python-only
  dependency scope.
- Record verified test counts and release evidence in `docs/PROJECT_STATUS.md`.
- Keep live-provider verification blocked items explicit.
