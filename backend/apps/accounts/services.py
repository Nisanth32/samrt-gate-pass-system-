"""Authentication, account provisioning, and session services."""
from __future__ import annotations

from datetime import timedelta
import secrets
from typing import Any

from django.contrib.auth.hashers import check_password, make_password

from apps.accounts.constants import ROLE_HOD, ROLE_PRINCIPAL, ROLE_SECURITY, ROLE_STUDENT, STAFF_ROLES
from apps.accounts.jwt_service import decode_jwt_token, issue_token_pair
from apps.accounts.principal import MongoUser
from apps.audit.services import record_audit_event
from apps.notifications.services import EMAIL_STATUS_SENT, _attempt_email_delivery, _is_email_configured
from common.exceptions import AuthenticationFailedError, BadRequestError, PermissionDeniedError
from common.utils import hash_opaque_token, normalize_email, parse_object_id, serialize_mongo_doc, utc_now
from database.mongodb import get_collection
from database.repositories.refresh_token_repository import RefreshTokenRepository
from database.repositories.staff_repository import StaffRepository
from database.repositories.student_repository import StudentRepository
from database.repositories.user_repository import UserRepository


def _sanitize_user_doc(user_doc: dict[str, Any]) -> dict[str, Any]:
    serialized = serialize_mongo_doc(user_doc) or {}
    serialized.pop("password_hash", None)
    return serialized


def _provision_student_records(
    validated_data: dict[str, Any],
    *,
    now,
) -> tuple[dict[str, Any], dict[str, Any]]:
    user_doc = UserRepository.create_user(
        email=validated_data["email"],
        full_name=validated_data["full_name"],
        password_hash=make_password(validated_data["password"]),
        role=ROLE_STUDENT,
        now=now,
        is_active=True,
    )

    try:
        student_doc = StudentRepository.create_profile(
            user_id=user_doc["_id"],
            now=now,
            student_code=validated_data.get("student_code"),
            department=validated_data.get("department"),
            academic_year=validated_data.get("academic_year"),
            phone=validated_data.get("phone"),
            hostel_or_residence=validated_data.get("hostel_or_residence"),
            guardian_contact=validated_data.get("guardian_contact"),
            gender=validated_data.get("gender"),
            photo_url=validated_data.get("photo_url"),
        )
    except Exception:
        UserRepository.delete_by_id(user_doc["_id"])
        raise

    return user_doc, student_doc


def register_student(validated_data: dict[str, Any], *, request: Any = None) -> dict[str, Any]:
    now = utc_now()
    user_doc, student_doc = _provision_student_records(validated_data, now=now)

    tokens = issue_token_pair(user_doc, now=now)
    record_audit_event(
        actor_user_id=user_doc["_id"],
        actor_role=ROLE_STUDENT,
        action="STUDENT_REGISTERED",
        target_type="user",
        target_id=user_doc["_id"],
        metadata={
            "email": user_doc["email"],
            "department": student_doc.get("department"),
        },
        request=request,
    )

    return {
        "user": _sanitize_user_doc(user_doc),
        "student_profile": serialize_mongo_doc(student_doc),
        "tokens": tokens,
    }


def create_student_by_hod(
    actor: MongoUser,
    validated_data: dict[str, Any],
    *,
    request: Any = None,
) -> dict[str, Any]:
    if actor.role != ROLE_HOD:
        raise PermissionDeniedError("Only HOD accounts may create student accounts.")

    now = utc_now()
    user_doc, student_doc = _provision_student_records(validated_data, now=now)

    record_audit_event(
        actor_user_id=actor.id,
        actor_role=actor.role,
        action="STUDENT_CREATED_BY_HOD",
        target_type="user",
        target_id=user_doc["_id"],
        metadata={
            "email": user_doc["email"],
            "student_code": student_doc.get("student_code"),
            "department": student_doc.get("department"),
        },
        request=request,
    )

    return {
        "user": _sanitize_user_doc(user_doc),
        "student_profile": serialize_mongo_doc(student_doc),
    }


def create_staff_account(
    *,
    role: str,
    email: str,
    full_name: str,
    password: str,
    staff_code: str | None = None,
    department: str | None = None,
    designation: str | None = None,
    phone: str | None = None,
    photo_url: str | None = None,
    actor: MongoUser | None = None,
    request: Any = None,
) -> dict[str, Any]:
    if role not in STAFF_ROLES:
        raise BadRequestError(f"Invalid staff role '{role}'. Must be one of: {', '.join(STAFF_ROLES)}.")

    now = utc_now()
    user_doc = UserRepository.create_user(
        email=email,
        full_name=full_name,
        password_hash=make_password(password),
        role=role,
        now=now,
        is_active=True,
    )
    try:
        staff_doc = StaffRepository.create_profile(
            user_id=user_doc["_id"],
            role=role,
            now=now,
            staff_code=staff_code,
            department=department,
            designation=designation,
            phone=phone,
            photo_url=photo_url,
        )
    except Exception:
        UserRepository.delete_by_id(user_doc["_id"])
        raise

    record_audit_event(
        actor_user_id=actor.id if actor else user_doc["_id"],
        actor_role=actor.role if actor else role,
        action="STAFF_CREATED",
        target_type="user",
        target_id=user_doc["_id"],
        metadata={
            "email": user_doc["email"],
            "role": role,
            "department": staff_doc.get("department"),
        },
        request=request,
    )

    return {
        "user": _sanitize_user_doc(user_doc),
        "staff_profile": serialize_mongo_doc(staff_doc),
    }


def create_staff_by_admin(
    actor: MongoUser,
    validated_data: dict[str, Any],
    *,
    request: Any = None,
) -> dict[str, Any]:
    target_role = validated_data["role"]
    if target_role == ROLE_PRINCIPAL:
        raise PermissionDeniedError("Principal accounts must be provisioned via CLI.")
    if actor.role == ROLE_HOD and target_role != ROLE_SECURITY:
        raise PermissionDeniedError("HOD accounts may only create SECURITY staff accounts.")
    if actor.role not in (ROLE_HOD, ROLE_PRINCIPAL):
        raise PermissionDeniedError("Only HOD or Principal accounts may create staff accounts.")

    return create_staff_account(
        role=target_role,
        email=validated_data["email"],
        full_name=validated_data["full_name"],
        password=validated_data["password"],
        staff_code=validated_data.get("staff_code"),
        department=validated_data.get("department"),
        designation=validated_data.get("designation"),
        phone=validated_data.get("phone"),
        photo_url=validated_data.get("photo_url"),
        actor=actor,
        request=request,
    )


def login_user(validated_data: dict[str, Any], *, request: Any = None) -> dict[str, Any]:
    email = normalize_email(validated_data["email"])
    password = validated_data["password"]
    user_doc = UserRepository.find_by_email(email)

    if not user_doc or not check_password(password, user_doc.get("password_hash", "")):
        raise AuthenticationFailedError("Invalid email or password.")

    if not user_doc.get("is_active", False):
        raise AuthenticationFailedError("Account is inactive. Contact administration.", code="ACCOUNT_INACTIVE")

    now = utc_now()
    UserRepository.update_last_login(user_doc["_id"], now)
    user_doc["last_login_at"] = now
    tokens = issue_token_pair(user_doc, now=now)

    record_audit_event(
        actor_user_id=user_doc["_id"],
        actor_role=user_doc["role"],
        action="USER_LOGIN",
        target_type="user",
        target_id=user_doc["_id"],
        metadata={"role": user_doc["role"]},
        request=request,
    )

    return {
        "user": _sanitize_user_doc(user_doc),
        "tokens": tokens,
    }


def refresh_tokens(raw_refresh_token: str) -> dict[str, Any]:
    payload = decode_jwt_token(raw_refresh_token, expected_type="refresh")
    user_id = parse_object_id(payload["sub"], field_name="sub")
    jti = payload["jti"]
    now = utc_now()

    consumed = RefreshTokenRepository.consume_active_token(
        jti=jti,
        token_hash=hash_opaque_token(raw_refresh_token),
        now=now,
    )
    if not consumed:
        raise AuthenticationFailedError(
            "Refresh token is invalid, expired, or has been revoked.",
            code="REFRESH_TOKEN_REVOKED",
        )

    user_doc = UserRepository.find_by_id(user_id)
    if not user_doc or not user_doc.get("is_active", False):
        raise AuthenticationFailedError("User account is inactive or unavailable.")

    return {"tokens": issue_token_pair(user_doc, now=now)}


def logout_user(user: MongoUser, raw_refresh_token: str, *, request: Any = None) -> None:
    payload = decode_jwt_token(raw_refresh_token, expected_type="refresh")
    if payload["sub"] != user.pk:
        raise PermissionDeniedError("Cannot revoke a refresh token belonging to another account.")

    RefreshTokenRepository.revoke_by_jti(
        user_id=user.id,
        jti=payload["jti"],
        token_hash=hash_opaque_token(raw_refresh_token),
        now=utc_now(),
    )
    record_audit_event(
        actor_user_id=user.id,
        actor_role=user.role,
        action="USER_LOGOUT",
        target_type="user",
        target_id=user.id,
        metadata={},
        request=request,
    )


def change_password(
    user: MongoUser,
    *,
    current_password: str,
    new_password: str,
    request: Any = None,
) -> None:
    user_doc = UserRepository.find_by_id(user.id)
    if not user_doc or not user_doc.get("is_active", False):
        raise AuthenticationFailedError("User account is inactive or unavailable.")

    if not check_password(current_password, user_doc.get("password_hash", "")):
        raise AuthenticationFailedError("Current password is incorrect.", code="INVALID_PASSWORD")

    if current_password == new_password:
        raise BadRequestError("New password must differ from current password.")

    now = utc_now()
    UserRepository.update_password_hash(user.id, make_password(new_password), now)
    RefreshTokenRepository.revoke_all_for_user(user.id, now)

    record_audit_event(
        actor_user_id=user.id,
        actor_role=user.role,
        action="PASSWORD_CHANGED",
        target_type="user",
        target_id=user.id,
        metadata={},
        request=request,
    )


def get_current_user_details(user: MongoUser) -> dict[str, Any]:
    data: dict[str, Any] = {"user": user.to_dict()}
    if user.role == ROLE_STUDENT:
        profile = StudentRepository.find_by_user_id(user.id)
        data["profile"] = serialize_mongo_doc(profile)
    else:
        profile = StaffRepository.find_by_user_id(user.id)
        data["profile"] = serialize_mongo_doc(profile)
    return data


def update_current_user_details(user: MongoUser, full_name: str) -> dict[str, Any]:
    updated = UserRepository.update_full_name(user.id, full_name, utc_now())
    if not updated:
        raise AuthenticationFailedError("User account is unavailable.")
    refreshed_user = MongoUser(updated)
    return get_current_user_details(refreshed_user)


# ---------------------------------------------------------------------------
# Email OTP Password Reset Services
# ---------------------------------------------------------------------------


def request_password_otp(email: str, *, request: Any = None) -> dict[str, Any]:
    """Generate a 6-digit OTP and deliver it via configured SMTP email."""
    if not _is_email_configured():
        raise BadRequestError(
            "Email OTP is not configured yet. Enable EMAIL_ENABLED=True and add SMTP credentials in backend/.env.",
            code="EMAIL_NOT_CONFIGURED",
        )

    normalized = normalize_email(email)
    user_doc = UserRepository.find_by_email(normalized)
    if not user_doc or not user_doc.get("is_active", False):
        # Return uniform response to avoid email enumeration
        return {"email": normalized, "expires_in_minutes": 10, "delivery": "email"}

    otp_code = f"{secrets.randbelow(900000) + 100000}"
    now = utc_now()
    expires_at = now + timedelta(minutes=10)
    col = get_collection("password_otps")
    col.delete_many({"email": normalized})
    col.insert_one(
        {
            "email": normalized,
            "user_id": user_doc["_id"],
            "otp_hash": hash_opaque_token(otp_code),
            "expires_at": expires_at,
            "created_at": now,
            "used": False,
        }
    )

    status = _attempt_email_delivery(
        to_email=normalized,
        subject="Indra Ganesan College of Engineering - Password Reset OTP",
        body=(
            f"Hello {user_doc.get('full_name', 'User')},\n\n"
            f"Your SmartGate password reset OTP is: {otp_code}\n\n"
            f"This OTP is valid for 10 minutes. Do not share it with anyone."
        ),
    )
    if status != EMAIL_STATUS_SENT:
        raise BadRequestError(
            "Failed to send OTP email. Verify EMAIL_HOST, EMAIL_HOST_USER, and EMAIL_HOST_PASSWORD in backend/.env.",
            code="EMAIL_DELIVERY_FAILED",
        )

    record_audit_event(
        actor_user_id=user_doc["_id"],
        actor_role=user_doc["role"],
        action="PASSWORD_OTP_REQUESTED",
        target_type="user",
        target_id=user_doc["_id"],
        metadata={"delivery": "email"},
        request=request,
    )

    return {
        "email": normalized,
        "expires_in_minutes": 10,
        "delivery": "email",
    }


def verify_otp_and_reset_password(
    email: str,
    otp: str,
    new_password: str,
    *,
    request: Any = None,
) -> None:
    normalized = normalize_email(email)
    col = get_collection("password_otps")
    now = utc_now()
    otp_doc = col.find_one(
        {
            "email": normalized,
            "otp_hash": hash_opaque_token(otp.strip()),
            "used": False,
            "expires_at": {"$gt": now},
        }
    )
    if not otp_doc:
        raise BadRequestError("Invalid or expired OTP code.", code="INVALID_OTP")

    col.update_one({"_id": otp_doc["_id"]}, {"$set": {"used": True, "used_at": now}})
    user_id = otp_doc["user_id"]
    UserRepository.update_password_hash(user_id, make_password(new_password), now)
    RefreshTokenRepository.revoke_all_for_user(user_id, now)

    user_doc = UserRepository.find_by_id(user_id)
    record_audit_event(
        actor_user_id=user_id,
        actor_role=(user_doc or {}).get("role", ROLE_STUDENT),
        action="PASSWORD_RESET_BY_OTP",
        target_type="user",
        target_id=user_id,
        metadata={},
        request=request,
    )
