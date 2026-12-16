"""Business logic for HOD and Principal gate pass review and approval."""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from apps.accounts.constants import ROLE_HOD, ROLE_PRINCIPAL
from apps.accounts.principal import MongoUser
from apps.audit.services import record_audit_event
from apps.gatepass.constants import (
    ALL_STATUSES,
    PASS_CATEGORIES,
    PASS_STATE_ACTIVE,
    PASS_STATE_EXPIRED,
    PASS_STATE_NOT_ISSUED,
    STATUS_APPROVED,
    STATUS_EXPIRED,
    STATUS_PENDING_HOD,
    STATUS_PENDING_PRINCIPAL,
    STATUS_REJECTED,
)
from apps.gatepass.services import sanitize_gate_pass_doc
from apps.gatepass.state_machine import (
    is_pass_window_expired,
    sync_expiry_if_elapsed,
    validate_status_transition,
)
from apps.notifications.services import notify_user, notify_users
from apps.security.qr_service import create_pass_credentials
from common.exceptions import (
    BadRequestError,
    InvalidTransitionError,
    NotFoundError,
    PermissionDeniedError,
)
from common.utils import parse_object_id, serialize_mongo_doc, utc_now
from database.repositories.approval_repository import ApprovalRepository
from database.repositories.gatepass_repository import GatePassRepository
from database.repositories.user_repository import UserRepository


def list_review_queue(
    *,
    default_status: str,
    query_params: Any,
    page: int,
    page_size: int,
) -> tuple[list[dict[str, Any]], int]:
    status_param = (query_params.get("status") or default_status).strip().upper()
    filters: dict[str, Any] = {}
    if status_param != "ALL":
        if status_param not in ALL_STATUSES:
            raise BadRequestError(f"Invalid status filter '{status_param}'.")
        filters["status"] = status_param

    department = (query_params.get("department") or "").strip()
    if department:
        filters["department"] = department

    category = (query_params.get("category") or "").strip().upper()
    if category:
        if category not in PASS_CATEGORIES:
            raise BadRequestError(f"Invalid category filter '{category}'.")
        filters["category"] = category

    docs, total = GatePassRepository.list_paginated(
        filters=filters,
        page=page,
        page_size=page_size,
        sort_asc=True,
    )
    now = utc_now()
    synced = [sync_expiry_if_elapsed(doc, now=now) for doc in docs]
    return [sanitize_gate_pass_doc(d) for d in synced], total  # type: ignore[misc]


def get_review_detail(pass_id_str: str) -> dict[str, Any]:
    pass_id = parse_object_id(pass_id_str, field_name="pass_id")
    doc = GatePassRepository.find_by_id(pass_id)
    if not doc:
        raise NotFoundError("Gate pass application not found.")
    doc = sync_expiry_if_elapsed(doc)
    actions = ApprovalRepository.list_by_gate_pass_id(pass_id)
    return {
        "gate_pass": sanitize_gate_pass_doc(doc),
        "approval_actions": [serialize_mongo_doc(a) for a in actions],
    }


def _ensure_not_self_decision(actor: MongoUser, doc: dict[str, Any]) -> None:
    if doc["student_user_id"] == actor.id:
        raise PermissionDeniedError("Users cannot approve or reject their own applications.")


def _expire_stale_pending_application(doc: dict[str, Any], now) -> None:
    GatePassRepository.atomic_transition(
        pass_id=doc["_id"],
        expected_filter={"status": doc["status"]},
        update_fields={
            "status": STATUS_EXPIRED,
            "pass_state": PASS_STATE_EXPIRED,
            "updated_at": now,
        },
    )


def hod_approve(
    hod: MongoUser,
    pass_id_str: str,
    *,
    comment: str = "",
    request: Any = None,
) -> dict[str, Any]:
    pass_id = parse_object_id(pass_id_str, field_name="pass_id")
    existing = GatePassRepository.find_by_id(pass_id)
    if not existing:
        raise NotFoundError("Gate pass application not found.")

    _ensure_not_self_decision(hod, existing)
    validate_status_transition(existing["status"], STATUS_APPROVED)

    now = utc_now()
    if is_pass_window_expired(existing, now=now):
        _expire_stale_pending_application(existing, now)
        raise InvalidTransitionError(
            "Cannot approve an application whose expected return time has already passed."
        )

    cleaned_comment = comment.strip() or None
    decision_snapshot = {
        "actor_user_id": hod.id,
        "actor_name": hod.full_name,
        "decision": "APPROVED",
        "comment": cleaned_comment,
        "decided_at": now,
    }

    credentials = create_pass_credentials(pass_id=pass_id)
    expires_at = existing.get("expected_return_time") or (
        existing["departure_time"] + timedelta(hours=12)
    )

    updated = GatePassRepository.atomic_transition(
        pass_id=pass_id,
        expected_filter={"status": STATUS_PENDING_HOD},
        update_fields={
            "status": STATUS_APPROVED,
            "pass_state": PASS_STATE_ACTIVE,
            "hod_decision": decision_snapshot,
            "pass_code": credentials["pass_code"],
            "pass_nonce": credentials["pass_nonce"],
            "pass_token_hash": credentials["pass_token_hash"],
            "return_token_hash": credentials["return_token_hash"],
            "issued_at": now,
            "valid_from": existing["departure_time"],
            "expires_at": expires_at,
            "updated_at": now,
        },
    )
    if not updated:
        raise InvalidTransitionError("Application is no longer pending HOD approval.")

    ApprovalRepository.create_action(
        gate_pass_id=pass_id,
        stage="HOD",
        decision="APPROVED",
        actor_user_id=hod.id,
        actor_name=hod.full_name,
        actor_role=ROLE_HOD,
        comment=cleaned_comment,
        previous_status=STATUS_PENDING_HOD,
        new_status=STATUS_APPROVED,
        now=now,
    )

    notify_user(
        recipient_user_id=existing["student_user_id"],
        event_type="PASS_APPROVED",
        title="Gate Pass QR Generated",
        message=(
            f"Your gate pass QR ({credentials['pass_code']}) has been approved by HOD "
            f"and is ready to scan at security."
        ),
        related_pass_id=pass_id,
    )

    record_audit_event(
        actor_user_id=hod.id,
        actor_role=hod.role,
        action="HOD_APPROVED",
        target_type="gate_pass",
        target_id=pass_id,
        metadata={
            "previous_status": STATUS_PENDING_HOD,
            "new_status": STATUS_APPROVED,
            "pass_code": credentials["pass_code"],
        },
        request=request,
    )

    return sanitize_gate_pass_doc(updated)  # type: ignore[return-value]


def hod_reject(
    hod: MongoUser,
    pass_id_str: str,
    *,
    reason: str,
    request: Any = None,
) -> dict[str, Any]:
    pass_id = parse_object_id(pass_id_str, field_name="pass_id")
    existing = GatePassRepository.find_by_id(pass_id)
    if not existing:
        raise NotFoundError("Gate pass application not found.")

    _ensure_not_self_decision(hod, existing)
    validate_status_transition(existing["status"], STATUS_REJECTED)
    if existing["status"] != STATUS_PENDING_HOD:
        raise InvalidTransitionError("HOD can only reject applications in PENDING_HOD status.")

    now = utc_now()
    cleaned_reason = reason.strip()
    decision_snapshot = {
        "actor_user_id": hod.id,
        "actor_name": hod.full_name,
        "decision": "REJECTED",
        "comment": cleaned_reason,
        "decided_at": now,
    }

    updated = GatePassRepository.atomic_transition(
        pass_id=pass_id,
        expected_filter={"status": STATUS_PENDING_HOD},
        update_fields={
            "status": STATUS_REJECTED,
            "pass_state": PASS_STATE_NOT_ISSUED,
            "hod_decision": decision_snapshot,
            "rejected_by_role": ROLE_HOD,
            "rejection_reason": cleaned_reason,
            "updated_at": now,
        },
    )
    if not updated:
        raise InvalidTransitionError("Application is no longer pending HOD approval.")

    ApprovalRepository.create_action(
        gate_pass_id=pass_id,
        stage="HOD",
        decision="REJECTED",
        actor_user_id=hod.id,
        actor_name=hod.full_name,
        actor_role=ROLE_HOD,
        comment=cleaned_reason,
        previous_status=STATUS_PENDING_HOD,
        new_status=STATUS_REJECTED,
        now=now,
    )

    notify_user(
        recipient_user_id=existing["student_user_id"],
        event_type="APPLICATION_REJECTED",
        title="Gate Pass Rejected by HOD",
        message=f"Your gate pass application was rejected by HOD. Reason: {cleaned_reason}",
        related_pass_id=pass_id,
    )

    record_audit_event(
        actor_user_id=hod.id,
        actor_role=hod.role,
        action="HOD_REJECTED",
        target_type="gate_pass",
        target_id=pass_id,
        metadata={
            "previous_status": STATUS_PENDING_HOD,
            "new_status": STATUS_REJECTED,
        },
        request=request,
    )

    return sanitize_gate_pass_doc(updated)  # type: ignore[return-value]


def principal_approve(
    principal: MongoUser,
    pass_id_str: str,
    *,
    comment: str = "",
    request: Any = None,
) -> dict[str, Any]:
    pass_id = parse_object_id(pass_id_str, field_name="pass_id")
    existing = GatePassRepository.find_by_id(pass_id)
    if not existing:
        raise NotFoundError("Gate pass application not found.")

    _ensure_not_self_decision(principal, existing)
    validate_status_transition(existing["status"], STATUS_APPROVED)

    now = utc_now()
    if is_pass_window_expired(existing, now=now):
        _expire_stale_pending_application(existing, now)
        raise InvalidTransitionError(
            "Cannot approve an application whose expected return time has already passed."
        )

    cleaned_comment = comment.strip() or None
    credentials = create_pass_credentials(pass_id=pass_id, now=now)
    decision_snapshot = {
        "actor_user_id": principal.id,
        "actor_name": principal.full_name,
        "decision": "APPROVED",
        "comment": cleaned_comment,
        "decided_at": now,
    }

    updated = GatePassRepository.atomic_transition(
        pass_id=pass_id,
        expected_filter={"status": STATUS_PENDING_PRINCIPAL},
        update_fields={
            "status": STATUS_APPROVED,
            "pass_state": PASS_STATE_ACTIVE,
            "principal_decision": decision_snapshot,
            "pass_code": credentials["pass_code"],
            "pass_nonce": credentials["pass_nonce"],
            "pass_token_hash": credentials["pass_token_hash"],
            "return_token_hash": credentials["return_token_hash"],
            "issued_at": now,
            "valid_from": existing["departure_time"],
            "expires_at": existing.get("expected_return_time") or (existing["departure_time"] + timedelta(hours=12)),
            "updated_at": now,
        },
    )
    if not updated:
        raise InvalidTransitionError("Application is no longer pending Principal approval.")

    ApprovalRepository.create_action(
        gate_pass_id=pass_id,
        stage="PRINCIPAL",
        decision="APPROVED",
        actor_user_id=principal.id,
        actor_name=principal.full_name,
        actor_role=ROLE_PRINCIPAL,
        comment=cleaned_comment,
        previous_status=STATUS_PENDING_PRINCIPAL,
        new_status=STATUS_APPROVED,
        now=now,
    )

    notify_user(
        recipient_user_id=existing["student_user_id"],
        event_type="PASS_ISSUED",
        title="Gate Pass Approved & QR Activated",
        message=(
            f"Your gate pass ({credentials['pass_code']}) has been approved by the Principal "
            "and is now active."
        ),
        related_pass_id=pass_id,
    )

    record_audit_event(
        actor_user_id=principal.id,
        actor_role=principal.role,
        action="PRINCIPAL_APPROVED",
        target_type="gate_pass",
        target_id=pass_id,
        metadata={
            "previous_status": STATUS_PENDING_PRINCIPAL,
            "new_status": STATUS_APPROVED,
        },
        request=request,
    )
    record_audit_event(
        actor_user_id=principal.id,
        actor_role=principal.role,
        action="PASS_ACTIVATED",
        target_type="gate_pass",
        target_id=pass_id,
        metadata={"pass_code": credentials["pass_code"]},
        request=request,
    )

    return sanitize_gate_pass_doc(updated)  # type: ignore[return-value]


def principal_reject(
    principal: MongoUser,
    pass_id_str: str,
    *,
    reason: str,
    request: Any = None,
) -> dict[str, Any]:
    pass_id = parse_object_id(pass_id_str, field_name="pass_id")
    existing = GatePassRepository.find_by_id(pass_id)
    if not existing:
        raise NotFoundError("Gate pass application not found.")

    _ensure_not_self_decision(principal, existing)
    validate_status_transition(existing["status"], STATUS_REJECTED)
    if existing["status"] != STATUS_PENDING_PRINCIPAL:
        raise InvalidTransitionError(
            "Principal can only reject applications in PENDING_PRINCIPAL status."
        )

    now = utc_now()
    cleaned_reason = reason.strip()
    decision_snapshot = {
        "actor_user_id": principal.id,
        "actor_name": principal.full_name,
        "decision": "REJECTED",
        "comment": cleaned_reason,
        "decided_at": now,
    }

    updated = GatePassRepository.atomic_transition(
        pass_id=pass_id,
        expected_filter={"status": STATUS_PENDING_PRINCIPAL},
        update_fields={
            "status": STATUS_REJECTED,
            "pass_state": PASS_STATE_NOT_ISSUED,
            "principal_decision": decision_snapshot,
            "rejected_by_role": ROLE_PRINCIPAL,
            "rejection_reason": cleaned_reason,
            "updated_at": now,
        },
    )
    if not updated:
        raise InvalidTransitionError("Application is no longer pending Principal approval.")

    ApprovalRepository.create_action(
        gate_pass_id=pass_id,
        stage="PRINCIPAL",
        decision="REJECTED",
        actor_user_id=principal.id,
        actor_name=principal.full_name,
        actor_role=ROLE_PRINCIPAL,
        comment=cleaned_reason,
        previous_status=STATUS_PENDING_PRINCIPAL,
        new_status=STATUS_REJECTED,
        now=now,
    )

    notify_user(
        recipient_user_id=existing["student_user_id"],
        event_type="APPLICATION_REJECTED",
        title="Gate Pass Rejected by Principal",
        message=f"Your gate pass application was rejected by the Principal. Reason: {cleaned_reason}",
        related_pass_id=pass_id,
    )

    record_audit_event(
        actor_user_id=principal.id,
        actor_role=principal.role,
        action="PRINCIPAL_REJECTED",
        target_type="gate_pass",
        target_id=pass_id,
        metadata={
            "previous_status": STATUS_PENDING_PRINCIPAL,
            "new_status": STATUS_REJECTED,
        },
        request=request,
    )

    return sanitize_gate_pass_doc(updated)  # type: ignore[return-value]
