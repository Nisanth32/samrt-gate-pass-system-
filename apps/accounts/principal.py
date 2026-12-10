"""Lightweight authenticated principal backed by MongoDB user documents."""
from __future__ import annotations

from typing import Any

from bson import ObjectId

from common.utils import format_datetime


class MongoUser:
    """Stateless user principal attached to request.user by MongoJWTAuthentication."""

    is_authenticated = True
    is_anonymous = False

    def __init__(self, doc: dict[str, Any]) -> None:
        self._doc = doc
        self.id: ObjectId = doc["_id"]
        self.pk: str = str(doc["_id"])
        self.email: str = doc["email"]
        self.full_name: str = doc["full_name"]
        self.role: str = doc["role"]
        self.is_active: bool = bool(doc.get("is_active", False))
        self.created_at = doc.get("created_at")
        self.updated_at = doc.get("updated_at")
        self.last_login_at = doc.get("last_login_at")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.pk,
            "email": self.email,
            "full_name": self.full_name,
            "role": self.role,
            "is_active": self.is_active,
            "created_at": format_datetime(self.created_at),
            "updated_at": format_datetime(self.updated_at),
            "last_login_at": format_datetime(self.last_login_at),
        }

    def __str__(self) -> str:
        return f"{self.email} ({self.role})"
