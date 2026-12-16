"""PyMongo repository for the `notifications` collection."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo import DESCENDING

from database.indexes import COLLECTION_NOTIFICATIONS
from database.mongodb import get_collection


class NotificationRepository:
    @staticmethod
    def _col():
        return get_collection(COLLECTION_NOTIFICATIONS)

    @classmethod
    def create_notification(
        cls,
        *,
        recipient_user_id: ObjectId,
        event_type: str,
        title: str,
        message: str,
        related_pass_id: ObjectId | None,
        email_status: str,
        now: datetime,
    ) -> dict[str, Any]:
        doc: dict[str, Any] = {
            "recipient_user_id": recipient_user_id,
            "event_type": event_type,
            "title": title,
            "message": message,
            "related_pass_id": related_pass_id,
            "is_read": False,
            "read_at": None,
            "email_status": email_status,
            "created_at": now,
        }
        result = cls._col().insert_one(doc)
        doc["_id"] = result.inserted_id
        return doc

    @classmethod
    def list_for_user(
        cls,
        *,
        recipient_user_id: ObjectId,
        is_read: bool | None,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, Any]], int]:
        query: dict[str, Any] = {"recipient_user_id": recipient_user_id}
        if is_read is not None:
            query["is_read"] = is_read
        col = cls._col()
        skip = (page - 1) * page_size
        items = list(
            col.find(query)
            .sort([("created_at", DESCENDING), ("_id", DESCENDING)])
            .skip(skip)
            .limit(page_size)
        )
        total = len(items) if (page == 1 and len(items) < page_size) else col.count_documents(query)
        return items, total

    @classmethod
    def find_by_id(cls, notification_id: ObjectId) -> dict[str, Any] | None:
        return cls._col().find_one({"_id": notification_id})

    @classmethod
    def mark_read(cls, notification_id: ObjectId, recipient_user_id: ObjectId, now: datetime) -> dict[str, Any] | None:
        return cls._col().find_one_and_update(
            {"_id": notification_id, "recipient_user_id": recipient_user_id},
            {"$set": {"is_read": True, "read_at": now}},
            return_document=True,
        )

    @classmethod
    def mark_all_read(cls, recipient_user_id: ObjectId, now: datetime) -> int:
        result = cls._col().update_many(
            {"recipient_user_id": recipient_user_id, "is_read": False},
            {"$set": {"is_read": True, "read_at": now}},
        )
        return int(result.modified_count)
