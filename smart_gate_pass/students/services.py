import os
import secrets
from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from PIL import Image, UnidentifiedImageError

from accounts.models import User
from accounts.services import log_audit_event
from notifications.services import send_student_welcome_email
from students.models import StudentProfile


def validate_uploaded_photo(uploaded_file):
    """Validate uploaded student photograph size, MIME/content via Pillow, and format."""
    if uploaded_file is None:
        return None

    if uploaded_file.size > settings.MAX_UPLOAD_PHOTO_BYTES:
        max_mb = settings.MAX_UPLOAD_PHOTO_BYTES / (1024 * 1024)
        raise ValidationError(f'Profile photo must not exceed {max_mb:.1f} MB.')

    try:
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as img:
            img.verify()
            img_format = (img.format or '').upper()
        uploaded_file.seek(0)
    except (UnidentifiedImageError, OSError, ValueError):
        raise ValidationError('Uploaded file is not a valid image.')

    if img_format not in settings.ALLOWED_IMAGE_FORMATS:
        allowed = ', '.join(sorted(settings.ALLOWED_IMAGE_FORMATS))
        raise ValidationError(f'Unsupported image format. Allowed formats: {allowed}.')

    ext = 'jpg' if img_format == 'JPEG' else img_format.lower()
    uploaded_file.name = f'{secrets.token_hex(12)}.{ext}'
    return uploaded_file


@transaction.atomic
def create_student_account(*, validated_data: dict, created_by: User, request=None) -> StudentProfile:
    """Atomically create student User + StudentProfile and email password setup link."""
    email = validated_data['email'].strip().lower()
    password = validated_data.get('password')
    is_active = validated_data.get('is_active', True)

    user = User.objects.create_user(
        email=email,
        password=password if password else None,
        role=User.Role.STUDENT,
        is_active=is_active,
        is_staff=False,
    )

    profile = StudentProfile.objects.create(
        user=user,
        full_name=validated_data['full_name'].strip(),
        register_number=validated_data['register_number'].strip().upper(),
        department=validated_data['department'].strip(),
        section=validated_data['section'].strip().upper(),
        academic_year=validated_data['academic_year'],
        residence_type=validated_data['residence_type'],
        phone_number=validated_data['phone_number'].strip(),
        profile_photo=validated_data.get('profile_photo'),
    )

    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)

    log_audit_event(
        user=created_by,
        action='STUDENT_CREATED',
        description=f'HOD {created_by.email} created student {profile.full_name} ({profile.register_number}).',
        related_object_type='StudentProfile',
        related_object_id=profile.id,
        request=request,
    )

    transaction.on_commit(
        lambda: send_student_welcome_email(
            user=user,
            full_name=profile.full_name,
            register_number=profile.register_number,
            uid=uid,
            token=token,
        )
    )
    return profile


@transaction.atomic
def update_student_account(
    *,
    profile: StudentProfile,
    validated_data: dict,
    updated_by: User,
    request=None,
) -> StudentProfile:
    """Update student profile, optional email, active state, or photo."""
    user = profile.user
    user_fields_changed = []

    if 'email' in validated_data:
        new_email = validated_data['email'].strip().lower()
        if new_email != user.email:
            user.email = new_email
            user_fields_changed.append('email')

    if 'is_active' in validated_data:
        new_active = validated_data['is_active']
        if new_active != user.is_active:
            user.is_active = new_active
            user_fields_changed.append('is_active')

    if user_fields_changed:
        user.save(update_fields=user_fields_changed)

    profile_fields = [
        'full_name',
        'register_number',
        'department',
        'section',
        'academic_year',
        'residence_type',
        'phone_number',
        'profile_photo',
    ]
    for field in profile_fields:
        if field in validated_data:
            value = validated_data[field]
            if field in ('full_name', 'department', 'phone_number') and isinstance(value, str):
                value = value.strip()
            elif field in ('register_number', 'section') and isinstance(value, str):
                value = value.strip().upper()
            setattr(profile, field, value)

    profile.save()

    log_audit_event(
        user=updated_by,
        action='STUDENT_UPDATED',
        description=f'HOD {updated_by.email} updated student {profile.register_number} (active={user.is_active}).',
        related_object_type='StudentProfile',
        related_object_id=profile.id,
        request=request,
    )
    return profile
