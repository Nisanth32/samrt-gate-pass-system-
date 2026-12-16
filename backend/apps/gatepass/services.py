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
        serialized.pop("return_token_hash", None)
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
    active_hods = UserRepository.list_active_by_role(ROLE_HOD)
    if department:
        dept_key = department.strip().upper()
        active_set = {u["_id"] for u in active_hods}
        all_hod_staff = StaffRepository.find_by_role_and_department(ROLE_HOD, None)
        matched = [
            s["user_id"]
            for s in all_hod_staff
            if s["user_id"] in active_set and (s.get("department") or "").strip().upper() == dept_key
        ]
        if matched:
            return matched
    return [u["_id"] for u in active_hods]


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
        "expected_return_time": validated_data.get("expected_return_time"),
        "pass_mode": "TWO_WAY" if validated_data.get("expected_return_time") else "ONE_WAY",
        "qr_count": 2 if validated_data.get("expected_return_time") else 1,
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
    from apps.gatepass.constants import PASS_STATE_ACTIVE, PASS_STATE_EXITED, STATUS_APPROVED
    from apps.security.qr_service import derive_qr_token, derive_return_qr_token, hash_qr_token

    now = utc_now()
    synced = [sync_expiry_if_elapsed(doc, now=now) for doc in docs]
    result: list[dict[str, Any]] = []
    for d in synced:
        item = sanitize_gate_pass_doc(d)
        if item is not None:
            if (
                d.get("status") == STATUS_APPROVED
                and d.get("pass_state") in (PASS_STATE_ACTIVE, PASS_STATE_EXITED)
                and d.get("pass_nonce")
            ):
                exit_tok = derive_qr_token(pass_id=d["_id"], pass_nonce=d["pass_nonce"])
                is_two_way = d.get("pass_mode") == "TWO_WAY" or bool(d.get("expected_return_time"))
                item["exit_qr_token"] = exit_tok
                if is_two_way:
                    ret_tok = derive_return_qr_token(pass_id=d["_id"], pass_nonce=d["pass_nonce"])
                    item["return_qr_token"] = ret_tok
                    if not d.get("return_token_hash"):
                        GatePassRepository.atomic_transition(
                            pass_id=d["_id"],
                            expected_filter={},
                            update_fields={"return_token_hash": hash_qr_token(ret_tok)},
                        )
                else:
                    item["return_qr_token"] = None
            result.append(item)
    return result, total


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


def _resolve_staff_filter(actor: MongoUser, query_params: Any) -> dict[str, Any]:
    filters: dict[str, Any] = {}
    dept = (query_params.get("department") or "").strip() if query_params else ""
    if actor.role == ROLE_HOD:
        sp = StaffRepository.find_by_user_id(actor.id)
        hod_dept = (sp or {}).get("department")
        if hod_dept:
            dept = hod_dept
    if dept:
        filters["department"] = dept

    date_str = (query_params.get("date") or "").strip() if query_params else ""
    if date_str:
        start_dt = _parse_iso_date_filter(date_str, end_of_day=False)
        end_dt = _parse_iso_date_filter(date_str, end_of_day=True)
        filters["created_at"] = {"$gte": start_dt, "$lte": end_dt}
    else:
        date_range = (query_params.get("range") or "").strip().lower() if query_params else ""
        if date_range == "weekly":
            from datetime import timedelta
            filters["created_at"] = {"$gte": utc_now() - timedelta(days=7)}
    return filters


def _batch_student_profiles(student_user_ids: list[ObjectId]) -> dict[ObjectId, dict[str, Any]]:
    from database.indexes import COLLECTION_STUDENTS
    from database.mongodb import get_collection

    if not student_user_ids:
        return {}
    profiles: dict[ObjectId, dict[str, Any]] = {}
    for p in get_collection(COLLECTION_STUDENTS).find(
        {"user_id": {"$in": student_user_ids}},
        {
            "user_id": 1,
            "photo_url": 1,
            "academic_year": 1,
            "gender": 1,
            "hostel_or_residence": 1,
            "student_code": 1,
            "department": 1,
        },
    ):
        profiles[p["user_id"]] = p
    return profiles


def get_gatepass_analytics(actor: MongoUser, query_params: Any = None) -> dict[str, Any]:
    from database.indexes import COLLECTION_GATE_PASSES
    from database.mongodb import get_collection
    from common.utils import ensure_utc, format_datetime

    filters = _resolve_staff_filter(actor, query_params)
    col = get_collection(COLLECTION_GATE_PASSES)
    docs = list(col.find(filters).sort("created_at", -1).limit(500))
    now = utc_now()

    counts = {
        "total": len(docs),
        "pending_hod": 0,
        "pending_principal": 0,
        "approved": 0,
        "rejected": 0,
        "exited": 0,
        "returned": 0,
        "overdue": 0,
    }
    by_department: dict[str, dict[str, Any]] = {}
    by_reason: dict[str, int] = {}

    recent_docs = docs[:100]
    unique_suids = list({d["student_user_id"] for d in recent_docs if d.get("student_user_id")})
    profile_cache = _batch_student_profiles(unique_suids)

    for d in docs:
        st = d.get("status")
        ps = d.get("pass_state")
        if st == "PENDING_HOD":
            counts["pending_hod"] += 1
        elif st == "PENDING_PRINCIPAL":
            counts["pending_principal"] += 1
        elif st == "APPROVED":
            counts["approved"] += 1
        elif st == "REJECTED":
            counts["rejected"] += 1

        if ps == "EXITED":
            counts["exited"] += 1
            exp_ret = d.get("expected_return_time")
            if exp_ret and d.get("pass_mode") != "ONE_WAY":
                if now > ensure_utc(exp_ret):
                    counts["overdue"] += 1
        elif ps == "COMPLETED":
            counts["returned"] += 1

        dept_name = d.get("department") or "Unassigned"
        dept_bucket = by_department.setdefault(
            dept_name,
            {"department": dept_name, "total": 0, "approved": 0, "exited": 0, "returned": 0},
        )
        dept_bucket["total"] += 1
        if st == "APPROVED":
            dept_bucket["approved"] += 1
        if ps == "EXITED":
            dept_bucket["exited"] += 1
        if ps == "COMPLETED":
            dept_bucket["returned"] += 1

        reason_label = (d.get("category") or "OTHER").strip() or "OTHER"
        by_reason[reason_label] = by_reason.get(reason_label, 0) + 1

    recent: list[dict[str, Any]] = []
    for d in recent_docs:
        suid = d.get("student_user_id")
        prof = profile_cache.get(suid) if suid else None
        item = sanitize_gate_pass_doc(d) or {}
        item["photo_url"] = (prof or {}).get("photo_url")
        item["academic_year"] = (prof or {}).get("academic_year")
        item["gender"] = (prof or {}).get("gender")
        item["hostel_or_residence"] = (prof or {}).get("hostel_or_residence")
        item["created_at"] = format_datetime(d.get("created_at"))
        recent.append(item)

    return {
        "counts": counts,
        "by_department": sorted(by_department.values(), key=lambda x: x["total"], reverse=True),
        "by_reason": [
            {"reason": k, "count": v}
            for k, v in sorted(by_reason.items(), key=lambda kv: kv[1], reverse=True)
        ],
        "recent_passes": recent,
    }


def export_gatepasses_csv(actor: MongoUser, query_params: Any = None) -> str:
    import csv
    import io
    from database.indexes import COLLECTION_GATE_PASSES
    from database.mongodb import get_collection
    from common.utils import format_datetime

    filters = _resolve_staff_filter(actor, query_params)
    col = get_collection(COLLECTION_GATE_PASSES)
    docs = list(col.find(filters).sort("created_at", -1).limit(2000))

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Pass Code",
            "Student Name",
            "Register Number",
            "Department",
            "Year",
            "Residence",
            "Reason",
            "Destination",
            "Pass Mode",
            "Status",
            "Pass State",
            "Departure Time",
            "Expected Return Time",
            "Exited At",
            "Returned At",
            "Created At",
        ]
    )

    unique_suids = list({d["student_user_id"] for d in docs if d.get("student_user_id")})
    profile_cache = _batch_student_profiles(unique_suids)
    for d in docs:
        suid = d.get("student_user_id")
        prof = profile_cache.get(suid) if suid else None
        writer.writerow(
            [
                d.get("pass_code") or "",
                d.get("student_name") or "",
                d.get("student_code") or (prof or {}).get("student_code") or "",
                d.get("department") or (prof or {}).get("department") or "",
                (prof or {}).get("academic_year") or "",
                (prof or {}).get("hostel_or_residence") or "",
                d.get("reason") or "",
                d.get("destination") or "",
                d.get("pass_mode") or ("TWO_WAY" if d.get("expected_return_time") else "ONE_WAY"),
                d.get("status") or "",
                d.get("pass_state") or "",
                format_datetime(d.get("departure_time")) or "",
                format_datetime(d.get("expected_return_time")) or "",
                format_datetime(d.get("exited_at")) or "",
                format_datetime(d.get("returned_at")) or "",
                format_datetime(d.get("created_at")) or "",
            ]
        )

    return buf.getvalue()
