"""Gate scanning (OUT/IN QR), manual return, and security dashboard services."""
from datetime import datetime
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from accounts.models import User
from accounts.services import log_audit_event
from gatepasses.models import GatePassApplication
from notifications.services import notify_student_exited, notify_student_returned
from qrpasses.models import QRPass
from qrpasses.services import delete_qr_png, hash_qr_token, revoke_active_qr_passes
from .models import GateExitRecord, GateReturnRecord


def _is_return_late(application: GatePassApplication, actual_return_dt) -> bool:
    if application.expected_return_time is None:
        return False
    ist = timezone.get_current_timezone()
    expected_dt = timezone.make_aware(
        datetime.combine(application.departure_date, application.expected_return_time),
        ist,
    )
    return actual_return_dt > expected_dt


@transaction.atomic
def scan_out_qr(raw_token: str, security_user: User, ip_address: str | None = None) -> GateExitRecord:
    """Validate and consume an OUT QR pass atomically to record a gate exit."""
    cleaned_token = (raw_token or "").strip()
    if not cleaned_token:
        raise ValidationError({"token": "QR token is required."})

    token_hash = hash_qr_token(cleaned_token)
    qr_pass = (
        QRPass.objects.select_for_update()
        .select_related("application", "application__student", "application__student__user")
        .filter(token_hash=token_hash)
        .first()
    )
    if not qr_pass:
        raise ValidationError({"token": "Invalid QR code."})

    if qr_pass.qr_type != QRPass.QRType.OUT:
        raise ValidationError({"token": "Invalid QR type. Expected an OUT QR pass."})

    if qr_pass.status == QRPass.Status.USED:
        raise ValidationError({"token": "This OUT QR pass has already been used."})
    if qr_pass.status == QRPass.Status.REVOKED:
        raise ValidationError({"token": "This OUT QR pass has been revoked."})

    now = timezone.now()
    if qr_pass.status == QRPass.Status.EXPIRED or now > qr_pass.expires_at:
        if qr_pass.status == QRPass.Status.ACTIVE:
            qr_pass.status = QRPass.Status.EXPIRED
            qr_pass.save(update_fields=["status"])
            delete_qr_png(qr_pass)
        raise ValidationError({"token": "This OUT QR pass has expired."})

    application = GatePassApplication.objects.select_for_update().select_related(
        "student", "student__user"
    ).get(pk=qr_pass.application_id)

    if application.status != GatePassApplication.Status.APPROVED:
        raise ValidationError(
            {"detail": f"Gate pass application is not approved (current status: {application.status})."}
        )

    if GateExitRecord.objects.filter(application=application).exists():
        raise ValidationError({"detail": "An exit record already exists for this application."})

    if GateExitRecord.objects.filter(
        student=application.student,
        application__return_record__isnull=True,
    ).exists():
        raise ValidationError({"detail": "Student is already marked OUTSIDE with an unreturned pass."})

    exit_record = GateExitRecord.objects.create(
        application=application,
        student=application.student,
        security_user=security_user,
        actual_exit_datetime=now,
        qr_pass=qr_pass,
    )

    qr_pass.status = QRPass.Status.USED
    qr_pass.used_at = now
    qr_pass.save(update_fields=["status", "used_at"])
    delete_qr_png(qr_pass)

    log_audit_event(
        user=security_user,
        action="GATE_EXIT_RECORDED",
        description=f"Security scanned OUT QR for {application.student.register_number} ({application.application_number}).",
        related_object_type="GateExitRecord",
        related_object_id=exit_record.id,
        ip_address=ip_address,
    )
    notify_student_exited(exit_record)
    return exit_record


@transaction.atomic
def scan_in_qr(raw_token: str, security_user: User, ip_address: str | None = None) -> GateReturnRecord:
    """Validate and consume an IN QR pass atomically to record a gate return."""
    cleaned_token = (raw_token or "").strip()
    if not cleaned_token:
        raise ValidationError({"token": "QR token is required."})

    token_hash = hash_qr_token(cleaned_token)
    qr_pass = (
        QRPass.objects.select_for_update()
        .select_related("application", "application__student", "application__student__user")
        .filter(token_hash=token_hash)
        .first()
    )
    if not qr_pass:
        raise ValidationError({"token": "Invalid QR code."})

    if qr_pass.qr_type != QRPass.QRType.IN:
        raise ValidationError({"token": "Invalid QR type. Expected an IN QR pass."})

    if qr_pass.status == QRPass.Status.USED:
        raise ValidationError({"token": "This IN QR pass has already been used."})
    if qr_pass.status == QRPass.Status.REVOKED:
        raise ValidationError({"token": "This IN QR pass has been revoked."})

    now = timezone.now()
    if qr_pass.status == QRPass.Status.EXPIRED or now > qr_pass.expires_at:
        if qr_pass.status == QRPass.Status.ACTIVE:
            qr_pass.status = QRPass.Status.EXPIRED
            qr_pass.save(update_fields=["status"])
            delete_qr_png(qr_pass)
        raise ValidationError({"token": "This IN QR pass has expired."})

    application = GatePassApplication.objects.select_for_update().select_related(
        "student", "student__user"
    ).get(pk=qr_pass.application_id)

    if application.status != GatePassApplication.Status.APPROVED:
        raise ValidationError(
            {"detail": f"Gate pass application is not active for return (status: {application.status})."}
        )

    if not GateExitRecord.objects.filter(application=application).exists():
        raise ValidationError({"detail": "Cannot scan IN QR without an existing gate exit record."})

    if GateReturnRecord.objects.filter(application=application).exists():
        raise ValidationError({"detail": "A return record already exists for this application."})

    is_late = _is_return_late(application, now)
    return_record = GateReturnRecord.objects.create(
        application=application,
        student=application.student,
        security_user=security_user,
        actual_return_datetime=now,
        return_method=GateReturnRecord.ReturnMethod.IN_QR,
        is_late=is_late,
    )

    qr_pass.status = QRPass.Status.USED
    qr_pass.used_at = now
    qr_pass.save(update_fields=["status", "used_at"])
    delete_qr_png(qr_pass)

    application.status = GatePassApplication.Status.COMPLETED
    application.save(update_fields=["status", "updated_at"])

    log_audit_event(
        user=security_user,
        action="GATE_RETURN_QR",
        description=(
            f"Security scanned IN QR for {application.student.register_number} "
            f"({application.application_number}, late={is_late})."
        ),
        related_object_type="GateReturnRecord",
        related_object_id=return_record.id,
        ip_address=ip_address,
    )
    notify_student_returned(return_record)
    return return_record


@transaction.atomic
def record_manual_return(
    application_id: int,
    security_user: User,
    ip_address: str | None = None,
) -> GateReturnRecord:
    """Record a verified manual return for a student who is currently outside."""
    application = get_object_or_404(
        GatePassApplication.objects.select_for_update().select_related("student", "student__user"),
        pk=application_id,
    )

    if application.status != GatePassApplication.Status.APPROVED:
        raise ValidationError(
            {"detail": f"Cannot record manual return for application with status {application.status}."}
        )

    if not GateExitRecord.objects.filter(application=application).exists():
        raise ValidationError(
            {"detail": "Manual return requires an existing gate exit record. Cannot bypass OUT process."}
        )

    if GateReturnRecord.objects.filter(application=application).exists():
        raise ValidationError({"detail": "Return already recorded for this application."})

    now = timezone.now()
    is_late = _is_return_late(application, now)

    # Revoke any active IN QR pass if one existed so it cannot be reused later.
    revoke_active_qr_passes(application, qr_type=QRPass.QRType.IN)

    return_record = GateReturnRecord.objects.create(
        application=application,
        student=application.student,
        security_user=security_user,
        actual_return_datetime=now,
        return_method=GateReturnRecord.ReturnMethod.MANUAL,
        is_late=is_late,
    )

    application.status = GatePassApplication.Status.COMPLETED
    application.save(update_fields=["status", "updated_at"])

    log_audit_event(
        user=security_user,
        action="GATE_RETURN_MANUAL",
        description=(
            f"Security recorded manual return for {application.student.register_number} "
            f"({application.application_number}, late={is_late})."
        ),
        related_object_type="GateReturnRecord",
        related_object_id=return_record.id,
        ip_address=ip_address,
    )
    notify_student_returned(return_record)
    return return_record


def get_students_outside_queryset():
    """Return GateExitRecords whose applications do not yet have a GateReturnRecord."""
    return (
        GateExitRecord.objects.select_related(
            "application",
            "student",
            "student__user",
            "security_user",
        )
        .filter(application__return_record__isnull=True)
        .order_by("-actual_exit_datetime")
    )


def get_security_dashboard_stats() -> dict:
    """Aggregate real-time Security dashboard statistics."""
    today_ist = timezone.localdate()
    todays_exits = GateExitRecord.objects.filter(actual_exit_datetime__date=today_ist).count()
    todays_returns = GateReturnRecord.objects.filter(actual_return_datetime__date=today_ist).count()
    students_outside = get_students_outside_queryset().count()

    recent_exits = [
        {
            "event_type": "EXIT",
            "application_number": rec.application.application_number,
            "student_name": rec.student.full_name,
            "register_number": rec.student.register_number,
            "timestamp": rec.actual_exit_datetime,
            "method": "OUT_QR",
            "is_late": False,
        }
        for rec in GateExitRecord.objects.select_related("application", "student").order_by("-actual_exit_datetime")[:10]
    ]
    recent_returns = [
        {
            "event_type": "RETURN",
            "application_number": rec.application.application_number,
            "student_name": rec.student.full_name,
            "register_number": rec.student.register_number,
            "timestamp": rec.actual_return_datetime,
            "method": rec.return_method,
            "is_late": rec.is_late,
        }
        for rec in GateReturnRecord.objects.select_related("application", "student").order_by("-actual_return_datetime")[:10]
    ]
    recent_scan_history = sorted(
        recent_exits + recent_returns,
        key=lambda item: item["timestamp"],
        reverse=True,
    )[:10]

    return {
        "todays_exits": todays_exits,
        "todays_returns": todays_returns,
        "students_currently_outside": students_outside,
        "recent_scan_history": recent_scan_history,
    }
