"""Security verification and gate exit/return business services."""
from __future__ import annotations

import hmac
from datetime import timedelta
from typing import Any

from django.conf import settings

from apps.accounts.principal import MongoUser
from apps.audit.services import record_audit_event
from apps.gatepass.constants import (
    PASS_STATE_ACTIVE,
    PASS_STATE_COMPLETED,
    PASS_STATE_EXITED,
    PASS_STATE_EXPIRED,
    STATUS_APPROVED,
    STATUS_CANCELLED,
    STATUS_EXPIRED,
    STATUS_REJECTED,
)
from apps.gatepass.state_machine import is_pass_window_expired, sync_expiry_if_elapsed
from apps.notifications.services import notify_user
from apps.security.qr_service import derive_qr_token, hash_qr_token
from common.exceptions import (
    ConflictError,
    InvalidTransitionError,
    NotFoundError,
)
from common.utils import ensure_utc, format_datetime, parse_object_id, serialize_mongo_doc, utc_now
from database.repositories.gatepass_repository import GatePassRepository
from database.repositories.security_event_repository import SecurityEventRepository


def _build_security_verification_view(doc: dict[str, Any]) -> dict[str, Any]:
    """Return the minimum student and pass details required by Security."""
    pass_state = doc.get("pass_state")
    allowed_next = None
    if pass_state == PASS_STATE_ACTIVE:
        allowed_next = "EXIT"
    elif pass_state == PASS_STATE_EXITED:
        allowed_next = "RETURN"

    return {
        "pass_id": str(doc["_id"]),
        "pass_code": doc.get("pass_code"),
        "status": doc.get("status"),
        "pass_state": pass_state,
        "allowed_next_action": allowed_next,
        "student_name": doc.get("student_name"),
        "student_code": doc.get("student_code"),
        "department": doc.get("department"),
        "destination": doc.get("destination"),
        "category": doc.get("category"),
        "valid_from": format_datetime(doc.get("valid_from")),
        "expires_at": format_datetime(doc.get("expires_at")),
        "exited_at": format_datetime(doc.get("exited_at")),
        "returned_at": format_datetime(doc.get("returned_at")),
    }


def _resolve_pass_for_security(
    *,
    security_user: MongoUser,
    qr_token: str,
    pass_code: str,
    request: Any = None,
) -> dict[str, Any]:
    doc: dict[str, Any] | None = None
    if qr_token:
        token_hash = hash_qr_token(qr_token)
        doc = GatePassRepository.find_by_token_hash(token_hash)
        if doc is not None:
            nonce = doc.get("pass_nonce") or ""
            expected_token = derive_qr_token(pass_id=doc["_id"], pass_nonce=nonce)
            if not hmac.compare_digest(qr_token, expected_token):
                doc = None
    elif pass_code:
        doc = GatePassRepository.find_by_pass_code(pass_code)

    if doc is None:
        record_audit_event(
            actor_user_id=security_user.id,
            actor_role=security_user.role,
            action="SECURITY_VERIFY_FAILED",
            target_type="gate_pass",
            target_id=pass_code or "unknown_qr",
            metadata={"reason": "TOKEN_OR_CODE_NOT_FOUND"},
            request=request,
        )
        raise NotFoundError("Invalid or unrecognized gate pass.")

    return sync_expiry_if_elapsed(doc)


def _validate_pass_usability(
    *,
    doc: dict[str, Any],
    security_user: MongoUser,
    event_type: str,
    gate_name: str | None,
    notes: str | None,
    now,
) -> None:
    status_val = doc.get("status")
    pass_state = doc.get("pass_state")
    denial_reason: str | None = None

    if status_val == STATUS_CANCELLED:
        denial_reason = "Gate pass application has been cancelled."
    elif status_val == STATUS_REJECTED:
        denial_reason = "Gate pass application was rejected."
    elif status_val == STATUS_EXPIRED or pass_state == PASS_STATE_EXPIRED or is_pass_window_expired(doc, now=now):
        denial_reason = "Gate pass has expired."
    elif status_val != STATUS_APPROVED:
        denial_reason = "Gate pass is not approved for use."
    else:
        grace = timedelta(minutes=getattr(settings, "PASS_EARLY_EXIT_GRACE_MINUTES", 15))
        valid_from = doc.get("valid_from") or doc.get("departure_time")
        if valid_from is not None and now < ensure_utc(valid_from) - grace:
            denial_reason = "Gate pass is not yet within its valid departure window."

    if denial_reason is not None:
        SecurityEventRepository.create_event(
            gate_pass_id=doc["_id"],
            student_user_id=doc["student_user_id"],
            pass_code=doc.get("pass_code") or "UNISSUED",
            event_type=event_type,
            outcome="DENIED",
            reason=denial_reason,
            security_user_id=security_user.id,
            security_user_name=security_user.full_name,
            gate_name=gate_name,
            notes=notes,
            now=now,
        )
        raise InvalidTransitionError(denial_reason)


def verify_gate_pass(
    security_user: MongoUser,
    validated_data: dict[str, Any],
    *,
    request: Any = None,
) -> dict[str, Any]:
    now = utc_now()
    doc = _resolve_pass_for_security(
        security_user=security_user,
        qr_token=validated_data["qr_token"],
        pass_code=validated_data["pass_code"],
        request=request,
    )
    _validate_pass_usability(
        doc=doc,
        security_user=security_user,
        event_type="VERIFY",
        gate_name=validated_data.get("gate_name"),
        notes=validated_data.get("notes"),
        now=now,
    )

    if doc.get("pass_state") == PASS_STATE_COMPLETED:
        SecurityEventRepository.create_event(
            gate_pass_id=doc["_id"],
            student_user_id=doc["student_user_id"],
            pass_code=doc["pass_code"],
            event_type="VERIFY",
            outcome="DENIED",
            reason="Gate pass has already been fully used (exit and return completed).",
            security_user_id=security_user.id,
            security_user_name=security_user.full_name,
            gate_name=validated_data.get("gate_name"),
            notes=validated_data.get("notes"),
            now=now,
        )
        raise InvalidTransitionError("Gate pass has already completed exit and return.")

    event_doc = SecurityEventRepository.create_event(
        gate_pass_id=doc["_id"],
        student_user_id=doc["student_user_id"],
        pass_code=doc["pass_code"],
        event_type="VERIFY",
        outcome="ALLOWED",
        reason=None,
        security_user_id=security_user.id,
        security_user_name=security_user.full_name,
        gate_name=validated_data.get("gate_name"),
        notes=validated_data.get("notes"),
        now=now,
    )

    record_audit_event(
        actor_user_id=security_user.id,
        actor_role=security_user.role,
        action="SECURITY_VERIFY",
        target_type="gate_pass",
        target_id=doc["_id"],
        metadata={
            "pass_code": doc["pass_code"],
            "pass_state": doc["pass_state"],
        },
        request=request,
    )

    return {
        "valid": True,
        "pass": _build_security_verification_view(doc),
        "event": serialize_mongo_doc(event_doc),
    }


def record_gate_exit(
    security_user: MongoUser,
    validated_data: dict[str, Any],
    *,
    request: Any = None,
) -> dict[str, Any]:
    now = utc_now()
    doc = _resolve_pass_for_security(
        security_user=security_user,
        qr_token=validated_data["qr_token"],
        pass_code=validated_data["pass_code"],
        request=request,
    )
    _validate_pass_usability(
        doc=doc,
        security_user=security_user,
        event_type="EXIT",
        gate_name=validated_data.get("gate_name"),
        notes=validated_data.get("notes"),
        now=now,
    )

    pass_state = doc.get("pass_state")
    if pass_state == PASS_STATE_EXITED:
        SecurityEventRepository.create_event(
            gate_pass_id=doc["_id"],
            student_user_id=doc["student_user_id"],
            pass_code=doc["pass_code"],
            event_type="EXIT",
            outcome="DENIED",
            reason="Duplicate exit attempt: student has already exited on this pass.",
            security_user_id=security_user.id,
            security_user_name=security_user.full_name,
            gate_name=validated_data.get("gate_name"),
            notes=validated_data.get("notes"),
            now=now,
        )
        raise ConflictError("Exit has already been recorded for this gate pass.")

    if pass_state == PASS_STATE_COMPLETED:
        raise ConflictError("Gate pass has already completed exit and return.")

    updated = GatePassRepository.atomic_transition(
        pass_id=doc["_id"],
        expected_filter={
            "status": STATUS_APPROVED,
            "pass_state": PASS_STATE_ACTIVE,
        },
        update_fields={
            "pass_state": PASS_STATE_EXITED,
            "exited_at": now,
            "updated_at": now,
        },
    )
    if not updated:
        raise ConflictError("Gate pass is no longer in ACTIVE state for exit.")

    event_doc = SecurityEventRepository.create_event(
        gate_pass_id=doc["_id"],
        student_user_id=doc["student_user_id"],
        pass_code=doc["pass_code"],
        event_type="EXIT",
        outcome="ALLOWED",
        reason=None,
        security_user_id=security_user.id,
        security_user_name=security_user.full_name,
        gate_name=validated_data.get("gate_name"),
        notes=validated_data.get("notes"),
        now=now,
    )

    notify_user(
        recipient_user_id=doc["student_user_id"],
        event_type="GATE_EXIT",
        title="Campus Exit Recorded",
        message=f"Exit recorded for pass {doc['pass_code']}.",
        related_pass_id=doc["_id"],
    )

    record_audit_event(
        actor_user_id=security_user.id,
        actor_role=security_user.role,
        action="GATE_EXIT_RECORDED",
        target_type="gate_pass",
        target_id=doc["_id"],
        metadata={
            "pass_code": doc["pass_code"],
            "gate_name": validated_data.get("gate_name"),
        },
        request=request,
    )

    return {
        "pass": _build_security_verification_view(updated),
        "event": serialize_mongo_doc(event_doc),
    }


def record_gate_return(
    security_user: MongoUser,
    validated_data: dict[str, Any],
    *,
    request: Any = None,
) -> dict[str, Any]:
    now = utc_now()
    doc = _resolve_pass_for_security(
        security_user=security_user,
        qr_token=validated_data["qr_token"],
        pass_code=validated_data["pass_code"],
        request=request,
    )
    _validate_pass_usability(
        doc=doc,
        security_user=security_user,
        event_type="RETURN",
        gate_name=validated_data.get("gate_name"),
        notes=validated_data.get("notes"),
        now=now,
    )

    pass_state = doc.get("pass_state")
    if pass_state == PASS_STATE_ACTIVE:
        SecurityEventRepository.create_event(
            gate_pass_id=doc["_id"],
            student_user_id=doc["student_user_id"],
            pass_code=doc["pass_code"],
            event_type="RETURN",
            outcome="DENIED",
            reason="Cannot record return before student exit is recorded.",
            security_user_id=security_user.id,
            security_user_name=security_user.full_name,
            gate_name=validated_data.get("gate_name"),
            notes=validated_data.get("notes"),
            now=now,
        )
        raise InvalidTransitionError("Cannot record return before exit has been recorded.")

    if pass_state == PASS_STATE_COMPLETED:
        SecurityEventRepository.create_event(
            gate_pass_id=doc["_id"],
            student_user_id=doc["student_user_id"],
            pass_code=doc["pass_code"],
            event_type="RETURN",
            outcome="DENIED",
            reason="Duplicate return attempt: student return already recorded.",
            security_user_id=security_user.id,
            security_user_name=security_user.full_name,
            gate_name=validated_data.get("gate_name"),
            notes=validated_data.get("notes"),
            now=now,
        )
        raise ConflictError("Return has already been recorded for this gate pass.")

    updated = GatePassRepository.atomic_transition(
        pass_id=doc["_id"],
        expected_filter={
            "status": STATUS_APPROVED,
            "pass_state": PASS_STATE_EXITED,
        },
        update_fields={
            "pass_state": PASS_STATE_COMPLETED,
            "returned_at": now,
            "updated_at": now,
        },
    )
    if not updated:
        raise ConflictError("Gate pass is no longer in EXITED state for return.")

    event_doc = SecurityEventRepository.create_event(
        gate_pass_id=doc["_id"],
        student_user_id=doc["student_user_id"],
        pass_code=doc["pass_code"],
        event_type="RETURN",
        outcome="ALLOWED",
        reason=None,
        security_user_id=security_user.id,
        security_user_name=security_user.full_name,
        gate_name=validated_data.get("gate_name"),
        notes=validated_data.get("notes"),
        now=now,
    )

    notify_user(
        recipient_user_id=doc["student_user_id"],
        event_type="GATE_RETURN",
        title="Campus Return Recorded",
        message=f"Return recorded for pass {doc['pass_code']}. Pass is now completed.",
        related_pass_id=doc["_id"],
    )

    record_audit_event(
        actor_user_id=security_user.id,
        actor_role=security_user.role,
        action="GATE_RETURN_RECORDED",
        target_type="gate_pass",
        target_id=doc["_id"],
        metadata={
            "pass_code": doc["pass_code"],
            "gate_name": validated_data.get("gate_name"),
        },
        request=request,
    )

    return {
        "pass": _build_security_verification_view(updated),
        "event": serialize_mongo_doc(event_doc),
    }


def list_security_events(
    *,
    query_params: Any,
    page: int,
    page_size: int,
) -> tuple[list[dict[str, Any]], int]:
    filters: dict[str, Any] = {}
    pass_id_raw = (query_params.get("pass_id") or "").strip()
    if pass_id_raw:
        filters["gate_pass_id"] = parse_object_id(pass_id_raw, field_name="pass_id")

    event_type = (query_params.get("event_type") or "").strip().upper()
    if event_type:
        filters["event_type"] = event_type

    outcome = (query_params.get("outcome") or "").strip().upper()
    if outcome:
        filters["outcome"] = outcome

    docs, total = SecurityEventRepository.list_events(
        filters=filters,
        page=page,
        page_size=page_size,
    )
    return [serialize_mongo_doc(d) for d in docs], total  # type: ignore[misc]
