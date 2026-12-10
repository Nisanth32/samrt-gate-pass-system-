"""Business services for student gate pass applications and safe serialization."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from bson import ObjectId

from apps.accounts.constants import ROLE_HOD, ROLE_STUDENT
from apps.accounts.principal import MongoUser
from apps.audit.services import record_audit_event
from apps.gatepass.constants import (
    ALL_STATUSES,
    PASS_CATEGORIES,
    PASS_STATE_CANCELLED,
    PASS_STATE_NOT_ISSUED,
    PENDING_STATUSES,
    STATUS_CANCELLED,
    STATUS_PENDING_HOD,
)
from apps.gatepass.state_machine import sync_expiry_if_elapsed, validate_status_transition
from apps.notifications.services import notify_user, notify_users
from common.exceptions import BadRequestError, InvalidTransitionError, NotFoundError, PermissionDeniedError
from common.utils import parse_object_id, serialize_mongo_doc, utc_now
from database.repositories.gatepass_repository import GatePassRepository
from database.repositories.staff_repository import StaffRepository
from database.repositories.student_repository import StudentRepository
from database.repositories.user_repository import UserRepository


def sanitize_gate_pass_doc(doc: dict[str, Any] | None) -> dict[str, Any] | None:
    """Serialize a gate_pass document while stripping internal token secrets."""
    if doc is None:
        return None
    serialized = serialize_mongo_doc(doc)
    if serialized is not None:
        serialized.pop("pass_nonce", None)
        serialized.pop("pass_token_hash", None)
        serialized.setdefault("pass_code", None)
    return serialized


def _parse_iso_date_filter(raw: str, *, end_of_day: bool = False) -> datetime:
    cleaned = raw.strip()
    try:
        if len(cleaned) == 10:
            dt = datetime.strptime(cleaned, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            if end_of_day:
                dt = dt.replace(hour=23, minute=59, second=59, microsecond=999999)
            return dt
        if cleaned.endswith("Z"):
            cleaned = cleaned[:-1] + "+00:00"
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError as exc:
        raise BadRequestError("Invalid date filter format. Use ISO-8601 or YYYY-MM-DD.") from exc


def _resolve_hod_recipient_ids(department: str | None) -> list[ObjectId]:
    if department:
        dept_staff = StaffRepository.find_by_role_and_department(ROLE_HOD, department)
        dept_user_ids = [s["user_id"] for s in dept_staff]
        if dept_user_ids:
            active_hods = UserRepository.list_active_by_role(ROLE_HOD)
            active_set = {u["_id"] for u in active_hods}
            matched = [uid for uid in dept_user_ids if uid in active_set]
            if matched:
                return matched
    return [u["_id"] for u in UserRepository.list_active_by_role(ROLE_HOD)]


def create_gate_pass_application(
    student: MongoUser,
    validated_data: dict[str, Any],
    *,
    request: Any = None,
) -> dict[str, Any]:
    student_profile = StudentRepository.find_by_user_id(student.id)
    if not student_profile:
        raise NotFoundError("Student profile not found. Complete profile before applying.")

    now = utc_now()
    doc: dict[str, Any] = {
        "student_user_id": student.id,
        "student_profile_id": student_profile["_id"],
        "student_name": student.full_name,
        "student_code": student_profile.get("student_code"),
        "department": student_profile.get("department"),
        "reason": validated_data["reason"],
        "destination": validated_data["destination"],
        "category": validated_data.get("category", "OTHER"),
        "departure_time": validated_data["departure_time"],
        "expected_return_time": validated_data["expected_return_time"],
        "status": STATUS_PENDING_HOD,
        "pass_state": PASS_STATE_NOT_ISSUED,
        "hod_decision": None,
        "principal_decision": None,
        "rejected_by_role": None,
        "rejection_reason": None,
        "cancelled_at": None,
        "cancellation_reason": None,
        "issued_at": None,
        "valid_from": None,
        "expires_at": None,
        "exited_at": None,
        "returned_at": None,
        "created_at": now,
        "updated_at": now,
    }
    created = GatePassRepository.create_application(doc)

    hod_ids = _resolve_hod_recipient_ids(student_profile.get("department"))
    if hod_ids:
        notify_users(
            recipient_user_ids=hod_ids,
            event_type="APPLICATION_SUBMITTED",
            title="New Gate Pass Application",
            message=(
                f"{student.full_name} submitted a gate pass request to "
                f"{created['destination']}."
            ),
            related_pass_id=created["_id"],
        )

    notify_user(
        recipient_user_id=student.id,
        event_type="APPLICATION_SUBMITTED",
        title="Gate Pass Submitted",
        message="Your gate pass application has been submitted and is pending HOD review.",
        related_pass_id=created["_id"],
        recipient_email=student.email,
    )

    record_audit_event(
        actor_user_id=student.id,
        actor_role=student.role,
        action="APPLICATION_SUBMITTED",
        target_type="gate_pass",
        target_id=created["_id"],
        metadata={
            "category": created["category"],
            "status": created["status"],
        },
        request=request,
    )

    return sanitize_gate_pass_doc(created)  # type: ignore[return-value]


def list_student_gate_passes(
    student: MongoUser,
    *,
    query_params: Any,
    page: int,
    page_size: int,
) -> tuple[list[dict[str, Any]], int]:
    filters: dict[str, Any] = {"student_user_id": student.id}

    status_filter = (query_params.get("status") or "").strip().upper()
    if status_filter:
        if status_filter not in ALL_STATUSES:
            raise BadRequestError(f"Invalid status filter '{status_filter}'.")
        filters["status"] = status_filter

    category_filter = (query_params.get("category") or "").strip().upper()
    if category_filter:
        if category_filter not in PASS_CATEGORIES:
            raise BadRequestError(f"Invalid category filter '{category_filter}'.")
        filters["category"] = category_filter

    from_date = query_params.get("from_date")
    to_date = query_params.get("to_date")
    if from_date or to_date:
        created_range: dict[str, datetime] = {}
        if from_date:
            created_range["$gte"] = _parse_iso_date_filter(from_date, end_of_day=False)
        if to_date:
            created_range["$lte"] = _parse_iso_date_filter(to_date, end_of_day=True)
        filters["created_at"] = created_range

    docs, total = GatePassRepository.list_paginated(
        filters=filters,
        page=page,
        page_size=page_size,
        sort_asc=False,
    )
    now = utc_now()
    synced = [sync_expiry_if_elapsed(doc, now=now) for doc in docs]
    return [sanitize_gate_pass_doc(d) for d in synced], total  # type: ignore[misc]


def get_gate_pass_detail(user: MongoUser, pass_id_str: str) -> dict[str, Any]:
    pass_id = parse_object_id(pass_id_str, field_name="pass_id")
    doc = GatePassRepository.find_by_id(pass_id)
    if not doc:
        raise NotFoundError("Gate pass application not found.")

    if user.role == ROLE_STUDENT and doc["student_user_id"] != user.id:
        raise PermissionDeniedError("You may only access your own gate pass applications.")

    doc = sync_expiry_if_elapsed(doc)
    return sanitize_gate_pass_doc(doc)  # type: ignore[return-value]


def cancel_student_gate_pass(
    student: MongoUser,
    pass_id_str: str,
    *,
    reason: str = "",
    request: Any = None,
) -> dict[str, Any]:
    pass_id = parse_object_id(pass_id_str, field_name="pass_id")
    existing = GatePassRepository.find_by_id(pass_id)
    if not existing:
        raise NotFoundError("Gate pass application not found.")
    if existing["student_user_id"] != student.id:
        raise PermissionDeniedError("You may only cancel your own gate pass applications.")

    validate_status_transition(existing["status"], STATUS_CANCELLED)

    now = utc_now()
    updated = GatePassRepository.atomic_transition(
        pass_id=pass_id,
        expected_filter={"student_user_id": student.id, "status": {"$in": list(PENDING_STATUSES)}},
        update_fields={
            "status": STATUS_CANCELLED,
            "pass_state": PASS_STATE_CANCELLED,
            "cancelled_at": now,
            "cancellation_reason": reason.strip() or None,
            "updated_at": now,
        },
    )
    if not updated:
        raise InvalidTransitionError(
            "Gate pass could not be cancelled because its status has already changed."
        )

    notify_user(
        recipient_user_id=student.id,
        event_type="APPLICATION_CANCELLED",
        title="Gate Pass Cancelled",
        message="Your pending gate pass application has been cancelled.",
        related_pass_id=pass_id,
        recipient_email=student.email,
    )

    record_audit_event(
        actor_user_id=student.id,
        actor_role=student.role,
        action="APPLICATION_CANCELLED",
        target_type="gate_pass",
        target_id=pass_id,
        metadata={"previous_status": existing["status"]},
        request=request,
    )

    return sanitize_gate_pass_doc(updated)  # type: ignore[return-value]
