"""Audit logging service with sensitive-field sanitization."""
from __future__ import annotations

from typing import Any

from bson import ObjectId

from common.utils import extract_client_meta, serialize_mongo_doc, utc_now
from database.repositories.audit_repository import AuditRepository

_FORBIDDEN_METADATA_KEYS = frozenset(
    {
        "password",
        "password_hash",
        "new_password",
        "current_password",
        "token",
        "access_token",
        "refresh_token",
        "qr_token",
        "pass_nonce",
        "pass_token_hash",
        "authorization",
        "secret",
        "jwt_signing_secret",
        "mongodb_uri",
    }
)


def _sanitize_metadata(value: Any) -> Any:
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            if str(key).strip().lower() in _FORBIDDEN_METADATA_KEYS:
                continue
            cleaned[key] = _sanitize_metadata(item)
        return cleaned
    if isinstance(value, list):
        return [_sanitize_metadata(item) for item in value]
    if isinstance(value, ObjectId):
        return str(value)
    return value


def record_audit_event(
    *,
    actor_user_id: ObjectId | None,
    actor_role: str | None,
    action: str,
    target_type: str,
    target_id: str | ObjectId,
    metadata: dict[str, Any] | None = None,
    request: Any = None,
) -> dict[str, Any]:
    """Persist an append-only audit log entry without sensitive fields."""
    client_meta = extract_client_meta(request)
    safe_metadata = _sanitize_metadata(metadata or {})
    doc = AuditRepository.insert_log(
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        metadata=safe_metadata,
        ip_address=client_meta["ip_address"],
        user_agent=client_meta["user_agent"],
        now=utc_now(),
    )
    return serialize_mongo_doc(doc)  # type: ignore[return-value]
