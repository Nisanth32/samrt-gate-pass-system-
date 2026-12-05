"""Student account creation, update, and dashboard services."""
from django.db import transaction
from django.db.models import Count, Q

from accounts.models import User
from accounts.services import build_password_reset_credentials, log_audit_event
from gatepasses.models import GatePassApplication
from notifications.models import Notification
from notifications.services import send_student_welcome_email
from qrpasses.models import QRPass
from security.models import GateExitRecord
from .models import StudentProfile


@transaction.atomic
def create_student_account(hod_user: User, validated_data: dict, ip_address: str | None = None) -> StudentProfile:
    """Create a Student user + StudentProfile atomically and send password setup email."""
    email = validated_data.pop("email").strip().lower()
    is_active = validated_data.pop("is_active", True)

    user = User.objects.create_user(
        email=email,
        password=None,  # Student must set their password via secure setup email
        role=User.Role.STUDENT,
        is_active=is_active,
    )
    profile = StudentProfile.objects.create(user=user, **validated_data)

    uid, token, reset_url = build_password_reset_credentials(user)
    send_student_welcome_email(
        user=user,
        full_name=profile.full_name,
        register_number=profile.register_number,
        reset_url=reset_url,
        uid=uid,
        token=token,
    )

    log_audit_event(
        user=hod_user,
        action="STUDENT_CREATED",
        description=f"HOD created student {profile.register_number} ({email})",
        related_object_type="StudentProfile",
        related_object_id=profile.id,
        ip_address=ip_address,
    )
    return profile


@transaction.atomic
def update_student_account(
    hod_user: User,
    profile: StudentProfile,
    validated_data: dict,
    ip_address: str | None = None,
) -> StudentProfile:
    """Update student profile details, photo, email, or account active status."""
    user = profile.user
    user_updated_fields = []

    if "email" in validated_data:
        new_email = validated_data.pop("email").strip().lower()
        if new_email != user.email:
            user.email = new_email
            user_updated_fields.append("email")

    if "is_active" in validated_data:
        new_active = validated_data.pop("is_active")
        if new_active != user.is_active:
            user.is_active = new_active
            user_updated_fields.append("is_active")

    if user_updated_fields:
        user.save(update_fields=user_updated_fields)

    for attr, value in validated_data.items():
        setattr(profile, attr, value)
    if validated_data:
        profile.save()

    log_audit_event(
        user=hod_user,
        action="STUDENT_UPDATED",
        description=f"HOD updated student {profile.register_number} (active={user.is_active})",
        related_object_type="StudentProfile",
        related_object_id=profile.id,
        ip_address=ip_address,
    )
    return profile


def get_student_dashboard_stats(student: StudentProfile) -> dict:
    """Aggregate real-time dashboard statistics for an authenticated student."""
    agg = GatePassApplication.objects.filter(student=student).aggregate(
        total=Count("id"),
        pending=Count("id", filter=Q(status=GatePassApplication.Status.PENDING)),
        approved=Count("id", filter=Q(status=GatePassApplication.Status.APPROVED)),
        rejected=Count("id", filter=Q(status=GatePassApplication.Status.REJECTED)),
        completed=Count("id", filter=Q(status=GatePassApplication.Status.COMPLETED)),
    )
    active_qr_count = QRPass.objects.filter(
        application__student=student,
        status=QRPass.Status.ACTIVE,
    ).count()
    unread_notifications = Notification.objects.filter(
        recipient=student.user,
        is_read=False,
    ).count()
    is_outside = GateExitRecord.objects.filter(
        student=student,
        application__return_record__isnull=True,
    ).exists()

    recent_applications = list(
        GatePassApplication.objects.filter(student=student)
        .order_by("-created_at")[:5]
        .values(
            "id",
            "application_number",
            "reason",
            "departure_date",
            "departure_time",
            "expected_return_time",
            "status",
            "created_at",
        )
    )

    return {
        "total_applications": agg["total"],
        "pending_applications": agg["pending"],
        "approved_applications": agg["approved"],
        "rejected_applications": agg["rejected"],
        "completed_applications": agg["completed"],
        "active_qr_passes": active_qr_count,
        "unread_notifications": unread_notifications,
        "current_gate_status": "OUTSIDE" if is_outside else "INSIDE",
        "recent_applications": recent_applications,
    }
