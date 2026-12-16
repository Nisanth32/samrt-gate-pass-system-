"""Shared UTC, ObjectId, serialization, normalization, and pagination helpers."""
from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from django.conf import settings

from common.exceptions import BadRequestError


def utc_now() -> datetime:
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime) -> datetime:
    """Normalize a naive or offset datetime into timezone-aware UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_datetime(dt: datetime | None) -> str | None:
    """Serialize a datetime to ISO-8601 UTC string ending with 'Z'."""
    if dt is None:
        return None
    utc_dt = ensure_utc(dt)
    return utc_dt.isoformat().replace("+00:00", "Z")


def parse_object_id(value: str | ObjectId, field_name: str = "id") -> ObjectId:
    """Validate and convert a string or ObjectId into a BSON ObjectId."""
    if isinstance(value, ObjectId):
        return value
    if not isinstance(value, str) or not value.strip():
        raise BadRequestError(f"Invalid {field_name}: must be a valid identifier.")
    try:
        return ObjectId(value.strip())
    except InvalidId as exc:
        raise BadRequestError(f"Invalid {field_name}: must be a valid 24-character hex ID.") from exc


def serialize_value(value: Any) -> Any:
    """Recursively convert MongoDB BSON types to JSON-safe primitives."""
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        return format_datetime(value)
    if isinstance(value, dict):
        return {k: serialize_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [serialize_value(item) for item in value]
    if isinstance(value, tuple):
        return [serialize_value(item) for item in value]
    return value


def serialize_mongo_doc(doc: dict[str, Any] | None, *, id_field: str = "id") -> dict[str, Any] | None:
    """Convert a MongoDB document into a JSON-safe dictionary, mapping `_id` to `id`."""
    if doc is None:
        return None
    result: dict[str, Any] = {}
    for key, value in doc.items():
        if key == "_id":
            result[id_field] = str(value)
        else:
            result[key] = serialize_value(value)
    return result


def normalize_email(email: str) -> str:
    """Normalize email addresses consistently before storage or lookup."""
    return email.strip().lower()


def hash_opaque_token(token: str) -> str:
    """Hash a high-entropy opaque token (refresh token or QR pass token) safely.

    Uses HMAC-SHA256 when QR_TOKEN_PEPPER is configured, otherwise SHA-256.
    """
    pepper = getattr(settings, "QR_TOKEN_PEPPER", "") or ""
    raw_bytes = token.encode("utf-8")
    if pepper:
        return hmac.new(pepper.encode("utf-8"), raw_bytes, hashlib.sha256).hexdigest()
    return hashlib.sha256(raw_bytes).hexdigest()


def parse_pagination_params(
    query_params: Any,
    *,
    default_size: int | None = None,
    max_size: int | None = None,
) -> tuple[int, int]:
    """Parse and validate `page` and `page_size` query parameters."""
    if default_size is None:
        default_size = getattr(settings, "PASS_DEFAULT_PAGE_SIZE", 20)
    if max_size is None:
        max_size = getattr(settings, "PASS_MAX_PAGE_SIZE", 100)

    raw_page = query_params.get("page", "1")
    raw_page_size = query_params.get("page_size", str(default_size))

    try:
        page = int(raw_page)
    except (TypeError, ValueError) as exc:
        raise BadRequestError("Query parameter 'page' must be a positive integer.") from exc

    try:
        page_size = int(raw_page_size)
    except (TypeError, ValueError) as exc:
        raise BadRequestError("Query parameter 'page_size' must be a positive integer.") from exc

    if page < 1:
        raise BadRequestError("Query parameter 'page' must be at least 1.")
    if page_size < 1 or page_size > max_size:
        raise BadRequestError(
            f"Query parameter 'page_size' must be between 1 and {max_size}."
        )

    return page, page_size


def extract_client_meta(request: Any) -> dict[str, str | None]:
    """Extract safe request metadata (no Authorization headers or cookies) for audit logs."""
    if request is None:
        return {"ip_address": None, "user_agent": None}
    meta = getattr(request, "META", {}) or {}
    forwarded_for = meta.get("HTTP_X_FORWARDED_FOR")
    ip_address = (
        forwarded_for.split(",")[0].strip()
        if isinstance(forwarded_for, str) and forwarded_for.strip()
        else meta.get("REMOTE_ADDR")
    )
    user_agent = meta.get("HTTP_USER_AGENT")
    if isinstance(user_agent, str) and len(user_agent) > 256:
        user_agent = user_agent[:256]
    return {
        "ip_address": ip_address,
        "user_agent": user_agent,
    }
