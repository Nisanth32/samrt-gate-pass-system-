"""Student profile model and upload validation."""
from pathlib import Path
from PIL import Image, UnidentifiedImageError
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


def validate_profile_photo(image_file):
    """Validate uploaded student profile photo extension, size, and image integrity."""
    if not image_file:
        return

    max_bytes = getattr(settings, "MAX_PROFILE_PHOTO_SIZE_BYTES", 5 * 1024 * 1024)
    if getattr(image_file, "size", 0) > max_bytes:
        raise ValidationError("Profile photo size must not exceed 5 MB.")

    ext = Path(image_file.name).suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise ValidationError("Only JPG, JPEG, PNG, and WEBP images are allowed.")

    try:
        pos = image_file.tell() if hasattr(image_file, "tell") else None
        img = Image.open(image_file)
        img.verify()
        if pos is not None and hasattr(image_file, "seek"):
            image_file.seek(pos)
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValidationError("Uploaded file is not a valid image.") from exc


class StudentProfile(models.Model):
    """Profile record for an enrolled student."""

    class ResidenceType(models.TextChoices):
        HOSTELLER = "HOSTELLER", "Hosteller"
        DAY_SCHOLAR = "DAY_SCHOLAR", "Day Scholar"

    class AcademicYear(models.IntegerChoices):
        FIRST = 1, "1"
        SECOND = 2, "2"
        THIRD = 3, "3"
        FOURTH = 4, "4"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="student_profile",
    )
    full_name = models.CharField(max_length=150, db_index=True)
    register_number = models.CharField(max_length=50, unique=True, db_index=True)
    department = models.CharField(max_length=100, db_index=True)
    section = models.CharField(max_length=20, db_index=True)
    academic_year = models.PositiveSmallIntegerField(choices=AcademicYear.choices, db_index=True)
    residence_type = models.CharField(max_length=20, choices=ResidenceType.choices, db_index=True)
    phone_number = models.CharField(max_length=20)
    profile_photo = models.ImageField(
        upload_to="student_photos/",
        null=True,
        blank=True,
        validators=[validate_profile_photo],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "student_profiles"
        ordering = ["register_number"]
        indexes = [
            models.Index(fields=["department", "academic_year", "section"]),
            models.Index(fields=["residence_type"]),
        ]

    def __str__(self) -> str:
        return f"{self.register_number} - {self.full_name}"
