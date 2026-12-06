from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models


class StudentProfile(models.Model):
    """Profile details for a registered student at Indra Ganesan College of Engineering."""

    class ResidenceType(models.TextChoices):
        HOSTELLER = 'HOSTELLER', 'Hosteller'
        DAY_SCHOLAR = 'DAY_SCHOLAR', 'Day Scholar'

    class AcademicYear(models.IntegerChoices):
        FIRST = 1, '1st Year'
        SECOND = 2, '2nd Year'
        THIRD = 3, '3rd Year'
        FOURTH = 4, '4th Year'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='student_profile',
    )
    full_name = models.CharField(max_length=150, db_index=True)
    register_number = models.CharField(max_length=50, unique=True, db_index=True)
    department = models.CharField(max_length=100, db_index=True)
    section = models.CharField(max_length=20, db_index=True)
    academic_year = models.PositiveSmallIntegerField(
        choices=AcademicYear.choices,
        db_index=True,
    )
    residence_type = models.CharField(
        max_length=20,
        choices=ResidenceType.choices,
        db_index=True,
    )
    phone_number = models.CharField(
        max_length=20,
        validators=[
            RegexValidator(
                regex=r'^\+?[0-9]{10,15}$',
                message='Phone number must contain 10 to 15 digits (optional leading +).',
            )
        ],
    )
    profile_photo = models.ImageField(
        upload_to='student_photos/',
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'student_profiles'
        ordering = ['register_number']
        indexes = [
            models.Index(fields=['department', 'academic_year', 'section'], name='idx_student_dept_yr_sec'),
            models.Index(fields=['residence_type'], name='idx_student_residence'),
        ]

    def __str__(self) -> str:
        return f'{self.full_name} ({self.register_number})'
