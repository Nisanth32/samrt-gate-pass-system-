"""Single MongoDB connection manager using PyMongo."""
from __future__ import annotations

import logging
import threading
from datetime import timezone
from typing import Any

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.database import Database
from pymongo.errors import ConfigurationError, PyMongoError

from common.exceptions import DatabaseUnavailableError
from config.env import _is_placeholder

logger = logging.getLogger(__name__)

_client_lock = threading.Lock()
_mongo_client: MongoClient | None = None
_test_database_override: Database | Any | None = None


def set_database_for_testing(database: Any | None) -> None:
    """Inject an isolated test database (e.g., mongomock) for automated tests."""
    global _test_database_override
    with _client_lock:
        _test_database_override = database


def reset_mongo_client() -> None:
    """Close and clear the cached MongoClient singleton."""
    global _mongo_client, _test_database_override
    with _client_lock:
        if _mongo_client is not None:
            try:
                _mongo_client.close()
            except Exception:
                pass
            _mongo_client = None
        _test_database_override = None


def _validate_mongo_settings() -> tuple[str, str, int]:
    uri = (getattr(settings, "MONGODB_URI", "") or "").strip()
    db_name = (getattr(settings, "MONGODB_DB_NAME", "") or "").strip()
    timeout_ms = int(getattr(settings, "MONGODB_SERVER_SELECTION_TIMEOUT_MS", 5000))

    missing: list[str] = []
    if not uri or _is_placeholder(uri):
        missing.append("MONGODB_URI")
    if not db_name or _is_placeholder(db_name):
        missing.append("MONGODB_DB_NAME")

    if missing:
        raise ImproperlyConfigured(
            f"Missing or unconfigured MongoDB setting(s): {', '.join(missing)}. "
            "Configure them in your .env file before connecting to MongoDB."
        )

    if not (uri.startswith("mongodb://") or uri.startswith("mongodb+srv://")):
        raise ImproperlyConfigured(
            "Invalid MONGODB_URI format: must start with 'mongodb://' or 'mongodb+srv://'."
        )

    return uri, db_name, timeout_ms


def get_mongo_client() -> MongoClient:
    """Return the thread-safe PyMongo MongoClient singleton."""
    global _mongo_client
    if _mongo_client is not None:
        return _mongo_client

    with _client_lock:
        if _mongo_client is None:
            uri, _, timeout_ms = _validate_mongo_settings()
            try:
                _mongo_client = MongoClient(
                    uri,
                    serverSelectionTimeoutMS=timeout_ms,
                    connectTimeoutMS=timeout_ms,
                    socketTimeoutMS=30000,
                    maxPoolSize=50,
                    maxIdleTimeMS=60000,
                    retryWrites=True,
                    tz_aware=True,
                    tzinfo=timezone.utc,
                )
            except ConfigurationError as exc:
                logger.error("MongoDB client configuration failed: %s", exc.__class__.__name__)
                raise ImproperlyConfigured(
                    "MongoDB client configuration is invalid. Check MONGODB_URI syntax."
                ) from exc
            except PyMongoError as exc:
                logger.error("MongoDB client initialization failed: %s", exc.__class__.__name__)
                raise DatabaseUnavailableError() from exc
    return _mongo_client


def get_database() -> Database | Any:
    """Return the configured PyMongo Database instance (or injected test DB)."""
    if _test_database_override is not None:
        return _test_database_override

    _, db_name, _ = _validate_mongo_settings()
    client = get_mongo_client()
    return client[db_name]


def get_collection(name: str) -> Collection | Any:
    """Return a PyMongo Collection handle from the active database."""
    return get_database()[name]


def ping_database() -> bool:
    """Verify MongoDB connectivity via a lightweight ping command."""
    try:
        db = get_database()
        result = db.command("ping")
        return bool(result.get("ok") == 1)
    except ImproperlyConfigured:
        raise
    except PyMongoError as exc:
        logger.warning("MongoDB ping failed: %s", exc.__class__.__name__)
        raise DatabaseUnavailableError("Unable to reach MongoDB database.") from exc
