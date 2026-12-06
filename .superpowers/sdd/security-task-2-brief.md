# Security Task 2 Brief — Error and URL credential hygiene

## Context

ONYX repo root `E:\Projects\ONYX` (Windows, PowerShell 5.1). Track: security follow-ups.
Spec: `docs/superpowers/specs/2026-10-20-security-followups-design.md` (section 2).
Goal: client-visible auto-fix errors must not echo Git/SCM stderr, provider response bodies,
or repository URLs; credential-bearing repository URLs must be rejected; report display paths
must not reveal URL userinfo; the PDF data path must not carry pending-fix payloads.

Read first:
- `backend/services/scm/auto_fix_service.py`
- `backend/utils/repo_clone.py` (`validate_repo_url`)
- `backend/services/ai/gateway.py` (`_SECRET_RE`, `_scrub`) and its tests
- `backend/routes/reports/detail.py`, `backend/routes/reports/export.py`
- `backend/utils/pdf_generator.py` and `backend/utils/report_metadata.py`
- `backend/tests/test_auto_fix_service.py`, `backend/tests/test_repo_clone_validation.py`,
  `backend/tests/test_report_export_download.py`, `backend/tests/test_gateway.py`

## Changes

### 1. New `backend/utils/scrub.py`

```python
def scrub_text(text: Any, limit: int = 300) -> str
```
- Redact URL userinfo: `scheme://user:pass@` and `scheme://token@` →
  `scheme://[REDACTED]@` (regex on `[a-zA-Z][a-zA-Z0-9+.\-]*://[^\s/@]+@`).
- Redact token shapes: existing gateway patterns (`sk-…`, `AIza…`, `Bearer …`, `ghp_…`)
  plus GitLab `glpat-…`.
- Bound to `limit` characters.
- Plain text unchanged.

### 2. `backend/services/ai/gateway.py`

- `_scrub` delegates to `scrub_text` (same `limit` default 300); remove duplicated regex.
  Existing gateway/embedding/fix-runner tests must stay green.

### 3. `backend/utils/repo_clone.py::validate_repo_url`

- For `http`/`https` URLs: reject when `urlparse` reports any username or password
  (`RepoCloneError("Repository URL must not embed credentials - use a project access token")`).
- For `ssh` scheme: reject only when a password is present; `ssh://git@github.com/...` stays valid.
- scp-style `git@github.com:owner/repo.git` stays valid.
- Keep all existing SSRF/local-path/scheme behavior.

### 4. `backend/services/scm/auto_fix_service.py`

Add `logger = logging.getLogger(__name__)`. Import `scrub_text`.
- `_clone_repo` `GitCommandError`: log `scrub_text(e, limit=500)` at warning; raise
  `AutoFixError("Git clone failed - check repository access and try again")`.
- `_push_branch` `GitCommandError`: log scrubbed; raise
  `AutoFixError("Git push failed - check repository access and try again")`.
- `_create_github_pr` / `_create_gitlab_pr` non-201: log scrubbed `response.text`; raise
  `AutoFixError(f"GitHub PR creation failed (HTTP {response.status_code})")` /
  `... "GitLab MR creation failed (HTTP ...)"` (no response body).
- `_detect_platform` unsupported: `AutoFixError("Unsupported SCM platform")` (no URL).
- `_parse_repo_info` too few parts: `AutoFixError("Could not parse repository owner/name from URL")`
  (no URL).
- Token-injection code (`https://{token}@{netloc}{path}`) stays; validation now blocks
  credential URLs before this point.

### 5. Report display/PDF redaction

- New `backend/utils/url_redaction.py`:
  ```python
  def strip_url_credentials(url: str) -> str
  ```
  Uses `urlparse`/`urlunparse`; removes username/password and preserves host/port/path/query.
  Returns non-scheme inputs (scp-style, empty) unchanged.
- `routes/reports/detail.py` and `routes/reports/export.py`: wrap
  `report.git_metadata.repository_url` with `strip_url_credentials`.
- `utils/pdf_generator.py`: same wrap for `repository_url`; replace
  `"metadata": report.metadata if report.metadata else {}` with
  `redacted_report_metadata(report.metadata)`.

## Tests (TDD: write failing tests first)

New `backend/tests/test_scrub.py`:
- URL userinfo with token and with user:pass → `[REDACTED]`, secret absent.
- `ghp_`, `glpat-`, `sk-`, `Bearer` redaction.
- non-secret text unchanged; length bounded.

Extend `backend/tests/test_repo_clone_validation.py`:
- reject `https://user:pass@github.com/owner/repo.git`
- reject `https://ghp_secret@github.com/owner/repo.git`
- reject `ssh://git:secret@github.com/owner/repo.git`
- existing accept cases (including `ssh://git@github.com/...` and scp style) still pass.

Extend `backend/tests/test_auto_fix_service.py`:
- clone failure: patch `git.Repo.clone_from` to raise `GitCommandError` containing a
  credential URL; assert `AutoFixError` message is the generic copy and contains neither
  the token nor the URL.
- GitHub PR 401: patch `httpx.AsyncClient` so `post` returns a response whose `.text`
  contains a secret; assert generic `(HTTP 401)` message without the secret.
- GitLab same.
- `_detect_platform` / `_parse_repo_info` errors do not include the URL/token
  (pass a credential URL and assert secret absent).
- caplog optional: assert raw log text is scrubbed where feasible.

Extend `backend/tests/test_report_export_download.py` (or add focused file):
- report with `repository_url="https://ghp_secret@github.com/test/repo.git"`;
  GET JSON download + GET `/api/reports/{scan_id}` detail both return a URL without
  `ghp_secret` (host/path preserved), and response text does not contain the token.
- PDF: inspect that generation succeeds; redaction is covered by helper/display tests
  (binary PDF content is not asserted).

## Verification

From `E:\Projects\ONYX\backend`:
- `.\.venv\Scripts\python.exe -m pytest tests/test_scrub.py tests/test_repo_clone_validation.py tests/test_auto_fix_service.py tests/test_gateway.py tests/test_report_export_download.py -q`
- also run `tests/test_fix_runner.py` and `tests/test_embeddings.py` (gateway scrub consumers).
- `ruff check backend files touched` if available (global `ruff` exists; venv does not have it).

## Constraints

- Do not commit or push; do not touch unrelated files.
- Generic copy must not leak operational internals; logs may retain scrubbed context only.
- Preserve existing AutoFixError messages that contain no sensitive input (e.g. missing token,
  finding-not-found) unless listed above.
- No new dependencies.

## Report back

- Files changed; tests added; exact commands/results; deviations/residual concerns.
