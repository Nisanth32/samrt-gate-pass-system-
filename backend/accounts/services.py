"""Authentication, password reset, and audit logging services."""
from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import update_last_login
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework_simplejwt.tokens import RefreshToken

from notifications.services import send_password_reset_email
from .models import AuditLog, User


def get_client_ip(request) -> str | None:
    """Extract client IP address safely from request headers."""
    if request is None:
        return None
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def log_audit_event(
    user: User | None,
    action: str,
    description: str,
    related_object_type: str = "",
    related_object_id: str | int = "",
    ip_address: str | None = None,
) -> AuditLog:
    """Persist an audit log record."""
    return AuditLog.objects.create(
        user=user,
        action=action,
        description=description,
        related_object_type=related_object_type,
        related_object_id=str(related_object_id) if related_object_id != "" else "",
        ip_address=ip_address,
    )


def authenticate_user(email: str, password: str, request=None) -> tuple[User, RefreshToken]:
    """Authenticate user by email and password and issue JWT refresh token."""
    normalized_email = email.strip().lower()
    ip_address = get_client_ip(request)

    existing_user = User.objects.filter(email=normalized_email).first()
    if existing_user and not existing_user.is_active:
        log_audit_event(
            user=existing_user,
            action="LOGIN_BLOCKED_INACTIVE",
            description=f"Inactive account login attempt for {normalized_email}",
            related_object_type="User",
            related_object_id=existing_user.id,
            ip_address=ip_address,
        )
        raise AuthenticationFailed("Account is deactivated. Contact the administrator.")

    user = authenticate(request=request, email=normalized_email, password=password)
    if user is None:
        log_audit_event(
            user=existing_user,
            action="LOGIN_FAILED",
            description=f"Failed login attempt for {normalized_email}",
            related_object_type="User",
            related_object_id=existing_user.id if existing_user else "",
            ip_address=ip_address,
        )
        raise AuthenticationFailed("Invalid email or password.")

    update_last_login(None, user)
    refresh = RefreshToken.for_user(user)
    log_audit_event(
        user=user,
        action="LOGIN_SUCCESS",
        description=f"User {user.email} logged in ({user.role}).",
        related_object_type="User",
        related_object_id=user.id,
        ip_address=ip_address,
    )
    return user, refresh


def build_password_reset_credentials(user: User) -> tuple[str, str, str]:
    """Generate uid, token, and frontend reset URL for a user."""
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    reset_url = f"{settings.FRONTEND_URL}/reset-password?uid={uid}&token={token}"
    return uid, token, reset_url


def request_password_reset(email: str, ip_address: str | None = None) -> None:
    """Trigger password reset email for an active user without leaking account existence."""
    normalized_email = email.strip().lower()
    user = User.objects.filter(email=normalized_email, is_active=True).first()
    if not user:
        return

    uid, token, reset_url = build_password_reset_credentials(user)
    send_password_reset_email(user=user, reset_url=reset_url, uid=uid, token=token)
    log_audit_event(
        user=user,
        action="PASSWORD_RESET_REQUESTED",
        description=f"Password reset requested for {user.email}",
        related_object_type="User",
        related_object_id=user.id,
        ip_address=ip_address,
    )


def reset_password_with_token(uid: str, token: str, new_password: str, ip_address: str | None = None) -> User:
    """Validate reset token and update user password."""
    try:
        user_id = force_str(urlsafe_base64_decode(uid))
        user = User.objects.get(pk=user_id, is_active=True)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist) as exc:
        raise ValidationError({"token": "Invalid or expired password reset link."}) from exc

    if not default_token_generator.check_token(user, token):
        raise ValidationError({"token": "Invalid or expired password reset link."})

    validate_password(new_password, user=user)
    user.set_password(new_password)
    user.save(update_fields=["password"])

    log_audit_event(
        user=user,
        action="PASSWORD_RESET_COMPLETED",
        description=f"Password reset completed for {user.email}",
        related_object_type="User",
        related_object_id=user.id,
        ip_address=ip_address,
    )
    return user


def change_user_password(user: User, current_password: str, new_password: str, ip_address: str | None = None) -> None:
    """Change password after verifying the current password."""
    if not user.check_password(current_password):
        raise ValidationError({"current_password": "Current password is incorrect."})

    validate_password(new_password, user=user)
    user.set_password(new_password)
    user.save(update_fields=["password"])

    log_audit_event(
        user=user,
        action="PASSWORD_CHANGED",
        description=f"Password changed by {user.email}",
        related_object_type="User",
        related_object_id=user.id,
        ip_address=ip_address,
    )
