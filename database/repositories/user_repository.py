"""PyMongo repository for the `users` collection."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from common.exceptions import ConflictError
from common.utils import normalize_email
from database.indexes import COLLECTION_USERS
from database.mongodb import get_collection


class UserRepository:
    @staticmethod
    def _col():
        return get_collection(COLLECTION_USERS)

    @classmethod
    def create_user(
        cls,
        *,
        email: str,
        full_name: str,
        password_hash: str,
        role: str,
        now: datetime,
        is_active: bool = True,
    ) -> dict[str, Any]:
        doc: dict[str, Any] = {
            "email": normalize_email(email),
            "full_name": full_name.strip(),
            "password_hash": password_hash,
            "role": role,
            "is_active": is_active,
            "created_at": now,
            "updated_at": now,
            "last_login_at": None,
        }
        try:
            result = cls._col().insert_one(doc)
        except DuplicateKeyError as exc:
            raise ConflictError("An account with this email already exists.") from exc
        doc["_id"] = result.inserted_id
        return doc

    @classmethod
    def find_by_email(cls, email: str) -> dict[str, Any] | None:
        return cls._col().find_one({"email": normalize_email(email)})

    @classmethod
    def find_by_id(cls, user_id: ObjectId) -> dict[str, Any] | None:
        return cls._col().find_one({"_id": user_id})

    @classmethod
    def update_last_login(cls, user_id: ObjectId, now: datetime) -> None:
        cls._col().update_one(
            {"_id": user_id},
            {"$set": {"last_login_at": now, "updated_at": now}},
        )

    @classmethod
    def update_full_name(cls, user_id: ObjectId, full_name: str, now: datetime) -> dict[str, Any] | None:
        return cls._col().find_one_and_update(
            {"_id": user_id},
            {"$set": {"full_name": full_name.strip(), "updated_at": now}},
            return_document=True,
        )

    @classmethod
    def update_password_hash(cls, user_id: ObjectId, password_hash: str, now: datetime) -> None:
        cls._col().update_one(
            {"_id": user_id},
            {"$set": {"password_hash": password_hash, "updated_at": now}},
        )

    @classmethod
    def delete_by_id(cls, user_id: ObjectId) -> None:
        cls._col().delete_one({"_id": user_id})

    @classmethod
    def list_active_by_role(cls, role: str) -> list[dict[str, Any]]:
        return list(cls._col().find({"role": role, "is_active": True}))
