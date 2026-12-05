"""Test settings for automated pytest suite."""
import os
import tempfile
from pathlib import Path

from .settings import *  # noqa: F401, F403

DEBUG = False

# In tests wrapped in outer transactions, execute email logging immediately after service DB writes;
# in production (DEFER_EMAIL_ON_COMMIT=True), defer until DB transaction commit.
DEFER_EMAIL_ON_COMMIT = False

if os.getenv("TEST_USE_MYSQL", "False").lower() not in {"1", "true", "yes"}:
    _TEMP_TEST_ROOT = Path(tempfile.mkdtemp(prefix="sgps_test_"))
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": str(_TEMP_TEST_ROOT / "test_db.sqlite3"),
            "OPTIONS": {"timeout": 20},
        }
    }
else:
    _TEMP_TEST_ROOT = Path(tempfile.mkdtemp(prefix="sgps_test_"))

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

MEDIA_ROOT = _TEMP_TEST_ROOT / "media"
PRIVATE_QR_ROOT = _TEMP_TEST_ROOT / "qr_storage"
MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
PRIVATE_QR_ROOT.mkdir(parents=True, exist_ok=True)

# Disable global rate throttling in standard functional tests; throttle tests override explicitly.
REST_FRAMEWORK["DEFAULT_THROTTLE_CLASSES"] = ()
SECURE_SSL_REDIRECT = False
JWT_COOKIE_SECURE = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
