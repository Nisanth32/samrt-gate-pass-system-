"""JWT issuance, decoding, and refresh-token revocation backed by MongoDB."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

import jwt
from django.conf import settings

from common.exceptions import AuthenticationFailedError
from common.utils import format_datetime, hash_opaque_token, utc_now
from database.repositories.refresh_token_repository import RefreshTokenRepository


def _get_jwt_secret() -> str:
    return settings.JWT_SIGNING_SECRET


def _get_jwt_algorithm() -> str:
    return settings.JWT_ALGORITHM


def create_access_token(user_doc: dict[str, Any], *, now: datetime | None = None) -> tuple[str, datetime]:
    issued_at = now or utc_now()
    expires_at = issued_at + timedelta(minutes=settings.JWT_ACCESS_TOKEN_LIFETIME_MINUTES)
    payload = {
        "sub": str(user_doc["_id"]),
        "role": user_doc["role"],
        "type": "access",
        "jti": uuid.uuid4().hex,
        "iat": int(issued_at.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, _get_jwt_secret(), algorithm=_get_jwt_algorithm())
    return token, expires_at


def create_refresh_token(user_doc: dict[str, Any], *, now: datetime | None = None) -> tuple[str, datetime]:
    issued_at = now or utc_now()
    expires_at = issued_at + timedelta(days=settings.JWT_REFRESH_TOKEN_LIFETIME_DAYS)
    jti = uuid.uuid4().hex
    payload = {
        "sub": str(user_doc["_id"]),
        "role": user_doc["role"],
        "type": "refresh",
        "jti": jti,
        "iat": int(issued_at.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, _get_jwt_secret(), algorithm=_get_jwt_algorithm())
    RefreshTokenRepository.create_token(
        user_id=user_doc["_id"],
        jti=jti,
        token_hash=hash_opaque_token(token),
        expires_at=expires_at,
        now=issued_at,
    )
    return token, expires_at


def issue_token_pair(user_doc: dict[str, Any], *, now: datetime | None = None) -> dict[str, Any]:
    current_time = now or utc_now()
    access_token, access_exp = create_access_token(user_doc, now=current_time)
    refresh_token, refresh_exp = create_refresh_token(user_doc, now=current_time)
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "Bearer",
        "access_token_expires_at": format_datetime(access_exp),
        "refresh_token_expires_at": format_datetime(refresh_exp),
    }


def decode_jwt_token(token: str, *, expected_type: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(
            token,
            _get_jwt_secret(),
            algorithms=[_get_jwt_algorithm()],
            options={"require": ["sub", "role", "type", "jti", "exp", "iat"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationFailedError("Token has expired.", code="TOKEN_EXPIRED") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationFailedError("Invalid authentication token.", code="INVALID_TOKEN") from exc

    if payload.get("type") != expected_type:
        raise AuthenticationFailedError("Invalid token type.", code="INVALID_TOKEN_TYPE")
    return payload
