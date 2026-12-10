"""Tests for authentication, password hashing, JWT lifecycle, inactive users, and profiles."""
from __future__ import annotations

from bson import ObjectId

from apps.accounts.constants import ROLE_HOD, ROLE_PRINCIPAL, ROLE_SECURITY, ROLE_STUDENT
from apps.accounts.services import create_staff_account
from database.indexes import COLLECTION_USERS


def _create_hod_and_token(api_client, email="hod.seed@college.edu", department="CSE"):
    create_staff_account(
        role=ROLE_HOD,
        email=email,
        full_name="Dr. HOD",
        password="HodPassword123",
        department=department,
    )
    login = api_client.post(
        "/api/v1/auth/login/",
        {"email": email, "password": "HodPassword123"},
        format="json",
    )
    return login.json()["data"]["tokens"]["access_token"]


def _create_student_via_hod(
    api_client,
    hod_token: str,
    email="alice@college.edu",
    student_code="STU-001",
    **extra,
):
    payload = {
        "email": email,
        "password": "Password123",
        "full_name": "Alice Student",
        "student_code": student_code,
        "department": "CSE",
        "academic_year": "3",
        **extra,
    }
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {hod_token}")
    resp = api_client.post("/api/v1/students/", payload, format="json")
    api_client.credentials()
    return resp


def _login_user(api_client, email="alice@college.edu", password="Password123"):
    api_client.credentials()
    return api_client.post(
        "/api/v1/auth/login/",
        {"email": email, "password": password},
        format="json",
    )


def test_public_registration_disabled_by_default_and_hod_creation_hashes_password(api_client, mock_mongo_db):
    public_resp = api_client.post(
        "/api/v1/auth/register/",
        {
            "email": "blocked@college.edu",
            "password": "Password123",
            "full_name": "Blocked Student",
        },
        format="json",
    )
    assert public_resp.status_code == 403

    hod_token = _create_hod_and_token(api_client)
    resp = _create_student_via_hod(api_client, hod_token, role="PRINCIPAL", is_active=False)
    assert resp.status_code == 201
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["user"]["role"] == ROLE_STUDENT
    assert body["data"]["user"]["is_active"] is True
    assert "password_hash" not in body["data"]["user"]

    stored = mock_mongo_db[COLLECTION_USERS].find_one({"email": "alice@college.edu"})
    assert stored is not None
    assert stored["password_hash"] != "Password123"
    assert stored["password_hash"].startswith("pbkdf2_sha256$")
    assert stored["role"] == ROLE_STUDENT


def test_duplicate_email_returns_conflict(api_client):
    hod_token = _create_hod_and_token(api_client)
    first = _create_student_via_hod(api_client, hod_token, email="Dup@College.edu", student_code="STU-10")
    assert first.status_code == 201

    second = _create_student_via_hod(api_client, hod_token, email="dup@college.edu", student_code="STU-11")
    assert second.status_code == 409
    assert second.json()["success"] is False


def test_login_refresh_rotation_logout_and_password_change(api_client):
    hod_token = _create_hod_and_token(api_client)
    reg = _create_student_via_hod(api_client, hod_token)
    assert reg.status_code == 201

    login = _login_user(api_client, email="ALICE@college.edu", password="Password123")
    assert login.status_code == 200
    tokens = login.json()["data"]["tokens"]
    access = tokens["access_token"]
    refresh = tokens["refresh_token"]

    # Refresh rotates token and revokes previous refresh token
    refreshed = api_client.post(
        "/api/v1/auth/refresh/",
        {"refresh_token": refresh},
        format="json",
    )
    assert refreshed.status_code == 200
    new_refresh = refreshed.json()["data"]["tokens"]["refresh_token"]
    assert new_refresh != refresh

    # Replaying old refresh token fails
    replay = api_client.post(
        "/api/v1/auth/refresh/",
        {"refresh_token": refresh},
        format="json",
    )
    assert replay.status_code == 401

    # Logout revokes current refresh token
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    logout_resp = api_client.post(
        "/api/v1/auth/logout/",
        {"refresh_token": new_refresh},
        format="json",
    )
    assert logout_resp.status_code == 200

    after_logout = api_client.post(
        "/api/v1/auth/refresh/",
        {"refresh_token": new_refresh},
        format="json",
    )
    assert after_logout.status_code == 401

    # Change password revokes all active refresh tokens
    login2 = _login_user(api_client, email="alice@college.edu", password="Password123")
    tokens2 = login2.json()["data"]["tokens"]
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens2['access_token']}")
    cp = api_client.post(
        "/api/v1/auth/change-password/",
        {"current_password": "Password123", "new_password": "NewPassword456"},
        format="json",
    )
    assert cp.status_code == 200

    stale_refresh = api_client.post(
        "/api/v1/auth/refresh/",
        {"refresh_token": tokens2["refresh_token"]},
        format="json",
    )
    assert stale_refresh.status_code == 401


def test_inactive_user_cannot_login_or_use_existing_jwt(api_client, mock_mongo_db):
    hod_token = _create_hod_and_token(api_client)
    reg = _create_student_via_hod(api_client, hod_token)
    user_id = ObjectId(reg.json()["data"]["user"]["id"])
    login_data = _login_user(api_client).json()["data"]
    access_token = login_data["tokens"]["access_token"]

    mock_mongo_db[COLLECTION_USERS].update_one(
        {"_id": user_id},
        {"$set": {"is_active": False}},
    )

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")
    me_resp = api_client.get("/api/v1/auth/me/")
    assert me_resp.status_code == 401

    login_resp = _login_user(api_client)
    assert login_resp.status_code == 401


def test_student_and_staff_profiles_and_role_boundaries(api_client):
    hod_access = _create_hod_and_token(api_client, email="hod@college.edu")
    reg = _create_student_via_hod(api_client, hod_access)
    assert reg.status_code == 201
    student_access = _login_user(api_client).json()["data"]["tokens"]["access_token"]

    # Student can access student profile, not staff profile
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {student_access}")
    assert api_client.get("/api/v1/students/profile/").status_code == 200
    assert api_client.get("/api/v1/staff/profile/").status_code == 403

    patch_student = api_client.patch(
        "/api/v1/students/profile/",
        {"hostel_or_residence": "Block A"},
        format="json",
    )
    assert patch_student.status_code == 200
    assert patch_student.json()["data"]["student_profile"]["hostel_or_residence"] == "Block A"

    # HOD can access staff profile, not student profile
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {hod_access}")
    assert api_client.get("/api/v1/staff/profile/").status_code == 200
    assert api_client.get("/api/v1/students/profile/").status_code == 403


def test_multiple_students_can_be_created_without_student_code(api_client):
    hod_token = _create_hod_and_token(api_client)
    r1 = _create_student_via_hod(api_client, hod_token, email="nocode1@college.edu", student_code=None)
    r2 = _create_student_via_hod(api_client, hod_token, email="nocode2@college.edu", student_code="")
    assert r1.status_code == 201
    assert r2.status_code == 201


def test_hod_creates_student_and_hod_or_principal_creates_staff(api_client):
    create_staff_account(
        role=ROLE_HOD,
        email="hod.admin@college.edu",
        full_name="HOD Admin",
        password="Password123",
        department="CSE",
    )
    create_staff_account(
        role=ROLE_PRINCIPAL,
        email="principal.admin@college.edu",
        full_name="Principal Admin",
        password="Password123",
    )

    hod_token = api_client.post(
        "/api/v1/auth/login/",
        {"email": "hod.admin@college.edu", "password": "Password123"},
        format="json",
    ).json()["data"]["tokens"]["access_token"]
    principal_token = api_client.post(
        "/api/v1/auth/login/",
        {"email": "principal.admin@college.edu", "password": "Password123"},
        format="json",
    ).json()["data"]["tokens"]["access_token"]

    # Public self-registration is disabled by default -> returns 403
    pub_blocked = api_client.post(
        "/api/v1/auth/register/",
        {
            "email": "blocked@college.edu",
            "password": "Password123",
            "full_name": "Blocked Student",
            "student_code": "STU-BLK",
        },
        format="json",
    )
    assert pub_blocked.status_code == 403

    # Principal cannot create student directly (HOD only), HOD succeeds
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {principal_token}")
    assert api_client.post(
        "/api/v1/students/",
        {
            "email": "hod.created@college.edu",
            "password": "Password123",
            "full_name": "Created Student",
            "student_code": "CSE2026001",
            "department": "CSE",
        },
        format="json",
    ).status_code == 403

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {hod_token}")
    created_stu = api_client.post(
        "/api/v1/students/",
        {
            "email": "hod.created@college.edu",
            "password": "Password123",
            "full_name": "Created Student",
            "student_code": "CSE2026001",
            "department": "CSE",
        },
        format="json",
    )
    assert created_stu.status_code == 201
    assert created_stu.json()["data"]["student_profile"]["student_code"] == "CSE2026001"

    # HOD can create SECURITY staff, cannot create HOD or PRINCIPAL
    sec_by_hod = api_client.post(
        "/api/v1/staff/",
        {
            "email": "sec.new@college.edu",
            "password": "Password123",
            "full_name": "Gate Security",
            "role": ROLE_SECURITY,
        },
        format="json",
    )
    assert sec_by_hod.status_code == 201
    assert api_client.post(
        "/api/v1/staff/",
        {
            "email": "hod.dup@college.edu",
            "password": "Password123",
            "full_name": "Another HOD",
            "role": ROLE_HOD,
        },
        format="json",
    ).status_code == 403

    # Principal can create HOD and SECURITY, cannot create PRINCIPAL over API
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {principal_token}")
    hod_by_prin = api_client.post(
        "/api/v1/staff/",
        {
            "email": "hod.ece@college.edu",
            "password": "Password123",
            "full_name": "ECE HOD",
            "role": ROLE_HOD,
            "department": "ECE",
        },
        format="json",
    )
    assert hod_by_prin.status_code == 201
    assert api_client.post(
        "/api/v1/staff/",
        {
            "email": "prin.new@college.edu",
            "password": "Password123",
            "full_name": "Second Principal",
            "role": ROLE_PRINCIPAL,
        },
        format="json",
    ).status_code == 403

    # Student created by HOD can log in and Security cannot access /api/v1/students/ or /api/v1/staff/
    api_client.credentials()
    stu_login = api_client.post(
        "/api/v1/auth/login/",
        {"email": "hod.created@college.edu", "password": "Password123"},
        format="json",
    )
    assert stu_login.status_code == 200
    sec_login = api_client.post(
        "/api/v1/auth/login/",
        {"email": "sec.new@college.edu", "password": "Password123"},
        format="json",
    )
    assert sec_login.status_code == 200
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {sec_login.json()['data']['tokens']['access_token']}")
    assert api_client.get("/api/v1/students/").status_code == 403
    assert api_client.get("/api/v1/staff/").status_code == 403
