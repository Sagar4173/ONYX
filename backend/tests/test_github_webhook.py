"""Tests for signed GitHub webhook processing and the evaluation loop."""
from tests.secret_fixtures import synthetic
import hashlib
import hmac
import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from database import require_beanie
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


@pytest.fixture
def client(test_app):
    test_app.app.dependency_overrides[require_beanie] = lambda: None
    yield test_app
    test_app.app.dependency_overrides.clear()


def _signed(body: dict, secret=synthetic("sec", "ret")) -> tuple[bytes, dict]:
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
            synthetic("https://", "user:", "pass", "@github.com/acme/app"),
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
        config = MagicMock()
        config.repository_full_name = "acme/app"
        config.enabled = True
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
        raw, headers = _signed(_payload(), secret=synthetic('wrong'))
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
