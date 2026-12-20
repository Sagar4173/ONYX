> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**OpenCode execution note (outside the required header above):** In this workspace the native OpenCode Build agent owns every repository modification. Specialist agents (`reviewer`, `security`, `debugger`, `researcher`) are advisory only. Work directly on the current working tree; do not create or delete worktrees unless the user explicitly requests it. Never stage or commit the untracked evidence files `code-scanning-alerts.csv`, `codeql-open-alerts-96c0f11.json`, `codeql-open-alerts-e3975a2.json`, or `codeql-open-alerts.json`. The approved design source of truth is `docs/superpowers/specs/2026-12-18-source-first-project-setup-design.md`; keep its Draft header unchanged.

# Source-First Project Setup and GitHub Connection Implementation Plan

**Goal:** Replace ONYX's modal project creation and three inconsistent edit forms with one source-first project setup flow (`/projects/new` and project Settings) that inspects repository access honestly, supports all branches with deterministic category suggestions, encrypts project tokens with legacy compatibility, and adds an optional read-only GitHub OAuth connection.

**Architecture:** Backend adds `utils/secret_storage.py` (`enc:v1:` Fernet values with legacy plaintext compatibility), `services/infrastructure/repository_credentials.py` as the only credential resolver, a deterministic repository inspection service/endpoint combining SSRF-safe GitHub metadata with git branch discovery, deterministic category suggestion rules, and a dedicated GitHub OAuth integration (`/api/integrations/github`) storing encrypted per-user connections and hashed single-use PKCE state. Scan, gate, and auto-fix paths resolve credentials through the shared service; gate/auto-fix write paths reject connection-backed credentials. Frontend adds shared category display helpers, a GitHub integration hook/card, an inspection hook, a branch combobox, a GitHub repository picker, one canonical `ProjectSetupForm` used by `/projects/new` and project Settings, and removes the old modal/duplicate forms.

**Tech Stack:** FastAPI, Pydantic v2, Beanie/Motor (MongoDB), Fernet via existing `EncryptionService`, httpx (injectable transport, `follow_redirects=False`), pytest/pytest-asyncio; React 18, React Router, TanStack Query, existing `StyleComponents`/`SettingCard`/`ConfirmDialog`, Tailwind dark surfaces with brass accents, Vitest + Testing Library. No new backend or frontend dependencies.

## Global Constraints

- Never print, log, store in localStorage/sessionStorage/URL/query cache, or return project tokens or OAuth tokens/codes/verifiers/client secret. Tests assert redaction.
- Never label an unauthenticated GitHub 404 as definitely private. Copy is exactly: `This repository is private or unavailable. Enter an access token to check access.` Invalid credential copy: `That credential could not access this repository. Check the token's repository access and try again.`
- OAuth scopes are `repo read:user offline_access`. Disclose that `repo` is broad, ONYX uses the connection read-only, and fine-grained tokens remain an alternative.
- OAuth tokens are used only for read operations against canonical `github.com`; they are never sent to other hosts and never used for writes. Gate clone and auto-fix accept project tokens only and reject connection-backed credentials with exactly: `Connect GitHub is read-only. Add a project access token to enable this operation.`
- Do not touch existing `github_app_*` settings, the GitHub App gate, webhook gate flow, or Jira behavior. Do not touch the OpenRouter/MongoDB credential issue.
- Do not expose unwired fields (`scan_paths`, `exclude_paths`, `scan_schedule`); preserve stored values. All three repository scanners (`sast`, `secrets`, `dependency`) stay enabled by default and category changes never toggle scanners. `/api/projects/templates` defaults align to all three.
- OAuth uses fixed GitHub hosts/constants, disabled redirects, bounded timeouts, hashed single-use state (10-minute TTL), PKCE S256, exact configured redirect URI, allowlisted relative return paths, server-side token exchange, and `/user` identity revalidation. Callback has no bearer auth by design.
- Project tokens and OAuth tokens are encrypted at rest with `enc:v1:`. Undecryptable values produce actionable re-entry/reconnect messages and are never sent raw.
- Test scanning stays local-CLI only (`--run-tests`/`--test-command`); MCP exposes only `run_tests`/`test_timeout`. Do not add MCP test flags.
- Keep `docs/DEPLOYMENT.md` production invariants, `SECURITY.md`, direct-push release flow, fixed gate security policy, and `filelock` dependency cap (do not override). Do not bypass CI promotion or push to `production`.
- Do not commit `code-scanning-alerts.csv` or `codeql-open-alerts*.json`.
- Live OAuth consent, private listing, refresh, and revocation require operator-configured OAuth credentials; never claim them verified without that configuration.

## File Structure

**Backend — create**
- `backend/utils/secret_storage.py` — versioned `enc:v1:` encryption/decryption, legacy plaintext acceptance, safe error.
- `backend/models/github_oauth.py` — `GitHubConnection`, `GitHubOAuthState`.
- `backend/services/integrations/github_oauth_client.py` — fixed-host GitHub OAuth/REST/revocation client.
- `backend/services/integrations/github_oauth_service.py` — state/PKCE/connect/callback/refresh lease/repository listing/disconnect logic.
- `backend/routes/integrations_github.py` — `/api/integrations/github` routes.
- `backend/services/infrastructure/repository_credentials.py` — single credential resolver, token decryption, write-path rejection, GitHub URL helpers.
- `backend/services/infrastructure/repository_inspection.py` — repository inspection classification and GitHub metadata/git branch orchestration.
- `backend/routes/projects/inspection.py` — `POST /projects/repository/inspect`.
- `backend/services/infrastructure/category_suggestion.py` — deterministic category rules.
- `backend/scripts/encrypt_project_tokens.py` — idempotent plaintext token migration with dry-run/apply and count reporting.
- Tests: `backend/tests/test_secret_storage.py`, `test_project_credential_rules.py`, `test_config_oauth.py`, `test_github_oauth_models.py`, `test_github_oauth_client.py`, `test_github_oauth_service.py`, `test_github_oauth_routes.py`, `test_repository_credentials.py`, `test_project_service_credentials.py`, `test_project_templates.py`, `test_category_suggestion.py`, `test_repository_inspection.py`, `test_real_scanner_credentials.py`, `test_scan_credentials.py`, `test_write_path_credentials.py`, `test_encrypt_project_tokens_script.py`.

**Backend — modify**
- `backend/models/project.py` — `CredentialSource`, `custom_category`, credential fields/validators, response fields, `to_response_dict`, summary fields.
- `backend/services/infrastructure/project_service.py` — create/update credential binding/replacement/clearing, hidden-field preservation, category rules.
- `backend/routes/projects/crud.py` — use `project.to_response_dict()`.
- `backend/routes/projects/templates.py` — all categories use all three scanners.
- `backend/routes/projects/branches.py` — shared resolver plus `branches_truncated`.
- `backend/routes/projects/__init__.py` — include inspection router.
- `backend/routes/webhook/scan_operations.py` — scan project permission check and server-side read credential resolution.
- `backend/utils/repo_branches.py` — cap 2,000, empty repository support, truncation.
- `backend/services/scanning/scanners/real_scanner.py`, `backend/services/scanning/scanners/mock_scanner.py` — credential-isolated clone env/retry and optional ignored `access_token`.
- `backend/services/scm/auto_fix_service.py`, `backend/services/ai/fix_runner.py`, `backend/services/gate/service.py` — shared resolver, write rejection, secure clone/push env.
- `backend/config.py`, `backend/database.py`, `backend/app.py` — OAuth config, model registration/TTL index, router mount.
- Existing tests modified: `backend/tests/test_repository_branches.py`, `test_real_scanner_paths.py`, `test_mock_scanner.py`, `test_auto_fix_service.py`, `test_fix_runner.py`, `test_gate_service.py`.
- Env/docs: `backend/.env.example`, `deploy/oracle/backend.env.example`, `deploy/env/backend.production.env.example`, `docs/API.md`, `docs/DEPLOYMENT.md`.

**Frontend — create**
- `frontend/src/utils/projectCategory.js` — built-in labels, `getCategoryLabel`, custom category validation, suggestions from existing projects.
- `frontend/src/utils/githubIntegration.js` — disclosure copy, status copy, safe callback notice/query cleanup helpers.
- `frontend/src/hooks/useGitHubIntegration.js` — status query, connect mutation, disconnect mutation, callback notice hook.
- `frontend/src/hooks/useRepositoryInspection.js` — debounced 400 ms inspection state machine and transient-token inspection.
- `frontend/src/components/projects/projectSetupHelpers.js` — pure form state/payload/branch/autofill/category helpers.
- `frontend/src/components/projects/RepositoryBranchCombobox.jsx` — searchable keyboard branch combobox.
- `frontend/src/components/projects/GitHubRepositoryPicker.jsx` — paginated/searchable connected-repository picker.
- `frontend/src/components/projects/ProjectSetupForm.jsx` — single create/edit form.
- `frontend/src/pages/NewProject.jsx` — `/projects/new` page.
- `frontend/src/components/settings/GitHubCard.jsx` — Settings integration card.
- Tests: `src/utils/projectCategory.test.js`, `src/utils/githubIntegration.test.js`, `src/hooks/useGitHubIntegration.test.jsx`, `src/hooks/useRepositoryInspection.test.jsx`, `src/components/projects/projectSetupHelpers.test.js`, `src/components/projects/RepositoryBranchCombobox.test.jsx`, `src/components/projects/GitHubRepositoryPicker.test.jsx`, `src/components/projects/ProjectSetupForm.source.test.jsx`, `src/components/projects/ProjectSetupForm.details.test.jsx`, `src/components/projects/ProjectSetupForm.edit.test.jsx`, `src/pages/NewProject.test.jsx`, `src/components/settings/GitHubCard.test.jsx`, `src/components/settings/ApiTab.test.jsx`, `src/components/projects/ProjectManagement.test.jsx`, `src/components/projects/ProjectDetails.test.jsx`, `src/components/ui/ConfirmDialog.test.jsx`.

**Frontend — modify**
- `frontend/src/services/api.js` — `projectsAPI.inspectRepository`, `githubIntegrationAPI`.
- `frontend/src/layouts/MainLayout.jsx` — lazy `NewProject` and `/projects/new` route inside authenticated `MainLayout`.
- `frontend/src/components/projects/ProjectManagement.jsx` — New Project navigates to `/projects/new`; edit action navigates to project settings; remove modal state/usage.
- `frontend/src/components/projects/ProjectDetails.jsx` — remove edit modal/state; support `?tab=settings`; Sidebar edit switches to Settings tab.
- `frontend/src/components/projects/SettingsTab.jsx` — render shared edit form plus Danger Zone.
- `frontend/src/components/projects/OverviewTab.jsx`, `frontend/src/components/projects/ProjectSidebar.jsx` — use `getCategoryLabel(project)`.
- `frontend/src/components/projects/ProjectFilters.jsx` — render active category filter with `getCategoryLabel`.
- `frontend/src/components/projects/index.js` — remove deleted exports, add new exports.
- `frontend/src/components/settings/ApiTab.jsx` — add `GitHubCard`.
- `frontend/src/components/ui/StyleComponents.jsx` — optional `children` in `ConfirmDialog`.

**Frontend — delete**
- `frontend/src/components/projects/ProjectForm.jsx`
- `frontend/src/components/projects/EditProjectModal.jsx`
- `frontend/src/components/projects/RepositoryBranchField.jsx`
- `frontend/src/components/projects/RepositoryBranchField.test.jsx`

**Commands used throughout**
- Backend targeted: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/<file>.py -v --no-header`
- Backend full: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/ --no-header -q`
- Frontend targeted (from `frontend`): `npx vitest run src/<path>.test.jsx`
- Frontend full (from `frontend`): `npm test`
- Frontend lint/format/build (from `frontend`): `npm run lint; npm run format:check; npm run build; npm audit --omit=dev`
- Format changed frontend files (from `frontend`): `npx prettier --write <files>`

---

### Task 1: Versioned secret storage helpers

**Files:**
- Create: `backend/utils/secret_storage.py`
- Create: `backend/tests/test_secret_storage.py`

**Interfaces:**
- Consumes: `services.infrastructure.encryption_service.encryption_service`.
- Produces: `ENCRYPTED_SECRET_PREFIX = "enc:v1:"`, `SecretStorageError`, `encrypt_secret(value: Optional[str]) -> Optional[str]`, `decrypt_secret(value: Optional[str]) -> Optional[str]`, `is_encrypted_secret(value: Optional[str]) -> bool`.

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_secret_storage.py`:

```python
import logging

import pytest

from services.infrastructure.encryption_service import EncryptionService
from utils import secret_storage
from utils.secret_storage import (
    ENCRYPTED_SECRET_PREFIX,
    SecretStorageError,
    decrypt_secret,
    encrypt_secret,
    is_encrypted_secret,
)


@pytest.fixture(autouse=True)
def _isolated_encryption(monkeypatch):
    service = EncryptionService(key="unit-test-secret-key-for-storage")
    monkeypatch.setattr(secret_storage, "encryption_service", service)


def test_round_trip_uses_versioned_prefix_and_hides_plaintext():
    token = "ghp_super_secret_project_token"
    encrypted = encrypt_secret(token)

    assert encrypted is not None
    assert encrypted.startswith(ENCRYPTED_SECRET_PREFIX)
    assert token not in encrypted
    assert is_encrypted_secret(encrypted) is True
    assert decrypt_secret(encrypted) == token


def test_empty_and_none_values_are_preserved_as_none():
    assert encrypt_secret(None) is None
    assert encrypt_secret("") is None
    assert decrypt_secret(None) is None
    assert decrypt_secret("") is None
    assert is_encrypted_secret(None) is False


def test_legacy_plaintext_is_accepted_unchanged():
    assert decrypt_secret("legacy-plaintext-token") == "legacy-plaintext-token"
    assert is_encrypted_secret("legacy-plaintext-token") is False


def test_undecryptable_value_raises_safe_error_without_ciphertext_or_logs(caplog):
    bad = ENCRYPTED_SECRET_PREFIX + "not-a-valid-fernet-token-secret-value"
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(SecretStorageError) as excinfo:
            decrypt_secret(bad)

    message = str(excinfo.value)
    assert message == "Stored secret could not be decrypted. Re-enter the credential."
    assert "not-a-valid-fernet-token-secret-value" not in message
    assert "not-a-valid-fernet-token-secret-value" not in caplog.text
```

- [ ] **Step 2: Run the test and confirm failure**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_secret_storage.py -v --no-header`
Expected: collection fails with `ModuleNotFoundError: No module named 'utils.secret_storage'`.

- [ ] **Step 3: Implement the helper**

Create `backend/utils/secret_storage.py`:

```python
"""Versioned field encryption helpers for stored credentials."""
from typing import Optional

from services.infrastructure.encryption_service import encryption_service

ENCRYPTED_SECRET_PREFIX = "enc:v1:"
_UNDECRYPTABLE_MESSAGE = (
    "Stored secret could not be decrypted. Re-enter the credential."
)


class SecretStorageError(Exception):
    """Safe encryption failure; never includes secret material."""


def is_encrypted_secret(value: Optional[str]) -> bool:
    return isinstance(value, str) and value.startswith(ENCRYPTED_SECRET_PREFIX)


def encrypt_secret(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    try:
        token = encryption_service.encrypt(value)
    except Exception:
        raise SecretStorageError("Stored secret could not be encrypted.") from None
    if not token:
        raise SecretStorageError("Stored secret could not be encrypted.")
    return f"{ENCRYPTED_SECRET_PREFIX}{token}"


def decrypt_secret(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    if not is_encrypted_secret(value):
        # Legacy documents stored plaintext tokens before versioned storage.
        return value
    token = value[len(ENCRYPTED_SECRET_PREFIX) :]
    try:
        decrypted = encryption_service.decrypt(token)
    except Exception:
        raise SecretStorageError(_UNDECRYPTABLE_MESSAGE) from None
    return decrypted or None
```

- [ ] **Step 4: Run the test and confirm pass**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_secret_storage.py -v --no-header`
Expected: 4 passed.

- [ ] **Step 5: Commit**

```powershell
git add backend/utils/secret_storage.py backend/tests/test_secret_storage.py
git commit -m "feat: add versioned secret storage helpers"
```

---

### Task 2: Project model, request, and response extensions

**Files:**
- Modify: `backend/models/project.py`
- Create: `backend/tests/test_project_credential_rules.py`

**Interfaces:**
- Consumes: `utils.secret_storage` (only via service tasks later), existing `RepositoryConfig`, `Project`, `ProjectCreateRequest`, `ProjectUpdateRequest`, `ProjectResponse`, `RepositoryConfigResponse`.
- Produces:
  - `CredentialSource(str, Enum)` with `NONE = "none"`, `TOKEN = "token"`, `GITHUB_CONNECTION = "github_connection"`.
  - `clean_custom_category(value: Optional[str]) -> Optional[str]`.
  - `RepositoryConfig.credential_source`, `RepositoryConfig.effective_credential_source()`, `RepositoryConfig.has_saved_token()`.
  - `Project.custom_category`, `Project.to_response_dict()`.
  - Create fields: `custom_category`, `access_token`, `use_github_connection`; update fields additionally `clear_credential`.
  - `RepositoryConfigResponse.credential_source`, `RepositoryConfigResponse.has_saved_token`; `ProjectResponse.custom_category`; summary keys `custom_category` and `credential_source`.

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_project_credential_rules.py`:

```python
import pytest
from pydantic import ValidationError

from models.base import ProjectCategory
from models.project import (
    CredentialSource,
    Project,
    ProjectCreateRequest,
    ProjectUpdateRequest,
    RepositoryConfig,
    RepositoryConfigResponse,
)


def _valid_create(**overrides):
    payload = {
        "name": "Demo",
        "repository": {"url": "https://github.com/acme/demo"},
    }
    payload.update(overrides)
    return ProjectCreateRequest(**payload)


def test_legacy_plaintext_token_derives_token_credential_source():
    repo = RepositoryConfig(
        url="https://github.com/acme/demo", access_token="legacy-token"
    )

    assert repo.effective_credential_source() == CredentialSource.TOKEN
    assert repo.has_saved_token() is True


def test_connection_source_has_no_saved_token():
    repo = RepositoryConfig(
        url="https://github.com/acme/demo",
        credential_source=CredentialSource.GITHUB_CONNECTION,
    )

    assert repo.effective_credential_source() == CredentialSource.GITHUB_CONNECTION
    assert repo.has_saved_token() is False


def test_clean_custom_category_collapses_whitespace_and_rejects_bad_values():
    request = _valid_create(
        category="other", custom_category="  Internal   Tools  "
    )
    assert request.custom_category == "Internal Tools"

    with pytest.raises(ValidationError, match="1-50 characters"):
        _valid_create(category="other", custom_category="   ")
    with pytest.raises(ValidationError, match="1-50 characters"):
        _valid_create(category="other", custom_category="x" * 51)
    with pytest.raises(ValidationError, match="1-50 characters"):
        _valid_create(category="other", custom_category="bad\nname")


def test_credential_controls_are_mutually_exclusive():
    with pytest.raises(ValidationError, match="Choose either"):
        _valid_create(
            access_token="token",
            use_github_connection=True,
            repository={"url": "https://github.com/acme/demo", "access_token": None},
        )
    with pytest.raises(ValidationError, match="Choose one credential change"):
        ProjectUpdateRequest(
            clear_credential=True,
            access_token="token",
        )


def test_embedded_url_credentials_are_rejected():
    with pytest.raises(ValidationError, match="must not embed credentials"):
        _valid_create(repository={"url": "https://user:pass@github.com/acme/demo"})


def test_legacy_repository_access_token_remains_accepted():
    request = _valid_create(
        repository={
            "url": "https://github.com/acme/demo",
            "access_token": "legacy-body-token",
        }
    )
    assert request.repository.access_token == "legacy-body-token"


def test_response_dict_redacts_token_and_reports_source():
    project = Project(
        name="Demo",
        repository=RepositoryConfig(
            url="https://github.com/acme/demo",
            access_token="plaintext-secret",
            credential_source=CredentialSource.TOKEN,
        ),
        owner_id="user-1",
        created_by="user-1",
        custom_category="Internal Tools",
    )
    data = project.to_response_dict()

    assert data["custom_category"] == "Internal Tools"
    assert data["repository"]["credential_source"] == CredentialSource.TOKEN
    assert data["repository"]["has_saved_token"] is True
    assert "access_token" not in data["repository"]
    assert "plaintext-secret" not in repr(data)


def test_response_models_exclude_access_token():
    fields = RepositoryConfigResponse.model_fields
    assert "access_token" not in fields
    assert "credential_source" in fields
    assert "has_saved_token" in fields
```

- [ ] **Step 2: Run the test and confirm failure**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_project_credential_rules.py -v --no-header`
Expected: import fails because `CredentialSource` does not exist.

- [ ] **Step 3: Implement the model additions**

In `backend/models/project.py`, add `from enum import Enum` and `model_validator` to the Pydantic import, then add before `RepositoryConfig`:

```python
class CredentialSource(str, Enum):
    """How a project repository credential is obtained."""

    NONE = "none"
    TOKEN = "token"
    GITHUB_CONNECTION = "github_connection"


def clean_custom_category(value: Optional[str]) -> Optional[str]:
    """Trim and collapse whitespace; reject empty, overlong, or control values."""
    if value is None:
        return None
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError(
            "Custom category must be 1-50 characters without control characters"
        )
    cleaned = " ".join(value.split())
    if not cleaned or len(cleaned) > 50:
        raise ValueError(
            "Custom category must be 1-50 characters without control characters"
        )
    return cleaned
```

Extend `RepositoryConfig` with `credential_source: CredentialSource = CredentialSource.NONE` and methods:

```python
    def effective_credential_source(self) -> CredentialSource:
        if self.credential_source != CredentialSource.NONE:
            return self.credential_source
        return CredentialSource.TOKEN if self.access_token else CredentialSource.NONE

    def has_saved_token(self) -> bool:
        return (
            self.effective_credential_source() == CredentialSource.TOKEN
            and bool(self.access_token)
        )
```

Add `custom_category: Optional[str] = Field(default=None, description="Custom category when category is other")` to `Project`, and add `to_response_dict` beside `to_dict_summary`:

```python
    def to_response_dict(self) -> Dict[str, Any]:
        """Serialize without ever exposing stored credential material."""
        data = self.model_dump()
        source = self.repository.effective_credential_source()
        data["id"] = str(self.id)
        data["custom_category"] = getattr(self, "custom_category", None)
        data["repository"] = {
            "url": self.repository.url,
            "branch": self.repository.branch,
            "credential_source": source,
            "has_saved_token": (
                source == CredentialSource.TOKEN and bool(self.repository.access_token)
            ),
            "scan_paths": list(self.repository.scan_paths),
            "exclude_paths": list(self.repository.exclude_paths),
        }
        return data
```

In `to_dict_summary()` add (guarding attributes that legacy test doubles do not define):

```python
            "custom_category": getattr(self, "custom_category", None),
            "credential_source": getattr(
                self.repository,
                "effective_credential_source",
                lambda: CredentialSource.NONE,
            )().value,
```

Extend `ProjectCreateRequest` with:

```python
    custom_category: Optional[str] = Field(default=None, description="Custom category when category is other")
    access_token: Optional[str] = Field(default=None, max_length=1024)
    use_github_connection: bool = False
```

Add validators to `ProjectCreateRequest`:

```python
    @field_validator("custom_category")
    @classmethod
    def _clean_custom_category(cls, value: Optional[str]) -> Optional[str]:
        return clean_custom_category(value)

    @model_validator(mode="after")
    def _validate_credential_choice(self) -> "ProjectCreateRequest":
        body_token = self.repository.access_token or None
        if self.access_token and body_token:
            raise ValueError("Choose either a project access token or a GitHub connection")
        if self.use_github_connection and (self.access_token or body_token):
            raise ValueError("Choose either a project access token or a GitHub connection")
        return self
```

Extend `ProjectUpdateRequest` with the same three fields plus `clear_credential: bool = False`, plus:

```python
    @field_validator("custom_category")
    @classmethod
    def _clean_custom_category(cls, value: Optional[str]) -> Optional[str]:
        return clean_custom_category(value)

    @model_validator(mode="after")
    def _validate_credential_choice(self) -> "ProjectUpdateRequest":
        body_token = (
            self.repository.access_token
            if self.repository is not None and "access_token" in self.repository.model_fields_set
            else None
        )
        if self.access_token and body_token:
            raise ValueError("Choose either a project access token or a GitHub connection")
        token = self.access_token or body_token
        if self.use_github_connection and token:
            raise ValueError("Choose either a project access token or a GitHub connection")
        if self.clear_credential and (self.use_github_connection or token):
            raise ValueError("Choose one credential change per request")
        return self
```

Update `RepositoryConfigResponse` fields to `url`, `branch`, `credential_source: CredentialSource = CredentialSource.NONE`, `has_saved_token: bool = False`, `scan_paths`, `exclude_paths`; add `custom_category: Optional[str] = None` to `ProjectResponse`. The defaults keep existing response-model instantiations in `backend/tests/test_credential_url_boundaries.py` valid.

- [ ] **Step 4: Run the test and confirm pass**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_project_credential_rules.py -v --no-header`
Expected: 8 passed.

- [ ] **Step 5: Commit**

```powershell
git add backend/models/project.py backend/tests/test_project_credential_rules.py
git commit -m "feat: extend project models for credential sources and custom categories"
```

---

### Task 3: GitHub OAuth configuration and Beanie models

**Files:**
- Modify: `backend/config.py`, `backend/database.py`
- Create: `backend/models/github_oauth.py`, `backend/tests/test_config_oauth.py`, `backend/tests/test_github_oauth_models.py`

**Interfaces:**
- Consumes: existing `Settings`, `database.DOCUMENT_MODELS`, `SsoNonce` TTL index pattern.
- Produces:
  - Settings fields `github_oauth_client_id`, `github_oauth_client_secret`, `github_oauth_redirect_uri`; property `github_oauth_configured -> bool`.
  - `GitHubConnectionStatus(str, Enum)` with `ACTIVE = "active"`, `NEEDS_REAUTHORIZATION = "needs_reauthorization"`.
  - `GitHubConnection` document (`user_id` unique, identity, encrypted tokens, expiries, scopes, status, refresh version/lease fields).
  - `GitHubOAuthState` document (`state_hash` unique, `user_id`, `return_to`, `encrypted_code_verifier`, `expires_at` TTL index).

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_config_oauth.py`:

```python
from config import Settings


def _settings(**overrides):
    values = {
        "secret_key": "x" * 32,
        "github_oauth_client_id": "",
        "github_oauth_client_secret": "",
        "github_oauth_redirect_uri": "",
    }
    values.update(overrides)
    return Settings(**values)


def test_oauth_is_unconfigured_when_any_field_is_missing():
    assert _settings().github_oauth_configured is False
    assert _settings(github_oauth_client_id="cid").github_oauth_configured is False
    assert _settings(
        github_oauth_client_id="cid",
        github_oauth_client_secret="secret",
    ).github_oauth_configured is False


def test_valid_https_redirect_uri_configures_oauth():
    settings = _settings(
        github_oauth_client_id="cid",
        github_oauth_client_secret="secret",
        github_oauth_redirect_uri="https://onyx.example.com/api/integrations/github/callback",
    )
    assert settings.github_oauth_configured is True


def test_invalid_redirect_uris_keep_oauth_unconfigured():
    for uri in [
        "/api/integrations/github/callback",
        "https://user:pass@onyx.example.com/api/integrations/github/callback",
        "https://onyx.example.com/callback?x=1",
        "https://onyx.example.com/callback#frag",
    ]:
        settings = _settings(
            github_oauth_client_id="cid",
            github_oauth_client_secret="secret",
            github_oauth_redirect_uri=uri,
        )
        assert settings.github_oauth_configured is False


def test_production_requires_https_redirect_uri():
    settings = _settings(
        environment="production",
        github_oauth_client_id="cid",
        github_oauth_client_secret="secret",
        github_oauth_redirect_uri="http://localhost:8000/api/integrations/github/callback",
    )
    assert settings.github_oauth_configured is False
```

Create `backend/tests/test_github_oauth_models.py`:

```python
from database import DOCUMENT_MODELS
from models.github_oauth import GitHubConnection, GitHubOAuthState


def test_oauth_documents_are_registered():
    assert GitHubConnection in DOCUMENT_MODELS
    assert GitHubOAuthState in DOCUMENT_MODELS


def test_oauth_models_have_unique_and_ttl_indexes():
    connection_indexes = GitHubConnection.Settings.indexes
    state_indexes = GitHubOAuthState.Settings.indexes

    assert any(
        index.document["key"] == [("user_id", 1)] and index.document.get("unique")
        for index in connection_indexes
    )
    assert any(
        index.document["key"] == [("state_hash", 1)] and index.document.get("unique")
        for index in state_indexes
    )
    assert any(
        index.document["key"] == [("expires_at", 1)]
        and index.document.get("expireAfterSeconds") == 0
        for index in state_indexes
    )


def test_token_fields_are_hidden_from_repr():
    connection = GitHubConnection(
        user_id="user-1",
        github_user_id="42",
        login="octocat",
        encrypted_access_token="enc:v1:access-ciphertext",
        encrypted_refresh_token="enc:v1:refresh-ciphertext",
    )
    state = GitHubOAuthState(
        state_hash="hash",
        user_id="user-1",
        return_to="/projects/new",
        encrypted_code_verifier="enc:v1:verifier-ciphertext",
        expires_at=connection.connected_at,
    )
    text = repr(connection) + repr(state)
    assert "access-ciphertext" not in text
    assert "refresh-ciphertext" not in text
    assert "verifier-ciphertext" not in text
```

- [ ] **Step 2: Run tests and confirm failure**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_config_oauth.py tests/test_github_oauth_models.py -v --no-header`
Expected: tests fail because `github_oauth_configured` and `models.github_oauth` do not exist.

- [ ] **Step 3: Implement config and models**

In `backend/config.py`, add `from urllib.parse import urlparse` if absent and add fields near the GitHub App block:

```python
    # Optional GitHub OAuth App connection (separate from GitHub App gate)
    github_oauth_client_id: str = Field(default="", env="GITHUB_OAUTH_CLIENT_ID")
    github_oauth_client_secret: str = Field(default="", env="GITHUB_OAUTH_CLIENT_SECRET")
    github_oauth_redirect_uri: str = Field(default="", env="GITHUB_OAUTH_REDIRECT_URI")
```

Add property to `Settings`:

```python
    @property
    def github_oauth_configured(self) -> bool:
        client_id = self.github_oauth_client_id.strip()
        client_secret = self.github_oauth_client_secret.strip()
        redirect_uri = self.github_oauth_redirect_uri.strip()
        if not (client_id and client_secret and redirect_uri):
            return False
        try:
            parsed = urlparse(redirect_uri)
        except ValueError:
            return False
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return False
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            return False
        if self.environment.lower() == "production" and parsed.scheme != "https":
            return False
        return True
```

Create `backend/models/github_oauth.py`:

```python
"""Optional read-only GitHub OAuth connection models."""
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional

from beanie import Document
from pydantic import Field
from pymongo import IndexModel


class GitHubConnectionStatus(str, Enum):
    ACTIVE = "active"
    NEEDS_REAUTHORIZATION = "needs_reauthorization"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class GitHubConnection(Document):
    user_id: str
    github_user_id: str
    login: str
    avatar_url: Optional[str] = None
    status: GitHubConnectionStatus = GitHubConnectionStatus.ACTIVE
    encrypted_access_token: str = Field(..., repr=False)
    encrypted_refresh_token: Optional[str] = Field(default=None, repr=False)
    access_token_expires_at: Optional[datetime] = None
    refresh_token_expires_at: Optional[datetime] = None
    scopes: List[str] = Field(default_factory=list)
    connected_at: datetime = Field(default_factory=_utc_now)
    updated_at: datetime = Field(default_factory=_utc_now)
    last_refreshed_at: Optional[datetime] = None
    refresh_version: int = 0
    refresh_lease_owner: Optional[str] = Field(default=None, repr=False)
    refresh_lease_expires_at: Optional[datetime] = None

    class Settings:
        name = "github_connections"
        indexes = [IndexModel([("user_id", 1)], unique=True)]


class GitHubOAuthState(Document):
    state_hash: str
    user_id: str
    return_to: str
    encrypted_code_verifier: str = Field(..., repr=False)
    created_at: datetime = Field(default_factory=_utc_now)
    expires_at: datetime

    class Settings:
        name = "github_oauth_states"
        indexes = [
            IndexModel([("state_hash", 1)], unique=True),
            IndexModel([("expires_at", 1)], expireAfterSeconds=0),
        ]
```

In `backend/database.py`, import `GitHubConnection, GitHubOAuthState` from `models.github_oauth` and add both to `DOCUMENT_MODELS` after `GitHubWebhookDelivery`.

- [ ] **Step 4: Run tests and confirm pass**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_config_oauth.py tests/test_github_oauth_models.py -v --no-header`
Expected: 7 passed.

- [ ] **Step 5: Commit**

```powershell
git add backend/config.py backend/database.py backend/models/github_oauth.py backend/tests/test_config_oauth.py backend/tests/test_github_oauth_models.py
git commit -m "feat: add GitHub OAuth configuration and models"
```

---

### Task 4: Fixed-host GitHub OAuth HTTP client

**Files:**
- Create: `backend/services/integrations/github_oauth_client.py`, `backend/tests/test_github_oauth_client.py`

**Interfaces:**
- Consumes: `httpx`, `hashlib`, `base64`, `secrets`, `urllib.parse.urlencode`.
- Produces:
  - Constants `GITHUB_AUTHORIZE_URL`, `GITHUB_TOKEN_URL`, `GITHUB_API_BASE`, `GITHUB_SCOPES`, `GITHUB_SCOPE_LIST`.
  - Exceptions `GitHubOAuthError`, `GitHubAuthError`, `GitHubRateLimitError`, `GitHubUnavailableError`.
  - Dataclasses `GitHubToken(access_token, refresh_token, expires_at, refresh_token_expires_at, scopes)`, `GitHubUser(id, login, avatar_url)`, `GitHubRepository`.
  - `create_pkce_pair() -> tuple[str, str]` (verifier, S256 challenge).
  - `build_authorize_url(client_id, redirect_uri, state, code_challenge) -> str`.
  - `GitHubOAuthClient(transport=None, timeout=10.0)` with `exchange_code`, `refresh_access_token`, `get_user`, `get_repository`, `list_repositories`, `revoke_grant`.
  - Route uses `get_repository(owner, repo, access_token=None) -> GitHubRepository | None`; returns `None` only for 404.

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_github_oauth_client.py`:

```python
import base64
import hashlib
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from services.integrations.github_oauth_client import (
    GITHUB_AUTHORIZE_URL,
    GITHUB_SCOPES,
    GitHubAuthError,
    GitHubOAuthClient,
    GitHubRateLimitError,
    GitHubUnavailableError,
    build_authorize_url,
    create_pkce_pair,
)


def _client(handler):
    return GitHubOAuthClient(transport=httpx.MockTransport(handler))


def test_authorize_url_uses_fixed_host_pkce_and_scopes():
    verifier, challenge = create_pkce_pair()
    expected = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode("ascii")).digest()
    ).decode("ascii").rstrip("=")
    assert challenge == expected

    url = build_authorize_url(
        "client-123", "https://onyx.example.com/api/integrations/github/callback", "state-1", challenge
    )
    parsed = urlparse(url)
    query = parse_qs(parsed.query)

    assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == GITHUB_AUTHORIZE_URL
    assert query["client_id"] == ["client-123"]
    assert query["scope"] == [GITHUB_SCOPES]
    assert query["state"] == ["state-1"]
    assert query["code_challenge"] == [challenge]
    assert query["code_challenge_method"] == ["S256"]


@pytest.mark.asyncio
async def test_exchange_code_returns_token_and_parses_scopes():
    captured = {}

    def handler(request):
        captured["url"] = str(request.url)
        captured["body"] = parse_qs(request.content.decode())
        captured["accept"] = request.headers.get("accept")
        return httpx.Response(
            200,
            json={
                "access_token": "access-1",
                "refresh_token": "refresh-1",
                "expires_in": 3600,
                "refresh_token_expires_in": 7200,
                "scope": "repo,read:user,offline_access",
                "token_type": "bearer",
            },
        )

    result = await _client(handler).exchange_code(
        code="code-1",
        code_verifier="verifier-1",
        redirect_uri="https://onyx.example.com/api/integrations/github/callback",
        client_id="cid",
        client_secret="csecret",
    )

    assert captured["url"] == "https://github.com/login/oauth/access_token"
    assert captured["body"]["code_verifier"] == ["verifier-1"]
    assert captured["body"]["client_secret"] == ["csecret"]
    assert captured["accept"] == "application/json"
    assert result.access_token == "access-1"
    assert result.refresh_token == "refresh-1"
    assert result.scopes == ["repo", "read:user", "offline_access"]
    assert result.expires_at is not None
    assert result.refresh_token_expires_at is not None


@pytest.mark.asyncio
async def test_get_repository_404_returns_none_and_errors_are_safe():
    def handler(request):
        if "missing" in request.url.path:
            return httpx.Response(404, json={"message": "Not Found"})
        if "denied" in request.url.path:
            return httpx.Response(401, json={"message": "Bad credentials"})
        if "limited" in request.url.path:
            return httpx.Response(403, headers={"x-ratelimit-remaining": "0"})
        return httpx.Response(429)

    client = _client(handler)
    assert await client.get_repository("acme", "missing") is None

    with pytest.raises(GitHubAuthError) as auth_error:
        await client.get_repository("acme", "denied", access_token="secret-token")
    assert "secret-token" not in str(auth_error.value)

    with pytest.raises(GitHubRateLimitError):
        await client.get_repository("acme", "limited")
    with pytest.raises(GitHubRateLimitError):
        await client.get_repository("acme", "throttled")


@pytest.mark.asyncio
async def test_list_repositories_maps_fields_and_has_more():
    def handler(request):
        assert request.url.path == "/user/repos"
        assert request.headers["authorization"] == "Bearer server-token"
        return httpx.Response(
            200,
            json=[
                {
                    "id": 7,
                    "full_name": "acme/app",
                    "html_url": "https://github.com/acme/app",
                    "description": "Demo",
                    "private": True,
                    "default_branch": "main",
                    "language": "Python",
                    "archived": False,
                    "updated_at": "2026-12-18T00:00:00Z",
                }
            ],
        )

    items, has_more = await _client(handler).list_repositories("server-token", page=1)
    assert has_more is False
    assert items[0]["full_name"] == "acme/app"
    assert items[0]["private"] is True


@pytest.mark.asyncio
async def test_revoke_grant_uses_application_grant_endpoint_and_never_leaks_token():
    captured = {}

    def handler(request):
        captured["method"] = request.method
        captured["url"] = str(request.url)
        captured["body"] = request.content.decode()
        captured["auth"] = request.headers.get("authorization")
        return httpx.Response(204)

    ok = await _client(handler).revoke_grant("secret-token", "cid", "csecret")
    assert ok is True
    assert captured["method"] == "DELETE"
    assert captured["url"] == "https://api.github.com/applications/cid/grant"
    assert '"secret-token"' in captured["body"]
    assert captured["auth"].startswith("Basic ")


@pytest.mark.asyncio
async def test_network_failure_maps_to_unavailable():
    def handler(request):
        raise httpx.ConnectError("boom secret-token")

    with pytest.raises(GitHubUnavailableError) as excinfo:
        await _client(handler).get_user("secret-token")
    assert "secret-token" not in str(excinfo.value)
```

- [ ] **Step 2: Run tests and confirm failure**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_github_oauth_client.py -v --no-header`
Expected: import fails because `github_oauth_client` does not exist.

- [ ] **Step 3: Implement the client**

Create `backend/services/integrations/github_oauth_client.py` with fixed constants and injectable transport:

```python
"""Fixed-host GitHub OAuth and REST client. Never logs codes or tokens."""
import base64
import hashlib
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode

import httpx

logger = logging.getLogger(__name__)

GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_API_BASE = "https://api.github.com"
GITHUB_SCOPE_LIST = ["repo", "read:user", "offline_access"]
GITHUB_SCOPES = " ".join(GITHUB_SCOPE_LIST)
GITHUB_ACCEPT = "application/vnd.github+json"
GITHUB_API_VERSION = "2022-11-28"


class GitHubOAuthError(Exception):
    """Safe GitHub integration failure."""


class GitHubAuthError(GitHubOAuthError):
    """GitHub rejected the token or credentials."""


class GitHubRateLimitError(GitHubOAuthError):
    """GitHub rate limit reached."""


class GitHubUnavailableError(GitHubOAuthError):
    """GitHub could not be reached or returned a server failure."""


@dataclass
class GitHubToken:
    access_token: str
    refresh_token: Optional[str]
    expires_at: Optional[datetime]
    refresh_token_expires_at: Optional[datetime]
    scopes: List[str]


@dataclass
class GitHubUser:
    id: str
    login: str
    avatar_url: Optional[str]


@dataclass
class GitHubRepository:
    id: str
    full_name: str
    html_url: str
    description: Optional[str]
    private: bool
    default_branch: Optional[str]
    language: Optional[str]
    topics: List[str]
    archived: bool
    updated_at: Optional[str]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def create_pkce_pair() -> Tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def build_authorize_url(
    client_id: str, redirect_uri: str, state: str, code_challenge: str
) -> str:
    query = urlencode(
        {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": GITHUB_SCOPES,
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
    )
    return f"{GITHUB_AUTHORIZE_URL}?{query}"


class GitHubOAuthClient:
    def __init__(
        self,
        transport: Optional[httpx.AsyncBaseTransport] = None,
        timeout: float = 10.0,
    ) -> None:
        self._transport = transport
        self._timeout = timeout

    async def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        try:
            async with httpx.AsyncClient(
                transport=self._transport,
                timeout=self._timeout,
                follow_redirects=False,
            ) as client:
                return await client.request(method, url, **kwargs)
        except httpx.TimeoutException:
            logger.warning("GitHub request timed out: %s %s", method, url)
            raise GitHubUnavailableError("GitHub request timed out.") from None
        except httpx.HTTPError as exc:
            logger.warning(
                "GitHub request failed: %s %s (%s)", method, url, type(exc).__name__
            )
            raise GitHubUnavailableError("GitHub is unavailable right now.") from None

    def _raise_for_api_response(
        self, response: httpx.Response, *, allow_not_found: bool = False
    ) -> None:
        status = response.status_code
        if 200 <= status < 300:
            return
        if allow_not_found and status == 404:
            return
        if status == 401:
            raise GitHubAuthError("GitHub authentication failed. Reconnect GitHub.")
        if status == 429 or (
            status == 403
            and response.headers.get("x-ratelimit-remaining") == "0"
        ):
            raise GitHubRateLimitError("GitHub rate limit reached. Try again shortly.")
        if status == 403:
            raise GitHubAuthError("GitHub denied access to this resource.")
        if status >= 500:
            raise GitHubUnavailableError("GitHub is unavailable right now.")
        raise GitHubOAuthError("GitHub request could not be completed.")

    async def _token_request(self, data: Dict[str, str]) -> GitHubToken:
        response = await self._request(
            "POST",
            GITHUB_TOKEN_URL,
            data=data,
            headers={"Accept": "application/json"},
        )
        if response.status_code >= 400:
            self._raise_for_api_response(response)
        try:
            payload = response.json()
        except ValueError:
            raise GitHubUnavailableError("GitHub returned an invalid token response.") from None
        if not isinstance(payload, dict) or payload.get("error"):
            error_code = payload.get("error") if isinstance(payload, dict) else ""
            if error_code in ("bad_verification_code", "incorrect_client_credentials"):
                raise GitHubAuthError("GitHub rejected the authorization code.")
            raise GitHubOAuthError("GitHub did not return an access token.")
        access_token = payload.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            raise GitHubOAuthError("GitHub did not return an access token.")
        now = _utc_now()
        expires_in = payload.get("expires_in")
        refresh_expires_in = payload.get("refresh_token_expires_in")
        scopes = [
            scope.strip()
            for scope in str(payload.get("scope") or "").replace(",", " ").split()
            if scope.strip()
        ]
        refresh_token = payload.get("refresh_token")
        return GitHubToken(
            access_token=access_token,
            refresh_token=refresh_token if isinstance(refresh_token, str) and refresh_token else None,
            expires_at=now + timedelta(seconds=int(expires_in)) if isinstance(expires_in, (int, float)) else None,
            refresh_token_expires_at=(
                now + timedelta(seconds=int(refresh_expires_in))
                if isinstance(refresh_expires_in, (int, float))
                else None
            ),
            scopes=scopes,
        )

    async def exchange_code(
        self, *, code: str, code_verifier: str, redirect_uri: str, client_id: str, client_secret: str
    ) -> GitHubToken:
        return await self._token_request(
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
                "client_id": client_id,
                "client_secret": client_secret,
                "code_verifier": code_verifier,
            }
        )

    async def refresh_access_token(
        self, *, refresh_token: str, client_id: str, client_secret: str
    ) -> GitHubToken:
        return await self._token_request(
            {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": client_id,
                "client_secret": client_secret,
            }
        )

    def _api_headers(self, access_token: Optional[str]) -> Dict[str, str]:
        headers = {"Accept": GITHUB_ACCEPT, "X-GitHub-Api-Version": GITHUB_API_VERSION}
        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"
        return headers

    async def get_user(self, access_token: str) -> GitHubUser:
        response = await self._request(
            "GET", f"{GITHUB_API_BASE}/user", headers=self._api_headers(access_token)
        )
        self._raise_for_api_response(response)
        try:
            payload = response.json()
            return GitHubUser(
                id=str(payload["id"]),
                login=str(payload["login"]),
                avatar_url=payload.get("avatar_url"),
            )
        except Exception:
            raise GitHubUnavailableError("GitHub returned an invalid user response.") from None

    async def get_repository(
        self, owner: str, repo: str, access_token: Optional[str] = None
    ) -> Optional[GitHubRepository]:
        response = await self._request(
            "GET",
            f"{GITHUB_API_BASE}/repos/{owner}/{repo}",
            headers=self._api_headers(access_token),
        )
        self._raise_for_api_response(response, allow_not_found=True)
        if response.status_code == 404:
            return None
        try:
            payload = response.json()
            return GitHubRepository(
                id=str(payload["id"]),
                full_name=str(payload["full_name"]),
                html_url=str(payload["html_url"]),
                description=payload.get("description"),
                private=bool(payload.get("private")),
                default_branch=payload.get("default_branch"),
                language=payload.get("language"),
                topics=list(payload.get("topics") or []),
                archived=bool(payload.get("archived")),
                updated_at=payload.get("updated_at"),
            )
        except Exception:
            raise GitHubUnavailableError("GitHub returned an invalid repository response.") from None

    async def list_repositories(
        self, access_token: str, page: int = 1
    ) -> Tuple[List[Dict[str, Any]], bool]:
        response = await self._request(
            "GET",
            f"{GITHUB_API_BASE}/user/repos",
            headers=self._api_headers(access_token),
            params={
                "affiliation": "owner,collaborator,organization_member",
                "per_page": 50,
                "page": page,
                "sort": "updated",
            },
        )
        self._raise_for_api_response(response)
        try:
            raw_items = response.json()
        except ValueError:
            raise GitHubUnavailableError("GitHub returned an invalid repository list.") from None
        if not isinstance(raw_items, list):
            raise GitHubUnavailableError("GitHub returned an invalid repository list.")
        items = [
            {
                "id": str(item["id"]),
                "full_name": str(item["full_name"]),
                "html_url": str(item["html_url"]),
                "description": item.get("description"),
                "private": bool(item.get("private")),
                "default_branch": item.get("default_branch"),
                "language": item.get("language"),
                "archived": bool(item.get("archived")),
                "updated_at": item.get("updated_at"),
            }
            for item in raw_items
            if isinstance(item, dict) and item.get("id") and item.get("full_name") and item.get("html_url")
        ]
        return items, len(raw_items) >= 50

    async def revoke_grant(
        self, access_token: str, client_id: str, client_secret: str
    ) -> bool:
        credentials = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode("ascii")
        try:
            response = await self._request(
                "DELETE",
                f"{GITHUB_API_BASE}/applications/{client_id}/grant",
                headers={
                    "Authorization": f"Basic {credentials}",
                    "Accept": GITHUB_ACCEPT,
                    "X-GitHub-Api-Version": GITHUB_API_VERSION,
                },
                json={"access_token": access_token},
            )
        except GitHubUnavailableError:
            return False
        return 200 <= response.status_code < 300
```

- [ ] **Step 4: Run tests and confirm pass**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_github_oauth_client.py -v --no-header`
Expected: 6 passed.

- [ ] **Step 5: Commit**

```powershell
git add backend/services/integrations/github_oauth_client.py backend/tests/test_github_oauth_client.py
git commit -m "feat: add fixed-host GitHub OAuth client"
```

---

### Task 5: GitHub OAuth service and routes

**Files:**
- Create: `backend/services/integrations/github_oauth_service.py`, `backend/routes/integrations_github.py`
- Create: `backend/tests/test_github_oauth_service.py`, `backend/tests/test_github_oauth_routes.py`
- Modify: `backend/app.py`

**Interfaces:**
- Consumes: `settings.github_oauth_configured`, `GitHubConnection`, `GitHubOAuthState`, `GitHubOAuthClient`, `encrypt_secret`/`decrypt_secret`, `Project`, `CredentialSource`, `limiter`, `get_current_user`.
- Produces:
  - Exceptions `GitHubOAuthNotConfigured`, `GitHubOAuthValidationError`, `GitHubOAuthStateError`, `GitHubReconnectRequired`, `GitHubDisconnectConfirmationRequired(dependent_projects)`.
  - `validate_return_to(value: Optional[str]) -> str` and `_RETURN_PATH_RE`.
  - `GitHubOAuthService(client: Optional[GitHubOAuthClient] = None)` with:
    - `async get_status(user_id: str) -> Dict[str, Any]` (`configured`, `state`, `connection`, `dependent_projects`).
    - `async start_connect(user_id: str, return_to: str) -> str` (authorize URL).
    - `async handle_callback(code, state, error) -> tuple[str, str]` (`return_to`, result code).
    - `async resolve_read_token(owner_id: str) -> tuple[Optional[str], Optional[str]]` (`token`, issue in `None | "github_reconnect_required"`).
    - `async has_active_connection(user_id: str) -> bool`.
    - `async list_repositories(user_id: str, page: int = 1) -> Dict[str, Any]`.
    - `async disconnect(user_id: str, confirm: bool) -> Dict[str, Any]`.
  - `get_github_oauth_service()` factory used by routes/resolver/tests.
  - Route module `backend/routes/integrations_github.py` exporting `router` with prefix `/integrations/github`:
    - `GET /api/integrations/github/status` (authenticated, 60/min) -> service status JSON.
    - `POST /api/integrations/github/connect` (authenticated, 10/min) accepting `{"return_to"?}`, returning `{"authorize_url": str}`; 503 `GitHub connection is not configured.`, 422 validation error detail.
    - `GET /api/integrations/github/callback` (no bearer auth, 30/min) redirecting to `${frontend_url}${validated_return_to}` with `github=connected` or `github=error&code=<allowlisted>`; allowlist `connected|unavailable|state_invalid|access_denied|exchange_failed|insufficient_scope`, unknown codes become `exchange_failed`, unexpected exceptions log type name only and redirect to `/projects/new?github=error&code=exchange_failed`.
    - `GET /api/integrations/github/repositories?page=1` (authenticated, 30/min) -> `{items, page, has_more}`; 409 reconnect, 429 rate limit, 503 unconfigured/unavailable, 422 validation errors.
    - `POST /api/integrations/github/disconnect` (authenticated, 5/min) accepting `{"confirm": bool}` -> `{disconnected, remote_revoked}`; unconfirmed dependent projects return 409 JSON `{"detail": "Projects depend on this GitHub connection.", "code": "dependent_projects", "dependent_projects": [...]}`; other errors map like repositories.
    - Module helper `_service()` returning `get_github_oauth_service()` so tests can patch it; module helper `_callback_redirect(return_to, query)` appends `?` or `&` after validating the return path against `validate_return_to` with `/projects/new` fallback.
    - `backend/app.py` imports `router as integrations_github_router` and registers `app.include_router(integrations_github_router, prefix="/api")`.

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_github_oauth_service.py`:

```python
import hashlib
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qs, urlparse

import pytest

from models.github_oauth import GitHubConnectionStatus
from services.infrastructure.encryption_service import encryption_service
from services.integrations.github_oauth_client import (
    GitHubAuthError,
    GitHubRateLimitError,
    GitHubToken,
    GitHubUser,
)
from services.integrations.github_oauth_service import (
    GitHubDisconnectConfirmationRequired,
    GitHubOAuthService,
    validate_return_to,
)
from utils.secret_storage import decrypt_secret, encrypt_secret


@pytest.fixture(autouse=True)
def _oauth_settings(monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "github_oauth_client_id", "cid")
    monkeypatch.setattr(settings, "github_oauth_client_secret", "csecret")
    monkeypatch.setattr(
        settings,
        "github_oauth_redirect_uri",
        "https://onyx.example.com/api/integrations/github/callback",
    )
    monkeypatch.setattr(
        "services.integrations.github_oauth_service.settings", settings
    )


def _connection(**overrides):
    now = datetime.now(timezone.utc)
    values = {
        "user_id": "user-1",
        "github_user_id": "42",
        "login": "octocat",
        "avatar_url": "https://avatars.example/u/42",
        "status": GitHubConnectionStatus.ACTIVE,
        "encrypted_access_token": encrypt_secret("access-token"),
        "encrypted_refresh_token": encrypt_secret("refresh-token"),
        "access_token_expires_at": now + timedelta(hours=1),
        "refresh_token_expires_at": now + timedelta(days=30),
        "scopes": ["repo", "read:user", "offline_access"],
        "connected_at": now,
        "updated_at": now,
        "last_refreshed_at": None,
        "refresh_version": 0,
        "refresh_lease_owner": None,
        "refresh_lease_expires_at": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _save_mock():
    return AsyncMock()


def test_return_to_allowlist_rejects_open_redirect_forms():
    assert validate_return_to(None) == "/projects/new"
    assert validate_return_to("/projects/new") == "/projects/new"
    assert validate_return_to("/settings?tab=api") == "/settings?tab=api"
    assert validate_return_to("/project/abc123?tab=settings") == "/project/abc123?tab=settings"
    for value in [
        "https://evil.example/steal",
        "//evil.example/steal",
        "/\\evil.example",
        "/projects/new#frag",
        "/settings?tab=api&next=https://evil.example",
        "/project/../../admin?tab=settings",
    ]:
        with pytest.raises(Exception):
            validate_return_to(value)


@pytest.mark.asyncio
async def test_status_reports_connected_and_dependent_projects():
    connection = _connection()
    service = GitHubOAuthService()
    with (
        patch(
            "services.integrations.github_oauth_service.GitHubConnection.find_one",
            new=AsyncMock(return_value=connection),
        ),
        patch(
            "services.integrations.github_oauth_service.Project.find",
            return_value=SimpleNamespace(to_list=AsyncMock(return_value=[
                SimpleNamespace(id="p1", name="Web App")
            ])),
        ),
    ):
        status = await service.get_status("user-1")

    assert status["configured"] is True
    assert status["state"] == "connected"
    assert status["connection"]["login"] == "octocat"
    assert "encrypted_access_token" not in status["connection"]
    assert status["dependent_projects"] == [{"id": "p1", "name": "Web App"}]


@pytest.mark.asyncio
async def test_start_connect_stores_hashed_state_and_encrypted_verifier():
    state_model = MagicMock()
    state_model.return_value.insert = AsyncMock()
    service = GitHubOAuthService()
    with patch(
        "services.integrations.github_oauth_service.GitHubOAuthState",
        state_model,
    ):
        url = await service.start_connect("user-1", "/settings?tab=api")

    query = parse_qs(urlparse(url).query)
    raw_state = query["state"][0]
    stored_kwargs = state_model.call_args.kwargs
    assert stored_kwargs["state_hash"] == hashlib.sha256(raw_state.encode()).hexdigest()
    assert raw_state not in repr(stored_kwargs)
    assert decrypt_secret(stored_kwargs["encrypted_code_verifier"])
    assert stored_kwargs["return_to"] == "/settings?tab=api"
    state_model.return_value.insert.assert_awaited_once()
    assert query["code_challenge_method"] == ["S256"]
    assert "csecret" not in url


@pytest.mark.asyncio
async def test_resolve_read_token_marks_undecryptable_connection_for_reauthorization():
    connection = _connection(encrypted_access_token="enc:v1:broken", encrypted_refresh_token=None)
    service = GitHubOAuthService()
    with (
        patch(
            "services.integrations.github_oauth_service.GitHubConnection.find_one",
            new=AsyncMock(return_value=connection),
        ),
        patch(
            "services.integrations.github_oauth_service.GitHubConnection.find_one_and_update",
            new=AsyncMock(return_value=None),
        ),
        patch.object(
            service,
            "_mark_needs_reauthorization",
            new=AsyncMock(),
        ) as mark,
    ):
        token, issue = await service.resolve_read_token("user-1")

    assert token is None
    assert issue == "github_reconnect_required"
    mark.assert_awaited_once()


@pytest.mark.asyncio
async def test_list_repositories_refreshes_once_on_auth_failure():
    connection = _connection()
    client = MagicMock()
    client.list_repositories = AsyncMock(
        side_effect=[GitHubAuthError("expired"), (["repo"], True)]
    )
    client.refresh_access_token = AsyncMock(
        return_value=GitHubToken(
            access_token="new-access",
            refresh_token="new-refresh",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            refresh_token_expires_at=None,
            scopes=["repo"],
        )
    )
    service = GitHubOAuthService(client=client)
    with (
        patch(
            "services.integrations.github_oauth_service.GitHubConnection.find_one",
            new=AsyncMock(return_value=connection),
        ),
        patch(
            "services.integrations.github_oauth_service.GitHubConnection.find_one_and_update",
            new=AsyncMock(return_value=_connection(refresh_lease_owner="lease")),
        ),
        patch.object(service, "_complete_refresh", new=AsyncMock()) as complete,
    ):
        result = await service.list_repositories("user-1", page=2)

    assert result == {"items": ["repo"], "page": 2, "has_more": True}
    complete.assert_awaited_once()


@pytest.mark.asyncio
async def test_disconnect_requires_confirmation_with_dependent_projects():
    connection = _connection()
    service = GitHubOAuthService(client=MagicMock())
    with (
        patch(
            "services.integrations.github_oauth_service.GitHubConnection.find_one",
            new=AsyncMock(return_value=connection),
        ),
        patch.object(
            service,
            "_dependent_projects",
            new=AsyncMock(return_value=[{"id": "p1", "name": "Web App"}]),
        ),
    ):
        with pytest.raises(GitHubDisconnectConfirmationRequired) as excinfo:
            await service.disconnect("user-1", confirm=False)
    assert excinfo.value.dependent_projects == [{"id": "p1", "name": "Web App"}]


@pytest.mark.asyncio
async def test_disconnect_reports_remote_revocation_failure_but_deletes_locally():
    connection = _connection()
    client = MagicMock()
    client.revoke_grant = AsyncMock(return_value=False)
    service = GitHubOAuthService(client=client)
    service._dependent_projects = AsyncMock(return_value=[])
    connection.delete = AsyncMock()
    with patch(
        "services.integrations.github_oauth_service.GitHubConnection.find_one",
        new=AsyncMock(return_value=connection),
    ):
        result = await service.disconnect("user-1", confirm=True)

    assert result == {"disconnected": True, "remote_revoked": False}
    connection.delete.assert_awaited_once()
```

- [ ] **Step 2: Write the failing route tests**

Create `backend/tests/test_github_oauth_routes.py`:

```python
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app import app
from models.user import User, UserRole
from routes.dependencies import get_current_user
from services.integrations.github_oauth_client import (
    GitHubRateLimitError,
    GitHubUnavailableError,
)
from services.integrations.github_oauth_service import (
    GitHubDisconnectConfirmationRequired,
    GitHubOAuthNotConfigured,
    GitHubOAuthValidationError,
    GitHubReconnectRequired,
)
from utils.rate_limit import limiter


@pytest.fixture(autouse=True)
def _clear_overrides_and_limit():
    limiter.reset()
    yield
    app.dependency_overrides.clear()
    limiter.reset()


def _client(user_id="user-1", authenticated=True):
    app.dependency_overrides.clear()
    if authenticated:
        user = MagicMock(spec=User)
        user.id = user_id
        user.role = UserRole.DEVELOPER
        user.username = "tester"

        async def override():
            return user

        app.dependency_overrides[get_current_user] = override
    return TestClient(app)


def _patched_service():
    service = MagicMock()
    return service, patch("routes.integrations_github._service", return_value=service)


def test_status_requires_authentication():
    response = _client(authenticated=False).get("/api/integrations/github/status")

    assert response.status_code in (401, 403)


def test_unconfigured_status_and_connect_return_safe_responses():
    service, patcher = _patched_service()
    service.get_status = AsyncMock(
        return_value={
            "configured": False,
            "state": "disconnected",
            "connection": None,
            "dependent_projects": [],
        }
    )
    service.start_connect = AsyncMock(side_effect=GitHubOAuthNotConfigured("secret details"))
    with patcher:
        client = _client()
        status_response = client.get("/api/integrations/github/status")
        connect_response = client.post("/api/integrations/github/connect", json={})

    assert status_response.status_code == 200
    assert status_response.json()["configured"] is False
    assert connect_response.status_code == 503
    assert "secret details" not in connect_response.text


def test_connect_returns_authorize_url_and_rejects_invalid_return_to():
    service, patcher = _patched_service()
    service.start_connect = AsyncMock(
        side_effect=[
            "https://github.com/login/oauth/authorize?state=abc",
            GitHubOAuthValidationError("Invalid return path."),
        ]
    )
    with patcher:
        client = _client()
        ok = client.post("/api/integrations/github/connect", json={"return_to": "/settings?tab=api"})
        bad = client.post("/api/integrations/github/connect", json={"return_to": "https://evil.example"})

    assert ok.status_code == 200
    assert ok.json() == {"authorize_url": "https://github.com/login/oauth/authorize?state=abc"}
    service.start_connect.assert_any_await("user-1", "/settings?tab=api")
    assert bad.status_code == 422
    assert "Invalid return path." in bad.text


def test_callback_redirects_without_bearer_auth_and_appends_query():
    service, patcher = _patched_service()
    service.handle_callback = AsyncMock(return_value=("/settings?tab=api", "connected"))
    with patcher:
        response = _client(authenticated=False).get(
            "/api/integrations/github/callback",
            params={"code": "abc", "state": "raw"},
        )

    assert response.status_code == 302
    assert response.headers["location"] == "http://localhost:5173/settings?tab=api&github=connected"
    service.handle_callback.assert_awaited_once_with("abc", "raw", None)


def test_callback_sanitizes_error_codes_and_unexpected_failures():
    service, patcher = _patched_service()
    service.handle_callback = AsyncMock(
        side_effect=[
            ("/projects/new", "state_invalid"),
            ("/settings?tab=api", "access_denied"),
            ("/projects/new", "raw-token-value"),
            RuntimeError("database exploded with token=abc"),
        ]
    )
    with patcher:
        client = _client(authenticated=False)
        state_invalid = client.get("/api/integrations/github/callback", params={"state": "bad"})
        denied = client.get("/api/integrations/github/callback", params={"error": "access_denied"})
        unknown = client.get("/api/integrations/github/callback", params={"code": "x"})
        crashed = client.get("/api/integrations/github/callback", params={"code": "x"})

    assert state_invalid.headers["location"].endswith("/projects/new?github=error&code=state_invalid")
    assert denied.headers["location"].endswith("/settings?tab=api&github=error&code=access_denied")
    assert unknown.headers["location"].endswith("/projects/new?github=error&code=exchange_failed")
    assert "raw-token-value" not in unknown.headers["location"]
    assert crashed.headers["location"].endswith("/projects/new?github=error&code=exchange_failed")
    assert "exploded" not in crashed.headers["location"]


def test_callback_ignores_invalid_return_path_from_service():
    service, patcher = _patched_service()
    service.handle_callback = AsyncMock(return_value=("https://evil.example/steal", "connected"))
    with patcher:
        response = _client(authenticated=False).get(
            "/api/integrations/github/callback",
            params={"code": "abc", "state": "raw"},
        )

    assert response.headers["location"] == "http://localhost:5173/projects/new?github=connected"


def test_repositories_returns_items_for_requested_page():
    service, patcher = _patched_service()
    service.list_repositories = AsyncMock(
        return_value={"items": [{"id": 1, "full_name": "acme/app"}], "page": 2, "has_more": True}
    )
    with patcher:
        response = _client().get("/api/integrations/github/repositories", params={"page": 2})

    assert response.status_code == 200
    assert response.json() == {
        "items": [{"id": 1, "full_name": "acme/app"}],
        "page": 2,
        "has_more": True,
    }
    service.list_repositories.assert_awaited_once_with("user-1", 2)


@pytest.mark.parametrize(
    ("error", "status_code"),
    [
        (GitHubReconnectRequired("Reconnect GitHub to continue."), 409),
        (GitHubRateLimitError("limit"), 429),
        (GitHubUnavailableError("down"), 503),
        (GitHubOAuthNotConfigured("missing config"), 503),
        (GitHubOAuthValidationError("Invalid return path."), 422),
    ],
)
def test_repositories_maps_errors_to_safe_status_codes(error, status_code):
    service, patcher = _patched_service()
    service.list_repositories = AsyncMock(side_effect=error)
    with patcher:
        response = _client().get("/api/integrations/github/repositories")

    assert response.status_code == status_code
    assert "missing config" not in response.text


def test_disconnect_requires_confirmation_for_dependent_projects():
    service, patcher = _patched_service()
    service.disconnect = AsyncMock(
        side_effect=[
            GitHubDisconnectConfirmationRequired([{"id": "p1", "name": "Web App"}]),
            {"disconnected": True, "remote_revoked": False},
        ]
    )
    with patcher:
        client = _client()
        conflict = client.post("/api/integrations/github/disconnect", json={"confirm": False})
        confirmed = client.post("/api/integrations/github/disconnect", json={"confirm": True})

    assert conflict.status_code == 409
    assert conflict.json() == {
        "detail": "Projects depend on this GitHub connection.",
        "code": "dependent_projects",
        "dependent_projects": [{"id": "p1", "name": "Web App"}],
    }
    assert confirmed.status_code == 200
    assert confirmed.json() == {"disconnected": True, "remote_revoked": False}
    service.disconnect.assert_any_await("user-1", False)
    service.disconnect.assert_any_await("user-1", True)


def test_connect_and_disconnect_are_rate_limited():
    service, patcher = _patched_service()
    service.start_connect = AsyncMock(return_value="https://github.com/login/oauth/authorize?state=x")
    service.disconnect = AsyncMock(return_value={"disconnected": False, "remote_revoked": False})
    with patcher:
        client = _client()
        for _ in range(10):
            assert client.post("/api/integrations/github/connect", json={}).status_code == 200
        eleventh_connect = client.post("/api/integrations/github/connect", json={})
        disconnect_statuses = [
            client.post("/api/integrations/github/disconnect", json={"confirm": False}).status_code
            for _ in range(6)
        ]

    assert eleventh_connect.status_code == 429
    assert disconnect_statuses[:-1] == [200] * 5
    assert disconnect_statuses[-1] == 429
```

- [ ] **Step 3: Run tests and confirm failure**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_github_oauth_service.py tests/test_github_oauth_routes.py -v --no-header`
Expected: collection/import fails because `github_oauth_service` and `integrations_github` do not exist.

- [ ] **Step 4: Implement the service**

Create `backend/services/integrations/github_oauth_service.py`:

```python
"""GitHub OAuth connection lifecycle, PKCE state, refresh lease, and disconnect."""
import asyncio
import hashlib
import logging
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from config import settings
from models.github_oauth import (
    GitHubConnection,
    GitHubConnectionStatus,
    GitHubOAuthState,
)
from models.project import CredentialSource, Project
from services.integrations.github_oauth_client import (
    GITHUB_SCOPE_LIST,
    GitHubAuthError,
    GitHubOAuthClient,
    GitHubOAuthError,
    GitHubRateLimitError,
    GitHubToken,
    GitHubUnavailableError,
    build_authorize_url,
    create_pkce_pair,
)
from utils.secret_storage import (
    SecretStorageError,
    decrypt_secret,
    encrypt_secret,
)

logger = logging.getLogger(__name__)

_STATE_TTL = timedelta(minutes=10)
_REFRESH_WINDOW = timedelta(minutes=2)
_REFRESH_LEASE = timedelta(seconds=20)
_REFRESH_WAIT_ATTEMPTS = 10
_REFRESH_WAIT_SECONDS = 0.2
_RETURN_PATH_RE = re.compile(
    r"^/project/[A-Za-z0-9_-]{1,64}\?tab=settings$"
)
_ALLOWED_RETURN_PATHS = {"/projects/new", "/settings?tab=api"}
_REFRESH_LEASE_OWNER = "refresh_lease_owner"
_REFRESH_LEASE_EXPIRES = "refresh_lease_expires_at"


class GitHubOAuthNotConfigured(Exception):
    pass


class GitHubOAuthValidationError(Exception):
    pass


class GitHubOAuthStateError(Exception):
    pass


class GitHubReconnectRequired(Exception):
    pass


class GitHubDisconnectConfirmationRequired(Exception):
    def __init__(self, dependent_projects: List[Dict[str, str]]):
        super().__init__("Projects depend on this GitHub connection.")
        self.dependent_projects = dependent_projects


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def validate_return_to(value: Optional[str]) -> str:
    """Allow only fixed relative application return paths."""
    if value is None:
        return "/projects/new"
    if not isinstance(value, str) or len(value) > 256:
        raise GitHubOAuthValidationError("Invalid return path.")
    if "\\" in value or "#" in value or not value.startswith("/") or value.startswith("//"):
        raise GitHubOAuthValidationError("Invalid return path.")
    if value in _ALLOWED_RETURN_PATHS or _RETURN_PATH_RE.fullmatch(value):
        return value
    raise GitHubOAuthValidationError("Invalid return path.")


def _ensure_configured() -> None:
    if not settings.github_oauth_configured:
        raise GitHubOAuthNotConfigured("GitHub connection is not configured on this server.")


def _hash_state(raw_state: str) -> str:
    return hashlib.sha256(raw_state.encode("utf-8")).hexdigest()


class GitHubOAuthService:
    def __init__(self, client: Optional[GitHubOAuthClient] = None) -> None:
        self.client = client or GitHubOAuthClient()

    def _configured(self) -> bool:
        return settings.github_oauth_configured

    async def _dependent_projects(self, user_id: str) -> List[Dict[str, str]]:
        projects = await Project.find(
            {
                "owner_id": user_id,
                "repository.credential_source": CredentialSource.GITHUB_CONNECTION.value,
            }
        ).to_list()
        return [{"id": str(project.id), "name": project.name} for project in projects]

    def _describe_connection(self, connection: GitHubConnection) -> Dict[str, Any]:
        return {
            "login": connection.login,
            "avatar_url": connection.avatar_url,
            "connected_at": connection.connected_at.isoformat() if connection.connected_at else None,
            "scopes": list(connection.scopes or []),
        }

    async def get_status(self, user_id: str) -> Dict[str, Any]:
        configured = self._configured()
        if not configured:
            return {
                "configured": False,
                "state": "disconnected",
                "connection": None,
                "dependent_projects": [],
            }
        connection = await GitHubConnection.find_one({"user_id": user_id})
        dependent = await self._dependent_projects(user_id)
        if connection is None:
            return {
                "configured": True,
                "state": "disconnected",
                "connection": None,
                "dependent_projects": dependent,
            }
        try:
            access_token = decrypt_secret(connection.encrypted_access_token)
        except SecretStorageError:
            access_token = None
        usable = (
            connection.status == GitHubConnectionStatus.ACTIVE and bool(access_token)
        )
        state = "connected" if usable else "needs_reauthorization"
        return {
            "configured": True,
            "state": state,
            "connection": self._describe_connection(connection),
            "dependent_projects": dependent,
        }

    async def start_connect(self, user_id: str, return_to: Optional[str]) -> str:
        _ensure_configured()
        safe_return = validate_return_to(return_to)
        raw_state = secrets.token_urlsafe(32)
        verifier, challenge = create_pkce_pair()
        now = _utc_now()
        await GitHubOAuthState(
            state_hash=_hash_state(raw_state),
            user_id=user_id,
            return_to=safe_return,
            encrypted_code_verifier=encrypt_secret(verifier),
            created_at=now,
            expires_at=now + _STATE_TTL,
        ).insert()
        return build_authorize_url(
            settings.github_oauth_client_id.strip(),
            settings.github_oauth_redirect_uri.strip(),
            raw_state,
            challenge,
        )

    async def _consume_state(self, raw_state: Optional[str]) -> GitHubOAuthState:
        if not raw_state or not isinstance(raw_state, str) or len(raw_state) > 512:
            raise GitHubOAuthStateError("Invalid state.")
        now = _utc_now()
        record = await GitHubOAuthState.find_one_and_delete(
            {
                "state_hash": _hash_state(raw_state),
                "expires_at": {"$gt": now},
            }
        )
        if record is None:
            raise GitHubOAuthStateError("State expired or already used.")
        return record

    async def _store_connection(
        self,
        user_id: str,
        user: Any,
        token: GitHubToken,
    ) -> GitHubConnection:
        now = _utc_now()
        access_cipher = encrypt_secret(token.access_token)
        refresh_cipher = encrypt_secret(token.refresh_token) if token.refresh_token else None
        connection = await GitHubConnection.find_one({"user_id": user_id})
        if connection is None:
            connection = GitHubConnection(
                user_id=user_id,
                github_user_id=str(user.id),
                login=user.login,
                avatar_url=user.avatar_url,
                status=GitHubConnectionStatus.ACTIVE,
                encrypted_access_token=access_cipher,
                encrypted_refresh_token=refresh_cipher,
                access_token_expires_at=token.expires_at,
                refresh_token_expires_at=token.refresh_token_expires_at,
                scopes=list(token.scopes),
                connected_at=now,
                updated_at=now,
                last_refreshed_at=now,
                refresh_version=0,
                refresh_lease_owner=None,
                refresh_lease_expires_at=None,
            )
            await connection.insert()
            return connection
        connection.github_user_id = str(user.id)
        connection.login = user.login
        connection.avatar_url = user.avatar_url
        connection.status = GitHubConnectionStatus.ACTIVE
        connection.encrypted_access_token = access_cipher
        connection.encrypted_refresh_token = refresh_cipher
        connection.access_token_expires_at = token.expires_at
        connection.refresh_token_expires_at = token.refresh_token_expires_at
        connection.scopes = list(token.scopes)
        connection.connected_at = now
        connection.updated_at = now
        connection.last_refreshed_at = now
        connection.refresh_lease_owner = None
        connection.refresh_lease_expires_at = None
        await connection.save()
        return connection

    async def _mark_needs_reauthorization(self, connection: GitHubConnection) -> None:
        connection.status = GitHubConnectionStatus.NEEDS_REAUTHORIZATION
        connection.encrypted_access_token = ""
        connection.encrypted_refresh_token = None
        connection.access_token_expires_at = None
        connection.updated_at = _utc_now()
        connection.refresh_lease_owner = None
        connection.refresh_lease_expires_at = None
        await connection.save()

    async def handle_callback(
        self, code: Optional[str], state: Optional[str], error: Optional[str]
    ) -> Tuple[str, str]:
        if not self._configured():
            return "/projects/new", "unavailable"
        try:
            record = await self._consume_state(state)
        except GitHubOAuthStateError:
            return "/projects/new", "state_invalid"
        try:
            return_to = validate_return_to(record.return_to)
        except GitHubOAuthValidationError:
            return_to = "/projects/new"
        if error is not None:
            code_value = "access_denied" if error == "access_denied" else "exchange_failed"
            return return_to, code_value
        if not code:
            return return_to, "exchange_failed"
        try:
            verifier = decrypt_secret(record.encrypted_code_verifier)
        except SecretStorageError:
            return return_to, "exchange_failed"
        if not verifier:
            return return_to, "exchange_failed"
        try:
            token = await self.client.exchange_code(
                code=code,
                code_verifier=verifier,
                redirect_uri=settings.github_oauth_redirect_uri.strip(),
                client_id=settings.github_oauth_client_id.strip(),
                client_secret=settings.github_oauth_client_secret.strip(),
            )
        except GitHubUnavailableError:
            return return_to, "unavailable"
        except GitHubOAuthError:
            return return_to, "exchange_failed"
        if "repo" not in token.scopes:
            return return_to, "insufficient_scope"
        try:
            user = await self.client.get_user(token.access_token)
        except GitHubUnavailableError:
            return return_to, "unavailable"
        except GitHubOAuthError:
            return return_to, "exchange_failed"
        await self._store_connection(record.user_id, user, token)
        return return_to, "connected"

    async def _acquire_refresh_lease(self, user_id: str) -> Optional[str]:
        now = _utc_now()
        lease_owner = uuid.uuid4().hex
        updated = await GitHubConnection.find_one_and_update(
            {
                "user_id": user_id,
                "status": GitHubConnectionStatus.ACTIVE.value,
                "$or": [
                    {_REFRESH_LEASE_OWNER: None},
                    {_REFRESH_LEASE_EXPIRES: None},
                    {_REFRESH_LEASE_EXPIRES: {"$lte": now}},
                ],
            },
            {
                "$set": {
                    _REFRESH_LEASE_OWNER: lease_owner,
                    _REFRESH_LEASE_EXPIRES: now + _REFRESH_LEASE,
                },
                "$inc": {"refresh_version": 1},
            },
        )
        return lease_owner if updated is not None else None

    async def _complete_refresh(
        self, connection: GitHubConnection, lease_owner: str, token: Optional[GitHubToken]
    ) -> None:
        now = _utc_now()
        if token is None or not token.access_token:
            await self._mark_needs_reauthorization(connection)
            return
        connection.encrypted_access_token = encrypt_secret(token.access_token)
        if token.refresh_token:
            connection.encrypted_refresh_token = encrypt_secret(token.refresh_token)
        connection.access_token_expires_at = token.expires_at
        connection.refresh_token_expires_at = token.refresh_token_expires_at
        if token.scopes:
            connection.scopes = list(token.scopes)
        connection.status = GitHubConnectionStatus.ACTIVE
        connection.updated_at = now
        connection.last_refreshed_at = now
        connection.refresh_lease_owner = None
        connection.refresh_lease_expires_at = None
        await connection.save()

    async def _refresh_connection(
        self, connection: GitHubConnection, *, force: bool = False
    ) -> Tuple[Optional[str], Optional[str]]:
        user_id = connection.user_id
        if (
            connection.refresh_lease_owner
            and connection.refresh_lease_expires_at
            and connection.refresh_lease_expires_at > _utc_now()
            and not force
        ):
            for _ in range(_REFRESH_WAIT_ATTEMPTS):
                await asyncio.sleep(_REFRESH_WAIT_SECONDS)
                refreshed = await GitHubConnection.find_one({"user_id": user_id})
                if refreshed is None:
                    return None, "github_reconnect_required"
                if refreshed.status != GitHubConnectionStatus.ACTIVE:
                    return None, "github_reconnect_required"
                try:
                    token = decrypt_secret(refreshed.encrypted_access_token)
                except SecretStorageError:
                    token = None
                if token and (
                    refreshed.access_token_expires_at is None
                    or refreshed.access_token_expires_at > _utc_now() + _REFRESH_WINDOW
                ):
                    return token, None
            return None, "github_reconnect_required"
        lease_owner = await self._acquire_refresh_lease(user_id)
        if lease_owner is None:
            refreshed = await GitHubConnection.find_one({"user_id": user_id})
            if refreshed is None or refreshed.status != GitHubConnectionStatus.ACTIVE:
                return None, "github_reconnect_required"
            try:
                return decrypt_secret(refreshed.encrypted_access_token), None
            except SecretStorageError:
                await self._mark_needs_reauthorization(refreshed)
                return None, "github_reconnect_required"
        refreshed = await GitHubConnection.find_one({"user_id": user_id})
        if refreshed is None or refreshed.status != GitHubConnectionStatus.ACTIVE:
            return None, "github_reconnect_required"
        if not refreshed.encrypted_refresh_token:
            await self._mark_needs_reauthorization(refreshed)
            return None, "github_reconnect_required"
        try:
            refresh_token = decrypt_secret(refreshed.encrypted_refresh_token)
        except SecretStorageError:
            await self._mark_needs_reauthorization(refreshed)
            return None, "github_reconnect_required"
        if not refresh_token:
            await self._mark_needs_reauthorization(refreshed)
            return None, "github_reconnect_required"
        try:
            token = await self.client.refresh_access_token(
                refresh_token=refresh_token,
                client_id=settings.github_oauth_client_id.strip(),
                client_secret=settings.github_oauth_client_secret.strip(),
            )
        except Exception as exc:
            logger.warning("GitHub token refresh failed (%s)", type(exc).__name__)
            await self._complete_refresh(refreshed, lease_owner, None)
            return None, "github_reconnect_required"
        await self._complete_refresh(refreshed, lease_owner, token)
        return token.access_token, None

    async def resolve_read_token(
        self, owner_id: str
    ) -> Tuple[Optional[str], Optional[str]]:
        """Return a usable read token for the owner's connection, never raising."""
        if not self._configured():
            return None, None
        connection = await GitHubConnection.find_one({"user_id": owner_id})
        if connection is None:
            return None, None
        if connection.status == GitHubConnectionStatus.NEEDS_REAUTHORIZATION:
            return None, "github_reconnect_required"
        needs_refresh = (
            connection.encrypted_refresh_token is not None
            and connection.access_token_expires_at is not None
            and connection.access_token_expires_at
            <= _utc_now() + _REFRESH_WINDOW
        )
        if needs_refresh:
            return await self._refresh_connection(connection)
        try:
            token = decrypt_secret(connection.encrypted_access_token)
        except SecretStorageError:
            await self._mark_needs_reauthorization(connection)
            return None, "github_reconnect_required"
        if not token:
            await self._mark_needs_reauthorization(connection)
            return None, "github_reconnect_required"
        return token, None

    async def has_active_connection(self, user_id: str) -> bool:
        token, issue = await self.resolve_read_token(user_id)
        return bool(token) and issue is None

    async def list_repositories(self, user_id: str, page: int = 1) -> Dict[str, Any]:
        _ensure_configured()
        if not isinstance(page, int) or page < 1 or page > 100:
            raise GitHubOAuthValidationError("Invalid page.")
        token, issue = await self.resolve_read_token(user_id)
        if not token:
            if issue == "github_reconnect_required":
                raise GitHubReconnectRequired("Reconnect GitHub to continue.")
            raise GitHubReconnectRequired("Connect GitHub to list repositories.")
        try:
            items, has_more = await self.client.list_repositories(token, page=page)
        except GitHubAuthError:
            connection = await GitHubConnection.find_one({"user_id": user_id})
            if connection is None:
                raise GitHubReconnectRequired("Reconnect GitHub to continue.") from None
            token, issue = await self._refresh_connection(connection, force=True)
            if not token:
                raise GitHubReconnectRequired("Reconnect GitHub to continue.") from None
            try:
                items, has_more = await self.client.list_repositories(token, page=page)
            except GitHubAuthError:
                await self._mark_needs_reauthorization(
                    await GitHubConnection.find_one({"user_id": user_id})
                )
                raise GitHubReconnectRequired("Reconnect GitHub to continue.") from None
            except GitHubRateLimitError:
                raise
            except GitHubUnavailableError:
                raise
        return {"items": items, "page": page, "has_more": has_more}

    async def disconnect(self, user_id: str, confirm: bool) -> Dict[str, Any]:
        _ensure_configured()
        connection = await GitHubConnection.find_one({"user_id": user_id})
        if connection is None:
            return {"disconnected": False, "remote_revoked": False}
        dependent = await self._dependent_projects(user_id)
        if dependent and not confirm:
            raise GitHubDisconnectConfirmationRequired(dependent)
        remote_revoked = False
        try:
            token, issue = await self.resolve_read_token(user_id)
            if token:
                remote_revoked = await self.client.revoke_grant(
                    token,
                    settings.github_oauth_client_id.strip(),
                    settings.github_oauth_client_secret.strip(),
                )
            elif issue == "github_reconnect_required":
                fresh = await GitHubConnection.find_one({"user_id": user_id})
                if fresh is not None and fresh.encrypted_refresh_token:
                    token, _ = await self._refresh_connection(fresh, force=True)
                    if token:
                        remote_revoked = await self.client.revoke_grant(
                            token,
                            settings.github_oauth_client_id.strip(),
                            settings.github_oauth_client_secret.strip(),
                        )
        except Exception as exc:
            logger.warning("GitHub remote revocation failed (%s)", type(exc).__name__)
            remote_revoked = False
        fresh = await GitHubConnection.find_one({"user_id": user_id})
        if fresh is not None:
            await fresh.delete()
        return {"disconnected": True, "remote_revoked": remote_revoked}


def get_github_oauth_service() -> GitHubOAuthService:
    return GitHubOAuthService()
```

- [ ] **Step 5: Implement the routes and mount the router**

Create `backend/routes/integrations_github.py`:

```python
"""Read-only GitHub OAuth connection routes."""
import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from config import settings
from models.user import User
from routes.dependencies import get_current_user
from services.integrations.github_oauth_client import (
    GitHubOAuthError,
    GitHubRateLimitError,
    GitHubUnavailableError,
)
from services.integrations.github_oauth_service import (
    GitHubDisconnectConfirmationRequired,
    GitHubOAuthNotConfigured,
    GitHubOAuthService,
    GitHubOAuthValidationError,
    GitHubReconnectRequired,
    get_github_oauth_service,
    validate_return_to,
)
from utils.rate_limit import limiter

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/integrations/github", tags=["Integrations"])

_CALLBACK_RESULT_CODES = {
    "connected",
    "unavailable",
    "state_invalid",
    "access_denied",
    "exchange_failed",
    "insufficient_scope",
}


class ConnectPayload(BaseModel):
    return_to: Optional[str] = Field(None, max_length=256)


class DisconnectPayload(BaseModel):
    confirm: bool = False


def _service() -> GitHubOAuthService:
    return get_github_oauth_service()


def _callback_redirect(return_to: str, query: str) -> RedirectResponse:
    try:
        safe_return = validate_return_to(return_to)
    except GitHubOAuthValidationError:
        safe_return = "/projects/new"
    separator = "&" if "?" in safe_return else "?"
    target = f"{settings.frontend_url.rstrip('/')}{safe_return}{separator}{query}"
    return RedirectResponse(url=target, status_code=302)


def _service_http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, GitHubOAuthNotConfigured):
        return HTTPException(status_code=503, detail="GitHub connection is not configured.")
    if isinstance(exc, GitHubOAuthValidationError):
        return HTTPException(status_code=422, detail=str(exc))
    if isinstance(exc, GitHubReconnectRequired):
        return HTTPException(status_code=409, detail="Reconnect GitHub to continue.")
    if isinstance(exc, GitHubRateLimitError):
        return HTTPException(status_code=429, detail="GitHub rate limit reached. Try again later.")
    if isinstance(exc, GitHubUnavailableError):
        return HTTPException(status_code=503, detail="GitHub is temporarily unavailable.")
    if isinstance(exc, GitHubOAuthError):
        return HTTPException(status_code=502, detail="GitHub request failed.")
    return HTTPException(status_code=500, detail="Unexpected GitHub integration error.")


@router.get("/status")
@limiter.limit("60/minute")
async def github_connection_status(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    return await _service().get_status(current_user.id)


@router.post("/connect")
@limiter.limit("10/minute")
async def connect_github(
    request: Request,
    payload: ConnectPayload,
    current_user: User = Depends(get_current_user),
) -> Dict[str, str]:
    try:
        authorize_url = await _service().start_connect(current_user.id, payload.return_to)
    except Exception as exc:
        raise _service_http_error(exc) from None
    return {"authorize_url": authorize_url}


@router.get("/callback")
@limiter.limit("30/minute")
async def github_oauth_callback(
    request: Request,
    code: Optional[str] = Query(None, max_length=512),
    state: Optional[str] = Query(None, max_length=512),
    error: Optional[str] = Query(None, max_length=128),
) -> RedirectResponse:
    try:
        return_to, result_code = await _service().handle_callback(code, state, error)
    except Exception as exc:
        logger.warning("GitHub OAuth callback failed (%s)", type(exc).__name__)
        return _callback_redirect("/projects/new", "github=error&code=exchange_failed")
    safe_code = result_code if result_code in _CALLBACK_RESULT_CODES else "exchange_failed"
    if safe_code == "connected":
        return _callback_redirect(return_to, "github=connected")
    return _callback_redirect(return_to, f"github=error&code={safe_code}")


@router.get("/repositories")
@limiter.limit("30/minute")
async def list_github_repositories(
    request: Request,
    page: int = Query(1, ge=1),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        return await _service().list_repositories(current_user.id, page)
    except Exception as exc:
        raise _service_http_error(exc) from None


@router.post("/disconnect")
@limiter.limit("5/minute")
async def disconnect_github(
    request: Request,
    payload: DisconnectPayload,
    current_user: User = Depends(get_current_user),
):
    try:
        result = await _service().disconnect(current_user.id, payload.confirm)
    except GitHubDisconnectConfirmationRequired as exc:
        return JSONResponse(
            status_code=409,
            content={
                "detail": "Projects depend on this GitHub connection.",
                "code": "dependent_projects",
                "dependent_projects": exc.dependent_projects,
            },
        )
    except Exception as exc:
        raise _service_http_error(exc) from None
    return result
```

Modify `backend/app.py`:
- After `from routes.integrations import router as integrations_router` add `from routes.integrations_github import router as integrations_github_router`.
- After `app.include_router(integrations_router, prefix="/api")` add `app.include_router(integrations_github_router, prefix="/api")`.

- [ ] **Step 6: Run tests and confirm pass**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_github_oauth_service.py tests/test_github_oauth_routes.py -v --no-header`
Expected: 7 service tests and 14 route tests pass: 21 passed.

- [ ] **Step 7: Commit**

```powershell
git add backend/services/integrations/github_oauth_service.py backend/routes/integrations_github.py backend/app.py backend/tests/test_github_oauth_service.py backend/tests/test_github_oauth_routes.py
git commit -m "feat: add GitHub OAuth connection service and routes"
```

---

### Task 6: Shared repository credential resolver and branches route

**Files:**
- Create: `backend/services/infrastructure/repository_credentials.py`
- Modify: `backend/routes/projects/branches.py`
- Create: `backend/tests/test_repository_credentials.py`
- Modify: `backend/tests/test_repository_branches.py`

**Interfaces:**
- Consumes: `models.project.CredentialSource`, `Project`, `utils.secret_storage.decrypt_secret`, `SecretStorageError`, `services.integrations.github_oauth_service.get_github_oauth_service`.
- Produces:
  - `ResolvedCredential(token: Optional[str], source: str = "none", issue: Optional[str] = None)` frozen dataclass (`source` in `none|explicit_token|saved_token|github_connection`).
  - `RepositoryCredentialError(Exception)`.
  - Constants `INVALID_STORED_TOKEN_MESSAGE`, `WRITE_READ_ONLY_MESSAGE`, `RECONNECT_REQUIRED_MESSAGE`.
  - `canonical_github_repository(url: str) -> Optional[Tuple[str, str]]`, `is_canonical_github_url(url: str) -> bool`.
  - `effective_credential_source(project: Project) -> CredentialSource`.
  - `async resolve_project_read_credential(project: Project, explicit_token: Optional[str] = None) -> ResolvedCredential`.
  - `async resolve_project_write_credential(project: Project, explicit_token: Optional[str] = None) -> ResolvedCredential`.
  - `RepositoryBranchesResponse.branches_truncated: bool = False`; route resolves saved/connection credentials through the shared resolver and tolerates lookup dicts without `branches_truncated`.

- [ ] **Step 1: Write the failing resolver tests**

Create `backend/tests/test_repository_credentials.py`:

```python
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from models.project import CredentialSource, Project, RepositoryConfig
from services.infrastructure.encryption_service import EncryptionService
from services.infrastructure.repository_credentials import (
    INVALID_STORED_TOKEN_MESSAGE,
    WRITE_READ_ONLY_MESSAGE,
    RepositoryCredentialError,
    canonical_github_repository,
    effective_credential_source,
    is_canonical_github_url,
    resolve_project_read_credential,
    resolve_project_write_credential,
)
from utils import secret_storage
from utils.secret_storage import encrypt_secret


@pytest.fixture(autouse=True)
def _isolated_encryption(monkeypatch):
    service = EncryptionService(key="unit-test-secret-key-for-storage")
    monkeypatch.setattr(secret_storage, "encryption_service", service)


def _project(url="https://github.com/acme/app", owner_id="owner-1", **repo_kwargs):
    return Project(
        name="Demo",
        repository=RepositoryConfig(url=url, **repo_kwargs),
        owner_id=owner_id,
        created_by=owner_id,
    )


@pytest.mark.asyncio
async def test_explicit_token_wins_over_saved_token():
    project = _project(access_token="saved-token", credential_source=CredentialSource.TOKEN)
    resolved = await resolve_project_read_credential(project, explicit_token="typed-token")
    assert resolved.token == "typed-token"
    assert resolved.source == "explicit_token"
    assert resolved.issue is None


@pytest.mark.asyncio
async def test_legacy_plaintext_saved_token_resolves_as_saved_token():
    project = _project(access_token="legacy-plaintext")
    resolved = await resolve_project_read_credential(project)
    assert resolved.token == "legacy-plaintext"
    assert resolved.source == "saved_token"


@pytest.mark.asyncio
async def test_encrypted_saved_token_is_decrypted():
    project = _project(
        access_token=encrypt_secret("encrypted-token"),
        credential_source=CredentialSource.TOKEN,
    )
    resolved = await resolve_project_read_credential(project)
    assert resolved.token == "encrypted-token"
    assert resolved.source == "saved_token"


@pytest.mark.asyncio
async def test_undecryptable_saved_token_raises_safe_error():
    project = _project(
        access_token="enc:v1:broken-ciphertext",
        credential_source=CredentialSource.TOKEN,
    )
    with pytest.raises(RepositoryCredentialError) as excinfo:
        await resolve_project_read_credential(project)
    message = str(excinfo.value)
    assert message == INVALID_STORED_TOKEN_MESSAGE
    assert "Update the project token" in message
    assert "broken-ciphertext" not in message


@pytest.mark.asyncio
async def test_connection_bound_project_uses_owner_connection():
    project = _project(
        owner_id="owner-1",
        credential_source=CredentialSource.GITHUB_CONNECTION,
    )
    oauth_service = MagicMock()
    oauth_service.resolve_read_token = AsyncMock(return_value=("connection-token", None))
    with patch(
        "services.infrastructure.repository_credentials.get_github_oauth_service",
        return_value=oauth_service,
    ):
        resolved = await resolve_project_read_credential(project)

    assert resolved.token == "connection-token"
    assert resolved.source == "github_connection"
    assert resolved.issue is None
    oauth_service.resolve_read_token.assert_awaited_once_with("owner-1")


@pytest.mark.asyncio
async def test_connection_without_usable_token_maps_to_reconnect_issue():
    project = _project(
        credential_source=CredentialSource.GITHUB_CONNECTION,
    )
    oauth_service = MagicMock()
    oauth_service.resolve_read_token = AsyncMock(return_value=(None, None))
    with patch(
        "services.infrastructure.repository_credentials.get_github_oauth_service",
        return_value=oauth_service,
    ):
        resolved = await resolve_project_read_credential(project)

    assert resolved.token is None
    assert resolved.source == "github_connection"
    assert resolved.issue == "github_reconnect_required"


@pytest.mark.asyncio
async def test_connection_is_not_used_for_non_github_urls():
    project = _project(
        url="https://gitlab.com/acme/app",
        credential_source=CredentialSource.GITHUB_CONNECTION,
    )
    oauth_service = MagicMock()
    with patch(
        "services.infrastructure.repository_credentials.get_github_oauth_service",
        return_value=oauth_service,
    ):
        resolved = await resolve_project_read_credential(project)

    assert resolved.token is None
    assert resolved.source == "none"
    oauth_service.resolve_read_token.assert_not_called()


@pytest.mark.asyncio
async def test_write_credential_rejects_connection_binding():
    project = _project(credential_source=CredentialSource.GITHUB_CONNECTION)
    with pytest.raises(RepositoryCredentialError) as excinfo:
        await resolve_project_write_credential(project)
    assert str(excinfo.value) == WRITE_READ_ONLY_MESSAGE


@pytest.mark.asyncio
async def test_write_credential_accepts_saved_token():
    project = _project(
        access_token=encrypt_secret("project-token"),
        credential_source=CredentialSource.TOKEN,
    )
    resolved = await resolve_project_write_credential(project)
    assert resolved.token == "project-token"
    assert resolved.source == "saved_token"


def test_canonical_github_repository_accepts_only_strict_https_urls():
    assert canonical_github_repository("https://github.com/acme/app") == ("acme", "app")
    assert canonical_github_repository("https://github.com/acme/app.git") == ("acme", "app")
    assert canonical_github_repository("https://github.com/acme/app/") == ("acme", "app")
    assert is_canonical_github_url("https://github.com/acme/app") is True

    for url in [
        "http://github.com/acme/app",
        "https://user:pass@github.com/acme/app",
        "https://github.com.evil.example/acme/app",
        "https://github.com/acme/app?access_token=secret",
        "https://github.com/acme/app#readme",
        "https://github.com/acme/app/extra",
        "https://github.com/acme",
        "https://github.com/acme/%2e%2e",
        "https://gitlab.com/acme/app",
    ]:
        assert canonical_github_repository(url) is None
        assert is_canonical_github_url(url) is False


def test_effective_credential_source_handles_legacy_doubles():
    plain = SimpleNamespace(
        repository=SimpleNamespace(url="https://github.com/acme/app", access_token="token")
    )
    no_token = SimpleNamespace(
        repository=SimpleNamespace(url="https://github.com/acme/app", access_token=None)
    )
    assert effective_credential_source(plain) == CredentialSource.TOKEN
    assert effective_credential_source(no_token) == CredentialSource.NONE
```

- [ ] **Step 2: Run the resolver tests and confirm failure**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_repository_credentials.py -v --no-header`
Expected: import fails because `services.infrastructure.repository_credentials` does not exist.

- [ ] **Step 3: Implement the resolver**

Create `backend/services/infrastructure/repository_credentials.py`:

```python
"""Single repository credential resolver for all read and write paths."""
import re
from dataclasses import dataclass
from typing import Optional, Tuple
from urllib.parse import unquote, urlparse

from models.project import CredentialSource, Project
from services.integrations.github_oauth_service import get_github_oauth_service
from utils.secret_storage import SecretStorageError, decrypt_secret

INVALID_STORED_TOKEN_MESSAGE = (
    "Stored project token could not be decrypted. Update the project token and try again."
)
WRITE_READ_ONLY_MESSAGE = (
    "Connect GitHub is read-only. Add a project access token to enable this operation."
)
RECONNECT_REQUIRED_MESSAGE = (
    "Reconnect GitHub or add a project access token to continue."
)

_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")


class RepositoryCredentialError(Exception):
    """Safe credential failure; never includes secret material."""


@dataclass(frozen=True)
class ResolvedCredential:
    token: Optional[str]
    source: str = "none"
    issue: Optional[str] = None


def canonical_github_repository(url: str) -> Optional[Tuple[str, str]]:
    """Return (owner, repo) only for strict https://github.com/owner/repo URLs."""
    raw = (url or "").strip()
    if not raw:
        return None
    try:
        parsed = urlparse(raw)
        port = parsed.port
    except ValueError:
        return None
    if parsed.scheme.lower() != "https" or (parsed.hostname or "").lower() != "github.com":
        return None
    if parsed.username or parsed.password or port is not None:
        return None
    if parsed.query or parsed.fragment:
        return None
    path = parsed.path.rstrip("/")
    if not path.startswith("/"):
        return None
    parts = path[1:].split("/")
    if len(parts) != 2:
        return None
    owner = unquote(parts[0])
    repo = unquote(parts[1])
    if repo.endswith(".git"):
        repo = repo[:-4]
    if not owner or not repo or owner in (".", "..") or repo in (".", ".."):
        return None
    if not _SEGMENT_RE.fullmatch(owner) or not _SEGMENT_RE.fullmatch(repo):
        return None
    if owner.startswith("-") or repo.startswith("-"):
        return None
    return owner, repo


def is_canonical_github_url(url: str) -> bool:
    return canonical_github_repository(url) is not None


def effective_credential_source(project: Project) -> CredentialSource:
    repository = getattr(project, "repository", None)
    if repository is None:
        return CredentialSource.NONE
    getter = getattr(repository, "effective_credential_source", None)
    if callable(getter):
        return getter()
    raw_source = getattr(repository, "credential_source", CredentialSource.NONE)
    try:
        source = CredentialSource(raw_source)
    except ValueError:
        source = CredentialSource.NONE
    if source != CredentialSource.NONE:
        return source
    return (
        CredentialSource.TOKEN
        if getattr(repository, "access_token", None)
        else CredentialSource.NONE
    )


def _saved_token(project: Project) -> Optional[str]:
    stored = getattr(project.repository, "access_token", None)
    if not stored:
        return None
    try:
        return decrypt_secret(stored)
    except SecretStorageError:
        raise RepositoryCredentialError(INVALID_STORED_TOKEN_MESSAGE) from None


async def resolve_project_read_credential(
    project: Project, explicit_token: Optional[str] = None
) -> ResolvedCredential:
    if explicit_token:
        return ResolvedCredential(token=explicit_token, source="explicit_token")
    source = effective_credential_source(project)
    if source == CredentialSource.TOKEN:
        token = _saved_token(project)
        if token:
            return ResolvedCredential(token=token, source="saved_token")
        return ResolvedCredential(token=None, source="none")
    if source == CredentialSource.GITHUB_CONNECTION:
        url = getattr(project.repository, "url", "")
        if not is_canonical_github_url(url):
            return ResolvedCredential(token=None, source="none")
        owner_id = getattr(project, "owner_id", None)
        if not owner_id:
            return ResolvedCredential(
                token=None,
                source="github_connection",
                issue="github_reconnect_required",
            )
        token, issue = await get_github_oauth_service().resolve_read_token(str(owner_id))
        if token and not issue:
            return ResolvedCredential(token=token, source="github_connection")
        return ResolvedCredential(
            token=None,
            source="github_connection",
            issue=issue or "github_reconnect_required",
        )
    return ResolvedCredential(token=None, source="none")


async def resolve_project_write_credential(
    project: Project, explicit_token: Optional[str] = None
) -> ResolvedCredential:
    if explicit_token:
        return ResolvedCredential(token=explicit_token, source="explicit_token")
    source = effective_credential_source(project)
    if source == CredentialSource.GITHUB_CONNECTION:
        raise RepositoryCredentialError(WRITE_READ_ONLY_MESSAGE)
    if source == CredentialSource.TOKEN:
        token = _saved_token(project)
        if token:
            return ResolvedCredential(token=token, source="saved_token")
    return ResolvedCredential(token=None, source="none")
```

- [ ] **Step 4: Update the branches route to use the resolver**

In `backend/routes/projects/branches.py`:
- Add imports:
```python
from services.infrastructure.repository_credentials import (
    RECONNECT_REQUIRED_MESSAGE,
    RepositoryCredentialError,
    resolve_project_read_credential,
)
```
- Replace `_resolve_access_token` body after the project/url checks with:
```python
    resolved = await resolve_project_read_credential(project)
    if resolved.issue:
        raise RepositoryCredentialError(RECONNECT_REQUIRED_MESSAGE)
    return resolved.token
```
- Add `branches_truncated: bool = False` to `RepositoryBranchesResponse`.
- Replace the endpoint's lookup/try block with:
```python
    try:
        token = await _resolve_access_token(payload, current_user)
    except RepositoryCredentialError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from None
    try:
        result = await asyncio.to_thread(
            list_remote_branches, payload.repository_url, token
        )
    except RepoCloneError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=scrub_text(str(exc), limit=300),
        ) from None
    except Exception as exc:
        logger.error(
            "Repository branch lookup failed: %s",
            scrub_text(str(exc), limit=300),
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Repository branch lookup failed. Please try again later.",
        ) from None
    return RepositoryBranchesResponse(
        default_branch=result.get("default_branch"),
        branches=list(result.get("branches") or []),
        branches_truncated=bool(result.get("branches_truncated", False)),
    )
```

- [ ] **Step 5: Update and extend branch route tests**

In `backend/tests/test_repository_branches.py`:
- Add import:
```python
from services.infrastructure.repository_credentials import ResolvedCredential
```
- In `test_returns_default_branch_and_branch_list`, change the expected JSON assertion to:
```python
        assert response.json() == {**result, "branches_truncated": False}
```
- Append inside `TestRepositoryBranchesEndpoint`:
```python
    def test_uses_connection_token_from_shared_resolver(self):
        client, user = _client()
        url = "https://github.com/owner/private"
        project = SimpleNamespace(
            owner_id=str(user.id),
            team_members=[],
            repository=SimpleNamespace(url=url),
        )
        resolved = ResolvedCredential(token="connection-token", source="github_connection")
        with (
            patch(
                "routes.projects.branches.project_service.get_project_by_id",
                new=AsyncMock(return_value=project),
            ),
            patch(
                "routes.projects.branches.project_service.user_has_permission",
                new=AsyncMock(return_value=True),
            ),
            patch(
                "routes.projects.branches.resolve_project_read_credential",
                new=AsyncMock(return_value=resolved),
            ) as resolver,
            patch(
                "routes.projects.branches.list_remote_branches",
                return_value={"default_branch": "main", "branches": ["main"]},
            ) as lookup,
        ):
            response = client.post(
                "/api/projects/repository/branches",
                json={"repository_url": url, "project_id": "project-1"},
            )

        assert response.status_code == 200
        assert response.json() == {
            "default_branch": "main",
            "branches": ["main"],
            "branches_truncated": False,
        }
        lookup.assert_called_once_with(url, "connection-token")
        resolver.assert_awaited_once_with(project)

    def test_reports_reconnect_required_for_unusable_connection(self):
        client, user = _client()
        url = "https://github.com/owner/private"
        project = SimpleNamespace(
            owner_id=str(user.id),
            team_members=[],
            repository=SimpleNamespace(url=url),
        )
        resolved = ResolvedCredential(
            token=None,
            source="github_connection",
            issue="github_reconnect_required",
        )
        with (
            patch(
                "routes.projects.branches.project_service.get_project_by_id",
                new=AsyncMock(return_value=project),
            ),
            patch(
                "routes.projects.branches.project_service.user_has_permission",
                new=AsyncMock(return_value=True),
            ),
            patch(
                "routes.projects.branches.resolve_project_read_credential",
                new=AsyncMock(return_value=resolved),
            ),
            patch("routes.projects.branches.list_remote_branches") as lookup,
        ):
            response = client.post(
                "/api/projects/repository/branches",
                json={"repository_url": url, "project_id": "project-1"},
            )

        assert response.status_code == 400
        assert "Reconnect GitHub or add a project access token" in response.json()["detail"]
        lookup.assert_not_called()

    def test_undecryptable_saved_token_returns_actionable_400(self):
        client, user = _client()
        url = "https://github.com/owner/private"
        project = SimpleNamespace(
            owner_id=str(user.id),
            team_members=[],
            repository=SimpleNamespace(url=url, access_token="enc:v1:broken-ciphertext"),
        )
        with (
            patch(
                "routes.projects.branches.project_service.get_project_by_id",
                new=AsyncMock(return_value=project),
            ),
            patch(
                "routes.projects.branches.project_service.user_has_permission",
                new=AsyncMock(return_value=True),
            ),
            patch("routes.projects.branches.list_remote_branches") as lookup,
        ):
            response = client.post(
                "/api/projects/repository/branches",
                json={"repository_url": url, "project_id": "project-1"},
            )

        assert response.status_code == 400
        assert "Update the project token" in response.json()["detail"]
        assert "broken-ciphertext" not in response.text
        lookup.assert_not_called()
```

- [ ] **Step 6: Run tests and confirm pass**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_repository_credentials.py tests/test_repository_branches.py -v --no-header`
Expected: 11 resolver tests and 19 branch tests pass: 30 passed.

- [ ] **Step 7: Commit**

```powershell
git add backend/services/infrastructure/repository_credentials.py backend/routes/projects/branches.py backend/tests/test_repository_credentials.py backend/tests/test_repository_branches.py
git commit -m "feat: add shared repository credential resolver"
```

---

### Task 7: Project service credential and custom-category rules plus CRUD responses

**Files:**
- Modify: `backend/services/infrastructure/project_service.py`
- Modify: `backend/routes/projects/crud.py`
- Create: `backend/tests/test_project_service_credentials.py`

**Interfaces:**
- Consumes: Task 2 model fields/`clean_custom_category`, Task 6 `is_canonical_github_url`, `utils.secret_storage` (`encrypt_secret`, `is_encrypted_secret`, `SecretStorageError`), `services.integrations.github_oauth_service.get_github_oauth_service`, `settings.github_oauth_configured`.
- Produces:
  - `create_project` encrypts token inputs with `enc:v1:` and sets `credential_source="token"`; binds owner connection when `use_github_connection` is valid; clears `custom_category` for built-in categories and preserves cleaned value for `other`.
  - `update_project` enforces URL-change credential clearing, same-save replacement, owner-only binding/removal, legacy plaintext token normalization on save, hidden repository/scan field preservation, and custom-category clearing.
  - `crud.py` create/get/update serialize via `project.to_response_dict()` (redacted, no `access_token`).
  - `tests/test_project_service_credentials.py` covers 16 service rules and one CRUD response-redaction route test (17 total).

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_project_service_credentials.py`:

```python
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bson import ObjectId
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import app
from models.base import ProjectCategory
from models.project import (
    CredentialSource,
    Project,
    ProjectCreateRequest,
    ProjectUpdateRequest,
    RepositoryConfig,
    ScanConfiguration,
)
from models.user import User
from routes.dependencies import get_current_user
from routes.projects import crud
from services.infrastructure.encryption_service import EncryptionService
from services.infrastructure.project_service import ProjectService
from utils import secret_storage
from utils.secret_storage import decrypt_secret, encrypt_secret, is_encrypted_secret


@pytest.fixture(autouse=True)
def _isolated_encryption(monkeypatch):
    service = EncryptionService(key="unit-test-secret-key-for-storage")
    monkeypatch.setattr(secret_storage, "encryption_service", service)


@pytest.fixture(autouse=True)
def _oauth_unconfigured(monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "github_oauth_client_id", "")
    monkeypatch.setattr(settings, "github_oauth_client_secret", "")
    monkeypatch.setattr(settings, "github_oauth_redirect_uri", "")


@pytest.fixture(autouse=True)
def _saved(monkeypatch):
    save = AsyncMock()
    monkeypatch.setattr(Project, "save", save)
    return save


def _configure_oauth(monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "github_oauth_client_id", "cid")
    monkeypatch.setattr(settings, "github_oauth_client_secret", "csecret")
    monkeypatch.setattr(
        settings,
        "github_oauth_redirect_uri",
        "https://onyx.example.com/api/integrations/github/callback",
    )


def _create_request(**overrides):
    payload = {"name": "Demo", "repository": {"url": "https://github.com/acme/app"}}
    payload.update(overrides)
    return ProjectCreateRequest(**payload)


def _project(
    *,
    owner_id="owner-1",
    url="https://github.com/acme/app",
    access_token=None,
    source=CredentialSource.NONE,
    category=ProjectCategory.OTHER,
    custom_category=None,
    scan_paths=None,
    exclude_paths=None,
    scan_schedule=None,
):
    return Project(
        name="Demo",
        category=category,
        custom_category=custom_category,
        repository=RepositoryConfig(
            url=url,
            branch="main",
            access_token=access_token,
            credential_source=source,
            scan_paths=scan_paths or ["/"],
            exclude_paths=exclude_paths or [],
        ),
        scan_config=ScanConfiguration(scan_schedule=scan_schedule),
        owner_id=owner_id,
        created_by=owner_id,
    )


def _patch_lookup(service, project, monkeypatch, allowed=True):
    monkeypatch.setattr(service, "get_project_by_id", AsyncMock(return_value=project))
    monkeypatch.setattr(service, "user_has_permission", AsyncMock(return_value=allowed))


@pytest.mark.asyncio
async def test_create_encrypts_top_level_token():
    service = ProjectService()
    with patch(
        "services.infrastructure.project_service.Project.find_one",
        new=AsyncMock(return_value=None),
    ):
        project = await service.create_project(
            _create_request(access_token="ghp_new_secret"), "owner-1"
        )

    assert project.repository.credential_source == CredentialSource.TOKEN
    assert is_encrypted_secret(project.repository.access_token)
    assert decrypt_secret(project.repository.access_token) == "ghp_new_secret"
    assert "ghp_new_secret" not in repr(project)


@pytest.mark.asyncio
async def test_create_encrypts_legacy_repository_body_token():
    service = ProjectService()
    request = _create_request(
        repository={"url": "https://github.com/acme/app", "access_token": "ghp_body_secret"}
    )
    with patch(
        "services.infrastructure.project_service.Project.find_one",
        new=AsyncMock(return_value=None),
    ):
        project = await service.create_project(request, "owner-1")

    assert project.repository.credential_source == CredentialSource.TOKEN
    assert decrypt_secret(project.repository.access_token) == "ghp_body_secret"
    assert "ghp_body_secret" not in repr(project)


@pytest.mark.asyncio
async def test_create_category_rules_clean_or_clear_custom_category():
    service = ProjectService()
    with patch(
        "services.infrastructure.project_service.Project.find_one",
        new=AsyncMock(return_value=None),
    ):
        custom = await service.create_project(
            _create_request(category="other", custom_category="  Internal   Tools "),
            "owner-1",
        )
        builtin = await service.create_project(
            _create_request(category="web_application", custom_category="Should Clear"),
            "owner-1",
        )

    assert custom.category == ProjectCategory.OTHER
    assert custom.custom_category == "Internal Tools"
    assert builtin.custom_category is None


@pytest.mark.asyncio
async def test_create_binds_owner_connection_when_configured_and_active(monkeypatch):
    _configure_oauth(monkeypatch)
    oauth = MagicMock()
    oauth.has_active_connection = AsyncMock(return_value=True)
    service = ProjectService()
    with (
        patch(
            "services.infrastructure.project_service.Project.find_one",
            new=AsyncMock(return_value=None),
        ),
        patch(
            "services.infrastructure.project_service.get_github_oauth_service",
            return_value=oauth,
        ),
    ):
        project = await service.create_project(
            _create_request(use_github_connection=True), "owner-1"
        )

    assert project.repository.credential_source == CredentialSource.GITHUB_CONNECTION
    assert project.repository.access_token is None
    oauth.has_active_connection.assert_awaited_once_with("owner-1")


@pytest.mark.asyncio
async def test_create_rejects_inactive_connection_binding(monkeypatch):
    _configure_oauth(monkeypatch)
    oauth = MagicMock()
    oauth.has_active_connection = AsyncMock(return_value=False)
    service = ProjectService()
    with (
        patch(
            "services.infrastructure.project_service.Project.find_one",
            new=AsyncMock(return_value=None),
        ),
        patch(
            "services.infrastructure.project_service.get_github_oauth_service",
            return_value=oauth,
        ),
    ):
        with pytest.raises(HTTPException) as excinfo:
            await service.create_project(_create_request(use_github_connection=True), "owner-1")

    assert excinfo.value.status_code == 400
    assert "active GitHub connection" in excinfo.value.detail


@pytest.mark.asyncio
async def test_create_rejects_non_canonical_connection_url_before_oauth(monkeypatch):
    _configure_oauth(monkeypatch)
    oauth = MagicMock()
    service = ProjectService()
    with (
        patch(
            "services.infrastructure.project_service.Project.find_one",
            new=AsyncMock(return_value=None),
        ),
        patch(
            "services.infrastructure.project_service.get_github_oauth_service",
            return_value=oauth,
        ),
    ):
        with pytest.raises(HTTPException) as excinfo:
            await service.create_project(
                _create_request(
                    repository={"url": "https://gitlab.com/acme/app"},
                    use_github_connection=True,
                ),
                "owner-1",
            )

    assert excinfo.value.status_code == 400
    assert "https://github.com" in excinfo.value.detail
    oauth.has_active_connection.assert_not_called()


@pytest.mark.asyncio
async def test_update_url_change_clears_saved_token(monkeypatch):
    service = ProjectService()
    project = _project(
        access_token=encrypt_secret("old-token"), source=CredentialSource.TOKEN
    )
    _patch_lookup(service, project, monkeypatch)
    await service.update_project(
        "project-1",
        ProjectUpdateRequest(repository={"url": "https://github.com/acme/other"}),
        "owner-1",
    )

    assert project.repository.url == "https://github.com/acme/other"
    assert project.repository.access_token is None
    assert project.repository.credential_source == CredentialSource.NONE


@pytest.mark.asyncio
async def test_update_url_change_accepts_replacement_token_same_save(monkeypatch):
    service = ProjectService()
    project = _project(
        access_token=encrypt_secret("old-token"), source=CredentialSource.TOKEN
    )
    _patch_lookup(service, project, monkeypatch)
    await service.update_project(
        "project-1",
        ProjectUpdateRequest(
            repository={"url": "https://github.com/acme/other"},
            access_token="ghp_replacement",
        ),
        "owner-1",
    )

    assert project.repository.credential_source == CredentialSource.TOKEN
    assert is_encrypted_secret(project.repository.access_token)
    assert decrypt_secret(project.repository.access_token) == "ghp_replacement"


@pytest.mark.asyncio
async def test_update_clear_credential_removes_binding(monkeypatch):
    service = ProjectService()
    project = _project(source=CredentialSource.GITHUB_CONNECTION)
    _patch_lookup(service, project, monkeypatch)
    await service.update_project(
        "project-1",
        ProjectUpdateRequest(clear_credential=True),
        "owner-1",
    )

    assert project.repository.credential_source == CredentialSource.NONE
    assert project.repository.access_token is None


@pytest.mark.asyncio
async def test_update_non_owner_cannot_bind_connection(monkeypatch):
    _configure_oauth(monkeypatch)
    service = ProjectService()
    project = _project(owner_id="owner-1")
    _patch_lookup(service, project, monkeypatch)
    oauth = MagicMock()
    with patch(
        "services.infrastructure.project_service.get_github_oauth_service",
        return_value=oauth,
    ):
        with pytest.raises(HTTPException) as excinfo:
            await service.update_project(
                "project-1",
                ProjectUpdateRequest(use_github_connection=True),
                "editor-2",
            )

    assert excinfo.value.status_code == 403
    assert "Only the project owner" in excinfo.value.detail
    oauth.has_active_connection.assert_not_called()


@pytest.mark.asyncio
async def test_update_owner_binds_active_connection(monkeypatch):
    _configure_oauth(monkeypatch)
    service = ProjectService()
    project = _project(
        owner_id="owner-1",
        access_token=encrypt_secret("old-token"),
        source=CredentialSource.TOKEN,
    )
    _patch_lookup(service, project, monkeypatch)
    oauth = MagicMock()
    oauth.has_active_connection = AsyncMock(return_value=True)
    with patch(
        "services.infrastructure.project_service.get_github_oauth_service",
        return_value=oauth,
    ):
        await service.update_project(
            "project-1",
            ProjectUpdateRequest(use_github_connection=True),
            "owner-1",
        )

    assert project.repository.credential_source == CredentialSource.GITHUB_CONNECTION
    assert project.repository.access_token is None
    oauth.has_active_connection.assert_awaited_once_with("owner-1")


@pytest.mark.asyncio
async def test_update_non_owner_cannot_remove_connection_binding(monkeypatch):
    service = ProjectService()
    project = _project(owner_id="owner-1", source=CredentialSource.GITHUB_CONNECTION)
    _patch_lookup(service, project, monkeypatch)
    with pytest.raises(HTTPException) as excinfo:
        await service.update_project(
            "project-1",
            ProjectUpdateRequest(clear_credential=True),
            "editor-2",
        )

    assert excinfo.value.status_code == 403
    assert "Only the project owner can remove" in excinfo.value.detail


@pytest.mark.asyncio
async def test_update_rejects_connection_binding_when_oauth_unconfigured(monkeypatch):
    service = ProjectService()
    project = _project(owner_id="owner-1")
    _patch_lookup(service, project, monkeypatch)
    with pytest.raises(HTTPException) as excinfo:
        await service.update_project(
            "project-1",
            ProjectUpdateRequest(use_github_connection=True),
            "owner-1",
        )

    assert excinfo.value.status_code == 400
    assert "not configured" in excinfo.value.detail


@pytest.mark.asyncio
async def test_update_preserves_hidden_repository_and_scan_fields(monkeypatch):
    service = ProjectService()
    project = _project(
        scan_paths=["/src"],
        exclude_paths=["/tests"],
        scan_schedule="0 2 * * *",
    )
    project.scan_config.enabled_scanners = ["sast"]
    _patch_lookup(service, project, monkeypatch)
    await service.update_project(
        "project-1",
        ProjectUpdateRequest(
            repository={"url": "https://github.com/acme/app", "branch": "release"},
            scan_config={
                "enabled_scanners": ["sast"],
                "auto_scan_on_push": True,
                "scan_timeout_minutes": 30,
            },
        ),
        "owner-1",
    )

    assert project.repository.branch == "release"
    assert project.repository.scan_paths == ["/src"]
    assert project.repository.exclude_paths == ["/tests"]
    assert project.scan_config.scan_schedule == "0 2 * * *"
    assert project.scan_config.enabled_scanners == ["sast"]
    assert project.scan_config.auto_scan_on_push is True
    assert project.scan_config.scan_timeout_minutes == 30


@pytest.mark.asyncio
async def test_update_custom_category_rules(monkeypatch):
    service = ProjectService()
    project = _project(category=ProjectCategory.OTHER, custom_category="Old Tools")
    _patch_lookup(service, project, monkeypatch)
    await service.update_project(
        "project-1",
        ProjectUpdateRequest(category=ProjectCategory.WEB_APPLICATION),
        "owner-1",
    )
    assert project.custom_category is None

    await service.update_project(
        "project-1",
        ProjectUpdateRequest(category=ProjectCategory.OTHER, custom_category="  New   Tools "),
        "owner-1",
    )
    assert project.category == ProjectCategory.OTHER
    assert project.custom_category == "New Tools"


@pytest.mark.asyncio
async def test_update_reencrypts_legacy_plaintext_token_on_save(monkeypatch):
    service = ProjectService()
    project = _project(access_token="legacy-plaintext")
    _patch_lookup(service, project, monkeypatch)
    await service.update_project(
        "project-1",
        ProjectUpdateRequest(name="Renamed"),
        "owner-1",
    )

    assert project.name == "Renamed"
    assert project.repository.credential_source == CredentialSource.TOKEN
    assert is_encrypted_secret(project.repository.access_token)
    assert decrypt_secret(project.repository.access_token) == "legacy-plaintext"


def test_crud_routes_return_redacted_repository_credentials():
    project = Project(
        id=ObjectId(),
        name="Demo",
        category=ProjectCategory.OTHER,
        custom_category="Internal Tools",
        repository=RepositoryConfig(
            url="https://github.com/acme/app",
            access_token="plaintext-secret",
            credential_source=CredentialSource.TOKEN,
        ),
        owner_id="user-1",
        created_by="user-1",
    )
    user = MagicMock(spec=User)
    user.id = "user-1"
    user.username = "tester"

    async def override():
        return user

    app.dependency_overrides[get_current_user] = override
    try:
        with (
            patch.object(crud.project_service, "create_project", new=AsyncMock(return_value=project)),
            patch.object(crud.project_service, "get_project_by_id", new=AsyncMock(return_value=project)),
            patch.object(crud.project_service, "update_project", new=AsyncMock(return_value=project)),
        ):
            client = TestClient(app)
            created = client.post(
                "/api/projects/",
                json={"name": "Demo", "repository": {"url": "https://github.com/acme/app"}},
            )
            fetched = client.get(f"/api/projects/{project.id}")
            updated = client.put(f"/api/projects/{project.id}", json={"name": "Demo"})
    finally:
        app.dependency_overrides.clear()

    assert created.status_code == 201
    assert fetched.status_code == 200
    assert updated.status_code == 200
    for response in (created, fetched, updated):
        body = response.json()
        assert body["custom_category"] == "Internal Tools"
        assert body["repository"]["credential_source"] == "token"
        assert body["repository"]["has_saved_token"] is True
        assert "access_token" not in body["repository"]
        assert "plaintext-secret" not in response.text
```

- [ ] **Step 2: Run the tests and confirm failure**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_project_service_credentials.py -v --no-header`
Expected: tests fail because project service still stores raw repository tokens and CRUD still returns `model_dump()` containing `access_token`.

- [ ] **Step 3: Implement service credential and category rules**

In `backend/services/infrastructure/project_service.py`, add imports:

```python
from config import settings
from models.project import (
    CredentialSource,
    Project,
    ProjectCategory,
    ProjectCreateRequest,
    ProjectPriority,
    ProjectStatus,
    ProjectUpdateRequest,
    ScanConfiguration,
    TeamMemberRequest,
    clean_custom_category,
)
from services.infrastructure.repository_credentials import is_canonical_github_url
from services.integrations.github_oauth_service import get_github_oauth_service
from utils.secret_storage import SecretStorageError, encrypt_secret, is_encrypted_secret
```

Add module-level helpers before `class ProjectService`:

```python
def _encrypt_token_or_400(token: str) -> str:
    try:
        encrypted = encrypt_secret(token)
    except SecretStorageError:
        encrypted = None
    if not encrypted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Project token could not be stored securely. Try again.",
        )
    return encrypted


async def _ensure_connection_binding_allowed(url: str, owner_id: str) -> None:
    if not settings.github_oauth_configured:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="GitHub connection is not configured on this server.",
        )
    if not is_canonical_github_url(url):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "GitHub connection can only be used with "
                "https://github.com/owner/repo repositories."
            ),
        )
    oauth = get_github_oauth_service()
    if not await oauth.has_active_connection(owner_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The project owner does not have an active GitHub connection.",
        )
```

Replace `create_project` with:

```python
    async def create_project(self, project_data: ProjectCreateRequest, owner_id: str) -> Project:
        """Create a new project with encrypted credentials and validated category."""
        existing = await Project.find_one(
            And(Project.name == project_data.name, Project.owner_id == owner_id)
        )
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Project '{project_data.name}' already exists",
            )

        scan_config = project_data.scan_config or ScanConfiguration()
        repository = project_data.repository.model_copy(deep=True)
        repository.scan_paths = list(repository.scan_paths)
        repository.exclude_paths = list(repository.exclude_paths)
        repository.access_token = None
        repository.credential_source = CredentialSource.NONE

        token = project_data.access_token or project_data.repository.access_token or None
        if project_data.use_github_connection:
            await _ensure_connection_binding_allowed(repository.url, owner_id)
            repository.credential_source = CredentialSource.GITHUB_CONNECTION
        elif token:
            repository.access_token = _encrypt_token_or_400(token)
            repository.credential_source = CredentialSource.TOKEN

        custom_category = (
            clean_custom_category(project_data.custom_category)
            if project_data.category == ProjectCategory.OTHER
            else None
        )

        project = Project(
            name=project_data.name,
            description=project_data.description,
            category=project_data.category,
            custom_category=custom_category,
            priority=project_data.priority,
            repository=repository,
            scan_config=scan_config,
            owner_id=owner_id,
            tags=project_data.tags,
            created_by=owner_id,
        )

        await project.save()
        return project
```

Replace `update_project` with:

```python
    async def update_project(
        self,
        project_id: str,
        update_data: ProjectUpdateRequest,
        user_id: str,
    ) -> Project:
        """Update project with permission, credential, and hidden-field rules."""
        project = await self.get_project_by_id(project_id, user_id)
        if not project:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found",
            )
        if not await self.user_has_permission(project, user_id, "manage_settings"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to edit this project",
            )

        fields_set = update_data.model_fields_set
        incoming_repo = (
            update_data.repository
            if "repository" in fields_set and update_data.repository is not None
            else None
        )
        current_repo = project.repository

        updated_repo = current_repo.model_copy(deep=True)
        updated_repo.scan_paths = list(current_repo.scan_paths)
        updated_repo.exclude_paths = list(current_repo.exclude_paths)
        if incoming_repo is not None:
            if "url" in incoming_repo.model_fields_set:
                updated_repo.url = incoming_repo.url
            if "branch" in incoming_repo.model_fields_set:
                updated_repo.branch = incoming_repo.branch
            if "scan_paths" in incoming_repo.model_fields_set:
                updated_repo.scan_paths = list(incoming_repo.scan_paths)
            if "exclude_paths" in incoming_repo.model_fields_set:
                updated_repo.exclude_paths = list(incoming_repo.exclude_paths)

        old_url = (current_repo.url or "").strip()
        new_url = (updated_repo.url or "").strip()
        url_changed = old_url != new_url
        current_source = current_repo.effective_credential_source()

        explicit_token = update_data.access_token or None
        if (
            explicit_token is None
            and incoming_repo is not None
            and "access_token" in incoming_repo.model_fields_set
        ):
            explicit_token = incoming_repo.access_token or None

        if (
            update_data.clear_credential
            and current_source == CredentialSource.GITHUB_CONNECTION
            and project.owner_id != user_id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the project owner can remove a GitHub connection from this project.",
            )
        if update_data.use_github_connection:
            if project.owner_id != user_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only the project owner can bind a GitHub connection.",
                )
            await _ensure_connection_binding_allowed(new_url, project.owner_id)

        excluded = {
            "repository",
            "scan_config",
            "category",
            "custom_category",
            "access_token",
            "use_github_connection",
            "clear_credential",
        }
        for field in fields_set - excluded:
            setattr(project, field, getattr(update_data, field))

        previous_category = project.category
        if "category" in fields_set and update_data.category is not None:
            project.category = update_data.category
        if project.category != ProjectCategory.OTHER:
            project.custom_category = None
        elif "custom_category" in fields_set:
            project.custom_category = clean_custom_category(update_data.custom_category)
        elif previous_category != ProjectCategory.OTHER:
            project.custom_category = None

        if url_changed or update_data.clear_credential:
            updated_repo.access_token = None
            updated_repo.credential_source = CredentialSource.NONE
        if update_data.use_github_connection:
            updated_repo.access_token = None
            updated_repo.credential_source = CredentialSource.GITHUB_CONNECTION
        elif explicit_token:
            updated_repo.access_token = _encrypt_token_or_400(explicit_token)
            updated_repo.credential_source = CredentialSource.TOKEN
        elif not (url_changed or update_data.clear_credential):
            stored = updated_repo.access_token
            if stored:
                if not is_encrypted_secret(stored):
                    stored = _encrypt_token_or_400(stored)
                updated_repo.access_token = stored
                updated_repo.credential_source = CredentialSource.TOKEN

        project.repository = updated_repo

        if "scan_config" in fields_set and update_data.scan_config is not None:
            merged_scan = project.scan_config.model_copy(deep=True)
            for field in update_data.scan_config.model_fields_set:
                setattr(merged_scan, field, getattr(update_data.scan_config, field))
            project.scan_config = merged_scan

        project.updated_at = datetime.now(timezone.utc)
        project.updated_by = user_id
        await project.save()
        return project
```

- [ ] **Step 4: Update CRUD routes to use redacted serialization**

In `backend/routes/projects/crud.py`, replace every occurrence of:

```python
        project_dict = project.model_dump()
        project_dict["id"] = str(project.id)
        return ProjectResponse.model_validate(project_dict)
```

with:

```python
        return ProjectResponse.model_validate(project.to_response_dict())
```

(There are three occurrences: create, get, and update. For `get_project`, keep indentation matching that function.)

- [ ] **Step 5: Run tests and confirm pass**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_project_service_credentials.py tests/test_projects_routes.py tests/test_credential_url_boundaries.py -v --no-header`
Expected: all 17 new tests in `test_project_service_credentials.py` pass (16 service + 1 CRUD response), and all existing tests in `test_projects_routes.py` and `test_credential_url_boundaries.py` remain green. Report the exact combined passed count from pytest output; if any existing test failed, fix the regression before committing.

- [ ] **Step 6: Commit**

```powershell
git add backend/services/infrastructure/project_service.py backend/routes/projects/crud.py backend/tests/test_project_service_credentials.py
git commit -m "feat: enforce project credential and category rules"
```

---

### Task 8: Align project template scanner defaults

**Files:**
- Modify: `backend/routes/projects/templates.py`
- Create: `backend/tests/test_project_templates.py`

**Interfaces:**
- Consumes: existing `GET /api/projects/templates` response.
- Produces: every category in `categories[].default_scanners` equals `["sast", "secrets", "dependency"]`; category metadata and other template sections unchanged.

- [ ] **Step 1: Write the failing test**

Create `backend/tests/test_project_templates.py`:

```python
from fastapi.testclient import TestClient

from app import app

EXPECTED_SCANNERS = ["sast", "secrets", "dependency"]
EXPECTED_CATEGORIES = [
    "web_application",
    "mobile_application",
    "api_service",
    "infrastructure",
    "microservice",
    "library",
    "other",
]


def test_project_templates_use_all_repository_scanners_for_every_category():
    response = TestClient(app).get("/api/projects/templates")

    assert response.status_code == 200
    categories = response.json()["categories"]
    assert [category["value"] for category in categories] == EXPECTED_CATEGORIES
    for category in categories:
        assert category["default_scanners"] == EXPECTED_SCANNERS
```

- [ ] **Step 2: Run the test and confirm failure**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_project_templates.py -v --no-header`
Expected: fails because `mobile_application`, `infrastructure`, `library`, and `other` currently return `["sast", "secrets"]`.

- [ ] **Step 3: Update all category defaults**

In `backend/routes/projects/templates.py`, replace every occurrence of:

```python
"default_scanners": ["sast", "secrets"]
```

with:

```python
"default_scanners": ["sast", "secrets", "dependency"]
```

(All seven categories must use `["sast", "secrets", "dependency"]`; do not change labels, descriptions, priorities, roles, or scan types.)

- [ ] **Step 4: Run the test and confirm pass**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_project_templates.py -v --no-header`
Expected: 1 passed.

- [ ] **Step 5: Commit**

```powershell
git add backend/routes/projects/templates.py backend/tests/test_project_templates.py
git commit -m "fix: align project template scanner defaults"
```

---

### Task 9: Deterministic category suggestion service

**Files:**
- Create: `backend/services/infrastructure/category_suggestion.py`
- Create: `backend/tests/test_category_suggestion.py`

**Interfaces:**
- Consumes: no external services, no AI, no network.
- Produces:
  - `CategorySuggestion` frozen dataclass (`category`, `custom_category`, `label`, `reason`, `to_dict()`).
  - `suggest_category(*, name: str = "", description: Optional[str] = None, language: Optional[str] = None, topics: Optional[List[str]] = None) -> Optional[CategorySuggestion]`.
  - Ordered first-match rules: infrastructure → microservice → mobile → library/package → API service → web application → repository-name suffix cues → `None`.

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_category_suggestion.py`:

```python
from services.infrastructure.category_suggestion import suggest_category


def test_infrastructure_rule_matches_language_and_topic():
    suggestion = suggest_category(
        name="platform",
        description="Deployment modules",
        language="HCL",
        topics=["terraform"],
    )

    assert suggestion is not None
    assert suggestion.category == "infrastructure"
    assert suggestion.label == "Infrastructure"
    assert "language HCL" in suggestion.reason
    assert "topic terraform" in suggestion.reason


def test_microservice_rule_matches_topic_and_description():
    suggestion = suggest_category(
        name="ledger",
        description="Core microservices for billing",
        language="Go",
        topics=["Service-Mesh"],
    )

    assert suggestion.category == "microservice"
    assert "topic service-mesh" in suggestion.reason
    assert "repository description mentions microservices" in suggestion.reason


def test_mobile_rule_matches_language():
    suggestion = suggest_category(
        name="companion",
        description="Client app",
        language="Kotlin",
        topics=[],
    )

    assert suggestion.category == "mobile_application"
    assert suggestion.label == "Mobile Application"
    assert "language Kotlin" in suggestion.reason


def test_library_rule_matches_topic_and_description():
    suggestion = suggest_category(
        name="payments-kit",
        description="SDK for payments",
        language="TypeScript",
        topics=["npm"],
    )

    assert suggestion.category == "library"
    assert suggestion.label == "Library/Package"
    assert "topic npm" in suggestion.reason
    assert "repository description mentions sdk" in suggestion.reason


def test_api_service_rule_matches_framework_description():
    suggestion = suggest_category(
        name="orders",
        description="REST API service built with FastAPI",
        language="Python",
        topics=[],
    )

    assert suggestion.category == "api_service"
    assert suggestion.label == "API Service"
    assert "rest api" in suggestion.reason
    assert "fastapi" in suggestion.reason


def test_web_application_rule_matches_topic():
    suggestion = suggest_category(
        name="portal",
        description="Customer dashboard",
        language="JavaScript",
        topics=["React"],
    )

    assert suggestion.category == "web_application"
    assert suggestion.label == "Web Application"
    assert "topic react" in suggestion.reason


def test_repository_name_suffix_cue_is_last_resort():
    suggestion = suggest_category(
        name="billing-api",
        description="Payments",
        language="Go",
        topics=[],
    )

    assert suggestion.category == "api_service"
    assert suggestion.reason == "Suggested from repository name suffix -api"


def test_earlier_rule_wins_when_multiple_signals_match():
    suggestion = suggest_category(
        name="thing-webapp",
        description="REST API for dashboards",
        language="HCL",
        topics=["react"],
    )

    assert suggestion.category == "infrastructure"
    assert "language HCL" in suggestion.reason
    assert "topic react" not in suggestion.reason


def test_no_clear_signal_returns_none():
    suggestion = suggest_category(
        name="misc",
        description="Assorted utilities",
        language="C",
        topics=[],
    )

    assert suggestion is None


def test_suggestion_serializes_expected_shape():
    suggestion = suggest_category(
        name="portal",
        description="Customer dashboard",
        language="TypeScript",
        topics=["react"],
    )

    payload = suggestion.to_dict()
    assert set(payload) == {"category", "custom_category", "label", "reason"}
    assert payload["category"] == "web_application"
    assert payload["custom_category"] is None
    assert payload["label"] == "Web Application"
    assert payload["reason"].startswith("Suggested from ")
```

- [ ] **Step 2: Run the tests and confirm failure**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_category_suggestion.py -v --no-header`
Expected: import fails because `services.infrastructure.category_suggestion` does not exist.

- [ ] **Step 3: Implement deterministic suggestion rules**

Create `backend/services/infrastructure/category_suggestion.py`:

```python
"""Deterministic category suggestions from repository metadata signals."""
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

_LABELS = {
    "infrastructure": "Infrastructure",
    "microservice": "Microservice",
    "mobile_application": "Mobile Application",
    "library": "Library/Package",
    "api_service": "API Service",
    "web_application": "Web Application",
}

# Ordered first-match rules: (category, languages, topics, description phrases)
_RULES: Sequence[Tuple[str, frozenset, frozenset, Sequence[str]]] = (
    (
        "infrastructure",
        frozenset({"hcl", "terraform"}),
        frozenset({
            "terraform",
            "kubernetes",
            "k8s",
            "helm",
            "pulumi",
            "ansible",
            "cloudformation",
            "infrastructure-as-code",
            "infrastructure as code",
            "iac",
            "hcl",
        }),
        (
            "terraform",
            "kubernetes",
            "k8s",
            "helm",
            "pulumi",
            "ansible",
            "cloudformation",
            "infrastructure as code",
            "infrastructure-as-code",
            "iac",
            "hcl",
        ),
    ),
    (
        "microservice",
        frozenset(),
        frozenset({
            "microservice",
            "microservices",
            "service-mesh",
            "service mesh",
            "istio",
        }),
        ("microservice", "microservices", "service mesh", "service-mesh", "istio"),
    ),
    (
        "mobile_application",
        frozenset({"swift", "kotlin", "dart", "objective-c", "objective c"}),
        frozenset({
            "android",
            "ios",
            "flutter",
            "react-native",
            "react native",
            "mobile",
        }),
        (
            "android",
            "ios",
            "flutter",
            "react native",
            "react-native",
            "mobile app",
            "mobile application",
            "mobile",
        ),
    ),
    (
        "library",
        frozenset(),
        frozenset({"sdk", "library", "package", "npm", "pypi", "crate", "nuget"}),
        (
            "library",
            "package",
            "sdk",
            "npm package",
            "pypi package",
            "nuget package",
            "crate",
        ),
    ),
    (
        "api_service",
        frozenset(),
        frozenset({
            "api",
            "rest",
            "graphql",
            "backend",
            "backend-service",
            "backend service",
            "fastapi",
            "django",
            "flask",
            "express",
            "spring-boot",
            "spring boot",
        }),
        (
            "rest api",
            "api service",
            "api",
            "rest",
            "graphql",
            "backend service",
            "fastapi",
            "django",
            "flask",
            "express",
            "spring boot",
        ),
    ),
    (
        "web_application",
        frozenset({"html", "css"}),
        frozenset({
            "react",
            "vue",
            "angular",
            "svelte",
            "next.js",
            "nextjs",
            "frontend",
            "front-end",
            "full-stack",
            "fullstack",
            "website",
            "web-app",
            "webapp",
            "web app",
        }),
        (
            "react",
            "vue",
            "angular",
            "svelte",
            "next.js",
            "nextjs",
            "frontend",
            "front-end",
            "full-stack",
            "fullstack",
            "website",
            "web application",
            "web app",
        ),
    ),
)

_NAME_CUES: Sequence[Tuple[str, str]] = (
    ("-api", "api_service"),
    ("-webapp", "web_application"),
    ("-mobile", "mobile_application"),
    ("-infra", "infrastructure"),
    ("-sdk", "library"),
    ("-lib", "library"),
    ("-service", "microservice"),
)


@dataclass(frozen=True)
class CategorySuggestion:
    category: str
    custom_category: Optional[str]
    label: str
    reason: str

    def to_dict(self) -> Dict[str, Optional[str]]:
        return {
            "category": self.category,
            "custom_category": self.custom_category,
            "label": self.label,
            "reason": self.reason,
        }


def _has_phrase(text: str, phrase: str) -> bool:
    pattern = r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])"
    return re.search(pattern, text) is not None


def _format_reason(signals: List[str]) -> str:
    if len(signals) == 1:
        return f"Suggested from {signals[0]}"
    if len(signals) == 2:
        return f"Suggested from {signals[0]} and {signals[1]}"
    return "Suggested from " + ", ".join(signals[:-1]) + f", and {signals[-1]}"


def _unique(items: List[str]) -> List[str]:
    seen = set()
    result = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def suggest_category(
    *,
    name: str = "",
    description: Optional[str] = None,
    language: Optional[str] = None,
    topics: Optional[List[str]] = None,
) -> Optional[CategorySuggestion]:
    language_display = (language or "").strip()
    language_key = language_display.lower()
    topic_list = _unique(
        [str(topic).strip().lower() for topic in (topics or []) if str(topic).strip()]
    )
    description_lower = (description or "").lower()

    for category, languages, rule_topics, phrases in _RULES:
        signals: List[str] = []
        if language_key and language_key in languages:
            signals.append(f"language {language_display}")
        for topic in topic_list:
            if topic in rule_topics:
                signals.append(f"topic {topic}")
        for phrase in phrases:
            if _has_phrase(description_lower, phrase):
                signals.append(f"repository description mentions {phrase}")
        if signals:
            signals = _unique(signals)
            return CategorySuggestion(
                category=category,
                custom_category=None,
                label=_LABELS[category],
                reason=_format_reason(signals),
            )

    normalized_name = (name or "").strip().lower()
    if normalized_name.endswith(".git"):
        normalized_name = normalized_name[:-4]
    for suffix, category in _NAME_CUES:
        if normalized_name.endswith(suffix):
            return CategorySuggestion(
                category=category,
                custom_category=None,
                label=_LABELS[category],
                reason=_format_reason([f"repository name suffix {suffix}"]),
            )
    return None
```

- [ ] **Step 4: Run the tests and confirm pass**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_category_suggestion.py -v --no-header`
Expected: 10 passed.

- [ ] **Step 5: Commit**

```powershell
git add backend/services/infrastructure/category_suggestion.py backend/tests/test_category_suggestion.py
git commit -m "feat: add deterministic repository category suggestions"
```

---

### Task 10: Raise branch cap, support empty repositories, and report truncation

**Files:**
- Modify: `backend/utils/repo_branches.py`
- Modify: `backend/tests/test_repository_branches.py`

**Interfaces:**
- Consumes: existing `GitRepoCloner._clone_environment`, `validate_repo_url`, `subprocess.run`.
- Produces:
  - `_MAX_BRANCHES = 2000`.
  - `parse_ls_remote_branches(output) -> Tuple[Optional[str], List[str], bool]` (default branch, branches, truncated).
  - `list_remote_branches(repo_url, token=None)` returns `{default_branch, branches, branches_truncated}`; empty repository returns `default_branch: None`, `branches: []`, `branches_truncated: False` instead of raising `"Repository has no branches"`.
  - Existing tests unpack the new 3-tuple and expect `branches_truncated`; new truncation/empty/endpoint tests added.

- [ ] **Step 1: Update existing tests and add failing tests**

In `backend/tests/test_repository_branches.py`:

1. In `TestParseLsRemoteBranches`, change each unpack and add a false truncation assertion:
```python
        default_branch, branches, truncated = parse_ls_remote_branches(LS_REMOTE_OUTPUT)
        ...
        assert truncated is False
```
(Apply to `test_detects_default_branch_and_puts_it_first`, `test_deduplicates_branch_refs_and_ignores_non_branch_refs`, and `test_returns_none_when_symref_is_missing`.)

2. Append to `TestParseLsRemoteBranches`:
```python
    def test_marks_truncated_when_branch_count_exceeds_cap(self):
        lines = ["ref: refs/heads/main\tHEAD", "sha\trefs/heads/main"]
        lines += [f"{i:040x}\trefs/heads/b{i:04d}" for i in range(2000)]
        default_branch, branches, truncated = parse_ls_remote_branches("\n".join(lines))

        assert default_branch == "main"
        assert len(branches) == 2000
        assert branches[0] == "main"
        assert branches[-1] == "b1998"
        assert truncated is True

    def test_not_truncated_at_exact_cap(self):
        lines = ["ref: refs/heads/main\tHEAD", "sha\trefs/heads/main"]
        lines += [f"{i:040x}\trefs/heads/b{i:04d}" for i in range(1999)]
        default_branch, branches, truncated = parse_ls_remote_branches("\n".join(lines))

        assert default_branch == "main"
        assert len(branches) == 2000
        assert truncated is False
```

3. In `TestListRemoteBranches.test_runs_validated_ls_remote_with_symref_and_heads`, update expected result:
```python
        assert result == {
            "default_branch": "master",
            "branches": ["master", "develop", "feature/x", "main"],
            "branches_truncated": False,
        }
```

4. Append to `TestListRemoteBranches`:
```python
    def test_empty_repository_returns_empty_branch_list(self):
        completed = subprocess.CompletedProcess(
            args=[], returncode=0, stdout="", stderr=""
        )
        with patch("utils.repo_branches.subprocess.run", return_value=completed):
            result = list_remote_branches("https://github.com/owner/empty")
        assert result == {
            "default_branch": None,
            "branches": [],
            "branches_truncated": False,
        }

    def test_reports_truncation_from_git_output(self):
        lines = ["ref: refs/heads/main\tHEAD", "sha\trefs/heads/main"]
        lines += [f"{i:040x}\trefs/heads/b{i:04d}" for i in range(2000)]
        completed = subprocess.CompletedProcess(
            args=[], returncode=0, stdout="\n".join(lines), stderr=""
        )
        with patch("utils.repo_branches.subprocess.run", return_value=completed):
            result = list_remote_branches("https://github.com/owner/large")
        assert result["branches_truncated"] is True
        assert result["branches"][0] == "main"
        assert len(result["branches"]) == 2000
```

5. Append inside `TestRepositoryBranchesEndpoint`:
```python
    def test_returns_branches_truncated_flag(self):
        client, _user = _client()
        result = {
            "default_branch": "main",
            "branches": ["main"],
            "branches_truncated": True,
        }
        with patch(
            "routes.projects.branches.list_remote_branches", return_value=result
        ):
            response = client.post(
                "/api/projects/repository/branches",
                json={"repository_url": "https://github.com/owner/large"},
            )
        assert response.status_code == 200
        assert response.json() == result

    def test_empty_repository_returns_ok_with_no_branches(self):
        client, _user = _client()
        with patch(
            "routes.projects.branches.list_remote_branches",
            return_value={"default_branch": None, "branches": []},
        ):
            response = client.post(
                "/api/projects/repository/branches",
                json={"repository_url": "https://github.com/owner/empty"},
            )
        assert response.status_code == 200
        assert response.json() == {
            "default_branch": None,
            "branches": [],
            "branches_truncated": False,
        }
```

- [ ] **Step 2: Run the tests and confirm failure**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_repository_branches.py -v --no-header`
Expected: failures because `parse_ls_remote_branches` returns a 2-tuple, the cap is 500, empty repositories raise, and `branches_truncated` is absent.

- [ ] **Step 3: Implement cap, truncation, and empty-repository handling**

In `backend/utils/repo_branches.py`:
- Change `_MAX_BRANCHES = 500` to `_MAX_BRANCHES = 2000`.
- Change `parse_ls_remote_branches` return annotation to `Tuple[Optional[str], List[str], bool]` and replace its final lines with:
```python
    truncated = len(ordered) > _MAX_BRANCHES
    return default_branch, ordered[:_MAX_BRANCHES], truncated
```
- In `list_remote_branches`, replace the parse/empty/return block with:
```python
    default_branch, branches, branches_truncated = parse_ls_remote_branches(
        completed.stdout or ""
    )

    return {
        "default_branch": default_branch or (branches[0] if branches else None),
        "branches": branches,
        "branches_truncated": branches_truncated,
    }
```
- Update the docstring to say it returns `{default_branch, branches, branches_truncated}` and never raises for an empty repository with no branches.

- [ ] **Step 4: Run the tests and confirm pass**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_repository_branches.py -v --no-header`
Expected: 25 passed (5 parser tests, 7 list tests, 13 endpoint test items including parametrized embedded-credential cases).

- [ ] **Step 5: Commit**

```powershell
git add backend/utils/repo_branches.py backend/tests/test_repository_branches.py
git commit -m "feat: support 2000 branches, truncation, and empty repositories"
```

---

### Task 11: Repository inspection service and endpoint

**Files:**
- Modify: `backend/utils/repo_branches.py`
- Create: `backend/services/infrastructure/repository_inspection.py`
- Create: `backend/routes/projects/inspection.py`
- Modify: `backend/routes/projects/__init__.py`
- Create: `backend/tests/test_repository_inspection.py`

**Interfaces:**
- Consumes: Task 1 `utils.secret_storage` (indirectly through resolver), Task 2 `Project`/`CredentialSource`, Task 3 `Settings.github_oauth_configured` (indirectly through OAuth service), Task 4 `GitHubOAuthClient.get_repository`, exceptions, `GitHubRepository`, Task 5 `get_github_oauth_service().resolve_read_token`, Task 6 `resolve_project_read_credential`, `canonical_github_repository`, `ResolvedCredential`, `RepositoryCredentialError`, Task 7 `ProjectService`/`user_has_permission(..., "manage_settings")`, Task 9 `suggest_category`, Task 10 `list_remote_branches` returning `{default_branch, branches, branches_truncated}`, existing `validate_repo_url`, `has_embedded_credentials`, `scrub_text`, `limiter`.
- Produces:
  - `RepoAuthenticationRequiredError(RepoCloneError)` in `utils.repo_branches`; raised with the existing safe `_LOOKUP_ERROR` message when git reports authentication/not-found/access-denied failures.
  - `async inspect_repository(repository_url: str, *, access_token: Optional[str] = None, project: Optional[Project] = None, user_id: Optional[str] = None, client: Optional[GitHubOAuthClient] = None) -> Dict[str, Any]` in `services.infrastructure.repository_inspection`.
  - Response payload shapes: `ready`, `credential_required`, `unreachable` exactly as specified in spec 3.1.
  - `POST /api/projects/repository/inspect` in `routes/projects/inspection.py`, authenticated, `20/minute`, request `{repository_url, access_token?, project_id?}`, embedded-credential URLs rejected 422 before the service, invalid/SSRF URLs and corrupt stored tokens mapped to safe 400 responses, unexpected failures mapped to a safe 500.
  - `RepositoryInspectionRequest`, typed response models, and the router included in `routes.projects.__init__`.

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_repository_inspection.py`:

```python
import subprocess
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app import app
from models.project import CredentialSource, Project, RepositoryConfig
from models.user import User
from routes.dependencies import get_current_user
from services.infrastructure.encryption_service import EncryptionService
from services.infrastructure.repository_credentials import (
    INVALID_STORED_TOKEN_MESSAGE,
    ResolvedCredential,
    RepositoryCredentialError,
)
from services.infrastructure.repository_inspection import inspect_repository
from services.integrations.github_oauth_client import (
    GitHubAuthError,
    GitHubOAuthError,
    GitHubRateLimitError,
    GitHubRepository,
    GitHubUnavailableError,
)
from utils import secret_storage
from utils.rate_limit import limiter
from utils.repo_branches import RepoAuthenticationRequiredError, list_remote_branches
from utils.repo_clone import RepoCloneError
from utils.secret_storage import encrypt_secret

GITHUB_URL = "https://github.com/acme/demo-app"
GITLAB_URL = "https://gitlab.com/acme/platform"

EXPECTED_WEB_SUGGESTION = {
    "category": "web_application",
    "custom_category": None,
    "label": "Web Application",
    "reason": "Suggested from topic react and topic frontend",
}

READY_RESPONSE = {
    "status": "ready",
    "provider": "github",
    "visibility": "public",
    "credential_used": "none",
    "default_branch": "main",
    "branches": ["main"],
    "branches_truncated": False,
    "repository": {
        "name": "demo-app",
        "full_name": "acme/demo-app",
        "description": "Customer portal",
        "language": "TypeScript",
        "topics": ["react", "frontend"],
        "is_private": False,
    },
    "category_suggestion": EXPECTED_WEB_SUGGESTION,
}


@pytest.fixture(autouse=True)
def _isolated_encryption(monkeypatch):
    service = EncryptionService(key="unit-test-secret-key-for-storage")
    monkeypatch.setattr(secret_storage, "encryption_service", service)


@pytest.fixture(autouse=True)
def _clear_overrides_and_limit():
    limiter.reset()
    yield
    app.dependency_overrides.clear()
    limiter.reset()


def _github_metadata(**overrides):
    values = {
        "id": "1",
        "full_name": "acme/demo-app",
        "html_url": GITHUB_URL,
        "description": "Customer portal",
        "private": False,
        "default_branch": "main",
        "language": "TypeScript",
        "topics": ["react", "frontend"],
        "archived": False,
        "updated_at": "2026-12-01T00:00:00Z",
    }
    values.update(overrides)
    return GitHubRepository(**values)


def _github_client(metadata=None, *, error=None):
    client = MagicMock()
    if error is not None:
        client.get_repository = AsyncMock(side_effect=error)
    else:
        client.get_repository = AsyncMock(return_value=metadata)
    return client


def _branches(default="main", branches=None, truncated=False):
    return {
        "default_branch": default,
        "branches": list(branches if branches is not None else ["main"]),
        "branches_truncated": truncated,
    }


def _oauth(token=None, issue=None):
    service = MagicMock()
    service.resolve_read_token = AsyncMock(return_value=(token, issue))
    return service


def _project(
    url=GITHUB_URL,
    *,
    owner_id="owner-1",
    access_token=None,
    source=CredentialSource.NONE,
):
    return Project(
        name="Demo",
        repository=RepositoryConfig(
            url=url,
            access_token=access_token,
            credential_source=source,
        ),
        owner_id=owner_id,
        created_by=owner_id,
    )


class TestBranchAuthenticationClassification:
    def test_auth_failures_raise_typed_error_without_leaking_secrets(self):
        samples = [
            "fatal: Authentication failed for 'https://github.com/owner/private'",
            "remote: Repository not found.\nfatal: repository 'https://github.com/owner/private/' not found",
            "remote: Invalid username or token.",
            "fatal: could not read Username for 'https://github.com': terminal prompts disabled",
        ]
        for stderr in samples:
            completed = subprocess.CompletedProcess(
                args=[], returncode=128, stdout="", stderr=stderr
            )
            with patch("utils.repo_branches.subprocess.run", return_value=completed):
                with pytest.raises(RepoAuthenticationRequiredError) as excinfo:
                    list_remote_branches("https://github.com/owner/private")

            assert isinstance(excinfo.value, RepoCloneError)
            message = str(excinfo.value)
            assert message == (
                "Repository not found or access denied. "
                "Check the repository URL and access token."
            )
            assert "Authentication failed" not in message
            assert "Invalid username or token" not in message

    def test_non_auth_failure_keeps_generic_clone_error(self):
        completed = subprocess.CompletedProcess(
            args=[],
            returncode=128,
            stdout="",
            stderr=(
                "fatal: unable to access 'https://gitlab.com/acme/app': "
                "Could not resolve host: gitlab.com"
            ),
        )
        with patch("utils.repo_branches.subprocess.run", return_value=completed):
            with pytest.raises(RepoCloneError) as excinfo:
                list_remote_branches("https://gitlab.com/acme/app")

        assert type(excinfo.value) is RepoCloneError


class TestInspectRepositoryService:
    @pytest.mark.asyncio
    async def test_anonymous_public_github_returns_ready_metadata_suggestion_and_branches(self):
        client = _github_client(_github_metadata())
        oauth = _oauth()
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service",
                return_value=oauth,
            ),
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches",
                return_value=_branches("main", ["main", "release"]),
            ) as lookup,
        ):
            result = await inspect_repository(
                GITHUB_URL, user_id="user-1", client=client
            )

        client.get_repository.assert_awaited_once_with(
            "acme", "demo-app", access_token=None
        )
        lookup.assert_called_once_with(GITHUB_URL, None)
        oauth.resolve_read_token.assert_awaited_once_with("user-1")
        assert result == {
            "status": "ready",
            "provider": "github",
            "visibility": "public",
            "credential_used": "none",
            "default_branch": "main",
            "branches": ["main", "release"],
            "branches_truncated": False,
            "repository": {
                "name": "demo-app",
                "full_name": "acme/demo-app",
                "description": "Customer portal",
                "language": "TypeScript",
                "topics": ["react", "frontend"],
                "is_private": False,
            },
            "category_suggestion": EXPECTED_WEB_SUGGESTION,
        }

    @pytest.mark.asyncio
    async def test_private_github_with_saved_token_uses_saved_credential(self):
        project = _project(
            access_token=encrypt_secret("saved-token"),
            source=CredentialSource.TOKEN,
        )
        client = _github_client(_github_metadata(private=True))
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            return_value=_branches(),
        ) as lookup:
            result = await inspect_repository(GITHUB_URL, project=project, client=client)

        client.get_repository.assert_awaited_once_with(
            "acme", "demo-app", access_token="saved-token"
        )
        lookup.assert_called_once_with(GITHUB_URL, "saved-token")
        assert result["status"] == "ready"
        assert result["visibility"] == "private"
        assert result["credential_used"] == "saved_token"
        assert result["repository"]["is_private"] is True
        assert "saved-token" not in str(result)

    @pytest.mark.asyncio
    async def test_explicit_token_wins_over_saved_token_and_connection(self):
        project = _project(
            access_token=encrypt_secret("saved-token"),
            source=CredentialSource.TOKEN,
        )
        client = _github_client(_github_metadata(private=True))
        resolver = AsyncMock()
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service"
            ) as oauth_factory,
            patch(
                "services.infrastructure.repository_inspection.resolve_project_read_credential",
                new=resolver,
            ),
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches",
                return_value=_branches(),
            ) as lookup,
        ):
            result = await inspect_repository(
                GITHUB_URL,
                access_token="typed-token",
                project=project,
                user_id="user-1",
                client=client,
            )

        resolver.assert_not_awaited()
        oauth_factory.assert_not_called()
        client.get_repository.assert_awaited_once_with(
            "acme", "demo-app", access_token="typed-token"
        )
        lookup.assert_called_once_with(GITHUB_URL, "typed-token")
        assert result["credential_used"] == "explicit_token"
        assert result["visibility"] == "private"
        assert "typed-token" not in str(result)

    @pytest.mark.asyncio
    async def test_explicit_token_with_public_metadata_reports_public_visibility(self):
        client = _github_client(_github_metadata(private=False))
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            return_value=_branches(),
        ):
            result = await inspect_repository(
                GITHUB_URL, access_token="typed-token", client=client
            )

        assert result["status"] == "ready"
        assert result["visibility"] == "public"
        assert result["credential_used"] == "explicit_token"
        assert result["repository"]["is_private"] is False

    @pytest.mark.asyncio
    async def test_changed_project_url_ignores_saved_token_and_uses_current_user_connection(self):
        project = _project(
            url="https://github.com/acme/old-app",
            access_token=encrypt_secret("old-token"),
            source=CredentialSource.TOKEN,
        )
        oauth = _oauth("connection-token")
        client = _github_client(_github_metadata(private=True))
        resolver = AsyncMock()
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service",
                return_value=oauth,
            ),
            patch(
                "services.infrastructure.repository_inspection.resolve_project_read_credential",
                new=resolver,
            ),
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches",
                return_value=_branches(),
            ) as lookup,
        ):
            result = await inspect_repository(
                GITHUB_URL, project=project, user_id="user-1", client=client
            )

        resolver.assert_not_awaited()
        oauth.resolve_read_token.assert_awaited_once_with("user-1")
        client.get_repository.assert_awaited_once_with(
            "acme", "demo-app", access_token="connection-token"
        )
        lookup.assert_called_once_with(GITHUB_URL, "connection-token")
        assert result["credential_used"] == "github_connection"
        assert result["visibility"] == "private"
        assert "connection-token" not in str(result)

    @pytest.mark.asyncio
    async def test_changed_project_url_without_connection_falls_back_to_anonymous(self):
        project = _project(
            url="https://github.com/acme/old-app",
            access_token=encrypt_secret("old-token"),
            source=CredentialSource.TOKEN,
        )
        oauth = _oauth()
        client = _github_client(_github_metadata(private=False))
        resolver = AsyncMock()
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service",
                return_value=oauth,
            ),
            patch(
                "services.infrastructure.repository_inspection.resolve_project_read_credential",
                new=resolver,
            ),
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches",
                return_value=_branches(),
            ) as lookup,
        ):
            result = await inspect_repository(
                GITHUB_URL, project=project, user_id="user-1", client=client
            )

        resolver.assert_not_awaited()
        client.get_repository.assert_awaited_once_with(
            "acme", "demo-app", access_token=None
        )
        lookup.assert_called_once_with(GITHUB_URL, None)
        assert result["credential_used"] == "none"
        assert result["visibility"] == "public"

    @pytest.mark.asyncio
    async def test_current_user_connection_used_for_new_github_setup(self):
        oauth = _oauth("connection-token")
        client = _github_client(_github_metadata(private=True))
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service",
                return_value=oauth,
            ),
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches",
                return_value=_branches(),
            ) as lookup,
        ):
            result = await inspect_repository(GITHUB_URL, user_id="user-1", client=client)

        oauth.resolve_read_token.assert_awaited_once_with("user-1")
        client.get_repository.assert_awaited_once_with(
            "acme", "demo-app", access_token="connection-token"
        )
        lookup.assert_called_once_with(GITHUB_URL, "connection-token")
        assert result["credential_used"] == "github_connection"
        assert result["visibility"] == "private"

    @pytest.mark.asyncio
    async def test_current_user_connection_not_used_for_non_github_host(self):
        client = _github_client(_github_metadata())
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service"
            ) as oauth_factory,
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches",
                return_value=_branches(),
            ) as lookup,
        ):
            result = await inspect_repository(GITLAB_URL, user_id="user-1", client=client)

        oauth_factory.assert_not_called()
        client.get_repository.assert_not_awaited()
        lookup.assert_called_once_with(GITLAB_URL, None)
        assert result["status"] == "ready"
        assert result["provider"] == "git"
        assert result["visibility"] == "public"
        assert result["credential_used"] == "none"
        assert result["repository"] is None
        assert result["category_suggestion"] is None

    @pytest.mark.asyncio
    async def test_anonymous_github_not_found_returns_authentication_required(self):
        oauth = _oauth()
        client = _github_client(None)
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service",
                return_value=oauth,
            ),
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches"
            ) as lookup,
        ):
            result = await inspect_repository(GITHUB_URL, user_id="user-1", client=client)

        assert result == {
            "status": "credential_required",
            "reason": "authentication_required",
            "provider": "github",
        }
        client.get_repository.assert_awaited_once_with(
            "acme", "demo-app", access_token=None
        )
        lookup.assert_not_called()

    @pytest.mark.asyncio
    async def test_explicit_token_github_not_found_returns_access_denied_and_skips_connection(self):
        client = _github_client(None)
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service"
            ) as oauth_factory,
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches"
            ) as lookup,
        ):
            result = await inspect_repository(
                GITHUB_URL,
                access_token="bad-token",
                user_id="user-1",
                client=client,
            )

        assert result == {
            "status": "credential_required",
            "reason": "access_denied",
            "provider": "github",
        }
        oauth_factory.assert_not_called()
        lookup.assert_not_called()
        assert "bad-token" not in str(result)

    @pytest.mark.asyncio
    async def test_connection_token_github_not_found_returns_access_denied(self):
        oauth = _oauth("connection-token")
        client = _github_client(None)
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service",
                return_value=oauth,
            ),
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches"
            ) as lookup,
        ):
            result = await inspect_repository(GITHUB_URL, user_id="user-1", client=client)

        assert result == {
            "status": "credential_required",
            "reason": "access_denied",
            "provider": "github",
        }
        lookup.assert_not_called()

    @pytest.mark.asyncio
    async def test_explicit_token_github_auth_error_returns_access_denied(self):
        client = _github_client(error=GitHubAuthError("GitHub denied access."))
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service"
            ) as oauth_factory,
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches"
            ) as lookup,
        ):
            result = await inspect_repository(
                GITHUB_URL,
                access_token="bad-token",
                user_id="user-1",
                client=client,
            )

        assert result == {
            "status": "credential_required",
            "reason": "access_denied",
            "provider": "github",
        }
        oauth_factory.assert_not_called()
        lookup.assert_not_called()

    @pytest.mark.asyncio
    async def test_connection_token_github_auth_error_returns_reconnect_required(self):
        oauth = _oauth("connection-token")
        client = _github_client(error=GitHubAuthError("GitHub denied access."))
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service",
                return_value=oauth,
            ),
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches"
            ) as lookup,
        ):
            result = await inspect_repository(GITHUB_URL, user_id="user-1", client=client)

        assert result == {
            "status": "credential_required",
            "reason": "github_reconnect_required",
            "provider": "github",
        }
        lookup.assert_not_called()

    @pytest.mark.asyncio
    async def test_project_bound_connection_uses_owner_token_from_shared_resolver(self):
        project = _project(source=CredentialSource.GITHUB_CONNECTION)
        resolved = ResolvedCredential(
            token="owner-connection-token", source="github_connection"
        )
        resolver = AsyncMock(return_value=resolved)
        client = _github_client(_github_metadata(private=True))
        with (
            patch(
                "services.infrastructure.repository_inspection.resolve_project_read_credential",
                new=resolver,
            ),
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service"
            ) as oauth_factory,
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches",
                return_value=_branches(),
            ) as lookup,
        ):
            result = await inspect_repository(
                GITHUB_URL, project=project, user_id="editor-1", client=client
            )

        resolver.assert_awaited_once_with(project)
        oauth_factory.assert_not_called()
        client.get_repository.assert_awaited_once_with(
            "acme", "demo-app", access_token="owner-connection-token"
        )
        lookup.assert_called_once_with(GITHUB_URL, "owner-connection-token")
        assert result["credential_used"] == "github_connection"
        assert result["visibility"] == "private"

    @pytest.mark.asyncio
    async def test_project_bound_connection_issue_returns_reconnect_required_without_network(self):
        project = _project(source=CredentialSource.GITHUB_CONNECTION)
        resolved = ResolvedCredential(
            token=None,
            source="github_connection",
            issue="github_reconnect_required",
        )
        resolver = AsyncMock(return_value=resolved)
        client = _github_client(_github_metadata())
        with (
            patch(
                "services.infrastructure.repository_inspection.resolve_project_read_credential",
                new=resolver,
            ),
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches"
            ) as lookup,
        ):
            result = await inspect_repository(GITHUB_URL, project=project, client=client)

        resolver.assert_awaited_once_with(project)
        client.get_repository.assert_not_awaited()
        lookup.assert_not_called()
        assert result == {
            "status": "credential_required",
            "reason": "github_reconnect_required",
            "provider": "github",
        }

    @pytest.mark.asyncio
    async def test_current_user_connection_issue_returns_reconnect_required_without_network(self):
        oauth = _oauth(issue="github_reconnect_required")
        client = _github_client(_github_metadata())
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service",
                return_value=oauth,
            ),
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches"
            ) as lookup,
        ):
            result = await inspect_repository(GITHUB_URL, user_id="user-1", client=client)

        client.get_repository.assert_not_awaited()
        lookup.assert_not_called()
        assert result == {
            "status": "credential_required",
            "reason": "github_reconnect_required",
            "provider": "github",
        }

    @pytest.mark.asyncio
    async def test_corrupt_saved_token_raises_safe_error_without_network(self):
        project = _project(
            access_token="enc:v1:broken-ciphertext",
            source=CredentialSource.TOKEN,
        )
        client = _github_client(_github_metadata())
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches"
        ) as lookup:
            with pytest.raises(RepositoryCredentialError) as excinfo:
                await inspect_repository(GITHUB_URL, project=project, client=client)

        message = str(excinfo.value)
        assert message == INVALID_STORED_TOKEN_MESSAGE
        assert "Update the project token" in message
        assert "broken-ciphertext" not in message
        client.get_repository.assert_not_awaited()
        lookup.assert_not_called()

    @pytest.mark.asyncio
    async def test_invalid_or_ssrf_url_raises_before_credentials_or_network(self):
        client = _github_client(_github_metadata())
        with patch(
            "services.infrastructure.repository_inspection.get_github_oauth_service"
        ) as oauth_factory:
            with pytest.raises(RepoCloneError):
                await inspect_repository(
                    "http://127.0.0.1/private",
                    access_token="typed-token",
                    user_id="user-1",
                    client=client,
                )

        oauth_factory.assert_not_called()
        client.get_repository.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_github_metadata_success_but_git_auth_failure_with_token_returns_access_denied(self):
        client = _github_client(_github_metadata(private=True))
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            side_effect=RepoAuthenticationRequiredError(
                "Repository not found or access denied. "
                "Check the repository URL and access token."
            ),
        ):
            result = await inspect_repository(
                GITHUB_URL, access_token="typed-token", client=client
            )

        assert result == {
            "status": "credential_required",
            "reason": "access_denied",
            "provider": "github",
        }

    @pytest.mark.asyncio
    async def test_github_metadata_success_but_git_auth_failure_anonymous_returns_authentication_required(self):
        client = _github_client(_github_metadata())
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            side_effect=RepoAuthenticationRequiredError(
                "Repository not found or access denied."
            ),
        ):
            result = await inspect_repository(GITHUB_URL, client=client)

        assert result == {
            "status": "credential_required",
            "reason": "authentication_required",
            "provider": "github",
        }

    @pytest.mark.asyncio
    async def test_github_metadata_rate_limit_returns_unreachable_rate_limited(self):
        client = _github_client(error=GitHubRateLimitError("rate limit"))
        result = await inspect_repository(GITHUB_URL, client=client)
        assert result == {"status": "unreachable", "reason": "rate_limited"}

    @pytest.mark.asyncio
    async def test_github_metadata_timeout_returns_unreachable_timeout(self):
        client = _github_client(
            error=GitHubUnavailableError("GitHub request timed out.")
        )
        result = await inspect_repository(GITHUB_URL, client=client)
        assert result == {"status": "unreachable", "reason": "timeout"}

    @pytest.mark.asyncio
    async def test_github_metadata_unavailable_returns_provider_unavailable(self):
        client = _github_client(
            error=GitHubUnavailableError("GitHub is unavailable right now.")
        )
        result = await inspect_repository(GITHUB_URL, client=client)
        assert result == {"status": "unreachable", "reason": "provider_unavailable"}

    @pytest.mark.asyncio
    async def test_github_other_error_returns_provider_unavailable(self):
        client = _github_client(
            error=GitHubOAuthError("GitHub request could not be completed.")
        )
        result = await inspect_repository(GITHUB_URL, client=client)
        assert result == {"status": "unreachable", "reason": "provider_unavailable"}

    @pytest.mark.asyncio
    async def test_github_git_timeout_returns_unreachable_timeout(self):
        client = _github_client(_github_metadata())
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            side_effect=RepoCloneError(
                "Repository branch lookup timed out after 30 seconds"
            ),
        ):
            result = await inspect_repository(GITHUB_URL, client=client)
        assert result == {"status": "unreachable", "reason": "timeout"}

    @pytest.mark.asyncio
    async def test_github_git_network_failure_returns_unreachable_network(self):
        client = _github_client(_github_metadata())
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            side_effect=RepoCloneError(
                "fatal: unable to access 'https://github.com/acme/demo-app': "
                "Could not resolve host: github.com"
            ),
        ):
            result = await inspect_repository(GITHUB_URL, client=client)
        assert result == {"status": "unreachable", "reason": "network"}

    @pytest.mark.asyncio
    async def test_generic_git_anonymous_success_returns_public_without_metadata(self):
        client = _github_client(_github_metadata())
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service"
            ) as oauth_factory,
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches",
                return_value=_branches("main", ["main", "dev"]),
            ) as lookup,
        ):
            result = await inspect_repository(
                GITLAB_URL, user_id="user-1", client=client
            )

        oauth_factory.assert_not_called()
        client.get_repository.assert_not_awaited()
        lookup.assert_called_once_with(GITLAB_URL, None)
        assert result == {
            "status": "ready",
            "provider": "git",
            "visibility": "public",
            "credential_used": "none",
            "default_branch": "main",
            "branches": ["main", "dev"],
            "branches_truncated": False,
            "repository": None,
            "category_suggestion": None,
        }

    @pytest.mark.asyncio
    async def test_generic_git_name_cue_suggestion_uses_only_repository_name(self):
        url = "https://gitlab.com/acme/tools-api"
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            return_value=_branches(),
        ):
            result = await inspect_repository(url)

        assert result["status"] == "ready"
        assert result["provider"] == "git"
        assert result["repository"] is None
        assert result["category_suggestion"] == {
            "category": "api_service",
            "custom_category": None,
            "label": "API Service",
            "reason": "Suggested from repository name suffix -api",
        }

    @pytest.mark.asyncio
    async def test_generic_git_anonymous_auth_failure_returns_authentication_required(self):
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            side_effect=RepoAuthenticationRequiredError(
                "Repository not found or access denied. "
                "Check the repository URL and access token."
            ),
        ):
            result = await inspect_repository(GITLAB_URL)

        assert result == {
            "status": "credential_required",
            "reason": "authentication_required",
            "provider": "git",
        }

    @pytest.mark.asyncio
    async def test_generic_git_token_success_reports_private_and_explicit_credential(self):
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            return_value=_branches(),
        ) as lookup:
            result = await inspect_repository(GITLAB_URL, access_token="git-token")

        lookup.assert_called_once_with(GITLAB_URL, "git-token")
        assert result["status"] == "ready"
        assert result["provider"] == "git"
        assert result["visibility"] == "private"
        assert result["credential_used"] == "explicit_token"
        assert result["repository"] is None
        assert "git-token" not in str(result)

    @pytest.mark.asyncio
    async def test_generic_git_token_auth_failure_returns_access_denied(self):
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            side_effect=RepoAuthenticationRequiredError(
                "Repository not found or access denied. "
                "Check the repository URL and access token."
            ),
        ):
            result = await inspect_repository(GITLAB_URL, access_token="git-token")

        assert result == {
            "status": "credential_required",
            "reason": "access_denied",
            "provider": "git",
        }

    @pytest.mark.asyncio
    async def test_generic_git_non_auth_failure_returns_unreachable_provider_unavailable(self):
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            side_effect=RepoCloneError(
                "Repository not found or access denied. "
                "Check the repository URL and access token."
            ),
        ):
            result = await inspect_repository(GITLAB_URL)

        assert result == {"status": "unreachable", "reason": "provider_unavailable"}

    @pytest.mark.asyncio
    async def test_generic_git_network_failure_returns_unreachable_network(self):
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            side_effect=RepoCloneError(
                "fatal: unable to access 'https://gitlab.com/acme/platform': "
                "Could not resolve host: gitlab.com"
            ),
        ):
            result = await inspect_repository(GITLAB_URL)

        assert result == {"status": "unreachable", "reason": "network"}

    @pytest.mark.asyncio
    async def test_empty_github_repository_returns_ready_with_empty_branches(self):
        client = _github_client(_github_metadata())
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            return_value={
                "default_branch": None,
                "branches": [],
                "branches_truncated": False,
            },
        ):
            result = await inspect_repository(GITHUB_URL, client=client)

        assert result["status"] == "ready"
        assert result["provider"] == "github"
        assert result["default_branch"] is None
        assert result["branches"] == []
        assert result["branches_truncated"] is False
        assert result["category_suggestion"] == EXPECTED_WEB_SUGGESTION

    @pytest.mark.asyncio
    async def test_truncated_branch_result_sets_truncated_flag(self):
        client = _github_client(_github_metadata())
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            return_value=_branches("main", ["main"], truncated=True),
        ):
            result = await inspect_repository(GITHUB_URL, client=client)

        assert result["status"] == "ready"
        assert result["branches"] == ["main"]
        assert result["branches_truncated"] is True


class TestRepositoryInspectEndpoint:
    @staticmethod
    def _client(user_id="user-1", authenticated=True):
        app.dependency_overrides.clear()
        if authenticated:
            user = MagicMock(spec=User)
            user.id = user_id
            user.username = "tester"

            async def _override():
                return user

            app.dependency_overrides[get_current_user] = _override
        return TestClient(app)

    def test_requires_authentication(self):
        response = self._client(authenticated=False).post(
            "/api/projects/repository/inspect",
            json={"repository_url": GITHUB_URL},
        )
        assert response.status_code in (401, 403)

    def test_rejects_embedded_credentials_with_422_before_service(self):
        service = AsyncMock(return_value=READY_RESPONSE)
        with patch("routes.projects.inspection.inspect_repository", new=service):
            response = self._client().post(
                "/api/projects/repository/inspect",
                json={"repository_url": "https://user:pass@github.com/acme/demo-app"},
            )
        assert response.status_code == 422
        assert "user:pass" not in response.text
        assert "must not embed credentials" in response.text
        service.assert_not_awaited()

    def test_validates_required_lengths_and_token_length(self):
        service = AsyncMock(return_value=READY_RESPONSE)
        client = self._client()
        long_token = "ghp_" + "x" * 1024
        with patch("routes.projects.inspection.inspect_repository", new=service):
            blank = client.post(
                "/api/projects/repository/inspect",
                json={"repository_url": "   "},
            )
            long_url = client.post(
                "/api/projects/repository/inspect",
                json={"repository_url": "https://github.com/" + "a" * 2050},
            )
            long_token_response = client.post(
                "/api/projects/repository/inspect",
                json={"repository_url": GITHUB_URL, "access_token": long_token},
            )
        assert blank.status_code == 422
        assert long_url.status_code == 422
        assert long_token_response.status_code == 422
        assert long_token not in long_token_response.text
        service.assert_not_awaited()

    def test_passes_request_fields_and_returns_ready_payload(self):
        service = AsyncMock(return_value=READY_RESPONSE)
        with patch("routes.projects.inspection.inspect_repository", new=service):
            response = self._client().post(
                "/api/projects/repository/inspect",
                json={"repository_url": GITHUB_URL, "access_token": "typed-token"},
            )
        assert response.status_code == 200
        assert response.json() == READY_RESPONSE
        service.assert_awaited_once_with(
            GITHUB_URL,
            access_token="typed-token",
            project=None,
            user_id="user-1",
        )

    def test_project_inspection_requires_manage_settings_permission(self):
        project = _project()
        service = AsyncMock(return_value=READY_RESPONSE)
        get_project = AsyncMock(return_value=project)
        has_permission = AsyncMock(return_value=False)
        with (
            patch(
                "routes.projects.inspection.project_service.get_project_by_id",
                new=get_project,
            ),
            patch(
                "routes.projects.inspection.project_service.user_has_permission",
                new=has_permission,
            ),
            patch("routes.projects.inspection.inspect_repository", new=service),
        ):
            response = self._client().post(
                "/api/projects/repository/inspect",
                json={"repository_url": GITHUB_URL, "project_id": "project-1"},
            )

        assert response.status_code == 403
        get_project.assert_awaited_once_with("project-1", "user-1")
        has_permission.assert_awaited_once_with(project, "user-1", "manage_settings")
        service.assert_not_awaited()

    def test_project_inspection_missing_project_returns_404(self):
        service = AsyncMock(return_value=READY_RESPONSE)
        with (
            patch(
                "routes.projects.inspection.project_service.get_project_by_id",
                new=AsyncMock(return_value=None),
            ),
            patch("routes.projects.inspection.inspect_repository", new=service),
        ):
            response = self._client().post(
                "/api/projects/repository/inspect",
                json={"repository_url": GITHUB_URL, "project_id": "missing"},
            )
        assert response.status_code == 404
        service.assert_not_awaited()

    def test_project_inspection_passes_project_and_returns_credential_required(self):
        project = _project()
        service = AsyncMock(
            return_value={
                "status": "credential_required",
                "reason": "authentication_required",
                "provider": "github",
            }
        )
        with (
            patch(
                "routes.projects.inspection.project_service.get_project_by_id",
                new=AsyncMock(return_value=project),
            ),
            patch(
                "routes.projects.inspection.project_service.user_has_permission",
                new=AsyncMock(return_value=True),
            ),
            patch("routes.projects.inspection.inspect_repository", new=service),
        ):
            response = self._client().post(
                "/api/projects/repository/inspect",
                json={"repository_url": GITHUB_URL, "project_id": "project-1"},
            )

        assert response.status_code == 200
        assert response.json() == {
            "status": "credential_required",
            "reason": "authentication_required",
            "provider": "github",
        }
        service.assert_awaited_once_with(
            GITHUB_URL,
            access_token=None,
            project=project,
            user_id="user-1",
        )

    def test_returns_unreachable_payload_shape(self):
        service = AsyncMock(
            return_value={"status": "unreachable", "reason": "timeout"}
        )
        with patch("routes.projects.inspection.inspect_repository", new=service):
            response = self._client().post(
                "/api/projects/repository/inspect",
                json={"repository_url": GITHUB_URL},
            )
        assert response.status_code == 200
        assert response.json() == {"status": "unreachable", "reason": "timeout"}

    def test_credential_error_returns_safe_400(self):
        service = AsyncMock(
            side_effect=RepositoryCredentialError(INVALID_STORED_TOKEN_MESSAGE)
        )
        with patch("routes.projects.inspection.inspect_repository", new=service):
            response = self._client().post(
                "/api/projects/repository/inspect",
                json={"repository_url": GITHUB_URL},
            )
        assert response.status_code == 400
        assert response.json()["detail"] == INVALID_STORED_TOKEN_MESSAGE
        assert "broken" not in response.text

    def test_repo_clone_error_returns_scrubbed_400(self):
        service = AsyncMock(
            side_effect=RepoCloneError(
                "fatal: unable to access "
                "'https://ghp_secretvalue123456@github.com/acme/demo-app'"
            )
        )
        with patch("routes.projects.inspection.inspect_repository", new=service):
            response = self._client().post(
                "/api/projects/repository/inspect",
                json={"repository_url": GITHUB_URL},
            )
        assert response.status_code == 400
        assert response.json()["detail"]
        assert "ghp_secretvalue123456" not in response.text

    def test_unexpected_error_returns_safe_500(self):
        service = AsyncMock(side_effect=RuntimeError("internal ghp_secretvalue123456"))
        with patch("routes.projects.inspection.inspect_repository", new=service):
            response = self._client().post(
                "/api/projects/repository/inspect",
                json={"repository_url": GITHUB_URL},
            )
        assert response.status_code == 500
        assert response.json()["detail"] == (
            "Repository inspection failed. Please try again later."
        )
        assert "ghp_secretvalue123456" not in response.text

    def test_rate_limit_allows_twenty_requests_per_minute(self):
        service = AsyncMock(return_value=READY_RESPONSE)
        client = self._client()
        with patch("routes.projects.inspection.inspect_repository", new=service):
            responses = [
                client.post(
                    "/api/projects/repository/inspect",
                    json={"repository_url": GITHUB_URL},
                )
                for _ in range(21)
            ]
        assert all(r.status_code == 200 for r in responses[:20])
        assert responses[20].status_code == 429
```

- [ ] **Step 2: Run the tests and confirm failure**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_repository_inspection.py -v --no-header`
Expected: collection fails with `ModuleNotFoundError: No module named 'services.infrastructure.repository_inspection'`.

- [ ] **Step 3: Add the typed branch authentication error**

In `backend/utils/repo_branches.py`:
- Add after `_LOOKUP_ERROR`:
```python
class RepoAuthenticationRequiredError(RepoCloneError):
    """Git remote rejected anonymous or supplied credentials."""


_AUTH_FAILURE_CUES = (
    "authentication failed",
    "could not read username",
    "could not read password",
    "terminal prompts disabled",
    "repository not found",
    "not found",
    "access denied",
    "permission denied",
    "invalid username or token",
    "invalid username or password",
    "http basic: access denied",
    "returned error: 401",
    "returned error: 403",
    "error: 401",
    "error: 403",
    "support for password authentication was removed",
)


def _looks_like_auth_failure(stderr: str) -> bool:
    lowered = (stderr or "").lower()
    return any(cue in lowered for cue in _AUTH_FAILURE_CUES)
```
- Replace the non-zero exit block in `list_remote_branches` with:
```python
    if completed.returncode != 0:
        logger.warning(
            "Remote branch lookup failed: %s",
            scrub_text(completed.stderr or "", limit=500),
        )
        if _looks_like_auth_failure(completed.stderr or ""):
            raise RepoAuthenticationRequiredError(_LOOKUP_ERROR)
        raise RepoCloneError(_LOOKUP_ERROR)
```

- [ ] **Step 4: Implement the inspection service**

Create `backend/services/infrastructure/repository_inspection.py`:

```python
"""SSRF-safe repository inspection for source-first project setup."""
import asyncio
import logging
from typing import Any, Dict, Optional, Tuple
from urllib.parse import unquote, urlparse

from models.project import Project
from services.infrastructure.category_suggestion import suggest_category
from services.infrastructure.repository_credentials import (
    ResolvedCredential,
    canonical_github_repository,
    resolve_project_read_credential,
)
from services.integrations.github_oauth_client import (
    GitHubAuthError,
    GitHubOAuthClient,
    GitHubOAuthError,
    GitHubRateLimitError,
    GitHubUnavailableError,
)
from services.integrations.github_oauth_service import get_github_oauth_service
from utils.repo_branches import RepoAuthenticationRequiredError, list_remote_branches
from utils.repo_clone import RepoCloneError, validate_repo_url
from utils.scrub import scrub_text

logger = logging.getLogger(__name__)

_NETWORK_CUES = (
    "could not resolve",
    "name resolution",
    "failed to connect",
    "connection refused",
    "connection reset",
    "network is unreachable",
    "unable to access",
    "no route to host",
    "temporary failure in name resolution",
    "ssl",
    "tls",
)


def _credential_required(reason: str, provider: str) -> Dict[str, Any]:
    return {"status": "credential_required", "reason": reason, "provider": provider}


def _unreachable(reason: str) -> Dict[str, Any]:
    return {"status": "unreachable", "reason": reason}


def _ready(
    *,
    provider: str,
    visibility: str,
    credential_used: str,
    branch_result: Dict[str, Any],
    repository: Optional[Dict[str, Any]],
    category_suggestion: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    return {
        "status": "ready",
        "provider": provider,
        "visibility": visibility,
        "credential_used": credential_used,
        "default_branch": branch_result.get("default_branch"),
        "branches": list(branch_result.get("branches") or []),
        "branches_truncated": bool(branch_result.get("branches_truncated", False)),
        "repository": repository,
        "category_suggestion": category_suggestion,
    }


def _github_unavailable_reason(exc: Exception) -> str:
    message = str(exc).lower()
    if "timed out" in message or "timeout" in message:
        return "timeout"
    return "provider_unavailable"


def _git_failure_reason(exc: Exception) -> str:
    message = str(exc).lower()
    if "timed out" in message or "timeout" in message:
        return "timeout"
    if any(cue in message for cue in _NETWORK_CUES):
        return "network"
    return "provider_unavailable"


def _credential_error_reason(source: str) -> str:
    if source == "github_connection":
        return "github_reconnect_required"
    if source == "none":
        return "authentication_required"
    return "access_denied"


def _repository_name_from_url(url: str) -> str:
    try:
        path = urlparse(url).path.rstrip("/")
    except ValueError:
        return ""
    segment = path.rsplit("/", 1)[-1] if path else ""
    if segment.endswith(".git"):
        segment = segment[:-4]
    return unquote(segment)


async def _resolve_credential(
    *,
    repository_url: str,
    explicit_token: Optional[str],
    project: Optional[Project],
    user_id: Optional[str],
    canonical: Optional[Tuple[str, str]],
) -> Tuple[ResolvedCredential, Optional[Dict[str, Any]]]:
    if explicit_token:
        return ResolvedCredential(token=explicit_token, source="explicit_token"), None

    if project is not None:
        stored_url = (getattr(project.repository, "url", "") or "").strip()
        if stored_url == repository_url:
            resolved = await resolve_project_read_credential(project)
            if resolved.issue:
                provider = "github" if canonical else "git"
                reason = (
                    "github_reconnect_required"
                    if resolved.issue == "github_reconnect_required"
                    else "access_denied"
                )
                return resolved, _credential_required(reason, provider)
            if resolved.token:
                return resolved, None

    if canonical and user_id:
        oauth_service = get_github_oauth_service()
        token, issue = await oauth_service.resolve_read_token(str(user_id))
        if token and not issue:
            return ResolvedCredential(token=token, source="github_connection"), None
        if issue:
            reason = (
                "github_reconnect_required"
                if issue == "github_reconnect_required"
                else "access_denied"
            )
            return (
                ResolvedCredential(token=None, source="github_connection", issue=issue),
                _credential_required(reason, "github"),
            )

    return ResolvedCredential(token=None, source="none"), None


async def _inspect_github(
    url: str,
    canonical: Tuple[str, str],
    resolved: ResolvedCredential,
    client: GitHubOAuthClient,
) -> Dict[str, Any]:
    owner, repo = canonical
    try:
        metadata = await client.get_repository(
            owner, repo, access_token=resolved.token
        )
    except GitHubRateLimitError:
        return _unreachable("rate_limited")
    except GitHubAuthError:
        return _credential_required(
            _credential_error_reason(resolved.source), "github"
        )
    except GitHubUnavailableError as exc:
        return _unreachable(_github_unavailable_reason(exc))
    except GitHubOAuthError:
        return _unreachable("provider_unavailable")

    if metadata is None:
        reason = (
            "authentication_required" if resolved.source == "none" else "access_denied"
        )
        return _credential_required(reason, "github")

    name = metadata.full_name.rsplit("/", 1)[-1] if metadata.full_name else repo
    topics = list(metadata.topics or [])
    repository = {
        "name": name,
        "full_name": metadata.full_name,
        "description": metadata.description,
        "language": metadata.language,
        "topics": topics,
        "is_private": bool(metadata.private),
    }
    suggestion = suggest_category(
        name=name,
        description=metadata.description,
        language=metadata.language,
        topics=topics,
    )

    try:
        branch_result = await asyncio.to_thread(
            list_remote_branches, url, resolved.token
        )
    except RepoAuthenticationRequiredError:
        return _credential_required(
            _credential_error_reason(resolved.source), "github"
        )
    except RepoCloneError as exc:
        return _unreachable(_git_failure_reason(exc))
    except Exception as exc:
        logger.warning(
            "Repository branch discovery failed: %s",
            scrub_text(str(exc), limit=300),
        )
        return _unreachable("provider_unavailable")

    return _ready(
        provider="github",
        visibility="private" if metadata.private else "public",
        credential_used=resolved.source,
        branch_result=branch_result,
        repository=repository,
        category_suggestion=suggestion.to_dict() if suggestion else None,
    )


async def _inspect_generic_git(
    url: str, resolved: ResolvedCredential
) -> Dict[str, Any]:
    try:
        branch_result = await asyncio.to_thread(
            list_remote_branches, url, resolved.token
        )
    except RepoAuthenticationRequiredError:
        if resolved.source == "none":
            return _credential_required("authentication_required", "git")
        return _credential_required("access_denied", "git")
    except RepoCloneError as exc:
        return _unreachable(_git_failure_reason(exc))
    except Exception as exc:
        logger.warning(
            "Repository branch discovery failed: %s",
            scrub_text(str(exc), limit=300),
        )
        return _unreachable("provider_unavailable")

    suggestion = suggest_category(name=_repository_name_from_url(url))
    return _ready(
        provider="git",
        visibility="private" if resolved.source != "none" else "public",
        credential_used=resolved.source,
        branch_result=branch_result,
        repository=None,
        category_suggestion=suggestion.to_dict() if suggestion else None,
    )


async def inspect_repository(
    repository_url: str,
    *,
    access_token: Optional[str] = None,
    project: Optional[Project] = None,
    user_id: Optional[str] = None,
    client: Optional[GitHubOAuthClient] = None,
) -> Dict[str, Any]:
    """Inspect a repository URL without exposing credentials or raw git errors."""
    url = (repository_url or "").strip()
    validate_repo_url(url)
    canonical = canonical_github_repository(url)
    resolved, terminal = await _resolve_credential(
        repository_url=url,
        explicit_token=(access_token or "").strip() or None,
        project=project,
        user_id=user_id,
        canonical=canonical,
    )
    if terminal is not None:
        return terminal
    if canonical is not None:
        return await _inspect_github(
            url, canonical, resolved, client or GitHubOAuthClient()
        )
    return await _inspect_generic_git(url, resolved)
```

- [ ] **Step 5: Add the inspection route and register it**

Create `backend/routes/projects/inspection.py`:

```python
"""Repository inspection endpoint for source-first project setup."""
import logging
from typing import List, Literal, Optional, Union

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field, field_validator

from models.user import User
from routes.dependencies import get_current_user
from services.infrastructure.project_service import ProjectService
from services.infrastructure.repository_credentials import RepositoryCredentialError
from services.infrastructure.repository_inspection import inspect_repository
from utils.rate_limit import limiter
from utils.repo_clone import RepoCloneError
from utils.scrub import scrub_text
from utils.url_redaction import has_embedded_credentials

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Projects - Repository"])

project_service = ProjectService()


class RepositoryInspectionRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    repository_url: str = Field(..., min_length=1, max_length=2048)
    access_token: Optional[str] = Field(default=None, max_length=1024)
    project_id: Optional[str] = Field(default=None, max_length=128)

    @field_validator("repository_url")
    @classmethod
    def _reject_embedded_credentials(cls, value: str) -> str:
        if has_embedded_credentials(value):
            raise ValueError(
                "Repository URL must not embed credentials; use access_token instead"
            )
        return value


class InspectedRepositoryResponse(BaseModel):
    name: str
    full_name: str
    description: Optional[str] = None
    language: Optional[str] = None
    topics: List[str] = Field(default_factory=list)
    is_private: bool


class CategorySuggestionResponse(BaseModel):
    category: str
    custom_category: Optional[str] = None
    label: str
    reason: str


class RepositoryReadyResponse(BaseModel):
    status: Literal["ready"] = "ready"
    provider: Literal["github", "git"]
    visibility: Literal["public", "private"]
    credential_used: Literal[
        "none", "explicit_token", "saved_token", "github_connection"
    ]
    default_branch: Optional[str] = None
    branches: List[str] = Field(default_factory=list)
    branches_truncated: bool = False
    repository: Optional[InspectedRepositoryResponse] = None
    category_suggestion: Optional[CategorySuggestionResponse] = None


class RepositoryCredentialRequiredResponse(BaseModel):
    status: Literal["credential_required"] = "credential_required"
    reason: Literal[
        "authentication_required", "access_denied", "github_reconnect_required"
    ]
    provider: Literal["github", "git"]


class RepositoryUnreachableResponse(BaseModel):
    status: Literal["unreachable"] = "unreachable"
    reason: Literal["timeout", "network", "rate_limited", "provider_unavailable"]


RepositoryInspectionResponse = Union[
    RepositoryReadyResponse,
    RepositoryCredentialRequiredResponse,
    RepositoryUnreachableResponse,
]


@router.post("/repository/inspect", response_model=RepositoryInspectionResponse)
@limiter.limit("20/minute")
async def inspect_project_repository(
    request: Request,
    payload: RepositoryInspectionRequest,
    current_user: User = Depends(get_current_user),
):
    user_id = str(current_user.id)
    project = None
    if payload.project_id:
        project = await project_service.get_project_by_id(
            payload.project_id, user_id
        )
        if project is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found",
            )
        if not await project_service.user_has_permission(
            project, user_id, "manage_settings"
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to inspect this project's repository",
            )

    try:
        return await inspect_repository(
            payload.repository_url,
            access_token=payload.access_token,
            project=project,
            user_id=user_id,
        )
    except RepositoryCredentialError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from None
    except RepoCloneError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=scrub_text(str(exc), limit=300),
        ) from None
    except Exception as exc:
        logger.error(
            "Repository inspection failed: %s",
            scrub_text(str(exc), limit=300),
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Repository inspection failed. Please try again later.",
        ) from None
```

In `backend/routes/projects/__init__.py`:
- Add `from .inspection import router as inspection_router`
- Add `router.include_router(inspection_router)` after `router.include_router(branches_router)`.

- [ ] **Step 6: Run the tests and confirm pass**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_repository_inspection.py -v --no-header`
Expected: 49 passed (2 branch authentication classification tests, 35 inspection service tests, 12 endpoint tests).

- [ ] **Step 7: Commit**

```powershell
git add backend/utils/repo_branches.py backend/services/infrastructure/repository_inspection.py backend/routes/projects/inspection.py backend/routes/projects/__init__.py backend/tests/test_repository_inspection.py
git commit -m "feat: add repository inspection service and endpoint"
```

---

### Task 12: Resolve and pass project read credentials to repository scans

**Files:**
- Modify: `backend/routes/webhook/scan_operations.py`
- Modify: `backend/services/scanning/scanners/real_scanner.py`
- Modify: `backend/services/scanning/scanners/mock_scanner.py`
- Create: `backend/tests/test_real_scanner_credentials.py`
- Create: `backend/tests/test_scan_credentials.py`
- Modify: `backend/tests/test_real_scanner_paths.py`
- Modify: `backend/tests/test_mock_scanner.py`

**Interfaces:**
- Consumes: Task 6 `resolve_project_read_credential(project, explicit_token=...) -> ResolvedCredential`, `RepositoryCredentialError`; Task 2 `Project`; existing `GitRepoCloner._clone_environment(repo_url, token, follow_redirects)`, `RepoCloneError`, `ScanRequest.access_token`/`project_id`, `list_remote_branches(url, token)`, `ProjectService.get_project_by_id(project_id, user_id)`, `ProjectService.user_has_permission(project, user_id, "scan")`.
- Produces:
  - `async _verify_scan_project_access(project_id: Optional[str], user_id: str) -> None` in `routes.webhook.scan_operations` - missing project 404 `"Project not found"`, missing `scan` permission 403 `"You don't have permission to scan this project"`, `get_project_by_id` HTTP exceptions propagate unchanged.
  - `async _resolve_scan_credential(scan_request: ScanRequest) -> Optional[str]` - explicit request token wins; project token/connection resolved through `resolve_project_read_credential`; missing/error project lookup preserves anonymous or explicit-token behavior; any resolution failure or unusable connection raises `RepositoryCredentialError("GitHub reconnection or project token required")`.
  - `RealSecurityScanner.scan_repository(..., access_token: Optional[str] = None)` and `_clone_repository(..., access_token=None)` - clone and default-branch retry use `GitRepoCloner._clone_environment(url, access_token, follow_redirects=False)` with `env=clone_env`; retry branch lookup receives the same token; token is never embedded in URL/argv.
  - `MockSecurityScanner.scan_repository(..., access_token: Optional[str] = None)` - accepts and ignores the token without echoing it.
  - `submit_scan` verifies project scan permission before persisting a report and re-raises `HTTPException` instead of converting it to 500; `process_real_scan` resolves the credential server-side and adds `access_token` to scanner kwargs only when a token exists; scan failure uses `"GitHub reconnection or project token required"` for credential failures and never persists the token on `ScanReport` or metadata.

- [ ] **Step 1: Write the failing scanner credential tests**

Create `backend/tests/test_real_scanner_credentials.py`:

```python
"""Credential isolation for real repository scanner clones."""
import base64
from unittest.mock import AsyncMock, patch

import pytest
from git import GitCommandError

from services.scanning.scanners.real_scanner import RealSecurityScanner
from utils.repo_clone import RepoCloneError


async def test_scan_forwards_access_token_to_clone(tmp_path):
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))
    with (
        patch.object(
            scanner, "_clone_repository", AsyncMock(return_value=str(tmp_path))
        ) as clone,
        patch.object(scanner, "_cleanup", AsyncMock()),
        patch.object(scanner, "_run_sast_scan", AsyncMock(return_value=[])),
        patch.object(scanner, "_run_secrets_scan", AsyncMock(return_value=[])),
        patch.object(scanner, "_run_dependency_scan", AsyncMock(return_value=[])),
        patch.object(scanner, "_run_code_quality_scan", AsyncMock(return_value=[])),
        patch.object(scanner, "_run_ai_app_scan", AsyncMock(return_value=[])),
        patch.object(scanner, "_get_repo_metadata", AsyncMock(return_value={})),
        patch.object(scanner, "_count_files", return_value={}),
    ):
        await scanner.scan_repository(
            "https://github.com/acme/private.git",
            "main",
            scan_types=["secrets"],
            access_token="scan-token",
        )

    clone.assert_awaited_once_with(
        "https://github.com/acme/private.git", "main", "scan-token"
    )


async def test_clone_uses_credential_isolated_environment_and_no_url_embedding(
    tmp_path,
):
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))
    token = "ghp_scan_secret"
    url = "https://github.com/acme/private.git"

    with patch("services.scanning.scanners.real_scanner.Repo.clone_from") as clone:
        await scanner._clone_repository(url, "main", token)

    args, kwargs = clone.call_args
    assert args[0] == url
    assert "@" not in args[0]
    assert kwargs["branch"] == "main"
    assert kwargs["depth"] == 1
    env = kwargs["env"]
    assert env["GIT_TERMINAL_PROMPT"] == "0"
    assert env["GIT_CONFIG_COUNT"] == "3"
    assert env["GIT_CONFIG_KEY_0"] == "http.followRedirects"
    assert env["GIT_CONFIG_VALUE_0"] == "false"
    assert env["GIT_CONFIG_KEY_1"] == "http.https://github.com/.extraHeader"
    encoded = base64.b64encode(f"{token}:".encode()).decode()
    assert env["GIT_CONFIG_VALUE_1"] == f"Authorization: Basic {encoded}"
    assert env["GIT_CONFIG_KEY_2"] == "credential.helper"
    assert env["GIT_CONFIG_VALUE_2"] == ""
    assert token not in repr(clone.call_args)


async def test_retry_reuses_token_environment_and_passes_token_to_branch_lookup(
    tmp_path,
):
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))
    missing_branch = GitCommandError(
        "git clone",
        128,
        stderr="fatal: Remote branch main not found in upstream origin",
    )
    token = "ghp_scan_secret"

    with (
        patch(
            "services.scanning.scanners.real_scanner.Repo.clone_from",
            side_effect=[missing_branch, None],
        ) as clone,
        patch(
            "services.scanning.scanners.real_scanner.list_remote_branches",
            return_value={
                "default_branch": "master",
                "branches": ["master"],
                "branches_truncated": False,
            },
        ) as lookup,
    ):
        await scanner._clone_repository(
            "https://github.com/acme/private.git", "main", token
        )

    lookup.assert_called_once_with("https://github.com/acme/private.git", token)
    assert clone.call_count == 2
    first_env = clone.call_args_list[0].kwargs["env"]
    second_env = clone.call_args_list[1].kwargs["env"]
    assert second_env == first_env
    assert second_env["GIT_CONFIG_COUNT"] == "3"
    assert clone.call_args_list[1].kwargs["branch"] == "master"
    assert all(
        token not in str(call.args[0]) for call in clone.call_args_list
    )


async def test_clone_rejects_control_characters_in_token_before_git(tmp_path):
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))

    with patch("services.scanning.scanners.real_scanner.Repo.clone_from") as clone:
        with pytest.raises(
            RepoCloneError, match="Repository access token is invalid"
        ):
            await scanner._clone_repository(
                "https://github.com/acme/private.git", "main", "bad\ntoken"
            )

    clone.assert_not_called()
    assert list(tmp_path.iterdir()) == []


async def test_clone_rejects_http_url_with_token_before_git(tmp_path):
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))

    with patch("services.scanning.scanners.real_scanner.Repo.clone_from") as clone:
        with pytest.raises(
            RepoCloneError, match="require an HTTPS clone URL"
        ):
            await scanner._clone_repository(
                "http://github.com/acme/private.git", "main", "secret-token"
            )

    clone.assert_not_called()
    assert list(tmp_path.iterdir()) == []
```

- [ ] **Step 2: Write the failing scan credential/permission tests**

Create `backend/tests/test_scan_credentials.py`:

```python
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import app
from config import settings
from models.report import GitMetadata, ScanStatus
from models.user import User
from routes.dependencies import get_current_user
from routes.webhook import scan_operations
from routes.webhook.schemas import ScanRequest
from services.infrastructure.repository_credentials import (
    INVALID_STORED_TOKEN_MESSAGE,
    RepositoryCredentialError,
    ResolvedCredential,
)
from utils.rate_limit import limiter

SCAN_CREDENTIAL_ERROR = "GitHub reconnection or project token required"


@pytest.fixture(autouse=True)
def _clear_overrides_and_limit():
    limiter.reset()
    yield
    app.dependency_overrides.clear()
    limiter.reset()


def _scan_request(**overrides):
    values = {
        "repository_url": "https://github.com/acme/app.git",
        "branch": "main",
        "project_id": "project-1",
        "scan_types": ["sast"],
    }
    values.update(overrides)
    return ScanRequest(**values)


def _git_metadata():
    return GitMetadata(
        repository_url="https://github.com/acme/app.git",
        branch="main",
        commit_hash="pending",
        commit_message="Manual scan initiated",
        commit_author="Manual Scan",
        event_type="manual_scan",
    )


def _project():
    return SimpleNamespace(
        id="project-1",
        owner_id="owner-1",
        repository=SimpleNamespace(
            url="https://github.com/acme/app.git", access_token=None
        ),
    )


class TestResolveScanCredential:
    async def test_explicit_token_without_project_is_returned(self):
        get_project = AsyncMock()
        with patch.object(scan_operations.Project, "get", new=get_project):
            token = await scan_operations._resolve_scan_credential(
                _scan_request(project_id=None, access_token="  typed-token  ")
            )
        assert token == "typed-token"
        get_project.assert_not_awaited()

    async def test_no_project_and_no_token_returns_none(self):
        with patch.object(
            scan_operations.Project, "get", new=AsyncMock()
        ) as get_project:
            token = await scan_operations._resolve_scan_credential(
                _scan_request(project_id=None, access_token=None)
            )
        assert token is None
        get_project.assert_not_awaited()

    async def test_project_saved_token_is_resolved(self):
        project = _project()
        resolver = AsyncMock(
            return_value=ResolvedCredential(
                token="saved-token", source="saved_token"
            )
        )
        with (
            patch.object(
                scan_operations.Project,
                "get",
                new=AsyncMock(return_value=project),
            ) as get_project,
            patch.object(
                scan_operations,
                "resolve_project_read_credential",
                new=resolver,
            ),
        ):
            token = await scan_operations._resolve_scan_credential(_scan_request())

        assert token == "saved-token"
        get_project.assert_awaited_once_with("project-1")
        resolver.assert_awaited_once_with(project, explicit_token=None)

    async def test_explicit_token_is_forwarded_for_project(self):
        project = _project()
        resolver = AsyncMock(
            return_value=ResolvedCredential(
                token="typed-token", source="explicit_token"
            )
        )
        with (
            patch.object(
                scan_operations.Project,
                "get",
                new=AsyncMock(return_value=project),
            ),
            patch.object(
                scan_operations,
                "resolve_project_read_credential",
                new=resolver,
            ),
        ):
            token = await scan_operations._resolve_scan_credential(
                _scan_request(access_token="  typed-token  ")
            )

        assert token == "typed-token"
        resolver.assert_awaited_once_with(project, explicit_token="typed-token")

    async def test_connection_backed_project_resolves_read_token(self):
        project = _project()
        resolver = AsyncMock(
            return_value=ResolvedCredential(
                token="connection-token", source="github_connection"
            )
        )
        with (
            patch.object(
                scan_operations.Project,
                "get",
                new=AsyncMock(return_value=project),
            ),
            patch.object(
                scan_operations,
                "resolve_project_read_credential",
                new=resolver,
            ),
        ):
            token = await scan_operations._resolve_scan_credential(_scan_request())

        assert token == "connection-token"

    async def test_connection_issue_raises_safe_scan_credential_error(self):
        project = _project()
        resolver = AsyncMock(
            return_value=ResolvedCredential(
                token=None,
                source="github_connection",
                issue="github_reconnect_required",
            )
        )
        with (
            patch.object(
                scan_operations.Project,
                "get",
                new=AsyncMock(return_value=project),
            ),
            patch.object(
                scan_operations,
                "resolve_project_read_credential",
                new=resolver,
            ),
        ):
            with pytest.raises(RepositoryCredentialError) as excinfo:
                await scan_operations._resolve_scan_credential(_scan_request())

        assert str(excinfo.value) == SCAN_CREDENTIAL_ERROR

    async def test_resolver_error_maps_to_safe_scan_credential_error(self):
        project = _project()
        resolver = AsyncMock(
            side_effect=RepositoryCredentialError(INVALID_STORED_TOKEN_MESSAGE)
        )
        with (
            patch.object(
                scan_operations.Project,
                "get",
                new=AsyncMock(return_value=project),
            ),
            patch.object(
                scan_operations,
                "resolve_project_read_credential",
                new=resolver,
            ),
        ):
            with pytest.raises(RepositoryCredentialError) as excinfo:
                await scan_operations._resolve_scan_credential(_scan_request())

        assert str(excinfo.value) == SCAN_CREDENTIAL_ERROR
        assert "decrypted" not in str(excinfo.value)

    async def test_missing_project_falls_back_to_explicit_token(self):
        with patch.object(
            scan_operations.Project, "get", new=AsyncMock(return_value=None)
        ):
            token = await scan_operations._resolve_scan_credential(
                _scan_request(access_token="typed-token")
            )

        assert token == "typed-token"

    async def test_project_lookup_error_falls_back_to_anonymous(self, caplog):
        with patch.object(
            scan_operations.Project,
            "get",
            new=AsyncMock(side_effect=RuntimeError("db ghp_secret")),
        ):
            with caplog.at_level("WARNING"):
                token = await scan_operations._resolve_scan_credential(
                    _scan_request()
                )

        assert token is None
        assert "ghp_secret" not in caplog.text


class TestScanProjectPermission:
    async def test_allows_user_with_scan_permission(self):
        project = _project()
        get_project = AsyncMock(return_value=project)
        check = AsyncMock(return_value=True)
        with (
            patch.object(
                scan_operations.project_service,
                "get_project_by_id",
                new=get_project,
            ),
            patch.object(
                scan_operations.project_service,
                "user_has_permission",
                new=check,
            ),
        ):
            await scan_operations._verify_scan_project_access(
                "project-1", "user-1"
            )

        get_project.assert_awaited_once_with("project-1", "user-1")
        check.assert_awaited_once_with(project, "user-1", "scan")

    async def test_missing_project_returns_404(self):
        with patch.object(
            scan_operations.project_service,
            "get_project_by_id",
            new=AsyncMock(return_value=None),
        ):
            with pytest.raises(HTTPException) as excinfo:
                await scan_operations._verify_scan_project_access(
                    "project-1", "user-1"
                )

        assert excinfo.value.status_code == 404
        assert excinfo.value.detail == "Project not found"

    async def test_scan_permission_denied_returns_403(self):
        with (
            patch.object(
                scan_operations.project_service,
                "get_project_by_id",
                new=AsyncMock(return_value=_project()),
            ),
            patch.object(
                scan_operations.project_service,
                "user_has_permission",
                new=AsyncMock(return_value=False),
            ),
        ):
            with pytest.raises(HTTPException) as excinfo:
                await scan_operations._verify_scan_project_access(
                    "project-1", "user-1"
                )

        assert excinfo.value.status_code == 403
        assert excinfo.value.detail == (
            "You don't have permission to scan this project"
        )

    async def test_project_load_http_exception_passes_through(self):
        check = AsyncMock()
        with (
            patch.object(
                scan_operations.project_service,
                "get_project_by_id",
                new=AsyncMock(
                    side_effect=HTTPException(
                        status_code=403,
                        detail="You don't have access to this project",
                    )
                ),
            ),
            patch.object(
                scan_operations.project_service,
                "user_has_permission",
                new=check,
            ),
        ):
            with pytest.raises(HTTPException) as excinfo:
                await scan_operations._verify_scan_project_access(
                    "project-1", "user-1"
                )

        assert excinfo.value.status_code == 403
        assert excinfo.value.detail == "You don't have access to this project"
        check.assert_not_awaited()

    async def test_no_project_id_skips_checks(self):
        get_project = AsyncMock()
        check = AsyncMock()
        with (
            patch.object(
                scan_operations.project_service,
                "get_project_by_id",
                new=get_project,
            ),
            patch.object(
                scan_operations.project_service,
                "user_has_permission",
                new=check,
            ),
        ):
            await scan_operations._verify_scan_project_access(None, "user-1")

        get_project.assert_not_awaited()
        check.assert_not_awaited()

    def test_submit_scan_preserves_http_exception(self):
        app.dependency_overrides.clear()
        user = MagicMock(spec=User)
        user.id = "user-1"
        user.username = "tester"

        async def _override():
            return user

        app.dependency_overrides[get_current_user] = _override
        denied = AsyncMock(
            side_effect=HTTPException(status_code=403, detail="No scan access")
        )
        with patch.object(
            scan_operations, "_verify_scan_project_access", new=denied
        ):
            response = TestClient(app).post(
                "/api/webhook/scan",
                json={
                    "repository_url": "https://github.com/acme/app.git",
                    "branch": "main",
                    "scan_types": ["sast"],
                    "project_id": "project-1",
                },
            )

        assert response.status_code == 403
        assert response.json()["detail"] == "No scan access"


class _ReportQuery:
    def __init__(self, report, updates):
        self.report = report
        self.updates = updates

    def __await__(self):
        async def _resolve():
            return self.report

        return _resolve().__await__()

    async def update(self, payload, *_args, **_kwargs):
        self.updates.append(payload)
        return None


def _minimal_scan_result():
    return {
        "total_findings": 0,
        "findings_by_severity": {
            "critical": 0,
            "high": 0,
            "medium": 0,
            "low": 0,
            "info": 0,
        },
        "detailed_findings": [],
        "repository_metadata": {},
        "scan_metadata": {
            "scan_types": ["sast"],
            "requested_scan_types": ["sast"],
            "unsupported_scan_types": [],
            "failed_stages": [],
            "tools_used": ["bandit"],
            "scanned_files": {},
        },
    }


async def _run_process_scan(scanner, credential):
    report = MagicMock()
    report.user_id = "user-1"
    updates = []
    scan_report_cls = MagicMock()
    scan_report_cls.find_one = MagicMock(
        side_effect=lambda *_args: _ReportQuery(report, updates)
    )
    ws = MagicMock()
    ws.notify_scan_started = AsyncMock()
    ws.notify_scan_progress = AsyncMock()
    ws.notify_scan_completed = AsyncMock()
    ws.notify_scan_failed = AsyncMock()
    ws.notify_critical_vulnerability = AsyncMock()
    project_service = MagicMock()
    project_service.update_project_from_scan = AsyncMock(return_value=None)
    notification_service = MagicMock()
    notification_service.send_scan_completed = AsyncMock()
    if isinstance(credential, BaseException):
        credential_mock = AsyncMock(side_effect=credential)
    else:
        credential_mock = AsyncMock(return_value=credential)

    with (
        patch.object(
            scan_operations, "get_security_scanner", return_value=scanner
        ),
        patch.object(scan_operations, "ScanReport", scan_report_cls),
        patch.object(scan_operations, "ws_manager", ws),
        patch.object(scan_operations, "project_service", project_service),
        patch.object(
            scan_operations,
            "_resolve_scan_credential",
            new=credential_mock,
        ),
        patch.object(scan_operations, "enrich_detailed_findings", AsyncMock()),
        patch.object(scan_operations, "schedule_post_scan_ai"),
        patch.object(scan_operations, "SecretHistoryService"),
        patch.object(
            scan_operations.ServiceRegistry,
            "get_threat_intelligence",
            return_value=None,
        ),
        patch(
            "services.compliance.compliance_analyzer.ComplianceAnalysisService"
        ) as compliance_cls,
        patch(
            "services.notifications.notification_service.NotificationService",
            return_value=notification_service,
        ),
        patch.object(settings, "use_mock_scanners", True),
    ):
        compliance_cls.return_value.analyze_scan_for_compliance = AsyncMock(
            return_value=None
        )
        result = await scan_operations.process_real_scan(
            "scan-credential-test", _scan_request(), _git_metadata()
        )
    return result, updates, ws


class TestProcessRealScanCredentials:
    async def test_forwards_resolved_token_and_never_persists_it(self):
        scanner = MagicMock()
        scanner.scan_repository = AsyncMock(
            return_value=_minimal_scan_result()
        )
        token = "ghp_scan_secret"

        result, updates, ws = await _run_process_scan(scanner, token)

        assert result == "completed"
        kwargs = scanner.scan_repository.await_args.kwargs
        assert kwargs["access_token"] == token
        assert kwargs["scan_types"] == ["sast"]
        assert token not in repr(updates)
        assert any(
            isinstance(update, dict)
            and update.get("$set", {}).get("status") == ScanStatus.COMPLETED
            for update in updates
        )
        ws.notify_scan_completed.assert_awaited_once()

    async def test_omits_token_kwarg_for_anonymous_scan(self):
        scanner = MagicMock()
        scanner.scan_repository = AsyncMock(
            return_value=_minimal_scan_result()
        )

        result, _updates, _ws = await _run_process_scan(scanner, None)

        assert result == "completed"
        kwargs = scanner.scan_repository.await_args.kwargs
        assert "access_token" not in kwargs

    async def test_maps_credential_error_to_clear_safe_failure(self):
        scanner = MagicMock()
        scanner.scan_repository = AsyncMock()

        result, updates, ws = await _run_process_scan(
            scanner, RepositoryCredentialError(SCAN_CREDENTIAL_ERROR)
        )

        assert result == "failed"
        scanner.scan_repository.assert_not_awaited()
        assert updates[-1]["$set"]["status"] == ScanStatus.FAILED
        assert updates[-1]["$set"]["error_message"] == SCAN_CREDENTIAL_ERROR
        assert SCAN_CREDENTIAL_ERROR not in repr(updates[:-1])
        failed = ws.notify_scan_failed.await_args
        assert failed.args[2] == SCAN_CREDENTIAL_ERROR
```

- [ ] **Step 3: Update existing scanner tests**

In `backend/tests/test_real_scanner_paths.py`, change line 72 to:

```python
    lookup.assert_called_once_with("https://github.com/lirantal/daloradius", None)
```

In `backend/tests/test_mock_scanner.py`, append inside `TestMockScanner`:

```python
    async def test_ignores_access_token_without_changing_or_echoing_results(self):
        scanner = MockSecurityScanner()
        token = "ghp_mock_secret"
        baseline = await scanner.scan_repository(
            "https://github.com/onyx-e2e/demo-app.git", "main"
        )

        result = await scanner.scan_repository(
            "https://github.com/onyx-e2e/demo-app.git",
            "main",
            access_token=token,
        )

        assert result == baseline
        assert token not in repr(result)
```

- [ ] **Step 4: Run the new tests and confirm failure**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_real_scanner_credentials.py tests/test_scan_credentials.py -v --no-header`

Expected: scanner tests fail because `_clone_repository` does not accept the credential and scanners do not pass clone env/token; scan tests fail because `_resolve_scan_credential`/`_verify_scan_project_access` do not exist or return the wrong behavior.

- [ ] **Step 5: Implement credential-isolated scanner cloning**

In `backend/services/scanning/scanners/real_scanner.py`:
- Change the import to:

```python
from utils.repo_clone import GitRepoCloner, validate_repo_url
```

- Add `access_token: Optional[str] = None` to `scan_repository` after `scan_types`, document that it is forwarded only to clone/branch lookup, and change the clone call to:

```python
            repo_path = await self._clone_repository(
                repository_url, branch, access_token
            )
```

- Replace `_clone_repository_sync` with:

```python
    def _clone_repository_sync(
        self,
        repository_url: str,
        branch: str,
        clone_path: str,
        access_token: Optional[str] = None,
    ) -> str:
        """Synchronous clone operation to run in thread pool"""
        try:
            clone_env = GitRepoCloner._clone_environment(
                repository_url, access_token, follow_redirects=False
            )
            logger.info(f"?? Cloning repository to {clone_path}")
            Repo.clone_from(
                repository_url,
                clone_path,
                branch=branch,
                depth=1,
                env=clone_env,
            )
            logger.info("? Repository cloned successfully")
            return clone_path
        except Exception as e:
            if self._is_missing_branch_error(e):
                try:
                    detected = list_remote_branches(
                        repository_url, access_token
                    )
                except Exception as lookup_error:
                    logger.warning(
                        "Could not detect default branch after clone failure: %s",
                        scrub_text(str(lookup_error), limit=300),
                    )
                else:
                    default_branch = detected.get("default_branch")
                    if default_branch and default_branch != branch:
                        logger.warning(
                            "Configured branch %s not found; retrying with default branch %s",
                            scrub_text(branch, limit=100),
                            scrub_text(default_branch, limit=100),
                        )
                        shutil.rmtree(clone_path, ignore_errors=True)
                        os.makedirs(clone_path, exist_ok=True)
                        try:
                            Repo.clone_from(
                                repository_url,
                                clone_path,
                                branch=default_branch,
                                depth=1,
                                env=clone_env,
                            )
                            logger.info(
                                "? Repository cloned successfully using default branch"
                            )
                            return clone_path
                        except Exception as retry_error:
                            logger.error(
                                "Failed to clone repository using default branch: %s",
                                scrub_text(str(retry_error), limit=500),
                            )
                            raise
            logger.error(
                "Failed to clone repository: %s", scrub_text(str(e), limit=500)
            )
            raise
```

- Update `_clone_repository` to accept and forward the token:

```python
    async def _clone_repository(
        self,
        repository_url: str,
        branch: str,
        access_token: Optional[str] = None,
    ) -> str:
        """Clone repository to temporary directory (non-blocking)"""
        validate_repo_url(repository_url)
        # Use a constant prefix. The repository name comes from user input,
        # and deriving a temp-directory name from it makes all later uses of
        # the clone path look like path injection.
        clone_path = tempfile.mkdtemp(prefix="onyx_repo_", dir=self.temp_dir)

        # Run blocking git clone in thread pool to avoid blocking event loop
        loop = asyncio.get_event_loop()
        try:
            return await loop.run_in_executor(
                _executor,
                self._clone_repository_sync,
                repository_url,
                branch,
                clone_path,
                access_token,
            )
        except Exception:
            await self._cleanup(clone_path)
            raise
```

The initial clone and default-branch retry both pass the same credential-isolated `env`; the token is never placed in the URL or argv, control characters and HTTP URLs with tokens fail before git runs, and redirects remain disabled.

In `backend/services/scanning/scanners/mock_scanner.py`, add the ignored parameter to `scan_repository`:

```python
    async def scan_repository(
        self,
        repository_url: str,
        branch: str = "main",
        scan_types: Optional[List[str]] = None,
        access_token: Optional[str] = None,
    ) -> Dict[str, Any]:
```

- [ ] **Step 6: Implement scan permission and credential resolution**

In `backend/routes/webhook/scan_operations.py`:
- Add imports:

```python
from services.infrastructure.repository_credentials import (
    RepositoryCredentialError,
    resolve_project_read_credential,
)
```

- Add helpers after `_project_scan_timeout`:

```python
_SCAN_CREDENTIAL_ERROR = "GitHub reconnection or project token required"


async def _verify_scan_project_access(
    project_id: Optional[str], user_id: str
) -> None:
    """Require project visibility and scan permission for project scans."""
    if not project_id:
        return
    project = await project_service.get_project_by_id(project_id, user_id)
    if project is None:
        raise HTTPException(
            status_code=404,
            detail="Project not found",
        )
    if not await project_service.user_has_permission(
        project, user_id, "scan"
    ):
        raise HTTPException(
            status_code=403,
            detail="You don't have permission to scan this project",
        )


async def _resolve_scan_credential(
    scan_request: ScanRequest,
) -> Optional[str]:
    """Resolve a read credential for scanning without persisting it."""
    explicit_token = (scan_request.access_token or "").strip() or None
    if not scan_request.project_id:
        return explicit_token
    try:
        project = await Project.get(scan_request.project_id)
    except Exception as exc:
        logger.warning(
            "Could not load project %s for scan credential: %s",
            scan_request.project_id,
            type(exc).__name__,
        )
        return explicit_token
    if not project:
        return explicit_token
    try:
        resolved = await resolve_project_read_credential(
            project, explicit_token=explicit_token
        )
    except RepositoryCredentialError:
        raise RepositoryCredentialError(_SCAN_CREDENTIAL_ERROR) from None
    if resolved.issue or (
        resolved.source == "github_connection" and not resolved.token
    ):
        raise RepositoryCredentialError(_SCAN_CREDENTIAL_ERROR)
    return resolved.token
```

- In `submit_scan`, after `user_id = str(current_user.id)` add:

```python
        await _verify_scan_project_access(scan_request.project_id, user_id)
```

- Add an `HTTPException` pass-through before the outer generic catch in `submit_scan`:

```python
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "Failed to submit scan: %s", scrub_text(str(e), limit=500)
        )
```

- In `process_real_scan`, after the cancellation check that follows `scanner = get_security_scanner()`, add:

```python
        resolved_token = await _resolve_scan_credential(scan_request)
```

- Replace the scan invocation with:

```python
        scan_kwargs = {"scan_types": list(scan_request.scan_types or [])}
        if resolved_token:
            scan_kwargs["access_token"] = resolved_token
        scan_results = await _scan_with_timeout(
            scanner,
            str(scan_request.repository_url),
            scan_request.branch,
            timeout_seconds,
            **scan_kwargs,
        )
```

- In the `process_real_scan` exception block, add before the timeout check:

```python
        if isinstance(e, RepositoryCredentialError):
            user_error = _SCAN_CREDENTIAL_ERROR
        elif error_str.startswith("Scan timed out"):
```

The resolved token exists only as a local argument to the scanner clone; it is not added to `ScanReport`, metadata, logs, or the submission response.

- [ ] **Step 7: Run the targeted tests and confirm pass**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_real_scanner_credentials.py tests/test_scan_credentials.py tests/test_real_scanner_paths.py tests/test_mock_scanner.py -v --no-header`

Expected: 60 passed (5 scanner credential tests, 18 scan credential/permission/process tests, 16 real scanner path tests, 21 mock scanner tests).

- [ ] **Step 8: Commit**

```powershell
git add backend/routes/webhook/scan_operations.py backend/services/scanning/scanners/real_scanner.py backend/services/scanning/scanners/mock_scanner.py backend/tests/test_real_scanner_credentials.py backend/tests/test_scan_credentials.py backend/tests/test_real_scanner_paths.py backend/tests/test_mock_scanner.py
git commit -m "feat: pass resolved read credentials into repository scans"
```

---

### Task 13: Route auto-fix and gate writes through the shared project-token resolver

**Files:**
- Modify: `backend/services/scm/auto_fix_service.py`
- Modify: `backend/services/ai/fix_runner.py`
- Modify: `backend/services/gate/service.py`
- Create: `backend/tests/test_write_path_credentials.py`
- Modify: `backend/tests/test_auto_fix_service.py`
- Modify: `backend/tests/test_fix_runner.py`
- Modify: `backend/tests/test_gate_service.py`

**Interfaces:**
- Consumes: Task 6 `resolve_project_write_credential(project) -> ResolvedCredential`, `RepositoryCredentialError`, `WRITE_READ_ONLY_MESSAGE`, `INVALID_STORED_TOKEN_MESSAGE`; existing `GitRepoCloner._clone_environment(repo_url, token, follow_redirects=False)`; Task 12 `RealSecurityScanner.scan_repository(..., access_token=None)`.
- Produces:
  - `AutoFixService._resolve_token(scan_report) -> Optional[str]` keeps the report/project URL match and project lookup fallback, resolves saved tokens only through `resolve_project_write_credential`, and maps `RepositoryCredentialError` to `AutoFixError(str(exc))` so the exact read-only and update-token messages reach callers.
  - `AutoFixService._clone_repo(repo_url, branch, token)` and `_push_branch(local_path, branch_name, token, repo_url)` pass `GitRepoCloner._clone_environment(repo_url, token, follow_redirects=False)` as git `env` and never embed credentials in URLs or argv. Clone maps `RepoCloneError` to `AutoFixError(str(exc))` after removing the temporary directory; git command failures keep the existing generic messages.
  - `verify_fix(*, repo_url, branch, finding, token=None)` forwards `access_token=token` to the scanner only when a token exists; `_open_pr` passes its already-resolved write token to the re-scan.
  - `execute_gate_run` non-GitHub-App API runs resolve `Project.get(run.project_id)` through `resolve_project_write_credential`; connection-backed or undecryptable project credentials fail the run with the safe resolver message before any clone. GitHub App execution (`github_execution`) continues to use `_github_installation_token(run)` unchanged.

- [ ] **Step 1: Write the failing write-path credential tests**

Create `backend/tests/test_write_path_credentials.py`:

```python
"""Write paths resolve shared project tokens and keep them out of URLs/argv."""
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from models.project import CredentialSource
from models.report import GitMetadata
from services.infrastructure.repository_credentials import (
    INVALID_STORED_TOKEN_MESSAGE,
    WRITE_READ_ONLY_MESSAGE,
    ResolvedCredential,
)
from services.scm import auto_fix_service as auto_fix_module
from services.scm.auto_fix_service import AutoFixError, AutoFixService


def _scan_report(
    project_id="proj-1",
    repo_url="https://github.com/owner/test-repo",
):
    return SimpleNamespace(
        project_id=project_id,
        git_metadata=GitMetadata(
            repository_url=repo_url,
            branch="main",
            commit_hash="abc123",
            event_type="push",
        ),
    )


def _project(
    url="https://github.com/owner/test-repo",
    token=None,
    source="token",
):
    return SimpleNamespace(
        repository=SimpleNamespace(
            url=url,
            access_token=token,
            credential_source=CredentialSource(source),
        ),
    )


class TestAutoFixWriteCredential:
    async def test_uses_shared_write_resolver_for_project_token(self):
        project = _project(token="project-token")
        resolver = AsyncMock(
            return_value=ResolvedCredential(
                token="project-token", source="saved_token"
            )
        )
        with (
            patch.object(
                auto_fix_module.Project,
                "find_one",
                AsyncMock(return_value=project),
            ) as lookup,
            patch.object(
                auto_fix_module,
                "resolve_project_write_credential",
                new=resolver,
            ),
        ):
            token = await AutoFixService()._resolve_token(_scan_report())

        assert token == "project-token"
        lookup.assert_awaited_once_with({"project_id": "proj-1"})
        resolver.assert_awaited_once_with(project)

    async def test_rejects_connection_backed_project_with_read_only_message(self):
        project = _project(token=None, source="github_connection")
        with patch.object(
            auto_fix_module.Project,
            "find_one",
            AsyncMock(return_value=project),
        ):
            with pytest.raises(AutoFixError) as excinfo:
                await AutoFixService()._resolve_token(_scan_report())

        assert str(excinfo.value) == WRITE_READ_ONLY_MESSAGE

    async def test_rejects_undecryptable_saved_token_without_ciphertext(
        self,
    ):
        ciphertext = "enc:v1:not-a-valid-fernet-token"
        project = _project(token=ciphertext, source="token")
        with patch.object(
            auto_fix_module.Project,
            "find_one",
            AsyncMock(return_value=project),
        ):
            with pytest.raises(AutoFixError) as excinfo:
                await AutoFixService()._resolve_token(_scan_report())

        assert str(excinfo.value) == INVALID_STORED_TOKEN_MESSAGE
        assert "not-a-valid-fernet-token" not in str(excinfo.value)

    def test_clone_rejects_http_url_with_token_and_cleans_temp_dir(
        self, tmp_path, caplog
    ):
        service = AutoFixService()
        local_path = tmp_path / "clone"
        local_path.mkdir()
        token = "ghp_secret_write_token"
        with (
            patch("git.Repo.clone_from") as clone,
            patch.object(
                auto_fix_module.tempfile,
                "mkdtemp",
                return_value=str(local_path),
            ),
            caplog.at_level(logging.WARNING),
        ):
            with pytest.raises(AutoFixError) as excinfo:
                service._clone_repo(
                    "http://github.com/owner/repo.git", "main", token
                )

        assert str(excinfo.value) == (
            "Repository access tokens require an HTTPS clone URL"
        )
        clone.assert_not_called()
        assert not local_path.exists()
        assert token not in caplog.text
```

- [ ] **Step 2: Run the new tests and confirm failure**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_write_path_credentials.py -v --no-header`

Expected: failures because `auto_fix_service` does not export/call `resolve_project_write_credential`, `_resolve_token` returns raw `access_token`, and `_clone_repo` embeds tokens in clone URLs instead of rejecting HTTP or using env isolation.

- [ ] **Step 3: Update existing write-path tests**

In `backend/tests/test_auto_fix_service.py`:
- Add imports:

```python
import base64
from types import SimpleNamespace

from models.project import CredentialSource
```

- Replace `TestResolveToken._project` with:

```python
    @staticmethod
    def _project(url, token):
        return SimpleNamespace(
            repository=SimpleNamespace(
                url=url,
                access_token=token,
                credential_source=CredentialSource.TOKEN,
            )
        )
```

- Replace `test_clone_injects_token_for_https` with:

```python
    def test_clone_injects_token_for_https(self, service, tmp_path):
        clone = MagicMock()
        local_path = str(tmp_path / "clone")
        with (
            patch("git.Repo.clone_from", clone),
            patch(
                "services.scm.auto_fix_service.tempfile.mkdtemp",
                return_value=local_path,
            ),
        ):
            result = service._clone_repo(
                "https://github.com/owner/repo.git", "main", "ghp_token"
            )

        assert result == local_path
        args, kwargs = clone.call_args
        assert args == ("https://github.com/owner/repo.git", local_path)
        assert kwargs["branch"] == "main"
        assert kwargs["depth"] == 1
        env = kwargs["env"]
        assert env["GIT_TERMINAL_PROMPT"] == "0"
        assert env["GIT_CONFIG_COUNT"] == "3"
        assert env["GIT_CONFIG_KEY_0"] == "http.followRedirects"
        assert env["GIT_CONFIG_VALUE_0"] == "false"
        encoded = base64.b64encode(b"ghp_token:").decode()
        assert env["GIT_CONFIG_KEY_1"] == (
            "http.https://github.com/.extraHeader"
        )
        assert env["GIT_CONFIG_VALUE_1"] == f"Authorization: Basic {encoded}"
        assert env["GIT_CONFIG_KEY_2"] == "credential.helper"
        assert env["GIT_CONFIG_VALUE_2"] == ""
        assert "ghp_token" not in repr(clone.call_args)
```

- Replace `test_clone_does_not_rewrite_non_http_urls` with:

```python
    @pytest.mark.parametrize(
        "url",
        [
            "ssh://git@github.com/owner/repo.git",
            "git@github.com:owner/repo.git",
        ],
    )
    def test_clone_does_not_rewrite_non_http_urls(self, service, tmp_path, url):
        clone = MagicMock()
        local_path = str(tmp_path / "clone")
        with (
            patch("git.Repo.clone_from", clone),
            patch(
                "services.scm.auto_fix_service.tempfile.mkdtemp",
                return_value=local_path,
            ),
        ):
            service._clone_repo(url, "main", "ghp_token")

        args, kwargs = clone.call_args
        assert args == (url, local_path)
        assert kwargs["branch"] == "main"
        assert kwargs["depth"] == 1
        assert kwargs["env"] == {
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "http.followRedirects",
            "GIT_CONFIG_VALUE_0": "false",
        }
        assert "ghp_token" not in repr(clone.call_args)
```

- Replace `test_push_injects_token_only_for_https` with:

```python
    def test_push_injects_token_only_for_https(self, service):
        repo = MagicMock()
        with patch("git.Repo", return_value=repo):
            service._push_branch(
                "tmp",
                "branch",
                "ghp_token",
                "https://github.com/owner/repo.git",
            )
        push = repo.remote.return_value.push
        kwargs = push.call_args.kwargs
        assert kwargs["refspec"] == "branch:branch"
        assert kwargs["push_url"] == "https://github.com/owner/repo.git"
        env = kwargs["env"]
        assert env["GIT_TERMINAL_PROMPT"] == "0"
        assert env["GIT_CONFIG_COUNT"] == "3"
        assert env["GIT_CONFIG_KEY_0"] == "http.followRedirects"
        assert env["GIT_CONFIG_VALUE_0"] == "false"
        encoded = base64.b64encode(b"ghp_token:").decode()
        assert env["GIT_CONFIG_VALUE_1"] == f"Authorization: Basic {encoded}"
        assert "ghp_token" not in repr(push.call_args)

        repo = MagicMock()
        with patch("git.Repo", return_value=repo):
            service._push_branch(
                "tmp",
                "branch",
                "ghp_token",
                "ssh://git@github.com/owner/repo.git",
            )
        push = repo.remote.return_value.push
        kwargs = push.call_args.kwargs
        assert kwargs["refspec"] == "branch:branch"
        assert kwargs["push_url"] == "ssh://git@github.com/owner/repo.git"
        assert kwargs["env"] == {
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "http.followRedirects",
            "GIT_CONFIG_VALUE_0": "false",
        }
        assert "ghp_token" not in repr(push.call_args)
```

In `backend/tests/test_fix_runner.py`:
- Add after `test_verify_fix_scanner_error_returns_unknown`:

```python
async def test_verify_fix_forwards_write_access_token(finding):
    scanner = MagicMock()
    scanner.scan_repository = AsyncMock(
        return_value={"total_findings": 0, "detailed_findings": []}
    )
    with patch(
        "services.scanning.scanners.real_scanner.RealSecurityScanner",
        return_value=scanner,
    ):
        v = await verify_fix(
            repo_url="https://github.com/o/r",
            branch="onyx-auto-fix/b",
            finding=finding,
            token="ghp_rescan",
        )
    assert v["verified"] is True
    scanner.scan_repository.assert_awaited_once_with(
        "https://github.com/o/r",
        branch="onyx-auto-fix/b",
        access_token="ghp_rescan",
    )
```

- In `test_open_pr_records_verification_and_status`, after the `assert result.verification["verified"] is True` line, add:

```python
    assert scanner.scan_repository.await_args.kwargs["access_token"] == "tok"
```

In `backend/tests/test_gate_service.py`:
- Add imports:

```python
from models.project import CredentialSource
from services.infrastructure.repository_credentials import (
    INVALID_STORED_TOKEN_MESSAGE,
    WRITE_READ_ONLY_MESSAGE,
)
```

- Replace `_project` with:

```python
def _project(project_id="project-1", token="ghp_secret", source="token"):
    project = MagicMock()
    project.id = project_id
    project.repository.url = "https://github.com/acme/app.git"
    project.repository.access_token = token
    project.repository.credential_source = CredentialSource(source)
    project.repository.effective_credential_source = lambda: CredentialSource(
        source
    )
    return project
```

- In `TestExecuteGateRun._patch_execution`, add `project=None` parameter and replace the `service.Project.get` patch with:

```python
        monkeypatch.setattr(
            service.Project,
            "get",
            AsyncMock(return_value=project or _project()),
        )
```

- Add after `test_clone_failure_records_error`:

```python
    async def test_connection_backed_project_rejected_before_clone(
        self, monkeypatch, saved_runs
    ):
        run = _run()
        cloner = FakeCloner()
        self._patch_execution(
            monkeypatch,
            run,
            cloner,
            [_outcome(), _outcome()],
            project=_project(source="github_connection", token=None),
        )

        await service.execute_gate_run("gate-1")

        assert run.status == GateStatus.ERROR
        assert run.decision == GateDecision.ERROR
        assert run.error_message == WRITE_READ_ONLY_MESSAGE
        assert cloner.calls == []
        assert service.run_gate_scan.await_count == 0
        assert saved_runs[-1] is run

    async def test_undecryptable_project_token_rejected_before_clone(
        self, monkeypatch, saved_runs
    ):
        run = _run()
        cloner = FakeCloner()
        ciphertext = "enc:v1:not-a-valid-fernet-token"
        self._patch_execution(
            monkeypatch,
            run,
            cloner,
            [_outcome(), _outcome()],
            project=_project(source="token", token=ciphertext),
        )

        await service.execute_gate_run("gate-1")

        assert run.status == GateStatus.ERROR
        assert run.decision == GateDecision.ERROR
        assert run.error_message == INVALID_STORED_TOKEN_MESSAGE
        assert "not-a-valid-fernet-token" not in run.error_message
        assert cloner.calls == []
        assert service.run_gate_scan.await_count == 0
```

- [ ] **Step 4: Implement shared write resolution and env-isolated git operations**

In `backend/services/scm/auto_fix_service.py`:
- Update imports:

```python
from services.infrastructure.repository_credentials import (
    RepositoryCredentialError,
    resolve_project_write_credential,
)
from utils.repo_clone import GitRepoCloner, RepoCloneError, validate_repo_url
```

- Replace the final return in `_resolve_token` with:

```python
        try:
            resolved = await resolve_project_write_credential(project)
        except RepositoryCredentialError as exc:
            raise AutoFixError(str(exc)) from None
        return resolved.token or None
```

- Replace `_clone_repo` with:

```python
    def _clone_repo(self, repo_url: str, branch: str, token: Optional[str]) -> str:
        from git import Repo
        from git.exc import GitCommandError

        validate_repo_url(repo_url)
        local_path = tempfile.mkdtemp(prefix="onyx-autofix-")
        try:
            clone_env = GitRepoCloner._clone_environment(
                repo_url, token, follow_redirects=False
            )
            Repo.clone_from(
                repo_url,
                local_path,
                branch=branch,
                depth=1,
                env=clone_env,
            )
            return local_path
        except (GitCommandError, RepoCloneError) as e:
            if os.path.exists(local_path):
                import shutil

                shutil.rmtree(local_path, ignore_errors=True)
            logger.warning("Git clone failed: %s", scrub_text(str(e), limit=500))
            if isinstance(e, RepoCloneError):
                raise AutoFixError(str(e)) from None
            raise AutoFixError(
                "Git clone failed - check repository access and try again"
            ) from None
```

- Replace `_push_branch` with:

```python
    def _push_branch(
        self,
        local_path: str,
        branch_name: str,
        token: Optional[str],
        repo_url: str,
    ):
        from git import Repo
        from git.exc import GitCommandError

        repo = Repo(local_path)
        origin = repo.remote(name="origin")

        try:
            push_env = GitRepoCloner._clone_environment(
                repo_url, token, follow_redirects=False
            )
            origin.push(
                refspec=f"{branch_name}:{branch_name}",
                push_url=repo_url,
                env=push_env,
            )
        except (GitCommandError, RepoCloneError) as e:
            logger.warning("Git push failed: %s", scrub_text(str(e), limit=500))
            raise AutoFixError(
                "Git push failed - check repository access and try again"
            ) from None
```

In `backend/services/ai/fix_runner.py`:
- Replace `verify_fix` with:

```python
async def verify_fix(
    *,
    repo_url: str,
    branch: str,
    finding: VulnerabilityFinding,
    token: Optional[str] = None,
) -> Dict[str, Any]:
    """Re-scan the fix branch; the agent never grades its own work (spec 4.3.3)."""
    from services.ai.gateway import _scrub
    from services.scanning.scanners.real_scanner import RealSecurityScanner

    scanner = RealSecurityScanner()
    try:
        scan_kwargs: Dict[str, Any] = {"branch": branch}
        if token:
            scan_kwargs["access_token"] = token
        result = await scanner.scan_repository(repo_url, **scan_kwargs)
    except Exception as e:
        return {"verified": None, "error": _scrub(e, 200)}
```

- In `_open_pr`, replace the `verify_fix` call with:

```python
    verification = await verify_fix(
        repo_url=repo_url,
        branch=branch_name,
        finding=finding,
        token=token,
    )
```

In `backend/services/gate/service.py`:
- Add import:

```python
from services.infrastructure.repository_credentials import (
    resolve_project_write_credential,
)
```

- Replace the non-GitHub-App credential lookup in `execute_gate_run` (`project = await Project.get(run.project_id)` through `token = (...)`) with:

```python
        else:
            try:
                project = await Project.get(run.project_id)
            except Exception:
                project = None
            token = None
            if project is not None:
                resolved = await resolve_project_write_credential(project)
                token = resolved.token
```

- [ ] **Step 5: Run the targeted tests and confirm pass**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_write_path_credentials.py tests/test_auto_fix_service.py tests/test_fix_runner.py tests/test_gate_service.py -v --no-header`

Expected: 151 passed (4 write-path credential tests, 32 auto-fix service tests, 70 fix runner tests, 45 gate service tests).

- [ ] **Step 6: Commit**

```powershell
git add backend/services/scm/auto_fix_service.py backend/services/ai/fix_runner.py backend/services/gate/service.py backend/tests/test_write_path_credentials.py backend/tests/test_auto_fix_service.py backend/tests/test_fix_runner.py backend/tests/test_gate_service.py
git commit -m "feat: resolve project tokens for auto-fix and gate writes"
```

---

### Task 14: Idempotent plaintext project-token encryption migration script

**Files:**
- Create: `backend/scripts/encrypt_project_tokens.py`
- Create: `backend/tests/test_encrypt_project_tokens_script.py`

**Interfaces:**
- Consumes: Task 1 `ENCRYPTED_SECRET_PREFIX`, `encrypt_secret`; Task 2 `CredentialSource.TOKEN` value (`"token"`); existing `pymongo.MongoClient`, `MONGODB_URI`, `DATABASE_NAME`.
- Produces:
  - `migrate_plaintext_tokens(collection, *, apply: bool, encrypt: Optional[Callable[[str], Optional[str]]] = None) -> Dict[str, int]` scanning `repository.access_token` only, returning counts `scanned`, `plaintext`, `encrypted`, `already_encrypted`, `without_token`, `conflicts`.
  - Apply mode encrypts plaintext values and sets `repository.credential_source = "token"` in one conditional `update_one` guarded by the original `_id` and token value; stale updates count as conflicts and are left for a safe re-run.
  - CLI: default dry-run; `--apply` writes; `--dry-run` explicitly reports; requires `MONGODB_URI` (not a placeholder) and `DATABASE_NAME`; prints only aggregate counts and safe error categories, never token values, ciphertext, or connection URIs.

- [ ] **Step 1: Write the failing script tests**

Create `backend/tests/test_encrypt_project_tokens_script.py`:

```python
"""Safety and idempotency tests for the project token encryption script."""
import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "encrypt_project_tokens.py"
)


def _load_script():
    spec = importlib.util.spec_from_file_location(
        "encrypt_project_tokens_under_test", SCRIPT
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeResult:
    def __init__(self, modified_count):
        self.modified_count = modified_count


class FakeCollection:
    def __init__(self, documents, *, force_conflict=False):
        self.documents = [
            {"_id": doc["_id"], "repository": dict(doc.get("repository") or {})}
            for doc in documents
        ]
        self.force_conflict = force_conflict
        self.updates = []

    def find(self, query, projection=None):
        return [dict(doc) for doc in self.documents]

    def update_one(self, filter_doc, update_doc):
        self.updates.append((filter_doc, update_doc))
        if self.force_conflict:
            return FakeResult(0)
        for doc in self.documents:
            repo = doc.get("repository") or {}
            if (
                doc["_id"] == filter_doc["_id"]
                and repo.get("access_token")
                == filter_doc["repository.access_token"]
            ):
                fields = update_doc["$set"]
                doc["repository"]["access_token"] = fields[
                    "repository.access_token"
                ]
                doc["repository"]["credential_source"] = fields[
                    "repository.credential_source"
                ]
                return FakeResult(1)
        return FakeResult(0)


def test_dry_run_counts_plaintext_without_writing_or_printing_secret():
    script = _load_script()
    collection = FakeCollection(
        [
            {
                "_id": "p1",
                "repository": {"access_token": "ghp_plaintext_secret"},
            },
            {
                "_id": "p2",
                "repository": {"access_token": "enc:v1:already-encrypted"},
            },
            {"_id": "p3", "repository": {"access_token": None}},
            {"_id": "p4", "repository": {"credential_source": "none"}},
        ]
    )

    counts = script.migrate_plaintext_tokens(collection, apply=False)

    assert counts == {
        "scanned": 4,
        "plaintext": 1,
        "encrypted": 0,
        "already_encrypted": 1,
        "without_token": 2,
        "conflicts": 0,
    }
    assert collection.updates == []
    assert "ghp_plaintext_secret" not in repr(counts)


def test_apply_encrypts_plaintext_and_sets_token_source():
    from utils.secret_storage import decrypt_secret

    script = _load_script()
    collection = FakeCollection(
        [
            {
                "_id": "p1",
                "repository": {"access_token": "ghp_plaintext_secret"},
            }
        ]
    )

    counts = script.migrate_plaintext_tokens(collection, apply=True)

    assert counts["encrypted"] == 1
    assert counts["conflicts"] == 0
    stored = collection.documents[0]["repository"]
    assert stored["access_token"].startswith("enc:v1:")
    assert "ghp_plaintext_secret" not in stored["access_token"]
    assert stored["credential_source"] == "token"
    assert decrypt_secret(stored["access_token"]) == "ghp_plaintext_secret"


def test_second_run_is_idempotent():
    script = _load_script()
    collection = FakeCollection(
        [
            {
                "_id": "p1",
                "repository": {"access_token": "ghp_plaintext_secret"},
            }
        ]
    )

    first = script.migrate_plaintext_tokens(collection, apply=True)
    second = script.migrate_plaintext_tokens(collection, apply=True)

    assert first["encrypted"] == 1
    assert second == {
        "scanned": 1,
        "plaintext": 0,
        "encrypted": 0,
        "already_encrypted": 1,
        "without_token": 0,
        "conflicts": 0,
    }
    assert len(collection.updates) == 1


def test_concurrent_update_is_reported_as_conflict_without_retry():
    script = _load_script()
    collection = FakeCollection(
        [
            {
                "_id": "p1",
                "repository": {"access_token": "ghp_plaintext_secret"},
            }
        ],
        force_conflict=True,
    )

    counts = script.migrate_plaintext_tokens(collection, apply=True)

    assert counts["plaintext"] == 1
    assert counts["encrypted"] == 0
    assert counts["conflicts"] == 1
    assert len(collection.updates) == 1
    assert (
        collection.updates[0][0]["repository.access_token"]
        == "ghp_plaintext_secret"
    )


def _run_script(env_overrides):
    env = dict(os.environ)
    for key in ("MONGODB_URI", "DATABASE_NAME"):
        env.pop(key, None)
    env.update(env_overrides)
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )


def test_cli_refuses_missing_mongodb_uri(tmp_path):
    result = _run_script({})

    assert result.returncode == 1
    assert "MONGODB_URI" in result.stderr


def test_cli_refuses_missing_database_name(tmp_path):
    result = _run_script({"MONGODB_URI": "mongodb://localhost:27017"})

    assert result.returncode == 1
    assert "DATABASE_NAME" in result.stderr


def test_cli_reports_counts_without_printing_token(monkeypatch, capsys):
    script = _load_script()
    collection = FakeCollection(
        [
            {
                "_id": "p1",
                "repository": {"access_token": "ghp_plaintext_secret"},
            }
        ]
    )

    class FakeDatabase:
        projects = collection

    class FakeClient:
        def __init__(self, *args, **kwargs):
            self.admin = MagicMock()
            self.admin.command.return_value = {"ok": 1}

        def __getitem__(self, name):
            return FakeDatabase()

        def close(self):
            return None

    monkeypatch.setenv("MONGODB_URI", "mongodb://example.invalid/onyx")
    monkeypatch.setenv("DATABASE_NAME", "onyx")
    monkeypatch.setattr(script, "MongoClient", FakeClient)

    assert script.main(["--apply"]) == 0
    output = capsys.readouterr().out
    assert "Mode: apply" in output
    assert "Encrypted tokens: 1" in output
    assert "ghp_plaintext_secret" not in output
```

- [ ] **Step 2: Run the test and confirm failure**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_encrypt_project_tokens_script.py -v --no-header`

Expected: collection fails with `FileNotFoundError` because `backend/scripts/encrypt_project_tokens.py` does not exist.

- [ ] **Step 3: Implement the migration script**

Create `backend/scripts/encrypt_project_tokens.py`:

```python
#!/usr/bin/env python3
"""Encrypt legacy plaintext project repository tokens in MongoDB.

The migration is idempotent: documents whose token already starts with the
``enc:v1:`` prefix are left untouched. Token values, ciphertext, and database
connection URIs are never printed or logged; only aggregate counts and safe
error categories are reported.

Run from the backend directory:

    python scripts/encrypt_project_tokens.py --dry-run
    python scripts/encrypt_project_tokens.py --apply

Environment:
- MONGODB_URI (required, must not contain REPLACE_WITH)
- DATABASE_NAME (required)
"""
import argparse
import os
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from pymongo import MongoClient
from pymongo.errors import PyMongoError

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

ENCRYPTED_SECRET_PREFIX = "enc:v1:"
CREDENTIAL_SOURCE_TOKEN = "token"


def migrate_plaintext_tokens(
    collection: Any,
    *,
    apply: bool,
    encrypt: Optional[Callable[[str], Optional[str]]] = None,
) -> Dict[str, int]:
    """Encrypt legacy plaintext repository tokens; return aggregate counts."""
    counts = {
        "scanned": 0,
        "plaintext": 0,
        "encrypted": 0,
        "already_encrypted": 0,
        "without_token": 0,
        "conflicts": 0,
    }
    if apply and encrypt is None:
        from utils.secret_storage import encrypt_secret

        encrypt = encrypt_secret

    cursor = collection.find({}, {"repository.access_token": 1})
    for project in cursor:
        counts["scanned"] += 1
        repository = project.get("repository")
        if not isinstance(repository, dict):
            counts["without_token"] += 1
            continue
        token = repository.get("access_token")
        if not isinstance(token, str) or not token.strip():
            counts["without_token"] += 1
            continue
        if token.startswith(ENCRYPTED_SECRET_PREFIX):
            counts["already_encrypted"] += 1
            continue

        counts["plaintext"] += 1
        if not apply:
            continue

        encrypted = encrypt(token) if encrypt is not None else None
        if not encrypted:
            raise RuntimeError("Token encryption failed")
        result = collection.update_one(
            {"_id": project["_id"], "repository.access_token": token},
            {
                "$set": {
                    "repository.access_token": encrypted,
                    "repository.credential_source": CREDENTIAL_SOURCE_TOKEN,
                }
            },
        )
        if result.modified_count == 1:
            counts["encrypted"] += 1
        else:
            counts["conflicts"] += 1
    return counts


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Encrypt legacy plaintext project repository tokens"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Report counts without writing (default)",
    )
    mode.add_argument(
        "--apply",
        action="store_true",
        help="Encrypt plaintext tokens and set credential_source=token",
    )
    args = parser.parse_args(argv)

    mongodb_uri = os.environ.get("MONGODB_URI", "").strip()
    if not mongodb_uri or "REPLACE_WITH" in mongodb_uri:
        print(
            "ERROR: MONGODB_URI is required and must not be a placeholder",
            file=sys.stderr,
        )
        return 1
    database_name = os.environ.get("DATABASE_NAME", "").strip()
    if not database_name:
        print("ERROR: DATABASE_NAME is required", file=sys.stderr)
        return 1

    apply = bool(args.apply)
    client = None
    try:
        client = MongoClient(mongodb_uri, serverSelectionTimeoutMS=15000)
        client.admin.command("ping")
        counts = migrate_plaintext_tokens(
            client[database_name].projects, apply=apply
        )
    except PyMongoError as exc:
        print(
            f"ERROR: MongoDB operation failed: {type(exc).__name__}",
            file=sys.stderr,
        )
        return 1
    except Exception as exc:
        print(
            f"ERROR: Token migration failed: {type(exc).__name__}",
            file=sys.stderr,
        )
        return 1
    finally:
        if client is not None:
            client.close()

    print(f"Mode: {'apply' if apply else 'dry-run'}")
    print(f"Scanned projects: {counts['scanned']}")
    print(f"Plaintext tokens: {counts['plaintext']}")
    if apply:
        print(f"Encrypted tokens: {counts['encrypted']}")
        print(f"Concurrent update conflicts: {counts['conflicts']}")
    else:
        print(f"Would encrypt tokens: {counts['plaintext']}")
    print(f"Already encrypted tokens: {counts['already_encrypted']}")
    print(f"Projects without token: {counts['without_token']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

The script never returns or prints token values, prevents partial writes per document with a conditional update, and can be re-run safely after conflicts. Apply it only after deploy has the new resolver and `SECRET_KEY` configured; document the dry-run/apply commands in Task 22.

- [ ] **Step 4: Run the test and confirm pass**

Run: `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_encrypt_project_tokens_script.py -v --no-header`

Expected: 7 passed.

- [ ] **Step 5: Commit**

```powershell
git add backend/scripts/encrypt_project_tokens.py backend/tests/test_encrypt_project_tokens_script.py
git commit -m "feat: add idempotent plaintext project token migration script"
```

---

### Task 15: Frontend API client, category/GitHub utilities, and inspection/OAuth hooks

**Files:**
- Modify: `frontend/src/services/api.js`
- Create: `frontend/src/utils/projectCategory.js`
- Create: `frontend/src/utils/githubIntegration.js`
- Create: `frontend/src/hooks/useRepositoryInspection.js`
- Create: `frontend/src/hooks/useGitHubIntegration.js`
- Create: `frontend/src/utils/projectCategory.test.js`
- Create: `frontend/src/utils/githubIntegration.test.js`
- Create: `frontend/src/hooks/useRepositoryInspection.test.jsx`
- Create: `frontend/src/hooks/useGitHubIntegration.test.jsx`

**Interfaces:**
- Consumes: existing `api` axios instance and `getApiErrorMessage` in `frontend/src/services/api.js`; backend Task 5 routes `GET /api/integrations/github/status`, `POST /api/integrations/github/connect`, `GET /api/integrations/github/repositories?page=`, `POST /api/integrations/github/disconnect`; Task 11 `POST /api/projects/repository/inspect`.
- Produces:
  - `projectsAPI.inspectRepository(payload) -> Promise<inspect response>` (`{repository_url, access_token?, project_id?}`).
  - `githubIntegrationAPI`: `getStatus()`, `connect(returnTo)`, `getRepositories(page)`, `disconnect(confirm)`.
  - `BUILT_IN_CATEGORIES`, `CUSTOM_CATEGORY_SELECT_VALUE`, `getCategoryLabel(project)`, `validateCustomCategory(value)`, `getCustomCategorySuggestions(projects)`, `categoryLabelForValue(value, customCategory)`.
  - `GITHUB_SCOPE_DISCLOSURE`, `GITHUB_CALLBACK_MESSAGES`, `getGitHubCallbackNotice(search)`, `stripGitHubCallbackParams(search)`, `getGitHubConnectionState(status)`, `getGitHubAccessLabel(inspection)`.
  - `useRepositoryInspection({repositoryUrl, projectId?, debounceMs?, enabled?}) -> {state, retry, checkWithToken, inspectNow}`; 400 ms debounced, resets on URL change, maps response states without storing tokens in React Query or browser storage.
  - `useGitHubIntegration({redirect?}) -> {statusQuery, status, configured, state, connection, dependentProjects, connectMutation, disconnectMutation}`; `useGitHubCallbackNotice() -> {kind, code, message} | null` (reads and strips `github`/`code` query params with `replace: true`).

- [ ] **Step 1: Add the API client methods**

In `frontend/src/services/api.js`, inside `projectsAPI` immediately after `getRepositoryBranches`, add:

```js
  // Inspect a repository URL (SSRF-safe, server-side credential resolution)
  inspectRepository: async (payload) => {
    try {
      const response = await api.post("/projects/repository/inspect", payload);
      return response.data;
    } catch (error) {
      console.error("Error inspecting repository:", error);
      throw error;
    }
  },
```

Immediately after the closing `};` of `projectsAPI` and before `export const usersAPI`, add:

```js
/**
 * Read-only GitHub OAuth connection API
 */
export const githubIntegrationAPI = {
  getStatus: async () => {
    try {
      const response = await api.get("/integrations/github/status");
      return response.data;
    } catch (error) {
      console.error("Error fetching GitHub connection status:", error);
      throw error;
    }
  },

  connect: async (returnTo) => {
    try {
      const payload = returnTo ? { return_to: returnTo } : {};
      const response = await api.post("/integrations/github/connect", payload);
      return response.data;
    } catch (error) {
      console.error("Error starting GitHub connection:", error);
      throw error;
    }
  },

  getRepositories: async (page = 1) => {
    try {
      const response = await api.get("/integrations/github/repositories", {
        params: { page },
      });
      return response.data;
    } catch (error) {
      console.error("Error fetching GitHub repositories:", error);
      throw error;
    }
  },

  disconnect: async (confirm = false) => {
    try {
      const response = await api.post("/integrations/github/disconnect", {
        confirm: Boolean(confirm),
      });
      return response.data;
    } catch (error) {
      console.error("Error disconnecting GitHub:", error);
      throw error;
    }
  },
};
```

Do not log request bodies or error response bodies; the `console.error` calls only pass the error object as existing methods do. No token is ever part of a URL query string.

- [ ] **Step 2: Add category display/validation utilities and tests**

Create `frontend/src/utils/projectCategory.js`:

```js
export const BUILT_IN_CATEGORIES = [
  { value: "web_application", label: "Web Application" },
  { value: "mobile_application", label: "Mobile Application" },
  { value: "api_service", label: "API Service" },
  { value: "infrastructure", label: "Infrastructure" },
  { value: "microservice", label: "Microservice" },
  { value: "library", label: "Library/Package" },
  { value: "other", label: "Other" },
];

export const CUSTOM_CATEGORY_SELECT_VALUE = "__custom_category__";

const CATEGORY_LABELS = Object.fromEntries(
  BUILT_IN_CATEGORIES.map((category) => [category.value, category.label])
);

const CUSTOM_CATEGORY_ERROR = "Custom category must be 1-50 characters without control characters.";

export function categoryLabelForValue(category, customCategory) {
  if (category === "other" && typeof customCategory === "string" && customCategory.trim()) {
    return customCategory.trim();
  }
  if (CATEGORY_LABELS[category]) return CATEGORY_LABELS[category];
  if (!category) return "Other";
  const humanized = String(category).replace(/_/g, " ").trim();
  return humanized ? humanized.charAt(0).toUpperCase() + humanized.slice(1) : "Other";
}

export function getCategoryLabel(project) {
  if (!project) return CATEGORY_LABELS.other;
  return categoryLabelForValue(project.category, project.custom_category);
}

function hasControlCharacters(value) {
  for (let index = 0; index < value.length; index += 1) {
    const code = value.charCodeAt(index);
    if (code < 0x20 || code === 0x7f) return true;
  }
  return false;
}

export function validateCustomCategory(rawValue) {
  const raw = typeof rawValue === "string" ? rawValue : "";
  if (hasControlCharacters(raw)) {
    return { value: null, error: CUSTOM_CATEGORY_ERROR };
  }
  const cleaned = raw.trim().replace(/\s+/g, " ");
  if (!cleaned) {
    return { value: null, error: "Enter a custom category (1-50 characters)." };
  }
  if (cleaned.length > 50) {
    return { value: null, error: CUSTOM_CATEGORY_ERROR };
  }
  return { value: cleaned, error: null };
}

export function getCustomCategorySuggestions(projects = []) {
  const seen = new Set();
  const suggestions = [];
  for (const project of Array.isArray(projects) ? projects : []) {
    const candidate = project?.custom_category;
    if (typeof candidate !== "string") continue;
    const { value, error } = validateCustomCategory(candidate);
    if (error || !value) continue;
    const key = value.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    suggestions.push(value);
  }
  return suggestions.sort((a, b) => a.localeCompare(b));
}
```

Create `frontend/src/utils/projectCategory.test.js`:

```js
import { describe, it, expect } from "vitest";
import {
  BUILT_IN_CATEGORIES,
  categoryLabelForValue,
  getCategoryLabel,
  getCustomCategorySuggestions,
  validateCustomCategory,
} from "./projectCategory";

describe("projectCategory", () => {
  it("exposes the seven built-in categories with labels", () => {
    expect(BUILT_IN_CATEGORIES.map((c) => c.value)).toEqual([
      "web_application",
      "mobile_application",
      "api_service",
      "infrastructure",
      "microservice",
      "library",
      "other",
    ]);
    expect(BUILT_IN_CATEGORIES.find((c) => c.value === "library").label).toBe("Library/Package");
  });

  it("prefers custom_category only for the other category", () => {
    expect(getCategoryLabel({ category: "other", custom_category: "Internal Tools" })).toBe(
      "Internal Tools"
    );
    expect(getCategoryLabel({ category: "web_application", custom_category: "Ignored" })).toBe(
      "Web Application"
    );
  });

  it("falls back to built-in labels and humanized unknown values", () => {
    expect(getCategoryLabel({ category: "api_service" })).toBe("API Service");
    expect(getCategoryLabel({})).toBe("Other");
    expect(categoryLabelForValue("custom_kind")).toBe("Custom kind");
  });

  it("validates and normalizes custom categories", () => {
    expect(validateCustomCategory("  Internal   Tools  ")).toEqual({
      value: "Internal Tools",
      error: null,
    });
    expect(validateCustomCategory("   ").error).toBe("Enter a custom category (1-50 characters).");
    expect(validateCustomCategory("x".repeat(51)).error).toBe(
      "Custom category must be 1-50 characters without control characters."
    );
    expect(validateCustomCategory("bad\nname").error).toBe(
      "Custom category must be 1-50 characters without control characters."
    );
    expect(validateCustomCategory("a".repeat(50)).error).toBeNull();
  });

  it("deduplicates prior custom category suggestions case-insensitively", () => {
    const projects = [
      { custom_category: "Internal Tools" },
      { custom_category: "internal tools" },
      { custom_category: "  Payments  " },
      { custom_category: "" },
      { custom_category: "bad\u0007name" },
      { custom_category: null },
    ];
    expect(getCustomCategorySuggestions(projects)).toEqual(["Internal Tools", "Payments"]);
    expect(getCustomCategorySuggestions(null)).toEqual([]);
  });
});
```

- [ ] **Step 3: Add GitHub integration copy and callback helpers with tests**

Create `frontend/src/utils/githubIntegration.js`:

```js
export const GITHUB_SCOPE_DISCLOSURE =
  "ONYX requests repo, read:user, and offline_access. GitHub's repo scope is broad. " +
  "ONYX only uses this connection to inspect and read repositories, never to push or change them. " +
  "Use a fine-grained access token instead if you want narrower repository access.";

export const GITHUB_CALLBACK_MESSAGES = {
  connected: { kind: "success", message: "GitHub connected." },
  access_denied: { kind: "error", message: "GitHub authorization was cancelled or denied." },
  state_invalid: {
    kind: "error",
    message: "GitHub connection expired or could not be verified. Try connecting again.",
  },
  exchange_failed: {
    kind: "error",
    message: "GitHub connection could not be completed. Try connecting again.",
  },
  insufficient_scope: {
    kind: "error",
    message:
      "GitHub did not grant the required repository access. Reconnect and approve the requested scopes.",
  },
  unavailable: {
    kind: "error",
    message: "GitHub is temporarily unavailable. Try connecting again.",
  },
};

const ALLOWED_ERROR_CODES = new Set([
  "access_denied",
  "state_invalid",
  "exchange_failed",
  "insufficient_scope",
  "unavailable",
]);

export function getGitHubCallbackNotice(search) {
  const params = search instanceof URLSearchParams ? search : new URLSearchParams(search || "");
  if (!params.has("github")) return null;
  const marker = params.get("github");
  if (marker === "connected") {
    return {
      kind: "success",
      code: "connected",
      message: GITHUB_CALLBACK_MESSAGES.connected.message,
    };
  }
  const rawCode = params.get("code") || "";
  const code = ALLOWED_ERROR_CODES.has(rawCode) ? rawCode : "exchange_failed";
  const entry = GITHUB_CALLBACK_MESSAGES[code];
  return { kind: entry.kind, code, message: entry.message };
}

export function stripGitHubCallbackParams(search) {
  const params = new URLSearchParams(
    search instanceof URLSearchParams ? search.toString() : search || ""
  );
  params.delete("github");
  params.delete("code");
  return params;
}

export function getGitHubConnectionState(status) {
  if (!status) return "loading";
  if (!status.configured) return "unconfigured";
  if (status.state === "connected" || status.state === "needs_reauthorization") {
    return status.state;
  }
  return "disconnected";
}

export function getGitHubAccessLabel(inspection) {
  if (!inspection) return "";
  if (inspection.credential_used === "github_connection") return "Connected via GitHub";
  if (inspection.credential_used === "saved_token") return "Checked with saved project token";
  if (inspection.credential_used === "explicit_token") return "Checked with access token";
  if (inspection.provider === "github") return "Publicly accessible";
  return "Publicly accessible";
}
```

Create `frontend/src/utils/githubIntegration.test.js`:

```js
import { describe, it, expect } from "vitest";
import {
  GITHUB_CALLBACK_MESSAGES,
  GITHUB_SCOPE_DISCLOSURE,
  getGitHubAccessLabel,
  getGitHubCallbackNotice,
  getGitHubConnectionState,
  stripGitHubCallbackParams,
} from "./githubIntegration";

describe("githubIntegration helpers", () => {
  it("discloses broad repo scope, read-only use, and fine-grained alternative", () => {
    expect(GITHUB_SCOPE_DISCLOSURE).toContain("ONYX requests repo, read:user, and offline_access.");
    expect(GITHUB_SCOPE_DISCLOSURE).toContain("repo scope is broad");
    expect(GITHUB_SCOPE_DISCLOSURE).toContain("never to push or change them");
    expect(GITHUB_SCOPE_DISCLOSURE).toContain("fine-grained access token");
  });

  it("parses connected and allowlisted error callback codes", () => {
    expect(getGitHubCallbackNotice("github=connected")).toEqual({
      kind: "success",
      code: "connected",
      message: GITHUB_CALLBACK_MESSAGES.connected.message,
    });
    expect(getGitHubCallbackNotice("github=error&code=access_denied")).toEqual({
      kind: "error",
      code: "access_denied",
      message: GITHUB_CALLBACK_MESSAGES.access_denied.message,
    });
    expect(
      getGitHubCallbackNotice(new URLSearchParams("github=error&code=insufficient_scope")).code
    ).toBe("insufficient_scope");
  });

  it("maps unknown callback codes to exchange_failed and ignores absent markers", () => {
    expect(getGitHubCallbackNotice("github=error&code=evil<script>").code).toBe("exchange_failed");
    expect(getGitHubCallbackNotice("github=error")).toMatchObject({
      kind: "error",
      code: "exchange_failed",
    });
    expect(getGitHubCallbackNotice("tab=api")).toBeNull();
  });

  it("strips only callback markers and preserves other query params", () => {
    const cleaned = stripGitHubCallbackParams("tab=api&github=error&code=access_denied&keep=1");
    expect(cleaned.get("tab")).toBe("api");
    expect(cleaned.get("keep")).toBe("1");
    expect(cleaned.has("github")).toBe(false);
    expect(cleaned.has("code")).toBe(false);
  });

  it("derives connection states from status responses", () => {
    expect(getGitHubConnectionState(null)).toBe("loading");
    expect(getGitHubConnectionState({ configured: false, state: "disconnected" })).toBe(
      "unconfigured"
    );
    expect(getGitHubConnectionState({ configured: true, state: "disconnected" })).toBe(
      "disconnected"
    );
    expect(getGitHubConnectionState({ configured: true, state: "connected" })).toBe("connected");
    expect(getGitHubConnectionState({ configured: true, state: "needs_reauthorization" })).toBe(
      "needs_reauthorization"
    );
    expect(getGitHubConnectionState({ configured: true, state: "unexpected" })).toBe(
      "disconnected"
    );
  });

  it("labels inspection access methods without secrets", () => {
    expect(getGitHubAccessLabel({ provider: "github", credential_used: "github_connection" })).toBe(
      "Connected via GitHub"
    );
    expect(getGitHubAccessLabel({ provider: "github", credential_used: "saved_token" })).toBe(
      "Checked with saved project token"
    );
    expect(getGitHubAccessLabel({ provider: "github", credential_used: "explicit_token" })).toBe(
      "Checked with access token"
    );
    expect(getGitHubAccessLabel({ provider: "github", credential_used: "none" })).toBe(
      "Publicly accessible"
    );
    expect(getGitHubAccessLabel(null)).toBe("");
  });
});
```

- [ ] **Step 4: Add the inspection and GitHub integration hooks with tests**

Create `frontend/src/hooks/useRepositoryInspection.js`:

```js
import { useCallback, useEffect, useRef, useState } from "react";
import { getApiErrorMessage, projectsAPI } from "../services/api";

export const REPOSITORY_INSPECTION_DEBOUNCE_MS = 400;
export const INVALID_CREDENTIAL_COPY =
  "That credential could not access this repository. Check the token's repository access and try again.";

const IDLE_STATE = {
  status: "idle",
  result: null,
  error: null,
  tokenError: null,
  reason: null,
  provider: null,
  credentialWasExplicit: false,
};

const checkingState = (explicit = false) => ({
  ...IDLE_STATE,
  status: "checking",
  credentialWasExplicit: explicit,
});

export function useRepositoryInspection({
  repositoryUrl = "",
  projectId = null,
  debounceMs = REPOSITORY_INSPECTION_DEBOUNCE_MS,
  enabled = true,
} = {}) {
  const trimmedUrl = (repositoryUrl || "").trim();
  const [state, setState] = useState(IDLE_STATE);
  const requestIdRef = useRef(0);
  const urlRef = useRef(trimmedUrl);
  const projectIdRef = useRef(projectId);
  urlRef.current = trimmedUrl;
  projectIdRef.current = projectId;

  const inspect = useCallback(async ({ explicitToken = "" } = {}) => {
    const url = urlRef.current;
    if (!url) {
      requestIdRef.current += 1;
      setState(IDLE_STATE);
      return null;
    }
    const token = (explicitToken || "").trim();
    const requestId = ++requestIdRef.current;
    setState(checkingState(Boolean(token)));
    const payload = { repository_url: url };
    if (projectIdRef.current) payload.project_id = projectIdRef.current;
    if (token) payload.access_token = token;
    try {
      const data = await projectsAPI.inspectRepository(payload);
      if (requestId !== requestIdRef.current) return null;
      if (data?.status === "ready") {
        setState({ ...IDLE_STATE, status: "ready", result: data });
      } else if (data?.status === "credential_required") {
        setState({
          ...IDLE_STATE,
          status: "credential_required",
          reason: data.reason || "authentication_required",
          provider: data.provider || null,
          tokenError: token ? INVALID_CREDENTIAL_COPY : null,
          credentialWasExplicit: Boolean(token),
        });
      } else if (data?.status === "unreachable") {
        setState({
          ...IDLE_STATE,
          status: "unreachable",
          reason: data.reason || "provider_unavailable",
        });
      } else {
        setState({ ...IDLE_STATE, status: "unreachable", reason: "provider_unavailable" });
      }
      return data;
    } catch (error) {
      if (requestId !== requestIdRef.current) return null;
      const message = getApiErrorMessage(error, "Repository check failed. Try again.");
      const lower = message.toLowerCase();
      if (lower.includes("token") || lower.includes("credential")) {
        setState({
          ...IDLE_STATE,
          status: "credential_required",
          reason: "access_denied",
          tokenError: message,
          credentialWasExplicit: Boolean(token),
        });
      } else {
        setState({
          ...IDLE_STATE,
          status: "unreachable",
          reason: "invalid_url",
          error: message,
        });
      }
      return null;
    }
  }, []);

  useEffect(() => {
    requestIdRef.current += 1;
    const url = trimmedUrl;
    if (!enabled || !url) {
      setState(IDLE_STATE);
      return undefined;
    }
    setState(checkingState(false));
    const timer = setTimeout(() => {
      inspect();
    }, debounceMs);
    return () => clearTimeout(timer);
  }, [trimmedUrl, projectId, enabled, debounceMs, inspect]);

  return {
    state,
    retry: useCallback(() => inspect(), [inspect]),
    inspectNow: useCallback(() => inspect(), [inspect]),
    checkWithToken: useCallback((token) => inspect({ explicitToken: token }), [inspect]),
  };
}
```

Create `frontend/src/hooks/useRepositoryInspection.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { act, renderHook } from "@testing-library/react";

vi.mock("../services/api", async (importOriginal) => {
  const actual = await importOriginal();
  return { ...actual, projectsAPI: { inspectRepository: vi.fn() } };
});

const { projectsAPI } = await import("../services/api");
const { useRepositoryInspection, INVALID_CREDENTIAL_COPY } =
  await import("./useRepositoryInspection");

const READY = {
  status: "ready",
  provider: "github",
  visibility: "public",
  credential_used: "none",
  default_branch: "main",
  branches: ["main", "dev"],
  branches_truncated: false,
  repository: { name: "app", full_name: "acme/app", is_private: false },
  category_suggestion: null,
};

async function advance(ms) {
  await act(async () => {
    vi.advanceTimersByTime(ms);
    await Promise.resolve();
    await Promise.resolve();
  });
}

describe("useRepositoryInspection", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.clearAllMocks();
  });
  afterEach(() => vi.useRealTimers());

  it("stays idle for an empty URL", async () => {
    const { result } = renderHook(() => useRepositoryInspection({ repositoryUrl: "   " }));
    expect(result.current.state.status).toBe("idle");
    await advance(1000);
    expect(projectsAPI.inspectRepository).not.toHaveBeenCalled();
  });

  it("debounces 400 ms and sends trimmed URL with project_id", async () => {
    projectsAPI.inspectRepository.mockResolvedValue(READY);
    const { result, rerender } = renderHook(
      ({ url }) => useRepositoryInspection({ repositoryUrl: url, projectId: "p1" }),
      { initialProps: { url: "  https://github.com/acme/app  " } }
    );
    expect(result.current.state.status).toBe("checking");
    await advance(399);
    expect(projectsAPI.inspectRepository).not.toHaveBeenCalled();
    await advance(1);
    expect(projectsAPI.inspectRepository).toHaveBeenCalledWith({
      repository_url: "https://github.com/acme/app",
      project_id: "p1",
    });
    expect(result.current.state.status).toBe("ready");
    expect(result.current.state.result.branches).toEqual(["main", "dev"]);
    rerender({ url: "https://github.com/acme/other" });
    expect(result.current.state.status).toBe("checking");
    expect(result.current.state.result).toBeNull();
  });

  it("maps credential_required without a token and clears credentials on URL change", async () => {
    projectsAPI.inspectRepository.mockResolvedValue({
      status: "credential_required",
      reason: "authentication_required",
      provider: "github",
    });
    const { result, rerender } = renderHook(
      ({ url }) => useRepositoryInspection({ repositoryUrl: url }),
      { initialProps: { url: "https://github.com/acme/private" } }
    );
    await advance(400);
    expect(result.current.state).toMatchObject({
      status: "credential_required",
      reason: "authentication_required",
      tokenError: null,
    });
    rerender({ url: "" });
    expect(result.current.state.status).toBe("idle");
  });

  it("checks an explicit token and shows exact invalid credential copy on rejection", async () => {
    projectsAPI.inspectRepository.mockResolvedValue({
      status: "credential_required",
      reason: "access_denied",
      provider: "github",
    });
    const { result } = renderHook(() =>
      useRepositoryInspection({ repositoryUrl: "https://github.com/acme/private" })
    );
    let response;
    await act(async () => {
      response = await result.current.checkWithToken("bad-token-value");
    });
    expect(projectsAPI.inspectRepository).toHaveBeenLastCalledWith({
      repository_url: "https://github.com/acme/private",
      access_token: "bad-token-value",
    });
    expect(response.status).toBe("credential_required");
    expect(result.current.state.tokenError).toBe(INVALID_CREDENTIAL_COPY);
    expect(JSON.stringify(result.current.state)).not.toContain("bad-token-value");
  }, 10000);

  it("maps unreachable reasons and retries the inspection", async () => {
    projectsAPI.inspectRepository.mockResolvedValueOnce({
      status: "unreachable",
      reason: "timeout",
    });
    const { result } = renderHook(() =>
      useRepositoryInspection({ repositoryUrl: "https://git.example.com/team/app" })
    );
    await advance(400);
    expect(result.current.state).toMatchObject({ status: "unreachable", reason: "timeout" });
    projectsAPI.inspectRepository.mockResolvedValueOnce(READY);
    await act(async () => {
      await result.current.retry();
    });
    expect(result.current.state.status).toBe("ready");
  });

  it("maps safe 400 token errors to credential_required and URL errors to unreachable", async () => {
    projectsAPI.inspectRepository.mockRejectedValueOnce({
      response: {
        status: 400,
        data: {
          detail:
            "Stored project token could not be decrypted. Update the project token and try again.",
        },
      },
    });
    const { result } = renderHook(() =>
      useRepositoryInspection({ repositoryUrl: "https://github.com/acme/private" })
    );
    await advance(400);
    expect(result.current.state.status).toBe("credential_required");
    expect(result.current.state.tokenError).toContain(
      "Stored project token could not be decrypted"
    );

    projectsAPI.inspectRepository.mockRejectedValueOnce({
      response: { status: 400, data: { detail: "Repository URL is not allowed" } },
    });
    const second = renderHook(() =>
      useRepositoryInspection({ repositoryUrl: "https://blocked.example/a/b" })
    );
    await advance(400);
    expect(second.result.current.state).toMatchObject({
      status: "unreachable",
      error: "Repository URL is not allowed",
    });
  });

  it("ignores stale responses after the URL changes", async () => {
    let resolveFirst;
    projectsAPI.inspectRepository.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveFirst = resolve;
        })
    );
    const { result, rerender } = renderHook(
      ({ url }) => useRepositoryInspection({ repositoryUrl: url }),
      { initialProps: { url: "https://github.com/acme/first" } }
    );
    await advance(400);
    rerender({ url: "https://github.com/acme/second" });
    await act(async () => {
      resolveFirst(READY);
      await Promise.resolve();
    });
    expect(result.current.state.status).toBe("checking");
    expect(result.current.state.result).toBeNull();
  });
});
```

Create `frontend/src/hooks/useGitHubIntegration.js`:

```js
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { githubIntegrationAPI } from "../services/api";
import { getGitHubCallbackNotice, stripGitHubCallbackParams } from "../utils/githubIntegration";

export function useGitHubIntegration({ redirect } = {}) {
  const queryClient = useQueryClient();
  const navigate =
    redirect ||
    ((url) => {
      if (url && typeof window !== "undefined") window.location.assign(url);
    });
  const statusQuery = useQuery({
    queryKey: ["githubIntegrationStatus"],
    queryFn: githubIntegrationAPI.getStatus,
    staleTime: 30000,
    retry: false,
  });
  const status = statusQuery.data || null;
  const configured = Boolean(status?.configured);
  const state = !status
    ? statusQuery.isLoading
      ? "loading"
      : "unconfigured"
    : configured
      ? status.state || "disconnected"
      : "unconfigured";

  const connectMutation = useMutation({
    mutationFn: (returnTo) => githubIntegrationAPI.connect(returnTo),
    onSuccess: (data) => {
      if (data?.authorize_url) navigate(data.authorize_url);
    },
  });
  const disconnectMutation = useMutation({
    mutationFn: (confirm = false) => githubIntegrationAPI.disconnect(confirm),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["githubIntegrationStatus"] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["project"] });
    },
  });

  return {
    statusQuery,
    status,
    configured,
    state,
    connection: status?.connection || null,
    dependentProjects: status?.dependent_projects || [],
    connectMutation,
    disconnectMutation,
  };
}

export function useGitHubCallbackNotice() {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState(null);

  useEffect(() => {
    if (!searchParams.has("github")) return;
    setNotice(getGitHubCallbackNotice(searchParams));
    setSearchParams(stripGitHubCallbackParams(searchParams), { replace: true });
    queryClient.invalidateQueries({ queryKey: ["githubIntegrationStatus"] });
  }, [searchParams, setSearchParams, queryClient]);

  return notice;
}
```

Create `frontend/src/hooks/useGitHubIntegration.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, useLocation } from "react-router-dom";

vi.mock("../services/api", async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    githubIntegrationAPI: {
      getStatus: vi.fn(),
      connect: vi.fn(),
      getRepositories: vi.fn(),
      disconnect: vi.fn(),
    },
  };
});

const { githubIntegrationAPI } = await import("../services/api");
const { useGitHubIntegration, useGitHubCallbackNotice } = await import("./useGitHubIntegration");

function makeWrapper(initialEntries = ["/projects/new"]) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return function Wrapper({ children }) {
    return (
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={initialEntries}>{children}</MemoryRouter>
      </QueryClientProvider>
    );
  };
}

const CONNECTED = {
  configured: true,
  state: "connected",
  connection: { login: "octocat", avatar_url: "https://avatars.example/u", scopes: ["repo"] },
  dependent_projects: [{ id: "p1", name: "Web App" }],
};

describe("useGitHubIntegration", () => {
  beforeEach(() => vi.clearAllMocks());

  it("derives configured connected state and dependent projects", async () => {
    githubIntegrationAPI.getStatus.mockResolvedValue(CONNECTED);
    const { result } = renderHook(() => useGitHubIntegration(), { wrapper: makeWrapper() });
    await waitFor(() => expect(result.current.state).toBe("connected"));
    expect(result.current.configured).toBe(true);
    expect(result.current.connection.login).toBe("octocat");
    expect(result.current.dependentProjects).toEqual([{ id: "p1", name: "Web App" }]);
  });

  it("reports unconfigured status without connection data", async () => {
    githubIntegrationAPI.getStatus.mockResolvedValue({
      configured: false,
      state: "disconnected",
      connection: null,
      dependent_projects: [],
    });
    const { result } = renderHook(() => useGitHubIntegration(), { wrapper: makeWrapper() });
    await waitFor(() => expect(result.current.state).toBe("unconfigured"));
    expect(result.current.configured).toBe(false);
  });

  it("starts connect and redirects to the returned authorize URL", async () => {
    githubIntegrationAPI.getStatus.mockResolvedValue({ configured: true, state: "disconnected" });
    githubIntegrationAPI.connect.mockResolvedValue({
      authorize_url: "https://github.com/login/oauth/authorize?x=1",
    });
    const redirect = vi.fn();
    const { result } = renderHook(() => useGitHubIntegration({ redirect }), {
      wrapper: makeWrapper(),
    });
    await waitFor(() => expect(result.current.status).toBeTruthy());
    await act(async () => {
      await result.current.connectMutation.mutateAsync("/projects/new");
    });
    expect(githubIntegrationAPI.connect).toHaveBeenCalledWith("/projects/new");
    expect(redirect).toHaveBeenCalledWith("https://github.com/login/oauth/authorize?x=1");
  });

  it("disconnects with confirmation and refetches status", async () => {
    githubIntegrationAPI.getStatus.mockResolvedValue(CONNECTED);
    githubIntegrationAPI.disconnect.mockResolvedValue({
      disconnected: true,
      remote_revoked: false,
    });
    const { result } = renderHook(() => useGitHubIntegration(), { wrapper: makeWrapper() });
    await waitFor(() => expect(result.current.state).toBe("connected"));
    await act(async () => {
      await result.current.disconnectMutation.mutateAsync(true);
    });
    expect(githubIntegrationAPI.disconnect).toHaveBeenCalledWith(true);
    await waitFor(() => expect(githubIntegrationAPI.getStatus).toHaveBeenCalledTimes(2));
  });
});

describe("useGitHubCallbackNotice", () => {
  it("returns the safe notice and strips callback query params while preserving other params", async () => {
    function Harness() {
      const notice = useGitHubCallbackNotice();
      const location = useLocation();
      return (
        <div>
          <span data-testid="notice">{notice?.code || "none"}</span>
          <span data-testid="search">{location.search}</span>
        </div>
      );
    }
    githubIntegrationAPI.getStatus.mockResolvedValue({ configured: true, state: "connected" });
    const wrapper = makeWrapper(["/projects/new?github=error&code=access_denied&tab=api"]);
    const { getByTestId } = (await import("@testing-library/react")).render(<Harness />, {
      wrapper,
    });
    await waitFor(() => expect(getByTestId("notice").textContent).toBe("access_denied"));
    await waitFor(() => expect(getByTestId("search").textContent).toBe("?tab=api"));
  });
});
```

- [ ] **Step 5: Run targeted tests and commit**

Run:

```powershell
cd frontend
npx vitest run src/utils/projectCategory.test.js src/utils/githubIntegration.test.js src/hooks/useRepositoryInspection.test.jsx src/hooks/useGitHubIntegration.test.jsx
```

Expected: 4 files pass; 23 tests passed (5 category, 6 GitHub utility, 7 inspection hook, 5 GitHub integration hook/callback). No unhandled errors.

Commit:

```powershell
git add frontend/src/services/api.js frontend/src/utils/projectCategory.js frontend/src/utils/projectCategory.test.js frontend/src/utils/githubIntegration.js frontend/src/utils/githubIntegration.test.js frontend/src/hooks/useRepositoryInspection.js frontend/src/hooks/useRepositoryInspection.test.jsx frontend/src/hooks/useGitHubIntegration.js frontend/src/hooks/useGitHubIntegration.test.jsx
git commit -m "feat: add frontend repository inspection and GitHub integration foundations"
```

---

### Task 16: Add the searchable branch combobox and connected GitHub repository picker

**Files:**
- Create: `frontend/src/components/projects/RepositoryBranchCombobox.jsx`
- Create: `frontend/src/components/projects/GitHubRepositoryPicker.jsx`
- Create: `frontend/src/components/projects/RepositoryBranchCombobox.test.jsx`
- Create: `frontend/src/components/projects/GitHubRepositoryPicker.test.jsx`

**Interfaces:**
- Consumes: Task 10/11 `branches`, `default_branch`, `branches_truncated`; Task 15 `GITHUB_SCOPE_DISCLOSURE`, `githubIntegrationAPI`, `getApiErrorMessage`; existing `Button` from `frontend/src/components/ui/StyleComponents.jsx`; TanStack Query v5 supports `useInfiniteQuery({ initialPageParam, getNextPageParam })`.
- Produces:
  - `RepositoryBranchCombobox({ id, branches, value, onChange, defaultBranch, truncated, disabled, label })`: default branch first and marked `default`, client-side filtering, `role="combobox"` with `aria-expanded`, `aria-controls`, `aria-activedescendant`, `aria-autocomplete="list"`, `role="listbox"`/`option`, ArrowDown/ArrowUp/Enter/Escape; empty-repository copy `"This repository has no branches yet. Push a commit before creating a project."`; when truncated renders notice plus labeled manual-branch input and **Use branch** action (only in truncation case).
  - `GitHubRepositoryPicker({ integration, onSelect, returnTo })` where `integration` is the Task 15 `useGitHubIntegration()` result: unconfigured shows explanation only; disconnected shows disclosure + **Connect GitHub**; connected shows avatar/login, **Reconnect GitHub**, search filter over loaded pages, `full_name`/description/language/Public/Private/Archived badges, **Load more** while `has_more`; needs_reauthorization names the account, marks reconnect required, disables the repository list, and offers **Reconnect GitHub**. It never requests or stores tokens and calls `onSelect(repository)` with the server item.

- [ ] **Step 1: Implement the branch combobox with tests**

Create `frontend/src/components/projects/RepositoryBranchCombobox.jsx`:

```jsx
import { useMemo, useState } from "react";
import { CheckIcon } from "@heroicons/react/24/outline";

export const EMPTY_REPOSITORY_MESSAGE =
  "This repository has no branches yet. Push a commit before creating a project.";
export const TRUNCATED_BRANCHES_MESSAGE =
  "Branch list is truncated. Enter a branch name manually if it is not listed.";

const INPUT_CLASS =
  "w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3.5 py-2.5 text-sm text-white placeholder:text-gray-600 focus:border-brass-400/50 focus:outline-none focus:ring-1 focus:ring-brass-400/30 disabled:cursor-not-allowed disabled:opacity-60";

function orderBranches(branches, defaultBranch) {
  const source = Array.isArray(branches) ? branches : [];
  const seen = new Set();
  const ordered = [];
  if (defaultBranch && source.includes(defaultBranch)) {
    ordered.push(defaultBranch);
    seen.add(defaultBranch);
  }
  for (const branch of source) {
    if (typeof branch !== "string" || !branch || seen.has(branch)) continue;
    seen.add(branch);
    ordered.push(branch);
  }
  return ordered;
}

const RepositoryBranchCombobox = ({
  id = "repository-branch",
  branches = [],
  value = "",
  onChange,
  defaultBranch = null,
  truncated = false,
  disabled = false,
  label = "Branch",
  labelClassName = "mb-2 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500",
}) => {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const ordered = useMemo(() => orderBranches(branches, defaultBranch), [branches, defaultBranch]);
  const filtered = useMemo(() => {
    const term = query.trim().toLowerCase();
    if (!term) return ordered;
    return ordered.filter((branch) => branch.toLowerCase().includes(term));
  }, [ordered, query]);
  const [manualBranch, setManualBranch] = useState("");

  if (!truncated && ordered.length === 0) {
    return (
      <div>
        <span className={labelClassName}>{label}</span>
        <p
          role="status"
          className="rounded-onyx border border-brass-500/25 bg-brass-500/[0.06] px-3.5 py-3 text-sm text-brass-200"
        >
          {EMPTY_REPOSITORY_MESSAGE}
        </p>
      </div>
    );
  }

  const selectBranch = (branch) => {
    onChange?.(branch);
    setOpen(false);
    setQuery("");
    setActiveIndex(0);
  };

  const handleKeyDown = (event) => {
    if (disabled) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      if (!open) {
        setOpen(true);
        setQuery("");
        setActiveIndex(0);
      } else {
        setActiveIndex((index) => Math.min(index + 1, Math.max(filtered.length - 1, 0)));
      }
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((index) => Math.max(index - 1, 0));
    } else if (event.key === "Enter") {
      if (open && filtered[activeIndex]) {
        event.preventDefault();
        selectBranch(filtered[activeIndex]);
      }
    } else if (event.key === "Escape") {
      if (open) {
        event.preventDefault();
        setOpen(false);
        setQuery("");
      }
    }
  };

  const listboxId = `${id}-listbox`;
  const activeId = open && filtered[activeIndex] ? `${id}-option-${activeIndex}` : undefined;

  return (
    <div className="space-y-2">
      <label htmlFor={id} className={labelClassName}>
        {label}
      </label>
      <div
        className="relative"
        onBlur={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget)) {
            setOpen(false);
            setQuery("");
          }
        }}
      >
        <input
          id={id}
          type="text"
          role="combobox"
          aria-label={label}
          aria-expanded={open}
          aria-controls={listboxId}
          aria-activedescendant={activeId}
          aria-autocomplete="list"
          autoComplete="off"
          disabled={disabled}
          value={open ? query : value || ""}
          onFocus={() => {
            if (disabled) return;
            setOpen(true);
            setQuery("");
            const selectedIndex = ordered.indexOf(value);
            setActiveIndex(selectedIndex >= 0 ? selectedIndex : 0);
          }}
          onChange={(event) => {
            setOpen(true);
            setQuery(event.target.value);
            setActiveIndex(0);
          }}
          onKeyDown={handleKeyDown}
          placeholder="Search branches"
          className={INPUT_CLASS}
        />
        {open && !disabled && (
          <ul
            id={listboxId}
            role="listbox"
            aria-label={`${label} options`}
            className="absolute z-20 mt-1 max-h-64 w-full overflow-auto rounded-onyx border border-gray-800 bg-[#0e1011] py-1 shadow-xl"
          >
            {filtered.length === 0 ? (
              <li className="px-3 py-2 text-sm text-gray-500">No branches match your search.</li>
            ) : (
              filtered.map((branch, index) => (
                <li
                  key={branch}
                  id={`${id}-option-${index}`}
                  role="option"
                  aria-selected={branch === value}
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => selectBranch(branch)}
                  className={`flex cursor-pointer items-center justify-between gap-2 px-3 py-2 text-sm ${
                    index === activeIndex
                      ? "bg-brass-500/10 text-brass-200"
                      : "text-gray-300 hover:bg-white/[0.04]"
                  }`}
                >
                  <span className="flex items-center gap-2">
                    {branch === value && <CheckIcon className="h-3.5 w-3.5 text-brass-300" />}
                    <span>{branch}</span>
                    {branch === defaultBranch && (
                      <span className="rounded-full border border-brass-500/25 bg-brass-500/[0.07] px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-eyebrow text-brass-300">
                        default
                      </span>
                    )}
                  </span>
                </li>
              ))
            )}
          </ul>
        )}
      </div>

      {truncated && (
        <div className="space-y-2 rounded-onyx border border-brass-500/20 bg-brass-500/[0.04] p-3">
          <p className="text-xs leading-relaxed text-brass-200">{TRUNCATED_BRANCHES_MESSAGE}</p>
          <div className="flex flex-col gap-2 sm:flex-row">
            <label htmlFor={`${id}-manual`} className="sr-only">
              Enter branch manually
            </label>
            <input
              id={`${id}-manual`}
              type="text"
              value={manualBranch}
              onChange={(event) => setManualBranch(event.target.value)}
              placeholder="Enter branch manually"
              autoComplete="off"
              className={INPUT_CLASS}
            />
            <button
              type="button"
              disabled={!manualBranch.trim()}
              onClick={() => {
                const next = manualBranch.trim();
                if (!next) return;
                selectBranch(next);
                setManualBranch("");
              }}
              className="whitespace-nowrap rounded-onyx border border-brass-500/30 bg-brass-500/[0.08] px-3.5 py-2 text-sm text-brass-200 transition-colors hover:bg-brass-500/[0.14] disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
            >
              Use branch
            </button>
          </div>
        </div>
      )}
    </div>
  );
};

export default RepositoryBranchCombobox;
```

Create `frontend/src/components/projects/RepositoryBranchCombobox.test.jsx`:

```jsx
import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import RepositoryBranchCombobox, {
  EMPTY_REPOSITORY_MESSAGE,
  TRUNCATED_BRANCHES_MESSAGE,
} from "./RepositoryBranchCombobox";

const BRANCHES = ["release", "main", "dev"];

describe("RepositoryBranchCombobox", () => {
  it("orders the default branch first and marks it", () => {
    render(
      <RepositoryBranchCombobox
        branches={BRANCHES}
        value="dev"
        defaultBranch="main"
        onChange={() => {}}
      />
    );
    const input = screen.getByRole("combobox", { name: "Branch" });
    fireEvent.focus(input);
    const options = screen.getAllByRole("option");
    expect(options.map((option) => option.textContent)).toEqual([
      expect.stringContaining("main"),
      "release",
      "dev",
    ]);
    expect(options[0]).toHaveTextContent("default");
    expect(options[2]).toHaveAttribute("aria-selected", "true");
  });

  it("filters loaded branches without a network request and selects by click", () => {
    const onChange = vi.fn();
    render(<RepositoryBranchCombobox branches={BRANCHES} value="main" onChange={onChange} />);
    const input = screen.getByRole("combobox", { name: "Branch" });
    fireEvent.focus(input);
    fireEvent.change(input, { target: { value: "rel" } });
    expect(screen.getAllByRole("option")).toHaveLength(1);
    fireEvent.click(screen.getByRole("option", { name: "release" }));
    expect(onChange).toHaveBeenCalledWith("release");
    expect(screen.queryByRole("listbox")).toBeNull();

    fireEvent.focus(input);
    fireEvent.change(input, { target: { value: "zzz" } });
    expect(screen.getByText("No branches match your search.")).toBeInTheDocument();
  });

  it("supports keyboard navigation, Enter selection, and Escape close", () => {
    const onChange = vi.fn();
    render(<RepositoryBranchCombobox branches={BRANCHES} value="main" onChange={onChange} />);
    const input = screen.getByRole("combobox", { name: "Branch" });
    fireEvent.focus(input);
    expect(input).toHaveAttribute("aria-expanded", "true");
    fireEvent.keyDown(input, { key: "ArrowDown" });
    expect(input.getAttribute("aria-activedescendant")).toMatch(/-option-2$/);
    fireEvent.keyDown(input, { key: "ArrowUp" });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onChange).toHaveBeenCalledWith("main");

    fireEvent.focus(input);
    fireEvent.keyDown(input, { key: "Escape" });
    expect(screen.queryByRole("listbox")).toBeNull();
    expect(input).toHaveAttribute("aria-expanded", "false");
  });

  it("shows the empty repository message and no combobox when there are no branches", () => {
    render(<RepositoryBranchCombobox branches={[]} value="" onChange={() => {}} />);
    expect(screen.getByText(EMPTY_REPOSITORY_MESSAGE)).toBeInTheDocument();
    expect(screen.queryByRole("combobox")).toBeNull();
  });

  it("shows truncation notice and allows manual branch entry only when truncated", () => {
    const onChange = vi.fn();
    const { rerender } = render(
      <RepositoryBranchCombobox branches={["main"]} value="main" onChange={onChange} />
    );
    expect(screen.queryByLabelText("Enter branch manually")).toBeNull();

    rerender(
      <RepositoryBranchCombobox branches={["main"]} value="main" onChange={onChange} truncated />
    );
    expect(screen.getByText(TRUNCATED_BRANCHES_MESSAGE)).toBeInTheDocument();
    const manual = screen.getByLabelText("Enter branch manually");
    fireEvent.change(manual, { target: { value: "release-42" } });
    fireEvent.click(screen.getByRole("button", { name: "Use branch" }));
    expect(onChange).toHaveBeenCalledWith("release-42");
  });

  it("does not open the dropdown when disabled", () => {
    render(<RepositoryBranchCombobox branches={BRANCHES} value="main" disabled />);
    const input = screen.getByRole("combobox", { name: "Branch" });
    fireEvent.focus(input);
    fireEvent.keyDown(input, { key: "ArrowDown" });
    expect(screen.queryByRole("listbox")).toBeNull();
    expect(input).toBeDisabled();
  });
});
```

- [ ] **Step 2: Implement the GitHub repository picker with tests**

Create `frontend/src/components/projects/GitHubRepositoryPicker.jsx`:

```jsx
import { useMemo, useState } from "react";
import { useInfiniteQuery } from "@tanstack/react-query";
import {
  ArrowPathIcon,
  ExclamationTriangleIcon,
  UserCircleIcon,
} from "@heroicons/react/24/outline";
import { Button } from "../ui/StyleComponents";
import { getApiErrorMessage, githubIntegrationAPI } from "../../services/api";
import { GITHUB_SCOPE_DISCLOSURE } from "../../utils/githubIntegration";

const STATUS_CLASS =
  "rounded-onyx border border-gray-800/80 bg-[#0b0c0d] px-3.5 py-3 text-sm leading-relaxed text-gray-400";

const GitHubRepositoryPicker = ({ integration, onSelect, returnTo = "/projects/new" }) => {
  const state = integration?.state || "loading";
  const connection = integration?.connection || null;
  const connectMutation = integration?.connectMutation;
  const [search, setSearch] = useState("");
  const isConnected = state === "connected";

  const repositoriesQuery = useInfiniteQuery({
    queryKey: ["githubRepositories"],
    queryFn: ({ pageParam }) => githubIntegrationAPI.getRepositories(pageParam),
    initialPageParam: 1,
    getNextPageParam: (lastPage) => (lastPage?.has_more ? (lastPage.page || 1) + 1 : undefined),
    enabled: isConnected,
    retry: false,
  });

  const repositories = useMemo(() => {
    const raw = repositoriesQuery.data?.pages?.flatMap((page) => page?.items || []) || [];
    const seen = new Set();
    return raw.filter((item) => {
      const key = item?.id || item?.full_name;
      if (!key || seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  }, [repositoriesQuery.data]);

  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    if (!term) return repositories;
    return repositories.filter((item) =>
      [item.full_name, item.description, item.language]
        .filter(Boolean)
        .some((value) => String(value).toLowerCase().includes(term))
    );
  }, [repositories, search]);

  const startConnect = () => {
    connectMutation?.mutate?.(returnTo);
  };

  const connectError =
    connectMutation?.isError && connectMutation?.error
      ? getApiErrorMessage(connectMutation.error, "Could not start GitHub connection.")
      : null;

  if (state === "unconfigured") {
    return (
      <p className={STATUS_CLASS}>
        GitHub connection is not configured on this server. Enter a repository URL below.
      </p>
    );
  }

  if (state === "loading") {
    return (
      <p role="status" className={STATUS_CLASS}>
        Checking GitHub connection...
      </p>
    );
  }

  if (state === "disconnected") {
    return (
      <div className="space-y-3">
        <p className={STATUS_CLASS}>{GITHUB_SCOPE_DISCLOSURE}</p>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={startConnect}
          isLoading={Boolean(connectMutation?.isPending)}
          leftIcon={<ArrowPathIcon className="h-4 w-4" />}
        >
          Connect GitHub
        </Button>
        {connectError && (
          <p role="alert" className="text-sm text-red-300">
            {connectError}
          </p>
        )}
      </div>
    );
  }

  if (state === "needs_reauthorization") {
    return (
      <div className="space-y-3">
        <div className={STATUS_CLASS}>
          <div className="flex items-center gap-2">
            {connection?.avatar_url ? (
              <img
                src={connection.avatar_url}
                alt=""
                className="h-7 w-7 rounded-full border border-gray-800"
              />
            ) : (
              <UserCircleIcon className="h-7 w-7 text-gray-600" />
            )}
            <span className="text-sm text-white">{connection?.login || "GitHub account"}</span>
          </div>
          <p className="mt-2 inline-flex items-center gap-1.5 text-sm text-amber-300">
            <ExclamationTriangleIcon className="h-4 w-4" />
            Reconnect GitHub required
          </p>
          <p className="mt-1 text-xs text-gray-500">
            Repository browsing is disabled until GitHub is reconnected. You can still enter a
            public repository URL or supply an access token after checking the URL.
          </p>
        </div>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={startConnect}
          isLoading={Boolean(connectMutation?.isPending)}
          leftIcon={<ArrowPathIcon className="h-4 w-4" />}
        >
          Reconnect GitHub
        </Button>
        {connectError && (
          <p role="alert" className="text-sm text-red-300">
            {connectError}
          </p>
        )}
      </div>
    );
  }

  const listError = repositoriesQuery.isError
    ? getApiErrorMessage(repositoriesQuery.error, "Could not load GitHub repositories.")
    : null;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-onyx border border-gray-800/80 bg-[#0b0c0d] px-3.5 py-2.5">
        <div className="flex min-w-0 items-center gap-2.5">
          {connection?.avatar_url ? (
            <img
              src={connection.avatar_url}
              alt=""
              className="h-8 w-8 rounded-full border border-gray-800"
            />
          ) : (
            <UserCircleIcon className="h-8 w-8 text-gray-600" />
          )}
          <div className="min-w-0">
            <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
              Connected GitHub account
            </p>
            <p className="truncate text-sm text-white">{connection?.login || "GitHub account"}</p>
          </div>
        </div>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={startConnect}
          isLoading={Boolean(connectMutation?.isPending)}
        >
          Reconnect GitHub
        </Button>
      </div>

      {connectError && (
        <p role="alert" className="text-sm text-red-300">
          {connectError}
        </p>
      )}

      <div>
        <label
          htmlFor="github-repo-search"
          className="mb-1.5 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500"
        >
          Search loaded repositories
        </label>
        <input
          id="github-repo-search"
          type="search"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="Filter by name, description, or language"
          autoComplete="off"
          className="w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3.5 py-2 text-sm text-white placeholder:text-gray-600 focus:border-brass-400/50 focus:outline-none focus:ring-1 focus:ring-brass-400/30"
        />
      </div>

      {repositoriesQuery.isLoading ? (
        <p role="status" className="text-sm text-gray-500">
          Loading repositories...
        </p>
      ) : listError ? (
        <div role="alert" className="rounded-onyx border border-red-500/25 bg-red-500/[0.05] p-3.5">
          <p className="text-sm text-red-300">{listError}</p>
        </div>
      ) : repositories.length === 0 ? (
        <p role="status" className={STATUS_CLASS}>
          No repositories found for this GitHub account.
        </p>
      ) : filtered.length === 0 ? (
        <p role="status" className={STATUS_CLASS}>
          No loaded repositories match your search.
        </p>
      ) : (
        <ul aria-label="GitHub repositories" className="space-y-2">
          {filtered.map((repo) => (
            <li key={repo.id || repo.full_name}>
              <button
                type="button"
                onClick={() => onSelect?.(repo)}
                className="w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] p-3 text-left transition-colors hover:border-brass-500/30 hover:bg-brass-500/[0.04] focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
              >
                <span className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-medium text-white">{repo.full_name}</span>
                  <span
                    className={`rounded-full border px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-eyebrow ${
                      repo.private
                        ? "border-amber-500/25 bg-amber-500/[0.07] text-amber-300"
                        : "border-green-500/25 bg-green-500/[0.06] text-green-300"
                    }`}
                  >
                    {repo.private ? "Private" : "Public"}
                  </span>
                  {repo.archived && (
                    <span className="rounded-full border border-gray-700 bg-gray-800/60 px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-eyebrow text-gray-400">
                      Archived
                    </span>
                  )}
                  {repo.language && (
                    <span className="font-mono text-[10px] text-gray-500">{repo.language}</span>
                  )}
                </span>
                {repo.description && (
                  <span className="mt-1 block text-xs leading-relaxed text-gray-500">
                    {repo.description}
                  </span>
                )}
              </button>
            </li>
          ))}
        </ul>
      )}

      {repositoriesQuery.hasNextPage && !listError && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-onyx border border-gray-800/80 bg-[#0b0c0d] px-3.5 py-2.5">
          <p className="text-xs text-gray-500">
            More repositories may be available. Load more to see them.
          </p>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => repositoriesQuery.fetchNextPage()}
            isLoading={repositoriesQuery.isFetchingNextPage}
          >
            Load more
          </Button>
        </div>
      )}
    </div>
  );
};

export default GitHubRepositoryPicker;
```

Create `frontend/src/components/projects/GitHubRepositoryPicker.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("../../services/api", async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    githubIntegrationAPI: {
      getStatus: vi.fn(),
      connect: vi.fn(),
      getRepositories: vi.fn(),
      disconnect: vi.fn(),
    },
  };
});

const { githubIntegrationAPI } = await import("../../services/api");
const { GITHUB_SCOPE_DISCLOSURE } = await import("../../utils/githubIntegration");
const { default: GitHubRepositoryPicker } = await import("./GitHubRepositoryPicker");

const REPO_ALPHA = {
  id: "1",
  full_name: "acme/alpha",
  html_url: "https://github.com/acme/alpha",
  description: "Alpha service",
  private: true,
  default_branch: "main",
  language: "TypeScript",
  archived: false,
  updated_at: "2026-12-18T00:00:00Z",
};

const REPO_BETA = {
  id: "2",
  full_name: "acme/beta",
  html_url: "https://github.com/acme/beta",
  description: "Beta tool",
  private: false,
  default_branch: "main",
  language: "Python",
  archived: true,
  updated_at: "2026-12-18T00:00:00Z",
};

function makeIntegration(overrides = {}) {
  return {
    configured: true,
    state: "connected",
    connection: {
      login: "octocat",
      avatar_url: "https://avatars.example/octocat.png",
      scopes: ["repo"],
    },
    dependentProjects: [],
    connectMutation: { mutate: vi.fn(), isPending: false, isError: false, error: null },
    disconnectMutation: { mutate: vi.fn(), isPending: false },
    statusQuery: { refetch: vi.fn() },
    ...overrides,
  };
}

function renderPicker(integration, props = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <GitHubRepositoryPicker integration={integration} {...props} />
    </QueryClientProvider>
  );
}

describe("GitHubRepositoryPicker", () => {
  beforeEach(() => vi.clearAllMocks());

  it("hides Connect and shows only explanatory text when unconfigured", () => {
    renderPicker(makeIntegration({ configured: false, state: "unconfigured", connection: null }));
    expect(
      screen.getByText(
        "GitHub connection is not configured on this server. Enter a repository URL below."
      )
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Connect GitHub/i })).toBeNull();
    expect(githubIntegrationAPI.getRepositories).not.toHaveBeenCalled();
  });

  it("shows the scope disclosure and starts connect with the return path when disconnected", () => {
    const integration = makeIntegration({ state: "disconnected", connection: null });
    renderPicker(integration, { returnTo: "/settings?tab=api" });
    expect(screen.getByText(GITHUB_SCOPE_DISCLOSURE)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Connect GitHub" }));
    expect(integration.connectMutation.mutate).toHaveBeenCalledWith("/settings?tab=api");
    expect(githubIntegrationAPI.getRepositories).not.toHaveBeenCalled();
  });

  it("names the account, marks reconnect required, and disables browsing when reauthorization is needed", () => {
    const integration = makeIntegration({ state: "needs_reauthorization" });
    renderPicker(integration);
    expect(screen.getByText("octocat")).toBeInTheDocument();
    expect(screen.getByText("Reconnect GitHub required")).toBeInTheDocument();
    expect(screen.queryByLabelText("Search loaded repositories")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Reconnect GitHub" }));
    expect(integration.connectMutation.mutate).toHaveBeenCalledWith("/projects/new");
    expect(githubIntegrationAPI.getRepositories).not.toHaveBeenCalled();
  });

  it("lists loaded repositories with visibility, language, archived state and selects metadata only", async () => {
    githubIntegrationAPI.getRepositories.mockResolvedValue({
      items: [REPO_ALPHA, REPO_BETA],
      page: 1,
      has_more: false,
    });
    const onSelect = vi.fn();
    renderPicker(makeIntegration(), { onSelect });
    const alpha = await screen.findByRole("button", { name: /acme\/alpha/ });
    expect(alpha).toHaveTextContent("Private");
    expect(alpha).toHaveTextContent("TypeScript");
    const beta = screen.getByRole("button", { name: /acme\/beta/ });
    expect(beta).toHaveTextContent("Public");
    expect(beta).toHaveTextContent("Archived");
    fireEvent.click(alpha);
    expect(onSelect).toHaveBeenCalledWith(REPO_ALPHA);
    expect(screen.queryByText(/More repositories may be available/)).toBeNull();
  });

  it("filters only loaded pages and exposes Load more while has_more is true", async () => {
    githubIntegrationAPI.getRepositories
      .mockResolvedValueOnce({ items: [REPO_ALPHA], page: 1, has_more: true })
      .mockResolvedValueOnce({ items: [REPO_BETA], page: 2, has_more: false });
    renderPicker(makeIntegration(), { onSelect: vi.fn() });
    await screen.findByRole("button", { name: /acme\/alpha/ });
    expect(githubIntegrationAPI.getRepositories).toHaveBeenCalledTimes(1);
    expect(githubIntegrationAPI.getRepositories).toHaveBeenCalledWith(1);
    expect(
      screen.getByText("More repositories may be available. Load more to see them.")
    ).toBeInTheDocument();

    const search = screen.getByLabelText("Search loaded repositories");
    fireEvent.change(search, { target: { value: "beta" } });
    expect(screen.queryByRole("button", { name: /acme\/alpha/ })).toBeNull();
    expect(screen.getByText("No loaded repositories match your search.")).toBeInTheDocument();
    expect(githubIntegrationAPI.getRepositories).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "Load more" }));
    await screen.findByRole("button", { name: /acme\/beta/ });
    expect(githubIntegrationAPI.getRepositories).toHaveBeenLastCalledWith(2);
    expect(
      screen.queryByText("More repositories may be available. Load more to see them.")
    ).toBeNull();
  });

  it("shows safe API errors and offers reconnect on 409 without leaking details", async () => {
    githubIntegrationAPI.getRepositories.mockRejectedValueOnce({
      response: { status: 409, data: { detail: "Reconnect GitHub to continue." } },
    });
    renderPicker(makeIntegration());
    expect(await screen.findByRole("alert")).toHaveTextContent("Reconnect GitHub to continue.");
    expect(screen.getByRole("button", { name: "Reconnect GitHub" })).toBeInTheDocument();
    expect(screen.queryByText(/token/i)).toBeNull();
  });
});
```

- [ ] **Step 3: Run targeted tests and commit**

Run:

```powershell
cd frontend
npx vitest run src/components/projects/RepositoryBranchCombobox.test.jsx src/components/projects/GitHubRepositoryPicker.test.jsx
```

Expected: 2 files pass; 12 tests passed (6 combobox, 6 picker).

Commit:

```powershell
git add frontend/src/components/projects/RepositoryBranchCombobox.jsx frontend/src/components/projects/RepositoryBranchCombobox.test.jsx frontend/src/components/projects/GitHubRepositoryPicker.jsx frontend/src/components/projects/GitHubRepositoryPicker.test.jsx
git commit -m "feat: add branch combobox and GitHub repository picker"
```

---

### Task 17: Add pure project setup helpers

**Files:**
- Create: `frontend/src/components/projects/projectSetupHelpers.js`
- Create: `frontend/src/components/projects/projectSetupHelpers.test.js`

**Interfaces:**
- Consumes: `PROJECT_DEFAULT_SCANNERS`, `normalizeProjectScanners` from `frontend/src/utils/scanTypes.js`; `CUSTOM_CATEGORY_SELECT_VALUE`, `categoryLabelForValue`, `validateCustomCategory` from `frontend/src/utils/projectCategory.js`; Task 11 inspection response shape and Task 7 request contract.
- Produces:
  - `createSetupState(project = null)` — one state shape for create and edit. Create starts with empty `name`/`description`/`category`/`repository.url`/`repository.branch`; edit loads saved values with `name_pristine: false`, `description_pristine: false`, `category_touched: true`, and the saved credential source.
  - `setupFormReducer(state, action)` — actions `SET_FIELD`, `SET_REPOSITORY_URL`, `SET_BRANCH`, `SET_TOKEN`, `SET_CATEGORY`, `SET_CUSTOM_CATEGORY`, `TOUCH_CATEGORY`, `APPLY_SUGGESTION`, `APPLY_INSPECTION`, `SET_CREDENTIAL_ACTION`, `BEGIN_TOKEN_CHECK`, `TOKEN_VERIFIED`, `TOGGLE_SCANNER`, `SET_SCAN_FIELD`, `ADD_TAG`, `REMOVE_TAG`, `MARK_SAVED`.
  - `applyInspectionResult(state, inspection, { mode })` — chooses branch (preserve existing if present, else default, else first; empty when no branches), autofills name/description only while pristine in create mode, applies category suggestion only while category untouched in create mode, and never suggests/overwrites in edit mode.
  - `getSetupMissingRequirements(state, { mode, project, inspectionState, githubState })` — returns safe missing-requirement strings; edit metadata-only saves are allowed without a ready inspection unless URL, branch, or credential action changes.
  - `buildProjectPayload(state, { mode, project, inspectionState })` — emits create/edit payloads with top-level `access_token`/`use_github_connection`/`clear_credential`, never `repository.access_token`, never `scan_paths`/`exclude_paths`/`scan_schedule`, and only includes `repository` on edit when URL or branch changed.
  - `humanizeRepositoryName`, `repositoryUrlFromGitHubItem`, `isCanonicalGitHubUrl`, `getEditCategorySuggestion`, `getSummaryAccessLabel`, `getSummaryRepositoryName`, `getSummaryCategoryLabel`, and exported copy constants `MISSING_REQUIREMENTS`, `EMPTY_REPOSITORY_MESSAGE`, `URL_CHANGE_CREDENTIAL_WARNING`.

- [ ] **Step 1: Write the helper tests**

Create `frontend/src/components/projects/projectSetupHelpers.test.js`:

```js
import { describe, it, expect } from "vitest";
import {
  MISSING_REQUIREMENTS,
  EMPTY_REPOSITORY_MESSAGE,
  URL_CHANGE_CREDENTIAL_WARNING,
  createSetupState,
  setupFormReducer,
  applyInspectionResult,
  getSetupMissingRequirements,
  buildProjectPayload,
  humanizeRepositoryName,
  repositoryUrlFromGitHubItem,
  isCanonicalGitHubUrl,
  getEditCategorySuggestion,
  getSummaryAccessLabel,
  getSummaryRepositoryName,
  getSummaryCategoryLabel,
} from "./projectSetupHelpers";

const READY_PUBLIC = {
  status: "ready",
  result: {
    status: "ready",
    provider: "github",
    visibility: "public",
    credential_used: "none",
    default_branch: "main",
    branches: ["release", "main", "dev"].sort(),
    branches_truncated: false,
    repository: {
      name: "billing-api",
      full_name: "acme/billing-api",
      description: "Billing API",
      language: "Python",
      topics: ["api"],
      is_private: false,
    },
    category_suggestion: {
      category: "api_service",
      custom_category: null,
      label: "API Service",
      reason: "Suggested from repository name suffix -api",
    },
  },
};

const READY_PRIVATE_CONNECTION = {
  status: "ready",
  result: {
    ...READY_PUBLIC.result,
    visibility: "private",
    credential_used: "github_connection",
    repository: { ...READY_PUBLIC.result.repository, is_private: true },
  },
};

const PROJECT = {
  id: "p1",
  name: "Saved Project",
  description: "Saved description",
  category: "web_application",
  custom_category: null,
  priority: "high",
  status: "active",
  tags: ["prod"],
  repository: {
    url: "https://github.com/acme/web",
    branch: "main",
    credential_source: "token",
    has_saved_token: true,
    scan_paths: ["/src"],
    exclude_paths: ["/docs"],
  },
  scan_config: {
    enabled_scanners: ["sast", "secrets", "dependency"],
    auto_scan_on_push: true,
    scan_timeout_minutes: 45,
    scan_schedule: "0 2 * * *",
  },
};

function reduce(state, ...actions) {
  return actions.reduce((current, action) => setupFormReducer(current, action), state);
}

describe("projectSetupHelpers state", () => {
  it("builds a blank create state with all repository scanners enabled and no default category", () => {
    const state = createSetupState();
    expect(state.category).toBe("");
    expect(state.repository).toEqual({ url: "", branch: "", access_token: "" });
    expect(state.scan_config.enabled_scanners).toEqual(["sast", "secrets", "dependency"]);
    expect(state.name_pristine).toBe(true);
    expect(state.description_pristine).toBe(true);
    expect(state.category_touched).toBe(false);
    expect(state.has_saved_token).toBe(false);
  });

  it("hydrates edit state from saved project without touching saved hidden fields", () => {
    const state = createSetupState(PROJECT);
    expect(state.name).toBe("Saved Project");
    expect(state.repository.url).toBe("https://github.com/acme/web");
    expect(state.repository.branch).toBe("main");
    expect(state.repository.access_token).toBe("");
    expect(state.has_saved_token).toBe(true);
    expect(state.credential_source).toBe("token");
    expect(state.name_pristine).toBe(false);
    expect(state.category_touched).toBe(true);
    expect(state.scan_config.auto_scan_on_push).toBe(true);
    expect(state.scan_config.scan_timeout_minutes).toBe(45);
  });

  it("hydrates a custom category as an active custom input", () => {
    const state = createSetupState({
      ...PROJECT,
      category: "other",
      custom_category: "Internal Tools",
    });
    expect(state.custom_category_active).toBe(true);
    expect(state.custom_category).toBe("Internal Tools");
  });

  it("clears URL-derived values but preserves user-touched metadata on URL change", () => {
    const state = reduce(
      createSetupState(),
      { type: "SET_FIELD", field: "name", value: "My Name" },
      { type: "SET_BRANCH", value: "main" },
      { type: "SET_TOKEN", value: "temp-token" },
      { type: "SET_CATEGORY", category: "other", custom_category: "" },
      { type: "SET_CUSTOM_CATEGORY", value: "Custom Kind" },
      { type: "TOKEN_VERIFIED" },
      { type: "SET_REPOSITORY_URL", value: "https://github.com/acme/new" }
    );
    expect(state.name).toBe("My Name");
    expect(state.repository.branch).toBe("");
    expect(state.repository.access_token).toBe("");
    expect(state.token_verified).toBe(false);
    expect(state.category).toBe("other");
    expect(state.custom_category_active).toBe(true);
    expect(state.custom_category).toBe("Custom Kind");
  });

  it("clears pristine autofill, untouched suggestion, branch and token on URL change", () => {
    let state = reduce(createSetupState(), ...[]);
    state = applyInspectionResult(state, READY_PUBLIC, { mode: "create" });
    expect(state.name).toBe("Billing Api");
    expect(state.category).toBe("api_service");
    expect(state.repository.branch).toBe("main");
    state = reduce(
      state,
      { type: "SET_TOKEN", value: "temp" },
      { type: "SET_REPOSITORY_URL", value: "" }
    );
    expect(state.name).toBe("");
    expect(state.description).toBe("");
    expect(state.category).toBe("");
    expect(state.suggestion_reason).toBe("");
    expect(state.repository.branch).toBe("");
    expect(state.repository.access_token).toBe("");
  });

  it("keeps touched name and category when URL changes", () => {
    let state = applyInspectionResult(createSetupState(), READY_PUBLIC, { mode: "create" });
    state = reduce(
      state,
      { type: "SET_FIELD", field: "name", value: "Custom" },
      { type: "SET_FIELD", field: "description", value: "Mine" },
      { type: "SET_CATEGORY", category: "library", custom_category: "" },
      { type: "SET_REPOSITORY_URL", value: "https://github.com/acme/other" }
    );
    expect(state.name).toBe("Custom");
    expect(state.description).toBe("Mine");
    expect(state.category).toBe("library");
  });
});

describe("projectSetupHelpers inspection application and category rules", () => {
  it("selects default branch, autofills only pristine fields, and applies untouched suggestion in create mode", () => {
    const state = setupFormReducer(createSetupState(), {
      type: "APPLY_INSPECTION",
      inspection: READY_PUBLIC,
      mode: "create",
    });
    expect(state.repository.branch).toBe("main");
    expect(state.name).toBe("Billing Api");
    expect(state.description).toBe("Billing API");
    expect(state.category).toBe("api_service");
    expect(state.suggestion_reason).toBe("Suggested from repository name suffix -api");
  });

  it("does not overwrite touched metadata or category and never applies suggestions in edit mode", () => {
    let state = reduce(
      createSetupState(),
      { type: "SET_FIELD", field: "name", value: "Picked" },
      { type: "SET_FIELD", field: "description", value: "Chosen" },
      { type: "SET_CATEGORY", category: "other", custom_category: "" },
      { type: "SET_CUSTOM_CATEGORY", value: "Custom Kind" }
    );
    state = applyInspectionResult(state, READY_PUBLIC, { mode: "create" });
    expect(state.name).toBe("Picked");
    expect(state.description).toBe("Chosen");
    expect(state.category).toBe("other");
    expect(state.custom_category_active).toBe(true);
    expect(state.custom_category).toBe("Custom Kind");

    const editState = applyInspectionResult(createSetupState(PROJECT), READY_PUBLIC, {
      mode: "edit",
    });
    expect(editState.category).toBe("web_application");
    expect(editState.name).toBe("Saved Project");
    expect(editState.repository.branch).toBe("main");
  });

  it("preserves an existing valid branch selection and falls back to default otherwise", () => {
    let state = reduce(createSetupState(), { type: "SET_BRANCH", value: "release" });
    state = applyInspectionResult(state, READY_PUBLIC, { mode: "create" });
    expect(state.repository.branch).toBe("release");
    state = reduce(state, { type: "SET_BRANCH", value: "gone" });
    state = applyInspectionResult(state, READY_PUBLIC, { mode: "create" });
    expect(state.repository.branch).toBe("main");
  });

  it("handles an empty repository without inventing a branch", () => {
    const empty = {
      status: "ready",
      result: { ...READY_PUBLIC.result, default_branch: null, branches: [] },
    };
    const state = applyInspectionResult(createSetupState(), empty, { mode: "create" });
    expect(state.repository.branch).toBe("");
  });

  it("returns edit-only suggestions only when they differ from the saved category", () => {
    const state = createSetupState(PROJECT);
    expect(getEditCategorySuggestion(state, READY_PUBLIC.result.category_suggestion)).toEqual(
      READY_PUBLIC.result.category_suggestion
    );
    const matching = { ...PROJECT, category: "api_service" };
    expect(
      getEditCategorySuggestion(createSetupState(matching), READY_PUBLIC.result.category_suggestion)
    ).toBeNull();
    expect(getEditCategorySuggestion(state, null)).toBeNull();
  });

  it("humanizes repository names and converts canonical GitHub items to URLs", () => {
    expect(humanizeRepositoryName("billing-api")).toBe("Billing Api");
    expect(humanizeRepositoryName("acme/my-tool_v2.git")).toBe("My Tool V2");
    expect(humanizeRepositoryName("myAwesomeRepo")).toBe("My Awesome Repo");
    expect(humanizeRepositoryName("")).toBe("");
    expect(repositoryUrlFromGitHubItem({ html_url: "https://github.com/acme/app" })).toBe(
      "https://github.com/acme/app"
    );
    expect(repositoryUrlFromGitHubItem({ full_name: "acme/app" })).toBe(
      "https://github.com/acme/app"
    );
    expect(repositoryUrlFromGitHubItem({})).toBe("");
  });

  it("accepts only strict canonical https://github.com/owner/repo URLs", () => {
    expect(isCanonicalGitHubUrl("https://github.com/acme/app")).toBe(true);
    expect(isCanonicalGitHubUrl("https://github.com/acme/app.git")).toBe(true);
    for (const value of [
      "http://github.com/acme/app",
      "https://www.github.com/acme/app",
      "https://github.com/acme/app/extra",
      "https://github.com/acme",
      "https://user:pass@github.com/acme/app",
      "https://github.com:443/acme/app",
      "https://github.com/acme/app?x=1",
      "https://github.com/acme/app#x",
      "https://gitlab.com/acme/app",
      "https://github.com/-bad/app",
    ]) {
      expect(isCanonicalGitHubUrl(value), value).toBe(false);
    }
  });
});

describe("projectSetupHelpers requirements and payloads", () => {
  it("requires ready inspection, branch, category, scanner, and timeout for create", () => {
    const state = createSetupState();
    expect(getSetupMissingRequirements(state, { mode: "create" })).toEqual([
      MISSING_REQUIREMENTS.NAME,
      MISSING_REQUIREMENTS.REPO_URL,
      MISSING_REQUIREMENTS.CATEGORY,
    ]);

    const blank = createSetupState();
    const inspected = reduce(
      applyInspectionResult(
        {
          ...blank,
          name: "App",
          name_pristine: false,
          description_pristine: false,
          repository: { ...blank.repository, url: "https://github.com/acme/billing-api" },
        },
        READY_PUBLIC,
        { mode: "create" }
      ),
      { type: "SET_SCAN_FIELD", field: "scan_timeout_minutes", value: 200 },
      { type: "TOGGLE_SCANNER", scanner: "sast" },
      { type: "TOGGLE_SCANNER", scanner: "secrets" },
      { type: "TOGGLE_SCANNER", scanner: "dependency" }
    );
    expect(
      getSetupMissingRequirements(inspected, { mode: "create", inspectionState: READY_PUBLIC })
    ).toEqual([MISSING_REQUIREMENTS.SCANNERS, MISSING_REQUIREMENTS.TIMEOUT]);
    expect(
      getSetupMissingRequirements(
        {
          ...state,
          name: "App",
          category: "web_application",
          repository: { ...state.repository, url: "https://github.com/acme/app" },
        },
        { mode: "create", inspectionState: { status: "checking" } }
      )
    ).toEqual([MISSING_REQUIREMENTS.REPO_CHECK]);
  });

  it("blocks create for empty repositories and invalid custom categories", () => {
    const empty = {
      status: "ready",
      result: { ...READY_PUBLIC.result, default_branch: null, branches: [] },
    };
    const state = reduce(
      { ...createSetupState(), name: "App" },
      { type: "SET_REPOSITORY_URL", value: "https://github.com/acme/empty" },
      { type: "SET_CATEGORY", category: "other", custom_category: "" },
      { type: "SET_CUSTOM_CATEGORY", value: "x".repeat(51) }
    );
    const missing = getSetupMissingRequirements(state, {
      mode: "create",
      inspectionState: empty,
    });
    expect(missing).toContain(EMPTY_REPOSITORY_MESSAGE);
    expect(missing).toContain(
      "Custom category must be 1-50 characters without control characters."
    );
  });

  it("allows metadata-only edit without inspection but requires inspection for URL or branch changes", () => {
    const edit = createSetupState(PROJECT);
    expect(getSetupMissingRequirements(edit, { mode: "edit", project: PROJECT })).toEqual([]);

    const changedUrl = reduce(edit, {
      type: "SET_REPOSITORY_URL",
      value: "https://github.com/acme/new",
    });
    expect(
      getSetupMissingRequirements(changedUrl, {
        mode: "edit",
        project: PROJECT,
        inspectionState: { status: "checking" },
      })
    ).toContain(MISSING_REQUIREMENTS.REPO_CHECK);

    const changedBranch = reduce(edit, { type: "SET_BRANCH", value: "dev" });
    expect(
      getSetupMissingRequirements(changedBranch, {
        mode: "edit",
        project: PROJECT,
        inspectionState: READY_PUBLIC,
      })
    ).toEqual([]);
  });

  it("requires a verified explicit token for replacement and checks connection eligibility", () => {
    let edit = reduce(createSetupState(PROJECT), {
      type: "SET_CREDENTIAL_ACTION",
      action: "replace_token",
    });
    expect(getSetupMissingRequirements(edit, { mode: "edit", project: PROJECT })).toContain(
      "Enter an access token."
    );
    edit = reduce(edit, { type: "SET_TOKEN", value: "new-token" });
    expect(getSetupMissingRequirements(edit, { mode: "edit", project: PROJECT })).toContain(
      MISSING_REQUIREMENTS.TOKEN_CHECK
    );
    edit = reduce(edit, { type: "BEGIN_TOKEN_CHECK", edit: true }, { type: "TOKEN_VERIFIED" });
    expect(
      getSetupMissingRequirements(edit, {
        mode: "edit",
        project: PROJECT,
        inspectionState: {
          status: "ready",
          result: { ...READY_PUBLIC.result, credential_used: "explicit_token" },
        },
      })
    ).toEqual([]);

    const useConnection = reduce(createSetupState(PROJECT), {
      type: "SET_CREDENTIAL_ACTION",
      action: "use_connection",
    });
    expect(
      getSetupMissingRequirements(useConnection, {
        mode: "edit",
        project: PROJECT,
        githubState: "disconnected",
      })
    ).toContain("Connect GitHub before using the GitHub connection.");

    const nonGithub = reduce(
      createSetupState({
        ...PROJECT,
        repository: { ...PROJECT.repository, url: "https://gitlab.com/acme/app" },
      }),
      { type: "SET_CREDENTIAL_ACTION", action: "use_connection" }
    );
    expect(
      getSetupMissingRequirements(nonGithub, {
        mode: "edit",
        project: {
          ...PROJECT,
          repository: { ...PROJECT.repository, url: "https://gitlab.com/acme/app" },
        },
        githubState: "connected",
      })
    ).toContain(
      "GitHub connection can only be used with https://github.com/owner/repo repositories."
    );
  });

  it("builds a create payload with top-level token or connection fields and only functional inputs", () => {
    const blank = createSetupState();
    let state = applyInspectionResult(
      {
        ...blank,
        name: "Billing",
        name_pristine: false,
        repository: { ...blank.repository, url: "https://github.com/acme/billing-api" },
      },
      READY_PUBLIC,
      { mode: "create" }
    );
    let payload = buildProjectPayload(state, { mode: "create", inspectionState: READY_PUBLIC });
    expect(payload).toEqual({
      name: "Billing",
      description: "Billing API",
      category: "api_service",
      custom_category: null,
      priority: "medium",
      tags: [],
      repository: { url: "https://github.com/acme/billing-api", branch: "main" },
      scan_config: {
        enabled_scanners: ["sast", "secrets", "dependency"],
        auto_scan_on_push: false,
        scan_timeout_minutes: 60,
      },
    });
    expect(payload.repository.access_token).toBeUndefined();

    state = reduce(
      state,
      { type: "SET_REPOSITORY_URL", value: "https://github.com/acme/private" },
      { type: "SET_BRANCH", value: "main" },
      { type: "SET_CATEGORY", category: "other", custom_category: "" },
      { type: "SET_CUSTOM_CATEGORY", value: "  Internal   Tools  " },
      { type: "SET_TOKEN", value: "  explicit-token  " },
      { type: "BEGIN_TOKEN_CHECK", edit: false },
      { type: "TOKEN_VERIFIED" }
    );
    const privateReady = {
      status: "ready",
      result: { ...READY_PUBLIC.result, visibility: "private", credential_used: "explicit_token" },
    };
    payload = buildProjectPayload(state, { mode: "create", inspectionState: privateReady });
    expect(payload.access_token).toBe("explicit-token");
    expect(payload.use_github_connection).toBeUndefined();
    expect(payload.custom_category).toBe("Internal Tools");
    expect(payload).not.toHaveProperty("status");
    expect(payload.scan_config).not.toHaveProperty("scan_schedule");

    const connectionState = reduce(state, { type: "SET_CREDENTIAL_ACTION", action: "keep" });
    const connectionPayload = buildProjectPayload(connectionState, {
      mode: "create",
      inspectionState: READY_PRIVATE_CONNECTION,
    });
    expect(connectionPayload.use_github_connection).toBe(true);
    expect(connectionPayload.access_token).toBeUndefined();
  });

  it("builds minimal edit payloads for metadata-only, credential, and URL/branch changes", () => {
    const edit = createSetupState(PROJECT);
    let payload = buildProjectPayload(edit, { mode: "edit", project: PROJECT });
    expect(payload).toEqual({
      name: "Saved Project",
      description: "Saved description",
      category: "web_application",
      custom_category: null,
      priority: "high",
      status: "active",
      tags: ["prod"],
      scan_config: {
        enabled_scanners: ["sast", "secrets", "dependency"],
        auto_scan_on_push: true,
        scan_timeout_minutes: 45,
      },
    });
    expect(payload).not.toHaveProperty("repository");
    expect(payload).not.toHaveProperty("access_token");
    expect(payload).not.toHaveProperty("clear_credential");

    payload = buildProjectPayload(
      reduce(edit, { type: "SET_CREDENTIAL_ACTION", action: "remove_token" }),
      { mode: "edit", project: PROJECT }
    );
    expect(payload.clear_credential).toBe(true);
    expect(payload).not.toHaveProperty("repository");

    payload = buildProjectPayload(
      reduce(
        edit,
        { type: "SET_REPOSITORY_URL", value: "https://github.com/acme/new" },
        { type: "SET_BRANCH", value: "dev" }
      ),
      { mode: "edit", project: PROJECT, inspectionState: READY_PUBLIC }
    );
    expect(payload.repository).toEqual({ url: "https://github.com/acme/new", branch: "dev" });
    expect(payload).not.toHaveProperty("clear_credential");

    const connectionEdit = buildProjectPayload(
      reduce(
        edit,
        { type: "SET_REPOSITORY_URL", value: "https://github.com/acme/private" },
        { type: "SET_BRANCH", value: "main" }
      ),
      {
        mode: "edit",
        project: PROJECT,
        inspectionState: READY_PRIVATE_CONNECTION,
      }
    );
    expect(connectionEdit.repository).toEqual({
      url: "https://github.com/acme/private",
      branch: "main",
    });
    expect(connectionEdit.use_github_connection).toBe(true);
  });

  it("describes summary access states and repository names honestly", () => {
    expect(getSummaryAccessLabel({ url: "", inspectionState: { status: "idle" } })).toBe(
      "Not selected"
    );
    expect(
      getSummaryAccessLabel({
        url: "https://github.com/a/b",
        inspectionState: { status: "checking" },
      })
    ).toBe("Checking");
    expect(
      getSummaryAccessLabel({
        url: "https://github.com/a/b",
        inspectionState: { status: "credential_required" },
      })
    ).toBe("Token required");
    expect(
      getSummaryAccessLabel({
        url: "https://github.com/a/b",
        inspectionState: { status: "unreachable" },
      })
    ).toBe("Unreachable");
    expect(
      getSummaryAccessLabel({ url: "https://github.com/a/b", inspectionState: READY_PUBLIC })
    ).toBe("Public");
    expect(
      getSummaryAccessLabel({
        url: "https://github.com/a/b",
        inspectionState: READY_PRIVATE_CONNECTION,
      })
    ).toBe("Private");
    expect(getSummaryRepositoryName(READY_PUBLIC)).toBe("acme/billing-api");
    expect(getSummaryRepositoryName({ status: "checking" })).toBe("Not selected");
    expect(getSummaryCategoryLabel(createSetupState())).toBe("Not selected");
    expect(getSummaryCategoryLabel(createSetupState(PROJECT))).toBe("Web Application");
    expect(
      getSummaryCategoryLabel(
        createSetupState({ ...PROJECT, category: "other", custom_category: "Internal Tools" })
      )
    ).toBe("Internal Tools");
    expect(URL_CHANGE_CREDENTIAL_WARNING).toContain("clears the saved token or GitHub connection");
  });
});
```

- [ ] **Step 2: Run the test and confirm failure**

Run: `cd frontend; npx vitest run src/components/projects/projectSetupHelpers.test.js`

Expected: fails because `projectSetupHelpers.js` does not exist.

- [ ] **Step 3: Implement the helpers**

Create `frontend/src/components/projects/projectSetupHelpers.js`:

```js
import { PROJECT_DEFAULT_SCANNERS, normalizeProjectScanners } from "../../utils/scanTypes";
import {
  CUSTOM_CATEGORY_SELECT_VALUE,
  categoryLabelForValue,
  validateCustomCategory,
} from "../../utils/projectCategory";

export const EMPTY_REPOSITORY_MESSAGE =
  "This repository has no branches yet. Push a commit before creating a project.";
export const URL_CHANGE_CREDENTIAL_WARNING =
  "Changing the repository URL clears the saved token or GitHub connection unless a new credential is verified before saving.";
export const MISSING_REQUIREMENTS = {
  NAME: "Project name is required.",
  REPO_URL: "Repository URL is required.",
  REPO_CHECK: "Repository must be checked successfully.",
  BRANCH: "Choose a branch.",
  CATEGORY: "Choose a category.",
  SCANNERS: "Enable at least one scanner.",
  TIMEOUT: "Scan timeout must be between 5 and 180 minutes.",
  TOKEN_REQUIRED: "Enter an access token.",
  TOKEN_CHECK: "Check the access token before saving.",
};

const SCAN_TIMEOUT_MIN = 5;
const SCAN_TIMEOUT_MAX = 180;
const GITHUB_SEGMENT = /^[A-Za-z0-9._-]+$/;

export function isCanonicalGitHubUrl(url) {
  const raw = typeof url === "string" ? url.trim() : "";
  if (!raw) return false;
  const authorityMatch = /^https:\/\/([^/?#]+)(\/[^?#]*)?$/i.exec(raw);
  if (!authorityMatch || authorityMatch[1].toLowerCase() !== "github.com") return false;
  let parsed;
  try {
    parsed = new URL(raw);
  } catch {
    return false;
  }
  if (parsed.protocol !== "https:" || parsed.hostname.toLowerCase() !== "github.com") return false;
  if (parsed.username || parsed.password || parsed.port || parsed.search || parsed.hash)
    return false;
  const path = parsed.pathname.replace(/\/+$/, "");
  if (!path.startsWith("/")) return false;
  const parts = path.slice(1).split("/");
  if (parts.length !== 2) return false;
  let [owner, repo] = parts;
  try {
    owner = decodeURIComponent(owner);
    repo = decodeURIComponent(repo);
  } catch {
    return false;
  }
  if (repo.endsWith(".git")) repo = repo.slice(0, -4);
  if (!owner || !repo || owner === "." || owner === ".." || repo === "." || repo === "..") {
    return false;
  }
  if (!GITHUB_SEGMENT.test(owner) || !GITHUB_SEGMENT.test(repo)) return false;
  if (owner.startsWith("-") || repo.startsWith("-")) return false;
  return true;
}

export function humanizeRepositoryName(value) {
  const base = String(value || "")
    .trim()
    .split("/")
    .pop()
    .replace(/\.git$/i, "")
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2");
  const words = base.split(/[-_.\s]+/).filter(Boolean);
  if (!words.length) return "";
  return words.map((word) => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase()).join(" ");
}

export function repositoryUrlFromGitHubItem(item) {
  const htmlUrl = typeof item?.html_url === "string" ? item.html_url.trim() : "";
  if (htmlUrl) return htmlUrl;
  const fullName = typeof item?.full_name === "string" ? item.full_name.trim() : "";
  return fullName ? `https://github.com/${fullName}` : "";
}

export function createSetupState(project = null) {
  const repository = project?.repository || {};
  const source = repository.credential_source || "none";
  const rawUrl = project ? repository.url || project.repository_url || "" : "";
  const savedBranch = project ? repository.branch || "main" : "";
  return {
    name: project?.name || "",
    description: project?.description || "",
    category: project ? project.category || "other" : "",
    custom_category: project?.custom_category || "",
    custom_category_active: Boolean(project?.custom_category),
    priority: project?.priority || "medium",
    status: project?.status || "active",
    tags: [...(project?.tags || [])],
    repository: {
      url: rawUrl,
      branch: savedBranch,
      access_token: "",
    },
    scan_config: {
      enabled_scanners: project
        ? normalizeProjectScanners(project.scan_config?.enabled_scanners)
        : [...PROJECT_DEFAULT_SCANNERS],
      auto_scan_on_push: Boolean(project?.scan_config?.auto_scan_on_push),
      scan_timeout_minutes:
        typeof project?.scan_config?.scan_timeout_minutes === "number"
          ? project.scan_config.scan_timeout_minutes
          : 60,
    },
    name_pristine: !project,
    description_pristine: !project,
    category_touched: Boolean(project),
    suggestion_reason: "",
    has_saved_token: Boolean(repository.has_saved_token || source === "token"),
    credential_source: source,
    credential_action: "keep",
    token_verified: false,
    original_repository: {
      url: rawUrl,
      branch: savedBranch,
    },
    original_credential_source: source,
  };
}

export function setupFormReducer(state, action) {
  switch (action.type) {
    case "SET_FIELD": {
      if (action.field === "name") {
        return { ...state, name: action.value, name_pristine: false };
      }
      if (action.field === "description") {
        return { ...state, description: action.value, description_pristine: false };
      }
      if (action.field === "priority" || action.field === "status") {
        return { ...state, [action.field]: action.value };
      }
      return state;
    }
    case "SET_REPOSITORY_URL": {
      const next = {
        ...state,
        repository: { ...state.repository, url: action.value, branch: "", access_token: "" },
        credential_action: "keep",
        token_verified: false,
      };
      if (state.name_pristine) next.name = "";
      if (state.description_pristine) next.description = "";
      if (!state.category_touched) {
        next.category = "";
        next.custom_category = "";
        next.custom_category_active = false;
        next.suggestion_reason = "";
      }
      return next;
    }
    case "SET_BRANCH":
      return { ...state, repository: { ...state.repository, branch: action.value } };
    case "SET_TOKEN":
      return {
        ...state,
        repository: { ...state.repository, access_token: action.value },
        token_verified: false,
      };
    case "SET_CATEGORY":
      if (action.category === CUSTOM_CATEGORY_SELECT_VALUE) {
        return {
          ...state,
          category: "other",
          custom_category: "",
          custom_category_active: true,
          category_touched: true,
          suggestion_reason: "",
        };
      }
      return {
        ...state,
        category: action.category,
        custom_category: action.category === "other" ? action.custom_category || "" : "",
        custom_category_active: false,
        category_touched: true,
        suggestion_reason: "",
      };
    case "SET_CUSTOM_CATEGORY":
      return {
        ...state,
        category: "other",
        custom_category: action.value,
        custom_category_active: true,
        category_touched: true,
        suggestion_reason: "",
      };
    case "TOUCH_CATEGORY":
      return { ...state, category_touched: true, suggestion_reason: "" };
    case "APPLY_SUGGESTION": {
      const suggestion = action.suggestion;
      if (!suggestion) return state;
      const custom = suggestion.category === "other" ? suggestion.custom_category || "" : "";
      return {
        ...state,
        category: suggestion.category || "other",
        custom_category: custom,
        custom_category_active: Boolean(custom),
        category_touched: true,
        suggestion_reason: suggestion.reason || "",
      };
    }
    case "APPLY_INSPECTION":
      return applyInspectionResult(state, action.inspection, { mode: action.mode });
    case "SET_CREDENTIAL_ACTION":
      return {
        ...state,
        credential_action: action.action,
        repository: { ...state.repository, access_token: "" },
        token_verified: false,
      };
    case "BEGIN_TOKEN_CHECK":
      return {
        ...state,
        credential_action: action.edit ? "replace_token" : state.credential_action,
        token_verified: false,
      };
    case "TOKEN_VERIFIED":
      return { ...state, token_verified: true };
    case "TOGGLE_SCANNER": {
      const selected = state.scan_config.enabled_scanners;
      const enabled_scanners = selected.includes(action.scanner)
        ? selected.filter((scanner) => scanner !== action.scanner)
        : [...selected, action.scanner];
      return { ...state, scan_config: { ...state.scan_config, enabled_scanners } };
    }
    case "SET_SCAN_FIELD":
      return {
        ...state,
        scan_config: { ...state.scan_config, [action.field]: action.value },
      };
    case "ADD_TAG": {
      const tag = String(action.tag || "").trim();
      if (!tag || state.tags.includes(tag)) return state;
      return { ...state, tags: [...state.tags, tag] };
    }
    case "REMOVE_TAG":
      return { ...state, tags: state.tags.filter((tag) => tag !== action.tag) };
    case "MARK_SAVED": {
      const saved = action.project || {};
      const repository = saved.repository || {};
      const savedUrl = repository.url ?? state.repository.url;
      const savedBranch = repository.branch ?? state.repository.branch;
      const savedSource = repository.credential_source ?? state.credential_source ?? "none";
      return {
        ...state,
        repository: { ...state.repository, url: savedUrl, branch: savedBranch, access_token: "" },
        has_saved_token: Boolean(repository.has_saved_token ?? savedSource === "token"),
        credential_source: savedSource,
        credential_action: "keep",
        token_verified: false,
        name_pristine: false,
        description_pristine: false,
        category_touched: true,
        original_repository: { url: savedUrl, branch: savedBranch },
        original_credential_source: savedSource,
      };
    }
    default:
      return state;
  }
}

export function applyInspectionResult(state, inspection, { mode = "create" } = {}) {
  if (!inspection || inspection.status !== "ready" || !inspection.result) return state;
  const result = inspection.result;
  const branches = Array.isArray(result.branches) ? result.branches : [];
  const current = state.repository.branch;
  let branch = "";
  if (branches.length > 0) {
    if (current && branches.includes(current)) branch = current;
    else if (result.branches_truncated && current) branch = current;
    else if (result.default_branch && branches.includes(result.default_branch)) {
      branch = result.default_branch;
    } else branch = branches[0] || "";
  }
  const next = {
    ...state,
    repository: { ...state.repository, branch },
  };
  if (mode !== "create") return next;

  const repository = result.repository || {};
  const repoName =
    repository.name ||
    (typeof repository.full_name === "string" ? repository.full_name.split("/").pop() : "");
  if (next.name_pristine) {
    next.name = repoName ? humanizeRepositoryName(repoName) : "";
  }
  if (next.description_pristine) {
    next.description = repository.description || "";
  }
  if (!next.category_touched && result.category_suggestion) {
    const suggestion = result.category_suggestion;
    const custom = suggestion.category === "other" ? suggestion.custom_category || "" : "";
    next.category = suggestion.category || "";
    next.custom_category = custom;
    next.custom_category_active = Boolean(custom);
    next.suggestion_reason = suggestion.reason || "";
  }
  return next;
}

export function getEditCategorySuggestion(state, suggestion) {
  if (!suggestion || !suggestion.category) return null;
  const sameCategory = state.category === suggestion.category;
  if (!sameCategory) return suggestion;
  if (suggestion.category !== "other") return null;
  const suggestedCustom = suggestion.custom_category || "";
  const currentCustom = state.custom_category_active ? state.custom_category.trim() : "";
  return suggestedCustom === currentCustom ? null : suggestion;
}

function repositoryUrlChanged(state, project) {
  const original = (project?.repository?.url || project?.repository_url || "").trim();
  return state.repository.url.trim() !== original;
}

function repositoryBranchChanged(state, project) {
  const original = project?.repository?.branch || "main";
  return (state.repository.branch || "") !== original;
}

export function getSetupMissingRequirements(
  state,
  { mode = "create", project = null, inspectionState = null, githubState = "unconfigured" } = {}
) {
  const missing = [];
  const status = inspectionState?.status || "idle";
  const result = inspectionState?.result || null;
  const url = state.repository.url.trim();

  if (!state.name.trim()) missing.push(MISSING_REQUIREMENTS.NAME);
  if (!url) missing.push(MISSING_REQUIREMENTS.REPO_URL);

  const urlChanged = mode === "edit" && repositoryUrlChanged(state, project);
  const branchChanged = mode === "edit" && repositoryBranchChanged(state, project);
  const requiresInspection = mode === "create" || urlChanged || branchChanged;

  if (requiresInspection && url) {
    if (status !== "ready" || !result) {
      missing.push(MISSING_REQUIREMENTS.REPO_CHECK);
    } else if (!Array.isArray(result.branches) || result.branches.length === 0) {
      missing.push(EMPTY_REPOSITORY_MESSAGE);
    } else if (!state.repository.branch) {
      missing.push(MISSING_REQUIREMENTS.BRANCH);
    }
  }

  const action = state.credential_action || "keep";
  const token = state.repository.access_token.trim();
  if (mode === "edit" && action === "replace_token") {
    if (!token) missing.push(MISSING_REQUIREMENTS.TOKEN_REQUIRED);
    else if (
      !state.token_verified ||
      status !== "ready" ||
      result?.credential_used !== "explicit_token"
    ) {
      missing.push(MISSING_REQUIREMENTS.TOKEN_CHECK);
    }
  }
  if (
    mode === "create" &&
    token &&
    result?.credential_used === "explicit_token" &&
    !state.token_verified
  ) {
    missing.push(MISSING_REQUIREMENTS.TOKEN_CHECK);
  }
  if (mode === "edit" && action === "use_connection") {
    if (githubState !== "connected") {
      missing.push("Connect GitHub before using the GitHub connection.");
    } else if (!isCanonicalGitHubUrl(url)) {
      missing.push(
        "GitHub connection can only be used with https://github.com/owner/repo repositories."
      );
    }
  }

  if (!state.category) {
    missing.push(MISSING_REQUIREMENTS.CATEGORY);
  } else if (state.category === "other" && state.custom_category_active) {
    const validation = validateCustomCategory(state.custom_category);
    if (validation.error) missing.push(validation.error);
  }

  if (
    !Array.isArray(state.scan_config.enabled_scanners) ||
    state.scan_config.enabled_scanners.length === 0
  ) {
    missing.push(MISSING_REQUIREMENTS.SCANNERS);
  }
  const timeout = Number(state.scan_config.scan_timeout_minutes);
  if (!Number.isFinite(timeout) || timeout < SCAN_TIMEOUT_MIN || timeout > SCAN_TIMEOUT_MAX) {
    missing.push(MISSING_REQUIREMENTS.TIMEOUT);
  }
  return missing;
}

export function buildProjectPayload(
  state,
  { mode = "create", project = null, inspectionState = null } = {}
) {
  const url = state.repository.url.trim();
  const branch = state.repository.branch || "";
  const token = state.repository.access_token.trim();
  const category = state.category || "other";
  const custom =
    category === "other" && state.custom_category_active
      ? validateCustomCategory(state.custom_category).value
      : null;
  const scanConfig = {
    enabled_scanners: [...state.scan_config.enabled_scanners],
    auto_scan_on_push: Boolean(state.scan_config.auto_scan_on_push),
    scan_timeout_minutes: Number(state.scan_config.scan_timeout_minutes),
  };
  const metadata = {
    name: state.name.trim(),
    description: state.description.trim() || null,
    category,
    custom_category: custom,
    priority: state.priority,
    tags: [...state.tags],
    scan_config: scanConfig,
  };
  const result = inspectionState?.result || null;

  if (mode === "create") {
    const payload = { ...metadata, repository: { url, branch } };
    if (token && state.token_verified) payload.access_token = token;
    else if (result?.credential_used === "github_connection") {
      payload.use_github_connection = true;
    }
    return payload;
  }

  const payload = { ...metadata, status: state.status };
  const urlChanged = repositoryUrlChanged(state, project);
  const branchChanged = repositoryBranchChanged(state, project);
  if (urlChanged || branchChanged) {
    payload.repository = { url, branch };
  }
  const action = state.credential_action || "keep";
  if (action === "remove_token") {
    payload.clear_credential = true;
  } else if (action === "use_connection") {
    payload.use_github_connection = true;
  } else if (action === "replace_token") {
    if (token) payload.access_token = token;
  } else if (urlChanged && token && state.token_verified) {
    payload.access_token = token;
  } else if (urlChanged && result?.credential_used === "github_connection") {
    payload.use_github_connection = true;
  }
  return payload;
}

export function getSummaryAccessLabel({ url = "", inspectionState = null } = {}) {
  const status = inspectionState?.status || "idle";
  if (!String(url || "").trim() || status === "idle") return "Not selected";
  if (status === "checking") return "Checking";
  if (status === "credential_required") return "Token required";
  if (status === "unreachable" || status === "error") return "Unreachable";
  if (status === "ready") {
    const visibility = inspectionState.result?.visibility;
    if (visibility === "private") return "Private";
    if (visibility === "public") return "Public";
    return "Ready";
  }
  return "Not selected";
}

export function getSummaryRepositoryName(inspectionState = null) {
  if (inspectionState?.status !== "ready") return "Not selected";
  const repository = inspectionState.result?.repository || {};
  return repository.full_name || repository.name || "Repository";
}

export function getSummaryCategoryLabel(state) {
  if (!state.category) return "Not selected";
  return categoryLabelForValue(state.category, state.custom_category);
}
```

- [ ] **Step 4: Run the helper tests and commit**

Run: `cd frontend; npx vitest run src/components/projects/projectSetupHelpers.test.js`

Expected: 1 file passed; 20 tests passed.

Commit:

```powershell
git add frontend/src/components/projects/projectSetupHelpers.js frontend/src/components/projects/projectSetupHelpers.test.js
git commit -m "feat: add project setup form helpers"
```

---

### Task 18: Add the shared ProjectSetupForm and /projects/new page

**Files:**
- Create: `frontend/src/components/projects/ProjectSetupForm.jsx`
- Create: `frontend/src/components/projects/ProjectSetupForm.source.test.jsx`
- Create: `frontend/src/components/projects/ProjectSetupForm.details.test.jsx`
- Create: `frontend/src/pages/NewProject.jsx`
- Create: `frontend/src/pages/NewProject.test.jsx`
- Modify: `frontend/src/layouts/MainLayout.jsx`

**Interfaces:**
- Consumes: Task 15 `projectsAPI`, `githubIntegrationAPI`, `useRepositoryInspection`, `useGitHubIntegration`, category/GitHub utilities; Task 16 `RepositoryBranchCombobox`, `GitHubRepositoryPicker`; Task 17 `projectSetupHelpers.js`; existing `Button`, `PROJECT_SCANNER_OPTIONS`, React Router, TanStack Query, and `react-hot-toast`.
- Produces:
  - `ProjectSetupForm({ mode = "create", project = null, onSaved = null })` - the single create/edit form. It renders numbered Source, Project details, and Scanning sections, a sticky desktop Setup Summary that falls to the bottom on mobile, associated labels/errors, the branch combobox, connected GitHub picker, debounced URL inspection with transient token check, metadata/category autofill only while pristine or untouched, scanner defaults independent of category, and a disabled submit action with exact missing requirements. Edit mode preserves saved metadata/credential state, never pre-fills a token, and exposes explicit keep/replace/remove and connection actions for Task 19.
  - `NewProject` - authenticated page using `PageContainer`/`PageHeader` (`New Project`, description, `FolderPlusIcon`, breadcrumb `Projects` / `New Project`), `useGitHubCallbackNotice()` banner (`role="alert"` for errors, `role="status"` for success), and `<ProjectSetupForm mode="create" />`.
  - Lazy route `/projects/new` inside the authenticated `MainLayout` route tree.

- [ ] **Step 1: Write the failing source and details tests**

Create `frontend/src/components/projects/ProjectSetupForm.source.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useParams } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { mockUseGitHubIntegration } = vi.hoisted(() => ({
  mockUseGitHubIntegration: vi.fn(),
}));

vi.mock("../../hooks/useGitHubIntegration", () => ({
  useGitHubIntegration: (...args) => mockUseGitHubIntegration(...args),
  useGitHubCallbackNotice: () => null,
}));

vi.mock("react-hot-toast", () => {
  const toast = Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() });
  return { default: toast };
});

vi.mock("../../services/api", async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    projectsAPI: {
      ...actual.projectsAPI,
      inspectRepository: vi.fn(),
      createProject: vi.fn(),
      getProjects: vi.fn(),
      updateProject: vi.fn(),
    },
    githubIntegrationAPI: {
      getStatus: vi.fn(),
      connect: vi.fn(),
      getRepositories: vi.fn(),
      disconnect: vi.fn(),
    },
  };
});

const { default: toast } = await import("react-hot-toast");
const { projectsAPI, githubIntegrationAPI } = await import("../../services/api");
const { INVALID_CREDENTIAL_COPY } = await import("../../hooks/useRepositoryInspection");
const { default: ProjectSetupForm } = await import("./ProjectSetupForm");

const QUERY = "https://github.com/acme/alpha";

const READY_PUBLIC = {
  status: "ready",
  provider: "github",
  visibility: "public",
  credential_used: "none",
  default_branch: "main",
  branches: ["main", "release"],
  branches_truncated: false,
  repository: {
    name: "alpha",
    full_name: "acme/alpha",
    description: "Alpha service",
    language: "TypeScript",
    topics: ["react"],
    is_private: false,
  },
  category_suggestion: {
    category: "web_application",
    custom_category: null,
    label: "Web Application",
    reason: "Suggested from TypeScript and topic react",
  },
};

function makeReady(overrides = {}) {
  return {
    ...READY_PUBLIC,
    ...overrides,
    repository: { ...READY_PUBLIC.repository, ...(overrides.repository || {}) },
    category_suggestion:
      "category_suggestion" in overrides
        ? overrides.category_suggestion
        : READY_PUBLIC.category_suggestion,
  };
}

function makeIntegration(overrides = {}) {
  return {
    configured: false,
    state: "unconfigured",
    connection: null,
    dependentProjects: [],
    connectMutation: { mutate: vi.fn(), isPending: false, isError: false, error: null },
    disconnectMutation: { mutate: vi.fn(), isPending: false },
    statusQuery: { refetch: vi.fn() },
    ...overrides,
  };
}

function ProjectDestination() {
  const { projectId } = useParams();
  return <h1>Project {projectId}</h1>;
}

function renderForm() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");
  const view = render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/projects/new"]}>
        <Routes>
          <Route path="/projects/new" element={<ProjectSetupForm mode="create" />} />
          <Route path="/project/:projectId" element={<ProjectDestination />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
  return { ...view, queryClient, invalidateSpy };
}

function summary() {
  return screen.getByRole("complementary", { name: "Setup Summary" });
}

async function waitForInspectCalls(count) {
  await waitFor(() => expect(projectsAPI.inspectRepository).toHaveBeenCalledTimes(count), {
    timeout: 2500,
  });
}

describe("ProjectSetupForm source step", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseGitHubIntegration.mockReturnValue(makeIntegration());
    projectsAPI.getProjects.mockResolvedValue({ data: [] });
    githubIntegrationAPI.getRepositories.mockResolvedValue({
      items: [],
      page: 1,
      has_more: false,
    });
  });

  it("hides Connect when unconfigured and inspects a manually entered URL after debounce", async () => {
    projectsAPI.inspectRepository.mockResolvedValue(makeReady());
    renderForm();

    expect(
      screen.getByText(
        "GitHub connection is not configured on this server. Enter a repository URL below."
      )
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Connect GitHub/i })).toBeNull();

    const urlInput = screen.getByLabelText("Repository URL");
    fireEvent.change(urlInput, { target: { value: "https://github.com/acme/alp" } });
    fireEvent.change(urlInput, { target: { value: QUERY } });

    expect(projectsAPI.inspectRepository).not.toHaveBeenCalled();
    expect(screen.getByText("Checking repository access...")).toBeInTheDocument();
    expect(within(summary()).getByText("Checking")).toBeInTheDocument();

    await waitForInspectCalls(1);
    expect(projectsAPI.inspectRepository).toHaveBeenCalledWith({ repository_url: QUERY });
    await waitFor(() => expect(within(summary()).getByText("acme/alpha")).toBeInTheDocument());
    expect(screen.getByText("Public", { selector: "span" })).toBeInTheDocument();
    expect(within(summary()).getByText("Public")).toBeInTheDocument();
    expect(within(summary()).getByText("main")).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Branch" })).toHaveValue("main");
  });

  it("shows the password token field only when credentials are required and verifies one token", async () => {
    projectsAPI.inspectRepository
      .mockResolvedValueOnce({
        status: "credential_required",
        reason: "authentication_required",
        provider: "github",
      })
      .mockResolvedValueOnce(
        makeReady({
          visibility: "private",
          credential_used: "explicit_token",
          repository: { is_private: true },
        })
      );
    projectsAPI.createProject.mockResolvedValue({ id: "proj-1", name: "Alpha" });
    const { invalidateSpy } = renderForm();

    fireEvent.change(screen.getByLabelText("Repository URL"), { target: { value: QUERY } });
    expect(
      await screen.findByText(
        "This repository is private or unavailable. Enter an access token to check access."
      )
    ).toBeInTheDocument();
    expect(within(summary()).getByText("Token required")).toBeInTheDocument();

    const tokenInput = screen.getByLabelText("Project access token");
    expect(tokenInput).toHaveAttribute("type", "password");
    expect(tokenInput).toHaveAttribute("autocomplete", "off");
    expect(
      screen.getByText(/fine-grained token with read access to repository contents/)
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create project" })).toBeDisabled();

    fireEvent.change(tokenInput, { target: { value: "ghp_test_secret" } });
    fireEvent.click(screen.getByRole("button", { name: "Check access" }));

    await waitForInspectCalls(2);
    expect(projectsAPI.inspectRepository).toHaveBeenLastCalledWith({
      repository_url: QUERY,
      access_token: "ghp_test_secret",
    });
    await waitFor(() => expect(within(summary()).getByText("Private")).toBeInTheDocument());
    expect(screen.getByText("Checked with access token")).toBeInTheDocument();
    expect(screen.queryByLabelText("Project access token")).toBeNull();
    expect(screen.getByLabelText("Project name")).toHaveValue("Alpha");
    expect(screen.getByLabelText("Category")).toHaveValue("web_application");

    const createButton = screen.getByRole("button", { name: "Create project" });
    await waitFor(() => expect(createButton).toBeEnabled());
    fireEvent.click(createButton);

    await waitFor(() => expect(projectsAPI.createProject).toHaveBeenCalledTimes(1));
    expect(projectsAPI.createProject).toHaveBeenCalledWith({
      name: "Alpha",
      description: "Alpha service",
      category: "web_application",
      custom_category: null,
      priority: "medium",
      tags: [],
      scan_config: {
        enabled_scanners: ["sast", "secrets", "dependency"],
        auto_scan_on_push: false,
        scan_timeout_minutes: 60,
      },
      repository: { url: QUERY, branch: "main" },
      access_token: "ghp_test_secret",
    });
    expect(await screen.findByText("Project proj-1")).toBeInTheDocument();
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
    expect(JSON.stringify(projectsAPI.createProject.mock.calls)).not.toContain(
      'ghp_test_secret","'
    );
    expect(toast.success).toHaveBeenCalledWith("Project created successfully!");
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projects"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["project"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projectAnalytics"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projectTemplates"] });
  });

  it("reports rejected tokens with actionable copy without echoing the token", async () => {
    projectsAPI.inspectRepository
      .mockResolvedValueOnce({
        status: "credential_required",
        reason: "authentication_required",
        provider: "github",
      })
      .mockResolvedValueOnce({
        status: "credential_required",
        reason: "access_denied",
        provider: "github",
      });
    renderForm();

    fireEvent.change(screen.getByLabelText("Repository URL"), { target: { value: QUERY } });
    const tokenInput = await screen.findByLabelText("Project access token");
    fireEvent.change(tokenInput, { target: { value: "ghp_bad_secret" } });
    fireEvent.click(screen.getByRole("button", { name: "Check access" }));

    await waitForInspectCalls(2);
    expect(await screen.findByText(INVALID_CREDENTIAL_COPY)).toBeInTheDocument();
    expect(screen.getByText(INVALID_CREDENTIAL_COPY)).toHaveAttribute("role", "alert");
    expect(document.body.textContent).not.toContain("ghp_bad_secret");
    expect(screen.getByRole("button", { name: "Create project" })).toBeDisabled();
  });

  it("uses generic token helper copy for non-GitHub hosts", async () => {
    const gitlabUrl = "https://gitlab.com/acme/alpha";
    projectsAPI.inspectRepository.mockResolvedValue({
      status: "credential_required",
      reason: "authentication_required",
      provider: "git",
    });
    renderForm();

    fireEvent.change(screen.getByLabelText("Repository URL"), { target: { value: gitlabUrl } });
    expect(
      await screen.findByText(
        "Enter an access token that can read this repository. ONYX encrypts saved tokens."
      )
    ).toBeInTheDocument();
    expect(screen.queryByText(/fine-grained token/)).toBeNull();
  });

  it("shows safe unreachable copy and retries on demand", async () => {
    projectsAPI.inspectRepository
      .mockResolvedValueOnce({ status: "unreachable", reason: "rate_limited" })
      .mockResolvedValueOnce(makeReady());
    renderForm();

    fireEvent.change(screen.getByLabelText("Repository URL"), { target: { value: QUERY } });
    expect(
      await screen.findByText("GitHub rate limit reached. Wait a moment and try again.")
    ).toBeInTheDocument();
    expect(within(summary()).getByText("Unreachable")).toBeInTheDocument();
    expect(screen.queryByLabelText("Project access token")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitForInspectCalls(2);
    await waitFor(() => expect(within(summary()).getByText("acme/alpha")).toBeInTheDocument());
    expect(within(summary()).getByText("Public")).toBeInTheDocument();
  });

  it("reports an expired GitHub connection with reconnect action and token field", async () => {
    const integration = makeIntegration({
      configured: true,
      state: "connected",
      connection: { login: "octocat", avatar_url: "" },
    });
    mockUseGitHubIntegration.mockReturnValue(integration);
    projectsAPI.inspectRepository.mockResolvedValue({
      status: "credential_required",
      reason: "github_reconnect_required",
      provider: "github",
    });
    renderForm();

    fireEvent.change(screen.getByLabelText("Repository URL"), { target: { value: QUERY } });
    expect(
      await screen.findByText(
        "GitHub must be reconnected or a project access token supplied to access this repository."
      )
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Project access token")).toBeInTheDocument();
    const reconnect = screen.getAllByRole("button", { name: "Reconnect GitHub" })[0];
    fireEvent.click(reconnect);
    expect(integration.connectMutation.mutate).toHaveBeenCalledWith("/projects/new");
  });

  it("fills the URL from the connected picker and creates with the GitHub connection", async () => {
    const integration = makeIntegration({
      configured: true,
      state: "connected",
      connection: { login: "octocat", avatar_url: "" },
    });
    mockUseGitHubIntegration.mockReturnValue(integration);
    githubIntegrationAPI.getRepositories.mockResolvedValue({
      items: [
        {
          id: "1",
          full_name: "acme/alpha",
          html_url: QUERY,
          description: "Alpha service",
          private: true,
          language: "TypeScript",
        },
      ],
      page: 1,
      has_more: false,
    });
    projectsAPI.inspectRepository.mockResolvedValue(
      makeReady({
        visibility: "private",
        credential_used: "github_connection",
        repository: { is_private: true },
      })
    );
    projectsAPI.createProject.mockResolvedValue({ id: "proj-2" });
    renderForm();

    const repoButton = await screen.findByRole("button", { name: /acme\/alpha/ });
    fireEvent.click(repoButton);
    expect(screen.getByLabelText("Repository URL")).toHaveValue(QUERY);

    await waitForInspectCalls(1);
    expect(projectsAPI.inspectRepository).toHaveBeenCalledWith({ repository_url: QUERY });
    expect(await screen.findByText("Connected via GitHub")).toBeInTheDocument();
    expect(within(summary()).getByText("Private")).toBeInTheDocument();
    expect(screen.queryByLabelText("Project access token")).toBeNull();

    const createButton = screen.getByRole("button", { name: "Create project" });
    await waitFor(() => expect(createButton).toBeEnabled());
    fireEvent.click(createButton);

    await waitFor(() => expect(projectsAPI.createProject).toHaveBeenCalledTimes(1));
    const payload = projectsAPI.createProject.mock.calls[0][0];
    expect(payload.repository).toEqual({ url: QUERY, branch: "main" });
    expect(payload.use_github_connection).toBe(true);
    expect(payload).not.toHaveProperty("access_token");
  });

  it("clears the transient token, prior result, branch and metadata when the URL changes", async () => {
    const urlTwo = "https://github.com/acme/beta";
    const urlThree = "https://github.com/acme/gamma";
    projectsAPI.inspectRepository
      .mockResolvedValueOnce({
        status: "credential_required",
        reason: "authentication_required",
        provider: "github",
      })
      .mockResolvedValueOnce(makeReady())
      .mockResolvedValueOnce(makeReady());
    renderForm();

    fireEvent.change(screen.getByLabelText("Repository URL"), { target: { value: QUERY } });
    const tokenInput = await screen.findByLabelText("Project access token");
    fireEvent.change(tokenInput, { target: { value: "ghp_transient" } });

    fireEvent.change(screen.getByLabelText("Repository URL"), { target: { value: urlTwo } });
    expect(screen.queryByLabelText("Project access token")).toBeNull();
    expect(screen.getByText("Checking repository access...")).toBeInTheDocument();
    expect(within(summary()).getByText("Checking")).toBeInTheDocument();

    await waitForInspectCalls(2);
    expect(projectsAPI.inspectRepository).toHaveBeenLastCalledWith({ repository_url: urlTwo });
    await waitFor(() => expect(within(summary()).getByText("acme/alpha")).toBeInTheDocument());
    expect(screen.getByLabelText("Project name")).toHaveValue("Alpha");
    expect(within(summary()).getByText("main")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Repository URL"), { target: { value: urlThree } });
    expect(screen.getByLabelText("Project name")).toHaveValue("");
    expect(screen.getByLabelText("Description")).toHaveValue("");
    expect(within(summary()).getAllByText("Not selected").length).toBeGreaterThanOrEqual(2);

    await waitForInspectCalls(3);
    expect(projectsAPI.inspectRepository).toHaveBeenLastCalledWith({ repository_url: urlThree });
    for (const [payload] of projectsAPI.inspectRepository.mock.calls) {
      expect(payload).not.toHaveProperty("access_token");
      expect(payload).not.toHaveProperty("project_id");
    }
  });
});
```

Create `frontend/src/components/projects/ProjectSetupForm.details.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useParams } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { mockUseGitHubIntegration } = vi.hoisted(() => ({
  mockUseGitHubIntegration: vi.fn(),
}));

vi.mock("../../hooks/useGitHubIntegration", () => ({
  useGitHubIntegration: (...args) => mockUseGitHubIntegration(...args),
  useGitHubCallbackNotice: () => null,
}));

vi.mock("react-hot-toast", () => {
  const toast = Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() });
  return { default: toast };
});

vi.mock("../../services/api", async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    projectsAPI: {
      ...actual.projectsAPI,
      inspectRepository: vi.fn(),
      createProject: vi.fn(),
      getProjects: vi.fn(),
      updateProject: vi.fn(),
    },
    githubIntegrationAPI: {
      getStatus: vi.fn(),
      connect: vi.fn(),
      getRepositories: vi.fn(),
      disconnect: vi.fn(),
    },
  };
});

const { default: toast } = await import("react-hot-toast");
const { projectsAPI } = await import("../../services/api");
const { CUSTOM_CATEGORY_SELECT_VALUE } = await import("../../utils/projectCategory");
const { EMPTY_REPOSITORY_MESSAGE } = await import("./projectSetupHelpers");
const { default: ProjectSetupForm } = await import("./ProjectSetupForm");

const QUERY = "https://github.com/acme/alpha";

function makeReady(overrides = {}) {
  return {
    status: "ready",
    provider: "github",
    visibility: "public",
    credential_used: "none",
    default_branch: "main",
    branches: ["main", "release"],
    branches_truncated: false,
    repository: {
      name: "payments-service",
      full_name: "acme/payments-service",
      description: "Payments API",
      language: "TypeScript",
      topics: ["react"],
      is_private: false,
    },
    category_suggestion: {
      category: "web_application",
      custom_category: null,
      label: "Web Application",
      reason: "Suggested from TypeScript and topic react",
    },
    ...overrides,
  };
}

function makeIntegration(overrides = {}) {
  return {
    configured: false,
    state: "unconfigured",
    connection: null,
    dependentProjects: [],
    connectMutation: { mutate: vi.fn(), isPending: false, isError: false, error: null },
    disconnectMutation: { mutate: vi.fn(), isPending: false },
    statusQuery: { refetch: vi.fn() },
    ...overrides,
  };
}

function ProjectDestination() {
  const { projectId } = useParams();
  return <h1>Project {projectId}</h1>;
}

function renderForm() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");
  const view = render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/projects/new"]}>
        <Routes>
          <Route path="/projects/new" element={<ProjectSetupForm mode="create" />} />
          <Route path="/project/:projectId" element={<ProjectDestination />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
  return { ...view, queryClient, invalidateSpy };
}

function summary() {
  return screen.getByRole("complementary", { name: "Setup Summary" });
}

async function inspectUrl(url = QUERY) {
  fireEvent.change(screen.getByLabelText("Repository URL"), { target: { value: url } });
  await waitFor(() => expect(projectsAPI.inspectRepository).toHaveBeenCalled(), {
    timeout: 2500,
  });
}

const tick = () => new Promise((resolve) => setTimeout(resolve, 20));

describe("ProjectSetupForm details and scanning", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseGitHubIntegration.mockReturnValue(makeIntegration());
    projectsAPI.getProjects.mockResolvedValue({ data: [] });
  });

  it("renders numbered sections, associated labels, sticky summary and missing requirements", () => {
    renderForm();

    expect(screen.getByRole("heading", { level: 2, name: "Source" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Project details" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Scanning" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Setup Summary" })).toBeInTheDocument();
    expect(summary()).toHaveClass("xl:sticky");
    expect(summary().closest("form")).toHaveClass("xl:grid-cols-[minmax(0,1fr)_320px]");

    expect(screen.getByLabelText("Repository URL")).toBeInTheDocument();
    expect(screen.getByLabelText("Project name")).toBeInTheDocument();
    expect(screen.getByLabelText("Description")).toBeInTheDocument();
    expect(screen.getByLabelText("Category")).toBeInTheDocument();
    expect(screen.getByLabelText("Priority")).toBeInTheDocument();
    expect(screen.getByLabelText("Tags")).toBeInTheDocument();
    expect(screen.queryByLabelText("Status")).toBeNull();

    for (const scanner of ["SAST", "Secrets", "Dependencies"]) {
      expect(screen.getByRole("checkbox", { name: scanner })).toBeChecked();
    }
    expect(screen.getByRole("button", { name: "Create project" })).toBeDisabled();
    const missing = document.getElementById("setup-missing-requirements");
    expect(missing).toHaveAttribute("aria-live", "polite");
    expect(missing).toHaveTextContent("Project name is required.");
    expect(missing).toHaveTextContent("Repository URL is required.");
    expect(missing).toHaveTextContent("Choose a category.");
    expect(within(summary()).getAllByText("Not selected").length).toBeGreaterThanOrEqual(4);
    expect(within(summary()).getByText("3 of 3 enabled")).toBeInTheDocument();

    const text = document.body.textContent;
    expect(text).not.toContain("scan_paths");
    expect(text).not.toContain("exclude_paths");
    expect(text).not.toContain("scan_schedule");
    expect(screen.queryByLabelText(/scan paths/i)).toBeNull();
    expect(screen.queryByLabelText(/exclude paths/i)).toBeNull();
    expect(screen.queryByLabelText(/scan schedule/i)).toBeNull();
  });

  it("prefills metadata only while pristine and clears pristine values when the URL is cleared", async () => {
    const readyTwo = makeReady({
      repository: {
        name: "inventory-service",
        full_name: "acme/inventory-service",
        description: "Inventory service",
        language: "Python",
        topics: [],
        is_private: false,
      },
      category_suggestion: null,
    });
    projectsAPI.inspectRepository
      .mockResolvedValueOnce(makeReady())
      .mockResolvedValueOnce(makeReady())
      .mockResolvedValueOnce(readyTwo);
    renderForm();

    await inspectUrl();
    const nameInput = screen.getByLabelText("Project name");
    const descriptionInput = screen.getByLabelText("Description");
    await waitFor(() => expect(nameInput).toHaveValue("Payments Service"));
    expect(descriptionInput).toHaveValue("Payments API");
    expect(within(summary()).getByText("acme/payments-service")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Repository URL"), { target: { value: "" } });
    await waitFor(() => expect(nameInput).toHaveValue(""));
    expect(descriptionInput).toHaveValue("");
    expect(
      within(summary()).getAllByText("Not selected", { selector: "dd" }).length
    ).toBeGreaterThanOrEqual(4);

    await inspectUrl();
    await waitFor(() => expect(nameInput).toHaveValue("Payments Service"));
    await waitFor(() => expect(descriptionInput).toHaveValue("Payments API"));

    fireEvent.change(nameInput, { target: { value: "Custom Name" } });
    fireEvent.change(descriptionInput, { target: { value: "Custom description" } });
    await inspectUrl("https://github.com/acme/inventory-service");
    await waitFor(() =>
      expect(projectsAPI.inspectRepository).toHaveBeenLastCalledWith({
        repository_url: "https://github.com/acme/inventory-service",
      })
    );
    await tick();
    await waitFor(() =>
      expect(within(summary()).getByText("acme/inventory-service")).toBeInTheDocument()
    );
    expect(nameInput).toHaveValue("Custom Name");
    expect(descriptionInput).toHaveValue("Custom description");
  });

  it("applies a category suggestion only while untouched and keeps category changes untouched by later suggestions", async () => {
    projectsAPI.inspectRepository.mockResolvedValueOnce(makeReady()).mockResolvedValueOnce(
      makeReady({
        repository: {
          name: "mobile-app",
          full_name: "acme/mobile-app",
          description: "Mobile client",
          language: "Swift",
          topics: [],
          is_private: false,
        },
        category_suggestion: {
          category: "mobile_application",
          custom_category: null,
          label: "Mobile Application",
          reason: "Suggested from Swift",
        },
      })
    );
    renderForm();

    await inspectUrl();
    const category = screen.getByLabelText("Category");
    await waitFor(() => expect(category).toHaveValue("web_application"));
    expect(within(summary()).getByText("Web Application")).toBeInTheDocument();
    expect(screen.getByText("Suggested from TypeScript and topic react")).toBeInTheDocument();

    const changeButton = screen.getByRole("button", { name: "Change" });
    fireEvent.click(changeButton);
    expect(category).toHaveFocus();

    fireEvent.change(category, { target: { value: "api_service" } });
    expect(within(summary()).getByText("API Service")).toBeInTheDocument();
    expect(screen.queryByText("Suggested from TypeScript and topic react")).toBeNull();

    await inspectUrl("https://github.com/acme/mobile-app");
    await waitFor(() => expect(within(summary()).getByText("acme/mobile-app")).toBeInTheDocument());
    expect(category).toHaveValue("api_service");
    expect(screen.queryByText("Suggested from Swift")).toBeNull();
  });

  it("leaves category unset when no suggestion is returned and does not silently choose Other", async () => {
    projectsAPI.inspectRepository.mockResolvedValue(makeReady({ category_suggestion: null }));
    renderForm();

    await inspectUrl();
    await waitFor(() =>
      expect(within(summary()).getByText("acme/payments-service")).toBeInTheDocument()
    );
    expect(screen.getByLabelText("Category")).toHaveValue("");
    expect(within(summary()).getByText("Not selected", { selector: "dd" })).toBeInTheDocument();
    expect(
      within(document.getElementById("setup-missing-requirements")).getByText("Choose a category.")
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create project" })).toBeDisabled();
  });

  it("validates custom categories, offers deduplicated suggestions, and stays mutually exclusive", async () => {
    projectsAPI.getProjects.mockResolvedValue({
      data: [
        { custom_category: "Payments" },
        { custom_category: "payments" },
        { custom_category: "Compliance" },
        { custom_category: 42 },
      ],
    });
    renderForm();

    await waitFor(() => expect(projectsAPI.getProjects).toHaveBeenCalled());
    const category = screen.getByLabelText("Category");
    fireEvent.change(category, { target: { value: CUSTOM_CATEGORY_SELECT_VALUE } });

    const customInput = screen.getByLabelText("Custom category");
    expect(customInput).not.toHaveAttribute("aria-invalid");
    await waitFor(() => {
      const options = Array.from(
        document.querySelectorAll("#custom-category-suggestions option")
      ).map((option) => option.value);
      expect(options).toEqual(["Compliance", "Payments"]);
    });

    fireEvent.blur(customInput);
    expect(document.getElementById("custom-category-error")).toHaveTextContent(
      "Enter a custom category (1-50 characters)."
    );
    expect(customInput).toHaveAttribute("aria-invalid", "true");
    expect(customInput).toHaveAttribute("aria-describedby", "custom-category-error");

    fireEvent.change(customInput, { target: { value: "Pay\u0001ments" } });
    expect(document.getElementById("custom-category-error")).toHaveTextContent(
      "Custom category must be 1-50 characters without control characters."
    );
    expect(customInput).toHaveAttribute("aria-invalid", "true");

    fireEvent.change(customInput, { target: { value: "  Payment   Gateway  " } });
    expect(summary()).toHaveTextContent("Payment Gateway");
    expect(document.getElementById("custom-category-error")).toBeNull();
    expect(customInput).not.toHaveAttribute("aria-invalid");

    fireEvent.change(category, { target: { value: "library" } });
    expect(screen.queryByLabelText("Custom category")).toBeNull();
    expect(within(summary()).getByText("Library/Package")).toBeInTheDocument();
  });

  it("handles scanner toggles, category independence and advanced scan fields", async () => {
    renderForm();

    const sast = screen.getByRole("checkbox", { name: "SAST" });
    const secrets = screen.getByRole("checkbox", { name: "Secrets" });
    const dependencies = screen.getByRole("checkbox", { name: "Dependencies" });
    fireEvent.change(screen.getByLabelText("Category"), { target: { value: "infrastructure" } });
    expect(sast).toBeChecked();
    expect(secrets).toBeChecked();
    expect(dependencies).toBeChecked();
    expect(within(summary()).getByText("3 of 3 enabled")).toBeInTheDocument();

    fireEvent.click(secrets);
    expect(sast).toBeChecked();
    expect(secrets).not.toBeChecked();
    expect(dependencies).toBeChecked();
    expect(within(summary()).getByText("2 of 3 enabled")).toBeInTheDocument();

    fireEvent.click(sast);
    fireEvent.click(dependencies);
    expect(within(summary()).getByText("0 of 3 enabled")).toBeInTheDocument();
    expect(
      within(document.getElementById("setup-missing-requirements")).getByText(
        "Enable at least one scanner."
      )
    ).toBeInTheDocument();
    fireEvent.click(sast);
    expect(within(summary()).getByText("1 of 3 enabled")).toBeInTheDocument();

    expect(screen.queryByLabelText("Auto-scan on push")).toBeNull();
    expect(screen.queryByLabelText("Scan timeout (minutes)")).toBeNull();
    const advanced = screen.getByRole("button", { name: /Advanced/ });
    fireEvent.click(advanced);
    expect(advanced).toHaveAttribute("aria-expanded", "true");

    const autoScan = screen.getByRole("checkbox", { name: "Auto-scan on push" });
    expect(autoScan).not.toBeChecked();
    expect(
      screen.getByText("Starts a scan when ONYX receives a repository push webhook.")
    ).toBeInTheDocument();
    const timeout = screen.getByLabelText("Scan timeout (minutes)");
    expect(timeout).toHaveValue(60);
    expect(timeout).toHaveAttribute("min", "5");
    expect(timeout).toHaveAttribute("max", "180");
    expect(
      screen.getByText("Allowed range: 5-180 minutes. Default is 60 minutes.")
    ).toBeInTheDocument();

    fireEvent.change(timeout, { target: { value: "200" } });
    expect(timeout).toHaveAttribute("aria-invalid", "true");
    expect(
      within(document.getElementById("setup-missing-requirements")).getByText(
        "Scan timeout must be between 5 and 180 minutes."
      )
    ).toBeInTheDocument();
    fireEvent.change(timeout, { target: { value: "30" } });
    expect(timeout).not.toHaveAttribute("aria-invalid");
    expect(
      within(document.getElementById("setup-missing-requirements")).queryByText(
        "Scan timeout must be between 5 and 180 minutes."
      )
    ).toBeNull();

    fireEvent.click(autoScan);
    expect(autoScan).toBeChecked();
    fireEvent.click(advanced);
    expect(screen.queryByLabelText("Auto-scan on push")).toBeNull();
  });

  it("adds and removes tag chips with duplicate protection", () => {
    renderForm();
    const tagInput = screen.getByLabelText("Tags");
    fireEvent.change(tagInput, { target: { value: "payments" } });
    fireEvent.click(screen.getByRole("button", { name: "Add tag" }));
    const tagList = screen.getByRole("list", { name: "Project tags" });
    expect(tagList).toHaveTextContent("payments");
    expect(tagInput).toHaveValue("");

    fireEvent.change(tagInput, { target: { value: "payments" } });
    fireEvent.keyDown(tagInput, { key: "Enter" });
    expect(within(tagList).getAllByRole("listitem")).toHaveLength(1);

    fireEvent.change(tagInput, { target: { value: "pci" } });
    fireEvent.keyDown(tagInput, { key: "Enter" });
    expect(within(tagList).getAllByRole("listitem")).toHaveLength(2);
    expect(tagInput).toHaveValue("");

    fireEvent.click(screen.getByRole("button", { name: "Remove tag payments" }));
    expect(screen.queryByText("payments")).toBeNull();
    expect(screen.getByText("pci")).toBeInTheDocument();
  });

  it("submits the complete create payload, invalidates queries and navigates to the project", async () => {
    projectsAPI.inspectRepository.mockResolvedValue(makeReady());
    projectsAPI.createProject.mockResolvedValue({ id: "proj-9" });
    const { invalidateSpy } = renderForm();

    await inspectUrl();
    const nameInput = screen.getByLabelText("Project name");
    await waitFor(() => expect(nameInput).toHaveValue("Payments Service"));

    fireEvent.change(screen.getByLabelText("Priority"), { target: { value: "high" } });
    fireEvent.change(screen.getByLabelText("Tags"), { target: { value: "payments" } });
    fireEvent.keyDown(screen.getByLabelText("Tags"), { key: "Enter" });

    fireEvent.focus(screen.getByRole("combobox", { name: "Branch" }));
    const releaseOption = screen.getByRole("option", { name: /release/ });
    fireEvent.click(releaseOption);
    expect(within(summary()).getByText("release")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Advanced/ }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Auto-scan on push" }));
    fireEvent.change(screen.getByLabelText("Scan timeout (minutes)"), {
      target: { value: "45" },
    });
    fireEvent.click(screen.getByRole("checkbox", { name: "SAST" }));

    const createButton = screen.getByRole("button", { name: "Create project" });
    await waitFor(() => expect(createButton).toBeEnabled());
    fireEvent.click(createButton);

    await waitFor(() => expect(projectsAPI.createProject).toHaveBeenCalledTimes(1));
    expect(projectsAPI.createProject).toHaveBeenCalledWith({
      name: "Payments Service",
      description: "Payments API",
      category: "web_application",
      custom_category: null,
      priority: "high",
      tags: ["payments"],
      scan_config: {
        enabled_scanners: ["secrets", "dependency"],
        auto_scan_on_push: true,
        scan_timeout_minutes: 45,
      },
      repository: { url: QUERY, branch: "release" },
    });
    const payload = projectsAPI.createProject.mock.calls[0][0];
    expect(payload).not.toHaveProperty("access_token");
    expect(payload).not.toHaveProperty("use_github_connection");
    expect(await screen.findByText("Project proj-9")).toBeInTheDocument();
    expect(toast.success).toHaveBeenCalledWith("Project created successfully!");
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projects"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["project"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projectAnalytics"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projectTemplates"] });
  });

  it("shows a safe API error and stays on the form when creation fails", async () => {
    projectsAPI.inspectRepository.mockResolvedValue(makeReady());
    projectsAPI.createProject.mockRejectedValue({
      response: { data: { detail: "Project with this name already exists." } },
    });
    renderForm();

    await inspectUrl();
    await waitFor(() =>
      expect(screen.getByLabelText("Project name")).toHaveValue("Payments Service")
    );
    const createButton = screen.getByRole("button", { name: "Create project" });
    await waitFor(() => expect(createButton).toBeEnabled());
    fireEvent.click(createButton);

    expect(await screen.findByText("Project with this name already exists.")).toBeInTheDocument();
    expect(toast.error).toHaveBeenCalledWith("Project with this name already exists.");
    expect(screen.getByLabelText("Project name")).toHaveValue("Payments Service");
    await waitFor(() => expect(createButton).toBeEnabled());
    expect(screen.queryByText("Project proj-9")).toBeNull();
  });

  it("blocks creation honestly for an empty repository", async () => {
    projectsAPI.inspectRepository.mockResolvedValue(
      makeReady({ branches: [], default_branch: null })
    );
    renderForm();

    await inspectUrl();
    const emptyMessages = await screen.findAllByText(EMPTY_REPOSITORY_MESSAGE);
    expect(emptyMessages.length).toBeGreaterThanOrEqual(2);
    expect(within(summary()).getByText("Not selected", { selector: "dd" })).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Branch" })).toBeNull();
    expect(screen.getByRole("button", { name: "Create project" })).toBeDisabled();
  });
});
```

- [ ] **Step 2: Run the tests and confirm failure**

Run: `cd frontend; npx vitest run src/components/projects/ProjectSetupForm.source.test.jsx src/components/projects/ProjectSetupForm.details.test.jsx`

Expected: both test files fail while importing `./ProjectSetupForm` because the component does not exist yet.

- [ ] **Step 3: Implement the shared ProjectSetupForm**

Create `frontend/src/components/projects/ProjectSetupForm.jsx`:

```jsx
import { useEffect, useMemo, useReducer, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { ArrowPathIcon } from "@heroicons/react/24/outline";
import { Button } from "../ui/StyleComponents";
import { getApiErrorMessage, projectsAPI } from "../../services/api";
import { PROJECT_SCANNER_OPTIONS } from "../../utils/scanTypes";
import {
  BUILT_IN_CATEGORIES,
  CUSTOM_CATEGORY_SELECT_VALUE,
  categoryLabelForValue,
  getCustomCategorySuggestions,
  validateCustomCategory,
} from "../../utils/projectCategory";
import { getGitHubAccessLabel } from "../../utils/githubIntegration";
import { useGitHubIntegration } from "../../hooks/useGitHubIntegration";
import { useRepositoryInspection } from "../../hooks/useRepositoryInspection";
import RepositoryBranchCombobox from "./RepositoryBranchCombobox";
import GitHubRepositoryPicker from "./GitHubRepositoryPicker";
import {
  MISSING_REQUIREMENTS,
  URL_CHANGE_CREDENTIAL_WARNING,
  buildProjectPayload,
  createSetupState,
  getEditCategorySuggestion,
  getSetupMissingRequirements,
  getSummaryAccessLabel,
  getSummaryCategoryLabel,
  getSummaryRepositoryName,
  isCanonicalGitHubUrl,
  repositoryUrlFromGitHubItem,
  setupFormReducer,
} from "./projectSetupHelpers";

const INPUT_CLASS =
  "w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3.5 py-2.5 text-sm text-white placeholder:text-gray-600 focus:border-brass-400/50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/30 aria-[invalid=true]:border-red-500/60";
const LABEL_CLASS = "mb-1.5 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500";
const HELP_CLASS = "mt-1 text-xs leading-relaxed text-gray-500";
const SECTION_CLASS = "rounded-panel border border-gray-800/80 bg-[#0e1011] p-5 sm:p-6";
const GITHUB_TOKEN_HELP =
  "For GitHub, use a fine-grained token with read access to repository contents and metadata, or a classic token with repo access.";
const CREDENTIAL_REQUIRED_COPY =
  "This repository is private or unavailable. Enter an access token to check access.";
const RECONNECT_REQUIRED_COPY =
  "GitHub must be reconnected or a project access token supplied to access this repository.";

const OPTION_CLASS = "cursor-pointer [&>option]:bg-[#0e1011] [&>option]:text-gray-200";

function credentialRequiredMessage(reason) {
  if (reason === "github_reconnect_required") return RECONNECT_REQUIRED_COPY;
  return CREDENTIAL_REQUIRED_COPY;
}

function unreachableMessage(state) {
  switch (state?.reason) {
    case "timeout":
      return "Repository check timed out. Try again.";
    case "network":
      return "Could not reach the repository host. Check the URL and try again.";
    case "rate_limited":
      return "GitHub rate limit reached. Wait a moment and try again.";
    case "provider_unavailable":
      return "The repository host is unavailable right now. Try again.";
    default:
      return state?.error || "Repository could not be reached. Check the URL and try again.";
  }
}

const ProjectSetupForm = ({ mode = "create", project = null, onSaved = null }) => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [state, dispatch] = useReducer(setupFormReducer, project, createSetupState);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [tagInput, setTagInput] = useState("");
  const [formError, setFormError] = useState(null);
  const [tokenFieldError, setTokenFieldError] = useState(null);
  const [tokenCheckPending, setTokenCheckPending] = useState(false);
  const [showErrors, setShowErrors] = useState(false);
  const [touched, setTouched] = useState({});
  const [customCategoryTouched, setCustomCategoryTouched] = useState(false);
  const lastAppliedInspectionRef = useRef(null);
  const categorySelectRef = useRef(null);

  const integration = useGitHubIntegration();
  const inspection = useRepositoryInspection({
    repositoryUrl: state.repository.url,
    projectId: mode === "edit" ? project?.id || null : null,
  });
  const githubState = integration?.state || "unconfigured";
  const returnTo =
    mode === "edit" && project?.id ? `/project/${project.id}?tab=settings` : "/projects/new";

  const { data: existingProjects } = useQuery({
    queryKey: ["projects", "categorySuggestions"],
    queryFn: () =>
      projectsAPI
        .getProjects({ limit: 100 })
        .then(
          (res) =>
            res?.projects ||
            res?.data?.projects ||
            (Array.isArray(res?.data) ? res.data : null) ||
            (Array.isArray(res) ? res : [])
        ),
    retry: false,
    staleTime: 60000,
  });

  const customCategorySuggestions = useMemo(
    () => getCustomCategorySuggestions(existingProjects || []),
    [existingProjects]
  );

  useEffect(() => {
    if (inspection.state.status !== "ready") {
      lastAppliedInspectionRef.current = null;
      return;
    }
    if (lastAppliedInspectionRef.current === inspection.state) return;
    lastAppliedInspectionRef.current = inspection.state;
    dispatch({ type: "APPLY_INSPECTION", inspection: inspection.state, mode });
  }, [inspection.state, mode]);

  const missing = getSetupMissingRequirements(state, {
    mode,
    project,
    inspectionState: inspection.state,
    githubState,
  });
  const originalUrl = (project?.repository?.url || project?.repository_url || "").trim();
  const urlChanged = mode === "edit" && state.repository.url.trim() !== originalUrl;
  const action = state.credential_action || "keep";
  const inspectionResult = inspection.state.result;
  const inspectionRepository = inspectionResult?.repository || null;
  const isGithubRepo =
    inspection.state.provider === "github" || isCanonicalGitHubUrl(state.repository.url);
  const githubCanUseConnection =
    githubState === "connected" && isCanonicalGitHubUrl(state.repository.url);
  const showTokenField =
    inspection.state.status === "credential_required" ||
    (mode === "edit" && action === "replace_token" && !state.token_verified);
  const showSavedCredential = mode === "edit" && !urlChanged && state.has_saved_token;
  const showConnectionCredential =
    mode === "edit" &&
    !urlChanged &&
    !state.has_saved_token &&
    state.credential_source === "github_connection";
  const credentialError = tokenFieldError || inspection.state.tokenError;
  const customValidation = state.custom_category_active
    ? validateCustomCategory(state.custom_category)
    : { value: null, error: null };
  const showCustomError = (customCategoryTouched || showErrors) && Boolean(customValidation.error);

  const editSuggestion =
    mode === "edit" && inspection.state.status === "ready"
      ? getEditCategorySuggestion(state, inspection.state.result?.category_suggestion)
      : null;
  const editSuggestionLabel = editSuggestion
    ? categoryLabelForValue(editSuggestion.category, editSuggestion.custom_category)
    : "";

  const mutation = useMutation({
    mutationFn: (payload) =>
      mode === "edit"
        ? projectsAPI.updateProject(project.id, payload)
        : projectsAPI.createProject(payload),
    onSuccess: (saved) => {
      setFormError(null);
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["project"] });
      queryClient.invalidateQueries({ queryKey: ["projectAnalytics"] });
      queryClient.invalidateQueries({ queryKey: ["projectTemplates"] });
      if (mode === "edit") {
        toast.success("Project updated successfully!");
        dispatch({ type: "MARK_SAVED", project: saved || {} });
        if (saved && project?.id) {
          queryClient.setQueryData(["project", project.id], (current) =>
            current ? { ...current, ...saved } : saved
          );
        }
        onSaved?.(saved);
        return;
      }
      toast.success("Project created successfully!");
      const savedId = saved?.id || saved?._id || saved?.project?.id;
      onSaved?.(saved);
      if (savedId) navigate(`/project/${savedId}`);
    },
    onError: (error) => {
      const message = getApiErrorMessage(error, "Could not save project.");
      setFormError(message);
      toast.error(message);
    },
  });

  const handleSelectRepository = (repository) => {
    const url = repositoryUrlFromGitHubItem(repository);
    if (!url) return;
    dispatch({ type: "SET_REPOSITORY_URL", value: url });
  };

  const handleCheckToken = async () => {
    const token = state.repository.access_token.trim();
    if (!token) {
      setTokenFieldError(MISSING_REQUIREMENTS.TOKEN_REQUIRED);
      return;
    }
    setTokenFieldError(null);
    dispatch({ type: "BEGIN_TOKEN_CHECK", edit: mode === "edit" });
    setTokenCheckPending(true);
    try {
      const result = await inspection.checkWithToken(token);
      if (result?.status === "ready" && result.credential_used === "explicit_token") {
        dispatch({ type: "TOKEN_VERIFIED" });
      }
    } finally {
      setTokenCheckPending(false);
    }
  };

  const addTag = () => {
    const tag = tagInput.trim();
    if (!tag) return;
    dispatch({ type: "ADD_TAG", tag });
    setTagInput("");
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    setShowErrors(true);
    if (missing.length > 0) return;
    const payload = buildProjectPayload(state, {
      mode,
      project,
      inspectionState: inspection.state,
    });
    mutation.mutate(payload);
  };

  const nameMissing = missing.includes(MISSING_REQUIREMENTS.NAME);
  const nameInvalid = nameMissing && Boolean(touched.name || showErrors);
  const urlMissing = missing.includes(MISSING_REQUIREMENTS.REPO_URL);
  const urlInvalid = urlMissing && Boolean(touched.repositoryUrl || showErrors);
  const timeoutMissing = missing.includes(MISSING_REQUIREMENTS.TIMEOUT);

  return (
    <form
      noValidate
      onSubmit={handleSubmit}
      className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_320px]"
    >
      <div className="min-w-0 space-y-6">
        <section className={SECTION_CLASS} aria-labelledby="source-heading">
          <p className="font-mono text-[10px] uppercase tracking-eyebrow text-brass-400">01</p>
          <h2 id="source-heading" className="mt-1 font-display text-2xl text-white">
            Source
          </h2>
          <p className="mt-1 text-sm leading-relaxed text-gray-500">
            Choose a connected GitHub repository or enter a repository URL to check access.
          </p>

          <div className="mt-5 space-y-3">
            <h3 className="text-sm font-medium text-white">Connected GitHub repository</h3>
            <GitHubRepositoryPicker
              integration={integration}
              onSelect={handleSelectRepository}
              returnTo={returnTo}
            />
          </div>

          <div className="mt-5 border-t border-gray-800/80 pt-5">
            <label htmlFor="repository-url" className={LABEL_CLASS}>
              Repository URL
            </label>
            <input
              id="repository-url"
              type="url"
              value={state.repository.url}
              onChange={(event) =>
                dispatch({ type: "SET_REPOSITORY_URL", value: event.target.value })
              }
              onBlur={() => setTouched((prev) => ({ ...prev, repositoryUrl: true }))}
              placeholder="https://github.com/org/repo"
              autoComplete="off"
              spellCheck={false}
              aria-invalid={urlInvalid ? "true" : undefined}
              aria-describedby={urlInvalid ? "repository-url-error" : undefined}
              className={INPUT_CLASS}
            />
            {urlInvalid && (
              <p id="repository-url-error" className="mt-1 text-xs text-red-400">
                {MISSING_REQUIREMENTS.REPO_URL}
              </p>
            )}
          </div>

          {mode === "edit" && urlChanged && (
            <p
              role="status"
              className="mt-4 rounded-onyx border border-amber-500/25 bg-amber-500/[0.06] px-3.5 py-3 text-sm leading-relaxed text-amber-200"
            >
              {URL_CHANGE_CREDENTIAL_WARNING}
            </p>
          )}

          {showSavedCredential && (
            <div className="mt-4 space-y-2 rounded-onyx border border-gray-800 bg-[#0b0c0d] p-3.5">
              <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                Repository credential
              </p>
              {action === "keep" && (
                <p role="status" className="text-sm text-gray-200">
                  Token saved. ONYX never shows a saved token; it is encrypted on the server.
                </p>
              )}
              {action === "replace_token" && !state.token_verified && (
                <p role="status" className="text-sm text-gray-200">
                  Enter a new token below, then check access before saving.
                </p>
              )}
              {action === "replace_token" && state.token_verified && (
                <p role="status" className="text-sm text-gray-200">
                  New token checked. It will replace the saved token when you save.
                </p>
              )}
              {action === "remove_token" && (
                <p role="status" className="text-sm text-amber-200">
                  The saved token will be removed when you save.
                </p>
              )}
              {action === "use_connection" && (
                <p role="status" className="text-sm text-gray-200">
                  This project will use your GitHub connection instead of the saved token when you
                  save.
                </p>
              )}
              <div className="flex flex-wrap gap-2">
                <Button
                  type="button"
                  variant={action === "keep" ? "secondary" : "ghost"}
                  size="sm"
                  aria-pressed={action === "keep"}
                  onClick={() => dispatch({ type: "SET_CREDENTIAL_ACTION", action: "keep" })}
                >
                  Keep saved token
                </Button>
                <Button
                  type="button"
                  variant={action === "replace_token" ? "secondary" : "ghost"}
                  size="sm"
                  aria-pressed={action === "replace_token"}
                  onClick={() =>
                    dispatch({ type: "SET_CREDENTIAL_ACTION", action: "replace_token" })
                  }
                >
                  Replace token
                </Button>
                <Button
                  type="button"
                  variant={action === "remove_token" ? "secondary" : "ghost"}
                  size="sm"
                  aria-pressed={action === "remove_token"}
                  onClick={() =>
                    dispatch({ type: "SET_CREDENTIAL_ACTION", action: "remove_token" })
                  }
                >
                  Remove
                </Button>
              </div>
            </div>
          )}

          {showConnectionCredential && (
            <div className="mt-4 space-y-2 rounded-onyx border border-gray-800 bg-[#0b0c0d] p-3.5">
              <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                Repository credential
              </p>
              {action === "keep" && (
                <p role="status" className="text-sm text-gray-200">
                  Using your GitHub connection. ONYX uses it only to read this repository.
                </p>
              )}
              {action === "remove_token" && (
                <p role="status" className="text-sm text-amber-200">
                  The GitHub connection credential will be removed from this project when you save.
                </p>
              )}
              {action === "use_connection" && (
                <p role="status" className="text-sm text-gray-200">
                  This project will use your GitHub connection when you save.
                </p>
              )}
              <div className="flex flex-wrap gap-2">
                {action !== "keep" && (
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => dispatch({ type: "SET_CREDENTIAL_ACTION", action: "keep" })}
                  >
                    Keep connection
                  </Button>
                )}
                <Button
                  type="button"
                  variant={action === "remove_token" ? "secondary" : "ghost"}
                  size="sm"
                  aria-pressed={action === "remove_token"}
                  onClick={() =>
                    dispatch({ type: "SET_CREDENTIAL_ACTION", action: "remove_token" })
                  }
                >
                  Remove credential
                </Button>
              </div>
            </div>
          )}

          {mode === "edit" &&
            action === "replace_token" &&
            state.token_verified &&
            !showSavedCredential && (
              <div className="mt-4 flex flex-wrap items-center gap-2 rounded-onyx border border-brass-500/25 bg-brass-500/[0.05] p-3.5">
                <p role="status" className="text-sm text-brass-200">
                  New token checked. It will be used when you save.
                </p>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() =>
                    dispatch({ type: "SET_CREDENTIAL_ACTION", action: "replace_token" })
                  }
                >
                  Change token
                </Button>
              </div>
            )}

          {mode === "edit" &&
            action === "use_connection" &&
            !showSavedCredential &&
            !showConnectionCredential && (
              <div className="mt-4 flex flex-wrap items-center gap-2 rounded-onyx border border-brass-500/25 bg-brass-500/[0.05] p-3.5">
                <p role="status" className="text-sm text-brass-200">
                  This project will use your GitHub connection when you save.
                </p>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => dispatch({ type: "SET_CREDENTIAL_ACTION", action: "keep" })}
                >
                  Cancel
                </Button>
              </div>
            )}

          {mode === "edit" &&
            githubCanUseConnection &&
            action !== "use_connection" &&
            state.credential_source !== "github_connection" && (
              <div className="mt-4">
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  leftIcon={<ArrowPathIcon className="h-4 w-4" />}
                  onClick={() =>
                    dispatch({ type: "SET_CREDENTIAL_ACTION", action: "use_connection" })
                  }
                >
                  Use GitHub connection
                </Button>
              </div>
            )}

          <div aria-live="polite" className="mt-4 space-y-3">
            {inspection.state.status === "checking" && (
              <p
                role="status"
                className="font-mono text-xs uppercase tracking-eyebrow text-brass-300"
              >
                Checking repository access...
              </p>
            )}

            {inspection.state.status === "ready" && inspectionResult && (
              <div className="space-y-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded-full border px-2.5 py-1 font-mono text-[10px] uppercase tracking-eyebrow ${
                      inspectionResult.visibility === "private"
                        ? "border-amber-500/25 bg-amber-500/[0.07] text-amber-300"
                        : "border-green-500/25 bg-green-500/[0.06] text-green-300"
                    }`}
                  >
                    {inspectionResult.visibility === "private"
                      ? "Private"
                      : inspectionResult.provider === "github"
                        ? "Public"
                        : "Publicly accessible"}
                  </span>
                  {inspectionResult.credential_used !== "none" && (
                    <span className="text-xs text-gray-400">
                      {getGitHubAccessLabel(inspectionResult)}
                    </span>
                  )}
                </div>

                {inspectionRepository && (
                  <div className="rounded-onyx border border-gray-800 bg-[#0b0c0d] p-3.5">
                    <p className="text-sm font-medium text-white">
                      {inspectionRepository.full_name || inspectionRepository.name}
                    </p>
                    {inspectionRepository.description && (
                      <p className="mt-1 text-xs leading-relaxed text-gray-400">
                        {inspectionRepository.description}
                      </p>
                    )}
                    <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-gray-500">
                      {inspectionRepository.language && (
                        <span className="font-mono">{inspectionRepository.language}</span>
                      )}
                      {Array.isArray(inspectionRepository.topics) &&
                        inspectionRepository.topics.map((topic) => (
                          <span
                            key={topic}
                            className="rounded-full border border-gray-800 px-2 py-0.5 font-mono text-[10px] text-gray-400"
                          >
                            {topic}
                          </span>
                        ))}
                    </div>
                  </div>
                )}

                <RepositoryBranchCombobox
                  id="project-branch"
                  branches={inspectionResult.branches || []}
                  value={state.repository.branch}
                  onChange={(branch) => dispatch({ type: "SET_BRANCH", value: branch })}
                  defaultBranch={inspectionResult.default_branch}
                  truncated={Boolean(inspectionResult.branches_truncated)}
                />
              </div>
            )}

            {inspection.state.status === "credential_required" && (
              <p
                role="alert"
                className="rounded-onyx border border-amber-500/25 bg-amber-500/[0.06] px-3.5 py-3 text-sm leading-relaxed text-amber-200"
              >
                {credentialRequiredMessage(inspection.state.reason)}
              </p>
            )}

            {inspection.state.status === "unreachable" && (
              <div className="space-y-2">
                <p role="alert" className="text-sm leading-relaxed text-red-300">
                  {unreachableMessage(inspection.state)}
                </p>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => inspection.retry()}
                >
                  Retry
                </Button>
              </div>
            )}
          </div>

          {showTokenField && (
            <div className="mt-4 space-y-2 rounded-onyx border border-gray-800 bg-[#0b0c0d] p-3.5">
              <label htmlFor="project-access-token" className={LABEL_CLASS}>
                Project access token
              </label>
              <input
                id="project-access-token"
                type="password"
                value={state.repository.access_token}
                onChange={(event) => {
                  setTokenFieldError(null);
                  dispatch({ type: "SET_TOKEN", value: event.target.value });
                }}
                autoComplete="off"
                spellCheck={false}
                aria-invalid={credentialError ? "true" : undefined}
                aria-describedby={
                  credentialError
                    ? "project-access-token-error project-access-token-help"
                    : "project-access-token-help"
                }
                className={INPUT_CLASS}
              />
              <p id="project-access-token-help" className={HELP_CLASS}>
                {isGithubRepo
                  ? GITHUB_TOKEN_HELP
                  : "Enter an access token that can read this repository. ONYX encrypts saved tokens."}
              </p>
              {credentialError && (
                <p id="project-access-token-error" role="alert" className="text-xs text-red-300">
                  {credentialError}
                </p>
              )}
              <Button
                type="button"
                variant="secondary"
                size="sm"
                isLoading={tokenCheckPending}
                onClick={handleCheckToken}
              >
                Check access
              </Button>
            </div>
          )}
        </section>

        <section className={SECTION_CLASS} aria-labelledby="details-heading">
          <p className="font-mono text-[10px] uppercase tracking-eyebrow text-brass-400">02</p>
          <h2 id="details-heading" className="mt-1 font-display text-2xl text-white">
            Project details
          </h2>
          <p className="mt-1 text-sm leading-relaxed text-gray-500">
            Name the project and choose how it is categorized and prioritized.
          </p>

          <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <label htmlFor="project-name" className={LABEL_CLASS}>
                Project name
              </label>
              <input
                id="project-name"
                type="text"
                value={state.name}
                onChange={(event) =>
                  dispatch({ type: "SET_FIELD", field: "name", value: event.target.value })
                }
                onBlur={() => setTouched((prev) => ({ ...prev, name: true }))}
                placeholder="Repository name"
                autoComplete="off"
                aria-invalid={nameInvalid ? "true" : undefined}
                aria-describedby={nameInvalid ? "project-name-error" : undefined}
                className={INPUT_CLASS}
              />
              {nameInvalid && (
                <p id="project-name-error" className="mt-1 text-xs text-red-400">
                  {MISSING_REQUIREMENTS.NAME}
                </p>
              )}
            </div>

            <div className="sm:col-span-2">
              <label htmlFor="project-description" className={LABEL_CLASS}>
                Description
              </label>
              <textarea
                id="project-description"
                rows={3}
                value={state.description}
                onChange={(event) =>
                  dispatch({ type: "SET_FIELD", field: "description", value: event.target.value })
                }
                placeholder="What does this repository do?"
                className={`${INPUT_CLASS} resize-y`}
              />
            </div>

            <div>
              <label htmlFor="project-category" className={LABEL_CLASS}>
                Category
              </label>
              <select
                ref={categorySelectRef}
                id="project-category"
                value={state.custom_category_active ? CUSTOM_CATEGORY_SELECT_VALUE : state.category}
                onChange={(event) =>
                  dispatch({
                    type: "SET_CATEGORY",
                    category: event.target.value,
                    custom_category: state.custom_category,
                  })
                }
                aria-invalid={state.category === "other" && showCustomError ? "true" : undefined}
                aria-describedby={
                  state.category === "other" && showCustomError
                    ? "custom-category-error"
                    : undefined
                }
                className={`${INPUT_CLASS} ${OPTION_CLASS}`}
              >
                <option value="" disabled>
                  Select a category
                </option>
                {BUILT_IN_CATEGORIES.map((category) => (
                  <option key={category.value} value={category.value}>
                    {category.label}
                  </option>
                ))}
                <option value={CUSTOM_CATEGORY_SELECT_VALUE}>Custom category...</option>
              </select>
              {mode === "create" && state.suggestion_reason && (
                <p
                  role="status"
                  className="mt-2 flex flex-wrap items-center gap-2 text-xs leading-relaxed text-brass-300"
                >
                  <span>{state.suggestion_reason}</span>
                  <button
                    type="button"
                    onClick={() => categorySelectRef.current?.focus()}
                    className="rounded text-xs font-medium text-white underline decoration-brass-400/50 underline-offset-2 hover:decoration-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                  >
                    Change
                  </button>
                </p>
              )}
              {mode === "edit" && editSuggestion && (
                <div className="mt-2 rounded-onyx border border-gray-800 bg-[#0b0c0d] p-3">
                  <p className="text-xs leading-relaxed text-gray-400">
                    Suggested: <span className="text-gray-200">{editSuggestionLabel}</span>
                    {editSuggestion.reason ? ` — ${editSuggestion.reason}` : ""}
                  </p>
                  <button
                    type="button"
                    onClick={() =>
                      dispatch({ type: "APPLY_SUGGESTION", suggestion: editSuggestion })
                    }
                    className="mt-2 rounded text-xs font-medium text-brass-300 underline decoration-brass-400/50 underline-offset-2 hover:text-brass-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                  >
                    Use suggestion
                  </button>
                </div>
              )}
            </div>

            <div>
              <label htmlFor="project-priority" className={LABEL_CLASS}>
                Priority
              </label>
              <select
                id="project-priority"
                value={state.priority}
                onChange={(event) =>
                  dispatch({ type: "SET_FIELD", field: "priority", value: event.target.value })
                }
                className={`${INPUT_CLASS} ${OPTION_CLASS}`}
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>
            </div>

            {mode === "edit" && (
              <div>
                <label htmlFor="project-status" className={LABEL_CLASS}>
                  Status
                </label>
                <select
                  id="project-status"
                  value={state.status}
                  onChange={(event) =>
                    dispatch({ type: "SET_FIELD", field: "status", value: event.target.value })
                  }
                  className={`${INPUT_CLASS} ${OPTION_CLASS}`}
                >
                  <option value="active">Active</option>
                  <option value="inactive">Inactive</option>
                  <option value="archived">Archived</option>
                </select>
              </div>
            )}
          </div>

          {state.custom_category_active && (
            <div className="mt-4">
              <label htmlFor="custom-category" className={LABEL_CLASS}>
                Custom category
              </label>
              <input
                id="custom-category"
                type="text"
                value={state.custom_category}
                onChange={(event) =>
                  dispatch({ type: "SET_CUSTOM_CATEGORY", value: event.target.value })
                }
                onBlur={() => setCustomCategoryTouched(true)}
                maxLength={80}
                list="custom-category-suggestions"
                autoComplete="off"
                aria-invalid={showCustomError ? "true" : undefined}
                aria-describedby={showCustomError ? "custom-category-error" : undefined}
                className={INPUT_CLASS}
              />
              <datalist id="custom-category-suggestions">
                {customCategorySuggestions.map((value) => (
                  <option key={value} value={value} />
                ))}
              </datalist>
              <p className={HELP_CLASS}>
                Trimmed to 1-50 characters. ONYX collapses repeated whitespace.
              </p>
              {showCustomError && (
                <p id="custom-category-error" role="alert" className="mt-1 text-xs text-red-300">
                  {customValidation.error}
                </p>
              )}
            </div>
          )}

          <div className="mt-4">
            <label htmlFor="project-tag-input" className={LABEL_CLASS}>
              Tags
            </label>
            <div className="flex flex-wrap items-center gap-2">
              <input
                id="project-tag-input"
                type="text"
                value={tagInput}
                onChange={(event) => setTagInput(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    event.preventDefault();
                    addTag();
                  }
                }}
                placeholder="Add a tag"
                autoComplete="off"
                className={`${INPUT_CLASS} max-w-[260px]`}
              />
              <Button type="button" variant="secondary" size="sm" onClick={addTag}>
                Add tag
              </Button>
            </div>
            {state.tags.length > 0 && (
              <ul className="mt-3 flex flex-wrap gap-2" aria-label="Project tags">
                {state.tags.map((tag) => (
                  <li
                    key={tag}
                    className="inline-flex items-center gap-1.5 rounded-full border border-gray-800 bg-[#0b0c0d] px-2.5 py-1 text-xs text-gray-300"
                  >
                    {tag}
                    <button
                      type="button"
                      aria-label={`Remove tag ${tag}`}
                      onClick={() => dispatch({ type: "REMOVE_TAG", tag })}
                      className="rounded-full text-gray-500 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                    >
                      x
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>

        <section className={SECTION_CLASS} aria-labelledby="scanning-heading">
          <p className="font-mono text-[10px] uppercase tracking-eyebrow text-brass-400">03</p>
          <h2 id="scanning-heading" className="mt-1 font-display text-2xl text-white">
            Scanning
          </h2>
          <p className="mt-1 text-sm leading-relaxed text-gray-500">
            All three repository scanners are enabled by default. Toggle them to match your needs.
          </p>

          <fieldset className="mt-5">
            <legend className="sr-only">Repository scanners</legend>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              {PROJECT_SCANNER_OPTIONS.map((scanner) => {
                const checked = state.scan_config.enabled_scanners.includes(scanner.value);
                return (
                  <label
                    key={scanner.value}
                    htmlFor={`scanner-${scanner.value}`}
                    className={`flex cursor-pointer items-start gap-2.5 rounded-onyx border p-3.5 transition-colors ${
                      checked
                        ? "border-brass-500/40 bg-brass-500/[0.05]"
                        : "border-gray-800 bg-[#0b0c0d]"
                    }`}
                  >
                    <input
                      id={`scanner-${scanner.value}`}
                      type="checkbox"
                      checked={checked}
                      aria-label={scanner.label}
                      onChange={() => dispatch({ type: "TOGGLE_SCANNER", scanner: scanner.value })}
                      className="mt-0.5 h-4 w-4 rounded border-gray-700 bg-[#0b0c0d] text-brass-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                    />
                    <span>
                      <span className="block text-sm font-medium text-white">{scanner.label}</span>
                      <span className="mt-0.5 block text-xs leading-relaxed text-gray-500">
                        {scanner.description}
                      </span>
                    </span>
                  </label>
                );
              })}
            </div>
          </fieldset>

          <div className="mt-5 border-t border-gray-800/80 pt-4">
            <button
              type="button"
              onClick={() => setShowAdvanced((value) => !value)}
              aria-expanded={showAdvanced}
              aria-controls="scanning-advanced"
              className="inline-flex items-center gap-2 rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 py-1.5 text-xs font-medium text-gray-300 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
            >
              Advanced
              <span aria-hidden="true">{showAdvanced ? "-" : "+"}</span>
            </button>

            {showAdvanced && (
              <div id="scanning-advanced" className="mt-4 space-y-4">
                <label htmlFor="auto-scan-on-push" className="flex items-start gap-2.5">
                  <input
                    id="auto-scan-on-push"
                    type="checkbox"
                    checked={state.scan_config.auto_scan_on_push}
                    aria-label="Auto-scan on push"
                    onChange={(event) =>
                      dispatch({
                        type: "SET_SCAN_FIELD",
                        field: "auto_scan_on_push",
                        value: event.target.checked,
                      })
                    }
                    className="mt-0.5 h-4 w-4 rounded border-gray-700 bg-[#0b0c0d] text-brass-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                  />
                  <span>
                    <span className="block text-sm text-white">Auto-scan on push</span>
                    <span className="mt-0.5 block text-xs leading-relaxed text-gray-500">
                      Starts a scan when ONYX receives a repository push webhook.
                    </span>
                  </span>
                </label>

                <div>
                  <label htmlFor="scan-timeout-minutes" className={LABEL_CLASS}>
                    Scan timeout (minutes)
                  </label>
                  <input
                    id="scan-timeout-minutes"
                    type="number"
                    min={5}
                    max={180}
                    value={state.scan_config.scan_timeout_minutes}
                    onChange={(event) =>
                      dispatch({
                        type: "SET_SCAN_FIELD",
                        field: "scan_timeout_minutes",
                        value: event.target.value === "" ? "" : Number(event.target.value),
                      })
                    }
                    aria-invalid={timeoutMissing ? "true" : undefined}
                    aria-describedby={
                      timeoutMissing ? "scan-timeout-error scan-timeout-help" : "scan-timeout-help"
                    }
                    className={`${INPUT_CLASS} max-w-[180px]`}
                  />
                  <p id="scan-timeout-help" className={HELP_CLASS}>
                    Allowed range: 5-180 minutes. Default is 60 minutes.
                  </p>
                  {timeoutMissing && (
                    <p id="scan-timeout-error" className="mt-1 text-xs text-red-400">
                      {MISSING_REQUIREMENTS.TIMEOUT}
                    </p>
                  )}
                </div>
              </div>
            )}
          </div>
        </section>
      </div>

      <aside
        aria-label="Setup Summary"
        className="space-y-4 rounded-panel border border-gray-800/80 bg-[#0e1011] p-5 xl:sticky xl:top-6"
      >
        <h2 className="font-display text-xl text-white">Setup Summary</h2>
        <dl className="space-y-2 text-sm">
          <div className="flex items-start justify-between gap-3">
            <dt className="text-gray-500">Repository</dt>
            <dd className="min-w-0 text-right text-gray-200">
              {getSummaryRepositoryName(inspection.state)}
            </dd>
          </div>
          <div className="flex items-start justify-between gap-3">
            <dt className="text-gray-500">Access</dt>
            <dd className="text-gray-200">
              {getSummaryAccessLabel({
                url: state.repository.url,
                inspectionState: inspection.state,
              })}
            </dd>
          </div>
          <div className="flex items-start justify-between gap-3">
            <dt className="text-gray-500">Branch</dt>
            <dd className="break-all text-right text-gray-200">
              {state.repository.branch || "Not selected"}
            </dd>
          </div>
          <div className="flex items-start justify-between gap-3">
            <dt className="text-gray-500">Category</dt>
            <dd className="text-right text-gray-200">{getSummaryCategoryLabel(state)}</dd>
          </div>
          <div className="flex items-start justify-between gap-3">
            <dt className="text-gray-500">Scanners</dt>
            <dd className="text-gray-200">
              {state.scan_config.enabled_scanners.length} of {PROJECT_SCANNER_OPTIONS.length}{" "}
              enabled
            </dd>
          </div>
        </dl>

        <div id="setup-missing-requirements" role="status" aria-live="polite">
          {missing.length > 0 && (
            <div className="rounded-onyx border border-gray-800 bg-[#0b0c0d] p-3">
              <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                Missing requirements
              </p>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-xs leading-relaxed text-gray-300">
                {missing.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </div>
          )}
        </div>

        {formError && (
          <p
            role="alert"
            className="rounded-onyx border border-red-500/25 bg-red-500/[0.06] px-3 py-2 text-xs leading-relaxed text-red-300"
          >
            {formError}
          </p>
        )}

        <Button
          type="submit"
          variant="primary"
          className="w-full"
          disabled={missing.length > 0}
          isLoading={mutation.isPending}
          aria-describedby={missing.length > 0 ? "setup-missing-requirements" : undefined}
        >
          {mode === "edit" ? "Save changes" : "Create project"}
        </Button>
      </aside>
    </form>
  );
};

export default ProjectSetupForm;
```

- [ ] **Step 4: Run the shared-form tests**

Run: `cd frontend; npx vitest run src/components/projects/ProjectSetupForm.source.test.jsx src/components/projects/ProjectSetupForm.details.test.jsx`

Expected: 2 files passed; 18 tests passed (8 source, 10 details).

- [ ] **Step 5: Write the failing New Project page test**

Create `frontend/src/pages/NewProject.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("../components/projects/ProjectSetupForm", () => ({
  default: ({ mode }) => <div data-testid="project-setup-form">Setup form mode {mode}</div>,
}));

vi.mock("../services/api", async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    githubIntegrationAPI: {
      getStatus: vi.fn(),
      connect: vi.fn(),
      getRepositories: vi.fn(),
      disconnect: vi.fn(),
    },
  };
});

const { default: NewProject } = await import("./NewProject");

function LocationProbe() {
  const location = useLocation();
  return <div data-testid="location-search">{location.search}</div>;
}

function renderNewProject(initialEntry = "/projects/new") {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");
  const view = render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route
            path="/projects/new"
            element={
              <>
                <NewProject />
                <LocationProbe />
              </>
            }
          />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
  return { ...view, queryClient, invalidateSpy };
}

describe("NewProject page", () => {
  beforeEach(() => vi.clearAllMocks());

  it("renders the page header, breadcrumb and shared create form without a callback notice", () => {
    renderNewProject();

    expect(screen.getByRole("heading", { level: 1, name: "New Project" })).toBeInTheDocument();
    expect(
      screen.getByText(
        "Connect a repository, choose how ONYX scans it, and start tracking its security."
      )
    ).toBeInTheDocument();
    const breadcrumb = screen.getByRole("navigation", { name: "Breadcrumb" });
    expect(breadcrumb).toHaveTextContent("Projects");
    expect(breadcrumb).toHaveTextContent("New Project");
    expect(screen.getByTestId("project-setup-form")).toHaveTextContent("Setup form mode create");
    expect(screen.getByTestId("location-search")).toHaveTextContent("");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("announces a successful GitHub callback and removes OAuth markers from the URL", async () => {
    const { invalidateSpy } = renderNewProject(
      "/projects/new?github=connected&code=connected&source=card"
    );

    expect(await screen.findByRole("status")).toHaveTextContent("GitHub connected.");
    await waitFor(() =>
      expect(screen.getByTestId("location-search")).toHaveTextContent("?source=card")
    );
    expect(screen.queryByText(/github=connected/)).toBeNull();
    expect(screen.getByTestId("location-search").textContent).not.toContain("code=");
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["githubIntegrationStatus"] });
  });

  it("shows a safe error notice for a denied callback and clears the query markers", async () => {
    renderNewProject("/projects/new?github=error&code=access_denied");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("GitHub authorization was cancelled or denied.");
    await waitFor(() => expect(screen.getByTestId("location-search")).toHaveTextContent(""));
    expect(screen.getByTestId("project-setup-form")).toBeInTheDocument();
  });

  it("maps an unknown callback error code to the safe exchange failure message", async () => {
    renderNewProject("/projects/new?github=error&code=unexpected_value");

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "GitHub connection could not be completed. Try connecting again."
    );
    expect(document.body.textContent).not.toContain("unexpected_value");
  });
});
```

- [ ] **Step 6: Run the page test and confirm failure**

Run: `cd frontend; npx vitest run src/pages/NewProject.test.jsx`

Expected: the test file fails while importing `./NewProject` because the page does not exist yet.

- [ ] **Step 7: Implement the page and lazy route**

Create `frontend/src/pages/NewProject.jsx`:

```jsx
import { FolderPlusIcon } from "@heroicons/react/24/outline";
import { PageContainer, PageHeader } from "../layouts";
import ProjectSetupForm from "../components/projects/ProjectSetupForm";
import { useGitHubCallbackNotice } from "../hooks/useGitHubIntegration";

const NOTICE_CLASS = {
  success:
    "mb-6 rounded-onyx border border-green-500/25 bg-green-500/[0.06] px-3.5 py-3 text-sm text-green-200",
  error:
    "mb-6 rounded-onyx border border-red-500/25 bg-red-500/[0.06] px-3.5 py-3 text-sm text-red-300",
};

const NewProject = () => {
  const notice = useGitHubCallbackNotice();

  return (
    <PageContainer>
      <PageHeader
        title="New Project"
        description="Connect a repository, choose how ONYX scans it, and start tracking its security."
        icon={FolderPlusIcon}
        breadcrumb={["Projects", "New Project"]}
      />
      {notice && (
        <p
          role={notice.kind === "error" ? "alert" : "status"}
          className={NOTICE_CLASS[notice.kind] || NOTICE_CLASS.error}
        >
          {notice.message}
        </p>
      )}
      <ProjectSetupForm mode="create" />
    </PageContainer>
  );
};

export default NewProject;
```

Modify `frontend/src/layouts/MainLayout.jsx` with these two edits.

1. Add the lazy import immediately after the existing `ProjectManagement` lazy import:

```jsx
const NewProject = lazy(() => import("../pages/NewProject"));
```

2. Add the route immediately after the `/projects` route and before the `/project/:projectId` route:

```jsx
                <Route
                  path="/projects/new"
                  element={
                    <ErrorBoundary>
                      <NewProject />
                    </ErrorBoundary>
                  }
                />
```

- [ ] **Step 8: Run targeted tests, format, lint, and commit**

Run:

```powershell
cd frontend
npx vitest run src/components/projects/ProjectSetupForm.source.test.jsx src/components/projects/ProjectSetupForm.details.test.jsx src/pages/NewProject.test.jsx
npx prettier --write src/components/projects/ProjectSetupForm.jsx src/components/projects/ProjectSetupForm.source.test.jsx src/components/projects/ProjectSetupForm.details.test.jsx src/pages/NewProject.jsx src/pages/NewProject.test.jsx src/layouts/MainLayout.jsx
npx eslint src/components/projects/ProjectSetupForm.jsx src/components/projects/ProjectSetupForm.source.test.jsx src/components/projects/ProjectSetupForm.details.test.jsx src/pages/NewProject.jsx src/pages/NewProject.test.jsx src/layouts/MainLayout.jsx
```

Expected: 3 files passed; 22 tests passed (8 source, 10 details, 4 page); Prettier formats cleanly; ESLint reports 0 errors and 0 warnings for these files.

Commit:

```powershell
git add frontend/src/components/projects/ProjectSetupForm.jsx frontend/src/components/projects/ProjectSetupForm.source.test.jsx frontend/src/components/projects/ProjectSetupForm.details.test.jsx frontend/src/pages/NewProject.jsx frontend/src/pages/NewProject.test.jsx frontend/src/layouts/MainLayout.jsx
git commit -m "feat: add shared project setup form and new project page"
```

---

### Task 19: Consolidate project editing into Settings and remove legacy forms

**Files:**
- Create: `frontend/src/components/projects/ProjectSetupForm.edit.test.jsx`
- Create: `frontend/src/components/projects/ProjectManagement.test.jsx`
- Create: `frontend/src/components/projects/ProjectDetails.test.jsx`
- Modify: `frontend/src/components/projects/SettingsTab.jsx`
- Modify: `frontend/src/components/projects/ProjectDetails.jsx`
- Modify: `frontend/src/components/projects/ProjectManagement.jsx`
- Modify: `frontend/src/components/projects/ProjectSidebar.jsx`
- Modify: `frontend/src/components/projects/OverviewTab.jsx`
- Modify: `frontend/src/components/projects/ProjectFilters.jsx`
- Modify: `frontend/src/components/projects/index.js`
- Delete: `frontend/src/components/projects/ProjectForm.jsx`
- Delete: `frontend/src/components/projects/EditProjectModal.jsx`
- Delete: `frontend/src/components/projects/RepositoryBranchField.jsx`
- Delete: `frontend/src/components/projects/RepositoryBranchField.test.jsx`

**Interfaces:**
- Consumes: Task 18 `ProjectSetupForm`; Task 15 `getCategoryLabel` and GitHub hooks used by the form; existing project queries/mutations, `DeleteProjectModal`, `PageContainer`/`PageHeader`, and UI components.
- Produces:
  - `SettingsTab` renders the project loading/error states, `<ProjectSetupForm mode="edit" project={project} />`, and the existing collapsible Danger Zone that dispatches `open-delete-modal`.
  - `ProjectDetails` derives the active tab from `?tab=overview|scans|settings` with an unknown value falling back to `overview`, writes tab changes to the URL with `replace: true`, removes `tab` for Overview, routes the sidebar Edit action to Settings, listens for `open-delete-modal`, and no longer renders `EditProjectModal` or owns a duplicate update mutation.
  - `ProjectManagement` routes New Project and the empty-state Create Project action to `/projects/new`, routes project-card Edit to `/project/:id?tab=settings`, keeps card view/delete behavior, and renders no create/edit `ProjectForm` modals.
  - `ProjectSidebar`, `OverviewTab`, and `ProjectFilters` display human-readable category labels via `getCategoryLabel`; `index.js` exports `ProjectSetupForm`, `RepositoryBranchCombobox`, and `GitHubRepositoryPicker` and no longer exports deleted forms.

- [ ] **Step 1: Write the failing edit-flow and navigation tests**

Create `frontend/src/components/projects/ProjectSetupForm.edit.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { mockUseGitHubIntegration } = vi.hoisted(() => ({
  mockUseGitHubIntegration: vi.fn(),
}));

vi.mock("../../hooks/useGitHubIntegration", () => ({
  useGitHubIntegration: (...args) => mockUseGitHubIntegration(...args),
  useGitHubCallbackNotice: () => null,
}));

vi.mock("react-hot-toast", () => {
  const toast = Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() });
  return { default: toast };
});

vi.mock("../../services/api", async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    projectsAPI: {
      ...actual.projectsAPI,
      inspectRepository: vi.fn(),
      createProject: vi.fn(),
      getProjects: vi.fn(),
      updateProject: vi.fn(),
    },
    githubIntegrationAPI: {
      getStatus: vi.fn(),
      connect: vi.fn(),
      getRepositories: vi.fn(),
      disconnect: vi.fn(),
    },
  };
});

const { default: toast } = await import("react-hot-toast");
const { projectsAPI, githubIntegrationAPI } = await import("../../services/api");
const { URL_CHANGE_CREDENTIAL_WARNING } = await import("./projectSetupHelpers");
const { default: ProjectSetupForm } = await import("./ProjectSetupForm");

const QUERY = "https://github.com/acme/payments";
const NEXT_QUERY = "https://github.com/acme/billing";
const SECRET_TOKEN = "ghp_new_secret_token";

const BASE_PROJECT = {
  id: "proj-1",
  name: "Payments Service",
  description: "Payments API",
  category: "web_application",
  custom_category: null,
  priority: "high",
  status: "active",
  tags: ["pci"],
  scan_config: {
    enabled_scanners: ["sast", "secrets", "dependency"],
    auto_scan_on_push: false,
    scan_timeout_minutes: 60,
  },
  repository: {
    url: QUERY,
    branch: "main",
    credential_source: "none",
    has_saved_token: false,
  },
};

function ready({
  visibility = "private",
  credentialUsed = "saved_token",
  branch = "main",
  branches = ["main", "release"],
  repository = {},
  categorySuggestion = null,
} = {}) {
  return {
    status: "ready",
    provider: "github",
    visibility,
    credential_used: credentialUsed,
    default_branch: branch,
    branches,
    branches_truncated: false,
    repository: {
      name: "payments",
      full_name: "acme/payments",
      description: "Payments API",
      language: "TypeScript",
      topics: ["payments"],
      is_private: visibility === "private",
      ...repository,
    },
    category_suggestion: categorySuggestion,
  };
}

function makeIntegration(overrides = {}) {
  return {
    configured: true,
    state: "connected",
    connection: { login: "octocat", avatar_url: "" },
    dependentProjects: [],
    connectMutation: { mutate: vi.fn(), isPending: false, isError: false, error: null },
    disconnectMutation: { mutate: vi.fn(), isPending: false },
    statusQuery: { refetch: vi.fn() },
    ...overrides,
  };
}

function renderEditForm(project, { onSaved = vi.fn() } = {}) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");
  const view = render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[`/project/${project.id}?tab=settings`]}>
        <Routes>
          <Route
            path="/project/:projectId"
            element={<ProjectSetupForm mode="edit" project={project} onSaved={onSaved} />}
          />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
  return { ...view, queryClient, invalidateSpy, onSaved };
}

async function waitForInspectCalls(count) {
  await waitFor(() => expect(projectsAPI.inspectRepository).toHaveBeenCalledTimes(count), {
    timeout: 2500,
  });
}

describe("ProjectSetupForm edit mode", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseGitHubIntegration.mockReturnValue(makeIntegration());
    projectsAPI.getProjects.mockResolvedValue({ data: [] });
    githubIntegrationAPI.getRepositories.mockResolvedValue({
      items: [],
      page: 1,
      has_more: false,
    });
  });

  it("saves metadata-only edits with status and no repository while inspection is pending", async () => {
    projectsAPI.inspectRepository.mockReturnValue(new Promise(() => {}));
    projectsAPI.updateProject.mockResolvedValue({
      ...BASE_PROJECT,
      name: "Payments Platform",
      status: "inactive",
    });
    const { invalidateSpy, onSaved } = renderEditForm(BASE_PROJECT);

    expect(screen.getByLabelText("Status")).toHaveValue("active");
    fireEvent.change(screen.getByLabelText("Project name"), {
      target: { value: "Payments Platform" },
    });
    fireEvent.change(screen.getByLabelText("Status"), { target: { value: "inactive" } });

    const saveButton = screen.getByRole("button", { name: "Save changes" });
    expect(saveButton).toBeEnabled();
    fireEvent.click(saveButton);

    await waitFor(() => expect(projectsAPI.updateProject).toHaveBeenCalledTimes(1));
    expect(projectsAPI.updateProject).toHaveBeenCalledWith("proj-1", {
      name: "Payments Platform",
      description: "Payments API",
      category: "web_application",
      custom_category: null,
      priority: "high",
      tags: ["pci"],
      scan_config: {
        enabled_scanners: ["sast", "secrets", "dependency"],
        auto_scan_on_push: false,
        scan_timeout_minutes: 60,
      },
      status: "inactive",
    });
    const payload = projectsAPI.updateProject.mock.calls[0][1];
    expect(payload).not.toHaveProperty("repository");
    expect(payload).not.toHaveProperty("access_token");
    expect(payload).not.toHaveProperty("use_github_connection");
    expect(payload).not.toHaveProperty("clear_credential");
    await waitFor(() =>
      expect(toast.success).toHaveBeenCalledWith("Project updated successfully!")
    );
    expect(onSaved).toHaveBeenCalledWith(expect.objectContaining({ id: "proj-1" }));
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projects"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["project"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projectAnalytics"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projectTemplates"] });
  });

  it("shows saved-token actions without a token value and removes the token explicitly", async () => {
    const project = {
      ...BASE_PROJECT,
      repository: { ...BASE_PROJECT.repository, credential_source: "token", has_saved_token: true },
    };
    projectsAPI.inspectRepository.mockResolvedValue(ready());
    projectsAPI.updateProject.mockResolvedValue({
      ...project,
      repository: { ...project.repository, credential_source: "none", has_saved_token: false },
    });
    renderEditForm(project);

    await waitForInspectCalls(1);
    expect(projectsAPI.inspectRepository).toHaveBeenCalledWith({
      repository_url: QUERY,
      project_id: "proj-1",
    });
    expect(
      await screen.findByText(
        "Token saved. ONYX never shows a saved token; it is encrypted on the server."
      )
    ).toBeInTheDocument();
    expect(screen.getByText("Private", { selector: "span" })).toBeInTheDocument();
    expect(screen.getByText("Checked with saved project token")).toBeInTheDocument();
    expect(screen.queryByLabelText("Project access token")).toBeNull();
    expect(screen.getByRole("button", { name: "Keep saved token" })).toHaveAttribute(
      "aria-pressed",
      "true"
    );

    fireEvent.click(screen.getByRole("button", { name: "Remove" }));
    expect(screen.getByText("The saved token will be removed when you save.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove" })).toHaveAttribute("aria-pressed", "true");

    const saveButton = screen.getByRole("button", { name: "Save changes" });
    await waitFor(() => expect(saveButton).toBeEnabled());
    fireEvent.click(saveButton);

    await waitFor(() => expect(projectsAPI.updateProject).toHaveBeenCalledTimes(1));
    const payload = projectsAPI.updateProject.mock.calls[0][1];
    expect(payload.clear_credential).toBe(true);
    expect(payload).not.toHaveProperty("access_token");
    expect(payload).not.toHaveProperty("use_github_connection");
    expect(payload).not.toHaveProperty("repository");
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
  });

  it("replaces a saved token only after the new token is checked successfully", async () => {
    const project = {
      ...BASE_PROJECT,
      repository: { ...BASE_PROJECT.repository, credential_source: "token", has_saved_token: true },
    };
    projectsAPI.inspectRepository
      .mockResolvedValueOnce(ready())
      .mockResolvedValueOnce(ready({ credentialUsed: "explicit_token" }));
    projectsAPI.updateProject.mockResolvedValue(project);
    renderEditForm(project);

    await waitForInspectCalls(1);
    await screen.findByText(/Token saved/);
    fireEvent.click(screen.getByRole("button", { name: "Replace token" }));

    const tokenInput = screen.getByLabelText("Project access token");
    expect(tokenInput).toHaveAttribute("type", "password");
    expect(tokenInput).toHaveValue("");
    expect(
      screen.getByText("Enter a new token below, then check access before saving.")
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save changes" })).toBeDisabled();
    expect(
      within(document.getElementById("setup-missing-requirements")).getByText(
        "Enter an access token."
      )
    ).toBeInTheDocument();

    fireEvent.change(tokenInput, { target: { value: SECRET_TOKEN } });
    expect(screen.getByRole("button", { name: "Save changes" })).toBeDisabled();
    expect(
      within(document.getElementById("setup-missing-requirements")).getByText(
        "Check the access token before saving."
      )
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Check access" }));

    await waitForInspectCalls(2);
    expect(projectsAPI.inspectRepository).toHaveBeenLastCalledWith({
      repository_url: QUERY,
      project_id: "proj-1",
      access_token: SECRET_TOKEN,
    });
    expect(await screen.findByText("Checked with access token")).toBeInTheDocument();
    expect(screen.queryByLabelText("Project access token")).toBeNull();
    expect(document.body.textContent).not.toContain(SECRET_TOKEN);

    const saveButton = screen.getByRole("button", { name: "Save changes" });
    await waitFor(() => expect(saveButton).toBeEnabled());
    fireEvent.click(saveButton);

    await waitFor(() => expect(projectsAPI.updateProject).toHaveBeenCalledTimes(1));
    const payload = projectsAPI.updateProject.mock.calls[0][1];
    expect(payload.access_token).toBe(SECRET_TOKEN);
    expect(payload).not.toHaveProperty("clear_credential");
    expect(payload).not.toHaveProperty("use_github_connection");
    expect(payload).not.toHaveProperty("repository");
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
  });

  it("switches a saved-token project to the GitHub connection without duplicating controls", async () => {
    const project = {
      ...BASE_PROJECT,
      repository: { ...BASE_PROJECT.repository, credential_source: "token", has_saved_token: true },
    };
    projectsAPI.inspectRepository.mockResolvedValue(ready());
    projectsAPI.updateProject.mockResolvedValue({
      ...project,
      repository: {
        ...project.repository,
        credential_source: "github_connection",
        has_saved_token: false,
      },
    });
    renderEditForm(project);

    await waitForInspectCalls(1);
    await screen.findByText(/Token saved/);
    fireEvent.click(screen.getByRole("button", { name: "Use GitHub connection" }));

    const status = screen.getByText(
      "This project will use your GitHub connection instead of the saved token when you save."
    );
    expect(status).toHaveAttribute("role", "status");
    expect(
      screen.getAllByText(
        "This project will use your GitHub connection instead of the saved token when you save."
      )
    ).toHaveLength(1);
    expect(screen.queryByRole("button", { name: "Use GitHub connection" })).toBeNull();

    const saveButton = screen.getByRole("button", { name: "Save changes" });
    await waitFor(() => expect(saveButton).toBeEnabled());
    fireEvent.click(saveButton);

    await waitFor(() => expect(projectsAPI.updateProject).toHaveBeenCalledTimes(1));
    const payload = projectsAPI.updateProject.mock.calls[0][1];
    expect(payload.use_github_connection).toBe(true);
    expect(payload).not.toHaveProperty("access_token");
    expect(payload).not.toHaveProperty("clear_credential");
    expect(payload).not.toHaveProperty("repository");
  });

  it("shows a saved GitHub connection once and removes it with clear_credential", async () => {
    const project = {
      ...BASE_PROJECT,
      repository: {
        ...BASE_PROJECT.repository,
        credential_source: "github_connection",
        has_saved_token: false,
      },
    };
    projectsAPI.inspectRepository.mockResolvedValue(ready({ credentialUsed: "github_connection" }));
    projectsAPI.updateProject.mockResolvedValue(project);
    renderEditForm(project);

    await waitForInspectCalls(1);
    expect(
      await screen.findByText(
        "Using your GitHub connection. ONYX uses it only to read this repository."
      )
    ).toBeInTheDocument();
    expect(screen.getByText("Connected via GitHub")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Use GitHub connection" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Keep saved token" })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Remove credential" }));
    expect(
      screen.getByText(
        "The GitHub connection credential will be removed from this project when you save."
      )
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Keep connection" })).toBeInTheDocument();

    const saveButton = screen.getByRole("button", { name: "Save changes" });
    await waitFor(() => expect(saveButton).toBeEnabled());
    fireEvent.click(saveButton);

    await waitFor(() => expect(projectsAPI.updateProject).toHaveBeenCalledTimes(1));
    const payload = projectsAPI.updateProject.mock.calls[0][1];
    expect(payload.clear_credential).toBe(true);
    expect(payload).not.toHaveProperty("access_token");
    expect(payload).not.toHaveProperty("use_github_connection");
    expect(payload).not.toHaveProperty("repository");
  });

  it("warns on URL change, re-inspects project access, and sends repository-only payload", async () => {
    const project = {
      ...BASE_PROJECT,
      repository: { ...BASE_PROJECT.repository, credential_source: "token", has_saved_token: true },
    };
    projectsAPI.inspectRepository.mockResolvedValueOnce(ready()).mockResolvedValueOnce(
      ready({
        visibility: "public",
        credentialUsed: "none",
        branch: "develop",
        branches: ["develop", "main"],
        repository: {
          name: "billing",
          full_name: "acme/billing",
          description: "Billing API",
          is_private: false,
        },
      })
    );
    projectsAPI.updateProject.mockResolvedValue({
      ...project,
      repository: { url: NEXT_QUERY, branch: "develop", credential_source: "none" },
    });
    renderEditForm(project);

    await waitForInspectCalls(1);
    await screen.findByText(/Token saved/);
    expect(screen.queryByText(URL_CHANGE_CREDENTIAL_WARNING)).toBeNull();

    fireEvent.change(screen.getByLabelText("Repository URL"), {
      target: { value: NEXT_QUERY },
    });
    expect(screen.getByText(URL_CHANGE_CREDENTIAL_WARNING)).toHaveAttribute("role", "status");
    expect(screen.queryByText(/Token saved/)).toBeNull();
    expect(screen.queryByLabelText("Project access token")).toBeNull();
    expect(screen.getByText("Checking repository access...")).toBeInTheDocument();
    expect(
      within(screen.getByRole("complementary", { name: "Setup Summary" })).getByText("Checking")
    ).toBeInTheDocument();

    await waitForInspectCalls(2);
    expect(projectsAPI.inspectRepository).toHaveBeenLastCalledWith({
      repository_url: NEXT_QUERY,
      project_id: "proj-1",
    });
    const branch = await screen.findByRole("combobox", { name: "Branch" });
    await waitFor(() => expect(branch).toHaveValue("develop"));
    expect(screen.getByLabelText("Project name")).toHaveValue("Payments Service");
    expect(screen.getByLabelText("Category")).toHaveValue("web_application");
    expect(
      within(screen.getByRole("complementary", { name: "Setup Summary" })).getByText("acme/billing")
    ).toBeInTheDocument();

    const saveButton = screen.getByRole("button", { name: "Save changes" });
    await waitFor(() => expect(saveButton).toBeEnabled());
    fireEvent.click(saveButton);

    await waitFor(() => expect(projectsAPI.updateProject).toHaveBeenCalledTimes(1));
    expect(projectsAPI.updateProject).toHaveBeenCalledWith("proj-1", {
      name: "Payments Service",
      description: "Payments API",
      category: "web_application",
      custom_category: null,
      priority: "high",
      tags: ["pci"],
      scan_config: {
        enabled_scanners: ["sast", "secrets", "dependency"],
        auto_scan_on_push: false,
        scan_timeout_minutes: 60,
      },
      status: "active",
      repository: { url: NEXT_QUERY, branch: "develop" },
    });
    const payload = projectsAPI.updateProject.mock.calls[0][1];
    expect(payload).not.toHaveProperty("access_token");
    expect(payload).not.toHaveProperty("use_github_connection");
    expect(payload).not.toHaveProperty("clear_credential");
  });

  it("keeps the saved category and only applies an edit suggestion on demand", async () => {
    projectsAPI.inspectRepository.mockResolvedValue(
      ready({
        visibility: "public",
        credentialUsed: "none",
        categorySuggestion: {
          category: "api_service",
          custom_category: null,
          label: "API Service",
          reason: "Suggested from topic api",
        },
      })
    );
    projectsAPI.updateProject.mockResolvedValue({
      ...BASE_PROJECT,
      category: "api_service",
    });
    renderEditForm(BASE_PROJECT);

    await waitForInspectCalls(1);
    const category = screen.getByLabelText("Category");
    expect(await screen.findByText(/Suggested:/)).toHaveTextContent(
      "Suggested: API Service — Suggested from topic api"
    );
    expect(category).toHaveValue("web_application");

    fireEvent.click(screen.getByRole("button", { name: "Use suggestion" }));
    expect(category).toHaveValue("api_service");
    expect(screen.queryByText(/Suggested:/)).toBeNull();

    const saveButton = screen.getByRole("button", { name: "Save changes" });
    await waitFor(() => expect(saveButton).toBeEnabled());
    fireEvent.click(saveButton);

    await waitFor(() => expect(projectsAPI.updateProject).toHaveBeenCalledTimes(1));
    const payload = projectsAPI.updateProject.mock.calls[0][1];
    expect(payload.category).toBe("api_service");
    expect(payload.custom_category).toBeNull();
    expect(payload).not.toHaveProperty("repository");
  });
});
```

Create `frontend/src/components/projects/ProjectManagement.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("react-hot-toast", () => {
  const toast = Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() });
  return { default: toast, toast };
});

vi.mock("../../services/api", async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    projectsAPI: {
      ...actual.projectsAPI,
      getProjects: vi.fn(),
      getAnalyticsOverview: vi.fn(),
      getTemplateCategories: vi.fn(),
      deleteProject: vi.fn(),
      updateProject: vi.fn(),
    },
  };
});

const { projectsAPI } = await import("../../services/api");
const { default: ProjectManagement } = await import("./ProjectManagement");

const PROJECT = {
  id: "proj-1",
  name: "Payments Service",
  description: "Payments API",
  category: "api_service",
  custom_category: null,
  priority: "high",
  status: "active",
  security_score: 82,
  repository_url: "https://github.com/acme/payments",
  tags: ["pci"],
  vulnerability_count: { critical: 0, high: 1, medium: 2, low: 3 },
  last_scan: "2026-12-18T10:00:00Z",
};

function LocationProbe() {
  const location = useLocation();
  return <div data-testid="location">{`${location.pathname}${location.search}`}</div>;
}

function renderProjects() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/projects"]}>
        <Routes>
          <Route
            path="/projects"
            element={
              <>
                <ProjectManagement />
                <LocationProbe />
              </>
            }
          />
          <Route path="*" element={<LocationProbe />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("ProjectManagement navigation and cleanup", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    projectsAPI.getProjects.mockResolvedValue({
      data: {
        projects: [PROJECT],
        pagination: { page: 1, perPage: 24, total: 1, totalPages: 1 },
      },
    });
    projectsAPI.getAnalyticsOverview.mockResolvedValue({
      total_projects: 1,
      active_scans: 0,
      average_score: 82,
      total_issues: 6,
    });
    projectsAPI.getTemplateCategories.mockResolvedValue({
      categories: [
        { value: "api_service", label: "API Service" },
        { value: "other", label: "Other" },
      ],
      priorities: [{ value: "high", label: "High" }],
    });
  });

  it("routes the New Project action to the dedicated setup page", async () => {
    renderProjects();

    await screen.findByText("Payments Service");
    fireEvent.click(screen.getByRole("button", { name: "New Project" }));

    expect(screen.getByTestId("location")).toHaveTextContent("/projects/new");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("routes an empty-state Create Project action to the setup page", async () => {
    projectsAPI.getProjects.mockResolvedValue({
      data: {
        projects: [],
        pagination: { page: 1, perPage: 24, total: 0, totalPages: 1 },
      },
    });
    renderProjects();

    fireEvent.click(await screen.findByRole("button", { name: "Create Project" }));

    expect(screen.getByTestId("location")).toHaveTextContent("/projects/new");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("routes project cards to project details", async () => {
    renderProjects();

    fireEvent.click(await screen.findByText("Payments Service"));
    expect(screen.getByTestId("location")).toHaveTextContent("/project/proj-1");
  });

  it("routes the project card Edit action to the Settings tab", async () => {
    renderProjects();

    await screen.findByText("Payments Service");
    fireEvent.click(screen.getByRole("button", { name: "Project actions" }));
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));

    expect(screen.getByTestId("location")).toHaveTextContent("/project/proj-1?tab=settings");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("keeps the delete confirmation flow on the projects page", async () => {
    renderProjects();

    await screen.findByText("Payments Service");
    fireEvent.click(screen.getByRole("button", { name: "Project actions" }));
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));

    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("Delete Project");
    expect(dialog).toHaveTextContent("Payments Service");
    expect(screen.getByTestId("location")).toHaveTextContent("/projects");
    expect(projectsAPI.deleteProject).not.toHaveBeenCalled();
  });

  it("renders human-readable category labels in active filter chips", async () => {
    renderProjects();

    const categorySelect = await screen.findByLabelText("Filter by category");
    fireEvent.change(categorySelect, { target: { value: "api_service" } });

    expect(await screen.findByText("Category: API Service")).toBeInTheDocument();
    expect(screen.queryByText("Category: api_service")).toBeNull();
  });
});
```

Create `frontend/src/components/projects/ProjectDetails.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("react-hot-toast", () => {
  const toast = Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() });
  return { default: toast, toast };
});

vi.mock("../../services/api", async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    projectsAPI: {
      ...actual.projectsAPI,
      getProject: vi.fn(),
      getProjectAnalytics: vi.fn(),
      deleteProject: vi.fn(),
    },
    reportsAPI: {
      ...actual.reportsAPI,
      getReports: vi.fn(),
      getScanStatus: vi.fn(),
      startScan: vi.fn(),
      stopScan: vi.fn(),
    },
  };
});

vi.mock("./ScanPipeline", () => ({ default: () => <div data-testid="scan-pipeline" /> }));
vi.mock("./LiveConsole", () => ({ default: () => <div data-testid="live-console" /> }));
vi.mock("./MetricsDashboard", () => ({
  default: () => <div data-testid="metrics-dashboard" />,
}));
vi.mock("./OverviewTab", () => ({
  default: ({ project }) => <div data-testid="overview-tab">{project.name}</div>,
}));
vi.mock("./ScanHistoryTab", () => ({
  default: () => <div data-testid="scan-history-tab" />,
}));
vi.mock("./ProjectSetupForm", () => ({
  default: ({ mode, project }) => (
    <div data-testid="project-setup-form">{`${mode}:${project?.id}`}</div>
  ),
}));

const { projectsAPI, reportsAPI } = await import("../../services/api");
const { default: ProjectDetails } = await import("./ProjectDetails");

const PROJECT = {
  id: "proj-1",
  name: "Payments Service",
  description: "Payments API",
  category: "other",
  custom_category: "Payments Core",
  priority: "high",
  status: "active",
  tags: ["pci"],
  stats: { security_score: 82, total_scans: 2 },
  repository: { url: "https://github.com/acme/payments", branch: "main" },
  scan_config: { enabled_scanners: ["sast", "secrets", "dependency"] },
};

function LocationProbe() {
  const location = useLocation();
  return <div data-testid="location">{`${location.pathname}${location.search}`}</div>;
}

function renderProjectDetails(initialEntry = "/project/proj-1") {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route
            path="/project/:projectId"
            element={
              <>
                <ProjectDetails />
                <LocationProbe />
              </>
            }
          />
          <Route
            path="/projects"
            element={
              <>
                <div data-testid="projects-route" />
                <LocationProbe />
              </>
            }
          />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("ProjectDetails settings routing and shared form", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    projectsAPI.getProject.mockResolvedValue(PROJECT);
    projectsAPI.getProjectAnalytics.mockResolvedValue({});
    reportsAPI.getReports.mockResolvedValue({ reports: [] });
  });

  it("loads the Settings tab from ?tab=settings with the shared edit form and category label", async () => {
    renderProjectDetails("/project/proj-1?tab=settings");

    expect(
      await screen.findByRole("heading", { level: 1, name: "Payments Service" })
    ).toBeInTheDocument();
    expect(await screen.findByTestId("project-setup-form")).toHaveTextContent("edit:proj-1");
    expect(screen.getByText("Payments Core")).toBeInTheDocument();
    expect(screen.queryByTestId("overview-tab")).toBeNull();
    expect(screen.getByTestId("location")).toHaveTextContent("/project/proj-1?tab=settings");
  });

  it("syncs tab clicks into the URL and removes the tab parameter for Overview", async () => {
    renderProjectDetails();

    expect(await screen.findByTestId("overview-tab")).toHaveTextContent("Payments Service");
    expect(screen.queryByTestId("project-setup-form")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Settings" }));
    expect(await screen.findByTestId("project-setup-form")).toHaveTextContent("edit:proj-1");
    expect(screen.getByTestId("location")).toHaveTextContent("/project/proj-1?tab=settings");

    fireEvent.click(screen.getByRole("button", { name: "Scan History" }));
    expect(await screen.findByTestId("scan-history-tab")).toBeInTheDocument();
    expect(screen.getByTestId("location")).toHaveTextContent("/project/proj-1?tab=scans");

    fireEvent.click(screen.getByRole("button", { name: "Overview" }));
    expect(await screen.findByTestId("overview-tab")).toBeInTheDocument();
    expect(screen.getByTestId("location")).toHaveTextContent("/project/proj-1");
    expect(screen.getByTestId("location").textContent).not.toContain("?");
  });

  it("falls back to Overview for an unknown tab parameter", async () => {
    renderProjectDetails("/project/proj-1?tab=unknown");

    expect(await screen.findByTestId("overview-tab")).toBeInTheDocument();
    expect(screen.queryByTestId("project-setup-form")).toBeNull();
  });

  it("routes the sidebar Edit Project action to Settings and Delete to confirmation", async () => {
    renderProjectDetails();

    await screen.findByTestId("overview-tab");
    fireEvent.click(screen.getByRole("button", { name: "Edit Project" }));

    expect(await screen.findByTestId("project-setup-form")).toHaveTextContent("edit:proj-1");
    expect(screen.getByTestId("location")).toHaveTextContent("/project/proj-1?tab=settings");

    fireEvent.click(screen.getByRole("button", { name: "Delete Project" }));
    const dialog = await screen.findByRole("dialog");
    expect(
      within(dialog).getByRole("heading", { level: 2, name: "Delete Project" })
    ).toBeInTheDocument();
    expect(within(dialog).getByText("Payments Service")).toBeInTheDocument();
  });

  it("opens the delete dialog from the Settings Danger Zone without a legacy edit modal", async () => {
    renderProjectDetails("/project/proj-1?tab=settings");

    await screen.findByTestId("project-setup-form");
    const dangerZoneButton = screen.getByRole("button", { name: /Danger Zone/ });
    expect(dangerZoneButton).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(dangerZoneButton);

    const deleteCopy = await screen.findByText("Delete this project");
    const dangerZone = deleteCopy.closest("div.space-y-6 > div");
    fireEvent.click(within(dangerZone).getByRole("button", { name: "Delete Project" }));

    const dialog = await screen.findByRole("dialog");
    expect(
      within(dialog).getByRole("heading", { level: 2, name: "Delete Project" })
    ).toBeInTheDocument();
    expect(screen.queryByTestId("project-setup-form")).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run the tests and confirm the consumer failures**

Run: `cd frontend; npx vitest run src/components/projects/ProjectSetupForm.edit.test.jsx src/components/projects/ProjectManagement.test.jsx src/components/projects/ProjectDetails.test.jsx`

Expected: `ProjectSetupForm.edit.test.jsx` passes against the Task 18 edit mode; `ProjectManagement.test.jsx` and `ProjectDetails.test.jsx` fail because the old modal/navigation and local tab state are still wired.

- [ ] **Step 3: Replace SettingsTab with the shared edit form and Danger Zone**

Replace `frontend/src/components/projects/SettingsTab.jsx` with:

```jsx
import { motion, AnimatePresence } from "framer-motion";
import { useState } from "react";
import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { projectsAPI } from "../../services/api";
import ProjectSetupForm from "./ProjectSetupForm";

const Panel = ({ title, description, children, defaultExpanded = true }) => {
  const [expanded, setExpanded] = useState(defaultExpanded);
  return (
    <div className="overflow-hidden rounded-panel border border-gray-800/80 bg-[#0e1011]">
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex w-full items-center justify-between px-5 py-4 text-left transition-colors hover:bg-white/[0.015] focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
        aria-expanded={expanded}
      >
        <div>
          <h4 className="font-display text-lg text-white">{title}</h4>
          {description && <p className="mt-0.5 text-sm text-gray-500">{description}</p>}
        </div>
        <svg
          className={`h-4 w-4 text-gray-600 transition-transform ${expanded ? "rotate-180" : ""}`}
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
          aria-hidden="true"
        >
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
        </svg>
      </button>
      <AnimatePresence initial={false}>
        {expanded && (
          <motion.div
            key="content"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="overflow-hidden"
          >
            <div className="border-t border-gray-800/80 px-5 pb-5 pt-4">{children}</div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};

const SettingsTab = () => {
  const { projectId } = useParams();
  const {
    data: project,
    isLoading,
    error,
  } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsAPI.getProject(projectId),
    enabled: !!projectId,
  });

  if (isLoading) {
    return (
      <p role="status" className="text-sm text-gray-500">
        Loading project settings...
      </p>
    );
  }

  if (error || !project) {
    return (
      <p role="alert" className="text-sm text-red-300">
        Could not load project settings.
      </p>
    );
  }

  return (
    <div className="space-y-6">
      <ProjectSetupForm mode="edit" project={project} />

      <Panel
        title="Danger Zone"
        description="Irreversible destructive actions"
        defaultExpanded={false}
      >
        <div className="rounded-onyx border border-red-500/25 bg-red-500/[0.05] p-4">
          <p className="text-sm font-medium text-red-300">Delete this project</p>
          <p className="mt-1 text-sm text-red-200/60">
            Permanently remove this project and all associated scans, reports, and data.
          </p>
          <button
            onClick={() => document.dispatchEvent(new CustomEvent("open-delete-modal"))}
            className="mt-4 rounded-onyx border border-red-500/40 bg-red-500/10 px-4 py-2 text-sm text-red-300 transition-colors hover:bg-red-500/15"
          >
            Delete Project
          </button>
        </div>
      </Panel>
    </div>
  );
};

export default SettingsTab;
```

- [ ] **Step 4: Replace ProjectDetails with URL-backed tabs and the Danger Zone event bridge**

Replace `frontend/src/components/projects/ProjectDetails.jsx` with:

```jsx
import { motion } from "framer-motion";
import { useState, useEffect, useCallback, useRef } from "react";
import { useParams, useNavigate, useSearchParams } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ShieldCheckIcon,
  PlayIcon,
  StopIcon,
  ArrowPathIcon,
  ExclamationCircleIcon,
} from "@heroicons/react/24/outline";
import toast from "react-hot-toast";
import { projectsAPI, reportsAPI } from "../../services/api";
import { normalizeProjectScanners } from "../../utils/scanTypes";
import { PageContainer, PageHeader } from "../../layouts";
import ProjectSidebar from "./ProjectSidebar";
import ParticleBackground from "./ParticleBackground";
import ScanPipeline from "./ScanPipeline";
import LiveConsole from "./LiveConsole";
import MetricsDashboard from "./MetricsDashboard";
import OverviewTab from "./OverviewTab";
import ScanHistoryTab from "./ScanHistoryTab";
import SettingsTab from "./SettingsTab";
import DeleteProjectModal from "./DeleteProjectModal";

const TABS = [
  { key: "overview", label: "Overview", icon: ShieldCheckIcon },
  { key: "scans", label: "Scan History", icon: ArrowPathIcon },
  { key: "settings", label: "Settings", icon: ArrowPathIcon },
];

const ProjectDetails = () => {
  const { projectId } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const requestedTab = searchParams.get("tab");
  const activeTab = TABS.some((tab) => tab.key === requestedTab) ? requestedTab : "overview";
  const [showDeleteModal, setShowDeleteModal] = useState(false);
  const [deleteConfirmText, setDeleteConfirmText] = useState("");
  const [activeScan, setActiveScan] = useState(null);
  const [scanProgress, setScanProgress] = useState(0);
  const [isPolling, setIsPolling] = useState(false);
  const [scanCompleted, setScanCompleted] = useState(false);
  const [scanLog, setScanLog] = useState([]);
  const hasShownCompletionToast = useRef(false);

  const {
    data: project,
    isLoading: projectLoading,
    error: projectError,
    refetch: refetchProject,
  } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsAPI.getProject(projectId),
    enabled: !!projectId,
  });

  const {
    data: scanHistory,
    isLoading: scanHistoryLoading,
    refetch: refetchScanHistory,
  } = useQuery({
    queryKey: ["projectScans", projectId],
    queryFn: () => reportsAPI.getReports({ project_id: projectId, limit: 20 }),
    enabled: !!projectId,
    refetchInterval: isPolling ? 3000 : false,
  });

  const { refetch: refetchAnalytics } = useQuery({
    queryKey: ["projectAnalytics", projectId],
    queryFn: () => projectsAPI.getProjectAnalytics(projectId),
    enabled: !!projectId,
  });

  useEffect(() => {
    const handler = () => setShowDeleteModal(true);
    document.addEventListener("open-delete-modal", handler);
    return () => document.removeEventListener("open-delete-modal", handler);
  }, []);

  const pollScanStatus = useCallback(async () => {
    if (!activeScan?.scan_id || !isPolling) return;
    try {
      const status = await reportsAPI.getScanStatus(activeScan.scan_id);
      if (status) {
        setScanProgress(status.progress || 0);
        if (Array.isArray(status.log) && status.log.length > 0) setScanLog(status.log);
        setActiveScan((prev) => ({
          ...prev,
          status: status.status || prev?.status,
          progress: status.progress || prev?.progress,
          current_scanner: status.current_scanner || prev?.current_scanner,
          total_findings: status.total_findings,
          findings_by_severity: status.findings_by_severity,
        }));
        if (
          status.status === "completed" ||
          status.status === "failed" ||
          status.status === "cancelled"
        ) {
          setIsPolling(false);
          if (!hasShownCompletionToast.current) {
            hasShownCompletionToast.current = true;
            if (status.status === "completed") {
              const criticalHigh =
                (status.findings_by_severity?.critical || 0) +
                (status.findings_by_severity?.high || 0);
              if (criticalHigh > 0)
                toast.error(
                  `Scan completed with ${criticalHigh} critical/high severity issues! Total: ${status.total_findings || 0} findings.`,
                  { duration: 5000 }
                );
              else if (status.total_findings > 0)
                toast.success(
                  `Scan completed! Found ${status.total_findings} findings (no critical/high issues).`,
                  { duration: 4000 }
                );
              else toast.success("Scan completed! No security issues found.", { duration: 4000 });
            } else if (status.status === "cancelled") {
              toast("Scan was cancelled.", { icon: "info" });
            } else {
              toast.error(status.error_message || "Scan failed.");
            }
          }
          const completedTime = new Date().toISOString();
          const finalProgress = status.status === "completed" ? 100 : status.progress || 0;
          setActiveScan((prev) => ({
            ...prev,
            ...status,
            started_at: prev?.started_at,
            report_id: status.id || prev?.scan_id,
            status: status.status,
            progress: finalProgress,
            total_findings: status.total_findings || 0,
            findings_by_severity: status.findings_by_severity || {},
            error_message: status.error_message || null,
            completed_at: completedTime,
          }));
          setScanProgress(finalProgress);
          setScanCompleted(true);
          setTimeout(() => {
            queryClient.invalidateQueries({ queryKey: ["projectScans", projectId] });
            queryClient.invalidateQueries({ queryKey: ["project", projectId] });
            queryClient.invalidateQueries({ queryKey: ["projectAnalytics", projectId] });
            refetchProject();
            refetchScanHistory();
            refetchAnalytics();
          }, 1000);
        }
      }
    } catch (error) {
      console.error("Error polling scan status:", error);
    }
  }, [
    activeScan?.scan_id,
    isPolling,
    projectId,
    queryClient,
    refetchAnalytics,
    refetchProject,
    refetchScanHistory,
  ]);

  useEffect(() => {
    let interval;
    if (isPolling && activeScan?.scan_id) {
      pollScanStatus();
      interval = setInterval(pollScanStatus, 2000);
    }
    return () => {
      if (interval) clearInterval(interval);
    };
  }, [isPolling, activeScan?.scan_id, pollScanStatus]);

  const startScanMutation = useMutation({
    mutationFn: (scanData) => reportsAPI.startScan(scanData),
    onSuccess: (data) => {
      toast.success("Security scan started! Monitoring progress...");
      hasShownCompletionToast.current = false;
      setScanCompleted(false);
      setScanLog([]);
      setActiveScan({
        scan_id: data.scan_id,
        status: data.status || "pending",
        project_name: data.project_name,
        started_at: new Date().toISOString(),
        current_scanner: "Initializing...",
        progress: 0,
      });
      setScanProgress(0);
      setIsPolling(true);
      queryClient.invalidateQueries({ queryKey: ["projectScans", projectId] });
    },
    onError: (error) => toast.error(error.message || "Failed to start scan"),
  });

  const stopScanMutation = useMutation({
    mutationFn: (scanId) => reportsAPI.stopScan(scanId),
    onSuccess: () => {
      toast("Scan stopped.", { icon: "info" });
      setActiveScan(null);
      setScanProgress(0);
      setIsPolling(false);
      hasShownCompletionToast.current = false;
      queryClient.invalidateQueries({ queryKey: ["projectScans", projectId] });
    },
    onError: (error) => toast.error(error.message || "Failed to stop scan"),
  });

  const deleteProjectMutation = useMutation({
    mutationFn: () => projectsAPI.deleteProject(projectId),
    onSuccess: () => {
      toast.success("Project deleted successfully!");
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["userProjects"] });
      navigate("/projects");
    },
    onError: (error) => toast.error(error.message || "Failed to delete project"),
  });

  const handleStartScan = () => {
    if (!project || activeScan) return;
    startScanMutation.mutate({
      repository_url: project.repository?.url,
      branch: project.repository?.branch || "main",
      scan_types: normalizeProjectScanners(project.scan_config?.enabled_scanners),
      project_id: projectId,
    });
  };

  const handleStopScan = () => {
    if (activeScan?.scan_id) stopScanMutation.mutate(activeScan.scan_id);
  };

  const handleDeleteProject = () => {
    if (deleteConfirmText !== "DELETE") return;
    deleteProjectMutation.mutate();
    setShowDeleteModal(false);
    setDeleteConfirmText("");
  };

  const handleTabChange = (tabKey) => {
    const next = new URLSearchParams(searchParams);
    if (tabKey === "overview") next.delete("tab");
    else next.set("tab", tabKey);
    setSearchParams(next, { replace: true });
  };

  if (projectLoading) {
    return (
      <div className="min-h-screen bg-[#0b0c0d] p-4 sm:p-6 lg:p-8">
        <div className="flex min-h-[60vh] items-center justify-center">
          <div className="text-center">
            <div className="mx-auto mb-4 h-10 w-10 animate-spin rounded-full border border-gray-800 border-t-brass-400" />
            <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
              Loading project details
            </p>
          </div>
        </div>
      </div>
    );
  }

  if (projectError || !project) {
    return (
      <div className="min-h-screen bg-[#0b0c0d] p-4 sm:p-6 lg:p-8">
        <div className="flex min-h-[60vh] items-center justify-center">
          <div className="max-w-md text-center">
            <div className="mx-auto mb-4 inline-flex rounded-onyx border border-red-500/25 bg-red-500/[0.06] p-4">
              <ExclamationCircleIcon className="h-10 w-10 text-red-300" />
            </div>
            <h2 className="mb-2 font-display text-2xl text-white">Project Not Found</h2>
            <p className="mb-6 text-sm text-gray-500">
              The project you're looking for doesn't exist or you don't have access to it.
            </p>
            <button
              onClick={() => navigate("/projects")}
              className="rounded-onyx bg-brass-400 px-6 py-3 text-sm font-medium text-gray-950 transition-colors hover:bg-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-300 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
            >
              Back to Projects
            </button>
          </div>
        </div>
      </div>
    );
  }

  const stats = project.stats || {};
  const liveFindings =
    scanCompleted && activeScan?.findings_by_severity ? activeScan.findings_by_severity : null;
  const vulnCounts = {
    critical: liveFindings?.critical ?? stats.critical_vulnerabilities ?? 0,
    high: liveFindings?.high ?? stats.high_vulnerabilities ?? 0,
    medium: liveFindings?.medium ?? stats.medium_vulnerabilities ?? 0,
    low: liveFindings?.low ?? stats.low_vulnerabilities ?? 0,
  };
  const totalVulns = vulnCounts.critical + vulnCounts.high + vulnCounts.medium + vulnCounts.low;
  const liveSecurityScore = liveFindings
    ? Math.max(
        0,
        100 -
          (vulnCounts.critical * 25 +
            vulnCounts.high * 15 +
            vulnCounts.medium * 5 +
            vulnCounts.low * 1)
      )
    : null;
  const securityScore = liveSecurityScore ?? stats.security_score ?? 85;

  const runningScans =
    scanHistory?.reports?.filter(
      (r) => (r.status === "running" || r.status === "pending") && r.scan_id !== activeScan?.scan_id
    ) || [];
  const isScanActive =
    !scanCompleted &&
    ((activeScan &&
      activeScan.status !== "completed" &&
      activeScan.status !== "failed" &&
      activeScan.status !== "cancelled") ||
      runningScans.length > 0);

  const liveScanData = {
    activeScan,
    scanProgress,
    scanCompleted,
    isScanActive,
    isStopping: stopScanMutation.isPending,
    isStarting: startScanMutation.isPending,
    onStopScan: handleStopScan,
    onStartScan: handleStartScan,
    scanLog,
    onDismiss: () => {
      setActiveScan(null);
      setScanCompleted(false);
      setScanProgress(0);
      setScanLog([]);
    },
    onRunNewScan: () => {
      setActiveScan(null);
      setScanCompleted(false);
      setScanProgress(0);
      setScanLog([]);
      hasShownCompletionToast.current = false;
      handleStartScan();
    },
  };

  return (
    <div className="relative min-h-screen bg-[#0b0c0d]">
      <ParticleBackground />
      <PageContainer>
        <div className="relative z-10 mx-auto max-w-7xl">
          <PageHeader
            title={project.name}
            description={project.description || "No description provided"}
            icon={ShieldCheckIcon}
            breadcrumb={["Projects", project.name]}
            actions={
              <div className="flex items-center gap-3">
                {isScanActive ? (
                  <div className="flex items-center gap-2">
                    <button
                      onClick={handleStopScan}
                      disabled={stopScanMutation.isPending}
                      className="flex items-center gap-2 rounded-onyx border border-red-500/30 bg-red-500/10 px-5 py-2.5 text-sm font-medium text-red-300 transition-colors hover:bg-red-500/15 disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
                    >
                      <StopIcon className="h-4 w-4" />
                      <span>{stopScanMutation.isPending ? "Stopping..." : "Stop Scan"}</span>
                    </button>
                    <div className="flex items-center gap-2 rounded-onyx border border-brass-500/25 bg-brass-500/[0.07] px-3.5 py-2.5">
                      <ArrowPathIcon className="h-4 w-4 animate-spin text-brass-300" />
                      <span className="font-mono text-[10px] uppercase tracking-eyebrow text-brass-300">
                        {activeScan?.status === "running" ? "Scanning" : "Pending"}
                      </span>
                    </div>
                  </div>
                ) : (
                  <button
                    onClick={handleStartScan}
                    disabled={startScanMutation.isPending}
                    className="flex items-center gap-2 rounded-onyx bg-brass-400 px-5 py-2.5 text-sm font-medium text-gray-950 transition-colors hover:bg-brass-300 disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-300 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
                  >
                    <PlayIcon className="h-4 w-4" />
                    <span>{startScanMutation.isPending ? "Starting..." : "Start Scan"}</span>
                  </button>
                )}
              </div>
            }
          />

          <motion.div
            initial="hidden"
            animate="visible"
            variants={{
              visible: { transition: { staggerChildren: 0.08 } },
            }}
          >
            <motion.div
              variants={{
                hidden: { opacity: 0, y: 10 },
                visible: { opacity: 1, y: 0 },
              }}
            >
              <ScanPipeline liveScanData={liveScanData} />
            </motion.div>

            <motion.div
              variants={{
                hidden: { opacity: 0, y: 10 },
                visible: { opacity: 1, y: 0 },
              }}
            >
              <MetricsDashboard
                stats={stats}
                vulnCounts={vulnCounts}
                totalVulns={totalVulns}
                liveSecurityScore={liveSecurityScore}
                securityScore={securityScore}
                scanCompleted={scanCompleted}
              />
            </motion.div>

            <motion.div
              variants={{
                hidden: { opacity: 0, y: 10 },
                visible: { opacity: 1, y: 0 },
              }}
            >
              <LiveConsole liveScanData={liveScanData} />
            </motion.div>

            <motion.div
              variants={{
                hidden: { opacity: 0, y: 10 },
                visible: { opacity: 1, y: 0 },
              }}
            >
              <div className="flex flex-col gap-6 xl:flex-row">
                <ProjectSidebar
                  project={project}
                  vulnCounts={vulnCounts}
                  securityScore={securityScore}
                  isScanActive={isScanActive}
                  onEdit={() => handleTabChange("settings")}
                  onDelete={() => setShowDeleteModal(true)}
                />

                <div className="min-w-0 flex-1">
                  <div className="mb-6 overflow-hidden rounded-panel border border-gray-800/80 bg-[#0e1011]">
                    <div className="flex overflow-x-auto border-b border-gray-800/80">
                      {TABS.map((tab) => (
                        <button
                          key={tab.key}
                          onClick={() => handleTabChange(tab.key)}
                          className={`flex items-center gap-2 whitespace-nowrap px-5 py-3.5 text-sm transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-brass-400/40 ${
                            activeTab === tab.key
                              ? "border-b-2 border-brass-400 text-brass-300"
                              : "border-b-2 border-transparent text-gray-500 hover:text-gray-200"
                          }`}
                        >
                          <tab.icon className="h-4 w-4" />
                          <span>{tab.label}</span>
                        </button>
                      ))}
                    </div>
                    <div className="p-5 sm:p-6">
                      {activeTab === "overview" && (
                        <OverviewTab
                          project={project}
                          vulnCounts={vulnCounts}
                          totalVulns={totalVulns}
                          securityScore={securityScore}
                        />
                      )}
                      {activeTab === "scans" && (
                        <ScanHistoryTab
                          scanHistory={scanHistory}
                          scanHistoryLoading={scanHistoryLoading}
                          onStartScan={handleStartScan}
                          isStarting={startScanMutation.isPending}
                        />
                      )}
                      {activeTab === "settings" && <SettingsTab />}
                    </div>
                  </div>
                </div>
              </div>
            </motion.div>
          </motion.div>

          <DeleteProjectModal
            isOpen={showDeleteModal}
            onClose={() => {
              setShowDeleteModal(false);
              setDeleteConfirmText("");
            }}
            projectName={project.name}
            totalScans={stats.total_scans || 0}
            deleteConfirmText={deleteConfirmText}
            setDeleteConfirmText={setDeleteConfirmText}
            onConfirm={handleDeleteProject}
            isPending={deleteProjectMutation.isPending}
          />
        </div>
      </PageContainer>
    </div>
  );
};

export default ProjectDetails;
```

- [ ] **Step 5: Replace ProjectManagement navigation and remove legacy modal state**

Replace `frontend/src/components/projects/ProjectManagement.jsx` with:

```jsx
import { motion } from "framer-motion";
import { useState, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { PlusIcon } from "@heroicons/react/24/outline";
import { toast } from "react-hot-toast";
import { Button } from "../ui/StyleComponents";
import { PageContainer, PageHeader } from "../../layouts/UIComponents";
import { projectsAPI } from "../../services/api";
import { UsersIcon } from "@heroicons/react/24/outline";
import ProjectStatsBar from "./ProjectStatsBar";
import ProjectFilters from "./ProjectFilters";
import ProjectGrid from "./ProjectGrid";
import ProjectDeleteDialog from "./ProjectDeleteDialog";

const ProjectManagement = () => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  // View state
  const [viewMode, setViewMode] = useState("grid");

  // Filter + sort state
  const [filters, setFilters] = useState({ search: "", status: "", category: "", priority: "" });
  const [sort, setSort] = useState({ field: "name" });

  // Pagination state
  const [pagination, setPagination] = useState({ page: 1, perPage: 24 });

  // Selection
  const [selectedIds, setSelectedIds] = useState(new Set());

  // Modal state
  const [deletingProject, setDeletingProject] = useState(null);

  // Data
  const {
    data: projectsData,
    isLoading,
    isFetching,
    error,
    refetch,
  } = useQuery({
    queryKey: ["projects", filters, sort, pagination],
    queryFn: () =>
      projectsAPI
        .getProjects({
          ...filters,
          sort_by: sort.field,
          page: pagination.page,
          per_page: pagination.perPage,
        })
        .then((res) => res.data || res),
  });

  const { data: analytics, isLoading: analyticsLoading } = useQuery({
    queryKey: ["projectAnalytics"],
    queryFn: () => projectsAPI.getAnalyticsOverview().then((res) => res.data || res),
  });

  const { data: templates } = useQuery({
    queryKey: ["projectTemplates"],
    queryFn: projectsAPI.getTemplateCategories,
  });

  // Mutations
  const deleteMutation = useMutation({
    mutationFn: (id) => projectsAPI.deleteProject(id),
    onSuccess: () => {
      toast.success("Project deleted");
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["projectAnalytics"] });
      setDeletingProject(null);
    },
    onError: (err) => toast.error(err.message || "Failed to delete project"),
  });

  const bulkArchiveMutation = useMutation({
    mutationFn: (ids) =>
      Promise.all(ids.map((id) => projectsAPI.updateProject(id, { status: "archived" }))),
    onSuccess: () => {
      toast.success("Projects archived");
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      setSelectedIds(new Set());
    },
    onError: (err) => toast.error(err.message || "Failed to archive projects"),
  });

  const projects = projectsData?.projects ?? projectsData ?? [];
  const paginationInfo = projectsData?.pagination || {
    page: 1,
    perPage: 24,
    total: projects.length,
    totalPages: 1,
    has_more: false,
  };

  const handleView = useCallback(
    (project) => {
      if (project?.action === "create") {
        navigate("/projects/new");
        return;
      }
      if (project?.id) navigate(`/project/${project.id}`);
    },
    [navigate]
  );

  const handleEdit = useCallback(
    (project) => {
      if (project?.id) navigate(`/project/${project.id}?tab=settings`);
    },
    [navigate]
  );
  const handleDelete = (project) => setDeletingProject(project);

  const handleFilterChange = (next) => {
    setFilters(next);
    setPagination((prev) => ({ ...prev, page: 1 }));
    setSelectedIds(new Set());
  };

  const handleSortChange = (next) => {
    setSort(next);
    setPagination((prev) => ({ ...prev, page: 1 }));
  };

  const handleBulkDelete = (ids) => {
    if (window.confirm(`Delete ${ids.size} selected projects?`)) {
      Promise.all([...ids].map((id) => projectsAPI.deleteProject(id)))
        .then(() => {
          toast.success(`Deleted ${ids.size} projects`);
          queryClient.invalidateQueries({ queryKey: ["projects"] });
          queryClient.invalidateQueries({ queryKey: ["projectAnalytics"] });
          setSelectedIds(new Set());
        })
        .catch((err) => toast.error(err.message || "Failed to delete projects"));
    }
  };

  return (
    <PageContainer>
      <PageHeader
        title="Projects"
        description="Manage your security scanning projects"
        icon={UsersIcon}
        breadcrumb={["Projects"]}
        actions={
          <Button
            variant="primary"
            leftIcon={<PlusIcon className="w-5 h-5" />}
            onClick={() => navigate("/projects/new")}
          >
            New Project
          </Button>
        }
      />

      <motion.div
        initial="hidden"
        animate="visible"
        variants={{
          visible: { transition: { staggerChildren: 0.08 } },
        }}
      >
        <motion.div
          variants={{
            hidden: { opacity: 0, y: 10 },
            visible: { opacity: 1, y: 0 },
          }}
        >
          <ProjectStatsBar analytics={analytics} isLoading={analyticsLoading} />
        </motion.div>

        <motion.div
          variants={{
            hidden: { opacity: 0, y: 10 },
            visible: { opacity: 1, y: 0 },
          }}
        >
          <ProjectFilters
            filters={filters}
            onFilterChange={handleFilterChange}
            sort={sort}
            onSortChange={handleSortChange}
            viewMode={viewMode}
            onViewModeChange={setViewMode}
            categories={templates?.categories}
            priorities={templates?.priorities}
            total={paginationInfo.total}
          />
        </motion.div>

        <motion.div
          variants={{
            hidden: { opacity: 0, y: 10 },
            visible: { opacity: 1, y: 0 },
          }}
        >
          <ProjectGrid
            projects={projects}
            viewMode={viewMode}
            pagination={paginationInfo}
            onPageChange={(page) => setPagination((prev) => ({ ...prev, page }))}
            onPerPageChange={(perPage) => setPagination((prev) => ({ ...prev, perPage, page: 1 }))}
            selectedIds={selectedIds}
            onSelectionChange={setSelectedIds}
            onView={handleView}
            onEdit={handleEdit}
            onDelete={handleDelete}
            onBulkArchive={(ids) => bulkArchiveMutation.mutate([...ids])}
            onBulkDelete={handleBulkDelete}
            isLoading={isLoading}
            isFetching={isFetching}
            error={error}
            onRetry={refetch}
          />
        </motion.div>
      </motion.div>

      <ProjectDeleteDialog
        project={deletingProject}
        isOpen={!!deletingProject}
        onClose={() => setDeletingProject(null)}
        onConfirm={() => deleteMutation.mutate(deletingProject.id)}
        isLoading={deleteMutation.isPending}
      />
    </PageContainer>
  );
};

export default ProjectManagement;
```

- [ ] **Step 6: Update category labels and project exports**

Replace `frontend/src/components/projects/ProjectSidebar.jsx` with:

```jsx
import { motion } from "framer-motion";
import { PencilIcon, TrashIcon, GlobeAltIcon } from "@heroicons/react/24/outline";
import { getPriorityColor, getStatusColor } from "./projectHelpers";
import SecurityScoreGlobe from "./SecurityScoreGlobe";
import { normalizeProjectScanners } from "../../utils/scanTypes";
import { getCategoryLabel } from "../../utils/projectCategory";

const ProjectSidebar = ({ project, vulnCounts, securityScore, isScanActive, onEdit, onDelete }) => {
  const scanners = normalizeProjectScanners(project.scan_config?.enabled_scanners);
  const severityCells = [
    {
      key: "critical",
      label: "Critical",
      value: vulnCounts.critical,
      tone: "border-red-500/25 bg-red-500/[0.06] text-red-300",
    },
    {
      key: "high",
      label: "High",
      value: vulnCounts.high,
      tone: "border-orange-500/25 bg-orange-500/[0.06] text-orange-300",
    },
    {
      key: "medium",
      label: "Medium",
      value: vulnCounts.medium,
      tone: "border-brass-500/25 bg-brass-500/[0.06] text-brass-300",
    },
    {
      key: "low",
      label: "Low",
      value: vulnCounts.low,
      tone: "border-blue-500/20 bg-blue-500/[0.05] text-blue-300",
    },
  ];

  return (
    <motion.aside
      className="w-full flex-shrink-0 space-y-6 border-b border-gray-800/80 bg-[#0e1011] p-6 xl:w-[300px] xl:rounded-panel xl:border xl:border-gray-800/80"
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25, ease: "easeOut" }}
    >
      <div>
        <h2 className="font-display text-2xl leading-tight text-white">{project.name}</h2>
        <div className="mt-3 flex flex-wrap gap-2">
          <span
            className={`rounded-full px-2.5 py-1 font-mono text-[10px] uppercase tracking-eyebrow ${getStatusColor(project.status)}`}
          >
            {project.status}
          </span>
          <span
            className={`rounded-full px-2.5 py-1 font-mono text-[10px] uppercase tracking-eyebrow ${getPriorityColor(project.priority)}`}
          >
            {project.priority}
          </span>
          {project.category && (
            <span className="rounded-full border border-gray-800 bg-[#0b0c0d] px-2.5 py-1 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
              {getCategoryLabel(project)}
            </span>
          )}
        </div>
        {project.tags?.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {project.tags.slice(0, 5).map((tag) => (
              <span
                key={tag}
                className="rounded border border-gray-800 px-1.5 py-0.5 font-mono text-[10px] text-gray-500"
              >
                {tag}
              </span>
            ))}
          </div>
        )}
      </div>

      <div className="border-t border-gray-800/80 pt-6">
        <div className="flex justify-center">
          <SecurityScoreGlobe score={securityScore} isScanActive={isScanActive} />
        </div>
        <div className="mt-4 text-center">
          <p className="eyebrow">Security Score</p>
          <p className="mt-1.5 font-mono text-[11px] text-gray-500">
            Last scan:{" "}
            {project.stats?.last_scan_date
              ? new Date(project.stats.last_scan_date).toLocaleDateString()
              : "Never"}
          </p>
        </div>
      </div>

      {project.repository?.url && (
        <div className="border-t border-gray-800/80 pt-5">
          <h4 className="eyebrow mb-2.5">Repository</h4>
          <div className="flex items-start gap-2">
            <GlobeAltIcon className="mt-0.5 h-4 w-4 flex-shrink-0 text-gray-600" />
            <div className="min-w-0">
              <a
                href={project.repository.url}
                target="_blank"
                rel="noopener noreferrer"
                className="block break-all text-xs text-brass-300 transition-colors hover:text-brass-200"
              >
                {project.repository.url}
              </a>
              <p className="mt-1 font-mono text-[10px] text-gray-600">
                {project.repository.branch || "main"}
              </p>
            </div>
          </div>
        </div>
      )}

      {scanners.length > 0 && (
        <div className="border-t border-gray-800/80 pt-5">
          <h4 className="eyebrow mb-2.5">Scanners</h4>
          <div className="flex flex-wrap gap-1.5">
            {scanners.map((scanner) => (
              <span
                key={scanner}
                className="rounded border border-brass-500/20 bg-brass-500/[0.07] px-2 py-1 font-mono text-[10px] uppercase tracking-wider text-brass-300"
              >
                {scanner.toUpperCase()}
              </span>
            ))}
          </div>
        </div>
      )}

      <div className="border-t border-gray-800/80 pt-5">
        <h4 className="eyebrow mb-2.5">Vulnerabilities</h4>
        <div className="grid grid-cols-2 gap-2">
          {severityCells.map((cell) => (
            <div key={cell.key} className={`rounded-onyx border p-2.5 text-center ${cell.tone}`}>
              <p className="font-display text-2xl leading-none">{cell.value}</p>
              <p className="mt-1 font-mono text-[9px] uppercase tracking-eyebrow text-gray-500">
                {cell.label}
              </p>
            </div>
          ))}
        </div>
      </div>

      <div className="space-y-2 border-t border-gray-800/80 pt-5">
        <button
          onClick={onEdit}
          className="flex w-full items-center justify-center gap-2 rounded-onyx border border-gray-800 bg-[#0b0c0d] px-4 py-2.5 text-sm text-gray-300 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
        >
          <PencilIcon className="h-4 w-4" />
          <span>Edit Project</span>
        </button>
        <button
          onClick={onDelete}
          className="flex w-full items-center justify-center gap-2 rounded-onyx border border-red-500/25 bg-red-500/[0.06] px-4 py-2.5 text-sm text-red-300 transition-colors hover:border-red-500/40 hover:bg-red-500/10 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500/40"
        >
          <TrashIcon className="h-4 w-4" />
          <span>Delete Project</span>
        </button>
      </div>
    </motion.aside>
  );
};

export default ProjectSidebar;
```

Replace `frontend/src/components/projects/OverviewTab.jsx` with:

```jsx
import { motion } from "framer-motion";
import { GlobeAltIcon } from "@heroicons/react/24/outline";
import { getPriorityColor, getStatusColor } from "./projectHelpers";
import { getCategoryLabel } from "../../utils/projectCategory";
import SecurityRadar from "./SecurityRadar";
import VulnerabilityMatrix from "./VulnerabilityMatrix";
import ActivityTimeline from "./ActivityTimeline";

const OverviewTab = ({ project, vulnCounts, events = [] }) => {
  const radarData = [
    { label: "SAST", value: project.stats?.sast_coverage || 0 },
    { label: "Secrets", value: project.stats?.secrets_coverage || 0 },
    { label: "Dependencies", value: project.stats?.deps_coverage || 0 },
    { label: "Container", value: project.stats?.container_coverage || 0 },
    { label: "IaC", value: project.stats?.iac_coverage || 0 },
    { label: "DAST", value: project.stats?.dast_coverage || 0 },
  ];

  return (
    <motion.div
      initial="hidden"
      animate="visible"
      variants={{
        visible: { transition: { staggerChildren: 0.06 } },
      }}
      className="grid grid-cols-1 gap-6 lg:grid-cols-3"
    >
      <motion.div
        variants={{
          hidden: { opacity: 0, y: 10 },
          visible: { opacity: 1, y: 0 },
        }}
        className="space-y-6 lg:col-span-2"
      >
        <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-5">
          <div className="mb-2 flex items-center justify-between">
            <div>
              <p className="eyebrow">Scanner coverage</p>
              <h3 className="mt-1 font-display text-xl text-white">Attack surface</h3>
            </div>
            <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
              6 engines
            </span>
          </div>
          <div className="flex items-center justify-center rounded-onyx border border-gray-800/60 bg-[#0b0c0d] py-2">
            <SecurityRadar data={radarData} />
          </div>
        </div>
        <VulnerabilityMatrix vulnCounts={vulnCounts} />
      </motion.div>

      <motion.div
        variants={{
          hidden: { opacity: 0, y: 10 },
          visible: { opacity: 1, y: 0 },
        }}
        className="space-y-6"
      >
        <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-5">
          <p className="eyebrow">Record</p>
          <h3 className="mt-1 font-display text-xl text-white">Project Info</h3>
          <dl className="mt-5 space-y-3.5">
            <div className="flex items-center justify-between gap-4">
              <dt className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
                Status
              </dt>
              <dd>
                <span
                  className={`rounded-full px-2.5 py-1 font-mono text-[10px] uppercase tracking-eyebrow ${getStatusColor(project.status)}`}
                >
                  {project.status}
                </span>
              </dd>
            </div>
            <div className="flex items-center justify-between gap-4">
              <dt className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
                Priority
              </dt>
              <dd>
                <span
                  className={`rounded-full px-2.5 py-1 font-mono text-[10px] uppercase tracking-eyebrow ${getPriorityColor(project.priority)}`}
                >
                  {project.priority}
                </span>
              </dd>
            </div>
            <div className="flex items-center justify-between gap-4">
              <dt className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
                Category
              </dt>
              <dd className="text-sm capitalize text-gray-300">{getCategoryLabel(project)}</dd>
            </div>
            <div className="flex items-center justify-between gap-4">
              <dt className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
                Created
              </dt>
              <dd className="font-mono text-xs text-gray-400">
                {new Date(project.created_at).toLocaleDateString()}
              </dd>
            </div>
          </dl>

          {project.repository?.url && (
            <div className="mt-5 border-t border-gray-800/80 pt-4">
              <div className="flex items-start gap-2">
                <GlobeAltIcon className="mt-0.5 h-4 w-4 flex-shrink-0 text-gray-600" />
                <div className="min-w-0">
                  <a
                    href={project.repository.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="block break-all text-xs text-brass-300 transition-colors hover:text-brass-200"
                  >
                    {project.repository.url}
                  </a>
                  <p className="mt-1 font-mono text-[10px] text-gray-600">
                    Branch: {project.repository.branch || "main"}
                  </p>
                </div>
              </div>
            </div>
          )}
        </div>

        <ActivityTimeline events={events} />

        {project.stats?.vulnerable_deps > 0 && (
          <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-5">
            <p className="eyebrow">Supply chain</p>
            <h3 className="mt-1 font-display text-xl text-white">Dependencies</h3>
            <div className="mt-4 space-y-3">
              <div className="flex items-center justify-between">
                <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
                  Vulnerable
                </span>
                <span className="font-display text-xl leading-none text-red-300">
                  {project.stats.vulnerable_deps}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
                  Total packages
                </span>
                <span className="font-mono text-sm text-gray-300">
                  {project.stats.total_deps || "—"}
                </span>
              </div>
            </div>
          </div>
        )}
      </motion.div>
    </motion.div>
  );
};

export default OverviewTab;
```

Replace `frontend/src/components/projects/ProjectFilters.jsx` with:

```jsx
import { motion } from "framer-motion";
import { useState, useEffect } from "react";
import { MagnifyingGlassIcon, XMarkIcon } from "@heroicons/react/24/outline";
import { getCategoryLabel } from "../../utils/projectCategory";

const statusOptions = [
  { value: "", label: "All Statuses" },
  { value: "active", label: "Active" },
  { value: "inactive", label: "Inactive" },
  { value: "archived", label: "Archived" },
];

const sortOptions = [
  { value: "name", label: "Name" },
  { value: "created_at", label: "Created" },
  { value: "last_scan", label: "Last Scan" },
  { value: "security_score", label: "Security Score" },
];

const selectClasses =
  "h-10 cursor-pointer rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 text-sm text-gray-300 focus:border-brass-400/50 focus:outline-none focus:ring-1 focus:ring-brass-400/30 [&>option]:bg-[#0e1011] [&>option]:text-gray-200";

const ProjectFilters = ({
  filters,
  onFilterChange,
  sort,
  onSortChange,
  viewMode,
  onViewModeChange,
  categories,
  priorities,
  total,
}) => {
  const [searchInput, setSearchInput] = useState(filters.search || "");

  useEffect(() => {
    const timer = setTimeout(() => {
      if (searchInput !== (filters.search || "")) {
        onFilterChange({ ...filters, search: searchInput });
      }
    }, 300);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchInput]);

  useEffect(() => {
    setSearchInput(filters.search || "");
  }, [filters.search]);

  const activeFilters = [];
  if (filters.status) activeFilters.push({ key: "status", label: `Status: ${filters.status}` });
  if (filters.category)
    activeFilters.push({
      key: "category",
      label: `Category: ${getCategoryLabel({ category: filters.category })}`,
    });
  if (filters.priority)
    activeFilters.push({ key: "priority", label: `Priority: ${filters.priority}` });

  const removeFilter = (key) => {
    onFilterChange({ ...filters, [key]: "" });
  };

  const clearAll = () => {
    onFilterChange({ search: "", status: "", category: "", priority: "" });
    setSearchInput("");
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25 }}
      className="mb-6 rounded-panel border border-gray-800/80 bg-[#0e1011] p-4"
    >
      <div className="flex flex-wrap items-center gap-2.5">
        <div className="relative w-full min-w-[200px] sm:flex-1">
          <MagnifyingGlassIcon className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-600" />
          <input
            type="text"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            placeholder="Search projects..."
            className="h-10 w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] pl-10 pr-4 text-sm text-white placeholder:text-gray-600 focus:border-brass-400/50 focus:outline-none focus:ring-1 focus:ring-brass-400/30"
          />
        </div>

        <select
          value={filters.status}
          onChange={(e) => onFilterChange({ ...filters, status: e.target.value })}
          aria-label="Filter by status"
          className={`${selectClasses} min-w-[130px] flex-1 sm:flex-none`}
        >
          {statusOptions.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>

        {categories?.length > 0 && (
          <select
            value={filters.category}
            onChange={(e) => onFilterChange({ ...filters, category: e.target.value })}
            aria-label="Filter by category"
            className={`${selectClasses} min-w-[130px] flex-1 sm:flex-none`}
          >
            <option value="">All Categories</option>
            {categories.map((c) => (
              <option key={c.value} value={c.value}>
                {c.label}
              </option>
            ))}
          </select>
        )}

        {priorities?.length > 0 && (
          <select
            value={filters.priority}
            onChange={(e) => onFilterChange({ ...filters, priority: e.target.value })}
            aria-label="Filter by priority"
            className={`${selectClasses} min-w-[130px] flex-1 sm:flex-none`}
          >
            <option value="">All Priorities</option>
            {priorities.map((p) => (
              <option key={p.value} value={p.value}>
                {p.label}
              </option>
            ))}
          </select>
        )}

        <select
          value={sort?.field || "name"}
          onChange={(e) => onSortChange?.({ ...sort, field: e.target.value })}
          aria-label="Sort projects"
          className={`${selectClasses} min-w-[130px] flex-1 sm:flex-none`}
        >
          {sortOptions.map((o) => (
            <option key={o.value} value={o.value}>
              Sort: {o.label}
            </option>
          ))}
        </select>

        <div className="flex items-center overflow-hidden rounded-onyx border border-gray-800 bg-[#0b0c0d]">
          <button
            onClick={() => onViewModeChange("grid")}
            className={`p-2 transition-colors ${
              viewMode === "grid"
                ? "bg-brass-400/10 text-brass-300"
                : "text-gray-600 hover:text-gray-300"
            }`}
            title="Grid view"
            aria-label="Grid view"
            aria-pressed={viewMode === "grid"}
          >
            <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M4 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2V6zM14 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2V6zM4 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2v-2zM14 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2v-2z"
              />
            </svg>
          </button>
          <button
            onClick={() => onViewModeChange("list")}
            className={`p-2 transition-colors ${
              viewMode === "list"
                ? "bg-brass-400/10 text-brass-300"
                : "text-gray-600 hover:text-gray-300"
            }`}
            title="List view"
            aria-label="List view"
            aria-pressed={viewMode === "list"}
          >
            <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M4 6h16M4 12h16M4 18h16"
              />
            </svg>
          </button>
        </div>
      </div>

      {activeFilters.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {activeFilters.map((f) => (
            <span
              key={f.key}
              className="inline-flex items-center gap-1.5 rounded-full border border-brass-500/25 bg-brass-500/[0.07] px-2.5 py-1 font-mono text-[10px] uppercase tracking-wider text-brass-300"
            >
              {f.label}
              <button
                onClick={() => removeFilter(f.key)}
                aria-label={`Remove ${f.key} filter`}
                className="transition-colors hover:text-white"
              >
                <XMarkIcon className="h-3 w-3" />
              </button>
            </span>
          ))}
          <button
            onClick={clearAll}
            className="font-mono text-[10px] uppercase tracking-wider text-gray-600 transition-colors hover:text-gray-300"
          >
            Clear all
          </button>
        </div>
      )}

      {total !== undefined && (
        <p className="mt-3 font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
          {total} project{total !== 1 ? "s" : ""}
        </p>
      )}
    </motion.div>
  );
};

export default ProjectFilters;
```

Replace `frontend/src/components/projects/index.js` with:

```js
export { default as ProjectManagement } from "./ProjectManagement";
export { default as ProjectDetails } from "./ProjectDetails";
export { default as ProjectCard } from "./ProjectCard";
export { default as ProjectRow } from "./ProjectRow";
export { default as ProjectSetupForm } from "./ProjectSetupForm";
export { default as ProjectFilters } from "./ProjectFilters";
export { default as ProjectGrid } from "./ProjectGrid";
export { default as ProjectStatsBar } from "./ProjectStatsBar";
export { default as ProjectDeleteDialog } from "./ProjectDeleteDialog";
export { default as ParticleBackground } from "./ParticleBackground";
export { default as SecurityScoreGlobe } from "./SecurityScoreGlobe";
export { default as ScanPipeline } from "./ScanPipeline";
export { default as LiveConsole } from "./LiveConsole";
export { default as MetricCard } from "./MetricCard";
export { default as MetricsDashboard } from "./MetricsDashboard";
export { default as SecurityRadar } from "./SecurityRadar";
export { default as VulnerabilityMatrix } from "./VulnerabilityMatrix";
export { default as ActivityTimeline } from "./ActivityTimeline";
export { default as OverviewTab } from "./OverviewTab";
export { default as ScanHistoryTab } from "./ScanHistoryTab";
export { default as SettingsTab } from "./SettingsTab";
export { default as ProjectSidebar } from "./ProjectSidebar";
export { default as RepositoryBranchCombobox } from "./RepositoryBranchCombobox";
export { default as GitHubRepositoryPicker } from "./GitHubRepositoryPicker";
export { default as DeleteProjectModal } from "./DeleteProjectModal";
```

- [ ] **Step 7: Delete the legacy forms and verify there are no references**

Run:

```powershell
cd frontend
Remove-Item src/components/projects/ProjectForm.jsx, src/components/projects/EditProjectModal.jsx, src/components/projects/RepositoryBranchField.jsx, src/components/projects/RepositoryBranchField.test.jsx
cd ..
rg -n "ProjectForm|EditProjectModal|RepositoryBranchField" frontend/src
```

Expected: `Remove-Item` deletes all four files; `rg` exits 1 with no output because no import, export, or test references remain.

- [ ] **Step 8: Run targeted tests, format, lint, and commit**

Run:

```powershell
cd frontend
npx vitest run src/components/projects/ProjectSetupForm.edit.test.jsx src/components/projects/ProjectManagement.test.jsx src/components/projects/ProjectDetails.test.jsx
npx prettier --write src/components/projects/ProjectSetupForm.edit.test.jsx src/components/projects/ProjectManagement.test.jsx src/components/projects/ProjectDetails.test.jsx src/components/projects/SettingsTab.jsx src/components/projects/ProjectDetails.jsx src/components/projects/ProjectManagement.jsx src/components/projects/ProjectSidebar.jsx src/components/projects/OverviewTab.jsx src/components/projects/ProjectFilters.jsx src/components/projects/index.js
npx eslint src/components/projects/ProjectSetupForm.edit.test.jsx src/components/projects/ProjectManagement.test.jsx src/components/projects/ProjectDetails.test.jsx src/components/projects/SettingsTab.jsx src/components/projects/ProjectDetails.jsx src/components/projects/ProjectManagement.jsx src/components/projects/ProjectSidebar.jsx src/components/projects/OverviewTab.jsx src/components/projects/ProjectFilters.jsx src/components/projects/index.js
```

Expected: 3 files passed; 18 tests passed (7 edit, 6 project management, 5 project details); Prettier formats cleanly; ESLint reports 0 errors and 0 warnings.

Commit (staging the four deletions with their paths):

```powershell
git add frontend/src/components/projects/ProjectSetupForm.edit.test.jsx frontend/src/components/projects/ProjectManagement.test.jsx frontend/src/components/projects/ProjectDetails.test.jsx frontend/src/components/projects/SettingsTab.jsx frontend/src/components/projects/ProjectDetails.jsx frontend/src/components/projects/ProjectManagement.jsx frontend/src/components/projects/ProjectSidebar.jsx frontend/src/components/projects/OverviewTab.jsx frontend/src/components/projects/ProjectFilters.jsx frontend/src/components/projects/index.js frontend/src/components/projects/ProjectForm.jsx frontend/src/components/projects/EditProjectModal.jsx frontend/src/components/projects/RepositoryBranchField.jsx frontend/src/components/projects/RepositoryBranchField.test.jsx
git commit -m "feat: consolidate project editing in shared settings form"
```

---

### Task 20: Add the Settings GitHub integration card and ConfirmDialog content slot

**Files:**
- Create: `frontend/src/components/settings/GitHubCard.jsx`
- Create: `frontend/src/components/settings/GitHubCard.test.jsx`
- Create: `frontend/src/components/settings/ApiTab.test.jsx`
- Modify: `frontend/src/components/settings/ApiTab.jsx`
- Modify: `frontend/src/components/ui/StyleComponents.jsx`
- Modify: `frontend/src/components/ui/ConfirmDialog.test.jsx`

**Interfaces:**
- Consumes: Task 15 `useGitHubIntegration`, `GITHUB_SCOPE_DISCLOSURE`, `githubIntegrationAPI`; existing `getApiErrorMessage`, `toast`, `SettingCard`, `Button`, and `ConfirmDialog`.
- Produces:
  - `GitHubCard({ returnTo = "/settings?tab=api" })` - renders loading, unconfigured (explanatory copy only, no connect control), disconnected (`Connect GitHub` with scope disclosure), connected identity/dates/scopes/read-only note/manage-access link/disconnect), and `needs_reauthorization` (reconnect and disconnect) states. Connect and disconnect failures use safe API error messages and toasts. Disconnect opens a confirmation dialog listing dependent projects (or saying none depend on it), reports remote revocation success, explains manual GitHub revocation when `remote_revoked` is false, and never claims removal after a failure.
  - `ApiTab` renders `<GitHubCard />` between `JiraCard` and the Rate Limiting card inside the API & Integration settings tab.
  - `ConfirmDialog` accepts optional `children` rendered between the message paragraph and the type-to-confirm/input area; existing callers without children are unchanged.

- [ ] **Step 1: Write the failing card, wiring, and dialog tests**

Create `frontend/src/components/settings/GitHubCard.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

const { mockUseGitHubIntegration } = vi.hoisted(() => ({
  mockUseGitHubIntegration: vi.fn(),
}));

vi.mock("../../hooks/useGitHubIntegration", () => ({
  useGitHubIntegration: (...args) => mockUseGitHubIntegration(...args),
}));

vi.mock("../../services/api", () => ({
  getApiErrorMessage: (error, fallback) =>
    error?.response?.data?.detail || error?.message || fallback,
}));

vi.mock("react-hot-toast", () => {
  const toastMock = Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() });
  return { default: toastMock };
});

const { default: toast } = await import("react-hot-toast");
const { GITHUB_SCOPE_DISCLOSURE } = await import("../../utils/githubIntegration");
const { default: GitHubCard } = await import("./GitHubCard");

const CONNECTION = {
  login: "octocat",
  avatar_url: "https://avatars.githubusercontent.com/u/1",
  connected_at: "2026-12-18T10:00:00Z",
  scopes: ["repo", "read:user", "offline_access"],
};

function integration(overrides = {}) {
  return {
    state: "connected",
    connection: CONNECTION,
    dependentProjects: [{ id: "proj-1", name: "Payments Service" }],
    connectMutation: { mutate: vi.fn(), isPending: false, isError: false, error: null },
    disconnectMutation: {
      mutateAsync: vi.fn().mockResolvedValue({ disconnected: true, remote_revoked: true }),
      isPending: false,
    },
    ...overrides,
  };
}

describe("GitHubCard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows a loading status while connection status is pending", () => {
    mockUseGitHubIntegration.mockReturnValue(integration({ state: "loading" }));

    render(<GitHubCard />);

    expect(screen.getByRole("status")).toHaveTextContent("Checking GitHub connection...");
  });

  it("renders explanatory text only when GitHub OAuth is not configured", () => {
    mockUseGitHubIntegration.mockReturnValue(
      integration({ state: "unconfigured", connection: null })
    );

    render(<GitHubCard />);

    expect(
      screen.getByText(/GitHub connection is not configured on this server/)
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Connect GitHub/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /Disconnect GitHub/ })).toBeNull();
  });

  it("starts the GitHub connection with the Settings return path from the disconnected state", () => {
    const connectMutation = { mutate: vi.fn(), isPending: false, isError: false, error: null };
    mockUseGitHubIntegration.mockReturnValue(
      integration({ state: "disconnected", connection: null, connectMutation })
    );

    render(<GitHubCard returnTo="/settings?tab=api" />);

    expect(screen.getByText(GITHUB_SCOPE_DISCLOSURE)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Connect GitHub" }));

    expect(connectMutation.mutate).toHaveBeenCalledWith("/settings?tab=api");
  });

  it("shows a connect error message from the mutation", () => {
    mockUseGitHubIntegration.mockReturnValue(
      integration({
        state: "disconnected",
        connection: null,
        connectMutation: {
          mutate: vi.fn(),
          isPending: false,
          isError: true,
          error: new Error("GitHub OAuth is temporarily unavailable."),
        },
      })
    );

    render(<GitHubCard />);

    expect(screen.getByRole("alert")).toHaveTextContent("GitHub OAuth is temporarily unavailable.");
  });

  it("shows connected identity, dates, scopes, read-only note, and management link", () => {
    mockUseGitHubIntegration.mockReturnValue(integration());

    render(<GitHubCard />);

    expect(screen.getByText("octocat")).toBeInTheDocument();
    expect(
      document.querySelector('img[src="https://avatars.githubusercontent.com/u/1"]')
    ).not.toBeNull();
    expect(screen.getByText("2026-12-18")).toBeInTheDocument();
    expect(screen.getByText("repo, read:user, offline_access")).toBeInTheDocument();
    expect(
      screen.getByText(/ONYX uses this connection only to inspect and read repositories/)
    ).toBeInTheDocument();
    const manageLink = screen.getByRole("link", { name: /Manage access on GitHub/ });
    expect(manageLink).toHaveAttribute("href", "https://github.com/settings/applications");
    expect(manageLink).toHaveAttribute("target", "_blank");
    expect(manageLink).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("confirms disconnect with dependent projects and reports remote revocation success", async () => {
    const disconnectMutation = {
      mutateAsync: vi.fn().mockResolvedValue({ disconnected: true, remote_revoked: true }),
      isPending: false,
    };
    mockUseGitHubIntegration.mockReturnValue(integration({ disconnectMutation }));

    render(<GitHubCard />);
    fireEvent.click(screen.getByRole("button", { name: "Disconnect GitHub" }));

    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByRole("heading", { name: "Disconnect GitHub" })).toBeInTheDocument();
    expect(within(dialog).getByText("Payments Service")).toBeInTheDocument();
    expect(within(dialog).getByText(/These projects stay configured/)).toBeInTheDocument();
    expect(disconnectMutation.mutateAsync).not.toHaveBeenCalled();

    fireEvent.click(within(dialog).getByRole("button", { name: "Disconnect GitHub" }));

    await waitFor(() => expect(disconnectMutation.mutateAsync).toHaveBeenCalledWith(true));
    expect(
      await screen.findByText("GitHub disconnected and ONYX's access was revoked at GitHub.")
    ).toBeInTheDocument();
    expect(toast.success).toHaveBeenCalledWith("GitHub disconnected.");
  });

  it("explains manual GitHub revocation when remote revocation did not succeed", async () => {
    const disconnectMutation = {
      mutateAsync: vi.fn().mockResolvedValue({ disconnected: true, remote_revoked: false }),
      isPending: false,
    };
    mockUseGitHubIntegration.mockReturnValue(integration({ disconnectMutation }));

    render(<GitHubCard />);
    fireEvent.click(screen.getByRole("button", { name: "Disconnect GitHub" }));
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", { name: "Disconnect GitHub" })
    );

    expect(
      await screen.findByText(/ONYX could not reach GitHub to revoke its grant/)
    ).toBeInTheDocument();
    expect(screen.getByText(/remove ONYX in your GitHub settings/)).toBeInTheDocument();
    expect(toast.success).not.toHaveBeenCalled();
  });

  it("shows a disconnect failure without claiming the connection was removed", async () => {
    const disconnectMutation = {
      mutateAsync: vi.fn().mockRejectedValue(new Error("GitHub disconnect failed.")),
      isPending: false,
    };
    mockUseGitHubIntegration.mockReturnValue(integration({ disconnectMutation }));

    render(<GitHubCard />);
    fireEvent.click(screen.getByRole("button", { name: "Disconnect GitHub" }));
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", { name: "Disconnect GitHub" })
    );

    expect(await screen.findByRole("alert")).toHaveTextContent("GitHub disconnect failed.");
    expect(toast.error).toHaveBeenCalledWith("GitHub disconnect failed.");
    expect(screen.queryByText(/access was revoked at GitHub/)).toBeNull();
  });

  it("offers reconnect and disconnect when reauthorization is required and says when no projects depend on it", () => {
    const connectMutation = { mutate: vi.fn(), isPending: false, isError: false, error: null };
    mockUseGitHubIntegration.mockReturnValue(
      integration({ state: "needs_reauthorization", dependentProjects: [], connectMutation })
    );

    render(<GitHubCard />);

    expect(screen.getByText("Reconnect GitHub required")).toBeInTheDocument();
    expect(
      screen.getByText(/projects using this connection will ask for reconnection/)
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reconnect GitHub" }));
    expect(connectMutation.mutate).toHaveBeenCalledWith("/settings?tab=api");

    fireEvent.click(screen.getByRole("button", { name: "Disconnect GitHub" }));
    expect(screen.getByRole("dialog")).toHaveTextContent(
      "No projects are using this connection right now."
    );
  });
});
```

Create `frontend/src/components/settings/ApiTab.test.jsx`:

```jsx
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";

vi.mock("./GitHubCard", () => ({
  default: () => <div data-testid="github-card" />,
}));

vi.mock("./JiraCard", () => ({
  default: () => <div data-testid="jira-card" />,
}));

const { default: ApiTab } = await import("./ApiTab");

describe("ApiTab GitHub integration wiring", () => {
  it("renders the GitHub card between Jira and Rate Limiting in API & Integration", () => {
    render(<ApiTab user={{ role: "user" }} />);

    expect(screen.getByRole("heading", { name: "API & Integration" })).toBeInTheDocument();
    expect(screen.getByText("Webhook Integration")).toBeInTheDocument();
    const jira = screen.getByTestId("jira-card");
    const github = screen.getByTestId("github-card");
    const rateLimiting = screen.getByText("Rate Limiting");

    expect(jira.compareDocumentPosition(github) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(
      github.compareDocumentPosition(rateLimiting) & Node.DOCUMENT_POSITION_FOLLOWING
    ).toBeTruthy();
    expect(screen.queryByText("Secret")).toBeNull();
  });
});
```

Replace `frontend/src/components/ui/ConfirmDialog.test.jsx` with:

```jsx
import React from "react";
import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent, within } from "@testing-library/react";
import { ConfirmDialog } from "./StyleComponents";

describe("ConfirmDialog", () => {
  it("returns null when isOpen is false", () => {
    const { container } = render(<ConfirmDialog isOpen={false} onClose={() => {}} />);
    expect(container.innerHTML).toBe("");
  });

  it("calls onClose on Escape key", () => {
    const onClose = vi.fn();
    render(<ConfirmDialog isOpen onClose={onClose} onConfirm={() => {}} />);
    fireEvent.keyDown(document, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("wraps Tab focus within the dialog", () => {
    render(<ConfirmDialog isOpen onClose={() => {}} onConfirm={() => {}} confirmLabel="Do it" />);
    const cancel = screen.getByRole("button", { name: "Cancel" });
    const confirm = screen.getByRole("button", { name: "Do it" });

    confirm.focus();
    fireEvent.keyDown(document, { key: "Tab" });
    expect(document.activeElement).toBe(cancel);

    fireEvent.keyDown(document, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(confirm);
  });

  it("focuses the first focusable when opened without an autofocused input", () => {
    render(<ConfirmDialog isOpen onClose={() => {}} onConfirm={() => {}} />);
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Cancel" }));
  });

  it("keeps focus on the type-to-confirm input when opened", () => {
    render(
      <ConfirmDialog
        isOpen
        onClose={() => {}}
        onConfirm={() => {}}
        requireTypeToConfirm
        confirmText="APPROVE"
        confirmLabel="Open pull request"
      />
    );
    expect(document.activeElement).toBe(screen.getByRole("textbox"));
  });

  it("disables confirm until the exact text is typed", () => {
    render(
      <ConfirmDialog
        isOpen
        onClose={() => {}}
        onConfirm={() => {}}
        requireTypeToConfirm
        confirmText="APPROVE"
        confirmLabel="Open pull request"
      />
    );
    const confirm = screen.getByRole("button", { name: "Open pull request" });
    expect(confirm).toBeDisabled();

    fireEvent.change(screen.getByRole("textbox"), { target: { value: "APPROV" } });
    expect(confirm).toBeDisabled();

    fireEvent.change(screen.getByRole("textbox"), { target: { value: "APPROVE" } });
    expect(confirm).toBeEnabled();
  });

  it("does not bounce focus when onClose identity changes while open, and uses the latest onClose", () => {
    const first = vi.fn();
    const second = vi.fn();
    function Harness({ onCloseA, onCloseB }) {
      const [open, setOpen] = React.useState(false);
      const [useB, setUseB] = React.useState(false);
      return (
        <>
          <button onClick={() => setOpen(true)}>open</button>
          <button onClick={() => setUseB(true)}>bump-close</button>
          <ConfirmDialog isOpen={open} onClose={useB ? onCloseB : onCloseA} onConfirm={() => {}} />
        </>
      );
    }
    render(<Harness onCloseA={first} onCloseB={second} />);
    const opener = screen.getByRole("button", { name: "open" });
    const focusSpy = vi.fn();
    opener.addEventListener("focus", focusSpy);
    opener.focus();
    fireEvent.click(opener);
    const cancel = screen.getByRole("button", { name: "Cancel" });
    expect(document.activeElement).toBe(cancel);
    focusSpy.mockClear();

    fireEvent.click(screen.getByRole("button", { name: "bump-close" }));

    expect(focusSpy).not.toHaveBeenCalled();
    expect(document.activeElement).toBe(cancel);
    fireEvent.keyDown(document, { key: "Escape" });
    expect(second).toHaveBeenCalledTimes(1);
  });

  it("resets the type-to-confirm text when closed and reopened", () => {
    function Harness() {
      const [open, setOpen] = React.useState(true);
      return (
        <>
          <button onClick={() => setOpen(true)}>reopen</button>
          <ConfirmDialog
            isOpen={open}
            onClose={() => setOpen(false)}
            onConfirm={() => {}}
            requireTypeToConfirm
            confirmText="APPROVE"
            confirmLabel="Open pull request"
          />
        </>
      );
    }
    render(<Harness />);
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "APPROVE" } });
    expect(screen.getByRole("button", { name: "Open pull request" })).toBeEnabled();

    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "reopen" }));
    expect(screen.getByRole("button", { name: "Open pull request" })).toBeDisabled();
  });

  it("renders optional children between the message and type-to-confirm input", () => {
    render(
      <ConfirmDialog
        isOpen
        onClose={() => {}}
        onConfirm={() => {}}
        title="Disconnect GitHub"
        message="Disconnecting removes stored tokens."
        requireTypeToConfirm
        confirmText="DISCONNECT"
        confirmLabel="Disconnect GitHub"
      >
        <p>Projects using this connection: Payments Service</p>
      </ConfirmDialog>
    );

    const dialog = screen.getByRole("dialog");
    const message = within(dialog).getByText("Disconnecting removes stored tokens.");
    const child = within(dialog).getByText("Projects using this connection: Payments Service");
    const input = within(dialog).getByRole("textbox");

    expect(message.compareDocumentPosition(child) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(child.compareDocumentPosition(input) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(within(dialog).getByRole("button", { name: "Disconnect GitHub" })).toBeDisabled();
  });

  it("restores focus to the previously focused element on close", () => {
    function Harness() {
      const [open, setOpen] = React.useState(false);
      return (
        <>
          <button onClick={() => setOpen(true)}>open</button>
          <ConfirmDialog isOpen={open} onClose={() => setOpen(false)} onConfirm={() => {}} />
        </>
      );
    }
    render(<Harness />);
    const opener = screen.getByRole("button", { name: "open" });
    opener.focus();
    fireEvent.click(opener);
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Cancel" }));

    fireEvent.keyDown(document, { key: "Escape" });
    expect(document.activeElement).toBe(opener);
  });
});
```

- [ ] **Step 2: Run the tests and confirm failure**

Run: `cd frontend; npx vitest run src/components/settings/GitHubCard.test.jsx src/components/settings/ApiTab.test.jsx src/components/ui/ConfirmDialog.test.jsx`

Expected: `GitHubCard.test.jsx` fails because `./GitHubCard` does not exist; `ApiTab.test.jsx` fails because the card is not wired; the new `ConfirmDialog` children test fails because children are not rendered.

- [ ] **Step 3: Implement GitHubCard**

Create `frontend/src/components/settings/GitHubCard.jsx`:

```jsx
import { useState } from "react";
import {
  ArrowPathIcon,
  ArrowTopRightOnSquareIcon,
  CheckCircleIcon,
  ExclamationTriangleIcon,
  UserCircleIcon,
} from "@heroicons/react/24/outline";
import toast from "react-hot-toast";
import { getApiErrorMessage } from "../../services/api";
import { useGitHubIntegration } from "../../hooks/useGitHubIntegration";
import { GITHUB_SCOPE_DISCLOSURE } from "../../utils/githubIntegration";
import { Button, ConfirmDialog } from "../ui/StyleComponents";
import SettingCard from "./SettingCard";

const STATUS_CLASS =
  "rounded-onyx border border-gray-800/80 bg-[#0b0c0d] px-3.5 py-3 text-sm leading-relaxed text-gray-400";
const GITHUB_MANAGE_URL = "https://github.com/settings/applications";
const READ_ONLY_NOTE =
  "ONYX uses this connection only to inspect and read repositories, never to push or change them.";
const REMOTE_REVOKED_COPY = "GitHub disconnected and ONYX's access was revoked at GitHub.";
const LOCAL_ONLY_COPY =
  "GitHub disconnected in ONYX. ONYX could not reach GitHub to revoke its grant; remove ONYX in your GitHub settings if you want immediate remote revocation.";

function formatConnectedOn(value) {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  return date.toISOString().slice(0, 10);
}

function AccountIdentity({ connection }) {
  return (
    <div className="flex items-center gap-2.5">
      {connection?.avatar_url ? (
        <img
          src={connection.avatar_url}
          alt=""
          className="h-8 w-8 rounded-full border border-gray-800"
        />
      ) : (
        <UserCircleIcon className="h-8 w-8 text-gray-600" aria-hidden="true" />
      )}
      <div className="min-w-0">
        <p className="truncate text-sm font-medium text-white">
          {connection?.login || "GitHub account"}
        </p>
        <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
          GitHub account
        </p>
      </div>
    </div>
  );
}

const GitHubCard = ({ returnTo = "/settings?tab=api" }) => {
  const integration = useGitHubIntegration();
  const state = integration?.state || "loading";
  const connection = integration?.connection || null;
  const dependentProjects = integration?.dependentProjects || [];
  const connectMutation = integration?.connectMutation;
  const disconnectMutation = integration?.disconnectMutation;

  const [showDisconnectDialog, setShowDisconnectDialog] = useState(false);
  const [disconnectNotice, setDisconnectNotice] = useState(null);
  const [disconnectError, setDisconnectError] = useState(null);

  const startConnect = () => connectMutation?.mutate?.(returnTo);
  const connectError =
    connectMutation?.isError && connectMutation?.error
      ? getApiErrorMessage(connectMutation.error, "Could not start GitHub connection.")
      : null;

  const handleConfirmDisconnect = async () => {
    setDisconnectError(null);
    setDisconnectNotice(null);
    try {
      const result = await disconnectMutation?.mutateAsync?.(true);
      if (result?.remote_revoked) {
        setDisconnectNotice({ tone: "success", message: REMOTE_REVOKED_COPY });
        toast.success("GitHub disconnected.");
        return;
      }
      setDisconnectNotice({ tone: "warning", message: LOCAL_ONLY_COPY });
      toast("GitHub disconnected locally. Revoke ONYX in GitHub settings if needed.");
    } catch (error) {
      const message = getApiErrorMessage(error, "Could not disconnect GitHub.");
      setDisconnectError(message);
      toast.error(message);
    }
  };

  const connectedOn = formatConnectedOn(connection?.connected_at);
  const scopes = Array.isArray(connection?.scopes) ? connection.scopes : [];

  return (
    <SettingCard
      title="GitHub"
      description="Connect a GitHub account to browse repositories and inspect private repository access. ONYX never asks for your GitHub password or stores OAuth tokens in the browser."
    >
      <div className="w-full max-w-lg space-y-3">
        {state === "loading" && (
          <p role="status" className={STATUS_CLASS}>
            Checking GitHub connection...
          </p>
        )}

        {state === "unconfigured" && (
          <p className={STATUS_CLASS}>
            GitHub connection is not configured on this server. Enter repository URLs and access
            tokens manually.
          </p>
        )}

        {state === "disconnected" && (
          <>
            <p className={STATUS_CLASS}>{GITHUB_SCOPE_DISCLOSURE}</p>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={startConnect}
              isLoading={Boolean(connectMutation?.isPending)}
              leftIcon={<ArrowPathIcon className="h-4 w-4" />}
            >
              Connect GitHub
            </Button>
          </>
        )}

        {connectError && (
          <p role="alert" className="text-sm text-red-300">
            {connectError}
          </p>
        )}

        {state === "connected" && (
          <>
            <div className={STATUS_CLASS}>
              <AccountIdentity connection={connection} />
              <div className="mt-3 space-y-1 text-xs text-gray-500">
                {connectedOn && (
                  <p>
                    Connected on{" "}
                    <time dateTime={connection.connected_at} className="font-mono text-gray-400">
                      {connectedOn}
                    </time>
                  </p>
                )}
                <p>
                  Granted scopes:{" "}
                  <span className="font-mono text-gray-400">
                    {scopes.length > 0 ? scopes.join(", ") : "none reported"}
                  </span>
                </p>
              </div>
            </div>
            <p className="text-xs leading-relaxed text-gray-500">{READ_ONLY_NOTE}</p>
            <a
              href={GITHUB_MANAGE_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 text-xs font-medium text-brass-300 underline decoration-brass-400/50 underline-offset-2 transition-colors hover:text-brass-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
            >
              Manage access on GitHub
              <ArrowTopRightOnSquareIcon className="h-3.5 w-3.5" aria-hidden="true" />
            </a>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                variant="danger"
                size="sm"
                onClick={() => setShowDisconnectDialog(true)}
                disabled={Boolean(disconnectMutation?.isPending)}
              >
                Disconnect GitHub
              </Button>
            </div>
          </>
        )}

        {state === "needs_reauthorization" && (
          <>
            <div className={STATUS_CLASS}>
              <AccountIdentity connection={connection} />
              <p className="mt-2 inline-flex items-center gap-1.5 text-sm text-amber-300">
                <ExclamationTriangleIcon className="h-4 w-4" aria-hidden="true" />
                Reconnect GitHub required
              </p>
              <p className="mt-1 text-xs leading-relaxed text-gray-500">
                GitHub access expired or was revoked. Reconnect to browse and inspect repositories
                again; projects using this connection will ask for reconnection or a project access
                token.
              </p>
              {connectedOn && (
                <p className="mt-2 text-xs text-gray-500">
                  Connected on{" "}
                  <time dateTime={connection.connected_at} className="font-mono text-gray-400">
                    {connectedOn}
                  </time>
                </p>
              )}
              <p className="mt-1 text-xs text-gray-500">
                Granted scopes:{" "}
                <span className="font-mono text-gray-400">
                  {scopes.length > 0 ? scopes.join(", ") : "none reported"}
                </span>
              </p>
            </div>
            <p className="text-xs leading-relaxed text-gray-500">{READ_ONLY_NOTE}</p>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={startConnect}
                isLoading={Boolean(connectMutation?.isPending)}
                leftIcon={<ArrowPathIcon className="h-4 w-4" />}
              >
                Reconnect GitHub
              </Button>
              <Button
                type="button"
                variant="danger"
                size="sm"
                onClick={() => setShowDisconnectDialog(true)}
                disabled={Boolean(disconnectMutation?.isPending)}
              >
                Disconnect GitHub
              </Button>
            </div>
          </>
        )}

        {disconnectNotice && (
          <p
            role="status"
            className={`rounded-onyx border px-3.5 py-3 text-xs leading-relaxed ${
              disconnectNotice.tone === "success"
                ? "border-green-500/25 bg-green-500/[0.06] text-green-300"
                : "border-amber-500/25 bg-amber-500/[0.06] text-amber-200"
            }`}
          >
            {disconnectNotice.message}
          </p>
        )}
        {disconnectError && (
          <p role="alert" className="text-sm text-red-300">
            {disconnectError}
          </p>
        )}
        {state === "connected" && !disconnectNotice && (
          <p className="text-xs leading-relaxed text-gray-500">
            <CheckCircleIcon
              className="mr-1 inline h-3.5 w-3.5 text-green-400"
              aria-hidden="true"
            />
            Repository browsing and read-only inspection are available from New Project and project
            Settings.
          </p>
        )}

        <ConfirmDialog
          isOpen={showDisconnectDialog}
          onClose={() => setShowDisconnectDialog(false)}
          onConfirm={handleConfirmDisconnect}
          title="Disconnect GitHub"
          message="Disconnecting removes ONYX's stored GitHub tokens and stops repository browsing through this connection."
          confirmLabel="Disconnect GitHub"
        >
          {dependentProjects.length > 0 ? (
            <div className="rounded-onyx border border-gray-800 bg-[#0b0c0d] p-3">
              <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                Projects using this connection
              </p>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-gray-300">
                {dependentProjects.map((project) => (
                  <li key={project.id || project.name}>{project.name}</li>
                ))}
              </ul>
              <p className="mt-2 text-xs leading-relaxed text-gray-500">
                These projects stay configured and will show that GitHub must be reconnected or a
                project access token supplied.
              </p>
            </div>
          ) : (
            <p className="text-xs leading-relaxed text-gray-500">
              No projects are using this connection right now.
            </p>
          )}
        </ConfirmDialog>
      </div>
    </SettingCard>
  );
};

export default GitHubCard;
```

- [ ] **Step 4: Add the optional ConfirmDialog children slot and wire GitHubCard into ApiTab**

In `frontend/src/components/ui/StyleComponents.jsx`, add `children,` to the `ConfirmDialog` destructured props immediately after `confirmText = "",`:

```jsx
  confirmText = "",
  children,
}) => {
```

Then add the children slot immediately after the message paragraph `<p className="text-gray-400 text-sm mb-4">{message}</p>` and before the `requireTypeToConfirm` block:

```jsx
            {children && <div className="mb-4">{children}</div>}
```

In `frontend/src/components/settings/ApiTab.jsx`, add the import immediately after the `JiraCard` import:

```jsx
import GitHubCard from "./GitHubCard";
```

Then add the GitHub card motion wrapper immediately after the existing `<motion.div variants={item}>` block containing `<JiraCard />` and before the Rate Limiting motion block:

```jsx
      <motion.div variants={item}>
        <GitHubCard />
      </motion.div>
```

- [ ] **Step 5: Run targeted tests, format, lint, and commit**

Run:

```powershell
cd frontend
npx vitest run src/components/settings/GitHubCard.test.jsx src/components/settings/ApiTab.test.jsx src/components/ui/ConfirmDialog.test.jsx
npx prettier --write src/components/settings/GitHubCard.jsx src/components/settings/GitHubCard.test.jsx src/components/settings/ApiTab.jsx src/components/settings/ApiTab.test.jsx src/components/ui/StyleComponents.jsx src/components/ui/ConfirmDialog.test.jsx
npx eslint src/components/settings/GitHubCard.jsx src/components/settings/GitHubCard.test.jsx src/components/settings/ApiTab.jsx src/components/settings/ApiTab.test.jsx src/components/ui/StyleComponents.jsx src/components/ui/ConfirmDialog.test.jsx
```

Expected: 3 files passed; 20 tests passed (9 GitHub card, 1 API tab wiring, 10 ConfirmDialog); Prettier formats cleanly; ESLint reports 0 errors and 2 pre-existing warnings (`ApiTab.jsx` unused `error`, `StyleComponents.jsx` react-refresh export warning).

Commit:

```powershell
git add frontend/src/components/settings/GitHubCard.jsx frontend/src/components/settings/GitHubCard.test.jsx frontend/src/components/settings/ApiTab.jsx frontend/src/components/settings/ApiTab.test.jsx frontend/src/components/ui/StyleComponents.jsx frontend/src/components/ui/ConfirmDialog.test.jsx
git commit -m "feat: add GitHub integration settings card"
```

---

### Task 21: Run full frontend verification and regression checks

**Files:**
- None (verification only; no product files or test files change in this task).

**Interfaces:**
- Consumes: all frontend files and test suites created or modified in Tasks 15-20, plus existing `frontend/package.json`, `vitest.config.js`, `eslint.config.mjs`, `.prettierrc`, `.prettierignore`, and `vite.config.js`.
- Produces: recorded full-suite, lint, formatting, production-build, audit, and static-regression evidence for the integration branch.

- [ ] **Step 1: Run the full frontend test suite**

Run:

```powershell
cd frontend
npm test -- --reporter=dot
```

Expected: `Test Files  87 passed (87)` and `Tests  601 passed (601)` with no failures or skipped suites.

- [ ] **Step 2: Run the full frontend lint**

Run: `cd frontend; npm run lint`

Expected: exits 0 with `0 errors` and 28 pre-existing warnings; no warning may come from the new project setup, GitHub card, branch combobox, or picker files.

- [ ] **Step 3: Check formatting**

Run: `cd frontend; npm run format:check`

Expected: `All matched files use Prettier code style!` (the existing `.prettierignore` excludes `dist/`, `node_modules/`, `*.md`, and `src/utils/pdfReportGenerator.js`).

- [ ] **Step 4: Build the production frontend**

Run: `cd frontend; npm run build`

Expected: exits 0 and writes `dist/`; the only warning is the existing Vite chunk-size warning for bundles over 500 kB.

- [ ] **Step 5: Audit production dependencies**

Run: `cd frontend; npm audit --omit=dev`

Expected: `found 0 vulnerabilities`.

- [ ] **Step 6: Run static regression and security checks**

Run from the repository root:

```powershell
rg -n "ProjectForm|EditProjectModal|RepositoryBranchField" frontend/src
rg -n "scan_paths|exclude_paths|scan_schedule" frontend/src/components/projects/ProjectSetupForm.jsx frontend/src/components/projects/projectSetupHelpers.js frontend/src/hooks frontend/src/utils
rg -n "localStorage|sessionStorage" frontend/src/components/projects/ProjectSetupForm.jsx frontend/src/hooks/useRepositoryInspection.js frontend/src/hooks/useGitHubIntegration.js
```

Expected: all three `rg` commands exit 1 with no output. The legacy modal/form code is gone, the new form exposes no unwired scan fields, and the setup form and GitHub/inspection hooks never store tokens in browser storage.

- [ ] **Step 7: Browser smoke verification when a browser/host is available**

Start the frontend (and backend or mocked API) with `cd frontend; npm run dev`, sign in, and verify:

- `/projects/new` is a single column on a mobile viewport and a two-column layout with sticky desktop Setup Summary on a wide viewport.
- Unconfigured GitHub status shows explanatory copy and no Connect control; manual URL entry still works.
- Manual URL entry debounces into checking, shows honest public/private-or-unavailable/credential-required/unreachable copy, reveals the token field only when required, and supports branch-combobox keyboard navigation.
- Projects page New Project and empty-state Create navigate to `/projects/new`; project-card Edit opens `/project/:id?tab=settings`; the Settings tab renders the shared form and Danger Zone delete opens the existing confirmation flow.
- Settings -> API shows the GitHub card between Jira and Rate Limiting with the expected unconfigured/disconnected copy when no OAuth App is configured.

Expected: all checks pass without console errors, token values never appear in URLs/storage, and no focus is stolen. If live GitHub OAuth credentials or a browser/host are unavailable, rely on the RTL evidence above, explicitly record browser/live OAuth states as unverified, and do not claim them verified.

- [ ] **Step 8: Record results and leave a clean feature worktree**

Run `git status --short`. Expected: only the intended source/doc changes from Tasks 1-22 are present (or committed); do not stage or commit `code-scanning-alerts.csv` or `codeql-open-alerts*.json`. No commit is required from this verification task unless a check required a focused fix; if a fix is needed, commit only that fix and rerun the affected checks and the full suite.

---

### Task 22: Document configuration and rollout, update env templates, and run final verification

**Files:**
- Modify: `backend/.env.example`
- Modify: `deploy/oracle/backend.env.example`
- Modify: `deploy/env/backend.production.env.example`
- Modify: `docs/API.md`
- Modify: `docs/DEPLOYMENT.md`

**Interfaces:**
- Consumes: Task 3 `Settings` fields `GITHUB_OAUTH_CLIENT_ID`, `GITHUB_OAUTH_CLIENT_SECRET`, `GITHUB_OAUTH_REDIRECT_URI` and `github_oauth_configured`; Task 5 `/api/integrations/github` behavior; Task 11 repository inspection contract; Task 14 `scripts/encrypt_project_tokens.py --dry-run/--apply`; Task 21 verification commands.
- Produces: env templates that document the three optional OAuth variables with an example callback, API documentation for project credential/category fields, repository inspection, legacy branches, and all GitHub OAuth endpoints/states, deployment documentation for OAuth App setup/scopes/disconnect/migration, and final verification/rollout evidence.

- [ ] **Step 1: Add the optional OAuth block to the backend env template**

In `backend/.env.example`, immediately after `GATE_RECOVERY_INTERVAL_SECONDS=300` and before the `# 17. RESERVED / NOT YET WIRED` section, insert:

```dotenv
# ==============================================================================
# 16c. GITHUB OAUTH CONNECTION (READ-ONLY PROJECT SETUP)
# ==============================================================================
# Optional GitHub OAuth App used by the New Project flow to browse repositories
# and verify private repository access. This is separate from the GitHub App
# gate above. Leave any value empty to hide GitHub connection controls; manual
# repository URL and token entry still works. Partial configuration also leaves
# the feature disabled.
# Register this exact callback URL on the GitHub OAuth App (replace the example
# hostname with the public ONYX origin):
#   https://onyx.example.com/api/integrations/github/callback
# Requested scopes: repo, read:user, offline_access. The repo scope is broad;
# ONYX only uses the connection to read repositories and never to push.
GITHUB_OAUTH_CLIENT_ID=
GITHUB_OAUTH_CLIENT_SECRET=
GITHUB_OAUTH_REDIRECT_URI=
```

- [ ] **Step 2: Add the OAuth block to the Oracle and production env templates**

In `deploy/oracle/backend.env.example`, immediately after the `WEBHOOK_SECRET=REPLACE_WITH_openssl_rand_hex_32` block and before the `# Self-service registration mirrors` block, insert:

```dotenv
# Optional read-only GitHub OAuth App connection for project setup. Configure
# all three values to enable repository browsing; leave empty to hide the
# feature (manual URL/token entry still works). Partial values also disable it.
# Callback URL to register (replace onyx.example.com with ONYX_DOMAIN):
# https://onyx.example.com/api/integrations/github/callback
GITHUB_OAUTH_CLIENT_ID=
GITHUB_OAUTH_CLIENT_SECRET=
GITHUB_OAUTH_REDIRECT_URI=
```

In `deploy/env/backend.production.env.example`, immediately after the `WEBHOOK_SECRET=REPLACE_WITH_openssl_rand_hex_32` block and before the `# Keep registration open until the first administrator exists` block, insert:

```dotenv
# Optional read-only GitHub OAuth App connection for project setup. Configure
# all three values to enable repository browsing; leave empty to hide the
# feature (manual URL/token entry still works). Partial values also disable it.
# Callback URL to register:
# https://onyx.ajuna.website/api/integrations/github/callback
GITHUB_OAUTH_CLIENT_ID=
GITHUB_OAUTH_CLIENT_SECRET=
GITHUB_OAUTH_REDIRECT_URI=
```

- [ ] **Step 3: Update the API route inventory and project contract docs**

In `docs/API.md`, replace the Projects route inventory code block with:

````markdown
```text
GET    /api/projects/
POST   /api/projects/
GET    /api/projects/templates
GET    /api/projects/templates/categories
POST   /api/projects/repository/inspect
POST   /api/projects/repository/branches
GET    /api/projects/analytics/overview
GET    /api/projects/{project_id}
PUT    /api/projects/{project_id}
DELETE /api/projects/{project_id}
GET    /api/projects/{project_id}/stats
POST   /api/projects/{project_id}/team
DELETE /api/projects/{project_id}/team/{member_user_id}
```
````

Then insert the following paragraphs immediately before ``### Reports and findings (`/api/reports`)``:

Project create and update accept the existing metadata fields plus
`repository` (`url`, `branch`, and optional credential fields), `custom_category`,
and write-only credential controls:

- `access_token`: new project token, encrypted at rest with `enc:v1:`; rejected
  when combined with `use_github_connection`.
- `use_github_connection`: bind the project owner's active GitHub connection;
  only the project owner may bind it, GitHub OAuth must be configured, and the
  URL must be canonical `github.com`.
- `clear_credential`: remove saved token or connection binding; cannot be
  combined with `access_token` or `use_github_connection`.

Only one credential change may be sent per request. Changing `repository.url`
clears the stored credential unless the same update supplies a valid replacement
token or connection binding. Responses never contain `access_token` or token
ciphertext; `repository.credential_source` is `none | token | github_connection`
and `repository.has_saved_token` is a boolean. `custom_category` (max 50
characters, no control characters) is returned for all projects and is only
meaningful when `category` is `other`; selecting a built-in category clears it.

`POST /api/projects/repository/inspect` (authenticated, 20/minute) accepts
`{"repository_url": "...", "access_token": null, "project_id": null}`.
`access_token` is optional, write-only, and never returned or logged.
`project_id` is optional for edit-mode inspection, requires project settings
permission, and reuses the saved project credential only when the URL is
unchanged. Embedded-credential URLs return `422` before network or git access;
invalid or blocked URLs return `400` with a safe message. The endpoint returns
`200` with one of:

- `{"status": "ready", "provider": "github" | "git", "visibility": "public" |
  "private", "credential_used": "none" | "explicit_token" | "saved_token" |
  "github_connection", "default_branch": "main" | null, "branches": [...],
  "branches_truncated": false, "repository": {...} | null,
  "category_suggestion": {...} | null}`. An empty repository returns `ready`
  with `branches: []`, `default_branch: null`, and `branches_truncated: false`.
  `credential_used` describes the accepted credential source; no token material
  is present.
- `{"status": "credential_required", "reason": "authentication_required" |
  "access_denied" | "github_reconnect_required", "provider": "github" | "git"}`
  when credentials are needed or rejected. An anonymous GitHub 404 is reported
  as generic private-or-unavailable rather than confirmed private.
- `{"status": "unreachable", "reason": "timeout" | "network" | "rate_limited" |
  "provider_unavailable"}` for safe retryable failures.

`POST /api/projects/repository/branches` remains available (authenticated,
30/minute) and uses the same credential resolver; its response includes
`default_branch`, `branches`, and `branches_truncated` for the 2,000-branch cap.

- [ ] **Step 4: Document the GitHub OAuth integration in the API reference**

In `docs/API.md`, immediately before ``### Jira issue integration (`/api/integrations/jira`)``, insert:

````markdown
### GitHub OAuth integration (`/api/integrations/github`)

```text
GET    /api/integrations/github/status
POST   /api/integrations/github/connect
GET    /api/integrations/github/callback
GET    /api/integrations/github/repositories
POST   /api/integrations/github/disconnect
```

This optional integration is separate from the GitHub App gate (`GITHUB_APP_*`).
It is configured only when `GITHUB_OAUTH_CLIENT_ID`,
`GITHUB_OAUTH_CLIENT_SECRET`, and `GITHUB_OAUTH_REDIRECT_URI` are all non-empty
and valid; production requires an absolute HTTPS redirect URI matching the
registered callback. Missing or partial configuration keeps status
`configured: false`; connect, repository listing, and disconnect return a safe
`503`, while the UI hides connect controls and manual URL/token entry continues
to work. `GITHUB_OAUTH_CLIENT_SECRET` and all tokens are server-only. Outbound
calls use fixed GitHub hosts, disabled redirects, bounded timeouts, and scrubbed
logs.

- `GET /api/integrations/github/status` (authenticated, 60/minute) returns
  `{"configured": bool, "state": "disconnected" | "connected" |
  "needs_reauthorization", "connection": null | {"login", "avatar_url",
  "connected_at", "scopes"}, "dependent_projects": [{"id", "name"}]}`.
  `dependent_projects` lists the caller's projects bound to this connection.
- `POST /api/integrations/github/connect` (authenticated, 10/minute) accepts
  optional `{"return_to": "/projects/new"}` and returns `{"authorize_url": ...}`.
  `return_to` defaults to `/projects/new` and must be one of `/projects/new`,
  `/settings?tab=api`, or `/project/{safeId}?tab=settings`; absolute,
  protocol-relative, backslash, and fragment values are rejected. The authorize
  URL uses a 256-bit hashed single-use state, PKCE S256, the configured redirect
  URI, and `scope=repo read:user offline_access`.
- `GET /api/integrations/github/callback` (no bearer authentication by design,
  30/minute) atomically consumes the unexpired single-use state and redirects
  to the stored relative return path with `github=connected` or
  `github=error&code=<allowlisted_code>` (`access_denied`, `state_invalid`,
  `exchange_failed`, `insufficient_scope`, `unavailable`). The code is exchanged
  server-side, the GitHub `/user` identity is verified, the `repo` scope is
  required, and encrypted access/refresh tokens are stored. No raw provider
  error, code, state, or token is returned or logged.
- `GET /api/integrations/github/repositories?page=1` (authenticated, 30/minute)
  requires an active connection and returns `{"items": [...], "page": 1,
  "has_more": bool}` with 50 repositories per page. Items contain `id`,
  `full_name`, `html_url`, `description`, `private`, `default_branch`,
  `language`, `archived`, and `updated_at`; no token fields. A GitHub `401`
  triggers one refresh attempt; persistent authentication failure marks the
  connection `needs_reauthorization` and returns `409` with a safe
  reconnect-required message. Rate limiting returns `429`; unconfigured or
  unavailable upstream returns `503`; validation failures return `422`.
- `POST /api/integrations/github/disconnect` (authenticated, 5/minute) accepts
  `{"confirm": false}`. Unconfirmed disconnects return `409` with
  `{"detail": "Projects depend on this GitHub connection.", "code":
  "dependent_projects", "dependent_projects": [...]}` when projects are bound.
  With `confirm: true`, ONYX attempts remote GitHub grant revocation within a
  bounded timeout, deletes local tokens and connection material regardless, and
  returns `{"disconnected": true, "remote_revoked": bool}`. `false` tells the
  user to revoke ONYX manually in GitHub settings. Dependent projects remain
  configured and require reconnect or a project token.

Access tokens are refreshed proactively within two minutes of expiry or once
after a GitHub `401`, using an atomic refresh lease/version so concurrent
requests do not rotate the same refresh token twice. Refresh failure clears
token material and marks `needs_reauthorization` without crashing project
surfaces. OAuth tokens are only used for read operations against canonical
`github.com` and never for push, gate, or auto-fix write paths.
````

- [ ] **Step 5: Document OAuth App setup, disconnect behavior, and token migration**

In `docs/DEPLOYMENT.md`, replace the anchor

```markdown
Do not use `vite preview` as a production server.

---

## TLS and Firewall
```

with:

````markdown
Do not use `vite preview` as a production server.

---

## GitHub OAuth App Connection (Optional)

The New Project page can optionally let users connect a GitHub account to
browse accessible repositories and inspect private repositories. This is a
separate OAuth App integration (`/api/integrations/github`); it does not change
the GitHub App PR gate (`GITHUB_APP_*`).

### Create and configure the OAuth App

1. In GitHub, open **Settings -> Developer settings -> OAuth Apps -> New OAuth
   App** (or create an organization-owned app).
2. Set the homepage URL to the public ONYX origin (for example
   `https://onyx.example.com`).
3. Set the authorization callback URL to the exact public backend callback:
   `https://<your-domain>/api/integrations/github/callback`.
4. Register the application and generate a client secret.
5. Configure the backend environment (for Oracle, `deploy/oracle/backend.env`;
   for the systemd deployment, `backend/.env`):

```dotenv
GITHUB_OAUTH_CLIENT_ID=<github-client-id>
GITHUB_OAUTH_CLIENT_SECRET=<github-client-secret>
GITHUB_OAUTH_REDIRECT_URI=https://<your-domain>/api/integrations/github/callback
```

Restart the backend after changing environment values. The redirect URI must
be an absolute URL and production requires HTTPS; it must exactly match the
callback registered in GitHub. All three values are required. Missing or
partial configuration leaves the feature disabled (`configured: false`), and
the UI hides GitHub connect controls while manual repository URL/token entry
continues to work. Never commit the client secret.

### Scopes, privacy, and usage

ONYX requests `repo`, `read:user`, and `offline_access`. The `repo` scope grants
broad read/write access at GitHub even though ONYX only uses the connection to
read repositories for inspection, branch discovery, and repository scans; it
never uses the connection for push, PR, gate, or auto-fix write operations.
Users who need narrower access can use a fine-grained personal access token
with read access to repository contents and metadata instead. OAuth access and
refresh tokens are encrypted at rest with the existing `SECRET_KEY` and are
never returned to the browser. Keep `SECRET_KEY` stable across restarts: if it
changes, stored project tokens and GitHub connections cannot be decrypted and
users must re-enter tokens or reconnect.

On the Settings API tab, users can disconnect the connection. ONYX deletes its
local tokens and attempts remote GitHub grant revocation with a bounded
timeout. If remote revocation does not succeed, the UI tells the user to revoke
ONYX manually in GitHub settings. Projects bound to the connection stay
configured and require reconnection or a project access token.

### Encrypt legacy project tokens after deploy

Run the idempotent migration only after deploying the release that contains the
shared credential resolver, with the same `SECRET_KEY` and database access:

For the standalone backend virtualenv:

```bash
cd backend
source .venv/bin/activate
python scripts/encrypt_project_tokens.py --dry-run
python scripts/encrypt_project_tokens.py --apply
```

For the Oracle Compose backend, run the migration inside the backend container
from the repository checkout:

```bash
docker compose -f deploy/oracle/compose.yaml exec backend \
  python scripts/encrypt_project_tokens.py --dry-run
docker compose -f deploy/oracle/compose.yaml exec backend \
  python scripts/encrypt_project_tokens.py --apply
```

`--dry-run` reports aggregate counts (`Would encrypt tokens`,
`Already encrypted tokens`, `Projects without token`). `--apply` encrypts
legacy plaintext project tokens with `enc:v1:` and sets
`repository.credential_source` to `token`, reporting counts and concurrent
update conflicts without ever printing token values or ciphertext. Legacy
plaintext values remain readable through the resolver until migrated. Take a
database backup before applying, inspect the dry-run counts, and re-run
`--apply` if conflicts are reported. Do not copy, log, or paste token values
into tickets or artifacts.

---

## TLS and Firewall
````

- [ ] **Step 6: Verify environment and documentation consistency**

Run from the repository root:

```powershell
rg -n "GITHUB_OAUTH_CLIENT_ID|GITHUB_OAUTH_CLIENT_SECRET|GITHUB_OAUTH_REDIRECT_URI" backend/.env.example deploy/oracle/backend.env.example deploy/env/backend.production.env.example docs/API.md docs/DEPLOYMENT.md
git diff --check
```

Expected: all three variable names appear in all five files (with blank values in env templates and callback examples in comments/docs), no real credentials are present, and `git diff --check` reports no whitespace errors.

- [ ] **Step 7: Run final backend and frontend verification**

Run:

```powershell
cd backend; .\.venv\Scripts\python.exe -m pytest tests/ --no-header -q
cd frontend; npm test -- --reporter=dot
```

Expected: all backend tests pass with 0 failures (including every new backend test module listed in File Structure); frontend reports `87 passed` test files and `601 passed` tests. Also confirm the Task 21 results: `npm run lint` exits 0 with 0 errors (28 pre-existing warnings), `npm run format:check` passes, `npm run build` exits 0, and `npm audit --omit=dev` reports 0 vulnerabilities.

- [ ] **Step 8: Commit environment templates and documentation**

Commit:

```powershell
git add backend/.env.example deploy/oracle/backend.env.example deploy/env/backend.production.env.example docs/API.md docs/DEPLOYMENT.md
git commit -m "docs: document GitHub OAuth setup and token migration"
```

- [ ] **Step 9: Report rollout status and unverified live boundaries**

Before declaring the feature complete, inspect `git status --short` and report what was actually verified. Do not claim any of these live checks unless they were performed with real operator access:

- Live GitHub OAuth App setup, consent, callback, private repository listing, refresh rotation, and remote revocation require operator-provided `GITHUB_OAUTH_*` credentials, the registered HTTPS callback, and a running host; without them, report these states as unverified (RTL/unit tests use mocked responses).
- Running `scripts/encrypt_project_tokens.py --dry-run` or `--apply` requires database access and a backup; report only the verified dry-run/apply output if an operator actually ran it, and never paste token values or connection strings.
- Live deployment checks on the Oracle/Jenkins host and scanner CLI availability require host access; do not bypass CI promotion or push directly to `production`.
- Do not stage or commit `code-scanning-alerts.csv`, `codeql-open-alerts-96c0f11.json`, `codeql-open-alerts-e3975a2.json`, or `codeql-open-alerts.json`; leave them untracked for the user.

---

## Self-Review

- **Spec coverage:** Spec sections 1.1-1.7 are covered by Tasks 15-20 (`/projects/new`, shared form sections/summary/states, category rules, edit mode, GitHub picker/card); sections 2-4 are covered by backend Tasks 1-14 (secret storage, models/APIs, OAuth client/service/routes, credential resolver, inspection, scanner/gate/auto-fix plumbing, migration script); section 5 is covered by Task 22; section 6 honesty/error copy is asserted in the RTL and service tests; section 7 verification is covered by Tasks 1-22 and the live-limitations checklist; section 8 rollout compatibility is documented in Task 22.
- **Placeholder scan:** All created source and test files contain complete code; no `TODO`, `TBD`, fake scanner/settings control, or unwired test-verification option was added. Commands that contain bracketed `<path>`/`<your-domain>` values are documentation examples for operator-supplied paths or hosts, not unfinished code.
- **Type and contract consistency:** Request/response fields (`access_token`, `use_github_connection`, `clear_credential`, `repository.credential_source`, `repository.has_saved_token`, `custom_category`, `branches_truncated`, OAuth `configured`/`state`/`connection`/`dependent_projects`/`remote_revoked`) and frontend hook/component signatures match the interfaces declared in Tasks 1-22 and the approved spec.
- **Verification coverage:** Frontend Tasks 15-20 were exercised together: 87 test files and 601 tests pass, ESLint has 0 errors (28 pre-existing warnings), Prettier check passes, production build exits 0, and `npm audit --omit=dev` reports 0 vulnerabilities. Backend task results are checked by the targeted/full pytest commands in Tasks 1-14 and Task 22; live OAuth, database migration, and host deployment checks remain operator-verified boundaries.
