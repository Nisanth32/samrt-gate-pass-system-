"""In-app Notification and Email delivery log models."""
from django.conf import settings
from django.db import models


class Notification(models.Model):
    """In-app notification stored for users (Student, HOD, Security)."""

    class NotificationType(models.TextChoices):
        APPLICATION_SUBMITTED = "APPLICATION_SUBMITTED", "Application Submitted"
        APPLICATION_APPROVED = "APPLICATION_APPROVED", "Application Approved"
        APPLICATION_REJECTED = "APPLICATION_REJECTED", "Application Rejected"
        STUDENT_EXITED = "STUDENT_EXITED", "Student Exited"
        STUDENT_RETURNED = "STUDENT_RETURNED", "Student Returned"
        LATE_RETURN = "LATE_RETURN", "Late Return"
        ACCOUNT_CREATED = "ACCOUNT_CREATED", "Account Created"
        PASSWORD_RESET = "PASSWORD_RESET", "Password Reset"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    title = models.CharField(max_length=200)
    message = models.TextField()
    notification_type = models.CharField(
        max_length=50,
        choices=NotificationType.choices,
        db_index=True,
    )
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "notifications"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recipient", "is_read", "created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.recipient_id}: {self.title}"


class EmailLog(models.Model):
    """Tracks email delivery attempts separately from core application status."""

    class DeliveryStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        SENT = "SENT", "Sent"
        FAILED = "FAILED", "Failed"

    recipient_email = models.EmailField(max_length=254, db_index=True)
    subject = models.CharField(max_length=255)
    event_type = models.CharField(max_length=50, db_index=True)
    status = models.CharField(
        max_length=20,
        choices=DeliveryStatus.choices,
        default=DeliveryStatus.PENDING,
        db_index=True,
    )
    error_message = models.TextField(blank=True, default="")
    related_object_type = models.CharField(max_length=100, blank=True, default="")
    related_object_id = models.CharField(max_length=100, blank=True, default="")
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "email_logs"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.event_type} -> {self.recipient_email} ({self.status})"
