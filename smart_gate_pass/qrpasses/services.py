import base64
import hashlib
import io
import secrets
from datetime import datetime, time, timedelta
from pathlib import Path

import qrcode
from django.conf import settings
from django.utils import timezone

from gatepasses.models import GatePassApplication
from qrpasses.models import QRPass


class QRValidationError(Exception):
    """Domain error raised when a QR token fails security or lifecycle validation."""

    def __init__(self, message: str, code: str = 'invalid_qr', status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


def hash_qr_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode('utf-8')).hexdigest()


def generate_qr_png_bytes(raw_token: str) -> bytes:
    """Render a QR PNG containing ONLY the opaque cryptographic token (zero PII)."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=3,
    )
    qr.add_data(raw_token)
    qr.make(fit=True)
    img = qr.make_image(fill_color='black', back_color='white')
    buffer = io.BytesIO()
    img.save(buffer, format='PNG')
    return buffer.getvalue()


def _qr_image_path(qr_pass: QRPass) -> Path:
    qr_dir = Path(settings.PRIVATE_QR_DIR)
    qr_dir.mkdir(parents=True, exist_ok=True)
    return qr_dir / f'{qr_pass.id}.png'


def save_qr_image(qr_pass: QRPass, png_bytes: bytes) -> None:
    _qr_image_path(qr_pass).write_bytes(png_bytes)


def delete_qr_image(qr_pass: QRPass) -> None:
    path = _qr_image_path(qr_pass)
    if path.exists():
        path.unlink(missing_ok=True)


def get_qr_image_bytes(qr_pass: QRPass) -> bytes | None:
    if qr_pass.status != QRPass.Status.ACTIVE:
        return None
    path = _qr_image_path(qr_pass)
    if not path.exists():
        return None
    return path.read_bytes()


def get_qr_image_base64(qr_pass: QRPass) -> str | None:
    png_bytes = get_qr_image_bytes(qr_pass)
    if not png_bytes:
        return None
    encoded = base64.b64encode(png_bytes).decode('ascii')
    return f'data:image/png;base64,{encoded}'


def _compute_expiry(application: GatePassApplication, qr_type: str) -> datetime:
    tz = timezone.get_current_timezone()
    now = timezone.now()
    if qr_type == QRPass.QRType.OUT:
        end_of_dep_day = timezone.make_aware(
            datetime.combine(application.departure_date, time(23, 59, 59)),
            tz,
        )
        return max(end_of_dep_day, now + timedelta(hours=12))

    # IN QR must NOT expire at expected_return_time so late returns remain scannable.
    return timezone.make_aware(
        datetime.combine(application.departure_date + timedelta(days=30), time(23, 59, 59)),
        tz,
    )


def generate_passes_for_approved_application(
    application: GatePassApplication,
) -> list[dict]:
    """
    Generate single-use QR passes upon HOD approval:
    - Scenario A (expected_return_time provided): OUT + IN QR passes.
    - Scenario B (expected_return_time omitted): OUT QR pass only.
    Returns metadata with raw_token and png_bytes in-memory only (never stored in DB).
    """
    if application.status != GatePassApplication.Status.APPROVED:
        raise ValueError('QR passes can only be generated for APPROVED applications.')

    types_to_generate = [QRPass.QRType.OUT]
    if application.expected_return_time is not None:
        types_to_generate.append(QRPass.QRType.IN)

    generated = []
    for qr_type in types_to_generate:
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
        png_bytes = generate_qr_png_bytes(raw_token)
        save_qr_image(qr_pass, png_bytes)
        generated.append({
            'qr_pass': qr_pass,
            'raw_token': raw_token,
            'png_bytes': png_bytes,
            'filename': f'{application.application_number}_{qr_type}.png',
        })
    return generated


def revoke_application_qr_passes(application: GatePassApplication) -> int:
    """Revoke all active QR passes for an application and delete private QR PNG files."""
    active_passes = list(application.qr_passes.filter(status=QRPass.Status.ACTIVE))
    for qr_pass in active_passes:
        delete_qr_image(qr_pass)
    return application.qr_passes.filter(status=QRPass.Status.ACTIVE).update(
        status=QRPass.Status.REVOKED
    )


def validate_and_lock_qr_token(*, raw_token: str, expected_qr_type: str) -> QRPass:
    """
    Lock and validate a QR pass inside an active transaction.atomic() block.
    Enforces hash lookup, type check, single-use check, revocation/expiry, and approval status.
    """
    cleaned = (raw_token or '').strip()
    if not cleaned:
        raise QRValidationError('QR token is required.', code='missing_token', status_code=400)

    token_hash = hash_qr_token(cleaned)
    try:
        qr_pass = (
            QRPass.objects.select_for_update()
            .select_related('application', 'application__student', 'application__student__user')
            .get(token_hash=token_hash)
        )
    except QRPass.DoesNotExist:
        raise QRValidationError('Invalid or unrecognized QR code.', code='invalid_token', status_code=404)

    if qr_pass.qr_type != expected_qr_type:
        raise QRValidationError(
            f'Invalid QR code type: expected {expected_qr_type} pass, got {qr_pass.qr_type} pass.',
            code='wrong_qr_type',
            status_code=400,
        )

    if qr_pass.status == QRPass.Status.USED:
        raise QRValidationError(
            f'This {expected_qr_type} QR pass has already been used.',
            code='qr_already_used',
            status_code=409,
        )

    if qr_pass.status == QRPass.Status.REVOKED:
        raise QRValidationError(
            f'This {expected_qr_type} QR pass has been revoked.',
            code='qr_revoked',
            status_code=400,
        )

    now = timezone.now()
    if qr_pass.status == QRPass.Status.EXPIRED or now > qr_pass.expires_at:
        if qr_pass.status != QRPass.Status.EXPIRED:
            qr_pass.status = QRPass.Status.EXPIRED
            qr_pass.save(update_fields=['status'])
            delete_qr_image(qr_pass)
        raise QRValidationError(
            f'This {expected_qr_type} QR pass has expired.',
            code='qr_expired',
            status_code=400,
        )

    application = qr_pass.application
    if application.status != GatePassApplication.Status.APPROVED:
        raise QRValidationError(
            f'Gate pass application is {application.status}, not APPROVED.',
            code='application_not_approved',
            status_code=400,
        )

    if not application.student.user.is_active:
        raise QRValidationError(
            'Student account is deactivated.',
            code='student_inactive',
            status_code=403,
        )

    return qr_pass
