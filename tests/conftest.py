"""Pytest fixtures providing an isolated mongomock database per test."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import django
import mongomock
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("SMART_GATE_PASS_TESTING", "1")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from rest_framework.test import APIClient  # noqa: E402

from database.indexes import ensure_indexes  # noqa: E402
from database.mongodb import reset_mongo_client, set_database_for_testing  # noqa: E402


@pytest.fixture(autouse=True)
def mock_mongo_db():
    """Provide a fresh, indexed mongomock database for every test."""
    client = mongomock.MongoClient(tz_aware=True)
    db = client["smart_gate_pass_test"]
    ensure_indexes(db)
    set_database_for_testing(db)
    yield db
    reset_mongo_client()


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()
