"""Tests for email authentication, JWT rotation, HttpOnly cookies, password reset, and role permissions."""
import re
from django.core import mail
from django.urls import reverse
from rest_framework import status

from accounts.models import AuditLog, User


def test_email_login_success_and_httponly_cookie(api_client, student_user_and_profile):
    user, profile = student_user_and_profile
    res = api_client.post(
        reverse("auth-login"),
        {"email": user.email, "password": "StudentPassword!123"},
        format="json",
    )
    assert res.status_code == status.HTTP_200_OK
    assert "access" in res.data
    assert "refresh" not in res.data
    assert res.data["user"]["email"] == user.email
    assert res.data["user"]["role"] == User.Role.STUDENT
    assert res.data["user"]["student_profile"]["register_number"] == profile.register_number
    assert "refresh_token" in res.cookies
    assert res.cookies["refresh_token"]["httponly"] is True
    assert AuditLog.objects.filter(user=user, action="LOGIN_SUCCESS").exists()


def test_login_invalid_password(api_client, student_user_and_profile):
    user, _ = student_user_and_profile
    res = api_client.post(
        reverse("auth-login"),
        {"email": user.email, "password": "WrongPassword!"},
        format="json",
    )
    assert res.status_code == status.HTTP_401_UNAUTHORIZED
    assert AuditLog.objects.filter(user=user, action="LOGIN_FAILED").exists()


def test_inactive_user_cannot_login(api_client, student_user_and_profile):
    user, _ = student_user_and_profile
    user.is_active = False
    user.save(update_fields=["is_active"])

    res = api_client.post(
        reverse("auth-login"),
        {"email": user.email, "password": "StudentPassword!123"},
        format="json",
    )
    assert res.status_code == status.HTTP_401_UNAUTHORIZED


def test_jwt_refresh_rotation_and_logout_revocation(api_client, hod_user):
    login_res = api_client.post(
        reverse("auth-login"),
        {"email": hod_user.email, "password": "HodStrongPassword!123"},
        format="json",
    )
    assert login_res.status_code == status.HTTP_200_OK
    first_refresh_cookie = login_res.cookies["refresh_token"].value

    refresh_res = api_client.post(reverse("auth-token-refresh"), {}, format="json")
    assert refresh_res.status_code == status.HTTP_200_OK
    assert "access" in refresh_res.data
    rotated_refresh_cookie = refresh_res.cookies["refresh_token"].value
    assert rotated_refresh_cookie != first_refresh_cookie

    # Reusing the old blacklisted refresh token must fail
    api_client.cookies["refresh_token"] = first_refresh_cookie
    replay_res = api_client.post(reverse("auth-token-refresh"), {}, format="json")
    assert replay_res.status_code == status.HTTP_401_UNAUTHORIZED

    # Restore valid cookie, authenticate, and logout
    api_client.cookies["refresh_token"] = rotated_refresh_cookie
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh_res.data['access']}")
    logout_res = api_client.post(reverse("auth-logout"), {}, format="json")
    assert logout_res.status_code == status.HTTP_200_OK

    # Refresh after logout must fail
    api_client.cookies["refresh_token"] = rotated_refresh_cookie
    post_logout_refresh = api_client.post(reverse("auth-token-refresh"), {}, format="json")
    assert post_logout_refresh.status_code == status.HTTP_401_UNAUTHORIZED


def test_change_password_and_forgot_reset_password(api_client, student_user_and_profile):
    user, _ = student_user_and_profile
    api_client.force_authenticate(user=user)

    res = api_client.post(
        reverse("auth-change-password"),
        {
            "current_password": "StudentPassword!123",
            "new_password": "NewStrongPassword!456",
            "confirm_password": "NewStrongPassword!456",
        },
        format="json",
    )
    assert res.status_code == status.HTTP_200_OK
    user.refresh_from_db()
    assert user.check_password("NewStrongPassword!456")

    # Forgot + Reset password flow via email
    api_client.force_authenticate(user=None)
    mail.outbox.clear()
    forgot_res = api_client.post(
        reverse("auth-forgot-password"),
        {"email": user.email},
        format="json",
    )
    assert forgot_res.status_code == status.HTTP_200_OK
    assert len(mail.outbox) == 1

    match = re.search(r"uid=([^,\s&]+).*?token=([^\s]+)", mail.outbox[0].body, re.DOTALL)
    assert match is not None
    uid, token = match.group(1), match.group(2)

    reset_res = api_client.post(
        reverse("auth-reset-password"),
        {
            "uid": uid,
            "token": token,
            "new_password": "FinalResetPassword!789",
            "confirm_password": "FinalResetPassword!789",
        },
        format="json",
    )
    assert reset_res.status_code == status.HTTP_200_OK
    user.refresh_from_db()
    assert user.check_password("FinalResetPassword!789")


def test_role_restrictions_across_all_modules(
    api_client,
    student_user_and_profile,
    hod_user,
    security_user,
):
    student_user, _ = student_user_and_profile

    # Unauthenticated access blocked
    assert api_client.get(reverse("student-dashboard")).status_code == status.HTTP_401_UNAUTHORIZED
    assert api_client.get(reverse("hod-dashboard")).status_code == status.HTTP_401_UNAUTHORIZED
    assert api_client.get(reverse("security-dashboard")).status_code == status.HTTP_401_UNAUTHORIZED

    # Student blocked from HOD and Security endpoints
    api_client.force_authenticate(user=student_user)
    assert api_client.get(reverse("hod-dashboard")).status_code == status.HTTP_403_FORBIDDEN
    assert api_client.get(reverse("hod-student-list-create")).status_code == status.HTTP_403_FORBIDDEN
    assert api_client.get(reverse("security-dashboard")).status_code == status.HTTP_403_FORBIDDEN
    assert api_client.post(reverse("security-scan-out"), {"token": "abc"}, format="json").status_code == status.HTTP_403_FORBIDDEN

    # Security blocked from HOD approvals and Student endpoints
    api_client.force_authenticate(user=security_user)
    assert api_client.get(reverse("hod-dashboard")).status_code == status.HTTP_403_FORBIDDEN
    assert api_client.post(reverse("hod-approve-application", args=[1]), {}, format="json").status_code == status.HTTP_403_FORBIDDEN
    assert api_client.post(reverse("hod-reject-application", args=[1]), {"rejection_reason": "no"}, format="json").status_code == status.HTTP_403_FORBIDDEN
    assert api_client.get(reverse("student-dashboard")).status_code == status.HTTP_403_FORBIDDEN

    # HOD blocked from Student & Security QR scanning endpoints
    api_client.force_authenticate(user=hod_user)
    assert api_client.get(reverse("student-dashboard")).status_code == status.HTTP_403_FORBIDDEN
    assert api_client.get(reverse("security-dashboard")).status_code == status.HTTP_403_FORBIDDEN
    assert api_client.post(reverse("security-scan-out"), {"token": "abc"}, format="json").status_code == status.HTTP_403_FORBIDDEN
