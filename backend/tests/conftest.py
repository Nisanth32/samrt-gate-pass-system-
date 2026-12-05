"""Shared pytest fixtures for Smart Gate Pass backend tests."""
import io
from datetime import date, time, timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import User
from gatepasses.models import GatePassApplication
from qrpasses.models import QRPass
from qrpasses.services import hash_qr_token
from students.models import StudentProfile


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def hod_user(db):
    return User.objects.create_user(
        email="hod.cse@igce.edu.in",
        password="HodStrongPassword!123",
        role=User.Role.HOD,
        is_active=True,
    )


@pytest.fixture
def security_user(db):
    return User.objects.create_user(
        email="security.gate1@igce.edu.in",
        password="SecStrongPassword!123",
        role=User.Role.SECURITY,
        is_active=True,
    )


@pytest.fixture
def student_user_and_profile(db):
    user = User.objects.create_user(
        email="student1@igce.edu.in",
        password="StudentPassword!123",
        role=User.Role.STUDENT,
        is_active=True,
    )
    profile = StudentProfile.objects.create(
        user=user,
        full_name="Arun Kumar",
        register_number="811223104001",
        department="CSE",
        section="A",
        academic_year=3,
        residence_type=StudentProfile.ResidenceType.HOSTELLER,
        phone_number="9876543210",
    )
    return user, profile


@pytest.fixture
def second_student_user_and_profile(db):
    user = User.objects.create_user(
        email="student2@igce.edu.in",
        password="StudentPassword!123",
        role=User.Role.STUDENT,
        is_active=True,
    )
    profile = StudentProfile.objects.create(
        user=user,
        full_name="Priya Dharshini",
        register_number="811223104002",
        department="ECE",
        section="B",
        academic_year=2,
        residence_type=StudentProfile.ResidenceType.DAY_SCHOLAR,
        phone_number="9876543211",
    )
    return user, profile


@pytest.fixture
def make_test_image():
    def _make(filename="photo.png", fmt="PNG"):
        buf = io.BytesIO()
        img = Image.new("RGB", (100, 100), color="blue")
        img.save(buf, format=fmt)
        buf.seek(0)
        return SimpleUploadedFile(filename, buf.read(), content_type=f"image/{fmt.lower()}")
    return _make


@pytest.fixture
def future_date():
    return timezone.localdate() + timedelta(days=1)


def issue_raw_qr_for_test(application: GatePassApplication, qr_type: str, raw_token: str) -> QRPass:
    """Helper for tests to verify hashed QR scan behavior."""
    return QRPass.objects.filter(application=application, qr_type=qr_type).first()
