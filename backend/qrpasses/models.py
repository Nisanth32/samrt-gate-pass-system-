"""QR Pass model storing only hashed cryptographic tokens."""
from django.db import models


class QRPass(models.Model):
    """Single-use hashed QR pass linked to an approved GatePassApplication."""

    class QRType(models.TextChoices):
        OUT = "OUT", "OUT"
        IN = "IN", "IN"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        USED = "USED", "Used"
        REVOKED = "REVOKED", "Revoked"
        EXPIRED = "EXPIRED", "Expired"

    application = models.ForeignKey(
        "gatepasses.GatePassApplication",
        on_delete=models.PROTECT,
        related_name="qr_passes",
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
        db_table = "qr_passes"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["application", "qr_type"],
                name="unique_qr_type_per_application",
            ),
        ]
        indexes = [
            models.Index(fields=["application", "qr_type", "status"]),
            models.Index(fields=["status", "expires_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.application.application_number} - {self.qr_type} ({self.status})"
