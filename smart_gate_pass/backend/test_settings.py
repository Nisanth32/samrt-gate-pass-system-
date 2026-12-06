import os
import tempfile
from .settings import *  # noqa: F401, F403

# Use MySQL in CI/staging if TEST_USE_MYSQL=true, otherwise isolated local SQLite for unit tests
if os.getenv('TEST_USE_MYSQL', 'false').lower() == 'true':
    DATABASES['default']['NAME'] = os.getenv('TEST_DB_NAME', 'test_smart_gate_pass_db')
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': ':memory:',
        }
    }

MAILERS = {
    'default': {
        'BACKEND': 'django.core.mail.backends.locmem.EmailBackend',
    }
}

PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.MD5PasswordHasher',
]

# Disable rate throttling during automated tests unless explicitly tested
REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    'DEFAULT_THROTTLE_CLASSES': (),
}

_TEST_MEDIA = tempfile.mkdtemp(prefix='sgps_test_media_')
MEDIA_ROOT = _TEST_MEDIA
PRIVATE_QR_DIR = Path(_TEST_MEDIA) / 'qr_codes'
PRIVATE_QR_DIR.mkdir(parents=True, exist_ok=True)
