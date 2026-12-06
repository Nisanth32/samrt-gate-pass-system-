import pytest
from django.conf import settings
from django.core import mail
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import AuditLog, User


@pytest.mark.django_db
def test_email_login_success_and_cookie(api_client, student_profile):
    res = api_client.post(
        '/api/auth/login/',
        {'email': 'arjun@igce.edu.in', 'password': 'StudentPassword#2026'},
        format='json',
    )
    assert res.status_code == status.HTTP_200_OK
    assert 'access' in res.data
    assert 'refresh' not in res.data  # Refresh token kept in HttpOnly cookie, not JSON body
    assert res.data['user']['email'] == 'arjun@igce.edu.in'
    assert res.data['user']['role'] == 'STUDENT'
    assert settings.JWT_REFRESH_COOKIE_NAME in res.cookies
    assert res.cookies[settings.JWT_REFRESH_COOKIE_NAME]['httponly'] is True
    assert AuditLog.objects.filter(action='LOGIN_SUCCESS', user=student_profile.user).exists()


@pytest.mark.django_db
def test_login_invalid_password_rejected(api_client, student_profile):
    res = api_client.post(
        '/api/auth/login/',
        {'email': 'arjun@igce.edu.in', 'password': 'WrongPassword!'},
        format='json',
    )
    assert res.status_code == status.HTTP_401_UNAUTHORIZED
    assert AuditLog.objects.filter(action='LOGIN_FAILED').exists()


@pytest.mark.django_db
def test_deactivated_user_cannot_login(api_client, student_profile):
    student_profile.user.is_active = False
    student_profile.user.save(update_fields=['is_active'])

    res = api_client.post(
        '/api/auth/login/',
        {'email': 'arjun@igce.edu.in', 'password': 'StudentPassword#2026'},
        format='json',
    )
    assert res.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_jwt_refresh_and_logout_blacklists_token(api_client, hod_user):
    login_res = api_client.post(
        '/api/auth/login/',
        {'email': hod_user.email, 'password': 'HodPassword#2026'},
        format='json',
    )
    assert login_res.status_code == status.HTTP_200_OK
    old_refresh = login_res.cookies[settings.JWT_REFRESH_COOKIE_NAME].value

    refresh_res = api_client.post('/api/auth/token/refresh/', {}, format='json')
    assert refresh_res.status_code == status.HTTP_200_OK
    assert 'access' in refresh_res.data
    new_access = refresh_res.data['access']

    # Old rotated refresh token must be rejected even from a separate client without the new cookie
    reuse_client = APIClient()
    reuse_res = reuse_client.post('/api/auth/token/refresh/', {'refresh': old_refresh}, format='json')
    assert reuse_res.status_code == status.HTTP_401_UNAUTHORIZED

    # Logout using new access token + current cookie revokes the refresh token
    api_client.credentials(HTTP_AUTHORIZATION=f'Bearer {new_access}')
    logout_res = api_client.post('/api/auth/logout/', {}, format='json')
    assert logout_res.status_code == status.HTTP_200_OK

    # Refresh after logout must fail
    after_logout = api_client.post('/api/auth/token/refresh/', {}, format='json')
    assert after_logout.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_profile_change_password_and_forgot_reset_password(api_client, student_profile):
    login_res = api_client.post(
        '/api/auth/login/',
        {'email': 'arjun@igce.edu.in', 'password': 'StudentPassword#2026'},
        format='json',
    )
    access = login_res.data['access']
    api_client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')

    prof_res = api_client.get('/api/auth/profile/')
    assert prof_res.status_code == status.HTTP_200_OK
    assert prof_res.data['student_profile']['register_number'] == '811521104001'

    chg_res = api_client.post(
        '/api/auth/change-password/',
        {
            'old_password': 'StudentPassword#2026',
            'new_password': 'NewStrongPass#2026',
            'confirm_password': 'NewStrongPass#2026',
        },
        format='json',
    )
    assert chg_res.status_code == status.HTTP_200_OK

    mail.outbox.clear()
    forgot_res = api_client.post(
        '/api/auth/forgot-password/',
        {'email': 'arjun@igce.edu.in'},
        format='json',
    )
    assert forgot_res.status_code == status.HTTP_200_OK
    assert len(mail.outbox) == 1

    body = mail.outbox[0].body
    uid = [line.split('UID: ')[1] for line in body.splitlines() if line.startswith('UID: ')][0]
    token = [line.split('Token: ')[1] for line in body.splitlines() if line.startswith('Token: ')][0]

    reset_res = api_client.post(
        '/api/auth/reset-password/',
        {'uid': uid, 'token': token, 'new_password': 'ResetPass#2026'},
        format='json',
    )
    assert reset_res.status_code == status.HTTP_200_OK

    relogin = api_client.post(
        '/api/auth/login/',
        {'email': 'arjun@igce.edu.in', 'password': 'ResetPass#2026'},
        format='json',
    )
    assert relogin.status_code == status.HTTP_200_OK


@pytest.mark.django_db
def test_role_restrictions_and_unauthorized_access(api_client, student_client, hod_client, security_client):
    # Unauthenticated blocked
    assert api_client.get('/api/student/dashboard/').status_code == status.HTTP_401_UNAUTHORIZED
    assert api_client.get('/api/hod/dashboard/').status_code == status.HTTP_401_UNAUTHORIZED
    assert api_client.get('/api/security/dashboard/').status_code == status.HTTP_401_UNAUTHORIZED

    # Student cannot access HOD or Security endpoints
    assert student_client.get('/api/hod/dashboard/').status_code == status.HTTP_403_FORBIDDEN
    assert student_client.get('/api/hod/students/').status_code == status.HTTP_403_FORBIDDEN
    assert student_client.post('/api/hod/applications/1/approve/').status_code == status.HTTP_403_FORBIDDEN
    assert student_client.get('/api/security/dashboard/').status_code == status.HTTP_403_FORBIDDEN
    assert student_client.post('/api/security/scan-out/', {'token': 'abc'}).status_code == status.HTTP_403_FORBIDDEN

    # Security cannot approve/reject or access HOD management/exports
    assert security_client.get('/api/hod/dashboard/').status_code == status.HTTP_403_FORBIDDEN
    assert security_client.post('/api/hod/applications/1/approve/').status_code == status.HTTP_403_FORBIDDEN
    assert security_client.post('/api/hod/applications/1/reject/', {'rejection_reason': 'x'}).status_code == status.HTTP_403_FORBIDDEN
    assert security_client.get('/api/hod/export/exit-csv/').status_code == status.HTTP_403_FORBIDDEN

    # HOD cannot scan QR codes or submit student gate pass
    assert hod_client.post('/api/security/scan-out/', {'token': 'abc'}).status_code == status.HTTP_403_FORBIDDEN
    assert hod_client.post('/api/student/applications/', {}).status_code == status.HTTP_403_FORBIDDEN
