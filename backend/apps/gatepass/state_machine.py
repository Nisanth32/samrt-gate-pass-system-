"""Centralized state-transition rules and expiry evaluation for gate passes."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from apps.gatepass.constants import (
    PASS_STATE_ACTIVE,
    PASS_STATE_COMPLETED,
    PASS_STATE_EXITED,
    PASS_STATE_EXPIRED,
    STATUS_APPROVED,
    STATUS_CANCELLED,
    STATUS_EXPIRED,
    STATUS_PENDING_HOD,
    STATUS_PENDING_PRINCIPAL,
    STATUS_REJECTED,
)
from common.exceptions import InvalidTransitionError
from common.utils import ensure_utc, utc_now
from database.repositories.gatepass_repository import GatePassRepository

ALLOWED_STATUS_TRANSITIONS: dict[str, frozenset[str]] = {
    STATUS_PENDING_HOD: frozenset({STATUS_PENDING_PRINCIPAL, STATUS_APPROVED, STATUS_REJECTED, STATUS_CANCELLED, STATUS_EXPIRED}),
    STATUS_PENDING_PRINCIPAL: frozenset({STATUS_APPROVED, STATUS_REJECTED, STATUS_CANCELLED, STATUS_EXPIRED}),
    STATUS_APPROVED: frozenset({STATUS_EXPIRED}),
    STATUS_REJECTED: frozenset(),
    STATUS_CANCELLED: frozenset(),
    STATUS_EXPIRED: frozenset(),
}


def validate_status_transition(current_status: str, target_status: str) -> None:
    """Ensure a status transition is explicitly permitted by the workflow."""
    allowed = ALLOWED_STATUS_TRANSITIONS.get(current_status, frozenset())
    if target_status not in allowed:
        raise InvalidTransitionError(
            f"Cannot transition gate pass from '{current_status}' to '{target_status}'."
        )


def is_pass_window_expired(doc: dict[str, Any], *, now: datetime | None = None) -> bool:
    """Return True if the pass/application expected_return_time has elapsed."""
    current_time = now or utc_now()
    expiry = doc.get("expires_at") or doc.get("expected_return_time")
    if expiry is None:
        return False
    return current_time > ensure_utc(expiry)


def sync_expiry_if_elapsed(doc: dict[str, Any], *, now: datetime | None = None) -> dict[str, Any]:
    """Atomically transition an elapsed APPROVED ACTIVE (un-exited) pass to EXPIRED.

    Passes already in EXITED state remain EXITED so overdue return alerts trigger
    and Security can still scan the Return QR when the student comes back.
    """
    current_time = now or utc_now()
    if (
        doc.get("status") == STATUS_APPROVED
        and doc.get("pass_state") == PASS_STATE_ACTIVE
        and is_pass_window_expired(doc, now=current_time)
    ):
        updated = GatePassRepository.atomic_transition(
            pass_id=doc["_id"],
            expected_filter={
                "status": STATUS_APPROVED,
                "pass_state": PASS_STATE_ACTIVE,
            },
            update_fields={
                "status": STATUS_EXPIRED,
                "pass_state": PASS_STATE_EXPIRED,
                "updated_at": current_time,
            },
        )
        if updated is not None:
            return updated
        refreshed = GatePassRepository.find_by_id(doc["_id"])
        if refreshed is not None:
            return refreshed
    return doc
