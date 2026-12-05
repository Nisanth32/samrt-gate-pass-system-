"""Notification and SMTP email delivery services."""
import logging
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from .models import EmailLog, Notification

logger = logging.getLogger(__name__)


def create_notification(
    recipient: User,
    title: str,
    message: str,
    notification_type: str,
) -> Notification:
    """Create an in-app notification record."""
    return Notification.objects.create(
        recipient=recipient,
        title=title,
        message=message,
        notification_type=notification_type,
    )


def notify_active_hods(title: str, message: str, notification_type: str) -> list[Notification]:
    """Create in-app notifications for all active HOD users."""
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
    recipient_email: str,
    subject: str,
    body: str,
    event_type: str,
    related_object_type: str = "",
    related_object_id: str = "",
) -> EmailLog:
    """Send an email via configured SMTP backend and persist EmailLog independently."""
    email_log = EmailLog.objects.create(
        recipient_email=recipient_email,
        subject=subject,
        event_type=event_type,
        status=EmailLog.DeliveryStatus.PENDING,
        related_object_type=related_object_type,
        related_object_id=str(related_object_id) if related_object_id else "",
    )
    try:
        send_mail(
            subject=subject,
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient_email],
            fail_silently=False,
        )
        email_log.status = EmailLog.DeliveryStatus.SENT
        email_log.sent_at = timezone.now()
        email_log.save(update_fields=["status", "sent_at"])
    except Exception as exc:  # pragma: no cover - defensive logging for SMTP failures
        logger.exception("Email delivery failed for %s (%s)", recipient_email, event_type)
        email_log.status = EmailLog.DeliveryStatus.FAILED
        email_log.error_message = str(exc)
        email_log.save(update_fields=["status", "error_message"])
    return email_log


def schedule_email_after_commit(**kwargs) -> None:
    """Defer email dispatch until the current DB transaction commits."""
    if getattr(settings, "DEFER_EMAIL_ON_COMMIT", True):
        transaction.on_commit(lambda: send_tracked_email(**kwargs))
    else:
        send_tracked_email(**kwargs)


def send_student_welcome_email(user: User, full_name: str, register_number: str, reset_url: str, uid: str, token: str) -> None:
    """Send initial password setup email to a newly created student account."""
    subject = "Welcome to Smart Gate Pass - Set Your Password"
    body = (
        f"Dear {full_name} ({register_number}),\n\n"
        "Your Smart Gate Pass account for Indra Ganesan College of Engineering has been created.\n"
        "Please set your account password using the link below:\n\n"
        f"{reset_url}\n\n"
        f"Reset Credentials (if prompted): uid={uid}, token={token}\n\n"
        "Regards,\n"
        "Smart Gate Pass System - IGCE"
    )
    create_notification(
        recipient=user,
        title="Account Created",
        message="Your Smart Gate Pass account has been created. Please complete your password setup via email.",
        notification_type=Notification.NotificationType.ACCOUNT_CREATED,
    )
    schedule_email_after_commit(
        recipient_email=user.email,
        subject=subject,
        body=body,
        event_type="ACCOUNT_CREATED",
        related_object_type="User",
        related_object_id=str(user.id),
    )


def send_password_reset_email(user: User, reset_url: str, uid: str, token: str) -> None:
    """Send password reset link email."""
    subject = "Smart Gate Pass - Password Reset Request"
    body = (
        "Hello,\n\n"
        "We received a request to reset your Smart Gate Pass password.\n"
        "Use the link below to set a new password:\n\n"
        f"{reset_url}\n\n"
        f"Reset Credentials: uid={uid}, token={token}\n\n"
        "If you did not request this, you can safely ignore this email.\n"
        "Regards,\n"
        "Smart Gate Pass System - IGCE"
    )
    create_notification(
        recipient=user,
        title="Password Reset Requested",
        message="A password reset link was sent to your registered email address.",
        notification_type=Notification.NotificationType.PASSWORD_RESET,
    )
    schedule_email_after_commit(
        recipient_email=user.email,
        subject=subject,
        body=body,
        event_type="PASSWORD_RESET",
        related_object_type="User",
        related_object_id=str(user.id),
    )


def notify_application_submitted(application) -> None:
    """Notify student and all active HODs upon new gate pass submission."""
    student = application.student
    create_notification(
        recipient=student.user,
        title="Gate Pass Submitted",
        message=f"Your gate pass application {application.application_number} is pending HOD approval.",
        notification_type=Notification.NotificationType.APPLICATION_SUBMITTED,
    )
    schedule_email_after_commit(
        recipient_email=student.user.email,
        subject=f"Gate Pass Submitted: {application.application_number}",
        body=(
            f"Dear {student.full_name},\n\n"
            f"Your gate pass application ({application.application_number}) for {application.departure_date} "
            f"at {application.departure_time} has been submitted and is pending HOD approval.\n\n"
            "Regards,\nSmart Gate Pass System - IGCE"
        ),
        event_type="APPLICATION_SUBMITTED",
        related_object_type="GatePassApplication",
        related_object_id=str(application.id),
    )

    notify_active_hods(
        title="New Pending Gate Pass",
        message=(
            f"{student.full_name} ({student.register_number}) submitted gate pass "
            f"{application.application_number} for {application.departure_date}."
        ),
        notification_type=Notification.NotificationType.APPLICATION_SUBMITTED,
    )
    for hod in User.objects.filter(role=User.Role.HOD, is_active=True):
        schedule_email_after_commit(
            recipient_email=hod.email,
            subject=f"Pending Gate Pass Approval: {application.application_number}",
            body=(
                f"Dear HOD,\n\n"
                f"Student {student.full_name} ({student.register_number}, {student.department} - "
                f"Year {student.academic_year} {student.section}) has submitted gate pass {application.application_number}.\n"
                f"Reason: {application.reason}\n"
                f"Departure: {application.departure_date} {application.departure_time}\n\n"
                "Please log in to review and approve/reject the request.\n"
            ),
            event_type="HOD_PENDING_APPLICATION",
            related_object_type="GatePassApplication",
            related_object_id=str(application.id),
        )


def notify_application_approved(application) -> None:
    """Notify student when HOD approves gate pass."""
    student = application.student
    create_notification(
        recipient=student.user,
        title="Gate Pass Approved",
        message=f"Your gate pass {application.application_number} has been approved. QR pass is now available.",
        notification_type=Notification.NotificationType.APPLICATION_APPROVED,
    )
    schedule_email_after_commit(
        recipient_email=student.user.email,
        subject=f"Gate Pass Approved: {application.application_number}",
        body=(
            f"Dear {student.full_name},\n\n"
            f"Your gate pass application ({application.application_number}) has been APPROVED.\n"
            "Your secure QR pass is ready in your Student Dashboard.\n\n"
            "Regards,\nSmart Gate Pass System - IGCE"
        ),
        event_type="APPLICATION_APPROVED",
        related_object_type="GatePassApplication",
        related_object_id=str(application.id),
    )


def notify_application_rejected(application) -> None:
    """Notify student when HOD rejects gate pass."""
    student = application.student
    create_notification(
        recipient=student.user,
        title="Gate Pass Rejected",
        message=(
            f"Your gate pass {application.application_number} was rejected. "
            f"Reason: {application.rejection_reason}"
        ),
        notification_type=Notification.NotificationType.APPLICATION_REJECTED,
    )
    schedule_email_after_commit(
        recipient_email=student.user.email,
        subject=f"Gate Pass Rejected: {application.application_number}",
        body=(
            f"Dear {student.full_name},\n\n"
            f"Your gate pass application ({application.application_number}) was REJECTED.\n"
            f"Reason: {application.rejection_reason}\n\n"
            "Regards,\nSmart Gate Pass System - IGCE"
        ),
        event_type="APPLICATION_REJECTED",
        related_object_type="GatePassApplication",
        related_object_id=str(application.id),
    )


def notify_student_exited(exit_record) -> None:
    """Notify student and HOD when student exits college gate."""
    student = exit_record.student
    app = exit_record.application
    local_dt = timezone.localtime(exit_record.actual_exit_datetime).strftime("%d-%m-%Y %I:%M %p IST")

    create_notification(
        recipient=student.user,
        title="Gate Exit Recorded",
        message=f"Gate exit recorded for pass {app.application_number} at {local_dt}.",
        notification_type=Notification.NotificationType.STUDENT_EXITED,
    )
    schedule_email_after_commit(
        recipient_email=student.user.email,
        subject=f"Gate Exit Recorded: {app.application_number}",
        body=(
            f"Dear {student.full_name},\n\n"
            f"Your gate exit for application {app.application_number} was recorded at {local_dt}.\n\n"
            "Regards,\nSmart Gate Pass System - IGCE"
        ),
        event_type="STUDENT_EXITED",
        related_object_type="GateExitRecord",
        related_object_id=str(exit_record.id),
    )

    notify_active_hods(
        title="Student Exited Campus",
        message=f"{student.full_name} ({student.register_number}) exited at {local_dt} (Pass {app.application_number}).",
        notification_type=Notification.NotificationType.STUDENT_EXITED,
    )
    for hod in User.objects.filter(role=User.Role.HOD, is_active=True):
        schedule_email_after_commit(
            recipient_email=hod.email,
            subject=f"Student Exited: {student.register_number} ({app.application_number})",
            body=(
                f"Student {student.full_name} ({student.register_number}) exited the campus at {local_dt} "
                f"under gate pass {app.application_number}."
            ),
            event_type="STUDENT_EXITED",
            related_object_type="GateExitRecord",
            related_object_id=str(exit_record.id),
        )


def notify_student_returned(return_record) -> None:
    """Notify student and HOD on campus return (and send late alert if late)."""
    student = return_record.student
    app = return_record.application
    local_dt = timezone.localtime(return_record.actual_return_datetime).strftime("%d-%m-%Y %I:%M %p IST")
    notif_type = (
        Notification.NotificationType.LATE_RETURN
        if return_record.is_late
        else Notification.NotificationType.STUDENT_RETURNED
    )
    status_label = "LATE RETURN" if return_record.is_late else "Return Recorded"

    create_notification(
        recipient=student.user,
        title=f"Gate {status_label}",
        message=(
            f"Your return for pass {app.application_number} was recorded at {local_dt}"
            + (" (Marked LATE)." if return_record.is_late else ".")
        ),
        notification_type=notif_type,
    )
    schedule_email_after_commit(
        recipient_email=student.user.email,
        subject=f"Gate {status_label}: {app.application_number}",
        body=(
            f"Dear {student.full_name},\n\n"
            f"Your return for application {app.application_number} was recorded at {local_dt} "
            f"via {return_record.return_method}."
            + ("\nNote: Your return was past the expected return time and has been marked LATE." if return_record.is_late else "")
            + "\n\nRegards,\nSmart Gate Pass System - IGCE"
        ),
        event_type="LATE_RETURN" if return_record.is_late else "STUDENT_RETURNED",
        related_object_type="GateReturnRecord",
        related_object_id=str(return_record.id),
    )

    notify_active_hods(
        title=f"Student {'Returned Late' if return_record.is_late else 'Returned to Campus'}",
        message=(
            f"{student.full_name} ({student.register_number}) returned at {local_dt} "
            f"(Pass {app.application_number}, method: {return_record.return_method}"
            + (", LATE" if return_record.is_late else "")
            + ")."
        ),
        notification_type=notif_type,
    )
    for hod in User.objects.filter(role=User.Role.HOD, is_active=True):
        schedule_email_after_commit(
            recipient_email=hod.email,
            subject=f"Student {status_label}: {student.register_number} ({app.application_number})",
            body=(
                f"Student {student.full_name} ({student.register_number}) returned to campus at {local_dt} "
                f"via {return_record.return_method} (Pass {app.application_number})."
                + ("\nStatus: LATE RETURN." if return_record.is_late else "")
            ),
            event_type="LATE_RETURN" if return_record.is_late else "STUDENT_RETURNED",
            related_object_type="GateReturnRecord",
            related_object_id=str(return_record.id),
        )
