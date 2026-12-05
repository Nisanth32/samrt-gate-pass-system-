"""Cryptographically secure QR generation, hashing, and validation services."""
import base64
import hashlib
import io
import secrets
from datetime import datetime, timedelta
from pathlib import Path

import qrcode
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import QRPass


def hash_qr_token(raw_token: str) -> str:
    """Return SHA-256 hex digest of a raw QR token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _qr_file_path(qr_pass: QRPass) -> Path:
    root = Path(settings.PRIVATE_QR_ROOT)
    root.mkdir(parents=True, exist_ok=True)
    return root / f"qr_{qr_pass.id}_{qr_pass.token_hash[:12]}.png"


def _render_qr_png_bytes(raw_token: str) -> bytes:
    """Render QR PNG containing only the opaque cryptographic token (no PII)."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=3,
    )
    qr.add_data(raw_token)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def get_qr_png_bytes(qr_pass: QRPass) -> bytes | None:
    """Read private QR PNG bytes only if the pass is currently ACTIVE and unexpired."""
    if qr_pass.status != QRPass.Status.ACTIVE:
        return None
    if timezone.now() > qr_pass.expires_at:
        return None
    path = _qr_file_path(qr_pass)
    if not path.exists():
        return None
    return path.read_bytes()


def get_qr_data_uri(qr_pass: QRPass) -> str | None:
    """Return base64 data URI for an ACTIVE QR pass."""
    raw_bytes = get_qr_png_bytes(qr_pass)
    if not raw_bytes:
        return None
    encoded = base64.b64encode(raw_bytes).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def delete_qr_png(qr_pass: QRPass) -> None:
    """Remove stored PNG image once a QR pass is used, revoked, or expired."""
    path = _qr_file_path(qr_pass)
    if path.exists():
        path.unlink(missing_ok=True)


def _compute_expiry(application, qr_type: str) -> datetime:
    ist = timezone.get_current_timezone()
    dep_dt = timezone.make_aware(
        datetime.combine(application.departure_date, application.departure_time),
        ist,
    )
    if qr_type == QRPass.QRType.OUT:
        end_of_day = timezone.make_aware(
            datetime.combine(application.departure_date, datetime.max.time().replace(microsecond=0)),
            ist,
        )
        min_window = dep_dt + timedelta(hours=getattr(settings, "QR_OUT_EXPIRY_HOURS", 16))
        return max(end_of_day, min_window)

    # IN QR allows late returns without being prematurely rejected as expired.
    return dep_dt + timedelta(hours=getattr(settings, "QR_IN_EXPIRY_HOURS", 72))


def _create_single_qr_pass(application, qr_type: str) -> QRPass:
    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_qr_token(raw_token)
    expires_at = _compute_expiry(application, qr_type)

    qr_pass = QRPass.objects.create(
        application=application,
        token_hash=token_hash,
        qr_type=qr_type,
        status=QRPass.Status.ACTIVE,
        expires_at=expires_at,
    )
    png_bytes = _render_qr_png_bytes(raw_token)
    _qr_file_path(qr_pass).write_bytes(png_bytes)
    return qr_pass


@transaction.atomic
def generate_qr_passes_for_application(application) -> list[QRPass]:
    """
    Generate QR passes strictly after HOD approval.
    - Scenario A (expected_return_time provided): OUT QR + IN QR.
    - Scenario B (no expected_return_time): OUT QR only.
    """
    created = [_create_single_qr_pass(application, QRPass.QRType.OUT)]
    if application.expected_return_time is not None:
        created.append(_create_single_qr_pass(application, QRPass.QRType.IN))
    return created


def revoke_active_qr_passes(application, qr_type: str | None = None) -> int:
    """Revoke any remaining ACTIVE QR passes for an application."""
    qs = QRPass.objects.select_for_update().filter(
        application=application,
        status=QRPass.Status.ACTIVE,
    )
    if qr_type:
        qs = qs.filter(qr_type=qr_type)

    passes = list(qs)
    for qr_pass in passes:
        qr_pass.status = QRPass.Status.REVOKED
        qr_pass.save(update_fields=["status"])
        delete_qr_png(qr_pass)
    return len(passes)
