"""Tests for student gate pass submission, validation, IDOR protection, and HOD approval/rejection."""
from datetime import timedelta
from django.core import mail
from django.urls import reverse
from django.utils import timezone
from rest_framework import status

from gatepasses.models import GatePassApplication
from qrpasses.models import QRPass


def test_student_application_submission_and_validation(api_client, hod_user, student_user_and_profile, future_date):
    student_user, _ = student_user_and_profile
    api_client.force_authenticate(user=student_user)

    # Past departure date rejected
    past_res = api_client.post(
        reverse("student-application-list-create"),
        {
            "reason": "Medical checkup",
            "departure_date": str(timezone.localdate() - timedelta(days=1)),
            "departure_time": "10:00:00",
        },
        format="json",
    )
    assert past_res.status_code == status.HTTP_400_BAD_REQUEST

    # Return time earlier than departure time rejected
    bad_time_res = api_client.post(
        reverse("student-application-list-create"),
        {
            "reason": "Bank visit",
            "departure_date": str(future_date),
            "departure_time": "14:00:00",
            "expected_return_time": "12:00:00",
        },
        format="json",
    )
    assert bad_time_res.status_code == status.HTTP_400_BAD_REQUEST

    # Valid submission with return time; injected status="APPROVED" must be ignored
    mail.outbox.clear()
    ok_res = api_client.post(
        reverse("student-application-list-create"),
        {
            "reason": "Family function",
            "additional_description": "Attending sister graduation",
            "departure_date": str(future_date),
            "departure_time": "09:30:00",
            "expected_return_time": "17:30:00",
            "status": "APPROVED",
        },
        format="json",
    )
    assert ok_res.status_code == status.HTTP_201_CREATED
    assert ok_res.data["status"] == GatePassApplication.Status.PENDING
    assert ok_res.data["application_number"].startswith("SGP-")
    # Student + HOD emails queued/sent
    assert len(mail.outbox) == 2


def test_student_idor_protection_on_applications(
    api_client,
    student_user_and_profile,
    second_student_user_and_profile,
    future_date,
):
    student1_user, student1_profile = student_user_and_profile
    student2_user, _ = second_student_user_and_profile

    app = GatePassApplication.objects.create(
        application_number="SGP-TEST-0001",
        student=student1_profile,
        reason="Personal work",
        departure_date=future_date,
        departure_time="10:00:00",
    )

    api_client.force_authenticate(user=student2_user)
    res = api_client.get(reverse("student-application-detail", args=[app.id]))
    assert res.status_code == status.HTTP_404_NOT_FOUND


def test_hod_approval_scenario_a_and_b_and_rejection(
    api_client,
    hod_user,
    student_user_and_profile,
    future_date,
):
    _, profile = student_user_and_profile
    api_client.force_authenticate(user=hod_user)

    # Scenario A: With expected_return_time -> generates OUT + IN QR
    app_a = GatePassApplication.objects.create(
        application_number="SGP-TEST-SCENA",
        student=profile,
        reason="Hospital visit",
        departure_date=future_date,
        departure_time="10:00:00",
        expected_return_time="16:00:00",
    )
    res_a = api_client.post(reverse("hod-approve-application", args=[app_a.id]), {}, format="json")
    assert res_a.status_code == status.HTTP_200_OK
    assert res_a.data["status"] == GatePassApplication.Status.APPROVED
    assert QRPass.objects.filter(application=app_a, qr_type=QRPass.QRType.OUT).exists()
    assert QRPass.objects.filter(application=app_a, qr_type=QRPass.QRType.IN).exists()

    # Approving an already approved application must fail
    dup_approve = api_client.post(reverse("hod-approve-application", args=[app_a.id]), {}, format="json")
    assert dup_approve.status_code == status.HTTP_400_BAD_REQUEST

    # Scenario B: Without expected_return_time -> generates OUT QR only
    app_b = GatePassApplication.objects.create(
        application_number="SGP-TEST-SCENB",
        student=profile,
        reason="Going home for weekend",
        departure_date=future_date,
        departure_time="11:00:00",
        expected_return_time=None,
    )
    res_b = api_client.post(reverse("hod-approve-application", args=[app_b.id]), {}, format="json")
    assert res_b.status_code == status.HTTP_200_OK
    assert QRPass.objects.filter(application=app_b, qr_type=QRPass.QRType.OUT).exists()
    assert not QRPass.objects.filter(application=app_b, qr_type=QRPass.QRType.IN).exists()

    # Rejection requires reason and creates zero QRs
    app_r = GatePassApplication.objects.create(
        application_number="SGP-TEST-REJ",
        student=profile,
        reason="Movie",
        departure_date=future_date,
        departure_time="13:00:00",
    )
    missing_reason = api_client.post(reverse("hod-reject-application", args=[app_r.id]), {}, format="json")
    assert missing_reason.status_code == status.HTTP_400_BAD_REQUEST

    res_r = api_client.post(
        reverse("hod-reject-application", args=[app_r.id]),
        {"rejection_reason": "Exam preparation week"},
        format="json",
    )
    assert res_r.status_code == status.HTTP_200_OK
    assert res_r.data["status"] == GatePassApplication.Status.REJECTED
    assert not QRPass.objects.filter(application=app_r).exists()
