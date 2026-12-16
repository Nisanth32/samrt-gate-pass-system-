"""Django settings for Smart Gate Pass System backend.

MongoDB via PyMongo is the exclusive application database.
Django ORM, SQLite, Django Admin, ORM auth, and ORM sessions are intentionally disabled.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from config.env import (
    BASE_DIR,
    load_project_dotenv,
    parse_bool,
    parse_csv_list,
    parse_positive_int,
    validate_required_env,
)

load_project_dotenv()

TESTING = (
    "pytest" in sys.modules
    or (len(sys.argv) > 1 and sys.argv[1] == "test")
    or parse_bool(os.getenv("SMART_GATE_PASS_TESTING"), False)
)

if not TESTING:
    _validated_env = validate_required_env(os.environ)
    SECRET_KEY = _validated_env["DJANGO_SECRET_KEY"]
    JWT_SIGNING_SECRET = _validated_env["JWT_SIGNING_SECRET"]
    MONGODB_URI = _validated_env["MONGODB_URI"]
    MONGODB_DB_NAME = _validated_env["MONGODB_DB_NAME"]
else:
    SECRET_KEY = os.getenv("DJANGO_SECRET_KEY") or "test-only-django-secret-key-do-not-use-in-prod"
    JWT_SIGNING_SECRET = os.getenv("JWT_SIGNING_SECRET") or "test-only-jwt-signing-secret-do-not-use-in-prod"
    MONGODB_URI = os.getenv("MONGODB_URI") or "mongodb://localhost:27017"
    MONGODB_DB_NAME = os.getenv("MONGODB_DB_NAME") or "smart_gate_pass_test"

DEBUG = parse_bool(os.getenv("DJANGO_DEBUG"), default=False)

ALLOWED_HOSTS = parse_csv_list(
    os.getenv("DJANGO_ALLOWED_HOSTS"),
    default=["localhost", "127.0.0.1"],
)
if TESTING and "testserver" not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append("testserver")

# Application definition — no ORM-backed Django apps enabled.
INSTALLED_APPS = [
    "corsheaders",
    "rest_framework",
    "apps.accounts",
    "apps.students",
    "apps.staff",
    "apps.gatepass",
    "apps.approvals",
    "apps.security",
    "apps.notifications",
    "apps.audit",
]

MIDDLEWARE = [
    "django.middleware.gzip.GZipMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# No Django ORM database is used; all application data lives in MongoDB via PyMongo.
DATABASES: dict = {}

TEST_RUNNER = "common.test_runner.NoDbTestRunner"

# Password hashing via Django's maintained PBKDF2 utilities without ORM.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

APPEND_SLASH = False

# CORS settings
CORS_ALLOW_ALL_ORIGINS = parse_bool(os.getenv("CORS_ALLOW_ALL_ORIGINS"), default=False)
CORS_ALLOWED_ORIGINS = parse_csv_list(
    os.getenv("CORS_ALLOWED_ORIGINS"),
    default=["http://localhost:3000", "http://127.0.0.1:3000"],
)

# MongoDB settings
MONGODB_SERVER_SELECTION_TIMEOUT_MS = parse_positive_int(
    "MONGODB_SERVER_SELECTION_TIMEOUT_MS",
    os.getenv("MONGODB_SERVER_SELECTION_TIMEOUT_MS"),
    default=5000,
)

# JWT configuration
JWT_ALGORITHM = (os.getenv("JWT_ALGORITHM") or "HS256").strip()
JWT_ACCESS_TOKEN_LIFETIME_MINUTES = parse_positive_int(
    "JWT_ACCESS_TOKEN_LIFETIME_MINUTES",
    os.getenv("JWT_ACCESS_TOKEN_LIFETIME_MINUTES"),
    default=15,
)
JWT_REFRESH_TOKEN_LIFETIME_DAYS = parse_positive_int(
    "JWT_REFRESH_TOKEN_LIFETIME_DAYS",
    os.getenv("JWT_REFRESH_TOKEN_LIFETIME_DAYS"),
    default=7,
)

# QR pass hashing pepper (optional)
QR_TOKEN_PEPPER = (os.getenv("QR_TOKEN_PEPPER") or "").strip()

# Configurable gate pass & provisioning rules (students are provisioned by HOD by default)
ALLOW_PUBLIC_STUDENT_REGISTRATION = parse_bool(
    os.getenv("ALLOW_PUBLIC_STUDENT_REGISTRATION"),
    default=False,
)
PASS_MAX_DURATION_HOURS = parse_positive_int(
    "PASS_MAX_DURATION_HOURS",
    os.getenv("PASS_MAX_DURATION_HOURS"),
    default=72,
)
PASS_EARLY_EXIT_GRACE_MINUTES = parse_positive_int(
    "PASS_EARLY_EXIT_GRACE_MINUTES",
    os.getenv("PASS_EARLY_EXIT_GRACE_MINUTES"),
    default=15,
)
PASS_DEFAULT_PAGE_SIZE = parse_positive_int(
    "PASS_DEFAULT_PAGE_SIZE",
    os.getenv("PASS_DEFAULT_PAGE_SIZE"),
    default=20,
)
PASS_MAX_PAGE_SIZE = parse_positive_int(
    "PASS_MAX_PAGE_SIZE",
    os.getenv("PASS_MAX_PAGE_SIZE"),
    default=100,
)

# Optional email delivery configuration (prefixed SMTP_ to avoid Django 6.1 MAILERS deprecation)
SMTP_EMAIL_ENABLED = parse_bool(os.getenv("EMAIL_ENABLED"), default=False)
SMTP_EMAIL_HOST = (os.getenv("EMAIL_HOST") or "").strip()
SMTP_EMAIL_PORT = parse_positive_int(
    "EMAIL_PORT",
    os.getenv("EMAIL_PORT"),
    default=587,
)
SMTP_EMAIL_USE_TLS = parse_bool(os.getenv("EMAIL_USE_TLS"), default=True)
SMTP_EMAIL_HOST_USER = (os.getenv("EMAIL_HOST_USER") or "").strip()
SMTP_EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD") or ""
SMTP_DEFAULT_FROM_EMAIL = (os.getenv("DEFAULT_FROM_EMAIL") or "noreply@college.edu").strip()
SMTP_EMAIL_TIMEOUT = parse_positive_int(
    "EMAIL_TIMEOUT_SECONDS",
    os.getenv("EMAIL_TIMEOUT_SECONDS"),
    default=10,
)

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.accounts.authentication.MongoJWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
    ],
    "EXCEPTION_HANDLER": "common.exceptions.custom_exception_handler",
    "UNAUTHENTICATED_USER": None,
    "UNAUTHENTICATED_TOKEN": None,
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {
            "format": "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "standard",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "INFO",
    },
}
