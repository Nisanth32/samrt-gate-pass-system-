"""Gate pass submission, atomic HOD approval/rejection, and HOD dashboard services."""
import secrets
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from accounts.models import AuditLog, User
from accounts.services import log_audit_event
from notifications.services import (
    notify_application_approved,
    notify_application_rejected,
    notify_application_submitted,
)
from qrpasses.services import generate_qr_passes_for_application
from security.models import GateExitRecord, GateReturnRecord
from students.models import StudentProfile
from .models import GatePassApplication


def generate_unique_application_number() -> str:
    """Generate a unique SGP-YYYYMMDD-XXXXXX application number."""
    date_part = timezone.localdate().strftime("%Y%m%d")
    for _ in range(10):
        suffix = secrets.token_hex(3).upper()
        candidate = f"SGP-{date_part}-{suffix}"
        if not GatePassApplication.objects.filter(application_number=candidate).exists():
            return candidate
    return f"SGP-{date_part}-{secrets.token_hex(5).upper()}"


@transaction.atomic
def submit_gate_pass_application(
    student: StudentProfile,
    validated_data: dict,
    ip_address: str | None = None,
) -> GatePassApplication:
    """Create a pending gate pass application for the authenticated student."""
    application = GatePassApplication.objects.create(
        application_number=generate_unique_application_number(),
        student=student,
        reason=validated_data["reason"].strip(),
        additional_description=validated_data.get("additional_description", "").strip(),
        departure_date=validated_data["departure_date"],
        departure_time=validated_data["departure_time"],
        expected_return_time=validated_data.get("expected_return_time"),
        status=GatePassApplication.Status.PENDING,
    )

    log_audit_event(
        user=student.user,
        action="APPLICATION_SUBMITTED",
        description=f"Student {student.register_number} submitted gate pass {application.application_number}.",
        related_object_type="GatePassApplication",
        related_object_id=application.id,
        ip_address=ip_address,
    )
    notify_application_submitted(application)
    return application


@transaction.atomic
def approve_application(
    application_id: int,
    hod_user: User,
    ip_address: str | None = None,
) -> GatePassApplication:
    """Atomically approve a pending application and generate appropriate QR passes."""
    application = get_object_or_404(
        GatePassApplication.objects.select_for_update().select_related("student", "student__user"),
        pk=application_id,
    )
    if application.status != GatePassApplication.Status.PENDING:
        raise ValidationError(
            {"detail": f"Cannot approve application with status {application.status}."}
        )

    application.status = GatePassApplication.Status.APPROVED
    application.approved_by = hod_user
    application.approved_at = timezone.now()
    application.rejection_reason = ""
    application.save(update_fields=["status", "approved_by", "approved_at", "rejection_reason", "updated_at"])

    generate_qr_passes_for_application(application)

    log_audit_event(
        user=hod_user,
        action="APPLICATION_APPROVED",
        description=f"HOD approved gate pass {application.application_number}.",
        related_object_type="GatePassApplication",
        related_object_id=application.id,
        ip_address=ip_address,
    )
    notify_application_approved(application)
    return application


@transaction.atomic
def reject_application(
    application_id: int,
    hod_user: User,
    rejection_reason: str,
    ip_address: str | None = None,
) -> GatePassApplication:
    """Atomically reject a pending application without generating any QR passes."""
    cleaned_reason = (rejection_reason or "").strip()
    if not cleaned_reason:
        raise ValidationError({"rejection_reason": "Rejection reason is required."})

    application = get_object_or_404(
        GatePassApplication.objects.select_for_update().select_related("student", "student__user"),
        pk=application_id,
    )
    if application.status != GatePassApplication.Status.PENDING:
        raise ValidationError(
            {"detail": f"Cannot reject application with status {application.status}."}
        )

    application.status = GatePassApplication.Status.REJECTED
    application.approved_by = hod_user
    application.approved_at = timezone.now()
    application.rejection_reason = cleaned_reason
    application.save(update_fields=["status", "approved_by", "approved_at", "rejection_reason", "updated_at"])

    log_audit_event(
        user=hod_user,
        action="APPLICATION_REJECTED",
        description=f"HOD rejected gate pass {application.application_number}: {cleaned_reason}",
        related_object_type="GatePassApplication",
        related_object_id=application.id,
        ip_address=ip_address,
    )
    notify_application_rejected(application)
    return application


def get_hod_dashboard_stats() -> dict:
    """Aggregate real-time HOD dashboard statistics from MySQL."""
    today_ist = timezone.localdate()

    app_counts = GatePassApplication.objects.aggregate(
        pending=Count("id", filter=Q(status=GatePassApplication.Status.PENDING)),
        approved=Count("id", filter=Q(status=GatePassApplication.Status.APPROVED)),
        rejected=Count("id", filter=Q(status=GatePassApplication.Status.REJECTED)),
        completed=Count("id", filter=Q(status=GatePassApplication.Status.COMPLETED)),
    )
    total_students = StudentProfile.objects.count()
    students_outside = GateExitRecord.objects.filter(
        application__return_record__isnull=True,
    ).count()
    todays_exits = GateExitRecord.objects.filter(
        actual_exit_datetime__date=today_ist,
    ).count()
    todays_returns = GateReturnRecord.objects.filter(
        actual_return_datetime__date=today_ist,
    ).count()

    recent_activities = list(
        AuditLog.objects.select_related("user")
        .order_by("-timestamp")[:10]
        .values("id", "action", "description", "related_object_type", "related_object_id", "timestamp", "user__email")
    )

    return {
        "total_students": total_students,
        "total_pending_applications": app_counts["pending"],
        "total_approved_applications": app_counts["approved"],
        "total_rejected_applications": app_counts["rejected"],
        "total_completed_applications": app_counts["completed"],
        "students_currently_outside": students_outside,
        "todays_exits": todays_exits,
        "todays_returns": todays_returns,
        "recent_activities": recent_activities,
    }
