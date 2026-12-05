"""Tests for notifications, HOD analytics, CSV exports, and OpenAPI schema."""
import csv
import io
from unittest.mock import patch
from django.urls import reverse
from rest_framework import status

from gatepasses.models import GatePassApplication
from gatepasses.services import approve_application
from notifications.models import EmailLog, Notification
from security.services import scan_in_qr, scan_out_qr


def test_notifications_read_and_read_all_with_idor_check(
    api_client,
    student_user_and_profile,
    second_student_user_and_profile,
):
    student1_user, _ = student_user_and_profile
    student2_user, _ = second_student_user_and_profile

    n1 = Notification.objects.create(
        recipient=student1_user,
        title="Test 1",
        message="Message 1",
        notification_type=Notification.NotificationType.APPLICATION_APPROVED,
    )
    n2 = Notification.objects.create(
        recipient=student1_user,
        title="Test 2",
        message="Message 2",
        notification_type=Notification.NotificationType.STUDENT_EXITED,
    )

    # Student 2 cannot mark Student 1's notification as read
    api_client.force_authenticate(user=student2_user)
    idor_res = api_client.patch(reverse("notification-mark-read", args=[n1.id]), {}, format="json")
    assert idor_res.status_code == status.HTTP_404_NOT_FOUND

    # Student 1 marks n1 read, then read-all
    api_client.force_authenticate(user=student1_user)
    read_res = api_client.patch(reverse("notification-mark-read", args=[n1.id]), {}, format="json")
    assert read_res.status_code == status.HTTP_200_OK
    assert read_res.data["is_read"] is True

    read_all_res = api_client.post(reverse("notification-mark-all-read"), {}, format="json")
    assert read_all_res.status_code == status.HTTP_200_OK
    assert read_all_res.data["updated_count"] == 1
    n2.refresh_from_db()
    assert n2.is_read is True


def test_hod_analytics_and_csv_exports(
    api_client,
    hod_user,
    security_user,
    student_user_and_profile,
    future_date,
):
    _, profile = student_user_and_profile
    app = GatePassApplication.objects.create(
        application_number="SGP-CSV-001",
        student=profile,
        reason="=CMD|'/C calc'!A0",  # verify CSV formula injection neutralization
        departure_date=future_date,
        departure_time="09:00:00",
        expected_return_time="17:00:00",
    )
    with patch("qrpasses.services.secrets.token_urlsafe", side_effect=["csv-out-token", "csv-in-token"]):
        approve_application(app.id, hod_user)

    scan_out_qr("csv-out-token", security_user)
    scan_in_qr("csv-in-token", security_user)

    # Verify EmailLog recorded sent emails
    assert EmailLog.objects.filter(status=EmailLog.DeliveryStatus.SENT).exists()

    # Unauthorized user cannot export CSV
    api_client.force_authenticate(user=profile.user)
    assert api_client.get(reverse("hod-export-exit-csv")).status_code == status.HTTP_403_FORBIDDEN

    api_client.force_authenticate(user=hod_user)
    analytics_res = api_client.get(reverse("hod-analytics"))
    assert analytics_res.status_code == status.HTTP_200_OK
    assert analytics_res.data["late_return_statistics"]["total_returns"] == 1

    for url_name in [
        "hod-export-exit-csv",
        "hod-export-return-csv",
        "hod-export-student-history-csv",
        "hod-export-daily-csv",
        "hod-export-monthly-csv",
    ]:
        csv_res = api_client.get(reverse(url_name))
        assert csv_res.status_code == status.HTTP_200_OK
        assert "text/csv" in csv_res["Content-Type"]
        rows = list(csv.reader(io.StringIO(csv_res.content.decode("utf-8"))))
        assert rows[0][0] == "Student Name"
        if url_name in {"hod-export-exit-csv", "hod-export-return-csv", "hod-export-student-history-csv"}:
            assert len(rows) >= 2
            assert rows[1][4] == "SGP-CSV-001"
            assert rows[1][5].startswith("'=CMD")


def test_openapi_schema_and_swagger_ui_available(api_client, hod_user):
    api_client.force_authenticate(user=hod_user)
    schema_res = api_client.get(reverse("schema"))
    assert schema_res.status_code == status.HTTP_200_OK
    docs_res = api_client.get(reverse("swagger-ui"))
    assert docs_res.status_code == status.HTTP_200_OK
