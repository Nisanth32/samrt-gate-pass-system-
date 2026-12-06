import csv
import io
from datetime import time
import pytest
from django.core import mail
from rest_framework import status

from notifications.models import EmailDeliveryLog, Notification
from security.models import GateReturnRecord


@pytest.mark.django_db
def test_notifications_mark_read_and_email_delivery_logs(
    student_client,
    hod_client,
    security_client,
    approve_with_tokens,
    student_profile,
    django_capture_on_commit_callbacks,
):
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        app, tokens = approve_with_tokens(
            student_profile,
            with_return_time=True,
            departure_time=time(0, 1),
            expected_return_time=time(0, 5),
        )

        assert security_client.post('/api/security/scan-out/', {'token': tokens['OUT']}, format='json').status_code == 200
        assert security_client.post('/api/security/scan-in/', {'token': tokens['IN']}, format='json').status_code == 200

    # Student & HOD notifications created; email delivery logs recorded as SENT
    notif_res = student_client.get('/api/student/notifications/')
    assert notif_res.status_code == status.HTTP_200_OK
    assert notif_res.data['count'] >= 3

    first_id = notif_res.data['results'][0]['id']
    mark_res = student_client.patch(f'/api/notifications/{first_id}/read/')
    assert mark_res.status_code == status.HTTP_200_OK
    assert mark_res.data['is_read'] is True

    read_all = student_client.post('/api/notifications/read-all/')
    assert read_all.status_code == status.HTTP_200_OK
    assert Notification.objects.filter(recipient=student_profile.user, is_read=False).count() == 0

    assert EmailDeliveryLog.objects.filter(
        related_application_id=app.id,
        status=EmailDeliveryLog.DeliveryStatus.SENT,
    ).exists()
    assert EmailDeliveryLog.objects.filter(event_type='LATE_RETURN_HOD').exists()


@pytest.mark.django_db
def test_hod_analytics_and_csv_exports(
    hod_client, security_client, approve_with_tokens, student_profile
):
    app, tokens = approve_with_tokens(student_profile, with_return_time=False)
    security_client.post('/api/security/scan-out/', {'token': tokens['OUT']}, format='json')
    security_client.post('/api/security/manual-return/', {'application_id': app.id}, format='json')

    # Dashboard & Analytics
    dash = hod_client.get('/api/hod/dashboard/')
    assert dash.status_code == status.HTTP_200_OK
    assert dash.data['todays_exits'] == 1
    assert dash.data['todays_returns'] == 1

    analytics = hod_client.get('/api/hod/analytics/')
    assert analytics.status_code == status.HTTP_200_OK
    assert analytics.data['late_return_statistics']['total_returns'] == 1
    assert len(analytics.data['daily_exits']) >= 1

    # Exit & Return records endpoints
    assert hod_client.get('/api/hod/exit-records/').data['count'] == 1
    assert hod_client.get('/api/hod/return-records/').data['count'] == 1
    assert security_client.get('/api/security/scan-history/').status_code == status.HTTP_200_OK

    # CSV downloads
    for endpoint in (
        '/api/hod/export/exit-csv/',
        '/api/hod/export/return-csv/',
        '/api/hod/export/student-history-csv/',
        '/api/hod/export/daily-csv/',
        '/api/hod/export/monthly-csv/',
    ):
        csv_res = hod_client.get(endpoint)
        assert csv_res.status_code == status.HTTP_200_OK
        assert 'text/csv' in csv_res['Content-Type']
        rows = list(csv.reader(io.StringIO(csv_res.content.decode('utf-8'))))
        assert len(rows) >= 2  # header + at least 1 data row


@pytest.mark.django_db
def test_openapi_schema_and_health_endpoints(api_client):
    assert api_client.get('/').status_code == status.HTTP_200_OK
    assert api_client.get('/api/health/').status_code == status.HTTP_200_OK
    assert api_client.get('/api/schema/').status_code == status.HTTP_200_OK
    assert api_client.get('/api/docs/').status_code == status.HTTP_200_OK


@pytest.mark.django_db
def test_provision_staff_command_and_csv_formula_sanitization(hod_client, security_client, approve_with_tokens, student_profile):
    from django.core.management import call_command
    from accounts.models import User

    call_command(
        'provision_staff',
        email='sec2@igce.edu.in',
        role='SECURITY',
        password='StrongSec2Password#2026',
    )
    assert User.objects.filter(email='sec2@igce.edu.in', role=User.Role.SECURITY).exists()

    # Check CSV formula sanitization
    from reports.services import _sanitize_csv_cell
    assert _sanitize_csv_cell('=CMD()') == "'=CMD()"
    assert _sanitize_csv_cell('+SUM(A1)') == "'+SUM(A1)"


@pytest.mark.django_db
def test_all_dashboard_and_listing_endpoints(
    student_client, hod_client, security_client, approve_with_tokens, student_profile
):
    app, tokens = approve_with_tokens(student_profile, with_return_time=True)

    # Student endpoints
    assert student_client.get('/api/student/dashboard/').status_code == status.HTTP_200_OK
    assert student_client.get('/api/student/profile/').status_code == status.HTTP_200_OK
    assert student_client.get('/api/student/applications/').data['count'] == 1
    assert student_client.get(f'/api/student/applications/{app.id}/').status_code == status.HTTP_200_OK

    # HOD endpoints
    assert hod_client.get(f'/api/hod/students/{student_profile.id}/').status_code == status.HTTP_200_OK
    assert hod_client.get('/api/hod/applications/pending/').status_code == status.HTTP_200_OK
    assert hod_client.get('/api/hod/applications/approved/').data['count'] == 1
    assert hod_client.get('/api/hod/applications/rejected/').status_code == status.HTTP_200_OK
    assert hod_client.get('/api/hod/students-outside/').status_code == status.HTTP_200_OK

    # Security dashboard
    assert security_client.get('/api/security/dashboard/').status_code == status.HTTP_200_OK
