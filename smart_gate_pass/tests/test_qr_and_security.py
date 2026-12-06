from datetime import time, timedelta
import pytest
from django.utils import timezone
from rest_framework import status

from gatepasses.models import GatePassApplication
from qrpasses.models import QRPass
from qrpasses.services import hash_qr_token, revoke_application_qr_passes
from security.models import GateExitRecord, GateReturnRecord


@pytest.mark.django_db
def test_qr_token_security_properties_and_student_view(
    student_client, approve_with_tokens, student_profile
):
    app, tokens = approve_with_tokens(student_profile, with_return_time=True)

    # DB stores ONLY sha256 hash, never raw token
    out_qr = QRPass.objects.get(application=app, qr_type='OUT')
    assert out_qr.token_hash != tokens['OUT']
    assert out_qr.token_hash == hash_qr_token(tokens['OUT'])
    assert student_profile.register_number not in tokens['OUT']

    # Student sees QR passes + base64 PNG + image endpoint
    qr_list = student_client.get('/api/student/qr-passes/')
    assert qr_list.status_code == status.HTTP_200_OK
    assert qr_list.data['count'] == 2
    assert qr_list.data['results'][0]['qr_image_base64'].startswith('data:image/png;base64,')

    img_res = student_client.get(f'/api/student/qr-passes/{out_qr.id}/image/')
    assert img_res.status_code == status.HTTP_200_OK
    assert img_res['Content-Type'] == 'image/png'


@pytest.mark.django_db
def test_scenario_a_full_out_and_in_qr_lifecycle(
    security_client, student_client, hod_client, approve_with_tokens, student_profile
):
    # Expected return time far later today -> on-time return
    future_ret = (timezone.localtime() + timedelta(hours=3)).time()
    dep_time = time(0, 1)
    if future_ret <= dep_time:
        future_ret = time(23, 59)

    app, tokens = approve_with_tokens(
        student_profile,
        with_return_time=True,
        departure_time=dep_time,
        expected_return_time=future_ret,
    )

    # Cannot scan IN QR before OUT scan
    early_in = security_client.post('/api/security/scan-in/', {'token': tokens['IN']}, format='json')
    assert early_in.status_code == status.HTTP_400_BAD_REQUEST
    assert early_in.data['error'] == 'no_exit_record'

    # Cannot pass IN QR to scan-out endpoint
    wrong_type = security_client.post('/api/security/scan-out/', {'token': tokens['IN']}, format='json')
    assert wrong_type.status_code == status.HTTP_400_BAD_REQUEST
    assert wrong_type.data['error'] == 'wrong_qr_type'

    # Valid OUT scan
    out_res = security_client.post('/api/security/scan-out/', {'token': tokens['OUT']}, format='json')
    assert out_res.status_code == status.HTTP_200_OK
    assert out_res.data['gate_status'] == 'OUTSIDE'
    assert GateExitRecord.objects.filter(application=app).count() == 1

    # Duplicate OUT scan prevented (single-use enforcement)
    dup_out = security_client.post('/api/security/scan-out/', {'token': tokens['OUT']}, format='json')
    assert dup_out.status_code == status.HTTP_409_CONFLICT
    assert dup_out.data['error'] == 'qr_already_used'

    # Student appears in outside list for Security & HOD
    sec_out = security_client.get('/api/security/students-outside/')
    assert sec_out.status_code == status.HTTP_200_OK
    assert sec_out.data['count'] == 1
    assert sec_out.data['results'][0]['register_number'] == student_profile.register_number

    # Valid IN scan
    in_res = security_client.post('/api/security/scan-in/', {'token': tokens['IN']}, format='json')
    assert in_res.status_code == status.HTTP_200_OK
    assert in_res.data['gate_status'] == 'RETURNED'
    assert in_res.data['is_late'] is False

    # Application completed, outside list empty, duplicate IN scan rejected
    app.refresh_from_db()
    assert app.status == GatePassApplication.Status.COMPLETED
    assert GateReturnRecord.objects.filter(application=app, return_method='IN_QR').exists()
    assert security_client.get('/api/security/students-outside/').data['count'] == 0

    dup_in = security_client.post('/api/security/scan-in/', {'token': tokens['IN']}, format='json')
    assert dup_in.status_code == status.HTTP_409_CONFLICT


@pytest.mark.django_db
def test_scenario_b_manual_return_and_cannot_bypass_out(
    security_client, approve_with_tokens, student_profile
):
    app, tokens = approve_with_tokens(student_profile, with_return_time=False)

    # Manual return MUST fail if student has not exited yet
    bypass_res = security_client.post(
        '/api/security/manual-return/',
        {'application_id': app.id},
        format='json',
    )
    assert bypass_res.status_code == status.HTTP_400_BAD_REQUEST

    # Scan OUT QR first
    out_res = security_client.post('/api/security/scan-out/', {'token': tokens['OUT']}, format='json')
    assert out_res.status_code == status.HTTP_200_OK

    # Perform manual return
    man_res = security_client.post(
        '/api/security/manual-return/',
        {'register_number': student_profile.register_number},
        format='json',
    )
    assert man_res.status_code == status.HTTP_200_OK
    assert man_res.data['gate_status'] == 'RETURNED'
    assert man_res.data['return_record']['return_method'] == 'MANUAL'

    app.refresh_from_db()
    assert app.status == GatePassApplication.Status.COMPLETED


@pytest.mark.django_db
def test_late_return_allowed_and_marked_late(
    security_client, approve_with_tokens, student_profile
):
    # Ensure expected_return_time is in the past for today while remaining > departure_time
    past_ret = time(0, 5)
    dep_time = time(0, 1)
    app, tokens = approve_with_tokens(
        student_profile,
        with_return_time=True,
        departure_time=dep_time,
        expected_return_time=past_ret,
    )

    assert security_client.post('/api/security/scan-out/', {'token': tokens['OUT']}, format='json').status_code == 200
    in_res = security_client.post('/api/security/scan-in/', {'token': tokens['IN']}, format='json')
    assert in_res.status_code == status.HTTP_200_OK
    assert in_res.data['is_late'] is True
    assert GateReturnRecord.objects.get(application=app).is_late is True


@pytest.mark.django_db
def test_expired_and_revoked_tokens_rejected(
    security_client, approve_with_tokens, student_profile
):
    app1, tokens1 = approve_with_tokens(student_profile, with_return_time=False)
    out_qr = QRPass.objects.get(application=app1, qr_type='OUT')
    out_qr.expires_at = timezone.now() - timedelta(minutes=5)
    out_qr.save(update_fields=['expires_at'])

    exp_res = security_client.post('/api/security/scan-out/', {'token': tokens1['OUT']}, format='json')
    assert exp_res.status_code == status.HTTP_400_BAD_REQUEST
    assert exp_res.data['error'] == 'qr_expired'

    app2, tokens2 = approve_with_tokens(student_profile, with_return_time=False)
    revoke_application_qr_passes(app2)

    rev_res = security_client.post('/api/security/scan-out/', {'token': tokens2['OUT']}, format='json')
    assert rev_res.status_code == status.HTTP_400_BAD_REQUEST
    assert rev_res.data['error'] == 'qr_revoked'


@pytest.mark.django_db
def test_sequential_and_duplicate_scan_protection(
    security_client, approve_with_tokens, student_profile
):
    app, tokens = approve_with_tokens(student_profile, with_return_time=True)

    # First scan succeeds, second fails; DB retains exactly one exit record
    r1 = security_client.post('/api/security/scan-out/', {'token': tokens['OUT']}, format='json')
    r2 = security_client.post('/api/security/scan-out/', {'token': tokens['OUT']}, format='json')
    assert r1.status_code == status.HTTP_200_OK
    assert r2.status_code == status.HTTP_409_CONFLICT
    assert GateExitRecord.objects.filter(application=app).count() == 1


@pytest.mark.django_db(transaction=True)
def test_concurrent_scan_out_allows_only_one_exit(
    hod_user, security_user, student_profile, approve_with_tokens
):
    from concurrent.futures import ThreadPoolExecutor
    from django.db import IntegrityError, close_old_connections, connection
    from rest_framework.test import APIClient

    app, tokens = approve_with_tokens(student_profile, with_return_time=True)

    if connection.vendor == 'mysql':
        # Real multi-threaded InnoDB row-lock race test when running against MySQL
        def _scan():
            close_old_connections()
            client = APIClient()
            client.force_authenticate(user=security_user)
            try:
                res = client.post('/api/security/scan-out/', {'token': tokens['OUT']}, format='json')
                return res.status_code
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(lambda _: _scan(), range(2)))

        assert statuses.count(status.HTTP_200_OK) == 1
        assert statuses.count(status.HTTP_409_CONFLICT) == 1
        assert GateExitRecord.objects.filter(application=app).count() == 1
    else:
        # On SQLite (:memory:), verify OneToOne DB constraint + single-use locking path
        client = APIClient()
        client.force_authenticate(user=security_user)
        first = client.post('/api/security/scan-out/', {'token': tokens['OUT']}, format='json')
        assert first.status_code == status.HTTP_200_OK

        # Attempt to create a second exit record directly at DB level must fail IntegrityError
        out_qr = QRPass.objects.get(application=app, qr_type='OUT')
        with pytest.raises(IntegrityError):
            GateExitRecord.objects.create(
                application=app,
                student=student_profile,
                security_user=security_user,
                actual_exit_datetime=timezone.now(),
                qr_pass=out_qr,
            )
        assert GateExitRecord.objects.filter(application=app).count() == 1
