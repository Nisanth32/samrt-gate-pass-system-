"""Tests for QR security, OUT/IN scanning, single-use, concurrency, manual return, and late return."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from unittest.mock import patch

import pytest
from django.core import mail
from django.db import close_old_connections
from django.urls import reverse
from django.utils import timezone
from rest_framework import status

from gatepasses.models import GatePassApplication
from gatepasses.services import approve_application
from qrpasses.models import QRPass
from security.models import GateExitRecord, GateReturnRecord
from security.services import scan_out_qr


def _create_approved_app_with_known_tokens(profile, hod_user, departure_date, dep_time, ret_time=None):
    """Create approved application using deterministic tokens in place of secrets.token_urlsafe."""
    app = GatePassApplication.objects.create(
        application_number=f"SGP-QR-{timezone.now().microsecond}",
        student=profile,
        reason="Official work",
        departure_date=departure_date,
        departure_time=dep_time,
        expected_return_time=ret_time,
    )
    out_raw = f"raw-out-{app.id}-secret"
    in_raw = f"raw-in-{app.id}-secret" if ret_time is not None else None
    tokens = [out_raw] + ([in_raw] if in_raw else [])

    with patch("qrpasses.services.secrets.token_urlsafe", side_effect=tokens):
        approve_application(app.id, hod_user)

    return app, out_raw, in_raw


def test_scenario_a_full_out_and_in_qr_flow(
    api_client,
    hod_user,
    security_user,
    student_user_and_profile,
    future_date,
):
    student_user, profile = student_user_and_profile
    app, out_raw, in_raw = _create_approved_app_with_known_tokens(
        profile, hod_user, future_date, "09:00:00", "18:00:00"
    )

    # Student can see active QR passes with generated PNG data URIs
    api_client.force_authenticate(user=student_user)
    qr_list_res = api_client.get(reverse("student-qr-pass-list"))
    assert qr_list_res.status_code == status.HTTP_200_OK
    assert qr_list_res.data["count"] == 2
    assert qr_list_res.data["results"][0]["qr_image"].startswith("data:image/png;base64,")

    # Cannot scan IN QR before OUT exit
    api_client.force_authenticate(user=security_user)
    early_in = api_client.post(reverse("security-scan-in"), {"token": in_raw}, format="json")
    assert early_in.status_code == status.HTTP_400_BAD_REQUEST

    # Cannot scan IN QR at scan-out endpoint
    wrong_type = api_client.post(reverse("security-scan-out"), {"token": in_raw}, format="json")
    assert wrong_type.status_code == status.HTTP_400_BAD_REQUEST

    # Scan OUT QR
    mail.outbox.clear()
    out_res = api_client.post(reverse("security-scan-out"), {"token": out_raw}, format="json")
    assert out_res.status_code == status.HTTP_200_OK
    assert out_res.data["gate_status"] == "OUTSIDE"
    assert GateExitRecord.objects.filter(application=app).exists()

    # Duplicate OUT QR scan must fail
    dup_out = api_client.post(reverse("security-scan-out"), {"token": out_raw}, format="json")
    assert dup_out.status_code == status.HTTP_400_BAD_REQUEST

    # Student appears in outside list
    outside_res = api_client.get(reverse("security-students-outside"))
    assert outside_res.status_code == status.HTTP_200_OK
    assert outside_res.data["count"] == 1
    assert outside_res.data["results"][0]["application_number"] == app.application_number

    # Scan IN QR
    in_res = api_client.post(reverse("security-scan-in"), {"token": in_raw}, format="json")
    assert in_res.status_code == status.HTTP_200_OK
    assert in_res.data["gate_status"] == "RETURNED"
    assert in_res.data["record"]["return_method"] == GateReturnRecord.ReturnMethod.IN_QR
    assert in_res.data["record"]["is_late"] is False

    app.refresh_from_db()
    assert app.status == GatePassApplication.Status.COMPLETED

    # Duplicate IN QR scan must fail
    dup_in = api_client.post(reverse("security-scan-in"), {"token": in_raw}, format="json")
    assert dup_in.status_code == status.HTTP_400_BAD_REQUEST


def test_scenario_b_manual_return_and_bypass_prevention(
    api_client,
    hod_user,
    security_user,
    student_user_and_profile,
    future_date,
):
    _, profile = student_user_and_profile
    app, out_raw, _ = _create_approved_app_with_known_tokens(
        profile, hod_user, future_date, "10:00:00", None
    )

    api_client.force_authenticate(user=security_user)

    # Cannot record manual return before OUT scan
    premature_manual = api_client.post(
        reverse("security-manual-return"),
        {"application_id": app.id},
        format="json",
    )
    assert premature_manual.status_code == status.HTTP_400_BAD_REQUEST

    # Scan OUT QR
    out_res = api_client.post(reverse("security-scan-out"), {"token": out_raw}, format="json")
    assert out_res.status_code == status.HTTP_200_OK

    # Record manual return
    manual_res = api_client.post(
        reverse("security-manual-return"),
        {"application_id": app.id},
        format="json",
    )
    assert manual_res.status_code == status.HTTP_200_OK
    assert manual_res.data["record"]["return_method"] == GateReturnRecord.ReturnMethod.MANUAL

    app.refresh_from_db()
    assert app.status == GatePassApplication.Status.COMPLETED


def test_late_return_in_qr_accepted_and_marked_late(
    api_client,
    hod_user,
    security_user,
    student_user_and_profile,
):
    _, profile = student_user_and_profile
    today_ist = timezone.localdate()
    # Set expected return time 2 hours earlier today so actual scan is late
    now_local = timezone.localtime()
    dep_dt = now_local - timedelta(hours=3)
    ret_dt = now_local - timedelta(hours=1)

    # Handle midnight boundary cleanly by clamping times on today_ist
    if dep_dt.date() != today_ist:
        dep_time = "00:01:00"
        ret_time = "00:05:00"
    else:
        dep_time = dep_dt.strftime("%H:%M:%S")
        ret_time = ret_dt.strftime("%H:%M:%S")

    app, out_raw, in_raw = _create_approved_app_with_known_tokens(
        profile, hod_user, today_ist, dep_time, ret_time
    )

    api_client.force_authenticate(user=security_user)
    assert api_client.post(reverse("security-scan-out"), {"token": out_raw}, format="json").status_code == status.HTTP_200_OK

    mail.outbox.clear()
    in_res = api_client.post(reverse("security-scan-in"), {"token": in_raw}, format="json")
    assert in_res.status_code == status.HTTP_200_OK
    assert in_res.data["record"]["is_late"] is True
    assert any("LATE" in msg.subject for msg in mail.outbox)


def test_expired_and_revoked_qr_rejected(
    api_client,
    hod_user,
    security_user,
    student_user_and_profile,
    future_date,
):
    _, profile = student_user_and_profile
    app, out_raw, in_raw = _create_approved_app_with_known_tokens(
        profile, hod_user, future_date, "09:00:00", "17:00:00"
    )
    out_qr = QRPass.objects.get(application=app, qr_type=QRPass.QRType.OUT)
    out_qr.expires_at = timezone.now() - timedelta(minutes=5)
    out_qr.save(update_fields=["expires_at"])

    api_client.force_authenticate(user=security_user)
    expired_res = api_client.post(reverse("security-scan-out"), {"token": out_raw}, format="json")
    assert expired_res.status_code == status.HTTP_400_BAD_REQUEST

    in_qr = QRPass.objects.get(application=app, qr_type=QRPass.QRType.IN)
    in_qr.status = QRPass.Status.REVOKED
    in_qr.save(update_fields=["status"])
    revoked_res = api_client.post(reverse("security-scan-in"), {"token": in_raw}, format="json")
    assert revoked_res.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db(transaction=True)
def test_concurrent_qr_scan_prevents_duplicate_exit_records(
    hod_user,
    security_user,
    student_user_and_profile,
    future_date,
):
    """Simulate simultaneous OUT QR scan requests; exactly one must succeed."""
    _, profile = student_user_and_profile
    app, out_raw, _ = _create_approved_app_with_known_tokens(
        profile, hod_user, future_date, "09:00:00", "17:00:00"
    )

    def _attempt():
        close_old_connections()
        try:
            scan_out_qr(out_raw, security_user)
            return "SUCCESS"
        except Exception:
            return "REJECTED"
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: _attempt(), range(2)))

    assert results.count("SUCCESS") == 1
    assert results.count("REJECTED") == 1
    assert GateExitRecord.objects.filter(application=app).count() == 1
