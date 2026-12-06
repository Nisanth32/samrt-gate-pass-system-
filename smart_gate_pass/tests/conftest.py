from datetime import time, timedelta
import io
import pytest
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import User
from gatepasses.services import approve_gate_pass_application, submit_gate_pass_application
from students.models import StudentProfile


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def hod_user(db):
    return User.objects.create_user(
        email='hod@igce.edu.in',
        password='HodPassword#2026',
        role=User.Role.HOD,
        is_active=True,
    )


@pytest.fixture
def security_user(db):
    return User.objects.create_user(
        email='security@igce.edu.in',
        password='SecPassword#2026',
        role=User.Role.SECURITY,
        is_active=True,
    )


@pytest.fixture
def student_profile(db):
    user = User.objects.create_user(
        email='arjun@igce.edu.in',
        password='StudentPassword#2026',
        role=User.Role.STUDENT,
        is_active=True,
    )
    return StudentProfile.objects.create(
        user=user,
        full_name='Arjun Kumar',
        register_number='811521104001',
        department='CSE',
        section='A',
        academic_year=3,
        residence_type=StudentProfile.ResidenceType.HOSTELLER,
        phone_number='9876543210',
    )


@pytest.fixture
def second_student_profile(db):
    user = User.objects.create_user(
        email='priya@igce.edu.in',
        password='StudentPassword#2026',
        role=User.Role.STUDENT,
        is_active=True,
    )
    return StudentProfile.objects.create(
        user=user,
        full_name='Priya S',
        register_number='811521104002',
        department='ECE',
        section='B',
        academic_year=2,
        residence_type=StudentProfile.ResidenceType.DAY_SCHOLAR,
        phone_number='9876543211',
    )


def auth_client_for(user):
    client = APIClient()
    res = client.post(
        '/api/auth/login/',
        {'email': user.email, 'password': None},
        format='json',
    )
    # Direct force_authenticate helper for unit tests when password isn't known,
    # while login endpoint tests use real HTTP POST /api/auth/login/.
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def hod_client(hod_user):
    client = APIClient()
    client.force_authenticate(user=hod_user)
    return client


@pytest.fixture
def security_client(security_user):
    client = APIClient()
    client.force_authenticate(user=security_user)
    return client


@pytest.fixture
def student_client(student_profile):
    client = APIClient()
    client.force_authenticate(user=student_profile.user)
    return client


@pytest.fixture
def make_test_image():
    def _make(fmt='PNG', name='photo.png'):
        buf = io.BytesIO()
        img = Image.new('RGB', (50, 50), color=(255, 255, 255))
        img.save(buf, format=fmt)
        buf.seek(0)
        buf.name = name
        return buf

    return _make


@pytest.fixture
def approve_with_tokens(hod_user):
    def _create(student_prof, *, with_return_time=True, departure_date=None, departure_time=None, expected_return_time=None):
        dep_date = departure_date or timezone.localdate()
        dep_time = departure_time or time(10, 0)
        ret_time = expected_return_time if expected_return_time is not None else (time(17, 0) if with_return_time else None)
        app = submit_gate_pass_application(
            student=student_prof,
            validated_data={
                'reason': 'Medical Appointment',
                'additional_description': 'Dental checkup',
                'departure_date': dep_date,
                'departure_time': dep_time,
                'expected_return_time': ret_time,
            },
        )
        approved_app, passes = approve_gate_pass_application(
            application_id=app.id,
            hod_user=hod_user,
        )
        tokens = {item['qr_pass'].qr_type: item['raw_token'] for item in passes}
        return approved_app, tokens

    return _create
