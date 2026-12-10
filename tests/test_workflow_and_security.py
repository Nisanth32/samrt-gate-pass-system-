"""End-to-end tests for gate pass workflow, approvals, QR security, exit/return, notifications, and audit."""
from __future__ import annotations

from datetime import timedelta
from unittest.mock import MagicMock

from bson import ObjectId

from apps.accounts.constants import ROLE_HOD, ROLE_PRINCIPAL, ROLE_SECURITY
from apps.accounts.services import create_staff_account
from common.utils import utc_now
from database.indexes import COLLECTION_GATE_PASSES


def _setup_actors(api_client):
    create_staff_account(
        role=ROLE_HOD,
        email="hod@college.edu",
        full_name="HOD User",
        password="Password123",
        department="CSE",
    )
    create_staff_account(
        role=ROLE_PRINCIPAL,
        email="principal@college.edu",
        full_name="Principal User",
        password="Password123",
    )
    create_staff_account(
        role=ROLE_SECURITY,
        email="security@college.edu",
        full_name="Security Officer",
        password="Password123",
    )

    def _login(email):
        api_client.credentials()
        return api_client.post(
            "/api/v1/auth/login/",
            {"email": email, "password": "Password123"},
            format="json",
        ).json()["data"]

    hod_token = _login("hod@college.edu")["tokens"]["access_token"]
    principal_token = _login("principal@college.edu")["tokens"]["access_token"]
    security_token = _login("security@college.edu")["tokens"]["access_token"]

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {hod_token}")
    api_client.post(
        "/api/v1/students/",
        {
            "email": "student1@college.edu",
            "password": "Password123",
            "full_name": "Student One",
            "student_code": "S001",
            "department": "CSE",
        },
        format="json",
    )
    api_client.post(
        "/api/v1/students/",
        {
            "email": "student2@college.edu",
            "password": "Password123",
            "full_name": "Student Two",
            "student_code": "S002",
            "department": "ECE",
        },
        format="json",
    )

    s1 = _login("student1@college.edu")
    s2 = _login("student2@college.edu")

    return {
        "s1_token": s1["tokens"]["access_token"],
        "s1_id": s1["user"]["id"],
        "s2_token": s2["tokens"]["access_token"],
        "hod_token": hod_token,
        "principal_token": principal_token,
        "security_token": security_token,
    }


def _create_application(api_client, token, *, offset_start_minutes=5, duration_hours=4):
    now = utc_now()
    dep = (now + timedelta(minutes=offset_start_minutes)).isoformat().replace("+00:00", "Z")
    ret = (now + timedelta(hours=duration_hours)).isoformat().replace("+00:00", "Z")
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return api_client.post(
        "/api/v1/gate-passes/",
        {
            "reason": "Medical appointment at city clinic",
            "destination": "City Clinic",
            "category": "MEDICAL",
            "departure_time": dep,
            "expected_return_time": ret,
        },
        format="json",
    )


def test_full_happy_path_approvals_qr_security_exit_return_and_audit(api_client, mock_mongo_db):
    actors = _setup_actors(api_client)

    # 1. Student submits application
    create_resp = _create_application(api_client, actors["s1_token"])
    assert create_resp.status_code == 201
    app_data = create_resp.json()["data"]
    pass_id = app_data["id"]
    assert app_data["status"] == "PENDING_HOD"
    assert app_data["pass_state"] == "NOT_ISSUED"
    assert app_data["pass_code"] is None
    assert "pass_nonce" not in app_data
    assert "pass_token_hash" not in app_data

    # QR is unavailable before Principal approval
    qr_early = api_client.get(f"/api/v1/passes/{pass_id}/qr/")
    assert qr_early.status_code == 409

    # Principal cannot approve before HOD
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['principal_token']}")
    premature = api_client.post(f"/api/v1/approvals/principal/{pass_id}/approve/", {}, format="json")
    assert premature.status_code == 409

    # 2. HOD approves -> PENDING_PRINCIPAL (still no pass issued!)
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['hod_token']}")
    queue_hod = api_client.get("/api/v1/approvals/hod/pending/")
    assert queue_hod.status_code == 200
    assert queue_hod.json()["data"]["pagination"]["total"] == 1

    hod_ok = api_client.post(
        f"/api/v1/approvals/hod/{pass_id}/approve/",
        {"comment": "Approved by CSE HOD"},
        format="json",
    )
    assert hod_ok.status_code == 200
    assert hod_ok.json()["data"]["status"] == "PENDING_PRINCIPAL"
    assert hod_ok.json()["data"]["pass_code"] is None

    # 3. Principal approves -> APPROVED + pass activated
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['principal_token']}")
    prin_ok = api_client.post(
        f"/api/v1/approvals/principal/{pass_id}/approve/",
        {"comment": "Final approval"},
        format="json",
    )
    assert prin_ok.status_code == 200
    issued = prin_ok.json()["data"]
    assert issued["status"] == "APPROVED"
    assert issued["pass_state"] == "ACTIVE"
    assert issued["pass_code"].startswith("GP-")
    assert "pass_nonce" not in issued
    assert "pass_token_hash" not in issued

    # Student cannot cancel an already-approved pass
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['s1_token']}")
    cancel_after = api_client.post(f"/api/v1/gate-passes/{pass_id}/cancel/", {}, format="json")
    assert cancel_after.status_code == 409

    # 4. Student retrieves QR PNG and JSON token
    qr_png = api_client.get(f"/api/v1/passes/{pass_id}/qr/")
    assert qr_png.status_code == 200
    assert qr_png["Content-Type"] == "image/png"
    assert qr_png.content[:4] == b"\x89PNG"

    qr_json = api_client.get(f"/api/v1/passes/{pass_id}/qr/?output=json")
    assert qr_json.status_code == 200
    qr_token = qr_json.json()["data"]["qr_token"]
    assert len(qr_token) >= 32

    # Raw QR token is NOT stored in MongoDB
    raw_db_doc = mock_mongo_db[COLLECTION_GATE_PASSES].find_one({"_id": ObjectId(pass_id)})
    assert raw_db_doc["pass_token_hash"] != qr_token

    # 5. Security verifies, records exit, blocks duplicate exit, records return, blocks duplicate return
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['security_token']}")
    verify_resp = api_client.post(
        "/api/v1/security/verify/",
        {"qr_token": qr_token, "gate_name": "Main Gate"},
        format="json",
    )
    assert verify_resp.status_code == 200
    verify_data = verify_resp.json()["data"]
    assert verify_data["valid"] is True
    assert verify_data["pass"]["allowed_next_action"] == "EXIT"
    assert "password_hash" not in verify_data["pass"]

    # Return before exit is blocked
    early_return = api_client.post(
        "/api/v1/security/return/",
        {"qr_token": qr_token},
        format="json",
    )
    assert early_return.status_code == 409

    # Record EXIT
    exit_resp = api_client.post(
        "/api/v1/security/exit/",
        {"qr_token": qr_token, "gate_name": "Main Gate"},
        format="json",
    )
    assert exit_resp.status_code == 200
    assert exit_resp.json()["data"]["pass"]["pass_state"] == "EXITED"

    # Duplicate EXIT prevented
    dup_exit = api_client.post(
        "/api/v1/security/exit/",
        {"qr_token": qr_token},
        format="json",
    )
    assert dup_exit.status_code == 409

    # Record RETURN
    ret_resp = api_client.post(
        "/api/v1/security/return/",
        {"qr_token": qr_token, "gate_name": "Main Gate"},
        format="json",
    )
    assert ret_resp.status_code == 200
    assert ret_resp.json()["data"]["pass"]["pass_state"] == "COMPLETED"

    # Duplicate RETURN and post-completion verify prevented
    dup_ret = api_client.post("/api/v1/security/return/", {"qr_token": qr_token}, format="json")
    assert dup_ret.status_code == 409
    post_verify = api_client.post("/api/v1/security/verify/", {"qr_token": qr_token}, format="json")
    assert post_verify.status_code == 409

    # 6. Audit logs accessible to HOD/Principal, blocked for Student and Security
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['s1_token']}")
    assert api_client.get("/api/v1/audit/logs/").status_code == 403

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['security_token']}")
    assert api_client.get("/api/v1/audit/logs/").status_code == 403

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['principal_token']}")
    audit_resp = api_client.get("/api/v1/audit/logs/")
    assert audit_resp.status_code == 200
    actions = {item["action"] for item in audit_resp.json()["data"]["items"]}
    assert {
        "APPLICATION_SUBMITTED",
        "HOD_APPROVED",
        "PRINCIPAL_APPROVED",
        "PASS_ACTIVATED",
        "SECURITY_VERIFY",
        "GATE_EXIT_RECORDED",
        "GATE_RETURN_RECORDED",
    }.issubset(actions)


def test_cross_student_isolation_and_role_permissions(api_client):
    actors = _setup_actors(api_client)
    create_resp = _create_application(api_client, actors["s1_token"])
    pass_id = create_resp.json()["data"]["id"]

    # Student 2 cannot see Student 1's list or detail or cancel
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['s2_token']}")
    list_s2 = api_client.get("/api/v1/gate-passes/")
    assert list_s2.status_code == 200
    assert list_s2.json()["data"]["pagination"]["total"] == 0
    assert api_client.get(f"/api/v1/gate-passes/{pass_id}/").status_code == 403
    assert api_client.post(f"/api/v1/gate-passes/{pass_id}/cancel/", {}, format="json").status_code == 403
    assert api_client.get(f"/api/v1/passes/{pass_id}/qr/").status_code == 403

    # Security cannot approve applications
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['security_token']}")
    assert api_client.post(f"/api/v1/approvals/hod/{pass_id}/approve/", {}, format="json").status_code == 403
    assert api_client.post(f"/api/v1/approvals/principal/{pass_id}/approve/", {}, format="json").status_code == 403

    # Student cannot verify passes
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['s1_token']}")
    assert api_client.post("/api/v1/security/verify/", {"pass_code": "GP-FAKE"}, format="json").status_code == 403


def test_rejection_cancellation_and_invalid_or_expired_qr_behavior(api_client, mock_mongo_db):
    actors = _setup_actors(api_client)

    # Rejection ends workflow
    r1 = _create_application(api_client, actors["s1_token"]).json()["data"]["id"]
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['hod_token']}")
    rej = api_client.post(
        f"/api/v1/approvals/hod/{r1}/reject/",
        {"reason": "Insufficient details"},
        format="json",
    )
    assert rej.status_code == 200
    assert rej.json()["data"]["status"] == "REJECTED"

    # Principal cannot approve a rejected application
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['principal_token']}")
    assert api_client.post(f"/api/v1/approvals/principal/{r1}/approve/", {}, format="json").status_code == 409

    # Pending cancellation works
    r2 = _create_application(api_client, actors["s1_token"]).json()["data"]["id"]
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['s1_token']}")
    cancel_ok = api_client.post(
        f"/api/v1/gate-passes/{r2}/cancel/",
        {"reason": "Plans changed"},
        format="json",
    )
    assert cancel_ok.status_code == 200
    assert cancel_ok.json()["data"]["status"] == "CANCELLED"

    # Invalid QR token fails with 404
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['security_token']}")
    assert api_client.post(
        "/api/v1/security/verify/",
        {"qr_token": "totally-invalid-token"},
        format="json",
    ).status_code == 404

    # Expired pass cannot be verified or exited
    r3 = _create_application(api_client, actors["s1_token"]).json()["data"]["id"]
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['hod_token']}")
    api_client.post(f"/api/v1/approvals/hod/{r3}/approve/", {}, format="json")
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['principal_token']}")
    api_client.post(f"/api/v1/approvals/principal/{r3}/approve/", {}, format="json")

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['s1_token']}")
    qr_token = api_client.get(f"/api/v1/passes/{r3}/qr/?output=json").json()["data"]["qr_token"]

    # Force expiry into the past in DB
    past = utc_now() - timedelta(minutes=10)
    mock_mongo_db[COLLECTION_GATE_PASSES].update_one(
        {"_id": ObjectId(r3)},
        {"$set": {"expires_at": past, "expected_return_time": past}},
    )

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['security_token']}")
    exp_verify = api_client.post("/api/v1/security/verify/", {"qr_token": qr_token}, format="json")
    assert exp_verify.status_code == 409

    exp_doc = mock_mongo_db[COLLECTION_GATE_PASSES].find_one({"_id": ObjectId(r3)})
    assert exp_doc["status"] == "EXPIRED"
    assert exp_doc["pass_state"] == "EXPIRED"


def test_self_approval_is_blocked(api_client, mock_mongo_db):
    actors = _setup_actors(api_client)
    create_resp = _create_application(api_client, actors["s1_token"])
    pass_id = create_resp.json()["data"]["id"]

    # Even if a doc somehow shared student_user_id with HOD, HOD cannot decide it
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['hod_token']}")
    hod_me = api_client.get("/api/v1/auth/me/").json()["data"]["user"]["id"]
    mock_mongo_db[COLLECTION_GATE_PASSES].update_one(
        {"_id": ObjectId(pass_id)},
        {"$set": {"student_user_id": ObjectId(hod_me)}},
    )
    self_approve = api_client.post(f"/api/v1/approvals/hod/{pass_id}/approve/", {}, format="json")
    assert self_approve.status_code == 403


def test_notifications_in_app_and_optional_email_behavior(api_client, monkeypatch):
    from django.conf import settings as django_settings

    actors = _setup_actors(api_client)

    # Default SMTP_EMAIL_ENABLED=False -> in-app notifications created with SKIPPED_NOT_CONFIGURED
    _create_application(api_client, actors["s1_token"])
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['s1_token']}")
    notif_resp = api_client.get("/api/v1/notifications/")
    assert notif_resp.status_code == 200
    items = notif_resp.json()["data"]["items"]
    assert len(items) >= 1
    assert items[0]["email_status"] == "SKIPPED_NOT_CONFIGURED"

    notif_id = items[0]["id"]
    # Student 2 cannot mark Student 1's notification read
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['s2_token']}")
    assert api_client.post(f"/api/v1/notifications/{notif_id}/read/").status_code == 403

    # Owner marks notification read
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {actors['s1_token']}")
    mark_resp = api_client.post(f"/api/v1/notifications/{notif_id}/read/")
    assert mark_resp.status_code == 200
    assert mark_resp.json()["data"]["is_read"] is True

    # When email is configured and SMTP succeeds -> SENT
    monkeypatch.setattr(django_settings, "SMTP_EMAIL_ENABLED", True)
    monkeypatch.setattr(django_settings, "SMTP_EMAIL_HOST", "smtp.example.com")
    monkeypatch.setattr(django_settings, "SMTP_EMAIL_HOST_USER", "user@example.com")
    monkeypatch.setattr(django_settings, "SMTP_EMAIL_HOST_PASSWORD", "app-password")
    monkeypatch.setattr(django_settings, "SMTP_DEFAULT_FROM_EMAIL", "noreply@college.edu")

    mock_smtp = MagicMock()
    monkeypatch.setattr("apps.notifications.services.smtplib.SMTP", mock_smtp)
    _create_application(api_client, actors["s1_token"])
    latest = api_client.get("/api/v1/notifications/").json()["data"]["items"][0]
    assert latest["email_status"] == "SENT"
