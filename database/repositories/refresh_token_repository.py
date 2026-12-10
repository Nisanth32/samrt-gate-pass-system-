"""PyMongo repository for the `refresh_tokens` collection."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from common.exceptions import ConflictError
from database.indexes import COLLECTION_REFRESH_TOKENS
from database.mongodb import get_collection


class RefreshTokenRepository:
    @staticmethod
    def _col():
        return get_collection(COLLECTION_REFRESH_TOKENS)

    @classmethod
    def create_token(
        cls,
        *,
        user_id: ObjectId,
        jti: str,
        token_hash: str,
        expires_at: datetime,
        now: datetime,
    ) -> dict[str, Any]:
        doc: dict[str, Any] = {
            "user_id": user_id,
            "jti": jti,
            "token_hash": token_hash,
            "revoked": False,
            "revoked_at": None,
            "expires_at": expires_at,
            "created_at": now,
        }
        try:
            result = cls._col().insert_one(doc)
        except DuplicateKeyError as exc:
            raise ConflictError("Duplicate refresh token identifier.") from exc
        doc["_id"] = result.inserted_id
        return doc

    @classmethod
    def consume_active_token(cls, *, jti: str, token_hash: str, now: datetime) -> dict[str, Any] | None:
        """Atomically mark a non-revoked, unexpired refresh token as revoked on use."""
        return cls._col().find_one_and_update(
            {
                "jti": jti,
                "token_hash": token_hash,
                "revoked": False,
                "expires_at": {"$gt": now},
            },
            {
                "$set": {
                    "revoked": True,
                    "revoked_at": now,
                }
            },
            return_document=True,
        )

    @classmethod
    def revoke_by_jti(cls, *, user_id: ObjectId, jti: str, token_hash: str, now: datetime) -> bool:
        result = cls._col().update_one(
            {
                "user_id": user_id,
                "jti": jti,
                "token_hash": token_hash,
                "revoked": False,
            },
            {
                "$set": {
                    "revoked": True,
                    "revoked_at": now,
                }
            },
        )
        return result.matched_count > 0

    @classmethod
    def revoke_all_for_user(cls, user_id: ObjectId, now: datetime) -> int:
        result = cls._col().update_many(
            {"user_id": user_id, "revoked": False},
            {"$set": {"revoked": True, "revoked_at": now}},
        )
        return int(result.modified_count)
