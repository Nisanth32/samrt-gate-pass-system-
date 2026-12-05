"""Custom User model (email-based auth) and AuditLog model."""
from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    """Manager for email-authenticated User accounts."""

    def create_user(self, email: str, password: str | None = None, role: str = "STUDENT", **extra_fields):
        if not email:
            raise ValueError("Users must have an email address.")
        normalized_email = self.normalize_email(email).lower()
        if role not in User.Role.values:
            raise ValueError(f"Invalid role: {role}")

        user = self.model(
            email=normalized_email,
            role=role,
            **extra_fields,
        )
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        role = extra_fields.pop("role", User.Role.HOD)
        return self.create_user(email=email, password=password, role=role, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """Custom user using email as USERNAME_FIELD with strict operational roles."""

    class Role(models.TextChoices):
        STUDENT = "STUDENT", "Student"
        HOD = "HOD", "HOD"
        SECURITY = "SECURITY", "Security"

    email = models.EmailField(unique=True, max_length=254, db_index=True)
    role = models.CharField(max_length=20, choices=Role.choices, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    class Meta:
        db_table = "users"
        ordering = ["-date_joined"]
        indexes = [
            models.Index(fields=["role", "is_active"]),
        ]

    def __str__(self) -> str:
        return f"{self.email} ({self.role})"


class AuditLog(models.Model):
    """Immutable audit trail for sensitive authentication, approval, and gate actions."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=100, db_index=True)
    description = models.TextField()
    related_object_type = models.CharField(max_length=100, blank=True, default="", db_index=True)
    related_object_id = models.CharField(max_length=100, blank=True, default="", db_index=True)
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        db_table = "audit_logs"
        ordering = ["-timestamp"]
        indexes = [
            models.Index(fields=["action", "timestamp"]),
            models.Index(fields=["related_object_type", "related_object_id"]),
        ]

    def __str__(self) -> str:
        return f"[{self.timestamp}] {self.action} by {self.user_id}"
