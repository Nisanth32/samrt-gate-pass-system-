"""Tests for HOD student creation, filtering, photo upload, activation, and DB constraints."""
import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models import ProtectedError
from django.urls import reverse
from rest_framework import status

from accounts.models import User
from students.models import StudentProfile


def test_hod_creates_student_with_photo_and_welcome_email(api_client, hod_user, make_test_image):
    api_client.force_authenticate(user=hod_user)
    mail.outbox.clear()

    photo = make_test_image("student.png", "PNG")
    res = api_client.post(
        reverse("hod-student-list-create"),
        {
            "email": "newstudent@igce.edu.in",
            "full_name": "Karthik Raja",
            "register_number": "811223104099",
            "department": "CSE",
            "section": "A",
            "academic_year": 3,
            "residence_type": "HOSTELLER",
            "phone_number": "9988776655",
            "profile_photo": photo,
        },
        format="multipart",
    )
    assert res.status_code == status.HTTP_201_CREATED
    assert res.data["register_number"] == "811223104099"
    assert res.data["profile_photo"] is not None
    assert len(mail.outbox) == 1
    assert "Set Your Password" in mail.outbox[0].subject

    created_user = User.objects.get(email="newstudent@igce.edu.in")
    assert created_user.role == User.Role.STUDENT
    assert not created_user.has_usable_password()


def test_invalid_photo_upload_rejected(api_client, hod_user):
    api_client.force_authenticate(user=hod_user)
    fake_file = SimpleUploadedFile("malicious.txt", b"not an image", content_type="text/plain")
    res = api_client.post(
        reverse("hod-student-list-create"),
        {
            "email": "badphoto@igce.edu.in",
            "full_name": "Test User",
            "register_number": "811223104088",
            "department": "CSE",
            "section": "A",
            "academic_year": 2,
            "residence_type": "DAY_SCHOLAR",
            "phone_number": "9988776644",
            "profile_photo": fake_file,
        },
        format="multipart",
    )
    assert res.status_code == status.HTTP_400_BAD_REQUEST


def test_duplicate_register_number_and_email_prevented(api_client, hod_user, student_user_and_profile):
    user, profile = student_user_and_profile
    api_client.force_authenticate(user=hod_user)

    dup_reg = api_client.post(
        reverse("hod-student-list-create"),
        {
            "email": "unique@igce.edu.in",
            "full_name": "Duplicate Reg",
            "register_number": profile.register_number,
            "department": "CSE",
            "section": "A",
            "academic_year": 3,
            "residence_type": "HOSTELLER",
            "phone_number": "9988776600",
        },
        format="json",
    )
    assert dup_reg.status_code == status.HTTP_400_BAD_REQUEST

    dup_email = api_client.post(
        reverse("hod-student-list-create"),
        {
            "email": user.email,
            "full_name": "Duplicate Email",
            "register_number": "811223104777",
            "department": "CSE",
            "section": "A",
            "academic_year": 3,
            "residence_type": "HOSTELLER",
            "phone_number": "9988776601",
        },
        format="json",
    )
    assert dup_email.status_code == status.HTTP_400_BAD_REQUEST


def test_hod_search_filter_and_deactivate_student(
    api_client,
    hod_user,
    student_user_and_profile,
    second_student_user_and_profile,
):
    _, profile1 = student_user_and_profile
    _, profile2 = second_student_user_and_profile
    api_client.force_authenticate(user=hod_user)

    # Filter by section and residence_type
    res = api_client.get(reverse("hod-student-list-create"), {"section": "B", "residence_type": "DAY_SCHOLAR"})
    assert res.status_code == status.HTTP_200_OK
    assert res.data["count"] == 1
    assert res.data["results"][0]["register_number"] == profile2.register_number

    # Search by register number
    search_res = api_client.get(reverse("hod-student-list-create"), {"search": profile1.register_number})
    assert search_res.status_code == status.HTTP_200_OK
    assert search_res.data["count"] == 1

    # Deactivate student
    patch_res = api_client.patch(
        reverse("hod-student-detail-update", args=[profile1.id]),
        {"is_active": False},
        format="json",
    )
    assert patch_res.status_code == status.HTTP_200_OK
    assert patch_res.data["is_active"] is False

    # PROTECT constraint prevents deleting User directly while profile exists
    with pytest.raises(ProtectedError):
        profile1.user.delete()
