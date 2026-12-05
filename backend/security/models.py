"""Gate exit and return record models."""
from django.conf import settings
from django.db import models
from django.utils import timezone


class GateExitRecord(models.Model):
    """Official gate exit timestamp recorded by Security upon OUT QR scan."""

    application = models.OneToOneField(
        "gatepasses.GatePassApplication",
        on_delete=models.PROTECT,
        related_name="exit_record",
    )
    student = models.ForeignKey(
        "students.StudentProfile",
        on_delete=models.PROTECT,
        related_name="exit_records",
    )
    security_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="recorded_exits",
    )
    actual_exit_datetime = models.DateTimeField(default=timezone.now, db_index=True)
    qr_pass = models.OneToOneField(
        "qrpasses.QRPass",
        on_delete=models.PROTECT,
        related_name="exit_record",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "gate_exit_records"
        ordering = ["-actual_exit_datetime"]
        indexes = [
            models.Index(fields=["student", "actual_exit_datetime"]),
        ]

    def __str__(self) -> str:
        return f"Exit {self.application.application_number} at {self.actual_exit_datetime}"


class GateReturnRecord(models.Model):
    """Official gate return timestamp recorded by Security via IN QR or manual return."""

    class ReturnMethod(models.TextChoices):
        IN_QR = "IN_QR", "IN QR"
        MANUAL = "MANUAL", "Manual"

    application = models.OneToOneField(
        "gatepasses.GatePassApplication",
        on_delete=models.PROTECT,
        related_name="return_record",
    )
    student = models.ForeignKey(
        "students.StudentProfile",
        on_delete=models.PROTECT,
        related_name="return_records",
    )
    security_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="recorded_returns",
    )
    actual_return_datetime = models.DateTimeField(default=timezone.now, db_index=True)
    return_method = models.CharField(
        max_length=15,
        choices=ReturnMethod.choices,
        db_index=True,
    )
    is_late = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "gate_return_records"
        ordering = ["-actual_return_datetime"]
        indexes = [
            models.Index(fields=["student", "actual_return_datetime"]),
            models.Index(fields=["is_late", "actual_return_datetime"]),
        ]

    def __str__(self) -> str:
        return f"Return {self.application.application_number} ({self.return_method})"
