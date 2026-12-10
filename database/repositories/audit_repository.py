"""PyMongo repository for the append-only `audit_logs` collection."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo import DESCENDING

from database.indexes import COLLECTION_AUDIT_LOGS
from database.mongodb import get_collection


class AuditRepository:
    @staticmethod
    def _col():
        return get_collection(COLLECTION_AUDIT_LOGS)

    @classmethod
    def insert_log(
        cls,
        *,
        actor_user_id: ObjectId | None,
        actor_role: str | None,
        action: str,
        target_type: str,
        target_id: str,
        metadata: dict[str, Any] | None,
        ip_address: str | None,
        user_agent: str | None,
        now: datetime,
    ) -> dict[str, Any]:
        doc: dict[str, Any] = {
            "actor_user_id": actor_user_id,
            "actor_role": actor_role,
            "action": action,
            "target_type": target_type,
            "target_id": str(target_id),
            "metadata": metadata or {},
            "ip_address": ip_address,
            "user_agent": user_agent,
            "created_at": now,
        }
        result = cls._col().insert_one(doc)
        doc["_id"] = result.inserted_id
        return doc

    @classmethod
    def list_logs(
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
