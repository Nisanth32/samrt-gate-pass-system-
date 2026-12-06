from django.db import models
from gatepasses.models import GatePassApplication


class QRPass(models.Model):
    """Single-use hashed QR token record tied to an approved gate pass application."""

    class QRType(models.TextChoices):
        OUT = 'OUT', 'OUT'
        IN = 'IN', 'IN'

    class Status(models.TextChoices):
        ACTIVE = 'ACTIVE', 'Active'
        USED = 'USED', 'Used'
        REVOKED = 'REVOKED', 'Revoked'
        EXPIRED = 'EXPIRED', 'Expired'

    application = models.ForeignKey(
        GatePassApplication,
        on_delete=models.PROTECT,
        related_name='qr_passes',
    )
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    qr_type = models.CharField(max_length=10, choices=QRType.choices, db_index=True)
    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.ACTIVE,
        db_index=True,
    )
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'qr_passes'
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['application', 'qr_type'],
                name='uq_qr_application_type',
            )
        ]
        indexes = [
            models.Index(fields=['status', 'qr_type'], name='idx_qr_status_type'),
        ]

    def __str__(self) -> str:
        return f'{self.application.application_number} [{self.qr_type}] - {self.status}'
