"""Bounded per-user onboarding state helpers.

Onboarding progress is stored under ``user.settings["onboarding"]`` so it
follows the account across browsers and never grows unbounded. Steps that can
be derived from real data (projects, scans, automation) are computed by the
onboarding route; only explicit user actions (reviewing a completed report)
are tracked here.
"""
from __future__ import annotations

from typing import Any, Dict, List, Mapping, Tuple

from utils.datetime_utils import utc_now

ONBOARDING_VERSION = 1
TRACKABLE_STEP_KEYS = frozenset({"review_findings"})
MAX_TRACKED_STEPS = 4
_MAX_ISO_LENGTH = 80


def _iso_now() -> str:
    return utc_now().isoformat()


def new_onboarding_state() -> Dict[str, Any]:
    """Return a fresh, JSON-safe onboarding state record."""
    now = _iso_now()
    return {
        "version": ONBOARDING_VERSION,
        "started_at": now,
        "completed": False,
        "completed_at": None,
        "dismissed": False,
        "dismissed_at": None,
        "completed_steps": [],
        "updated_at": now,
    }


def _clean_iso(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()[:_MAX_ISO_LENGTH]
    return ""


def read_onboarding_state(user: Any) -> Tuple[Dict[str, Any], bool]:
    """Return ``(state, has_record)`` for a user, sanitizing stored values."""
    settings = getattr(user, "settings", None)
    raw = settings.get("onboarding") if isinstance(settings, dict) else None
    if not isinstance(raw, Mapping):
        return new_onboarding_state(), False

    state = new_onboarding_state()
    for key in ("started_at", "completed_at", "dismissed_at", "updated_at"):
        cleaned = _clean_iso(raw.get(key))
        if cleaned:
            state[key] = cleaned
    state["completed"] = raw.get("completed") is True
    state["dismissed"] = raw.get("dismissed") is True

    completed_steps: List[str] = []
    raw_steps = raw.get("completed_steps")
    if isinstance(raw_steps, list):
        for item in raw_steps:
            if (
                isinstance(item, str)
                and item in TRACKABLE_STEP_KEYS
                and item not in completed_steps
            ):
                completed_steps.append(item)
    state["completed_steps"] = completed_steps[:MAX_TRACKED_STEPS]
    return state, True


def write_onboarding_state(user: Any, state: Mapping[str, Any]) -> None:
    """Persist onboarding state without clobbering other user settings."""
    settings = getattr(user, "settings", None)
    next_settings = dict(settings) if isinstance(settings, dict) else {}
    next_state = dict(state)
    steps = next_state.get("completed_steps")
    if isinstance(steps, list):
        next_state["completed_steps"] = [
            item for item in steps if item in TRACKABLE_STEP_KEYS
        ][:MAX_TRACKED_STEPS]
    next_settings["onboarding"] = next_state
    user.settings = next_settings
