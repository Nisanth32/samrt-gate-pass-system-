"""Cryptographic QR pass token derivation, hashing, and PNG rendering."""
from __future__ import annotations

import base64
import hashlib
import hmac
import io
import secrets
from datetime import datetime

import qrcode
from bson import ObjectId
from django.conf import settings

from common.utils import utc_now


def _get_qr_signing_key() -> bytes:
    pepper = (getattr(settings, "QR_TOKEN_PEPPER", "") or "").strip()
    secret = pepper if pepper else settings.JWT_SIGNING_SECRET
    return secret.encode("utf-8")


def derive_qr_token(*, pass_id: ObjectId, pass_nonce: str) -> str:
    """Derive a deterministic, unguessable opaque QR token from pass_id + random nonce."""
    message = f"{str(pass_id)}:{pass_nonce}".encode("utf-8")
    digest = hmac.new(_get_qr_signing_key(), message, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def hash_qr_token(qr_token: str) -> str:
    """One-way SHA-256 hash stored in MongoDB `pass_token_hash` for lookup."""
    return hashlib.sha256(qr_token.encode("utf-8")).hexdigest()


def generate_pass_code(*, now: datetime | None = None) -> str:
    current = now or utc_now()
    suffix = secrets.token_hex(3).upper()
    return f"GP-{current.strftime('%Y%m%d')}-{suffix}"


def create_pass_credentials(*, pass_id: ObjectId, now: datetime | None = None) -> dict[str, str]:
    """Generate pass_code, random pass_nonce, and pass_token_hash for DB storage."""
    pass_nonce = secrets.token_urlsafe(32)
    qr_token = derive_qr_token(pass_id=pass_id, pass_nonce=pass_nonce)
    pass_token_hash = hash_qr_token(qr_token)
    pass_code = generate_pass_code(now=now)
    return {
        "pass_code": pass_code,
        "pass_nonce": pass_nonce,
        "pass_token_hash": pass_token_hash,
    }


def render_qr_png_bytes(qr_token: str) -> bytes:
    """Render an in-memory PNG QR code encoding only the opaque pass token."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=3,
    )
    qr.add_data(qr_token)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()
