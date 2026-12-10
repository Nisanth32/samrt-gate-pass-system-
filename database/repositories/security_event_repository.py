"""PyMongo repository for the `security_events` collection."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo import DESCENDING
from pymongo.errors import DuplicateKeyError

from common.exceptions import ConflictError
from database.indexes import COLLECTION_SECURITY_EVENTS
from database.mongodb import get_collection


class SecurityEventRepository:
    @staticmethod
    def _col():
        return get_collection(COLLECTION_SECURITY_EVENTS)

    @classmethod
    def create_event(
        cls,
        *,
        gate_pass_id: ObjectId,
        student_user_id: ObjectId,
        pass_code: str,
        event_type: str,
        outcome: str,
        reason: str | None,
        security_user_id: ObjectId,
        security_user_name: str,
        gate_name: str | None,
        notes: str | None,
        now: datetime,
    ) -> dict[str, Any]:
        doc: dict[str, Any] = {
            "gate_pass_id": gate_pass_id,
            "student_user_id": student_user_id,
            "pass_code": pass_code,
            "event_type": event_type,
            "outcome": outcome,
            "reason": reason,
            "security_user_id": security_user_id,
            "security_user_name": security_user_name,
            "gate_name": gate_name,
            "notes": notes,
            "recorded_at": now,
        }
        if outcome == "ALLOWED" and event_type in ("EXIT", "RETURN"):
            doc["single_use_key"] = f"{gate_pass_id}:{event_type}"
        try:
            result = cls._col().insert_one(doc)
        except DuplicateKeyError as exc:
            raise ConflictError(
                f"A successful '{event_type}' event has already been recorded for this gate pass."
            ) from exc
        doc["_id"] = result.inserted_id
        return doc

    @classmethod
    def list_events(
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
            .sort([("recorded_at", DESCENDING), ("_id", DESCENDING)])
            .skip(skip)
            .limit(page_size)
        )
        return items, total
