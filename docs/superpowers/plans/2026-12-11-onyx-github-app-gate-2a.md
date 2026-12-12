# ONYX GitHub App Gate (2A) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a server-authoritative GitHub App gate: signed pull-request webhooks create one durable run and one check context, the server scans the exact base commit and the fork-safe PR ref in the background, and the check result is published without re-scanning for duplicates or redeliveries.

**Architecture:** `POST /api/github/webhook` verifies the HMAC signature, deduplicates the delivery, validates the payload, resolves the server-side config, and persists a queued `GateRun` before returning `202`. A background task claims the run, resolves or creates the check run, scans through the existing v1 gate pipeline, then publishes a terminal check result. A natural key `(repository_full_name, head_sha, check_name)` plus `pull_request.updated_at` ordering re-evaluates the same run and check in place. API/CLI callers keep `/api/ci/gate` and the v1 behavior except for idempotency v2 and the `force` permission restriction.

**Tech Stack:** Python 3.13, FastAPI, Pydantic v2, Beanie/MongoDB, httpx, PyJWT with RS256, GitPython, pytest, Ruff.

**Source of truth:** `docs/superpowers/specs/2026-12-11-onyx-github-app-gate-design.md` (approved). Section references below point into that spec.

## Global Constraints

- `GITHUB_APP_ENABLED` defaults to `false`. When false, `/api/github/*` returns `503`; `/api/ci/gate` remains available, with changes limited to idempotency v2 and the `force` permission restriction.
- `GITHUB_WEBHOOK_SECRET` is separate from `WEBHOOK_SECRET`. Unsigned webhooks are never accepted.
- The webhook route must not call the GitHub API. It persists the run and returns `202` inside GitHub's 10-second delivery window.
- A missing required check blocks merge. GitHub does not retry failed deliveries automatically; `error` deliveries and terminal unpublished runs are reprocessed on manual redelivery.
- All new `/api/github` routes are JWT-only. `/api/github` is not added to the API-token allowlist.
- Never persist, return, or log installation tokens, App JWTs, private keys, webhook secrets, request bodies, or GitHub response bodies. Errors carry only a scrubbed GitHub `message`.
- Clone only `GateRun.repository_url` (captured from the project at run creation), never a webhook-supplied URL. Re-verify HTTPS on `GITHUB_HOST` before sending an installation token. Disable redirects.
- One check context per `(canonical lowercase base repository, head SHA, check name)`, enforced by a unique partial index scoped to `trigger="github_app"`.
- Re-evaluation uses the same run, gate ID, and check run. The re-evaluation bound is 2; beyond it the run becomes `ERROR` and the check fails closed.
- The publish claim is 300 seconds. Duplicate-event tasks, redelivery tasks, and multi-worker recovery must never create a second same-name check for the same gate run.
- Check conclusions: `success` (clean), `neutral` (non-blocking findings or scanner errors), `failure` (blocking findings or gate error).
- Webhook rate limit is `300/minute`; config reads/writes `30/minute`; installation sync `5/minute`. Webhook body cap is 5,000,000 bytes.
- `PyJWT[crypto]>=2.8.0` replaces `PyJWT>=2.8.0`.
- Existing API/CLI gate behavior and tests must keep working. API runs use idempotency v2; queued/running API runs are never reset; `force=True` requires `manage_settings`.
- **Do not run any commit or push step in this plan unless the user explicitly authorizes commits.** The commit steps are included for a normal execution workflow only.

---

## File Structure

### New files

| Path | Responsibility |
|---|---|
| `backend/models/github_app.py` | Installation, gate config, webhook delivery, request/response models, check-name and full-name validation. |
| `backend/services/github_app/__init__.py` | Package exports. |
| `backend/services/github_app/client.py` | App JWT, installation token cache, retrying REST helper, GitHub operations, configuration check. |
| `backend/services/github_app/checks.py` | Check payloads, conclusion mapping, summary/annotations, check resolution, publish claim, publishing. |
| `backend/services/github_app/service.py` | Webhook dedupe/event dispatch, config resolution, background evaluation loop, pending re-evaluation. |
| `backend/routes/github_app.py` | Webhook, config, installation routes. |
| `backend/tests/test_github_app_client.py` | App JWT, token cache, retries, payloads. |
| `backend/tests/test_github_webhook.py` | Webhook signatures, dedupe, event matrix, config resolution, background failures. |
| `backend/tests/test_github_gate_config.py` | Config API permissions, derivation, uniqueness, installation sync. |
| `backend/tests/test_gate_github_service.py` | GitHub run creation, re-evaluation, execution claims, clone, checks, publishing. |

### Modified files

| Path | Change |
|---|---|
| `backend/models/gate.py` | Pending evaluation, GitHub fields, indexes, response fields, reset helper. |
| `backend/services/gate/service.py` | Idempotency v2, force restriction, `create_github_run`, conditional re-evaluation, execution claims, installation token/PR-ref clone. |
| `backend/utils/repo_clone.py` | `fetch_ref` validation, fetch, `FETCH_HEAD` checkout. |
| `backend/routes/ci_gate.py` | Permission detail text. |
| `backend/config.py` | GitHub App and recovery settings plus URL/positive validators. |
| `backend/database.py` | Register the three new documents. |
| `backend/app.py` | Register the `/api/github` router. |
| `backend/requirements.txt` | `PyJWT[crypto]`. |
| `backend/.env.example` | App settings and comments. |
| `backend/tests/test_gate_models.py` | New model fields and validators. |
| `backend/tests/test_gate_service.py` | Idempotency v2, force restriction, execution claims. |
| `backend/tests/test_gate_compat.py` | `fetch_ref` validation and fetch behavior. |
| `backend/tests/test_gate_auth_scopes.py` | `/api/github` rejects API tokens. |
| `backend/tests/test_gate_routes.py` | OpenAPI response fields. |
| `docs/CI_GATE.md`, `docs/API.md`, `docs/ARCHITECTURE.md`, `docs/PROJECT_STATUS.md`, `docs/ROADMAP.md`, `docs/INSTALLATION.md`, `docs/TEAM_GUIDE.md` | Operator, status, and verification documentation. |

---

## Task 1: Models, Settings, and Persistence Registration

**Files:**
- Create: `backend/models/github_app.py`
- Modify: `backend/models/gate.py`
- Modify: `backend/database.py`
- Modify: `backend/config.py`
- Modify: `backend/requirements.txt`
- Modify: `backend/.env.example`
- Test: `backend/tests/test_gate_models.py`

**Interfaces:**
- Produces: `GitHubInstallation`, `GitHubGateConfig`, `GitHubWebhookDelivery`, `GitHubGateConfigRequest`, `GitHubGateConfigResponse`, `GitHubInstallationResponse`, `normalize_full_name(value)`, `validate_check_name(value)`.
- Produces: `GitHubPendingEvaluation`, `cleared_result_fields()`, new `GateRun`/`GateResponse` fields.
- Produces settings: `github_app_enabled`, `github_app_id`, `github_app_private_key`, `github_webhook_secret`, `github_api_url`, `github_host`, `github_webhook_max_bytes`, `gate_stale_run_seconds`, `gate_recovery_interval_seconds`.

- [ ] **Step 1: Write the failing model tests**

Add to `backend/tests/test_gate_models.py`:

```python
from models.gate import GitHubPendingEvaluation
from models.github_app import (
    GitHubGateConfig,
    GitHubGateConfigRequest,
)


class TestGitHubGateModels:
    def test_check_name_is_trimmed_bounded_and_control_free(self):
        request = GitHubGateConfigRequest(
            installation_id=1, check_name="  ONYX Security Gate  "
        )
        assert request.check_name == "ONYX Security Gate"

        with pytest.raises(ValidationError):
            GitHubGateConfigRequest(installation_id=1, check_name="")
        with pytest.raises(ValidationError):
            GitHubGateConfigRequest(installation_id=1, check_name="x" * 101)
        with pytest.raises(ValidationError):
            GitHubGateConfigRequest(installation_id=1, check_name="bad\nname")

    def test_repository_full_name_is_canonical_lowercase(self):
        request = GitHubGateConfigRequest(
            installation_id=1, repository_full_name="Acme/App"
        )
        assert request.repository_full_name == "acme/app"

        with pytest.raises(ValidationError):
            GitHubGateConfigRequest(
                installation_id=1, repository_full_name="not-a-full-name"
            )

    def test_gate_run_github_fields_have_api_defaults(self):
        run = GateRun.model_construct(
            gate_id="gate-1",
            project_id="project-1",
            repository_url="https://github.com/acme/app",
            base_sha=SHA_A,
            head_sha=SHA_B,
            policy_hash="policy-hash",
            idempotency_key="key",
            created_by="user-1",
        )
        assert run.trigger == "api"
        assert run.policy_source == "request"
        assert run.idempotency_version == 1
        assert run.github_installation_id is None
        assert run.github_pending is None
        assert run.github_reevaluation_count == 0
        assert run.execution_token is None
        assert run.github_publish_token is None

    def test_response_maps_github_fields(self):
        run = GateRun.model_construct(
            gate_id="gate-1",
            project_id="project-1",
            repository_url="https://github.com/acme/app",
            base_sha=SHA_A,
            head_sha=SHA_B,
            policy_hash="policy-hash",
            idempotency_key="key",
            created_by="user-1",
            trigger="github_app",
            policy_source="server",
            github_pr_number=7,
            github_check_run_id=99,
        )
        response = run.to_response()
        assert response.trigger == "github_app"
        assert response.policy_source == "server"
        assert response.github_pr_number == 7
        assert response.github_check_run_id == 99

    def test_pending_evaluation_round_trips(self):
        from models.gate import GatePolicy

        pending = GitHubPendingEvaluation(
            base_sha=SHA_A,
            policy=GatePolicy(),
            installation_id=1,
            pr_number=7,
            event_at=utc_now(),
        )
        assert pending.base_sha == SHA_A
        assert pending.policy.fail_on_new

    def test_settings_reject_an_insecure_github_api_url(self):
        from config import Settings

        with pytest.raises(ValidationError):
            Settings(
                mongodb_uri="mongodb://localhost/test",
                secret_key="x" * 32,
                github_api_url="http://api.github.com",
            )
```

Add the import next to the existing imports in `test_gate_models.py`:

```python
from utils.datetime_utils import utc_now
```

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_models.py -v
```

Expected: FAIL with `ImportError` for `models.github_app`, or `AttributeError` for the new `GateRun` fields.

- [ ] **Step 3: Create `backend/models/github_app.py`**

```python
"""Models for the GitHub App gate integration."""
from datetime import datetime
from typing import Optional

from beanie import Document
from pydantic import BaseModel, Field, field_validator
from pymongo import IndexModel

from models.gate import GatePolicy
from utils.datetime_utils import utc_now

DELIVERY_TTL_SECONDS = 7 * 24 * 60 * 60


def validate_check_name(value: str) -> str:
    """Return a normalized check name or raise ``ValueError``."""
    value = (value or "").strip()
    if not 1 <= len(value) <= 100:
        raise ValueError("Check name must be between 1 and 100 characters")
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError("Check name must not contain control characters")
    return value


def normalize_full_name(value: str) -> str:
    """Return a canonical lowercase ``owner/repo`` value."""
    value = (value or "").strip()
    if value.count("/") != 1:
        raise ValueError("Repository full name must be owner/repo")
    owner, repository = value.split("/", 1)
    if (
        not owner
        or not repository
        or any(char.isspace() for char in value)
        or owner in (".", "..")
        or repository in (".", "..")
    ):
        raise ValueError("Repository full name must be owner/repo")
    return f"{owner.lower()}/{repository.lower()}"


class GitHubInstallation(Document):
    """Metadata for one GitHub App installation. Tokens are never stored."""

    installation_id: int
    account_login: str
    account_type: str
    repository_selection: str
    suspended_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    class Settings:
        name = "github_installations"
        indexes = [
            IndexModel([("installation_id", 1)], unique=True),
        ]


class GitHubGateConfig(Document):
    """Server-side gate policy and check name for one project repository."""

    project_id: str
    installation_id: int
    repository_full_name: str
    enabled: bool = True
    policy: GatePolicy = Field(default_factory=GatePolicy)
    check_name: str = "ONYX Security Gate"
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("repository_full_name")
    @classmethod
    def _normalize_repository(cls, value: str) -> str:
        return normalize_full_name(value)

    @field_validator("check_name")
    @classmethod
    def _normalize_check_name(cls, value: str) -> str:
        return validate_check_name(value)

    class Settings:
        name = "github_gate_configs"
        indexes = [
            IndexModel([("project_id", 1)], unique=True),
            IndexModel([("repository_full_name", 1)], unique=True),
            IndexModel([("installation_id", 1)]),
        ]


class GitHubWebhookDelivery(Document):
    """Deduplication and audit record for one GitHub delivery."""

    delivery_id: str
    event: str
    action: Optional[str] = None
    status: str
    gate_id: Optional[str] = None
    attempts: int = 1
    received_at: datetime = Field(default_factory=utc_now)

    class Settings:
        name = "github_webhook_deliveries"
        indexes = [
            IndexModel([("delivery_id", 1)], unique=True),
            IndexModel(
                [("received_at", 1)], expireAfterSeconds=DELIVERY_TTL_SECONDS
            ),
        ]


class GitHubGateConfigRequest(BaseModel):
    """Body for PUT /api/github/gate-config/{project_id}."""

    installation_id: int
    repository_full_name: Optional[str] = None
    enabled: bool = True
    policy: GatePolicy = Field(default_factory=GatePolicy)
    check_name: str = "ONYX Security Gate"

    @field_validator("repository_full_name")
    @classmethod
    def _normalize_optional_repository(
        cls, value: Optional[str]
    ) -> Optional[str]:
        if value is None:
            return None
        return normalize_full_name(value)

    @field_validator("check_name")
    @classmethod
    def _normalize_check_name(cls, value: str) -> str:
        return validate_check_name(value)


class GitHubGateConfigResponse(BaseModel):
    project_id: str
    installation_id: int
    repository_full_name: str
    enabled: bool
    policy: GatePolicy
    check_name: str
    updated_at: datetime


class GitHubInstallationResponse(BaseModel):
    installation_id: int
    account_login: str
    account_type: str
    repository_selection: str
    suspended: bool
    updated_at: datetime
```

- [ ] **Step 4: Extend `backend/models/gate.py`**

Add `Dict` is already imported. Add after `GateFinding`:

```python
class GitHubPendingEvaluation(BaseModel):
    """A newer event recorded while a GitHub evaluation is running."""

    base_sha: str
    policy: GatePolicy
    installation_id: int
    pr_number: int
    event_at: datetime
```

Add this helper near the enums:

```python
def cleared_result_fields() -> Dict[str, object]:
    """Fields cleared when a run is reset or superseded before a new scan."""
    return {
        "decision": None,
        "reason": "",
        "new_findings": [],
        "scanner_errors": [],
        "scanners_used": [],
        "changed_files_count": 0,
        "base_findings_count": 0,
        "head_findings_count": 0,
        "ignored_findings_count": 0,
        "started_at": None,
        "completed_at": None,
        "duration_seconds": None,
        "error_message": None,
        "github_check_published_at": None,
        "github_pending": None,
        "github_publish_token": None,
        "github_publish_claimed_at": None,
        "execution_token": None,
    }
```

Add to `GateResponse` after `reused`:

```python
    trigger: str = "api"
    policy_source: str = "request"
    github_pr_number: Optional[int] = None
    github_check_run_id: Optional[int] = None
```

Add to `GateRun` after `error_message`:

```python
    trigger: str = "api"
    policy_source: str = "request"
    idempotency_version: int = 1
    github_installation_id: Optional[int] = None
    github_check_run_id: Optional[int] = None
    github_check_name: Optional[str] = None
    github_check_published_at: Optional[datetime] = None
    github_pr_number: Optional[int] = None
    github_repository_full_name: Optional[str] = None
    github_event_at: Optional[datetime] = None
    github_pending: Optional[GitHubPendingEvaluation] = None
    github_reevaluation_count: int = 0
    execution_token: Optional[str] = None
    github_publish_token: Optional[str] = None
    github_publish_claimed_at: Optional[datetime] = None
```

Replace the `Settings.indexes` list with:

```python
        indexes = [
            IndexModel([("gate_id", 1)], unique=True),
            IndexModel([("idempotency_key", 1)], unique=True),
            IndexModel([("repository_url", 1), ("head_sha", 1)]),
            IndexModel([("created_at", -1)]),
            IndexModel(
                [("github_repository_full_name", 1), ("github_pr_number", 1)]
            ),
            IndexModel(
                [
                    ("github_repository_full_name", 1),
                    ("head_sha", 1),
                    ("github_check_name", 1),
                ],
                unique=True,
                partialFilterExpression={"trigger": "github_app"},
            ),
            IndexModel([("github_check_run_id", 1)]),
            IndexModel(
                [
                    ("trigger", 1),
                    ("github_check_published_at", 1),
                    ("completed_at", 1),
                ]
            ),
            IndexModel([("status", 1), ("created_at", 1)]),
            IndexModel([("status", 1), ("started_at", 1)]),
        ]
```

Add to `to_response()` before `reused=reused`:

```python
            trigger=self.trigger,
            policy_source=self.policy_source,
            github_pr_number=self.github_pr_number,
            github_check_run_id=self.github_check_run_id,
```

- [ ] **Step 5: Register the documents and add settings**

In `backend/database.py`, add the import inside `init_database()`:

```python
        from models.github_app import (
            GitHubGateConfig,
            GitHubInstallation,
            GitHubWebhookDelivery,
        )
```

Add the three classes to the `document_models` list.

In `backend/config.py`, import `field_validator`:

```python
from pydantic import Field, field_validator
```

Add after the PR security gate settings:

```python
    # GitHub App gate (2A)
    github_app_enabled: bool = Field(default=False, env="GITHUB_APP_ENABLED")
    github_app_id: Optional[str] = Field(default=None, env="GITHUB_APP_ID")
    github_app_private_key: Optional[str] = Field(
        default=None, env="GITHUB_APP_PRIVATE_KEY"
    )
    github_webhook_secret: Optional[str] = Field(
        default=None, env="GITHUB_WEBHOOK_SECRET"
    )
    github_api_url: str = Field(
        default="https://api.github.com", env="GITHUB_API_URL"
    )
    github_host: str = Field(default="github.com", env="GITHUB_HOST")
    github_webhook_max_bytes: int = Field(
        default=5_000_000, env="GITHUB_WEBHOOK_MAX_BYTES"
    )
    gate_stale_run_seconds: int = Field(
        default=3600, env="GATE_STALE_RUN_SECONDS"
    )
    gate_recovery_interval_seconds: int = Field(
        default=300, env="GATE_RECOVERY_INTERVAL_SECONDS"
    )

    @field_validator("github_api_url")
    @classmethod
    def _validate_github_api_url(cls, value: str) -> str:
        value = (value or "").strip().rstrip("/")
        if not value.startswith("https://"):
            raise ValueError("GITHUB_API_URL must use https://")
        return value

    @field_validator(
        "github_webhook_max_bytes",
        "gate_stale_run_seconds",
        "gate_recovery_interval_seconds",
    )
    @classmethod
    def _validate_positive_limits(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("GitHub App limits must be positive")
        return value
```

`GATE_STALE_RUN_SECONDS` and `GATE_RECOVERY_INTERVAL_SECONDS` are added now so 2B does not need a settings migration. They are not read in 2A.

In `backend/requirements.txt`, change:

```text
PyJWT>=2.8.0
```

to:

```text
PyJWT[crypto]>=2.8.0
```

Append to `backend/.env.example` after the PR security gate section:

```dotenv
# ------------------------------------------------------------------------------
# 16b. GITHUB APP GATE (2A)
# ------------------------------------------------------------------------------
# Leave disabled until the App is registered and secrets are set. When disabled,
# /api/github/* returns 503 and the /api/ci/gate API/CLI is unchanged.
GITHUB_APP_ENABLED=false
GITHUB_APP_ID=
# PEM private key. Literal \n escapes are accepted.
GITHUB_APP_PRIVATE_KEY=
# Separate from WEBHOOK_SECRET. Unsigned webhook deliveries are rejected.
GITHUB_WEBHOOK_SECRET=
GITHUB_API_URL=https://api.github.com
GITHUB_HOST=github.com
GITHUB_WEBHOOK_MAX_BYTES=5000000
# Used by 2B stale-run reconciliation.
GATE_STALE_RUN_SECONDS=3600
GATE_RECOVERY_INTERVAL_SECONDS=300
```

- [ ] **Step 6: Run the model tests**

Run:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_models.py -v
```

Expected: PASS.

- [ ] **Step 7: Commit**

Only if the user authorized commits:

```powershell
git add backend/models/github_app.py backend/models/gate.py backend/database.py backend/config.py backend/requirements.txt backend/.env.example backend/tests/test_gate_models.py
git commit -m "feat(gate): add GitHub App models and settings"
```

---

## Task 2: GitHub App REST Client

**Files:**
- Create: `backend/services/github_app/__init__.py`
- Create: `backend/services/github_app/client.py`
- Test: `backend/tests/test_github_app_client.py`

**Interfaces:**
- Produces: `GitHubAppError(status_code, safe_message)`, `GitHubAppConfigError`, `GitHubAppClient`, `github_app_client` singleton, `app_is_configured(require_webhook_secret=False)`.
- Produces methods: `build_app_jwt()`, `get_installation_token(installation_id)`, `invalidate_installation_token(installation_id)`, `get_installation(installation_id)`, `list_installations()`, `get_repository(full_name, installation_id)`, `create_check_run(full_name, installation_id, payload)`, `update_check_run(full_name, installation_id, check_run_id, payload)`, `list_check_runs(full_name, installation_id, ref, check_name)`.

- [ ] **Step 1: Write the failing client tests**

Create `backend/tests/test_github_app_client.py`:

```python
"""Tests for the GitHub App REST client."""
import time
from datetime import datetime, timedelta, timezone

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from services.github_app import client as client_module
from services.github_app.client import (
    GitHubAppClient,
    GitHubAppConfigError,
    GitHubAppError,
    app_is_configured,
)


@pytest.fixture(scope="module")
def private_key_pem():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()


@pytest.fixture
def configured(monkeypatch, private_key_pem):
    from config import settings

    monkeypatch.setattr(settings, "github_app_enabled", True)
    monkeypatch.setattr(settings, "github_app_id", "12345")
    monkeypatch.setattr(settings, "github_app_private_key", private_key_pem)
    monkeypatch.setattr(settings, "github_webhook_secret", "secret")
    monkeypatch.setattr(settings, "github_api_url", "https://api.github.com")
    return settings


class FakeResponse:
    def __init__(self, status_code, payload=None, headers=None):
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}
        self.content = b"x" if payload is not None else b""

    def json(self):
        return self._payload


class FakeHTTPClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def request(self, method, url, headers=None, json=None, params=None):
        self.requests.append(
            {
                "method": method,
                "url": url,
                "headers": headers or {},
                "json": json,
                "params": params or {},
            }
        )
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def _client_with(monkeypatch, responses):
    fake = FakeHTTPClient(responses)
    monkeypatch.setattr(client_module, "_http_client", lambda: fake)

    async def no_sleep(_seconds):
        return None

    monkeypatch.setattr(client_module.asyncio, "sleep", no_sleep)
    return GitHubAppClient(), fake


class TestConfiguration:
    def test_requires_the_enable_flag_and_credentials(self, configured, monkeypatch):
        from config import settings

        assert app_is_configured() is True
        assert app_is_configured(require_webhook_secret=True) is True

        monkeypatch.setattr(settings, "github_app_enabled", False)
        assert app_is_configured() is False

        monkeypatch.setattr(settings, "github_app_enabled", True)
        monkeypatch.setattr(settings, "github_app_id", None)
        assert app_is_configured() is False

    def test_webhook_secret_can_be_required_separately(
        self, configured, monkeypatch
    ):
        from config import settings

        monkeypatch.setattr(settings, "github_webhook_secret", None)
        assert app_is_configured() is True
        assert app_is_configured(require_webhook_secret=True) is False


class TestAppJwt:
    def test_claim_window_and_signature(self, configured, private_key_pem):
        client = GitHubAppClient()
        token = client.build_app_jwt()
        claims = jwt.decode(
            token,
            options={"verify_signature": False, "verify_exp": False},
            algorithms=["RS256"],
        )
        assert claims["iss"] == "12345"
        assert claims["exp"] - claims["iat"] == 600
        assert claims["exp"] <= int(time.time()) + 540

    def test_missing_key_raises_a_safe_config_error(self, monkeypatch):
        from config import settings

        monkeypatch.setattr(settings, "github_app_id", None)
        monkeypatch.setattr(settings, "github_app_private_key", None)
        with pytest.raises(GitHubAppConfigError):
            GitHubAppClient().build_app_jwt()

    def test_literal_newline_escapes_are_normalized(self, configured, monkeypatch):
        from config import settings

        monkeypatch.setattr(
            settings,
            "github_app_private_key",
            settings.github_app_private_key.replace("\n", "\\n"),
        )
        assert GitHubAppClient().build_app_jwt().count(".") == 2


class TestInstallationTokens:
    async def test_token_cache_hit_avoids_a_second_exchange(self, configured, monkeypatch):
        expires = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat().replace("+00:00", "Z")
        client, fake = _client_with(
            monkeypatch, [FakeResponse(201, {"token": "tok", "expires_at": expires})]
        )
        assert await client.get_installation_token(7) == "tok"
        assert await client.get_installation_token(7) == "tok"
        assert len(fake.requests) == 1

    async def test_expired_token_is_refreshed(self, configured, monkeypatch):
        expires = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat().replace("+00:00", "Z")
        client, fake = _client_with(
            monkeypatch,
            [
                FakeResponse(201, {"token": "old", "expires_at": expires}),
                FakeResponse(201, {"token": "new", "expires_at": expires}),
            ],
        )
        await client.get_installation_token(7)
        client._token_cache[7] = ("old", time.time() - 1)
        assert await client.get_installation_token(7) == "new"
        assert len(fake.requests) == 2

    async def test_concurrent_callers_exchange_once(self, configured, monkeypatch):
        import asyncio

        expires = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat().replace("+00:00", "Z")
        client, fake = _client_with(
            monkeypatch, [FakeResponse(201, {"token": "tok", "expires_at": expires})]
        )
        results = await asyncio.gather(
            client.get_installation_token(7), client.get_installation_token(7)
        )
        assert results == ["tok", "tok"]
        assert len(fake.requests) == 1

    async def test_404_exchange_invalidates_the_cache(self, configured, monkeypatch):
        client, _ = _client_with(monkeypatch, [FakeResponse(404, {"message": "Not Found"})])
        client._token_cache[7] = ("cached", time.time() - 1)
        with pytest.raises(GitHubAppError) as exc:
            await client.get_installation_token(7)
        assert exc.value.status_code == 404
        assert 7 not in client._token_cache

    async def test_invalidate_installation_token(self, configured):
        client = GitHubAppClient()
        client._token_cache[7] = ("tok", time.time() + 3600)
        client.invalidate_installation_token(7)
        assert 7 not in client._token_cache


class TestRestHelper:
    async def test_retries_5xx_and_429_then_succeeds(self, configured, monkeypatch):
        client, fake = _client_with(
            monkeypatch,
            [
                FakeResponse(500, {"message": "boom"}),
                FakeResponse(429, {"message": "slow"}, {"retry-after": "0"}),
                FakeResponse(200, {"ok": True}),
            ],
        )
        assert await client._request("GET", "/x", token="t") == {"ok": True}
        assert len(fake.requests) == 3

    async def test_does_not_retry_400(self, configured, monkeypatch):
        client, fake = _client_with(monkeypatch, [FakeResponse(400, {"message": "bad"})])
        with pytest.raises(GitHubAppError) as exc:
            await client._request("POST", "/x", token="t", json={})
        assert exc.value.status_code == 400
        assert len(fake.requests) == 1

    async def test_403_authorization_is_not_retried(self, configured, monkeypatch):
        client, fake = _client_with(
            monkeypatch, [FakeResponse(403, {"message": "forbidden"})]
        )
        with pytest.raises(GitHubAppError):
            await client._request("GET", "/x", token="t")
        assert len(fake.requests) == 1

    async def test_403_rate_limit_is_retried(self, configured, monkeypatch):
        client, fake = _client_with(
            monkeypatch,
            [
                FakeResponse(403, {"message": "rate"}, {"x-ratelimit-remaining": "0"}),
                FakeResponse(200, {"ok": True}),
            ],
        )
        assert await client._request("GET", "/x", token="t") == {"ok": True}
        assert len(fake.requests) == 2

    async def test_transport_error_is_retried(self, configured, monkeypatch):
        client, fake = _client_with(
            monkeypatch,
            [httpx.ConnectError("boom"), FakeResponse(200, {"ok": True})],
        )
        assert await client._request("GET", "/x", token="t") == {"ok": True}
        assert len(fake.requests) == 2

    async def test_safe_message_never_contains_headers_or_bodies(self, configured, monkeypatch):
        client, _ = _client_with(
            monkeypatch,
            [FakeResponse(400, {"message": "token ghp_abcdefghijklmnop should not leak"})],
        )
        with pytest.raises(GitHubAppError) as exc:
            await client._request("GET", "/x", token="installation-token")
        assert "installation-token" not in str(exc.value)
        assert "ghp_abcdefghijklmnop" not in str(exc.value)


class TestOperations:
    async def test_list_installations_paginates(self, configured, monkeypatch):
        first = [{"id": i} for i in range(100)]
        second = [{"id": 100}]
        client, fake = _client_with(
            monkeypatch, [FakeResponse(200, first), FakeResponse(200, second)]
        )
        items = await client.list_installations()
        assert len(items) == 101
        assert fake.requests[1]["params"]["page"] == 2

    async def test_list_check_runs_stops_before_the_page_cap(self, configured, monkeypatch):
        client, _ = _client_with(
            monkeypatch, [FakeResponse(200, {"check_runs": []})]
        )
        assert await client.list_check_runs("acme/app", 7, "a" * 40, "ONYX") == []

    async def test_check_run_payloads_are_forwarded(self, configured, monkeypatch):
        expires = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat().replace("+00:00", "Z")
        client, fake = _client_with(
            monkeypatch,
            [
                FakeResponse(201, {"token": "tok", "expires_at": expires}),
                FakeResponse(201, {"id": 1}),
                FakeResponse(200, {"id": 1}),
            ],
        )
        await client.create_check_run("acme/app", 7, {"name": "ONYX"})
        await client.update_check_run("acme/app", 7, 1, {"status": "completed"})
        assert fake.requests[1]["url"].endswith("/repos/acme/app/check-runs")
        assert fake.requests[1]["json"] == {"name": "ONYX"}
        assert fake.requests[2]["method"] == "PATCH"
        assert fake.requests[2]["url"].endswith("/repos/acme/app/check-runs/1")
        assert fake.requests[2]["json"] == {"status": "completed"}
```

The `request` fake must return the token exchange payload first, including `expires_at`. `get_installation_token` caches the token, so the create and update calls reuse it and consume only the two operation responses after the exchange.

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_github_app_client.py -v
```

Expected: FAIL with `ModuleNotFoundError: services.github_app`.

- [ ] **Step 3: Create `backend/services/github_app/__init__.py`**

```python
"""GitHub App gate integration."""
from services.github_app.client import (
    GitHubAppClient,
    GitHubAppConfigError,
    GitHubAppError,
    app_is_configured,
    github_app_client,
)

__all__ = [
    "GitHubAppClient",
    "GitHubAppConfigError",
    "GitHubAppError",
    "app_is_configured",
    "github_app_client",
]
```

- [ ] **Step 4: Create `backend/services/github_app/client.py`**

```python
"""Minimal GitHub App REST client for the ONYX gate."""
import asyncio
import email.utils
import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx
import jwt

from config import settings
from utils.scrub import scrub_text

logger = logging.getLogger(__name__)

_API_ACCEPT = "application/vnd.github+json"
_API_VERSION = "2022-11-28"
_MAX_RETRIES = 3
_MAX_RETRY_SECONDS = 5.0


class GitHubAppError(Exception):
    """A safe, user-facing GitHub App failure."""

    def __init__(
        self, status_code: Optional[int] = None, safe_message: str = "GitHub App request failed"
    ):
        self.status_code = status_code
        self.safe_message = safe_message
        super().__init__(safe_message)


class GitHubAppConfigError(GitHubAppError):
    """The App is not configured or its private key is invalid."""

    def __init__(self, message: str):
        super().__init__(None, message)


def app_is_configured(*, require_webhook_secret: bool = False) -> bool:
    configured = bool(
        settings.github_app_enabled
        and settings.github_app_id
        and settings.github_app_private_key
    )
    if require_webhook_secret:
        configured = configured and bool(settings.github_webhook_secret)
    return configured


def _normalize_private_key(value: str) -> str:
    return value.replace("\\n", "\n").strip()


def _api_url() -> str:
    return settings.github_api_url.rstrip("/")


def _http_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=10.0, follow_redirects=False)


def _safe_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except Exception:
        payload = None
    message = payload.get("message") if isinstance(payload, dict) else None
    if not isinstance(message, str) or not message:
        message = f"GitHub API request failed with status {response.status_code}"
    return scrub_text(message, limit=300) or "GitHub API request failed"


def _is_rate_limited(response: httpx.Response) -> bool:
    return (
        response.headers.get("retry-after") is not None
        or response.headers.get("x-ratelimit-remaining") == "0"
    )


def _retry_after_seconds(response: httpx.Response) -> Optional[float]:
    value = response.headers.get("retry-after")
    if not value:
        return None
    try:
        return min(max(float(value), 0.0), _MAX_RETRY_SECONDS)
    except ValueError:
        try:
            when = email.utils.parsedate_to_datetime(value)
        except (TypeError, ValueError):
            return None
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        delay = (when - datetime.now(timezone.utc)).total_seconds()
        return min(max(delay, 0.0), _MAX_RETRY_SECONDS)


class GitHubAppClient:
    """Small client with an in-memory installation token cache."""

    def __init__(self):
        self._token_cache: Dict[int, tuple[str, float]] = {}
        self._token_lock = asyncio.Lock()

    def build_app_jwt(self) -> str:
        if not settings.github_app_id or not settings.github_app_private_key:
            raise GitHubAppConfigError("GitHub App is not configured")
        private_key = _normalize_private_key(settings.github_app_private_key)
        now = int(time.time())
        claims = {
            "iat": now - 60,
            "exp": now + 540,
            "iss": str(settings.github_app_id),
        }
        try:
            return jwt.encode(claims, private_key, algorithm="RS256")
        except Exception as exc:
            logger.error("GitHub App JWT signing failed: %s", type(exc).__name__)
            raise GitHubAppConfigError("GitHub App private key is invalid") from None

    def invalidate_installation_token(self, installation_id: int) -> None:
        self._token_cache.pop(int(installation_id), None)

    async def get_installation_token(self, installation_id: int) -> str:
        key = int(installation_id)
        cached = self._token_cache.get(key)
        if cached and cached[1] - time.time() > 60:
            return cached[0]

        async with self._token_lock:
            cached = self._token_cache.get(key)
            if cached and cached[1] - time.time() > 60:
                return cached[0]

            app_jwt = self.build_app_jwt()
            try:
                data = await self._request(
                    "POST",
                    f"/app/installations/{key}/access_tokens",
                    token=app_jwt,
                )
            except GitHubAppError as exc:
                if exc.status_code in (401, 403, 404):
                    self.invalidate_installation_token(key)
                raise

            token = data.get("token") if isinstance(data, dict) else None
            expires_at = data.get("expires_at") if isinstance(data, dict) else None
            if not isinstance(token, str) or not token or not isinstance(expires_at, str):
                raise GitHubAppError(None, "GitHub App token response was invalid")
            try:
                expires = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
            except ValueError:
                raise GitHubAppError(None, "GitHub App token expiry was invalid") from None
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
            self._token_cache[key] = (token, expires.timestamp())
            return token

    async def _request(
        self,
        method: str,
        path: str,
        *,
        token: str,
        json: Optional[dict] = None,
        params: Optional[dict] = None,
    ) -> Any:
        url = path if path.startswith("http") else f"{_api_url()}{path}"
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": _API_ACCEPT,
            "X-GitHub-Api-Version": _API_VERSION,
            "User-Agent": "onyx-security-gate",
        }
        last_error: Optional[GitHubAppError] = None

        for attempt in range(1, _MAX_RETRIES + 1):
            try:
                async with _http_client() as http:
                    response = await http.request(
                        method, url, headers=headers, json=json, params=params
                    )
            except httpx.TransportError:
                last_error = GitHubAppError(None, "GitHub API is unreachable")
                if attempt == _MAX_RETRIES:
                    break
                await asyncio.sleep(min(2 ** (attempt - 1), _MAX_RETRY_SECONDS))
                continue

            if 200 <= response.status_code < 300:
                if not response.content:
                    return {}
                try:
                    return response.json()
                except ValueError:
                    raise GitHubAppError(
                        response.status_code, "GitHub API returned invalid JSON"
                    ) from None

            retryable = (
                response.status_code == 429
                or response.status_code >= 500
                or (
                    response.status_code == 403
                    and _is_rate_limited(response)
                )
            )
            if not retryable:
                raise GitHubAppError(
                    response.status_code, _safe_message(response)
                )

            last_error = GitHubAppError(
                response.status_code, _safe_message(response)
            )
            if attempt == _MAX_RETRIES:
                break
            delay = _retry_after_seconds(response)
            if delay is None:
                delay = min(2 ** (attempt - 1), _MAX_RETRY_SECONDS)
            await asyncio.sleep(delay)

        raise last_error or GitHubAppError(None, "GitHub API request failed")

    async def _installation_request(
        self,
        method: str,
        path: str,
        installation_id: int,
        *,
        json: Optional[dict] = None,
        params: Optional[dict] = None,
    ) -> Any:
        token = await self.get_installation_token(installation_id)
        try:
            return await self._request(
                method, path, token=token, json=json, params=params
            )
        except GitHubAppError as exc:
            if exc.status_code != 401:
                raise
            self.invalidate_installation_token(installation_id)
            token = await self.get_installation_token(installation_id)
            return await self._request(
                method, path, token=token, json=json, params=params
            )

    async def get_installation(self, installation_id: int) -> Dict[str, Any]:
        return await self._request(
            "GET",
            f"/app/installations/{int(installation_id)}",
            token=self.build_app_jwt(),
        )

    async def list_installations(self) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        for page in range(1, 11):
            data = await self._request(
                "GET",
                "/app/installations",
                token=self.build_app_jwt(),
                params={"per_page": 100, "page": page},
            )
            if not isinstance(data, list):
                raise GitHubAppError(None, "GitHub App returned an invalid installation list")
            results.extend(item for item in data if isinstance(item, dict))
            if len(data) < 100:
                return results
        raise GitHubAppError(None, "GitHub App installation listing exceeded the page limit")

    async def get_repository(
        self, full_name: str, installation_id: int
    ) -> Dict[str, Any]:
        return await self._installation_request(
            "GET", f"/repos/{full_name}", installation_id
        )

    async def create_check_run(
        self, full_name: str, installation_id: int, payload: dict
    ) -> Dict[str, Any]:
        return await self._installation_request(
            "POST",
            f"/repos/{full_name}/check-runs",
            installation_id,
            json=payload,
        )

    async def update_check_run(
        self,
        full_name: str,
        installation_id: int,
        check_run_id: int,
        payload: dict,
    ) -> Dict[str, Any]:
        return await self._installation_request(
            "PATCH",
            f"/repos/{full_name}/check-runs/{int(check_run_id)}",
            installation_id,
            json=payload,
        )

    async def list_check_runs(
        self,
        full_name: str,
        installation_id: int,
        ref: str,
        check_name: str,
    ) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        for page in range(1, 6):
            data = await self._installation_request(
                "GET",
                f"/repos/{full_name}/commits/{ref}/check-runs",
                installation_id,
                params={
                    "per_page": 100,
                    "filter": "all",
                    "check_name": check_name,
                    "page": page,
                },
            )
            items = data.get("check_runs") if isinstance(data, dict) else None
            if not isinstance(items, list):
                raise GitHubAppError(None, "GitHub returned an invalid check-run list")
            results.extend(item for item in items if isinstance(item, dict))
            if len(items) < 100:
                return results
        raise GitHubAppError(None, "GitHub check-run listing exceeded the page limit")


github_app_client = GitHubAppClient()
```

- [ ] **Step 5: Run the client tests**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_github_app_client.py -v
```

Expected: PASS. If `list_installations` returns `{"items": ...}` from a fake, the test fake must return a JSON list; GitHub returns a list for this endpoint.

- [ ] **Step 6: Commit**

Only if authorized:

```powershell
git add backend/services/github_app/__init__.py backend/services/github_app/client.py backend/tests/test_github_app_client.py
git commit -m "feat(gate): add GitHub App REST client"
```

---

## Task 3: Check-Run Payloads, Resolution, and Publishing

**Files:**
- Create: `backend/services/github_app/checks.py`
- Test: `backend/tests/test_gate_github_service.py`

**Interfaces:**
- Consumes: `github_app_client`, `GitHubAppError`, `GateRun`, `GateDecision`, `GateStatus`, `SeverityLevel`.
- Produces: `CheckContextCollision`, `conclusion_for_run(run)`, `title_for_run(run)`, `render_summary(run)`, `build_annotations(run)`, `build_check_output(run)`, `start_or_reopen_check(run) -> int`, `publish_check_result(run) -> None`.

- [ ] **Step 1: Write the failing check/publish tests**

Create `backend/tests/test_gate_github_service.py` with these initial tests. Later tasks append to this file.

```python
"""Tests for GitHub gate run creation, checks, execution, and publishing."""
from unittest.mock import AsyncMock

import pytest

from models.base import SeverityLevel
from models.gate import (
    GateDecision,
    GateFinding,
    GatePolicy,
    GateRun,
    GateStatus,
)
from services.github_app import checks
from services.github_app.client import GitHubAppError
from utils.datetime_utils import utc_now

SHA_A = "a" * 40
SHA_B = "b" * 40


def _finding(
    severity=SeverityLevel.CRITICAL,
    file="src/app.py",
    rule_id="R1",
    title="Test finding",
):
    return GateFinding(
        rule_id=rule_id,
        title=title,
        description="Description",
        severity=severity,
        source="semgrep",
        file=file,
        line=3,
    )


def _run(**overrides):
    values = {
        "gate_id": "gate-1",
        "project_id": "project-1",
        "repository_url": "https://github.com/acme/app",
        "base_sha": SHA_A,
        "head_sha": SHA_B,
        "policy_hash": "policy-hash",
        "idempotency_key": "key",
        "created_by": "system:github-app",
        "trigger": "github_app",
        "policy_source": "server",
        "idempotency_version": 2,
        "github_installation_id": 7,
        "github_pr_number": 3,
        "github_repository_full_name": "acme/app",
        "github_check_name": "ONYX Security Gate",
        "github_event_at": utc_now(),
        "completed_at": utc_now(),
    }
    values.update(overrides)
    return GateRun.model_construct(**values)


def _run_doc(**overrides):
    run = _run(**overrides)
    return run.model_dump(mode="python")


class FakeGitHubClient:
    def __init__(self):
        self.updated = []
        self.created = []
        self.listed = []
        self.update_errors = []

    async def update_check_run(self, full_name, installation_id, check_id, payload):
        if self.update_errors:
            error = self.update_errors.pop(0)
            if error is not None:
                raise error
        self.updated.append((check_id, payload))
        return {"id": check_id}

    async def create_check_run(self, full_name, installation_id, payload):
        self.created.append(payload)
        return {"id": 55}

    async def list_check_runs(self, full_name, installation_id, ref, check_name):
        return list(self.listed)


class FakeCollection:
    def __init__(self, results=None):
        self.results = list(results or [])
        self.calls = []

    async def find_one_and_update(self, filter_doc, update_doc, return_document=None):
        self.calls.append((filter_doc, update_doc))
        if not self.results:
            return None
        return self.results.pop(0)


@pytest.fixture
def fake_client(monkeypatch):
    client = FakeGitHubClient()
    monkeypatch.setattr(checks, "github_app_client", client)
    return client


@pytest.fixture
def fake_collection(monkeypatch):
    collection = FakeCollection()
    monkeypatch.setattr(
        GateRun, "get_motor_collection", classmethod(lambda cls: collection)
    )
    return collection


class TestConclusionAndRendering:
    @pytest.mark.parametrize(
        ("status", "decision", "findings", "errors", "expected"),
        [
            (GateStatus.PASSED, GateDecision.PASS, [], [], "success"),
            (GateStatus.PASSED, GateDecision.PASS, [_finding(SeverityLevel.MEDIUM)], [], "neutral"),
            (GateStatus.PASSED, GateDecision.PASS, [], ["scanner failed"], "neutral"),
            (GateStatus.FAILED, GateDecision.FAIL, [_finding()], [], "failure"),
            (GateStatus.ERROR, GateDecision.ERROR, [], ["boom"], "failure"),
        ],
    )
    def test_conclusion_mapping(self, status, decision, findings, errors, expected):
        run = _run(status=status, decision=decision, new_findings=findings, scanner_errors=errors)
        assert checks.conclusion_for_run(run) == expected

    def test_summary_escapes_html_and_markdown(self):
        run = _run(
            status=GateStatus.FAILED,
            decision=GateDecision.FAIL,
            new_findings=[_finding()],
            scanner_errors=["<script>*bold*</script>"],
            scanners_used=["semgrep"],
            changed_files_count=2,
            base_findings_count=3,
            head_findings_count=4,
            ignored_findings_count=1,
        )
        summary = checks.render_summary(run)
        assert "<script>" not in summary
        assert "&lt;script&gt;" in summary
        assert "\\*bold\\*" in summary
        assert "Gate ID: `gate-1`" in summary

    def test_annotations_skip_unsafe_paths_and_cap(self):
        run = _run(
            status=GateStatus.FAILED,
            decision=GateDecision.FAIL,
            new_findings=[
                _finding(file="/etc/passwd"),
                _finding(file="../escape.py"),
                _finding(file="src\\windows.py"),
                _finding(file="src/ok.py"),
            ],
        )
        annotations = checks.build_annotations(run)
        assert [item["path"] for item in annotations] == ["src/ok.py"]
        assert annotations[0]["start_line"] == 3
        assert annotations[0]["annotation_level"] == "failure"

    def test_annotations_are_limited_to_fifty(self):
        run = _run(
            status=GateStatus.FAILED,
            decision=GateDecision.FAIL,
            new_findings=[_finding(file=f"src/{index}.py") for index in range(60)],
        )
        assert len(checks.build_annotations(run)) == 50
        assert "Showing first 50 of 60" in checks.build_check_output(run)["summary"]


class TestCheckResolution:
    async def test_reopens_the_stored_check_id(self, fake_client):
        run = _run(github_check_run_id=11)
        assert await checks.start_or_reopen_check(run) == 11
        assert fake_client.updated[0][0] == 11
        assert fake_client.updated[0][1]["status"] == "in_progress"

    async def test_404_falls_back_to_external_id(self, fake_client):
        fake_client.update_errors = [GitHubAppError(404, "Not Found")]
        fake_client.listed = [{"id": 22, "external_id": "gate-1"}]
        run = _run(github_check_run_id=11)
        assert await checks.start_or_reopen_check(run) == 22
        assert [call[0] for call in fake_client.updated] == [22]

    async def test_missing_check_is_created(self, fake_client):
        fake_client.listed = []
        run = _run()
        assert await checks.start_or_reopen_check(run) == 55
        assert fake_client.created[0]["external_id"] == "gate-1"
        assert fake_client.created[0]["status"] == "in_progress"

    async def test_foreign_same_name_check_is_not_adopted(self, fake_client):
        fake_client.listed = [{"id": 99, "external_id": "other-gate"}]
        with pytest.raises(checks.CheckContextCollision):
            await checks.start_or_reopen_check(_run())
        assert fake_client.created == []

    async def test_all_duplicate_external_ids_are_reopened(self, fake_client):
        fake_client.listed = [
            {"id": 22, "external_id": "gate-1"},
            {"id": 23, "external_id": "gate-1"},
        ]
        assert await checks.start_or_reopen_check(_run()) == 22
        assert [call[0] for call in fake_client.updated] == [22, 23]


class TestPublishing:
    async def test_claim_denial_does_nothing(self, fake_client, fake_collection):
        await checks.publish_check_result(_run(status=GateStatus.PASSED, decision=GateDecision.PASS))
        assert fake_client.updated == []
        assert fake_collection.calls[0][0]["trigger"] == "github_app"

    async def test_completes_the_existing_check_and_sets_the_marker(
        self, fake_client, fake_collection
    ):
        fake_collection.results = [_run_doc(github_check_run_id=11), None]
        run = _run(status=GateStatus.PASSED, decision=GateDecision.PASS)

        await checks.publish_check_result(run)

        assert fake_client.updated[0][0] == 11
        assert fake_client.updated[0][1]["status"] == "completed"
        assert fake_client.updated[0][1]["conclusion"] == "success"
        final_filter, final_update = fake_collection.calls[-1]
        assert final_filter["gate_id"] == "gate-1"
        assert "github_publish_token" in final_filter
        assert final_update["$set"]["github_check_run_id"] == 11
        assert "github_check_published_at" in final_update["$set"]

    async def test_missing_check_is_created_completed(
        self, fake_client, fake_collection
    ):
        fake_collection.results = [_run_doc(github_check_run_id=None), None]
        fake_client.listed = []
        run = _run(status=GateStatus.PASSED, decision=GateDecision.PASS)

        await checks.publish_check_result(run)

        assert fake_client.created[0]["status"] == "completed"
        assert fake_client.created[0]["conclusion"] == "success"

    async def test_foreign_collision_marks_the_run_error(
        self, fake_client, fake_collection
    ):
        fake_collection.results = [_run_doc(github_check_run_id=None), None]
        fake_client.listed = [{"id": 99, "external_id": "other"}]
        run = _run(status=GateStatus.PASSED, decision=GateDecision.PASS)

        await checks.publish_check_result(run)

        assert fake_client.created == []
        assert fake_collection.calls[-1][1]["$set"]["status"] == "error"
        assert "github_check_published_at" not in fake_collection.calls[-1][1]["$set"] or fake_collection.calls[-1][1]["$set"]["github_check_published_at"] is None

    async def test_422_retries_without_annotations(
        self, fake_client, fake_collection
    ):
        fake_collection.results = [_run_doc(github_check_run_id=11), None]
        fake_client.update_errors = [GitHubAppError(422, "Validation Failed"), None]
        run = _run(
            status=GateStatus.FAILED,
            decision=GateDecision.FAIL,
            new_findings=[_finding(file="src/app.py")],
        )

        await checks.publish_check_result(run)

        assert len(fake_client.updated) == 1
        assert fake_client.updated[0][1]["output"]["annotations"] == []
        assert fake_client.updated[0][1]["conclusion"] == "failure"

    async def test_publish_failure_clears_the_claim(
        self, fake_client, fake_collection
    ):
        fake_collection.results = [_run_doc(github_check_run_id=11), None]
        fake_client.update_errors = [GitHubAppError(500, "boom")]
        run = _run(status=GateStatus.PASSED, decision=GateDecision.PASS)

        await checks.publish_check_result(run)

        assert fake_collection.calls[-1][1]["$set"]["github_publish_token"] is None
        assert fake_collection.calls[-1][1]["$set"]["github_publish_claimed_at"] is None
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_github_service.py -v
```

Expected: FAIL with `ImportError` for `services.github_app.checks`.

- [ ] **Step 3: Create `backend/services/github_app/checks.py`**

```python
"""GitHub check-run rendering, resolution, and serialized publishing."""
import logging
import uuid
from datetime import timedelta
from typing import Any, Dict, List, Optional

from pymongo import ReturnDocument

from models.base import SeverityLevel
from models.gate import GateDecision, GateRun, GateStatus
from services.github_app.client import GitHubAppError, github_app_client
from utils.datetime_utils import ensure_utc, utc_now
from utils.scrub import scrub_text

logger = logging.getLogger(__name__)

TERMINAL_STATUSES = (GateStatus.PASSED, GateStatus.FAILED, GateStatus.ERROR)
TERMINAL_VALUES = tuple(status.value for status in TERMINAL_STATUSES)
PUBLISH_CLAIM_SECONDS = 300
MAX_ANNOTATIONS = 50
MAX_SUMMARY_CHARS = 60_000
_START_OUTPUT = {
    "title": "ONYX Security Gate is running",
    "summary": "Scanning the pull request for new critical/high findings.",
}
_REOPEN_OUTPUT = {
    "title": "ONYX Security Gate is running",
    "summary": "Re-running the security gate.",
}


class CheckContextCollision(GitHubAppError):
    """A same-name check belongs to another GitHub App."""

    def __init__(self):
        super().__init__(
            409,
            "A check run with this name belongs to another GitHub App",
        )


def _run_from_doc(document: Optional[dict]) -> Optional[GateRun]:
    if document is None:
        return None
    return GateRun.model_validate(document)


def _escape_markdown(value: str, limit: int = 1_000) -> str:
    text = (value or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = "".join(
        char for char in text if char in "\n\t" or ord(char) >= 32
    )
    controls = set("\\`*_{}[]()#+-.!|~")
    escaped = "".join(f"\\{char}" if char in controls else char for char in text)
    return escaped[:limit]


def _safe_plain(value: str, limit: int) -> str:
    text = "".join(
        char for char in (value or "") if char in "\n\t" or ord(char) >= 32
    )
    return text.strip()[:limit]


def _safe_path(path: str) -> Optional[str]:
    value = (path or "").strip()
    if not value or "\\" in value or value.startswith("/"):
        return None
    if len(value) > 1 and value[1] == ":":
        return None
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None
    return value


def _severity(finding) -> SeverityLevel:
    try:
        return SeverityLevel(finding.severity)
    except ValueError:
        return SeverityLevel.INFO


def _annotation_level(severity: SeverityLevel) -> str:
    if severity in (SeverityLevel.CRITICAL, SeverityLevel.HIGH):
        return "failure"
    if severity == SeverityLevel.MEDIUM:
        return "warning"
    return "notice"


def _blocking_count(run: GateRun) -> int:
    failing = set(run.policy.fail_on_new)
    return sum(1 for finding in run.new_findings if _severity(finding) in failing)


def conclusion_for_run(run: GateRun) -> str:
    if run.status == GateStatus.ERROR or run.decision == GateDecision.ERROR:
        return "failure"
    if run.decision == GateDecision.FAIL:
        return "failure"
    if not run.new_findings and not run.scanner_errors:
        return "success"
    return "neutral"


def title_for_run(run: GateRun) -> str:
    if run.status == GateStatus.ERROR or run.decision == GateDecision.ERROR:
        return "ONYX gate could not complete"
    blocking = _blocking_count(run)
    if run.decision == GateDecision.FAIL or blocking:
        return f"{blocking} new blocking finding{'s' if blocking != 1 else ''}"
    if run.new_findings:
        count = len(run.new_findings)
        return f"{count} non-blocking finding{'s' if count != 1 else ''}"
    if run.scanner_errors:
        count = len(run.scanner_errors)
        return f"{count} scanner error{'s' if count != 1 else ''}"
    return "No new findings"


def render_summary(run: GateRun) -> str:
    label = (run.decision.value if run.decision else run.status.value).upper()
    counts = run.new_findings_by_severity()
    blocking = _blocking_count(run)
    detail = ", ".join(
        f"{severity.value}: {counts.get(severity.value, 0)}"
        for severity in run.policy.fail_on_new
        if counts.get(severity.value, 0)
    )
    blocking_line = f"New blocking findings: {blocking}"
    if detail:
        blocking_line += f" ({detail})"
    scanners = ", ".join(run.scanners_used) if run.scanners_used else "none"
    lines = [
        f"## ONYX Security Gate: {label}",
        "",
        blocking_line,
        f"Other new findings: {max(len(run.new_findings) - blocking, 0)}",
        f"Changed files: {run.changed_files_count}",
        (
            f"Base findings: {run.base_findings_count}; "
            f"head findings: {run.head_findings_count}; "
            f"ignored: {run.ignored_findings_count}"
        ),
        f"Scanners: {scanners}",
        f"Scanner errors: {len(run.scanner_errors)}",
    ]
    for message in run.scanner_errors[:5]:
        lines.append(f"- {_escape_markdown(message, 200)}")
    lines.extend(["", f"Gate ID: `{run.gate_id}`"])
    return "\n".join(lines)[:MAX_SUMMARY_CHARS]


def build_annotations(run: GateRun) -> List[Dict[str, Any]]:
    annotations: List[Dict[str, Any]] = []
    for finding in run.new_findings:
        path = _safe_path(finding.file)
        if path is None:
            logger.warning(
                "Skipping annotation with unsafe path: gate_id=%s", run.gate_id
            )
            continue
        severity = _severity(finding)
        line = max(int(finding.line or 0), 1)
        title = _safe_plain(finding.rule_id or finding.title or "ONYX finding", 255)
        message = _safe_plain(
            f"{finding.rule_id}: {finding.title}\n{finding.description}", 1_000
        )
        annotations.append(
            {
                "path": path,
                "start_line": line,
                "end_line": line,
                "annotation_level": _annotation_level(severity),
                "message": message,
                "title": title,
            }
        )
        if len(annotations) == MAX_ANNOTATIONS:
            break
    return annotations


def build_check_output(run: GateRun) -> Dict[str, Any]:
    summary = render_summary(run)
    if len(run.new_findings) > MAX_ANNOTATIONS:
        summary += (
            f"\n\nShowing first {MAX_ANNOTATIONS} of "
            f"{len(run.new_findings)} findings."
        )
    return {
        "title": title_for_run(run),
        "summary": summary[:MAX_SUMMARY_CHARS],
        "annotations": build_annotations(run),
    }


def _start_payload(run: GateRun) -> Dict[str, Any]:
    return {
        "name": run.github_check_name,
        "head_sha": run.head_sha,
        "status": "in_progress",
        "external_id": run.gate_id,
        "output": dict(_START_OUTPUT),
    }


def _reopen_payload() -> Dict[str, Any]:
    return {"status": "in_progress", "output": dict(_REOPEN_OUTPUT)}


def _completed_payload(run: GateRun) -> Dict[str, Any]:
    completed_at = ensure_utc(run.completed_at or utc_now())
    return {
        "status": "completed",
        "conclusion": conclusion_for_run(run),
        "completed_at": completed_at.isoformat().replace("+00:00", "Z"),
        "output": build_check_output(run),
    }


def _check_matches(check: dict, gate_id: str) -> bool:
    return str(check.get("external_id") or "") == gate_id


def _check_id(check: dict) -> int:
    return int(check["id"])


def _require_context(run: GateRun) -> tuple[str, int, str]:
    if (
        not run.github_repository_full_name
        or run.github_installation_id is None
        or not run.github_check_name
    ):
        raise GitHubAppError(None, "GitHub check context is incomplete")
    return (
        run.github_repository_full_name,
        run.github_installation_id,
        run.github_check_name,
    )


async def start_or_reopen_check(run: GateRun) -> int:
    """Return an in-progress check ID for this gate run."""
    full_name, installation_id, check_name = _require_context(run)

    if run.github_check_run_id is not None:
        try:
            await github_app_client.update_check_run(
                full_name,
                installation_id,
                run.github_check_run_id,
                _reopen_payload(),
            )
            return run.github_check_run_id
        except GitHubAppError as exc:
            if exc.status_code != 404:
                raise

    checks = await github_app_client.list_check_runs(
        full_name, installation_id, run.head_sha, check_name
    )
    matches = [check for check in checks if _check_matches(check, run.gate_id)]
    if matches:
        for check in matches:
            await github_app_client.update_check_run(
                full_name,
                installation_id,
                _check_id(check),
                _reopen_payload(),
            )
        if len(matches) > 1:
            logger.warning(
                "Multiple check runs share gate_id=%s; reopened all", run.gate_id
            )
        return _check_id(matches[0])
    if checks:
        raise CheckContextCollision()

    created = await github_app_client.create_check_run(
        full_name, installation_id, _start_payload(run)
    )
    return _check_id(created)


async def _claim_publish(run: GateRun, token: str) -> Optional[GateRun]:
    cutoff = utc_now() - timedelta(seconds=PUBLISH_CLAIM_SECONDS)
    document = await GateRun.get_motor_collection().find_one_and_update(
        {
            "gate_id": run.gate_id,
            "trigger": "github_app",
            "status": {"$in": list(TERMINAL_VALUES)},
            "completed_at": run.completed_at,
            "github_check_published_at": None,
            "$or": [
                {"github_publish_token": None},
                {"github_publish_claimed_at": None},
                {"github_publish_claimed_at": {"$lt": cutoff}},
            ],
        },
        {
            "$set": {
                "github_publish_token": token,
                "github_publish_claimed_at": utc_now(),
            }
        },
        return_document=ReturnDocument.AFTER,
    )
    return _run_from_doc(document)


async def _mark_published(run: GateRun, token: str, check_id: int) -> None:
    await GateRun.get_motor_collection().find_one_and_update(
        {"gate_id": run.gate_id, "github_publish_token": token},
        {
            "$set": {
                "github_check_published_at": utc_now(),
                "github_check_run_id": check_id,
                "github_publish_token": None,
                "github_publish_claimed_at": None,
            }
        },
        return_document=ReturnDocument.AFTER,
    )


async def _clear_publish_claim(run: GateRun, token: str) -> None:
    await GateRun.get_motor_collection().find_one_and_update(
        {"gate_id": run.gate_id, "github_publish_token": token},
        {
            "$set": {
                "github_publish_token": None,
                "github_publish_claimed_at": None,
            }
        },
        return_document=ReturnDocument.AFTER,
    )


async def _mark_collision(run: GateRun, token: str) -> None:
    reason = "A check run with this name belongs to another GitHub App"
    await GateRun.get_motor_collection().find_one_and_update(
        {
            "gate_id": run.gate_id,
            "github_publish_token": token,
            "completed_at": run.completed_at,
        },
        {
            "$set": {
                "status": GateStatus.ERROR.value,
                "decision": GateDecision.ERROR.value,
                "reason": reason,
                "error_message": reason,
                "new_findings": [],
                "scanner_errors": [],
                "scanners_used": [],
                "changed_files_count": 0,
                "base_findings_count": 0,
                "head_findings_count": 0,
                "ignored_findings_count": 0,
                "github_check_run_id": None,
                "github_check_published_at": None,
                "github_publish_token": None,
                "github_publish_claimed_at": None,
                "github_pending": None,
                "execution_token": None,
            }
        },
        return_document=ReturnDocument.AFTER,
    )


def _without_annotations(payload: dict) -> dict:
    output = dict(payload.get("output") or {})
    output["annotations"] = []
    return {**payload, "output": output}


async def _update_completed(
    run: GateRun, check_id: int, payload: dict
) -> None:
    full_name, installation_id, _ = _require_context(run)
    try:
        await github_app_client.update_check_run(
            full_name, installation_id, check_id, payload
        )
    except GitHubAppError as exc:
        if exc.status_code != 422 or not payload.get("output", {}).get("annotations"):
            raise
        logger.warning(
            "GitHub rejected annotations for gate_id=%s; retrying without them",
            run.gate_id,
        )
        await github_app_client.update_check_run(
            full_name, installation_id, check_id, _without_annotations(payload)
        )


async def _create_completed(run: GateRun, payload: dict) -> dict:
    full_name, installation_id, _ = _require_context(run)
    try:
        return await github_app_client.create_check_run(
            full_name, installation_id, payload
        )
    except GitHubAppError as exc:
        if exc.status_code != 422 or not payload.get("output", {}).get("annotations"):
            raise
        logger.warning(
            "GitHub rejected annotations for gate_id=%s; creating without them",
            run.gate_id,
        )
        return await github_app_client.create_check_run(
            full_name, installation_id, _without_annotations(payload)
        )


async def publish_check_result(run: GateRun) -> None:
    """Publish a terminal GitHub result, serialized by a per-attempt claim."""
    if (
        run.trigger != "github_app"
        or run.status not in TERMINAL_STATUSES
        or run.completed_at is None
    ):
        return
    try:
        _require_context(run)
    except GitHubAppError as exc:
        logger.error("Cannot publish gate_id=%s: %s", run.gate_id, exc.safe_message)
        return

    token = str(uuid.uuid4())
    claimed = await _claim_publish(run, token)
    if claimed is None:
        return
    run = claimed
    check_id = run.github_check_run_id

    try:
        payload = _completed_payload(run)
        if check_id is not None:
            try:
                await _update_completed(run, check_id, payload)
            except GitHubAppError as exc:
                if exc.status_code != 404:
                    raise
                check_id = None

        if check_id is None:
            full_name, installation_id, check_name = _require_context(run)
            checks = await github_app_client.list_check_runs(
                full_name, installation_id, run.head_sha, check_name
            )
            matches = [check for check in checks if _check_matches(check, run.gate_id)]
            if matches:
                for check in matches:
                    await _update_completed(run, _check_id(check), payload)
                if len(matches) > 1:
                    logger.warning(
                        "Multiple check runs share gate_id=%s; completed all",
                        run.gate_id,
                    )
                check_id = _check_id(matches[0])
            elif checks:
                await _mark_collision(run, token)
                logger.warning(
                    "GitHub check context collision: repo=%s sha=%s name=%s",
                    run.github_repository_full_name,
                    run.head_sha,
                    run.github_check_name,
                )
                return
            else:
                created = await _create_completed(run, payload)
                check_id = _check_id(created)

        await _mark_published(run, token, check_id)
    except Exception as exc:
        logger.warning(
            "GitHub check publish failed: gate_id=%s error=%s",
            run.gate_id,
            scrub_text(str(exc), limit=300) or type(exc).__name__,
        )
        await _clear_publish_claim(run, token)
```

- [ ] **Step 4: Run the new tests**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_github_service.py -v
```

Expected: PASS. The `FakeCollection` returns plain dicts; `GateRun.model_validate` works because the test fixture patches `get_motor_collection` to return the fake collection.

- [ ] **Step 5: Commit**

Only if authorized:

```powershell
git add backend/services/github_app/checks.py backend/tests/test_gate_github_service.py
git commit -m "feat(gate): add GitHub check rendering and publishing"
```

---

## Task 4: Fork-Safe PR Ref Clone Support

**Files:**
- Modify: `backend/utils/repo_clone.py`
- Test: `backend/tests/test_gate_compat.py`

**Interfaces:**
- Produces: `validate_fetch_ref(value) -> str`.
- Changes: `GitRepoCloner.clone_repository(..., fetch_ref: Optional[str] = None)`.

- [ ] **Step 1: Write the failing clone tests**

Append to `backend/tests/test_gate_compat.py`:

```python
class TestFetchRef:
    @pytest.mark.parametrize(
        "value",
        ["", "-x", "pull/1/../2", "pull/1/head\n", "pull/1/head".ljust(256, "x")],
    )
    def test_invalid_fetch_refs_are_rejected(self, value):
        with pytest.raises(RepoCloneError):
            validate_fetch_ref(value)

    def test_server_built_pr_ref_is_accepted(self):
        assert validate_fetch_ref("pull/12/head") == "pull/12/head"

    async def test_fetch_ref_uses_the_scoped_environment_and_fetch_head(
        self, tmp_path, monkeypatch
    ):
        cloner = GitRepoCloner(base_temp_dir=str(tmp_path))
        repo = _fake_repo(detached=True)
        captured = {}

        def fake_clone(url, path, **kwargs):
            captured["env"] = kwargs["env"]
            return repo

        def fake_fetch(*args, **kwargs):
            captured["fetch_args"] = args
            captured["fetch_env"] = kwargs["env"]

        repo.git.fetch.side_effect = fake_fetch
        repo.git.checkout.side_effect = lambda ref: captured.update(
            checkout=ref
        )
        monkeypatch.setattr("utils.repo_clone.Repo.clone_from", fake_clone)

        metadata = await cloner.clone_repository(
            "https://github.com/acme/app.git",
            fetch_ref="pull/7/head",
            token="ghp_secret",
            follow_redirects=False,
        )
        try:
            assert captured["fetch_args"] == (
                "--depth=1",
                "--no-tags",
                "origin",
                "pull/7/head",
            )
            assert captured["fetch_env"] is captured["env"]
            assert captured["checkout"] == "FETCH_HEAD"
            assert metadata["commit_hash"] == "a" * 40
            assert "ghp_secret" not in str(captured["fetch_args"])
        finally:
            await cloner.cleanup_repository(metadata["local_path"])

    async def test_fetch_ref_and_commit_hash_are_mutually_exclusive(
        self, tmp_path
    ):
        cloner = GitRepoCloner(base_temp_dir=str(tmp_path))
        with pytest.raises(RepoCloneError, match="cannot be used together"):
            await cloner.clone_repository(
                "https://github.com/acme/app.git",
                commit_hash="a" * 40,
                fetch_ref="pull/7/head",
            )
```

Update the import at the top of the file:

```python
from utils.repo_clone import (
    GitRepoCloner,
    RepoCloneError,
    validate_fetch_ref,
    validate_repo_url,
)
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_compat.py -v -k FetchRef
```

Expected: FAIL with `ImportError: cannot import name 'validate_fetch_ref'` and `TypeError` for `fetch_ref`.

- [ ] **Step 3: Add ref validation**

In `backend/utils/repo_clone.py`, after `validate_repo_url` and before `_validate_host_value`, add:

```python
_FETCH_REF_RE = re.compile(r"^[A-Za-z0-9._/-]{1,255}$")


def validate_fetch_ref(fetch_ref: str) -> str:
    """Validate a server-constructed ref passed to ``git fetch``.

    The value is never taken directly from a webhook. Reject option-like
    values, traversal, empty components, and characters that could change
    Git's argument parsing.
    """
    value = fetch_ref or ""
    if (
        not _FETCH_REF_RE.fullmatch(value)
        or value.startswith("-")
        or ".." in value
        or value.startswith("/")
        or value.endswith("/")
        or "//" in value
    ):
        raise RepoCloneError("Invalid git fetch ref")
    return value
```

- [ ] **Step 4: Add `fetch_ref` to `clone_repository`**

Change the signature:

```python
    async def clone_repository(
        self,
        repo_url: str,
        branch: Optional[str] = None,
        commit_hash: Optional[str] = None,
        depth: int = 1,
        token: Optional[str] = None,
        follow_redirects: bool = True,
        fetch_ref: Optional[str] = None,
    ) -> Dict[str, Any]:
```

At the start of the method, before `validate_repo_url(repo_url)`:

```python
        if fetch_ref is not None:
            fetch_ref = validate_fetch_ref(fetch_ref)
            if commit_hash:
                raise RepoCloneError(
                    "fetch_ref and commit_hash cannot be used together"
                )
```

Replace the existing checkout block:

```python
            # Checkout specific commit if provided
            if commit_hash:
                logger.info(f"Checking out commit {commit_hash}")
                try:
                    await asyncio.wait_for(
                        asyncio.get_event_loop().run_in_executor(
                            None,
                            lambda: repo.git.checkout(commit_hash)
                        ),
                        timeout=settings.git_clone_timeout,
                    )
                except asyncio.TimeoutError:
                    self._cleanup_directory(clone_dir)
                    raise RepoCloneError(
                        f"Commit checkout timed out after {settings.git_clone_timeout} seconds"
                    ) from None
```

with:

```python
            # Check out an explicit commit, or fetch a server-selected ref.
            if fetch_ref:
                logger.info("Fetching ref %s", fetch_ref)
                try:
                    await asyncio.wait_for(
                        asyncio.get_event_loop().run_in_executor(
                            None,
                            lambda: repo.git.fetch(
                                "--depth=1",
                                "--no-tags",
                                "origin",
                                fetch_ref,
                                env=clone_env,
                            ),
                        ),
                        timeout=settings.git_clone_timeout,
                    )
                    await asyncio.wait_for(
                        asyncio.get_event_loop().run_in_executor(
                            None,
                            lambda: repo.git.checkout("FETCH_HEAD"),
                        ),
                        timeout=settings.git_clone_timeout,
                    )
                except asyncio.TimeoutError:
                    self._cleanup_directory(clone_dir)
                    raise RepoCloneError(
                        f"Ref fetch timed out after {settings.git_clone_timeout} seconds"
                    ) from None
            elif commit_hash:
                logger.info(f"Checking out commit {commit_hash}")
                try:
                    await asyncio.wait_for(
                        asyncio.get_event_loop().run_in_executor(
                            None,
                            lambda: repo.git.checkout(commit_hash)
                        ),
                        timeout=settings.git_clone_timeout,
                    )
                except asyncio.TimeoutError:
                    self._cleanup_directory(clone_dir)
                    raise RepoCloneError(
                        f"Commit checkout timed out after {settings.git_clone_timeout} seconds"
                    ) from None
```

Update the docstring with:

```text
            fetch_ref: Server-built ref to fetch and check out (optional)
```

- [ ] **Step 5: Run the clone tests**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_compat.py -v
```

Expected: PASS. A clone failure caused by a ref that does not exist is a `RepoCloneError`.

- [ ] **Step 6: Commit**

Only if authorized:

```powershell
git add backend/utils/repo_clone.py backend/tests/test_gate_compat.py
git commit -m "feat(gate): clone pull request refs without fork tokens"
```

---

## Task 5: Idempotency v2 and Force Restriction

**Files:**
- Modify: `backend/services/gate/service.py`
- Modify: `backend/routes/ci_gate.py`
- Test: `backend/tests/test_gate_service.py`

**Interfaces:**
- Produces: `IDEMPOTENCY_VERSION = 2`.
- Changes: `build_idempotency_key(repository_url, base_sha, head_sha, head_repository_url, policy_hash, trigger="api", check_name="", installation_id=None)`.
- Changes: `_should_reset` removes the base-SHA rule and keeps only force/error resets.
- Changes: `_reset_run` clears GitHub attempt state and sets `created_at`.

- [ ] **Step 1: Update the failing tests**

In `backend/tests/test_gate_service.py`, replace `test_idempotency_key_is_stable_across_url_variants` with:

```python
    def test_idempotency_key_is_stable_across_url_variants(self):
        first = service.build_idempotency_key(
            "https://github.com/acme/app", SHA_A, SHA_B, None, "policy"
        )
        second = service.build_idempotency_key(
            "https://github.com/acme/app.git/", SHA_A, SHA_B, None, "policy"
        )
        assert first == second

    def test_idempotency_key_covers_every_evaluation_input(self):
        base = service.build_idempotency_key(
            "https://github.com/acme/app",
            SHA_A,
            SHA_B,
            None,
            "policy",
        )
        assert base != service.build_idempotency_key(
            "https://github.com/acme/app",
            SHA_C,
            SHA_B,
            None,
            "policy",
        )
        assert base != service.build_idempotency_key(
            "https://github.com/acme/app",
            SHA_A,
            SHA_B,
            "https://github.com/fork/app",
            "policy",
        )
        github = service.build_idempotency_key(
            "https://github.com/acme/app",
            SHA_A,
            SHA_B,
            None,
            "policy",
            trigger="github_app",
            check_name="ONYX Security Gate",
            installation_id=7,
        )
        assert github != service.build_idempotency_key(
            "https://github.com/acme/app",
            SHA_A,
            SHA_B,
            None,
            "policy",
        )
        assert github != service.build_idempotency_key(
            "https://github.com/acme/app",
            SHA_A,
            SHA_B,
            None,
            "policy",
            trigger="github_app",
            check_name="ONYX Security Gate",
            installation_id=8,
        )
```

In `TestCreateOrResetRun`, change `test_retargeted_base_sha_resets_a_completed_run` to:

```python
    async def test_retargeted_base_sha_creates_a_new_run(
        self, monkeypatch, saved_runs
    ):
        await self._patch_lookup(monkeypatch, _project())
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=None)
        )

        run, reused = await service.create_or_reset_run(_request(), "user-1")

        assert reused is False
        assert run.base_sha == SHA_A
        assert run.status == GateStatus.QUEUED
        assert run.idempotency_version == 2
        assert saved_runs == [run]
```

Add after `test_force_resets_a_failed_run`:

```python
    async def test_force_requires_manage_settings(
        self, monkeypatch, saved_runs
    ):
        existing = _run(status=GateStatus.FAILED, decision=GateDecision.FAIL)
        await self._patch_lookup(monkeypatch, _project())

        async def permissions(project, user_id, permission):
            return permission == "scan"

        monkeypatch.setattr(
            service.project_service, "user_has_permission", permissions
        )
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=existing)
        )

        with pytest.raises(service.GatePermissionDenied):
            await service.create_or_reset_run(_request(force=True), "user-1")
        assert saved_runs == []

    async def test_force_does_not_reset_a_queued_run(
        self, monkeypatch, saved_runs
    ):
        existing = _run(status=GateStatus.QUEUED)
        await self._patch_lookup(monkeypatch, _project())
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, reused = await service.create_or_reset_run(
            _request(force=True), "user-1"
        )

        assert reused is True
        assert run.status == GateStatus.QUEUED
        assert saved_runs == []
```

Add a reset-state test:

```python
    async def test_force_reset_clears_stale_github_attempt_state(
        self, monkeypatch, saved_runs
    ):
        from datetime import datetime, timezone

        existing = _run(
            status=GateStatus.FAILED,
            decision=GateDecision.FAIL,
            created_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
            github_publish_token="publish-token",
            github_publish_claimed_at=service.utc_now(),
            execution_token="execution-token",
        )
        await self._patch_lookup(monkeypatch, _project())
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, reused = await service.create_or_reset_run(
            _request(force=True), "user-1"
        )

        assert reused is False
        assert run.github_publish_token is None
        assert run.github_publish_claimed_at is None
        assert run.execution_token is None
        assert run.created_at > datetime(2025, 1, 1, tzinfo=timezone.utc)
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_service.py -v -k "idempotency or force or retargeted"
```

Expected: FAIL because the key still has the v1 signature and force does not check `manage_settings`.

- [ ] **Step 3: Replace the idempotency key function**

At the top of `backend/services/gate/service.py`, add:

```python
import json
```

Replace `build_idempotency_key` with:

```python
IDEMPOTENCY_VERSION = 2


def build_idempotency_key(
    repository_url: str,
    base_sha: str,
    head_sha: str,
    head_repository_url: Optional[str],
    policy_hash: str,
    trigger: str = "api",
    check_name: str = "",
    installation_id: Optional[int] = None,
) -> str:
    canonical = json.dumps(
        {
            "version": IDEMPOTENCY_VERSION,
            "trigger": trigger,
            "check_name": check_name,
            "repository_url": normalize_repository_url(repository_url),
            "base_sha": base_sha,
            "head_sha": head_sha,
            "head_repository_url": (
                normalize_repository_url(head_repository_url)
                if head_repository_url
                else ""
            ),
            "profile_version": PROFILE_VERSION,
            "policy_hash": policy_hash,
            "installation_id": installation_id,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
```

- [ ] **Step 4: Update reset and force behavior**

Replace `_should_reset` with:

```python
def _should_reset(existing: GateRun, payload: GateRequest) -> bool:
    """Only force and error recovery reset a terminal API run."""
    terminal = {
        GateStatus.PASSED,
        GateStatus.FAILED,
        GateStatus.ERROR,
    }
    if existing.status not in terminal:
        return False
    if payload.force:
        return True
    return existing.status == GateStatus.ERROR
```

Replace `_reset_run` with:

```python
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
    run.created_at = utc_now()
    run.idempotency_version = IDEMPOTENCY_VERSION
    run.github_pending = None
    run.github_check_published_at = None
    run.github_publish_token = None
    run.github_publish_claimed_at = None
    run.execution_token = None
```

In `create_or_reset_run`, after the scan permission check and before computing the policy hash, add:

```python
    if payload.force and not await project_service.user_has_permission(
        project, user_id, "manage_settings"
    ):
        raise GatePermissionDenied(str(project.id))
```

Replace the key computation with:

```python
    policy_hash = compute_policy_hash(payload.policy)
    key = build_idempotency_key(
        payload.repository_url,
        payload.base_sha,
        payload.head_sha,
        payload.head_repository_url,
        policy_hash,
    )
```

Set `idempotency_version=IDEMPOTENCY_VERSION` on the new `GateRun(...)` construction.

- [ ] **Step 5: Update the route detail**

In `backend/routes/ci_gate.py`, change the 403 detail from `"Missing project scan permission"` to `"Missing required project permission"`.

- [ ] **Step 6: Run the gate service and route tests**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_service.py tests/test_gate_routes.py tests/test_gate_auth_scopes.py -v
```

Expected: PASS. Existing callers of `build_idempotency_key` must pass the eight parameters; the only production caller is `create_or_reset_run`.

- [ ] **Step 7: Commit**

Only if authorized:

```powershell
git add backend/services/gate/service.py backend/routes/ci_gate.py backend/tests/test_gate_service.py
git commit -m "feat(gate): add idempotency v2 and restrict force resets"
```

---

## Task 6: System Run Creation and In-Place Re-Evaluation

**Files:**
- Modify: `backend/services/gate/service.py`
- Test: `backend/tests/test_gate_github_service.py`

**Interfaces:**
- Produces: `GITHUB_TRIGGER`, `GITHUB_POLICY_SOURCE`, `GITHUB_SYSTEM_ACTOR`, `GITHUB_REEVALUATION_LIMIT`, `TERMINAL_GATE_STATUSES`, `TERMINAL_GATE_VALUES`.
- Produces: `build_github_evaluation_inputs(...)`, `github_reset_set_fields(inputs, reevaluation_count)`, `update_github_run_conditional(filter_doc, update_doc)`, `create_github_run(...)`.
- Consumes: `GitHubGateConfig`, `GitHubPendingEvaluation`, `cleared_result_fields`, `compute_policy_hash`, `ensure_utc`.

- [ ] **Step 1: Write the failing system-run tests**

Append to `backend/tests/test_gate_github_service.py`. First extend the imports at the top of the file:

```python
from unittest.mock import AsyncMock, MagicMock

from pymongo.errors import DuplicateKeyError

from models.github_app import GitHubGateConfig
from services.gate import service as gate_service
```

Add these helpers below `_run_doc`:

```python
def _project():
    project = MagicMock()
    project.id = "project-1"
    project.repository.url = "https://github.com/acme/app.git"
    return project


def _config(policy=None, check_name="ONYX Security Gate"):
    return GitHubGateConfig.model_construct(
        project_id="project-1",
        installation_id=7,
        repository_full_name="acme/app",
        enabled=True,
        policy=policy or GatePolicy(),
        check_name=check_name,
    )


def _github_key(
    base_sha=SHA_A,
    head_sha=SHA_B,
    policy=None,
    check_name="ONYX Security Gate",
    installation_id=7,
):
    return gate_service.build_github_evaluation_inputs(
        repository_url="https://github.com/acme/app",
        base_sha=base_sha,
        head_sha=head_sha,
        policy=policy or GatePolicy(),
        check_name=check_name,
        installation_id=installation_id,
        pr_number=3,
        event_at=utc_now(),
    )["idempotency_key"]


@pytest.fixture
def github_saved_runs(monkeypatch):
    saved = []

    async def fake_save(self):
        saved.append(self)

    async def fake_insert(self):
        saved.append(self)

    monkeypatch.setattr(GateRun, "save", fake_save)
    monkeypatch.setattr(GateRun, "insert", fake_insert)
    monkeypatch.setattr(
        GateRun, "get_motor_collection", classmethod(lambda cls: None)
    )
    return saved


class TestCreateGitHubRun:
    async def test_new_run_persists_server_policy_and_github_fields(
        self, monkeypatch, github_saved_runs
    ):
        monkeypatch.setattr(
            GateRun, "find_one", AsyncMock(return_value=None)
        )

        run, should_start = await gate_service.create_github_run(
            project=_project(),
            config=_config(),
            base_sha=SHA_A,
            head_sha=SHA_B,
            pr_number=3,
            repository_full_name="Acme/App",
            installation_id=7,
            event_at=utc_now(),
        )

        assert should_start is True
        assert run.trigger == "github_app"
        assert run.policy_source == "server"
        assert run.idempotency_version == 2
        assert run.created_by == "system:github-app"
        assert run.repository_url == "https://github.com/acme/app"
        assert run.github_repository_full_name == "acme/app"
        assert run.github_installation_id == 7
        assert run.github_pr_number == 3
        assert run.github_check_name == "ONYX Security Gate"
        assert run.github_check_run_id is None
        assert run.github_check_published_at is None
        assert run.github_pending is None
        assert run.github_reevaluation_count == 0
        assert github_saved_runs == [run]

    async def test_duplicate_insert_reloads_the_natural_key(
        self, monkeypatch, github_saved_runs
    ):
        existing = _run(
            status=GateStatus.PASSED,
            decision=GateDecision.PASS,
            idempotency_key=_github_key(),
            github_check_run_id=11,
            github_check_published_at=utc_now(),
        )
        monkeypatch.setattr(
            GateRun,
            "find_one",
            AsyncMock(side_effect=[None, existing]),
        )

        async def duplicate_insert(self):
            raise DuplicateKeyError("duplicate key")

        monkeypatch.setattr(GateRun, "insert", duplicate_insert)

        run, should_start = await gate_service.create_github_run(
            project=_project(),
            config=_config(),
            base_sha=SHA_A,
            head_sha=SHA_B,
            pr_number=3,
            repository_full_name="acme/app",
            installation_id=7,
            event_at=utc_now(),
        )

        assert run is existing
        assert should_start is False

    async def test_stale_event_does_not_change_a_queued_run(
        self, monkeypatch, fake_collection
    ):
        older = utc_now()
        existing = _run(
            status=GateStatus.QUEUED,
            github_event_at=utc_now(),
        )
        monkeypatch.setattr(
            GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, should_start = await gate_service.create_github_run(
            project=_project(),
            config=_config(),
            base_sha=SHA_C,
            head_sha=SHA_B,
            pr_number=3,
            repository_full_name="acme/app",
            installation_id=7,
            event_at=older,
        )

        assert run is existing
        assert should_start is True
        assert fake_collection.calls == []

    async def test_published_duplicate_does_not_start(
        self, monkeypatch, fake_collection
    ):
        existing = _run(
            status=GateStatus.PASSED,
            decision=GateDecision.PASS,
            idempotency_key=_github_key(),
            github_check_published_at=utc_now(),
        )
        monkeypatch.setattr(
            GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, should_start = await gate_service.create_github_run(
            project=_project(),
            config=_config(),
            base_sha=SHA_A,
            head_sha=SHA_B,
            pr_number=3,
            repository_full_name="acme/app",
            installation_id=7,
            event_at=utc_now(),
        )

        assert run is existing
        assert should_start is False
        assert fake_collection.calls == []

    async def test_unpublished_terminal_run_is_republished_without_reset(
        self, monkeypatch, fake_collection
    ):
        existing = _run(
            status=GateStatus.FAILED,
            decision=GateDecision.FAIL,
            idempotency_key=_github_key(),
            github_check_published_at=None,
        )
        monkeypatch.setattr(
            GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, should_start = await gate_service.create_github_run(
            project=_project(),
            config=_config(),
            base_sha=SHA_A,
            head_sha=SHA_B,
            pr_number=3,
            repository_full_name="acme/app",
            installation_id=7,
            event_at=utc_now(),
        )

        assert run is existing
        assert should_start is True
        assert fake_collection.calls == []

    async def test_error_run_with_the_same_inputs_is_requeued(
        self, monkeypatch, fake_collection
    ):
        existing = _run(
            status=GateStatus.ERROR,
            decision=GateDecision.ERROR,
            idempotency_key=_github_key(),
            completed_at=utc_now(),
        )
        queued_doc = _run_doc(
            status=GateStatus.QUEUED,
            decision=None,
            github_check_run_id=11,
            idempotency_key=_github_key(),
        )
        fake_collection.results = [queued_doc]
        monkeypatch.setattr(
            GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, should_start = await gate_service.create_github_run(
            project=_project(),
            config=_config(),
            base_sha=SHA_A,
            head_sha=SHA_B,
            pr_number=3,
            repository_full_name="acme/app",
            installation_id=7,
            event_at=utc_now(),
        )

        assert should_start is True
        assert run.status == GateStatus.QUEUED
        update = fake_collection.calls[0][1]
        assert update["$set"]["status"] == "queued"
        assert update["$set"]["github_reevaluation_count"] == 0
        assert "github_check_run_id" not in update["$set"]

    async def test_queued_run_replaces_its_snapshot_in_place(
        self, monkeypatch, fake_collection
    ):
        existing = _run(
            status=GateStatus.QUEUED,
            base_sha=SHA_C,
            idempotency_key="old-key",
            github_reevaluation_count=1,
            github_check_run_id=11,
            github_event_at=utc_now(),
        )
        queued_doc = _run_doc(
            status=GateStatus.QUEUED,
            base_sha=SHA_A,
            github_check_run_id=11,
            github_reevaluation_count=1,
        )
        fake_collection.results = [queued_doc]
        monkeypatch.setattr(
            GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, should_start = await gate_service.create_github_run(
            project=_project(),
            config=_config(),
            base_sha=SHA_A,
            head_sha=SHA_B,
            pr_number=3,
            repository_full_name="acme/app",
            installation_id=7,
            event_at=utc_now(),
        )

        assert should_start is True
        update = fake_collection.calls[0][1]
        assert update["$set"]["base_sha"] == SHA_A
        assert update["$set"]["github_reevaluation_count"] == 1
        assert update["$set"]["status"] == "queued"
        assert "github_check_run_id" not in update["$set"]

    async def test_running_run_records_only_the_pending_snapshot(
        self, monkeypatch, fake_collection
    ):
        existing = _run(
            status=GateStatus.RUNNING,
            base_sha=SHA_C,
            idempotency_key="old-key",
            github_event_at=utc_now(),
        )
        fake_collection.results = [_run_doc(status=GateStatus.RUNNING)]
        monkeypatch.setattr(
            GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, should_start = await gate_service.create_github_run(
            project=_project(),
            config=_config(),
            base_sha=SHA_A,
            head_sha=SHA_B,
            pr_number=3,
            repository_full_name="acme/app",
            installation_id=7,
            event_at=utc_now(),
        )

        assert should_start is False
        filter_doc, update = fake_collection.calls[0]
        assert filter_doc["status"] == "running"
        assert update["$set"]["github_pending"]["base_sha"] == SHA_A
        assert update["$set"]["github_pending"]["installation_id"] == 7

    async def test_terminal_run_resets_the_same_check_context(
        self, monkeypatch, fake_collection
    ):
        existing = _run(
            status=GateStatus.FAILED,
            decision=GateDecision.FAIL,
            completed_at=utc_now(),
            base_sha=SHA_C,
            idempotency_key="old-key",
            github_check_run_id=11,
            github_reevaluation_count=2,
            new_findings=[_finding()],
            github_check_published_at=utc_now(),
        )
        queued_doc = _run_doc(
            status=GateStatus.QUEUED,
            base_sha=SHA_A,
            github_check_run_id=11,
        )
        fake_collection.results = [queued_doc]
        monkeypatch.setattr(
            GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, should_start = await gate_service.create_github_run(
            project=_project(),
            config=_config(),
            base_sha=SHA_A,
            head_sha=SHA_B,
            pr_number=3,
            repository_full_name="acme/app",
            installation_id=7,
            event_at=utc_now(),
        )

        assert should_start is True
        filter_doc, update = fake_collection.calls[0]
        assert filter_doc["completed_at"] == existing.completed_at
        assert filter_doc["idempotency_key"] == "old-key"
        assert update["$set"]["status"] == "queued"
        assert update["$set"]["github_reevaluation_count"] == 0
        assert update["$set"]["new_findings"] == []
        assert update["$set"]["github_check_published_at"] is None
        assert "github_check_run_id" not in update["$set"]

    async def test_lost_conditional_update_reloads_and_retries_once(
        self, monkeypatch, fake_collection
    ):
        existing = _run(
            status=GateStatus.QUEUED,
            base_sha=SHA_C,
            idempotency_key="old-key",
        )
        queued_doc = _run_doc(
            status=GateStatus.QUEUED,
            base_sha=SHA_A,
            idempotency_key=_github_key(),
        )
        fake_collection.results = [None, queued_doc]
        monkeypatch.setattr(
            GateRun,
            "find_one",
            AsyncMock(side_effect=[existing, existing]),
        )

        run, should_start = await gate_service.create_github_run(
            project=_project(),
            config=_config(),
            base_sha=SHA_A,
            head_sha=SHA_B,
            pr_number=3,
            repository_full_name="acme/app",
            installation_id=7,
            event_at=utc_now(),
        )

        assert should_start is True
        assert len(fake_collection.calls) == 2
        assert run.base_sha == SHA_A
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_github_service.py -v -k "CreateGitHubRun"
```

Expected: FAIL with `AttributeError: module 'services.gate.service' has no attribute 'create_github_run'`.

- [ ] **Step 3: Add the shared imports and constants**

At the top of `backend/services/gate/service.py`, `import json` was added in
Task 5. Add:

```python
from pymongo import ReturnDocument
```

Extend the model imports:

```python
from models.gate import (
    GATE_PROFILE_VERSION,
    GateDecision,
    GatePolicy,
    GateRequest,
    GateRun,
    GateStatus,
    cleared_result_fields,
)
from models.github_app import GitHubGateConfig
```

Add below `PROFILE_VERSION`:

```python
GITHUB_TRIGGER = "github_app"
GITHUB_POLICY_SOURCE = "server"
GITHUB_SYSTEM_ACTOR = "system:github-app"
GITHUB_REEVALUATION_LIMIT = 2
TERMINAL_GATE_STATUSES = (
    GateStatus.PASSED,
    GateStatus.FAILED,
    GateStatus.ERROR,
)
TERMINAL_GATE_VALUES = tuple(
    status.value for status in TERMINAL_GATE_STATUSES
)
```

- [ ] **Step 4: Add the evaluation-input helpers**

After `create_or_reset_run`, add:

```python
def build_github_evaluation_inputs(
    *,
    repository_url: str,
    base_sha: str,
    head_sha: str,
    policy: GatePolicy,
    check_name: str,
    installation_id: int,
    pr_number: int,
    event_at,
) -> dict:
    """Build the stored inputs and idempotency key for one evaluation."""
    policy_hash = compute_policy_hash(policy)
    key = build_idempotency_key(
        repository_url,
        base_sha,
        head_sha,
        None,
        policy_hash,
        trigger=GITHUB_TRIGGER,
        check_name=check_name,
        installation_id=installation_id,
    )
    return {
        "base_sha": base_sha,
        "policy": policy.model_dump(mode="json"),
        "policy_hash": policy_hash,
        "github_installation_id": installation_id,
        "github_pr_number": pr_number,
        "github_event_at": event_at,
        "idempotency_key": key,
    }


def github_reset_set_fields(inputs: dict, reevaluation_count: int) -> dict:
    """Fields for a conditional reset to ``QUEUED``."""
    return {
        **inputs,
        **cleared_result_fields(),
        "status": GateStatus.QUEUED.value,
        "created_at": utc_now(),
        "github_reevaluation_count": reevaluation_count,
    }


async def update_github_run_conditional(
    filter_doc: dict,
    update_doc: dict,
) -> Optional[GateRun]:
    """Apply a conditional update and parse the returned raw document."""
    document = await GateRun.get_motor_collection().find_one_and_update(
        filter_doc,
        update_doc,
        return_document=ReturnDocument.AFTER,
    )
    if document is None:
        return None
    return GateRun.model_validate(document)


def _is_stale_github_event(run: GateRun, event_at) -> bool:
    event_at = ensure_utc(event_at)
    if run.github_event_at is not None:
        if event_at < ensure_utc(run.github_event_at):
            return True
    if run.github_pending is not None:
        if ensure_utc(run.github_pending.event_at) > event_at:
            return True
    return False


def _stale_should_start(run: GateRun) -> bool:
    if run.status == GateStatus.QUEUED:
        return True
    if run.status in TERMINAL_GATE_STATUSES:
        return (
            run.github_check_published_at is None
            or run.github_pending is not None
        )
    return False


def _pending_snapshot(inputs: dict) -> dict:
    return {
        "base_sha": inputs["base_sha"],
        "policy": inputs["policy"],
        "installation_id": inputs["github_installation_id"],
        "pr_number": inputs["github_pr_number"],
        "event_at": inputs["github_event_at"],
    }


async def _apply_github_event(
    run: GateRun,
    *,
    base_sha: str,
    head_sha: str,
    policy: GatePolicy,
    pr_number: int,
    installation_id: int,
    event_at,
) -> Optional[tuple[GateRun, bool]]:
    """Apply one event to an existing run, or return ``None`` on a lost race."""
    if _is_stale_github_event(run, event_at):
        return run, _stale_should_start(run)

    inputs = build_github_evaluation_inputs(
        repository_url=run.repository_url,
        base_sha=base_sha,
        head_sha=head_sha,
        policy=policy,
        check_name=run.github_check_name or "",
        installation_id=installation_id,
        pr_number=pr_number,
        event_at=event_at,
    )

    if inputs["idempotency_key"] == run.idempotency_key:
        if (
            run.status in TERMINAL_GATE_STATUSES
            and run.github_pending is not None
        ):
            updated = await update_github_run_conditional(
                {
                    "gate_id": run.gate_id,
                    "status": {"$in": list(TERMINAL_GATE_VALUES)},
                    "completed_at": run.completed_at,
                    "github_pending.event_at": run.github_pending.event_at,
                    "github_pending.base_sha": run.github_pending.base_sha,
                },
                {"$set": {"github_pending": None}},
            )
            if updated is None:
                return None
            run = updated

        if run.status == GateStatus.ERROR:
            updated = await update_github_run_conditional(
                {
                    "gate_id": run.gate_id,
                    "status": GateStatus.ERROR.value,
                    "completed_at": run.completed_at,
                    "idempotency_key": run.idempotency_key,
                },
                {
                    "$set": github_reset_set_fields(
                        inputs, run.github_reevaluation_count
                    )
                },
            )
            if updated is None:
                return None
            return updated, True

        if run.status == GateStatus.QUEUED:
            return run, True
        if run.status == GateStatus.RUNNING:
            return run, False
        return run, run.github_check_published_at is None

    if run.status == GateStatus.QUEUED:
        updated = await update_github_run_conditional(
            {
                "gate_id": run.gate_id,
                "status": GateStatus.QUEUED.value,
                "idempotency_key": run.idempotency_key,
            },
            {
                "$set": github_reset_set_fields(
                    inputs, run.github_reevaluation_count
                )
            },
        )
        if updated is None:
            return None
        return updated, True

    if run.status == GateStatus.RUNNING:
        updated = await update_github_run_conditional(
            {
                "gate_id": run.gate_id,
                "status": GateStatus.RUNNING.value,
                "$or": [
                    {"github_pending": None},
                    {"github_pending.event_at": {"$lte": event_at}},
                ],
            },
            {"$set": {"github_pending": _pending_snapshot(inputs)}},
        )
        if updated is None:
            return None
        return updated, False

    updated = await update_github_run_conditional(
        {
            "gate_id": run.gate_id,
            "status": run.status.value,
            "completed_at": run.completed_at,
            "idempotency_key": run.idempotency_key,
        },
        {"$set": github_reset_set_fields(inputs, 0)},
    )
    if updated is None:
        return None
    return updated, True


async def create_github_run(
    *,
    project: Project,
    config: GitHubGateConfig,
    base_sha: str,
    head_sha: str,
    pr_number: int,
    repository_full_name: str,
    installation_id: int,
    event_at,
) -> tuple[GateRun, bool]:
    """Create or re-evaluate the single run for a GitHub check context."""
    event_at = ensure_utc(event_at)
    check_name = config.check_name
    canonical_full_name = repository_full_name.strip().lower()
    natural_key = {
        "trigger": GITHUB_TRIGGER,
        "github_repository_full_name": canonical_full_name,
        "head_sha": head_sha,
        "github_check_name": check_name,
    }

    payload = GateRequest(
        repository_url=project.repository.url,
        base_sha=base_sha,
        head_sha=head_sha,
        policy=config.policy,
        force=False,
    )

    existing = await GateRun.find_one(natural_key)
    if existing is None:
        inputs = build_github_evaluation_inputs(
            repository_url=payload.repository_url,
            base_sha=payload.base_sha,
            head_sha=payload.head_sha,
            policy=payload.policy,
            check_name=check_name,
            installation_id=installation_id,
            pr_number=pr_number,
            event_at=event_at,
        )
        run = GateRun(
            gate_id=str(uuid.uuid4()),
            project_id=str(project.id),
            repository_url=normalize_repository_url(payload.repository_url),
            base_sha=payload.base_sha,
            head_sha=payload.head_sha,
            profile_version=PROFILE_VERSION,
            policy=payload.policy,
            policy_hash=inputs["policy_hash"],
            idempotency_key=inputs["idempotency_key"],
            created_by=GITHUB_SYSTEM_ACTOR,
            trigger=GITHUB_TRIGGER,
            policy_source=GITHUB_POLICY_SOURCE,
            idempotency_version=IDEMPOTENCY_VERSION,
            github_installation_id=installation_id,
            github_pr_number=pr_number,
            github_repository_full_name=canonical_full_name,
            github_check_name=check_name,
            github_event_at=event_at,
            github_check_run_id=None,
            github_check_published_at=None,
            github_pending=None,
            github_reevaluation_count=0,
        )
        try:
            await run.insert()
        except DuplicateKeyError:
            existing = await GateRun.find_one(natural_key)
            if existing is None:
                logger.error(
                    "GitHub gate run hit an unexplained duplicate key: %s",
                    canonical_full_name,
                )
                raise GateError(
                    "Gate run creation collided with a different run"
                ) from None
        else:
            logger.info(
                "GitHub gate run created: gate_id=%s repository=%s head_sha=%s",
                run.gate_id,
                canonical_full_name,
                run.head_sha,
            )
            return run, True

    for _attempt in range(2):
        result = await _apply_github_event(
            existing,
            base_sha=base_sha,
            head_sha=head_sha,
            policy=config.policy,
            pr_number=pr_number,
            installation_id=installation_id,
            event_at=event_at,
        )
        if result is not None:
            return result
        existing = await GateRun.find_one(natural_key)
        if existing is None:
            raise GateError(
                "Gate run disappeared during re-evaluation"
            )

    return existing, existing.status == GateStatus.QUEUED
```

- [ ] **Step 5: Run the system-run tests**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_github_service.py -v -k "CreateGitHubRun"
```

Expected: PASS. If `GateRun.model_validate` reports `CollectionWasNotInitialized`, the test fixture that patches `get_motor_collection` is missing.

- [ ] **Step 6: Run the existing gate tests**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_service.py tests/test_gate_models.py tests/test_gate_github_service.py -v
```

Expected: PASS.

- [ ] **Step 7: Commit**

Only if authorized:

```powershell
git add backend/services/gate/service.py backend/tests/test_gate_github_service.py
git commit -m "feat(gate): create and re-evaluate GitHub gate runs in place"
```

---

## Task 7: Execution Claims, Installation Tokens, and PR-Ref Scanning

**Files:**
- Modify: `backend/services/gate/service.py`
- Test: `backend/tests/test_gate_service.py`

**Interfaces:**
- Changes: `execute_gate_run(gate_id, execution_token: Optional[str] = None)`.
- Produces: `_github_installation_token(run)`, `_save_github_terminal(run, execution_token)`.
- Consumes: `GitHubInstallation`, `github_app_client`, `GitHubAppError`, `settings.github_host`.

- [ ] **Step 1: Update the fake cloner and write the failing execution tests**

In `backend/tests/test_gate_service.py`, replace `FakeCloner` with:

```python
class FakeCloner:
    def __init__(self, error_on_call=None):
        self.calls = []
        self.cleaned = []
        self.error_on_call = error_on_call
        self.fetch_commit_hash = None

    async def clone_repository(
        self,
        repo_url,
        branch=None,
        commit_hash=None,
        depth=1,
        token=None,
        follow_redirects=True,
        fetch_ref=None,
    ):
        self.calls.append(
            {
                "repo_url": repo_url,
                "commit_hash": commit_hash,
                "fetch_ref": fetch_ref,
                "token": token,
                "follow_redirects": follow_redirects,
            }
        )
        if self.error_on_call is not None and len(self.calls) == self.error_on_call:
            raise RepoCloneError("clone failed")
        if fetch_ref:
            return {
                "local_path": "clone-fetch",
                "commit_hash": self.fetch_commit_hash or SHA_B,
            }
        return {
            "local_path": f"clone-{commit_hash[:6]}",
            "commit_hash": commit_hash,
        }

    async def cleanup_repository(self, path):
        self.cleaned.append(path)
        return True
```

Add the imports at the top:

```python
from models.github_app import GitHubInstallation
```

Add a helper below the existing `_patch_execution` class or as a module helper:

```python
def _github_run(**overrides):
    values = {
        "trigger": "github_app",
        "policy_source": "server",
        "idempotency_version": 2,
        "github_installation_id": 7,
        "github_pr_number": 3,
        "github_repository_full_name": "acme/app",
        "github_check_name": "ONYX Security Gate",
        "execution_token": "execution-token",
        "status": GateStatus.RUNNING,
        "started_at": service.utc_now(),
    }
    values.update(overrides)
    return _run(**values)
```

Append this class to `backend/tests/test_gate_service.py`:

```python
class TestGitHubExecution:
    def _patch_github_execution(
        self, monkeypatch, run, cloner, scans
    ):
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=run)
        )
        monkeypatch.setattr(
            service.GitHubInstallation,
            "find_one",
            AsyncMock(return_value=MagicMock(suspended_at=None)),
        )
        monkeypatch.setattr(
            service.github_app_client,
            "get_installation_token",
            AsyncMock(return_value="installation-token"),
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

    def _patch_terminal_update(self, monkeypatch, run):
        collection = MagicMock()
        collection.find_one_and_update = AsyncMock(
            return_value=run.model_dump(mode="python")
        )
        monkeypatch.setattr(
            service.GateRun,
            "get_motor_collection",
            classmethod(lambda cls: collection),
        )
        return collection

    async def test_github_run_uses_installation_token_and_pr_ref(
        self, monkeypatch
    ):
        run = _github_run()
        cloner = FakeCloner()
        self._patch_github_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )
        collection = self._patch_terminal_update(monkeypatch, run)

        await service.execute_gate_run("gate-1", execution_token="execution-token")

        assert cloner.calls[0]["repo_url"] == "https://github.com/acme/app"
        assert cloner.calls[0]["commit_hash"] == SHA_A
        assert cloner.calls[0]["token"] == "installation-token"
        assert cloner.calls[0]["fetch_ref"] is None
        assert cloner.calls[1]["repo_url"] == "https://github.com/acme/app"
        assert cloner.calls[1]["commit_hash"] is None
        assert cloner.calls[1]["fetch_ref"] == "pull/3/head"
        assert cloner.calls[1]["token"] == "installation-token"
        assert cloner.cleaned == ["clone-aaaaaa", "clone-fetch"]
        filter_doc, update = collection.find_one_and_update.await_args.args
        assert filter_doc["execution_token"] == "execution-token"
        assert filter_doc["status"] == "running"
        assert update["$set"]["execution_token"] is None
        assert update["$set"]["status"] == run.status.value
        assert "github_pending" not in update["$set"]

    async def test_missing_installation_fails_before_cloning(self, monkeypatch):
        run = _github_run()
        cloner = FakeCloner()
        self._patch_github_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )
        monkeypatch.setattr(
            service.GitHubInstallation,
            "find_one",
            AsyncMock(return_value=None),
        )
        self._patch_terminal_update(monkeypatch, run)

        await service.execute_gate_run("gate-1", execution_token="execution-token")

        assert cloner.calls == []
        assert run.status == GateStatus.ERROR
        assert "installation is unavailable" in run.error_message
        assert service.run_gate_scan.await_count == 0

    async def test_suspended_installation_fails_before_cloning(
        self, monkeypatch
    ):
        run = _github_run()
        cloner = FakeCloner()
        self._patch_github_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )
        monkeypatch.setattr(
            service.GitHubInstallation,
            "find_one",
            AsyncMock(return_value=MagicMock(suspended_at=service.utc_now())),
        )
        self._patch_terminal_update(monkeypatch, run)

        await service.execute_gate_run("gate-1", execution_token="execution-token")

        assert cloner.calls == []
        assert run.status == GateStatus.ERROR

    async def test_non_https_captured_url_fails_before_cloning(
        self, monkeypatch
    ):
        run = _github_run(repository_url="http://github.com/acme/app")
        cloner = FakeCloner()
        self._patch_github_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )
        self._patch_terminal_update(monkeypatch, run)

        await service.execute_gate_run("gate-1", execution_token="execution-token")

        assert cloner.calls == []
        assert run.status == GateStatus.ERROR
        assert "not HTTPS" in run.error_message

    async def test_pr_ref_sha_mismatch_fails_closed(self, monkeypatch):
        run = _github_run()
        cloner = FakeCloner()
        cloner.fetch_commit_hash = SHA_C
        self._patch_github_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )
        self._patch_terminal_update(monkeypatch, run)

        await service.execute_gate_run("gate-1", execution_token="execution-token")

        assert run.status == GateStatus.ERROR
        assert "does not match" in run.error_message
        assert service.run_gate_scan.await_count == 0

    async def test_lost_execution_token_discards_before_scan(
        self, monkeypatch
    ):
        run = _github_run(execution_token="other-token")
        cloner = FakeCloner()
        self._patch_github_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )

        await service.execute_gate_run("gate-1", execution_token="execution-token")

        assert cloner.calls == []
        assert run.status == GateStatus.RUNNING
        assert service.run_gate_scan.await_count == 0

    async def test_conditional_terminal_save_losing_the_claim_discards_result(
        self, monkeypatch
    ):
        run = _github_run()
        cloner = FakeCloner()
        self._patch_github_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )
        collection = MagicMock()
        collection.find_one_and_update = AsyncMock(return_value=None)
        monkeypatch.setattr(
            service.GateRun,
            "get_motor_collection",
            classmethod(lambda cls: collection),
        )

        await service.execute_gate_run("gate-1", execution_token="execution-token")

        filter_doc, _update = collection.find_one_and_update.await_args.args
        assert filter_doc["execution_token"] == "execution-token"
        assert run.status == GateStatus.PASSED
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_service.py -v -k "GitHubExecution"
```

Expected: FAIL because `execute_gate_run` does not accept `execution_token` and still uses the project token.

- [ ] **Step 3: Add imports and token resolution**

In `backend/services/gate/service.py`, add:

```python
from config import settings
from models.github_app import GitHubInstallation
from services.github_app.client import GitHubAppError, github_app_client
```

Add before `execute_gate_run`:

```python
async def _github_installation_token(run: GateRun) -> str:
    """Resolve an installation token for a GitHub run before any clone."""
    if (
        run.github_installation_id is None
        or run.github_pr_number is None
        or not run.github_repository_full_name
    ):
        raise RepoCloneError(
            "GitHub run is missing its installation or pull request"
        )

    parsed = urlparse(run.repository_url)
    if (
        parsed.scheme.lower() != "https"
        or (parsed.hostname or "").lower()
        != settings.github_host.lower()
    ):
        raise RepoCloneError(
            "GitHub run repository URL is not HTTPS on the configured "
            "GitHub host"
        )

    installation = await GitHubInstallation.find_one(
        {"installation_id": run.github_installation_id}
    )
    if installation is None or installation.suspended_at is not None:
        raise RepoCloneError("GitHub App installation is unavailable")

    try:
        return await github_app_client.get_installation_token(
            run.github_installation_id
        )
    except GitHubAppError as exc:
        raise RepoCloneError(exc.safe_message) from exc


async def _save_github_terminal(
    run: GateRun, execution_token: str
) -> Optional[GateRun]:
    """Save a terminal result only when this task still owns the claim."""
    return await update_github_run_conditional(
        {
            "gate_id": run.gate_id,
            "trigger": GITHUB_TRIGGER,
            "status": GateStatus.RUNNING.value,
            "execution_token": execution_token,
        },
        {
            "$set": {
                "status": run.status.value,
                "decision": (
                    run.decision.value if run.decision is not None else None
                ),
                "reason": run.reason,
                "new_findings": [
                    finding.model_dump(mode="json")
                    for finding in run.new_findings
                ],
                "scanner_errors": list(run.scanner_errors),
                "scanners_used": list(run.scanners_used),
                "changed_files_count": run.changed_files_count,
                "base_findings_count": run.base_findings_count,
                "head_findings_count": run.head_findings_count,
                "ignored_findings_count": run.ignored_findings_count,
                "completed_at": run.completed_at,
                "duration_seconds": run.duration_seconds,
                "error_message": run.error_message,
                "execution_token": None,
                "github_publish_token": None,
                "github_publish_claimed_at": None,
            }
        },
    )
```

- [ ] **Step 4: Rewrite `execute_gate_run`**

Replace the whole function with:

```python
async def execute_gate_run(
    gate_id: str, execution_token: Optional[str] = None
) -> None:
    """Execute a persisted gate run and store its terminal state.

    GitHub runs require the execution token issued by the background claim.
    API runs keep the v1 behavior and use the project token.
    """
    run = await GateRun.find_one({"gate_id": gate_id})
    if run is None:
        logger.error("Gate run not found for execution: %s", gate_id)
        return

    github_execution = run.trigger == GITHUB_TRIGGER
    if github_execution:
        if (
            execution_token is None
            or run.status != GateStatus.RUNNING
            or run.execution_token != execution_token
        ):
            logger.warning(
                "Discarding gate execution without the active claim: "
                "gate_id=%s",
                gate_id,
            )
            return
    else:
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
        if github_execution:
            token = await _github_installation_token(run)
        else:
            try:
                project = await Project.get(run.project_id)
            except Exception:
                project = None
            token = (
                project.repository.access_token
                if project is not None
                else None
            )

        base_url = run.repository_url
        head_url = run.head_repository_url or base_url

        base_clone = await cloner.clone_repository(
            base_url,
            commit_hash=run.base_sha,
            token=token,
            follow_redirects=False,
        )
        base_path = base_clone["local_path"]

        if github_execution:
            head_clone = await cloner.clone_repository(
                base_url,
                fetch_ref=f"pull/{run.github_pr_number}/head",
                token=token,
                follow_redirects=False,
            )
            if head_clone.get("commit_hash") != run.head_sha:
                raise RepoCloneError(
                    "PR head ref does not match the webhook SHA"
                )
        else:
            head_clone = await cloner.clone_repository(
                head_url,
                commit_hash=run.head_sha,
                token=_clone_token_for(head_url, base_url, token),
                follow_redirects=False,
            )
        head_path = head_clone["local_path"]

        changed_files = detect_changed_files(base_path, head_path)
        base_scan = await run_gate_scan(base_path)
        # A pull request must not be able to suppress its own findings. The
        # head scan therefore uses the base commit's suppression file.
        head_scan = await run_gate_scan(
            head_path, suppression_root=base_path
        )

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

        try:
            if github_execution:
                saved = await _save_github_terminal(run, execution_token)
                if saved is None:
                    logger.warning(
                        "Discarding superseded gate result: gate_id=%s",
                        gate_id,
                    )
                    return
            else:
                await run.save()
        except Exception as exc:
            logger.error(
                "Gate terminal save failed: gate_id=%s error=%s",
                gate_id,
                scrub_text(str(exc), limit=300) or type(exc).__name__,
            )
            return

        logger.info(
            "Gate run completed: gate_id=%s status=%s new_findings=%d duration=%.2fs",
            run.gate_id,
            run.status,
            len(run.new_findings),
            run.duration_seconds or 0.0,
        )
```

- [ ] **Step 5: Run the execution tests**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_service.py -v
```

Expected: PASS. Existing API execution tests keep using the project token and unconditional `save()`.

- [ ] **Step 6: Commit**

Only if authorized:

```powershell
git add backend/services/gate/service.py backend/tests/test_gate_service.py
git commit -m "feat(gate): claim GitHub executions and scan PR refs"
```

---

## Task 8: Webhook Processing and the Background Evaluation Loop

**Files:**
- Create: `backend/services/github_app/service.py`
- Test: `backend/tests/test_github_webhook.py`

**Interfaces:**
- Produces: `WebhookProcessingError`, `WebhookResult`, `PullRequestContext`.
- Produces: `valid_event_name`, `valid_delivery_id`, `verify_signature`, `parse_pull_request_event`, `derive_repository_full_name`, `resolve_project_config`, `upsert_installation`, `sync_installations`, `handle_webhook`, `start_github_gate`.
- Consumes: `gate_service.create_github_run`, `gate_service.update_github_run_conditional`, `gate_service.build_github_evaluation_inputs`, `gate_service.github_reset_set_fields`, `gate_service.execute_gate_run`, `checks.start_or_reopen_check`, `checks.publish_check_result`.

The HTTP route contract tests are added in Task 9 together with the router. This task tests the service layer directly so the suite remains runnable before the route exists.

- [ ] **Step 1: Write the failing webhook service tests**

Create `backend/tests/test_github_webhook.py`:

```python
"""Tests for signed GitHub webhook processing and the evaluation loop."""
import hashlib
import hmac
import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from models.gate import GateDecision, GateRun, GateStatus
from models.github_app import GitHubGateConfig, GitHubWebhookDelivery
from services.github_app import service
from services.github_app.client import GitHubAppError
from utils.datetime_utils import utc_now

SHA_A = "a" * 40
SHA_B = "b" * 40


def _payload(action="opened", **overrides):
    payload = {
        "action": action,
        "installation": {"id": 7},
        "repository": {"full_name": "Acme/App"},
        "pull_request": {
            "number": 3,
            "state": "open",
            "draft": False,
            "updated_at": "2026-12-11T10:00:00Z",
            "base": {
                "sha": SHA_A,
                "repo": {"full_name": "Acme/App"},
            },
            "head": {
                "sha": SHA_B,
                "repo": {"full_name": "Fork/App"},
            },
        },
    }
    payload.update(overrides)
    return payload


def _delivery(**overrides):
    values = {
        "delivery_id": "delivery-1",
        "event": "pull_request",
        "action": "opened",
        "status": "accepted",
        "gate_id": None,
        "attempts": 1,
    }
    values.update(overrides)
    return GitHubWebhookDelivery.model_construct(**values)


def _installation_payload(action="created", **overrides):
    payload = {
        "action": action,
        "installation": {
            "id": 7,
            "account": {"login": "acme", "type": "Organization"},
            "repository_selection": "all",
        },
    }
    payload.update(overrides)
    return payload


@pytest.fixture
def configured(monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "github_app_enabled", True)
    monkeypatch.setattr(settings, "github_app_id", "12345")
    monkeypatch.setattr(settings, "github_app_private_key", "key")
    monkeypatch.setattr(settings, "github_webhook_secret", "secret")
    monkeypatch.setattr(settings, "github_host", "github.com")
    monkeypatch.setattr(settings, "github_webhook_max_bytes", 5_000_000)
    return settings


def _signed(body: dict, secret="secret") -> tuple[bytes, dict]:
    raw = json.dumps(body).encode("utf-8")
    digest = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    headers = {
        "X-Hub-Signature-256": f"sha256={digest}",
        "X-GitHub-Event": "pull_request",
        "X-GitHub-Delivery": "delivery-1",
        "Content-Type": "application/json",
    }
    return raw, headers


class TestSignatureAndHeaders:
    def test_signature_round_trip(self, configured):
        raw = b'{"action": "opened"}'
        digest = hmac.new(b"secret", raw, hashlib.sha256).hexdigest()
        assert service.verify_signature(raw, f"sha256={digest}") is True
        assert service.verify_signature(raw, f"sha1={digest}") is False
        assert service.verify_signature(raw, None) is False
        assert service.verify_signature(b"other", f"sha256={digest}") is False

    def test_missing_secret_fails_closed(self, configured, monkeypatch):
        monkeypatch.setattr(configured, "github_webhook_secret", None)
        raw = b"{}"
        digest = hmac.new(b"", raw, hashlib.sha256).hexdigest()
        assert service.verify_signature(raw, f"sha256={digest}") is False

    def test_non_hex_signature_is_rejected(self, configured):
        assert service.verify_signature(b"{}", "sha256=" + "z" * 64) is False

    def test_event_and_delivery_header_patterns(self):
        assert service.valid_event_name("pull_request") is True
        assert service.valid_event_name("installation_repositories") is True
        assert service.valid_event_name("Pull-Request") is False
        assert service.valid_event_name("") is False
        assert service.valid_delivery_id("1234-abcd") is True
        assert service.valid_delivery_id("bad/id") is False
        assert service.valid_delivery_id("") is False


class TestPullRequestParsing:
    def test_supported_actions_are_parsed(self):
        for action in (
            "opened",
            "synchronize",
            "reopened",
            "ready_for_review",
        ):
            context = service.parse_pull_request_event(_payload(action), action)
            assert context is not None
            assert context.repository_full_name == "acme/app"
            assert context.head_repository_full_name == "fork/app"
            assert context.base_sha == SHA_A
            assert context.head_sha == SHA_B

    def test_edited_requires_a_base_change(self):
        assert service.parse_pull_request_event(
            _payload(
                "edited",
                changes={"base": {"sha": {"from": SHA_A}}},
            ),
            "edited",
        )
        assert (
            service.parse_pull_request_event(_payload("edited"), "edited")
            is None
        )

    def test_draft_is_ignored_except_ready_for_review(self):
        opened = _payload()
        opened["pull_request"]["draft"] = True
        assert service.parse_pull_request_event(opened, "opened") is None

        ready = _payload("ready_for_review")
        ready["pull_request"]["draft"] = True
        assert service.parse_pull_request_event(
            ready, "ready_for_review"
        )

    @pytest.mark.parametrize(
        "mutate",
        [
            lambda p: p["pull_request"].update(state="closed"),
            lambda p: p["pull_request"].update(updated_at=None),
            lambda p: p["pull_request"].update(
                updated_at="2026-12-11T10:00:00"
            ),
            lambda p: p["pull_request"]["base"].update(sha="abc"),
            lambda p: p["pull_request"]["head"].update(sha=SHA_A),
            lambda p: p["repository"].update(full_name="Other/App"),
            lambda p: p["installation"].update(id=True),
            lambda p: p["pull_request"]["head"].pop("repo"),
        ],
    )
    def test_malformed_inputs_are_ignored(self, mutate):
        payload = _payload()
        mutate(payload)
        assert service.parse_pull_request_event(payload, "opened") is None

    def test_unknown_action_is_ignored(self):
        assert (
            service.parse_pull_request_event(_payload("closed"), "closed")
            is None
        )


class TestConfigResolution:
    def _context(self):
        return service.PullRequestContext(
            installation_id=7,
            pr_number=3,
            base_sha=SHA_A,
            head_sha=SHA_B,
            repository_full_name="acme/app",
            head_repository_full_name="fork/app",
            event_at=utc_now(),
            action="opened",
        )

    def _config(self):
        return GitHubGateConfig.model_construct(
            project_id="project-1",
            installation_id=7,
            repository_full_name="acme/app",
            enabled=True,
            check_name="ONYX Security Gate",
        )

    def test_https_project_url_derives_a_canonical_name(self, configured):
        assert (
            service.derive_repository_full_name(
                "https://github.com/Acme/App.git"
            )
            == "acme/app"
        )

    @pytest.mark.parametrize(
        "url",
        [
            "http://github.com/acme/app",
            "git@github.com:acme/app.git",
            "https://gitlab.com/acme/app",
            "https://github.com/acme",
            "https://user:pass@github.com/acme/app",
            "https://github.com/acme/app?ref=main",
        ],
    )
    def test_non_https_or_foreign_urls_are_rejected(self, configured, url):
        with pytest.raises(ValueError):
            service.derive_repository_full_name(url)

    async def test_unknown_config_is_ignored(self, monkeypatch):
        monkeypatch.setattr(
            service.GitHubGateConfig,
            "find_one",
            AsyncMock(return_value=None),
        )
        assert await service.resolve_project_config(self._context()) is None

    async def test_mismatched_project_url_disables_the_config(
        self, monkeypatch
    ):
        config = MagicMock()
        config.repository_full_name = "other/app"
        config.enabled = True
        config.save = AsyncMock()
        project = MagicMock()
        project.repository.url = "https://github.com/acme/app"
        monkeypatch.setattr(
            service.GitHubGateConfig,
            "find_one",
            AsyncMock(return_value=config),
        )
        monkeypatch.setattr(
            service.Project, "get", AsyncMock(return_value=project)
        )

        assert await service.resolve_project_config(self._context()) is None
        assert config.enabled is False
        config.save.assert_awaited_once()

    async def test_missing_project_disables_the_config(self, monkeypatch):
        config = self._config()
        config.save = AsyncMock()
        monkeypatch.setattr(
            service.GitHubGateConfig,
            "find_one",
            AsyncMock(return_value=config),
        )
        monkeypatch.setattr(
            service.Project, "get", AsyncMock(return_value=None)
        )

        assert await service.resolve_project_config(self._context()) is None
        assert config.enabled is False
        config.save.assert_awaited_once()

    async def test_missing_installation_is_ignored(self, monkeypatch):
        project = MagicMock()
        project.repository.url = "https://github.com/acme/app"
        monkeypatch.setattr(
            service.GitHubGateConfig,
            "find_one",
            AsyncMock(return_value=self._config()),
        )
        monkeypatch.setattr(
            service.Project, "get", AsyncMock(return_value=project)
        )
        monkeypatch.setattr(
            service.GitHubInstallation,
            "find_one",
            AsyncMock(return_value=None),
        )
        assert await service.resolve_project_config(self._context()) is None

    async def test_suspended_installation_is_ignored(self, monkeypatch):
        project = MagicMock()
        project.repository.url = "https://github.com/acme/app"
        installation = MagicMock(suspended_at=utc_now())
        monkeypatch.setattr(
            service.GitHubGateConfig,
            "find_one",
            AsyncMock(return_value=self._config()),
        )
        monkeypatch.setattr(
            service.Project, "get", AsyncMock(return_value=project)
        )
        monkeypatch.setattr(
            service.GitHubInstallation,
            "find_one",
            AsyncMock(return_value=installation),
        )
        assert await service.resolve_project_config(self._context()) is None

    async def test_resolved_config_returns_the_installation(
        self, monkeypatch
    ):
        project = MagicMock()
        project.repository.url = "https://github.com/acme/app"
        installation = MagicMock()
        installation.suspended_at = None
        monkeypatch.setattr(
            service.GitHubGateConfig,
            "find_one",
            AsyncMock(return_value=self._config()),
        )
        monkeypatch.setattr(
            service.Project, "get", AsyncMock(return_value=project)
        )
        monkeypatch.setattr(
            service.GitHubInstallation,
            "find_one",
            AsyncMock(return_value=installation),
        )

        resolved = await service.resolve_project_config(self._context())

        assert resolved is not None
        assert resolved[0] is project
        assert resolved[2] is installation


class TestInstallationEvents:
    async def test_installation_created_is_upserted_and_ignored(
        self, monkeypatch
    ):
        delivery = _delivery()
        monkeypatch.setattr(
            service, "_insert_delivery", AsyncMock(return_value=delivery)
        )
        upsert = AsyncMock()
        monkeypatch.setattr(service, "upsert_installation", upsert)
        update = AsyncMock()
        monkeypatch.setattr(service, "_update_delivery", update)

        result = await service.handle_webhook(
            "installation", "delivery-2", _installation_payload()
        )

        assert result.status == "ignored"
        upsert.assert_awaited_once()
        update.assert_awaited_once_with(delivery, status="ignored")

    async def test_removed_repository_disables_matching_configs(
        self, monkeypatch
    ):
        delivery = _delivery()
        collection = MagicMock()
        collection.update_many = AsyncMock()
        monkeypatch.setattr(
            service.GitHubGateConfig,
            "get_motor_collection",
            classmethod(lambda cls: collection),
        )
        monkeypatch.setattr(
            service, "_insert_delivery", AsyncMock(return_value=delivery)
        )
        monkeypatch.setattr(service, "_update_delivery", AsyncMock())

        result = await service.handle_webhook(
            "installation_repositories",
            "delivery-3",
            {
                "action": "removed",
                "installation": {"id": 7},
                "repositories_removed": [
                    {"full_name": "Acme/App"},
                    {"full_name": "bad"},
                ],
            },
        )

        assert result.status == "ignored"
        filter_doc, update = collection.update_many.await_args.args
        assert filter_doc["installation_id"] == 7
        assert filter_doc["repository_full_name"] == {"$in": ["acme/app"]}
        assert update["$set"]["enabled"] is False

    async def test_malformed_installation_is_ignored(self, monkeypatch):
        delivery = _delivery()
        monkeypatch.setattr(
            service, "_insert_delivery", AsyncMock(return_value=delivery)
        )
        update = AsyncMock()
        monkeypatch.setattr(service, "_update_delivery", update)

        result = await service.handle_webhook(
            "installation",
            "delivery-4",
            {"action": "created", "installation": {"id": 7}},
        )

        assert result.status == "ignored"
        update.assert_awaited_once_with(delivery, status="ignored")


class TestDeliveryHandling:
    async def test_pull_request_is_persisted_before_acknowledgement(
        self, monkeypatch
    ):
        delivery = _delivery()
        run = GateRun.model_construct(
            gate_id="gate-1",
            project_id="project-1",
            repository_url="https://github.com/acme/app",
            base_sha=SHA_A,
            head_sha=SHA_B,
            policy_hash="hash",
            idempotency_key="key",
            created_by="system:github-app",
        )
        monkeypatch.setattr(
            service, "_insert_delivery", AsyncMock(return_value=delivery)
        )
        monkeypatch.setattr(
            service,
            "parse_pull_request_event",
            MagicMock(return_value=MagicMock()),
        )
        monkeypatch.setattr(
            service,
            "resolve_project_config",
            AsyncMock(return_value=(MagicMock(), MagicMock(), MagicMock())),
        )
        create = AsyncMock(return_value=(run, True))
        monkeypatch.setattr(
            service.gate_service, "create_github_run", create
        )
        update = AsyncMock()
        monkeypatch.setattr(service, "_update_delivery", update)

        result = await service.handle_webhook(
            "pull_request", "delivery-1", _payload()
        )

        assert result == service.WebhookResult(
            "accepted", "gate-1", True, "delivery-1"
        )
        update.assert_awaited_once_with(delivery, gate_id="gate-1")

    async def test_published_duplicate_is_not_reprocessed(
        self, monkeypatch
    ):
        existing = _delivery(status="accepted", gate_id="gate-1")
        published = GateRun.model_construct(
            gate_id="gate-1",
            project_id="project-1",
            repository_url="https://github.com/acme/app",
            base_sha=SHA_A,
            head_sha=SHA_B,
            policy_hash="hash",
            idempotency_key="key",
            created_by="system:github-app",
            trigger="github_app",
            status=GateStatus.PASSED,
            decision=GateDecision.PASS,
            github_check_published_at=utc_now(),
        )
        monkeypatch.setattr(
            service, "_insert_delivery", AsyncMock(return_value=None)
        )
        monkeypatch.setattr(
            service.GitHubWebhookDelivery,
            "find_one",
            AsyncMock(return_value=existing),
        )
        monkeypatch.setattr(
            service.GateRun,
            "find_one",
            AsyncMock(return_value=published),
        )
        reset = AsyncMock()
        monkeypatch.setattr(service, "_reset_delivery", reset)

        result = await service.handle_webhook(
            "pull_request", "delivery-1", _payload()
        )

        assert result.status == "duplicate"
        reset.assert_not_awaited()

    async def test_error_delivery_is_reprocessed(self, monkeypatch):
        existing = _delivery(status="error", gate_id="gate-1")
        reset = _delivery(status="accepted", attempts=2)
        run = GateRun.model_construct(
            gate_id="gate-2",
            project_id="project-1",
            repository_url="https://github.com/acme/app",
            base_sha=SHA_A,
            head_sha=SHA_B,
            policy_hash="hash",
            idempotency_key="key",
            created_by="system:github-app",
        )
        monkeypatch.setattr(
            service, "_insert_delivery", AsyncMock(return_value=None)
        )
        monkeypatch.setattr(
            service.GitHubWebhookDelivery,
            "find_one",
            AsyncMock(return_value=existing),
        )
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=None)
        )
        monkeypatch.setattr(
            service,
            "_reset_delivery",
            AsyncMock(return_value=reset),
        )
        monkeypatch.setattr(
            service,
            "parse_pull_request_event",
            MagicMock(return_value=MagicMock()),
        )
        monkeypatch.setattr(
            service,
            "resolve_project_config",
            AsyncMock(return_value=(MagicMock(), MagicMock(), MagicMock())),
        )
        monkeypatch.setattr(
            service.gate_service,
            "create_github_run",
            AsyncMock(return_value=(run, False)),
        )
        monkeypatch.setattr(service, "_update_delivery", AsyncMock())

        result = await service.handle_webhook(
            "pull_request", "delivery-1", _payload()
        )

        assert result.status == "accepted"
        assert result.delivery_id == "delivery-1"

    async def test_failure_marks_the_delivery_error(self, monkeypatch):
        delivery = _delivery()
        monkeypatch.setattr(
            service, "_insert_delivery", AsyncMock(return_value=delivery)
        )
        monkeypatch.setattr(
            service,
            "parse_pull_request_event",
            MagicMock(side_effect=RuntimeError("boom")),
        )
        mark_error = AsyncMock()
        monkeypatch.setattr(service, "_mark_delivery_error", mark_error)

        with pytest.raises(service.WebhookProcessingError):
            await service.handle_webhook(
                "pull_request", "delivery-1", _payload()
            )

        mark_error.assert_awaited_once_with("delivery-1")

    async def test_ping_does_not_create_a_delivery_record(self, monkeypatch):
        insert = AsyncMock()
        monkeypatch.setattr(service, "_insert_delivery", insert)
        result = await service.handle_webhook("ping", "delivery-1", {})
        assert result.status == "ignored"
        insert.assert_not_awaited()

    async def test_other_events_are_ignored_after_dedupe(
        self, monkeypatch
    ):
        delivery = _delivery()
        monkeypatch.setattr(
            service, "_insert_delivery", AsyncMock(return_value=delivery)
        )
        update = AsyncMock()
        monkeypatch.setattr(service, "_update_delivery", update)

        result = await service.handle_webhook(
            "check_run", "delivery-5", {"action": "created"}
        )

        assert result.status == "ignored"
        update.assert_awaited_once_with(delivery, status="ignored")


class FakeCollection:
    def __init__(self, results):
        self.results = list(results)
        self.calls = []

    async def find_one_and_update(
        self, filter_doc, update_doc, return_document=None
    ):
        self.calls.append((filter_doc, update_doc))
        if not self.results:
            return None
        return self.results.pop(0)


def _queued_run(**overrides):
    values = {
        "gate_id": "gate-1",
        "project_id": "project-1",
        "repository_url": "https://github.com/acme/app",
        "base_sha": SHA_A,
        "head_sha": SHA_B,
        "policy_hash": "hash",
        "idempotency_key": "key",
        "created_by": "system:github-app",
        "trigger": "github_app",
        "status": GateStatus.QUEUED,
        "github_installation_id": 7,
        "github_pr_number": 3,
        "github_repository_full_name": "acme/app",
        "github_check_name": "ONYX Security Gate",
    }
    values.update(overrides)
    return GateRun.model_construct(**values)


class TestBackgroundEvaluation:
    def _patch_collection(self, monkeypatch, results):
        collection = FakeCollection(results)
        monkeypatch.setattr(
            GateRun,
            "get_motor_collection",
            classmethod(lambda cls: collection),
        )
        return collection

    async def test_check_creation_failure_fails_the_run_and_delivery(
        self, monkeypatch
    ):
        queued = _queued_run()
        failed = _queued_run(
            status=GateStatus.ERROR,
            decision=GateDecision.ERROR,
            error_message="GitHub is down",
            completed_at=utc_now(),
        )
        collection = self._patch_collection(
            monkeypatch,
            [
                queued.model_dump(mode="python"),
                failed.model_dump(mode="python"),
            ],
        )
        monkeypatch.setattr(
            GateRun, "find_one", AsyncMock(return_value=queued)
        )
        monkeypatch.setattr(
            service.checks,
            "start_or_reopen_check",
            AsyncMock(side_effect=GitHubAppError(500, "GitHub is down")),
        )
        mark_error = AsyncMock()
        monkeypatch.setattr(service, "_mark_delivery_error", mark_error)
        execute = AsyncMock()
        monkeypatch.setattr(
            service.gate_service, "execute_gate_run", execute
        )

        await service.start_github_gate("gate-1", "delivery-1")

        _claim_filter, claim_update = collection.calls[0]
        assert claim_update["$set"]["status"] == "running"
        assert claim_update["$set"]["execution_token"]
        _error_filter, error_update = collection.calls[1]
        assert error_update["$set"]["status"] == "error"
        assert error_update["$set"]["decision"] == "error"
        assert error_update["$set"]["execution_token"] is None
        assert error_update["$set"]["github_check_published_at"] is None
        mark_error.assert_awaited_once_with("delivery-1")
        execute.assert_not_awaited()

    async def test_terminal_unpublished_run_is_published_without_scanning(
        self, monkeypatch
    ):
        terminal = _queued_run(
            status=GateStatus.PASSED,
            decision=GateDecision.PASS,
            completed_at=utc_now(),
        )
        monkeypatch.setattr(
            GateRun, "find_one", AsyncMock(return_value=terminal)
        )
        publish = AsyncMock()
        monkeypatch.setattr(
            service.checks, "publish_check_result", publish
        )
        execute = AsyncMock()
        monkeypatch.setattr(
            service.gate_service, "execute_gate_run", execute
        )

        await service.start_github_gate("gate-1")

        publish.assert_awaited_once_with(terminal)
        execute.assert_not_awaited()

    async def test_published_terminal_run_is_not_published_again(
        self, monkeypatch
    ):
        terminal = _queued_run(
            status=GateStatus.FAILED,
            decision=GateDecision.FAIL,
            completed_at=utc_now(),
            github_check_published_at=utc_now(),
        )
        monkeypatch.setattr(
            GateRun, "find_one", AsyncMock(return_value=terminal)
        )
        publish = AsyncMock()
        monkeypatch.setattr(
            service.checks, "publish_check_result", publish
        )

        await service.start_github_gate("gate-1")

        publish.assert_not_awaited()

    async def test_wrong_trigger_is_ignored(self, monkeypatch):
        run = _queued_run(trigger="api")
        monkeypatch.setattr(
            GateRun, "find_one", AsyncMock(return_value=run)
        )
        claim = AsyncMock()
        monkeypatch.setattr(
            service.gate_service,
            "update_github_run_conditional",
            claim,
        )

        await service.start_github_gate("gate-1")

        claim.assert_not_awaited()
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_github_webhook.py -v
```

Expected: FAIL with `ModuleNotFoundError: services.github_app.service`.

- [ ] **Step 3: Create `backend/services/github_app/service.py`**

```python
"""Signed GitHub webhook processing and background gate evaluation."""
import hashlib
import hmac
import logging
import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from urllib.parse import urlparse

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from config import settings
from models.gate import GateDecision, GateRun, GateStatus
from models.github_app import (
    GitHubGateConfig,
    GitHubInstallation,
    GitHubWebhookDelivery,
    normalize_full_name,
)
from models.project import Project
from services.gate import service as gate_service
from services.github_app import checks
from services.github_app.client import GitHubAppError, github_app_client
from utils.datetime_utils import ensure_utc, utc_now
from utils.scrub import scrub_text

logger = logging.getLogger(__name__)

EVENT_RE = re.compile(r"^[a-z_]{1,64}$")
DELIVERY_RE = re.compile(r"^[A-Za-z0-9-]{1,64}$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
PULL_REQUEST_ACTIONS = {
    "opened",
    "synchronize",
    "reopened",
    "ready_for_review",
    "edited",
}
TERMINAL_STATUSES = (
    GateStatus.PASSED,
    GateStatus.FAILED,
    GateStatus.ERROR,
)
CHECK_SETUP_FAILED_REASON = "GitHub check setup failed"
REEVALUATION_LIMIT_REASON = "GitHub gate re-evaluation limit exceeded"


class WebhookProcessingError(Exception):
    """Webhook processing failed and a manual redelivery may retry it."""


@dataclass
class WebhookResult:
    status: str
    gate_id: Optional[str] = None
    should_start: bool = False
    delivery_id: Optional[str] = None


@dataclass
class PullRequestContext:
    installation_id: int
    pr_number: int
    base_sha: str
    head_sha: str
    repository_full_name: str
    head_repository_full_name: str
    event_at: datetime
    action: str


def valid_event_name(value: str) -> bool:
    return bool(EVENT_RE.fullmatch(value or ""))


def valid_delivery_id(value: str) -> bool:
    return bool(DELIVERY_RE.fullmatch(value or ""))


def verify_signature(raw_body: bytes, signature: Optional[str]) -> bool:
    secret = settings.github_webhook_secret
    if not secret or not signature or not signature.startswith("sha256="):
        return False
    provided = signature[len("sha256=") :]
    if len(provided) != 64 or any(
        char not in "0123456789abcdefABCDEF" for char in provided
    ):
        return False
    expected = hmac.new(
        secret.encode("utf-8"), raw_body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, provided.lower())


def _parse_iso_utc(value) -> Optional[datetime]:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return ensure_utc(parsed)


def _installation_id(payload: dict) -> Optional[int]:
    installation = payload.get("installation")
    if not isinstance(installation, dict):
        return None
    value = installation.get("id")
    if not isinstance(value, int) or isinstance(value, bool):
        return None
    return value


def parse_pull_request_event(
    payload: dict, action: Optional[str]
) -> Optional[PullRequestContext]:
    """Validate a pull request event; return ``None`` when it is ignored."""
    if action not in PULL_REQUEST_ACTIONS:
        return None
    if action == "edited":
        changes = payload.get("changes")
        if not isinstance(changes, dict) or "base" not in changes:
            return None

    pull_request = payload.get("pull_request")
    repository = payload.get("repository")
    if not isinstance(pull_request, dict) or not isinstance(repository, dict):
        return None
    if pull_request.get("state") != "open":
        return None
    draft = pull_request.get("draft")
    if not isinstance(draft, bool):
        draft = False
    if draft and action != "ready_for_review":
        return None

    installation_id = _installation_id(payload)
    if installation_id is None:
        return None

    pr_number = pull_request.get("number")
    if (
        not isinstance(pr_number, int)
        or isinstance(pr_number, bool)
        or pr_number <= 0
    ):
        return None

    base = pull_request.get("base")
    head = pull_request.get("head")
    if not isinstance(base, dict) or not isinstance(head, dict):
        return None
    base_repo = base.get("repo")
    head_repo = head.get("repo")
    if not isinstance(base_repo, dict) or not isinstance(head_repo, dict):
        return None

    try:
        base_name = normalize_full_name(base_repo.get("full_name"))
        payload_name = normalize_full_name(repository.get("full_name"))
        head_name = normalize_full_name(head_repo.get("full_name"))
    except (ValueError, AttributeError, TypeError):
        return None
    if base_name != payload_name:
        return None

    base_sha = base.get("sha")
    head_sha = head.get("sha")
    if (
        not isinstance(base_sha, str)
        or not SHA_RE.fullmatch(base_sha)
        or not isinstance(head_sha, str)
        or not SHA_RE.fullmatch(head_sha)
        or base_sha == head_sha
    ):
        return None

    event_at = _parse_iso_utc(pull_request.get("updated_at"))
    if event_at is None:
        return None

    return PullRequestContext(
        installation_id=installation_id,
        pr_number=pr_number,
        base_sha=base_sha,
        head_sha=head_sha,
        repository_full_name=base_name,
        head_repository_full_name=head_name,
        event_at=event_at,
        action=action,
    )


def derive_repository_full_name(url: str) -> str:
    """Derive ``owner/repo`` from an HTTPS GitHub project URL."""
    parsed = urlparse((url or "").strip())
    if parsed.scheme.lower() != "https":
        raise ValueError("Project repository URL must use https://")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError(
            "Project repository URL must be a plain repository URL"
        )
    if (parsed.hostname or "").lower() != settings.github_host.lower():
        raise ValueError(
            "Project repository URL is not on the configured GitHub host"
        )
    path = parsed.path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    parts = path.split("/")
    if len(parts) != 2 or any(not part for part in parts):
        raise ValueError("Project repository URL must identify owner/repo")
    return normalize_full_name("/".join(parts))


def _installation_metadata(installation) -> Optional[dict]:
    if not isinstance(installation, dict):
        return None
    installation_id = installation.get("id")
    if not isinstance(installation_id, int) or isinstance(
        installation_id, bool
    ):
        return None
    account = installation.get("account")
    if not isinstance(account, dict):
        return None
    login = account.get("login")
    account_type = account.get("type")
    selection = installation.get("repository_selection")
    if (
        not isinstance(login, str)
        or not login.strip()
        or not isinstance(account_type, str)
        or not account_type.strip()
        or selection not in ("all", "selected")
    ):
        return None
    raw_suspended = installation.get("suspended_at")
    suspended_at = None
    if raw_suspended:
        suspended_at = _parse_iso_utc(raw_suspended)
        if suspended_at is None:
            return None
    return {
        "installation_id": installation_id,
        "account_login": login.strip(),
        "account_type": account_type.strip(),
        "repository_selection": selection,
        "suspended_at": suspended_at,
    }


async def upsert_installation(
    metadata: dict,
    *,
    suspended_at: Optional[datetime] = None,
) -> GitHubInstallation:
    """Upsert installation metadata without ever storing a token."""
    value = dict(metadata)
    if suspended_at is not None:
        value["suspended_at"] = suspended_at
    existing = await GitHubInstallation.find_one(
        {"installation_id": value["installation_id"]}
    )
    if existing is None:
        document = GitHubInstallation(**value, updated_at=utc_now())
        try:
            await document.insert()
            return document
        except DuplicateKeyError:
            existing = await GitHubInstallation.find_one(
                {"installation_id": value["installation_id"]}
            )
            if existing is None:
                raise
    for field in (
        "account_login",
        "account_type",
        "repository_selection",
        "suspended_at",
    ):
        setattr(existing, field, value.get(field))
    existing.updated_at = utc_now()
    await existing.save()
    return existing


async def _disable_installation_configs(installation_id: int) -> None:
    await GitHubGateConfig.get_motor_collection().update_many(
        {"installation_id": installation_id, "enabled": True},
        {"$set": {"enabled": False, "updated_at": utc_now()}},
    )


async def _handle_installation_event(
    action: Optional[str], payload: dict
) -> bool:
    if action not in ("created", "deleted", "suspended", "unsuspended"):
        return False
    metadata = _installation_metadata(payload.get("installation"))
    if metadata is None:
        return False
    installation_id = metadata["installation_id"]

    if action == "created":
        await upsert_installation(metadata)
        return True
    if action == "deleted":
        existing = await GitHubInstallation.find_one(
            {"installation_id": installation_id}
        )
        if existing is not None:
            await existing.delete()
        await _disable_installation_configs(installation_id)
        github_app_client.invalidate_installation_token(installation_id)
        return True
    if action == "suspended":
        existing = await GitHubInstallation.find_one(
            {"installation_id": installation_id}
        )
        if existing is not None:
            existing.suspended_at = utc_now()
            existing.updated_at = utc_now()
            await existing.save()
        github_app_client.invalidate_installation_token(installation_id)
        return True

    existing = await GitHubInstallation.find_one(
        {"installation_id": installation_id}
    )
    if existing is not None:
        existing.suspended_at = None
        existing.updated_at = utc_now()
        await existing.save()
    return True


async def _handle_installation_repositories(
    action: Optional[str], payload: dict
) -> bool:
    if action != "removed":
        return False
    installation_id = _installation_id(payload)
    if installation_id is None:
        return False
    repositories = payload.get("repositories_removed")
    if not isinstance(repositories, list):
        return False
    names = []
    for repository in repositories:
        if not isinstance(repository, dict):
            continue
        try:
            names.append(normalize_full_name(repository.get("full_name")))
        except (ValueError, AttributeError, TypeError):
            continue
    if not names:
        return False
    await GitHubGateConfig.get_motor_collection().update_many(
        {
            "installation_id": installation_id,
            "repository_full_name": {"$in": names},
        },
        {"$set": {"enabled": False, "updated_at": utc_now()}},
    )
    return True


async def sync_installations() -> int:
    """Sync installation metadata; no writes occur if listing is invalid."""
    items = await github_app_client.list_installations()
    metadata = []
    for item in items:
        parsed = _installation_metadata(item)
        if parsed is None:
            raise GitHubAppError(
                None, "GitHub App returned invalid installation data"
            )
        metadata.append(parsed)

    seen = set()
    for parsed in metadata:
        await upsert_installation(parsed)
        seen.add(parsed["installation_id"])

    now = utc_now()
    for existing in await GitHubInstallation.find_all().to_list():
        if existing.installation_id in seen or existing.suspended_at is not None:
            continue
        existing.suspended_at = now
        existing.updated_at = now
        await existing.save()
        github_app_client.invalidate_installation_token(
            existing.installation_id
        )
    return len(seen)


async def _disable_config(config: GitHubGateConfig, reason: str) -> None:
    logger.warning(
        "Disabling GitHub gate config for project=%s: %s",
        config.project_id,
        reason,
    )
    config.enabled = False
    config.updated_at = utc_now()
    await config.save()


async def resolve_project_config(
    context: PullRequestContext,
) -> Optional[tuple[Project, GitHubGateConfig, GitHubInstallation]]:
    """Resolve the enabled config, project, and installation for an event."""
    config = await GitHubGateConfig.find_one(
        {
            "installation_id": context.installation_id,
            "repository_full_name": context.repository_full_name,
            "enabled": True,
        }
    )
    if config is None:
        return None

    try:
        project = await Project.get(config.project_id)
    except Exception:
        project = None
    if project is None:
        await _disable_config(config, "project no longer exists")
        return None

    try:
        derived = derive_repository_full_name(project.repository.url)
    except ValueError as exc:
        await _disable_config(config, str(exc))
        return None
    if derived != config.repository_full_name:
        await _disable_config(config, "project repository no longer matches")
        return None

    installation = await GitHubInstallation.find_one(
        {"installation_id": context.installation_id}
    )
    if installation is None or installation.suspended_at is not None:
        return None
    return project, config, installation


async def _insert_delivery(
    delivery_id: str, event: str, action: Optional[str]
) -> Optional[GitHubWebhookDelivery]:
    delivery = GitHubWebhookDelivery(
        delivery_id=delivery_id,
        event=event,
        action=action,
        status="accepted",
    )
    try:
        await delivery.insert()
        return delivery
    except DuplicateKeyError:
        return None


def _delivery_reprocessable(
    delivery: GitHubWebhookDelivery, run: Optional[GateRun]
) -> bool:
    if delivery.status == "error":
        return True
    if delivery.status == "accepted" and delivery.gate_id is None:
        return True
    if delivery.gate_id is None:
        return False
    if run is None:
        return True
    if run.status == GateStatus.ERROR:
        return True
    return (
        run.trigger == gate_service.GITHUB_TRIGGER
        and run.status in TERMINAL_STATUSES
        and run.github_check_published_at is None
    )


async def _reset_delivery(
    delivery: GitHubWebhookDelivery, action: Optional[str]
) -> Optional[GitHubWebhookDelivery]:
    document = (
        await GitHubWebhookDelivery.get_motor_collection().find_one_and_update(
            {
                "delivery_id": delivery.delivery_id,
                "status": delivery.status,
                "gate_id": delivery.gate_id,
            },
            {
                "$set": {
                    "status": "accepted",
                    "gate_id": None,
                    "action": action,
                },
                "$inc": {"attempts": 1},
            },
            return_document=ReturnDocument.AFTER,
        )
    )
    if document is None:
        return None
    return GitHubWebhookDelivery.model_validate(document)


async def _update_delivery(
    delivery: GitHubWebhookDelivery, **fields
) -> None:
    for field, value in fields.items():
        setattr(delivery, field, value)
    try:
        await delivery.save()
    except Exception as exc:
        logger.warning(
            "GitHub delivery update failed: delivery=%s error=%s",
            delivery.delivery_id,
            scrub_text(str(exc), limit=200) or type(exc).__name__,
        )


async def _mark_delivery_error(delivery_id: str) -> None:
    delivery = await GitHubWebhookDelivery.find_one(
        {"delivery_id": delivery_id}
    )
    if delivery is None:
        return
    delivery.status = "error"
    try:
        await delivery.save()
    except Exception as exc:
        logger.warning(
            "GitHub delivery error update failed: delivery=%s error=%s",
            delivery_id,
            scrub_text(str(exc), limit=200) or type(exc).__name__,
        )


async def handle_webhook(
    event: str, delivery_id: str, payload: dict
) -> WebhookResult:
    """Process one signed delivery after the route validates the signature."""
    if event == "ping":
        return WebhookResult("ignored")

    action = payload.get("action")
    if not isinstance(action, str):
        action = None

    delivery = await _insert_delivery(delivery_id, event, action)
    if delivery is None:
        existing = await GitHubWebhookDelivery.find_one(
            {"delivery_id": delivery_id}
        )
        if existing is None:
            return WebhookResult("duplicate")
        run = None
        if existing.gate_id:
            run = await GateRun.find_one({"gate_id": existing.gate_id})
        if not _delivery_reprocessable(existing, run):
            return WebhookResult("duplicate")
        delivery = await _reset_delivery(existing, action)
        if delivery is None:
            return WebhookResult("duplicate")

    try:
        if event == "installation":
            await _handle_installation_event(action, payload)
            await _update_delivery(delivery, status="ignored")
            return WebhookResult("ignored", delivery_id=delivery_id)
        if event == "installation_repositories":
            await _handle_installation_repositories(action, payload)
            await _update_delivery(delivery, status="ignored")
            return WebhookResult("ignored", delivery_id=delivery_id)
        if event != "pull_request":
            await _update_delivery(delivery, status="ignored")
            return WebhookResult("ignored", delivery_id=delivery_id)

        context = parse_pull_request_event(payload, action)
        if context is None:
            await _update_delivery(delivery, status="ignored")
            return WebhookResult("ignored", delivery_id=delivery_id)

        resolved = await resolve_project_config(context)
        if resolved is None:
            await _update_delivery(delivery, status="ignored")
            return WebhookResult("ignored", delivery_id=delivery_id)

        project, config, _installation = resolved
        run, should_start = await gate_service.create_github_run(
            project=project,
            config=config,
            base_sha=context.base_sha,
            head_sha=context.head_sha,
            pr_number=context.pr_number,
            repository_full_name=context.repository_full_name,
            installation_id=context.installation_id,
            event_at=context.event_at,
        )
        await _update_delivery(delivery, gate_id=run.gate_id)
        return WebhookResult(
            "accepted",
            run.gate_id,
            should_start,
            delivery_id,
        )
    except Exception as exc:
        logger.error(
            "GitHub webhook processing failed: delivery=%s event=%s error=%s",
            delivery_id,
            event,
            scrub_text(str(exc), limit=300) or type(exc).__name__,
        )
        await _mark_delivery_error(delivery_id)
        raise WebhookProcessingError("Webhook processing failed") from None


def _terminal_error_fields(
    *,
    reason: str,
    message: str,
    completed_at: datetime,
    duration_seconds: Optional[float] = None,
) -> dict:
    return {
        "status": GateStatus.ERROR.value,
        "decision": GateDecision.ERROR.value,
        "reason": reason,
        "error_message": scrub_text(message, limit=1000) or reason,
        "new_findings": [],
        "scanner_errors": [],
        "scanners_used": [],
        "changed_files_count": 0,
        "base_findings_count": 0,
        "head_findings_count": 0,
        "ignored_findings_count": 0,
        "completed_at": completed_at,
        "duration_seconds": duration_seconds,
        "github_check_published_at": None,
        "github_publish_token": None,
        "github_publish_claimed_at": None,
        "github_pending": None,
        "execution_token": None,
    }


async def _fail_running(
    run: GateRun,
    execution_token: str,
    message: str,
    delivery_id: Optional[str],
) -> Optional[GateRun]:
    completed_at = utc_now()
    duration = None
    if run.started_at is not None:
        duration = (
            completed_at - ensure_utc(run.started_at)
        ).total_seconds()
    updated = await gate_service.update_github_run_conditional(
        {
            "gate_id": run.gate_id,
            "status": GateStatus.RUNNING.value,
            "execution_token": execution_token,
        },
        {
            "$set": _terminal_error_fields(
                reason=CHECK_SETUP_FAILED_REASON,
                message=message,
                completed_at=completed_at,
                duration_seconds=duration,
            )
        },
    )
    if updated is not None and delivery_id is not None:
        await _mark_delivery_error(delivery_id)
    return updated


async def _clear_stale_pending(run: GateRun) -> Optional[GateRun]:
    return await gate_service.update_github_run_conditional(
        {
            "gate_id": run.gate_id,
            "status": run.status.value,
            "completed_at": run.completed_at,
            "github_pending.event_at": run.github_pending.event_at,
            "github_pending.base_sha": run.github_pending.base_sha,
        },
        {"$set": {"github_pending": None}},
    )


async def _apply_pending(run: GateRun) -> str:
    """Apply or clear a pending snapshot. Returns reload/return/published."""
    pending = run.github_pending
    if pending is None:
        return "return"

    if (
        run.github_event_at is not None
        and ensure_utc(pending.event_at) <= ensure_utc(run.github_event_at)
    ):
        await _clear_stale_pending(run)
        # A miss means a newer pending snapshot or a new attempt arrived;
        # reload and let the loop apply the current stored state.
        return "reload"

    if run.github_reevaluation_count < gate_service.GITHUB_REEVALUATION_LIMIT:
        inputs = gate_service.build_github_evaluation_inputs(
            repository_url=run.repository_url,
            base_sha=pending.base_sha,
            head_sha=run.head_sha,
            policy=pending.policy,
            check_name=run.github_check_name or "",
            installation_id=pending.installation_id,
            pr_number=pending.pr_number,
            event_at=pending.event_at,
        )
        await gate_service.update_github_run_conditional(
            {
                "gate_id": run.gate_id,
                "status": run.status.value,
                "completed_at": run.completed_at,
                "idempotency_key": run.idempotency_key,
                "github_pending.event_at": pending.event_at,
                "github_pending.base_sha": pending.base_sha,
            },
            {
                "$set": gate_service.github_reset_set_fields(
                    inputs, run.github_reevaluation_count + 1
                )
            },
        )
        return "reload"

    completed_at = utc_now()
    updated = await gate_service.update_github_run_conditional(
        {
            "gate_id": run.gate_id,
            "status": run.status.value,
            "completed_at": run.completed_at,
            "idempotency_key": run.idempotency_key,
            "github_pending.event_at": pending.event_at,
            "github_pending.base_sha": pending.base_sha,
        },
        {
            "$set": _terminal_error_fields(
                reason=REEVALUATION_LIMIT_REASON,
                message=(
                    "Too many pull request updates arrived during evaluation"
                ),
                completed_at=completed_at,
            )
        },
    )
    if updated is None:
        return "return"
    await checks.publish_check_result(updated)
    return "published"


async def start_github_gate(
    gate_id: str, delivery_id: Optional[str] = None
) -> None:
    """Claim, scan, and publish one GitHub gate context until it settles."""
    while True:
        run = await GateRun.find_one({"gate_id": gate_id})
        if run is None or run.trigger != gate_service.GITHUB_TRIGGER:
            return

        if run.status == GateStatus.QUEUED:
            execution_token = str(uuid.uuid4())
            claimed = await gate_service.update_github_run_conditional(
                {
                    "gate_id": gate_id,
                    "status": GateStatus.QUEUED.value,
                },
                {
                    "$set": {
                        "status": GateStatus.RUNNING.value,
                        "execution_token": execution_token,
                        "started_at": utc_now(),
                        "github_publish_token": None,
                        "github_publish_claimed_at": None,
                    }
                },
            )
            if claimed is None:
                run = await GateRun.find_one({"gate_id": gate_id})
                if (
                    run is None
                    or run.trigger != gate_service.GITHUB_TRIGGER
                ):
                    return
                if run.status == GateStatus.QUEUED:
                    # The reset that produced this state scheduled its own
                    # task; do not claim work another task owns.
                    return
            else:
                run = claimed
                try:
                    check_id = await checks.start_or_reopen_check(run)
                except Exception as exc:
                    await _fail_running(
                        run,
                        execution_token,
                        str(exc),
                        delivery_id,
                    )
                    return

                try:
                    persisted = (
                        await gate_service.update_github_run_conditional(
                            {
                                "gate_id": gate_id,
                                "status": GateStatus.RUNNING.value,
                                "execution_token": execution_token,
                            },
                            {
                                "$set": {
                                    "github_check_run_id": check_id,
                                    "github_check_published_at": None,
                                }
                            },
                        )
                    )
                except Exception:
                    updated = await _fail_running(
                        run,
                        execution_token,
                        "Failed to persist the GitHub check run",
                        None,
                    )
                    if updated is not None:
                        await checks.publish_check_result(updated)
                    return
                if persisted is None:
                    return

                await gate_service.execute_gate_run(
                    gate_id, execution_token=execution_token
                )
                continue

        if run.status == GateStatus.RUNNING:
            return
        if run.status not in TERMINAL_STATUSES:
            return

        if run.github_pending is not None:
            outcome = await _apply_pending(run)
            if outcome == "reload":
                continue
            if outcome in ("return", "published"):
                return

        if run.github_check_published_at is not None:
            return
        await checks.publish_check_result(run)
        return
```

- [ ] **Step 4: Run the webhook tests**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_github_webhook.py -v
```

Expected: PASS.

- [ ] **Step 5: Run the gate and webhook tests together**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_service.py tests/test_gate_github_service.py tests/test_github_webhook.py -v
```

Expected: PASS.

- [ ] **Step 6: Commit**

Only if authorized:

```powershell
git add backend/services/github_app/service.py backend/tests/test_github_webhook.py
git commit -m "feat(gate): process signed webhooks and evaluate GitHub checks"
```

---


## Task 9: GitHub Router, App Wiring, and Route Tests

**Files:**
- Create: `backend/routes/github_app.py`
- Modify: `backend/app.py`
- Modify: `backend/tests/test_github_webhook.py`
- Create: `backend/tests/test_github_gate_config.py`
- Modify: `backend/tests/test_gate_auth_scopes.py`

**Interfaces:**
- Produces: `router`, `_ensure_app_enabled`, `_ensure_webhook_configured`, `_require_manage_settings`, `_config_response`, `_installation_response`.
- Consumes: `github_service.handle_webhook`, `github_service.start_github_gate`, `github_service.verify_signature`, `github_service.valid_event_name`, `github_service.valid_delivery_id`, `github_service.derive_repository_full_name`, `github_service.sync_installations`, `github_app_client.get_repository`, `GitHubGateConfig`, `GitHubInstallation`, `ProjectService`.

- [ ] **Step 1: Write the failing route tests**

Append to `backend/tests/test_github_webhook.py`. Add these imports at the top of the file:

```python
from database import require_beanie
from models.github_app import GitHubGateConfig
```

Add after the `configured` fixture:

```python
@pytest.fixture
def client(test_app):
    test_app.app.dependency_overrides[require_beanie] = lambda: None
    yield test_app
    test_app.app.dependency_overrides.clear()
```

Add this class at the end of the file:

```python
class TestRouteContract:
    def test_valid_delivery_is_acknowledged_after_persisting(
        self, client, configured, monkeypatch
    ):
        scheduled = []
        monkeypatch.setattr(
            "routes.github_app.github_service.handle_webhook",
            AsyncMock(
                return_value=service.WebhookResult(
                    "accepted", "gate-1", True, "delivery-1"
                )
            ),
        )
        monkeypatch.setattr(
            "routes.github_app._start_background", scheduled.append
        )
        raw, headers = _signed(_payload())

        response = client.post(
            "/api/github/webhook", content=raw, headers=headers
        )

        assert response.status_code == 202
        assert response.json() == {
            "status": "accepted",
            "gate_id": "gate-1",
        }
        assert len(scheduled) == 1
        scheduled[0].close()

    def test_duplicate_delivery_is_acknowledged_without_a_gate_id(
        self, client, configured, monkeypatch
    ):
        monkeypatch.setattr(
            "routes.github_app.github_service.handle_webhook",
            AsyncMock(return_value=service.WebhookResult("duplicate")),
        )
        raw, headers = _signed(_payload())

        response = client.post(
            "/api/github/webhook", content=raw, headers=headers
        )

        assert response.status_code == 202
        assert response.json() == {"status": "duplicate"}

    def test_invalid_signature_is_rejected(self, client, configured):
        raw, headers = _signed(_payload(), secret="wrong")
        response = client.post(
            "/api/github/webhook", content=raw, headers=headers
        )
        assert response.status_code == 401
        assert response.json()["detail"] == "Invalid webhook signature"

    def test_missing_webhook_secret_fails_closed(
        self, client, configured, monkeypatch
    ):
        monkeypatch.setattr(configured, "github_webhook_secret", None)
        raw, headers = _signed(_payload())
        response = client.post(
            "/api/github/webhook", content=raw, headers=headers
        )
        assert response.status_code == 503

    def test_disabled_app_returns_503(
        self, client, configured, monkeypatch
    ):
        monkeypatch.setattr(configured, "github_app_enabled", False)
        raw, headers = _signed(_payload())
        response = client.post(
            "/api/github/webhook", content=raw, headers=headers
        )
        assert response.status_code == 503

    def test_oversized_body_is_rejected(
        self, client, configured, monkeypatch
    ):
        monkeypatch.setattr(configured, "github_webhook_max_bytes", 10)
        raw, headers = _signed(_payload())
        response = client.post(
            "/api/github/webhook", content=raw, headers=headers
        )
        assert response.status_code == 413

    def test_malformed_event_header_is_rejected(self, client, configured):
        raw, headers = _signed(_payload())
        headers["X-GitHub-Event"] = "Pull Request"
        response = client.post(
            "/api/github/webhook", content=raw, headers=headers
        )
        assert response.status_code == 400
        assert (
            response.json()["detail"] == "Invalid GitHub webhook headers"
        )

    def test_malformed_delivery_header_is_rejected(
        self, client, configured
    ):
        raw, headers = _signed(_payload())
        headers["X-GitHub-Delivery"] = "bad/id"
        response = client.post(
            "/api/github/webhook", content=raw, headers=headers
        )
        assert response.status_code == 400

    def test_invalid_json_is_rejected(self, client, configured):
        raw = b"not-json"
        digest = hmac.new(b"secret", raw, hashlib.sha256).hexdigest()
        headers = {
            "X-Hub-Signature-256": f"sha256={digest}",
            "X-GitHub-Event": "pull_request",
            "X-GitHub-Delivery": "delivery-1",
        }
        response = client.post(
            "/api/github/webhook", content=raw, headers=headers
        )
        assert response.status_code == 400
        assert response.json()["detail"] == "Invalid webhook payload"

    def test_non_object_json_is_rejected(self, client, configured):
        raw = b"[]"
        digest = hmac.new(b"secret", raw, hashlib.sha256).hexdigest()
        headers = {
            "X-Hub-Signature-256": f"sha256={digest}",
            "X-GitHub-Event": "pull_request",
            "X-GitHub-Delivery": "delivery-1",
        }
        response = client.post(
            "/api/github/webhook", content=raw, headers=headers
        )
        assert response.status_code == 400

    def test_unexpected_processing_error_returns_500(
        self, client, configured, monkeypatch
    ):
        monkeypatch.setattr(
            "routes.github_app.github_service.handle_webhook",
            AsyncMock(
                side_effect=service.WebhookProcessingError("failed")
            ),
        )
        raw, headers = _signed(_payload())
        response = client.post(
            "/api/github/webhook", content=raw, headers=headers
        )
        assert response.status_code == 500
        assert response.json()["detail"] == "Webhook processing failed"
```

Create `backend/tests/test_github_gate_config.py`:

```python
"""Tests for the GitHub gate configuration and installation routes."""
from unittest.mock import AsyncMock, MagicMock

import pytest
from pymongo.errors import DuplicateKeyError

from database import require_beanie
from models.github_app import GitHubGateConfig
from routes.dependencies import get_current_user, require_admin
from utils.datetime_utils import utc_now

SHA_A = "a" * 40


@pytest.fixture
def configured(monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "github_app_enabled", True)
    monkeypatch.setattr(settings, "github_host", "github.com")
    return settings


@pytest.fixture
def client(test_app):
    user = MagicMock()
    user.id = "user-1"

    async def _override():
        return user

    test_app.app.dependency_overrides[get_current_user] = _override
    test_app.app.dependency_overrides[require_admin] = _override
    test_app.app.dependency_overrides[require_beanie] = lambda: None
    yield test_app
    test_app.app.dependency_overrides.clear()


def _project(url="https://github.com/acme/app.git"):
    project = MagicMock()
    project.id = "project-1"
    project.repository.url = url
    return project


def _config(**overrides):
    values = {
        "project_id": "project-1",
        "installation_id": 7,
        "repository_full_name": "acme/app",
        "enabled": True,
        "check_name": "ONYX Security Gate",
        "updated_at": utc_now(),
    }
    values.update(overrides)
    return GitHubGateConfig.model_construct(**values)


def _patch_permission(monkeypatch, allowed=True):
    monkeypatch.setattr(
        "routes.github_app.project_service.user_has_permission",
        AsyncMock(return_value=allowed),
    )


_MISSING = object()


def _patch_project(monkeypatch, project=_MISSING):
    monkeypatch.setattr(
        "routes.github_app.Project",
        "get",
        AsyncMock(
            return_value=_project() if project is _MISSING else project
        ),
    )


def _patch_config_lookup(monkeypatch, config):
    # Beanie 1.30 resolves a collection during normal document construction;
    # these tests do not touch MongoDB.
    monkeypatch.setattr(
        "routes.github_app.GitHubGateConfig",
        "get_motor_collection",
        classmethod(lambda cls: None),
    )
    monkeypatch.setattr(
        "routes.github_app.GitHubGateConfig",
        "find_one",
        AsyncMock(return_value=config),
    )


class TestGetConfig:
    def test_returns_the_config(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, _config())

        response = client.get("/api/github/gate-config/project-1")

        assert response.status_code == 200
        body = response.json()
        assert body["repository_full_name"] == "acme/app"
        assert body["check_name"] == "ONYX Security Gate"
        assert "policy" in body

    def test_missing_project_returns_404(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch, project=None)

        response = client.get("/api/github/gate-config/project-1")

        assert response.status_code == 404

    def test_missing_permission_returns_403(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch, allowed=False)
        _patch_project(monkeypatch)

        response = client.get("/api/github/gate-config/project-1")

        assert response.status_code == 403

    def test_missing_config_returns_404(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, None)

        response = client.get("/api/github/gate-config/project-1")

        assert response.status_code == 404

    def test_disabled_app_returns_503(
        self, client, configured, monkeypatch
    ):
        monkeypatch.setattr(configured, "github_app_enabled", False)
        response = client.get("/api/github/gate-config/project-1")
        assert response.status_code == 503


class TestPutConfig:
    def _install(self, monkeypatch, suspended=None):
        installation = MagicMock()
        installation.suspended_at = suspended
        monkeypatch.setattr(
            "routes.github_app.GitHubInstallation",
            "find_one",
            AsyncMock(return_value=installation),
        )

    def _body(self, **overrides):
        values = {
            "installation_id": 7,
            "check_name": "ONYX Security Gate",
            "enabled": True,
        }
        values.update(overrides)
        return values

    def test_creates_a_config_after_verifying_repository_access(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, None)
        self._install(monkeypatch)
        get_repository = AsyncMock(return_value={"full_name": "acme/app"})
        monkeypatch.setattr(
            "routes.github_app.github_app_client.get_repository",
            get_repository,
        )
        inserted = []

        async def _insert(document):
            inserted.append(document)

        monkeypatch.setattr(
            "routes.github_app.GitHubGateConfig", "insert", _insert
        )

        response = client.put(
            "/api/github/gate-config/project-1", json=self._body()
        )

        assert response.status_code == 200
        assert response.json()["repository_full_name"] == "acme/app"
        get_repository.assert_awaited_once_with("acme/app", 7)
        assert len(inserted) == 1
        assert inserted[0].project_id == "project-1"

    def test_stores_the_derived_name_when_none_is_supplied(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, None)
        self._install(monkeypatch)
        monkeypatch.setattr(
            "routes.github_app.github_app_client.get_repository",
            AsyncMock(return_value={}),
        )
        inserted = []

        async def _insert(document):
            inserted.append(document)

        monkeypatch.setattr(
            "routes.github_app.GitHubGateConfig", "insert", _insert
        )

        response = client.put(
            "/api/github/gate-config/project-1", json=self._body()
        )

        assert response.status_code == 200
        assert response.json()["repository_full_name"] == "acme/app"
        assert inserted[0].repository_full_name == "acme/app"

    def test_name_mismatch_returns_400(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)

        response = client.put(
            "/api/github/gate-config/project-1",
            json=self._body(repository_full_name="other/app"),
        )

        assert response.status_code == 400

    def test_non_https_project_url_returns_400(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch, _project("http://github.com/acme/app"))

        response = client.put(
            "/api/github/gate-config/project-1", json=self._body()
        )

        assert response.status_code == 400

    def test_missing_installation_returns_400(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, None)
        monkeypatch.setattr(
            "routes.github_app.GitHubInstallation",
            "find_one",
            AsyncMock(return_value=None),
        )

        response = client.put(
            "/api/github/gate-config/project-1", json=self._body()
        )

        assert response.status_code == 400

    def test_suspended_installation_returns_400(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, None)
        self._install(monkeypatch, suspended=utc_now())

        response = client.put(
            "/api/github/gate-config/project-1", json=self._body()
        )

        assert response.status_code == 400

    def test_unreadable_repository_returns_400(
        self, client, configured, monkeypatch
    ):
        from services.github_app.client import GitHubAppError

        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, None)
        self._install(monkeypatch)
        monkeypatch.setattr(
            "routes.github_app.github_app_client.get_repository",
            AsyncMock(side_effect=GitHubAppError(404, "Not Found")),
        )

        response = client.put(
            "/api/github/gate-config/project-1", json=self._body()
        )

        assert response.status_code == 400

    def test_github_failure_returns_502(
        self, client, configured, monkeypatch
    ):
        from services.github_app.client import GitHubAppError

        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, None)
        self._install(monkeypatch)
        monkeypatch.setattr(
            "routes.github_app.github_app_client.get_repository",
            AsyncMock(side_effect=GitHubAppError(500, "down")),
        )

        response = client.put(
            "/api/github/gate-config/project-1", json=self._body()
        )

        assert response.status_code == 502

    def test_disabled_config_skips_installation_checks(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, None)
        find_installation = AsyncMock()
        monkeypatch.setattr(
            "routes.github_app.GitHubInstallation",
            "find_one",
            find_installation,
        )
        inserted = []

        async def _insert(document):
            inserted.append(document)

        monkeypatch.setattr(
            "routes.github_app.GitHubGateConfig", "insert", _insert
        )

        response = client.put(
            "/api/github/gate-config/project-1",
            json=self._body(enabled=False),
        )

        assert response.status_code == 200
        find_installation.assert_not_awaited()
        assert inserted[0].enabled is False

    def test_duplicate_repository_is_409(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, None)
        self._install(monkeypatch)
        monkeypatch.setattr(
            "routes.github_app.github_app_client.get_repository",
            AsyncMock(return_value={}),
        )
        monkeypatch.setattr(
            "routes.github_app.GitHubGateConfig",
            "insert",
            AsyncMock(side_effect=DuplicateKeyError("duplicate")),
        )
        monkeypatch.setattr(
            "routes.github_app.GitHubGateConfig",
            "get_motor_collection",
            classmethod(lambda cls: None),
        )

        response = client.put(
            "/api/github/gate-config/project-1", json=self._body()
        )

        assert response.status_code == 409

    def test_existing_config_is_updated(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        existing = _config(check_name="Old Name")
        existing.save = AsyncMock()
        _patch_config_lookup(monkeypatch, existing)
        self._install(monkeypatch)
        monkeypatch.setattr(
            "routes.github_app.github_app_client.get_repository",
            AsyncMock(return_value={}),
        )

        response = client.put(
            "/api/github/gate-config/project-1", json=self._body()
        )

        assert response.status_code == 200
        assert existing.check_name == "ONYX Security Gate"
        existing.save.assert_awaited_once()


class TestDeleteConfig:
    def test_deletes_the_config(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        config = _config()
        config.delete = AsyncMock()
        _patch_config_lookup(monkeypatch, config)

        response = client.delete("/api/github/gate-config/project-1")

        assert response.status_code == 204
        config.delete.assert_awaited_once()

    def test_missing_config_returns_404(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, None)

        response = client.delete("/api/github/gate-config/project-1")

        assert response.status_code == 404


class TestInstallations:
    def test_lists_installations(self, client, configured, monkeypatch):
        installation = MagicMock()
        installation.installation_id = 7
        installation.account_login = "acme"
        installation.account_type = "Organization"
        installation.repository_selection = "all"
        installation.suspended_at = None
        installation.updated_at = utc_now()
        monkeypatch.setattr(
            "routes.github_app.GitHubInstallation",
            "find_all",
            MagicMock(
                return_value=MagicMock(
                    to_list=AsyncMock(return_value=[installation])
                )
            ),
        )

        response = client.get("/api/github/installations")

        assert response.status_code == 200
        assert response.json() == [
            {
                "installation_id": 7,
                "account_login": "acme",
                "account_type": "Organization",
                "repository_selection": "all",
                "suspended": False,
                "updated_at": installation.updated_at.isoformat(),
            }
        ]

    def test_sync_returns_the_count(
        self, client, configured, monkeypatch
    ):
        monkeypatch.setattr(
            "routes.github_app.github_service.sync_installations",
            AsyncMock(return_value=3),
        )

        response = client.post("/api/github/installations/sync")

        assert response.status_code == 200
        assert response.json() == {"synced": 3}

    def test_sync_failure_returns_502(
        self, client, configured, monkeypatch
    ):
        from services.github_app.client import GitHubAppError

        monkeypatch.setattr(
            "routes.github_app.github_service.sync_installations",
            AsyncMock(side_effect=GitHubAppError(None, "failed")),
        )

        response = client.post("/api/github/installations/sync")

        assert response.status_code == 502
```

Append to `backend/tests/test_gate_auth_scopes.py`:

```python
def test_github_routes_are_not_available_to_api_tokens():
    for path, method in (
        ("/api/github/webhook", "POST"),
        ("/api/github/gate-config/project-1", "GET"),
        ("/api/github/gate-config/project-1", "PUT"),
        ("/api/github/installations", "GET"),
        ("/api/github/installations/sync", "POST"),
    ):
        assert _allowed_api_token_scopes(_request(path, method)) is None
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_github_webhook.py tests/test_github_gate_config.py tests/test_gate_auth_scopes.py -v
```

Expected: FAIL with `ModuleNotFoundError: routes.github_app` and the new API-token assertion passing only once the route is not allowlisted (it already passes; the rest fail).

- [ ] **Step 3: Create `backend/routes/github_app.py`**

```python
"""GitHub App webhook, gate configuration, and installation routes."""
import asyncio
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pymongo.errors import DuplicateKeyError

from config import settings
from database import require_beanie
from models.github_app import (
    GitHubGateConfig,
    GitHubGateConfigRequest,
    GitHubGateConfigResponse,
    GitHubInstallation,
    GitHubInstallationResponse,
)
from models.project import Project
from models.user import User
from routes.dependencies import get_current_user, require_admin
from services.github_app import service as github_service
from services.github_app.client import (
    GitHubAppError,
    app_is_configured,
    github_app_client,
)
from services.infrastructure.project_service import ProjectService
from utils.datetime_utils import utc_now
from utils.rate_limit import limiter

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(require_beanie)])
_background_tasks: set[asyncio.Task] = set()
project_service = ProjectService()


def _ensure_app_enabled() -> None:
    if not settings.github_app_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GitHub App integration is disabled",
        )


def _ensure_webhook_configured() -> None:
    if not app_is_configured(require_webhook_secret=True):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GitHub App integration is not configured",
        )


def _start_background(coro) -> None:
    """Keep a strong reference so the task is not garbage collected."""
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)


async def _require_manage_settings(
    project_id: str, user: User
) -> Project:
    try:
        project = await Project.get(project_id)
    except Exception:
        project = None
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )
    if not await project_service.user_has_permission(
        project, str(user.id), "manage_settings"
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing project manage_settings permission",
        )
    return project


def _config_response(config: GitHubGateConfig) -> GitHubGateConfigResponse:
    return GitHubGateConfigResponse(
        project_id=config.project_id,
        installation_id=config.installation_id,
        repository_full_name=config.repository_full_name,
        enabled=config.enabled,
        policy=config.policy,
        check_name=config.check_name,
        updated_at=config.updated_at,
    )


def _installation_response(
    installation: GitHubInstallation,
) -> GitHubInstallationResponse:
    return GitHubInstallationResponse(
        installation_id=installation.installation_id,
        account_login=installation.account_login,
        account_type=installation.account_type,
        repository_selection=installation.repository_selection,
        suspended=installation.suspended_at is not None,
        updated_at=installation.updated_at,
    )


@router.post("/github/webhook")
@limiter.limit("300/minute")
async def github_webhook(request: Request):
    _ensure_webhook_configured()
    raw_body = await request.body()
    if len(raw_body) > settings.github_webhook_max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Webhook payload too large",
        )

    signature = request.headers.get("x-hub-signature-256")
    if not github_service.verify_signature(raw_body, signature):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature",
        )

    event = request.headers.get("x-github-event")
    delivery_id = request.headers.get("x-github-delivery")
    if not github_service.valid_event_name(event or "") or not (
        github_service.valid_delivery_id(delivery_id or "")
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid GitHub webhook headers",
        )

    try:
        payload = json.loads(raw_body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid webhook payload",
        ) from None
    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid webhook payload",
        )

    try:
        result = await github_service.handle_webhook(
            event, delivery_id, payload
        )
    except github_service.WebhookProcessingError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Webhook processing failed",
        ) from None

    if result.should_start and result.gate_id:
        _start_background(
            github_service.start_github_gate(
                result.gate_id, result.delivery_id
            )
        )

    body = {"status": result.status}
    if result.status == "accepted" and result.gate_id:
        body["gate_id"] = result.gate_id
    return JSONResponse(status_code=status.HTTP_202_ACCEPTED, content=body)


@router.get(
    "/github/gate-config/{project_id}",
    response_model=GitHubGateConfigResponse,
)
@limiter.limit("30/minute")
async def get_gate_config(
    request: Request,
    project_id: str,
    current_user: User = Depends(get_current_user),
):
    _ensure_app_enabled()
    await _require_manage_settings(project_id, current_user)
    config = await GitHubGateConfig.find_one(
        {"project_id": project_id}
    )
    if config is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="GitHub gate config not found",
        )
    return _config_response(config)


@router.put(
    "/github/gate-config/{project_id}",
    response_model=GitHubGateConfigResponse,
)
@limiter.limit("30/minute")
async def put_gate_config(
    request: Request,
    project_id: str,
    payload: GitHubGateConfigRequest,
    current_user: User = Depends(get_current_user),
):
    _ensure_app_enabled()
    project = await _require_manage_settings(project_id, current_user)

    try:
        derived = github_service.derive_repository_full_name(
            project.repository.url
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    if (
        payload.repository_full_name is not None
        and payload.repository_full_name != derived
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository name does not match the project URL",
        )

    if payload.enabled:
        installation = await GitHubInstallation.find_one(
            {"installation_id": payload.installation_id}
        )
        if installation is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="GitHub App installation not found",
            )
        if installation.suspended_at is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="GitHub App installation is suspended",
            )
        try:
            await github_app_client.get_repository(
                derived, payload.installation_id
            )
        except GitHubAppError as exc:
            if exc.status_code in (403, 404, 422):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Installation cannot read this repository",
                ) from exc
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="GitHub App request failed",
            ) from exc

    existing = await GitHubGateConfig.find_one(
        {"project_id": project_id}
    )
    if existing is None:
        config = GitHubGateConfig(
            project_id=project_id,
            installation_id=payload.installation_id,
            repository_full_name=derived,
            enabled=payload.enabled,
            policy=payload.policy,
            check_name=payload.check_name,
            created_by=str(current_user.id),
            updated_by=str(current_user.id),
        )
        try:
            await config.insert()
        except DuplicateKeyError:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Repository is already configured for another project",
            ) from None
    else:
        existing.installation_id = payload.installation_id
        existing.repository_full_name = derived
        existing.enabled = payload.enabled
        existing.policy = payload.policy
        existing.check_name = payload.check_name
        existing.updated_by = str(current_user.id)
        existing.updated_at = utc_now()
        try:
            await existing.save()
        except DuplicateKeyError:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Repository is already configured for another project",
            ) from None
        config = existing

    return _config_response(config)


@router.delete(
    "/github/gate-config/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
@limiter.limit("30/minute")
async def delete_gate_config(
    request: Request,
    project_id: str,
    current_user: User = Depends(get_current_user),
):
    _ensure_app_enabled()
    await _require_manage_settings(project_id, current_user)
    config = await GitHubGateConfig.find_one(
        {"project_id": project_id}
    )
    if config is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="GitHub gate config not found",
        )
    await config.delete()
    return None


@router.get(
    "/github/installations",
    response_model=list[GitHubInstallationResponse],
)
@limiter.limit("30/minute")
async def list_installations(
    request: Request,
    current_user: User = Depends(require_admin),
):
    _ensure_app_enabled()
    items = await GitHubInstallation.find_all().to_list()
    return [_installation_response(item) for item in items]


@router.post("/github/installations/sync")
@limiter.limit("5/minute")
async def sync_installations(
    request: Request,
    current_user: User = Depends(require_admin),
):
    _ensure_app_enabled()
    try:
        count = await github_service.sync_installations()
    except GitHubAppError as exc:
        logger.warning(
            "GitHub installation sync failed: %s",
            exc.safe_message,
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="GitHub App request failed",
        ) from exc
    return {"synced": count}
```

- [ ] **Step 4: Wire the router into `backend/app.py`**

Add the import next to the other route imports:

```python
from routes.github_app import router as github_app_router
```

Add the include next to the gate router:

```python
app.include_router(github_app_router, prefix="/api")
```

- [ ] **Step 5: Run the route tests**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_github_webhook.py tests/test_github_gate_config.py tests/test_gate_auth_scopes.py tests/test_gate_routes.py -v
```

Expected: PASS.

- [ ] **Step 6: Run the full gate and GitHub tests**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_models.py tests/test_gate_service.py tests/test_gate_compat.py tests/test_gate_routes.py tests/test_gate_auth_scopes.py tests/test_gate_github_service.py tests/test_github_app_client.py tests/test_github_webhook.py tests/test_github_gate_config.py -v
```

Expected: PASS.

- [ ] **Step 7: Commit**

Only if authorized:

```powershell
git add backend/routes/github_app.py backend/app.py backend/tests/test_github_webhook.py backend/tests/test_github_gate_config.py backend/tests/test_gate_auth_scopes.py
git commit -m "feat(gate): expose GitHub webhook and configuration routes"
```

---


## Task 10: Documentation, Consistency, and Full Verification

**Files:**
- Modify: `docs/CI_GATE.md`
- Modify: `docs/API.md`
- Modify: `docs/ARCHITECTURE.md`
- Modify: `docs/PROJECT_STATUS.md`
- Modify: `docs/ROADMAP.md`
- Modify: `docs/INSTALLATION.md`
- Modify: `docs/TEAM_GUIDE.md`

- [ ] **Step 1: Document GitHub App mode in `docs/CI_GATE.md`**

Insert this section after the paragraph that ends with "It is a separate, fast, deterministic path." and before `## Security behavior`:

````markdown
## GitHub App check-run mode (2A)

`GITHUB_APP_ENABLED=true` adds a server-authoritative path. GitHub delivers
signed pull-request webhooks, ONYX resolves the pull-request metadata itself,
and ONYX reports a check run named `ONYX Security Gate` (configurable) on the
pull-request head commit. The existing `/api/ci/gate` API/CLI path stays
available and independent; the two paths share the scanner pipeline and policy
model but have separate triggers, credentials, and idempotency keys. The v2
idempotency and `force` permission changes for the API path are described below.

### Required App permissions

| Permission | Access | Purpose |
|---|---|---|
| Contents | Read | Clone the base commit and fetch `refs/pull/{N}/head` |
| Pull requests | Read | Receive pull-request webhook events |
| Checks | Read and write | Create, reopen, and complete the required check run |
| Metadata | Read | Read repository metadata (implicit for GitHub Apps) |

Subscribe the App to the `pull_request`, `installation`, and
`installation_repositories` events. No contents-write, issues, or statuses
permission is needed. The App never pushes code.

### Register and enable the App

1. In GitHub, open **Settings -> Developer settings -> GitHub Apps -> New GitHub
   App**.
2. Set the homepage to the ONYX URL. Set the webhook URL to
   `https://<onyx-host>/api/github/webhook`. Generate a random webhook secret
   (at least 32 bytes) and store it as `GITHUB_WEBHOOK_SECRET`.
3. Grant the repository permissions above and subscribe to the three events.
4. Generate a private key and download the PEM file. Put its contents in
   `GITHUB_APP_PRIVATE_KEY`; literal `\n` escapes are accepted.
5. Install the App on the account or organization that owns the repositories
   and select the repositories ONYX may scan.
6. Set `GITHUB_APP_ENABLED=true`, `GITHUB_APP_ID`, and the key/secret, then
   restart ONYX. A misconfigured App leaves `/api/github/*` at `503`; it does
   not affect the v1 gate API.
7. As an admin, call `POST /api/github/installations/sync` or wait for the
   `installation` webhook. The sync marks installations missing from GitHub as
   suspended; it never stores tokens.
8. As a project owner or a member with `manage_settings`, configure the project
   through `PUT /api/github/gate-config/{project_id}`.

Roll out in this order: deploy with `GITHUB_APP_ENABLED=false`, register the
App, install it on one test repository, configure the project, verify the check
on a test pull request without requiring it, then add it to branch protection
and expand to more repositories.

### Environment

| Variable | Default | Meaning |
|---|---|---|
| `GITHUB_APP_ENABLED` | `false` | Enables the webhook and configuration routes |
| `GITHUB_APP_ID` | unset | Numeric App ID as a string |
| `GITHUB_APP_PRIVATE_KEY` | unset | App private key PEM; `\n` escapes allowed |
| `GITHUB_WEBHOOK_SECRET` | unset | HMAC-SHA256 secret for webhook deliveries |
| `GITHUB_API_URL` | `https://api.github.com` | GitHub REST base URL; HTTPS only |
| `GITHUB_HOST` | `github.com` | Web host used to parse project repository URLs |
| `GITHUB_WEBHOOK_MAX_BYTES` | `5000000` | Maximum accepted webhook body |
| `GATE_STALE_RUN_SECONDS` | `3600` | Reserved for 2B stale-run recovery |
| `GATE_RECOVERY_INTERVAL_SECONDS` | `300` | Reserved for 2B recovery scheduling |

`GATE_STALE_RUN_SECONDS` and `GATE_RECOVERY_INTERVAL_SECONDS` are accepted in
2A but are not read until 2B. Installation tokens are held in memory only and
are never persisted or returned.

### Configure a project

The project `repository.url` must be a plain `https://` URL on `GITHUB_HOST`
that identifies `owner/repo`. SSH and git-protocol URLs are rejected because
the installation token is transported only over HTTPS.

```bash
curl -X PUT "$ONYX_API_URL/api/github/gate-config/$PROJECT_ID" \
  -H "Authorization: Bearer $ONYX_JWT" \
  -H "Content-Type: application/json" \
  -d '{
    "installation_id": 12345,
    "repository_full_name": "acme/app",
    "enabled": true,
    "policy": {
      "fail_on_new": ["critical", "high"],
      "warn_on_new": ["medium", "low", "info"],
      "fail_on_scan_error": true
    },
    "check_name": "ONYX Security Gate"
  }'
```

`repository_full_name` is optional; when supplied it must match the project URL
case-insensitively, and the stored value is always lowercase. A repository can
be configured for only one project across all installations. Disabling a config
stops new events but keeps that reservation until the config is deleted.

Related routes:

```text
GET    /api/github/gate-config/{project_id}
PUT    /api/github/gate-config/{project_id}
DELETE /api/github/gate-config/{project_id}
GET    /api/github/installations
POST   /api/github/installations/sync
```

Config routes require a JWT and project `manage_settings`; installation routes
require an admin JWT. API tokens are not accepted on `/api/github/*`. A
repository-access check runs on every enabled write, so a disabled config can
always be repaired or removed even when the installation is broken.

Changing `check_name` changes the required check context. Update branch
protection to the new name; in-flight runs keep the name they were created
with. A config or policy change does not by itself re-evaluate open pull
requests. The next accepted event or new commit applies it.

### What triggers an evaluation

| Event action | Behavior |
|---|---|
| `opened`, `synchronize`, `reopened` | Run unless the pull request is a draft |
| `ready_for_review` | Run |
| `edited` with `changes.base` | Run; the base comparison changed |
| other `edited`, closed, or non-open | Ignore |
| any other event | Ignore after delivery dedupe |

A delivery is acknowledged with `202` only after the gate run is durably
stored. The webhook does not call GitHub; the background task creates or
reopens the check and scans. Webhook responses are limited to `GITHUB_WEBHOOK_MAX_BYTES`
and must carry a valid `X-Hub-Signature-256`, `X-GitHub-Event`, and
`X-GitHub-Delivery`. GitHub does not retry failed deliveries automatically.
An `error` delivery, an accepted delivery whose run is `ERROR`, and a terminal
run whose check is still unpublished are reprocessed when the delivery is
redelivered from the App's webhook page.

### Check context and re-evaluation

A check context is `(base repository, head SHA, check name)`. ONYX keeps at
most one gate run and one check per context; the run's `gate_id` is the check's
`external_id`. A base-SHA change, policy change, or installation change
re-evaluates the same run and check in place.

- A new event while the run is queued or terminal replaces the snapshot and
  queues one evaluation.
- A new event while the run is scanning is stored as a pending evaluation and
  applied after the current scan. If events keep arriving, `github_event_at`
  ordering rejects stale deliveries.
- After two re-evaluations, a further update makes the run `ERROR` and the
  check fails closed. A new event is required.
- An execution claim prevents a superseded worker from saving a stale result.
  A short-lived publish claim prevents duplicate check creation.
- A same-head re-evaluation can briefly leave the prior check visible until
  the background task reopens it. The interval is normally short but is not
  zero.

The check conclusion is `success` for a clean pass, `neutral` for non-blocking
findings or allowed scanner errors, and `failure` for blocking findings, gate
errors, a check collision, or an evaluation that cannot settle. Annotations are
capped, path-safe, and escaped.

### Branch protection

After the check appears on a test pull request:

1. Open **Settings -> Branches** and edit the protection rule for the target
   base branch.
2. Enable **Require status checks to pass before merging**.
3. Search for and require the configured check name, for example
   `ONYX Security Gate`.
4. Keep the App installed and the webhook healthy. If ONYX cannot create the
   check, the required check is missing and the pull request stays
   unmergeable, which is fail-closed.
5. Consider **Require branches to be up to date before merging** so a base
   branch advance re-evaluates the diff. A base advance alone does not send a
   pull-request event.

Do not require the old GitHub Actions job name unless the v1 API/CLI workflow
is still in use. Requiring both is safe but runs two independent gates.

### Fork pull requests

GitHub App runs always clone the base repository. The head is fetched from the
base repository's `refs/pull/{number}/head` and the fetched commit must equal
the webhook head SHA. A fork URL is never used as a clone target, and the
installation token is never sent to a fork host. This supports private forks
without granting the App access to the fork repository. If the fetched SHA does
not match, the run becomes `ERROR` and the check fails.

### Check-name collisions

ONYX resolves existing checks by `external_id == gate_id`, not by name alone.
If no matching check exists but a same-name check is owned by another App, ONYX
does not adopt or duplicate it; the run becomes `ERROR` with a collision
message. Rename ONYX's check or remove the conflicting App, then redeliver the
event.

### Publish recovery in 2A

If a check update fails, the gate decision does not change and the publish
marker stays unset. Redeliver the triggering delivery, send a new accepted
event, or wait for 2B stale-run recovery. A terminal run with no stored check
ID is republished by resolving `external_id`; a run with an active publish
claim is left to the owner, and an expired claim is reclaimed after 300 seconds.

The 2A limitations are: no `check_run.rerequested` support, no automatic
reconciliation of stale queued/running runs or unpublished checks, no SARIF
export, and no changed-files-only scan shortcut. Those are 2B or later.
````

Replace the v1 idempotency paragraph:

Old:

```markdown
Reruns are idempotent for the same repository, head SHA, profile version, and
policy. An `error` run retries automatically. A terminal run is also rescanned
when CI supplies a different base SHA, because the comparison baseline changed
(for example after retargeting the pull request). Use `"force": true` to reset
a completed `passed` or `failed` run. A queued or running run is always reused
so an in-flight scan is not reset.
```

New:

```markdown
Reruns use idempotency v2. The key covers the trigger (`api` or `github_app`),
base repository URL, head SHA, profile version, policy hash, check name,
installation ID, base SHA, and head repository URL. An `error` run retries
automatically. A request with a different base SHA, policy, or head repository
creates a new run instead of resetting a terminal one. Use `"force": true` to
reset a terminal `passed`, `failed`, or `error` run; the caller also needs
project `manage_settings`. A queued or running run is always reused so an
in-flight scan is not reset, and an API `force` request cannot reset a GitHub
App run because the trigger is part of the key.
```

Add this bullet to `## Private repositories and forks`, after the existing
fork bullet:

```markdown
- GitHub App runs do not clone a fork URL at all. The base repository is
  cloned, `refs/pull/{number}/head` is fetched, and the fetched commit must
  equal the webhook head SHA. The installation token stays on the base host.
```

Add these rows to the `## Configuration` table:

```markdown
| `GITHUB_APP_ENABLED` | `false` | Enables the GitHub App webhook and config routes |
| `GITHUB_APP_ID` | unset | GitHub App ID |
| `GITHUB_APP_PRIVATE_KEY` | unset | App private key PEM; `\n` escapes accepted |
| `GITHUB_WEBHOOK_SECRET` | unset | Webhook HMAC secret; unset fails closed |
| `GITHUB_API_URL` | `https://api.github.com` | GitHub REST base; HTTPS only |
| `GITHUB_HOST` | `github.com` | Host used to parse project repository URLs |
| `GITHUB_WEBHOOK_MAX_BYTES` | `5000000` | Webhook body limit |
| `GATE_STALE_RUN_SECONDS` | `3600` | Reserved for 2B stale-run recovery |
| `GATE_RECOVERY_INTERVAL_SECONDS` | `300` | Reserved for 2B recovery scheduling |
```

Replace the v1 limitation that begins "There is no GitHub App, check-run,
SARIF..." with:

```markdown
- The GitHub App mode (2A) has no SARIF export, no automatic stale-run or
  unpublished-check reconciliation, and no `check_run.rerequested` handling.
  These are 2B or later.
- A config or policy change does not proactively re-evaluate open pull
  requests. The next accepted event or new commit applies it.
- The diff uses the base SHA from the triggering webhook. If the base branch
  advances without a pull-request event, the check is not re-run until the next
  accepted event or commit. Enable "Require branches to be up to date before
  merging" or push a commit.
- A same-head re-evaluation can briefly leave the previous check result
  visible until the background task reopens the check.
- The re-evaluation bound is 2. A third update during the final scan makes the
  run `ERROR` and the check fails closed; the next event is required.
- A same-name check owned by another App is not adopted or duplicated. ONYX
  fails the run with a collision error.
- A crash after run insertion or claim but before check creation can leave the
  run queued/running with no check until a new event or 2B recovery. A crash
  after check creation but before persisting its ID is recovered by resolving
  `external_id`.
```

Add these rows to `## Troubleshooting`:

```markdown
| `/api/github/*` returns `503` | Set `GITHUB_APP_ENABLED=true` and all App credentials, then restart |
| Webhook returns `401` | The `X-Hub-Signature-256` does not match `GITHUB_WEBHOOK_SECRET` for the raw body |
| Webhook returns `400` | Check `X-GitHub-Event` (`^[a-z_]{1,64}$`), `X-GitHub-Delivery`, and JSON object body |
| Required check never appears | Verify installation, project config, `Checks: write`, and the project's HTTPS GitHub URL |
| `400 Installation cannot read this repository` | Grant the App access to the repository or reinstall it with the repository selected |
| `409 Repository is already configured for another project` | Delete or repoint the other project's config; disabled configs still reserve the repository |
| Check says another App owns the name | Rename ONYX's `check_name` or remove the conflicting App, then redeliver |
| Check stays `in_progress` | A worker crashed or GitHub was unavailable; redeliver the event; 2B adds automatic recovery |
| A redelivery says `duplicate` after an error | Redeliver from the App's **Advanced** delivery page; the error record is reprocessed |
```

- [ ] **Step 2: Document the new routes in `docs/API.md`**

In the API tokens paragraph, add `/api/github` to the management-only list:

Old:

```markdown
scopes, and exact/CIDR IP allowlists are enforced. Tokens are limited to
data-plane endpoints (`/api/reports`, `/api/scans`, `/api/projects`,
`/api/analytics`, `/api/stats`, `/api/compliance`, `/api/ci`, and the
enterprise-security read routes); management, authentication, and
token-administration routes require a normal JWT session. Gate tokens use
```

New:

```markdown
scopes, and exact/CIDR IP allowlists are enforced. Tokens are limited to
data-plane endpoints (`/api/reports`, `/api/scans`, `/api/projects`,
`/api/analytics`, `/api/stats`, `/api/compliance`, `/api/ci`, and the
enterprise-security read routes); management, authentication,
token-administration, and `/api/github` routes require a normal JWT session.
Gate tokens use
```

In the Permissions table, add after the CI security gate row:

```markdown
| GitHub App gate webhook | HMAC-SHA256 signature from the App webhook secret; no user or API token |
| GitHub App gate configuration | JWT plus project `manage_settings`; API tokens rejected |
| GitHub App installation administration | Admin JWT; API tokens rejected |
```

Update the CI security gate route section:

Old:

```markdown
`POST /api/ci/gate` requires `write:gate` for API tokens. A new run or a reset
terminal run returns `202` and starts background work. `200` means an existing
queued, running, passed, or failed run was reused without starting new work.
Base and head SHAs must be full 40-character lowercase hexadecimal values and
must differ. Responses include `head_repository_url` when a fork head was used.
`GET /api/ci/gate/{gate_id}` accepts `read:gate` or `write:gate`; JWT and API
token callers need current project `scan` permission. Both routes are rate
limited. See [CI Security Gate](CI_GATE.md) for the request body, policy,
security behavior, and CLI setup.
```

New:

```markdown
`POST /api/ci/gate` requires `write:gate` for API tokens. A new run or a reset
terminal run returns `202` and starts background work. `200` means an existing
queued, running, passed, or failed run was reused without starting new work.
Base and head SHAs must be full 40-character lowercase hexadecimal values and
must differ. Responses include `head_repository_url` when a fork head was used.
`GET /api/ci/gate/{gate_id}` accepts `read:gate` or `write:gate`; JWT and API
token callers need current project `scan` permission. `"force": true` resets a
terminal run but also requires project `manage_settings`; queued and running
runs are never reset. Idempotency v2 includes the trigger, base repository,
head SHA, policy hash, base SHA, check name, installation ID, and head
repository URL, so API and GitHub App runs never share a key. Both routes are
rate limited. See [CI Security Gate](CI_GATE.md) for the request body, policy,
security behavior, and CLI setup.
```

Insert a new route-inventory section immediately after the CI security gate
section:

````markdown
### GitHub App gate (`/api/github`)

```text
POST   /api/github/webhook
GET    /api/github/gate-config/{project_id}
PUT    /api/github/gate-config/{project_id}
DELETE /api/github/gate-config/{project_id}
GET    /api/github/installations
POST   /api/github/installations/sync
```

`POST /api/github/webhook` is the GitHub App webhook. It authenticates with
`X-Hub-Signature-256` (`sha256=<HMAC-SHA256 of the raw body using
GITHUB_WEBHOOK_SECRET>`), requires `X-GitHub-Event` and `X-GitHub-Delivery`,
and returns `202` with `{"status": "accepted" | "duplicate" | "ignored"}`.
A pull-request acceptance includes `gate_id`. Signature failure is `401`, malformed
headers or JSON is `400`, an oversized body is `413`, an unconfigured App is
`503`, and an unexpected processing failure is `500`. On `500` the delivery is
marked `error` so it can be redelivered manually.

Config and installation routes require a normal JWT. Config routes require
project `manage_settings`; installation routes require an admin. API tokens
are rejected. `PUT` accepts `installation_id`, optional
`repository_full_name`, `enabled`, `policy`, and `check_name`; the project
repository must be a plain `https://` URL on `GITHUB_HOST`. A repository can
belong to only one project, so a duplicate config returns `409`. Config
responses include `project_id`, `installation_id`, `repository_full_name`,
`enabled`, `policy`, `check_name`, and `updated_at`; installation responses
include `installation_id`, `account_login`, `account_type`,
`repository_selection`, `suspended`, and `updated_at`. `GET` and `DELETE`
return `404` when no config exists. `PUT` returns `400` for an invalid project
URL, a name mismatch, or a missing/suspended installation, `403` without
`manage_settings`, and `502` when GitHub fails. Installation sync returns
`{"synced": <count>}` and `502` when GitHub fails. All `/api/github` routes
return `503` when `GITHUB_APP_ENABLED=false`; the webhook also returns `503`
when the App credentials or webhook secret are missing. See
[CI Security Gate](CI_GATE.md) for App setup, permissions, branch protection,
fork behavior, and recovery.
````

The route inventory was regenerated on 2026-12-11. Replace
`Last generated from the application schema: **2026-12-07**` with
`Last generated from the application schema: **2026-12-11**`.

After Step 9 prints the inventory, replace the schema-size line near the top
of this file:

Old:

```markdown
- Schema size: **174 paths / 197 operations**
```

New:

```markdown
- Schema size: **<paths> paths / <operations> operations**
```

Use the exact integers printed by Step 9. Step 6 verifies that this line and the
PROJECT_STATUS table agree.

- [ ] **Step 3: Document the flow in `docs/ARCHITECTURE.md`**

Insert this subsection after the paragraph that begins "The gate does not
create a `ScanReport`..." and before "See [CI_GATE.md]":

````markdown
### GitHub App path (2A)

`POST /api/github/webhook` adds a server-authoritative path when
`GITHUB_APP_ENABLED=true`:

1. GitHub signs a `pull_request` delivery with the App webhook secret. The
   route verifies HMAC-SHA256 over the raw body, deduplicates the delivery,
   validates every field, and resolves the enabled `GitHubGateConfig` from
   `(installation_id, repository_full_name)`.
2. ONYX persists a `GateRun` with `trigger="github_app"`, the server-held
   policy, and a snapshot of the base SHA, installation, PR number, head SHA,
   and event time, then returns `202`. The webhook does not call GitHub.
3. A background task claims the run (`QUEUED -> RUNNING` with an
   `execution_token`), creates or reopens the check run keyed by
   `external_id=gate_id`, and scans the PR.
4. The check is completed from the terminal run through a short-lived publish
   claim. Publishing resolves a missing check ID by `external_id`, completes
   duplicate checks with the same ID, and never adopts a same-name check owned
   by another App.
5. A newer event for the same `(base repository, head SHA, check name)` is
   applied in place: immediately when queued or terminal, or as a pending
   evaluation after the running scan. Execution and publish tokens stop a
   superseded task from saving or publishing. After two re-evaluations the run
   fails closed.

GitHub App runs clone the base repository and fetch
`refs/pull/{number}/head`, then verify the fetched commit against the webhook
head SHA. They never clone an arbitrary fork URL. Installation tokens are held
in memory, used only over HTTPS, and never persisted.

The API/CLI path remains available and independent; idempotency v2 and the
`force` permission requirement apply to it. Idempotency v2 includes the
trigger, so an API run cannot satisfy a GitHub required check. The GitHub App
path does not create `ScanReport` rows or run AI enrichment. SARIF export and
stale-run reconciliation are 2B.
````

- [ ] **Step 4: Update `docs/PROJECT_STATUS.md`**

In `### Projects and scanning`, replace the existing PR gate bullet with:

```markdown
- PR security gate for GitHub Actions: exact base/head comparison, changed-file
  scoping, fail-on-new critical/high policy, base/head suppression trust,
  inline-suppression and repo-ignore-file hardening, scoped token transport,
  strict scanner failure handling, an idempotent API, and a stdlib CLI
- GitHub App gate (2A): signed webhook, server-resolved PR base/head, durable
  run creation before acknowledgement, installation-token check runs, in-place
  re-evaluation with pending-event ordering, execution and publish claims, and
  fork-safe `refs/pull/{N}/head` clones
```

Replace the limitation that begins "The PR gate scans both base and head
trees..." with:

```markdown
- The PR gate scans both base and head trees and filters findings to changed
  files. Changed-files-only execution and SARIF output are still deferred. The
  GitHub App path now provides check runs; GitLab/Bitbucket integration does
  not exist.
- The v1 `/api/ci/gate` path still trusts the commit SHAs and policy supplied
  by an authenticated caller with `scan` permission; it does not resolve the
  current GitHub PR head server-side. The GitHub App path resolves the PR
  metadata from signed webhooks and uses server-held policy.
```

Replace the limitation that begins "The gate trusts the commit SHAs and policy
supplied by an authenticated caller..." with:

```markdown
- GitHub App mode has not been verified against a live App registration,
  webhook endpoint, or test repository from this workspace. Unit tests mock
  the GitHub REST API; live installation, check-run, fork, and branch-protection
  behavior still needs a staging verification.
- GitHub App mode has no SARIF export, no automatic stale-run or
  unpublished-check reconciliation, and no `check_run.rerequested` handling;
  these are 2B or later. A crash after run insertion or claim but before check
  creation can leave a run queued/running with no check until a new event.
- A same-head re-evaluation can briefly leave the previous check visible until
  the background task reopens it. A same-name check owned by another App is
  failed closed rather than adopted. The re-evaluation bound is 2.
- The diff uses the base SHA from the triggering webhook. A base-branch advance
  without a pull-request event does not re-run the check until the next
  accepted event or commit; enable "Require branches to be up to date" or push
  a commit.
```

Replace Next Work item 6 with:

```markdown
6. Finish the PR gate: changed-files-only execution, 2B SARIF export and
   stale-run reconciliation, and live GitHub App verification with a test
   repository.
```

After Steps 8 and 9 print their totals, update these existing lines:

- In `### Delivery`, replace `1037 backend and 424 frontend tests` with the
  backend pass count from Step 8, for example `1213 backend and 424 frontend
  tests`.
- In the metrics table at the top, replace `| OpenAPI paths | 178 |` and
  `| OpenAPI operations | 201 |` with the integers printed by Step 9.
- In the same metrics table, replace `| Backend tests | 1213 passing, 4 skipped
  locally ...` with the Step 8 counts, keeping the skip explanation unchanged.

Update the same test counts in these two files:

- `docs/INSTALLATION.md`: replace
  `Current verified suite sizes: 1037 backend tests and 424 frontend tests.`
  with the Step 8 backend pass count.
- `docs/TEAM_GUIDE.md`: replace
  `Current verified counts: 1037 backend tests, 424 frontend tests.`
  with the Step 8 backend pass count.

Keep the 424 frontend count unless the frontend suite changed.

- [ ] **Step 5: Update `docs/ROADMAP.md`**

Replace the header with:

```markdown
- **Updated:** 2026-12-11
- **Baseline:** `master` with <N> backend and 424 frontend tests passing; <P>
  OpenAPI paths / <O> operations
```

Use the backend pass count printed by Step 8 and the path/operation counts
printed by Step 9. Keep the existing 424 frontend count unless Step 8 reports a
frontend suite change.

Add to `## Completed`, after the security regression line:

```markdown
- PR security gate v1: exact base/head comparison, changed-file scoping,
  suppression trust, scanner hardening, API/CLI, and ten security remediations
- GitHub App gate 2A: signed webhook, server-resolved metadata, check runs,
  in-place re-evaluation, execution/publish claims, and fork-safe PR refs
```

Add to the `## Now` table:

```markdown
| Verify the GitHub App gate live | High | Unit tests mock GitHub; register a test App and exercise check, fork, and branch-protection flows |
```

Add to the `## Next` table:

```markdown
| PR gate 2B: SARIF and stale-run recovery | Complete the accepted 2B design; changed-files-only execution remains later |
```

Add to `## Known Issues`:

```markdown
| GitHub App gate not live-verified | High | Register a test App, webhook endpoint, and repository; verify check runs and branch protection |
| Same-head gate re-evaluation window | Low | The prior check can remain visible briefly before the background task reopens it |
```

- [ ] **Step 6: Scan the docs for stale claims**

Run:

```powershell
rg -n "no GitHub App|no check-run|174 paths|197 operations|1037 backend|GitHub App, check-run" docs -g "*.md" -g "!**/superpowers/**"
```

Expected: no matches. The `superpowers` exclusion keeps historical v1 plans
and the 2A spec, which quote the old limitation, out of the scan. Then confirm
the new route names and counts are consistent:

```powershell
rg -n "GITHUB_APP_ENABLED|/api/github|OpenAPI paths|OpenAPI operations" docs -g "*.md" -g "!**/superpowers/**"
```

Test counts must match Step 8; OpenAPI counts must match Step 9. The API.md
schema line and the PROJECT_STATUS table must show the same path/operation
integers.

- [ ] **Step 7: Run the targeted gate and GitHub tests**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_gate_models.py tests/test_gate_service.py tests/test_gate_compat.py tests/test_gate_routes.py tests/test_gate_auth_scopes.py tests/test_gate_github_service.py tests/test_github_app_client.py tests/test_github_webhook.py tests/test_github_gate_config.py -q
```

Expected: PASS. If a test fails, fix the implementation or the test, rerun the
targeted suite, and do not continue to the full suite until it is green.

- [ ] **Step 8: Run the full backend suite**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/ -q
```

Expected: PASS, with only the documented skips (three real-Redis tests without
`REDIS_TEST_URL` and one Windows symlink test). Record the final pass/skip
counts for the status and roadmap documents.

- [ ] **Step 9: Run Ruff and the OpenAPI inventory**

```powershell
cd backend
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -c "from app import app; spec = app.openapi(); print('paths', len(spec['paths'])); print('operations', sum(len(item) for item in spec['paths'].values()))"
```

Expected: Ruff reports no violations. The OpenAPI inventory includes the six new
operations and four new paths. Update the counts in `docs/API.md` and
`docs/PROJECT_STATUS.md` with the printed values, then rerun Step 6.

- [ ] **Step 10: Verify the docs render and the route contract is complete**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_github_webhook.py tests/test_github_gate_config.py tests/test_gate_auth_scopes.py -q
rg -n "POST   /api/github/webhook|GET    /api/github/gate-config|POST   /api/github/installations/sync" ../docs/API.md
```

Expected: PASS and all three route lines are found. Confirm `docs/CI_GATE.md`
documents setup, permissions, webhook URL, environment, config API, branch
protection, re-evaluation, base freshness, forks, collisions, publish recovery,
and troubleshooting.

- [ ] **Step 11: Commit**

Only if authorized:

```powershell
git add docs/CI_GATE.md docs/API.md docs/ARCHITECTURE.md docs/PROJECT_STATUS.md docs/ROADMAP.md docs/INSTALLATION.md docs/TEAM_GUIDE.md
git commit -m "docs(gate): document the GitHub App check-run integration"
```

---

