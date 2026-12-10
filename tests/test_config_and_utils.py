"""Tests for environment configuration validation, BSON/UTC serialization, and health check."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest
from bson import ObjectId
from django.core.exceptions import ImproperlyConfigured

from common.exceptions import DatabaseUnavailableError
from common.utils import serialize_mongo_doc
from config.env import validate_required_env


def test_missing_env_vars_raises_safe_error():
    with pytest.raises(ImproperlyConfigured) as exc_info:
        validate_required_env({})
    msg = str(exc_info.value)
    assert "DJANGO_SECRET_KEY" in msg
    assert "JWT_SIGNING_SECRET" in msg
    assert "MONGODB_URI" in msg
    assert "MONGODB_DB_NAME" in msg


def test_placeholder_env_values_rejected_without_leaking_secrets():
    secret_val = "super-secret-django-key-value-123"
    with pytest.raises(ImproperlyConfigured) as exc_info:
        validate_required_env(
            {
                "DJANGO_SECRET_KEY": secret_val,
                "JWT_SIGNING_SECRET": "replace-with-secret",
                "MONGODB_URI": "mongodb+srv://<username>:<password>@cluster.mongodb.net/",
                "MONGODB_DB_NAME": "smart_gate_pass",
            }
        )
    msg = str(exc_info.value)
    assert "JWT_SIGNING_SECRET" in msg
    assert "MONGODB_URI" in msg
    assert secret_val not in msg


def test_atlas_db_password_placeholder_is_rejected():
    with pytest.raises(ImproperlyConfigured) as exc_info:
        validate_required_env(
            {
                "DJANGO_SECRET_KEY": "valid-django-secret-key",
                "JWT_SIGNING_SECRET": "valid-jwt-secret-key",
                "MONGODB_URI": "mongodb+srv://user:<db_password>@cluster.mongodb.net/",
                "MONGODB_DB_NAME": "smart_gate_pass",
            }
        )
    assert "MONGODB_URI" in str(exc_info.value)


def test_invalid_mongo_uri_scheme_rejected():
    with pytest.raises(ImproperlyConfigured) as exc_info:
        validate_required_env(
            {
                "DJANGO_SECRET_KEY": "valid-django-secret-key",
                "JWT_SIGNING_SECRET": "valid-jwt-secret-key",
                "MONGODB_URI": "https://not-a-mongo-uri.example.com",
                "MONGODB_DB_NAME": "smart_gate_pass",
            }
        )
    assert "mongodb://" in str(exc_info.value)


def test_serialize_mongo_doc_converts_objectids_and_utc_datetimes():
    oid = ObjectId()
    nested_oid = ObjectId()
    naive_dt = datetime(2026, 12, 9, 10, 30, 0)
    aware_dt = datetime(2026, 12, 9, 12, 0, 0, tzinfo=timezone.utc)

    serialized = serialize_mongo_doc(
        {
            "_id": oid,
            "student_user_id": nested_oid,
            "created_at": naive_dt,
            "expires_at": aware_dt,
            "nested": [{"ref": nested_oid}],
        }
    )

    assert serialized == {
        "id": str(oid),
        "student_user_id": str(nested_oid),
        "created_at": "2026-12-09T10:30:00Z",
        "expires_at": "2026-12-09T12:00:00Z",
        "nested": [{"ref": str(nested_oid)}],
    }


def test_health_check_connected_and_unavailable(api_client, monkeypatch):
    resp = api_client.get("/api/v1/health/")
    assert resp.status_code == 200
    assert resp.json()["success"] is True
    assert resp.json()["data"]["database"] == "connected"

    def fail_ping():
        raise DatabaseUnavailableError("Unable to reach MongoDB database.")

    monkeypatch.setattr("common.views.ping_database", fail_ping)
    resp_down = api_client.get("/api/v1/health/")
    assert resp_down.status_code == 503
    assert resp_down.json()["success"] is False
    assert resp_down.json()["data"]["database"] == "unavailable"


def test_api_root_returns_unified_endpoint_directory(api_client):
    for root_path in ("/", "/api/v1/"):
        resp = api_client.get(root_path)
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert "endpoints" in body["data"]
        assert "gate_passes" in body["data"]["endpoints"]
