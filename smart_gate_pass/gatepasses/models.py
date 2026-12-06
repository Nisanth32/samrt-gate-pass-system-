from django.conf import settings
from django.db import models
from students.models import StudentProfile


class GatePassApplication(models.Model):
    """Student gate pass request and approval lifecycle."""

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'
        COMPLETED = 'COMPLETED', 'Completed'

    application_number = models.CharField(max_length=40, unique=True, db_index=True)
    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.PROTECT,
        related_name='applications',
    )
    reason = models.CharField(max_length=255)
    additional_description = models.TextField(blank=True, default='')
    departure_date = models.DateField(db_index=True)
    departure_time = models.TimeField()
    expected_return_time = models.TimeField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='reviewed_applications',
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'gate_pass_applications'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['student', 'status'], name='idx_gp_student_status'),
            models.Index(fields=['status', 'created_at'], name='idx_gp_status_created'),
            models.Index(fields=['departure_date', 'status'], name='idx_gp_dep_status'),
        ]

    @property
    def has_return_time(self) -> bool:
        return self.expected_return_time is not None

    def __str__(self) -> str:
        return f'{self.application_number} - {self.student.register_number} ({self.status})'
