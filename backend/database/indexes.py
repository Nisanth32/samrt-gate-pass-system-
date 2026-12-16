"""MongoDB collection names and idempotent index definitions."""
from __future__ import annotations

from typing import Any

from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.errors import PyMongoError

from common.exceptions import DatabaseUnavailableError
from database.mongodb import get_database

COLLECTION_USERS = "users"
COLLECTION_STUDENTS = "students"
COLLECTION_STAFF = "staff"
COLLECTION_REFRESH_TOKENS = "refresh_tokens"
COLLECTION_GATE_PASSES = "gate_passes"
COLLECTION_APPROVAL_ACTIONS = "approval_actions"
COLLECTION_SECURITY_EVENTS = "security_events"
COLLECTION_NOTIFICATIONS = "notifications"
COLLECTION_AUDIT_LOGS = "audit_logs"


INDEX_DEFINITIONS: dict[str, list[IndexModel]] = {
    COLLECTION_USERS: [
        IndexModel(
            [("email", ASCENDING)],
            unique=True,
            name="uq_users_email",
        ),
        IndexModel(
            [("role", ASCENDING), ("is_active", ASCENDING)],
            name="idx_users_role_active",
        ),
    ],
    COLLECTION_STUDENTS: [
        IndexModel(
            [("user_id", ASCENDING)],
            unique=True,
            name="uq_students_user_id",
        ),
        IndexModel(
            [("student_code", ASCENDING)],
            unique=True,
            sparse=True,
            name="uq_students_student_code_sparse",
        ),
    ],
    COLLECTION_STAFF: [
        IndexModel(
            [("user_id", ASCENDING)],
            unique=True,
            name="uq_staff_user_id",
        ),
        IndexModel(
            [("role", ASCENDING), ("department", ASCENDING)],
            name="idx_staff_role_department",
        ),
    ],
    COLLECTION_REFRESH_TOKENS: [
        IndexModel(
            [("jti", ASCENDING)],
            unique=True,
            name="uq_refresh_tokens_jti",
        ),
        IndexModel(
            [("token_hash", ASCENDING)],
            unique=True,
            name="uq_refresh_tokens_token_hash",
        ),
        IndexModel(
            [("user_id", ASCENDING), ("revoked", ASCENDING)],
            name="idx_refresh_tokens_user_revoked",
        ),
        IndexModel(
            [("expires_at", ASCENDING)],
            expireAfterSeconds=0,
            name="ttl_refresh_tokens_expires_at",
        ),
    ],
    COLLECTION_GATE_PASSES: [
        IndexModel(
            [("pass_token_hash", ASCENDING)],
            unique=True,
            sparse=True,
            name="uq_gate_passes_token_hash",
        ),
        IndexModel(
            [("return_token_hash", ASCENDING)],
            unique=True,
            sparse=True,
            name="uq_gate_passes_return_token_hash",
        ),
        IndexModel(
            [("pass_state", ASCENDING), ("expected_return_time", ASCENDING)],
            name="idx_gate_passes_state_return_time",
        ),
        IndexModel(
            [("pass_code", ASCENDING)],
            unique=True,
            sparse=True,
            name="uq_gate_passes_pass_code",
        ),
        IndexModel(
            [("student_user_id", ASCENDING), ("created_at", DESCENDING)],
            name="idx_gate_passes_student_created",
        ),
        IndexModel(
            [("student_user_id", ASCENDING), ("status", ASCENDING), ("created_at", DESCENDING)],
            name="idx_gate_passes_student_status",
        ),
        IndexModel(
            [("status", ASCENDING), ("created_at", ASCENDING)],
            name="idx_gate_passes_status_created",
        ),
        IndexModel(
            [("status", ASCENDING), ("department", ASCENDING), ("created_at", ASCENDING)],
            name="idx_gate_passes_status_dept_created",
        ),
        IndexModel(
            [("status", ASCENDING), ("pass_state", ASCENDING), ("expires_at", ASCENDING)],
            name="idx_gate_passes_active_expiry",
        ),
    ],
    COLLECTION_APPROVAL_ACTIONS: [
        IndexModel(
            [("gate_pass_id", ASCENDING), ("created_at", ASCENDING)],
            name="idx_approval_actions_pass_created",
        ),
        IndexModel(
            [("actor_user_id", ASCENDING), ("created_at", DESCENDING)],
            name="idx_approval_actions_actor_created",
        ),
    ],
    COLLECTION_SECURITY_EVENTS: [
        IndexModel(
            [("gate_pass_id", ASCENDING), ("recorded_at", ASCENDING)],
            name="idx_security_events_pass_time",
        ),
        IndexModel(
            [("single_use_key", ASCENDING)],
            unique=True,
            sparse=True,
            name="uq_security_events_single_exit_return",
        ),
        IndexModel(
            [("security_user_id", ASCENDING), ("recorded_at", DESCENDING)],
            name="idx_security_events_actor_time",
        ),
    ],
    COLLECTION_NOTIFICATIONS: [
        IndexModel(
            [("recipient_user_id", ASCENDING), ("created_at", DESCENDING)],
            name="idx_notifications_recipient_created",
        ),
        IndexModel(
            [("recipient_user_id", ASCENDING), ("is_read", ASCENDING), ("created_at", DESCENDING)],
            name="idx_notifications_recipient_unread",
        ),
    ],
    COLLECTION_AUDIT_LOGS: [
        IndexModel(
            [("created_at", DESCENDING)],
            name="idx_audit_logs_created",
        ),
        IndexModel(
            [("action", ASCENDING), ("created_at", DESCENDING)],
            name="idx_audit_logs_action_created",
        ),
        IndexModel(
            [("actor_user_id", ASCENDING), ("created_at", DESCENDING)],
            name="idx_audit_logs_actor_created",
        ),
        IndexModel(
            [("target_type", ASCENDING), ("target_id", ASCENDING), ("created_at", DESCENDING)],
            name="idx_audit_logs_target_created",
        ),
    ],
}


def ensure_indexes(db: Any | None = None) -> dict[str, list[str]]:
    """Create all MongoDB indexes idempotently and return created index names per collection."""
    target_db = db if db is not None else get_database()
    created: dict[str, list[str]] = {}
    try:
        for collection_name, indexes in INDEX_DEFINITIONS.items():
            created[collection_name] = target_db[collection_name].create_indexes(indexes)
    except PyMongoError as exc:
        raise DatabaseUnavailableError(
            "Failed to create MongoDB indexes. Verify Atlas credentials, user permissions, and network access."
        ) from exc
    return created
