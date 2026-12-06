from datetime import datetime, time, timedelta
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from accounts.models import User
from accounts.services import log_audit_event
from gatepasses.models import GatePassApplication
from notifications.services import (
    create_student_exit_notifications,
    create_student_return_notifications,
    send_student_exit_email,
    send_student_return_emails,
)
from qrpasses.models import QRPass
from qrpasses.services import (
    QRValidationError,
    delete_qr_image,
    revoke_application_qr_passes,
    validate_and_lock_qr_token,
)
from security.models import GateExitRecord, GateReturnRecord


def get_ist_day_bounds(target_date=None):
    """Return timezone-aware [start_of_day, start_of_next_day) in Asia/Kolkata."""
    tz = timezone.get_current_timezone()
    day = target_date or timezone.localdate()
    start = timezone.make_aware(datetime.combine(day, time.min), tz)
    end = start + timedelta(days=1)
    return start, end


@transaction.atomic
def process_scan_out(*, raw_token: str, security_user: User, request=None) -> GateExitRecord:
    """
    Validate OUT QR token, prevent duplicate/concurrent exits, record server-timestamped exit,
    and mark OUT QR as USED.
    """
    qr_pass = validate_and_lock_qr_token(
        raw_token=raw_token,
        expected_qr_type=QRPass.QRType.OUT,
    )
    application = (
        GatePassApplication.objects.select_for_update()
        .select_related('student', 'student__user')
        .get(pk=qr_pass.application_id)
    )

    if GateExitRecord.objects.filter(application=application).exists():
        raise QRValidationError(
            'An exit record already exists for this gate pass application.',
            code='duplicate_exit',
            status_code=409,
        )

    if GateExitRecord.objects.filter(
        student=application.student,
        application__return_record__isnull=True,
    ).exists():
        raise QRValidationError(
            'Student is already marked as OUTSIDE on another active gate pass.',
            code='student_already_outside',
            status_code=409,
        )

    now = timezone.now()
    try:
        exit_record = GateExitRecord.objects.create(
            application=application,
            student=application.student,
            security_user=security_user,
            actual_exit_datetime=now,
            qr_pass=qr_pass,
        )
    except IntegrityError:
        raise QRValidationError(
            'Duplicate exit detected for this gate pass.',
            code='duplicate_exit',
            status_code=409,
        )

    qr_pass.status = QRPass.Status.USED
    qr_pass.used_at = now
    qr_pass.save(update_fields=['status', 'used_at'])
    delete_qr_image(qr_pass)

    log_audit_event(
        user=security_user,
        action='GATE_EXIT_SCANNED',
        description=(
            f'Security {security_user.email} scanned OUT QR for '
            f'{application.student.register_number} ({application.application_number}).'
        ),
        related_object_type='GateExitRecord',
        related_object_id=exit_record.id,
        request=request,
    )

    create_student_exit_notifications(exit_record)
    transaction.on_commit(lambda: send_student_exit_email(exit_record))
    return exit_record


def _compute_is_late(application: GatePassApplication, actual_return_dt: datetime) -> bool:
    if application.expected_return_time is None:
        return False
    tz = timezone.get_current_timezone()
    expected_dt = timezone.make_aware(
        datetime.combine(application.departure_date, application.expected_return_time),
        tz,
    )
    return actual_return_dt > expected_dt


@transaction.atomic
def process_scan_in(*, raw_token: str, security_user: User, request=None) -> GateReturnRecord:
    """
    Validate IN QR token, verify an existing exit exists, record server-timestamped return
    (marking is_late if past expected_return_time), mark IN QR USED, and COMPLETE application.
    """
    qr_pass = validate_and_lock_qr_token(
        raw_token=raw_token,
        expected_qr_type=QRPass.QRType.IN,
    )
    application = (
        GatePassApplication.objects.select_for_update()
        .select_related('student', 'student__user')
        .get(pk=qr_pass.application_id)
    )

    if not GateExitRecord.objects.filter(application=application).exists():
        raise QRValidationError(
            'Cannot scan IN QR without a valid prior OUT exit record.',
            code='no_exit_record',
            status_code=400,
        )

    if GateReturnRecord.objects.filter(application=application).exists():
        raise QRValidationError(
            'A return record already exists for this gate pass application.',
            code='duplicate_return',
            status_code=409,
        )

    now = timezone.now()
    is_late = _compute_is_late(application, now)

    try:
        return_record = GateReturnRecord.objects.create(
            application=application,
            student=application.student,
            security_user=security_user,
            actual_return_datetime=now,
            return_method=GateReturnRecord.ReturnMethod.IN_QR,
            is_late=is_late,
        )
    except IntegrityError:
        raise QRValidationError(
            'Duplicate return detected for this gate pass.',
            code='duplicate_return',
            status_code=409,
        )

    qr_pass.status = QRPass.Status.USED
    qr_pass.used_at = now
    qr_pass.save(update_fields=['status', 'used_at'])
    delete_qr_image(qr_pass)

    application.status = GatePassApplication.Status.COMPLETED
    application.save(update_fields=['status', 'updated_at'])

    log_audit_event(
        user=security_user,
        action='GATE_RETURN_SCANNED',
        description=(
            f'Security {security_user.email} scanned IN QR for '
            f'{application.student.register_number} ({application.application_number}), '
            f'is_late={is_late}.'
        ),
        related_object_type='GateReturnRecord',
        related_object_id=return_record.id,
        request=request,
    )

    create_student_return_notifications(return_record)
    transaction.on_commit(lambda: send_student_return_emails(return_record))
    return return_record


@transaction.atomic
def process_manual_return(
    *,
    security_user: User,
    application_id: int | None = None,
    application_number: str | None = None,
    register_number: str | None = None,
    request=None,
) -> GateReturnRecord:
    """
    Record an authorized manual return for a student with an active outstanding exit.
    Never allows bypassing the OUT process.
    """
    filters = {'application__return_record__isnull': True}
    if application_id is not None:
        filters['application_id'] = application_id
    elif application_number:
        filters['application__application_number'] = application_number.strip().upper()
    elif register_number:
        filters['student__register_number'] = register_number.strip().upper()
    else:
        raise ValidationError('Provide application_id, application_number, or register_number.')

    exit_record = (
        GateExitRecord.objects.select_for_update()
        .select_related('application', 'student', 'student__user')
        .filter(**filters)
        .order_by('-actual_exit_datetime')
        .first()
    )

    if exit_record is None:
        raise ValidationError(
            'No active outside exit record found for manual return. Student must have exited first.'
        )

    application = (
        GatePassApplication.objects.select_for_update()
        .select_related('student', 'student__user')
        .get(pk=exit_record.application_id)
    )

    if GateReturnRecord.objects.filter(application=application).exists():
        raise ValidationError('Return has already been recorded for this gate pass.')

    now = timezone.now()
    is_late = _compute_is_late(application, now)

    return_record = GateReturnRecord.objects.create(
        application=application,
        student=application.student,
        security_user=security_user,
        actual_return_datetime=now,
        return_method=GateReturnRecord.ReturnMethod.MANUAL,
        is_late=is_late,
    )

    # Revoke any unused IN QR pass so it cannot be scanned later
    revoke_application_qr_passes(application)

    application.status = GatePassApplication.Status.COMPLETED
    application.save(update_fields=['status', 'updated_at'])

    log_audit_event(
        user=security_user,
        action='GATE_MANUAL_RETURN',
        description=(
            f'Security {security_user.email} recorded MANUAL return for '
            f'{application.student.register_number} ({application.application_number}), '
            f'is_late={is_late}.'
        ),
        related_object_type='GateReturnRecord',
        related_object_id=return_record.id,
        request=request,
    )

    create_student_return_notifications(return_record)
    transaction.on_commit(lambda: send_student_return_emails(return_record))
    return return_record
