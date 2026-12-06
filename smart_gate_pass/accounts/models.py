from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    """Manager for email-authenticated User model."""

    def create_user(self, email, password=None, role=None, **extra_fields):
        if not email:
            raise ValueError('The Email field must be set.')
        email = self.normalize_email(email).lower()
        role = role or User.Role.STUDENT
        if role not in User.Role.values:
            raise ValueError(f'Invalid role: {role}')

        user = self.model(email=email, role=role, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)
        role = extra_fields.pop('role', User.Role.HOD)

        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')
        if not password:
            raise ValueError('Superuser must have a password.')

        return self.create_user(email=email, password=password, role=role, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """Custom user model using email as the unique authentication identifier."""

    class Role(models.TextChoices):
        STUDENT = 'STUDENT', 'Student'
        HOD = 'HOD', 'Head of Department'
        SECURITY = 'SECURITY', 'Security'

    email = models.EmailField(unique=True, max_length=255, db_index=True)
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.STUDENT,
        db_index=True,
    )
    is_active = models.BooleanField(default=True, db_index=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)
    last_login = models.DateTimeField(null=True, blank=True)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    class Meta:
        db_table = 'users'
        ordering = ['-date_joined']
        indexes = [
            models.Index(fields=['role', 'is_active'], name='idx_user_role_active'),
        ]

    def __str__(self) -> str:
        return f'{self.email} ({self.role})'


class AuditLog(models.Model):
    """Immutable audit trail for security-sensitive actions."""

    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_logs',
    )
    action = models.CharField(max_length=100, db_index=True)
    description = models.TextField()
    related_object_type = models.CharField(max_length=100, blank=True, default='')
    related_object_id = models.CharField(max_length=64, blank=True, default='')
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'audit_logs'
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['related_object_type', 'related_object_id'], name='idx_audit_object'),
            models.Index(fields=['action', 'timestamp'], name='idx_audit_action_time'),
        ]

    def __str__(self) -> str:
        actor = self.user.email if self.user else 'anonymous'
        return f'[{self.timestamp}] {actor}: {self.action}'
