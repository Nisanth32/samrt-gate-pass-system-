import secrets
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from accounts.models import User
from accounts.services import log_audit_event
from gatepasses.models import GatePassApplication
from notifications.services import (
    create_application_approved_notifications,
    create_application_rejected_notifications,
    create_application_submitted_notifications,
    send_application_approved_email,
    send_application_rejected_email,
    send_application_submitted_emails,
)
from qrpasses.services import generate_passes_for_approved_application
from students.models import StudentProfile


def _generate_application_number() -> str:
    today_str = timezone.localdate().strftime('%Y%m%d')
    suffix = secrets.token_hex(3).upper()
    return f'GP-{today_str}-{suffix}'


@transaction.atomic
def submit_gate_pass_application(
    *,
    student: StudentProfile,
    validated_data: dict,
    request=None,
) -> GatePassApplication:
    """Create a new PENDING gate pass application with a unique application number."""
    if not student.user.is_active:
        raise ValidationError('Your student account is inactive and cannot submit applications.')

    application = None
    for _ in range(5):
        app_number = _generate_application_number()
        try:
            with transaction.atomic():
                application = GatePassApplication.objects.create(
                    application_number=app_number,
                    student=student,
                    reason=validated_data['reason'].strip(),
                    additional_description=validated_data.get('additional_description', '').strip(),
                    departure_date=validated_data['departure_date'],
                    departure_time=validated_data['departure_time'],
                    expected_return_time=validated_data.get('expected_return_time'),
                    status=GatePassApplication.Status.PENDING,
                )
            break
        except IntegrityError:
            continue

    if application is None:
        raise RuntimeError('Unable to generate unique application number.')

    log_audit_event(
        user=student.user,
        action='GATE_PASS_SUBMITTED',
        description=(
            f'Student {student.register_number} submitted gate pass '
            f'{application.application_number}.'
        ),
        related_object_type='GatePassApplication',
        related_object_id=application.id,
        request=request,
    )

    create_application_submitted_notifications(application)
    transaction.on_commit(lambda: send_application_submitted_emails(application))
    return application


@transaction.atomic
def approve_gate_pass_application(
    *,
    application_id: int,
    hod_user: User,
    request=None,
) -> tuple[GatePassApplication, list[dict]]:
    """
    Atomically approve a PENDING application and generate OUT (and IN if return time given) QR passes.
    """
    try:
        application = (
            GatePassApplication.objects.select_for_update()
            .select_related('student', 'student__user')
            .get(pk=application_id)
        )
    except GatePassApplication.DoesNotExist:
        raise ValidationError({'detail': 'Gate pass application not found.'})

    if application.status != GatePassApplication.Status.PENDING:
        raise ValidationError(
            f'Cannot approve application with status {application.status}. Only PENDING applications can be approved.'
        )

    if not application.student.user.is_active:
        raise ValidationError('Cannot approve application for a deactivated student account.')

    application.status = GatePassApplication.Status.APPROVED
    application.approved_by = hod_user
    application.approved_at = timezone.now()
    application.rejection_reason = ''
    application.save(update_fields=['status', 'approved_by', 'approved_at', 'rejection_reason', 'updated_at'])

    generated_passes = generate_passes_for_approved_application(application)
    attachments = [
        (item['filename'], item['png_bytes'], 'image/png')
        for item in generated_passes
    ]

    log_audit_event(
        user=hod_user,
        action='GATE_PASS_APPROVED',
        description=(
            f'HOD {hod_user.email} approved {application.application_number} '
            f'for {application.student.register_number} '
            f'({len(generated_passes)} QR pass(es) generated).'
        ),
        related_object_type='GatePassApplication',
        related_object_id=application.id,
        request=request,
    )

    create_application_approved_notifications(application)
    transaction.on_commit(lambda: send_application_approved_email(application, qr_attachments=attachments))
    return application, generated_passes


@transaction.atomic
def reject_gate_pass_application(
    *,
    application_id: int,
    hod_user: User,
    rejection_reason: str,
    request=None,
) -> GatePassApplication:
    """Atomically reject a PENDING application without generating any QR passes."""
    cleaned_reason = (rejection_reason or '').strip()
    if not cleaned_reason:
        raise ValidationError({'rejection_reason': 'Rejection reason is required.'})

    try:
        application = (
            GatePassApplication.objects.select_for_update()
            .select_related('student', 'student__user')
            .get(pk=application_id)
        )
    except GatePassApplication.DoesNotExist:
        raise ValidationError({'detail': 'Gate pass application not found.'})

    if application.status != GatePassApplication.Status.PENDING:
        raise ValidationError(
            f'Cannot reject application with status {application.status}. Only PENDING applications can be rejected.'
        )

    application.status = GatePassApplication.Status.REJECTED
    application.approved_by = hod_user
    application.approved_at = timezone.now()
    application.rejection_reason = cleaned_reason
    application.save(update_fields=['status', 'approved_by', 'approved_at', 'rejection_reason', 'updated_at'])

    log_audit_event(
        user=hod_user,
        action='GATE_PASS_REJECTED',
        description=(
            f'HOD {hod_user.email} rejected {application.application_number} '
            f'for {application.student.register_number}. Reason: {cleaned_reason}'
        ),
        related_object_type='GatePassApplication',
        related_object_id=application.id,
        request=request,
    )

    create_application_rejected_notifications(application)
    transaction.on_commit(lambda: send_application_rejected_email(application))
    return application
