import logging
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.utils import timezone
from accounts.models import User
from notifications.models import EmailDeliveryLog, Notification

logger = logging.getLogger(__name__)


def create_notification(
    *,
    recipient: User,
    title: str,
    message: str,
    notification_type: str,
) -> Notification:
    return Notification.objects.create(
        recipient=recipient,
        title=title,
        message=message,
        notification_type=notification_type,
    )


def notify_hods(*, title: str, message: str, notification_type: str) -> list[Notification]:
    hod_users = User.objects.filter(role=User.Role.HOD, is_active=True)
    notifications = [
        Notification(
            recipient=hod,
            title=title,
            message=message,
            notification_type=notification_type,
        )
        for hod in hod_users
    ]
    if notifications:
        return Notification.objects.bulk_create(notifications)
    return []


def send_tracked_email(
    *,
    recipient_email: str,
    subject: str,
    body_text: str,
    event_type: str,
    related_application_id: int | None = None,
    attachments: list[tuple[str, bytes, str]] | None = None,
) -> EmailDeliveryLog:
    """Send an email via Django SMTP backend and record delivery status separately."""
    delivery_log = EmailDeliveryLog.objects.create(
        recipient_email=recipient_email,
        subject=subject,
        event_type=event_type,
        status=EmailDeliveryLog.DeliveryStatus.PENDING,
        related_application_id=related_application_id,
    )
    try:
        email = EmailMultiAlternatives(
            subject=subject,
            body=body_text,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[recipient_email],
        )
        for filename, content, mimetype in (attachments or []):
            email.attach(filename, content, mimetype)
        email.send(fail_silently=False)
        delivery_log.status = EmailDeliveryLog.DeliveryStatus.SENT
        delivery_log.sent_at = timezone.now()
        delivery_log.save(update_fields=['status', 'sent_at'])
    except Exception as exc:
        logger.warning('Failed to send %s email to %s: %s', event_type, recipient_email, exc)
        delivery_log.status = EmailDeliveryLog.DeliveryStatus.FAILED
        delivery_log.error_message = str(exc)
        delivery_log.save(update_fields=['status', 'error_message'])
    return delivery_log


def send_password_reset_email(*, user: User, uid: str, token: str) -> EmailDeliveryLog:
    reset_url = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?uid={uid}&token={token}"
    subject = f'[{settings.INSTITUTION_NAME}] SMART GATE PASS - Password Reset Request'
    body = (
        f'Hello,\n\n'
        f'We received a request to reset your password for your SMART GATE PASS account ({user.email}).\n\n'
        f'Reset link: {reset_url}\n'
        f'UID: {uid}\n'
        f'Token: {token}\n\n'
        f'If you did not request this reset, you can safely ignore this email.\n\n'
        f'Regards,\nSMART GATE PASS - {settings.INSTITUTION_NAME}'
    )
    return send_tracked_email(
        recipient_email=user.email,
        subject=subject,
        body_text=body,
        event_type='PASSWORD_RESET_REQUESTED',
    )


def send_student_welcome_email(*, user: User, full_name: str, register_number: str, uid: str, token: str) -> EmailDeliveryLog:
    setup_url = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?uid={uid}&token={token}"
    subject = f'[{settings.INSTITUTION_NAME}] Welcome to SMART GATE PASS - Set Your Password'
    body = (
        f'Dear {full_name} ({register_number}),\n\n'
        f'Your SMART GATE PASS student account has been created by the Head of Department.\n'
        f'Login Email: {user.email}\n\n'
        f'Please set your account password using the secure link below:\n'
        f'{setup_url}\n\n'
        f'UID: {uid}\n'
        f'Token: {token}\n\n'
        f'Regards,\nSMART GATE PASS - {settings.INSTITUTION_NAME}'
    )
    return send_tracked_email(
        recipient_email=user.email,
        subject=subject,
        body_text=body,
        event_type='ACCOUNT_CREATED',
    )


def create_application_submitted_notifications(application) -> None:
    student = application.student
    hod_title = f'New Gate Pass Request: {application.application_number}'
    hod_msg = (
        f'{student.full_name} ({student.register_number}, {student.department} - '
        f'Year {student.academic_year} {student.section}) submitted a gate pass request '
        f'for {application.departure_date} at {application.departure_time}. Reason: {application.reason}'
    )
    notify_hods(
        title=hod_title,
        message=hod_msg,
        notification_type=Notification.NotificationType.APPLICATION_SUBMITTED,
    )
    create_notification(
        recipient=student.user,
        title=f'Application Submitted: {application.application_number}',
        message='Your gate pass application has been submitted and is pending HOD approval.',
        notification_type=Notification.NotificationType.APPLICATION_SUBMITTED,
    )


def send_application_submitted_emails(application) -> None:
    student = application.student
    send_tracked_email(
        recipient_email=student.user.email,
        subject=f'Gate Pass Application Submitted - {application.application_number}',
        body_text=(
            f'Dear {student.full_name},\n\n'
            f'Your gate pass application {application.application_number} has been submitted.\n'
            f'Departure: {application.departure_date} {application.departure_time}\n'
            f'Reason: {application.reason}\n'
            f'Status: PENDING\n\n'
            f'Regards,\nSMART GATE PASS'
        ),
        event_type='APPLICATION_SUBMITTED_STUDENT',
        related_application_id=application.id,
    )

    hod_emails = list(
        User.objects.filter(role=User.Role.HOD, is_active=True).values_list('email', flat=True)
    )
    if not hod_emails and settings.HOD_NOTIFICATION_EMAIL:
        hod_emails = [settings.HOD_NOTIFICATION_EMAIL]

    for hod_email in hod_emails:
        send_tracked_email(
            recipient_email=hod_email,
            subject=f'Pending Gate Pass Approval - {application.application_number}',
            body_text=(
                f'Hello HOD,\n\n'
                f'A new gate pass application requires your review.\n'
                f'Application: {application.application_number}\n'
                f'Student: {student.full_name} ({student.register_number})\n'
                f'Department/Year/Section: {student.department} / {student.academic_year} / {student.section}\n'
                f'Departure: {application.departure_date} {application.departure_time}\n'
                f'Expected Return: {application.expected_return_time or "Not specified (Manual return)"}\n'
                f'Reason: {application.reason}\n\n'
                f'Regards,\nSMART GATE PASS'
            ),
            event_type='APPLICATION_SUBMITTED_HOD',
            related_application_id=application.id,
        )


def create_application_approved_notifications(application) -> None:
    student = application.student
    has_in_qr = application.expected_return_time is not None
    pass_note = (
        'Your OUT and IN QR passes are ready in your student portal.'
        if has_in_qr
        else 'Your OUT QR pass is ready in your student portal. Security will record your return manually.'
    )
    create_notification(
        recipient=student.user,
        title=f'Gate Pass Approved: {application.application_number}',
        message=f'Your gate pass application {application.application_number} has been approved. {pass_note}',
        notification_type=Notification.NotificationType.APPLICATION_APPROVED,
    )


def send_application_approved_email(application, qr_attachments: list[tuple[str, bytes, str]] | None = None) -> None:
    student = application.student
    has_in_qr = application.expected_return_time is not None
    pass_note = (
        'Your OUT and IN QR passes are ready in your student portal.'
        if has_in_qr
        else 'Your OUT QR pass is ready in your student portal. Security will record your return manually.'
    )
    send_tracked_email(
        recipient_email=student.user.email,
        subject=f'Gate Pass Approved - {application.application_number}',
        body_text=(
            f'Dear {student.full_name},\n\n'
            f'Your gate pass application {application.application_number} has been APPROVED.\n'
            f'Departure: {application.departure_date} {application.departure_time}\n'
            f'Expected Return: {application.expected_return_time or "Manual return at gate"}\n'
            f'{pass_note}\n\n'
            f'Regards,\nSMART GATE PASS'
        ),
        event_type='APPLICATION_APPROVED',
        related_application_id=application.id,
        attachments=qr_attachments,
    )


def create_application_rejected_notifications(application) -> None:
    student = application.student
    create_notification(
        recipient=student.user,
        title=f'Gate Pass Rejected: {application.application_number}',
        message=f'Your gate pass application {application.application_number} was rejected. Reason: {application.rejection_reason}',
        notification_type=Notification.NotificationType.APPLICATION_REJECTED,
    )


def send_application_rejected_email(application) -> None:
    student = application.student
    send_tracked_email(
        recipient_email=student.user.email,
        subject=f'Gate Pass Rejected - {application.application_number}',
        body_text=(
            f'Dear {student.full_name},\n\n'
            f'Your gate pass application {application.application_number} was REJECTED.\n'
            f'Reason: {application.rejection_reason}\n\n'
            f'Regards,\nSMART GATE PASS'
        ),
        event_type='APPLICATION_REJECTED',
        related_application_id=application.id,
    )


def create_student_exit_notifications(exit_record) -> None:
    application = exit_record.application
    student = exit_record.student
    local_dt = timezone.localtime(exit_record.actual_exit_datetime)
    formatted_dt = local_dt.strftime('%Y-%m-%d %I:%M %p IST')

    create_notification(
        recipient=student.user,
        title=f'Gate Exit Recorded: {application.application_number}',
        message=f'Your exit from campus was recorded at {formatted_dt}.',
        notification_type=Notification.NotificationType.STUDENT_EXITED,
    )
    notify_hods(
        title=f'Student Exited: {student.register_number}',
        message=f'{student.full_name} ({student.register_number}) exited campus on pass {application.application_number} at {formatted_dt}.',
        notification_type=Notification.NotificationType.STUDENT_EXITED,
    )


def send_student_exit_email(exit_record) -> None:
    application = exit_record.application
    student = exit_record.student
    local_dt = timezone.localtime(exit_record.actual_exit_datetime)
    formatted_dt = local_dt.strftime('%Y-%m-%d %I:%M %p IST')

    send_tracked_email(
        recipient_email=student.user.email,
        subject=f'Campus Exit Recorded - {application.application_number}',
        body_text=(
            f'Dear {student.full_name},\n\n'
            f'Your campus exit for gate pass {application.application_number} was recorded at {formatted_dt}.\n\n'
            f'Regards,\nSMART GATE PASS'
        ),
        event_type='STUDENT_EXITED',
        related_application_id=application.id,
    )


def create_student_return_notifications(return_record) -> None:
    application = return_record.application
    student = return_record.student
    local_dt = timezone.localtime(return_record.actual_return_datetime)
    formatted_dt = local_dt.strftime('%Y-%m-%d %I:%M %p IST')
    notif_type = (
        Notification.NotificationType.LATE_RETURN
        if return_record.is_late
        else Notification.NotificationType.STUDENT_RETURNED
    )
    status_label = 'LATE RETURN' if return_record.is_late else 'ON-TIME RETURN'

    create_notification(
        recipient=student.user,
        title=f'Gate Return Recorded ({status_label}): {application.application_number}',
        message=f'Your return to campus ({return_record.return_method}) was recorded at {formatted_dt}.',
        notification_type=notif_type,
    )
    notify_hods(
        title=f'Student Returned ({status_label}): {student.register_number}',
        message=(
            f'{student.full_name} ({student.register_number}) returned to campus on pass '
            f'{application.application_number} via {return_record.return_method} at {formatted_dt} '
            f'[{status_label}].'
        ),
        notification_type=notif_type,
    )


def send_student_return_emails(return_record) -> None:
    application = return_record.application
    student = return_record.student
    local_dt = timezone.localtime(return_record.actual_return_datetime)
    formatted_dt = local_dt.strftime('%Y-%m-%d %I:%M %p IST')
    status_label = 'LATE RETURN' if return_record.is_late else 'ON-TIME RETURN'

    send_tracked_email(
        recipient_email=student.user.email,
        subject=f'Campus Return Recorded ({status_label}) - {application.application_number}',
        body_text=(
            f'Dear {student.full_name},\n\n'
            f'Your campus return for gate pass {application.application_number} was recorded at {formatted_dt}.\n'
            f'Method: {return_record.return_method}\n'
            f'Status: {status_label}\n\n'
            f'Regards,\nSMART GATE PASS'
        ),
        event_type='LATE_RETURN' if return_record.is_late else 'STUDENT_RETURNED',
        related_application_id=application.id,
    )

    if return_record.is_late:
        hod_emails = list(
            User.objects.filter(role=User.Role.HOD, is_active=True).values_list('email', flat=True)
        )
        for hod_email in hod_emails:
            send_tracked_email(
                recipient_email=hod_email,
                subject=f'Late Return Alert - {student.register_number} ({application.application_number})',
                body_text=(
                    f'Hello HOD,\n\n'
                    f'Student {student.full_name} ({student.register_number}) returned LATE.\n'
                    f'Application: {application.application_number}\n'
                    f'Expected Return Time: {application.expected_return_time}\n'
                    f'Actual Return Time: {formatted_dt}\n\n'
                    f'Regards,\nSMART GATE PASS'
                ),
                event_type='LATE_RETURN_HOD',
                related_application_id=application.id,
            )
