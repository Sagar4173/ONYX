"""Human response state for leaked secrets.

The service never accepts or returns a plaintext secret. It only records the
decision, evidence, and timeline around a SecretRecord.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from beanie.operators import In
from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

from models.secret_history import (
    MAX_RESPONSE_EVENTS,
    SecretRecord,
    SecretResponse,
    SecretResponseAction,
    SecretResponseEvent,
    SecretResponseStatus,
)
from models.user import User
from utils.url_redaction import has_embedded_credentials

logger = logging.getLogger(__name__)

MIN_REQUIRED_NOTE_LENGTH = 5
MAX_NOTE_LENGTH = 2000
MAX_REFERENCE_LENGTH = 2048
MAX_OWNER_LENGTH = 200

ALLOWED_TRANSITIONS: Dict[SecretResponseStatus, frozenset[SecretResponseStatus]] = {
    SecretResponseStatus.NEEDS_REVIEW: frozenset(
        {
            SecretResponseStatus.CONFIRMED,
            SecretResponseStatus.FALSE_POSITIVE,
            SecretResponseStatus.ACCEPTED_RISK,
        }
    ),
    SecretResponseStatus.CONFIRMED: frozenset(
        {
            SecretResponseStatus.ROTATED,
            SecretResponseStatus.FALSE_POSITIVE,
            SecretResponseStatus.ACCEPTED_RISK,
            SecretResponseStatus.NEEDS_REVIEW,
        }
    ),
    SecretResponseStatus.ROTATED: frozenset({SecretResponseStatus.NEEDS_REVIEW}),
    SecretResponseStatus.FALSE_POSITIVE: frozenset({SecretResponseStatus.NEEDS_REVIEW}),
    SecretResponseStatus.ACCEPTED_RISK: frozenset({SecretResponseStatus.NEEDS_REVIEW}),
}

REQUIRED_NOTE_STATUSES = frozenset(
    {
        SecretResponseStatus.ROTATED,
        SecretResponseStatus.FALSE_POSITIVE,
        SecretResponseStatus.ACCEPTED_RISK,
    }
)

_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WHITESPACE_RE = re.compile(r"\s+")
_SECRET_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----", re.IGNORECASE),
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bsk_live_[A-Za-z0-9]{16,}\b"),
    re.compile(r"\brk_live_[A-Za-z0-9]{16,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
)


def _reject_secret_like(value: str, field: str) -> None:
    if any(pattern.search(value) for pattern in _SECRET_PATTERNS):
        raise HTTPException(
            status_code=422,
            detail=(
                f"{field} must not contain a credential value. "
                "Record a reference or a description instead."
            ),
        )


def clean_note(value: Optional[str]) -> Optional[str]:
    """Normalize a bounded note and reject obvious credential values."""
    if value is None:
        return None
    text = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return None
    if len(text) > MAX_NOTE_LENGTH:
        raise HTTPException(
            status_code=422,
            detail=f"note must be at most {MAX_NOTE_LENGTH} characters",
        )
    if _CONTROL_RE.search(text):
        raise HTTPException(status_code=422, detail="note contains unsupported characters")
    _reject_secret_like(text, "note")
    return text


def clean_owner(value: Optional[str]) -> Optional[str]:
    """Normalize a bounded owner label."""
    if value is None:
        return None
    text = _WHITESPACE_RE.sub(" ", value).strip()
    if not text:
        return None
    if len(text) > MAX_OWNER_LENGTH:
        raise HTTPException(
            status_code=422,
            detail=f"owner must be at most {MAX_OWNER_LENGTH} characters",
        )
    if _CONTROL_RE.search(text):
        raise HTTPException(status_code=422, detail="owner contains unsupported characters")
    _reject_secret_like(text, "owner")
    return text


def clean_reference(value: Optional[str]) -> Optional[str]:
    """Normalize an evidence URL without fetching it."""
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    if len(text) > MAX_REFERENCE_LENGTH:
        raise HTTPException(
            status_code=422,
            detail=f"reference must be at most {MAX_REFERENCE_LENGTH} characters",
        )
    if _CONTROL_RE.search(text) or _WHITESPACE_RE.search(text):
        raise HTTPException(
            status_code=422,
            detail="reference must be a single URL without whitespace",
        )
    try:
        parsed = urlparse(text)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="reference is not a valid URL") from exc
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise HTTPException(
            status_code=422,
            detail="reference must be an absolute http or https URL",
        )
    if has_embedded_credentials(text):
        raise HTTPException(
            status_code=422,
            detail="reference must not contain embedded credentials",
        )
    _reject_secret_like(text, "reference")
    return text


def validate_transition(
    current: SecretResponseStatus,
    target: SecretResponseStatus,
    has_evidence: bool,
) -> None:
    """Raise 422 when a response transition is not allowed."""
    if target == current:
        if not has_evidence:
            raise HTTPException(
                status_code=422,
                detail="Provide a note, reference, or owner to record evidence",
            )
        return
    if target not in ALLOWED_TRANSITIONS[current]:
        raise HTTPException(
            status_code=422,
            detail=f"Cannot move a secret response from {current.value} to {target.value}",
        )


def _actor_name(actor: User) -> str:
    name = (getattr(actor, "full_name", "") or getattr(actor, "username", "") or "").strip()
    return name or "Unknown user"


def _action_for(
    current: SecretResponseStatus,
    target: SecretResponseStatus,
) -> SecretResponseAction:
    if target == current:
        return SecretResponseAction.EVIDENCE_ADDED
    if target == SecretResponseStatus.NEEDS_REVIEW:
        return SecretResponseAction.REOPENED
    return SecretResponseAction(target.value)


class SecretResponseService:
    async def get_for_record(self, record_id: str) -> Optional[SecretResponse]:
        return await SecretResponse.find_one(
            SecretResponse.secret_record_id == record_id
        )

    async def get_for_records(
        self, record_ids: List[str]
    ) -> Dict[str, SecretResponse]:
        if not record_ids:
            return {}
        responses = await SecretResponse.find(
            In(SecretResponse.secret_record_id, record_ids)
        ).to_list()
        return {response.secret_record_id: response for response in responses}

    async def get_for_project(self, project_id: str) -> List[SecretResponse]:
        return await SecretResponse.find(
            SecretResponse.project_id == project_id
        ).to_list()

    async def record_response(
        self,
        record: SecretRecord,
        project_id: str,
        actor: User,
        status: SecretResponseStatus,
        note: Optional[str] = None,
        reference: Optional[str] = None,
        owner: Optional[str] = None,
    ) -> SecretResponse:
        record_id = str(record.id)
        actor_id = str(actor.id)
        actor_name = _actor_name(actor)
        now = datetime.now(timezone.utc)

        cleaned_note = clean_note(note)
        cleaned_reference = clean_reference(reference)
        cleaned_owner = clean_owner(owner)

        current = await self.get_for_record(record_id)
        current_status = (
            current.status if current else SecretResponseStatus.NEEDS_REVIEW
        )
        has_evidence = any(
            value is not None
            for value in (cleaned_note, cleaned_reference, cleaned_owner)
        )
        validate_transition(current_status, status, has_evidence)

        if status in REQUIRED_NOTE_STATUSES and status != current_status:
            if cleaned_note is None or len(cleaned_note) < MIN_REQUIRED_NOTE_LENGTH:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"A note of at least {MIN_REQUIRED_NOTE_LENGTH} characters "
                        f"is required to mark a secret response {status.value}"
                    ),
                )

        effective_owner = cleaned_owner
        if effective_owner is None and current is not None:
            effective_owner = current.owner
        if (
            effective_owner is None
            and status in (SecretResponseStatus.ROTATED, SecretResponseStatus.ACCEPTED_RISK)
        ):
            effective_owner = actor_name

        effective_note = (
            cleaned_note
            if cleaned_note is not None
            else (current.note if current is not None else None)
        )
        effective_reference = (
            cleaned_reference
            if cleaned_reference is not None
            else (current.reference if current is not None else None)
        )

        event = SecretResponseEvent(
            action=_action_for(current_status, status),
            at=now,
            actor_type="user",
            actor_id=actor_id,
            actor_name=actor_name,
            from_status=current_status,
            to_status=status,
            note=cleaned_note,
            reference=cleaned_reference,
            owner=cleaned_owner,
        )

        if current is None:
            response = SecretResponse(
                secret_record_id=record_id,
                project_id=project_id,
                status=status,
                owner=effective_owner,
                note=effective_note,
                reference=effective_reference,
                created_by=actor_id,
                updated_by=actor_id,
                updated_by_name=actor_name,
                revision=0,
                events=[event],
            )
            try:
                await response.insert()
            except DuplicateKeyError as exc:
                raise HTTPException(
                    status_code=409,
                    detail="This response was just updated by another user. Refresh and retry.",
                ) from exc
            return response

        update = {
            "$set": {
                "status": status.value,
                "owner": effective_owner,
                "note": effective_note,
                "reference": effective_reference,
                "updated_at": now,
                "updated_by": actor_id,
                "updated_by_name": actor_name,
            },
            "$inc": {"revision": 1},
            "$push": {
                "events": {
                    "$each": [event.model_dump(mode="json")],
                    "$slice": -MAX_RESPONSE_EVENTS,
                }
            },
        }
        result = await SecretResponse.get_motor_collection().update_one(
            {"_id": current.id, "revision": current.revision},
            update,
        )
        if result.matched_count == 0:
            raise HTTPException(
                status_code=409,
                detail="This response changed while you were editing it. Refresh and retry.",
            )
        updated = await SecretResponse.get(current.id)
        if updated is None:
            raise HTTPException(
                status_code=409,
                detail="The response could not be reloaded. Refresh and retry.",
            )
        return updated

    async def append_system_event(
        self,
        record_id: str,
        action: SecretResponseAction,
        note: Optional[str] = None,
    ) -> None:
        event = SecretResponseEvent(
            action=action,
            at=datetime.now(timezone.utc),
            actor_type="system",
            actor_name="ONYX scanner",
            note=note,
        )
        await SecretResponse.get_motor_collection().update_one(
            {"secret_record_id": record_id},
            {
                "$set": {"updated_at": datetime.now(timezone.utc)},
                "$push": {
                    "events": {
                        "$each": [event.model_dump(mode="json")],
                        "$slice": -MAX_RESPONSE_EVENTS,
                    }
                },
            },
        )

    def serialize(
        self,
        response: Optional[SecretResponse],
        include_events: bool = False,
    ) -> Optional[Dict[str, Any]]:
        if response is None:
            return None
        payload: Dict[str, Any] = {
            "secret_record_id": response.secret_record_id,
            "project_id": response.project_id,
            "status": response.status.value,
            "owner": response.owner,
            "note": response.note,
            "reference": response.reference,
            "created_at": _iso(response.created_at),
            "updated_at": _iso(response.updated_at),
            "updated_by_name": response.updated_by_name,
            "revision": response.revision,
        }
        if include_events:
            payload["events"] = [
                event.model_dump(mode="json") for event in response.events
            ]
        return payload

    def default_payload(self, record_id: str) -> Dict[str, Any]:
        return {
            "secret_record_id": record_id,
            "project_id": None,
            "status": SecretResponseStatus.NEEDS_REVIEW.value,
            "owner": None,
            "note": None,
            "reference": None,
            "created_at": None,
            "updated_at": None,
            "updated_by_name": None,
            "revision": 0,
            "events": [],
        }


def _iso(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


__all__ = [
    "ALLOWED_TRANSITIONS",
    "MIN_REQUIRED_NOTE_LENGTH",
    "REQUIRED_NOTE_STATUSES",
    "SecretResponseService",
    "clean_note",
    "clean_owner",
    "clean_reference",
    "validate_transition",
]
