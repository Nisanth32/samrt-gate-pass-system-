"""PyMongo repository for the `staff` collection."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo import DESCENDING
from pymongo.errors import DuplicateKeyError

from common.exceptions import ConflictError
from database.indexes import COLLECTION_STAFF
from database.mongodb import get_collection


class StaffRepository:
    @staticmethod
    def _col():
        return get_collection(COLLECTION_STAFF)

    @classmethod
    def create_profile(
        cls,
        *,
        user_id: ObjectId,
        role: str,
        now: datetime,
        staff_code: str | None = None,
        department: str | None = None,
        designation: str | None = None,
        phone: str | None = None,
        photo_url: str | None = None,
    ) -> dict[str, Any]:
        doc: dict[str, Any] = {
            "user_id": user_id,
            "role": role,
            "staff_code": staff_code.strip() if staff_code and staff_code.strip() else None,
            "department": department.strip() if department and department.strip() else None,
            "designation": designation.strip() if designation and designation.strip() else None,
            "phone": phone.strip() if phone and phone.strip() else None,
            "photo_url": photo_url.strip() if photo_url and photo_url.strip() else None,
            "created_at": now,
            "updated_at": now,
        }
        try:
            result = cls._col().insert_one(doc)
        except DuplicateKeyError as exc:
            raise ConflictError("A staff profile already exists for this user.") from exc
        doc["_id"] = result.inserted_id
        return doc

    @classmethod
    def find_by_user_id(cls, user_id: ObjectId) -> dict[str, Any] | None:
        return cls._col().find_one({"user_id": user_id})

    @classmethod
    def find_by_role_and_department(cls, role: str, department: str | None = None) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"role": role}
        if department:
            query["department"] = department
        return list(cls._col().find(query))

    @classmethod
    def update_by_user_id(
        cls,
        user_id: ObjectId,
        updates: dict[str, Any],
        now: datetime,
    ) -> dict[str, Any] | None:
        clean_updates: dict[str, Any] = {"updated_at": now}
        for field in ("staff_code", "department", "designation", "phone", "photo_url"):
            if field in updates:
                val = updates[field]
                clean_updates[field] = val.strip() if isinstance(val, str) and val.strip() else None
        return cls._col().find_one_and_update(
            {"user_id": user_id},
            {"$set": clean_updates},
            return_document=True,
        )

    @classmethod
    def list_paginated(
        cls,
        *,
        filters: dict[str, Any],
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, Any]], int]:
        col = cls._col()
        total = col.count_documents(filters)
        skip = (page - 1) * page_size
        items = list(
            col.find(filters)
            .sort([("created_at", DESCENDING), ("_id", DESCENDING)])
            .skip(skip)
            .limit(page_size)
        )
        return items, total
