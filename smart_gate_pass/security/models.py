from django.conf import settings
from django.db import models
from gatepasses.models import GatePassApplication
from qrpasses.models import QRPass
from students.models import StudentProfile


class GateExitRecord(models.Model):
    """Official server-timestamped exit record created when Security scans OUT QR."""

    application = models.OneToOneField(
        GatePassApplication,
        on_delete=models.PROTECT,
        related_name='exit_record',
    )
    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.PROTECT,
        related_name='exit_records',
    )
    security_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='recorded_exits',
    )
    actual_exit_datetime = models.DateTimeField(db_index=True)
    qr_pass = models.OneToOneField(
        QRPass,
        on_delete=models.PROTECT,
        related_name='exit_record',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'gate_exit_records'
        ordering = ['-actual_exit_datetime']
        indexes = [
            models.Index(fields=['student', 'actual_exit_datetime'], name='idx_exit_student_dt'),
        ]

    def __str__(self) -> str:
        return f'EXIT {self.application.application_number} ({self.student.register_number})'


class GateReturnRecord(models.Model):
    """Official server-timestamped return record created via IN QR scan or Security manual return."""

    class ReturnMethod(models.TextChoices):
        IN_QR = 'IN_QR', 'IN QR'
        MANUAL = 'MANUAL', 'Manual'

    application = models.OneToOneField(
        GatePassApplication,
        on_delete=models.PROTECT,
        related_name='return_record',
    )
    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.PROTECT,
        related_name='return_records',
    )
    security_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='recorded_returns',
    )
    actual_return_datetime = models.DateTimeField(db_index=True)
    return_method = models.CharField(
        max_length=15,
        choices=ReturnMethod.choices,
        db_index=True,
    )
    is_late = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'gate_return_records'
        ordering = ['-actual_return_datetime']
        indexes = [
            models.Index(fields=['student', 'actual_return_datetime'], name='idx_ret_student_dt'),
            models.Index(fields=['is_late', 'actual_return_datetime'], name='idx_ret_late_dt'),
        ]

    def __str__(self) -> str:
        return f'RETURN {self.application.application_number} ({self.return_method}, late={self.is_late})'
