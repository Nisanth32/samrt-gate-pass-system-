"""PyMongo repository for the `students` collection."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo import DESCENDING
from pymongo.errors import DuplicateKeyError

from common.exceptions import ConflictError
from database.indexes import COLLECTION_STUDENTS
from database.mongodb import get_collection


class StudentRepository:
    @staticmethod
    def _col():
        return get_collection(COLLECTION_STUDENTS)

    @classmethod
    def create_profile(
        cls,
        *,
        user_id: ObjectId,
        now: datetime,
        student_code: str | None = None,
        department: str | None = None,
        academic_year: str | None = None,
        phone: str | None = None,
        hostel_or_residence: str | None = None,
        guardian_contact: str | None = None,
        gender: str | None = None,
        photo_url: str | None = None,
    ) -> dict[str, Any]:
        doc: dict[str, Any] = {
            "user_id": user_id,
            "department": department.strip() if department and department.strip() else None,
            "academic_year": academic_year.strip() if academic_year and academic_year.strip() else None,
            "phone": phone.strip() if phone and phone.strip() else None,
            "hostel_or_residence": (
                hostel_or_residence.strip()
                if hostel_or_residence and hostel_or_residence.strip()
                else None
            ),
            "guardian_contact": (
                guardian_contact.strip() if guardian_contact and guardian_contact.strip() else None
            ),
            "gender": gender.strip() if gender and gender.strip() else None,
            "photo_url": photo_url.strip() if photo_url and photo_url.strip() else None,
            "created_at": now,
            "updated_at": now,
        }
        if student_code and student_code.strip():
            doc["student_code"] = student_code.strip()
        try:
            result = cls._col().insert_one(doc)
        except DuplicateKeyError as exc:
            raise ConflictError("A student profile with this student code or user already exists.") from exc
        doc["_id"] = result.inserted_id
        return doc

    @classmethod
    def find_by_user_id(cls, user_id: ObjectId) -> dict[str, Any] | None:
        return cls._col().find_one({"user_id": user_id})

    @classmethod
    def update_by_user_id(
        cls,
        user_id: ObjectId,
        updates: dict[str, Any],
        now: datetime,
    ) -> dict[str, Any] | None:
        clean_updates: dict[str, Any] = {"updated_at": now}
        unset_fields: dict[str, str] = {}
        allowed_fields = (
            "student_code",
            "department",
            "academic_year",
            "phone",
            "hostel_or_residence",
            "guardian_contact",
            "gender",
            "photo_url",
        )
        for field in allowed_fields:
            if field in updates:
                val = updates[field]
                cleaned = val.strip() if isinstance(val, str) and val.strip() else None
                if field == "student_code" and cleaned is None:
                    unset_fields["student_code"] = ""
                else:
                    clean_updates[field] = cleaned
        update_doc: dict[str, Any] = {"$set": clean_updates}
        if unset_fields:
            update_doc["$unset"] = unset_fields
        try:
            return cls._col().find_one_and_update(
                {"user_id": user_id},
                update_doc,
                return_document=True,
            )
        except DuplicateKeyError as exc:
            raise ConflictError("Another student already uses this student code.") from exc

    @classmethod
    def list_paginated(
        cls,
        *,
        filters: dict[str, Any],
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, Any]], int]:
        col = cls._col()
        skip = (page - 1) * page_size
        items = list(
            col.find(filters)
            .sort([("created_at", DESCENDING), ("_id", DESCENDING)])
            .skip(skip)
            .limit(page_size)
        )
        total = len(items) if (page == 1 and len(items) < page_size) else col.count_documents(filters)
        return items, total
