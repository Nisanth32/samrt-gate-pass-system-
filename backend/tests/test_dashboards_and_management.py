"""Tests for dashboard endpoints, HOD/Security history views, QR image streaming, and provision_staff CLI."""
import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse
from rest_framework import status

from accounts.models import User
from gatepasses.models import GatePassApplication
from gatepasses.services import approve_application
from qrpasses.models import QRPass
from security.services import scan_out_qr


def test_provision_staff_command(db):
    call_command(
        "provision_staff",
        email="hod.ece@igce.edu.in",
        role="HOD",
        password="StrongHodPass!234",
    )
    user = User.objects.get(email="hod.ece@igce.edu.in")
    assert user.role == User.Role.HOD
    assert user.check_password("StrongHodPass!234")

    with pytest.raises(CommandError):
        call_command(
            "provision_staff",
            email="hod.ece@igce.edu.in",
            role="HOD",
            password="StrongHodPass!234",
        )


def test_dashboards_list_views_and_qr_image_stream(
    api_client,
    hod_user,
    security_user,
    student_user_and_profile,
    future_date,
    monkeypatch,
):
    student_user, profile = student_user_and_profile

    # Auth profile & Student profile
    api_client.force_authenticate(user=student_user)
    assert api_client.get(reverse("auth-profile")).status_code == status.HTTP_200_OK
    assert api_client.get(reverse("student-profile")).status_code == status.HTTP_200_OK

    # Create application and approve with known token
    app = GatePassApplication.objects.create(
        application_number="SGP-DASH-001",
        student=profile,
        reason="Symposium",
        departure_date=future_date,
        departure_time="09:00:00",
        expected_return_time="17:00:00",
    )
    monkeypatch.setattr("qrpasses.services.secrets.token_urlsafe", lambda n=32: "dash-token-out" if not QRPass.objects.filter(application=app).exists() else "dash-token-in")
    approve_application(app.id, hod_user)

    out_qr = QRPass.objects.get(application=app, qr_type=QRPass.QRType.OUT)
    img_res = api_client.get(reverse("student-qr-pass-image", args=[out_qr.id]))
    assert img_res.status_code == status.HTTP_200_OK
    assert img_res["Content-Type"] == "image/png"
    assert img_res.content.startswith(b"\x89PNG")

    # Student dashboard & notifications
    stu_dash = api_client.get(reverse("student-dashboard"))
    assert stu_dash.status_code == status.HTTP_200_OK
    assert stu_dash.data["approved_applications"] == 1
    assert stu_dash.data["current_gate_status"] == "INSIDE"
    assert api_client.get(reverse("student-notifications")).status_code == status.HTTP_200_OK

    # Scan OUT QR
    scan_out_qr("dash-token-out", security_user)

    # Active PNG becomes unavailable once QR is USED
    used_img_res = api_client.get(reverse("student-qr-pass-image", args=[out_qr.id]))
    assert used_img_res.status_code == status.HTTP_404_NOT_FOUND

    # HOD dashboard & list views
    api_client.force_authenticate(user=hod_user)
    hod_dash = api_client.get(reverse("hod-dashboard"))
    assert hod_dash.status_code == status.HTTP_200_OK
    assert hod_dash.data["students_currently_outside"] == 1
    assert hod_dash.data["todays_exits"] == 1
    assert api_client.get(reverse("hod-pending-applications")).status_code == status.HTTP_200_OK
    assert api_client.get(reverse("hod-approved-applications")).status_code == status.HTTP_200_OK
    assert api_client.get(reverse("hod-rejected-applications")).status_code == status.HTTP_200_OK
    assert api_client.get(reverse("hod-exit-records")).data["count"] == 1
    assert api_client.get(reverse("hod-return-records")).data["count"] == 0
    assert api_client.get(reverse("hod-students-outside")).data["count"] == 1

    # Security dashboard & scan history
    api_client.force_authenticate(user=security_user)
    sec_dash = api_client.get(reverse("security-dashboard"))
    assert sec_dash.status_code == status.HTTP_200_OK
    assert sec_dash.data["students_currently_outside"] == 1
    sec_hist = api_client.get(reverse("security-scan-history"))
    assert sec_hist.status_code == status.HTTP_200_OK
    assert len(sec_hist.data["exits"]) == 1
