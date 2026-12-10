"""PyMongo repository for the `approval_actions` collection."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING

from database.indexes import COLLECTION_APPROVAL_ACTIONS
from database.mongodb import get_collection


class ApprovalRepository:
    @staticmethod
    def _col():
        return get_collection(COLLECTION_APPROVAL_ACTIONS)

    @classmethod
    def create_action(
        cls,
        *,
        gate_pass_id: ObjectId,
        stage: str,
        decision: str,
        actor_user_id: ObjectId,
        actor_name: str,
        actor_role: str,
        comment: str | None,
        previous_status: str,
        new_status: str,
        now: datetime,
    ) -> dict[str, Any]:
        doc: dict[str, Any] = {
            "gate_pass_id": gate_pass_id,
            "stage": stage,
            "decision": decision,
            "actor_user_id": actor_user_id,
            "actor_name": actor_name,
            "actor_role": actor_role,
            "comment": comment,
            "previous_status": previous_status,
            "new_status": new_status,
            "created_at": now,
        }
        result = cls._col().insert_one(doc)
        doc["_id"] = result.inserted_id
        return doc

    @classmethod
    def list_by_gate_pass_id(cls, gate_pass_id: ObjectId) -> list[dict[str, Any]]:
        return list(
            cls._col()
            .find({"gate_pass_id": gate_pass_id})
            .sort([("created_at", ASCENDING), ("_id", ASCENDING)])
        )
