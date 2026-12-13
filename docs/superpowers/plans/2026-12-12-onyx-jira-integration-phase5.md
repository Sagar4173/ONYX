# Jira Issue Integration (Phase 5, first slice) Implementation Plan

> **For agentic workers:** This plan is executed inline by the Build agent. Each task follows red/green TDD and ends with targeted verification. Steps use checkbox syntax.

**Goal:** Let an authenticated ONYX user connect their own Jira account and create one approval-gated Jira issue from a finding, with encrypted credentials, SSRF-safe outbound requests, idempotent links, and no autonomous writes.

**Architecture:** A per-user `JiraConnection` Beanie document stores the site URL, account email, and a Fernet-encrypted API token. A pure `JiraClient` speaks to Jira Cloud/Server REST API v2 through `httpx` with redirects disabled and a URL guard that rejects non-HTTPS and private/loopback targets. FastAPI routes expose connection CRUD, a connection test, and finding-to-issue creation. `JiraIssueLink` records each created issue and is uniquely indexed per user/scan/finding so a repeated request returns the existing issue instead of duplicating it. The React settings tab manages the connection; the finding detail sidebar creates and displays the linked issue.

**Tech Stack:** FastAPI, Beanie/Motor, httpx, Fernet (existing `encryption_service`), pytest/pytest-asyncio, React, TanStack Query, Vitest/Testing Library.

## Global Constraints

- No commit or push unless the user asks.
- Credentials are encrypted at rest; API tokens are never returned by any endpoint or written to logs.
- Every outbound Jira request is user-initiated and approval-gated. No background/autonomous ticket creation.
- Outbound Jira URLs must be HTTPS, must not embed credentials, and must resolve only to public addresses. Redirects are not followed.
- Per-user isolation: a user can only manage their own connection and create issues for reports they can already access. Admins do not implicitly inherit another user's Jira token.
- Preserve existing behavior and route patterns; no changes to the `gate-v1` profile.
- Backend tests run from `E:\Projects\ONYX\backend`; frontend tests from `E:\Projects\ONYX\frontend`.
- Keep `git diff --check` and Ruff clean.

---

## File Map

**Backend**
- Create `backend/models/integration.py` — `JiraConnection`, `JiraIssueLink`.
- Create `backend/services/integrations/__init__.py` — package exports.
- Create `backend/services/integrations/jira_url.py` — URL normalization and public-address guard.
- Create `backend/services/integrations/jira_client.py` — `JiraClient` and error types.
- Create `backend/services/integrations/jira_service.py` — DB-backed connection and issue-link operations, finding lookup, description builder.
- Create `backend/routes/integrations.py` — FastAPI router.
- Modify `backend/database.py` — register documents and create unique indexes.
- Modify `backend/app.py` — include the router.
- Create `backend/tests/test_jira_url.py`, `backend/tests/test_jira_client.py`, `backend/tests/test_jira_service.py`, `backend/tests/test_jira_routes.py`.

**Frontend**
- Modify `frontend/src/services/api.js` — `jiraAPI`.
- Create `frontend/src/components/settings/JiraCard.jsx`.
- Modify `frontend/src/components/settings/ApiTab.jsx` — render `JiraCard`.
- Create `frontend/src/components/reports/JiraIssueCard.jsx`.
- Modify `frontend/src/pages/FindingDetail.jsx` — render `JiraIssueCard` in the sidebar.
- Create `frontend/src/components/settings/JiraCard.test.jsx`.
- Create `frontend/src/components/reports/JiraIssueCard.test.jsx`.

**Docs**
- Modify `README.md`, `docs/API.md`, `docs/PROJECT_STATUS.md`, `docs/ROADMAP.md`, `docs/USER_GUIDE.md`, `docs/ARCHITECTURE.md`.
- Update the OpenAPI path/operation baseline wherever it is asserted.

---

### Task 1: Jira URL guard

**Files:** Create `backend/services/integrations/jira_url.py`, `backend/tests/test_jira_url.py`.

**Interfaces:**
- `normalize_jira_site(raw: str) -> str` returns a canonical `scheme://host[:port][/context]` string, raises `JiraUrlError` on invalid input.
- `ensure_public_jira_host(site_url: str, resolver=socket.getaddrinfo) -> None` resolves the hostname and raises `JiraUrlError` if any resolved address is private, loopback, link-local, multicast, reserved, or unspecified.

**Tests (write first, watch fail):**
- accepts `https://acme.atlassian.net` and strips a trailing slash.
- accepts a context path such as `https://jira.example.com/jira` and preserves it.
- rejects `http://`, `ftp://`, missing host, embedded userinfo, query, fragment, `..` path segments, backslash, and control characters.
- rejects `localhost`, `.local`, `.internal`, and hostnames resolving to `127.0.0.1`, `10.0.0.5`, `169.254.169.254`, `::1`, `fc00::1`, and `0.0.0.0`.
- accepts a hostname resolving only to public addresses (patch the resolver).
- an IP literal that is public is accepted; a private IP literal is rejected.

**Implementation notes:** Use `urllib.parse.urlsplit`, `ipaddress.ip_address`, and `socket.getaddrinfo(host, port, type=SOCK_STREAM)`. Normalize hostname case and IDNA. Reject non-HTTPS before resolution. Do not resolve during `normalize_` (pure), resolve in `ensure_public_...` immediately before each request.

---

### Task 2: Jira client

**Files:** Create `backend/services/integrations/jira_client.py`, `backend/tests/test_jira_client.py`.

**Interfaces:**
- `JiraClient(site_url, email, api_token, *, transport: httpx.AsyncBaseTransport | None = None, timeout: float = 15.0, resolver=None)`.
- `async test_connection() -> JiraIdentity` (`account_id`, `display_name`, `email`).
- `async create_issue(*, project_key, issue_type="Task", summary, description, priority=None) -> JiraIssue` (`key`, `url`).
- `JiraAuthError`, `JiraRequestError` (safe message, status code), `JiraUrlError` re-exported.

**Tests:**
- test_connection sends `GET /rest/api/2/myself` with Basic auth and returns the identity.
- create_issue sends `POST /rest/api/2/issue` with fields `project.key`, `issuetype.name`, `summary`, and plain-text `description`; returns key/url.
- a 401/403 raises `JiraAuthError` without including the token in `str(exc)`.
- a 400 raises `JiraRequestError` with Jira `errorMessages` but no request headers.
- redirects are not followed (`follow_redirects=False` in the constructor).
- a private-resolution host fails before any HTTP request is sent (transport records zero requests).
- timeouts and transport errors become a sanitized `JiraRequestError`.

**Implementation notes:** Build URLs with `site_url + "/rest/api/2/..."` after normalization. Use `httpx.AsyncClient(auth=(email, token), follow_redirects=False, timeout=timeout, transport=transport)`. Cap summary at 255 characters; cap description at 30,000 characters. Do not log the token or Authorization header.

---

### Task 3: Models and service layer

**Files:** Create `backend/models/integration.py`, `backend/services/integrations/jira_service.py`, `backend/services/integrations/__init__.py`, `backend/tests/test_jira_service.py`.

**Interfaces:**
- `JiraConnection` fields: `user_id: str`, `site_url: str`, `email: str`, `api_token_encrypted: str`, `default_project_key: Optional[str]`, `default_issue_type: str = "Task"`, `created_at`, `updated_at`, `last_verified_at`, `last_verified_status`.
- `JiraIssueLink` fields: `user_id`, `provider: str = "jira"`, `scan_id`, `finding_id`, `project_key`, `issue_key`, `issue_url`, `created_at``.
- `JiraConnectionService`:
  - `async get_for_user(user_id) -> Optional[JiraConnection]`
  - `async save_for_user(user_id, site_url, email, api_token: Optional[str], default_project_key, default_issue_type) -> JiraConnection`
  - `async delete_for_user(user_id) -> bool`
  - `def token(connection) -> str` (decrypts)
- `JiraIssueService`:
  - `async existing_link(user_id, scan_id, finding_id) -> Optional[JiraIssueLink]`
  - `async create_link(...) -> JiraIssueLink` (catches duplicate-key and returns the existing link)
  - `def find_finding(report, finding_id) -> Optional[VulnerabilityFinding]`
  - `def build_description(report, finding) -> str`
  - `def jira_issue_url(site_url, issue_key) -> str`

**Tests:**
- saving encrypts the token and never stores plaintext; `token()` decrypts it.
- saving without a token on update preserves the existing encrypted token.
- a connection for another user is not returned.
- description includes title, severity, scanner, rule, file/line, description, remediation, CWE/CVE/OWASP when present, and is capped at 30k.
- `find_finding` searches both `report.findings` and nested `report.scan_results[*].findings`.
- duplicate-key creation returns the pre-existing link.
- URL for key `SEC-12` is `https://site/browse/SEC-12` with the context path preserved.

**Implementation notes:** Do not add Pydantic fields that expose the encrypted token in API responses. Use `encryption_service.encrypt/decrypt`. Model tests may use `model_construct` or pure helper functions; route tests patch the service layer.

---

### Task 4: Routes and registration

**Files:** Create `backend/routes/integrations.py`, `backend/tests/test_jira_routes.py`; modify `backend/app.py`, `backend/database.py`.

**Endpoints (router prefix `/integrations/jira`):**
- `GET /api/integrations/jira` → `{"connected": bool, "site_url", "email", "token_hint", "default_project_key", "default_issue_type", "last_verified_at", "last_verified_status"}`. Never include the token.
- `PUT /api/integrations/jira` body `{site_url, email, api_token?, default_project_key?, default_issue_type?}` → saved connection metadata. 422 on invalid URL.
- `DELETE /api/integrations/jira` → 204.
- `POST /api/integrations/jira/test` → calls `test_connection` with the stored credentials; records `last_verified_*`; 400 on auth/request failure with a safe message.
- `GET /api/integrations/jira/issues?scan_id=&finding_id=` → list of links.
- `POST /api/integrations/jira/issues` body `{scan_id, finding_id, project_key?, issue_type?, summary?, description?}` → `{issue_key, issue_url, created: bool}`. Resolves the report with `get_accessible_scan_report`; 404 when the report or finding is absent; 409 when no connection exists; uses the connection defaults; idempotent per user/scan/finding.

**Tests:**
- unauthenticated requests are rejected by the existing dependency.
- GET masks the token and returns `connected: false` when absent.
- PUT rejects HTTP/private sites and embedded credentials; saves a valid site.
- user B cannot see or create with user A's connection (service is always called with B's user id).
- test endpoint maps `JiraAuthError` to 400 and does not leak the token.
- create returns 404 for an inaccessible report, 404 for a missing finding, 409 without a connection, and 200 on success.
- repeated create calls return `created: false` with the same issue key.
- `test_connection` and `create_issue` are mocked in route tests; no real network calls.

**Registration:** add the model to `init_beanie` and create indexes:
- unique `(user_id, provider, site_url)` on `JiraConnection`;
- unique `(user_id, provider, scan_id, finding_id)` on `JiraIssueLink`.
Include `integrations_router` in `app.py` with `prefix="/api"`.

---

### Task 5: Frontend API and settings

**Files:** Modify `frontend/src/services/api.js`; create `frontend/src/components/settings/JiraCard.jsx` and `.test.jsx`; modify `ApiTab.jsx`.

**Interfaces:**
- `jiraAPI.getConnection()`, `saveConnection(payload)`, `deleteConnection()`, `testConnection()`, `createIssue(payload)`, `getIssues({scanId, findingId})`.
- `JiraCard` shows connected/disconnected state, site/email/default project, a token field that is blank unless replacing, Test/Save/Disconnect actions, and status/error feedback.

**Tests:**
- renders disconnected state and saves a new connection through the mocked API.
- connected state shows the site and masked token and never renders the raw token.
- test button reports success and failure.
- disconnect requires confirmation and calls the API.
- invalid/empty required fields disable or reject submission.

---

### Task 6: Finding-detail issue card

**Files:** Create `frontend/src/components/reports/JiraIssueCard.jsx` and `.test.jsx`; modify `frontend/src/pages/FindingDetail.jsx`.

**Interfaces:**
- `JiraIssueCard({ scanId, findingId })`.
- Loads the connection and existing links. Disconnected shows a link to `/settings?tab=api`. Connected shows a project-key/issue-type form and a Create issue button. Success displays the issue key as an external link. Existing links render without a duplicate create action.

**Tests:**
- disconnected state links to settings.
- connected state creates an issue with the default project and shows the returned key.
- existing link is displayed and the create button is absent.
- API failure shows an error and leaves the form available.

---

### Task 7: Docs and final verification

- Update `docs/API.md` with the new endpoints.
- Update `docs/PROJECT_STATUS.md` (feature list, test counts, live-deployment note), `docs/ROADMAP.md` (move Jira from Later to Completed/removed), `README.md`, `docs/USER_GUIDE.md`, `docs/ARCHITECTURE.md`.
- Recount OpenAPI paths/operations and update every stored baseline.
- Run targeted backend tests, then the full backend suite; run targeted frontend tests, then the full frontend suite; Ruff; `git diff --check`.
- Run `security` specialist review on the token storage, SSRF guard, authorization, and idempotency paths before declaring completion.
- Do not commit or push.

---

## Verification Commands

```powershell
# backend targeted
cd E:\Projects\ONYX\backend
.\.venv\Scripts\python.exe -m pytest tests\test_jira_url.py tests\test_jira_client.py tests\test_jira_service.py tests\test_jira_routes.py -q

# backend full
.\.venv\Scripts\python.exe -m pytest -q

# ruff
.\.venv\Scripts\python.exe -m ruff check models\integration.py services\integrations routes\integrations.py database.py app.py tests\test_jira_*.py

# frontend targeted
cd E:\Projects\ONYX\frontend
npm test -- --run src/components/settings/JiraCard.test.jsx src/components/reports/JiraIssueCard.test.jsx

# frontend full
npm test -- --run

# whitespace
cd E:\Projects\ONYX
git diff --check
```
