"""GitHub OAuth connection lifecycle, PKCE state, refresh lease, and disconnect."""
import asyncio
import hashlib
import logging
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from pymongo import ReturnDocument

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


def _as_utc(value: Optional[datetime]) -> Optional[datetime]:
    """Treat naive datetimes loaded from MongoDB as UTC."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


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

    async def start_connect(
        self, user_id: str, return_to: Optional[str]
    ) -> Tuple[str, str]:
        _ensure_configured()
        safe_return = validate_return_to(return_to)
        raw_state = secrets.token_urlsafe(32)
        raw_browser_nonce = secrets.token_urlsafe(32)
        verifier, challenge = create_pkce_pair()
        now = _utc_now()
        await GitHubOAuthState(
            state_hash=_hash_state(raw_state),
            browser_nonce_hash=_hash_state(raw_browser_nonce),
            user_id=user_id,
            return_to=safe_return,
            encrypted_code_verifier=encrypt_secret(verifier),
            created_at=now,
            expires_at=now + _STATE_TTL,
        ).insert()
        authorize_url = build_authorize_url(
            settings.github_oauth_client_id.strip(),
            settings.github_oauth_redirect_uri.strip(),
            raw_state,
            challenge,
        )
        return authorize_url, raw_browser_nonce

    async def _consume_state(
        self, raw_state: Optional[str], raw_browser_nonce: Optional[str]
    ) -> GitHubOAuthState:
        if (
            not raw_state
            or not isinstance(raw_state, str)
            or len(raw_state) > 512
            or not raw_browser_nonce
            or not isinstance(raw_browser_nonce, str)
            or len(raw_browser_nonce) > 512
        ):
            raise GitHubOAuthStateError("Invalid state.")
        now = _utc_now()
        # Use the Motor collection for the atomic delete-and-return; Beanie's
        # Document class does not expose find_one_and_delete.
        raw_record = await GitHubOAuthState.get_motor_collection().find_one_and_delete(
            {
                "state_hash": _hash_state(raw_state),
                "browser_nonce_hash": _hash_state(raw_browser_nonce),
                "expires_at": {"$gt": now},
            }
        )
        if raw_record is None:
            raise GitHubOAuthStateError("State expired or already used.")
        return GitHubOAuthState.model_validate(raw_record)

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
        self,
        code: Optional[str],
        state: Optional[str],
        error: Optional[str],
        browser_nonce: Optional[str] = None,
    ) -> Tuple[str, str]:
        if not self._configured():
            return "/projects/new", "unavailable"
        try:
            record = await self._consume_state(state, browser_nonce)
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
        updated = await GitHubConnection.get_motor_collection().find_one_and_update(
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
            return_document=ReturnDocument.AFTER,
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
            and _as_utc(connection.refresh_lease_expires_at) > _utc_now()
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
                    or _as_utc(refreshed.access_token_expires_at)
                    > _utc_now() + _REFRESH_WINDOW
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
            and _as_utc(connection.access_token_expires_at)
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
