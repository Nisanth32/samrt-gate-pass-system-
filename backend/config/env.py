"""Environment configuration loading and validation helpers."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Mapping

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Placeholder substrings from .env.example or Atlas templates that must be replaced in real deployments.
_PLACEHOLDER_MARKERS = (
    "<username>",
    "<password>",
    "<db_password>",
    "<cluster",
    "replace-with-",
)

REQUIRED_ENV_VARS = (
    "DJANGO_SECRET_KEY",
    "JWT_SIGNING_SECRET",
    "MONGODB_URI",
    "MONGODB_DB_NAME",
)


def load_project_dotenv() -> None:
    """Load .env from the project root if present without overriding real env vars."""
    dotenv_path = BASE_DIR / ".env"
    if dotenv_path.exists():
        load_dotenv(dotenv_path=dotenv_path, override=False)


def _is_placeholder(value: str) -> bool:
    lowered = value.strip().lower()
    return any(marker in lowered for marker in _PLACEHOLDER_MARKERS)


def validate_required_env(environ: Mapping[str, str] | None = None) -> dict[str, str]:
    """Validate required environment variables and return a sanitized config dict.

    Raises ImproperlyConfigured with a safe message that never prints secret values.
    """
    env = os.environ if environ is None else environ
    missing_or_invalid: list[str] = []

    for key in REQUIRED_ENV_VARS:
        raw = (env.get(key) or "").strip()
        if not raw or _is_placeholder(raw):
            missing_or_invalid.append(key)

    if missing_or_invalid:
        raise ImproperlyConfigured(
            "Missing or unconfigured required environment variable(s): "
            f"{', '.join(missing_or_invalid)}. "
            "Copy .env.example to .env and provide valid values."
        )

    mongo_uri = (env.get("MONGODB_URI") or "").strip()
    if not (mongo_uri.startswith("mongodb://") or mongo_uri.startswith("mongodb+srv://")):
        raise ImproperlyConfigured(
            "Invalid MONGODB_URI format: URI must start with 'mongodb://' or 'mongodb+srv://'."
        )

    return {key: (env.get(key) or "").strip() for key in REQUIRED_ENV_VARS}


def parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def parse_positive_int(name: str, raw: str | None, default: int) -> int:
    if raw is None or not raw.strip():
        return default
    try:
        parsed = int(raw.strip())
    except ValueError as exc:
        raise ImproperlyConfigured(f"Environment variable {name} must be an integer.") from exc
    if parsed <= 0:
        raise ImproperlyConfigured(f"Environment variable {name} must be greater than zero.")
    return parsed


def parse_csv_list(raw: str | None, default: list[str]) -> list[str]:
    if raw is None or not raw.strip():
        return list(default)
    return [item.strip() for item in raw.split(",") if item.strip()]
