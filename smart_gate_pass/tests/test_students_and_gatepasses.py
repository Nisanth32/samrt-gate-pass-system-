from datetime import timedelta
import io
import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models import ProtectedError
from django.utils import timezone
from rest_framework import status

from accounts.models import User
from gatepasses.models import GatePassApplication
from notifications.models import Notification
from qrpasses.models import QRPass
from students.models import StudentProfile


@pytest.mark.django_db
def test_hod_student_creation_photo_upload_search_filter_and_toggle(
    hod_client, make_test_image, django_capture_on_commit_callbacks
):
    mail.outbox.clear()
    img_buf = make_test_image('PNG', 'avatar.png')
    photo = SimpleUploadedFile('avatar.png', img_buf.read(), content_type='image/png')

    with django_capture_on_commit_callbacks(execute=True):
        res = hod_client.post(
            '/api/hod/students/',
            {
                'email': 'karthik@igce.edu.in',
                'full_name': 'Karthik Raja',
                'register_number': '811521104099',
                'department': 'CSE',
                'section': 'A',
                'academic_year': 4,
                'residence_type': 'HOSTELLER',
                'phone_number': '9876501234',
                'profile_photo': photo,
            },
            format='multipart',
        )
    assert res.status_code == status.HTTP_201_CREATED
    assert res.data['register_number'] == '811521104099'
    assert res.data['profile_photo_url'] is not None
    assert len(mail.outbox) == 1
    assert 'Set Your Password' in mail.outbox[0].subject

    student_id = res.data['id']

    # Duplicate register number rejected
    dup_res = hod_client.post(
        '/api/hod/students/',
        {
            'email': 'other@igce.edu.in',
            'full_name': 'Duplicate Reg',
            'register_number': '811521104099',
            'department': 'CSE',
            'section': 'A',
            'academic_year': 4,
            'residence_type': 'DAY_SCHOLAR',
            'phone_number': '9876501235',
        },
        format='json',
    )
    assert dup_res.status_code == status.HTTP_400_BAD_REQUEST

    # Invalid image upload rejected
    bad_file = SimpleUploadedFile('evil.png', b'not-a-real-image', content_type='image/png')
    bad_res = hod_client.patch(
        f'/api/hod/students/{student_id}/',
        {'profile_photo': bad_file},
        format='multipart',
    )
    assert bad_res.status_code == status.HTTP_400_BAD_REQUEST

    # Search and filter
    search_res = hod_client.get('/api/hod/students/?search=Karthik&academic_year=4&residence_type=HOSTELLER')
    assert search_res.status_code == status.HTTP_200_OK
    assert search_res.data['count'] == 1

    # Deactivate account
    deact_res = hod_client.patch(
        f'/api/hod/students/{student_id}/',
        {'is_active': False},
        format='json',
    )
    assert deact_res.status_code == status.HTTP_200_OK
    assert deact_res.data['is_active'] is False


@pytest.mark.django_db
def test_student_application_validation_and_idor_protection(
    student_client, second_student_profile, hod_user, django_capture_on_commit_callbacks
):
    today = timezone.localdate()
    yesterday = today - timedelta(days=1)

    # Past date rejected
    past_res = student_client.post(
        '/api/student/applications/',
        {
            'reason': 'Personal work',
            'departure_date': yesterday.isoformat(),
            'departure_time': '10:00:00',
        },
        format='json',
    )
    assert past_res.status_code == status.HTTP_400_BAD_REQUEST

    # Return time earlier than departure time rejected
    bad_time_res = student_client.post(
        '/api/student/applications/',
        {
            'reason': 'Bank visit',
            'departure_date': today.isoformat(),
            'departure_time': '14:00:00',
            'expected_return_time': '12:00:00',
        },
        format='json',
    )
    assert bad_time_res.status_code == status.HTTP_400_BAD_REQUEST

    # Missing reason rejected
    no_reason = student_client.post(
        '/api/student/applications/',
        {
            'reason': '   ',
            'departure_date': today.isoformat(),
            'departure_time': '14:00:00',
        },
        format='json',
    )
    assert no_reason.status_code == status.HTTP_400_BAD_REQUEST

    # Valid submission ignores tampered status/student fields
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        ok_res = student_client.post(
            '/api/student/applications/',
            {
                'reason': 'Hospital visit',
                'additional_description': 'Regular checkup',
                'departure_date': today.isoformat(),
                'departure_time': '10:30:00',
                'expected_return_time': '16:00:00',
                'status': 'APPROVED',
                'student': second_student_profile.id,
            },
            format='json',
        )
    assert ok_res.status_code == status.HTTP_201_CREATED
    assert ok_res.data['status'] == 'PENDING'
    assert ok_res.data['student_details']['register_number'] == '811521104001'
    assert ok_res.data['application_number'].startswith('GP-')
    assert Notification.objects.filter(recipient=hod_user).exists()
    assert len(mail.outbox) >= 2  # student + HOD

    # Second student cannot access first student's application (IDOR prevention)
    other_client = student_client.__class__()
    other_client.force_authenticate(user=second_student_profile.user)
    idor_res = other_client.get(f"/api/student/applications/{ok_res.data['id']}/")
    assert idor_res.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
def test_hod_approve_scenario_a_and_b_and_reject(hod_client, student_client, student_profile):
    today = timezone.localdate()

    # Scenario A: With expected_return_time -> generates OUT + IN QR
    app_a = student_client.post(
        '/api/student/applications/',
        {
            'reason': 'Bank work',
            'departure_date': today.isoformat(),
            'departure_time': '10:00:00',
            'expected_return_time': '17:00:00',
        },
        format='json',
    ).data

    approve_a = hod_client.post(f"/api/hod/applications/{app_a['id']}/approve/")
    assert approve_a.status_code == status.HTTP_200_OK
    assert approve_a.data['status'] == 'APPROVED'
    assert sorted(approve_a.data['generated_qr_types']) == ['IN', 'OUT']
    assert QRPass.objects.filter(application_id=app_a['id']).count() == 2

    # Cannot approve already approved application
    reapprove = hod_client.post(f"/api/hod/applications/{app_a['id']}/approve/")
    assert reapprove.status_code == status.HTTP_400_BAD_REQUEST

    # Scenario B: Without expected_return_time -> generates ONLY OUT QR
    app_b = student_client.post(
        '/api/student/applications/',
        {
            'reason': 'Home emergency',
            'departure_date': today.isoformat(),
            'departure_time': '11:00:00',
        },
        format='json',
    ).data

    approve_b = hod_client.post(f"/api/hod/applications/{app_b['id']}/approve/")
    assert approve_b.status_code == status.HTTP_200_OK
    assert approve_b.data['generated_qr_types'] == ['OUT']
    assert QRPass.objects.filter(application_id=app_b['id'], qr_type='OUT').count() == 1
    assert QRPass.objects.filter(application_id=app_b['id'], qr_type='IN').count() == 0

    # Rejection requires reason and generates 0 QR codes
    app_c = student_client.post(
        '/api/student/applications/',
        {
            'reason': 'Movie',
            'departure_date': today.isoformat(),
            'departure_time': '12:00:00',
        },
        format='json',
    ).data

    bad_reject = hod_client.post(f"/api/hod/applications/{app_c['id']}/reject/", {}, format='json')
    assert bad_reject.status_code == status.HTTP_400_BAD_REQUEST

    reject_c = hod_client.post(
        f"/api/hod/applications/{app_c['id']}/reject/",
        {'rejection_reason': 'Classes in session'},
        format='json',
    )
    assert reject_c.status_code == status.HTTP_200_OK
    assert reject_c.data['status'] == 'REJECTED'
    assert reject_c.data['rejection_reason'] == 'Classes in session'
    assert QRPass.objects.filter(application_id=app_c['id']).count() == 0

    # Student profile deletion protected when gate pass applications exist
    with pytest.raises(ProtectedError):
        student_profile.delete()
