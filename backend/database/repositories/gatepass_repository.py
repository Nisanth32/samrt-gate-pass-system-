"""PyMongo repository for the `gate_passes` collection with atomic transitions."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING
from pymongo.errors import DuplicateKeyError

from common.exceptions import ConflictError
from database.indexes import COLLECTION_GATE_PASSES
from database.mongodb import get_collection


class GatePassRepository:
    @staticmethod
    def _col():
        return get_collection(COLLECTION_GATE_PASSES)

    @classmethod
    def create_application(cls, doc: dict[str, Any]) -> dict[str, Any]:
        result = cls._col().insert_one(doc)
        doc["_id"] = result.inserted_id
        return doc

    @classmethod
    def find_by_id(cls, pass_id: ObjectId) -> dict[str, Any] | None:
        return cls._col().find_one({"_id": pass_id})

    @classmethod
    def find_by_token_hash(cls, token_hash: str) -> dict[str, Any] | None:
        return cls._col().find_one(
            {
                "$or": [
                    {"pass_token_hash": token_hash},
                    {"return_token_hash": token_hash},
                ]
            }
        )

    @classmethod
    def find_by_pass_code(cls, pass_code: str) -> dict[str, Any] | None:
        return cls._col().find_one({"pass_code": pass_code})

    @classmethod
    def list_paginated(
        cls,
        *,
        filters: dict[str, Any],
        page: int,
        page_size: int,
        sort_asc: bool = False,
    ) -> tuple[list[dict[str, Any]], int]:
        col = cls._col()
        skip = (page - 1) * page_size
        direction = ASCENDING if sort_asc else DESCENDING
        items = list(
            col.find(filters)
            .sort([("created_at", direction), ("_id", direction)])
            .skip(skip)
            .limit(page_size)
        )
        total = len(items) if (page == 1 and len(items) < page_size) else col.count_documents(filters)
        return items, total

    @classmethod
    def atomic_transition(
        cls,
        *,
        pass_id: ObjectId,
        expected_filter: dict[str, Any],
        update_fields: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Atomically update a gate_pass document only if `expected_filter` still holds."""
        query = {"_id": pass_id, **expected_filter}
        try:
            return cls._col().find_one_and_update(
                query,
                {"$set": update_fields},
                return_document=True,
            )
        except DuplicateKeyError as exc:
            raise ConflictError("Duplicate pass code or token encountered during activation.") from exc
